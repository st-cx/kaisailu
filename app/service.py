"""Only the loopback browser can read or change this desktop instance."""
from __future__ import annotations

import base64
import binascii
import gzip
import hashlib
import json
import os
import re
import secrets
import socket
import sqlite3
import threading
import time
from datetime import timedelta
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit,unquote

from store import *
from actions import dispatch,Conflict
from board import Board,Projection,row_summary
from core.studio_decision import OUTCOME,SKILL
from core.studio_plan import export_calendar
from core.studio_rules import history
from portfolio import KINDS,RIGHTS
from local_rules import rule_info
from intake import excerpts,article_changes
from supervisor import Manager,usage,JOB_NAMES
from intelligence import public_config,today_count
import analysis_queue
import appearance
from system_info import startup,toggle_startup

TYPES={'.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.html':'text/html; charset=utf-8',
       '.svg':'image/svg+xml','.ico':'image/x-icon','.webp':'image/webp','.png':'image/png','.woff2':'font/woff2'}
UNREAD="active=1 AND seen=0 AND snooze<=?"
SOURCE_LABELS={'ready':'尚未核对','verified':'入口已核','partial':'部分已核','historic':'仅往期或未标日期','document':'核到正文',
    'notices':'发现通知','empty':'未发现通知','dynamic':'需脚本加载','invalid':'内容异常','login':'需要登录','blocked':'不允许采集','restricted':'来源限制',
    'failed':'访问失败','timeout':'访问超时','tls':'安全连接异常','offline':'网络中断','review':'规则待核','cooldown':'冷却中','oversize':'文件过大','paused':'已暂缓'}
def inbox_page(c,q,now):
    """Count against the entire local inbox. Snoozed items have their own due-time order."""
    mode=q.get('view','all')
    condition={'all':'active=1','unread':UNREAD,'later':'active=1 AND seen=0 AND snooze>?'}
    if mode not in condition:raise ValueError('未知的提醒分类')
    row=c.execute("""SELECT count(*),count(CASE WHEN seen=0 AND snooze<=? THEN 1 END),
                     count(CASE WHEN seen=0 AND snooze>? THEN 1 END)
                     FROM notifications WHERE active=1""",(now,now)).fetchone()
    counts=dict(zip(('all','unread','later'),row))
    size=50 if 'view' in q else 160
    pages=max(1,(counts[mode]+size-1)//size)
    page=max(1,min(pages,int(q.get('page') or 1)))
    order='snooze ASC,created DESC,id' if mode=='later' else 'created DESC,rank ASC,id'
    args=() if mode=='all' else (now,)
    rows=c.execute('SELECT * FROM notifications WHERE '+condition[mode]+' ORDER BY '+order+' LIMIT ? OFFSET ?',
                   args+(size,(page-1)*size))
    return dict(items=[dict(r) for r in rows],counts=counts,page=page,pages=pages,prefs=get(c,'alerts'),now=now)

def insights(c,event=None,article=None):
    cond='i.article=?' if article is not None else 'i.event=?'
    rows=c.execute(f'''SELECT i.*,a.digest as current_digest FROM insights i LEFT JOIN articles a ON a.id=i.article
                       WHERE {cond} ORDER BY i.at DESC LIMIT 15''',(article if article is not None else event,))
    return [dict(id=r['id'],event=r['event'],article=r['article'],kind=r['kind'],at=r['at'],model=r['model'],
                 stale=bool(r['article'] and r['current_digest']!=r['source_digest']),**load(r['content'])) for r in rows]

def service_status(app,c):
    now=stamp()
    pref=get(c,'performance')
    unread=c.execute('SELECT count(*) FROM notifications WHERE '+UNREAD,(now,)).fetchone()[0]
    queued=c.execute("SELECT count(*) FROM jobs WHERE state='queued'").fetchone()[0]
    last=c.execute("SELECT coalesce(max(ended),0) FROM jobs").fetchone()[0]
    return dict(now=now,rev=get(c,'revision'),activity=get(c,'activity',{}),unread=unread,queued=queued,last=last,
                auto=pref['auto'],pause=pref['pause_until'],reason=app.manager.reason,offline=app.manager.offline,
                tray=bool(app.manager.tray),session=app.session)

def configuration(app,c):
    prefs=get(c,'ai')
    logs=c.execute('SELECT * FROM ai_log ORDER BY at DESC,id DESC LIMIT 14').fetchall()
    active=app.store
    return dict(profile=get(c,'profile'),ai=public_config(prefs),alerts=get(c,'alerts'),performance=get(c,'performance'),
        ai_used=today_count(c),ai_pending=analysis_queue.stats(c),ai_log=[dict(r) for r in logs],memory=app.manager.metrics(),used=usage(c),version=VERSION,
        folder=str(active.home),linked=bool(get(c,'project_index')),startup=startup(),
        backups=[p.name for p in sorted((active.home/'备份').glob('*.sqlite3'),key=lambda p:p.stat().st_mtime,reverse=True)[:8]])

def source_bucket(source,campus):
    if not source['enabled'] or (source['kind']=='campus' and not campus):
        return 'excluded'
    if not source['last_at']:
        return 'unseen'
    if source['status'] in ('verified','partial','document','notices'):
        return 'content'
    if source['status'] in ('historic','empty'):
        return 'no_recent'
    return 'blocked'

def registry(app,c,*,recent_runs=False):
    sources=[]
    for r in c.execute('SELECT * FROM sources ORDER BY priority DESC,last_at DESC,next_at'):
        sources.append(dict(r))
    since=stamp()-86400
    stats=c.execute("""SELECT count(*) as count,coalesce(sum(bytes),0) as size,coalesce(sum(added),0) as added,
                   coalesce(sum(modified),0) as modified,coalesce(sum(cached),0) as cached,
                   coalesce(sum(requests),0) as requests,coalesce(sum(status='verified'),0) as confirmed
                   FROM runs WHERE at>=?""",(since,)).fetchone()
    # Keep list opens cheap. The detailed 24-hour window is loaded only on the log tab.
    if recent_runs:
        runs=c.execute('SELECT * FROM runs WHERE at>=? ORDER BY id DESC LIMIT 1600',(since,)).fetchall()
    else:
        runs=c.execute('SELECT * FROM runs ORDER BY id DESC LIMIT 70').fetchall()
    outcomes={r[0]:r[1] for r in c.execute("SELECT status,count(*) FROM runs WHERE at>=? GROUP BY status",(since,))}
    queue=c.execute("""SELECT id,kind,subject,state,created,ended,message,
          CASE WHEN kind IN ('collect','read') THEN json_extract(result,'$.status') END AS outcome FROM jobs ORDER BY
         CASE state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,created DESC LIMIT 25""")
    reviews=[dict(id=k,**v) for k,v in history().items()]
    campus=get(c,'profile')['school']=='wyu'
    # One classification feeds the counts, graph and drill-down. A checked URL can still be blocked.
    for source in sources:
        source['bucket']=source_bucket(source,campus)
    eligible=[s for s in sources if s['bucket']!='excluded']
    attempted=[s for s in eligible if s['bucket']!='unseen']
    coverage={key:sum(s['bucket']==key for s in eligible) for key in ('content','no_recent','blocked','unseen')}
    coverage.update(total=len(eligible),attempted=len(attempted),recent=sum(s['last_at']>=since for s in attempted),
                    checked=sum(s['status']=='verified' and s['valid_at']>=since for s in attempted))
    return dict(labels=SOURCE_LABELS,sources=sources,stats=dict(stats),coverage=coverage,outcomes=outcomes,runs=[dict(r) for r in runs],recent_runs=recent_runs,reviews=reviews,
                queue=[dict(r) for r in queue],job_labels=JOB_NAMES,metrics=app.manager.metrics(),
                used=usage(c),performance=get(c,'performance'),state=service_status(app,c))

def article_list(c):
    rows=c.execute('''SELECT id,title,event,url,published,source,kind,seen,revision,reviewed,local,digest,
         length(content)>0 as has_content FROM articles ORDER BY local DESC,seen DESC LIMIT 450''')
    return [row_summary(r) for r in rows]

def one_article(c,key):
    row=c.execute("SELECT *,length(content)>0 as has_content FROM articles WHERE id=?",(key,)).fetchone()
    if not row:raise ValueError('未找到该条材料')
    return dict(**row_summary(row),rules=rule_info(c,row),content=row['content'],sections=excerpts(row['content']),changes=article_changes(c,row),
                insights=insights(c,article=key),may_share=not row['local'] and not row['source'].startswith('src-'))

class App:
    def __init__(self,store,offline=False,suppress=False,dev=False):
        self.store=store
        self.board=Projection(store)
        self.manager=Manager(store,self.board,offline=offline,suppress=suppress)
        self.token=secrets.token_hex(32)
        self.session=secrets.token_hex(5)
        self.quit=threading.Event()
        self.cache={}
        self.dev=dev
        self.view_lock=threading.Lock()
        self._bulk=None
        self.supplements=list(appearance.local_pages(store)) if not offline and os.name=='nt' else []
        self.epoch=stamp()
        self.host=''
        self.origin=''
        self.sem=threading.BoundedSemaphore(10)

    def static(self,name):
        if name=='/':name='/index.html'
        if not re.fullmatch(r'/[A-Za-z0-9_.-]{1,64}',name) or '..' in name:raise KeyError()
        if name not in self.cache or self.dev:
            path=WEB/name[1:]
            if not path.is_file() or path.suffix not in TYPES:raise KeyError()
            data=path.read_bytes()
            if name=='/index.html':
                from transport import PRIVATE_BLOCKS
                with self.store.db() as c:
                    prefs=appearance.theme(c)
                data=data.replace(b'__SKIN__',prefs['skin'].encode('ascii'))
                data=data.replace(b'__KAISAILU_TOKEN__',self.token.encode()).replace(b'__LOCAL_BLOCKED_HOSTS__',','.join(PRIVATE_BLOCKS).encode('ascii'))
            tag='"'+hashlib.sha256(data).hexdigest()[:18]+'"'
            self.cache[name]=(data,TYPES[path.suffix],tag,gzip.compress(data,compresslevel=4,mtime=0) if len(data)>1100 else None)
        return self.cache[name]

    def board_data(self):
        b=self.board.read()
        with self.view_lock:
            if not self._bulk or self._bulk[0] is not b:
                payload=compact(dict(**b.dashboard(),kinds=KINDS,rights=RIGHTS,outcomes=OUTCOME,skill=SKILL,
                                    revision=b.revision,version=VERSION)).encode()
                self._bulk=(b,payload,gzip.compress(payload,compresslevel=3,mtime=0))
            return self._bulk[1:]

    def get(self,route,q):
        if route=='matches':
            b=self.board.read()
            key=q['id']
            if key not in b.project_by_id:raise ValueError('项目已变动，请重新打开')
            from core.studio_decision import match_projects
            choices=[]
            for item in b.items:
                d=b.rows[item['key']]
                if not d['tags'] or d['state'] in ('other','ineligible'):continue
                match=match_projects([b.project_by_id[key]],d['tags'],d['rule'],d['key'])
                if match:choices.append(dict(key=d['key'],**match[0]))
            return dict(matches=choices[:20])
        if route=='event':
            item=self.board.read().detail(q['id'])
            with self.store.db() as c:
                waiting=c.execute("SELECT 1 FROM jobs WHERE tag=? AND state IN ('queued','running')",('examples/'+q['id'],)).fetchone()
                item.update(insights=insights(c,event=q['id']),trainingWaiting=bool(waiting))
            return item
        with self.store.db() as c:
            if route=='appearance':return dict(appearance.album(c),pages=self.supplements)
            if route=='cover':return appearance.read_cover(c,q)
            if route=='status':return service_status(self,c)
            if route=='settings':return configuration(self,c)
            if route=='sources':return registry(self,c,recent_runs=q.get('log')=='1')
            if route=='articles':return dict(items=article_list(c))
            if route=='project-tips':
                from portfolio import shortlist
                return dict(items=shortlist(c))
            if route=='article':return one_article(c,q['id'])
            if route=='inbox':return inbox_page(c,q,stamp())
            if route=='job':
                item=c.execute('SELECT id,kind,subject,state,created,started,ended,result,message FROM jobs WHERE id=?',(q['id'],)).fetchone()
                if not item:raise ValueError('任务记录已结束或已清理')
                return {**dict(item),'result':load(item['result'],{})}
            if route=='project-export':
                from portfolio import all_projects
                return {'schema':'kaisailu/projects/v1','projects':all_projects(c)}
        raise KeyError()

    def post(self,path,payload):
        if path=='open-page':
            key=choice(payload.get('id'),self.supplements)
            return appearance.open_local_page(self.store,key)
        if path=='appearance':
            result=dict(appearance.save(self.store,payload),pages=self.supplements)
            self.cache.pop('/index.html',None)
            return result
        if path=='startup':
            if self.manager.offline:raise ValueError('当前以测试模式运行')
            return toggle_startup(payload.get('enabled') is True)
        if path=='quit':
            if payload.get('confirm')!='exit':raise ValueError('请确认退出')
            threading.Timer(.35,self.quit.set).start()
            return dict(ok=True)
        result=dispatch(self.store,path,payload)
        self.manager.signal()
        return result

    def upload(self,q,data):
        ext=q.get('ext','').lower()
        if ext not in ('.pdf','.txt','.md','.docx','.json'):raise ValueError('暂不支持此类文件')
        if len(data)>(28_000_000 if ext=='.json' else 6*1024**2):raise ValueError('文件过大')
        payload={'file':base64.b64encode(data).decode('ascii')}
        if ext!='.json':
            payload.update(suffix=ext,title=text(q.get('title'),150,False),event=q.get('event',''),
                          replace=q.get('replace',''),digest=q.get('digest',''))
        with self.store.db(True) as c:
            key=add_job(c,'scan' if ext=='.json' else 'import',secrets.token_hex(7),payload,priority=100)
        self.manager.signal()
        return dict(job=key)

class Service(ThreadingHTTPServer):
    daemon_threads=True
    request_queue_size=30
    allow_reuse_address=False
    def server_bind(self):
        if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()
    def handle_error(self,request,client_address):pass
    def process_request(self,request,client_address):
        if not self.app.sem.acquire(False):
            request.close()
            return
        try:super().process_request(request,client_address)
        except Exception:
            self.app.sem.release()
            raise
    def process_request_thread(self,*args):
        try:super().process_request_thread(*args)
        finally:self.app.sem.release()

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    server_version='Kaisailu'
    sys_version=''
    def setup(self):
        super().setup()
        self.connection.settimeout(10)
    def log_message(self,*args):pass
    def send(self,code,raw=b'',mime='application/json; charset=utf-8',packed=None,tag=None,filename=None):
        if not isinstance(raw,bytes):raw=compact(raw).encode()
        if packed and 'gzip' in self.headers.get('Accept-Encoding',''):
            raw=packed
            zipped=True
        else:zipped=False
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','private, no-cache' if tag else 'private, no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Cross-Origin-Opener-Policy','same-origin')
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if tag:self.send_header('ETag',tag)
        if zipped:self.send_header('Content-Encoding','gzip')
        if filename:self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        if raw:self.wfile.write(raw)

    def guard(self,api):
        a=self.server.app
        if self.headers.get('Host')!=a.host or self.client_address[0]!='127.0.0.1':return False
        if self.headers.get('Origin',a.origin)!=a.origin:return False
        if api:
            if self.headers.get('Sec-Fetch-Site','same-origin') not in ('same-origin','none'):return False
            if not secrets.compare_digest(self.headers.get('X-Kaisailu',''),a.token):return False
        return True

    def execute(self,post=False):
        a=self.server.app
        u=urlsplit(self.path)
        path=u.path
        api=path.startswith('/api/')
        if u.scheme or u.netloc or not self.guard(api or post):
            self.close_connection=True
            self.send(403,dict(error='页面已失效，请重新打开本机助手'))
            return
        if not api:
            if post:raise KeyError()
            if path=='/health':
                self.send(200,dict(app='kaisailu-local',version=VERSION,started=a.epoch))
                return
            data,mime,tag,packed=a.static(path)
            if path in ('/','/index.html'):tag=None
            if tag and self.headers.get('If-None-Match')==tag:self.send(304,b'',mime,tag=tag)
            else:self.send(200,data,mime,packed,tag)
            return
        route=path[5:]
        q={k:v[0] for k,v in parse_qs(u.query,max_num_fields=15).items()}
        if post:
            limit=28_000_000 if route=='upload' else 1_500_000
            if self.headers.get('Transfer-Encoding'):raise ValueError('不接受分块上传')
            size=number(self.headers.get('Content-Length',0),0,limit)
            if self.headers.get_content_type()!=('application/octet-stream' if route=='upload' else 'application/json'):
                raise ValueError('提交格式有误')
            data=self.rfile.read(size)
            if len(data)!=size:raise ValueError('文件传输不完整')
            result=a.upload(q,data) if route=='upload' else a.post(route,load(data,{}))
            self.send(200,result)
        elif route=='board':
            body,packed=a.board_data()
            self.send(200,body,packed=packed)
        elif route=='calendar':
            b=a.board.read()
            plans=[p for p in b.plans if not q.get('id') or p['d']['key']==q['id']]
            content=export_calendar(plans,b.now)
            self.send(200,content,'text/calendar; charset=utf-8',filename='Kaisailu.ics')
        else:
            data=compact(a.get(route,q)).encode()
            self.send(200,data,packed=gzip.compress(data,compresslevel=2,mtime=0) if len(data)>8000 else None)

    def safe(self,post=False):
        try:self.execute(post)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,TimeoutError):self.close_connection=True
        except Conflict as ex:self.send(409,dict(error=str(ex)))
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError,binascii.Error) as exc:
            self.close_connection=True
            msg=str(exc) if isinstance(exc,ValueError) and re.match(r'^[\u4e00-\u9fa5]|^Windows',str(exc)) else '内容无效或接口不存在，请核对输入'
            self.send(400,dict(error=msg[:175]))
        except Exception as exc:
            self.close_connection=True
            self.send(500,dict(error='本地服务暂时无法处理，请重试',kind=type(exc).__name__))
    def do_GET(self):self.safe()
    def do_POST(self):self.safe(True)

def listen(app,port):
    try:server=Service(('127.0.0.1',port),Handler)
    except OSError as exc:
        if not port or getattr(exc,'winerror',0) not in (10048,10013) and exc.errno not in (98,10048):raise
        server=Service(('127.0.0.1',0),Handler)
    server.app=app
    app.host='127.0.0.1:'+str(server.server_port)
    app.origin='http://'+app.host
    return server
