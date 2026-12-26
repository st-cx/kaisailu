"""Local SQLite state. Busy writers never block a browser read for the duration of a fetch."""
from __future__ import annotations

import copy
import json
import os
import secrets
import sqlite3
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from functools import lru_cache

from core.contest_hot import CHINA

HOME = Path(__file__).resolve().parent
ASSETS = HOME/'resources'
WEB = HOME/'web'
VERSION = '1.2.0'
LOCAL_GATEWAY = 'http://127.0.0.1:3425/v1'
MODEL = 'group/kaisailu'

def stamp():
    return int(time.time())

def clock(ts=None):
    return datetime.fromtimestamp(ts,CHINA) if ts is not None else datetime.now(CHINA)

def compact(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def load(s,empty=None):
    return json.loads(s) if s else empty

def text(value,maximum=120,allow_empty=True):
    s=' '.join(str(value or '').split())
    if not allow_empty and not s:raise ValueError('请补齐必填内容')
    if len(s)>maximum:raise ValueError('请把这项内容缩短到 '+str(maximum)+' 字以内')
    return s

def number(value,minimum,maximum):
    if isinstance(value,bool) or isinstance(value,float) and not value.is_integer():raise ValueError('请输入整数')
    try:n=int(value)
    except (ValueError,TypeError,OverflowError):raise ValueError('请输入整数') from None
    if not minimum<=n<=maximum:raise ValueError(f'请填写 {minimum} 到 {maximum} 之间的整数')
    return n

def choice(value,options):
    if value not in options:raise ValueError('选项已失效，请重新选择')
    return value

def local_magpie():
    try:
        gateway=json.loads((Path.home()/'.config/magpie/gateway.json').read_bytes())
        address=str(gateway.get('addr','')).split(':')
        if len(address)==2 and address[0] in ('localhost','127.0.0.1') and 1<=int(address[1])<=65535:
            return 'http://127.0.0.1:'+str(int(address[1]))+'/v1'
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    return LOCAL_GATEWAY

DEFAULTS={
 'profile':dict(school='national',school_name='',school_region='mainland',major='',grade=0,level='',degree='',skill=0,hours=0,busy_until='',interests=[],weekdays=[],study_time=''),
 'ai':dict(enabled=False,base=LOCAL_GATEWAY,model=MODEL,protocol='auto',auto=True,daily=6,
           routes={'discovery':'','extract':'','advice':''},secret='',use_gateway=True),
 'alerts':dict(rules=True,tasks=True,new=True,opportunities=True,desktop=True,days=[7,3,1,0],quiet_start='22:30',quiet_end='08:00',private=True,limit=4,digest='09:00'),
 'performance':dict(auto=True,pause_until=0,battery=True,fullscreen=True,cpu=65,mode='balanced',max_mb=64,interval=8),
}

SCHEMA="""
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS covers(event TEXT PRIMARY KEY,caption TEXT NOT NULL,digest TEXT NOT NULL,plate BLOB NOT NULL,thumb BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, data TEXT NOT NULL, modified INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS plans(event TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS answers(event TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sources(
 id TEXT PRIMARY KEY,name TEXT NOT NULL,url TEXT NOT NULL,event TEXT NOT NULL DEFAULT '',
 kind TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1, priority INTEGER NOT NULL DEFAULT 0,
 next_at INTEGER NOT NULL,last_at INTEGER DEFAULT 0,valid_at INTEGER DEFAULT 0,fail INTEGER DEFAULT 0,
 status TEXT DEFAULT 'ready',detail TEXT DEFAULT '',hits INTEGER DEFAULT 0,origin TEXT DEFAULT 'builtin',cool_until INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS due_sources ON sources(enabled,next_at);
CREATE TABLE IF NOT EXISTS verified(event TEXT PRIMARY KEY,entry TEXT NOT NULL,valid_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS articles(
 id TEXT PRIMARY KEY,event TEXT NOT NULL,source TEXT NOT NULL,url TEXT NOT NULL,title TEXT NOT NULL,
 published TEXT NOT NULL,kind TEXT NOT NULL,content TEXT NOT NULL,digest TEXT NOT NULL,
 first_seen INTEGER NOT NULL,seen INTEGER NOT NULL,revision INTEGER NOT NULL DEFAULT 1,reviewed INTEGER NOT NULL DEFAULT 0,
 sections TEXT NOT NULL DEFAULT '{}',local INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS event_articles ON articles(event,seen DESC);
CREATE INDEX IF NOT EXISTS source_articles ON articles(source,seen DESC);
CREATE TABLE IF NOT EXISTS doc_checks(
 article TEXT PRIMARY KEY,at INTEGER NOT NULL,status TEXT NOT NULL,detail TEXT NOT NULL) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS article_dates ON articles(first_seen DESC);
CREATE TABLE IF NOT EXISTS revisions(
 article TEXT NOT NULL,version INTEGER NOT NULL,at INTEGER NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL,sections TEXT NOT NULL,
 PRIMARY KEY(article,version)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY,kind TEXT NOT NULL,subject TEXT NOT NULL,tag TEXT NOT NULL,
 payload TEXT NOT NULL,state TEXT NOT NULL,created INTEGER NOT NULL,started INTEGER DEFAULT 0,ended INTEGER DEFAULT 0,
 result TEXT DEFAULT '{}',message TEXT DEFAULT '',priority INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS active_jobs ON jobs(tag) WHERE state IN ('queued','running');
CREATE INDEX IF NOT EXISTS job_pick ON jobs(state,priority DESC,created);
CREATE TABLE IF NOT EXISTS runs(
 id INTEGER PRIMARY KEY,source TEXT NOT NULL,at INTEGER NOT NULL,status TEXT NOT NULL,detail TEXT NOT NULL,
 hits INTEGER NOT NULL DEFAULT 0,added INTEGER NOT NULL DEFAULT 0,modified INTEGER NOT NULL DEFAULT 0,
 bytes INTEGER NOT NULL DEFAULT 0,requests INTEGER NOT NULL DEFAULT 0,cached INTEGER NOT NULL DEFAULT 0,ms INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS recent_runs ON runs(at DESC);
CREATE TABLE IF NOT EXISTS http_cache(
 url TEXT PRIMARY KEY,final TEXT NOT NULL,mime TEXT NOT NULL,etag TEXT NOT NULL,modified TEXT NOT NULL,
 at INTEGER NOT NULL,content BLOB NOT NULL,size INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cooldowns(host TEXT PRIMARY KEY,until_ts INTEGER NOT NULL,detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(
 id TEXT PRIMARY KEY,kind TEXT NOT NULL,event TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL,rank INTEGER NOT NULL,
 created INTEGER NOT NULL,seen INTEGER DEFAULT 0,sent INTEGER DEFAULT 0,snooze INTEGER DEFAULT 0,active INTEGER DEFAULT 1);
CREATE INDEX IF NOT EXISTS pending_alerts ON notifications(active,seen,snooze,sent);
CREATE TABLE IF NOT EXISTS ai_log(
 id INTEGER PRIMARY KEY,at INTEGER NOT NULL,task TEXT NOT NULL,model TEXT NOT NULL,protocol TEXT NOT NULL,
 automatic INTEGER NOT NULL,ok INTEGER NOT NULL,ms INTEGER NOT NULL DEFAULT 0,tokens INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ai_today ON ai_log(at DESC);
CREATE TABLE IF NOT EXISTS insights(
 id TEXT PRIMARY KEY,event TEXT NOT NULL,article TEXT NOT NULL,kind TEXT NOT NULL,at INTEGER NOT NULL,
 model TEXT NOT NULL,content TEXT NOT NULL,source_digest TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS latest_insights ON insights(event,at DESC);
CREATE TABLE IF NOT EXISTS feedback(
 id INTEGER PRIMARY KEY,event TEXT NOT NULL,at INTEGER NOT NULL,outcome TEXT NOT NULL,tags TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '');
"""

from core.tracks import TRACKS, SOFT_COLLEGE

@lru_cache(maxsize=1)
def catalogue():
    rows={v['id']:v for v in load((ASSETS/'events.json').read_bytes())}
    for event in rows.values():
        # Bundled snapshots are context, never a live verification on a new PC.
        for n in event.get('notices',[]):
            if n.get('registration'):n['registration']['verified_at']=''
    rows.update(TRACKS)
    return rows

ADAPTERS={'guide-13':'ncda','guide-14':'software','guide-20':'sanchuang','guide-6':'comap',
          'global-sony-single':'sony_single','global-mit-cep':'mit_cep','global-ca-illustration':'ca_illustration',
          'global-young-ones':'young_ones','global-stgallen-ideas':'stgallen'}
ADAPTERS.update({key:'tracked' for key in TRACKS})

def initial_sources():
    linked=set()
    seen=set()
    for event in ADAPTERS:
        e=catalogue()[event]
        n=next(n for n in e['notices'] if n.get('registration'))
        yield 'check-'+event,e['name'],n['url'],event,'verify',94 if event in ('data-gd','air-photo','air-expo') else 90
        seen.add(n['url'])
        linked.add(url_host(n['url']))
    for s in load((ASSETS/'sources.json').read_bytes()):
        if url_host(s['url']) in linked and s['event'] in ADAPTERS:continue
        url=s['url'].replace('http://','https://',1) if s['url'].startswith('http://') else s['url']
        if url in seen:continue
        seen.add(url)
        # Two Challenge Cup editions share a publisher. Resolve each announcement by its title.
        shared=url=='https://www.tiaozhanbei.net/'
        yield 'list-'+s['id'],'挑战杯 · 学术与创业' if shared else s['name'],url,'' if shared else s['event'],'index',10
    yield 'evidence-software','软件创新大赛 · 参赛通知复核',SOFT_COLLEGE,'guide-14','article',66
    for s in load((ASSETS/'discovery.json').read_bytes(),[]):
        if s['url'] not in seen:
            yield 'extra-'+s['id'],s['name'],s['url'],s.get('event',''),s.get('kind','index'),s.get('priority',40)
            seen.add(s['url'])
    for s in load((ASSETS/'campus.json').read_bytes(),[]):
        yield s['id'],s['name'],s['url'],s.get('event',''),'campus',60

def url_host(url):
    from urllib.parse import urlsplit
    return (urlsplit(url).hostname or '').lower()

def get(c,k,default=None):
    r=c.execute('SELECT value FROM kv WHERE key=?',(k,)).fetchone()
    return load(r[0]) if r else copy.deepcopy(DEFAULTS.get(k,default))

def put(c,k,v):
    c.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(k,compact(v)))

def changed(c):
    c.execute("UPDATE kv SET value=cast(value AS INTEGER)+1 WHERE key='revision'")

def add_job(c,kind,subject='',payload=None,tag=None,priority=30):
    payload=payload or {}
    ident=secrets.token_hex(10)
    tag=tag or kind+'/'+subject
    c.execute("""INSERT OR IGNORE INTO jobs(id,kind,subject,tag,payload,state,created,priority)
            VALUES(?,?,?,?,?,'queued',?,?)""",(ident,kind,subject,tag,compact(payload),stamp(),priority))
    return c.execute("SELECT id FROM jobs WHERE tag=? AND state IN ('queued','running')",(tag,)).fetchone()[0]

def notify(c,ident,kind,event,title,detail,rank=2,at=None,silent=False):
    ts=at or stamp()
    c.execute("""INSERT INTO notifications(id,kind,event,title,detail,rank,created,sent) VALUES(?,?,?,?,?,?,?,?)
         ON CONFLICT(id) DO UPDATE SET title=excluded.title,detail=excluded.detail,active=1""",
         (ident,kind,event,title,detail,rank,ts,ts if silent else 0))

class Store:
    def __init__(self,directory):
        self.home=Path(directory).resolve()
        self.home.mkdir(parents=True,exist_ok=True)
        self.path=self.home/'kaisailu.sqlite3'

    def connect(self):
        c=sqlite3.connect(self.path,timeout=4,isolation_level=None)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA synchronous=NORMAL')
        c.execute('PRAGMA cache_size=-2048')
        c.execute('PRAGMA busy_timeout=4000')
        return c

    @contextmanager
    def db(self,write=False):
        c=self.connect()
        try:
            c.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:c.close()

    def initialize(self):
        c=self.connect()
        try:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript(SCHEMA)
        finally:c.close()
        now=stamp()
        with self.db(True) as c:
            if get(c,'revision') is None:
                put(c,'revision',1)
                put(c,'installed',now)
                for k,v in DEFAULTS.items():
                    put(c,k,dict(v,base=local_magpie()) if k=='ai' else v)
            for i,(key,label,url,event,kind,priority) in enumerate(initial_sources()):
                delay=(12+i*8 if kind=='verify' else 45+15*(i%13) if kind in ('campus','article')
                       else 160+((i*37)%149)*8)
                # Only preconnection denials of an old insecure URL can be retried on HTTPS.
                # Host cooldowns, robots policies, server errors and actual HTTP replies stay intact.
                if kind=='index' and url.startswith('https://'):
                    c.execute("""UPDATE sources SET status='ready',last_at=0,cool_until=0,next_at=?,
                        detail='已换为 HTTPS，等待核对'
                        WHERE id=? AND origin='builtin' AND enabled=1 AND url=? AND status='blocked'
                        AND detail LIKE '目标地址不属于允许的公开网络%'""",
                        (now+delay,key,'http://'+url[8:]))
                # These publishers changed domains. Preserve user opt-outs, run history and host limits.
                old_host={'list-yiri-dir-26':'www.c4best.cn','list-yiri-dir-28':'www.dandad.cn',
                          'list-yiri-dir-40':'www.robocom.com.cn'}.get(key)
                if old_host and url_host(url)!=old_host:
                    c.execute("""UPDATE sources SET status='ready',last_at=0,valid_at=0,hits=0,
                         fail=0,cool_until=0,next_at=?,detail='已更换发布网站，等待重新读取'
                         WHERE id=? AND origin='builtin' AND url IN (?,?)""",
                         (now+delay,key,'https://'+old_host+'/','http://'+old_host+'/'))
                # Keep any opt-out, user URLs, cooldowns and the original run log.
                c.execute("""UPDATE sources SET url=?,name=?,event=?,priority=?,kind=?,
                    next_at=CASE WHEN last_at=0 OR url<>? THEN min(next_at,?) ELSE next_at END
                    WHERE id=? AND origin='builtin' AND (url<>? OR name<>? OR event<>? OR priority<>? OR kind<>?)""",
                    (url,label,event,priority,kind,url,now+delay,key,url,label,event,priority,kind))
                c.execute("""INSERT OR IGNORE INTO sources(id,name,url,event,kind,next_at,priority)
                    VALUES(?,?,?,?,?,?,?)""",(key,label,url,event,kind,now+delay,priority))
            if not get(c,'article_dates_v2',False):
                # Older versions could read an extended closing date as the publication date.
                # Repair only derived attributes on built-in feeds and retain user data and revisions.
                from intake import classify,listing_day,release_day
                for row in c.execute("""SELECT a.id,a.title,a.kind
                    FROM articles a JOIN sources s ON s.id=a.source WHERE a.local=0 AND s.origin='builtin' AND s.kind!='verify'
                    AND (a.kind='call' OR a.kind='change')""").fetchall():
                    category=classify(row['title'])
                    if row['kind']=='call' and category=='news' and any(k in row['title'] for k in
                            ('赛题','招标','合作伙伴','总决赛','统计','通报','预备会','参赛手册','评委')):
                        c.execute("UPDATE articles SET kind='news' WHERE id=?",(row['id'],))
                for row in c.execute("""SELECT a.id,a.title,a.published,a.first_seen,substr(a.content,1,620) AS head
                    FROM articles a JOIN sources s ON s.id=a.source WHERE a.local=0 AND s.origin='builtin'
                    AND a.published>date(a.first_seen,'unixepoch','+8 hours')""").fetchall():
                    day=release_day(row['head']) or listing_day(row['title'])
                    if day>clock(row['first_seen']).date().isoformat():day=''
                    c.execute("UPDATE articles SET published=? WHERE id=?",(day,row['id']))
                put(c,'article_dates_v2',True)
            alerts=get(c,'alerts')
            if 'opportunities' not in alerts:
                put(c,'alerts',dict(alerts,opportunities=alerts['new']))
            if not get(c,'alert_review_v1',False):
                # Keep the original document, delivery and read timestamps for the audit trail.
                from intake import classify
                from analysis_queue import cancel
                for item in c.execute("""SELECT a.id,a.title FROM articles a JOIN sources s ON s.id=a.source
                        WHERE a.local=0 AND a.kind='call' AND s.origin='builtin' AND s.kind!='verify'
                        AND (a.title LIKE '%名单%' OR a.title LIKE '%赛前%' OR a.title LIKE '%结果%')""").fetchall():
                    if classify(item['title']) in ('news','award'):
                        c.execute("UPDATE articles SET kind=? WHERE id=?",(classify(item['title']),item['id']))
                cancel(c,"subject IN (SELECT id FROM articles WHERE kind='news')",(), '已转为一般赛务消息，停止自动分析')
                put(c,'alert_review_v1',True)
            from recommend_alerts import retire_news
            retire_news(c,clock())
            # Retain old history but retire one redundant built-in landing page.
            c.execute("""UPDATE sources SET enabled=0,detail='已合并至挑战杯共享来源'
                       WHERE id='list-yiri-dir-3' AND origin='builtin' AND enabled=1""")
            c.execute("UPDATE jobs SET state='queued',started=0 WHERE state='running' AND kind='collect'")
            c.execute("""UPDATE jobs SET state='failed',ended=?,message='上次任务已中断，未自动重复调用模型。',payload='{}'
                    WHERE state='running'""",(now,))
            put(c,'version',VERSION)
            put(c,'activity',{})
        return self

    def backup(self,automatic=False):
        target=self.home/'备份'
        target.mkdir(exist_ok=True)
        ts=clock()
        base=('每日-' if automatic else '备赛-')+ts.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(2)+'.sqlite3'
        dest=target/base
        temp=dest.with_suffix('.partial')
        original=self.connect()
        backup=sqlite3.connect(temp)
        try:
            original.backup(backup,pages=256,sleep=.05)
            # Never replay queued uploads or model requests after restoring an archive.
            backup.execute('PRAGMA journal_mode=DELETE')
            backup.execute('DELETE FROM http_cache')
            backup.execute('DELETE FROM jobs')
            backup.execute("DELETE FROM kv WHERE key IN ('wait_until','last_error','activity')")
            backup.commit()
            backup.execute('VACUUM')
            if backup.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('备份未通过完整性检查')
        finally:
            backup.close()
            original.close()
        os.replace(temp,dest)
        if automatic:
            for old in sorted(target.glob('每日-*.sqlite3'),reverse=True)[5:]:
                if old.is_file() and not old.is_symlink() and old.resolve().parent==target.resolve():
                    old.unlink(missing_ok=True)
        return dest
