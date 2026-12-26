"""Current calls for entries in the first fourteen Wuyi guides. COMAP has its own collector."""
import hashlib
from .studio_revision import sections as rule_sections
import json
import re
from datetime import datetime,timedelta,timezone
from urllib.parse import urljoin,urlsplit
from bs4 import BeautifulSoup

CN=timezone(timedelta(hours=8))
NCDA='https://www.ncda.org.cn/'
TRACK=NCDA+'dsjs/dsnr/mtsd/9B9/'
SW='https://www.swcontest.com.cn/'
SW_NOTICES=SW+'api/competition/official_website_refers/notices?officialWebsiteId=4eb1416012eb427ab8b99f686ddcf4b5&pageNumber=1&pageSize=16&usage=Notice'
DETAIL=SW+'information?activeTab=notice&detailId='

def read(get,url,kind):
    final,raw,mime=get(url)
    if urlsplit(final).hostname!=urlsplit(url).hostname:
        raise ValueError('主办方链接跳转到未确认的网站')
    if kind=='pdf':
        if not raw.startswith(b'%PDF-'):raise ValueError('竞赛文件未返回正式 PDF')
        return raw
    if kind=='json':return json.loads(raw)
    if mime.split(';')[0] not in ('text/html','application/xhtml+xml'):raise ValueError('官网未返回网页')
    return BeautifulSoup(raw,'html.parser',from_encoding='utf-8')

def need(body,pattern):
    match=re.search(pattern,body)
    if not match:raise ValueError('原公告当前未展示：'+pattern[:90])
    return match

def text(dom):
    return re.sub(r'\s+','',dom.get_text(' ',strip=True))

def ncda(get,pdf_text,now):
    home=read(get,NCDA,'html')
    card=next((link.parent for link in home.select('.zbdw a[href]') if urljoin(NCDA,link['href'])==TRACK),None)
    if not card:raise ValueError('官网已撤下东阳木雕专项卡片')
    status=need(text(card),r'征稿中，(20\d{2})年(\d{1,2})月(\d{1,2})日截止')
    page=read(get,TRACK,'html');body=text(page)
    need(body,r'2026第14届未来设计师NCDA产教融合赛');need(body,'9B9--产教融合赛（2026）')
    need(body,'首届木雕小镇文创设计大赛');need(body,'普通高校在读研究生（硕士、博士）、本科生、专科生')
    need(body,'最多3名创作人员、2名指导教师');need(body,'该赛项不设省赛，直接进入全国赛')
    need(body,'在大赛官方竞赛平台www.fd.show上在线提交')
    due=need(body,r'征稿时间：即日起[－—至-](20\d{2})年(\d{1,2})月(\d{1,2})日')
    if due.groups()!=status.groups():raise ValueError('主办方首页与专项规程截止日期不同')
    end=datetime(*(int(n) for n in due.groups()),tzinfo=CN)
    entry='https://www.fd.show/member/login/ds'
    if not any(urljoin(TRACK,a['href'])==entry for a in page.select('a[href]')):raise ValueError('本届页面缺少参赛登录入口')
    form=read(get,entry,'html')
    need(text(form),'会员登录');need(text(form),'作品上传');need(text(form),'未来设计师大赛')
    return dict(rule_sections=rule_sections(body),url=TRACK,title='2026 第14届未来设计师 NCDA 产教融合专项 · 东阳木雕小镇文创设计大赛征集',published='',
                registration=dict(url=entry,edition='2026 第14届 · 9B9 东阳木雕专项',opens_at='',closes_at=end.isoformat(),
                                  deadline_label=f'{end:%Y-%m-%d}（主办方只列日期，未公布时刻）',date_only=True,
                                  conditions='仅限9B9东阳木雕产教融合专项。普通高校专科、本科、硕博在读学生，个人或最多3名创作者、2名指导教师，使用官方平台上传。不得用 AI 生成全图。五邑的校内提前节点、港澳高校准入尚未查到明确说明。',
                                  eligible_levels=['associate','undergraduate','master','doctor'],
                                  regions={'mainland':'conditional','hk':'unknown','mo':'unknown'}))

def sw_pdf(get,item):
    doc=BeautifulSoup(item['content'],'html.parser')
    urls=[a['href'] for a in doc.select('a[href]') if re.fullmatch(r'https://staticfile\.eduplus\.net/athena/richText/[0-9a-f]{32}\.pdf',a['href'])]
    if len(urls)!=1:raise ValueError('当前报名公告没有唯一正式参赛通知 PDF')
    return urls[0], read(get,urls[0],'pdf')


def software_window(body):
    pattern=r'报名时间(20\d\d)年(\d{1,2})月(\d{1,2})日至(20\d\d)年(\d{1,2})月(\d{1,2})日(\d{1,2})[:：](\d{2})'
    dates=[int(n) for n in need(body,pattern).groups()]
    return datetime(*dates[:3],tzinfo=CN),datetime(*dates[3:],tzinfo=CN)


def south_window(raw,pdf_text):
    # Signed December 1 circular, pages 2 and 3. The PDF contains only scanned images.
    if hashlib.sha256(raw).hexdigest()=='0dc83dcbc8d47eff1aea5412dd959d252e5f13fbf0b3f7aa83f6c32d3e0ee8bb':
        return datetime(2026,10,30,tzinfo=CN),datetime(2027,1,15,18,0,tzinfo=CN)
    body=re.sub(r'\s+','',pdf_text(raw))
    if not body:
        raise ValueError('华南赛区报名扫描原件已变化，需要重新核读第2页报名时段及第3页初赛交件时间')
    need(body,'华南区域赛');need(body,'第二十届全国大学生软件创新大赛')
    return software_window(body)

def software(get,pdf_text,now):
    # Public organizer list backing the official homepage's visible notices.
    payload=read(get,SW_NOTICES,'json')
    if not payload.get('success'):raise ValueError('大赛公开公告栏目未成功返回')
    listed={r['title'].strip():r for r in payload['data']['rows']}
    title='关于举办第二十届全国大学生软件创新大赛的参赛通知'
    main=listed.get(title);how=listed.get('关于第二十届全国大学生软件创新大赛官网报名操作指引')
    if not main or not how:raise ValueError('当前公开列表未同时展示本届报名通知与报名操作指引')
    if any('第二十一届' in title and '参赛通知' in title for title in listed):raise ValueError('官网已出现新一届报名通知，须重新核对')
    if not re.fullmatch(r'[0-9a-f]{32}',main['id']):raise ValueError('官网公告编号不符')
    guide=BeautifulSoup(how['content'],'html.parser')
    need(text(guide),'报名入口或右侧悬浮按钮');need(text(guide),'注册登录并提交报名')
    if not any(urljoin(SW,a['href'])==SW for a in guide.select('a[href]')):raise ValueError('缺少组委会明确指定的报名入口')
    read(get,SW,'html')
    national_url,national_raw=sw_pdf(get,main)
    body=re.sub(r'\s+','',pdf_text(national_raw))
    need(body,'普通高等院校在籍学生');need(body,'支持跨校组队，参赛单位以队长所在院校为准')
    need(body,'华南区域赛覆盖广东、广西、湖南、湖北、海南、香港、澳门')
    need(body,'实名注册登录全国大学生软件创新大赛官网')
    need(body,'本次大赛无需缴纳报名费')
    begins,ends=software_window(body)
    regional_notices=[item for name,item in listed.items() if '第二十届' in name and '华南区域赛' in name and ('参赛' in name or '报名' in name)]
    if not regional_notices:raise ValueError('官网列表未返回已发布的第二十届华南区域报名公告，请核实赛区最新通知')
    evidence=[national_url,DETAIL+how['id']]
    for item in regional_notices:
        regional_url,regional_raw=sw_pdf(get,item)
        start,end=south_window(regional_raw,pdf_text)
        begins=max(begins,start);ends=min(ends,end)
        evidence.extend([DETAIL+item['id'],regional_url])
    if ends<=begins:raise ValueError('参赛规程与华南时程不一致')
    stamp=str(main.get('publishAt',''))[:10]
    return dict(rule_sections=rule_sections(body),url=DETAIL+main['id'],title=title,published=stamp if re.fullmatch(r'20\d\d-\d\d-\d\d',stamp) else '',
                registration=dict(url=SW,edition='第二十届（2026—2027）',opens_at=begins.isoformat(),closes_at=ends.isoformat(),
                                  deadline_label=f'{ends:%Y-%m-%d %H:%M} 北京时间',date_only=False,
                                  conditions='广东、香港、澳门高校按华南赛区报名。普通高校在籍本科生或研究生可以跨校组队，以队长院校为准。每人限一队，须选组委会指定赛题。官网实名报名，首轮须同时提交项目计划书，按学校另行通知提前完成审核。',evidence_urls=evidence,
                                  eligible_levels=['bachelor','master','doctor'],
                                  regions={'mainland':'conditional','hk':'conditional','mo':'conditional'}))

CHECKS={'guide-13':ncda,'guide-14':software}
