"""Idle-first supervisor with a single low priority process and interruptible I/O."""
from __future__ import annotations

import os
import subprocess
import threading
import time
import ctypes
from pathlib import Path

from store import *
from platform_win import WIN,energy,fullscreen,notice_state,clamp_child,close_job,python_cmd,CREATE_HIDDEN,IDLE_PRIORITY
from board import Projection
import analysis_queue
from intelligence import today_count

JOB_NAMES={'collect':'核对来源','read':'读取正文','scan':'整理项目索引','discover':'查找历史项目','ai':'模型分析','probe':'测试路由',
           'models':'读取模型目录','backup':'创建备份','maintain':'整理本机缓存','import':'提取材料'}
LIMIT={'collect':145,'read':65,'scan':35,'discover':35,'ai':132,'models':25,'probe':120,'backup':90,'maintain':65,'import':25}

def quiet_at(p,now):
    hm=now.strftime('%H:%M')
    start,end=p['quiet_start'],p['quiet_end']
    if start==end:return False
    return (start<=hm<end) if start<end else (hm>=start or hm<end)

def deliver(store,tray,now=None,suppress=False,os_state=None):
    if not tray or suppress:return 0
    now=now or clock()
    ts=int(now.timestamp())
    if os_state is None:os_state=notice_state()
    with store.db() as c:
        pref=get(c,'alerts')
        if not pref['desktop']:return 0
        pending=c.execute("""SELECT * FROM notifications WHERE seen=0 AND active=1 AND sent=0
             AND snooze<=? AND (created>? OR snooze>?) ORDER BY rank,created DESC LIMIT 32""",(ts,ts-86400,ts-86400)).fetchall()
        if not pending:return 0
        tests=[n for n in pending if n['kind']=='test']
        if tests:pending=tests
        else:
            if quiet_at(pref,now) or os_state not in (1,5):return 0
            start=int(now.replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
            n,last=c.execute("""SELECT count(DISTINCT sent),coalesce(max(sent),0) FROM notifications
                 WHERE sent>=? AND kind!='test'""",(start,)).fetchone()
            if n>=pref['limit'] or last>ts-1200:return 0
            pending=[r for r in pending if r['kind'] not in ('tasks','news','opportunity') or
                     now.strftime('%H:%M')>=pref['digest'] or r['snooze']>0]
            if not pending:return 0
    first=pending[0]
    if tests:title,detail=first['title'],first['detail']
    elif pref['private']:title,detail='开赛路 · 备赛提醒',f'{len(pending)} 条备赛动态待查看，点击打开提醒中心。'
    else:
        title='开赛路 · '+first['title'][:38]
        detail=first['detail'][:134]+(f'，另有 {len(pending)-1} 条动态' if len(pending)>1 else '')
    if not tray.balloon(title,detail):return 0
    with store.db(True) as c:
        c.executemany('UPDATE notifications SET sent=? WHERE id=? AND sent=0',[(ts,x['id']) for x in pending])
    return len(pending)

def usage(c):
    start=int(clock().replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    return c.execute('SELECT coalesce(sum(bytes),0) FROM runs WHERE at>=?',(start,)).fetchone()[0]

def quiet_reason(c,perf,busy,charge,game,manual=False):
    if perf['pause_until']>stamp():return '已暂停，'+clock(perf['pause_until']).strftime('%m-%d %H:%M')+' 恢复'
    if perf['fullscreen'] and game:return '全屏或演示中，稍后再试'
    if not manual:
        if not perf['auto']:return '自动采集已关闭'
        if perf['battery'] and charge:return '电池供电，已暂缓'
        if busy>=perf['cpu']:return '系统负载较高，已让出资源'
    if usage(c)>=perf['max_mb']*1024**2:return '已达到今天的流量上限'
    if get(c,'wait_until',0)>stamp() and not manual:return '暂缓一轮，稍后重试'
    return ''

def push_due(c,now,perf):
    campus=get(c,'profile')['school']=='wyu'
    source=c.execute("""SELECT s.* FROM sources s WHERE enabled=1 AND next_at<=? AND cool_until<=?
            AND (s.kind!='campus' OR ?)
            AND NOT EXISTS(SELECT 1 FROM jobs j WHERE j.subject=s.id AND j.state IN ('queued','running'))
            ORDER BY EXISTS(SELECT 1 FROM plans WHERE event=s.event) DESC,s.priority DESC,next_at LIMIT 1""",(now,now,int(campus))).fetchone()
    if source:add_job(c,'collect',source['id'],dict(manual=False),priority=20 if source['kind']=='verify' else 10)

def claim(store,cpu,permit_auto):
    now=stamp()
    with store.db(True) as c:
        perf=get(c,'performance')
        charge,game=energy(),fullscreen()
        reason=quiet_reason(c,perf,cpu,charge,game)
        if not reason and permit_auto:
            push_due(c,now,perf)
        quota=None
        for job in c.execute("SELECT id,kind,subject,priority,created FROM jobs WHERE state='queued' ORDER BY priority DESC,created LIMIT 80").fetchall():
            if job['priority']<70 and (not permit_auto or reason):continue
            if job['kind'] in ('read','collect') and quiet_reason(c,perf,cpu,charge,game,True):continue
            if job['kind']=='ai' and job['priority']<70:
                if job['created']<=now-analysis_queue.LIFETIME:
                    analysis_queue.cancel(c,'id=?',(job['id'],),'等待超过七天，已保留原文并取消分析')
                    continue
                if quota is None:quota=get(c,'ai')['daily']-today_count(c)
                if quota<=0:continue
                payload=load(c.execute('SELECT payload FROM jobs WHERE id=?',(job['id'],)).fetchone()[0])
                if not analysis_queue.usable(c,payload):
                    analysis_queue.cancel(c,'id=?',(job['id'],))
                    continue
            c.execute("UPDATE jobs SET state='running',started=?,message='' WHERE id=?",(now,job['id']))
            name=JOB_NAMES[job['kind']]
            if job['kind']=='collect':
                r=c.execute('SELECT name FROM sources WHERE id=?',(job['subject'],)).fetchone()
                if r:name+=' · '+r['name'][:36]
            put(c,'activity',dict(kind=job['kind'],title=name,start=now,id=job['id']))
            return dict(job),reason
        return None,reason

def maintenance(store):
    with store.db(True) as c:
        if get(c,'project_index','') and get(c,'project_auto',True) and stamp()-get(c,'project_checked',0)>=4*3600:
            add_job(c,'discover',priority=7)
            put(c,'project_checked',stamp())
        if stamp()-get(c,'cleaned',get(c,'installed',0))>86400:
            if not c.execute("SELECT 1 FROM jobs WHERE kind='maintain' AND created>?",(stamp()-3600,)).fetchone():
                add_job(c,'maintain',priority=5)
        if stamp()-get(c,'installed',0)>7200:
            today=int(clock().replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
            if not c.execute("SELECT 1 FROM jobs WHERE kind='backup' AND created>=?",(today,)).fetchone():
                add_job(c,'backup',payload=dict(auto=True),priority=6)

class Manager:
    def __init__(self,store,board=None,*,offline=False,suppress=False):
        self.store=store
        self.projection=board or Projection(store)
        self.tray=None
        self.offline=offline
        self.suppress=suppress
        self.halt=threading.Event()
        self.wake=threading.Event()
        self.thread=threading.Thread(target=self.loop,name='KaisailuSupervisor',daemon=True)
        self.busy=0
        self.reason=''
        self.proc=None
        self.last=0
        self.last_alert=0
        self.last_maintain=0
        self.next_auto=0
        self.fault=''
        self.wake.set()

    def start(self):self.thread.start()
    def stop(self):
        self.halt.set()
        self.wake.set()
        if self.thread.is_alive():self.thread.join(3)
    def signal(self):
        self.last_alert=0
        self.wake.set()

    def run_one(self,job):
        key=job['id']
        proc=subprocess.Popen(python_cmd('worker.py',self.store.home,key),
              stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
              creationflags=CREATE_HIDDEN|IDLE_PRIORITY,cwd=HOME)
        self.proc=proc
        handle=clamp_child(proc,340)
        cutoff=time.monotonic()+LIMIT[job['kind']]
        try:
            while proc.poll() is None:
                if self.halt.is_set() or time.monotonic()>cutoff:
                    try:proc.kill()
                    except OSError:pass
                    proc.wait(timeout=4)
                    break
                try:proc.wait(timeout=.45)
                except subprocess.TimeoutExpired:
                    if stamp()-self.last_alert>=45:
                        try:self.check_alerts()
                        except Exception as exc:self.fault=type(exc).__name__
            with self.store.db(True) as c:
                msg='已中断，稍后可重试' if self.halt.is_set() else '任务超时或资源不足，已释放占用'
                c.execute("""UPDATE jobs SET state='failed',ended=?,message=?,payload='{}' WHERE id=? AND state='running'""",(stamp(),msg,key))
                put(c,'activity',{})
        finally:
            close_job(handle)
            self.proc=None
            if job['priority']<70:
                with self.store.db() as c:mode=get(c,'performance')['mode']
                self.next_auto=time.monotonic()+{'light':24,'balanced':9,'fast':4}[mode]
            self.last_alert=0

    def check_alerts(self):
        self.last_alert=stamp()
        with self.store.db() as c:
            plans=c.execute("SELECT 1 FROM plans LIMIT 1").fetchone()
            old=not plans and c.execute("SELECT 1 FROM notifications WHERE active=1 AND id LIKE 'plan-%' LIMIT 1").fetchone()
            pending=c.execute("SELECT 1 FROM notifications WHERE active=1 AND kind IN ('news','opportunity') LIMIT 1").fetchone()
            prefs=get(c,'alerts')
            opportunities=(prefs.get('opportunities',prefs['new']) and get(c,'profile')['hours']
                and clock().strftime('%H:%M')>=prefs['digest']
                and c.execute("SELECT 1 FROM sources WHERE kind='verify' AND status='verified' AND enabled=1 LIMIT 1").fetchone())
        if plans or old or pending or opportunities:
            board=self.projection.read()
            with self.store.db(True) as c:
                if board.revision==get(c,'revision'):board.sync_alerts(c)
                else:
                    self.last_alert=0
                    return
        deliver(self.store,self.tray,suppress=self.suppress)

    def tick(self):
        import psutil
        self.busy=psutil.cpu_percent()
        ts=stamp()
        if ts-self.last_alert>=45:self.check_alerts()
        if ts-self.last_maintain>1800:
            if not self.offline:maintenance(self.store)
            self.last_maintain=ts
        job,self.reason=claim(self.store,self.busy,not self.offline and time.monotonic()>=self.next_auto)
        if not job:return False
        if self.offline and job['kind'] in ('collect','read','ai','probe','models'):
            with self.store.db(True) as c:
                c.execute("UPDATE jobs SET state='cancelled',ended=?,message='离线测试模式',payload='{}' WHERE id=?",(ts,job['id']))
                put(c,'activity',{})
            return True
        self.run_one(job)
        return True

    def loop(self):
        import psutil
        psutil.cpu_percent()
        while not self.halt.is_set():
            self.wake.clear()
            try:
                if self.tick():continue
                self.fault=''
            except Exception as exc:
                self.fault=type(exc).__name__
                try:
                    with self.store.db(True) as c:
                        c.execute("UPDATE jobs SET state='failed',message='后台工作进程意外中断',ended=?,payload='{}' WHERE state='running'",(stamp(),))
                        put(c,'activity',{})
                except Exception:pass
            delay=min(15,max(1,self.next_auto-time.monotonic())) if self.next_auto>time.monotonic() else 15
            self.wake.wait(delay)

    def metrics(self):
        import psutil
        ids=[os.getpid()]
        if self.proc:ids.append(self.proc.pid)
        sizes=[]
        for pid in ids:
            try:sizes.append(psutil.Process(pid).memory_info().rss)
            except (psutil.NoSuchProcess,psutil.AccessDenied):pass
        return dict(memory=round(sum(sizes)/1024**2,1),cpu=round(self.busy,1),reason=self.reason,worker=len(sizes)>1,
                    fault=self.fault,online=self.thread.is_alive(),tray=bool(self.tray),battery=energy(),
                    fullscreen=fullscreen(),offline=self.offline)
