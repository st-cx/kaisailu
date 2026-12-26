from support import *
import portfolio,supervisor
from core.schedule import allotted,daily_window,room,admission,week
from core.studio_plan import tasks_for

class Windows(unittest.TestCase):
    def setUp(self):self.weekend=profile(hours=6,weekdays=[5,6],study_time='18:00',busy_until='2027-01-01')
    def to(self,raw,only=False):return allotted(self.weekend,NOW,datetime.fromisoformat(raw).replace(tzinfo=CHINA),only)
    def test_preview_separates_free_time_from_allocations(self):
        prefs=profile(hours=6,weekdays=[5,6],study_time='18:00')
        self.assertIsNone(week(prefs,[],NOW))
        w=week(prefs,[],NOW,include_empty=True)
        self.assertEqual([d['available'] for d in w['days']],[180,180,0,0,0,0,0])
        self.assertEqual((w['total'],w['allocated'],w['demand']),(360,0,0))
        self.assertTrue(all(not d['sessions'] for d in w['days']))
    def test_no_invented_free_time(self):
        self.assertIsNone(week(profile(hours=0),[],NOW,include_empty=True))
        self.assertEqual(week(self.weekend,[],NOW,include_empty=True)['total'],0)
    def test_finals_week(self):self.assertEqual(self.to('2027-01-01T23:59'),0)
    def test_before_time_window(self):self.assertEqual(self.to('2027-01-02T17:59'),0)
    def test_only_time_before_day(self):self.assertEqual(self.to('2027-01-02T23:59',True),0)
    def test_partial_slot(self):self.assertEqual(self.to('2027-01-02T18:45'),45)
    def test_weekend_capacity(self):self.assertEqual(self.to('2027-01-03T23:59'),360)
    def test_large_windows_with_daily_reference(self):
        for mask in ([0],[5,6],[2,4,6],list(range(7))):
            p=dict(self.weekend,hours=3,weekdays=mask)
            for n in (8,10,13,17,20,30,58,366,729):
                when=NOW+timedelta(days=n,hours=7,minutes=40)
                expect=sum(room(daily_window(p,NOW.date()+timedelta(days=i),NOW),when) for i in range(n+1))
                self.assertEqual(allotted(p,NOW,when,False),expect)
    def test_time_cannot_overflow(self):
        with self.assertRaises(ValueError):profile_from(dict(self.weekend,study_time='23:30'))
        with self.assertRaises(ValueError):profile_from(dict(self.weekend,study_time='24:00'))
        with self.assertRaises(ValueError):profile_from(dict(self.weekend,weekdays=[-1]))
    def test_legacy_profile_is_flexible(self):
        original=profile(hours=7);original.pop('weekdays',None);original.pop('study_time',None)
        self.assertEqual(allotted(original,NOW,NOW+timedelta(days=7),False),420)
    def test_higher_cost_adjusts_rank(self):
        candidate=dict(active_plan=False,open=True,due=(NOW+timedelta(days=8)).isoformat(),only=False,score=67,reasons=[],work={'need':5})
        reserved=[dict(end=NOW+timedelta(days=4),minutes=500)]
        admission(candidate,profile(hours=7),reserved,NOW)
        self.assertLess(candidate['score'],67)
        self.assertIn('共享',candidate['reasons'][0])
    def test_discovery_never_opens_eligibility(self):
        d=dict(active_plan=False,open=False,score=42,reasons=[])
        admission(d,profile(),[{}],NOW)
        self.assertEqual(d['score'],42)

class WeekPlans(Storage):
    def test_dashboard_only_previews_an_empty_week(self):
        self.op('settings',name='profile',value=profile(hours=6,weekdays=[5,6],study_time='18:00'))
        b=self.board().dashboard()
        self.assertEqual(b['free_week']['total'],360)
        self.assertIsNone(b['week'])
        self.assertFalse(b['plans'])
        self.plan(event='guide-20')
        b=self.board().dashboard()
        self.assertIsNone(b['free_week'])
        self.assertTrue(b['week']['days'][0]['sessions'][0]['first_task'])
    def test_plan_time_only_once(self):
        self.op('settings',name='profile',value=profile(hours=6,weekdays=[5,6],study_time='18:00'))
        self.plan(event='guide-14');self.plan(event='guide-20')
        result=self.board().week
        self.assertEqual(result['total'],360)
        self.assertLessEqual(result['allocated'],360)
        self.assertTrue(all(d['used']<=d['available'] for d in result['days']))
        self.assertEqual(result['days'][0]['sessions'][0]['event'],'guide-20')
        self.assertEqual(result['days'][0]['sessions'][0]['start'],'18:00')
    def test_tasks_share_days_and_keep_manual_dates(self):
        self.op('settings',name='profile',value=profile(hours=6,weekdays=[5,6],study_time='18:00',busy_until='2027-01-01'))
        self.plan()
        self.plan('task',name='和老师确认进度',date='2027-01-06',clock='16:00',phase=False)
        tasks=self.details()['plan']['tasks']
        self.assertTrue(all(date.fromisoformat(t['date']).weekday()>=5 and t['date']>='2027-01-02' for t in tasks[:-1]))
        self.assertEqual(tasks[-1]['date'],'2027-01-06')
    def test_no_automatic_dates_in_finals(self):
        self.op('settings',name='profile',value=profile(busy_until='2027-02-01'))
        self.plan()
        self.assertTrue(all(not t['date'] for t in self.details()['plan']['tasks']))
    def test_review_plan_releases_hours(self):
        self.plan()
        self.assertIsNotNone(self.board().week)
        self.attach('最新变更。所有同学需要在校内报名时提供本人签字确认，截止时间另行通知。')
        self.assertIsNone(self.board().week)
    def test_after_clock_conflict(self):
        self.plan();self.plan('task',name='太晚',date='2027-01-15',clock='22:00',phase=False)
        task=self.details()['plan']['tasks'][-1]
        self.assertTrue(task['conflict'])
        self.assertNotIn('太晚'.encode(),export_calendar(self.board().plans,NOW))
    def test_ongoing_stages_not_late(self):
        self.plan();self.plan('task',name='校赛答辩',date='2027-01-26',clock='14:00',phase=True,group='答辩')
        self.assertFalse(self.details()['plan']['tasks'][-1]['conflict'])
    def test_one_fixed_day_with_no_time(self):
        self.op('settings',name='profile',value=profile(hours=0))
        self.plan()
        self.assertIsNone(self.board().week)
    def test_unverified_team_says_missing(self):
        r=self.attach('校园软件应用赛选拔通知，报名学生每队需要3到5人，提交演示视频与作品授权书。',event='')
        self.confirm(r,minimum=3,maximum=5,day='2027-01-03')
        d=self.details(r['event'])
        self.assertNotIn('可按个人核对结果排期',d['answers']['eligibility'])
        self.assertFalse(d['decision']['personal_ready'])
        self.assertTrue(any('作品授权书' in x for x in d['decision']['materials']))

class ProjectTips(Storage):
    def setUp(self):
        super().setUp()
        self.p=self.root/'idx.json'
        rows=[dict(name='原创校园摄影集',category='photos',purpose='摄影作品和原片，记录校园风景与学生生活。',status='已定位使用入口',file_count=5),
              dict(name='账号密码管理',purpose='制作摄影作品合集和照片',status='已定位使用入口',file_count=2),
              dict(name='只有想法未落地',purpose='整理照片和原片',status='聊天记录，未定位本地成品',file_count=0)]
        self.p.write_text('{"projects":'+compact(rows)+',"records":[',encoding='utf8')
        with self.s.db(True) as c:put(c,'project_index',str(self.p))
    def tearDown(self):
        self.p.unlink(missing_ok=True)
        super().tearDown()
    def test_reads_only_array(self):
        rows=portfolio.index_rows(self.p)
        self.assertEqual(len(rows),3)
        self.assertNotIn('records',rows[0])
    def test_full_does_not_auto_import(self):
        portfolio.discover(self.s)
        with self.s.db() as c:
            self.assertEqual([x['name'] for x in portfolio.shortlist(c)],['原创校园摄影集'])
            self.assertEqual(portfolio.all_projects(c),[])
        self.assertTrue(portfolio.discover(self.s)['cached'])
    def test_toggle_off_suppresses_processing(self):
        self.op('project',op='watch',enabled=False)
        with patch('portfolio.index_rows',side_effect=AssertionError):self.assertTrue(portfolio.discover(self.s)['skipped'])
        self.assertFalse(self.board().index['auto'])
    def test_tips_cleared_by_preference(self):
        portfolio.discover(self.s)
        self.op('project',op='watch',enabled=False)
        with self.s.db() as c:self.assertEqual(get(c,'project_tips'),[])
    def test_metadata_job_dedup(self):
        supervisor.maintenance(self.s);supervisor.maintenance(self.s)
        with self.s.db() as c:self.assertEqual(c.execute("SELECT count(*) FROM jobs WHERE kind='discover'").fetchone()[0],1)
    def test_duplicates(self):
        self.assertTrue(portfolio.same_work('Java 宿舍维修申请系统 · 课程设计',['宿舍维修申请系统']))
    def test_short_title_and_caption(self):
        self.assertTrue(portfolio.same_work('星相册 · 外拍作品',['星相册']))
        self.assertTrue(portfolio.same_work('C 语言练习册 · 第一册',['C语言练习册 · 基础']))
        self.assertFalse(portfolio.same_work('星相册实验室',['星相册']))
    def test_require_photo_artifact_for_every_photo_track(self):
        for key in portfolio.PHOTO_TRACKS:
            for name in ('镜头卡牌网页','航空摄影拍摄计划','摄影机会预测平台','单反相机设置'):
                self.assertFalse(portfolio.suitable({'kind':'photo','name':name,'summary':'学习摄影，飞机与野生动物专题'},key))
            self.assertTrue(portfolio.suitable({'kind':'photo','name':'航空摄影','summary':'保留 10 张 NEF 与成片'},key))
    def test_exercise_and_plan_are_not_student_apps(self):
        for key in ('global-cosmo','global-swift'):
            self.assertFalse(portfolio.suitable({'kind':'software','name':'系统接续','summary':'项目整合和备赛资料包'},key))
    def test_reject_generic_course(self):
        self.assertFalse(portfolio.suitable({'kind':'research','name':'数学分析','summary':'普通数学课件'},'guide-6'))
    def test_software_not_photo(self):
        self.assertFalse(portfolio.suitable({'kind':'software','name':'照片整理','summary':'整理原片'},'global-sony-single'))
