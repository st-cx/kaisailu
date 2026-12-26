"""Hidden Win32 notification-area window. Only explicit tray commands open the UI."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
from pathlib import Path
import os
import subprocess
import threading
import sys

from store import WEB,stamp,clock,get,put
from platform_win import WIN

def show_app(url):
    if not WIN:return
    for folder,tail in [('PROGRAMFILES(X86)','Microsoft/Edge/Application/msedge.exe'),
                        ('PROGRAMFILES','Microsoft/Edge/Application/msedge.exe'),
                        ('PROGRAMFILES','Google/Chrome/Application/chrome.exe')]:
        path=Path(os.environ.get(folder,''))/tail
        if path.is_file():
            try:
                subprocess.Popen([str(path),'--app='+url,'--no-first-run','--no-default-browser-check'],
                                 stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return
            except OSError:pass
    os.startfile(url)

if WIN:
    U=ct.WinDLL('user32',use_last_error=True)
    K=ct.WinDLL('kernel32',use_last_error=True)
    SH=ct.WinDLL('shell32',use_last_error=True)
    WORD=wt.WORD
    DWORD=wt.DWORD
    BOOL=wt.BOOL
    UINT=wt.UINT
    HANDLE=wt.HANDLE
    HWND=wt.HWND
    WP=ct.c_size_t
    LP=ct.c_ssize_t
    WS=wt.LPCWSTR
    WPROC=ct.WINFUNCTYPE(LP,HWND,UINT,WP,LP)

    class WC(ct.Structure):
        _fields_=[('style',UINT),('proc',WPROC),('cls',ct.c_int),('extra',ct.c_int),
            ('instance',HANDLE),('icon',HANDLE),('cursor',HANDLE),('back',HANDLE),('menu',WS),('name',WS)]

    class Notification(ct.Structure):
        _fields_=[('cbSize',DWORD),('hWnd',HWND),('uID',UINT),('uFlags',UINT),('callback',UINT),('hIcon',HANDLE),
           ('tip',wt.WCHAR*128),('state',DWORD),('mask',DWORD),('info',wt.WCHAR*256),('timeout',UINT),
           ('title',wt.WCHAR*64),('infoFlags',DWORD),('guid',ct.c_byte*16),('bigIcon',HANDLE)]

    def fn(dll,name,rt,*at):
        proc=getattr(dll,name);proc.restype=rt;proc.argtypes=at;return proc

    notify=fn(SH,'Shell_NotifyIconW',BOOL,DWORD,ct.POINTER(Notification))
    default=fn(U,'DefWindowProcW',LP,HWND,UINT,WP,LP)
    make=fn(U,'CreateWindowExW',HWND,DWORD,WS,WS,DWORD,ct.c_int,ct.c_int,ct.c_int,ct.c_int,HWND,HANDLE,HANDLE,LP)
    register=fn(U,'RegisterClassW',WORD,ct.POINTER(WC))
    post=fn(U,'PostMessageW',BOOL,HWND,UINT,WP,LP)
    close=fn(U,'DestroyWindow',BOOL,HWND)
    loadicon=fn(U,'LoadImageW',HANDLE,HANDLE,WS,UINT,ct.c_int,ct.c_int,UINT)
    menu=fn(U,'CreatePopupMenu',HANDLE)
    add_menu=fn(U,'AppendMenuW',BOOL,HANDLE,UINT,WP,WS)
    popup=fn(U,'TrackPopupMenu',ct.c_int,HANDLE,UINT,ct.c_int,ct.c_int,ct.c_int,HWND,LP)
    setfore=fn(U,'SetForegroundWindow',BOOL,HWND)
    end_menu=fn(U,'DestroyMenu',BOOL,HANDLE)
    getmod=fn(K,'GetModuleHandleW',HANDLE,WS)
    restart_msg=fn(U,'RegisterWindowMessageW',UINT,WS)('TaskbarCreated')
    releaseicon=fn(U,'DestroyIcon',BOOL,HANDLE)

def crop(value,units):
    return str(value).encode('utf-16-le')[:2*units].decode('utf-16-le','ignore')

class Tray:
    def __init__(self,manager,url,quit):
        self.manager=manager
        self.url=url
        self.quit=quit
        self.hwnd=None
        self.icon=None
        self.added=False
        self.startup=threading.Event()
        self.thread=threading.Thread(target=self.loop,name='KaisailuTray',daemon=True)

    def build(self,flags):
        n=Notification()
        n.cbSize=ct.sizeof(n)
        n.hWnd=self.hwnd
        n.uID=7
        n.uFlags=flags
        n.callback=0x8007
        n.hIcon=self.icon
        n.tip='开赛路 · 本机备赛助手'
        return n

    def balloon(self,title,detail):
        if not self.added:return False
        n=self.build(16)
        n.info=crop(detail,235)
        n.title=crop(title,60)
        n.timeout=10000
        n.infoFlags=1|0x10|0x80
        return bool(notify(1,ct.byref(n)))

    def attach(self):
        self.added=bool(notify(0,ct.byref(self.build(1|2|4))))
        if self.added:self.manager.tray=self
        return self.added

    def popup_menu(self):
        with self.manager.store.db() as c:
            paused=get(c,'performance')['pause_until']>stamp()
        handle=menu()
        add_menu(handle,0,1,'打开开赛路')
        add_menu(handle,0,2,'查看提醒')
        add_menu(handle,0x800,0,None)
        add_menu(handle,0,3,'恢复后台采集' if paused else '暂停后台采集 1 小时')
        add_menu(handle,0,4,'采集与运行状态')
        add_menu(handle,0x800,0,None)
        add_menu(handle,0,5,'退出本机助手')
        pt=wt.POINT()
        U.GetCursorPos(ct.byref(pt))
        setfore(self.hwnd)
        op=popup(handle,0x100|2,pt.x,pt.y,0,self.hwnd,0)
        end_menu(handle)
        post(self.hwnd,0,0,0)
        if op in (1,2,4):show_app(self.url+{1:'',2:'#inbox',4:'#sources'}[op])
        if op==3:
            from actions import dispatch
            dispatch(self.manager.store,'pause',dict(minutes=0 if paused else 60))
            self.manager.signal()
        if op==5:self.quit()

    def proc(self,hwnd,message,w,l):
        if message==0x8007:
            if l==0x0202:show_app(self.url)
            elif l==0x0205:self.popup_menu()
            elif l==0x0405:show_app(self.url+'#inbox')
            return 0
        if message==restart_msg:
            self.attach()
            return 0
        if message==0x0010:
            close(hwnd)
            return 0
        if message==2:
            if self.added:notify(2,ct.byref(self.build(0)))
            self.added=False
            U.PostQuitMessage(0)
            return 0
        if message==0x0016 and w:self.quit()
        return default(hwnd,message,w,l)

    def loop(self):
        try:
            callback=WPROC(self.proc)
            instance=getmod(None)
            wc=WC()
            wc.name='KaiSaiLuTray'+str(os.getpid())
            wc.proc=callback
            wc.instance=instance
            if not register(ct.byref(wc)):return
            self.hwnd=make(0,wc.name,'开赛路',0,0,0,0,0,None,None,instance,0)
            if not self.hwnd:return
            self.icon=loadicon(None,str(WEB/'icon.ico'),1,32,32,0x10)
            if not self.icon:self.icon=fn(U,'LoadIconW',HANDLE,HANDLE,LP)(None,32512)
            self.attach()
            self.startup.set()
            msg=wt.MSG()
            while U.GetMessageW(ct.byref(msg),None,0,0)>0:
                U.TranslateMessage(ct.byref(msg))
                U.DispatchMessageW(ct.byref(msg))
        finally:
            self.startup.set()
            if self.icon:releaseicon(self.icon)

    def start(self):
        if WIN:
            self.thread.start()
            self.startup.wait(2)
        return self.added

    def stop(self):
        if self.hwnd:post(self.hwnd,0x10,0,0)
        if self.thread.is_alive() and self.thread is not threading.current_thread():self.thread.join(2)
