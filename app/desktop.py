"""Start only the user's private loopback instance. Never starts a browser in background mode."""
from __future__ import annotations

import argparse
import http.client
import os
import signal
import sys
import threading
import time
from pathlib import Path

from store import HOME,Store,VERSION,compact,load,stamp
from platform_win import WIN
from service import App,listen
from tray import Tray,show_app

def default_home():
    root=HOME.parent
    if (root/'portable.ini').is_file():return root/'数据'
    return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'Kaisailu'/'数据'

def locked(directory):
    if not WIN:return True
    import msvcrt
    f=(directory/'.instance.lock').open('a+b')
    try:
        if f.tell()==0:f.write(b'1');f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        return f
    except OSError:
        f.close()
        return None

def existing(directory):
    for _ in range(18):
        try:
            state=load((directory/'服务.json').read_bytes())
            port=int(state['port'])
            if not 1025<=port<=65535:raise ValueError()
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=1)
            conn.request('GET','/health')
            result=load(conn.getresponse().read(1600))
            conn.close()
            if result.get('app')=='kaisailu-local' and result.get('started')==state['started']:
                return 'http://127.0.0.1:'+str(port)+'/'
        except (ValueError,AttributeError,OSError,KeyError,http.client.HTTPException):pass
        time.sleep(.2)
    return ''

def serve(args,data):
    lock=locked(data)
    if not lock:
        url=existing(data)
        if url and not args.background:show_app(url)
        if not url:raise RuntimeError('instance_unavailable')
        return
    store=Store(data).initialize()
    app=App(store,offline=args.offline,suppress=args.no_notify,dev=args.dev)
    server=listen(app,args.port)
    running=threading.Thread(target=server.serve_forever,kwargs={'poll_interval':.65},daemon=True)
    running.start()
    url=app.origin+'/'
    tray=None
    if not args.no_tray:
        tray=Tray(app.manager,url,app.quit.set)
        tray.start()
    app.manager.start()
    marker=data/'服务.json'
    temp=data/'.endpoint.tmp'
    temp.write_text(compact(dict(port=server.server_port,started=app.epoch,version=VERSION,pid=os.getpid(),tray=bool(app.manager.tray))),encoding='utf8')
    os.replace(temp,marker)
    if sys.stdout:print('Kaisailu Desktop',VERSION,url,flush=True)
    if not args.background:show_app(url)
    try:
        for sig in (signal.SIGINT,signal.SIGTERM):
            signal.signal(sig,lambda *_:app.quit.set())
        app.quit.wait()
    except KeyboardInterrupt:pass
    finally:
        server.shutdown()
        server.server_close()
        app.manager.stop()
        if tray:tray.stop()
        if marker.exists():marker.unlink()
        if hasattr(lock,'close'):lock.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=default_home())
    parser.add_argument('--port',type=int,default=18765)
    for switch in ('background','no-tray','offline','no-notify','dev'):parser.add_argument('--'+switch,action='store_true')
    args=parser.parse_args()
    data=args.data.resolve()
    data.mkdir(parents=True,exist_ok=True)
    try:serve(args,data)
    except Exception as exc:
        import traceback
        message=compact(dict(at=stamp(),kind=type(exc).__name__,
            trace=[Path(t.filename).name+'#'+str(t.lineno) for t in traceback.extract_tb(exc.__traceback__)[-6:]]))
        (data/'启动诊断.json').write_text(message,encoding='utf8')
        if sys.stderr:print(message,file=sys.stderr)
        sys.exit(1)
