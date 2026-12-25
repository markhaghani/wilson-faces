"""Check the scoring with made-up weather. Each case has a snow kind that must win, and the best aspect for it.
Run: python3 tools/check.py"""
import math
from datetime import datetime,timedelta
from score import run,best
def slope(aspect,deg=33,**k):
    p=dict(mid=2600,aspect=aspect,slope=deg,shelter=[12]*16,ridge=[0]*36)
    return dict(lat=43.6,lon=-110.87,trees=10,wx=(43.6,-110.87,2600),topPart=p,lowPart=p,kind='run',hard=3,groomed=False)|k
def weather(start,lo,hi,snow={},gust=10,sky=800,rain={}):
    t=[start+timedelta(hours=i) for i in range(24*8)]; d=[(x-start).days for x in t]
    return dict(time=[x.strftime('%Y-%m-%dT%H:00') for x in t],temperature_2m=[lo+(hi-lo)*max(0,math.sin((x.hour-7)/12*math.pi)) for x in t],snowfall=[snow.get(n,0)/24 for n in d],rain=[rain.get(n,0)/24 for n in d],
        wind_gusts_10m=[gust]*len(t),wind_direction_10m=[270]*len(t),wind_speed_10m=[gust/2]*len(t),direct_normal_irradiance=[sky if 7<=x.hour<18 else 0 for x in t])
N,E_,S_=0,90,180; jan,apr=datetime(2026,1,10),datetime(2026,4,10)
def at(w,s,start,h=10): return run(s,w,start+timedelta(days=7,hours=h))
def show(n,x): print(f"{n:34}{x['score']:4} {x['surface']:12}{x['kinds']}")
storm=weather(jan,8,20,{5:8,6:10},sky=100);dry=weather(jan,5,20);spring=weather(apr,24,48);warm=weather(apr,36,58);wet=weather(jan,28,38,{3:6},rain={6:.8},sky=0)
P,C=at(storm,slope(N),jan),at(dry,slope(N),jan);show('storm, north',P);show('January dry, north',C)
sun_=at(dry,slope(S_),jan);show('January dry, south',sun_);flat=at(dry,slope(N,15),jan);show('January dry, north, flat',flat)
B,bh=best(slope(S_),spring,apr+timedelta(days=7),False);show(f'spring, south, best at {bh}',B);early=at(spring,slope(S_),apr,7);show('spring, south, 7 am',early);nn=at(spring,slope(N),apr);show('spring, north, 10 am',nn)
no=at(warm,slope(S_),apr,14);show('no freeze at night, 2 pm',no);R=at(wet,slope(N),jan);show('rain on snow',R)
g=slope(N,18,groomed=True,hard=1);G=[at(dry,g,jan,h) for h in(9,10,14)];[show(f'January groomed, {h}',x) for h,x in zip((9,10,14),G)];GP=at(storm,g,jan);show('storm, groomed',GP)
assert P['surface']=='powder' and P['score']>C['score']; assert C['surface']=='chalk' and C['score']>=55; assert C['score']>sun_['score']+15 and C['score']>flat['score']+10
assert B['surface']=='corn' and B['score']>=65 and early['score']<B['score']-30; assert no['score']<B['score']-30; assert R['score']<30 and R['surface'] in('crust','wet')
assert G[0]['score']>G[1]['score']>G[2]['score'] and C['score']>G[0]['score'] and P['score']>GP['score']
print('All good')
