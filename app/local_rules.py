"""A reviewed personal rule is bound to exactly one document revision and school.
It may bring a due date forward. It never grants an official registration URL.
"""
from __future__ import annotations

import re
from datetime import datetime,date,timedelta
from store import clock,get,put,text,number,choice,load,compact,changed,stamp
from core.contest_hot import CHINA
from core.eligibility import timestamp
from core.studio_decision import effort,match_projects,show_time,topics
from intake import DATE_RX,excerpts,sections,norm,TAG_NAMES,classify

STAGES=('校内报名','学院审核','校赛交件','省赛报名','国赛报名','国际赛报名','作品提交','其他')
LABELS=('本科','专科','研究生')
CN_NUM=dict(zip('一二三四五六七八',range(1,9)))
TIMING=re.compile(r'截止|截至|报送|报名时间|提交时间|入库|提交日期|报名.{0,12}前|deadline|[月/]\d{1,2}日?前',re.I)
def times_in(s):
    result=[]
    for found in DATE_RX.finditer(s):
        try:dt=date(*(int(i) for i in found.groups()))
        except ValueError:continue
        seg=s[max(0,found.start()-42):found.end()+28]
        tail=s[found.end():found.end()+21]
        t=re.match(r'\s*(?:[（(]?(?:周|星期)[一二三四五六日天][)）]?)?\s*(?:的|[，,])?\s*(上午|下午|晚上|中午)?\s*([01]?\d|2[0-3])\s*(?:[:：]([0-5]\d)|时(?:([0-5]?\d)分)?)',tail)
        hm=''
        if t:
            hh=int(t[2])
            if t[1] in ('下午','晚上') and 0<hh<12:hh+=12
            if t[1]=='上午' and hh==12:hh=0
            hm=f'{hh:02d}:{int(t[3] or t[4] or 0):02d}'
        candidate=dict(day=dt.isoformat(),time=hm,quote=seg.strip())
        if TIMING.search(seg):result.append(candidate)
    return result[:10]

def suggestions(r):
    s=r['content']
    candidates=times_in(s)
    distinct={(t['day'],t['time']) for t in candidates}
    date_s,hm=next(iter(distinct)) if len(distinct)==1 else ('','')
    if re.search(r'(?:UTC|EST|PDT|当地时间|美东时间|太平洋时间)',s,re.I):date_s,hm='',''
    group=re.search(r'(?<!\d)([1-9]\d?)\s*(?:[—－–~～\-]|至|到)\s*([1-9]\d?)\s*(?:名(?:学生|同学|成员)|人)',s)
    grades=[]
    for m in re.finditer(r'大([一二三四五六])(?:\s*(?:至|到|[—～-])\s*大?([一二三四五六]))?',s):
        grades.extend(range(CN_NUM[m[1]],CN_NUM[m[2]]+1) if m[2] else [CN_NUM[m[1]]])
    positive=not re.search(r'不含|不招|不允许|不得|禁止|不接受|除外|限于|不面向',s)
    lvls=[k for k in LABELS if k in s] if positive else []
    stage='校内报名' if re.search(r'校内|校赛|校级|入库',s) else '省赛报名' if '省赛' in s else '国赛报名' if '国赛' in s else '其他'
    return dict(day=date_s,time=hm,stage=stage,candidates=candidates,levels=lvls,grades=sorted(set(grades)) if positive else [],
                minimum=int(group[1]) if group else 0,maximum=int(group[2]) if group else 0,
                materials=[x['quote'] for x in excerpts(s) if x['label']=='材料'][:3],
                tags='、'.join(topics(r['title']+' '+s[:1200])[:7]),majors='',memo='')

def rule_info(c,r):
    v=get(c,'fact/'+r['id'])
    stale=bool(v and (v['digest']!=r['digest'] or v['school'] and v['school']!=get(c,'profile')['school_name']))
    return dict(suggestion=suggestions(r) if r['content'] else {},saved=v,stale=stale,stages=STAGES)

def store_rule(c,p):
    row=c.execute('SELECT * FROM articles WHERE id=?',(p['id'],)).fetchone()
    if not row or not row['content'] or row['digest']!=p.get('digest'):raise ValueError('通知版本已变，请重新打开原文')
    if p.get('clear'):
        c.execute('DELETE FROM kv WHERE key=?',('fact/'+row['id'],))
        c.execute('UPDATE articles SET reviewed=0 WHERE id=?',(row['id'],))
        changed(c)
        return dict(event=row['event'])
    if p.get('confirmed') is not True:raise ValueError('请先对照通知本人核实，推断值不能自动进入日程')
    if row['kind']=='award':raise ValueError('获奖公告不能设为当届参赛依据')
    key=row['event'] or 'local-'+row['id']
    date_raw=text(p.get('day'),10)
    hm=text(p.get('time'),5)
    due=''
    if date_raw:
        dt=date.fromisoformat(date_raw)
        if not 2000<=dt.year<=2100:raise ValueError('日期不在支持范围内')
        if hm and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',hm):raise ValueError('时刻格式不正确')
        due=datetime.fromisoformat(dt.isoformat()+'T'+(hm or '00:00')).replace(tzinfo=CHINA).isoformat()
    elif hm:raise ValueError('请先确认日期')
    low,high=number(p.get('minimum',0),0,100),number(p.get('maximum',0),0,100)
    if low and high and low>high:raise ValueError('队伍人数下限不能高于上限')
    materials=[text(t,220) for t in p.get('materials',[]) if t][:8]
    majors=[text(t,50) for t in re.split('[、,，;；/]',text(p.get('majors'),180)) if t.strip()][:12]
    levels=list(dict.fromkeys(choice(k,LABELS) for k in p.get('levels',[])))
    grades=sorted(set(number(k,1,8) for k in p.get('grades',[])))
    memo=text(p.get('memo'),650)
    stage=choice(p['stage'],STAGES)
    if not (due or levels or grades or low or high or materials or majors or memo):raise ValueError('请至少核对一项具体要求')
    value=dict(doc=row['id'],event=key,digest=row['digest'],day=date_raw,time=hm,due=due,levels=levels,
               stage=stage,grades=grades,minimum=low,maximum=high,majors=majors,materials=materials,
               tags=text(p.get('tags'),180),memo=memo,school=get(c,'profile')['school_name'],at=stamp(),
               primary=bool(p.get('primary',True)))
    put(c,'fact/'+row['id'],value)
    c.execute('UPDATE articles SET event=?,reviewed=? WHERE id=?',(key,stamp(),row['id']))
    c.execute("UPDATE notifications SET seen=? WHERE id=? OR id=?",(stamp(),'revision-'+row['id']+'-'+str(row['revision']),'new-'+row['id']))
    changed(c)
    return dict(event=key)

def assess_fact(v,profile,team):
    blocked=[]
    unknown=[]
    if v['levels']:
        if not profile.get('level'):unknown.append('学历')
        elif profile['level'] not in v['levels']:blocked.append('该通知的学历范围为'+'、'.join(v['levels']))
    if v['grades']:
        if not profile.get('grade'):unknown.append('年级')
        elif profile['grade'] not in v['grades']:blocked.append('允许的年级为'+'、'.join(map(str,v['grades']))+' 年级')
    if v['majors']:
        major=norm(profile.get('major',''))
        if not major:unknown.append('专业')
        elif major not in {norm(x) for x in v['majors']}:unknown.append('专业名称与通知不完全匹配，请向学院确认')
    low,high=v['minimum'],v['maximum']
    if low or high:
        if not team:unknown.append('队员人数')
        elif low and team<low:blocked.append(f'队伍至少需要 {low} 人')
        elif high and team>high:blocked.append(f'队伍至多允许 {high} 人')
    return blocked,unknown

def human(v):
    parts=[]
    for k,label in [('levels','学历'),('grades','年级'),('majors','专业')]:
        if v[k]:parts.append(label+'为'+'、'.join(map(str,v[k])))
    lo,hi=v['minimum'],v['maximum']
    if lo:parts.append(f'至少 {lo} 人')
    if hi:parts.append(f'不超过 {hi} 人')
    if v['memo']:parts.append(v['memo'])
    return '，'.join(parts)

def annotate(d,docs,records,profile,team,now,projects,other_pending):
    """User-supplied conditions only narrow. Keep organizer validation independent."""
    facts=[(r,records[r['id']]) for r in docs if r['id'] in records]
    if not facts:return
    unknown=[]
    blocked=[]
    due=timestamp(d['due'])
    prev=due
    earned=d['state']
    stale=[]
    fresh=[]
    upcoming=[]
    for row,v in facts:
        if v['digest']!=row['digest'] or (v['school'] and v['school']!=profile['school_name']):
            stale.append(row['id'])
            continue
        fresh.append(v)
        if not v.get('primary',True):
            if v['due']:d['stages'].append((v['stage']+' · 个人记录',show_time(timestamp(v['due']),not v['time'])))
            continue
        b,m=assess_fact(v,profile,team)
        blocked.extend(b)
        unknown.extend(m)
        limits=human(v)
        if limits:d['conditions']=(d['conditions']+' 本人核对 · '+limits+'。').strip()
        for material in v['materials']:
            if material and material not in d['materials']:d['materials']=[*d['materials'],material]
        d['tags']=list(dict.fromkeys(d['tags']+topics(v['tags'])+[s.strip() for s in re.split('[、,，]',v['tags']) if s.strip()]))[:18]
        if v['due']:
            dt=timestamp(v['due'])
            point=v['stage']+' · 本人核对',show_time(dt,not v['time'])
            d['stages'].insert(0,point)
            if not due or dt<due:
                due=dt
                d.update(due=v['due'],deadline=point[1],only=not v['time'],campus=v['stage'].startswith(('校','学院')),personal_due=True)
        if v['materials']:upcoming.extend(v['materials'])
    d['personal_rules']=fresh
    d['stale_rules']=stale
    if upcoming:d['materials']=list(dict.fromkeys(upcoming+d['materials']))
    d['projects']=match_projects(projects,d['tags'],d['rule'],d['key'])
    d['work']=effort(d['rule'],profile,due,now,d['only'])
    if stale:
        d.update(state='review',label='个人规则待复核',why='通知正文或学校已变。上一版个人规则已停用，请重新核对后采用。')
    elif blocked:
        d.update(state='ineligible',label='个人条件不符',why='依据本人核对的通知，'+'。'.join(blocked)+'。')
    elif due and d.get('personal_due') and now>=due:
        if d['only'] and now.date()==due.date():
            d.update(state='today',label='当天时刻待核',why='个人记录只给出日期，今天需要向承办方确认最后接收时刻。')
        else:d.update(state='closed',label='个人节点已过',why='本人核对的较早节点已过。请先确认是否仍能报名。')
    elif unknown and earned not in ('review','changed','closed','ineligible','other'):
        d.update(state='missing' if earned!='watch' else 'personal',label='待补个人条件',why='请补充或确认'+'、'.join(dict.fromkeys(unknown))+'。')
    elif earned=='watch' and not other_pending and any(x['primary'] for x in fresh):
        d.update(state='personal',label='本人已核对',why='按本人核对的条件未发现冲突。个人记录可用于排期，报名仍需主办方确认。')
    if d['state'] in ('review','personal','closed','today','ineligible','missing','other','changed'):
        d.update(official='',available=False,open=d['state']=='missing' and d.get('open',False))
    d['personal_ready']=bool(d.get('personal_due') and d['state']=='personal' and not unknown and due and due>now)
    d['base_label']=d['label'] if d['state']!=earned else d['base_label']
