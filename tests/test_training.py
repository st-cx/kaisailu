"""All calls to models or external sources are replaced locally in this suite."""
from support import *
import analysis_queue as queue
from service import App,configuration,insights

class TrainingTests(Storage):
    def setUp(self):
        super().setUp()
        with self.s.db(True) as c:
            c.execute("UPDATE sources SET next_at=?",(stamp()+240000,))
            self.src=dict(c.execute("SELECT * FROM sources WHERE id='wyu-0'").fetchone())
        for name in ('energy','fullscreen'):
            mock=patch('supervisor.'+name,return_value=False)
            mock.start()
            self.addCleanup(mock.stop)

    def add_doc(self,key='a',kind='award',body='',source=None):
        row=dict(id=key,kind=kind,event='guide-14',fresh=True,title='本届软件案例'+key,
            published=clock().date().isoformat(),content=body or '学生作品用手机做智能笔记，并在电脑上汇总。发布用户调研和迭代记录。'*4)
        with self.s.db(True) as c:save_read(c,source or self.src,row)
        return key

    def payload(self,c,tag=None):
        sql="SELECT payload FROM jobs WHERE kind='ai' AND state IN ('queued','running')"
        return load(c.execute(sql+(' AND tag=?' if tag else ''),(tag,) if tag else ()).fetchone()[0])

    def test_day_limit_defers_then_resumes(self):
        with self.s.db(True) as c:
            put(c,'ai',dict(DEFAULTS['ai'],enabled=True,daily=1))
            c.execute("INSERT INTO ai_log(at,task,model,protocol,automatic,ok) VALUES(?,'extract','mock','chat',1,0)",(stamp(),))
        self.add_doc()
        self.assertIsNone(claim(self.s,1,True)[0])
        with self.s.db(True) as c:
            self.assertEqual(configuration(App(self.s),c)['ai_pending'],{'count':1,'advice':1})
            self.assertEqual(c.execute("SELECT count(*) FROM ai_log").fetchone()[0],1)
            c.execute('UPDATE ai_log SET at=at-86400')
        self.assertEqual(claim(self.s,2,True)[0]['subject'],'a')

    def test_day_limit_does_not_block_collection_or_user(self):
        self.add_doc()
        with self.s.db(True) as c:
            add_job(c,'backup',priority=5)
            add_job(c,'ai','manual',dict(auto=False),priority=99)
        with patch('supervisor.today_count',return_value=25):
            self.assertEqual(claim(self.s,0,True)[0]['subject'],'manual')
            self.assertEqual(claim(self.s,0,True)[0]['kind'],'backup')
            self.assertIsNone(claim(self.s,0,True)[0])

    def test_empty_or_expired_and_custom_never_queued(self):
        self.add_doc('a','award','只有标题')
        self.add_doc('b','call','本次面向在籍学生举办科技竞赛，报名截止日期为2020年11月18日。'*5)
        self.add_doc('c',source={**self.src,'origin':'user','id':'src-private'})
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_archived_plan_and_paused_origin_stop(self):
        self.plan()
        self.plan('archive',archived=True)
        self.add_doc()
        self.op('source',op='enabled',id=self.src['id'],enabled=False)
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_no_roster_only_upload(self):
        self.add_doc('empty','award','这是获奖名单，请核对姓名和队友。个人资料及具体名单见附件。'*5)
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)
        self.assertEqual(queue.award_passages('学号 13245 姓名甲。作品结合数据与空间设计。联系方式见附录。'),'作品结合数据与空间设计。')

    def test_no_campus_after_transfer(self):
        self.add_doc()
        with self.s.db(True) as c:put(c,'profile',profile(school='national',school_name='新学校'))
        self.assertIsNone(claim(self.s,2,True)[0])
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_zero_quota_and_off_cancel(self):
        for changed_cfg in [{'daily':0},{'auto':False},{'enabled':False}]:
            self.op('settings',name='ai',value=dict(DEFAULTS['ai'],enabled=True))
            self.add_doc(str(changed_cfg))
            with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],1)
            self.op('settings',name='ai',value={**DEFAULTS['ai'],'enabled':True,**changed_cfg})
            with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_stale_digest_replaced_and_skipped(self):
        self.add_doc()
        with self.s.db() as c:first=self.payload(c)
        self.add_doc(body='新版应用计划利用公开数据评估正确率，同步提供误差统计。'*8)
        with self.s.db() as c:
            self.assertEqual(queue.stats(c)['count'],1)
            new=self.payload(c)
            self.assertNotEqual(first['digest'],new['digest'])
            self.assertTrue(queue.usable(c,new))
        with patch('intelligence.analyze',side_effect=AssertionError):
            with self.assertRaises(ValueError):worker.ai_job(self.s,first)

    def test_bound_and_expire(self):
        with patch.object(queue,'MAX_WAITING',3):
            self.add_doc('a','change')
            self.add_doc('b','rule')
            self.add_doc('c','rule')
            self.add_doc('d','award')
        with self.s.db(True) as c:
            self.assertEqual(queue.stats(c),{'count':3,'advice':1})
            self.assertEqual(c.execute("SELECT state FROM jobs WHERE subject='a'").fetchone()[0],'queued')
            c.execute('UPDATE jobs SET created=created-?',(queue.LIFETIME+1,))
        self.assertIsNone(claim(self.s,0,True)[0])
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_score_examples_only_public_and_dedup(self):
        self.plan()
        self.plan('update',notes='个人计划不可发送',team=3)
        with self.s.db(True) as c:
            queue.defer_examples(c,'guide-14')
            self.assertEqual(queue.stats(c)['count'],1)
            p=self.payload(c)
            self.assertEqual(p['task'],'advice')
            self.assertNotIn('个人计划不可发送',compact(p))
        self.assertEqual(claim(self.s,2,True)[0]['kind'],'ai')
        sample={'items':[{'label':'作品','quote':'手机拍摄后快速预览三维重建','action':'对比相同条件下的操作耗时。'}],
                'ms':8,'tokens':130,'protocol':'responses','model':'example'}
        with patch('intelligence.analyze',return_value=sample) as infer:
            worker.ai_job(self.s,p)
            sent=infer.call_args.args[2]
            self.assertIn('软件技术 25 分',sent)
            self.assertIn('Study++',sent)
            self.assertIn('仅作对照',sent)
            for s in ('五邑大学','个人计划不可发送','计算机科学与技术'):self.assertNotIn(s,sent)
            self.assertTrue(worker.ai_job(self.s,p)['cached'])
            self.assertEqual(infer.call_count,1)
        with self.s.db() as c:self.assertTrue(insights(c,event='guide-14')[0]['examples'])

    def test_plan_without_evidence_no_model(self):
        self.plan(event='global-ca-illustration')
        with self.s.db() as c:self.assertEqual(queue.stats(c)['count'],0)

    def test_plan_queue_reserves_for_changes(self):
        self.plan()
        self.add_doc('q','award')
        self.add_doc('urgent','change')
        self.assertEqual(claim(self.s,0,True)[0]['subject'],'urgent')
        self.assertEqual(claim(self.s,0,True)[0]['subject'],'q')
        self.assertEqual(claim(self.s,0,True)[0]['subject'],'guide-14')

    def test_practice_links_are_unique_and_editable(self):
        self.plan()
        self.plan('task',name='评分自查',date='2026-12-31',practice='rubric-0')
        with self.assertRaises(ValueError):
            self.plan('task',name='第二次添加',date='2026-12-31',practice='rubric-0')
        with self.assertRaises(ValueError):
            self.plan('task',name='非法跳转',date='2026-12-31',practice='../file')
        original=self.details()['plan']['plan']['custom'][0]
        self.plan('task',name='比较创新点',date='2027-01-03',task_id=original['key'])
        row=self.details()['plan']['plan']['custom'][0]
        self.assertEqual(row['practice'],'rubric-0')
        self.assertEqual(row['name'],'比较创新点')
        self.plan('remove_task',key=original['key'])
        self.assertFalse(self.details()['plan']['plan']['custom'])

    def test_scoring_adjustment_marks_completed_practice(self):
        self.plan()
        self.plan('task',name='演示练习',date='2026-12-31',practice='case-0')
        k=self.details()['plan']['plan']['custom'][0]['key']
        self.plan('toggle',key=k,done=True)
        self.attach('本届软件创新大赛评审另行调整。评分细则中创新性得分修改，请各学院安排复核。'*3)
        v=self.details()['plan']
        self.assertTrue(any('演示练习（已完成）' in x['affected'] for x in v['changes']))
        self.assertTrue(next(t for t in v['tasks'] if t['key']==k)['review'])


    def test_local_route_switch_and_evidence(self):
        from http.server import HTTPServer,BaseHTTPRequestHandler
        from threading import Thread
        calls=[]
        class Gateway(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                raw=self.rfile.read(int(self.headers['Content-Length']))
                body=load(raw)
                calls.append((self.path,body))
                content=compact({'items':[dict(type='作品',quote='多端笔记支持采集、智能处理、分享与反馈。',action='对比在两端录入笔记时的步骤。'),
                                    dict(type='评分',quote='虚构的评分项',action='不应该保留')]})
                data=compact({'choices':[{'message':{'content':content}}],'usage':{'total_tokens':41}}).encode()
                self.send_response(200)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        with HTTPServer(('127.0.0.1',0),Gateway) as server:
            t=Thread(target=server.serve_forever,kwargs={'poll_interval':0.03},daemon=True)
            t.start()
            try:
                self.plan()
                self.plan('update',notes='测量私有的训练手记',team=3)
                route=dict(base='http://127.0.0.1:'+str(server.server_port)+'/v1',model='group/alternate',use_gateway=False,protocol='chat')
                self.op('settings',name='ai',value={**DEFAULTS['ai'],'enabled':True,'routes':{'advice':route}})
                job,_=claim(self.s,0,True)
                self.assertEqual(job['subject'],'guide-14')
                with self.s.db() as c:p=self.payload(c)
                answer=worker.ai_job(self.s,p)
                self.assertEqual(len(answer['items']),1)
                self.assertEqual(answer['model'],'group/alternate')
                self.assertEqual(answer['tokens'],41)
                self.assertEqual(len(calls),1)
                self.assertEqual(calls[0][0],'/v1/chat/completions')
                self.assertEqual(calls[0][1]['model'],'group/alternate')
                self.assertNotIn('测量私有的训练手记',compact(calls))
                with self.s.db() as c:self.assertEqual(intelligence.today_count(c),1)
            finally:server.shutdown();t.join(2)
