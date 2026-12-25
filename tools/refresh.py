"""Get the live feeds and write conditions.json with a score for each slope or run and each day.
Run: python3 tools/refresh.py jackson-hole"""
import sys,json,math,urllib.request,re,html,time
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
import score
from score import run,sunday,best
MID=sys.argv[1]; K=json.load(open('mountains.json'))[MID]; out='site/m/'+MID; TZ=ZoneInfo(K['tz']); score.TZ=TZ; now=datetime.now(TZ).replace(tzinfo=None)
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
OM=f'https://api.open-meteo.com/v1/forecast?latitude={j(0)}&longitude={j(1)}&elevation={j(2)}&hourly=temperature_2m,snowfall,rain,wind_speed_10m,wind_direction_10m,wind_gusts_10m,direct_normal_irradiance&past_days=7&forecast_days=5&timezone={K["tz"].replace("/","%2F")}&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch'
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
    x,at=best(s,H,T,d==0);inside=s.get('kind')=='run';a=None if inside else avy(s,d);pm=T.replace(hour=15,minute=0,second=0,microsecond=0)
    return dict(x,at=at,avalanche=a,danger=None if inside else danger(s,x,a),sunlight=sunday(s,H,T),pm=run(s,H,pm)['score'] if pm>T else None)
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
