"""Get the live feeds and write conditions.json with a score for each slope or run and each day.
Run: python3 tools/refresh.py jackson-hole"""
import sys,json,math,urllib.request,re,html,time
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
MID=sys.argv[1]; K=json.load(open('mountains.json'))[MID]; out='site/m/'+MID; TZ=ZoneInfo(K['tz']); now=datetime.now(TZ).replace(tzinfo=None)
S=json.load(open(out+'/slopes.json'))
def get(u):
    for wait in(5,20,65,0):   # a shared address can hit the per-minute limit
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'snow-map'}),timeout=30))
        except Exception as e: err=e; time.sleep(wait)
    raise SystemExit(f'Feed failed: {u.split("?")[0]}: {err}')
# Resort runs are close together, so runs in the same 1 km square and 100 m of height share one weather point
pts={}
for s in S:
    s['wx']=k=(round(s['lat'],2),round(s['lon'],2),round(s['mid']/100)*100) if 'resort' in K else (s['lat'],s['lon'],s['mid']); pts.setdefault(k,len(pts))
j=lambda i:','.join(str(k[i]) for k in pts)
OM=f'https://api.open-meteo.com/v1/forecast?latitude={j(0)}&longitude={j(1)}&elevation={j(2)}&hourly=temperature_2m,snowfall,wind_speed_10m,wind_direction_10m,wind_gusts_10m,direct_normal_irradiance&past_days=7&forecast_days=5&timezone={K["tz"].replace("/","%2F")}&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch'
AV='https://api.avalanche.org/v2/public/product'
a=(now-timedelta(days=2)).strftime('%Y-%m-%d');b=(now+timedelta(days=1)).strftime('%Y-%m-%d')
SN=f'https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/data?stationTriplets={",".join(K["stations"])}&elements=SNWD,WTEQ&duration=DAILY&beginDate={(now-timedelta(days=9)):%Y-%m-%d}&endDate={now:%Y-%m-%d}'
with ThreadPoolExecutor(3) as p: wx,plist,sno=p.map(get,[OM,f'{AV}s?avalanche_center_id={K["center"]}&date_start={a}&date_end={b}',SN])
def latest(kind,zone):
    c=[q for q in plist if q['product_type']==kind and q['status']=='published' and any(z['name']==zone for z in q['forecast_zone'])]
    return get(f"{AV}/{max(c,key=lambda q:q['published_time'])['id']}") if c else None
utc=lambda t:datetime.fromisoformat(t).astimezone(TZ).replace(tzinfo=None)
zones={}
for z in {s['zone'] for s in S}:
    f=latest('forecast',z)
    if f: zones[z]=dict(published=utc(f['published_time']).isoformat(),url=f['forecast_zone'][0]['url'],danger=f['danger'],problems=[dict(name=q['name'],likelihood=q['likelihood'],size=q['size'],location=q['location']) for q in f['forecast_avalanche_problems']])
# Forecaster weather table: snowfall in inches at the study plots
plots=[];w=latest('weather','Tetons') if K['zone']=='Tetons' else None
if w:
    for t in w['weather_data']:
        if t.get('zone_name')!='Tetons': continue
        for row,cells in zip(t['rows'],t['data']):
            v=[html.unescape(str(c['value'])) for c in cells]
            if len(v)==4 and all(re.match(r'[\d.]+ ?/',x) for x in v): plots.append(dict(name=row['heading'],inches=[float(x.split('/')[0]) for x in v],columns=[c['heading'] for c in t['columns'][0]]))
D8=['north','northeast','east','southeast','south','southwest','west','northwest']
BANDS=[b[:3] for b in K['bands']]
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
def part(s,H,T,k):
    """Step through each hour up to T for the top third or the lower two thirds.
    soft: snow that is still light. packed: snow that the wind dropped here, which is dense."""
    pt=s[k]; soft=packed=wind=sunh=melt=load=0; open_=1-.6*s['trees']/100; dt=(s['wx'][2]-pt['mid'])*3.28084*3.5/1000; used=0; busy=(1/14 if s['hard']==3 else 1/9) if s.get('kind')=='run' else 0
    for i,ts in enumerate(H['time']):
        t=datetime.fromisoformat(ts)
        if t>=T: break
        if any(H[c][i] is None for c in('temperature_2m','snowfall','wind_gusts_10m','wind_direction_10m')): continue
        ta,sn,g,wd=H['temperature_2m'][i]+dt,H['snowfall'][i],H['wind_gusts_10m'][i],H['wind_direction_10m'][i]
        age=(T-t).total_seconds()/3600
        r=1/12 if ta>32 else 1/40 if ta>26 else 1/110
        cover=math.exp(-sn/3); wind*=cover; sunh*=cover; melt*=cover
        soft*=math.exp(-r); used*=math.exp(-r)
        if busy and 9<=t.hour<16: gone=soft*(1-math.exp(-busy)); soft-=gone; used+=gone   # skiers track it out while lifts run
        soft+=sn; packed*=math.exp(-r/2)*cover
        q=max(0,min(.05,.0015*(g-20))); sx=pt['shelter'][round(wd/22.5)%16]; ex=max(-1,min(.6,(sx-9)/12))*open_
        lee=max(0,ex)*TOP[k]; bare=max(0,-ex)
        moved=soft*q*lee; packed+=moved; load+=moved if age<=72 else 0
        soft-=soft*q*min(1,bare+.5*lee+.15*open_)          # wind removes it or presses it
        wind+=q*(1.6*bare+1.6*lee+.5*open_)
        sunh+=(H['direct_normal_irradiance'][i] or 0)*sun(t+timedelta(minutes=30),s,pt)*open_*max(.15,min(1,ta/28))/1000
        melt+=max(0,ta-31)/24
    p=dict(fresh=45*(1-math.exp(-soft/5)),cold=15*math.exp(-melt*1.2),sun=20*math.exp(-sunh*.8),wind=20*math.exp(-wind*2.2))
    return dict(score=sum(p.values()),parts=p,soft=soft,packed=packed,load=load,used=used)
def groomed(s,H,T,k):
    """A groomed run at one time. Machines reset the surface each night, so firm snow, refreezing and wind matter most."""
    pt=s[k]; hard=melt=0; open_=1-.6*s['trees']/100; dt=(s['wx'][2]-pt['mid'])*3.28084*3.5/1000; new=gust=0; ta=25
    for i,ts in enumerate(H['time']):
        t=datetime.fromisoformat(ts)
        if t>=T: break
        if any(H[c][i] is None for c in('temperature_2m','snowfall','wind_gusts_10m')): continue
        ta,sn=H['temperature_2m'][i]+dt,H['snowfall'][i]; age=(T-t).total_seconds()/3600; cover=math.exp(-sn/2)
        hard=hard*cover+1/24; melt=melt*cover+max(0,ta-32)/24+(H['direct_normal_irradiance'][i] or 0)*sun(t+timedelta(minutes=30),s,pt)*max(0,min(1,(ta-26)/8))/4000
        if t.hour==2: melt*=.7   # the night groom breaks up part of the crust
        if age<=24: new+=sn
        if age<=6: gust=max(gust,H['wind_gusts_10m'][i])
    icy=melt*max(0,min(1,(33-ta)/5))
    # The parts add up to 85, so soft ungroomed snow wins on a powder day
    p=dict(surface=40*math.exp(-.05*hard-.5*icy),fresh=20*(.2+.8*(1-math.exp(-new/3))),wind=12*math.exp(-max(0,gust-20)/25*open_),temp=13*max(0,min(1,(ta+15)/25,(44-ta)/12)))
    return dict(score=sum(p.values()),parts=p,soft=new,packed=0,load=0,used=0,icy=icy,hard=hard)
def run(s,H,T):
    """One slope at one time. The slope score is one third top and two thirds lower part."""
    f=groomed if s.get('groomed') else part; a,b=f(s,H,T,'topPart'),f(s,H,T,'lowPart'); mix=lambda f:f(a)/3+f(b)*2/3
    past=lambda n:[i for i,t in enumerate(H['time']) if 0<(T-datetime.fromisoformat(t)).total_seconds()/3600<=n]
    L=lambda c,n:[H[c][i] for i in past(n) if H[c][i] is not None]
    pk=lambda x:round(100*x['packed']/max(.1,x['packed']+x['soft']))
    return dict(score=round(mix(lambda x:x['score'])),top=round(a['score']),low=round(b['score']),parts={k:round(mix(lambda x:x['parts'][k]),1) for k in a['parts']},topParts={k:round(v,1) for k,v in a['parts'].items()},lowParts={k:round(v,1) for k,v in b['parts'].items()},
        fresh=round(mix(lambda x:x['soft']),1),**(dict(used=round(mix(lambda x:x['used']),1)) if s.get('kind')=='run' and not s['groomed'] else dict(icy=round(mix(lambda x:x['icy']),2),dry=round(mix(lambda x:x['hard']),1)) if s.get('groomed') else {}),packedTop=pk(a),packedLow=pk(b),load=round(max(a['load'],b['load']),2),new24=round(sum(L('snowfall',24)),1),new72=round(sum(L('snowfall',72)),1),tmax=round(max(L('temperature_2m',24))),gust=round(max(L('wind_gusts_10m',24))))
def avy(s,d):
    z=zones.get(s['zone'])
    if not z: return None
    # The rating is for the day after publication, so do not carry an old forecast forward
    lag=(now.date()-datetime.fromisoformat(z['published']).date()).days; key={0:'current',1:'tomorrow'}.get(d+lag)
    r=next((x for x in z['danger'] if x['valid_day']==key),None)
    if not r: return None
    bands=[n for n,lo,hi in BANDS if s['top']>lo and s['bottom']<hi]; lv=[(r.get(n) or 0,n) for n in bands]; m=max(lv)
    if m[0]<1: return None
    asp=D8[round(s['aspect']/45)%8]
    pr=[dict(name=q['name'],likelihood=q['likelihood'],bands=[n for n in bands if f'{asp} {n}' in q['location']]) for q in z['problems']] if d+lag==0 else []
    return dict(level=m[0],band=m[1],problems=[q for q in pr if q['bands']])
CLASS={1:(10,34),2:(35,59),3:(60,79),4:(80,94),5:(95,100)}
LIKE={'unlikely':2,'possible':5,'likely':8,'very likely':10,'almost certain':10}
def danger(s,x,a):
    """Avalanche score, 0 to 100. The official rating sets the range. The slope sets the place in the range.
    With no official rating it starts at Moderate or the last known rating, and new snow can only raise it."""
    why=[]
    def add(n,t):
        if round(n)>0: why.append([t,round(n)])
    if a: lo,hi=CLASS[a['level']]
    else:
        last=max([v for z in [zones.get(s['zone'])] if z for r in z['danger'] for v in(r.get('upper') or 0,)]+[2]); lo,hi=CLASS[min(4,max(2,last))][0],94
    k=s['steep']; add(8 if k>=35 else 5 if k>=30 else 2 if k>=27 else 0,f'Steep parts reach {k}°'); add(min(4,s['steepShare']/20),f"{s['steepShare']}% of the slope is 30° to 50°")
    for q in (a['problems'] if a else []): add(LIKE.get(q['likelihood'],5),f"{q['name']}: {q['likelihood']} on this aspect")
    add(min(8,x['load']*4),'Wind put snow here in the past 3 days')
    if not a: add(min(30,x['new72']*2.5),f"{x['new72']} in of new snow in 3 days")
    add(5 if x['tmax']>32 else 0,'Air above freezing')
    return dict(score=round(min(hi,lo+sum(n for _,n in why))),base=lo,official=bool(a),why=why)
days=[(now if d==0 else (now+timedelta(days=d)).replace(hour=10,minute=0,second=0,microsecond=0)) for d in range(4)]
def day(s,H,T,d):
    x=run(s,H,T);inside=s.get('kind')=='run';a=None if inside else avy(s,d);pm=T.replace(hour=15,minute=0,second=0,microsecond=0)
    return dict(x,avalanche=a,danger=None if inside else danger(s,x,a),sunlight=sunday(s,H,T),pm=run(s,H,pm)['score'] if pm>T else None)
res={}
wx=wx if isinstance(wx,list) else [wx]
for s in S:
    H=wx[pts[s['wx']]]['hourly']; daily={}
    for t,sn,g in zip(H['time'],H['snowfall'],H['wind_gusts_10m']):
        q=daily.setdefault(t[:10],[0,0]); q[0]+=sn or 0; q[1]=max(q[1],g or 0)
    lim=days[-1].strftime('%Y-%m-%d')
    res[s['id']]=dict(days=[day(s,H,T,d) for d,T in enumerate(days)],daily=[[k,round(v[0],1),round(v[1])] for k,v in daily.items() if k<=lim])
H=wx[0]['hourly'];wind=[]
for T in days:
    v=[(H['wind_speed_10m'][i],math.radians(H['wind_direction_10m'][i])) for i,t in enumerate(H['time']) if 0<=(T-datetime.fromisoformat(t)).total_seconds()/3600<24]
    wind.append(round(math.degrees(math.atan2(sum(a*math.sin(r) for a,r in v),sum(a*math.cos(r) for a,r in v)))%360))
st=[]
for q in sorted(sno,key=lambda q:list(K['stations']).index(q['stationTriplet'])):
    e={d['stationElement']['elementCode']:d['values'] for d in q['data']}; st.append(dict(id=q['stationTriplet'],name=K['stations'][q['stationTriplet']][0],elev=K['stations'][q['stationTriplet']][1],depth=[[v['date'],v.get('value')] for v in e.get('SNWD',[])],water=[[v['date'],v.get('value')] for v in e.get('WTEQ',[])]))
keep={k:K[k] for k in('name','place','zone','link','bands','places','tz','report','peaks') if k in K}
json.dump(dict(mountain=keep,updated=datetime.now(timezone.utc).isoformat(timespec='minutes'),days=[t.isoformat(timespec='minutes') for t in days],windFrom=wind,zones=zones,plots=plots,stations=st,slopes=res),open(out+'/conditions.json','w'),separators=(',',':'))
nm={s['id']:s for s in S}
# The mountain menu needs only the best score of each day
p='site/m/index.json'
try: I=json.load(open(p))
except FileNotFoundError: I={}
I[MID]=dict(name=K['name'],updated=datetime.now(timezone.utc).isoformat(timespec='minutes'),best=[max(r['days'][d]['score'] for i,r in res.items() if nm[i].get('kind')!='outside') for d in range(4)])
json.dump({k:I[k] for k in json.load(open('mountains.json')) if k in I},open(p,'w'),separators=(',',':'))
for d in range(4): print(days[d].strftime('%a %d'),'wind',wind[d],' | '.join(f"{nm[i]['name']} {r['days'][d]['score']}" for i,r in sorted(res.items(),key=lambda kv:-kv[1]['days'][d]['score'])[:6]))
if '-v' in sys.argv:
    for s in S:
        r=res[s['id']]['days'];print(f"{s['name']:22}{s['dir']:4}",' '.join(f"{x['score']:3}({x['top']}/{x['low']}) av{x['danger']['score'] if x['danger'] else '-':>3}{'' if not x['danger'] or x['danger']['official'] else '*'}" for x in r),'packed top/low',r[0]['packedTop'],r[0]['packedLow'],'sun h',r[0]['sunlight']['hours'],r[0]['sunlight']['first'],'pm',r[3]['pm'])
