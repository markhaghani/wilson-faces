"""Score the snow quality of one slope at one time.
Good snow comes in four kinds: powder, chalk, corn and a fresh groom. Each part of a slope gets a score for each kind, and the best one counts.
The points are our own judgment. Test a change with: python3 tools/check.py"""
import math
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
TZ=ZoneInfo('America/Denver')   # refresh.py sets this for each mountain
def sunpos(t,s):
    """Sun direction as east, north, up. t is local standard clock time."""
    n=t.timetuple().tm_yday; dec=math.radians(-23.44*math.cos(2*math.pi*(n+10)/365)); la=math.radians(s['lat'])
    off=TZ.utcoffset(t).total_seconds()/3600; b=2*math.pi*(n-81)/364; eot=(9.87*math.sin(2*b)-7.53*math.cos(b)-1.5*math.sin(b))/60
    ha=math.radians(15*(t.hour+t.minute/60-off+s['lon']/15+eot-12))
    return -math.cos(dec)*math.sin(ha),math.cos(la)*math.sin(dec)-math.sin(la)*math.cos(dec)*math.cos(ha),math.sin(la)*math.sin(dec)+math.cos(la)*math.cos(dec)*math.cos(ha)
def sun(t,s,part):
    """How squarely the sun hits this part, 0 to 1. Zero when a ridge blocks it."""
    e,no,up=sunpos(t,s)
    if up<.02: return 0
    az=math.degrees(math.atan2(e,no))%360
    if math.degrees(math.asin(up))<part['ridge'][round(az/10)%36]: return 0
    sl,a=math.radians(part['slope']),math.radians(part['aspect'])
    return max(0,e*math.sin(sl)*math.sin(a)+no*math.sin(sl)*math.cos(a)+up*math.cos(sl))
def sunday(s,H,T):
    """Direct sun on the lower and larger part of the slope for one date."""
    d=T.replace(hour=0,minute=0,second=0,microsecond=0); lit=[d+timedelta(minutes=10*i) for i in range(144)]; v=[(t,sun(t,s,s['lowPart'])) for t in lit]; on=[t for t,x in v if x>0]
    sky={x:(i or 0) for x,i in zip(H['time'],H['direct_normal_irradiance'])}
    clear=[t for t in on if sky.get(t.strftime('%Y-%m-%dT%H:00'),0)>=120]
    return dict(hours=round(len(on)/6,1),first=on[0].strftime('%H:%M') if on else None,last=on[-1].strftime('%H:%M') if on else None,forecast=round(len(clear)/6,1),peak=round(max(x for _,x in v)*100))
TOP=dict(topPart=1.6,lowPart=.6)   # wind drops most of its snow just below the ridge
MAX=dict(powder=100,chalk=70,corn=85,groom=45)   # the most that each kind can score
clamp=lambda v,a=0,b=1:max(a,min(b,v))
def part(s,H,T,k):
    """Step through each hour up to T for the top third or the lower two thirds.
    soft: snow that is still light. packed: snow that the wind dropped here, which is dense."""
    pt=s[k]; soft=packed=wind=sunh=melt=load=used=0; heat=cycles=strip=0; ta=20
    open_=1-.6*s['trees']/100; dt=(s['wx'][2]-pt['mid'])*3.28084*3.5/1000; run_=s.get('kind')=='run'; groomed=bool(s.get('groomed'))
    busy=(1/6 if groomed else 1/14 if s['hard']==3 else 1/9) if run_ else 0
    for i,ts in enumerate(H['time']):
        t=datetime.fromisoformat(ts)
        if t>=T: break
        if any(H[c][i] is None for c in('temperature_2m','snowfall','wind_gusts_10m','wind_direction_10m')): continue
        ta,sn,g,wd=H['temperature_2m'][i]+dt,H['snowfall'][i],H['wind_gusts_10m'][i],H['wind_direction_10m'][i]; rain=(H['rain'][i] or 0) if ta>32 else 0
        age=(T-t).total_seconds()/3600
        r=1/12 if ta>32 else 1/40 if ta>26 else 1/110
        cover=math.exp(-sn/3); wind*=cover; sunh*=cover; melt*=cover; strip*=cover; cycles*=math.exp(-sn/2)
        soft*=math.exp(-r-4*rain); used*=math.exp(-r)
        if groomed and t.hour==2: soft*=.6   # the night groom presses the soft snow flat
        if busy and 9<=t.hour<16: gone=soft*(1-math.exp(-busy)); soft-=gone; used+=gone   # skiers track it out while lifts run
        soft+=sn; packed*=math.exp(-r/2)*cover
        q=clamp(.0015*(g-20),0,.05); sx=pt['shelter'][round(wd/22.5)%16]; ex=clamp((sx-9)/12,-1,.6)*open_
        lee=max(0,ex)*TOP[k]; bare=max(0,-ex)
        moved=soft*q*lee; packed+=moved; load+=moved if age<=72 else 0
        soft-=soft*q*min(1,bare+.5*lee+.15*open_)          # wind removes it or presses it
        wind+=q*(1.6*bare+1.6*lee+.5*open_); strip+=q*bare
        rad=(H['direct_normal_irradiance'][i] or 0)*sun(t+timedelta(minutes=30),s,pt)*open_/1000
        sunh+=rad*clamp(ta/28,.15); melt+=max(0,ta-31)/24+3*rain
        # Melt and freeze: heat softens the surface by day. A freezing night sets it again, and each cycle makes better corn.
        heat+=rad*clamp((ta-30)/8)+max(0,ta-34)*.012+rain
        if ta<32 and rad<.05:
            if heat>.4: cycles+=1
            heat=0
    P=dict(fresh=45*(1-math.exp(-soft/5)),cold=15*math.exp(-melt*1.2),sun=20*math.exp(-sunh*.8-melt*.6),wind=20*math.exp(-wind*2.2))
    # Chalk: old, dense snow that stayed cold and shaded on steep ground. Skiers or wind pack it. Wind-stripped ground is too hard.
    packs=0 if groomed or s.get('hard',3)<2 else 1 if run_ else .85*packed/max(.5,packed+soft)
    chalk=dict(cold=math.exp(-melt*2),shade=math.exp(-sunh*.45),steep=clamp((pt['slope']-16)/12),packed=packs*math.exp(-strip*1.5))
    # Corn: several melt and freeze days, then enough heat today to soften the top but not the whole layer
    corn=dict(cycles=min(1,cycles/3),timing=clamp(heat/.5) if heat<1.5 else clamp(1-(heat-1.5)/1.8,.1),bare=math.exp(-soft/2))
    hr=T.hour+T.minute/60; groom=dict(fresh=math.exp(-max(0,hr-9)/4) if hr<16 else 0,smooth=math.exp(-melt*.8),bare=math.exp(-soft/2)) if groomed else None
    W=dict(chalk=chalk,corn=corn,**(dict(groom=groom) if groom else {}))
    sc=dict(powder=sum(P.values()),**{n:MAX[n]*math.prod(w.values()) for n,w in W.items()}); by=max(sc,key=sc.get)
    # A plain name for the surface. When powder points win but little soft snow is left, say what is there.
    if by!='powder' and not(by=='corn' and sc[by]<30): kind={'groom':'groomed'}.get(by,by)
    elif soft>=3: kind='powder' if P['wind']>=8 else 'windblown'
    elif heat>1.5: kind='slush'
    elif cycles>=.5 or melt>.6: kind='wet' if ta>33 or heat>.4 else 'crust'
    elif soft>=1: kind='soft'
    elif sunh>2 and not run_: kind='crust'
    elif packed>soft: kind='wind-packed'
    else: kind='groomed' if groomed else 'firm' if run_ else 'settled'
    return dict(score=sc[by],by=by,surface=kind,kinds=sc,parts=P,why=W.get(by),soft=soft,packed=packed,load=load,used=used)
def run(s,H,T):
    """One slope at one time. The slope score is one third top and two thirds lower part. The lower part names the surface."""
    a,b=part(s,H,T,'topPart'),part(s,H,T,'lowPart'); mix=lambda f:f(a)/3+f(b)*2/3
    past=lambda n:[i for i,t in enumerate(H['time']) if 0<(T-datetime.fromisoformat(t)).total_seconds()/3600<=n]
    L=lambda c,n:[H[c][i] for i in past(n) if H[c][i] is not None]
    pk=lambda x:round(100*x['packed']/max(.1,x['packed']+x['soft']))
    return dict(score=round(mix(lambda x:x['score'])),top=round(a['score']),low=round(b['score']),surface=b['surface'],topSurface=a['surface'],by=b['by'],kinds={k:round(mix(lambda x:x['kinds'][k])) for k in b['kinds']},
        parts={k:round(mix(lambda x:x['parts'][k]),1) for k in a['parts']},**(dict(why={k:round(v,2) for k,v in b['why'].items()}) if b['why'] else {}),
        fresh=round(mix(lambda x:x['soft']),1),**(dict(used=round(mix(lambda x:x['used']),1)) if s.get('kind')=='run' else {}),packedTop=pk(a),packedLow=pk(b),load=round(max(a['load'],b['load']),2),new24=round(sum(L('snowfall',24)),1),new72=round(sum(L('snowfall',72)),1),tmax=round(max(L('temperature_2m',24))),gust=round(max(L('wind_gusts_10m',24))))
HOURS=(10,12,14)   # powder is best early. Corn needs the sun first, so look later too.
def best(s,H,T,today):
    """The best time of the day. Today starts from now. Returns the scores and the hour, or no hour for now."""
    ts=([T] if today else [])+[t for h in HOURS for t in[T.replace(hour=h,minute=0,second=0,microsecond=0)] if not today or t>T]
    r=[(run(s,H,t),t) for t in ts]; x,t=max(r,key=lambda v:v[0]['score'])
    if not today and x['score']<r[0][0]['score']+3: x,t=r[0]
    if today and x['score']<r[0][0]['score']+3: x,t=r[0]   # say "later" only when it matters
    return x,None if today and t==T else t.hour
