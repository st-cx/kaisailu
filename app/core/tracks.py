"""Reviewed editions. No entry is available until its live evidence checks pass."""
from __future__ import annotations
from hashlib import sha256

TRACKS = {}
RULES = {}
CHECKS = {}
EVIDENCE = {}
EVERYWHERE = dict(mainland='yes',hk='yes',mo='yes',tw='yes')
MAINLAND = dict(mainland='yes',hk='conditional',mo='conditional')
PHOTO = '摄影与影像'


def track(key, name, edition, origin, category, stage, skills, closes, deadline, conditions,
          pages, materials, reuse, prompts, *, starts='', hours=5, level=1, team=None,
          regions=None, eligible=(), fee='', entry='', aliases=(), stages=(), limits='',
          only=False, starts_only=False, prerequisite='', notice='', role='entry'):
    source_id = ('international-' if key.startswith('global-') else 'domestic-')+key
    url = pages[0][0]
    topics = skills.split()
    registration = dict(url=entry or url,edition=edition,opens_at=starts,closes_at=closes,
        deadline_label=deadline,conditions=conditions,regions=regions or EVERYWHERE,
        date_only=only,opens_date_only=starts_only,verified_at='',eligible_levels=list(eligible),
        evidence_urls=list(dict.fromkeys(x[0] for x in pages)),milestones=[])
    row = dict(id=sha256((key+edition).encode()).hexdigest()[:22],title=notice or name+' · '+edition,
        url=url,source=origin,source_id=source_id,registration=registration,stage='报名与参赛',
        collection_status='pending',published='',knowledge=topics,category=category,campus_only=False)
    TRACKS[key] = dict(id=key,name=name,noncontest=False,aliases=list(aliases),notices=[row],
        lessons=dict(observations=[],practice=[],reference='',links=[],papers=[]))
    RULES[key] = dict(edition=edition,source=source_id,url=url,label=origin,stage=stage,
        skills=topics,hours=hours,level=level,limits=limits or conditions,reuse=reuse,
        materials=materials,stages=list(stages),fee=fee,prerequisite=prerequisite,role=role)
    if team:RULES[key]['team']=team
    CHECKS[key] = list(prompts)
    EVIDENCE[key] = pages


AUTHOR = ('author','原作及参赛授权已核清','确认作者署名、版权、旧赛授权、肖像与隐私。无法核实的作品先换掉。')
AIR = 'https://www.icspa.org.cn/?a=index&aid=16756&c=View&m=home'
EXPO = 'https://zg.fotobang.com/activity/RJwGmy527029KKCc'
SERIES = 'https://www.worldphoto.org/sony-world-photography-awards/series'

track('air-photo','航空摄影大赛','2026','中国老摄影家协会',PHOTO,'航空主题征稿',
      '摄影 航空 航展 飞机 纪实 照片','2027-01-16T00:00:00+08:00','2027 年 1 月 15 日 24 时',
      '全国摄影爱好者可投，身体健康，无需会员。每人最多 8 幅或组。只接收航空航天主题原作。',
      [(AIR,['2026航空摄影大赛','无论是否为中国老摄影家协会会员','限投8幅','不小于5MB','最长边不小于4000像素',
             '谢绝AI','至2027年1月15日24:00截止','投稿邮箱','不收取评审费用'])],
      ['按飞行表演、大国重器、人文纪实或时空航迹选片，最多 8 幅或组',
       '复核 JPG 长边至少 4000 像素、文件至少 5 MB、无水印边框，留存原片',
       '按标题、姓名、电话、类别用短横线命名。到原文核对投稿邮箱和正文信息再发'],
      '优先用本届航展纪实原片。仅适度调整，排除合成、增减元素和 AI 生成。其他年份或地点的作品须先复核适用范围。',
      [AUTHOR,('format','符合身体条件，画面、格式与后期满足要求','核清身体条件、主题、处理过程、文件大小与像素。'),
       ('use','接受入选使用条款和可能的制作费','确认非商业使用许可及入选展览时的装裱制作成本。')],
      regions=MAINLAND,fee='免评审费，入选展览后可能收取制作成本',hours=3,
      aliases=['航空摄影','中国老摄影家协会','珠海航展','航空摄影大赛暨系列创作活动'],
      notice='2026 航空摄影大赛 · 作品征集',role='email')

track('air-expo','中国国际航空航天博览会摄影大展','2026 第三届','中国摄影出版传媒征稿平台',PHOTO,'航展摄影征集',
      '摄影 航展 航空 飞机 纪实 照片 组图','2027-03-01T00:00:00+08:00','征集至 2 月 28 日，平台 3 月 1 日零时停止',
      '全国摄影爱好者可投。聚焦第十六届中国航展现场或历届中国航展的发展变化。组照每组至少 4 幅。',
      [(EXPO,['2026第三届','中国国际航空航天博览会','征稿进行中','全国各地摄影爱好者均可投稿','2027年03月01日00:00:00',
              '至2027年2月28日','不少于4幅','1000-3000像素','文件大小不超过5MB','完整的EXIF','不收参展费'])],
      ['选中国航展现场单幅或至少 4 幅组照，补齐具体拍摄时间、地点与阐述',
       '单独导出初投 JPG，长边 1000–3000 像素、文件不超过 5 MB。检查小图细节',
       '留存完整 EXIF 且至少 5 MB 的高质量大图。登录征稿平台核对作者资料并上传初投版本'],
      '同一批航展底片可重新选片。单独制作初投小图，保留调片大图，核对跨赛投稿及授权。短视频走独立规格。',
      [AUTHOR,('subject','题材符合中国航展要求且可交原始大图','请检查题材、拍摄地点和入展调片能力。'),
       ('use','接受入展公示及后续使用授权','确认著作权存续期内的使用条款和不另计酬范围。')],
      regions=MAINLAND,fee='免参展费',hours=4,aliases=['FOTOBANG','珠海航展','中国航展摄影大展'],
      notice='2026 第三届中国国际航空航天博览会摄影大展 · 图片投稿',role='show')

track('global-sony-series','索尼世界摄影大赛 · 系列','2027','世界摄影组织',PHOTO,'系列作品征集',
      '摄影 组图 纪实 风光 叙事 照片','2027-01-12T16:00:00+00:00','1 月 12 日 16 时 GMT',
      '参赛人须满 18 岁。每个类别提交 5–10 张构成完整叙事的系列，并附文字说明。单幅与系列须取自不同作品体。',
      [(SERIES,['Seriescompetition','5to10images','aged18orover','12January,2027at16.00GMT','differentbodiesofwork',
                '1January2026and12January2027','20%','1MB','5MB','sRGB','EXIF','freetoenter'])],
      ['在一个主题下选出 5–10 张。写系列介绍，核实年龄、类别及与单幅赛的区隔',
       '已发表组核对 2026 年 1 月 1 日至 2027 年 1 月 12 日窗口和仅部分作品适用的 20% 例外。未发表组须从未公开',
       '导出保留 EXIF 的 sRGB JPEG，每张 1–5 MB，逐张检查说明与上传回执'],
      '先用一页联系表查看叙事顺序。旧赛公开、展览或个人平台发布均需按原文逐张核对。单幅赛请用另一批作品。',
      [('age','已满 18 岁','未满 18 岁不符合系列赛要求。'),AUTHOR,
       ('published','发表历史、组别和不同作品体要求都已核实','逐张核对发表时间、例外与旧赛条款，避免与单幅组共用一套作品。')],
      hours=8,level=2,fee='免费参赛',aliases=['Sony','SWPA','组照','Series'])


for section,kind,close,anchor,window,qualifier,fields,restrictions,series in [
    ('photography','摄影','2027-03-12T00:00:00-08:00','March12,2027','March2026throughMarch2027',
     '在 2026 年 3 月至 2027 年 3 月拍摄或制作。个人未发表作品与课堂作业分开选类。',
     '摄影 照片 风光 纪实 影像','先核对作品用途、拍摄时间、是否发表和版权。个人非课程作品须另选合适类别。',6),
    ('design','设计','2027-05-07T00:00:00-07:00','May07,2027','May2026throughMay2027',
     '在 2026 年 5 月至 2027 年 5 月首次印制、发表或播出。必须对应设计类别。',
     '平面设计 品牌 视觉 包装 设计','只考虑有独立设计成果的项目，保存首发证据、原稿、字体许可与合作授权。',10)
]:
    url='https://www.commarts.com/competition/2027-'+section
    track('global-ca-'+section,'Communication Arts 国际'+kind+'大赛','2027','Communication Arts',
          PHOTO if kind=='摄影' else '艺术与设计','常规交件',fields,close,'美国太平洋时间常规交件日',
          qualifier+' 各国均可参加。学生类别须为课堂作业，拒收文字生成图像。',
          [(url,['2027'+section+'competition','deadline:'+anchor,window,'anycountry','StudentWork',
                 'schoolassignments','notbeacceptingAItext-to-image','EnterNow'])],
          [qualifier,'核对生成方式、署名和类别，准备英文说明或译文及符合该类的文件',
           '先在原文复核常规日期和报名费，再决定是否付费。'+('摄影规则正文有年份排印异常，以报名系统确认为准。' if kind=='摄影' else '')],
          restrictions,[AUTHOR,('purpose','制作时间、用途、生成方式和类别都合规','核对创作窗口，学生类别需为课堂作业，不接受文字生成图像。'),
          ('fee','已核对系统日期、费用并接受付费','请先确认费用与报名日期。')],
          fee='收费，类别不同费用不同',hours=series,only=True,aliases=['CA'+kind,'CA '+section],role='paid')

SWIFT = 'https://developer.apple.com/swift-student-challenge/'
track('global-swift','Swift Student Challenge','2027','Apple Developer','软件与工程','个人应用提交',
      '软件 移动端 编程 学习 交互 英文','2027-02-28T23:59:00-08:00','2 月 28 日 23:59 PST',
      '中国大陆至少 14 岁，满足学生身份条件，非全职开发者，已注册 Apple 开发者。每人独立提交，演示须离线、内容全英文。',
      [(SWIFT,['SwiftStudentChallenge','submissionsareopenFebruary8-28,2027']),
       (SWIFT+'policy/',['SwiftStudentChallenge2027','February28,2027,at11:59p.m.PST',
             '14yearsofageorolderinAustria,Bulgaria,Chinamainland','notbeemployedfulltimeasadeveloper',
             'judgedoffline','500MB','Xcode27','AllcontentmustbeinEnglish','fullydisclosed'])],
      ['核对地区年龄、学籍、开发者注册和历年获奖限制，准备当期在读证明及学校联系人信息',
       '用 Xcode 27 或 Swift Playground 4.7 及以上独立制作英文应用，断网演示，自备授权素材',
       '检查 ZIP 不超过 500 MB。说明个人技术贡献，完整披露 AI 使用和引用来源，开放后提交'],
      '只取一个场景，重写可离线运行的 Swift 交互。不要直接提交旧网页、Windows 端或调用在线模型的演示。',
      [('student','年龄、在读证明、开发者注册和获奖次数均满足要求','核对所在地区年龄要求、在读证明、既往获奖和关联方限制。'),
       ('individual','非全职开发者，可独立完成英文应用','核对独立创作要求和工作身份。'),
       ('toolchain','可以使用对应 Apple 工具链，能离线演示','先确认有对应工具设备，再确定备赛投入。')],
      starts='2027-02-08T00:00:00-08:00',starts_only=True,level=2,hours=30,
      aliases=['苹果','Swift 学生挑战赛','iOS','iPadOS'],regions={k:'conditional' for k in EVERYWHERE},
      stages=[('提交开放','2027-02-08（美国当地日期，具体时刻以官网为准）')])

IMAGINE = 'https://imaginecup.microsoft.com/en-us/support/faq'
track('global-imagine-student','微软 Imagine Cup · 学生创业','2027','Microsoft for Startups',
      '创新创业','企业申请','创业 软件 商业 AI 企业','2027-02-28T23:59:00-06:00','2 月 28 日 23:59 CST（美国中部）',
      '需有 2024 年 11 月 2 日当天或之后成立的注册法律实体。个人至少 18 岁，另有融资、地区、学生创业类别和 Azure 服务要求。',
      [(IMAGINE,['ImagineCup2027','registeredlegalentityfoundedonorafterNovember2,2024','18yearsold',
                 '11:59p.m.CSTonFebruary28,2027','10uniqueeligibleAzureservices'])],
      ['确认企业注册日期、学生创业类别、地区条件、融资阶段与授权代表',
       '先核实真实企业需求与合格 Azure 用量要求及预算。不得为参赛盲目开通付费服务',
       '核对产品材料、演示和使用证明，按组委会要求提交'],
      '仅有学生身份、代码仓或演示不够。确认法律实体和商业约束后，用真实客户证据说明软件产品价值。',
      [('entity','有符合日期要求的注册法律实体','缺少符合成立日期要求的注册法律实体，无法直接报名。'),
       ('company','年龄、融资阶段、地区和学生类别符合条件','核对企业类别和资格范围。'),
       ('azure','满足合格 Azure 用量与解决方案要求','需在规定时间内有十项不同的合格 Azure 服务，各达到规定用量。')],
      regions={k:'conditional' for k in EVERYWHERE},level=3,hours=45,prerequisite='entity',
      fee='有云服务用量条件',aliases=['微软学生创新杯','Imagine Cup'])



DATA_GD='https://shx.gdufe.edu.cn/2026/1201/c9305a246121/page.htm'
DATA_ENTRY='https://datawhat.cn/competition/detail?id=392039909163008'
track('data-gd','全国大学生数据要素素质大赛 · 广东赛区','2027 第四届','广东财经大学 · 广东赛区',
      '数据分析与建模','广东赛区学生报名','数据分析 统计 数据挖掘 研究 调研 软件 可视化',
      '2026-12-31T00:00:00+08:00','12 月 31 日，具体时刻待核',
      '广东高校全日制在校生，同校 3–5 人，每人限一队。须有 1–2 位本校在职教师指导，专科生另有组队限制。',
      [(DATA_GD,['2027年全国大学生数据要素素质大赛','广东赛区','datawhat.cn/competition/detail?id=392039909163008',
                 '2026年11月1日-12月31日','全日制在校学生','3-5人','不得跨校','最多有2名指导教师','自主拟定题目'])],
      ['联系同校队友和在职教师，确认校内是否提前审核和报名系统是否仍开放',
       '选广东赛区企业题或核准自拟题。队长在官网填写队员、导师、赛题及赛区，留存回执',
       '准备有许可的数据与评估。报告、附件分开上传，单文件上限 100 MB，超限按通知处理。正式提交前核对成员，交件日期另查'],
      '可以把真实产品的一项数据质量问题做成自拟题。用脱敏或公开样本，手工标注一份独立测试集，按来源对比准确率、召回率及错误类型。',
      [('enrolled','广东高校全日制在校，已核对校内节点','先确认全日制学籍、所属赛区和学院要求。'),
       ('group','同校 3–5 人，每人只参加一队，组队层次合规','不得跨校，专科生不得跨学历层次组队。'),
       ('teacher','有 1–2 位本校在职指导教师','请先联系本校老师。'),
       ('portal','已在报名平台核实赛区和题目可以选择','核对赛区通知和系统当前可选题，确认尚能提交。')],
      starts='2026-11-01T00:00:00+08:00',starts_only=True,hours=3,level=2,team=(3,5),
      regions=dict(mainland='conditional'),eligible=('associate','bachelor','master','doctor'),only=True,
      entry=DATA_ENTRY,aliases=['数据要素','数据要素素质赛','Datawhat'],
      stages=[('项目报告提交','交件期限以组委会最新通知为准'),('分赛区评审完成','4 月 15 日前，非交件截止'),('全国赛','晋级后另等通知')],
      role='regional')

# A second university can corroborate instructions, never the user's campus deadline.
SOFT_COLLEGE='https://ss.dlut.edu.cn/info/1371/35562.htm'



FOTO='https://zg.fotobang.com/activity/'
CPA='https://zg.cpanet.cn/activity/'
track('photo-citizen','一拍即合 · 全民影像征集','2026','中国摄影家协会青年摄影委员会、北京摄影函授学院',
      PHOTO,'单幅征集','摄影 照片 纪实 单张','2026-12-30T23:59:59+08:00','12 月 30 日 23:59:59',
      '不限身份，只收 2023 年 1 月 1 日后拍摄的单幅。公开展示会用到拍摄故事或心得。',
      [(CPA+'1czsaK673K77J5u7',['一拍即合','征稿进行中','2026年12月30日23:59:59','截稿日期2026年12月30日',
             '征稿对象:不限','仅限单幅','2023年1月1日后','1MB-3MB','原始影像数据'])],
      ['选一张日期合格的独立作品，准备拍摄时间、地点和故事，保留原始数据',
       '通过中国摄协平台实名交 JPG，1–3 MB。微信问答渠道应另按原文写至少 30 字',
       '核对是否同意公开展示、授权范围和回执。12 月 31 日是展示节点，征集先结束'],
      '从航展人文、自然观察或旅行纪实中选一张故事完整的图。优先考虑无需额外取得肖像许可的作品。',
      [AUTHOR,('image','符合单幅、日期和原始文件要求，接受展示条款','检查拍摄日期、单张原片与展示授权。')],
      regions=MAINLAND,hours=2,aliases=['一拍即合','全民影像','新大众文艺中的摄影'],role='call')
track('photo-travel','旅拍中国 · 全年影像征集','2026','旅拍中国 · 中国摄影出版传媒征稿平台',PHOTO,
      '全年摄影征集','摄影 照片 风光 纪实 旅拍','2026-12-31T23:59:59+08:00','12 月 31 日 23:59:59',
      '面向个人与团队，旅途所见须在中国境内拍摄。摄影通道只收单幅，地点精确到县级。已结束的打卡点子活动除外。',
      [(FOTO+'5LQ1aSiYR7lnpBZB',['旅拍中国','征稿进行中','2026年12月31日23:59:59','全年持续征集',
               '个人、团队均可投稿','谢绝组照','精确到县级行政区','禁止重复投稿同一作品','2-5MB','200字以内'])],
      ['选不重复的境内旅行单幅，准备拍摄时间、精确至县的地点和 200 字内的故事',
       '导出无边框、水印的 JPG，2–5 MB，按原文宽边 1000–5000 像素，避免过度修饰及合成',
       '从全年通用征集渠道实名投稿，核对使用授权与回执，团队作品注明主创'],
      '旅行组图拆选一张有叙事力的原片。核对旧赛事许可和是否已经投过本次征集，不重复上传。',
      [AUTHOR,('place','确为境内旅拍单幅，能核实时间地点且未重复投稿','核实拍摄地、独立原片、授权及投稿记录。')],
      regions=MAINLAND,hours=2,aliases=['旅拍中国'],role='call')
track('photo-youth','全国青年摄影大展','第七届','中国摄影家协会',PHOTO,
      '青年摄影征稿','摄影 照片 纪实 风光 组图 旅拍','2027-05-31T23:59:59+08:00','5 月 31 日 23:59:59',
      '中国国籍且出生于 1982 年 1 月 1 日至 2012 年 12 月 31 日。每人摄影作品最多 10 件，每件限投一类。',
      [(CPA+'lkcw7Zpo9751oWt3',['第七届全国青年摄影大展','征稿进行中','2027年05月31日23:59:59',
               '中国国籍','1982年1月1日','2012年12月31日','组照限4-12幅','2024年1月1日后','1MB-3MB','累计不超过10件'])],
      ['核国籍及出生区间。区分纪录、创意、文化·新声和滕州限定题，核实题材与素材',
       '核查单幅创作于 2024 年 1 月 1 日后，或 4–12 幅组照中至少一幅满足此要求。纪录类写总说明和分说明',
       '中国摄协平台实名提交 JPG，1–3 MB。每件只选一类，核查原创和第三方素材声明'],
      '可用一组旅行或纪实原片练习叙事。滕州专项有地点要求。纪录类禁用损害真实性的处理。',
      [('age','国籍和出生日期均在公告允许范围','核对出生区间和国籍，本机不要求填写证件号码或生日。'),
       AUTHOR,('image','时间、数量与类别合规，能说明处理过程','核对拍摄日期、组照数量、纪录真实性及素材声明。')],
      regions=MAINLAND,level=2,hours=7,aliases=['青年大展','全国青年摄影大展'],role='show')
track('photo-beauty','习酒杯 · 美好中国摄影大赛','第二届','遵义海龙屯国际影像文化周组委会',PHOTO,
      '摄影作品征集','摄影 照片 风光 纪实 自然 组图','2027-05-16T00:00:00+08:00','征集至 5 月 15 日，平台次日零时停止',
      '摄影爱好者可投，记录当代中国的自然生态、城乡发展或人文。单幅或最多 8 张的组照。仅允许适当微调。',
      [(FOTO+'Cn849d44uF8ZS0bP',['美好中国','征稿进行中','2027年05月16日00:00:00','2026年8月15日-2027年5月15日',
             '摄影爱好者均可投稿','不超过8张','不小于4000像素','不超过10MB','不超过100字','不收取报名费'])],
      ['围绕自然生态、城乡发展或人文选单幅或不超过 8 张的组照，核对版权及拍摄地点',
       '导出 JPG，长边至少 4000 像素、每张不超过 10 MB。无标记文字和边框，仅微调亮度、对比度和饱和度',
       '整理不超过 100 字的说明、标题、时间、地点及人物事件。核对入选后作品的使用范围再上传'],
      '优先考虑未经合成的自然观察或人文纪实照片，保留原片。核实入选使用授权和原有赛事约定。',
      [AUTHOR,('image','作品真实、调整范围合规，已核对入选使用条件','先核查后期记录、旧赛许可和授权范围。')],
      regions=MAINLAND,hours=4,fee='免报名费',aliases=['美好中国','习酒杯'])



COSMO='https://www.cosmohacks.com/'
track('global-cosmo','Cosmo Hacks · 学生与社区生活','2026–2027','Cosmo Hacks','软件与工程',
      '大学组报名与交件','软件 AI 学习 校园 交互 编程','2027-01-18T16:00:00-06:00','1 月 18 日 16 时 CST（美国中部）',
      '在线，13 岁及以上学生，大学组与中学组分开。可单人或同组 1–4 人，每人限一队一项。报名持续到交件截止。核对 Devpost 地区例外及账号状态。',
      [(COSMO,['CosmoHacks','College+','undergraduate','uptofourfromthesamedivision','PublicGitHubrequired',
               'December19,2026at10:00AMCSTtoJanuary18,2027at4:00PMCST','Registrationstaysopenuntilthesubmissiondeadline',
               '2-3minutedemo','finishedprojectmadebeforetheeventisnot','internationalstudentsparticipate?Yes']),
       (COSMO+'judging.html',['SubmissionscloseJanuary18,2027at4:00PMCST','Creativity','Functionality',
               'Technicalimplementation','Impactandthemefit','Presentation','20points'])],
      ['核对 Devpost 报名页、年龄和组别，选择一个学生或社区生活中的真实问题，保存开发期证据',
       '在比赛期间新做一个能跑通的功能，使用公开 GitHub 仓库，保留贡献、第三方许可和 AI 使用说明',
       '录制 2–3 分钟演示，开头说明 College+ 组别。解释问题、实现和操作，提交链接并检查回执'],
      '开发窗口从北京时间 2026 年 12 月 20 日 00:00 开始。旧项目可做需求参考，须能证明本次提交的工作在活动期间完成，不能交此前已完成的作品。需能解释用到的 AI。',
      [('eligibility','年龄、学生身份和 Devpost 地区要求符合，已确认平台可报名','到 Devpost 复核地区、年龄、学生和账号条件，奖励另有地域限制。'),
       ('team','同赛组 1–4 人，每人一队一项','只可参加一支同组队伍并提交一个最终项目。'),
       ('newwork','符合开发期要求，可以公开代码、展示并说明 AI 使用','请换成比赛期间完成的独立成果。保留真实提交历史，清除隐私和密钥，核对所有贡献者授权。')],
      starts='2026-12-19T10:00:00-06:00',hours=12,level=2,team=(1,4),
      regions={k:'conditional' for k in EVERYWHERE},eligible=('undergraduate','master','doctor'),
      fee='免费报名',aliases=['CosmoHacks','学生黑客松','学生生活','College+'],role='organizer')
RULES['global-cosmo'].update(rubric_label='Cosmo Hacks 官方基础分，工作坊加分另计',
    rubric_url=COSMO+'judging.html',rubric=[
        ('创意',20,'用现有方案与新方法对比，指出一个真正困难的环节。'),
        ('功能完整',20,'演示一项用户任务从输入到结果，也展示异常时如何恢复。'),
        ('技术实现',20,'解释关键算法、工具、选择依据和团队实际贡献。'),
        ('影响与主题',20,'记录学生或社区用户能否完成任务，以及得到的具体帮助。'),
        ('呈现',20,'开头报组别，简短展示问题、操作和结果，保证代码与演示链接可访问。')])
TRACKS['global-cosmo']['notices'][0]['registration']['evidence_urls'].append('https://cosmohacks.devpost.com/rules')



CDEC='https://www.cdec.org.cn/articleDetail/'
track('cdec-silk','好创意 · 筑梦丝路 AIGC 专项','第 21 届','中国好创意大赛组委会','数字艺术与设计',
      '国赛专项投稿','视频 文化 设计 视觉 影像 插画','2027-01-05T17:00:00+08:00','1 月 5 日 17:00',
      '高校和高职在校生可选影像、漫插或数字 IP。免费存证后提交原创作品，直接进入国赛评选，无需院校管理员审核。',
      [(CDEC+'2523',['筑梦丝路·数启华章','第21届','在校学生及教师均可参赛','专项赛免费参赛','无需院校管理员审核',
         '静态作品创作团队人数不超过3人','动态作品创作团队人数不超过8人','500字以内','先完成免费存证','截止时间:2027年1月5日17:00']),
       (CDEC+'2569',['延期公告','筑梦丝路·数启华章','截稿日期调整为2027年1月5日17:00'])],
      ['按丝路主题另做原创作品。选影像、漫插或数字 IP，复核是否匿名、同作限一个类别及参赛次数',
       '影像类为横屏 1–5 分钟 MP4，至少 1080p、至多 1 GB。其他类别另核画幅和交付规范',
       '写 500 字内 PDF 创作说明，交代创作过程及工具模型。按要求准备工程文件分享，清理隐私，先存证再投稿'],
      '可借用镜头设计、调研和建模方法。原作品须重新对题。核对版权、署名、奖金条款和一稿多投限制。',
      [('enrolled','满足在校身份和所选组别条件','核对在读身份和拟投类别。'),
       ('team','静态至多 3 人和 2 位老师，动态至多 8 人和 3 位老师，合作院校至多 3 所','按作品类别分别核对创作及指导人数。'),
       ('proof','已核清授权、存证、工程文件披露和一稿多投限制','分享工程文件前核对授权、个人资料和奖金对应的使用条款。')],
      starts='2026-10-01T00:00:00+08:00',starts_only=True,level=2,hours=16,fee='专项免费',
      eligible=('undergraduate','master','doctor'),aliases=['筑梦丝路','数启华章','丝路视界'],role='amended')
track('cdec-sky','好创意 · 天空盒游戏叙事设计','第 20 届 · 第二次主题','中国好创意大赛组委会','数字艺术与设计',
      '国赛专项投稿','游戏 设计 三维 叙事 交互 动画','2027-01-20T17:00:00+08:00','1 月 20 日 17:00',
      '要求艺术、设计、数字媒体艺术、游戏设计、动画等相关专业高校在校生。未明确列出的专业请先向组委会核准。个人或最多 3 人，先存证再投稿。',
      [(CDEC+'2521',['第2次主题','天空盒','第20届','怀旧','相关专业在校学生','团队人数不超过3人','必须先存证',
                    '100-200字','作品征集期:2026年9月20日-2027年1月20日17:00']),
       (CDEC+'2566',['延期公告','第2次主题','天空盒','截稿日期调整为2027年1月20日17:00'])],
      ['先找组委会核实相关专业范围，再选游戏场景、交互或策划等投稿方向',
       '围绕怀旧主题自制作品，配 100–200 字创意说明。三维方向备渲染图与三视图，其他方向另核格式',
       '核对授权、匿名和重复投稿限制，完成免费存证再向官网提交'],
      '可复用场景测量与叙事规划方法，重新制作原创怀旧设计。第三方游戏资产和截图需要单独核准。',
      [('major','已确认本人属于组委会接受的相关专业在校生','请向专项组确认本人专业是否合格。'),
       ('team','团队至多 3 人，准备按规定先存证','请先核对作者人数和存证要求。'),AUTHOR],
      starts='2026-09-20T00:00:00+08:00',starts_only=True,hours=20,level=2,team=(1,3),regions=MAINLAND,
      eligible=('undergraduate','master','doctor'),prerequisite='major',aliases=['天空盒','游戏叙事性创新设计'],role='amended')


# The provincial rounds are separate choices under one competition.
MATI_NOTICE='https://tuanwei.hbu.edu.cn/upload/files/2026/12/1a60d03e766994ac.pdf'
MATI_PAYMENT='https://jwch.sdsmu.edu.cn/_upload/article/files/ab/8d/7552470a40df8cf23eeaf69e8b01/68557777-7adb-4a30-9c5e-618c193535f5.pdf'
MATI_ENTRY='https://matiji.net/matibei'
MATI_DAYS=('2027-03-07','2027-04-04','2027-05-16')
track('mati-undergrad','码蹄杯 · 全国大学生程序设计大赛','2027 第九届','码蹄杯组委会 · 高校转载原件',
      '软件与工程','本科院校赛道省赛报名缴费','软件 编程 算法 程序设计 数据结构',
      MATI_DAYS[0]+'T13:00:00+08:00','开赛前一小时，以缴费成功为准',
      '本科院校全日制在籍学生可个人参加，报名通知也允许职业院校学生选此赛道。可报一场或多场，每场另计费。可填一名指导老师。另核所在学校的选拔、考点和报销安排。',
      [(MATI_NOTICE,['2027年第九届码蹄杯大赛正式开启报名工作','本科院校全日制在籍学生','初赛(省赛)','决赛(国赛)',
                     '本科院校赛道&青少年挑战赛道提高组:初赛第一场2027年3月7日;初赛第二场2027年4月4日;初赛第三场2027年5月16日',
                     '初赛时间均为14:00-17:00','决赛具体安排另行通知',MATI_ENTRY]),
       (MATI_PAYMENT,['2027年第九届码蹄杯全国大学生程序设计大赛','报名缴费通知','本科院校赛道','也允许职业院校学生',
                      '每场竞赛开赛前一小时','以报名费缴纳成功为准','同一赛道内更换','个人缴费','300元/人/单场竞赛',MATI_ENTRY])],
      ['先做一次 3 小时限时真题，确认学院是否组织和报销，再选场次。比赛为在线判题，可使用 C、C++、Python 或 Java',
       '只在官网办理实名和学籍认证，准备近期正脸照。核对考试方式与场次，选个人或教练缴费，保存报名凭据',
       '开赛前一小时停止报名和换场。提前完成环境试跑，逐题记录耗时及错因，按晋级结果等候国赛安排'],
      '这是现场解题赛。既有项目只能拆成训练题，不能当作品提交。AI 辅助编程另设试行赛道，普通赛道请先查清工具限制。',
      [('student','学籍、院校赛道和报名身份符合要求','先核清在籍状态与适用赛道，不能把本科赛道日期用于职业院校赛道。'),
       ('exam','已在报名页核实场次可选，并了解本校安排与比赛方式','核对官网变化、考点和学校是否提前截止。'),
       ('payment','了解每场 300 元及认证要求，已确认经费和参与方式','先确认费用、实名方式和教练缴费安排。不要在助手内保存身份材料。')],
      starts='2026-12-01T00:00:00+08:00',starts_only=True,level=2,hours=4,team=(1,1),
      eligible=('undergraduate','master','doctor'),regions=MAINLAND,role='sessions',
      fee='收费，每人每场 300 元。是否有学院名额或报销需另核',entry=MATI_ENTRY,
      stages=[('初赛 · 省赛','所选场次 14:00–17:00，3 小时'),('决赛 · 国赛','根据省赛成绩晋级，时间另行通知')],
      aliases=['码蹄杯','在线判题','C语言','编程竞赛','算法竞赛','本科院校赛道'])
TRACKS['mati-undergrad']['notices'][0]['registration'].update(
    sessions=[dict(track=f'本科院校赛道 · 省赛第{i}场',closes_at=day+'T13:00:00+08:00')
              for i,day in enumerate(MATI_DAYS,1)])


NECCS='https://m.saikr.com/neccs/2027'
track('english-neccs','全国大学生英语竞赛 · C 类','2027 第二十九届','全国大学生英语竞赛组织委员会 · 赛氪',
      '外语与综合能力','全国网报上限，校内另核','英文 英语 学习 听力 阅读 翻译',
      '2027-03-15T00:00:00+08:00','平台标至 3 月 15 日，校内另核',
      'C 类面向非英语专业本科生，体育类和艺术类本科生请另核 D 类，不能跨校跨类。各校开通情况、截止和缴费方式可能不同。',
      [(NECCS,['2027年全国大学生英语竞赛','全国大学生英语竞赛组织委员会','2027.03.1523:59','2027.04.1809:00',
               '学校入口','未申请开通网络报名','学校报名截止时间','C类竞赛适用于非英语专业本科生参加',
               'D类竞赛适用于体育类和艺术类本科生','跨学校、跨类别报名,报名及成绩无效'])],
      ['先找本校当届教务通知或报名入口，核对本校开设 C 类、个人资格和实际截止。未开通网报时咨询本校教务部门',
       '按校内流程办报名和缴费。跨校或跨类无效，请保存本校回执，核对准考证与考场',
       '先按真题计时诊断听力、阅读与翻译，按错因安排复练。考场不得用个人学习软件'],
      '学习应用和既有笔记可用于考前训练，现场考试不收项目。校内报名节点请添加至个人计划，不能直接用全国网报上限。',
      [('campus','本校已开设本届 C 类，已核实渠道且校内报名未截止','在本校教务处或本校报名入口核实，不能用其他学校的通知替代。'),
       ('category','在读本科，已确认专业适用 C 类','英语专业看 B 类，体育、艺术类本科和非英语专业高职高专请查 D 类。'),
       ('exam','确认校内缴费、考点和初赛时段能参加','先核对报名须知、考试安排和校历。')],
      regions=MAINLAND,eligible=('bachelor',),only=True,team=(1,1),fee='报名费以本校本届通知为准',
      stages=[('本校报名','校内截止时间另核，可能更早'),('全国初赛','2027-04-18 09:00–11:00'),('决赛','按初赛选拔，另核赛区通知')],
      hours=3,level=1,prerequisite='campus',aliases=['大英赛','NECCS','英语竞赛','大学英语'],role='campus_check')
TRACKS['english-neccs']['notices'][0]['registration']['category_policy']='neccs-c'

# These have a different deadline from the programming exam. Check the subject and timetable together.
BLUE_FEES='https://x-static.lanqiao.cn/upload/202610/courseimg/bba5ad62-84ee-40be-bb68-362924f64470.pdf'
BLUE_VISUAL='https://x-static.lanqiao.cn/upload/202610/courseimg/35054c28-7931-4441-95ea-f2b2ca265352.pdf'
BLUE_MODEL='https://x-static.lanqiao.cn/upload/202610/courseimg/90d2bccf-90d8-4b28-98ca-2ab1c2ccee5a.pdf'
BLUE_PERIOD='视觉艺术设计赛、数字科技创新赛报名及提交作品时间:2026年10月8日10:00-2027年4月26日14:00'
BLUE_START='2026-10-08T10:00:00+08:00'
BLUE_END='2027-04-26T14:00:00+08:00'
BLUE_DEADLINE='报名与交件均截至 2027 年 4 月 26 日 14:00'
BLUE_LEVELS=('undergraduate','master','doctor')
BLUE_TEAM=('team','已确认全日制学籍、同校 1–3 人和队员顺序','报名时须有正式全日制学籍。指定队长，指导老师最多 2 名，获奖后不能改证书排序。')
BLUE_RIGHTS=('original','团队原创、未商用、未授权他人，素材授权齐全','只投一个相应组别。蓝桥杯往届获奖作品及修改版不能用。第三方素材需注明来源并提交合法授权。')
BLUE_TITLES=['正式全日制学籍','本科生和高职高专学生','1-3人组成(不允许跨学校组队)','最多可配备2名指导老师',
             '未被商用、未授权他人使用','蓝桥杯大赛往届获奖作品及其修改版本']

track('lanqiao-visual','蓝桥杯 · 交互与信息可视化设计','第十八届','蓝桥杯大赛组委会','数字艺术与设计',
      '报名及交件','交互 软件 信息可视化 数据可视化 界面 交互设计 UI 视觉设计',BLUE_END,BLUE_DEADLINE,
      '非命题交互设计和信息可视化二选一。同校 1–3 名全日制本专科生或研究生，指导老师最多 2 名。作品须从未商用、未授权他人。提交即包含不可撤销的全球商业使用授权，先读版权条款。',
      [(BLUE_VISUAL,['第十八届蓝桥杯','视觉艺术设计赛竞赛规则',*BLUE_TITLES,
                     '交互设计(UI)非命题','20M,系列作品不得超过6件','信息可视化设计非命题','10M,系列作品不得超过5件',
                     '300DPI','500字以内的设计说明','压缩包上传,大小不超过500M','LOGO水印','部分AI生成',
                     '不可撤销','生产、销售','规范性(10%)','艺术性(30%)','完整性(20%)','创新性(20%)','应用性(20%)']),
       (BLUE_FEES,['第十八届蓝桥杯',BLUE_PERIOD,'交互设计(UI)-非命题300元/作品','信息可视化设计-非命题300元/作品','审核通过且收到报名费'])],
      ['向学院核对校赛或内部截止，在官网选一个非命题方向。先确认全员同意作品授权，再确定队长与排序',
       '准备 A3（297 × 420 mm）300 DPI 的 JPG。交互设计用 RGB 或 CMYK，单张 ≤20 MB、系列 ≤6 件。信息可视化单张 ≤10 MB、系列 ≤5 件',
       '按原文加大赛水印，附 500 字内设计说明、源文件压缩包（≤500 MB）和授权。提前交件并核实审核、缴费到账及回执'],
      '旧项目仅供梳理需求。不要提交已许可他人使用的界面、已商用素材或蓝桥杯往届获奖作品的改版。自制新稿，不出现学校、团队、个人姓名、无关标志、中国地图或世界地图。使用生成工具要说明工具、素材、方法、指令和参数，生成内容须按规定标注。',
      [BLUE_TEAM,BLUE_RIGHTS,('license','已阅读并接受授权范围，确认校内时间和每件 300 元费用','规则第二部分涉及全球、不可撤销的展示、再设计、生产和销售等权利，主办方无须另付费。无法接受就不要交件。')],
      starts=BLUE_START,hours=20,level=2,team=(1,3),regions=MAINLAND,eligible=BLUE_LEVELS,
      fee='每件收费 300 元。报名须审核通过并确认到账',entry='https://design.lanqiao.cn/',
      aliases=['蓝桥杯视觉艺术设计赛','蓝桥杯设计赛','交互设计','信息可视化'],role='organizer',
      stages=[('校赛','参赛院校自行组织，时间另核'),('省赛','2027 年 5–6 月评审'),('全国总决赛','省一等奖入围，2027 年 5–6 月评审')])
RULES['lanqiao-visual'].update(rubric_label='第十八届视觉艺术设计赛 · 非命题交互与信息可视化',
    rubric_url=BLUE_VISUAL,rubric=[
        ('规范性',10,'量一下导出尺寸，逐张检查水印、匿名和素材标注。'),
        ('艺术性',30,'把所有图缩到同一页，检查字体、颜色、构图是否统一，第一眼能否读出主题。'),
        ('完整性',20,'交互稿覆盖开始、操作、异常和结果。信息图标清数据口径、单位、来源和结论。'),
        ('创新性',20,'把原来很难做的步骤和你的设计放在一起，让同学指出新意。'),
        ('应用性',20,'请目标用户在没有讲解的情况下试一次，记录实际能做成什么。')])

track('lanqiao-model','蓝桥杯 · 智能装备数字化建模','第十八届','蓝桥杯大赛组委会','工程与仿真',
      '全国选拔赛报名及交件','MWORKS 多领域仿真 控制算法 液压 机电 系统仿真 智能装备',BLUE_END,BLUE_DEADLINE,
      '全日制本专科生或研究生，同校 1–3 人，指导老师最多 2 名。本科及研究生限大学组，高职高专任选一组。须用 MWORKS 仿真至少三个专业领域的智能装备。',
      [(BLUE_MODEL,['第十八届蓝桥杯','智能装备数字化建模',*BLUE_TITLES,'只能报大学组','MWORKS','不少于3个不同专业领域',
                    '控制算法与多领域物理系统模型','README','ZIP','不大于500MB','仿真分析报告和演示视频',
                    '报名及作品上传时间:2026年10月8日10:00-2027年4月26日14:00',
                    '科学性(25分)','创新性(25分)','规范性(25分)','完整性(25分)']),
       (BLUE_FEES,['第十八届蓝桥杯',BLUE_PERIOD,'智能装备数字化建模免费'])],
      ['先确认组别与校内安排，找熟悉机械、电气和控制的同学。选一个可测量的工程对象，明确输入和结果',
       '用 MWORKS 将控制算法与被控对象联调，保存组件测试样例、算法文件、系统模型、README、仿真分析报告和演示视频',
       '核对仿真与报告，按“作品名称-学校名称-队伍名称”命名 ZIP，总大小 ≤500 MB。上传后检查回执'],
      '只有工程模型、控制算法或实验数据可供参考。普通三维场景和数学建模论文无法代替系统仿真。检查原创和授权限制，另列第三方素材许可。',
      [BLUE_TEAM,BLUE_RIGHTS,('simulation','能交付 MWORKS 仿真，接受宣传展示等无偿使用条款','先验证三个专业领域的联合仿真，核对无偿宣传、展示、传播和出版条款。')],
      starts=BLUE_START,hours=44,level=3,team=(1,3),regions=MAINLAND,eligible=BLUE_LEVELS,entry='https://dasai.lanqiao.cn/',
      fee='本赛项报名免费，差旅自理',aliases=['MWORKS','蓝桥杯数字科技创新赛','智能装备'],role='organizer',
      stages=[('全国总决赛','选拔赛一等奖晋级，需到场演示，另备电脑和汇报材料')])
RULES['lanqiao-model'].update(rubric_label='智能装备数字化建模 · 全国选拔赛，决赛另计',
    rubric_url=BLUE_MODEL,rubric=[
        ('科学性',25,'写明模型假设和参数来源，把结果与实测或已知规律核对。'),
        ('创新性',25,'把原始控制方案和改进方案放在同一工况下测试。'),
        ('规范性',25,'在干净目录复现每个步骤，逐项对照文件名、版本、路径和图表。'),
        ('完整性',25,'从组件测试跑到系统仿真，交叉检查模型、代码、说明、报告和视频。')])
