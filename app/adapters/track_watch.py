"""Strict live checks for individual editions with heterogeneous publisher pages."""
from __future__ import annotations
from copy import deepcopy
import re
import unicodedata
from urllib.parse import urlsplit
from core.tracks import TRACKS, EVIDENCE
from .studio_revision import sections

STOP = re.compile(r'报名(?:(?:已经|现已|已)(?:结束|关闭|暂停)|结束(?!后(?:退费|不再|将|由))|关闭|暂停)|暂停(?:征集|征稿|投稿|报名)|已(?:截稿|停止投稿)|征稿已结束|取消征稿|停止征集|终止比赛|本次活动取消|'
                  r'(?:延期|延长|更改|调整)(?:至|到|截止时间)|取消(?:本届|本次)(?:活动|大赛)|'
                  r'(?:entries|applications|submissions|registration|competition)(?:are|is|have|has)?(?:now)?(?:closed|cancelled|suspended)|'
                  r'(?:deadline|entryperiod)(?:is|hasbeen)?(?:extended|postponed|changed)',re.I)


def unified(s):
    s=unicodedata.normalize('NFKC',s).casefold()
    return re.sub(r'\s+','',re.sub(r'[–—−~～]','-',s))


def neccs_text(dom):
    """The organizer's application details live outside <main>. Exclude traffic and unrelated cards."""
    raw=dom.get_text(' ',strip=True)
    begin=raw.find('主办单位')
    stop=raw.find('全国大学生英语竞赛组委会办公室',begin)
    if begin<0 or stop<=begin or '2027年全国大学生英语竞赛' not in raw[:begin]:
        raise ValueError('英语竞赛组委会详情页布局发生变化')
    return '2027年全国大学生英语竞赛\n'+raw[begin:stop].strip()

def reviewed(key, fetch, parse=None):
    from intake import soup_of
    row=deepcopy(TRACKS[key]['notices'][0])
    documents=[]
    for n,(url,terms) in enumerate(EVIDENCE[key],1):
        final,raw,mime=fetch(url)
        a,b=urlsplit(url),urlsplit(final)
        if a.hostname!=b.hostname or b.scheme!='https':
            raise ValueError('规则页跳转，待重新核对')
        if a.path.lower().endswith('.pdf'):
            if not parse or not raw.startswith(b'%PDF-'):
                raise ValueError('没有读到正式 PDF 原件，待重新核对')
            body=parse(raw)
        else:
            if mime.split(';')[0] not in ('text/html','application/xhtml+xml'):
                raise ValueError('规则页格式发生变化，待重新核对')
            dom=soup_of(raw)
            body=(neccs_text(dom) if key=='english-neccs' else
                  (dom.find('main') or dom.find('article') or dom).get_text(' ',strip=True))
        flat=unified(body)
        if len(flat)<170:raise ValueError('未读到完整规则，可能需要脚本加载或登录')
        if STOP.search(re.sub(r'\s+','',unicodedata.normalize('NFKC',body))):
            raise ValueError('发现关闭、暂停或改期提示，暂停报名推荐')
        if key.startswith('lanqiao-'):
            # The same file includes a different cutoff for the programming exam.
            labels='视觉艺术设计赛、数字科技创新赛报名及提交作品时间|报名及作品上传时间'
            periods=re.findall('(?:'+labels+r'):?(?:20\d{2}年\d{1,2}月\d{1,2}日\d{1,2}:\d{2}[-至])?(20\d{2}年\d{1,2}月\d{1,2}日\d{1,2}:\d{2})',flat)
            if any(value!='2027年4月26日14:00' for value in periods):
                raise ValueError('作品赛时间不一致，先核对最新通知')
        if key.startswith('cdec-'):
            dates=set(re.findall(r'(?:截稿日期调整为|截止时间:)(20\d{2}年\d{1,2}月\d{1,2}日\d{1,2}:\d{2})',flat))
            if len(dates)>1:raise ValueError('发现互相冲突的专项日期，暂停推荐')
        if not all(unified(t) in flat for t in terms):
            raise ValueError(f'第 {n} 份原文的届次、时间、入口或条件不再匹配，待复核')
        if key=='data-gd' and not any(a.has_attr('href') and a['href'].strip()==row['registration']['url']
                                      for a in dom.select('a[href]')) and row['registration']['url'] not in body:
            raise ValueError('赛区报名地址尚未核实')
        documents.append(body)
    row['rule_sections']=sections('\n'.join(documents))
    return row
