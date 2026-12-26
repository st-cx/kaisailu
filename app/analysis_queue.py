"""Bounded, quota-aware queue of *references* to public material only."""
from __future__ import annotations
import re
from store import add_job,clock,stamp,get,load
from core.studio_rules import CASES,RULES
from core.studio_decision import fingerprint
from leads import timing

MAX_WAITING=48
LIFETIME=7*86400
AUTO="kind='ai' AND state='queued' AND priority<70"

def enabled(c):
    p=get(c,'ai')
    return p['enabled'] and p['auto'] and p['daily']>0

def stats(c):
    counts={r[0]:r[1] for r in c.execute("SELECT json_extract(payload,'$.task'),count(*) FROM jobs WHERE "+AUTO+" GROUP BY 1")}
    return dict(count=sum(counts.values()),advice=counts.get('advice',0))

def cancel(c,where,args=(),reason='待分析的材料已失效'):
    c.execute("UPDATE jobs SET state='cancelled',ended=?,message=?,payload='{}' WHERE "+AUTO+" AND ("+where+")",
              (stamp(),reason,*args))

def prune(c):
    cancel(c,'created<=?',(stamp()-LIFETIME,),'等待超过七天，已保留原文并取消分析')
    cancel(c,'id IN (SELECT id FROM jobs WHERE '+AUTO+' ORDER BY priority DESC,created DESC,rowid DESC LIMIT -1 OFFSET ?)',
           (MAX_WAITING,),'积压较多，已保留原文，优先处理备赛中的材料')

def public_source(c,ident):
    s=c.execute("SELECT * FROM sources WHERE id=? AND origin='builtin' AND enabled=1",(ident,)).fetchone()
    return s if s and (s['kind']!='campus' or get(c,'profile')['school']=='wyu') else None

def active_plan(c,key):
    if not key:return False
    r=c.execute('SELECT data FROM plans WHERE event=?',(key,)).fetchone()
    if not r:return False
    p=load(r[0])
    return bool(p['outcome']=='active' and not p.get('archived'))

AWARD_FACT=re.compile(r'评分标准|评分细则|评审要点|评审维度|分值|权重|满分|得分[占为]|占[比总]|创新点|亮点在于|(?:作品|团队|项目|装置|系统|平台|应用|产品|选手|该队|方案|设计|模型|作者|他们|[》」])[^。；\n]{0,26}?(?:用[一以手数]|利用|采用|实现|针对|结合|集成|通过|开发|运用|提供|围绕|解决|将.+与|创作|展示了|基于|聚焦|支持|搭建|设计了)|judging criteria|scor(?:ing|e) rubric|(?:team|design|project|work|entry|winner) .{0,48}(?:use[sd]|created|developed|combin\w+|illustrate\w*|focused on|demonstrate\w*)',re.I)

def award_passages(text):
    """Keep extracts about work or scoring. A roll of names alone has no analytical value."""
    parts=[]
    for sentence in re.split(r'[\n\r]+|(?<=[。！？])|(?<=[.!?])\s+',text):
        if len(sentence)>950 or re.search(r'学号|身份证|名单如下|学生姓名|参赛人员名单|联系方式|获奖人员|联系电话|指导教师姓名',sentence):continue
        if AWARD_FACT.search(sentence):parts.append(sentence.strip())
        if len(parts)>=30:break
    return '\n'.join(parts)[:10000]

def valid_article(c,a,dispatching=False):
    if not a or a['local'] or not a['content'] or len(a['content'])<80 or a['kind']=='news':return False
    s=public_source(c,a['source'])
    if not s:return False
    if a['kind']=='award' and not award_passages(a['content']):return False
    if dispatching and s['kind']=='verify':
        if s['last_at']<stamp()-30*3600 or s['status'] not in ('verified','partial'):return False
        row=c.execute('SELECT entry FROM verified WHERE event=?',(a['event'],)).fetchone()
        if not row:return False
        reg=load(row[0]).get('registration') or {}
        from core.studio_decision import due_info
        due,only,_=due_info(reg,get(c,'profile'))
        if due and (due.date()<clock().date() if only else due<=clock()):return False
    if s['kind']!='verify' and a['kind']=='call' and timing(a['title'],a['content'],a['published']) in ('old','past'):return False
    return True

def defer_article(c,ident,task):
    if not enabled(c):return
    a=c.execute('SELECT * FROM articles WHERE id=?',(ident,)).fetchone()
    if not valid_article(c,a):return
    if c.execute('SELECT 1 FROM insights WHERE article=? AND kind=? AND source_digest=?',(ident,task,a['digest'])).fetchone():return
    score={'change':25,'award':19,'rule':18,'call':16}.get(a['kind'],15)
    if active_plan(c,a['event']):score+=10
    data=dict(task=task,article=ident,source=a['source'],digest=a['digest'],auto=True)
    add_job(c,'ai',ident,data,tag='auto/'+task+'/'+ident,priority=score)
    prune(c)

def examples(key):
    """Only curated public case facts and rubric wording. No plan, interests or student details."""
    r=RULES.get(key,{})
    rubric=r.get('rubric',[])
    cases=CASES.get(key,[])
    if not (cases or rubric):return ''
    from store import catalogue
    rows=[catalogue()[key]['name'],r.get('edition','')]
    if rubric:
        rows+=['评分适用范围 · '+r['rubric_label'],*[f'{title} {n} 分' for title,n,_ in rubric]]
    if cases:rows+=['历史案例摘要',*[' · '.join(row[:3]) for row in cases]]
    return '\n'.join(rows)

def defer_examples(c,event):
    if not enabled(c) or not active_plan(c,event):return
    material=examples(event)
    if not material:return
    digest=fingerprint(material)
    if c.execute("SELECT 1 FROM insights WHERE event=? AND article='' AND kind='advice' AND source_digest=?",(event,digest)).fetchone():return
    payload=dict(task='advice',auto=True,event=event,examples=True,digest=digest)
    add_job(c,'ai',event,payload,tag='examples/'+event,priority=27)
    prune(c)

def usable(c,payload):
    if not enabled(c):return False
    if payload.get('examples'):
        event=payload['event']
        return active_plan(c,event) and fingerprint(examples(event))==payload.get('digest')
    if payload.get('article'):
        a=c.execute('SELECT * FROM articles WHERE id=?',(payload['article'],)).fetchone()
        return bool(a and a['source']==payload.get('source') and a['digest']==payload.get('digest') and valid_article(c,a,True))
    return bool(payload.get('task')=='discovery' and public_source(c,payload.get('source','')))
