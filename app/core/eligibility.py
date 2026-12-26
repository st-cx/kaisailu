from datetime import datetime,timedelta,timezone
from urllib.parse import urlsplit

def timestamp(value):
    try:
        parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
        return parsed if parsed.tzinfo else None
    except (AttributeError,TypeError,ValueError):
        return None

def level_allowed(reg,level):
    accepted=set(reg.get('eligible_levels') or [])
    groups={'专科':{'associate','undergraduate'},'本科':{'undergraduate','bachelor'},'研究生':{'master','doctor','graduate_equivalent'}}
    return not accepted or level not in groups or bool(accepted & groups[level])

def active_registration(event,profile,now):
    area=profile.get('school_region','mainland')
    for n in event['notices']:
        r=n.get('registration')
        if not isinstance(r,dict) or n.get('collection_status')!='ok' or n.get('registration_issue') or n.get('superseded'):continue
        if not r.get('edition') or not isinstance(r.get('regions'),dict):continue
        from .studio_decision import reject_person
        if reject_person(r,profile):continue
        school=profile.get('school','wyu')
        if school=='wyu' and n.get('wyu_correction_pending'):continue
        if r.get('school_id') and r['school_id']!=school:continue
        if school in r.get('exclude_schools',[]):continue
        if r.get('regions',{}).get(area) not in ('yes','conditional'):continue
        level=profile.get('level')
        if not level_allowed(r,level):continue
        try:url=urlsplit(r.get('url') or '')
        except (TypeError,ValueError):continue
        if not isinstance(r.get('url'),str) or '\\' in r['url']:continue
        if url.scheme!='https' or url.username is not None or not url.hostname or any(ord(c)<=32 for c in r['url']):continue
        checked=timestamp(r.get('verified_at'))
        end=timestamp(r.get('closes_at'))
        start=timestamp(r.get('opens_at'))
        if not checked or not timedelta(0)<=now-checked<=timedelta(hours=30):continue
        if not end or now>=end or (r.get('opens_at') and (not start or now<start)):continue
        if profile.get('school','wyu')=='wyu' and n.get('source_id')=='national-sanchuang' and not r.get('wyu_verified'):continue
        r=dict(r,deadline_at=r['closes_at'],effective_date_only=bool(r.get('date_only')))
        if profile.get('school','wyu')=='wyu' and r.get('wyu_closes_at'):
            local=timestamp(r['wyu_closes_at'])
            if not local or now>=local:continue
            if local<end:
                return dict(r,deadline_at=r['wyu_closes_at'],campus_deadline=True,effective_date_only=bool(r.get('wyu_date_only',r.get('date_only'))),deadline_label=r.get('wyu_deadline_label',local.date().isoformat()).replace('入库 ','选拔 ')+' · '+r.get('deadline_label',end.date().isoformat()))
            return r
        if not r.get('date_only') and n.get('source_id','').startswith('international-'):
            beijing=end.astimezone(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M')
            return dict(r,deadline_label='北京时间 '+beijing+' 截止',organizer_deadline=r.get('deadline_label'))
        if r.get('date_only') and n.get('source_id','').startswith('international-'):
            meaning={'international-ca_illustration':'延期收件截止','international-young_ones':'最终截止','international-mit_cep':'常规报名截止'}
            label=end.date().isoformat()+' '+meaning.get(n['source_id'],'截止')+'（主办方未注明时刻）'
            return dict(r,deadline_label=label,organizer_deadline=r.get('deadline_label'))
        return r
    return None
