import math,urllib.request,os,time
from concurrent.futures import ThreadPoolExecutor
W,E,Sx,N=-111.045,-110.86,43.455,43.565
def t(lon,lat,z):
    n=2**z; return (lon+180)/360*n,(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n
J=[]
for kind,z in(('dem',14),('img',15)):
    x0,y0=t(W,N,z);x1,y1=t(E,Sx,z)
    for x in range(int(x0),int(x1)+1):
        for y in range(int(y0),int(y1)+1):
            u=f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png' if kind=='dem' else f'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}'
            J.append((u,f'tiles/{kind}_{z}_{x}_{y}'))
def g(j):
    u,p=j
    if os.path.exists(p): return 0
    for k in range(3):
        try:
            b=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'snow-map-build'}),timeout=20).read(); open(p,'wb').write(b); return 0
        except Exception as e: err=e; time.sleep(1)
    print('FAIL',u,err); return 1
s=time.time()
with ThreadPoolExecutor(8) as p: bad=sum(p.map(g,J))
print(len(J),'tiles, failed',bad,round(time.time()-s,1),'s')
