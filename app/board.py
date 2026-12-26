"""Read models for the desktop. One projection drives eligibility, searches, plans and reminders."""
from __future__ import annotations

from datetime import date,datetime,timedelta
from functools import lru_cache
import collections
import copy
import re
import secrets
import threading
from urllib.parse import urlsplit

from store import *
from core.studio_decision import decision,adjust,fingerprint,topics,OUTCOME,SKILL,END_STATES,STATES,match_projects
from core.studio_plan import view,conflicts,alerts,export_calendar,active_stage,STEPS,next_dates,final_day,deadline_label
from core.studio_rules import history,CASES,guide_index
from core.eligibility import timestamp
from intake import ALIASES,norm,excerpts,article_changes,kind_fresh
from portfolio import all_projects,KINDS,RIGHTS,shortlist
from local_rules import annotate
from leads import recent
from core.schedule import commitments,week,admission

LIMITS={'level':('','本科','专科','研究生'),'degree':('','master','doctor'),
        'school_region':('mainland','hk','mo','tw')}
DIRECTIONS=[
 ('计算机|软件|信息安全|数字媒体技术|人工智能|网络工程|大数据|物联网|通信工程',['软件','AI','移动端','数据分析','机器人']),
 ('数学|统计|数据科学|金融工程',['数学','建模','数据分析','研究']),
 ('电子商务|经济|金融|会计|营销|工商|管理|物流',['电商','创业','运营','管理','调研','数据分析']),
 ('摄影|编导|新闻|传播|广播|影视|媒体艺术',['摄影','影像','视频','调研','广告']),
 ('外语|语言|英语|翻译|商务英语',['英文','外语','学习']),
 ('艺术|动画|美术|设计|服装|建筑|纺织',['设计','文创','创意','视觉','建模','插画']),
 ('电子|自动化|机械|电气|机电|智能制造|工业工程',['机器人','软件','硬件','能源','建模']),
 ('化学|生物|环境|材料|能源',['研究','环境','能源','数据分析']),
 ('教育|师范|心理',['学习','调研','研究','设计'])]
LEVELS={'wyu':'五邑大学','national':'全国通用'}
RANK={'personal':6,'open':9,'conditional':8,'missing':7,'today':6,'upcoming':5,'review':4,'watch':2,'changed':2,'closed':1,'ineligible':0,'other':0}
SHORT={'guide-20':'全国大学生电子商务三创赛','guide-6':'美国大学生数学建模竞赛','guide-13':'未来设计师 · 东阳木雕专项',
       'global-young-ones':'Young Ones 学生创意奖','global-mit-cep':'MIT 气候与能源创新赛','global-ca-illustration':'CA 国际插画大赛',
       'global-stgallen-ideas':'圣加仑全球创意大赛','global-sony-single':'索尼世界摄影大赛 · 单幅',
       'air-expo':'中国航展摄影大展','air-photo':'航空摄影大赛','data-gd':'数据要素素质大赛 · 广东',
       'global-cosmo':'Cosmo Hacks · 大学组','global-ca-photography':'CA 国际摄影大赛','global-ca-design':'CA 国际设计大赛'}
ACTIVE_HINTS=('open','conditional','missing')
FAIL_STATES=('review','login','restricted','blocked','invalid','tls','failed','timeout','empty','offline','cooldown','oversize')

def profile_from(data):
    p={k:choice(data.get(k,DEFAULTS['profile'][k]),opt) for k,opt in LIMITS.items()}
    p['major']=text(data.get('major'),64)
    name=text(data.get('school_name'),55)
    p['school']='wyu' if name in ('五邑大学','五邑','WYU','wyu') else 'national'
    p['school_name']='五邑大学' if p['school']=='wyu' else name
    if p['school']=='wyu':p['school_region']='mainland'
    if p['level']!='研究生':p['degree']=''
    p.update({k:number(data.get(k,0),0,m) for k,m in [('skill',3),('grade',8),('hours',80)]})
    busy=text(data.get('busy_until'),10)
    if busy:busy=date.fromisoformat(busy).isoformat()
    p['busy_until']=busy
    if busy and not 2000<=date.fromisoformat(busy).year<=2100:raise ValueError('请核对忙碌期的年份')
    picks=data.get('weekdays') or []
    if not isinstance(picks,list) or len(picks)>7:raise ValueError('可用星期不正确')
    p['weekdays']=sorted({number(day,0,6) for day in picks})
    start=text(data.get('study_time'),5)
    if start and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',start):raise ValueError('请填写有效的时间')
    p['study_time']=start
    room=24*60-(int(start[:2])*60+int(start[-2:]) if start else 0)
    if p['hours']*60>room*(len(p['weekdays']) or 7):raise ValueError('可用日和开始时间容不下每周时长，请提前开始、增加日期或调整时长')
    interests=data.get('interests',[])
    if isinstance(interests,str):interests=re.split(r'[,，、/\s]+',interests)
    if not isinstance(interests,list):raise ValueError('兴趣格式有误')
    p['interests']=list(dict.fromkeys(text(x,20) for x in interests if x))[:14]
    return p

def compact_decision(d):
    return {k:d[k] for k in ('key','name','short','category','state','label','available','open','edition','due','only','campus','deadline','display_deadline','why',
                              'checked','days','tags','work','score','reasons','fee','route','needs_team','guide','reuse_hint','active_plan','search','feed','published','source','has_case','has_rubric','unchecked','check_hint')}

def row_summary(r):
    return dict(id=r['id'],title=r['title'],kind=r['kind'],source=r['source'],event=r['event'],url=r['url'],
        published=r['published'],revision=r['revision'],reviewed=r['reviewed'],seen=r['seen'],local=bool(r['local']),
        can_read=bool(r['has_content']),digest=r['digest'])

def is_campus_notice(n):
    return n.get('campus_only') or (n.get('registration') or {}).get('school_id')=='wyu'

def data(c):
    projects=all_projects(c)
    profile=get(c,'profile')
    plans={r[0]:load(r[1]) for r in c.execute('SELECT event,data FROM plans')}
    answers={r[0]:load(r[1]) for r in c.execute('SELECT event,data FROM answers')}
    feedback=[dict(event=x[0],tags=load(x[1]),outcome=x[2],at=x[3],notes=x[4])
              for x in c.execute('SELECT event,tags,outcome,at,notes FROM feedback ORDER BY id DESC LIMIT 50')]
    sources={s['event']:dict(s) for s in c.execute("SELECT * FROM sources WHERE kind='verify'")}
    overrides={s[0]:load(s[1]) for s in c.execute('SELECT event,entry FROM verified')}
    docs=collections.defaultdict(list)
    for item in c.execute("""SELECT id,event,source,title,url,published,kind,seen,revision,reviewed,local,
        digest,length(content)>0 as has_content,sections FROM articles WHERE event!='' ORDER BY seen DESC LIMIT 1800"""):
        docs[item['event']].append(dict(item))
    facts={r[0].split('/',1)[1]:load(r[1]) for r in c.execute("SELECT key,value FROM kv WHERE key LIKE 'fact/%'")}
    quoted={}
    for event_rows in docs.values():
        for article in event_rows[:16]:
            if article['event'] not in plans and not article['local'] or not article['has_content']:continue
            body=c.execute('SELECT content FROM articles WHERE id=?',(article['id'],)).fetchone()
            if body:quoted[article['id']]=excerpts(body[0])
    return dict(profile=profile,projects=projects,plans=plans,answers=answers,sessions=get(c,'sessions',{}),feedback=feedback,sources=sources,overrides=overrides,docs=docs,facts=facts,quoted=quoted)

def direction(profile):
    fields=set(topics(profile['major']))
    for pattern,tags in DIRECTIONS:
        if re.search(pattern,profile['major'],re.I):fields.update(tags)
    interests=set(profile['interests'])|set(topics(' '.join(profile['interests'])))
    return fields,interests

def simple_note(row):
    return dict(id=row['id'],title=row['title'],url=row['url'],stage={'change':'变更与补充','award':'结果与名单'}.get(row['kind'],'待复核'),
                published=row['published'],source='本机材料' if row['local'] else '新增公告',source_id=row['source'],category='自选通知')

def normalized(s):
    return re.sub(r'\s+',' ',str(s or '')).strip()[:190]

def rank(d,profile,feedback,major,interests):
    tags=set(d['tags'])
    shared=sorted(major.intersection(tags))
    interest=sorted(interests.intersection(tags)) or [x for x in profile['interests'] if x and x.casefold() in d['name'].casefold()]
    reasons=[]
    base=40 if d['key'] in ADAPTERS else 28
    if shared:
        base+=min(21,len(shared)*6+6)
        reasons.append('专业相关 · '+'、'.join(shared[:2]))
    if interest:
        base+=min(22,len(interest)*6+8)
        reasons.append('兴趣匹配 · '+'、'.join(interest[:2]))
    if d['campus']:base+=4
    row=dict(id=d['key'],match_score=base,reason='')
    adjust(row,d,profile,feedback)
    d['score']=row['match_score']
    top=next(iter(d['projects']),{}) if d['state'] not in ('closed','other','ineligible') else {}
    d['reuse_hint']=dict(name=top.get('name',''),mode=top.get('mode',''),step=top.get('next_step',''))
    todo=[q for q in d.get('check',{}).get('rows',[]) if q['value']=='unknown']
    d['unchecked']=len(todo)
    d['check_hint']=todo[0]['text'] if todo else ''
    d['fee']=d['rule'].get('fee','')
    d['route']=d['rule'].get('role','')
    d['needs_team']=bool(d['rule'].get('team',(1,))[0]>1 and d['state']!='open')
    d['guide']=next(iter(d['materials']),'') if d['available'] else d['why']
    d['reasons']=reasons+row.get('personal',[])
    if not d['reasons']:d['reasons']=['按报名状态和已核日期排序，补充个人资料可进一步匹配']

def select_sitting(notice,now,preferred='',locked=''):
    """Each deadline belongs to one round. Never silently move a saved plan forward."""
    reg=notice.get('registration') or {}
    choices=reg.get('sessions') or []
    if not choices:return notice,[]
    available=[s for s in choices if timestamp(s.get('closes_at')) and timestamp(s['closes_at'])>now]
    current=preferred or locked
    target=next((s for s in choices if s['track']==current),None)
    if not target:target=available[0] if available else choices[-1]
    if current and current!=target['track']:
        notice=dict(notice,local_issue='此前选择的场次已变动，请核实新场次后再安排。')
    options=[dict(track=s['track'],day=s['closes_at'][:10],closed=s not in available) for s in choices]
    return dict(notice,registration=dict(reg,**target)),options

class Board:
    def __init__(self,c,now=None):
        self.now=now or clock()
        self.revision=get(c,'revision')
        self.data=s=data(c)
        self.profile=profile=s['profile']
        self.leads=recent(c,profile,s['plans'],self.now)
        linked=bool(get(c,'project_index',''))
        self.index=dict(linked=linked,auto=linked and get(c,'project_auto',True),count=len(shortlist(c)) if linked else 0,at=get(c,'project_scanned',0))
        self.major,self.interests=direction(profile)
        fact_keys=collections.defaultdict(list)
        for record in s['facts'].values():
            fact_keys[record['event']].append(fingerprint([record[j] for j in ('doc','digest','levels','grades','majors','minimum','maximum','materials','memo')]))
        self.assess_profile=dict(profile,_checks=s['answers'],_facts=fact_keys)
        latest={}
        for outcome in s['feedback']:latest.setdefault(outcome['event'],outcome)
        self.feedback=[r for r in latest.values() if r['outcome']!='active']
        self.project_by_id={p['id']:p for p in s['projects']}
        self.rows={}
        self.items=[]
        self.events={}
        self.plans=[]
        self.plan_map={}
        self.deadline=stamp()+60
        self.memo={}
        for key in dict.fromkeys([*catalogue(),*s['docs'],*s['plans']]):
            self._project(key)
        reserved=commitments(self.plans,self.now)
        self.week=week(self.profile,self.plans,self.now)
        if reserved and profile.get('hours'):
            for row in self.items:
                d=self.rows[row['key']]
                admission(d,self.profile,reserved,self.now)
                row['score']=d['score']
        self.items.sort(key=lambda d:(-RANK.get(d['state'],0),-d['score'],d['days'] if d['days'] is not None else 99999,d['key']))
        self.plans.sort(key=lambda p:(p['inactive'],not p['changes'],p['d']['deadline'] or '9999',p['plan']['created']))
        self.warnings=conflicts(self.plans,profile,self.now)

    def _project(self,key):
        s=self.data
        now=self.now
        docs=s['docs'].get(key,[])
        plan=s['plans'].get(key)
        template=catalogue().get(key)
        if template:
            notes=[n for n in template['notices'] if self.profile['school']=='wyu' or not is_campus_notice(n)]
            event=dict(template,notices=notes)
        else:
            notes=[simple_note(r) for r in docs[:10]]
            name=docs[0]['title'] if docs else (plan or {}).get('title','待核通知')
            event=dict(id=key,name=name,aliases=[],notices=notes)
        missing=not notes
        if missing:
            if not plan:return
            notes=[dict(title=plan['title'],url='',source='请检查当前学校')]
            event=dict(event,notices=notes)
        check_source=s['sources'].get(key,{})
        updated=s['overrides'].get(key)
        if updated:
            notes[:]=[updated if n.get('registration') and n.get('source_id')==updated.get('source_id') else n for n in notes]
        anchor=(plan or {}).get('baseline',{}).get('anchor') or {}
        choices=[]
        for i,n in enumerate(notes):
            reg=n.get('registration') or {}
            if reg.get('sessions'):
                saved=s['sessions'].get(key,{})
                preferred=saved.get('track','') if saved.get('edition')==reg.get('edition') else ''
                notes[i],choices=select_sitting(n,now,preferred,anchor.get('track',''))
                if preferred and anchor:anchor=dict(anchor,track=preferred)
        pending=[]
        revisions={}
        versions={}
        for r in docs:
            user=bool(r['local'] or r['source'].startswith('src-'))
            if key in ('english-neccs','mati-undergrad') and r['source'].startswith('wyu-') and r['kind'] in ('call','rule'):
                user=self.profile.get('school')=='wyu'
            affected=r['kind']!='award' and (r['revision']>1 or r['kind']=='change' or user)
            current=user or r['revision']>1 or kind_fresh(r['title'],r['published'],now)
            if not affected or not current:continue
            for section,signature in load(r['sections'],{}).items():
                revisions.setdefault(section,[]).append((r['id'],signature))
            if not r['reviewed'] and (r['kind']=='change' or r['revision']>1 or user) and template:
                pending.append(r)
        for k,v in revisions.items():versions[k]=fingerprint(sorted(v))
        for i,n in enumerate(notes):
            if not n.get('registration'):continue
            note=notes[i]=dict(n)
            if check_source.get('status') in FAIL_STATES and check_source.get('last_at',0)>0:
                note['local_issue']=check_source['detail']+'。上次记录仅供备赛参考，报名需重新核对。'
            if note.get('campus_issue') and self.profile['school']=='wyu':
                note['local_issue']='全国报名入口已核实。'+note['campus_issue']+'，校内节点请以学院最新通知为准。'
            if pending:note['local_issue']='有待核对的新通知或修订。先确认影响，再沿用原报名计划。'
        self.events[key]=event
        p=plan or {}
        d=decision(event,self.assess_profile,now,projects=s['projects'] if key in ADAPTERS or plan else (),
                   anchor=anchor,team=p.get('team',0))
        if choices:d['sessions']=choices
        annotate(d,docs,s['facts'],self.profile,p.get('team',0),now,s['projects'],pending)
        d['calendar_prefs']={k:self.profile.get(k) for k in ('weekdays','study_time','busy_until','hours')}
        d['clauses']={}
        for doc in docs:
            for line in s['quoted'].get(doc['id'],[]):
                key_name={'时间':'截止与流程','材料':'材料与规范','资格':'资格与组队','评分':'评分与答辩'}.get(line['label'])
                if key_name and len(d['clauses'].setdefault(key_name,[]))<6:
                    d['clauses'][key_name].append(line['quote'])
        if missing:
            d.update(state='review',why='当前学校无法使用原校内通知。切换回对应学校后可继续核对。',label='校内范围待核',available=False,open=False)
        d['changes']=d['changes']+[[r['published'],r['title'],r['url']] for r in pending[:3]]
        n=next((n for n in notes if n.get('registration')),notes[0])
        reg=n.get('registration') or {}
        d['source_status']=check_source.get('status','')
        d['checked_at']=reg.get('verified_at','')
        d['source_issue']=n.get('local_issue') or ''
        d['feed']='校内' if d['campus'] or is_campus_notice(n) else '自选' if not template else '国际' if key.startswith('global-') or key=='guide-6' else '国内'
        d['category']=n.get('category') or '综合实践'
        d['short']=SHORT.get(key,d['name'])
        d['published']=n.get('published') or ''
        d['active_plan']=bool(plan and not p['archived'])
        d['has_case']=bool(CASES.get(key))
        d['has_rubric']=bool(d['rule'].get('rubric'))
        d['days']=None
        d['display_deadline']=deadline_label(d)
        if d['due']:
            end=timestamp(d['due'])
            day=final_day(end,d['only'])
            d['days']=(day-now.date()).days
            for ts in (end,timestamp(d['start']),timestamp(d['checked_at'])):
                if ts:
                    if ts==timestamp(d['checked_at']):ts+=timedelta(hours=30)
                    if ts>now:self.deadline=min(self.deadline,int(ts.timestamp()))
        rank(d,self.profile,self.feedback,self.major,self.interests)
        d['search']=norm(' '.join(dict.fromkeys([d['name'],d['short'],d['category'],*event.get('aliases',[]),*ALIASES.get(key,[]),*d['tags'],d['title'],d['source'],d['edition']])) )[:420]
        d['pending']=[r['id'] for r in pending]
        d['versions']=versions
        self.rows[key]=d
        if not missing:self.items.append(compact_decision(d))
        if plan:
            v=view(None,event,d,s,now,plan=plan,versions=versions)
            if missing:v.update(missing=True,can_accept=False)
            if pending:v['can_accept']=False
            self.plans.append(v)
            self.plan_map[key]=v

    def focused(self,key):
        if key not in self.rows:raise ValueError('赛事已变动，请刷新或检查学校选择')
        return self.rows[key]

    def detail(self,key):
        d=self.focused(key)
        event=self.events[key]
        if not d['projects'] and d['tags']:
            d=dict(d,projects=match_projects(self.data['projects'],d['tags'],d['rule'],key))
        lessons=dict(event.get('lessons',{}),cases=CASES.get(key,[]))
        notices=[{k:n.get(k,'') for k in ('title','url','published','source','stage')} for n in event['notices']][:16]
        plan=self.plan_map.get(key)
        projected=plan or view(None,event,d,self.data,self.now,versions=d['versions'])
        articles=[row_summary(r) for r in self.data['docs'].get(key,[])[:18]]
        answers=answer_cards(d,projected)
        return dict(revision=self.revision,valid_until=self.deadline,decision=d,lessons=lessons,notices=notices,articles=articles,
                    plan=plan_display(projected),answers=answers)

    def dashboard(self):
        visible=[r for r in self.items if r['state'] in ACTIVE_HINTS]
        close=sorted((d for d in visible if d['available'] and d['days'] is not None and d['days']>=0),key=lambda x:(x['days'],x['deadline']))
        upcoming=sorted((dict(t,event=v['d']['key'],contest=v['d']['short']) for v in self.plans
                 if not v['inactive'] and not v['changes'] and not v.get('missing') for t in v['tasks']
                 if not t['done'] and not t['conflict'] and not t['stale'] and t['date'] and
                 (v['plan']['outcome']=='active' or t.get('phase'))),
                 key=lambda t:(t['date'],t.get('clock','')))
        for v in self.plans:
            d=v['d']
            if not v['inactive'] and not v['changes'] and d.get('personal_ready') and d['days'] is not None and d['days']>=0:
                upcoming.append(dict(key='personal-deadline',name='本人核对的截止日',event=d['key'],contest=d['short'],date=d['deadline'][:10],clock=d['deadline'][11:16] if not d['only'] else '',phase=True))
        upcoming.sort(key=lambda t:(t['date'],t.get('clock','')))
        active=[plan_display(v,short=True) for v in self.plans if not v['inactive']]
        stats=dict(total=len(self.items),verified=sum(d['state'] in ('open','conditional','upcoming','missing','today') for d in self.items),
                   available=sum(d['available'] for d in visible),confirmed=sum(d['state']=='open' for d in visible),
                   conditional=sum(d['state']=='conditional' for d in visible),
                   watched=len(active),changes=sum(bool(v['changes']) for v in active),
                   due=sum(0<=x['days']<=14 for x in close),projects=len(self.data['projects']))
        return dict(profile=self.profile,stats=stats,leads=self.leads,index=self.index,week=self.week,
                    free_week=None if self.week else week(self.profile,[],self.now,include_empty=True),
                    events=self.items,plans=[plan_display(v,short=True) for v in self.plans],
                    tasks=upcoming[:12],soon=[x['key'] for x in close],conflicts=self.warnings,
                    projects=self.data['projects'],feedback=self.data['feedback'][:12],now=int(self.now.timestamp()))

    def sync_alerts(self,c):
        prefs=get(c,'alerts')
        from recommend_alerts import sync
        sync(c,self,prefs)
        rows=alerts(self.plans,dict(alerts=prefs,seen=[]),self.now)
        keys={p['plan']['id']:p['d']['key'] for p in self.plans}
        by_name={p['plan']['title']:p['d']['key'] for p in self.plans}
        ids=set()
        for r in rows:
            key=r.get('event') or by_name.get(r['name'],'')
            ident='plan-'+r['id']
            ids.add(ident)
            notify(c,ident,r['kind'],key,r['title'],r['name']+' · '+r['detail'],r['rank'],int(self.now.timestamp()))
        for r in c.execute("SELECT id FROM notifications WHERE id LIKE 'plan-%' AND active=1").fetchall():
            if r[0] not in ids:c.execute('UPDATE notifications SET active=0 WHERE id=?',(r[0],))
        return len(ids)

def plan_display(v,short=False):
    fields=('changes','inactive','done','total','percent','upcoming','missing','can_accept','can_switch')
    row={k:v[k] for k in fields if k in v}
    row.update(event=v['d']['key'],name=v['d']['short'],outcome=v['plan']['outcome'] if v['plan'] else '',status=v['d']['label'],
               deadline=v['d'].get('display_deadline') or v['d']['deadline'],paused=v['plan'] and v['plan']['paused'],project=v['project'] and v['project']['name'])
    if not short:
        row.update({k:v[k] for k in ('plan','signature','tasks','options','steps')})
    return row

def answer_cards(d,v):
    state=d['state']
    lead={'personal':'可按个人核对结果排期，官网资格待确认。','open':'按已填写的信息，可以继续报名。','conditional':'满足下列条件后，可以继续报名。','missing':'还不能判断，需要补充个人资料。',
          'today':'今天是公告给出的最后一天，请马上向承办方确认时刻。','closed':'这一轮报名已经结束。','watch':'暂时没有确认开放的入口。',
          'ineligible':'当前条件不符合要求。','review':'暂时无法确认可以报名。','upcoming':'报名还没有开始。','other':'这条信息不属于大学生报名入口。',
          'changed':'需要重新核对届次和赛道。'}.get(state,'请先核对原文。')
    if state=='conditional' and d.get('unchecked'):
        lead=f"报名前还要确认 {d['unchecked']} 项条件。"
    if state=='missing' and d.get('check',{}).get('rows'):
        lead={'campus':'先查本校报名入口。','major':'先核对专业范围。','entity':'先核对企业注册信息。'}.get(
                d['rule'].get('prerequisite'),'先核对必要条件。')
    if state=='personal' and not d.get('personal_ready'):
        lead='还不能确认资格，请补充个人条件。' if d['label']=='待补个人条件' else '已核对个人记录，截止时间和官方资格仍需确认。'
    first=d['projects'][0] if d['projects'] else None
    task=v.get('upcoming')
    steps=d['materials'] or ['确认本届报名简章、校内审核时间与作品要求。']
    return dict(eligibility=lead,why=d['why'],next=task['name']+' · '+task['detail'] if task else steps[0],
                reuse=('「'+first['name']+'」'+first['mode']+'。'+(first.get('next_step') or first['limit'])) if first else '项目库中暂时没有明显匹配的作品。',
                change=('；'.join(x['label']+'涉及'+'、'.join(x['affected'][:3]) for x in v['changes'][:3])) if v['changes'] else
                       '相对已保存的计划，暂无需要调整的事项。' if v.get('plan') else '加入备赛后，将对照当前规则逐项提示受影响的准备工作。')

class Projection:
    """Cache the same immutable result until a write or a time boundary invalidates it."""
    def __init__(self,store):
        self.store=store
        self.lock=threading.Lock()
        self.board=None
        self.revision=None
        self.serial=0
    def read(self):
        with self.lock,self.store.db() as c:
            rev=get(c,'revision')
            if self.board is None or rev!=self.revision or self.board.deadline<=stamp() or self.board.now.date()!=clock().date():
                self.board=Board(c)
                self.serial+=1
                self.revision=rev
            return self.board
