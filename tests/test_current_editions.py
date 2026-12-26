"""All documents in these tests are synthetic. Real account actions are never exercised."""
from support import *
from core.tracks import EVIDENCE, DATA_GD, DATA_ENTRY, COSMO
from adapters.track_watch import reviewed
from service import registry


def work(name,kind,labels,summary='独立练习',rights='unknown'):
    return project(dict(name=name,kind=kind,summary=summary,tags=labels,rights=rights))


def live(key,at=NOW):
    entry=copy.deepcopy(TRACKS[key])
    n=entry['notices'][0]
    n['registration']['verified_at']=at.isoformat()
    n['collection_status']='ok'
    return entry


class Pages:
    def __init__(self,key):
        self.pages={url:'<main><h1>公开说明</h1><p>'+('测试材料，附时间与说明。'*20)+'。'.join(parts)+'</p></main>'
                       for url,parts in EVIDENCE[key]}
        if key=='data-gd':self.pages[DATA_GD]+='<a href="'+DATA_ENTRY+'">报名</a>'
        if key=='english-neccs':
            url=EVIDENCE[key][0][0]
            self.pages[url]='2027年全国大学生英语竞赛 主办单位 '+self.pages[url]+' 全国大学生英语竞赛组委会办公室'
        self.parts={}
        self.stats=dict(requests=0,cached=0,bytes=0)
        self.start=time.monotonic()

    def fetch(self,url):
        doc=((url,b'%PDF-'+self.pages[url].encode(),'application/pdf') if url.endswith('.pdf') else
             (url,self.pages[url].encode(),'text/html'))
        self.stats['requests']+=1
        self.parts[checked_url(url)]=doc
        return doc


class Editions(unittest.TestCase):
    def test_unverified_copies_cannot_register(self):
        for key,e in TRACKS.items():
            with self.subTest(event=key):self.assertFalse(decision(e,profile(),NOW)['official'])

    def test_every_page_requires_its_anchors(self):
        for key,pages in EVIDENCE.items():
            with self.subTest(event=key):
                reader=Pages(key)
                result=reviewed(key,reader.fetch,lambda raw:raw[5:].decode())
                self.assertTrue(result['registration']['evidence_urls'])
                self.assertEqual(reader.stats['requests'],len(pages))
                for url,tokens in pages:
                    prior=reader.pages[url]
                    reader.pages[url]='<main>'+'占位正文'*155+'</main>'
                    with self.assertRaises(ValueError):reviewed(key,reader.fetch,lambda raw:raw[5:].decode())
                    reader.pages[url]=prior
                self.assertFalse(TRACKS[key]['notices'][0]['registration']['verified_at'])

    def test_neccs_organizer_requires_campus_check(self):
        e=live('english-neccs')
        d=decision(e,profile(),NOW)
        self.assertEqual(d['state'],'missing')
        self.assertFalse(d['official'])
        self.assertIn('本校',d['why'])
        for major in ['英语','商务英语','体育教育','音乐学']:
            self.assertEqual(decision(e,profile(major=major),NOW)['state'],'ineligible')
        self.assertEqual(decision(e,profile(level='专科'),NOW)['state'],'ineligible')
        self.assertEqual(assign('关于 2027 年全国大学生英语竞赛的报名通知'),'english-neccs')
        self.assertNotEqual(assign('关于 2026 年全国大学生英语竞赛的报名通知'),'english-neccs')

    def test_future_refunds_do_not_mean_closed(self):
        reader=Pages('english-neccs')
        page=next(iter(reader.pages))
        reader.pages[page]=reader.pages[page].replace('主办单位','主办单位 报名结束后退费通道将永久关闭')
        self.assertTrue(reviewed('english-neccs',reader.fetch))
        reader.pages[page]=reader.pages[page].replace('主办单位','主办单位 报名已经结束')
        with self.assertRaises(ValueError):reviewed('english-neccs',reader.fetch)

    def test_practice_does_not_become_a_contest_product(self):
        sample=[work('校园学习小程序练习','practice','软件 学习 教育 英语 听力 编程 数据结构','练习时拆解英语听力训练和算法题')]
        for key in ('global-cosmo','guide-14','global-swift'):
            self.assertEqual(match_projects(sample,['软件','学习'],{},key),[])
        for key in ('mati-undergrad','english-neccs'):
            self.assertEqual(match_projects(sample,TRACKS[key]['notices'][0]['knowledge'],{},key)[0]['mode'],'仅供训练')

    def test_stop_even_with_old_deadline_present(self):
        for notice in ['本次活动取消','报名已经关闭','暂停征稿','Applications are closed','Deadline has been extended']:
            p=Pages('air-photo')
            u=next(iter(p.pages))
            p.pages[u]=p.pages[u].replace('<main>','<main>'+notice)
            with self.assertRaises(ValueError):reviewed('air-photo',p.fetch)

    def test_edition_conflicts(self):
        p=Pages('cdec-silk')
        u=EVIDENCE['cdec-silk'][1][0]
        p.pages[u]=p.pages[u].replace('</p>','截稿日期调整为2027年1月6日17:00</p>')
        with self.assertRaises(ValueError):reviewed('cdec-silk',p.fetch)

    def test_downgrade_and_redirect(self):
        p=Pages('air-photo')
        for bad in ['https://other.org/','http://www.icspa.org.cn/']:
            with self.assertRaises(ValueError):
                reviewed('air-photo',lambda u:(bad,*p.fetch(u)[1:]))

    def test_local_time_and_exclusive_cutoff(self):
        for key,deadline in [('air-photo','2027-01-16 00:00'),('air-expo','2027-03-01 00:00'),
                             ('global-cosmo','2027-01-19 06:00'),('global-sony-series','2027-01-13 00:00'),
                             ('global-swift','2027-03-01 15:59'),('cdec-silk','2027-01-05 17:00')]:
            now=datetime.fromisoformat(deadline).replace(tzinfo=CHINA)
            just_before=now-timedelta(seconds=2)
            e=live(key,just_before)
            with self.subTest(event=key):
                d=decision(e,profile(),just_before)
                self.assertTrue(d['available'])
                self.assertTrue(d['deadline'].startswith(deadline))
                self.assertEqual(decision(e,profile(),now)['state'],'closed')

    def test_future_and_expired_check(self):
        self.assertEqual(decision(live('global-swift'),profile(),NOW)['state'],'upcoming')
        for shift in [-31,1]:
            self.assertEqual(decision(live('photo-youth',NOW+timedelta(hours=shift)),profile(),NOW)['state'],'review')

    def test_regional_and_team_bounds(self):
        e=live('data-gd')
        self.assertEqual(decision(e,profile(),NOW,team=2)['state'],'ineligible')
        self.assertTrue(decision(e,profile(),NOW,team=3)['available'])
        self.assertFalse(decision(e,profile(school='national',school_name=''),NOW)['available'])
        self.assertFalse(decision(e,profile(school_region='hk'),NOW)['available'])
        day=datetime(2026,12,31,8,tzinfo=CHINA)
        d=decision(live('data-gd',day),profile(),day)
        self.assertEqual(d['state'],'today')
        self.assertFalse(d['official'])
        self.assertNotIn('23:59',d['deadline'])

    def test_company_and_major_questions_are_mandatory(self):
        for k in ['global-imagine-student','cdec-sky']:
            d=decision(live(k),profile(),NOW)
            self.assertEqual(d['state'],'missing')
            self.assertFalse(d['official'])
            self.assertTrue(d['check']['rows'])

    def test_photo_theme_not_project_keywords(self):
        photos=[work('展场编队','photo','摄影 珠海航展 原片'),work('江边','photo','摄影 风景'),
                work('图库管理','software','航空 摄影 航展 照片 软件'),work('拍鸟','photo','摄影 纪实','介绍航空摄影时提及此图')]
        for key in ('air-expo','air-photo'):
            d=decision(live(key),profile(),NOW,projects=photos)
            self.assertEqual([x['name'] for x in d['projects']],['展场编队'])

    def test_geography_and_series(self):
        cases=[work('航展外拍','photo','摄影 国外航展'),work('动物组图','photo','摄影 组图 纪实'),work('视频截帧','design','摄影 影像')]
        self.assertEqual(decision(live('air-expo'),profile(),NOW,projects=cases)['projects'],[])
        self.assertEqual([p['name'] for p in decision(live('global-sony-series'),profile(),NOW,projects=cases)['projects']],['动物组图'])

    def test_no_cross_media(self):
        old=[work('校园宣传','design','宣传 视频 摄影 视觉'),work('课程设计','software','软件 系统 课程设计')]
        self.assertEqual(calldecision('guide-13',projects=old)['projects'],[])
        self.assertEqual(calldecision('global-ca-illustration',projects=old)['projects'],[])
        self.assertEqual(decision(live('global-ca-design'),profile(),NOW,projects=old)['projects'],[])

    def test_single_exposure_reuse(self):
        old=[work('展览照片','photo','摄影 原片','曾在同年参展','entered'),
             work('无底片','photo','摄影','仅有合成图'),work('往年照片','photo','摄影','2023年拍摄')]
        d=calldecision('global-sony-single',projects=old)
        self.assertEqual(len(d['projects']),1)
        self.assertIn('原授权',d['projects'][0]['limit'])

    def test_new_work_cannot_be_submitted_directly(self):
        p=work('社团报名工具','software','软件 校园 交互','学生开发的校园项目','own')
        for k in ('global-cosmo','global-swift'):
            d=decision(live(k),profile(),NOW,projects=[p])
            self.assertEqual(d['projects'][0]['mode'],'仅借鉴')

    def test_data_study_not_generic_code(self):
        tasks=[work('公共信息质量研究','research','数据分析 数据质量 统计'),
               work('记事本','software','软件'),work('摄影笔记','photo','数据分析 摄影')]
        d=decision(live('data-gd'),profile(),NOW,projects=tasks)
        self.assertEqual([x['name'] for x in d['projects']],['公共信息质量研究'])
        self.assertEqual(d['projects'][0]['mode'],'自拟题素材')


class Discovery(unittest.TestCase):
    def test_new_archives_require_opt_in_for_ai(self):
        self.assertFalse(DEFAULTS['ai']['enabled'])
        self.assertEqual(DEFAULTS['profile']['major'],'')
    def test_dont_take_deadline_as_publication_date(self):
        from intake import document,release_day,listing_day
        self.assertEqual(release_day("投稿截止日期调整为 2027年1月5日17:00"),'')
        self.assertEqual(release_day("发布日期：2026年11月1日，欢迎报名"),'2026-11-01')
        self.assertEqual(listing_day('延期公告 12-17 2026'),'2026-12-17')
        self.assertEqual(listing_day('02-30 2026 举办竞赛通知'),'')
        webpage='<article><time datetime="2026-05-02">截止日期</time>2026年5月2日。'+'活动方案以章程为准。'*15+'</article>'
        self.assertEqual(document(webpage.encode(),'text/html')[2],'')
    def test_host_news_not_participant_calls(self):
        for title in ('关于征集第十五届软件设计大赛赛题原型的通知','邀请征集合作伙伴的通知','关于举办算法应用赛总决赛的通知','关于参赛报名按赛区统计'):
            self.assertEqual(classify(title),'news')
        self.assertEqual(classify('全国大赛总决赛公开报名入口'),'call')
        self.assertEqual(classify('总决赛延期通知'),'change')
    def test_nav_checkbox(self):
        page=soup_of('<input id="nav" value="ignore"><main>学生赛</main></input>'.encode())
        self.assertIn('学生赛',page.get_text())
        self.assertNotIn('ignore',str(page))

    def test_cards_and_dates(self):
        day=(clock().date()+timedelta(days=20)).isoformat()
        raw=f"""<div><a href="/activity/nature"><img alt="自然生态纪实摄影展"></a>
            <div class="imgbox022_time">征稿截止时间 {day}</div></div>
            <div><a href="/activity/past"><img alt="另一个过期的摄影展"></a><div class="imgbox02_time">征稿已截止</div></div>"""
        rows=link_rows(raw.encode(),'https://zg.cpanet.cn/',{'event':''})
        self.assertEqual(len(rows),1)
        self.assertEqual((rows[0]['kind'],rows[0]['fresh'],rows[0]['published']),('call',True,''))
        self.assertEqual(rows[0]['event'],'')

    def test_one_safe_directory(self):
        page=soup_of('<a href="https://other.org/">大赛通知</a><a href="/logout">竞赛公告</a><a href="/index/notice">通知公告</a>'.encode())
        self.assertEqual(section_url(page,'https://school.edu.cn/'),'https://school.edu.cn/index/notice')

    def test_dynamic_page(self):
        src={'kind':'index','url':'https://school.edu.cn/','event':'','origin':'builtin'}
        reader=Mock()
        reader.fetch.return_value=(src['url'],b'<div id="app"></div><script src="main.js"></script>','text/html')
        with self.assertRaises(FetchError) as ctx:interpret_page(reader,src)
        self.assertEqual(ctx.exception.kind,'dynamic')

    def test_distinct_tracks_and_ambiguous_words(self):
        self.assertEqual(assign('关于组织参加挑战杯中国大学生创业计划竞赛的通知'),'guide-23')
        self.assertEqual(assign('挑战杯全国大学生课外学术科技作品竞赛校内选拔'),'guide-22')
        self.assertNotEqual(assign('某地航展作品征集'),'air-expo')
        self.assertNotEqual(assign('索尼高校新生短片征集'),'global-sony-single')

    def test_non_entry_signals(self):
        for text in ['赛道开通征集及招标说明','第八届机器人竞赛赛题征集通知','全国总决赛参赛手册']:
            self.assertEqual(classify(text),'news')
        url='https://a.edu.cn/page'
        reader=Mock()
        reader.fetch.return_value=(url,('<main>'+'比赛公告。'*20+'赛题详情敬请期待</main>').encode(),'text/html')
        r=read_article(reader,{'name':'公告'},{'url':url,'title':'邀你参赛','kind':'call'})
        self.assertEqual(r['kind'],'news')


class Recovery(Storage):
    def source(self,ident):
        with self.s.db() as c:return dict(c.execute('select * from sources where id=?',(ident,)).fetchone())

    def test_region_change_requires_new_answers(self):
        with self.s.db(True) as c:
            key='cdec-sky'
            c.execute('insert into verified values(?,?,?)',(key,compact(live(key)['notices'][0]),stamp()))
        self.agree(key)
        self.assertEqual(self.details(key)['decision']['state'],'open')
        with self.s.db(True) as c:put(c,'profile',profile(major='其他专业'))
        d=self.details(key)['decision']
        self.assertEqual(d['state'],'missing')
        self.assertTrue(d['check']['expired'])

    def test_coverage_respects_pause_and_backoff(self):
        with self.s.db(True) as c:
            c.execute("update sources set next_at=?,last_at=0",(stamp()+30000,))
            c.execute("update sources set enabled=0 where id='check-air-photo'")
            c.execute("update sources set cool_until=? where id='check-air-expo'",(stamp()+1800,))
            perf=get(c,'performance')
            put(c,'performance',dict(perf,auto=False))
        with self.assertRaises(ValueError):self.op('source',op='coverage')
        with self.s.db(True) as c:put(c,'performance',dict(perf,auto=True))
        self.assertGreater(self.op('source',op='coverage')['count'],2)
        self.assertEqual(self.op('source',op='coverage')['count'],0)
        self.assertGreater(self.source('check-air-photo')['next_at'],stamp())
        self.assertGreater(self.source('check-air-expo')['next_at'],stamp())
        with self.s.db() as c:self.assertEqual(c.execute('select count(*) from jobs').fetchone()[0],0)

    def test_migrate_address_denial_only(self):
        key='list-yiri-dir-6'
        old=self.source(key)['url'].replace('https://','http://')
        for reason,keep in [('网站公开抓取规则不允许读取此页',True),('目标地址不属于允许的公开网络，已停止访问',False)]:
            with self.s.db(True) as c:
                c.execute("update sources set url=?,status='blocked',detail=?,cool_until=?,last_at=? where id=?",
                          (old,reason,stamp()+5000,stamp(),key))
            self.s.initialize()
            r=self.source(key)
            self.assertTrue(r['url'].startswith('https://'))
            self.assertEqual(bool(r['cool_until']),keep)
            self.assertEqual(bool(r['last_at']),keep)

    def test_secondary_revision_triggers_review(self):
        key='global-cosmo'
        source=self.source('check-'+key)
        src=Pages(key)
        with patch('intake.clock',lambda t=None:NOW):
            self.assertEqual(process_source(self.s,source,src)['status'],'verified')
            self.assertTrue(self.details(key)['decision']['available'])
            self.plan(event=key)
            support=EVIDENCE[key][1][0]
            src.pages[support]=src.pages[support].replace('</p>','评分标准发生变化，需新的评分记录。</p>')
            process_source(self.s,source,src)
            self.assertEqual(self.details(key)['decision']['state'],'review')
            self.assertTrue(self.details(key)['decision']['pending'])
            with self.s.db() as c:
                self.assertGreater(c.execute("select count(*) from notifications where kind='article'").fetchone()[0],0)

    def test_explicit_withdrawal_stops_route(self):
        key='air-photo'
        src=Pages(key)
        s=self.source('check-'+key)
        with patch('intake.clock',lambda t=None:NOW):
            self.assertEqual(process_source(self.s,s,src)['status'],'verified')
            self.assertTrue(self.details(key)['decision']['available'])
            u=EVIDENCE[key][0][0]
            src.pages[u]=src.pages[u].replace('<main>','<main>终止比赛')
            self.assertEqual(process_source(self.s,s,src)['status'],'review')
            d=self.details(key)['decision']
            self.assertFalse(d['official'])
            self.assertIn('暂停',d['why'])

class Sessions(Storage):
    key='mati-undergrad'

    def setUp(self):
        super().setUp()
        self.seed(NOW)

    def seed(self,now):
        with self.s.db(True) as c:
            row=live(self.key,now)['notices'][0]
            c.execute('INSERT OR REPLACE INTO verified VALUES(?,?,?)',(self.key,compact(row),int(now.timestamp())))
            changed(c)

    def choose(self,n,d=None,version=None):
        d=d or self.board().focused(self.key)
        return self.op('check',event=self.key,op='session',previous=d['track'],edition=d['edition'],
                       track=d['sessions'][n]['track'],version=version)

    def test_nearest_session_is_one_result(self):
        b=self.board()
        d=b.focused(self.key)
        self.assertEqual(sum(x['key']==self.key for x in b.items),1)
        self.assertEqual(len(d['sessions']),3)
        self.assertIn('2027-03-07 13:00',d['deadline'])
        self.assertEqual(d['state'],'conditional')
        self.choose(1)
        self.assertIn('04-04 13:00',self.board().focused(self.key)['deadline'])
        with self.assertRaises(Conflict):self.choose(2,d)

    def test_passed_session_keeps_plan_but_unplanned_advances(self):
        after=datetime(2027,3,7,13,0,tzinfo=CHINA)
        self.plan(event=self.key)
        self.seed(after)
        with self.s.db() as c:
            saved=Board(c,after).focused(self.key)
            self.assertEqual(saved['state'],'closed')
            self.assertIn('第1场',saved['track'])
        with self.s.db(True) as c:c.execute('delete from plans')
        with self.s.db() as c:
            advanced=Board(c,after).focused(self.key)
            self.assertIn('第2场',advanced['track'])
            self.assertEqual(advanced['state'],'conditional')
            self.assertTrue(advanced['sessions'][0]['closed'])

    def test_changed_session_requires_recheck(self):
        d=self.board().focused(self.key)
        self.op('check',event=self.key,token=d['check']['token'],answers={x['key']:'yes' for x in d['check']['rows']})
        self.assertEqual(self.board().focused(self.key)['state'],'open')
        self.plan(event=self.key)
        with self.assertRaises(Conflict):self.choose(1)
        self.choose(1,version=1)
        b=self.board()
        self.assertEqual(b.focused(self.key)['state'],'conditional')
        self.assertTrue(b.plan_map[self.key]['changes'])
        self.assertIn('03-07',b.plan_map[self.key]['plan']['baseline']['due'])

    def test_material_not_software_submission(self):
        d=self.board().focused(self.key)
        apps=[work('校园笔记','software','软件'),work('结构训练','software','软件 编程 数据结构')]
        chosen=match_projects(apps,d['tags'],d['rule'],self.key)
        self.assertEqual([x['mode'] for x in chosen],['仅供训练'])
        self.assertEqual(chosen[0]['name'],'结构训练')

    def test_pdf_required(self):
        reader=Pages(self.key)
        with self.assertRaises(ValueError):
            reviewed(self.key,lambda u:(u,b'<main>login</main>','text/html'),lambda b:b.decode())
        self.assertTrue(reviewed(self.key,reader.fetch,lambda b:b[5:].decode())['registration']['sessions'])


class LastDay(Storage):
    def test_midnight_and_unknown_clock_differ(self):
        from core.studio_plan import final_day, deadline_label
        end=datetime(2027,1,16,0,0,tzinfo=CHINA)
        self.assertEqual(final_day(end),date(2027,1,15))
        self.assertEqual(final_day(end,True),date(2027,1,16))
        self.assertEqual(final_day(end+timedelta(seconds=1)),date(2027,1,16))
        for key,label in [('air-photo','2027-01-15 24:00'),('air-expo','2027-02-28 24:00')]:
            d=decision(live(key),profile(),NOW)
            self.assertTrue(deadline_label(d).startswith(label))
            self.assertIn('00:00',d['deadline'])
        self.assertNotIn('24:00',deadline_label(decision(live('data-gd'),profile(),NOW)))

    def test_tasks_by_submission_type(self):
        from core.studio_plan import tasks_for
        for key,expected in [('air-photo','原片'),('global-cosmo','演示'),('mati-undergrad','报考'),('data-gd','报名并留证')]:
            d=decision(live(key),profile(),NOW)
            tasks=tasks_for(d,int(NOW.timestamp()),NOW)
            self.assertEqual(len(tasks),6)
            self.assertIn(expected,'；'.join(t['name'] for t in tasks))
            self.assertEqual([t['key'] for t in tasks],['check','team','form','work','test','submit'])
