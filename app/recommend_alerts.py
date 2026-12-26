"""Local inbox reconciliation. Preserve read/sent history while retiring stale alerts."""
from __future__ import annotations

from core.studio_decision import fingerprint
from leads import classify_lead
from store import get,notify


def retire_news(c,now):
    """Recheck a bounded set of active notices using the same rules as the home screen."""
    rows=c.execute("""SELECT n.id AS alert,a.id,a.event,a.title,a.published,a.kind,a.local,a.reviewed,
            substr(a.content,1,12000) AS snippet,s.kind AS source_kind,s.origin,s.enabled
        FROM notifications n LEFT JOIN articles a ON a.id=substr(n.id,5)
        LEFT JOIN sources s ON s.id=a.source
        WHERE n.active=1 AND n.kind='news' AND n.id LIKE 'new-%'
        ORDER BY n.created DESC LIMIT 256""").fetchall()
    if not rows:return 0
    profile=get(c,'profile')
    plans={r[0] for r in c.execute('SELECT event FROM plans')}
    retire=[]
    for r in rows:
        source=dict(kind=r['source_kind'],enabled=r['enabled'],origin=r['origin'])
        if (not r['id'] or r['reviewed'] or not r['enabled'] or
                not classify_lead(r,source,profile,plans,now)):
            retire.append((r['alert'],))
    if retire:c.executemany('UPDATE notifications SET active=0 WHERE id=?',retire)
    return len(retire)


def candidate(d,board):
    if not d['available'] or d['key'] in board.plan_map or d['key'] in board.data['plans']:return False
    source=board.data['sources'].get(d['key'],{})
    if not source.get('enabled') or source.get('status')!='verified':return False
    work=d['work']
    if not d['projects'] or d['score']<68 or d['days'] is None or not 1<=d['days']<=60:return False
    if work.get('shortfall_minutes') or work['capacity'] is None or work['capacity']<work['need']:return False
    if d['route']=='paid' or '收费' in d['fee'] or '云服务用量' in d['fee']:return False
    return not any(r['event']==d['key'] for r in board.feedback)


def sync(c,board,prefs):
    """One relevant verified lead per day at most. An earlier reminder is never resurrected."""
    retire_news(c,board.now)
    today=int(board.now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    profile=board.profile
    active=bool(prefs.get('opportunities',prefs['new']) and profile.get('level') and profile.get('hours')
                and (profile.get('major') or profile.get('interests')))
    available={}
    if active:
        for row in board.items:
            d=board.rows[row['key']]
            if not candidate(d,board):continue
            ident='fit-'+fingerprint([d['key'],d['edition'],d['track']])
            available[ident]=d
    occupied=False
    prior=set()
    for n in c.execute("SELECT id,created,active,snooze FROM notifications WHERE kind='opportunity'").fetchall():
        prior.add(n['id'])
        occupied=occupied or max(n['created'],n['snooze'])>=today
        # A card counts against its day's limit even if cited evidence is later withdrawn.
        if n['active'] and (n['id'] not in available or max(n['created'],n['snooze'])<today-86400):
            c.execute("UPDATE notifications SET active=0 WHERE id=?",(n['id'],))
    if occupied or board.now.strftime('%H:%M')<prefs['digest']:return
    if any(p['changes'] and not p['inactive'] for p in board.plans):return
    for ident,d in available.items():
        if ident in prior:continue
        due=d['display_deadline'].replace(' 北京时间','')
        action=d['projects'][0]['next_step'] or d['guide']
        label='自查已通过，报名以审核为准' if d['state']=='open' else '个人条件待核'
        notify(c,ident,'opportunity',d['key'],'今日可核对 · '+d['short'],
               f"{label}。{due} 截止，首轮约 {d['work']['need']} 小时。{action}",2,int(board.now.timestamp()))
        return
