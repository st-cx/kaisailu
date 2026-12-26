from support import *
import intake,worker,intelligence
from leads import timing,fit
from supervisor import Manager
from transport import FetchError,Paused
from service import App,registry

TEXT='学校作品竞赛通知。面向大一至大三本科生，提交本人作品与说明文档。校内报名截止时间为2027年1月5日18:00。'

class CampusText(unittest.TestCase):
    def test_cms_form(self):
        html='<meta charset="utf-8"><title>校赛报名</title><form name="_newscontent_fromname"><input value="IGNORE_THIS"><div id="vsb_content"><p>各学院：</p><p><span>校内报</span><span>名截止</span></p><p>'+TEXT+'</p><p>'+TEXT+'</p></div></form><footer>旧校历</footer>'
        title,b,_=intake.document(html.encode(),'text/html')
        self.assertIn('校内报名截止',b)
        self.assertNotIn('IGNORE_THIS',b)
        self.assertNotIn('旧校历',b)
    def test_nav_only(self):
        html='<title>大赛通知</title><body>'+''.join('<a href="#">'+label+'</a>' for label in ['首页','联系我们','教务处','最新通知','信息查询','赛事公告','高等教育','课程实践']*8)+'</body>'
        with self.assertRaises(FetchError):intake.document(html.encode(),'text/html')
    def test_image_only(self):
        with self.assertRaisesRegex(FetchError,'图片或附件'):intake.document(b'<article><img src="notice.png"></article>','text/html')
    def test_standard_login_trim(self):
        raw='<body><form><p>'+TEXT*5+'</p><input type="password"></form></body>'
        with self.assertRaises(FetchError):intake.document(raw.encode(),'text/html')
    def test_recent_past(self):
        self.assertEqual(timing('关于举办科技竞赛的通知','12月16日00:00至12月16日23:59开放答题。12月18日开放成绩查询。','2026-12-11',NOW),'past')
    def test_next_year(self):
        self.assertEqual(timing('报名通知','报名截止至1月3日。','2026-12-18',NOW),'dated')
    def test_open_ended(self):
        self.assertEqual(timing('延期调整','原报名截止日期为2026年12月23日，具体时间另行通知。','2026-12-23',NOW),'unknown')
    def test_not_every_date(self):
        self.assertEqual(timing('新比赛通知','2026年12月21日公布。今年主题是软件工程。','2026-12-21',NOW),'unknown')
    def test_hidden_links(self):
        html='<body><div hidden>'+TEXT*3+'</div></body>'
        with self.assertRaises(FetchError):intake.document(html.encode(),'text/html')

class DailyUsage(Storage):
    def setUp(self):
        super().setUp()
        with self.s.db(True) as c:
            put(c,'profile',dict(get(c,'profile'),school='wyu',school_name='五邑大学',major='软件工程'))
            self.src=dict(c.execute("SELECT * FROM sources WHERE id='wyu-0'").fetchone())
        self.notice=dict(event='',title='软件工程竞赛报名通知',kind='call',fresh=True,url='https://example.org/x',published='2026-12-24')
    def add(self,body='',**updates):
        with self.s.db(True) as c:
            return intake.ingest(c,self.src,dict(self.notice,content=body,**updates),at=int(NOW.timestamp()))[0]
    def test_lead_cannot_grant_eligibility(self):
        k=self.add(TEXT)
        self.assertEqual(self.board().leads[0]['id'],k)
        self.assertTrue(self.board().leads[0]['read'])
        self.assertNotIn(k,self.board().rows)
    def test_remove_stale_call(self):
        k=self.add('报名截止时间为2026年12月20日。'+('此处为过期通知。'*4))
        self.assertEqual(self.board().leads,[])
        with self.s.db() as c:self.assertFalse(c.execute('SELECT 1 FROM notifications WHERE active=1').fetchone())
    def test_wait_for_body(self):
        k=self.add()
        with self.s.db() as c:self.assertFalse(c.execute('SELECT 1 FROM notifications').fetchone())
        self.add(TEXT)
        self.add(TEXT)
        with self.s.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM notifications WHERE active=1').fetchone()[0],1)
    def test_disappear_when_read(self):
        k=self.add(TEXT)
        self.op('article',op='review',id=k,digest=self.article(k)['digest'])
        self.assertEqual(self.board().leads,[])
    def test_other_school(self):
        with self.s.db(True) as c:put(c,'profile',dict(DEFAULTS['profile']))
        self.add(TEXT)
        self.assertFalse(self.board().leads)
    def test_queue_body_first(self):
        with self.s.db(True) as c:
            intake.queue_read(c,dict(id='abc',kind='change'),'wyu-0')
            self.assertGreater(c.execute("SELECT priority FROM jobs WHERE kind='read'").fetchone()[0],20)
    def test_restore_clean(self):
        with self.s.db(True) as c:
            add_job(c,'ai',payload={'question':'secret-sample'})
            c.execute("INSERT INTO http_cache VALUES('a','a','text/plain','','',1,?,3)",(b'123',))
            put(c,'activity',dict(what='test'))
        backup=self.s.backup()
        db=sqlite3.connect(backup)
        try:
            for table in ('jobs','http_cache'):self.assertEqual(db.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
            self.assertFalse(get(db,'activity',{}))
            self.assertEqual(get(db,'profile')['school'],'wyu')
        finally:db.close()
        self.assertNotIn(b'secret-sample',backup.read_bytes())
        with self.s.db() as c:self.assertTrue(c.execute("SELECT 1 FROM jobs WHERE kind='ai'").fetchone())
    def test_paused_usage_survives(self):
        reader=Mock(stats={'bytes':602,'cached':0,'requests':1},start=__import__('time').monotonic())
        with patch('intake.run_source',side_effect=Paused('已暂停')):
            with self.assertRaises(Paused):intake.process_source(self.s,self.src,reader)
        with self.s.db() as c:
            self.assertEqual(worker.day_usage(c),602)
            self.assertEqual(c.execute("SELECT status FROM sources WHERE id='wyu-0'").fetchone()[0],'ready')
            self.assertEqual(registry(App(self.s),c)['outcomes']['paused'],1)
    def test_idle_skips_board(self):
        app=App(self.s)
        with patch.object(app.board,'read',side_effect=AssertionError):app.manager.check_alerts()
    def test_consent_during_queue(self):
        doc=self.attach(TEXT)
        with self.s.db() as c:target=intelligence.public_config(get(c,'ai'))
        a={'task':'advice','op':'analyze','article':doc['id'],'digest':doc['digest'],'consent':True,
           'target':{k:target[k] for k in ('base','model','protocol')}}
        with self.assertRaises(Conflict):self.op('ai',**dict(a,digest='invalid'))
        k=self.op('ai',**a)['job']
        with self.s.db(True) as c:
            job=load(c.execute('SELECT payload FROM jobs WHERE id=?',(k,)).fetchone()[0])
            put(c,'ai',dict(get(c,'ai'),model='another'))
        with patch('intelligence.analyze',side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError,'路由'):worker.ai_job(self.s,job)
    def test_local_alert_pointer(self):
        doc=self.attach(TEXT)
        self.attach(TEXT+'另需提交签字证明。',replace=doc)
        with self.s.db() as c:
            k=c.execute("SELECT id FROM notifications WHERE kind='article'").fetchone()[0]
        self.assertEqual(k.split('-')[1],doc['id'])
