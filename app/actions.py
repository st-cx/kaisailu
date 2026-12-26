"""Validated local changes. All network work is enqueued outside the browser request."""
from __future__ import annotations
import re
import secrets
import base64
from datetime import datetime,date
from urllib.parse import urlsplit

import intelligence
import portfolio
from board import Board,profile_from
from core.studio_decision import fingerprint,OUTCOME,END_STATES
from core.studio_plan import STEPS,view
from store import *
from intake import ingest,classify,norm
from transport import checked_url
import analysis_queue

class Conflict(ValueError):pass

def setting(c,p):
    name=p['name']
    v=p['value']
    if not isinstance(v,dict):raise ValueError('设置格式有误')
    old=get(c,name)
    if name=='profile':
        value=profile_from(v)
        if old['school']!=value['school'] and value['school']=='wyu':
            c.execute("UPDATE sources SET next_at=min(next_at,?) WHERE id='check-guide-20'",(stamp()+6,))
    elif name=='performance':
        value=dict(auto=bool(v['auto']),pause_until=old['pause_until'],battery=bool(v['battery']),
            fullscreen=bool(v['fullscreen']),cpu=number(v['cpu'],30,95),mode=choice(v['mode'],('light','balanced','fast')),
            max_mb=number(v['max_mb'],8,1024),interval=number(v['interval'],2,48))
        if value['interval']<old['interval']:
            c.execute("UPDATE sources SET next_at=min(next_at,last_at+?) WHERE kind='verify' AND last_at>0",(value['interval']*3600,))
    elif name=='alerts':
        def hm(name):
            t=text(v[name],5,False)
            if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t):raise ValueError('时间需使用 24 小时格式')
            return t
        days=sorted(set(number(x,0,30) for x in v['days']),reverse=True)
        value=dict(rules=bool(v['rules']),tasks=bool(v['tasks']),new=bool(v['new']),desktop=bool(v['desktop']),
            opportunities=bool(v.get('opportunities',old.get('opportunities',v['new']))),
            private=bool(v['private']),limit=number(v['limit'],1,12),days=days,quiet_start=hm('quiet_start'),
            quiet_end=hm('quiet_end'),digest=hm('digest'))
        if old['desktop']!=value['desktop']:
            c.execute('UPDATE notifications SET sent=? WHERE sent=0',(stamp(),))
        if not value['new']:c.execute("UPDATE notifications SET active=0 WHERE kind='news'")
        if not value['opportunities']:c.execute("UPDATE notifications SET active=0 WHERE kind='opportunity'")
        if not value['rules']:c.execute("UPDATE notifications SET active=0 WHERE kind='article'")
    elif name=='ai':
        value=intelligence.update_config(v,old)
        if not value['enabled'] or not value['auto'] or not value['daily']:
            c.execute("""UPDATE jobs SET state='cancelled',ended=?,payload='{}',message='已关闭自动分析'
              WHERE state='queued' AND kind='ai' AND json_extract(payload,'$.auto')=1""",(stamp(),))
    else:raise ValueError('未知设置')
    put(c,name,value)
    changed(c)
    return {'saved':name}

def new_plan(d,v):
    return dict(id=secrets.token_hex(8),event=d['key'],title=d['name'],created=stamp(),baseline=v['snapshot'],version=0,
        outcome='active',progress=[],custom=[],project='',team=0,notes='',paused=False,archived=False)

def ensure_version(p,plan):
    if plan and (p.get('version') is None or int(p['version'])!=plan['version']):
        raise Conflict('备赛计划已在其他窗口更新，请刷新后再操作')

def task_fields(v,data,old=None):
    option=data.get('notice','')
    if option:
        if option not in v['options']:raise ValueError('该赛程已变化，或已经加入')
        item=dict(v['options'][option])
    else:
        phase=bool(data.get('phase'))
        dt=date.fromisoformat(text(data['date'],10,False))
        if not 2000<=dt.year<=2100:raise ValueError('日期范围不正确')
        name=text(data['name'],70,False)
        detail=text(data.get('detail'),500) or ('个人记录，请以本阶段正式通知为准。' if phase else '个人待办')
        hm=text(data.get('clock'),5)
        if hm and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',hm):raise ValueError('时间格式不正确')
        group=choice(data.get('group','其他'),STEPS) if phase else ''
        item=dict(name=name,date=dt.isoformat(),clock=hm,phase=phase,group=group,detail=detail)
    return dict(item,key=old or 'u-'+secrets.token_hex(7))

def plan_action(c,p):
    board=Board(c)
    key=p['event']
    d=board.focused(key)
    v=board.plan_map.get(key)
    plan=v and v['plan']
    op=p['op']
    if op=='start':
        if plan:
            if not plan['archived']:return dict(event=key)
            ensure_version(p,plan)
            plan['archived']=False
        else:
            v=view(None,board.events[key],d,board.data,board.now,versions=d['versions'])
            plan=new_plan(d,v)
    elif not plan:raise ValueError('请先加入备赛')
    else:ensure_version(p,plan)
    if op=='toggle':
        task=next((t for t in v['tasks'] if t['key']==p['key']),None)
        if not task:raise ValueError('任务已经变化')
        done=set(plan['progress'])
        if p['done'] and (task['stale'] or task['conflict']):raise ValueError('请先核对该任务的日期')
        if p['done']:done.add(task['key'])
        else:done.discard(task['key'])
        plan['progress']=sorted(done)
    elif op=='update':
        project=p.get('project','')
        if project and project not in board.project_by_id:raise ValueError('项目已移除，请重新选择')
        plan.update(project=project,team=number(p.get('team',0),0,100),notes=text(p.get('notes'),1600))
    elif op=='accept':
        if v['signature']!=p.get('signature'):raise Conflict('确认期间又有变化，请对照最新内容')
        if not v.get('can_accept'):raise ValueError('尚有待核来源或资格问题，不能采用新计划')
        plan['baseline']=v['snapshot']
        if p.get('reopen'):
            affected=set(k for change in v['changes'] for k in change['targets'])
            plan['progress']=[k for k in plan['progress'] if k not in affected]
    elif op=='task':
        if len(plan['custom'])>=80:raise ValueError('每个计划最多设置 80 个自定义节点')
        original=p.get('task_id')
        if original and not any(x['key']==original for x in plan['custom']):raise ValueError('找不到原任务')
        item=task_fields(v,p,original)
        practice=next((t.get('practice','') for t in plan['custom'] if t['key']==original),p.get('practice',''))
        if practice:
            if item.get('phase') or not re.fullmatch(r'(rubric|case)-\d{1,3}|ai-[a-z0-9]{8,64}-\d{1,2}',practice):
                raise ValueError('练习标识无效')
            if any(t['key']!=original and t.get('practice')==practice for t in plan['custom']):
                raise ValueError('这项练习已在清单中')
            item['practice']=practice
        plan['custom']=[t for t in plan['custom'] if t['key']!=original]+[item]
    elif op=='remove_task':
        key_to_remove=p['key']
        if not any(t['key']==key_to_remove for t in plan['custom']):raise ValueError('只能移除自定义任务')
        plan['custom']=[t for t in plan['custom'] if t['key']!=key_to_remove]
        plan['progress']=[k for k in plan['progress'] if k!=key_to_remove]
    elif op=='outcome':
        outcome=choice(p['outcome'],OUTCOME)
        memo=text(p.get('memo'),600)
        if plan['outcome']!=outcome:
            c.execute('INSERT INTO feedback(event,at,outcome,tags,notes) VALUES (?,?,?,?,?)',
                      (key,stamp(),outcome,compact(d['tags']),memo))
        plan['outcome']=outcome
    elif op=='pause':plan['paused']=bool(p.get('paused'))
    elif op=='archive':plan['archived']=bool(p['archived'])
    elif op!='start':raise ValueError('不支持的备赛操作')
    plan['version']+=1
    c.execute('INSERT OR REPLACE INTO plans VALUES(?,?)',(key,compact(plan)))
    if op=='start':analysis_queue.defer_examples(c,key)
    elif not analysis_queue.active_plan(c,key):
        analysis_queue.cancel(c,'tag=?',('examples/'+key,),'已暂停或结束备赛')
    changed(c)
    return dict(event=key,version=plan['version'])

def self_check(c,p):
    key=p['event']
    board=Board(c)
    d=board.focused(key)
    if p.get('op')=='session':
        if p.get('previous')!=d['track'] or p.get('edition')!=d['edition']:
            raise Conflict('当前届次或场次已变更，请重新选择')
        target=choice(p['track'],[s['track'] for s in d.get('sessions',[]) if not s['closed']])
        plan=board.data['plans'].get(key)
        ensure_version(p,plan)
        sessions=board.data['sessions']
        sessions[key]=dict(edition=d['edition'],track=target)
        put(c,'sessions',sessions)
        if plan:
            # Retain the previous snapshot until the student reviews the rescheduling.
            plan['version']+=1
            c.execute('UPDATE plans SET data=? WHERE event=?',(compact(plan),key))
        changed(c)
        return dict(event=key,track=target)
    check=d.get('check',{})
    if not check or p.get('token')!=check.get('token'):raise Conflict('个人信息、赛道或条件已更新，请重新核对')
    answers={row['key']:choice(p['answers'].get(row['key'],'unknown'),('yes','no','unknown')) for row in check['rows']}
    c.execute('INSERT OR REPLACE INTO answers VALUES(?,?)',(key,compact(dict(token=check['token'],answers=answers))))
    changed(c)
    return dict(event=key)

def project_action(c,p):
    if p['op']=='save':
        ident=p['item'].get('id','')
        portfolio.save(c,portfolio.project(p['item'],ident),bool(ident))
    elif p['op']=='import':return portfolio.import_many(c,p['items'])
    elif p['op']=='delete':
        project=text(p['id'],32,False)
        if any(load(r[0]).get('project')==project for r in c.execute('SELECT data FROM plans')):
            raise ValueError('有计划关联此项目，请先解除关联')
        prior=c.execute('SELECT data FROM projects WHERE id=?',(project,)).fetchone()
        if prior:put(c,'project_skip',(get(c,'project_skip',[])+[fingerprint(load(prior[0])['name'].casefold())])[-120:])
        c.execute('DELETE FROM projects WHERE id=?',(project,))
        changed(c)
    elif p['op']=='watch':
        if not get(c,'project_index',''):raise ValueError('当前没有关联本机项目索引')
        enabled=p.get('enabled') is True
        put(c,'project_auto',enabled)
        if enabled:
            put(c,'project_checked',stamp())
            add_job(c,'discover',priority=7)
        else:
            put(c,'project_tips',[])
            put(c,'project_scan_id','')
            c.execute("UPDATE jobs SET state='cancelled',ended=?,message='已关闭项目建议' WHERE kind='discover' AND state='queued'",(stamp(),))
        changed(c)
    elif p['op']=='preview':
        return {'job':add_job(c,'scan',priority=92)}
    else:raise ValueError('不支持的项目操作')
    return {'saved':True}

def source_action(c,p):
    op=p['op']
    if op=='add':
        name=text(p.get('name'),90,False)
        url=checked_url(text(p['url'],1800,False))
        kind=choice(p.get('kind'),('article','index'))
        if c.execute('SELECT 1 FROM sources WHERE url=?',(url,)).fetchone():raise ValueError('这个网址已经在跟踪列表中')
        if c.execute("SELECT count(*) FROM sources WHERE origin='user'").fetchone()[0]>=150:raise ValueError('请先整理现有的自选来源')
        key=p.get('event','')
        if key:Board(c).focused(key)
        ident='src-'+secrets.token_hex(7)
        c.execute('''INSERT INTO sources(id,name,url,event,kind,next_at,priority,origin) VALUES(?,?,?,?,?,?,70,'user')''',
                  (ident,name,url,key,kind,stamp()))
        changed(c)
        return {'job':add_job(c,'collect',ident,dict(manual=True),priority=85),'id':ident}
    if op=='coverage':
        now=stamp()
        perf=get(c,'performance')
        if perf['pause_until']>now or not perf['auto']:raise ValueError('请先恢复自动采集，补查会在空闲时进行')
        campus=get(c,'profile')['school']=='wyu'
        ids=[s[0] for s in c.execute("""SELECT s.id FROM sources s WHERE s.enabled=1 AND s.last_at=0
             AND s.cool_until<=? AND (s.kind!='campus' OR ?) AND s.next_at>?
             AND NOT EXISTS(SELECT 1 FROM jobs WHERE subject=s.id AND state IN ('running','queued'))
             ORDER BY s.priority DESC,s.next_at""",(now,int(campus),now))]
        c.executemany('UPDATE sources SET next_at=? WHERE id=?',((now,ident) for ident in ids))
        if ids:changed(c)
        return dict(count=len(ids))
    if op=='refresh':
        perf=get(c,'performance')
        if perf['pause_until']>stamp():raise ValueError('后台已暂停，请恢复后再更新')
        ids=p.get('ids',[])
        if not isinstance(ids,list) or len(ids)>14:raise ValueError('一次最多核对 14 个来源')
        sources=c.execute('''SELECT * FROM sources WHERE enabled=1 ORDER BY priority DESC,next_at''').fetchall()
        if not ids:
            ids=[s['id'] for s in sorted(sources,key=lambda s:(s['last_at']!=0,s['last_at'],-s['priority']))
                 if (s['kind']=='verify' or s['origin']=='user') and s['cool_until']<=stamp() and s['last_at']<=stamp()-60][:12]
        result=[]
        for r in sources:
            if r['id'] not in ids or r['cool_until']>stamp():continue
            if r['last_at']>stamp()-60:continue
            result.append(add_job(c,'collect',r['id'],dict(manual=True),priority=85))
        if not result:raise ValueError('近期已核对、处于冷却或来源已停用，请稍后再试')
        return {'count':len(result),'job':result[0] if len(result)==1 else ''}
    if op=='enabled':
        c.execute('UPDATE sources SET enabled=? WHERE id=?',(int(bool(p['enabled'])),p['id']))
        if not p['enabled']:
            c.execute("""UPDATE jobs SET state='cancelled',ended=?,message='该来源已暂停',payload='{}'
              WHERE state='queued' AND (subject=? OR json_extract(payload,'$.source')=?)""",(stamp(),p['id'],p['id']))
        changed(c)
        return {'saved':True}
    if op=='read':
        row=c.execute('SELECT * FROM articles WHERE id=?',(p['id'],)).fetchone()
        if not row or row['local']:raise ValueError('该条记录没有可核实的网址')
        s=c.execute('SELECT * FROM sources WHERE id=?',(row['source'],)).fetchone()
        if not s or not s['enabled'] or s['cool_until']>stamp():raise ValueError('来源已暂停或处于冷却')
        return {'job':add_job(c,'read',p['id'],dict(source=s['id'],manual=True),priority=83)}
    raise ValueError('不支持的来源操作')

def local_notice(c,p,body):
    key=p.get('event','')
    if key:Board(c).focused(key)
    title=text(p['title'],150,False)
    if len(body.strip())<20:raise ValueError('请提供至少 20 个字的公告正文')
    if len(body)>130000:raise ValueError('正文超过 13 万字')
    old=None
    if p.get('replace'):
        old=c.execute('SELECT * FROM articles WHERE id=? AND local=1',(p['replace'],)).fetchone()
        if not old or old['digest']!=p.get('digest'):raise Conflict('原通知已变化，请重新打开')
        key=old['event']
    ident=old['id'] if old else secrets.token_hex(10)
    origin=old['source'] if old else 'private-'+ident
    key=key or 'local-'+ident
    item=dict(id=ident,title=title,event=key,url='',kind=classify(title),published='',content=body)
    _,stage=ingest(c,dict(id=origin,origin='user',event=key),item,local=True)
    return dict(id=ident,event=key,stage=stage)

def article_action(c,p):
    if p['op']=='personal_rule':
        from local_rules import store_rule
        return store_rule(c,p)
    if p['op']=='import':return local_notice(c,p,p['content'])
    if p['op']=='review':
        r=c.execute('SELECT * FROM articles WHERE id=?',(p['id'],)).fetchone()
        if not r or r['digest']!=p.get('digest'):raise Conflict('原文有更新，先读新版再标记')
        if not r['content']:raise ValueError('尚未核到正文')
        c.execute('UPDATE articles SET reviewed=? WHERE id=?',(stamp(),r['id']))
        c.execute("UPDATE notifications SET seen=? WHERE id=? OR id=?",(stamp(),'revision-'+r['id']+'-'+str(r['revision']),'new-'+r['id']))
        changed(c)
        return dict(event=r['event'])
    if p['op']=='follow':
        r=c.execute('SELECT * FROM articles WHERE id=?',(p['id'],)).fetchone()
        if not r:raise ValueError('未找到这篇公告')
        event=r['event'] or 'local-'+r['id']
        c.execute('UPDATE articles SET event=? WHERE id=?',(event,r['id']))
        changed(c)
        return dict(event=event)
    raise ValueError('不存在的公告操作')

def request_ai(c,p):
    op=p['op']
    task=choice(p.get('task','advice'),(*intelligence.PURPOSES,'default') if op in ('probe','models') else intelligence.PURPOSES)
    if op in ('probe','models'):
        # Route configuration is read in the worker. Never copy a secret to the jobs table.
        return {'job':add_job(c,op,task,priority=105)}
    if op!='analyze':raise ValueError('不支持的模型操作')
    if not get(c,'ai')['enabled']:raise ValueError('请先在设置启用模型')
    key=p.get('event','')
    approved={}
    doc=p.get('article','')
    if doc:
        r=c.execute('SELECT * FROM articles WHERE id=?',(doc,)).fetchone()
        if not r or not r['content']:raise ValueError('尚未提取文本')
        if (r['local'] or r['source'].startswith('src-')) and p.get('consent') is not True:
            raise ValueError('需要本人确认是否将这篇自选材料交给当前模型')
        key=r['event']
        if p.get('digest') and r['digest']!=p['digest']:raise Conflict('这份材料已有更新，请对照新版重新选择')
        if r['local'] or r['source'].startswith('src-'):
            route=intelligence.resolve(get(c,'ai'),task)
            target={k:route[k] for k in ('base','model','protocol')}
            if p.get('target')!=target or p.get('digest')!=r['digest']:
                raise Conflict('材料或路由已改变，请重新确认本次分析')
            approved=dict(target=target,digest=r['digest'])
    else:
        Board(c).focused(key)
        if key.startswith('local-'):raise ValueError('请从原文页面选择需要分析的材料')
    question=text(p.get('question'),500)
    if task=='discovery':raise ValueError('采集筛选由后台在候选列表中运行')
    token=fingerprint([key,doc,question,task])
    payload=dict(task=task,event=key,article=doc,question=question,auto=False,consent=p.get('consent') is True,**approved)
    return {'job':add_job(c,'ai',doc or key,payload,tag='manual/'+token,priority=99)}

def notify_action(c,p):
    op=p['op']
    if op=='all':
        now=stamp()
        c.execute('UPDATE notifications SET seen=? WHERE active=1 AND seen=0 AND snooze<=?',(now,now))
    elif op=='seen':c.execute('UPDATE notifications SET seen=? WHERE id=?',(stamp(),p['id']))
    elif op=='snooze':
        delay=number(p.get('minutes',60),5,1440)
        c.execute('UPDATE notifications SET sent=0,seen=0,snooze=? WHERE id=?',(stamp()+60*delay,p['id']))
    elif op=='test':
        notify(c,'test-'+secrets.token_hex(8),'test','','开赛路 · 本机提醒测试','这一条用于验证 Windows 通知通道。',0)
    else:raise ValueError('未知的提醒操作')
    return {'saved':True}

def dispatch(store,action,p):
    if not isinstance(p,dict):raise ValueError('参数格式错误')
    with store.db(True) as c:
        if action=='pause':
            perf=get(c,'performance')
            minutes=number(p.get('minutes',0),0,7*24*60)
            perf['pause_until']=stamp()+60*minutes if minutes else 0
            put(c,'performance',perf)
            if not minutes:put(c,'wait_until',0)
            return dict(until=perf['pause_until'])
        if action=='backup':return dict(job=add_job(c,'backup',priority=100))
        if action=='cancel':
            c.execute("UPDATE jobs SET state='cancelled',ended=?,message='已取消',payload='{}' WHERE id=? AND state='queued'",(stamp(),p['id']))
            return dict(cancelled=bool(c.execute('SELECT changes()').fetchone()[0]))
        fn={'settings':setting,'plan':plan_action,'check':self_check,'project':project_action,'source':source_action,
            'article':article_action,'ai':request_ai,'inbox':notify_action}.get(action)
        if fn is None:raise ValueError('不支持的操作')
        value=fn(c,p)
        if action in ('plan','check','settings','article','source','project'):Board(c).sync_alerts(c)
        return value
