"""One time-aware decision for search results, plans, calendars and notifications.

Confirmed registration comes only from eligibility.active_registration. An article,
an old review, an award or a successful collection receipt is never sufficient.
"""
from datetime import date, timedelta
import hashlib
import json
import math
from functools import lru_cache
import re
from urllib.parse import urlsplit

from .contest_hot import CHINA
from .eligibility import active_registration, level_allowed, timestamp
from .studio_rules import guide_index, history, past_checks, supplemental

STATES = {'open':'符合已核条件','conditional':'有条件可报','missing':'补资料再判断',
          'ineligible':'当前条件不符','closed':'本轮已截止','upcoming':'尚未开始',
          'today':'今天截止，时刻待核','review':'报名待复核','watch':'尚无当届入口',
          'other':'非学生报名','changed':'届次或赛道已变'}
WEIGHTS = {'open':6,'conditional':5,'missing':4,'today':3,'upcoming':2,'review':1}
SKILL = {1:'入门',2:'能独立实践',3:'有完整项目经验'}
OUTCOME = {'active':'备赛中','submitted':'已交件','advanced':'已晋级','won':'获奖',
           'finished':'完赛未获奖','time':'时间不够','hard':'难度过高','skip':'不感兴趣'}
END_STATES = ('won','finished','time','hard','skip')
TAGS = {
 '软件':('小程序','程序设计','开发','软件','系统','web','编程','android','应用程序'),
 'AI':('人工智能','机器学习','深度学习','智能体','ai','模型推理'),
 '学习':('学习','听力','课程','教育','教学','英语','笔记'),
 '移动端':('手机','移动端','安卓','手表','android'),
 '影像':('影像','图像','摄影','拍摄','照片','视觉识别'),
 '摄影':('摄影','拍摄','原片','照片','纪实','风光'),
 '视频':('视频','纪录片','短片','剪辑','动画'),
 '设计':('创意设计','平面','海报','交互设计','视觉','插画','文创','家具','设计作品'),
 '建模':('建模','数字孪生','三维','3d','仿真'),
 '数学':('数学','数模','回归','优化算法','运筹','统计'),
 '数据分析':('数据分析','统计','数据挖掘','调研','可视化','回归'),
 '英文':('英文','英语','外语','口语','翻译'),
 '电商':('电商','支付','交易','订单','销售','商品','运营'),
 '创业':('创业','落地','用户增长','商业','营销','运营','创新项目'),
 '调研':('调研','调查','访谈','问卷','调研报告'),
 '机器人':('机器人','自动控制','硬件','传感器','嵌入式','电路'),
 '环境':('能源','气候','环境','低碳','减排','节能'),
 '研究':('研究','论文','实验','课题','调研'),
}
NEWS = re.compile(r'报名(?:情况|数据|人数|按赛区|队数|统计|结束|已截止)|报名.*(?:破[万亿]|再创|统计)|[0-9]+件作品|院校负责人|征集.*(?:原型|赛题)|赛果|颁奖|落幕|闭幕|公示|获奖|入围名单|承办单位|成绩公布|招募.*评委|报名系统操作|证书|评审专家|培训会')
CORRECTION = re.compile(r'更正|勘误|补充通知|延期|调整.*(?:报名|时间|规程|资格|规则|细则)|(?:报名|时间|规程|资格|规则|细则).{0,8}调整|暂停报名|取消比赛|变更')
YOUTH = re.compile(r'青少年|中小学生?|小学组|初中组|高中组|中学生|少年儿童')
LIMITS = {'bachelor':'本科','undergraduate':'本科及以下','master':'硕士','doctor':'博士',
          'associate':'专科','secondary':'中学生','graduate_equivalent':'同等研究生资格',
          'recent_graduate':'符合条件的毕业生','portfolio_program':'作品集课程'}
LEVEL_TO_CODES = {'本科':('undergraduate','bachelor'),'专科':('associate','undergraduate'),'研究生':('master','doctor','graduate_equivalent')}

def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:24]

def safe_link(text):
    try:
        p=urlsplit(text or '')
        if p.scheme in ('http','https') and p.hostname and not p.username and not re.search(r'[\s\\\x00-\x1f]',text):
            return text
    except (ValueError,TypeError):
        pass
    return ''

def contains(text,word):
    word=word.casefold()
    if word in ('ai','web','3d'):
        return bool(re.search(r'(?<![a-z])'+word+r'(?![a-z])',text))
    if word=='设计':
        return '设计' in text.replace('课程设计','').replace('程序设计','').replace('毕业设计','').replace('重新设计','')
    return word in text

@lru_cache(maxsize=1200)
def topics(text):
    text=str(text).casefold()
    return [k for k,words in TAGS.items() if any(contains(text,w) for w in words)]

def due_info(r, profile):
    end=timestamp(r.get('closes_at'))
    local=timestamp(r.get('wyu_closes_at')) if profile.get('school')=='wyu' else None
    campus=bool(local and end and local<end)
    deadline=local if campus else end
    only=bool(r.get('wyu_date_only', r.get('date_only'))) if campus else bool(r.get('date_only'))
    return deadline,only,campus

def show_time(instant,only=False):
    if not instant:return '日期待核'
    return instant.date().isoformat()+'（时刻待核）' if only else instant.astimezone(CHINA).strftime('%Y-%m-%d %H:%M')+' 北京时间'

def reject_person(r,profile):
    area=profile.get('school_region','mainland')
    region=(r.get('regions') or {}).get(area)
    level=profile.get('level','')
    if r.get('school_id') and r['school_id']!=profile.get('school') or profile.get('school') in r.get('exclude_schools',[]):
        return '这个报名入口不适用于所选学校。'
    if region=='no':return '本入口明确不接收你所选学籍地区的学生。'
    if not level_allowed(r,level):
        return '你选择了'+level+'，该入口的学历要求是'+'、'.join(LIMITS.get(v,v) for v in r['eligible_levels'])+'。'
    if r.get('category_policy')=='neccs-c':
        major=re.sub(r'\s+','',profile.get('major') or '')
        if re.fullmatch(r'(?:商务|应用|旅游)?英语(?:专业|师范|[（(]师范[）)])?',major):
            return '本入口为英语竞赛 C 类，英语专业请核对本校的 B 类安排。'
        if re.fullmatch(r'体育教育|运动训练|美术学|艺术设计|音乐学|舞蹈学|艺术类|体育类',major):
            return '体育类或艺术类本科生请先核对本校的 D 类安排。'
    allowed=r.get('eligible_grades') or []
    if allowed and profile.get('grade') and str(profile['grade']) not in map(str,allowed):
        return '你当前的年级不在允许范围内。'
    if profile.get('degree') and level=='研究生' and r.get('eligible_levels') and profile['degree'] not in r['eligible_levels'] and 'graduate_equivalent' not in r['eligible_levels']:
        return '该赛道的学历范围不含所选研究生层次。'
    return ''

def assess(notice, profile, now, rule, team=0):
    r=notice['registration']
    end,only,campus=due_info(r,profile)
    start=timestamp(r.get('opens_at'))
    at=timestamp(r.get('verified_at'))
    level=profile.get('level','')
    region=(r.get('regions') or {}).get(profile.get('school_region','mainland'))
    block=reject_person(r,profile)
    campus_unknown=profile.get('school')=='wyu' and (notice.get('wyu_correction_pending') or
        (notice.get('source_id')=='national-sanchuang' and not r.get('wyu_verified')))
    if block and rule:return 'ineligible',block
    if notice.get('local_issue') or campus_unknown:
        return 'review',notice.get('local_issue') or '校内选拔尚待本人核实。保留此前的校内节点，不能按组委会的较晚日期安排。'
    if notice.get('collection_status')=='pending' or not r.get('verified_at') and rule:
        return 'review','本机还未核到当届通知。下列条件仅供了解，核实前不算作可报名。'
    if notice.get('collection_status')!='ok' or notice.get('registration_issue') or notice.get('superseded'):
        return 'review','最近一次核验没有确认这个入口。旧通知只能用来了解准备方向。'
    if end and now>=end and (not only or now.astimezone(end.tzinfo).date()>end.date()):
        return 'closed',('校内截止已过，组委会较晚的日期不能替代校内节点。' if campus else '按上次核对的公告，本轮已截止。新一届和延期需等待确认。')
    if not at or not timedelta(0)<=now-at<=timedelta(hours=30):
        return 'review','入口已超过 30 小时未核实，或核验时间异常。暂时停止报名推荐。'
    if not end or (r.get('opens_at') and not start) or (start and start>=end):
        return 'review','报名起止时间缺失或互相冲突，请核对原文。'
    if now>=end:
        if only and now.astimezone(end.tzinfo).date()==end.date():
            return 'today','主办方只给了日期。当天请立即联系承办方确认，已停止自动推荐。'
        return 'closed',('校内截止已过，组委会较晚的日期不能替代校内节点。' if campus else '本入口已过截止时间，后续新闻不能重新开放报名。')
    if block:return 'ineligible',block
    if region not in ('yes','conditional'):
        return 'review','通知没有明确覆盖你所选的学籍地区，需要承办方确认。'
    # A regional invitation does not imply that every university belongs to that region.
    if rule.get('role')=='regional' and profile.get('school')!='wyu':
        if profile.get('school_name') not in ('五邑大学','广东财经大学','肇庆学院'):
            return 'review','这是广东赛区的通知，需先确认学校所在赛区及校内流程。'
    if start and now<start:return 'upcoming','开放时间为 '+show_time(start, bool(r.get('opens_date_only')))+'。'
    if not active_registration({'notices':[notice]},profile,now):
        return 'review','入口或学校条件未通过复核，暂不提供报名直达。'
    if r.get('eligible_levels') and not level:
        return 'missing','还缺学历信息。选择后可核对报名组别。'
    if r.get('eligible_grades') and not profile.get('grade'):
        return 'missing','通知限制年级，请补全年级。'
    if level=='研究生' and not profile.get('degree') and bool(set(r.get('eligible_levels',[])) & {'master','doctor'}) and not {'master','doctor'}.issubset(set(r['eligible_levels'])):
        return 'missing','需要区分硕士和博士才能核对该赛道。'
    if team and rule.get('team'):
        low,high=rule['team']
        if not low<=team<=high:
            return 'ineligible',f'当前填了 {team} 名学生，该赛道要求 {low} 至 {high} 人。请先调整队伍。'
    if region=='conditional' or rule.get('team') or r.get('conditions'):
        return 'conditional',('学籍地区和学历符合公告范围。' if level and r.get('eligible_levels') else '公告的开放范围与你的档案相符。')
    return 'open','按已填写的信息，符合公告列明的条件。报名结果以承办方审核为准。'

def anchors(notice):
    r=notice.get('registration') or {}
    return dict(source=notice.get('source_id') or notice.get('id',''),edition=r.get('edition',''),track=r.get('track',''))

def compatible(anchor, notice):
    actual=anchors(notice)
    return all(not anchor.get(k) or anchor[k]==actual.get(k) for k in ('source','edition','track'))

def roadmap(n,rule,profile):
    r=n.get('registration') or {}
    dates=[]
    if profile.get('school')=='wyu' and timestamp(r.get('wyu_closes_at')):
        dates.append(('校内入库',show_time(timestamp(r['wyu_closes_at']),r.get('wyu_date_only',r.get('date_only')))))
    label=rule.get('stage') or ('校内报名' if r.get('school_id') else '本入口报名')
    if r:dates.append((label,show_time(timestamp(r.get('closes_at')),r.get('date_only'))))
    for m in r.get('milestones') or []:
        if m.get('label') and m.get('date'):dates.append((m['label'],str(m['date'])))
    dates.extend(rule.get('stages',[]))
    return dates

def team_for(event,profile,notice):
    saved=profile.get('_teams',{}).get(event.get('id'))
    return saved[0] if saved and compatible(saved[1],notice) else 0

def unresolved(n,changes):
    """A later refresh of an old URL does not resolve a different correction."""
    r=n.get('registration') or {}
    known={n.get('url'),*(r.get('evidence_urls') or [])}
    posted=(n.get('published') or '')[:10]
    for day,title,url in changes:
        if url and url in known:continue
        if day and posted and day[:10]<posted:continue
        # A dated edition in both titles can disambiguate last year's amendment.
        old=re.search(r'第([零一二三四五六七八九十百\d]+)届',title)
        current=re.search(r'第([零一二三四五六七八九十百\d]+)届',r.get('edition',''))
        if old and current and old[1].isdigit()==current[1].isdigit() and old[1]!=current[1]:continue
        return True
    return False

def select_notice(event,profile,now,anchor=None,team=0):
    options=[]
    changes=signals(event,now)
    for n in event['notices']:
        r=n.get('registration')
        if not isinstance(r,dict) or not r:continue
        if anchor and not compatible(anchor,n):continue
        if r.get('school_id') and r['school_id']!=profile.get('school') or profile.get('school') in r.get('exclude_schools',[]):continue
        rule=supplemental(event['id'],n)
        status,why=assess(n,profile,now,rule,team or team_for(event,profile,n))
        if status in ('open','conditional','missing','upcoming') and unresolved(n,changes):
            status,why='review','出现尚未核对的变更公告，等待复核后再报名。'
        deadline=due_info(r,profile)[0]
        options.append(((-WEIGHTS.get(status,0),deadline.timestamp() if deadline else float('inf')),n,rule,status,why))
    return min(options,key=lambda entry:entry[0])[1:] if options else None

def signals(event,now):
    # Keep a change of the underlying announcement visible even when its URL is stable.
    found=[]
    for n in event['notices']:
        if n.get('superseded') or n.get('registration'):continue
        title=n.get('title','')
        if CORRECTION.search(title) or n.get('stage')=='变更与补充':
            found.append([n.get('published') or '',title[:180],safe_link(n.get('url'))])
    return sorted(found, reverse=True)[:6]

def effort(rule,profile,deadline,now,only):
    hours=profile.get('hours',0)
    skill=profile.get('skill',0)
    base=rule.get('hours',10)
    level=rule.get('level',2)
    estimate=math.ceil(base*(1+max(0,level-skill)*0.25 if skill else 1))
    if not hours or not deadline or deadline<=now:
        return dict(need=estimate,capacity=None,label='填写每周可用时间后估算',level=level)
    from .schedule import allotted
    capacity=allotted(profile,now,deadline,only)//60
    return dict(need=estimate,capacity=capacity,label='时间偏紧' if capacity<estimate else '时间可安排',level=level)

def reuse_step(key,bag,kind):
    """Match a usable deliverable, not an isolated generic word in a project description."""
    def has(*words):return any(contains(bag,w) for w in words)
    if kind=='practice' and key not in ('mati-undergrad','english-neccs'):return None
    if key=='lanqiao-visual':
        if kind not in ('software','design','research'):return None
        if has('信息可视化','数据可视化','图表','仪表板'):
            return '选一组权属清楚的数据，重新绘制信息图。写出变量、单位和来源，用样本测试读者能否看懂。'
        if kind not in ('software','design') or not has('交互','界面','信息核验','选片','拍摄','用户流程','ui设计'):return None
        if has('拍摄','选片'):
            return '以拍摄或选片流程为题，重画一组匿名的交互稿。不要放地图、旧界面、原标志或已授权的照片。'
        if has('信息核验'):
            return '以学生收到改期通知为题，独立设计一套查证、对照、调整日程的界面。不用旧截图、真实姓名、学校或已授权素材。'
        return '找一个真实操作难点，重画开始、输入、出错和完成四个画面。不要把旧项目截图当作新作品。'
    if key=='lanqiao-model':
        if kind not in ('hardware','research','software') or not has('mworks','多领域仿真','控制算法','系统仿真'):return None
        return '梳理对象、控制器和可测参数，在 MWORKS 中重建至少三个领域的联合仿真，验证模型能否独立运行。'
    if key=='english-neccs':
        if not has('英语','英文','听力','外语','精听') or not has('练习','训练','学习','精听','复习','错题'):return None
        return '仅用于赛前练习。按近年 C 类题型计时，标记听力、阅读和翻译错因，再按错因回练。'
    if key=='mati-undergrad':
        if kind not in ('software','research','practice') or not has('算法训练','算法题','程序设计题','编程练习','编码练习','数据结构','刷题','算法练习','oj训练'):return None
        return '把练习拆为输入输出、排序查找、数据结构等限时题。独立完成并记录错因，无需准备项目路演。'
    if key in PHOTO_TRACKS:
        if kind!='photo':return None
        if key in ('air-photo','air-expo'):
            if not has('航展','航空','飞机','直升机','航天器','飞行表演','航迹','飞行器'):return None
            if key=='air-expo' and not has('中国航展','珠海航展','中国国际航空航天博览会'):return None
            return ('按飞行、装备、人文或航迹分组。筛掉合成及标记，检查至少 5 MB 且长边至少 4000 像素。'
                if key=='air-photo' else '另存长边 1000–3000 像素且不超过 5 MB 的小图初投，保留含完整 EXIF 的大图。')
        if key=='photo-travel':
            if not has('旅拍','旅行','风光','旅游','行记','古镇','山水','风景','人文纪实'):return None
            return '从境内旅行照片里挑一张，写清日期、县级地点和旅途故事，导出 2–5 MB 的 JPG。'
        if key=='global-sony-series':
            if not has('组图','一组','系列','组照','专题','叙事','多幅'):return None
            return '以 5–10 张原作排一次叙事顺序。核实每张发表时间，不和单幅赛取自同一作品体。'
        if key=='photo-youth':
            return '选纪录、创意或文化单元，整理创作日期、单图说明和原片。组照需 4–12 幅。'
        if key=='photo-beauty':
            if not has('风光','人文','生态','自然','城市','动物','鸟类','纪实','乡村','风景'):return None
            return '从当代中国的生态、人文或城乡变化中提炼一条叙事，导出长边至少 4000 像素且不超过 10 MB 的 JPG。'
        if key=='photo-citizen':
            return '从有具体时间地点的照片里选一张可以独立讲故事的原作，检查原始数据并导出 1–3 MB。'
        if key=='global-ca-photography':
            return '先按拍摄时间、发布记录和用途选类，计算费用。非课程作品请勿选择学生类。'
        return '按原片查 2026 年拍摄日期、编辑记录和旧赛授权，选一张独立叙事的作品，保留 EXIF。'
    if key in ('global-cosmo','global-swift'):
        if kind!='software':return None
        if key=='global-cosmo':
            if not has('学习','教育','校园','学生','社区','课表','宿舍','备赛','课程','复习'):return None
            return '围绕原项目的一个学生痛点，在本届开发期实现新功能，展示实际使用前后差异并保留提交记录。'
        return '做一个可离线运行的英文 Swift 体验。只复用问题定义，先验证官方工具链和素材授权。'
    if key=='data-gd':
        if kind not in ('research','software','business') or not has('数据分析','统计','数据挖掘','数据质量','数据集','信息核验','推荐','回归','量化'):return None
        if has('核验','推荐','信息质量','过期'):
            return '以信息过期和资格误判为自拟题，按来源分层抽样，人工核对后测查准率、召回率和错误成本。'
        if has('学习','英语','听力','复习'):
            return '用同意授权的匿名学习记录按错因分组，比较干预前后复练表现，说明选择偏差。'
        return '先找可授权且能复现的数据，定义业务问题和验证基线，再决定用企业题还是自拟题。'
    if key=='cdec-silk':
        if kind!='design' or not has('视频','动画','插画','漫画','文创','海报','绘本','三维','建模'):return None
        return '只借用原创镜头或建模方法。围绕丝路文化重做内容，记录工具和创作过程，投稿前另核授权。'
    if key=='cdec-sky':
        if kind!='design' or not has('游戏','三维','3d','原画','动画','场景设计'):return None
        return '先确认相关专业，再以怀旧为主题重做原创场景或叙事设计，保留渲染、三视图和设计说明。'
    if key=='global-ca-design':
        if kind!='design' or not has('平面设计','品牌','字体','海报','包装','视觉识别','印刷','排版','画册','标志设计'):return None
        return '找出独立的视觉设计、首发证据和署名，按用途核对类别。'
    if key=='global-imagine-student':
        if kind not in ('software','business') or not has('创业','商业模式','企业客户','付费客户','注册公司'):return None
        return '核对法律实体、客户和云服务条件，再整理能说明价值的演示。'
    if key=='guide-14':
        if kind not in ('software','hardware','other') or not has('软件','系统','移动端','开发','应用程序','小程序','android','app原型','编程'):return None
        if has('学习','听力','课程','英语','教学'):
            return '从学习场景选一个可验证的困难，按指定命题新做手机端交互，用首次正确率或完成时间验证。'
        if has('影像','摄影','拍摄','照片'):
            return '把外拍时的一次判断做成可测的影像功能，用不同环境的原始样本对比前后效果。'
        if has('日常','健康','出行','健身','智能终端','手机使用','移动端'):
            return '先核对指定命题，再把日常或健康需求做成能在 Android 设备上验证的独立方案。'
        return None
    if key=='guide-13':
        if kind in ('software','hardware','photo','research') and not has('文创','雕刻','纹样','三维','3d','工业设计'):return None
        if not has('纹样','文创','三维','3d','工艺','雕刻','木雕','家具','工业设计','产品设计'):return None
        return '复用造型研究或建模方法，重做东阳木雕命题的草图、使用场景和展板。'
    if key=='guide-20':
        if not has('创业','电商','运营','商业模式','供需','用户增长','销售','营销','交易','商城','订单','定价','商家','农产品'):return None
        return '访谈供给方和使用者各一位，把需求、成本和真实行为记录放在同一页。'
    if key=='guide-6':
        if not has('数学','数模','数学建模','回归','运筹','预测模型','统计分析','微分方程','优化算法','敏感性分析'):return None
        return '选一道公开旧题，只复用分析框架，训练从假设到验证再到英文摘要的完整过程。'
    if key=='global-ca-illustration':
        if kind not in ('design','other') or not has('插画','画册','绘画','绘本','手绘','原画'):return None
        return '先按用途核对组别，保留草图与制作过程。'
    if key=='global-young-ones' and not has('广告','创意','视觉','宣传','品牌','营销'):return None
    if key=='global-mit-cep' and not has('能源','电力','气候','碳排','节能','环境技术','储能','低碳','清洁技术'):return None
    if key=='global-stgallen-ideas' and not has('英文','论文','研究报告','调研报告','政策'):return None
    return ''

PHOTO_TRACKS={'air-photo','air-expo','global-sony-single','global-sony-series','global-ca-photography',
              'photo-citizen','photo-travel','photo-youth','photo-beauty'}
NEW_WORK={'lanqiao-visual','lanqiao-model','guide-14','guide-6','guide-13','global-cosmo','global-swift','cdec-silk','cdec-sky'}

@lru_cache(maxsize=960)
def project_profile(name,summary,tags):
    hint=' '.join((name,tags)).casefold()
    bag=hint+' '+summary.casefold()
    return bag,hint,frozenset(topics(bag))

@lru_cache(maxsize=12500)
def affinity(key,tags,kind,name,summary,labels):
    if key in PHOTO_TRACKS and kind!='photo':return None
    if key in ('global-cosmo','global-swift') and kind!='software':return None
    bag,hint,target=project_profile(name,summary,labels)
    hits=tuple(k for k in tags if k in target or contains(bag,k))
    if not hits:return None
    next_step=reuse_step(key,bag,kind)
    if next_step is None:return None
    if key=='guide-14' and not set(hits).intersection(('软件','AI','移动端')):return None
    if key=='guide-20' and not set(hits).intersection(('电商','创业','调研','运营','交易')):return None
    # Declared work type and subject take precedence over incidental mentions in notes.
    if key in ('air-photo','air-expo') and not re.search('航展|航空|航天器|飞机|飞行表演|飞行器',hint):return None
    if key=='photo-travel' and not re.search('旅拍|旅行|旅游|行记|游记|古镇|游览|徒步|景区|风景名胜',hint):return None
    if key in ('global-sony-single','photo-citizen') and re.search('仅合成|没有单[帧幅张]|无原片|仅有合成图',bag):return None
    if key=='global-sony-single' and '2026' not in bag and re.search(r'20(?:[01]\d|2[0-57-9])年?拍摄',bag):return None
    if key=='guide-6' and kind=='design':return None
    strength=10*len(hits)+sum(4 for k in hits if contains(hint,k))
    if key=='lanqiao-visual' and re.search('交互设计|数据可视化|信息可视化|信息核验|界面|选片|摄影',hint):strength+=20
    if key=='data-gd' and re.search('信息核验|数据质量|推荐|数据集|统计分析',hint):strength+=42
    if key=='global-cosmo' and re.search('校园|备赛|学生|同学|课表|复习',hint):strength+=46
    if key=='guide-14' and re.search('听力|摄影|影像|健康',hint):strength+=25
    if key in PHOTO_TRACKS:
        if '2026' in hint:strength+=9
        if '原片' in hint:strength+=7
        if '合成' in hint:strength-=9
        if key=='global-sony-series' and '组图' in name:strength+=20
        if key in ('global-sony-single','photo-citizen') and '组图' in name:strength-=20
        if key=='photo-beauty' and re.search('自然|生态|鸟类|风光',hint):strength+=21
    return hits,next_step,strength

def match_projects(projects,tags,rule,key):
    matches=[]
    tagset=tuple(tags)
    for p in projects:
        item=affinity(key,tagset,p.get('kind','other'),p['name'],p['summary'],p['tags'])
        if not item:continue
        hits,next_step,score=item
        status=p.get('rights','unknown')
        limit={'external':'有第三方素材或共同作者，先取得许可。','entered':'曾参赛，先排查重复参赛限制。','unknown':'先核对所有权、使用授权和参赛史。'}.get(status,'保留原创与授权记录。')
        if status=='entered' and key=='guide-14':limit='曾参赛。若已投其他国家级公开比赛，禁止原作再投。'
        if status=='entered' and key=='global-sony-single':
            limit='允许在规定时段内曾参赛、获奖或发表的照片。逐张核对日期及原授权是否允许再次投稿。'
        if key=='english-neccs':
            mode='仅供训练'
            limit='按考试要求独立完成，个人学习软件只作考前准备。'
        elif key=='mati-undergrad':
            mode='仅供训练'
            limit='现场独立解题，训练代码不能作为参赛作品提交。'
        elif key in ('lanqiao-visual','lanqiao-model'):
            mode='仅借鉴'
            limit='已商用或已授权他人使用的作品不能直接交。'+limit
        elif key in NEW_WORK:mode='仅借鉴'
        elif key in PHOTO_TRACKS:mode='核对旧赛授权' if status=='entered' else '选片待核'
        elif key=='data-gd':mode='自拟题素材'
        elif status=='entered':mode='仅借鉴'
        else:mode='待核权属' if status!='own' else '可评估改编'
        score+={'own':6,'entered':-4,'external':-8}.get(status,0)
        matches.append(dict(id=p['id'],name=p['name'],hits=hits[:5],limit=limit,score=score,
            summary=p['summary'],next_step=next_step,mode=mode))
    return sorted(matches,key=lambda p:(-p['score'],p['name']))[:4]

def decision(event,profile,now,projects=(),anchor=None,team=0):
    key=event['id']
    guide=guide_index().get(key,{})
    past=past_checks().get(key,{})
    first=event['notices'][0]
    checked_history=[]
    for ident in dict.fromkeys([key,guide.get('source_id'),*(n.get('source_id') for n in event['notices'])]):
        entry=history().get(ident)
        if not entry:continue
        if profile.get('school')!='wyu' and ('五邑' in entry['note'] or 'wyu.edu.cn' in entry['url']):continue
        checked_history.append(dict(name=entry['name'],note=entry['note'],url=safe_link(entry['url'])))
    selected=select_notice(event,profile,now,anchor,team)
    if selected:
        n,rule,state,why=selected
    else:
        n,rule,state,why=first,{},'watch','还没有能确认当届报名的正式入口，建议先跟踪。'
        if anchor and anchor.get('edition'):
            state='changed' if any(x.get('registration') for x in event['notices']) else 'review'
            why='原赛道或届次已无法核实。保留原计划，请核对新通知。'
        elif event.get('noncontest') or YOUTH.search(event['name']) or re.search(r'中小学组|高中组|初中组',first.get('title','')):
            state,why='other','现有依据面向中小学或属于非竞赛资料，不能作为大学生报名入口。'
        elif profile.get('level') in ('本科','专科') and '研究生' in event['name'] and '本科' not in event['name']:
            state,why='ineligible','最近的组别要求研究生学籍，未确认本科或专科入口。'
        elif past.get('state')=='closed':
            state,why='closed',past.get('edition','已核届次')+' 报名已结束。下一届时间待通知。'
        elif NEWS.search(n.get('title','')) or n.get('stage')=='结果与名单':
            why='最新一篇是赛务或结果消息，不提供当届报名资格。'
    reg=n.get('registration') if selected else {}
    deadline,only,campus=due_info(reg,profile)
    changes=signals(event,now)
    base_label=STATES[state]
    check={}
    if selected and state in ('conditional','open'):
        from .studio_checks import questions
        check=questions(key,n,profile,team or team_for(event,profile,n))
        if check.get('blockers'):
            state,why='ineligible','根据你的自查，'+check['blockers'][0]['help']
        elif rule.get('prerequisite') and any(x['key']==rule['prerequisite'] and x['value']!='yes' for x in check.get('rows',[])):
            reasons={'campus':'尚未确认本校是否开设本届 C 类，校内报名可能提前截止。',
                     'major':'你的专业能否参赛尚未确认，请先向专项组核实。',
                     'entity':'尚未确认是否有符合成立日期要求的注册法律实体。'}
            state,why='missing',reasons.get(rule['prerequisite'],'请先确认报名的必要条件。')
        elif check.get('complete'):
            state,why='open','你已确认列出的个人条件。提交材料前仍要核对校内节点和官方审核要求。'
    evidence=[safe_link(url) for url in (reg.get('evidence_urls') or [])]
    evidence=list(dict.fromkeys(x for x in [safe_link(n.get('url')),*evidence,safe_link(rule.get('url'))] if x))
    if profile.get('school')!='wyu':
        evidence=[url for url in evidence if not (urlsplit(url).hostname or '').endswith('wyu.edu.cn')]
    fields=' '.join([event['name'],guide.get('track',''),*guide.get('skills',[]),*n.get('knowledge',[])])
    tags=list(dict.fromkeys(rule.get('skills',[]) + topics(fields)))
    if rule.get('skills'):tags=rule['skills']
    matches=match_projects(projects,tags,rule,key) if state not in ('ineligible','other') else []
    dated=show_time(deadline,only) if deadline else ''
    checked=timestamp(reg.get('verified_at'))
    work=effort(rule,profile,deadline,now,only)
    return dict(key=key,name=event['name'],state=state,label=STATES[state],why=why,base_label=base_label,check=check,
        anchor=anchors(n) if selected else {},edition=reg.get('edition',''),track=reg.get('track',''),
        conditions=reg.get('conditions',''),rule=rule,scope=reg.get('regions',{}),levels=reg.get('eligible_levels',[]),
        grades=reg.get('eligible_grades',[]),materials=reg.get('materials') or rule.get('materials',[]),
        evidence=evidence,source=n.get('source',''),checked=checked.astimezone(CHINA).strftime('%m-%d %H:%M') if checked else '',
        official=safe_link(reg.get('url')) if state in ('open','conditional') else '',
        due=deadline.isoformat() if deadline else '',deadline=dated,only=only,campus=campus,
        stages=roadmap(n,rule,profile) if selected else [],changes=changes,revisions=n.get('rule_sections',{}) if selected else {},work=work,tags=tags,projects=matches,
        past=past if not selected else {},history=checked_history[:2],href='/competitions/'+key,
        open=state in ('open','conditional','missing'),available=state in ('open','conditional'),
        title=n.get('title',''),start=reg.get('opens_at',''),url=safe_link(reg.get('url')))

def adjust(row,d,profile,feedback):
    """Bound personal signals. No score or preference can make an invalid route active."""
    reasons=[]
    delta=0
    work=d['work']
    if profile.get('grade'):
        year=profile['grade']
        if year<=2 and work['level']==1:
            delta+=5
            reasons.append('适合低年级积累实践')
        elif year>=3 and work['level']>=2:
            delta+=4
            reasons.append('可结合已有专业项目')
    if profile.get('skill'):
        if profile['skill']>=work['level']:
            delta+=6
            reasons.append('当前经验与任务匹配')
        else:
            delta-=8
            reasons.append('建议找有经验的队友')
    if work['capacity'] is not None:
        delta+=7 if work['capacity']>=work['need'] else -19
        reasons.append(f"首轮约 {work['need']} 小时，可用约 {work['capacity']} 小时")
    if d['projects']:
        delta+=min(9,2+len(d['projects'][0]['hits'])*2)
        reasons.append('可参考「'+d['projects'][0]['name']+'」')
    rule=d.get('rule') or {}
    key=d['key']
    fee=rule.get('fee','')
    if key in ('air-photo','air-expo') and d['projects']:
        delta+=37
        reasons.insert(0,'题材相符，有航展原片可选')
    elif key in PHOTO_TRACKS and d['projects']:
        delta+=16
        if key in ('global-sony-series','photo-youth') and not d.get('check',{}).get('complete'):
            delta-=7
            reasons.append('须核对年龄与作品组别')
        if key=='photo-travel':delta+=6
    elif key in PHOTO_TRACKS or key in ('global-ca-illustration','global-ca-design'):
        delta-=22
        reasons.append('项目库里还没有对题作品')
    if key in ('global-cosmo','guide-14','global-swift') and d['projects']:
        reasons.append('可借用需求，核心按当届要求新做')
        delta-=6
    if key=='data-gd' and d['projects']:
        delta+=15
        reasons.insert(0,'可从现有项目提炼数据问题')
    if key=='lanqiao-visual':
        reasons.append('交互或信息图需要单独核查历史授权')
    if key=='lanqiao-model' and not d['projects']:
        delta-=34
        reasons.append('还未发现符合要求的装备仿真，需掌握 MWORKS 或找队友')
    if key in ('cdec-silk','cdec-sky'):
        delta-=12
        reasons.append('需要按专项命题重新创作并存证')
    if key=='guide-13' and not any('木雕' in p['name'] for p in d['projects']):
        delta-=20
        reasons.append('指定木雕题，须另做原创设计')
    if key=='mati-undergrad':
        reasons.append('个人限时编程，每场单独缴费，建议先做一次模拟')
    if key=='guide-6':
        delta-=12
        reasons.append('还需连续比赛时间和校方指导人')
    if rule.get('team',(1,))[0]>1 and not d.get('check',{}).get('complete'):
        delta-=9
        reasons.append('核对同校成员和导师' if key=='data-gd' else '先确认组队条件')
    if '收费' in fee or '云服务用量' in fee:
        delta-=18
        reasons.append(fee)
    if key=='global-cosmo' and work['capacity'] is not None and work['capacity']<work['need']+3:
        delta-=9
        reasons.append('时间余量小，先缩小功能范围')
    learned=0
    for record in feedback:
        same=record['event']==row['id']
        shared=set(d['tags']).intersection(record['tags'])
        if not same and not shared:continue
        outcome=record['outcome']
        if outcome=='time' and work['capacity'] is not None and work['capacity']<work['need']:learned-=8
        elif outcome=='hard' and work['level']>1:learned-=5
        elif outcome=='skip':learned-=16 if same else 3
        elif outcome in ('won','advanced','finished','submitted'):learned+=5 if same else 3
    if learned:
        delta+=max(-18,min(10,learned))
        reasons.append('根据你的实战记录'+('上调' if learned>0 else '下调'))
    score=row['match_score']
    # Saturate large improvements gradually, so an extra reason still distinguishes two good matches.
    row['match_score']=max(0,min(100,round(score+delta*(1-score/125 if delta>0 else 1))))
    if d['state'] in ('ineligible','closed','other','changed'):
        row['match_score']=0
        reasons=[d['why']]
    row['personal']=reasons
    row['verdict']=d
    if reasons:row['reason']+=' · '+' · '.join(reasons)
