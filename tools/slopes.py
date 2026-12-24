"""Shape each slope from the terrain. Input: H.npy, sat.png, map-layer JSON. Output: slopes.json, masks, terrain, texture."""
import sys,json,math,base64,urllib.request,numpy as np
from PIL import Image,ImageFilter
src,out=sys.argv[1],sys.argv[2]
W,E,S,N=-111.045,-110.86,43.455,43.565
H=np.load(src+'/H.npy').astype(float);NY,NX=H.shape;C=13.0
# name, side of the pass, axis points in reference-map pixels, half width in the same pixels
P=[('Surprise','Glory',[(1265,1310),(1335,1375)],28),('Glory Bowl','Glory',[(1150,1310),(1230,1385),(1330,1440),(1420,1480)],35),('Rocky Gulch','Glory',[(1175,1370),(1210,1420),(1275,1480)],25),('Shovel Slide','Glory',[(1140,1350),(1140,1500)],22),('Twin Slides','Glory',[(1095,1340),(1095,1440),(1115,1520)],25),("Little Tuckerman's 1",'Glory',[(1140,1274)],30),("Little Tuckerman's 2",'Glory',[(1135,1217)],30),("Little Tuckerman's 3",'Glory',[(1193,1206)],42),('Uniskiabowl','Glory',[(1180,1150),(1270,1140)],35),('Great White Hump','Glory',[(1165,1070)],42),('Ski Lake Chutes','Glory',[(1285,938),(1330,940)],22),('Horseshoe Bowl','Glory',[(1150,890),(1140,1000)],42),('First Turn','Glory',[(1040,1400),(1000,1440)],25),('Snow Slide Gulch','Glory',[(1085,1310),(1010,1320)],25),('Snowshoe Bowl','Glory',[(998,1281)],40),('Lord Calvert Ridge','Glory',[(903,1241)],40),('Powerline','Glory',[(713,1245)],40),
('Taylor south face A','Taylor',[(680,900),(655,1000),(675,1120)],38),('Taylor south face B','Taylor',[(740,850),(835,980)],38),('Taylor south face C','Taylor',[(800,810),(850,940)],18),('Taylor south face D','Taylor',[(830,800),(885,900)],22),('Taylor east face','Taylor',[(865,755)],55),('Mesquite Bowl','Taylor',[(1000,745),(1060,690)],45),('Taylor northeast face','Taylor',[(920,660)],55),('Summer Trail Bowl','Taylor',[(750,560),(850,600)],60),
('Telemark','South',[(1075,1495),(1050,1525)],20),('Devils Slide','South',[(1065,1580),(1190,1582)],20),('Olympic Bowl 2','South',[(1045,1660)],26),('Olympic Bowl 1','South',[(1042,1705)],24),('Thanksgiving Bowl','South',[(1080,1740),(1140,1718)],14),('Avalanche Bowl main','South',[(1095,1750),(1110,1790)],28),('Avalanche Bowl 1','South',[(1148,1745),(1150,1780)],14),('Bear Claws 2','South',[(1195,1720),(1170,1790)],13),('Bear Claws 1','South',[(1205,1740),(1180,1820)],13),('Mt Elly south','South',[(1150,1890),(1145,1930),(1195,2000)],35),('Christmas Tree Bowl','South',[(870,1705),(930,1665)],30),('Edelweiss Bowl','South',[(855,1660),(855,1630),(945,1605)],28),('Columbia Bowl 3','South',[(670,1695),(710,1645)],20),('Columbia Bowl 2','South',[(675,1550),(650,1610)],24),('Super Bowl','South',[(420,1570),(510,1595)],38),('Lone Pine','South',[(175,1415),(290,1450)],25),('Windy Ridge','South',[(90,1558),(180,1580)],20)]
K=1540/792
def ll(x,y): return -110.975+(x/K-396.9)/215*.0305556, 43.5-(y/K-737)/322.9*.0333333
def ij(lon,lat): return (lon-W)/(E-W)*(NX-1),(N-lat)/(N-S)*(NY-1)
Hs=H.copy()
for _ in range(3):
    p=np.pad(Hs,1,mode="edge"); Hs=(Hs+p[:-2,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+p[1:-1,2:])/5
gy,gx=np.gradient(Hs,C); slope=np.degrees(np.arctan(np.hypot(gx,gy))); ax,ay=-gx,gy   # downhill vector: east, north
aspect=np.degrees(np.arctan2(ax,ay))%360
sat=Image.open(src+'/sat.png'); rgb=np.asarray(sat.filter(ImageFilter.GaussianBlur(1.2))).astype(float)
lum=rgb@[.3,.59,.11]; tree=np.clip((95-lum)/45,0,1)
tree*=.92
treeG=np.asarray(Image.fromarray((tree*255).astype('u1')).resize((NX,NY),Image.BOX)).astype(float)/255
YY,XX=np.mgrid[:NY,:NX]
Z={f['properties']['name']:f['geometry'] for f in json.load(urllib.request.urlopen('https://api.avalanche.org/v2/public/products/map-layer/BTAC',timeout=30))['features']}
def inside(g,x,y):
    for poly in (g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]):
        c=False;r=poly[0]
        for (x1,y1),(x2,y2) in zip(r,r[1:]+r[:1]):
            if (y1>y)!=(y2>y) and x<(x2-x1)*(y-y1)/(y2-y1)+x1: c=not c
        if c: return True
    return False
M=np.zeros((NY,NX),'u1');R=[]
order=sorted(range(len(P)),key=lambda i:-P[i][3])
D16=['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW']
for i in order:
    n,g,pts,r=P[i]; q=[ij(*ll(*p)) for p in pts]; rad=r*5.9/C; d=np.full((NY,NX),1e9)
    for a,b in zip(q,q[1:] or q):
        vx,vy=b[0]-a[0],b[1]-a[1];L=vx*vx+vy*vy or 1;t=np.clip(((XX-a[0])*vx+(YY-a[1])*vy)/L,0,1)
        d=np.minimum(d,np.hypot(XX-a[0]-t*vx,YY-a[1]-t*vy))
    m=(d<rad)&(slope>8)
    for _ in range(2):
        s=slope[m]; mx,my=(ax[m]).mean(),(ay[m]).mean(); mean=math.degrees(math.atan2(mx,my))%360
        m=m&(np.abs((aspect-mean+180)%360-180)<85)
    for _ in range(4):   # fill small benches inside the shape
        p=np.pad(m,1);nb=sum(p[1+a:NY+1+a,1+b:NX+1+b].astype(int) for a in(-1,0,1) for b in(-1,0,1));m=(m|(nb>=5))&(d<rad)
    M[m]=i+1
for i in range(len(P)):
    n,g,pts,r=P[i]; m=M==i+1; ys,xs=np.nonzero(m)
    if len(ys)<12: print('SMALL',n,len(ys)); 
    mean=math.degrees(math.atan2(ax[m].mean(),ay[m].mean()))%360
    sx=[]
    for k in range(16):   # Winstral upwind shelter angle, 300 m fetch
        th=math.radians(k*22.5);best=np.full(len(ys),-90.)
        for dist in range(2,24):
            yy=np.clip(np.round(ys-math.cos(th)*dist).astype(int),0,NY-1);xx=np.clip(np.round(xs+math.sin(th)*dist).astype(int),0,NX-1)
            best=np.maximum(best,np.degrees(np.arctan((H[yy,xx]-H[ys,xs])/(dist*C))))
        sx.append(round(float(best.mean()),1))
    cx,cy=xs.mean(),ys.mean();k=np.argmin((xs-cx)**2+(ys-cy)**2);cx,cy=int(xs[k]),int(ys[k]);lon=W+cx/(NX-1)*(E-W);lat=N-cy/(NY-1)*(N-S)
    zone=next((z for z,gm in Z.items() if inside(gm,lon,lat)),None)
    R.append(dict(id=i+1,name=n,group=g,lat=round(lat,5),lon=round(lon,5),px=[cx,cy],top=round(H[m].max()*3.28084),bottom=round(H[m].min()*3.28084),mid=round(float(np.median(H[m]))),aspect=round(mean),dir=D16[round(mean/22.5)%16],slope=round(float(np.median(slope[m]))),steep=round(float(np.percentile(slope[m],90))),trees=round(float(treeG[m].mean())*100),shelter=sx,zone=zone,cells=int(m.sum())))
json.dump(R,open(out+'/slopes.json','w'),indent=0)
Image.fromarray(M).save(src+'/mask.png')
q=np.round((H-1800)*10).astype('<u2');json.dump(dict(w=NX,h=NY,base=1800,step=.1,west=W,east=E,south=S,north=N,cell=C,heights=base64.b64encode(q.tobytes()).decode(),slopes=base64.b64encode(M.tobytes()).decode()),open(out+'/terrain.json','w'))
# Winter texture: open ground becomes snow, forest stays dark with snow on it
full=np.asarray(sat).astype(float);l=(full@[.3,.59,.11])[...,None];t=tree[...,None]
g=Image.fromarray(np.clip(full@[.3,.59,.11],0,255).astype('u1'));loc=np.asarray(g.filter(ImageFilter.GaussianBlur(7))).astype(float)[...,None]
c=np.clip((l+14)/(loc+14),.45,1.9)   # local contrast keeps single trees visible, also in shadow
snow=np.array([238,243,249])*(.9+.1*np.clip(l/170,0,1));forest=np.array([104,121,126])*(.25+.75*c)
Image.fromarray(np.clip(snow*(1-t)+forest*t,0,255).astype('u1')).save(out+'/winter.jpg',quality=84)
sat.save(out+'/summer.jpg',quality=80)
for r in R: print(r['id'],r['name'],r['dir'],f"{r['top']}-{r['bottom']}ft slope {r['slope']}/{r['steep']} trees {r['trees']}%",r['zone'],r['cells'])
