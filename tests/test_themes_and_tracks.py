"""Regression coverage for independently verified tracks, archives and local-only photos."""
import ssl
import base64
from support import *
import appearance
from test_current_editions import live,Pages,work
from core.tracks import BLUE_FEES,BLUE_PERIOD,BLUE_MODEL,BLUE_VISUAL
from core.studio_plan import tasks_for
from adapters.track_watch import reviewed
from service import App


class SubjectRules(unittest.TestCase):
    def test_lanqiao_routing_uses_edition_and_subject(self):
        name='第十八届蓝桥杯大赛'
        self.assertEqual(assign(name+'视觉艺术设计赛公告'),'lanqiao-visual')
        self.assertEqual(assign(name+'智能装备数字化建模规则'),'lanqiao-model')
        for title in (name+'软件赛',name+'电子赛',name+'数字科技应用创新',name+'青少年视觉艺术设计',
                      '第十七届蓝桥杯智能装备数字化建模',name+'视觉艺术设计和软件赛'):
            self.assertEqual(assign(title),'yiri-dir-27')
        self.assertEqual(assign('中国高校计算机大赛大数据挑战赛获奖名单'),'c4-data')

    def test_both_works_close_at_the_actual_hour(self):
        deadline=datetime(2027,4,26,14,0,tzinfo=CHINA)
        for key in ('lanqiao-visual','lanqiao-model'):
            entry=live(key,deadline-timedelta(minutes=20))
            self.assertEqual(decision(entry,profile(),deadline-timedelta(seconds=1))['state'],'conditional')
            self.assertEqual(decision(entry,profile(),deadline)['state'],'closed')
            self.assertEqual(decision(entry,profile(),deadline-timedelta(seconds=1),team=4)['state'],'ineligible')
            self.assertFalse(decision(entry,profile(),deadline+timedelta(seconds=1))['official'])
            self.assertEqual(decision(entry,profile(level=''),deadline-timedelta(seconds=1))['state'],'missing')
            self.assertEqual(decision(live(key),profile(level='研究生'),NOW)['state'],'conditional')

    def test_replaced_or_conflicting_timetable_cannot_authorize(self):
        for key,url in [('lanqiao-visual',BLUE_VISUAL),('lanqiao-model',BLUE_MODEL)]:
            r=Pages(key)
            r.pages[BLUE_FEES]+=BLUE_PERIOD.replace('26日14:00','22日09:00')
            with self.assertRaises(ValueError):reviewed(key,r.fetch,lambda b:b[5:].decode())
            r=Pages(key)
            r.pages[BLUE_FEES]=r.pages[BLUE_FEES].replace('4月26','5月15')
            with self.assertRaises(ValueError):reviewed(key,r.fetch,lambda b:b[5:].decode())
            r=Pages(key)
            r.pages[url]=r.pages[url].replace('未授权他人使用','不限授权')
            with self.assertRaises(ValueError):reviewed(key,r.fetch,lambda b:b[5:].decode())

    def test_scoped_reuse_and_separate_rubrics(self):
        records=[work('学生报名提醒','software','软件、信息核验、交互'),
                 work('几何场景','design','三维、数学建模、设计'),
                 work('飞机照片','photo','摄影、航空'),
                 work('小型传动实验','hardware','多领域仿真、控制算法、MWORKS')]
        a=decision(live('lanqiao-visual'),profile(),NOW,projects=records)
        b=decision(live('lanqiao-model'),profile(),NOW,projects=records)
        self.assertEqual([x['name'] for x in a['projects']],['学生报名提醒'])
        self.assertEqual([x['name'] for x in b['projects']],['小型传动实验'])
        self.assertEqual(a['projects'][0]['mode'],'仅借鉴')
        self.assertIn('授权',a['projects'][0]['limit'])
        self.assertEqual([x[1] for x in a['rule']['rubric']],[10,30,20,20,20])
        self.assertEqual([x[1] for x in b['rule']['rubric']],[25]*4)
        self.assertIn('水印',str(tasks_for(a,NOW.timestamp(),NOW)))
        self.assertIn('MWORKS',str(tasks_for(b,NOW.timestamp(),NOW)))

    def test_tls_errors_remain_errors(self):
        bad=ssl.SSLCertVerificationError('tls')
        for code,word in [(62,'域名'),(10,'过期'),(9,'生效')]:
            bad.verify_code=code
            err=transport.transport_error(bad)
            self.assertIn(word,str(err))
            self.assertEqual(err.kind,'tls')
        self.assertIn('提前',str(transport.transport_error(ssl.SSLEOFError('end'))))
        self.assertEqual(transport.transport_error(TimeoutError()).kind,'timeout')


class Publishers(Storage):
    def test_unrelated_cached_state_is_not_carried_to_new_host(self):
        with self.s.db(True) as c:
            c.execute("""UPDATE sources SET url='https://www.dandad.cn/',enabled=0,status='tls',
                        last_at=123,fail=4,cool_until=456,hits=3 WHERE id='list-yiri-dir-28'""")
            c.execute("INSERT INTO cooldowns VALUES('www.dandad.cn',9999999999,'old')")
        self.s.initialize()
        with self.s.db() as c:
            s=c.execute("SELECT * FROM sources WHERE id='list-yiri-dir-28'").fetchone()
            self.assertEqual(url_host(s['url']),'www.milan-aap.org.cn')
            self.assertEqual([s[k] for k in ['enabled','last_at','fail','hits','cool_until']],[0]*5)
            self.assertEqual(s['status'],'ready')
            self.assertTrue(c.execute("SELECT 1 FROM cooldowns WHERE host='www.dandad.cn'").fetchone())

    def test_history_does_not_reopen_registration(self):
        def check(id,raw):
            with self.s.db() as c:s=dict(c.execute('SELECT * FROM sources WHERE id=?',(id,)).fetchone())
            reader=Mock()
            reader.fetch.return_value=(s['url'],raw.encode(),'text/html')
            return run_source(self.s,reader,s)
        r=check('extra-c4-data','<div class="really"><p><strong>大数据挑战赛获奖名单</strong></p><p>成绩如下</p><p>2026年8月29日</p><p>2030年报名</p></div>')
        self.assertEqual(r['status'],'historic')
        r=check('list-yiri-dir-26','<div class="banner-item"><p class="info-text">2026人工智能创意赛获奖名单公示</p></div>')
        self.assertEqual(r['status'],'historic')
        with self.s.db() as c:
            r=c.execute("SELECT * FROM articles WHERE event='c4-data'").fetchone()
            self.assertEqual(r['published'],'2026-08-29')
            self.assertEqual(r['kind'],'award')
            self.assertNotIn('2030年报名',r['content'])
        with self.assertRaises(FetchError) as err:
            check('list-yiri-dir-40','<main>'+'页面无内容'*25+'</main><script src="/more.js"></script>')
        self.assertEqual(err.exception.kind,'dynamic')


class LocalCover(Storage):
    @staticmethod
    def preview(size=24,extra=b''):
        # Synthetic JPEG marker stream for metadata validation, not a photograph.
        raw=(b'\xff\xd8'+extra+b'\xff\xc0\x00\x0b\x08\x00\x12'+size.to_bytes(2,'big')+
            b'\x01\x01\x11\x00\xff\xda\x00\x08\x01\x01\x00\x00\x3f\x00\x00\xff\xd9')
        return base64.b64encode(raw).decode()

    def test_local_skin_and_private_cover(self):
        app=App(self.s,offline=True,suppress=True)
        self.assertIn(b'data-skin="carbon"',app.static('/')[0])
        before=app.get('project-export',{})
        app.post('appearance',dict(op='theme',skin='folio',show=True))
        self.assertIn(b'data-skin="folio"',app.static('/')[0])
        record=app.post('appearance',dict(op='add',event='air-photo',caption='私人封面样例',plate=self.preview(),thumb=self.preview()))
        self.assertEqual(before,app.get('project-export',{}))
        self.assertNotIn('私人封面样例',compact(app.get('project-export',{})))
        self.assertNotIn('私人封面样例'.encode(),app.static('/')[0])
        self.assertNotIn('base64',compact(record['covers']))
        key=dict(id='air-photo',digest=record['covers']['air-photo']['digest'])
        self.assertTrue(app.get('cover',key)['src'].startswith('data:image/jpeg;base64,'))
        self.assertFalse(app.get('cover',dict(key,digest='unknown'))['src'])
        self.assertFalse(app.post('appearance',dict(op='remove',event='air-photo'))['covers'])
        self.assertFalse(app.get('cover',key)['src'])

    def test_bad_picture_rejected(self):
        for data in [self.preview(6000),self.preview(extra=b'\xff\xe1\x00\x08Exif\x00\x00'),'PHN2Zz48L3N2Zz4=','']:
            with self.assertRaises(ValueError):
                appearance.save(self.s,dict(op='add',event='air-photo',plate=data,thumb=self.preview()))
        with self.assertRaises(ValueError):
            appearance.save(self.s,dict(op='theme',skin='invalid',show=True))
        with self.s.db() as c:self.assertEqual(appearance.album(c)['covers'],{})


    def test_offline_pages_accept_only_known_unmodified_files(self):
        from contextlib import ExitStack
        from hashlib import sha256
        with ExitStack() as cleanup:
            base=self.root.resolve()
            store=Store(base/'数据')
            cleanup.callback(store.home.rmdir)
            cleanup.callback((base/'portable.ini').unlink,missing_ok=True)
            cleanup.callback((store.home/'本机页面.json').unlink,missing_ok=True)
            (base/'portable.ini').write_text('[portable]','utf8')
            path=base/'参赛报告'/'我的参赛建议.html'
            path.parent.mkdir()
            cleanup.callback(path.parent.rmdir)
            cleanup.callback(path.unlink,missing_ok=True)
            path.write_text('<title>样例</title>','utf8')
            self.assertFalse(appearance.local_pages(store))
            digest=sha256(path.read_bytes()).hexdigest()
            (store.home/'本机页面.json').write_text(compact({'report':digest,'other':digest}),'utf8')
            self.assertEqual(appearance.local_pages(store),{'report':path})
            with patch('os.startfile',create=True) as show:
                with self.assertRaises(ValueError):appearance.open_local_page(store,'other')
                appearance.open_local_page(store,'report')
                show.assert_called_once_with(str(path),'open')
                path.write_text('<title>有变化</title>','utf8')
                with self.assertRaises(ValueError):appearance.open_local_page(store,'report')
                self.assertEqual(show.call_count,1)
