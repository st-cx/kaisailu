"""Deterministic plan projection and semantic change review, also used without Flask."""
from datetime import date, datetime, timedelta, timezone
from math import ceil
import re

from .contest_hot import CHINA
from .eligibility import timestamp
from .studio_decision import decision, fingerprint, OUTCOME, END_STATES, LIMITS, show_time, PHOTO_TRACKS

from .studio_rules import guide_index

IMPACT = {
 '资格与组队':('资格条件',('check','team','submit'),'重新确认学籍、参赛组别和成员人数，再核对报名表。'),
 '截止与流程':('报名时间',('team','form','work','test','submit'),'重排交件和预留时间，更新已导出的日历。'),
 '材料与规范':('交件要求',('form','work','test','submit'),'重新下载模板，逐项核对格式、授权和匿名要求。'),
 '评分与答辩':('评分要求',('work','test'),'调整展示重点和演示证据，重新安排模拟答辩。'),
 '附件':('公告附件',('form','work','test'),'核对新版附件、模板和签字页。'),
 '通知':('变更公告',('check','team','form','work','test','submit'),'先读补充通知，再核对时间、资格和材料。'),
 '入口':('报名入口',('check','submit'),'核实入口后再提交，保留旧回执。'),
 '状态':('资格判断',('check','team','submit'),'先核实能否继续，暂停使用旧报名入口。'),
 '阶段':('后续赛程',('work','test','submit'),'核对晋级、报送与答辩的安排。'),
 '届次':('届次或赛道',('check','team','form','work','test','submit'),'不要沿用旧届结论。核对新赛道后另建计划。')
}

def eligibility_text(d):
    areas={'mainland':'内地','hk':'香港','mo':'澳门','tw':'台湾'}
    status={'conditional':'有条件','yes':'可报','no':'不可报','unknown':'待核'}
    levels='、'.join(sorted(LIMITS.get(k,k) for k in d['levels']))
    grades='、'.join(str(i)+' 年级' for i in d['grades'])
    scope='、'.join(areas.get(k,k)+status.get(v,'待核') for k,v in sorted(d['scope'].items()))
    return ' '.join(filter(None,[d['conditions'],d['rule'].get('limits',''),levels,grades,scope]))

def brief(d,versions):
    # Never include fetch timestamps, ranking, cosmetic title changes or private projects.
    rule=d['rule']
    return dict(anchor=d['anchor'],tags=d['tags'],stages=d['stages'],title=d['title'],clauses=d.get('clauses',{}),
        due=d['due'],only=d['only'],versions=versions,revisions=d.get('revisions',{}),source=d['evidence'][:3],changes=d['changes'],
        fields={
        '状态':d.get('base_label',d['label']),
        '届次':' · '.join(dict.fromkeys(s for s in (d['edition'],d['track']) if s)) or '待核实',
        '截止与流程':' / '.join([s for s in [show_time(timestamp(d['start'])) if d['start'] else '',('校内 ' if d['campus'] else '')+d['deadline']] if s]) or '待核实',
        '资格与组队':eligibility_text(d),
        '材料与规范':'、'.join(d['materials'])+' '+rule.get('reuse',''),
        '评分与答辩':'、'.join(f'{s[0]} {s[1]}' for s in rule.get('rubric',[])),
        '入口':d['url'],'阶段':' · '.join(' '.join(row) for row in d['stages'][1:]),
        '通知':' / '.join(row[1] for row in d['changes'])})

def changed_clauses(old,new):
    """Show changed statements first. Keep the exact complete text for inspection."""
    def split(value):
        return [s.strip() for s in re.split(r'(?<=[。！？；])| / | · ',value) if s.strip()]
    a,b=split(old),split(new)
    removed=' '.join(x for x in a if x not in b)
    added=' '.join(x for x in b if x not in a)
    if removed or added:
        return removed or '新增要求',added or '该条已移除，需核对原文'
    return old,new

def diff(before,after):
    changes=[]
    missing=not after['anchor'] and before['anchor']
    for key,(label,targets,action) in IMPACT.items():
        old,new=before['fields'].get(key,''),after['fields'].get(key,'')
        if missing and key not in ('状态','通知','届次'):continue
        a,b=before['versions'].get(key),after['versions'].get(key)
        previous,current=before.get('revisions',{}),after.get('revisions',{})
        body_changed=bool(previous and current and previous.get(key)!=current.get(key))
        content=(a!=b and bool(a or b)) or body_changed
        if old==new and not content and not (key=='通知' and before['changes']!=after['changes']):continue
        if key=='通知' and not after['changes']:continue
        if key=='入口' and old!=new:
            old,new='原报名链接','新报名链接' if new else '暂无有效入口'
        elif old==new:
            older=before.get('clauses',{}).get(key,[])
            newer=after.get('clauses',{}).get(key,[])
            removed=[s for s in older if s not in newer]
            added=[s for s in newer if s not in older]
            old=(' '.join(removed[:2]) or old or '原计划未记录此项')[:420]
            new=(' '.join(added[:2]) or ('原文相关条款有变化，具体要求请对照公告' if body_changed else '相关文件有更新，请核对原文' if b else '最新材料暂不可读'))[:420]
        elif key=='资格与组队':
            old,new=old.strip(),new.strip()
        short_old,short_new=changed_clauses(old,new) if old and new else (old,new)
        changes.append(dict(key=key,label=label,targets=targets,action=action,old=old or '尚无记录',new=new or '待核实',
                            before=short_old or '尚无记录',after=short_new or '待核实',shortened=short_old!=old or short_new!=new))
    return changes

STEPS=('校内审核','校赛','区域赛','省赛','国赛','国际赛','答辩','其他')
def next_dates(d):
    """Offer named exact dates only. A date range or projection never becomes a deadline."""
    dates={}
    if d['state'] in ('review','changed','other','ineligible'):return dates
    if d.get('revisions') and d['rule'].get('dates_pending'):return dates
    for title,point in d['stages']:
        if not re.fullmatch(r'20\d\d-\d\d-\d\d(?: [0-2]\d:[0-5]\d(?: 北京时间)?|（时刻待核）)?',point):continue
        if point==d['deadline'] or re.search('备案|学校注册|早鸟|举办期|校内入库|待核',title):continue
        try:day=date.fromisoformat(point[:10])
        except ValueError:continue
        clock=point[11:16] if ' ' in point and point[10]==' ' else ''
        if clock and int(clock[:2])>23:continue
        code=fingerprint([title,point,d['anchor']])
        dates[code]=dict(name=title,date=day.isoformat(),clock=clock,phase=True,notice=code,
                         detail='从本届赛程选取，仅在该阶段适用。请自行确认晋级和报送资格。')
    return dates

def stage_ready(t):
    return t.get('phase') and not t['done'] and not t['conflict'] and not t.get('stale')

def active_stage(v):
    return not v.get('missing') and not v['inactive'] and not v['changes'] and v['d']['state'] not in ('review','changed','other','ineligible')

def phase_instant(t):
    if not t.get('clock'):return None
    return datetime.fromisoformat(t['date']+'T'+t['clock']).replace(tzinfo=CHINA)

def final_day(end,only=False):
    """A 00:00 boundary leaves zero time on the next day. Keep the precise instant for ICS."""
    if only:return end.date()
    local=end.astimezone(CHINA)
    return (local-timedelta(microseconds=1)).date()

def deadline_label(d):
    end=timestamp(d.get('due'))
    if not end or d.get('only'):return d.get('deadline','')
    day=final_day(end)
    if day!=end.astimezone(CHINA).date():return day.isoformat()+' 24:00 北京时间'
    return d.get('deadline','')

def tasks_for(d,created,now,progress=(),custom=(),deadline_override=None):
    guide=guide_index().get(d['key'],{})
    materials=d['materials'] or ['看原文，整理报名表、资格证明与材料模板','先完成一份小样，标明数据和素材来源','逐项检查格式，提交后保留回执']
    requirement=materials[0]
    draft=materials[1] if len(materials)>1 else '对照简章制作可演示的首版作品'
    submit=materials[2] if len(materials)>2 else '按要求交件并保留提交回执'
    slots=[
        ('check','确认参赛资格','核对当届学籍、学校、报名和原创限制。',0),
        ('team','落实人员与入口',requirement,.15),
        ('form','准备材料',draft,.40),
        ('work','完成首版',next(iter(guide.get('skills',[])),'围绕实际交付物完成一轮演练。'),.65),
        ('test','交件前复查','请队友复查内容和格式，在另一台设备打开文件。',.82),
        ('submit','提交并留证',submit,1)]
    if d['key'] in PHOTO_TRACKS:
        slots=[
            ('check','核对摄影条件','先按组别核拍摄日期、作者、题材和同一作品在其他比赛中的使用权。',0),
            ('team','建立候选片单',requirement,.15),
            ('form','核对原片和授权','逐张查原始文件与 EXIF。确认后期范围、旧赛授权、肖像权和使用条款。',.38),
            ('work','另存投稿副本',draft,.60),
            ('test','复查图片与说明','单独查看导出图，复核尺寸、色彩、数量、命名和说明文字，按原文要求检查水印。',.82),
            ('submit','按原文投稿并留证',submit,1)]
    if d['key'] in ('mati-undergrad','english-neccs'):
        slots=[
            ('check','确认组别和本校安排',requirement,0),
            ('team','核实渠道与费用','查看本校通知和官方报名页，核对考点、校内截止、缴费方式和退赛说明。',.1),
            ('form','准备报名资料',draft,.22),
            ('work','做限时诊断','独立做一组往届公开练习，把不会、超时和粗心分开记录。',.35),
            ('test','复核报考信息','按本人意愿核对姓名、院校、类别、场次、费用及考试环境。',.48),
            ('submit','完成报名并核对回执','本人办理报名和缴费。确认系统显示成功，留存凭据，另记考试日。',.6)]
    if d['key']=='lanqiao-visual':
        slots=[
            ('check','核清作品授权','确认未商用、未授权他人，接受组委会的无偿商业使用条款，核对报名费。',0),
            ('team','定方向和证书顺序',requirement,.1),
            ('form','做一版可试用的设计','选一个真实需求，画出主要步骤或数据关系。请同学试读，记录最难理解的地方。',.32),
            ('work','导出交互稿或信息图',draft,.62),
            ('test','匿名、水印与素材检查','删去学校、团队、姓名、无关标志、中国地图或世界地图。添加官方水印，核对素材来源。使用生成工具时写明工具、素材、指令和参数，按规则在图上标注。',.79),
            ('submit','交件并核对缴费',submit,.95)]
    if d['key']=='lanqiao-model':
        slots[1]=('team','选定设备和工况',requirement,.11)
        slots[2]=('form','拆分模型','确定至少三个专业领域，分别定义单位、初值、测试工况和验收条件。',.32)
        slots[3]=('work','联调与测量',draft,.64)
        slots[4]=('test','从头复现实验','按 README 在另一目录打开模型，确认报告中的数值可复现，写明所用版本和依赖。',.84)
    if d['key']=='global-cosmo':
        slots[1]=('team','确定组别与学生问题',requirement,.1)
        slots[2]=('form','保留开发期证据','确认能公开代码，按时间记录贡献和 AI 使用，勿夹带个人数据。',.2)
        slots[3]=('work','跑通核心功能',draft,.56)
        slots[4]=('test','录制 2–3 分钟演示','依次展示组别、问题、真实操作和效果。用未登录的窗口检查演示及仓库链接。',.8)
        slots[5]=('submit','核对链接并提交',submit,1)
    if d['key']=='data-gd':
        slots[1]=('team','确认同校队员和指导教师',requirement,.10)
        slots[2]=('form','确认赛区与选题',draft,.32)
        slots[3]=('work','检查自拟题或企业题条件','确认数据许可、题目可选和参与要求，保留可复现实验方案。',.55)
        slots[4]=('test','核对成员与报名信息','确认组队人数、教师、学校、题目和赛区均正确。',.80)
        slots[5]=('submit','完成报名并留证','在系统核查报名状态。报告与附件另行准备，交件日期请查后续通知。',1)
    own=[m for r in d.get('personal_rules',[]) if r.get('primary',True) for m in r['materials']]
    if own:
        slots[1]=('team','落实人员与入口','核对团队人数、分工、指导老师和校内提交方式。',.15)
        slots[2]=('form','落实本人核对的材料','、'.join(own[:3]),.4)
    if d['key']=='guide-6':slots[5]=('submit','保留注册凭证','确认指导人完成注册和付款，收好控制号。',1)
    if d['key']=='guide-20':slots[5]=('submit','确认入库与审核','核实校内入库和官网报名状态，另跟进校赛交件。',1)
    if d['key']=='guide-14':slots[3]=('work','完善初赛计划书','补齐技术架构、创新点、可行性和时间表，未要求初赛交成品。',.65)
    if d['key']=='guide-13':slots[3]=('work','完成设计小样','核对命题任务书、效果图和展板材料。',.65)
    end=timestamp(deadline_override or d['due'])
    start=datetime.fromtimestamp(created,CHINA).date()
    today=now.astimezone(CHINA).date()
    last=None
    if end:
        when=end.date() if d['only'] else end.astimezone(CHINA).date()
        last=when-timedelta(days=1)
        if last<start:last=min(start,when)
    if not end:
        slots=slots[:3]
        slots[1]=('team','核对当届通知','向学院确认是否有选拔和校内报送渠道。',.2)
        slots[2]=('form','备好基础资料','整理往年题目和可复用的实践记录，等待新章程。',.4)
    tasks=[]
    prefs=d.get('calendar_prefs',{})
    milestones=[]
    if end and any(prefs.get(k) for k in ('weekdays','busy_until','study_time')):
        from .schedule import milestone_days
        milestones=milestone_days(prefs,datetime.fromtimestamp(created,CHINA),end,d['only'],[s[-1] for s in slots])
    for i,(key,label,desc,fraction) in enumerate(slots):
        day=milestones[i] if milestones else start+timedelta(days=max(0,int((last-start).days*fraction))) if last else None
        tasks.append(dict(key=key,name=label,detail=desc,date=day.isoformat() if day else ''))
    tasks.extend(dict(item) for item in custom)
    dates=next_dates(d)
    for t in tasks:
        t['done']=t['key'] in progress
        t['days']=(date.fromisoformat(t['date'])-today).days if t['date'] else None
        t['stale']=bool(t.get('notice') and t['notice'] not in dates)
        t['conflict']=False
        if not t.get('phase') and t['date'] and end:
            moment=phase_instant(t)
            t['conflict']=bool(moment>end) if moment and not d['only'] else date.fromisoformat(t['date'])>(end.date() if d['only'] else end.astimezone(CHINA).date())
    return tasks

def view(root,event,d,state,now,plan=None,versions=None):
    if versions is None:versions={}
    snap=brief(d,versions)
    before=plan['baseline'] if plan else snap
    changes=diff(before,snap)
    if plan and plan['outcome'] in ('submitted','advanced') and d['state']=='closed' and before['due']==d['due'] and before['anchor']==snap['anchor']:
        changes=[c for c in changes if c['key']!='状态']
    inactive=bool(plan and (plan['outcome'] in END_STATES or plan['archived']))
    created=plan['created'] if plan else int(now.timestamp())
    tasks=tasks_for(d,created,now,plan['progress'] if plan else [],plan['custom'] if plan else [],before['due'] if plan else '')
    revised=tasks_for(d,created,now,custom=plan['custom'] if plan else [])
    for t in tasks:
        replacement=next((s for s in revised if s['key']==t['key']),None)
        if replacement and t['key'].startswith('u-'):t['conflict']=replacement['conflict']
    for item in changes:
        if item['key'] in ('评分与答辩','届次','材料与规范','通知','附件'):
            item['targets']=[*item['targets'],*(t['key'] for t in tasks if t.get('practice'))]
        item['affected']=[t['name']+('（已完成）' if t['done'] else '') for t in tasks if t['key'] in item['targets'] or
                          (t['key'].startswith('u-') and item['key'] in ('截止与流程','通知','材料与规范','阶段')) or
                          (t.get('phase') and item['key'] in ('截止与流程','通知','资格与组队','材料与规范','阶段','届次'))]
    affected={k for change in changes for k in change['targets']}
    for t in tasks:
        t['review']=t['key'] in affected or t['conflict'] or t['stale'] or bool(t.get('phase') and changes)
        t['proposed']=next((s['date'] for s in revised if s['key']==t['key']),None)
    done=sum(t['done'] for t in tasks)
    phases=sorted((t for t in tasks if stage_ready(t)),key=lambda t:(t['date'],t.get('clock','')))
    options=next_dates(d)
    future={k:item for k,item in options.items() if item['date']>=now.date().isoformat() and
            (not item.get('clock') or phase_instant(item)>now) and
            not any(t.get('notice')==k for t in tasks)}
    next_task=next((t for t in tasks if not t['done'] and not t['conflict'] and not t['stale']),None)
    if plan and plan['outcome'] in ('submitted','advanced'):next_task=next(iter(phases),None)
    return dict(d=d,plan=plan,changes=changes,snapshot=snap,signature=fingerprint(snap),tasks=tasks,inactive=inactive,
        done=done,total=len(tasks),percent=round(100*done/len(tasks)),upcoming=next_task,steps=STEPS,phases=phases,options=future,
        project=next((p for p in state['projects'] if plan and p['id']==plan.get('project')),None),
        can_accept=bool(changes and d['state'] not in ('review','changed') and (d['anchor'] or not before['anchor'])),
        can_switch=bool(plan and before['anchor'] and d['state']=='changed'))

def conflicts(plans,profile,now):
    """One weekly budget shared between overlapping plans, not a fresh budget per card."""
    total=0
    count=0
    warnings=[]
    for v in sorted([p for p in plans if not p.get('missing') and not p['inactive'] and not p['changes'] and (p['d']['open'] or p['d'].get('personal_ready')) and p['plan']['outcome']=='active'],
                    key=lambda v:timestamp(v['d']['due'])):
        work=v['d']['work']
        count+=1
        total+=ceil(work['need']*(1-v['done']/v['total']))
        if work['capacity'] is not None and total>work['capacity']:
            warnings.append(dict(name=v['d']['name'],count=count,date=v['d']['deadline'][:10],total=total,capacity=work['capacity'],short=total-work['capacity']))
    return warnings

def alerts(plans,data,now):
    """Generate current, actionable items. Fingerprint excludes transient fetch times."""
    prefs=data['alerts']
    rows=[]
    today=now.astimezone(CHINA).date()
    for v in plans:
        p=v['plan']
        if v['inactive'] or p['paused']:continue
        def add(kind,rank,title,detail,token):
            key=fingerprint([p['id'],kind,token])
            rows.append(dict(id=key,kind=kind,rank=rank,title=title,event=p['event'],name=p['title'],detail=detail,read=key in data['seen'],
                path=('/studio#plan-'+str(p['id']) if v.get('missing') else '/competitions/'+p['event']+'#my-plan')))
        if v.get('missing'):
            if prefs['rules']:add('rules',0,'当前学校下无法核对','请检查学校设置。保留原计划，暂停旧节点提醒。',p['version'])
            continue
        d=v['d']
        if v['changes'] and prefs['rules']:
            main=v['changes'][0]
            add('rules',0,'请复核'+'、'.join(change['label'] for change in v['changes'][:3]),main['action']+' 受影响的任务包括'+'、'.join(main['affected'][:3]),v['signature'])
        if active_stage(v):
            for task in v.get('phases',()):
                instant=phase_instant(task)
                threshold=next((n for n in sorted(prefs['days']) if 0<=task['days']<=n),None)
                if threshold is None or (instant and instant<=now):continue
                prefix='今天' if task['days']==0 else f"还有 {task['days']} 天"
                caption=task['date']+(' '+task['clock']+' 北京时间' if instant else '（时刻未填）')
                add('deadline',1,prefix+' · '+task['name'],('已选赛程 · ' if task.get('notice') else '个人节点 · ')+caption,
                    [task['key'],task['date'],task.get('clock'),threshold])
        if not (d['available'] or d.get('personal_ready')) or p['outcome']!='active' or v['changes']:continue
        end=timestamp(d['due'])
        until=final_day(end,d['only'])-today
        threshold=next((i for i in sorted(prefs['days']) if 0<=until.days<=i),None)
        if threshold is not None and 'submit' not in p['progress']:
            add('deadline',1,'今天截止' if until.days==0 else f'距截止 {until.days} 天',('本人核对 · ' if d.get('personal_due') else '校内优先 · ' if d['campus'] else '')+deadline_label(d),[d['due'],threshold])
        if prefs['tasks']:
            due=sorted((t for t in v['tasks'] if not t.get('phase') and not t['done'] and not t['conflict'] and t['days'] is not None and t['days']<=1),
                       key=lambda t:t['days'])
            if due:
                t=due[0]
                label='逾期' if t['days']<0 else '今天' if t['days']==0 else '明天'
                add('tasks',2,label+' · '+t['name'],t['detail'],[t['key'],t['date'],label])
    return sorted(rows,key=lambda r:(r['read'],r['rank']))

def export_calendar(plans,now):
    def escape(t):return t.replace('\\','\\\\').replace('\r','').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
    def fold(t):
        out=bytearray();n=0
        for ch in t:
            b=ch.encode()
            if n+len(b)>75:out.extend(b'\r\n ');n=1
            out.extend(b);n+=len(b)
        return bytes(out)
    def identity(*args):return fingerprint(args)
    def utc(dt):return dt.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//KaiSaiLu//Preparation//ZH','CALSCALE:GREGORIAN']
    for v in plans:
        if not active_stage(v):continue
        d,p=v['d'],v['plan']
        def put(key,title,start,detail,alarms):
            lines.extend(['BEGIN:VEVENT','UID:'+identity(str(p['id']),key,d['key'])+'@kaisailu.local',
                'SEQUENCE:'+str(p['version']),'DTSTAMP:'+utc(now),start,'SUMMARY:'+escape(title+' · '+d['name']),
                'DESCRIPTION:'+escape(detail),'TRANSP:TRANSPARENT'])
            for alarm in alarms:
                lines.extend(['BEGIN:VALARM','TRIGGER:'+alarm,'ACTION:DISPLAY','DESCRIPTION:'+escape(title),'END:VALARM'])
            lines.append('END:VEVENT')
        for phase in v.get('phases',()):
            instant=phase_instant(phase)
            if phase['days']<0 or instant and instant<=now:continue
            start='DTSTART:'+utc(instant) if instant else 'DTSTART;VALUE=DATE:'+phase['date'].replace('-','')
            prefix='已选赛程 · ' if phase.get('notice') else '个人节点 · '
            put(phase['key'],prefix+phase['name'],start,phase['detail'],['-P3D','-P1D'])
        if not (d['available'] or d.get('personal_ready')) or p['outcome']!='active':continue
        if 'submit' not in p['progress']:
            end=timestamp(d['due'])
            start=('DTSTART;VALUE=DATE:'+end.strftime('%Y%m%d') if d['only'] else 'DTSTART:'+utc(end))
            put('deadline',('本人核对 · ' if d.get('personal_due') else '校内' if d['campus'] else '')+'截止'+('（时刻待核）' if d['only'] else ''),start,d['deadline'],['-P3D','-P1D'])
        for t in v['tasks']:
            if t['done'] or t.get('phase') or t['conflict'] or t['days'] is None or t['days']<0:continue
            instant=phase_instant(t)
            if instant and instant<=now:continue
            start='DTSTART:'+utc(instant) if instant else 'DTSTART;VALUE=DATE:'+t['date'].replace('-','')
            put(t['key'],t['name'],start,t['detail'],['-PT1H'] if instant else ['-PT15H'])
    if 'BEGIN:VEVENT' not in lines:raise ValueError('没有可导出的待办，请先确认规则变动和报名状态。')
    lines.append('END:VCALENDAR')
    return b'\r\n'.join(fold(line) for line in lines)+b'\r\n'
