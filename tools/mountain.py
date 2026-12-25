"""Build the terrain, pictures and runs for one resort. Run once, or when runs change. Needs numpy and pillow.
Run: python3 tools/mountain.py jackson-hole osm.json tiles_folder
osm.json: Overpass 'out tags geom' for piste:type, aerialway and landuse=winter_sports in the box."""
import sys,json,math,base64,io,os,re,time,urllib.request,numpy as np
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from PIL import Image,ImageFilter,ImageDraw
mid,osm,cache=sys.argv[1:4];K=json.load(open('mountains.json'))[mid];W,S,E,N=K['box'];out=f'site/m/{mid}';os.makedirs(out,exist_ok=True);os.makedirs(cache,exist_ok=True)
C=9.0;NX=round((E-W)*111320*math.cos(math.radians((N+S)/2))/C);NY=round((N-S)*111132/C)
def merc(lon,lat,z): n=2**z*256;return (lon+180)/360*n,(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n
def tile(j):
    k,z,x,y=j;p=f'{cache}/{k}_{z}_{x}_{y}'
    if os.path.exists(p): return p
    u=f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png' if k=='dem' else f'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}'
    for i in range(4):
        try: b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'snow-map-build'}),timeout=20).read();open(p,'wb').write(b);return p
        except Exception as e: err=e;time.sleep(1+i)
    raise SystemExit(f'Tile failed: {u} {err}')
def mosaic(k,z):
    x0,y0=merc(W,N,z);x1,y1=merc(E,S,z);tx,ty=int(x0//256),int(y0//256);nx,ny=int(x1//256)-tx+1,int(y1//256)-ty+1;im=Image.new('RGB',(nx*256,ny*256));J=[(k,z,tx+i,ty+j) for i in range(nx) for j in range(ny)]
    with ThreadPoolExecutor(6) as p:
        for (_,_,x,y),f in zip(J,p.map(tile,J)): im.paste(Image.open(f).convert('RGB'),((x-tx)*256,(y-ty)*256))
    return im,(x0-tx*256,y0-ty*256,x1-tx*256,y1-ty*256)
im,b=mosaic('dem',14);a=np.asarray(im).astype(float);h=a[...,0]*256+a[...,1]+a[...,2]/256-32768
gx=np.linspace(b[0],b[2],NX)-.5;gy=np.linspace(b[1],b[3],NY)-.5;ix=gx.astype(int);iy=gy.astype(int);fx=(gx-ix)[None];fy=(gy-iy)[:,None]
H=(h[iy][:,ix]*(1-fx)+h[iy][:,ix+1]*fx)*(1-fy)+(h[iy+1][:,ix]*(1-fx)+h[iy+1][:,ix+1]*fx)*fy
sat,b=mosaic('img',15);sat=sat.crop(tuple(round(v) for v in b))
Hs=H.copy()
for _ in range(4): p=np.pad(Hs,1,mode='edge');Hs=(Hs+p[:-2,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+p[1:-1,2:])/5
dy,dx=np.gradient(Hs,C);slope=np.degrees(np.arctan(np.hypot(dx,dy)));ax,ay=-dx,dy;aspect=np.degrees(np.arctan2(ax,ay))%360
lumw=[.3,.59,.11];tree=np.clip((95-np.asarray(sat.filter(ImageFilter.GaussianBlur(1.2))).astype(float)@lumw)/45,0,1)*.92
treeG=np.asarray(Image.fromarray((tree*255).astype('u1')).resize((NX,NY),Image.BOX)).astype(float)/255
px=lambda lon,lat:((lon-W)/(E-W)*(NX-1),(N-lat)/(N-S)*(NY-1))
D=json.load(open(osm))['elements'];geo=lambda e:[[px(q['lon'],q['lat']) for q in g] for g in ([e['geometry']] if 'geometry' in e else [m['geometry'] for m in e.get('members',[]) if m.get('geometry') and m.get('role')!='inner']) if len(g)>1]
# Resort boundary: join the outer pieces into rings
near=lambda p,q:math.dist(p,q)<1.5
def inside(names):
    seg=[g for e in D if e['tags'].get('landuse')=='winter_sports' and names(e['tags'].get('name')) for g in geo(e)];im=Image.new('1',(NX,NY));dr=ImageDraw.Draw(im)
    while seg:
        r=seg.pop()
        while not near(r[0],r[-1]):
            k=next((i for i,g in enumerate(seg) if near(g[0],r[-1]) or near(g[-1],r[-1])),None)
            if k is None: break
            g=seg.pop(k);r=r+(g if near(g[0],r[-1]) else g[::-1])
        dr.polygon(r,fill=1)
    return im
B=np.asarray(inside(lambda n:n==K['resort']));bound=inside(lambda n:True);A=np.asarray(bound)   # A also has neighbouring resorts;print(mid,'grid',NX,NY,'height',round(H.min()),round(H.max()),'resort share',round(B.mean(),2))
lifts=[dict(name=e['tags']['name'],pts=[[round(v,1) for v in p] for p in geo(e)[0]]) for e in D if e['tags'].get('aerialway') and e['tags'].get('name') and geo(e) and e['tags']['aerialway'] not in('pylon','station','magic_carpet','zip_line')]
lifts=[l for l in lifts if B[int(np.clip(np.mean([p[1] for p in l['pts']]),0,NY-1)),int(np.clip(np.mean([p[0] for p in l['pts']]),0,NX-1))]]
SKIP=re.compile(r'travers|road|\bexit\b|cut ?off|access|\btrail\b|connector|return|ski ?way|carpet|skin track',re.I);HARD=dict(novice=0,easy=0,intermediate=1,advanced=2,expert=3,extreme=3,freeride=3);G=defaultdict(lambda:dict(line=[],area=[],hard=[],groom=[]));OUT=defaultdict(list)
def seglen(g): return sum(math.dist(a,b) for a,b in zip(g,g[1:]))
def nearlift(x,y): return min(lifts,key=lambda l:min(math.hypot(x-(a[0]+(c[0]-a[0])*t/8),y-(a[1]+(c[1]-a[1])*t/8)) for a,c in zip(l['pts'],l['pts'][1:]) for t in range(9)))['name']
LV=['easy','intermediate','advanced','expert'];lost=0
for e in D:
    t=e['tags']
    if t.get('piste:type')!='downhill': continue
    for g in geo(e):
        m=g[len(g)//2];x,y=int(m[0]),int(m[1])
        if not(0<=x<NX and 0<=y<NY): continue
        n=t.get('name') or t.get('piste:name');hd=HARD.get(t.get('piste:difficulty'),1);un=not n
        if not B[y,x]:
            if n and hd>=2 and not A[y,x] and not SKIP.search(n) and seglen(g)*C>150: OUT[n].append(g)   # a named line outside the ropes
            else: lost+=1
            continue
        if n and SKIP.search(n): continue
        if un:
            if mid!='alpine': continue   # only Alpine has too few names to skip the rest
            n=f'{nearlift(*m)} area, {LV[hd]}'
        q=G[n];q['un']=un;area=t.get('area')=='yes' or e['type']=='relation';q['area' if area else 'line'].append(g);q['hard'].append((seglen(g),hd))
        gr=t.get('piste:grooming');q['groom'].append((seglen(g),None if gr is None else gr.startswith('classic')))
M=np.zeros((NY,NX),'u1');R=[];D16=['N','NNE','NE','ENE','E','ESE','SE','SSE','S','SSW','SW','WSW','W','WNW','NW','NNW']
def look(ys,xs,az,far):
    t=math.radians(az);b=np.full(len(ys),-90.);d=2
    while d*C<far:
        yy=np.round(ys-math.cos(t)*d).astype(int);xx=np.round(xs+math.sin(t)*d).astype(int);ok=(yy>=0)&(yy<NY)&(xx>=0)&(xx<NX);yy,xx=yy.clip(0,NY-1),xx.clip(0,NX-1)
        b=np.where(ok,np.maximum(b,np.degrees(np.arctan((H[yy,xx]-H[ys,xs])/(d*C)))),b);d=max(d+1,int(d*1.05))
    return b
shapes=[]
for n,q in G.items():
    im=Image.new('1',(NX,NY));d=ImageDraw.Draw(im)
    for g in q['area']: d.polygon(g,fill=1)
    for g in q['line']: d.line(g,fill=1,width=5,joint='curve')
    hd=max(set(k for _,k in q['hard']),key=lambda k:sum(l for l,x in q['hard'] if x==k));known=[(l,x) for l,x in q['groom'] if x is not None]
    groomed=(sum(l for l,x in known if x)>=sum(l for l,x in known)/2) if known else hd<=1
    shapes.append((n,np.asarray(im),dict(kind='run',hard=hd,groomed=bool(groomed),guess=not known,unnamed=q['un'])))
for n,L in OUT.items():
    im=Image.new('1',(NX,NY));d=ImageDraw.Draw(im)
    for g in L: d.line(g,fill=1,width=9,joint='curve')
    shapes.append((n,np.asarray(im)&~A,dict(kind='outside',named=True)))
print('  named outside:',list(OUT))
# Outside the ropes: the steep ground around each named peak, one shape for each side
YY,XX=np.mgrid[:NY,:NX];free=~np.asarray(bound.convert('L').filter(ImageFilter.MaxFilter(5))).astype(bool);side=['north','northeast','east','southeast','south','southwest','west','northwest'];P=[(n,*px(a,c)) for n,a,c in K['peaks']];own=np.argmin([np.hypot(XX-x,YY-y) for _,x,y in P],0)
def label(m):
    """Largest joined piece of a mask."""
    m=m.copy();best=None
    while m.any():
        s=np.zeros_like(m);y,x=np.argwhere(m)[0];stack=[(y,x)];s[y,x]=1;m[y,x]=0;c=0
        while stack:
            y,x=stack.pop();c+=1
            for v,u in((y+1,x),(y-1,x),(y,x+1),(y,x-1)):
                if 0<=v<NY and 0<=u<NX and m[v,u]: m[v,u]=0;s[v,u]=1;stack.append((v,u))
        if best is None or c>best[0]: best=(c,s)
    return best or (0,m)
for i,(n,x,y) in enumerate(P):
    top=H[max(0,int(y)-6):int(y)+7,max(0,int(x)-6):int(x)+7].max();r=np.hypot(XX-x,YY-y)*C
    for k in range(8):
        m=free&(own==i)&(r<950)&(slope>20)&(slope<55)&(np.abs((aspect-k*45+180)%360-180)<=22.5)&(H>top-420)&(np.abs((np.degrees(np.arctan2(XX-x,y-YY))-k*45+180)%360-180)<60)
        im=Image.fromarray((m*255).astype('u1')).filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3));c,m=label((np.asarray(im)>0)&free)
        if c*C*C>35000: shapes.append((f'{n}, {side[k]} side',m,dict(kind='outside')))
for i,(n,m,_) in enumerate(sorted(shapes,key=lambda s:-s[1].sum())):   # small shapes stay visible on top
    j=next(k for k,s in enumerate(shapes) if s[0]==n);M[m&True]=j+1
if len(shapes)>250: raise SystemExit('Too many shapes')
for i,(n,_,info) in enumerate(shapes):
    ys,xs=np.nonzero(M==i+1)
    if len(ys)<12: M[M==i+1]=0;continue
    hh=H[ys,xs];mean=math.degrees(math.atan2(ax[ys,xs].mean(),ay[ys,xs].mean()))%360;sl=slope[ys,xs];cy,cx=ys.mean(),xs.mean();k=np.argmin((xs-cx)**2+(ys-cy)**2);cx,cy=int(xs[k]),int(ys[k]);cut=hh.max()-(hh.max()-hh.min())/3
    s=dict(id=i+1,name=n,lat=round(N-cy/(NY-1)*(N-S),5),lon=round(W+cx/(NX-1)*(E-W),5),px=[cx,cy],top=round(hh.max()*3.28084),bottom=round(hh.min()*3.28084),mid=round(float(np.median(hh))),aspect=round(mean),dir=D16[round(mean/22.5)%16],slope=round(float(np.median(sl))),steep=round(float(np.percentile(sl,90))),trees=round(float(treeG[ys,xs].mean())*100),steepShare=round(float(((sl>=30)&(sl<=50)).mean())*100),zone=K['zone'],**info)
    if info['kind']=='run': s['group']=nearlift(cx,cy)
    else: s['group']='Outside the ropes'
    for key,m in(('topPart',hh>=cut),('lowPart',hh<cut)):
        if m.sum()<4: m=np.ones(len(ys),bool)
        y,x=ys[m],xs[m];q=max(1,len(y)//120);y,x=y[::q],x[::q]
        s[key]=dict(mid=round(float(H[y,x].mean())),aspect=round(math.degrees(math.atan2(ax[y,x].mean(),ay[y,x].mean()))%360),slope=round(float(np.median(slope[y,x]))),shelter=[round(float(look(y,x,j*22.5,300).mean()),1) for j in range(16)],ridge=[round(float(np.median(look(y,x,j*10,5000))),1) for j in range(36)])
    R.append(s)
json.dump(R,open(out+'/slopes.json','w'),separators=(',',':'))
base=math.floor(H.min()/50)*50-50;q=np.round((H-base)*10).astype('<u2')
json.dump(dict(w=NX,h=NY,base=base,step=.1,west=W,east=E,south=S,north=N,cell=C,lifts=lifts,heights=base64.b64encode(q.tobytes()).decode(),slopes=base64.b64encode(M.tobytes()).decode()),open(out+'/terrain.json','w'),separators=(',',':'))
full=np.asarray(sat).astype(float);l=(full@lumw)[...,None];t=tree[...,None];g=Image.fromarray(np.clip(full@lumw,0,255).astype('u1'));loc=np.asarray(g.filter(ImageFilter.GaussianBlur(7))).astype(float)[...,None];c=np.clip((l+14)/(loc+14),.45,1.9)
snow=np.array([238,243,249])*(.9+.1*np.clip(l/170,0,1));forest=np.array([104,121,126])*(.25+.75*c)
Image.fromarray(np.clip(snow*(1-t)+forest*t,0,255).astype('u1')).save(out+'/winter.jpg',quality=82);sat.save(out+'/summer.jpg',quality=78)
runs=[s for s in R if s['kind']=='run'];o=[s for s in R if s['kind']!='run'];print(mid,'runs',len(runs),'groomed',sum(s['groomed'] for s in runs),'guessed',sum(s['guess'] for s in runs),'outside',len(o),'not in resort',lost,'lifts',len(lifts),'pic',sat.size)
print('  outside:',[(s['name'],s['slope'],s['steep'],s['top']) for s in o]);print('  runs:',[s['name'] for s in runs][:200])
