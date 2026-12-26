"""Reviewed supplemental facts. They can never open a registration route.

Match the exact edition and official source. Split dates of events from application
cutoffs. Historic examples have separate provenance and cannot grant eligibility.
"""
import json
from functools import lru_cache
from pathlib import Path

SOURCE_DIR = Path(__file__).resolve().parents[1] / 'resources'
SW = 'https://staticfile.eduplus.net/athena/richText/9ed9abcb41cc4cbda5351373a43fa9d1.pdf'
SC = 'https://sanchuang-bodao.oss-cn-hangzhou.aliyuncs.com/system/2026-11-03/2117518848162500608_20261028%20%20%20%E7%AC%AC17%E5%B1%8A%E4%B8%89%E5%88%9B%E8%B5%9B%E7%AB%9E%E8%B5%9B%E8%A7%84%E5%88%99.pdf'
NC = 'https://www.ncda.org.cn/dsjs/dsnr/mtsd/9B9/'
MC = 'https://www.contest.comap.com/undergraduate/contests/mcm/instructions.html'
DUT = 'https://news.dlut.edu.cn/info/1023/143425.htm'
SQ = 'https://www.sqxy.edu.cn/news/contents/343/30820.html'

@lru_cache(maxsize=1)
def history():
    return json.loads((SOURCE_DIR / 'review-20261212.json').read_bytes())

@lru_cache(maxsize=1)
def guide_index():
    return {g['id']: g for g in json.loads((SOURCE_DIR/'registry.json').read_bytes())['guides']}

@lru_cache(maxsize=1)
def past_checks():
    return {g['id']: g for g in json.loads((SOURCE_DIR/'registration-review.json').read_bytes())['guides']}

# name, score out of 100, a concrete self-check. The scope matters even within an edition.
RULES = {
 'guide-14':dict(edition='第二十届（2026—2027）',source='entry-guide-14',url=SW,label='组委会通知第 2、4、6 页',
    team=(1,4),level=2,hours=18,stage='区域赛初赛',skills=['软件','AI','移动端','学习','影像','交互','健康'],
    limits='每人限一队，学生最多 4 人，导师最多 2 人。跨校按队长学校分区。手机端须用 Android。作品匿名，不能出现学校和成员姓名。',
    reuse='只能借鉴场景、研究和测试方法。核心开发须在本届完成，作品不得参加过其他国家级公开比赛。请另建本届代码库并保留开发记录。',
    materials=['从学习、日常、影像、健康四个方向选指定题，核对团队证明和参赛声明','写项目计划书，说明问题、创新点、技术架构、可行性和排期','匿名检查后同时提交报名和初赛计划书，留存两份回执'],
    stages=[('校内审核','本校可能提前收件，向学院核实具体日期'),('全国复赛 · 晋级后交作品','2027-04-19 18:00'),('全国决赛 · 晋级后交作品','2027-05-18 18:00')],
    rubric_label='江西师大校赛参照的区域初赛标准，仅作对照',
    rubric_url='https://jwc.jxnu.edu.cn/Portal/ArticlesView.aspx?ID=13872',
    rubric=[('创新性',40,'用一页对比现有产品与自己的关键交互。'),('软件技术',25,'画出端云边界，给出性能基线和失败时的处理。'),
            ('应用价值',20,'请目标同学做同一任务，记录节省的时间和误差。'),('工程质量',15,'保留迭代记录、可复现测试与安装说明。')]),
 'guide-20':dict(edition='第十七届（2026–2027）',source='national-sanchuang',url=SC,label='第十七届竞赛规则及附录二、三',
    team=(3,5),level=1,hours=12,stage='组委会报名',skills=['电商','调研','创业','数据分析','运营','交易','平台'],
    limits='先确认学校已备案，再由队长报名并完成核心规则测试。校赛开始前向管理员核对成员、排序与题目。',
    reuse='可评估真实服务、运营记录与调研。先核对原创、往届参赛及授权条款，课程演示数据不能充当真实交易。',
    materials=['确定常规赛或实战赛，联系校级管理员核实备案和校内流程','队长填报项目与成员，完成规则测试并核对审核状态','整理报告书、承诺材料和实践佐证，按校赛通知准备答辩'],
    stages=[('校赛 · 举办期','2027 年 3 月起至 4 月，具体看本校通知'),('省赛 · 晋级后','2027 年 4 至 6 月，报名节点待核'),('国赛 · 晋级后','2027 年 7 至 8 月，报名节点待核')],
    rubric_label='第十七届常规赛与实战赛，实战赛另核实施方案',rubric_url=SC,
    rubric=[('创新',25,'演示一项和已有方案不同的产品、技术或服务。'),('创意',25,'用成本、市场和经营假设说明模式可行。'),('创业',25,'整理可核对的合作、推广和真实经营证据。'),('演讲',15,'模拟一次分工答辩并互相追问。'),('文案',10,'逐图核对报告、PPT 与附录的数据口径。')]),
 'guide-13':dict(edition='2026 第14届 · 9B9 东阳木雕专项',source='entry-guide-13',url=NC,label='NCDA 东阳木雕 9B9 专项通知',
    team=(1,3),level=1,hours=20,stage='专项交件',skills=['文创','设计','建模','视觉','摄影','文化','插画'],
    limits='9B9 专项时间表提到省赛物料，但晋级条款明确不设省赛，直接进入国赛。最多 3 位创作者、2 位指导教师。展板去除院校、作者、教师和其他赛事标记，检查文件可打开。',
    reuse='可借鉴调研、纹样研究与建模方法。核实素材权利，不得用 AI 生成全图。其他赛道另查任务书。',
    materials=['在五个命题中选一项，下载对应任务书并核对工艺限制','准备不少于 300 字的说明和 A3 竖版 RGB JPG 展板，最多 5 张、每张不超过 5 MB','另交必需的 A3 竖版 300 DPI 宣传海报，JPG 不超过 5 MB。核查匿名后上传并保留源文件'],
    stages=[('校内选送','本校是否提前收件待核'),('国赛 · 晋级公示','2027-01-25，现场总决赛时间另行通知')],
    rubric_label='仅适用于 9B9E 胡桃木茶空间家具，其他命题不套用',rubric_url=NC,
    rubric=[('造型创新',30,'并排展示三版造型和取舍。'),('功能体验',25,'用小户型尺度演示实际使用。'),('材质工艺',20,'标注连接方式与量产难点。'),('设计表达',15,'让展板能独立解释产品。'),('环保',10,'给出用料和维护依据。')]),
 'guide-6':dict(edition='2027',source='international-comap',url=MC,label='COMAP 2027 比赛说明',
    team=(1,3),level=2,hours=14,stage='国际赛注册',fee='收费，先核对指导老师与经费',skills=['数学','建模','数据分析','英文','统计','算法'],
    limits='同校学生 1 至 3 人，由校方指导人完成注册。确认经费与校内选拔。下列赛程已换算为北京时间。',
    reuse='只在赛前用过往代码与报告训练。独立完成本届赛题，引用外部材料，按规定披露 AI 使用。',
    materials=['联系指导人并确认同校学籍、组队和费用','用往届题演练建模、误差分析和英文摘要，核对控制号','准备英文匿名 PDF 模板，正文等合计上限 25 页，如使用 AI 另附说明'],
    stages=[('开赛','2027-01-29 06:00'),('停止解题','2027-02-02 09:00'),('交卷截止','2027-02-02 10:00')]),
 'global-sony-single':dict(edition='2027',source='international-sony_single',
    stage='单幅作品征集',skills=['摄影','照片','纪实','风光','人像'],level=1,hours=5,
    fee='前三张免费',limits='2026 年拍摄。此前参赛、获奖或发表须在主办方允许的时段内且原授权允许再投。另投系列赛时使用不同作品体。',
    reuse='核对旧赛与发表记录是否在 2026 年 1 月 1 日至 2027 年 1 月 5 日内，并检查授权、拍摄地和编辑要求。',
    materials=['从 2026 年原片中初选单幅作品，保留原片与日期信息','核对类别，导出保留 EXIF 的 sRGB JPEG，1–5 MB，另备至少 5 MB、300 ppi 的大图','上传后复查缩略图、署名和提交回执']),
 'global-ca-illustration':dict(edition='2027',source='international-ca_illustration',stage='插画交件',fee='收费，类别不同费用不同',level=1,hours=10,skills=['插画','视觉','绘画','设计'],
    reuse='先查作品类别和生成方式。学生组只接受课程作品，禁用文本生成图像。'),
 'global-young-ones':dict(edition='2027',source='international-young_ones',stage='作品交件',level=2,hours=18,skills=['广告','创意','视觉','设计'],
    reuse='先核对毕业时间和相关工作经历，排除实习作品。'),
 'global-stgallen-ideas':dict(edition='2027',source='international-stgallen',stage='国际赛交件',level=2,hours=16,skills=['英文','调研','研究','创新','视频'],
    reuse='独立完成英文方案和视频，不直接套用团队作品。'),
 'global-mit-cep':dict(edition='2027',source='international-mit_cep',stage='常规报名',level=3,hours=25,skills=['创业','能源','环境','可持续','气候','商业'],
    reuse='先确认团队、融资和学生控制权，准备可核验的技术与商业证据。')
}

from .tracks import RULES as EDITION_RULES
RULES.update(EDITION_RULES)

# Summaries of public examples, never treated as judging reports or proof of admission.
CASES = {
 'guide-14':[
 ('流光·记','第十九届 · 全国一等奖','手机拍摄后快速预览三维重建，拆分端侧与云端工作。','给手机端任务录屏，测从输入到首个可用结果的耗时。',DUT),
 ('Study++','第十九届 · 全国一等奖','多端笔记支持采集、智能处理、分享与反馈。','把同一段学习任务从手机做到电脑，记录丢失步骤和完成率。',DUT)],
 'guide-20':[
 ('豫伴安康','第十六届 · 常规赛全国一等奖','适老设备结合方言交互与家庭看护。','选一类具体使用者，逐一验证最常出现的需求。',SQ),
 ('木有戏','第十六届 · 常规赛全国一等奖','木雕与戏曲结合，实体产品配合线上销售和文旅体验。','用订单和访谈分别解释谁付费、为什么复购。',SQ),
 ('农联智汇','第十六届 · 广东省常规赛特等奖','围绕农贸电商反复调整平台和落地方案。','给出从农户上架到交易的现场记录，区分试用与支付。','https://www-new.gwng.edu.cn/xkxy/2026/0706/c365a110152/page.htm')],
 'guide-6':[('A 题 · 智能手机电池耗电建模','2026 · 6 支 Outstanding 队伍','组委会公布了题目与获奖队伍，未在结果表中给出解法。','用不同负载验证续航预测，比较误差。此练习不代表获奖队伍的做法。','https://www.contest.comap.com/undergraduate/contests/mcm/contests/2026/results/2026_MCM_Problem_A_Results.pdf')],
 'global-sony-single':[('The Barefoot Volcanologist','2026 · 公开组年度摄影师','人物的赤脚与火山环境构成画面反差。','试着遮住标题，让同学说出照片里最明显的反差。','https://www.worldphoto.org/index.php/blogs/23-10-26/barefoot-volcanologist-interview-elle-leontiev-open-photographer-year')]
}

def supplemental(key, notice):
    rule = RULES.get(key, {})
    reg = notice.get('registration') or {}
    if rule and reg.get('edition') == rule['edition'] and notice.get('source_id') == rule['source']:
        return rule
    return {}
