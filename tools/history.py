"""Add the newest scores of one mountain to the history database. Running it twice changes nothing.
Wilson Faces saves every update. A resort has many more runs, so it saves one update a day, the first after 5 am.
Run: python3 tools/history.py jackson-hole"""
import sys,json,sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
mid=sys.argv[1];folder=f'site/m/{mid}';C=json.load(open(folder+'/conditions.json'));S=json.load(open(folder+'/slopes.json'))
D=sqlite3.connect(sys.argv[2] if len(sys.argv)>2 else 'data/history.sqlite')
old=D.execute("SELECT 1 FROM sqlite_master WHERE name='updates'").fetchone() and 'mountain' not in [r[1] for r in D.execute('PRAGMA table_info(updates)')]
if old:   # the first version had only Wilson Faces
    D.executescript("""BEGIN;DROP VIEW history;ALTER TABLE slopes RENAME TO s0;ALTER TABLE updates RENAME TO u0;ALTER TABLE scores RENAME TO c0;ALTER TABLE days RENAME TO d0;COMMIT;""")
for c in('surface TEXT','best_hour INTEGER'):   # added when the score changed from powder to quality. Older rows have no value.
    t=[r[1] for r in D.execute('PRAGMA table_info(scores)')]
    if t and c.split()[0] not in t: D.execute('ALTER TABLE scores ADD COLUMN '+c)
D.executescript("""
CREATE TABLE IF NOT EXISTS slopes(id INTEGER PRIMARY KEY,mountain TEXT NOT NULL,name TEXT NOT NULL,kind TEXT NOT NULL,UNIQUE(mountain,name));  -- kind: backcountry, outside, groomed or ungroomed
CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY,mountain TEXT NOT NULL,updated TEXT NOT NULL,UNIQUE(mountain,updated));  -- UTC
-- One row for each update, slope and day shown. lead: 0 is the day of the update, 1 to 3 are forecasts.
CREATE TABLE IF NOT EXISTS scores(
  update_id INTEGER NOT NULL REFERENCES updates(id),slope_id INTEGER NOT NULL REFERENCES slopes(id),lead INTEGER NOT NULL,
  score INTEGER,top INTEGER,low INTEGER,soft_in REAL,packed_top_pct INTEGER,packed_low_pct INTEGER,
  new24_in REAL,new72_in REAL,max_temp_f INTEGER,max_gust_mph INTEGER,
  avalanche INTEGER,avalanche_official INTEGER,danger_level INTEGER,   -- empty for runs inside a resort
  surface TEXT,best_hour INTEGER,   -- kind of snow, and the local hour of the score. No hour: the time of the update.
  PRIMARY KEY(update_id,slope_id,lead)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS days(update_id INTEGER NOT NULL REFERENCES updates(id),lead INTEGER NOT NULL,valid_at TEXT NOT NULL,wind_from_deg INTEGER,PRIMARY KEY(update_id,lead)) WITHOUT ROWID;  -- valid_at: local time
CREATE TABLE IF NOT EXISTS stations(date TEXT NOT NULL,station TEXT NOT NULL,depth_in REAL,water_in REAL,PRIMARY KEY(date,station)) WITHOUT ROWID;  -- measured
DROP VIEW IF EXISTS history;
CREATE VIEW history AS
  SELECT u.mountain,u.updated,d.valid_at,s.lead,p.name AS slope,p.kind,s.score,s.top,s.low,s.soft_in,s.packed_top_pct,s.packed_low_pct,s.new24_in,s.new72_in,s.max_temp_f,s.max_gust_mph,s.avalanche,s.avalanche_official,s.danger_level,s.surface,s.best_hour
  FROM scores s JOIN updates u ON u.id=s.update_id JOIN days d ON d.update_id=s.update_id AND d.lead=s.lead JOIN slopes p ON p.id=s.slope_id;
""")
if old:
    with D:
        D.execute("INSERT INTO slopes SELECT id,'wilson-faces',name,'backcountry' FROM s0");D.execute("INSERT INTO updates SELECT id,'wilson-faces',updated FROM u0")
        D.execute('INSERT INTO scores SELECT * FROM c0');D.execute('INSERT INTO days SELECT * FROM d0')
        n=[D.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in('c0','scores')];assert n[0]==n[1],n
        for t in('c0','d0','u0','s0'): D.execute('DROP TABLE '+t)
    print('Moved the old history:',n[0],'rows')
at=datetime.fromisoformat(C['updated']);when=at.strftime('%Y-%m-%dT%H:%MZ');tz=ZoneInfo(C['mountain']['tz']);local=at.astimezone(tz)
resort=any(s.get('kind')=='run' for s in S);skip=None
if D.execute('SELECT 1 FROM updates WHERE mountain=? AND updated=?',(mid,when)).fetchone(): skip='already saved'
elif resort:
    last=D.execute('SELECT max(updated) FROM updates WHERE mountain=?',(mid,)).fetchone()[0]
    if last and datetime.fromisoformat(last).astimezone(tz).date()==local.date(): skip='today is already saved'
    elif last and local.hour<5: skip='before 5 am'
with D:   # all or nothing
    if skip: print(mid,skip)
    else:
        kind=lambda s:{'run':'groomed' if s.get('groomed') else 'ungroomed','outside':'outside'}.get(s.get('kind'),'backcountry')
        D.executemany('INSERT INTO slopes(mountain,name,kind) VALUES(?,?,?) ON CONFLICT(mountain,name) DO UPDATE SET kind=excluded.kind WHERE kind<>excluded.kind',[(mid,s['name'],kind(s)) for s in S])
        ids=dict(D.execute('SELECT name,id FROM slopes WHERE mountain=?',(mid,)));key={str(s['id']):ids[s['name']] for s in S}
        u=D.execute('INSERT INTO updates(mountain,updated) VALUES(?,?)',(mid,when)).lastrowid
        D.executemany('INSERT INTO days VALUES(?,?,?,?)',[(u,i,t,w) for i,(t,w) in enumerate(zip(C['days'],C['windFrom']))])
        g=lambda x:x['danger'] or dict(score=None,official=None)
        rows=[(u,key[k],i,x['score'],x['top'],x['low'],x['fresh'],x['packedTop'],x['packedLow'],x['new24'],x['new72'],x['tmax'],x['gust'],g(x)['score'],g(x)['official'],(x['avalanche'] or {}).get('level'),x['surface'],x['at']) for k,v in C['slopes'].items() for i,x in enumerate(v['days'])]
        D.executemany(f"INSERT INTO scores VALUES({','.join('?'*18)})",rows);print(mid,'saved',when,len(rows),'rows')
    for q in C['stations']:
        w=dict(q['water'])
        # The station can correct a value later, so keep the newest one and never replace it with a blank
        D.executemany('INSERT INTO stations VALUES(?,?,?,?) ON CONFLICT DO UPDATE SET depth_in=coalesce(excluded.depth_in,depth_in),water_in=coalesce(excluded.water_in,water_in)',[(d,q['name'],v,w.get(d)) for d,v in q['depth']])
D.close()
