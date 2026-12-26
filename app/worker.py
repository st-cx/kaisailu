"""Disposable low priority worker. A stalled website or model cannot block the UI process."""
from __future__ import annotations

import os
import re
import sys
import json
import time
import traceback
import base64
from datetime import timedelta

from store import *
from platform_win import low_priority,energy,fullscreen,read_doc
from core.studio_decision import fingerprint
from transport import Reader,Paused,FetchError
from intake import process_source,read_article,save_read,ingest,redact,excerpts,clean_reason
import intelligence
import portfolio
import analysis_queue

def write_end(store,key,state,result=None,message=''):
    with store.db(True) as c:
        c.execute("""UPDATE jobs SET state=?,ended=?,result=?,message=?,payload='{}' WHERE id=? AND state='running'""",
                  (state,stamp(),compact(result or {}),message[:240],key))
        put(c,'activity',{})

def day_usage(c):
    start=int(clock().replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    return c.execute('SELECT coalesce(sum(bytes),0) FROM runs WHERE at>=?',(start,)).fetchone()[0]

def make_reader(store,manual):
    with store.db() as c:
        perf=get(c,'performance')
        left=max(0,perf['max_mb']*1024**2-day_usage(c))
    if left<=0:raise Paused('达到今天的流量上限，明天自动恢复',3600)
    speed={'light':192,'balanced':640,'fast':1536}[perf['mode']]
    last=[0]
    def gate():
        if time.monotonic()-last[0]<.7:return
        last[0]=time.monotonic()
        with store.db() as c:settings=get(c,'performance')
        if settings['pause_until']>stamp():raise Paused('已按你的设置暂停')
        if not manual and not settings['auto']:raise Paused('已关闭自动抓取')
        if not manual and settings['battery'] and energy():raise Paused('使用电池，暂缓自动任务')
        if settings['fullscreen'] and fullscreen():raise Paused('全屏应用或演示中，暂缓任务')
    gate()
    return Reader(store,gate,speed,min(left,16*1024**2),manual)

def public_material(store,key):
    from core.studio_rules import supplemental,CASES
    if key not in catalogue():raise ValueError('暂时没有可供分析的公开材料')
    event=catalogue()[key]
    template=next((n for n in event['notices'] if n.get('registration')),event['notices'][0])
    with store.db() as c:
        value=c.execute('SELECT entry FROM verified WHERE event=?',(key,)).fetchone()
        fresh=c.execute("SELECT status FROM sources WHERE event=? AND kind='verify'",(key,)).fetchone()
    n=load(value[0]) if value else template
    rule=supplemental(key,n)
    reg=n.get('registration') or {}
    parts=[event['name'],n['title'],reg.get('edition',''),reg.get('conditions',''),rule.get('limits',''),rule.get('reuse',''),
           *rule.get('materials',[])]
    if not fresh or fresh[0] in ('ready','verified','partial'):
        parts.append(reg.get('deadline_label',''))
    if rule.get('rubric'):parts.extend([rule.get('rubric_label',''),*[' '.join(map(str,r)) for r in rule['rubric']]])
    for case in CASES.get(key,[]):parts.append(' · '.join(case[:4]))
    for obs in event.get('lessons',{}).get('observations',[]):parts.append(obs.get('action',''))
    for sample in event.get('lessons',{}).get('papers',[]):
        if sample.get('sample'):parts.append(str(sample['sample'])[:780])
    material='\n'.join(x for x in parts if x)
    if len(material)<90:raise ValueError('只有标题，尚无足够的可核对正文。请补充公告')
    return redact(material)

def focus_text(source):
    if len(source)<12000:return source
    important=[x['quote'] for x in excerpts(source)]
    return '\n'.join([source[:5500],*important,source[-2900:]])[:12200]

def ai_job(store,payload):
    task=payload['task']
    automatic=bool(payload.get('auto'))
    doc=payload.get('article','')
    event=payload.get('event','')
    q=payload.get('question','')
    example=bool(payload.get('examples'))
    if automatic:
        with store.db() as c:
            if q or not analysis_queue.usable(c,payload):raise ValueError('材料、来源或备赛状态已经变化，未自动发送')
    if task=='discovery':
        items=[]
        with store.db() as c:
            for key in payload['ids']:
                article=c.execute('SELECT id,title,source FROM articles WHERE id=?',(key,)).fetchone()
                if article and article['source']==payload['source']:items.append(dict(article))
        if not items:raise ValueError('候选标题已失效')
        material='\n'.join(f"{i}. {redact(x['title'])}" for i,x in enumerate(items))
        result=intelligence.analyze(store,'discovery',material,auto=True)
        queued=0
        with store.db(True) as c:
            for i in result['indices']:
                if i>=len(items):continue
                item=items[i]
                row=c.execute('SELECT content FROM articles WHERE id=?',(item['id'],)).fetchone()
                if row and not row[0] and queued<2:
                    add_job(c,'read',item['id'],dict(source=item['source'],manual=False),priority=12)
                    queued+=1
            put(c,'screen/'+payload['source'],fingerprint(payload['ids']))
        return dict(queued=queued,model=result['model'],ms=result['ms'])
    chosen=None
    if doc:
        with store.db() as c:
            r=c.execute('SELECT * FROM articles WHERE id=?',(doc,)).fetchone()
        if not r or not r['content']:raise ValueError('没有可分析的正文')
        if (r['local'] or r['source'].startswith('src-')) and (automatic or not payload.get('consent')):
            raise ValueError('未授权对这份个人材料调用模型')
        if r['local'] or r['source'].startswith('src-'):
            with store.db() as c:chosen=intelligence.resolve(get(c,'ai'),task)
            if r['digest']!=payload.get('digest') or {k:chosen[k] for k in ('base','model','protocol')}!=payload.get('target'):
                raise ValueError('材料或模型路由已变化，本次未发送，请重新确认')
        event=r['event']
        digest=r['digest']
        material=redact(analysis_queue.award_passages(r['content']) if automatic and r['kind']=='award' else focus_text(r['content']))
        title=r['title']
    else:
        material=analysis_queue.examples(event) if example else public_material(store,event)
        digest=fingerprint(material)
        title=('案例与评分练习 · ' if example else '')+catalogue()[event]['name']
    if automatic and payload.get('digest')!=digest:raise ValueError('材料已有更新，未发送旧版')
    ident=fingerprint([digest,task,q,event,doc])
    if automatic:
        with store.db() as c:
            if c.execute('SELECT 1 FROM insights WHERE id=?',(ident,)).fetchone():
                return dict(cached=True,id=ident)
    answer=intelligence.analyze(store,task,material,redact(q),auto=automatic,route=chosen)
    result=dict(title=title,items=answer['items'],question=q,protocol=answer['protocol'],ms=answer['ms'],tokens=answer['tokens'],examples=example)
    if not doc and not example and fingerprint(public_material(store,event))!=digest:
        raise ValueError('公开材料已经更新，请按新版重新分析')
    with store.db(True) as c:
        if doc:
            latest=c.execute('SELECT digest FROM articles WHERE id=?',(doc,)).fetchone()
            if not latest or latest[0]!=digest:raise ValueError('分析期间正文已更新，请按新版重新分析')
        c.execute('INSERT OR REPLACE INTO insights VALUES(?,?,?,?,?,?,?,?)',
              (ident,event,doc,task,stamp(),answer['model'],compact(result),digest))
        changed(c)
    return dict(**result,id=ident,event=event,model=answer['model'],article=doc)

def run_task(store,job):
    payload=load(job['payload'],{})
    kind=job['kind']
    key=job['subject']
    manual=payload.get('manual',False)
    if kind in ('collect','read'):
        with store.db() as c:
            source=c.execute('SELECT * FROM sources WHERE id=?',(payload.get('source') or key,)).fetchone()
            article=c.execute('SELECT * FROM articles WHERE id=?',(key,)).fetchone() if kind=='read' else None
        if not source or not source['enabled']:raise ValueError('来源已停用')
        if source['cool_until']>stamp():raise ValueError('网站正在冷却，暂时不重复访问')
        source=dict(source)
        reader=make_reader(store,manual)
        if kind=='collect':return process_source(store,source,reader,manual)
        if not article:raise ValueError('找不到公告')
        try:
            item=read_article(reader,source,dict(article))
            with store.db(True) as c:
                ident,stage=save_read(c,source,item,manual)
            return dict(id=ident,stage=stage,event=item['event'],status='document',detail='已读取正文，个人资格需单独核实')
        finally:
            import sys as _sys
            err=_sys.exception()
            with store.db(True) as c:
                if not isinstance(err,Paused):
                    c.execute('INSERT OR REPLACE INTO doc_checks VALUES(?,?,?,?)',
                         (key,stamp(),getattr(err,'kind','failed') if err else 'document',clean_reason(err) if err else '读取了公告正文'))
                c.execute('''INSERT INTO runs(source,at,status,detail,hits,bytes,requests,cached,ms)
                    VALUES(?,?,?,?,?,?,?,?,?)''',(source['id'],stamp(),getattr(err,'kind','failed') if err else 'document',
                    clean_reason(err) if err else '读取了公告正文',0 if err else 1,reader.stats['bytes'],
                    reader.stats['requests'],reader.stats['cached'],int(1000*(time.monotonic()-reader.start))))
    if kind=='ai':return ai_job(store,payload)
    if kind in ('models','probe'):
        with store.db() as c:cfg=get(c,'ai')
        route=intelligence.resolve(cfg,key)
        if kind=='models':return {'models':intelligence.models(route)}
        return intelligence.analyze(store,key,probe=True,route=route)
    if kind=='discover':return portfolio.discover(store)
    if kind=='scan':
        if payload.get('file'):
            results=portfolio.suggestions(base64.b64decode(payload['file'],validate=True))
        else:results=portfolio.scan_index(store)
        return {'items':results}
    if kind=='import':
        from actions import local_notice
        body=read_doc(base64.b64decode(payload.pop('file'),validate=True),payload['suffix'])
        with store.db(True) as c:return local_notice(c,payload,body)
    if kind=='backup':
        path=store.backup(bool(payload.get('auto')))
        return dict(file=path.name,path=str(path))
    if kind=='maintain':
        housekeeping(store)
        return dict(ok=True)
    raise ValueError('不支持的任务')

def housekeeping(store):
    now=stamp()
    with store.db(True) as c:
        c.execute("DELETE FROM jobs WHERE ended>0 AND ended<?",(now-86400,))
        c.execute("UPDATE jobs SET result='{}' WHERE kind IN ('scan','models') AND ended>0 AND ended<?",(now-900,))
        c.execute('DELETE FROM runs WHERE at<?',(now-30*86400,))
        c.execute('DELETE FROM ai_log WHERE at<?',(now-60*86400,))
        c.execute('DELETE FROM cooldowns WHERE until_ts<?',(now-86400,))
        c.execute('DELETE FROM notifications WHERE created<? AND (seen>0 OR active=0)',(now-60*86400,))
        c.execute('DELETE FROM http_cache WHERE at<?',(now-8*86400,))
        total=0
        for r in c.execute('SELECT url,size FROM http_cache ORDER BY at DESC').fetchall():
            total+=r['size']
            if total>48*1024**2:c.execute('DELETE FROM http_cache WHERE url=?',(r['url'],))
        c.execute("""DELETE FROM articles WHERE local=0 AND event='' AND first_seen<? AND revision=1 AND source NOT LIKE 'src-%'
            AND NOT EXISTS(SELECT 1 FROM insights WHERE article=articles.id)""",(now-60*86400,))
        c.execute('DELETE FROM doc_checks WHERE NOT EXISTS(SELECT 1 FROM articles WHERE articles.id=doc_checks.article)')
        put(c,'cleaned',now)
    db=store.connect()
    try:db.execute('PRAGMA wal_checkpoint(PASSIVE)')
    finally:db.close()

def main(store,ident):
    low_priority(True)
    with store.db() as c:
        row=c.execute("SELECT * FROM jobs WHERE id=? AND state='running'",(ident,)).fetchone()
    if not row:return
    try:
        result=run_task(store,dict(row))
        write_end(store,ident,'done',result,result.get('detail','已完成'))
    except Paused as exc:
        with store.db(True) as c:
            c.execute("UPDATE jobs SET state='queued',started=0,message=? WHERE id=?",(str(exc),ident))
            put(c,'activity',{})
            put(c,'wait_until',stamp()+min(300,exc.retry))
    except (ValueError,FetchError) as exc:
        reason=str(exc)
        if not re.search('[\u4e00-\u9fa5]',reason):reason='输入或返回的数据格式有误'
        write_end(store,ident,'failed',message=reason[:190])
    except Exception as exc:
        write_end(store,ident,'failed',message='执行未完成，原有数据不变 · '+type(exc).__name__)
        with store.db(True) as c:
            put(c,'last_error',dict(kind=row['kind'],error=type(exc).__name__,
                trace=[Path(t.filename).name+'#'+str(t.lineno) for t in traceback.extract_tb(exc.__traceback__)[-6:]],at=stamp()))

if __name__=='__main__':main(Store(sys.argv[1]),sys.argv[2])
