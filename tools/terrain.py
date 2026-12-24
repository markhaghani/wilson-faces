"""Add top/lower shape, wind shelter and ridge shade to slopes.json. Input: site/terrain.json and site/slopes.json.
Run once after the slope shapes change: python3 tools/terrain.py site   (needs numpy)"""
import sys,json,math,base64,numpy as np
out=sys.argv[1];T=json.load(open(out+'/terrain.json'));S=json.load(open(out+'/slopes.json'))
W,HH,C=T['w'],T['h'],T['cell']
H=T['base']+np.frombuffer(base64.b64decode(T['heights']),'<u2').reshape(HH,W)*T['step'];M=np.frombuffer(base64.b64decode(T['slopes']),'u1').reshape(HH,W)
Hs=H.copy()
for _ in range(3):
    p=np.pad(Hs,1,mode='edge');Hs=(Hs+p[:-2,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+p[1:-1,2:])/5
gy,gx=np.gradient(Hs,C);sl=np.degrees(np.arctan(np.hypot(gx,gy)))
def look(ys,xs,az,far):
    """Highest angle to the terrain in one direction, for each cell."""
    t=math.radians(az);b=np.full(len(ys),-90.);d=2
    while d*C<far:
        yy=np.round(ys-math.cos(t)*d).astype(int);xx=np.round(xs+math.sin(t)*d).astype(int);ok=(yy>=0)&(yy<HH)&(xx>=0)&(xx<W)
        yy,xx=yy.clip(0,HH-1),xx.clip(0,W-1);b=np.where(ok,np.maximum(b,np.degrees(np.arctan((H[yy,xx]-H[ys,xs])/(d*C)))),b);d=max(d+1,int(d*1.04))
    return b
for s in S:
    ys,xs=np.nonzero(M==s['id']);h=H[ys,xs];cut=h.max()-(h.max()-h.min())/3
    s['steepShare']=round(float(((sl[ys,xs]>=30)&(sl[ys,xs]<=50)).mean())*100)
    for k,m in(('topPart',h>=cut),('lowPart',h<cut)):
        y,x=ys[m],xs[m];n=max(1,len(y)//250);y,x=y[::n],x[::n];ax,ay=-gx[y,x].mean(),gy[y,x].mean()
        s[k]=dict(mid=round(float(H[y,x].mean())),aspect=round(math.degrees(math.atan2(ax,ay))%360),slope=round(float(np.median(sl[y,x]))),
            shelter=[round(float(look(y,x,i*22.5,300).mean()),1) for i in range(16)],ridge=[round(float(np.median(look(y,x,i*10,6000))),1) for i in range(36)])
json.dump(S,open(out+'/slopes.json','w'),indent=0)
for s in S:
    if s['id'] in(2,5,10,12,31,37):print(s['name'],s['steepShare'],s['trees'],{k:(s[k]['aspect'],s[k]['slope'],s[k]['mid'],'W shelter',s[k]['shelter'][12],'ridge E/S/W',s[k]['ridge'][9],s[k]['ridge'][18],s[k]['ridge'][27]) for k in('topPart','lowPart')})
