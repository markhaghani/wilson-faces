import math,numpy as np
from PIL import Image
W,E,So,N=-111.045,-110.86,43.455,43.565
NX,NY=1148,940
def m(lon,lat,z):
    n=2**z*256; return (lon+180)/360*n,(1-np.arcsinh(np.tan(np.radians(lat)))/math.pi)/2*n
def mosaic(kind,z):
    x0,y0=m(W,N,z);x1,y1=m(E,So,z);tx,ty=int(x0//256),int(y0//256);nx=int(x1//256)-tx+1;ny=int(y1//256)-ty+1
    im=Image.new('RGB',(nx*256,ny*256))
    for i in range(nx):
        for j in range(ny): im.paste(Image.open(f'tiles/{kind}_{z}_{tx+i}_{ty+j}').convert('RGB'),(i*256,j*256))
    return im,(x0-tx*256,y0-ty*256,x1-tx*256,y1-ty*256)
im,b=mosaic('dem',14)
a=np.asarray(im).astype(float);h=a[...,0]*256+a[...,1]+a[...,2]/256-32768
gx=np.linspace(b[0],b[2],NX)-.5;gy=np.linspace(b[1],b[3],NY)-.5
ix=gx.astype(int);iy=gy.astype(int);fx=(gx-ix)[None];fy=(gy-iy)[:,None]
H=(h[iy][:,ix]*(1-fx)+h[iy][:,ix+1]*fx)*(1-fy)+(h[iy+1][:,ix]*(1-fx)+h[iy+1][:,ix+1]*fx)*fy
np.save('H.npy',H.astype('f4'))
im,b=mosaic('img',15); im=im.crop(tuple(round(v) for v in b)); print('img',im.size); im.save('sat.png'); im.resize((1000,int(1000*im.size[1]/im.size[0]))).save('sat_s.jpg')
print('H',H.min(),H.max(),'cell m',(E-W)*111320*math.cos(math.radians(43.51))/NX,(N-So)*111132/NY)
for n,la,lo in(('glory',43.5069,-110.9499),('pass',43.4975,-110.9553),('taylor',43.5310,-110.9808)): 
    print(n,H[int((N-la)/(N-So)*NY),int((lo-W)/(E-W)*NX)])
