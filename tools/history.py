"""Add one conditions.json to the history database. Running it twice on the same file changes nothing.
Run: python3 tools/history.py site/conditions.json site/slopes.json data/history.sqlite"""
import sys,json,sqlite3
from datetime import datetime
cond,slopes,db=sys.argv[1:4]
C=json.load(sys.stdin if cond=='-' else open(cond));S=json.load(open(slopes))
D=sqlite3.connect(db)
D.executescript("""
CREATE TABLE IF NOT EXISTS slopes(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY,updated TEXT NOT NULL UNIQUE);  -- UTC
-- One row for each update, slope and day shown. lead: 0 is the time of the update, 1 to 3 are forecasts for 10 am.
CREATE TABLE IF NOT EXISTS scores(
  update_id INTEGER NOT NULL REFERENCES updates(id),slope_id INTEGER NOT NULL REFERENCES slopes(id),lead INTEGER NOT NULL,
  powder INTEGER,powder_top INTEGER,powder_low INTEGER,soft_in REAL,packed_top_pct INTEGER,packed_low_pct INTEGER,
  new24_in REAL,new72_in REAL,max_temp_f INTEGER,max_gust_mph INTEGER,
  avalanche INTEGER,avalanche_official INTEGER,danger_level INTEGER,
  PRIMARY KEY(update_id,slope_id,lead)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS days(update_id INTEGER NOT NULL REFERENCES updates(id),lead INTEGER NOT NULL,valid_at TEXT NOT NULL,wind_from_deg INTEGER,PRIMARY KEY(update_id,lead)) WITHOUT ROWID;  -- valid_at: Jackson time
CREATE TABLE IF NOT EXISTS stations(date TEXT NOT NULL,station TEXT NOT NULL,depth_in REAL,water_in REAL,PRIMARY KEY(date,station)) WITHOUT ROWID;  -- measured
CREATE VIEW IF NOT EXISTS history AS
  SELECT u.updated,d.valid_at,s.lead,p.name AS slope,s.powder,s.powder_top,s.powder_low,s.soft_in,s.packed_top_pct,s.packed_low_pct,s.new24_in,s.new72_in,s.max_temp_f,s.max_gust_mph,s.avalanche,s.avalanche_official,s.danger_level
  FROM scores s JOIN updates u ON u.id=s.update_id JOIN days d ON d.update_id=s.update_id AND d.lead=s.lead JOIN slopes p ON p.id=s.slope_id;
""")
when=datetime.fromisoformat(C['updated']).strftime('%Y-%m-%dT%H:%MZ')
with D:   # all or nothing
    D.executemany('INSERT INTO slopes VALUES(?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name WHERE name<>excluded.name',[(s['id'],s['name']) for s in S])
    if D.execute('SELECT 1 FROM updates WHERE updated=?',(when,)).fetchone(): print('Already saved',when)
    else:
        u=D.execute('INSERT INTO updates(updated) VALUES(?)',(when,)).lastrowid
        D.executemany('INSERT INTO days VALUES(?,?,?,?)',[(u,i,t,w) for i,(t,w) in enumerate(zip(C['days'],C['windFrom']))])
        rows=[(u,int(k),i,x['score'],x['top'],x['low'],x['fresh'],x['packedTop'],x['packedLow'],x['new24'],x['new72'],x['tmax'],x['gust'],x['danger']['score'],int(x['danger']['official']),(x['avalanche'] or {}).get('level')) for k,v in C['slopes'].items() for i,x in enumerate(v['days'])]
        D.executemany(f"INSERT INTO scores VALUES({','.join('?'*16)})",rows);print('Saved',when,len(rows),'rows')
    for q in C['stations']:
        w=dict(q['water'])
        # The station can correct a value later, so keep the newest one and never replace it with a blank
        D.executemany('INSERT INTO stations VALUES(?,?,?,?) ON CONFLICT DO UPDATE SET depth_in=coalesce(excluded.depth_in,depth_in),water_in=coalesce(excluded.water_in,water_in)',[(d,q['name'],v,w.get(d)) for d,v in q['depth']])
D.close()
