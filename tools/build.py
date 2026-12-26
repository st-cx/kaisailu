"""Reproducible Windows build using checked local CPython and a minimal allow-list.
Never reads a user's Magpie setup or a local app database.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import importlib.metadata as md
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zipfile import ZipFile,ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app'
PY=Path(sys.base_prefix)
CSC=Path(os.environ['SYSTEMROOT'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
BUILD=ROOT/'build'
OUTPUT=ROOT/'交付'
VERSION='1.2.0'
V=f'python{sys.version_info.major}{sys.version_info.minor}'
LIBRARIES=['beautifulsoup4','soupsieve','typing_extensions','tzdata','pypdf','psutil']
ALLOWED_DOCS={'LICENSE','LICENSE.txt','LICENSE.md','NOTICE','AUTHORS','LICENSE_APACHE'}
SKIP={'lib2to3','lib-tk','__pycache__','turtledemo','tkinter','idlelib','site-packages','ensurepip','test','tests','venv','unittest','pydoc_data','wsgiref','config-3.13','turtle.py','usercustomize.py','sitecustomize.py','tcl'}
def copy(src,target):
    target.parent.mkdir(exist_ok=True,parents=True)
    if src.is_symlink() or not src.is_file():raise ValueError(str(src))
    shutil.copy2(src,target)
def digest(p):
    return sha256(p.read_bytes()).hexdigest()
def compile_exe(source,exe,archive=None):
    args=[CSC,'/nologo','/target:winexe','/optimize+','/platform:x64','/utf8output','/codepage:65001','/out:'+str(exe),
          '/win32icon:'+str(APP/'web/icon.ico'),'/r:System.Windows.Forms.dll','/r:System.Drawing.dll']
    if archive:args.extend(['/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll','/r:Microsoft.CSharp.dll','/resource:'+str(archive)+',payload.zip'])
    subprocess.run([*map(str,args),str(ROOT/'native'/source)],cwd=ROOT,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
def runtime(dest):
    assert sys.version_info[:2]==(3,13) and sys.maxsize>2**32 and os.name=='nt'
    dest.mkdir(parents=True,exist_ok=True)
    for base in ['pythonw.exe','python.exe','python3.dll',V+'.dll','vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt']:
        copy(PY/base,dest/base)
    for path in (PY/'DLLs').iterdir():
        if path.suffix in ('.pyd','.dll') and not path.name.startswith(('_test','_tk','tk8','tcl8','_ctypes_test')):
            copy(path,dest/path.name)
    # Only the standard Python modules. No user site, .pth hooks, third-party scripts or local config.
    with ZipFile(dest/(V+'.zip'),'w',ZIP_DEFLATED,compresslevel=5) as z:
        def walker(directory):
            for p in sorted(directory.iterdir()):
                if p.name in SKIP or p.is_symlink():continue
                if p.is_dir():walker(p)
                elif p.suffix=='.py':
                    assert p.name in sys.stdlib_module_names or p.parent!=PY/'Lib' or p.stem in (set(sys.stdlib_module_names)|{'this','antigravity','__hello__','_colorize','_sitebuiltins','_pyrepl','pdb','_ios_support','_aix_support','_android_support','keyword','_ios_support','_py_warnings'})
                    z.write(p,p.relative_to(PY/'Lib').as_posix())
        walker(PY/'Lib')
    for name in LIBRARIES:
        d=md.distribution(name)
        for f in d.files:
            path=Path(f)
            if '..' in path.parts or path.is_absolute() or '__pycache__' in path.parts or 'test' in path.parts or 'tests' in path.parts:continue
            if '.dist-info' in path.parts[0]:
                if f.name not in ALLOWED_DOCS|{'METADATA','WHEEL'}:continue
            elif not (path.suffix in ('.py','.pyd','.dll') or path.parts[0]=='tzdata'):continue
            copy(Path(d.locate_file(f)),dest/'packages'/path)
    (dest/(V+'._pth')).write_text(V+'.zip\n.\npackages\n..\\app\n',encoding='ascii')
    (dest/'versions.txt').write_text('CPython '+sys.version+'\n'+'\n'.join(n+'=='+md.version(n) for n in LIBRARIES),encoding='utf8')
def stage(dest):
    if dest.exists():raise ValueError('Select a new build directory')
    dest.mkdir(parents=True)
    cache=BUILD/'runtime'
    if not (cache/'versions.txt').is_file():runtime(cache)
    shutil.copytree(cache,dest/'runtime')
    for p in sorted(APP.rglob('*')):
        if not p.is_file() or '__pycache__' in p.parts or p.suffix not in {'.py','.json','.ico','.svg','.js','.css','.html','.png','.webp'}:continue
        rel=p.relative_to(APP)
        if p.suffix=='.json' and rel.parts[0]!='resources':raise ValueError('Unreviewed JSON file')
        if p.suffix=='.py':compile(p.read_bytes(),str(rel),'exec')
        data=p.read_bytes().lower()
        if p.suffix!='.ico' and (re.search(br'\b[a-z]:[\\/]users[\\/]',data) or any(x in data for x in [b'@qq.com',b'gateway_token=',b'ssh-rsa',b'begin private key',b'api_key=sk-'])):
            raise ValueError('Unreviewed personal contents '+str(rel))
        copy(p,dest/'app'/rel)
    compile_exe('Launcher.cs',dest/'开赛路.exe')
    for doc in ['使用说明.md','LICENSE','NOTICE']:copy(ROOT/doc,dest/doc)
    files=[p for p in sorted(dest.rglob('*')) if p.is_file()]
    (dest/'SHA256SUMS.txt').write_text('\n'.join(digest(f)+'  '+str(f.relative_to(dest)) for f in files),encoding='utf8')
    print('Staged',len(files),'files',round(sum(f.stat().st_size for f in files)/1024**2,2),'MB')
    r=subprocess.run([str(dest/'runtime/python.exe'),'-B','-X','utf8','-c',
            """from pathlib import Path
import sys,sqlite3,ssl,zoneinfo
import desktop,service,worker,intelligence,psutil,bs4,pypdf
from adapters.international_watch import ADAPTERS
from board import catalogue
assert 'site' not in sys.modules and all(Path(p).resolve().is_relative_to(Path.cwd()) for p in sys.path)
print(len(catalogue()),'catalog entries, timezone',zoneinfo.ZoneInfo('America/New_York'),'SQLite',sqlite3.sqlite_version)
"""],cwd=dest,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
    if r.returncode:print(r.stderr.decode('utf8','replace')[-1750:]);raise RuntimeError('Standalone runtime verification failed')
    print(r.stdout.decode('utf8','replace').strip())

def package(dest):
    OUTPUT.mkdir(exist_ok=True)
    archive=OUTPUT/f'开赛路-{VERSION}-Windows-x64.zip'
    exe=OUTPUT/f'开赛路-{VERSION}-安装程序.exe'
    with ZipFile(archive,'w',ZIP_DEFLATED,compresslevel=6) as z:
        for file in sorted(dest.rglob('*')):
            if file.is_file():z.write(file,'Kaisailu/'+file.relative_to(dest).as_posix())
    with ZipFile(archive) as z:assert z.testzip() is None
    compile_exe('Installer.cs',exe,archive)
    (OUTPUT/'SHA256SUMS.txt').write_text('\n'.join(digest(p)+'  '+p.name for p in (exe,archive)),encoding='utf8')
    print('Windows packages',[(p.name,p.stat().st_size,digest(p)[:12]) for p in (archive,exe)])

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('iteration')
    p.add_argument('--package',action='store_true')
    opts=p.parse_args()
    if not re.fullmatch('[A-Za-z0-9_-]+',opts.iteration):raise ValueError()
    dest=BUILD/opts.iteration/'Kaisailu'
    stage(dest)
    if opts.package:package(dest)
