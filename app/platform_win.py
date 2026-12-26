"""Small Windows-only boundaries. No foreground interaction for background work."""
from __future__ import annotations
import base64
import ctypes
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes as wt
from pathlib import Path

WIN=sys.platform=='win32'
CREATE_HIDDEN=0x08000000 if WIN else 0
LOW_PRIORITY=0x00004000 if WIN else 0
IDLE_PRIORITY=0x00000040 if WIN else 0

class Blob(ctypes.Structure):
    _fields_=[('size',wt.DWORD),('value',ctypes.POINTER(ctypes.c_ubyte))]

def protect(raw,decrypt=False):
    if not raw:return b''
    if not WIN:raise ValueError('当前平台不支持 Windows 账户加密，未保存密钥')
    buf=(ctypes.c_ubyte*len(raw)).from_buffer_copy(raw)
    inp=Blob(len(raw),buf)
    out=Blob()
    method=ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not method(ctypes.byref(inp),None,None,None,None,1,ctypes.byref(out)):
        raise ValueError('Windows 无法读取当前账户的密钥，请重新粘贴')
    try:return ctypes.string_at(out.value,out.size)
    finally:
        ctypes.memset(out.value,0,out.size)
        release=ctypes.windll.kernel32.LocalFree
        release.argtypes=[ctypes.c_void_p]
        release.restype=ctypes.c_void_p
        release(out.value)

def seal(value):
    if not value:return ''
    if len(value)>2048 or any(ord(c)<33 or ord(c)>126 for c in value):raise ValueError('密钥包含空格、换行或无效字符')
    return base64.b64encode(protect(value.encode('ascii'))).decode('ascii')

def unseal(value):
    if not value:return ''
    try:return protect(base64.b64decode(value,validate=True),True).decode('ascii')
    except (UnicodeError,ValueError):raise ValueError('此密钥无法在当前 Windows 账户下解密，请重新填写') from None

def energy():
    if not WIN:return False
    class Power(ctypes.Structure):
        _fields_=[('ac',wt.BYTE),('battery',wt.BYTE),('percent',wt.BYTE),('saver',wt.BYTE),('time',wt.DWORD),('total',wt.DWORD)]
    item=Power()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(item)) and (item.ac==0 or item.saver==1))

def notice_state():
    if not WIN:return 5
    # Check only Windows notification state, never read window titles or user actions.
    status=ctypes.c_int()
    ok=ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(status))
    return status.value if ok==0 else 5

def fullscreen():
    return notice_state() in (3,4)

def low_priority(idle=False):
    if WIN:
        proc=ctypes.windll.kernel32.GetCurrentProcess
        proc.restype=wt.HANDLE
        ctypes.windll.kernel32.SetPriorityClass(wt.HANDLE(proc()),IDLE_PRIORITY if idle else LOW_PRIORITY)

def clamp_child(child,megabytes=256):
    """Set a memory ceiling and do not leave children behind if a worker is killed."""
    if not WIN:return None
    k=ctypes.windll.kernel32
    class Limits(ctypes.Structure):
        _fields_=[('p',ctypes.c_int64),('j',ctypes.c_int64),('flags',wt.DWORD),
            ('low',ctypes.c_size_t),('high',ctypes.c_size_t),('count',wt.DWORD),
            ('mask',ctypes.c_size_t),('priority',wt.DWORD),('scheduling',wt.DWORD),
            ('io',ctypes.c_uint64*6),('process',ctypes.c_size_t),('job',ctypes.c_size_t),
            ('peak_proc',ctypes.c_size_t),('peak_job',ctypes.c_size_t)]
    k.CreateJobObjectW.restype=wt.HANDLE
    job=k.CreateJobObjectW(None,None)
    if not job:return None
    handle=wt.HANDLE(job)
    limit=Limits()
    limit.flags=0x00002000|0x00000100|0x00000200
    limit.process=megabytes*1024*1024
    limit.job=(megabytes+64)*1024*1024
    if k.SetInformationJobObject(handle,9,ctypes.byref(limit),ctypes.sizeof(limit)) and k.AssignProcessToJobObject(handle,wt.HANDLE(int(child._handle))):
        return handle
    k.CloseHandle(handle)
    return None

def close_job(handle):
    if handle and WIN:ctypes.windll.kernel32.CloseHandle(handle)

def python_cmd(script,*args):
    exe=Path(sys.executable)
    if exe.name.lower()=='pythonw.exe' and exe.with_name('python.exe').exists():exe=exe.with_name('python.exe')
    return [str(exe),'-B','-X','utf8',str(Path(__file__).resolve().parent/script),*map(str,args)]

def read_doc(raw,kind='.pdf'):
    if len(raw)>6*1024**2:raise ValueError('文件太大，单份上限 6 MB')
    child=subprocess.Popen(python_cmd('read_doc.py',kind),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           creationflags=CREATE_HIDDEN|IDLE_PRIORITY)
    handle=clamp_child(child,220)
    try:
        try:out,_=child.communicate(raw,timeout=14)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            raise ValueError('本次解析达到了 14 秒上限') from None
        if child.returncode or len(out)>600000:raise ValueError('无法提取文件正文，可能是扫描件、加密或格式不受支持')
        return out.decode('utf8','replace')
    finally:close_job(handle)
