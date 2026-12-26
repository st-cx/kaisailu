"""Create a new, offline-only UI test database with synthetic data. Never point at a working profile."""
from pathlib import Path
from copy import deepcopy
from argparse import ArgumentParser
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import store

def seed(folder):
    from store import Store,DEFAULTS,put,changed,TRACKS,compact,stamp,clock,notify
    from portfolio import import_many
    folder.mkdir(parents=True,exist_ok=False)
    data=Store(folder).initialize()
    ts=stamp()
    with data.db(True) as c:
        put(c,'profile',dict(DEFAULTS['profile'],school_name='示例大学',level='本科',grade=3,skill=2,
              hours=8,major='软件工程',interests=['软件开发','摄影','英语学习','算法']))
        put(c,'performance',dict(DEFAULTS['performance'],auto=False))
        put(c,'ai',dict(DEFAULTS['ai'],enabled=False,auto=False))
        import_many(c,[
            dict(name='校园自习室地图',kind='software',summary='用课表找空闲自习室。',tags='软件、学生、校园、地图、课表、交互'),
            dict(name='晨光里的老街',kind='photo',summary='城市旅行记录，保留底片和原图。',tags='摄影、原片、旅行、纪实、影像'),
            dict(name='算法练习册',kind='practice',summary='编程和数据结构的限时练习。',tags='编程、软件、算法题、数据结构')])
        for key in ('global-cosmo','air-photo','air-expo','photo-travel','photo-citizen','mati-undergrad',
                    'global-sony-single','lanqiao-visual','data-gd','lanqiao-model'):
            if key not in TRACKS:continue
            note=deepcopy(TRACKS[key]['notices'][0])
            note['collection_status']='ok'
            note['registration']['verified_at']=clock(ts).isoformat(timespec='seconds')
            c.execute('INSERT OR REPLACE INTO verified VALUES(?,?,?)',(key,compact(note),ts))
            c.execute("UPDATE sources SET last_at=?,status='verified',valid_at=? WHERE id=?",(ts,ts,'check-'+key))
        keys=[r[0] for r in c.execute("SELECT id FROM sources WHERE enabled=1 AND kind='index' ORDER BY id LIMIT 3")]
        for key,status in zip(keys,('timeout','login','historic')):
            c.execute('UPDATE sources SET status=?,last_at=?,detail=? WHERE id=?',(status,ts,'离线测试',key))
            c.execute('INSERT INTO runs(source,status,at,detail) VALUES(?,?,?,?)',(key,status,ts,'离线测试'))
        for i in range(2):
            notify(c,'test-ui-'+str(i),'test','','本机测试提醒 '+str(i),'用于检查未读状态和延后提醒。',1,ts)
        changed(c)

def fixture_clock():
    # Test-only reference time for historic registration windows. Keep the OS clock untouched.
    from datetime import datetime
    from time import monotonic
    start=monotonic()
    before=store.clock
    ref=datetime(2026,12,26,17,0,tzinfo=store.CHINA).timestamp()
    store.stamp=lambda: int(ref+monotonic()-start)
    store.clock=lambda ts=None: before(store.stamp() if ts is None else ts)

if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,help='path to a new test directory')
    parser.add_argument('--serve',action='store_true',help='run the historical UI fixture on loopback')
    parser.add_argument('--port',type=int,default=18768)
    args=parser.parse_args()
    if args.serve:fixture_clock()
    seed(args.folder)
    if args.serve:
        from desktop import serve
        from types import SimpleNamespace
        serve(SimpleNamespace(port=args.port,background=True,offline=True,dev=True,no_tray=True,no_notify=True),args.folder.resolve())
