"""Edition-specific questions the source cannot answer for a student.

A positive self-assessment never opens a missing, stale, closed or disallowed
registration. Store answer codes only; no IDs, birthdays, files or proof uploads.
"""
from .studio_rules import supplemental

QUESTIONS={
    'guide-14':[
        ('enrolled','我和队友都是普通高校在籍本科生或研究生','先核对每位队员的在籍证明，专科不在本届列明的学历范围内。'),
        ('team','本队 1 至 4 名学生、最多 2 名导师，每名学生只参加一队','调整人数或退出重复报名的队伍。跨校时按队长院校确定赛区。'),
        ('track','已选组委会指定赛题，若做手机端将使用 Android','先按命题要求选方向和设备。'),
        ('reuse','本届完成核心开发，作品未参加过其他国家级公开比赛','换新方案并保留本届开发记录，只借鉴以前的需求和测试方法。')],
    'guide-20':[
        ('school','学校已完成本届校赛备案','先联系校赛管理员核实备案状态，组委会截止日不能代替校内流程。'),
        ('enrolled','团队成员均符合普通高校全日制专科、本科或研究生学籍要求','请校赛管理员确认学籍和赛道资格。'),
        ('team','本队有 3 至 5 名学生，已确定队长','补齐队伍或调整人员，先确认队长能代表本队报名。')],
    'guide-13':[
        ('track','准备参加的是 9B9 东阳木雕专项，所有作者符合在读学籍要求','其他专项的要求不同，请先核对专项编号和参赛身份。'),
        ('team','本作最多 3 位创作者，最多 2 位指导教师','先调整创作者和指导教师人数。'),
        ('reuse','素材授权清楚，没有用 AI 生成整幅图','换用符合规则的原创素材并保留过程文件。')],
    'guide-6':[
        ('team','本队 1 至 3 人，同校且符合本科或以下在读要求','先调整队伍，跨校团队不能直接按这个入口注册。'),
        ('advisor','已联系本校指导人，由其办理注册和缴费','先联系校方指导人确认选拔、注册和费用安排。')],
    'global-sony-single':[
        ('date','原片拍摄于 2026 年','先核对原片日期，导出日期不能作为拍摄日期。'),
        ('rights','是我的单幅摄影作品，已核对后期、发表与授权要求','先核实原作与授权，组图需要逐张检查。')],
    'global-young-ones':[
        ('qual','已满 18 岁，符合本届学籍或毕业时间要求且不是博士生','核对主办方的学籍和毕业时间范围。'),
        ('work','相关从业经历少于两年，提交作品不属于实习作品','先核对工作经历，换用独立完成的合规作品。')],
    'global-stgallen-ideas':[
        ('age','出生于 1997 年或之后','该届有出生年份要求，请核对当届规则。'),
        ('qual','截止时在读硕博或有校方同等层次证明，作品能独立完成','先拿到符合要求的学历层次证明，普通本科生不符合。')],
    'global-ca-illustration':[
        ('category','已匹配投稿类别，若投学生组则属于课程作业','按作品性质选择对应类别，不能把非课程作品放进学生组。'),
        ('rights','有权提交作品，未用文本生成图像','换用符合原创和生成方式要求的作品。')],
    'global-mit-cep':[
        ('team','至少两名创始人，至少一半为在读学生或博士后','先确认创始人构成和学生控制权。'),
        ('date','已核对 2026 年秋季在读及毕业日期要求','按正式规则核对每名学生的在读和毕业时间。'),
        ('limits','已核对融资上限、控制权与地区限制','请向主办方确认融资额、团队控制权和适用地区。')]
}

from .tracks import CHECKS as EDITION_CHECKS
QUESTIONS.update(EDITION_CHECKS)

def questions(event_id,n,profile,team=0):
    from .studio_decision import fingerprint
    reg=n.get('registration') or {}
    rule=supplemental(event_id,n)
    if not rule or not QUESTIONS.get(event_id):return {}
    prompts=list(QUESTIONS[event_id])
    if profile.get('school_region') in ('hk','mo') and reg.get('regions',{}).get(profile['school_region'])=='conditional':
        prompts.append(('region','已向主办方确认本校学籍能使用这个入口','港澳地区学生资格需另向主办方核准。'))
    token=fingerprint([event_id,reg.get('edition'),reg.get('track'),reg.get('conditions'),reg.get('regions'),
                 reg.get('eligible_levels'),reg.get('eligible_grades'),rule.get('limits'),rule.get('reuse'),
                 n.get('rule_sections',{}).get('资格与组队'),n.get('rule_sections',{}).get('材料与规范'),
                 profile.get('_facts',{}).get(event_id,[]),
                 [profile.get(k) or '' for k in ('level','grade','school','school_name','school_region','degree','major')],team,prompts])
    saved=profile.get('_checks',{}).get(event_id,{})
    valid=bool(saved and saved.get('token')==token)
    answers=saved['answers'] if valid else {}
    rows=[dict(key=key,text=label,help=help_text,value=answers.get(key,'unknown')) for key,label,help_text in prompts]
    return dict(rows=rows,token=token,expired=bool(saved and not valid),saved=valid,
                blockers=[r for r in rows if r['value']=='no'],complete=all(r['value']=='yes' for r in rows))
