"""Personal, event-specific cover previews. Never use these in feeds, AI requests or project exports."""
from __future__ import annotations

import base64
import hashlib
from store import catalogue, choice, get, put, text


SKINS = ('carbon', 'folio')
DEFAULT = {'skin':'carbon','show':True}
LIMIT = 36


def theme(c):
    values=get(c,'appearance',DEFAULT)
    return {'skin':values['skin'] if values.get('skin') in SKINS else DEFAULT['skin'],
            'show':values.get('show') is not False}


def album(c):
    rows=c.execute('SELECT event,caption,digest FROM covers ORDER BY event')
    return dict(**theme(c),covers={key:dict(caption=caption,digest=digest) for key,caption,digest in rows},limit=LIMIT)


def read_cover(c,q):
    thumb=q.get('size')=='thumb'
    row=c.execute(('SELECT thumb FROM covers' if thumb else 'SELECT plate FROM covers')+
                  ' WHERE event=? AND digest=?',(q.get('id'),q.get('digest'))).fetchone()
    if not row:return dict(src='')
    return dict(src='data:image/jpeg;base64,'+base64.b64encode(row[0]).decode('ascii'))


def preview(encoded,edge,budget):
    """Accept the browser's bounded, single-frame JPEG exports. Refuse EXIF / IPTC / comments."""
    if not isinstance(encoded,str) or len(encoded)>budget*4//3+4:
        raise ValueError('封面超出大小限制')
    raw=base64.b64decode(encoded,validate=True)
    ok=len(raw)<=budget and raw.startswith(b'\xff\xd8') and raw.endswith(b'\xff\xd9')
    offset=2
    dimensions=False
    while ok and offset+4<len(raw):
        marker=raw[offset+1]
        length=int.from_bytes(raw[offset+2:offset+4],'big')
        if raw[offset]!=255 or length<2 or offset+2+length>len(raw):break
        if marker==0xda:
            if dimensions and length>=8 and offset+length+4<len(raw):return raw
            break
        if marker==0xc0 and length>=11 and not dimensions:
            h=int.from_bytes(raw[offset+5:offset+7],'big')
            w=int.from_bytes(raw[offset+7:offset+9],'big')
            if not (1<=w<=edge and 1<=h<=edge):break
            dimensions=True
        elif marker==0xe0:
            if raw[offset+4:offset+9]!=b'JFIF\0':break
        elif marker==0xe2 and raw[offset+4:offset+16]==b'ICC_PROFILE\0':
            # Chromium writes its canvas sRGB profile here. Keep just the sRGB pixels.
            raw=raw[:offset]+raw[offset+2+length:]
            continue
        elif marker not in (0xc4,0xdb,0xdd):break
        offset+=length+2
    raise ValueError('请重新选择一张可读取的 JPG、PNG 或 WebP 图片')


def save(store,payload):
    op=choice(payload.get('op'),('theme','add','remove'))
    if op=='theme':
        skin=choice(payload.get('skin'),SKINS)
        if not isinstance(payload.get('show'),bool):raise ValueError('请选择是否显示封面')
    else:
        key=text(payload.get('event'),90,False)
        if op=='add':
            caption=text(payload.get('caption'),40)
            plate=preview(payload.get('plate'),1440,384*1024)
            thumb=preview(payload.get('thumb'),224,32*1024)
            digest=hashlib.sha256(plate+thumb).hexdigest()[:24]
    with store.db(True) as c:
        if op=='theme':
            put(c,'appearance',dict(skin=skin,show=payload['show']))
        elif op=='remove':
            c.execute('DELETE FROM covers WHERE event=?',(key,))
        else:
            if key not in catalogue() and not c.execute('SELECT 1 FROM articles WHERE event=? UNION ALL SELECT 1 FROM plans WHERE event=? LIMIT 1',(key,key)).fetchone():
                raise ValueError('请选择赛事库里的比赛')
            if c.execute('SELECT count(*) FROM covers WHERE event<>?',(key,)).fetchone()[0]>=LIMIT:
                raise ValueError(f'最多可用 {LIMIT} 张自选封面，请先移除一张')
            c.execute('INSERT OR REPLACE INTO covers(event,caption,digest,plate,thumb) VALUES(?,?,?,?,?)',
                      (key,caption,digest,plate,thumb))
        return album(c)


PAGES={'report':'我的参赛建议.html','photos':'我的选片桌.html'}


def local_pages(store):
    """Optional offline supplements beside a portable install. Never accept a path from the browser."""
    from pathlib import Path
    import json
    root=store.home.parent
    folder=root/'参赛报告'
    data=store.home/'本机页面.json'
    try:
        if not (root/'portable.ini').is_file() or folder.resolve()!=folder or data.resolve()!=data:return {}
        if not data.is_file() or data.stat().st_size>2000:return {}
        manifest=json.loads(data.read_text('utf8'))
        if not isinstance(manifest,dict):return {}
        result={}
        for key,filename in PAGES.items():
            path=folder/filename
            if key not in manifest or not path.is_file() or path.resolve()!=path:continue
            if path.stat().st_size>2_000_000:continue
            if hashlib.sha256(path.read_bytes()).hexdigest()==manifest[key]:result[key]=Path(path)
        return result
    except (OSError,ValueError,RuntimeError):
        return {}


def open_local_page(store,key):
    import os
    path=local_pages(store).get(key)
    if not path or not hasattr(os,'startfile'):raise ValueError('本机页面已移动或内容已更改，请核对文件')
    os.startfile(str(path),'open')
    return dict(ok=True)
