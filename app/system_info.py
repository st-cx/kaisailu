"""Windows launch preference, changed only by a user action in this installation."""
from __future__ import annotations

from pathlib import Path
import subprocess
from store import HOME
from platform_win import WIN

VALUE='KaisailuStudentDesktop'
REG=r'Software\Microsoft\Windows\CurrentVersion\Run'

def startup_command():
    path=HOME.parent/'开赛路.exe'
    if not WIN or not path.exists():return ''
    return subprocess.list2cmdline([str(path),'--background'])

def startup():
    cmd=startup_command()
    if not cmd:return {'supported':False,'on':False}
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,REG) as key:
            item=winreg.QueryValueEx(key,VALUE)[0]
    except FileNotFoundError:item=''
    return dict(supported=item in ('',cmd),on=item==cmd,elsewhere=bool(item and item!=cmd))

def toggle_startup(enabled):
    if not startup()['supported']:raise ValueError('请在已安装的本机版中操作，并检查是否已有其他副本启用')
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,REG,0,winreg.KEY_SET_VALUE) as key:
        if enabled:winreg.SetValueEx(key,VALUE,0,winreg.REG_SZ,startup_command())
        else:
            try:winreg.DeleteValue(key,VALUE)
            except FileNotFoundError:pass
    return startup()
