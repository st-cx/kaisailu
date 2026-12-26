"""Explicit, metadata-only project import. No recursive disk scan."""
from __future__ import annotations

import json
import re
import secrets
from pathlib import Path

from core.studio_decision import topics,fingerprint,PHOTO_TRACKS
from store import text,choice,compact,load,stamp,changed,get,put

KINDS={'software':'软件','hardware':'硬件','research':'研究与建模','photo':'摄影','design':'设计与视频','business':'商业实践','practice':'练习与备考','other':'其他'}
RIGHTS={'unknown':'待核权属','own':'自有原创','entered':'曾经参赛','external':'包含他人素材或协作成果'}
SENSITIVE=re.compile(r'密码|密钥|秘钥|登录凭据|账号|账户|支付卡|私钥|身份证|病历|诊断书|通讯录|个人隐私|网关|令牌|云服务器|远程控制|自动签到|邮箱|密码库|proxy|password|secret|token|passport|auth|login|vpn|代理服务器',re.I)

def project(item,ident=None):
    if not isinstance(item,dict):raise ValueError('项目格式不正确')
    tags=item.get('tags','')
    if isinstance(tags,list):tags='、'.join(tags[:18])
    return dict(id=ident or secrets.token_hex(8),name=text(item.get('name'),72,False),
                kind=choice(item.get('kind','other'),KINDS),rights=choice(item.get('rights','unknown'),RIGHTS),
                tags=text(tags,160),summary=text(item.get('summary'),680,False))

def all_projects(c):
    return [load(row[0]) for row in c.execute('SELECT data FROM projects ORDER BY modified DESC,rowid')]

def save(c,obj,editing=False):
    current=c.execute('SELECT 1 FROM projects WHERE id=?',(obj['id'],)).fetchone()
    if editing and not current:raise ValueError('找不到这个项目')
    c.execute('INSERT OR REPLACE INTO projects(id,data,modified) VALUES(?,?,?)',(obj['id'],compact(obj),stamp()))
    changed(c)

def import_many(c,items):
    if not isinstance(items,list) or len(items)>220:raise ValueError('每次最多导入 220 个项目')
    known={item['name'].casefold() for item in all_projects(c)}
    added=0
    for item in items:
        row=project(item)
        if row['name'].casefold() in known:continue
        if len(known)>=500:raise ValueError('本机项目库最多保存 500 项')
        save(c,row)
        known.add(row['name'].casefold())
        added+=1
    return dict(added=added,skipped=len(items)-added)

def clean(s):
    s=re.sub(r'(?i)https?://\S+|[a-z]:[\\/]\S+|[\w.+-]+@[\w.-]+\.\w+|(?<!\d)\d{7,}(?!\d)','',s)
    return ' '.join(s.split())

def suggestions(raw):
    if len(raw)>28_000_000:raise ValueError('项目目录超过 28 MB，请先缩小导出范围')
    doc=json.loads(raw)
    if not isinstance(doc,dict) or not isinstance(doc.get('projects'),list):
        raise ValueError('请选择项目总库的目录 JSON 或开赛路的项目导出文件')
    own=doc.get('schema')=='kaisailu/projects/v1'
    results=[]
    for x in doc['projects'][:500]:
        if not isinstance(x,dict):continue
        if own:
            try:results.append(project(x))
            except ValueError:continue
            continue
        name=clean(str(x.get('name') or ''))[:70]
        summary=clean(str(x.get('purpose') or ''))[:360]
        if not name or not summary or SENSITIVE.search(name+' '+summary):continue
        tags=topics(name+' '+summary)
        category=str(x.get('category',''))
        if re.search(r'编码练习|编程练习|算法训练|算法题练习|限时刷题',name+' '+summary):
            kind='practice'
            if '编程' not in tags:tags.append('编程')
        elif re.search(r'(?i)(?:管理系统|应用程序|预测与行动平台|摄影平台|卡牌网页|选片工具|修图工具|评分工具|摄影助手|桌面端|客户端|代码工具|翻译工具|整理工具|开发工具|\.exe\b|android|\bAPP\b|\bAPK\b|\bsorter\b)',name+' '+summary):
            kind='software'
            if '软件' not in tags:tags.append('软件')
        elif '摄影' in tags or category in ('photo','photos'):kind='photo'
        elif '软件' in tags or category in ('tools','software','programming'):kind='software'
        elif '数学' in tags or '研究' in tags:kind='research'
        elif '设计' in tags or '视频' in tags:kind='design'
        elif '创业' in tags or '电商' in tags:kind='business'
        elif '机器人' in tags:kind='hardware'
        else:kind='other'
        results.append(project(dict(name=name,summary=summary,tags='、'.join(tags[:8]),kind=kind)))
    return results

def scan_index(store):
    with store.db() as c:path=get(c,'project_index','')
    if not path:raise ValueError('未关联本机目录，可选择项目总库导出的 JSON 文件')
    return suggestions(compact({'projects':index_rows(path)}).encode())


def index_rows(path):
    """Read a bounded prefix ending at the projects array. Never open a path named by the index."""
    if not path or str(path).startswith(('//','\\\\')):raise ValueError('未关联本机项目目录')
    p=Path(path)
    if not p.is_absolute() or p.suffix.lower()!='.json' or p.is_symlink() or not p.is_file() or p.stat().st_size>28_000_000:
        raise ValueError('本机项目目录已移动或过大')
    if __import__('os').name=='nt' and str(p.resolve()).startswith('\\\\'):raise ValueError('仅允许本地目录')
    data=bytearray()
    keep=lambda r:{k:r[k] for k in ('name','purpose','category','status','file_count') if k in r}
    decoder=json.JSONDecoder(object_hook=keep)
    with p.open('rb') as f:
        for block in range(6):
            chunk=f.read(2097152)
            if not chunk:break
            data.extend(chunk)
            prefix=data.decode('utf-8-sig','ignore')
            m=re.search(r'"projects"\s*:\s*(?=\[)',prefix[:65536])
            if not m:break
            try:
                test=json.loads(prefix[:m.end()]+'[]}')
                if test.get('projects')!=[]:break
                rows,end=decoder.raw_decode(prefix,m.end())
                if not isinstance(rows,list):break
                return [r for r in rows[:500] if isinstance(r,dict)]
            except (ValueError,AttributeError):continue
    raise ValueError('无法读取项目目录中的项目列表，请改用手动导入')

def watch_key(c):
    return get(c,'project_index','') if get(c,'project_auto',True) else ''

def same_work(candidate,known):
    def cores(name):
        name=''.join(re.sub(r'[（(].*?[）)]','',name).casefold().split()).replace('视频精读','')
        return {s for s in re.split(r'[|·｜／/—]+',name) if len(s.strip())>=4}
    # Short distinctive titles often gain an explanatory subtitle in successive catalog exports.
    def title(name):
        return ' '.join(re.split(r'[|·｜／/—]+',name,maxsplit=1)[0].casefold().split())
    first=title(candidate)
    if len(first)>=3 and any(first==title(k) and (k.strip().casefold()==first or candidate.strip().casefold()==first) for k in known):
        return True
    a=cores(candidate)
    return any(u.strip() in v.strip() or v.strip() in u.strip() for k in known for v in cores(k) for u in a)

def suitable(x,key):
    bag=x['name']+' '+x['summary']
    if re.search(r'逐章|逐讲|教材批注|讲义|教程|\d+\s*讲课程|考前学习材料|期末复习资料|题目解析|课程笔记|复习提纲',bag):return False
    if key in PHOTO_TRACKS:
        if x['kind']!='photo' or re.search(r'评级整理|相机设置|图像处理工具|网站开发|预测平台|抽卡|卡牌|选片软件|拍摄计划|未拍摄|仅有方案',bag):return False
        return bool(re.search(r'成片|组图|组照|样片|原片|原图|底片|摄影作品|参赛照片|照片成果|摄影集|[0-9]+\s*[张幅]\s*(照片|JPG|RAW|NEF)',bag,re.I))
    if key in ('global-cosmo','global-swift') and re.search('备赛资料包|项目整合|小程序练习|编码练习|系统接续|教程汇编|未落地',bag):
        return False
    if key=='guide-6':return bool(re.search('数学建模|建模竞赛|数据分析报告|预测模型|建模论文|建模代码',bag))
    if key=='global-stgallen-ideas':return x['kind']=='research' and bool(re.search('调研报告|研究报告|政策研究|论证报告',bag))
    if key=='guide-14':return x['kind'] in ('software','hardware')
    if key=='guide-20':return bool(re.search('平台运营|用户验证|商业模式|交易|订单|商城|供需|调研报告|商业计划书|创业项目',bag))
    if key in ('guide-13','global-ca-illustration'):return x['kind']=='design'
    return x['kind']!='other'

def shortlist(c):
    if not watch_key(c):return []
    known={x['name'].casefold() for x in all_projects(c)}
    skip=set(get(c,'project_skip',[]))
    return [x for x in get(c,'project_tips',[]) if x['name'].casefold() not in known
            and fingerprint(x['name'].casefold()) not in skip and not same_work(x['name'],known)]

def discover(store):
    """Local-only short list. The program never catalogs a directory, sends a file or imports a project on its own."""
    from board import Board
    from core.studio_decision import fingerprint,match_projects
    from store import ADAPTERS
    with store.db() as c:
        path=watch_key(c)
        if not path:return {'skipped':True}
        b=Board(c)
        visited=get(c,'project_scan_id','')
    rows=index_rows(path)
    focus=[b.rows[k] for k in dict.fromkeys([*b.plan_map,*ADAPTERS]) if k in b.rows and b.rows[k]['state'] not in ('other','closed','ineligible')]
    sig=fingerprint(['v1.1.1.6',rows,sorted(b.plan_map),[(d['key'],d['tags'],d['state']) for d in focus],b.profile['major'],b.profile['interests']])
    if sig==visited:return {'cached':True,'detail':'已检查本机索引，项目与参赛方向没有变化'}
    public=[r for r in rows if r.get('status')=='已定位使用入口' and r.get('file_count',0) and not re.search(
        r'隐私|验证码|聊天记录|身份证|本人照片|面试|简历|通信录|支付|发票|课表|恋爱|病历|个人资料|个人信息|个人情况|人脸|转账|账户|微信|通讯录|刷课|题库答案|路由|签到|电脑维护|网盘|监控|服务器|VPS|密码|考勤|远控|开赛路|日志|远程|代理|数据恢复|个人主页|内网|命令行|安装包|系统配置|设置备份|vpn|proxy|credential|ssh|cookie|provider|password|passport|patcher|desktop|rustdesk|magpie',
        str(r.get('name') or '')+' '+str(r.get('purpose') or ''),re.I)]
    options=suggestions(compact({'projects':public}).encode())
    picked={}
    for d in focus:
        matched=[x for x in options if suitable(x,d['key'])]
        for m in match_projects(matched,d['tags'],d['rule'],d['key']):
            item=next(x for x in options if x['id']==m['id'])
            if item['kind']=='other' or not m['next_step'] and len(m['hits'])<2:continue
            related=set(m['hits'])&(b.interests|b.major)
            rank=m['score']+int(d['available'])*15+int(d['key'] in b.plan_map)*22+6*len(related)
            prev=picked.get(item['name'])
            if not prev or rank>prev['rank']:
                picked[item['name']]=dict(name=item['name'],kind=item['kind'],tags=item['tags'],rights='unknown',
                    summary=item['summary'][:250],match=d['short'],event=d['key'],how=m['next_step'],hits=m['hits'],rank=rank)
    result=sorted(picked.values(),key=lambda x:-x['rank'])[:16]
    for x in result:
        s=x['name']+' '+x['summary']
        if re.search('合成|叠加|拼接|堆栈',s) and x['event']=='global-sony-single':x['how']='只核对独立拍摄的单张原片。不要直接拿合成、堆栈或拼接成片参赛。'
        elif re.search('参赛|获奖|投稿',s):x['how']='先确认此前投稿、参赛和发表情况。'+x['how']
    with store.db(True) as c:
        if path!=watch_key(c):return {'skipped':True}
        put(c,'project_scan_id',sig)
        put(c,'project_tips',result)
        put(c,'project_scanned',stamp())
        changed(c)
    return dict(count=len(result),detail='已在本机核对项目索引，候选作品需本人选择')
