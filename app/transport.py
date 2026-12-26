"""Bounded public HTTP and explicit AI routes. No browser, cookies, shell or proxy discovery."""
from __future__ import annotations

import gzip
import http.client
import ipaddress
import json
import re
import socket
import ssl
import time
import zlib
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from urllib.parse import quote,urlsplit,urljoin,urlunsplit,unquote
from urllib.robotparser import RobotFileParser

from store import stamp, get, put, url_host, clock, HOME

AGENT='Kaisailu/1.1 (personal public competition reader)'
FAKE_NET=ipaddress.ip_network('198.18.0.0/15')
def local_blocks():
    path=HOME.parent/'blocked-hosts.txt'
    if not path.is_file() or path.is_symlink():return ()
    with path.open('r',encoding='utf-8-sig') as source:
        lines=source.read(16384).lower().splitlines()
    return tuple(s.strip() for s in lines if re.fullmatch(r'[a-z0-9.-]{1,253}',s.strip()))
PRIVATE_BLOCKS=local_blocks()
BLOCKED=('localhost','local','internal','lan','home','home.arpa','test','invalid','example','onion')+PRIVATE_BLOCKS
MAX_DOC=6*1024*1024
RESTRICTED={401:'需要登录',403:'来源拒绝访问',412:'来源要求验证',429:'来源限流',451:'来源不可用'}
class FetchError(Exception):
    def __init__(self,reason,kind='failed',status=0,retry=0):
        super().__init__(reason)
        self.kind=kind
        self.status=status
        self.retry=retry

class Paused(FetchError):
    def __init__(self,reason,retry=300):
        super().__init__(reason,'paused',0,retry)

def checked_url(value,*,ai=False):
    if not isinstance(value,str) or not value or len(value)>2000 or re.search(r'[\s\x00-\x1f\\\x7f]',value):
        raise ValueError('请输入完整的网页地址')
    try:
        p=urlsplit(value)
        hostname=(p.hostname or '').encode('idna').decode('ascii').lower()
        port=p.port
    except (ValueError,UnicodeError):
        raise ValueError('网址格式有误') from None
    if not hostname or p.scheme not in ('http','https') or p.username is not None or p.password is not None or hostname.endswith('.'):
        raise ValueError('网址需使用 HTTP 或 HTTPS，且不能含账号密码')
    if ai and (p.query or p.fragment):raise ValueError('路由地址中不能带参数，请把密钥单独填写')
    if not ai and re.search(r'(?:^|[&?])(token|password|code_verifier|session|auth|key|api_key|access_token|signature|ticket|jwt|secret)=',unquote(p.query),re.I):
        raise ValueError('请使用不含登录信息的公开地址')
    local=ai and hostname in ('127.0.0.1','localhost','::1')
    if not local:
        if any(hostname==s or hostname.endswith('.'+s) for s in BLOCKED):raise ValueError('不能访问受限的站点')
        if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}',hostname):
            raise ValueError('请使用公开网站的完整域名')
        if ai and p.scheme!='https':raise ValueError('联网路由必须使用 HTTPS，本机回环地址可使用 HTTP')
        if not ai and port not in (None,443 if p.scheme=='https' else 80):raise ValueError('公开来源仅允许标准网站端口')
    if port==0:raise ValueError('无效端口')
    host=('['+hostname+']' if ':' in hostname else hostname)+((':'+str(port)) if port else '')
    path=quote(p.path or '/',safe="/%-._~:@!$&'()*+,;=")
    q=quote(p.query,safe="/?%-._~:@!$&'()*+,;=[]")
    return urlunsplit((p.scheme,host,path,q,''))

def valid_address(ip,hostname,ssl_on,local=False,allow_tun=False):
    addr=ipaddress.ip_address(ip.partition('%')[0])
    if local:return addr.is_loopback
    if addr.version==6 and addr.ipv4_mapped:addr=addr.ipv4_mapped
    # Some Windows TUN clients resolve public names to synthetic benchmark addresses.
    # Only for an HTTPS hostname with SNI and full certificate validation, never for literals.
    if addr.version==4 and addr in FAKE_NET:
        return bool(ssl_on and allow_tun and '.' in hostname and not hostname.replace('.','').isdigit())
    return addr.is_global and not (addr.is_multicast or addr.is_reserved or addr.is_unspecified or addr.is_link_local)

@lru_cache(maxsize=1)
def context():
    ctx=ssl.create_default_context()
    ctx.set_alpn_protocols(['http/1.1'])
    return ctx

def connect(url,timeout=8,*,ai=False,allow_tun=True):
    u=urlsplit(checked_url(url,ai=ai))
    secure=u.scheme=='https'
    host=u.hostname
    local=ai and host in ('127.0.0.1','localhost','::1')
    port=u.port or (443 if secure else 80)
    try:
        targets=socket.getaddrinfo('127.0.0.1' if local and host=='localhost' else host,port,type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise FetchError('无法解析域名，请检查网络','offline') from None
    if not targets or not all(valid_address(t[4][0],host,secure,local,allow_tun) for t in targets):
        raise FetchError('目标地址不属于允许的公开网络，已停止访问','blocked')
    def pinned(*args,**kwargs):
        # Use checked numeric addresses directly. A redirect gets a fresh independent check.
        err=None
        for family,typ,proto,_,addr in sorted(targets,key=lambda t:t[0]!=socket.AF_INET)[:2]:
            sock=socket.socket(family,typ,proto)
            try:
                sock.settimeout(min(timeout,8))
                sock.connect(addr)
                sock.settimeout(timeout)
                return sock
            except OSError as exc:
                sock.close()
                err=exc
        raise err or ConnectionError()
    conn=(http.client.HTTPSConnection(host,port,timeout=timeout,context=context()) if secure
          else http.client.HTTPConnection(host,port,timeout=timeout))
    conn._create_connection=pinned
    return conn,(u.path or '/')+('?'+u.query if u.query else '')

def retry_time(value):
    if not value:return 0
    try:
        if value.isdigit():return min(2592000,int(value))
        return max(0,int(parsedate_to_datetime(value).timestamp()-time.time()))
    except (ValueError,TypeError,OverflowError):return 0

def read_limited(r,limit,before=None,until=None):
    if int(r.getheader('Content-Length','0') or 0)>limit:raise FetchError('文件超过本机单次读取上限','oversize')
    compressed=r.getheader('Content-Encoding','identity').lower()
    if compressed not in ('','identity','gzip','deflate'):raise FetchError('不支持此压缩格式','invalid')
    decoder=zlib.decompressobj(16+zlib.MAX_WBITS if compressed=='gzip' else zlib.MAX_WBITS) if compressed in ('gzip','deflate') else None
    data=bytearray()
    transferred=0
    try:
        while True:
            if until and time.monotonic()>until:raise FetchError('本轮读取超时','timeout')
            chunk=r.read1(32768)
            if not chunk:break
            transferred+=len(chunk)
            if before:before(len(chunk))
            if transferred>limit:raise FetchError('下载达到单次上限','oversize')
            data.extend(decoder.decompress(chunk,limit-len(data)+1) if decoder else chunk)
            if len(data)>limit:raise FetchError('正文超过本机解析上限','oversize')
        if decoder and not decoder.eof:raise FetchError('压缩内容不完整','invalid')
        if r.length not in (None,0):raise FetchError('传输在完成前中断','offline')
    except zlib.error:raise FetchError('页面压缩格式无效','invalid') from None
    return bytes(data)

def transport_error(exc):
    if isinstance(exc,FetchError):return exc
    if isinstance(exc,ssl.SSLCertVerificationError):
        detail={62:'网站证书与访问域名不符',10:'网站证书已过期',9:'网站证书还未生效'}.get(getattr(exc,'verify_code',None),'网站证书未通过校验')
        return FetchError(detail+'，未读取内容','tls')
    if isinstance(exc,ssl.SSLEOFError):return FetchError('对方提前关闭安全连接，未读到内容','tls')
    if isinstance(exc,ssl.SSLError):return FetchError('无法建立安全连接，未读到内容','tls')
    if isinstance(exc,TimeoutError):return FetchError('访问超时，保留上次有效记录','timeout')
    if isinstance(exc,ConnectionRefusedError):return FetchError('未能连接，请检查服务是否已启动','offline')
    return FetchError('网络连接中断，稍后会重试','offline')

class Reader:
    """One cooperative low-priority job. Check access rules and rate limits across jobs."""
    def __init__(self,store,gate=None,speed=768,budget=12*1024**2,manual=False):
        self.store=store
        self.gate=gate or (lambda:None)
        self.speed=speed*1024
        self.budget=budget
        self.manual=manual
        self.stats=dict(bytes=0,requests=0,cached=0)
        self.start=time.monotonic()
        self.rate_t=self.start
        self.recent=0
        self.tick=self.start
        self.parts={}
        self.robots={}
        self.trace=[]
        self.new_etags={}

    def counted(self,n):
        self.stats['bytes']+=n
        self.recent+=n
        if self.stats['bytes']>self.budget:raise Paused('已达到本轮流量上限',1800)
        wait=self.recent/self.speed-(time.monotonic()-self.rate_t)
        if wait>0:time.sleep(min(wait,.25))
        if time.monotonic()-self.tick>.75:
            self.gate()
            self.tick=time.monotonic()

    def status(self,host):
        with self.store.db() as c:
            row=c.execute('SELECT until_ts,detail FROM cooldowns WHERE host=?',(host,)).fetchone()
        if row and row[0]>stamp():raise FetchError(row[1]+'，遵守网站冷却时间','cooldown',0,row[0]-stamp())

    def defer(self,host,seconds,why):
        with self.store.db(True) as c:
            c.execute('''INSERT INTO cooldowns VALUES(?,?,?) ON CONFLICT(host) DO UPDATE
                SET until_ts=max(until_ts,excluded.until_ts),detail=excluded.detail''',(host,stamp()+seconds,why))

    def cached(self,url):
        with self.store.db() as c:
            return c.execute('SELECT * FROM http_cache WHERE url=?',(url,)).fetchone()

    def save_cache(self,url,final,mime,raw,etag='',modified=''):
        if len(raw)>MAX_DOC or not raw and not url.endswith('/robots.txt'):return
        with self.store.db(True) as c:
            c.execute('INSERT OR REPLACE INTO http_cache VALUES(?,?,?,?,?,?,?,?)',
                      (url,final,mime,etag[:240],modified[:120],stamp(),raw,len(raw)))

    def policy(self,url):
        p=urlsplit(url)
        source=f'{p.scheme}://{p.netloc}/robots.txt'
        if source not in self.robots:
            old=self.cached(source)
            if old and stamp()-old['at']<86400:
                data=old['content']
            else:
                try:_,data,_=self.fetch(source,robots=True)
                except FetchError as exc:
                    if exc.status not in (404,410):raise
                    data=b''
                    self.save_cache(source,source,'text/plain',data)
            rules=RobotFileParser()
            rules.parse(data.decode('utf8','replace').splitlines())
            self.robots[source]=rules
        rules=self.robots[source]
        if not rules.can_fetch('Kaisailu',url):raise FetchError('网站公开抓取规则不允许读取此页','blocked',0,86400)
        delay=max(1.6,float(rules.crawl_delay('Kaisailu') or 0))
        request_rate=rules.request_rate('Kaisailu')
        if request_rate and request_rate.requests:delay=max(delay,request_rate.seconds/request_rate.requests)
        return delay

    def rate(self,host,delay):
        with self.store.db() as c:
            last=get(c,'last/'+host,0)
        wait=delay-(time.time()-last)
        if wait>12:raise FetchError('网站要求延长请求间隔','cooldown',0,int(wait+1))
        if wait>0:time.sleep(wait)
        self.gate()
        with self.store.db(True) as c:put(c,'last/'+host,time.time())

    def fetch(self,url,robots=False):
        target=key=checked_url(url)
        if key in self.parts:
            self.stats['cached']+=1
            return self.parts[key]
        prior=self.cached(key)
        for hop in range(4):
            self.gate()
            if self.stats['requests']>=18 or time.monotonic()-self.start>110:raise FetchError('本轮核验达到请求或时长上限','timeout')
            host=url_host(target)
            self.status(host)
            delay=1.5 if robots else self.policy(target)
            self.rate(host,delay)
            headers={'User-Agent':AGENT,'Accept-Encoding':'gzip','Connection':'close','Accept':'text/html,application/pdf,application/json,application/xhtml+xml,text/plain,*/*;q=0.2'}
            if prior and prior['final']==target:
                if prior['etag']:headers['If-None-Match']=prior['etag']
                if prior['modified']:headers['If-Modified-Since']=prior['modified']
            self.stats['requests']+=1
            conn=None
            try:
                conn,path=connect(target)
                self.rate_t=time.monotonic()
                self.recent=0
                conn.request('GET',path,headers=headers)
                r=conn.getresponse()
                self.trace.append((host,r.status))
                if r.status in (301,302,303,307,308):
                    loc=checked_url(urljoin(target,r.getheader('Location','')))
                    if re.search(r'(?:^|[./-])(?:cas|sso|authserver|passport|auth|login\.php)(?:[./?-]|$)',loc,re.I):
                        raise FetchError('需要校内登录或账号验证，仅保留上次证据','login',0,43200)
                    if target.startswith('https:') and not loc.startswith('https:'):raise FetchError('安全连接发生降级跳转','blocked')
                    if robots and url_host(loc)!=host and url_host(loc).removeprefix('www.')!=host.removeprefix('www.'):
                        raise FetchError('抓取规则页跳转到了其他站点','blocked')
                    target=loc
                    continue
                if r.status==304 and prior and prior['final']==target:
                    self.stats['cached']+=1
                    self.parts[key]=(target,prior['content'],prior['mime'])
                    with self.store.db(True) as c:c.execute('UPDATE http_cache SET at=? WHERE url=?',(stamp(),key))
                    return self.parts[key]
                if r.status!=200:
                    retry=retry_time(r.getheader('Retry-After',''))
                    label=RESTRICTED.get(r.status,'网站暂时不可用')+f'（HTTP {r.status}）'
                    if r.status in RESTRICTED or retry:
                        retry=max(1800 if r.status==429 else 7200,retry)
                        self.defer(host,retry,label)
                    raise FetchError(label,'login' if r.status==401 else 'restricted' if r.status in RESTRICTED else 'failed',r.status,retry)
                raw=read_limited(r,256000 if robots else MAX_DOC,self.counted,time.monotonic()+22)
                mime=r.getheader('Content-Type','').split(';')[0].strip().lower()
                if not raw and not robots:raise FetchError('网站返回了空内容','empty')
                if raw and ('html' in mime or raw.lstrip()[:5].lower() in (b'<html',b'<!doc')):
                    preview=raw[:50000].decode('utf8','replace')
                    if re.search(r'<title[^>]*>\s*(统一身份认证|校园统一认证|身份认证平台|统一认证系统|Sign in to your account|CAS\s+[–-]\s+Login)',preview,re.I):
                        raise FetchError('需要校内登录或账号验证，仅保留上次证据','login',0,43200)
                    if re.search(r'<title[^>]*>[^<]*(?:验证码|访问验证|安全验证|Just a moment|Access denied|Attention Required)',preview,re.I):
                        self.defer(host,14400,'需要人工验证')
                        raise FetchError('网站要求人工验证，已停止访问','restricted',0,14400)
                if not robots and mime not in ('text/html','application/xhtml+xml','application/pdf','application/json','text/plain','application/octet-stream','text/javascript','application/xml') and not raw.startswith(b'%PDF'):
                    raise FetchError('网页类型不在公开通知范围内','invalid')
                self.save_cache(key,target,mime,raw,r.getheader('ETag',''),r.getheader('Last-Modified',''))
                self.parts[key]=(target,raw,mime)
                return self.parts[key]
            except (OSError,http.client.HTTPException) as exc:
                raise transport_error(exc) from None
            finally:
                if conn:conn.close()
        raise FetchError('网页多次跳转，已停止','blocked')
