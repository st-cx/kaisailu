"""Public notices, local imports and verified registration events are separate records."""
from __future__ import annotations
import copy
import hashlib
import re
import unicodedata
from datetime import date,timedelta
from urllib.parse import urlsplit,urljoin,unquote
from functools import lru_cache

from store import *
from core.studio_decision import fingerprint, CORRECTION, YOUTH, safe_link
from adapters.studio_revision import sections,MATCH
from transport import Reader,FetchError,Paused,checked_url
from platform_win import read_doc
from leads import fit,timing
import analysis_queue

COMPETITION=re.compile(r'竞赛|比赛|大赛|挑战赛|创意赛|杯|校赛|省赛|选拔赛|国赛|征集|三创赛|奥赛|数学建模|ACM|ICPC|MCM|Hackathon|Competition|Contest|Challenge|Awards',re.I)
CANDIDATE=re.compile(r'报名|延期|更正|通知|规则|章程|参赛|队伍|组队|征集|作品|公示|获奖|启动|赛程|选拔|规程|调整|说明|细则|指南|截止|公布|赛题|征稿|入围|Announcement|Call for|Deadline|Winners|Rules|Guidelines|Register|Submission',re.I)
AWARD=re.compile(r'公示|获奖|一等奖|评奖|入围|金奖|优秀作品|获奖名单|决赛结果|Outstanding|Winners|Finalists',re.I)
IGNORED=re.compile(r'开幕式|闭幕|颁奖|讲座|培训|师资|新闻报道|志愿者|招募评委|工作总结|成功举办|圆满落幕|圆满结束|赞助商|媒体报道|会议纪要|登录|注册账号|联系我们')
DATE_RX=re.compile(r'(?<!\d)(20\d\d)\s*[年./-]\s*(0?[1-9]|1[012])\s*[月./-]\s*(0?[1-9]|[12]\d|3[01])(?:日|\b|(?=\D))')
TAG_NAMES={'资格与组队':'资格','截止与流程':'时间','材料与规范':'材料','评分与答辩':'评分'}
ALIASES={'guide-14':['软创赛','软件创新大赛','软件创新赛'],'guide-13':['NCDA','东阳木雕','未来设计师'],
    'guide-20':['三创赛','三创','电子商务创新创意及创业'],'guide-6':['美赛','MCM','ICM','COMAP'],
    'guide-1':['数模国赛','数学建模国赛','高教社杯'],'guide-2':['计设','计算机设计大赛'],
    'guide-5':['中国软件杯','软件杯'],'guide-24':['市调大赛','正大杯'],'guide-21':['互联网+','国创赛'],
    'global-sony-single':['索尼摄影单幅','索尼世界摄影大赛单幅','单幅影像'],'global-ca-illustration':['CA国际插画'],
    'global-sony-series':['索尼系列影像','索尼世界摄影大赛系列'],
    'global-mit-cep':['MIT','气候能源'],'global-stgallen-ideas':['圣加仑'],'global-young-ones':['Young Ones']}

def norm(s):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',str(s)).casefold())

def readable(s):
    s=re.sub(r'(?:浏览|阅读|点击|访问)(?:量|次数|数)?\s*[:：]?\s*\d+\s*次?', '',s)
    return '\n'.join(' '.join(x.split()) for x in s.splitlines() if x.strip()).strip()[:105000]

def classify(title):
    if CORRECTION.search(title) or re.search(r'延期|更正|变更|延期至|postponed|amendment|deadline extended',title,re.I):return 'change'
    if AWARD.search(title):return 'award'
    if re.search(r'(?:成功参赛|参赛|晋级|录取|报名成功|获奖队伍|公示)名单|赛题原型|征集.{0,80}(?:赛题|合作伙伴|评委|命题单位|合作单位|出题单位)|通报|报名统计|报名.{0,15}按.{0,6}统计|赛前预备会',title):return 'news'
    if re.search(r'总决赛|晋级名单|晋级通知|参赛队伍名单',title) and not re.search(r'公开报名|报名启动|报名入口|招募参赛',title):return 'news'
    if re.search(r'招标|征集(?:学生)?赛题|赛题(?:服务费|征集|征询)|赛事承办|招募(?:合作|承办)单位|参赛手册|参赛总结|获奖证书',title):return 'news'
    if re.search(r'征集.{0,80}(?:技术需求|企业需求|项目需求|承办单位|评审专家)|(?:组织|招募).{0,12}评委|评审工作安排|师资培训',title):return 'news'
    if re.search(r'报名|注册|征稿|申报|征集|招募|参赛|registration|call for entries|invitation',title,re.I):return 'call'
    if COMPETITION.search(title) and re.search(r'(?:举办|开展|组织|启动).{0,95}(?:通知|公告|竞赛|大赛)|选拔赛的通知',title) and not IGNORED.search(title):return 'call'
    if re.search(r'章程|细则|评分|规程|规则|赛程|rubric|rules',title,re.I):return 'rule'
    return 'news'

@lru_cache(maxsize=1)
def names():
    candidates={}
    for k,e in catalogue().items():
        # Generic search aliases do not establish attribution to one track.
        aliases=[] if k in TRACKS else e.get('aliases',[])
        for label in [e['name'],*aliases,*ALIASES.get(k,[])]:
            key=norm(label)
            if len(key)>=4 or key in ('三创赛','美赛','软创赛','icpc'):candidates[key]=k
    return sorted(candidates.items(),key=lambda x:-len(x[0]))

def assign(title,fallback=''):
    value=norm(title)
    if '蓝桥杯' in value:
        if ('第十八届' in value or '第18届' in value or '2027' in value) and not re.search('青少年|中小学',value):
            visual=any(k in value for k in ('视觉艺术设计','交互设计','信息可视化设计'))
            model='智能装备数字化建模' in value
            if visual!=model and not re.search('软件赛|数字科技应用创新|电子赛',value):
                return 'lanqiao-visual' if visual else 'lanqiao-model'
        return 'yiri-dir-27'
    if '中国高校计算机大赛' in value and '大数据挑战赛' in value and '人工智能创意赛' not in value:return 'c4-data'
    if '挑战杯' in value:
        if '课外学术' in value:return 'guide-22'
        if '创业计划' in value:return 'guide-23'
    if '2027' in value and ('全国大学生英语竞赛' in value or 'neccs' in value):return 'english-neccs'
    if '码蹄杯' in value and ('2027' in value or '第九届' in value) and not re.search('职业院校|青少年',value):return 'mati-undergrad'
    if '全国大学生数据要素素质大赛' in value and '广东' in value:return 'data-gd'
    return next((k for word,k in names() if word in value),fallback)

def iso_day(s):
    for m in DATE_RX.finditer(s):
        try:return date(*(int(i) for i in m.groups())).isoformat()
        except ValueError:continue
    return ''

def release_day(text):
    m=re.search(r'(?:发布(?:于|日期|时间)?|发表(?:于|日期|时间)?|刊发时间|公示日期)\s*[:：]?\s*('+DATE_RX.pattern+')',text[:600])
    return iso_day(m[1]) if m else ''

def listing_day(text):
    # Some notices use stacked month-day and year labels inside the anchor.
    day=iso_day(text)
    if day:return day
    m=re.search(r'(?<![\d-])(\d{1,2})[-/](\d{1,2})\s+(20\d{2})(?!\d)',text)
    if m:return iso_day(f'{m[3]}-{m[1]}-{m[2]}')
    return ''

def kind_fresh(title,published,now=None):
    today=(now or clock()).date()
    if published:
        try:return -2<=(today-date.fromisoformat(published)).days<=100
        except ValueError:return False
    years=[int(x) for x in re.findall(r'(?<!\d)20\d\d(?!\d)',title)]
    return bool(years and max(years) in (today.year,today.year+1))

def excerpts(s):
    picks=[]
    for key,exp in MATCH.items():
        found=[]
        for line in re.split(r'(?<=[。！？；])|\n|(?<=\.) (?=[A-Z])',s):
            m=re.search(exp,line,re.I)
            if m and len(line)>=8:
                q=line[max(m.start()-48,0):m.end()+110].strip()
                if q not in found:found.append(q)
                if len(found)==3:break
        picks.extend({'label':TAG_NAMES[key],'quote':q} for q in found)
    return picks

def redact(s):
    s=re.sub(r'(?i)(?:https?://|www\.)\S+','[链接]',s)
    s=re.sub(r'[\w.+-]+@[\w.-]+\.\w+','[邮箱]',s)
    s=re.sub(r'(?<!\d)(?:\+?86[ -]?)?1[3-9]\d{9}(?!\d)|(?<!\d)\d{15,19}[xX]?(?!\d)','[号码]',s)
    s=re.sub(r'(?:电话|微信|联系人|邮箱|QQ|群号|指导老师|学号)[：: ]*[^\n，。]{1,65}','[联系信息]',s,flags=re.I)
    return s

def soup_of(raw):
    from bs4 import BeautifulSoup
    declared=re.search(br'charset\s*=\s*["\x27]?(gbk|gb2312|gb18030|big5|utf-8)',raw[:16000],re.I)
    encoding=declared[1].decode().lower() if declared else 'utf-8'
    if encoding in ('gb2312','gbk'):encoding='gb18030'
    dom=BeautifulSoup(raw.decode(encoding,'replace'),'html.parser')
    # Several university CMS templates wrap the entire article in a read-only form.
    # html.parser can nest an entire main under an unclosed nav checkbox.
    # Drop attributes and values, without discarding article descendants.
    for el in dom.select('input'):el.unwrap()
    for el in dom.select('script,style,noscript,iframe,svg,template,footer,nav,button,select,textarea,[hidden]'):el.decompose()
    for el in dom.find_all('form'):
        if el.select_one('#vsb_content,.v_news_content,article,.article-content,.wp_articlecontent') or el.get('name')=='_newscontent_fromname':el.unwrap()
        else:el.decompose()
    return dom

def document(raw,mime,name=''):
    if raw.startswith(b'%PDF-'):return name,readable(read_doc(raw)), ''
    if raw.startswith(b'PK') and name.lower().endswith('.docx'):return name,readable(read_doc(raw,'.docx')), ''
    if mime=='text/plain':return name,readable(raw.decode('utf-8-sig','replace')),''
    if mime not in ('application/xhtml+xml','text/html','text/plain'):raise FetchError('暂未识别该公告的正文格式','invalid')
    page=soup_of(raw)
    title=page.select_one('h1,.article-title,.tit h2,article h2') or page.title
    title=title.get_text(' ',strip=True)[:170] if title else name
    main=page.select_one('#vsb_content,.v_news_content,.article-content,.wp_articlecontent,.TRS_Editor,#zoom,.content-body') or page.select_one('article,main') or page.body or page
    for node in main.select('.footer,.copyright,.navigation,.breadcrumb,#footer,.related,.prev-next'):
        node.decompose()
    meta=page.select_one('meta[property="article:published_time"],meta[name="datePublished"],meta[name="PubDate"],time[datetime][itemprop="datePublished"],time[datetime][pubdate],time.published[datetime]')
    published=iso_day(meta.get('content') or meta.get('datetime') or '') if meta else ''
    if main.select_one('p'):
        # Preserve words split into spans by office editors. Keep block and table boundaries.
        for el in main.select('br,div,p,li,tr,h2,h3,h4,h5,section,td,th'):
            el.insert_after(' ' if el.name in ('td','th') else '\n')
        body=readable(main.get_text(''))
    else:body=readable(main.get_text('\n',strip=True))
    links=''.join(a.get_text('',strip=True) for a in main.select('a[href]')[:1500])
    lines=[t for t in body.splitlines() if len(re.sub(r'\s','',t))>=18 and not re.match(r'^(电话|地址|联系|版权|CopyRight|备案|邮编|当前位置)',t,re.I)]
    if len(body)<70 and (main.select_one('img,embed,object') or re.search(r'附件|下载|PDF',body,re.I)):
        raise FetchError('通知可能只含图片或附件，请打开原文并导入可读文件','empty')
    if not lines or (len(links)>len(body)*.76 and not re.search(r'[。！？]',body)):
        raise FetchError('仅识别到页面导航或链接，未核到通知正文','empty')
    if not published:published=release_day(body)
    if published and published>clock().date().isoformat():published=''
    if len(body)<70 or re.search(r'^\s*(?:统一身份认证|请先登录|请开启JavaScript|Just a moment|Access Denied)',body,re.I):
        raise FetchError('没有可分析的公告正文，可能需要登录或动态加载','empty')
    return title,body,published

@lru_cache(maxsize=1)
def watched_pages():
    return {n['url']:event for event in ADAPTERS for n in catalogue()[event]['notices'] if n.get('registration')}

def section_url(page,final):
    """Read at most one same-host public bulletin index. Do not submit search forms."""
    options=[]
    for a in page.select('a[href]')[:450]:
        label=norm(a.get('title') or a.get_text(' ',strip=True))
        if not re.fullmatch(r'(?:赛事|赛务|比赛|大赛|竞赛|最新|重要|相关|官方|通知)?(?:通知|公告|通知公告|参赛指南|赛事资讯|竞赛信息|竞赛动态|新闻公告|信息发布|news|notices|announcements)',label):continue
        try:u=checked_url(urljoin(final,a['href']))
        except ValueError:continue
        if urlsplit(u).scheme!='https' or url_host(u)!=url_host(final) or u.split('#')[0].rstrip('/')==final.split('#')[0].rstrip('/'):continue
        if '#' in u or re.search(r'login|logout|download|action=|[.]pdf',u,re.I):continue
        options.append((int(label in ('news','公告','通知')),u))
    return min(options)[1] if options else ''

def link_rows(raw,final,source,page=None):
    page=page or soup_of(raw)
    seen=set()
    out=[]
    for a in page.select('a[href]')[:1200]:
        picture=a.find('img',alt=True)
        title=' '.join((a.get('title') or a.get_text(' ',strip=True) or a.get('aria-label') or
                        (picture.get('alt','') if picture else '')).split())
        photo_card=url_host(final) in ('zg.fotobang.com','zg.cpanet.cn') and a['href'].startswith('/activity/')
        photo_when=''
        if photo_card:
            timing_node=a.parent.select_one('.imgbox02_time,.imgbox022_time')
            if not timing_node or '已截止' in timing_node.get_text():continue
            photo_when=iso_day(timing_node.get_text(' ',strip=True))
            if not photo_when or photo_when<clock().date().isoformat():continue
        if len(title)<7 or len(title)>240 or YOUTH.search(title) or IGNORED.search(title):continue
        if not photo_card and not (CANDIDATE.search(title) and (source['event'] or COMPETITION.search(title))):continue
        try:url=checked_url(urljoin(final,a['href']))
        except ValueError:continue
        if url.startswith('http://') and final.startswith('https://') and url_host(url)==url_host(final):
            url=checked_url('https://'+url[7:])
        if url==final or url in seen or url_host(url).removeprefix('www.')!=url_host(final).removeprefix('www.'):continue
        if re.search(r'\.(?:jpg|gif|png|mp4|mp3|exe|rar|zip|7z|xls[xm]?|doc|pptx?)(?:\?|$)',url,re.I):continue
        seen.add(url)
        context=a.find_parent(['li','tr','p','dd']) or a.parent
        surrounding=context.get_text(' ',strip=True)
        # Never present a call's closing date as its publication date.
        ds='' if photo_card or re.search('截止|截至|报名时间|deadline',surrounding,re.I) else listing_day(surrounding if len(surrounding)<len(title)+145 else title)
        if ds and ds>clock().date().isoformat():ds=''
        title=DATE_RX.sub('',title).strip(' -·|[]【】') or title
        event=watched_pages().get(url) or ('' if photo_card else assign(title,source['event']))
        kind='call' if photo_card else classify(title)
        out.append(dict(title=title[:180],url=url,event=event,published=ds,kind=kind,
                        fresh=bool(photo_when) or kind_fresh(title,ds),id=fingerprint([url])))
        if len(out)>=40:break
    return sorted(out,key=lambda r:(r['fresh'],r['kind'] in ('change','call','rule'),r['published']),reverse=True)

def ingest(c,source,item,local=False,at=None):
    """Keep a baseline and textual diffs. A listing cannot overwrite a richer detail."""
    ts=at or stamp()
    url=item.get('url','')
    body=readable(item.get('content',''))
    ident=item.get('id') or fingerprint([url] if url else [source['id'],item['title']])
    old=c.execute('SELECT * FROM articles WHERE id=?',(ident,)).fetchone()
    if not local and item.get('kind') in ('news','award') and not (old and old['content'] and not body):
        c.execute("UPDATE notifications SET active=0 WHERE id=? AND active=1",('new-'+ident,))
    if old and not body and old['content']:
        if norm(item['title'])!=norm(old['title']) and classify(item['title'])=='change':
            body=old['content']
        else:
            c.execute('UPDATE articles SET seen=? WHERE id=?',(ts,ident))
            return ident,'same'
    digest=hashlib.sha256((norm(item['title'])+'\n'+re.sub(r'\s+','',body)).encode()).hexdigest()
    if old and old['digest']==digest:
        c.execute("UPDATE articles SET seen=?,published=coalesce(nullif(?,''),published),kind=? WHERE id=?",
                  (ts,item.get('published',''),item.get('kind') or old['kind'],ident))
        return ident,'same'
    rev=old['revision'] if old else 1
    stage='new' if not old else 'enriched'
    new_sections=sections(body) if body else {}
    if old and old['content'] and old['digest']!=digest:
        analysis_queue.cancel(c,"subject=?",(ident,),"正文已变动，已取消旧版分析")
        c.execute('INSERT OR IGNORE INTO revisions VALUES(?,?,?,?,?,?)',
                  (ident,rev,old['seen'],old['title'],old['content'],old['sections']))
        c.execute('DELETE FROM revisions WHERE article=? AND version<?',(ident,rev-4))
        rev+=1
        stage='changed'
    event=item.get('event') or (old['event'] if old else '') or source.get('event','')
    kind=item.get('kind') or classify(item['title'])
    c.execute('''INSERT OR REPLACE INTO articles(id,event,source,url,title,published,kind,content,digest,first_seen,
      seen,revision,reviewed,sections,local) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
      (ident,event,source['id'],url,item['title'][:210],item.get('published') or (old['published'] if old else ''),
       kind,body,digest,old['first_seen'] if old else ts,ts,rev,0,compact(new_sections),int(local)))
    changed(c)
    prefs=get(c,'alerts')
    monitored=event and c.execute('SELECT 1 FROM plans WHERE event=?',(event,)).fetchone()
    if stage=='changed' and prefs['rules'] and (monitored or source.get('origin')=='user'):
        names=load(old['sections'],{})
        altered='、'.join(k for k in MATCH if names.get(k)!=new_sections.get(k))
        notify(c,'revision-'+ident+'-'+str(rev),'article',event,'通知已更新',item['title'][:80]+' · '+(altered or '正文变化，请核对内容'),0,ts)
    if not local and source.get('kind')!='verify' and kind in ('call','change','rule'):
        alert_id='new-'+ident
        fresh=item.get('fresh')
        signal=timing(item['title'],body,item.get('published',''),clock(ts))
        if signal in ('past','old') and not (kind=='change' and monitored):
            c.execute('UPDATE notifications SET active=0 WHERE id=?',(alert_id,))
        elif stage in ('new','enriched') and fresh and prefs['new'] and (body or (kind=='change' and monitored)):
            p=get(c,'profile')
            campus=source.get('kind')=='campus'
            has_basis=bool(item.get('published') or monitored or source.get('origin')=='user' or signal=='dated')
            if has_basis and (not campus or p['school']=='wyu') and (monitored or source.get('origin')=='user' or campus or fit(item['title'],p)):
                label='备赛相关的变更，请核对' if kind=='change' else '发现新通知，待核对'
                notify(c,alert_id,'news',event,label,item['title'][:120],1,ts)
    return ident,stage

def school_check(start,now,getter):
    from adapters.domestic_opening import SCHOOL,EDITION_PATTERN
    final,raw,mime=getter(SCHOOL)
    if url_host(final)!='www.wyu.edu.cn':raise FetchError('校内通知需要本人登录','login',0,43200)
    title,body,_=document(raw,mime)
    alltext=re.sub(r'\s+','',title+' '+body)
    if not (re.search(EDITION_PATTERN,alltext) and '校内选拔赛' in alltext and '电子商务' in alltext):
        raise ValueError('校内通知的届次或内容变化，请复核')
    dates=set()
    for m in re.finditer(r'(?:入库|校内报名)[^。；]{0,55}|[^。；]{0,60}(?:入库|校内报名)',alltext):
        for found in DATE_RX.finditer(m[0]):
            try:
                dt=date(*(int(i) for i in found.groups()))
                if start<dt<start+timedelta(days=200):dates.add(dt)
            except ValueError:pass
    if len(dates)!=1:raise ValueError('校内入库日期需再次核实')
    return dates.pop(),'已核到五邑大学校内入库通知',[SCHOOL]

def reader_text(reader,raw,kind='.pdf'):
    if not hasattr(reader,'_documents'):reader._documents={}
    key=(hashlib.sha256(raw).digest(),kind)
    if key not in reader._documents:reader._documents[key]=read_doc(raw,kind)
    return reader._documents[key]

def verify(reader,event,wyu=True):
    def parse(raw,kind='.pdf'):return reader_text(reader,raw,kind)
    from adapters.adapters_a import ncda,software
    from adapters.domestic_opening import build
    from adapters.international_watch import ADAPTERS as INTERNATIONAL
    template=next(n for n in catalogue()[event]['notices'] if n.get('registration'))
    adapter=ADAPTERS[event]
    when=clock()
    if adapter=='tracked':
        from adapters.track_watch import reviewed
        row=reviewed(event,reader.fetch,parse)
    elif adapter=='sanchuang':
        def campus(start,now,fetch):
            if not wyu:return None,'当前仅核对全国组委会',[]
            try:return school_check(start,now,fetch)
            except Paused:raise
            except (FetchError,ValueError) as exc:return None,str(exc)[:95],[]
        row,detail=build(campus,when,reader.fetch,parse)
        if wyu and not row['registration'].get('wyu_verified'):
            prev=template['registration']
            for k in ('wyu_closes_at','wyu_deadline_label','wyu_date_only'):
                if k in prev:row['registration'][k]=prev[k]
            row['campus_issue']=detail
            row['registration']['evidence_urls'].extend(u for u in prev['evidence_urls'] if url_host(u).endswith('wyu.edu.cn'))
    elif adapter in ('ncda','software'):
        row=(ncda if adapter=='ncda' else software)(reader.fetch,parse,when)
        if adapter=='software':
            from adapters.adapters_a import SW_NOTICES
            records=load(reader.parts[SW_NOTICES][1])['data']['rows']
            if any(CORRECTION.search(t.get('title','')) and '第二十届' in t.get('title','') for t in records):
                raise ValueError('最新公告中包含时间或规则调整，须核对后再确认')
    else:row=INTERNATIONAL[adapter](reader.fetch,parse)[0]
    reg=row.get('registration')
    if not reg:raise ValueError('报名入口和赛道尚未匹配')
    reg['verified_at']=clock().isoformat(timespec='seconds')
    reg['evidence_urls']=list(dict.fromkeys([row['url'],*reg.get('evidence_urls',[])]))
    if template['registration'].get('track'):reg.setdefault('track',reg['edition'])
    if reg['edition']!=template['registration']['edition']:raise ValueError('发现新一届公告，需要核对新规则')
    return dict({**template,**row},collection_status='ok',registration_issue='',superseded=False)

def queue_read(c,item,source_id,manual=False):
    urgent=item.get('kind')=='change' or source_id.startswith(('wyu-','src-'))
    add_job(c,'read',item['id'],dict(source=source_id,manual=manual),priority=78 if manual else 32 if urgent else 23)

def maybe_analyze(c,article,task='extract'):
    analysis_queue.defer_article(c,article,task)

def save_read(c,source,item,manual=False):
    ident,stage=ingest(c,source,item)
    relevant=item.get('fresh') and (item['kind']!='call' or timing(item['title'],item.get('content',''),item.get('published','')) not in ('old','past'))
    if source['origin']=='builtin' and (source['kind']=='verify' or relevant) and item['kind']!='news' and stage!='same':
        maybe_analyze(c,ident,'advice' if item['kind']=='award' else 'extract')
    return ident,stage


def body_from_adapter(reader,row):
    reg=row['registration']
    candidates=[u for u in reg['evidence_urls'] if urlsplit(u).path.lower().endswith('.pdf')]+[row['url']]
    for url in candidates:
        cached=reader.parts.get(checked_url(url))
        if not cached:continue
        _,raw,mime=cached
        try:
            if raw.startswith(b'%PDF-'):body,published=readable(reader_text(reader,raw)),''
            elif reg.get('category_policy')=='neccs-c':
                from adapters.track_watch import neccs_text
                body,published=readable(neccs_text(soup_of(raw))),''
            else:_,body,published=document(raw,mime,row['title'])
            if len(body)>160:return url,body,published
        except (FetchError,ValueError):continue
    return '','',''

def read_article(reader,source,item):
    final,raw,mime=reader.fetch(item['url'])
    if url_host(final).removeprefix('www.')!=url_host(item['url']).removeprefix('www.'):
        raise FetchError('正文跳转到了另一个域名，需要确认来源','blocked')
    title,body,pub=document(raw,mime,item['title'])
    title=item['title'] if item.get('kind') and item['kind']!='news' else title
    if not body or len(body)<45:raise FetchError('公开内容不足，无法分析正文','empty')
    day=pub or item.get('published','')
    kind=classify(title)
    if kind=='call' and re.search('赛题详情敬请期待|报名尚未开始|报名时间另行通知|仅面向出题单位|仅面向承办单位',body):kind='news'
    if url_host(item['url']) in ('zg.fotobang.com','zg.cpanet.cn') and item['kind']=='call':kind='call'
    return dict(item,title=title or source['name'],published=day,content=body,kind=kind,fresh=kind_fresh(title,day) or kind=='call' and item.get('fresh',False) and not day)

def c4_archive(page,source):
    """Keep each inline track notice separate. The signed date belongs to that notice alone."""
    if source['id']=='extra-c4-data':
        article=page.select_one('.really')
        paragraphs=article.find_all('p',recursive=False) if article else []
        lines=[]
        heads=[]
        signed=''
        for p in paragraphs:
            line=p.get_text('',strip=True)
            if not line:continue
            if not lines or len(heads)==len(lines) and len(heads)<3:
                if p.find('strong') and len(line)<=65:heads.append(line)
            lines.append(line)
            if DATE_RX.fullmatch(line):
                signed=iso_day(line)
                break
        title=''.join(heads)
        if '大数据挑战赛' not in title or not signed or len(lines)<3:
            raise FetchError('大数据挑战赛公告的标题或落款日期待查','review')
        body=readable('\n'.join(lines))
    else:
        first=page.select_one('.banner-item .info-text')
        title=first.get_text(' ',strip=True) if first else ''
        if not title or not re.search('人工智能创意赛|C4-AI',title,re.I):return []
        body=title
        signed=release_day(title)
    kind=classify(title)
    fresh=kind not in ('award','news') and kind_fresh(title,signed)
    return [dict(id=fingerprint([source['id'],title]),url=source['url'],title=title[:180],
                 published=signed,kind=kind,content=body,event=source['event'],fresh=fresh)]


def interpret_page(reader,source,manual=False):
    final,raw,mime=reader.fetch(source['url'])
    if url_host(final).removeprefix('www.')!=url_host(source['url']).removeprefix('www.'):
        raise FetchError('页面跳转到其他域名，需重新确认','blocked')
    if source['kind']=='article':
        title,body,published=document(raw,mime,source['name'])
        if len(body)<45:raise FetchError('没有核到正文，稍后再试','empty')
        if YOUTH.search(title):raise FetchError('标题涉及中小学活动，请自行复核报名范围','historic')
        row=dict(url=source['url'],title=title or source['name'],published=published,kind=classify(title),content=body,
                 fresh=kind_fresh(title,published),event=source['event'] or 'local-'+source['id'])
        return [row]
    if mime not in ('application/xhtml+xml','text/html'):
        raise FetchError('该页面不是公告列表，可改为跟踪单份通知','invalid')
    page=soup_of(raw)
    if source.get('origin')=='builtin' and source.get('id')=='extra-c4-data':
        return c4_archive(page,source)
    items=link_rows(raw,final,source,page)
    if items:return items
    if source.get('origin')=='builtin' and source.get('id')=='list-yiri-dir-26':
        headlines=c4_archive(page,source)
        if headlines:return headlines
    if source.get('origin')=='builtin':
        index=section_url(page,final)
        if index:
            to,data,kind=reader.fetch(index)
            if url_host(to)!=url_host(final) or kind not in ('text/html','application/xhtml+xml'):
                raise FetchError('公告目录跳转或格式不符，需要复核','review')
            return link_rows(data,to,source)
    threshold=180 if url_host(final) in ('www.raicom.com.cn','www.milan-aap.org.cn') else 100
    if len(page.get_text(' ',strip=True))<threshold and re.search(br'<script\b|id=["\x27](?:root|app)',raw,re.I):
        raise FetchError('页面依赖脚本，静态响应没有可核对的公告内容','dynamic')
    return []

def trigger_discovery(c,source,items):
    """The AI can choose existing row IDs. It can never propose a network target."""
    if source['origin']!='builtin' or len(items)<3:return
    cfg=get(c,'ai')
    from intelligence import today_count
    if not cfg['auto'] or not cfg['enabled'] or today_count(c)>=cfg['daily']:return
    subset=[x['id'] for x in items if x['fresh'] and not x.get('content')][:20]
    if len(subset)<3:return
    signature=fingerprint(subset)
    if get(c,'screen/'+source['id'])==signature:return
    add_job(c,'ai',source['id'],dict(task='discovery',source=source['id'],auto=True,ids=subset),tag='select/'+signature,priority=17)
    analysis_queue.prune(c)

def summarize(rows):
    return {'added':sum(1 for _,status in rows if status=='new'),'modified':sum(1 for _,status in rows if status=='changed')}

def run_source(store,reader,source,manual=False):
    key=source['event']
    if source['kind']=='verify':
        with store.db() as c:wyu=get(c,'profile')['school']=='wyu'
        verified=verify(reader,key,wyu)
        url,body,published=body_from_adapter(reader,verified)
        partial=bool(verified.get('campus_issue'))
        saved=[]
        with store.db(True) as c:
            c.execute('INSERT OR REPLACE INTO verified VALUES(?,?,?)',(key,compact(verified),stamp()))
            if body:
                item=dict(title=verified['title'],kind='call',event=key,published=published or verified.get('published',''),
                          url=url,content=body,fresh=True)
                saved.append(save_read(c,source,item,manual))
            if key in TRACKS:
                # A change to the conditions or rubric matters even when the cover page is unchanged.
                from core.tracks import EVIDENCE
                for page,_ in EVIDENCE[key][1:]:
                    part=reader.parts.get(checked_url(page))
                    if not part:continue
                    _,data,mime=part
                    if data.startswith(b'%PDF-'):
                        title,body,pub=verified['title']+' · 报名缴费通知',readable(reader_text(reader,data)),''
                    else:title,body,pub=document(data,mime,verified['title'])
                    if len(body)<60:continue
                    aux=dict(id=fingerprint(['support',key,page]),title=title or verified['title'],
                        url=page,event=key,published=pub,content=body,kind='rule')
                    saved.append(ingest(c,source,aux))
            changed(c)
        detail=('组委会入口已核。校内待核 · '+verified['campus_issue'] if partial else '已逐项核对本届规则、报名时间与入口')
        if ADAPTERS.get(key)=='tracked':
            from core.tracks import RULES
            detail={'campus_check':'已核全国平台类别和时间上限，本校开设与校内截止待确认',
                    'sessions':'已核组委会赛程和缴费原件，需本人在官网核实场次及校内流程',
                    'regional':'已核赛区时间和组队要求，登录后再核赛题及校内流程',
                    'organizer':'主办方已公布规则和开放时段，提交系统需本人登录核对',
                    'amended':'已交叉核对专项简章和延期通知，时间一致，个人条件另核',
                    'email':'已核投稿说明、规格和截止，不代发邮件',
                    'paid':'已核赛事规则与常规截止日，付款前复核系统日期和费用'}.get(RULES[key]['role'],'已核当届规则、时间与公开提交说明')
        return dict(status='partial' if partial else 'verified',detail=detail,hits=1,**summarize(saved))
    items=interpret_page(reader,source,manual)
    if not items:return dict(status='empty',detail='网页可读取，未找到符合条件的通知',hits=0,added=0,modified=0)
    saved=[]
    with store.db(True) as c:
        for item in items:saved.append(save_read(c,source,item,manual))
        if source['kind']!='article':
            trigger_discovery(c,source,items)
            limit=3 if manual or source['kind']=='campus' else 2
            candidates=[]
            for item,(ident,stage) in zip(items,saved):
                if item['kind']=='news' or item['url'] in watched_pages():continue
                row=c.execute("""SELECT length(a.content) AS size,coalesce(d.at,0) AS checked,
                        EXISTS(SELECT 1 FROM plans p WHERE p.event=a.event) AS pinned
                        FROM articles a LEFT JOIN doc_checks d ON a.id=d.article WHERE a.id=?""",(ident,)).fetchone()
                if not item['fresh'] and not (row['pinned'] and item['kind']=='change'):continue
                age=stamp()-row['checked']
                refresh_after=8*3600 if row['pinned'] or item['kind']=='change' else 3*86400
                if not manual and stage=='same' and age<refresh_after:continue
                boost=20*row['pinned']+10*(item['kind']=='change')+4*(not row['size'])+2*(item['kind']=='call')
                candidates.append((-boost,row['checked'],ident,item))
            for *_,item in sorted(candidates,key=lambda r:r[:2])[:limit]:queue_read(c,item,source['id'],manual)
        if source['kind']=='article' and not key:
            c.execute('UPDATE sources SET event=? WHERE id=?',(items[0]['event'],source['id']))
    fresh=sum(i.get('fresh',False) for i in items)
    if source['kind']=='article':
        detail='已提取公告正文，入口与个人资格仍需核对'
        status='document'
    elif fresh:
        detail=f'核到 {len(items)} 条标题，近期候选 {fresh} 条，尚未证明可报名'
        status='notices'
    else:
        detail=f'{len(items)} 条往期或日期不明的消息，未核到近期报名'
        status='historic'
    return dict(status=status,detail=detail,hits=len(items),**summarize(saved))

def article_changes(c,r):
    if r['revision']<=1:return []
    prev=c.execute('SELECT * FROM revisions WHERE article=? ORDER BY version DESC LIMIT 1',(r['id'],)).fetchone()
    if not prev:return []
    before,after=load(prev['sections']),load(r['sections'])
    a,b=excerpts(prev['content']),excerpts(r['content'])
    diffs=[]
    for k,label in TAG_NAMES.items():
        if before.get(k)==after.get(k):continue
        old=[x['quote'] for x in a if x['label']==label and x not in b]
        new=[x['quote'] for x in b if x['label']==label and x not in a]
        diffs.append(dict(key=k,before=old[:2],after=new[:2],at=prev['at']))
    if not diffs:
        import difflib
        old=re.split(r'(?<=[。！？；])|\n',prev['content'])[:500]
        new=re.split(r'(?<=[。！？；])|\n',r['content'])[:500]
        for op,a1,a2,b1,b2 in difflib.SequenceMatcher(None,old,new).get_opcodes():
            if op!='equal':
                diffs.append(dict(key='通知',before=[' '.join(old[a1:a2])[:210]],after=[' '.join(new[b1:b2])[:210]],at=prev['at']))
                break
    return diffs

def clean_reason(exc):
    if isinstance(exc,FetchError):return str(exc)[:140]
    if isinstance(exc,ValueError) and re.search('[\u4e00-\u9fa5]',str(exc)):
        reason=re.split(r'[:：]|https?://',str(exc))[0]
        return reason[:125] if len(reason)>4 else '公开页面的字段变化，需重新确认'
    return '未能核实本次内容，请对照原文'

def record_run(store,source,reader,metrics,error=None):
    ts=stamp()
    elapsed=int((time.monotonic()-reader.start)*1000)
    ok=metrics['status'] in ('verified','partial','notices','document')
    healthy=ok or metrics['status'] in ('historic','empty')
    with store.db(True) as c:
        profile=get(c,'performance')
        pinned=source['event'] and c.execute('SELECT 1 FROM plans WHERE event=?',(source['event'],)).fetchone()
        interval=profile['interval']*3600
        if source['kind']=='verify':interval=min(interval,16*3600)
        if source['kind']=='index' and not pinned:interval=max(36*3600,interval*3)
        if source['kind']=='campus' and not pinned:interval=max(12*3600,interval)
        if pinned:interval=min(8*3600,interval)
        fail=0 if healthy else source['fail']+1
        required=error.retry if isinstance(error,FetchError) else 0
        delay=interval if healthy else max(required,min(48*3600,1800*2**min(6,fail-1)))
        if metrics['status'] in ('login','restricted','blocked'):delay=max(delay,12*3600)
        if metrics['status'] in ('empty','dynamic'):delay=max(delay,18*3600)
        if metrics['status']=='historic':delay=max(delay,24*3600)
        if metrics['status']=='partial':delay=max(delay,8*3600)
        cool=max(required,0 if healthy else min(600,delay))
        if metrics['status'] in ('login','restricted','blocked'):cool=delay
        c.execute('''UPDATE sources SET status=?,detail=?,last_at=?,next_at=?,hits=?,fail=?,cool_until=?,
            valid_at=CASE WHEN ? THEN ? ELSE valid_at END WHERE id=?''',
            (metrics['status'],metrics['detail'],ts,ts+delay,metrics['hits'],fail,ts+cool if cool else 0,
             int(ok),ts,source['id']))
        c.execute('''INSERT INTO runs(source,at,status,detail,hits,added,modified,bytes,requests,cached,ms)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)''',(source['id'],ts,metrics['status'],metrics['detail'],metrics['hits'],
                metrics['added'],metrics['modified'],reader.stats['bytes'],reader.stats['requests'],reader.stats['cached'],elapsed))
        changed(c)
    return {**metrics,**reader.stats,'ms':elapsed}

def process_source(store,source,reader,manual=False):
    error=None
    try:metrics=run_source(store,reader,source,manual)
    except Paused as exc:
        # A deferred run did use bandwidth but did not invalidate the last verified snapshot.
        if reader.stats['bytes'] or reader.stats['requests']:
            with store.db(True) as c:
                c.execute("""INSERT INTO runs(source,at,status,detail,bytes,requests,cached,ms)
                    VALUES (?,?,?,?,?,?,?,?)""",(source['id'],stamp(),'paused',clean_reason(exc),reader.stats['bytes'],
                        reader.stats['requests'],reader.stats['cached'],int(1000*(time.monotonic()-reader.start))))
        raise
    except (FetchError,ValueError,KeyError,IndexError,TypeError,AttributeError) as exc:
        error=exc
        metrics=dict(status=exc.kind if isinstance(exc,FetchError) else 'review',detail=clean_reason(exc),hits=0,added=0,modified=0)
    return record_run(store,source,reader,metrics,error)
