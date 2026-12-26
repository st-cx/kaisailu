"""Triage publicly discovered notices. These records cannot grant eligibility."""
from __future__ import annotations
import re
from datetime import date
from core.studio_decision import topics
from store import clock,stamp,get

DATE=re.compile(r'(?<!\d)(20\d\d)\s*[年./-]\s*(0?[1-9]|1[012])\s*[月./-]\s*(0?[1-9]|[12]\d|3[01])(?:日|\b|(?=\D))')
SHORT=re.compile(r'(?<![\d年])([1-9]|0[1-9]|1[012])月\s*([1-9]|0[1-9]|[12]\d|3[01])日')
END=re.compile(r'报名截止|截至|截止|报名时间|报名日期|提交时间|参赛时间|交件时间|报名方式|报送时间|提交期限|报名.{0,14}前|活动时间|竞赛时间|作品提交|开放答题|答题时间|考试时间|参赛截止|截止时间|deadline|registration closes',re.I)
EXCLUDED=re.compile(r'已结束|已截止|取消比赛|比赛取消|停止报名|暂停报名|面向中小学生|报名已满|closed for entries|call is closed',re.I)
RESHORTEN=re.compile(r'延期|延长|调整|更正|变动|变更|另行通知|待定|extended',re.I)

def timing(title,body,published,now=None):
    """Suppress likely past calls, without treating any extracted date as a registration fact."""
    today=(now or clock()).date()
    text=title+'\n'+body[:12000]
    if EXCLUDED.search(text[:700]) and not RESHORTEN.search(text[:700]):return 'past'
    days=[]
    try:pub=date.fromisoformat(published)
    except (TypeError,ValueError):pub=None
    for raw in (m for m in re.split(r'[\n。；;！]',text) if END.search(m)):
        for m in DATE.finditer(raw):
            try:days.append(date(*map(int,m.groups())))
            except ValueError:pass
        if pub and not DATE.search(raw):
            for m in SHORT.finditer(raw):
                try:
                    month,day=map(int,m.groups())
                    days.append(date(pub.year+int(pub.month>=10 and month<=3),month,day))
                except ValueError:pass
    if not days or RESHORTEN.search(text[:1400]):
        if pub and (today-pub).days>35 and not days:return 'old'
        return 'unknown'
    if max(days)<today:return 'past'
    return 'dated'

def fit(title,profile):
    field=profile.get('major','')
    interests=profile.get('interests',[])
    tags=set(topics(field+' '+' '.join(interests)))
    return [t for t in topics(title) if t in tags]+[x for x in interests if len(x)>1 and x in title]

def classify_lead(row,source,profile,plans,now):
    if row['local'] or row['kind'] not in ('call','rule','change'):return
    if source['kind']=='verify' or not source['enabled']:return
    campus=source['kind']=='campus'
    if campus and profile['school']!='wyu':return
    if re.search(r'仅限研究生|研究生专场|研究生专属',row['title']) and profile['level'] in ('本科','专科'):return
    monitor=row['event'] in plans
    owner=source['origin']=='user'
    relevance=fit(row['title'],profile)
    if not (monitor or campus or owner or relevance):return
    signal=timing(row['title'],row['snippet'],row['published'],now)
    if signal in ('old','past') and not (monitor and row['kind']=='change'):return
    if not (row['published'] or monitor or owner or signal=='dated'):return
    why='已加入备赛' if monitor else '自选来源' if owner else '学校新线索' if campus else '兴趣相关'
    return dict(id=row['id'],name=row['title'],date=row['published'],why=why,
                related='、'.join(dict.fromkeys(relevance))[:42],read=bool(row['snippet']),kind=row['kind'],
                score=20*monitor+12*(row['kind']=='change')+10*owner+7*campus+5*bool(relevance)+3*bool(row['snippet']))

def recent(c,profile,plans,now):
    found=[]
    sources={}
    for row in c.execute("""SELECT id,title,event,kind,source,published,local,substr(content,1,12000) AS snippet
        FROM articles WHERE first_seen>=? AND local=0 AND reviewed=0 AND kind IN ('change','call','rule')
        AND source NOT LIKE 'check-%' ORDER BY first_seen DESC LIMIT 100""",(int(now.timestamp())-21*86400,)):
        src=row['source']
        if src not in sources:sources[src]=c.execute('SELECT kind,origin,enabled FROM sources WHERE id=?',(src,)).fetchone()
        if not sources[src]:continue
        candidate=classify_lead(row,sources[src],profile,plans,now)
        if candidate:found.append(candidate)
    return sorted(found,key=lambda x:(x['score'],x['date']),reverse=True)[:6]
