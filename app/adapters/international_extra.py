"""Official participation evidence for international series monitored by the US worker."""
SONY = 'https://www.worldphoto.org/sony-world-photography-awards'
CA = 'https://www.commarts.com/competitions'
YOUNG = 'https://youngones.org/'
MIT = 'https://cep.mit.edu/'
GALLEN = 'https://symposium.org/initiatives/global-ideas-competition/'

def extra_sources(scope):
    definitions = [
        ('sony_single','global-sony-single','索尼世界摄影大赛单幅影像赛','公众摄影',
         '向各地公众开放，前三张单幅作品免报名费。须是本届规定年份拍摄、符合授权和修图规则的摄影作品。',
         '世界摄影组织',SONY+'/single-image'),
        ('ca_illustration','global-ca-illustration','Communication Arts 国际插画大赛','插画与动画',
         '各个国家和地区的创作者均可参赛。学生组只收课程作业，其他原创作品按对应类别报名。收报名费，须提供英文说明，禁止用文本生成图像参赛。',
         'Communication Arts',CA),
        ('young_ones','global-young-ones','Young Ones 全球学生创意奖','学生创意与设计',
         '全球年满18岁的本科生、符合条件的研究生、作品集课程学生及符合当届时间要求的毕业生。博士生不具资格，相关从业经验须少于两年，不能提交实习作品。收报名费。',
         'The One Club for Creativity',YOUNG+'about-young-ones/'),
        ('mit_cep','global-mit-cep','麻省理工学院气候与能源创业奖','学生气候创业团队',
         '全球高校团队，至少两人，至少半数创始人是在读学生或博士后。须满足本届入学、毕业、融资、学生控制权和适用制裁条款。申请时可未注册企业，领奖需成立实体。',
         'MIT Climate & Energy Prize',MIT+'apply'),
        ('stgallen','global-stgallen-ideas','圣加仑全球创意竞赛','研究生及同等学历',
         '各地正规高校研究生、博士生可申请，普通本科生不具资格。所读年级确实等同研究生阶段且持学校书面证明者可依例外申请。另有出生年份要求，须以英语独立提交。',
         'St. Gallen Symposium',GALLEN),
    ]
    return {key:(ident,name,scope('international','国际 · '+label,conditions,publisher+' · 参赛规则',
                                  url,'面向全球征集','global',(True,True,True)))
            for key,ident,name,label,conditions,publisher,url in definitions}
