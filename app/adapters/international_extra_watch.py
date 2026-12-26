"""Read public organizer pages. Publish a registration only when its edition, entry point and window agree."""
from datetime import datetime, time, timedelta, timezone
from functools import partial
import re
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from .source_refusal import refusal_status

from .international_extra import CA, GALLEN, MIT, SONY, YOUNG

BJ=timezone(timedelta(hours=8))
UTC=timezone.utc
WORLD={k:'yes' for k in ('mainland','hk','mo')}
CONDITIONAL={k:'conditional' for k in WORLD}
DATE_US=r'[A-Za-z]+ \d{1,2}, 20\d{2}'
DATE_EU=r'\d{1,2} [A-Za-z]+,? 20\d{2}'

def match(text,expr):
    found=re.search(expr,text,re.I)
    if not found:
        raise ValueError('主办方未显示核验条件：'+expr[:95])
    return found

def date_of(value):
    for fmt in ('%B %d, %Y','%b %d, %Y','%d %B %Y','%d %B, %Y','%d %b %Y'):
        try:return datetime.strptime(value,fmt).date()
        except ValueError:pass
    raise ValueError('无法识别官网日期 '+value)

def links(page,expr):
    return [urljoin(page[0],a['href']) for a in page[1].select('a[href]')
            if re.fullmatch(expr,' '.join(a.get_text(' ',strip=True).split()),re.I)]

def official_link(page,caption,url_pattern):
    for u in links(page,caption):
        if re.fullmatch(url_pattern,u,re.I):return u
    raise ValueError('官网未展示正式报名或规则入口：'+caption[:80])

def portal(get,url,hosts,marker):
    """Check the public entry/sign-in screen. Never log in or submit an entry."""
    final,raw,mime=get(url)
    if urlsplit(final).hostname not in hosts or mime not in ('text/html','application/xhtml+xml'):
        raise ValueError('官方报名入口的目标或类型已改变')
    soup=BeautifulSoup(raw,'html.parser')
    for elem in soup.select('script,style,template'):elem.decompose()
    body=' '.join(soup.stripped_strings)
    if re.search(r'(?:no longer accepting responses|submissions (?:are|have) closed|currently not accepting (?:entries|applications)|applications are now closed|join (?:the |our )?waitlist|not yet accepting (?:entries|applications)|不再接受回[应覆]|已停止接受回[应覆])',body,re.I):
        raise ValueError('正式入口显示已经关闭收件')
    match(body,marker)
    return body

def apply_window(item,entry,edition,due,label,conditions,regions,*,opening=None,open_label='官方已开放，未公布起始日',date_only=False,levels=(),evidence=(),milestones=(),now=None):
    now=now or datetime.now(UTC)
    item['registration']=dict(url=entry,edition=str(edition),opens_at=opening.isoformat() if opening else '',
        closes_at=due.isoformat(),deadline_label=label,conditions=conditions,regions=regions.copy(),
        verified_at=now.isoformat(timespec='seconds'),opens_label=open_label,date_only=date_only,
        eligible_levels=list(levels),evidence_urls=list(dict.fromkeys([item['url'],*evidence])),
        milestones=list(milestones))
    item['deadline']=(due.date() if date_only else due.astimezone(BJ).date()).isoformat()
    item['phase']='已截止' if now>=due else '尚未开放' if opening and now<opening else '可报名'
    return [item]

def date_floor(day,region):
    # Never invent a 23:59 end time for a date-only announcement.
    return datetime.combine(day,time.min,ZoneInfo(region))

def sony(read,row,get):
    page=read(SONY+'/single-image',get)
    timeline=read(SONY,get)
    body=page[2]
    match(body,'open to all members of the public')
    shots=match(body,r'open to anyone submitting single images taken in (20\d\d)')[1]
    match(body,'up to three single images for free')
    closes=match(body,r'Entries must be submitted by ('+DATE_EU+r')\s*[-–]\s*(\d{1,2})[.:](\d{2}) GMT')
    day=date_of(closes[1]);edition=day.year
    match(timeline[2],rf'1 June 0:00 BST {edition} Sony World Photography Awards open for entries')
    match(timeline[2],rf'{day.day} {day:%B} {edition} {int(closes[2])}:{closes[3]} GMT Single Image and Youth competition close')
    if int(shots)!=edition-1:raise ValueError('拍摄年份与本届截止年份不一致')
    entry=official_link(page,'Enter competition',r'https://users\.worldphoto\.org/competition/\d+/categories')
    portal(get,entry,{'users.worldphoto.org'},'competition entry platform|Single Image competition')
    item=row('sony_single',page,f'{edition} 索尼世界摄影大赛单幅作品征集','摄影与影像',['摄影','视觉叙事','图片编辑'])
    start=datetime(edition-1,6,1,0,0,tzinfo=timezone(timedelta(hours=1)))
    due=datetime.combine(day,time(int(closes[2]),int(closes[3])),UTC)
    return apply_window(item,entry,edition,due,closes[0].replace('Entries must be submitted by ',''),f'{shots} 年拍摄的单幅照片；前三张免费。全球公众可投，无须摄影专业或学校提名。',WORLD,
                        opening=start,open_label=f'{edition-1}-06-01 00:00 BST',evidence=[timeline[0]])

def illustration(read,row,get):
    index=read(CA,get)
    pages=[u for u in links(index,'More Info') if re.fullmatch(r'https://www\.commarts\.com/competition/20\d\d-illustration',u)]
    if not pages:raise ValueError('主办方目录未列出当届插画大赛')
    page=read(max(pages),get)
    body=page[2]
    year=int(match(page[0],r'/(20\d\d)-illustration$')[1])
    match(body,rf'{year} Illustration Competition')
    match(body,'Entries may originate from any country')
    match(body,'Student Work: illustration or animation created for school assignments')
    match(body,'not be accepting AI text-to-image generated submissions')
    dates=match(body,r'no later than Midnight \(Pacific Time\), ('+DATE_US+r')\. Entries registered after that date require a late fee of \$(\d+) per entry\. No entries can be registered after ('+DATE_US+r')')
    early,late=date_of(dates[1]),date_of(dates[3])
    if late.year!=year or not early<late:raise ValueError('插画大赛截止日期与年度不符')
    entry=official_link(page,'Enter Now',r'https://commarts\.secure-platform\.com/a/?')
    portal(get,entry,{'commarts.secure-platform.com'},r'Communication Arts Competitions')
    item=row('ca_illustration',page,f'{year} Communication Arts 国际插画大赛作品征集','插画与动画',['插画','动画','视觉传达'])
    return apply_window(item,entry,year,date_floor(late,'America/Los_Angeles'),
        f'{dates[3]}，延期收件最后日期；常规截止按 Pacific Time，延期条款未列具体时刻',
        '各地创作者可投。学生组限课程作业，其他作品按类别投；收费，迟交每件另加 '+dates[2]+' 美元。禁止文本生成图像。',WORLD,
        date_only=True,evidence=[index[0]],milestones=[{'label':'常规截止（Pacific Time）','date':early.isoformat()}])

def young_entry(index,year,get):
    """The public button must lead to an organizer-controlled sign-in journey.
    Do not keep the transient authorization redirect, log in or submit a work.
    """
    from urllib.parse import parse_qs
    entry=YOUNG+'enter/'
    final,raw,mime=get(entry)
    url=urlsplit(final)
    if url.scheme!='https' or url.username or url.password or url.port not in (None,443):
        raise ValueError('报名链接未通过网址核对')
    if url.hostname=='youngones.org':
        portal(lambda _:(final,raw,mime),entry,{'youngones.org'},rf'Young Ones {year}.*(?:Sign In|Register)')
        return entry
    official_link(index,r'Enter Now',re.escape(entry))
    q=parse_qs(url.query)
    if (url.hostname!='portal.oneclub.org' or url.path!='/s/login/' or q.get('app')!=['awardhub'] or
        len(q.get('startURL',[]))!=1 or mime!='text/html'):
        raise ValueError('主办方统一登录页已变更')
    dest=urlsplit(q['startURL'][0])
    if (dest.scheme!='https' or dest.netloc!='portal.oneclub.org' or dest.path!='/services/oauth2/authorize'
        or parse_qs(dest.query).get('redirect_uri')!=['https://www.awardhub.org/auth/callback']):
        raise ValueError('报名系统与主办方登录页不一致')
    doc=BeautifulSoup(raw,'html.parser')
    if (not doc.title or doc.title.get_text(strip=True)!='Login Template Title' or
        not doc.select_one('script[src^="/s/sfsites/"]') or
        re.search(r'entries (?:are )?closed|no longer accepting|access denied|not found',' '.join(doc.stripped_strings),re.I)):
        raise ValueError('暂未取得有效的登录页')
    return entry

def young_schedule(body,year):
    # The organizer can strike out an old deadline and append its extension.
    # Never pick a date out of promotional copy outside the fee table.
    short=r'[A-Za-z]+ \d{1,2}'
    def period(expr):
        return r'('+expr+r')(?:\s*Extended (?:thru|through|to) ('+expr+r'))? \$\d+ USD'
    dates=match(body,r'Launch ('+short+r') EARLY Deadline '+period(short)+
                r' STANDARD Deadline '+period(DATE_US)+r' FINAL Deadline '+period(DATE_US))
    def day(text):
        return date_of(text if ',' in text else f'{text}, {year-1}')
    def actual(n):
        original=day(dates[n])
        latest=day(dates[n+1]) if dates[n+1] else original
        if latest<original:raise ValueError('新日期早于原截止日期')
        return latest
    start,early,regular,last=day(dates[1]),actual(2),actual(4),actual(6)
    if not (start<early<regular<=last and regular.year==last.year==year):
        raise ValueError('学生创意奖收费日程需要重新核对')
    return start,early,regular,last,dates[7] or dates[6],bool(dates[3])

def young(read,row,get):
    page_cache={}
    def homepage(url):
        page_cache[url]=get(url)
        return page_cache[url]
    index=read(YOUNG,homepage);page=read(YOUNG+'about-young-ones/',get);body=page[2]
    year=int(match(index[2],r'Young Ones (20\d\d)')[1])
    match(index[2],'global creative competition')
    match(body,'Entries are accepted only through the online entry system at youngones.org')
    match(body,'Entrants must be 18 or older')
    match(body,'PhD candidates are not eligible')
    match(body,'less than two years of previous professional experience')
    begin,early,regular,due_day,final_label,extended=young_schedule(body,year)
    match(body,rf'{begin:%B} {begin.day}, {begin.year}, and {due_day:%B} {due_day.day}, {year}')
    # The entry button is in the header, which the article reader strips.
    portal_index=(index[0],BeautifulSoup(page_cache[YOUNG][1],'html.parser')) if YOUNG in page_cache else index
    entry=young_entry(portal_index,year,get)
    item=row('young_ones',page,f'{year} Young Ones 全球学生创意奖作品征集','创意设计与数字媒体',['广告创意','交互设计','作品集'])
    return apply_window(item,entry,year,date_floor(due_day,'America/New_York'),f'{final_label} 为主办方标示的最终截止日，未公布时刻。逾期提交可能另收费。',
         '年满18岁，博士生除外。须满足当届学籍或毕业时间、相关从业少于两年，不能使用实习作品。分阶段收费，提交前需登录主办方账户。',CONDITIONAL,
         date_only=True,open_label=f'{begin} 开放，官方未列时刻',levels=['undergraduate','master','recent_graduate','portfolio_program'],
         evidence=[index[0]],milestones=[{'label':'早鸟截止（已延期）' if extended else '早鸟截止','date':early.isoformat()},
                                        {'label':'常规截止','date':regular.isoformat()}])

def mit(read,row,get):
    page=read(MIT+'apply',get);rules=read(MIT+'eligibility',get)
    body=page[2];cycle=match(body,r'(20\d\d)-(20\d\d) Applications Are Open')
    match(body,'open to all university students all over the world')
    match(body,'at least two individuals');match(body,'at least 50% of founding team members')
    match(body,'90 second video pitch');match(rules[2],cycle[0][:9]+r' Rules & Eligibility')
    match(rules[2],'Sanctions Compliance')
    start_year,year=map(int,cycle.groups())
    match(body,rf'Fall {start_year} academic term');match(body,rf'graduation in December {start_year} or later')
    match(body,r'less than \$100K in dilutive funding')
    early=match(body,r'Early Bird Deadline: ('+DATE_US+r')')[1]
    late=match(body,r'Regular Applications Due: ('+DATE_US+r')')[1]
    due_day=date_of(late)
    if due_day.year!=year or not date_of(early)<due_day:raise ValueError('MIT 常规截止和届次不一致')
    entry=official_link(page,rf'{start_year}-{year} Application',r'https://docs\.google\.com/forms/d/e/[A-Za-z0-9_-]+/viewform(?:\?usp=publish-editor)?')
    # MIT's two independent public calls identify the same submission form. Entrants need a Google login for the uploads.
    home=read(MIT,get)
    match(home[2],rf'{start_year} - {year} application form is now live')
    confirmed=official_link(home,rf'{start_year}-{year} Application Form',r'https://docs\.google\.com/forms/d/e/[A-Za-z0-9_-]+/viewform(?:\?[^#]*)?')
    if entry.partition('?')[0]!=confirmed.partition('?')[0]:raise ValueError('MIT 两处公示的申请表不一致')
    try:
        portal(get,entry,{'docs.google.com','accounts.google.com'},r'MIT Climate|MIT CEP|Sign in|Google Account|Google 账号|Google 帳戶')
        entry_check='主办方两个页面链接到同一份申请表，已打开表单或其登录页'
    except (ValueError,OSError) as exc:
        if not re.search(r'(?:HTTP\s+401\b|\b401 Client Error\b)',str(exc)):raise
        entry_check='MIT 的征集公告与申请说明指向同一份申请表。Google 要求账号登录才能读取提交表单'
    item=row('mit_cep',page,f'{year} MIT 气候与能源创业奖报名通知','气候科技与创业',['气候科技','商业计划','融资','产品验证'])
    results=apply_window(item,entry,year,date_floor(due_day,'America/New_York'),f'{late} 常规收件截止，MIT 未公布时刻或时区',
        f'至少两名创始人，至少半数为在读学生或博士后；自 {start_year} 年秋季或更早已在读、同年12月或之后毕业。另有低于10万美元融资、学生控制权及制裁要求；上传申请须登录 Google。',CONDITIONAL,
        date_only=True,evidence=[rules[0],home[0]],milestones=[{'label':'早鸟截止','date':date_of(early).isoformat()}])
    item['registration']['entry_check']=entry_check
    return results

def stgallen(read,row,get):
    page=read(GALLEN,get);body=page[2]
    cycle=match(body,r'(\d+)(?:st|nd|rd|th) St\. Gallen Symposium \(.{0,55}(20\d\d)\)')
    year=int(cycle[2])
    match(body,'graduate or postgraduate level around the world')
    match(body,'confirmed in writing by your university')
    born=match(body,r'Born in (\d{4}) or later')[1]
    deadline=match(body,r'Deadline ('+DATE_EU+r'), 11:59 p\.m\. last time zone \(UTC-12\)')
    day=date_of(deadline[1])
    if day.year!=year:raise ValueError('圣加仑当届年份与交件日期不符')
    entry=official_link(page,rf'Click here to Participate in the {year} Global Ideas Competition',rf'https://webportalapp\.com/sp/{year}_stgallensymposium_globalideascompetition')
    portal(get,entry,{'webportalapp.com'},'Welcome to the St. Gallen Symposium Global Ideas Competition')
    item=row('stgallen',page,f'{year} 第{cycle[1]}届圣加仑全球创意竞赛作品征集','公共政策与跨学科创新',['政策分析','英文写作','视频演讲'])
    return apply_window(item,entry,year,datetime.combine(day,time(23,59),timezone(-timedelta(hours=12))),
        deadline[0].removeprefix('Deadline '),f'{born}年或之后出生，截止日为研究生、博士生或持校方证明的同等层级。普通本科生不符合；须独立提交英文方案及三分钟视频。',CONDITIONAL,
        levels=['master','doctor','graduate_equivalent'])

def extra_adapters(read,row):
    routines={'sony_single':sony,'ca_illustration':illustration,'young_ones':young,'mit_cep':mit,'stgallen':stgallen}
    def run(fn,get,parse):
        return fn(read,row,get)
    return {key:partial(run,fn) for key,fn in routines.items()}

def attach_comap(item,page,get):
    deadline=match(page[2],r'Registration Deadline: Before 3:00 p\.m\. EST on \w+, ('+DATE_US+r')')
    day=date_of(deadline[1])
    entry=official_link(page,'Register for Contest',r'https://www\.contest\.comap\.com/undergraduate/contests/mcm/register\.php')
    screen=portal(get,entry,{'www.contest.comap.com'},rf'{day.year} MCM/ICM contest must register via this online system')
    match(screen,'Continue Advisor Registration')
    apply_window(item,entry,day.year,datetime.combine(day,time(15),timezone(timedelta(hours=-5))),deadline[0],
                 '面向国际本科及以下学生，同校1–3人，须由本校指导人注册，每队100美元。',CONDITIONAL,
                 levels=['undergraduate','secondary'])

def check_existing(fn,item,*args):
    try:fn(item,*args)
    except Exception as exc:
        item.pop('registration',None)
        if item.get('phase')!='已截止':item['phase']='报名通知'
        item['registration_issue']=f'报名入口待复核 · {type(exc).__name__} · {str(exc)[:180]}'
        code = refusal_status(exc)
        if code:
            item['registration_refusal_status'] = code
            until = getattr(exc, 'retry_after_until', None)
            if until:
                item['registration_retry_after'] = until.isoformat(timespec='seconds')
