"""Inbox regression cases for earlier misleading collection receipts."""
from support import *
from recommend_alerts import candidate,retire_news


class FocusAlerts(Storage):
    def setUp(self):
        super().setUp()
        self.key='air-photo'
        with self.s.db(True) as c:
            put(c,'profile',profile(hours=6,interests=['摄影','影像']))
            save(c,project(dict(name='航空摄影原片',kind='photo',tags='飞机 航展 摄影 航空 纪实 照片 影像',
                                summary='2026 机场和航展记录，包含照片及原始文件。')))
            self.add_verified(c,self.key)
            self.add_verified(c,'air-expo')

    def add_verified(self,c,key,now=NOW):
        n=copy.deepcopy(TRACKS[key]['notices'][0])
        n['registration']['verified_at']=now.isoformat()
        n['collection_status']='ok'
        c.execute("update sources set status='verified',enabled=1,last_at=? where id=?",(int(now.timestamp()),'check-'+key))
        c.execute('INSERT OR REPLACE INTO verified VALUES(?,?,?)',(key,compact(n),int(now.timestamp())))

    def sync(self,now=NOW):
        with self.s.db(True) as c:
            b=Board(c,now)
            b.sync_alerts(c)
            return [dict(x) for x in c.execute("select * from notifications where active=1 and kind='opportunity'")]

    def test_clear_aged_then_no_repeat(self):
        one=self.sync()
        self.assertEqual(len(one),1)
        self.assertEqual(one[0]['event'],self.key)
        self.assertIn('个人条件待核',one[0]['detail'])
        self.assertIn('01-15 24:00',one[0]['detail'])
        self.assertIn('4000',one[0]['detail'])
        self.assertNotIn('航空摄影原片',one[0]['detail'])
        self.assertEqual(one,self.sync())
        self.op('inbox',op='seen',id=one[0]['id'])
        self.assertTrue(self.sync()[0]['seen'])
        t=NOW+timedelta(days=2)
        self.assertFalse(self.sync(t))
        with self.s.db(True) as c:self.add_verified(c,self.key,t)
        self.assertFalse(self.sync(t))

    def test_no_morning_noise(self):
        with self.s.db(True) as c:put(c,'alerts',dict(get(c,'alerts'),digest='14:30'))
        self.assertEqual(self.sync(),[])
        self.assertEqual(len(self.sync(NOW.replace(hour=15))),1)

    def test_new_opt_out_independent(self):
        self.assertTrue(self.sync())
        self.op('settings',name='alerts',value=dict(DEFAULTS['alerts'],opportunities=False))
        self.assertFalse(self.sync())
        with self.s.db() as c:self.assertTrue(get(c,'alerts')['new'])

    def test_archived_disabled_and_failed_rules(self):
        for status,active in [('verified',0),('login',1),('partial',1),('restricted',1)]:
            with self.s.db(True) as c:
                c.execute("UPDATE sources SET status=?,enabled=? WHERE kind='verify'",(status,active))
            self.assertFalse(self.sync())

    def test_added_plan_withdraws_suggestion(self):
        self.assertTrue(self.sync())
        self.plan(event=self.key)
        self.assertFalse(self.sync())

    def test_no_time_no_card(self):
        with self.s.db(True) as c:
            put(c,'profile',profile(hours=1,interests=['摄影'],busy_until='2027-03-06'))
        self.assertFalse(self.sync())

    def test_hours_already_reserved(self):
        b=self.board()
        d=b.rows[self.key]
        self.assertTrue(candidate(d,b))
        d['work']['shortfall_minutes']=45
        self.assertFalse(candidate(d,b))

    def test_real_decline_excludes_future_cards(self):
        with self.s.db(True) as c:
            c.execute("insert into feedback(event,at,outcome,tags,notes) values(?,?,'skip','[]','')",(self.key,int(NOW.timestamp())))
        self.assertFalse(candidate(self.board().rows[self.key],self.board()))

    def test_no_tentative_eligibility_or_paid_reminders(self):
        b=self.board()
        d=b.rows[self.key]
        self.assertFalse(candidate(dict(d,available=False,state='missing'),b))
        self.assertFalse(candidate(dict(d,fee='收费，每人 200 元'),b))
        self.assertFalse(candidate(dict(d,route='paid'),b))
        self.assertFalse(candidate(dict(d,projects=[]),b))

    def test_snooze_observed_and_duplicate_suppressed(self):
        item=self.sync()[0]
        self.op('inbox',op='snooze',id=item['id'],minutes=120)
        self.assertEqual(len(self.sync()),1)
        self.assertGreater(self.sync()[0]['snooze'],int(NOW.timestamp()))
        tray=Mock()
        self.assertEqual(deliver(self.s,tray,NOW,os_state=5),0)
        tray.balloon.assert_not_called()

    def test_failure_cannot_revive_sent_opportunity(self):
        card=self.sync()[0]
        with self.s.db(True) as c:
            c.execute("update notifications set sent=123 where id=?",(card['id'],))
            c.execute("update sources set status='timeout' where event=?",(self.key,))
        self.assertFalse(self.sync())
        with self.s.db(True) as c:
            self.assertEqual(c.execute("select sent from notifications where id=?",(card['id'],)).fetchone()[0],123)
            self.add_verified(c,self.key)
        self.assertFalse(self.sync())


class EarlierNotices(Storage):
    def setUp(self):
        super().setUp()
        with self.s.db() as c:self.source=dict(c.execute("select * from sources where id='wyu-0'").fetchone())

    def add(self,c,title='校园编程竞赛报名通知',key='original'):
        item=dict(title=title,id=key,url='https://university.edu.cn/notice',published='2026-12-25',
                  content='报名截止时间为2026年12月29日。'+('在校学生可以参加此次程序设计竞赛。'*7),kind='call',fresh=True)
        return ingest(c,self.source,item,at=int(NOW.timestamp()))

    def test_reclassified_without_deleting_receipts(self):
        with self.s.db(True) as c:
            self.add(c)
            self.assertEqual(retire_news(c,NOW),0)
            c.execute("update notifications set sent=1234 where id='new-original'")
            c.execute("update articles set kind='news' where id='original'")
            self.assertEqual(retire_news(c,NOW),1)
            self.assertEqual(tuple(c.execute("select active,sent from notifications where id='new-original'").fetchone()),(0,1234))
            self.assertTrue(c.execute("select 1 from articles where id='original'").fetchone())

    def test_expired_on_calendar_day_change(self):
        with self.s.db(True) as c:
            self.add(c)
            self.assertEqual(retire_news(c,NOW+timedelta(days=5)),1)

    def test_read_or_disabled(self):
        for key in ('reviewed','disabled'):
            with self.s.db(True) as c:
                self.add(c,key=key)
                if key=='reviewed':c.execute("update articles set reviewed=1 where id=?",(key,))
                else:c.execute("update sources set enabled=0 where id=?",(self.source['id'],))
                self.assertEqual(retire_news(c,NOW),1)

    def test_old_title_and_migration(self):
        title='第十八届大学生数学竞赛成功参赛名单发布'
        self.assertEqual(classify(title),'news')
        with self.s.db(True) as c:
            self.add(c,title)
            put(c,'alert_review_v1',False)
            put(c,'alerts',{k:False if k=='new' else v for k,v in DEFAULTS['alerts'].items() if k!='opportunities'})
        self.s.initialize()
        with self.s.db() as c:
            self.assertFalse(get(c,'alerts')['opportunities'])
            self.assertEqual(c.execute("select kind from articles where id='original'").fetchone()[0],'news')
            self.assertEqual(c.execute("select active from notifications where id='new-original'").fetchone()[0],0)
