"""Allocate a single student time budget. This module has no side effects or network I/O."""
from datetime import datetime,timedelta,date,time
from math import ceil
from .contest_hot import CHINA
from .eligibility import timestamp

def cutoff(deadline,day_only):
    """Do not assume a final hour on a day-only announcement. Finish by the previous night."""
    if day_only:return datetime.combine(deadline.date(),time.min,CHINA)
    return deadline.astimezone(CHINA)

def daily_window(profile,day,now):
    allowed=profile.get('weekdays') or list(range(7))
    if not profile.get('hours') or day.weekday() not in allowed or (profile.get('busy_until') or '')>=day.isoformat():
        return None
    total=60*profile['hours']
    share,spare=divmod(total,len(allowed))
    minutes=min(24*60,share+int(allowed.index(day.weekday())<spare))
    explicit=profile.get('study_time') or ''
    start=datetime.combine(day,time.fromisoformat(explicit or '00:00'),CHINA)
    midnight=datetime.combine(day+timedelta(days=1),time.min,CHINA)
    end=min(start+timedelta(minutes=minutes),midnight) if explicit else midnight
    start=max(start,now.astimezone(CHINA))
    if start>=end:return None
    # Without a chosen time, apportion today's available effort to the unelapsed part of the day.
    if not explicit:minutes=minutes*(end-start).total_seconds()//86400
    else:minutes=(end-start).total_seconds()//60
    return start,end,int(minutes)

def room(window,until):
    if not window:return 0
    start,end,minutes=window
    if until<=start:return 0
    if until>=end:return minutes
    return int(minutes*(until-start).total_seconds()/(end-start).total_seconds())

def allotted(profile,now,deadline,day_only):
    end=cutoff(deadline,day_only)
    begin=now.astimezone(CHINA).date()
    if profile.get('busy_until'):
        busy=date.fromisoformat(profile['busy_until'])
        if busy>=end.date():return 0
        if busy>=begin:begin=busy+timedelta(days=1)
    stop=end.date()
    if begin>stop:return 0
    # First/last day can be partial. Aggregate complete weeks for long-term competitions.
    days=(stop-begin).days
    if days<9:
        return sum(room(daily_window(profile,begin+timedelta(days=i),now),end) for i in range(days+1))
    total=room(daily_window(profile,begin,now),end)+room(daily_window(profile,stop,now),end)
    weeks,remainder=divmod(days-1,7)
    for i in range(7):
        regular=daily_window(profile,begin+timedelta(days=i+1),now)
        if regular:total+=regular[2]*(weeks+int(i<remainder))
    return total

def commitments(views,now):
    result=[]
    for v in views:
        d,p=v['d'],v['plan']
        if v.get('missing') or v['changes'] or v['inactive'] or p['outcome']!='active':continue
        if not (d['available'] or d.get('personal_ready')) or not d.get('due'):continue
        todo=[t for t in v['tasks'] if not t['done'] and not t.get('phase') and not t['conflict'] and not t['stale']]
        if not todo:continue
        end=cutoff(timestamp(d['due']),d['only'])
        if end<=now:continue
        count=sum(1 for t in v['tasks'] if not t.get('phase') and not t['conflict'] and not t['stale'])
        minutes=ceil(d['work']['need']*60*len(todo)/max(1,count))
        result.append(dict(key=d['key'],name=d['short'],end=end,minutes=minutes,task=todo[0]['name'],
                           first=todo[0]['key'],fraction=len(todo),active=d['state']=='open'))
    return sorted(result,key=lambda x:(x['end'],x['key']))

def week(profile,views,now,*,include_empty=False):
    """Opt in to viewing free time before the user adds their first event."""
    active=commitments(views,now)
    if (not active and not include_empty) or not profile.get('hours'):return None
    begin=now.astimezone(CHINA).date()
    result=[]
    requested=sum(x['minutes'] for x in active)
    for i in range(7):
        day=begin+timedelta(days=i)
        window=daily_window(profile,day,now)
        available=window[2] if window else 0
        sessions=[]
        used=0
        for p in active:
            if used>=available:break
            length=min(p['minutes'],max(0,room(window,p['end'])-used))
            if not length:continue
            label=''
            if profile.get('study_time'):
                label=(window[0]+timedelta(minutes=used)).strftime('%H:%M')
            sessions.append(dict(event=p['key'],name=p['name'],minutes=length,start=label,first_task=p['task']))
            used+=length
            p['minutes']-=length
        result.append(dict(date=day.isoformat(),available=available,used=used,sessions=sessions))
    return dict(total=sum(x['available'] for x in result),allocated=sum(x['used'] for x in result),
                demand=requested,days=result)

def admission(d,profile,reserved,now):
    """How much shortfall is caused by adding this event to the existing commitments?"""
    if not reserved or d['active_plan'] or not profile.get('hours') or not d['open'] or not d['due']:return
    target=cutoff(timestamp(d['due']),d['only'])
    if target<=now:return
    need=d['work']['need']*60
    if not need:return
    stops=sorted({target,*[r['end'] for r in reserved if r['end']>=target]})
    shortage=0
    date_of=None
    for point in stops:
        used=sum(r['minutes'] for r in reserved if r['end']<=point)
        cap=allotted(profile,now,point,False)
        impact=max(0,used+need-cap)-max(0,used-cap)
        if impact>shortage:
            shortage=impact
            date_of=point
    if shortage<15:return
    d['work']['shortfall_minutes']=shortage
    h=ceil(shortage/30)/2
    d['score']=max(0,d['score']-min(24,5+int(h)))
    d['reasons'].insert(0,f'与已选备赛共享时间，到 {date_of:%m 月 %d 日} 预计会多缺 {h:g} 小时')


def milestone_days(profile,created,deadline,day_only,fractions):
    """Pick dates from the user's real weekdays. Manual tasks and organizer milestones are never shifted."""
    begin=created.astimezone(CHINA).date()
    end=cutoff(deadline,day_only)
    last=end.date()-timedelta(days=1)
    if profile.get('busy_until'):
        begin=max(begin,date.fromisoformat(profile['busy_until'])+timedelta(days=1))
    weekdays=set(profile.get('weekdays') or range(7))
    prefs=dict(profile,hours=profile.get('hours') or 1)
    if not daily_window(prefs,begin,created):begin+=timedelta(days=1)
    first=[begin+timedelta(days=i) for i in range(7) if (begin.weekday()+i)%7 in weekdays]
    weeks,extra=divmod(max(0,(last-begin).days+1),7)
    count=weeks*len(first)+sum(1 for d in first if (d-begin).days<extra)
    if not count:
        # Same-day work is a last resort and requires an exact, future closing time.
        fallback=end.date() if not day_only and room(daily_window(prefs,end.date(),created),end)>0 else None
        return [fallback for _ in fractions]
    dates=[]
    for fraction in fractions:
        index=int((count-1)*fraction)
        dates.append(first[index%len(first)]+timedelta(weeks=index//len(first)))
    return dates
