from support import *

class Eligibility(unittest.TestCase):
    def test_data_volume(self):
        self.assertEqual(len(historical()),228)
        self.assertEqual(set(catalogue()),set(historical())|set(TRACKS))
        self.assertEqual(len(history()),65)
        self.assertEqual(sum(len(x['notices']) for x in historical().values()),547)
        self.assertEqual(len(set(v[2] for v in initial_sources())),len(list(initial_sources())))
    def test_quarantined_snapshot(self):
        opened={k for k in catalogue() if calldecision(k,profile(level=''))['open']}
        self.assertEqual(opened,set(ADAPTERS)-set(TRACKS))
        self.assertFalse(any(decision(e,profile(),NOW)['available'] for e in catalogue().values()))
        for k in catalogue():
            e=calldecision(k)
            if e['official']:self.assertIn(k,ADAPTERS)
    def test_undergraduate(self):
        self.assertEqual(calldecision()['state'],'conditional')
    def test_software_rejects_non_bachelors(self):
        self.assertEqual(calldecision(data=profile(level='专科'))['state'],'ineligible')
    def test_comap_rejects_masters(self):
        self.assertEqual(calldecision('guide-6',profile(level='研究生',degree='master'))['state'],'ineligible')
    def test_stgallen_rejects_bachelors(self):
        self.assertEqual(calldecision('global-stgallen-ideas')['state'],'ineligible')
    def test_missing_not_promoted(self):
        d=calldecision(data=profile(level=''))
        self.assertEqual(d['state'],'missing');self.assertFalse(d['official'])
    def test_school_cutoff(self):
        d=calldecision('guide-20')
        self.assertTrue(d['campus'] and d['only'])
        self.assertIn('01-10',d['deadline'])
        self.assertIn('01-20',d['stages'][1][1])
        self.assertIn('省赛',str(d['stages']))
    def test_school_scope(self):
        d=calldecision('guide-20',profile(school='national',school_name=''))
        self.assertFalse(d['campus']);self.assertIn('01-20',d['deadline'])
        self.assertNotIn('wyu.edu.cn',str(d['evidence']))
    def test_stale_release(self):
        d=calldecision(ts=NOW+timedelta(days=2))
        self.assertEqual(d['state'],'review');self.assertFalse(d['official'])
    def test_clock_reversal(self):
        d=calldecision(ts=NOW-timedelta(hours=8))
        self.assertEqual(d['state'],'review')
    def test_teams(self):
        self.assertFalse(calldecision(team=5)['available'])
        self.assertTrue(calldecision(team=4)['available'])
        self.assertFalse(calldecision('guide-20',team=2)['available'])
    def test_change_detection(self):
        e=copy.deepcopy(catalogue()['guide-14'])
        e['notices'].insert(0,{'title':'报名调整通知','url':'https://www.wyu.edu.cn/notice','published':'2026-12-26'})
        self.assertEqual(decision(e,profile(),NOW)['state'],'review')
    def test_older_correction(self):
        e=copy.deepcopy(historical()['guide-14'])
        e['notices'].insert(0,{'title':'第十九届报名调整通知','url':'https://www.wyu.edu.cn/notice','published':'2025-11-06'})
        self.assertTrue(decision(e,profile(),NOW)['available'])
    def test_expired_school_deadline(self):
        x=copy.deepcopy(catalogue()['guide-20'])
        ts=datetime(2027,1,12,8,tzinfo=CHINA)
        next(v['registration'] for v in x['notices'] if v.get('registration'))['verified_at']=ts.isoformat()
        d=decision(x,profile(),ts)
        self.assertEqual(d['state'],'closed');self.assertFalse(d['official'])
    def test_unknown_time_not_2359(self):
        e=copy.deepcopy(catalogue()['guide-13'])
        ts=datetime(2027,1,15,14,tzinfo=CHINA)
        next(v['registration'] for v in e['notices'] if v.get('registration'))['verified_at']=ts.isoformat()
        d=decision(e,profile(),ts)
        self.assertEqual(d['state'],'today');self.assertNotIn('23:59',d['deadline']);self.assertFalse(d['official'])
    def test_comap_time(self):self.assertIn('2027-01-29 04:00',calldecision('guide-6')['deadline'])
    def test_utc_next_day(self):self.assertIn('2027-01-06 00:00',calldecision('global-sony-single')['deadline'])
    def test_no_public_evidence(self):
        bare=dict(id='test',name='大学生课程设计',notices=[dict(title='学校获奖名单公示',url='https://www.wyu.edu.cn/')])
        self.assertEqual(decision(bare,profile(),NOW)['state'],'watch')
    def test_time_and_effort(self):
        self.assertEqual(calldecision(data=profile(busy_until='2027-01-25'))['work']['capacity'],0)
        self.assertGreater(calldecision(data=profile(skill=1))['work']['need'],calldecision(data=profile(skill=3))['work']['need'])
    def test_audited_rubrics(self):
        self.assertEqual(sum(bool(r.get('rubric')) for r in RULES.values()),4)
        self.assertEqual(len(RULES['global-cosmo']['rubric']),5)
        self.assertGreaterEqual(sum(len(v) for v in CASES.values()),7)
        for rule in RULES.values():
            if rule.get('rubric'):
                self.assertTrue(rule['rubric_url'].startswith('https:'))
                self.assertEqual(sum(row[1] for row in rule['rubric']),100)
    def test_unrelated_editions_do_not_reuse(self):
        self.assertFalse(supplemental('guide-14',{'registration':{'edition':'第十届'}}))
    def test_material_priority(self):
        p=project(dict(name='备赛新应用',summary='手机软件 Android 学习 助手',kind='software',rights='entered'))
        d=calldecision(projects=[p])
        self.assertEqual(d['projects'][0]['mode'],'仅借鉴')
        self.assertIn('禁止',d['projects'][0]['limit'])
        self.assertFalse(calldecision('guide-6',projects=[p])['projects'])
    def test_english_tokens(self):
        self.assertNotIn('AI',topics('chair mail pair'))
        self.assertIn('AI',topics('我的 AI 工具'))

class StudentFlow(Storage):
    def test_self_confirmation(self):
        self.agree()
        self.assertEqual(self.details()['decision']['state'],'open')
        self.agree(flag='reuse')
        self.assertEqual(self.details()['decision']['state'],'ineligible')
        self.assertFalse(self.details()['decision']['official'])
    def test_changed_identity(self):
        self.agree()
        self.op('settings',name='profile',value=profile(grade=3))
        self.assertTrue(self.details()['decision']['check']['expired'])
    def test_changed_team(self):
        self.plan()
        self.agree()
        self.plan('update',team=2)
        self.assertTrue(self.details()['decision']['check']['expired'])
    def test_invalid_personal_info(self):
        with self.assertRaises(ValueError):self.op('settings',name='profile',value=profile(hours=-5))
    def test_conflicting_tabs(self):
        self.plan()
        self.plan('toggle',key='work',done=True)
        with self.assertRaises(Conflict):self.plan('toggle',key='form',done=True,version=1)
        self.assertEqual(self.details()['plan']['done'],1)
    def test_ics_timezone(self):
        self.plan()
        self.plan('task',name='学院核对',date='2027-01-02',clock='11:30',phase=True,group='校赛')
        self.plan('task',name='练习',date='2027-01-03',clock='09:45',phase=False)
        v=export_calendar(self.board().plans,NOW)
        self.assertIn(b'20270102T033000Z',v)
        self.assertIn(b'20270103T014500Z',v)
        self.assertIn(b'20270115T100000Z',v)
        self.assertTrue(all(len(x)<=75 for x in v.split(b'\r\n')))
        self.assertNotIn(b'https://',v)
    def test_date_only_ics(self):
        self.plan(event='guide-20')
        self.assertIn(b'DTSTART;VALUE=DATE:20270110',export_calendar(self.board().plans,NOW))
    def test_shared_budget(self):
        self.op('settings',name='profile',value=profile(hours=7))
        self.plan();self.plan(event='guide-20')
        self.assertTrue(any(x['count']==2 for x in self.board().warnings))
    def test_feedback_applies_once(self):
        self.plan()
        a=self.details()['decision']['score']
        self.plan('outcome',outcome='hard')
        self.assertLess(self.details()['decision']['score'],a)
        self.plan('outcome',outcome='active')
        self.assertEqual(self.details()['decision']['score'],a)
    def test_project_update(self):
        row={'name':'课程交流','summary':'软件和学习平台','kind':'software'}
        r=self.op('project',op='import',items=[row,row])
        self.assertEqual((r['added'],r['skipped']),(1,1))
        key=self.details()['decision']['projects'][0]['id']
        self.plan()
        self.plan('update',project=key)
        with self.assertRaises(ValueError):self.op('project',op='delete',id=key)
    def test_invalid_project_rollback(self):
        with self.assertRaises(ValueError):
            self.op('project',op='import',items=[{'name':'A','summary':'软件平台'},{'name':''}])
        self.assertEqual(len(self.board().data['projects']),0)
    def test_software_closed_if_failed(self):
        with self.s.db(True) as c:c.execute("UPDATE sources SET status='timeout',last_at=?,detail='超时' WHERE event='guide-14'",(stamp(),))
        d=self.details()['decision']
        self.assertEqual(d['state'],'review');self.assertFalse(d['official'])
    def test_local_confirmation(self):
        self.plan()
        self.plan('toggle',key='check',done=True)
        r=self.attach('本届面向大一至大三本科生。校内报名截止到2027年1月9日下午3时。提交材料需签字。')
        self.assertFalse(self.details()['decision']['available'])
        self.confirm(r)
        v=self.details()
        self.assertIn('01-09 15:00',v['decision']['deadline'])
        self.assertEqual(v['plan']['tasks'][-1]['proposed'],'2027-01-08')
        self.plan('accept',signature=v['plan']['signature'])
        x=self.attach('本届面向大一至大三本科生。校内报名截止到2027年1月5日下午3时。提交材料需盖章。',replace=r)
        self.assertTrue(x['rules']['stale']);self.assertTrue(x['changes'])
        self.assertFalse(self.details()['decision']['official'])
        self.confirm(x)
        latest=self.details()
        self.assertEqual(latest['plan']['done'],1)
        self.assertEqual(latest['plan']['tasks'][-1]['proposed'],'2027-01-04')
        changes={it['key']:it for it in latest['plan']['changes']}
        self.assertIn('盖章',changes['材料与规范']['after'])
        self.assertIn('签字',changes['材料与规范']['before'])
        self.assertIn('落实人员与入口',changes['截止与流程']['affected'])
    def test_personal_cannot_extend(self):
        item=self.attach('本届校内报名截止为 2027年2月1日 14:00，须按时提交材料。')
        self.confirm(item)
        self.assertIn('01-15 18:00',self.details()['decision']['deadline'])
    def test_personal_cannot_override_ban(self):
        row=self.attach('参赛学生为大一至大四本科生，校赛报名截止时间 2027-01-04。',event='global-stgallen-ideas')
        self.confirm(row)
        self.assertFalse(self.details('global-stgallen-ideas')['decision']['official'])
        self.assertEqual(self.details('global-stgallen-ideas')['decision']['state'],'ineligible')
    def test_personal_missing_team_and_age(self):
        self.plan()
        row=self.attach('参赛组队要求3至5名学生，必须大二至大四，报名截止时间为2027-01-05。')
        self.confirm(row)
        self.assertEqual(self.details()['decision']['state'],'missing')
        self.plan('update',team=2)
        self.assertEqual(self.details()['decision']['state'],'ineligible')
    def test_no_automatic_trust(self):
        row=self.attach('新创意竞赛的报名截止为 2027-01-04 14:00。提交材料包括一套海报。',event='')
        self.assertEqual(self.details(row['event'])['decision']['state'],'watch')
        with self.assertRaises(ValueError):self.confirm(row,confirmed=False)
        self.confirm(row);self.plan(event=row['event'])
        d=self.details(row['event'])['decision']
        self.assertTrue(d['personal_ready']);self.assertFalse(d['official'])
        self.assertIn(b'20270104T060000Z',export_calendar(self.board().plans,NOW))
    def test_scope_change_quarantine(self):
        r=self.attach('本校报名通知。校内截止 2027年1月8日，需统一申报。')
        self.confirm(r);self.op('settings',name='profile',value=profile(school_name='其他学校'))
        self.assertTrue(self.details()['decision']['stale_rules'])
    def test_no_cross_school_leak(self):
        self.op('settings',name='profile',value=profile(school_name='其他学校'))
        self.assertFalse(any('wyu.edu.cn' in n.get('url','') for e in self.board().events.values() for n in e['notices']))
    def test_old_plan_does_not_declare_eligibility(self):
        row=self.attach('这是另一个独立的课外比赛，先备好相应材料，等待主办方审核。',event='')
        self.plan(event=row['event'])
        self.assertFalse(self.details(row['event'])['decision']['official'])
    def test_signed_rule_guard(self):
        r=self.attach('本届比赛校内报名截止 2027年1月7日。需要在校学生组队。')
        self.attach('本届比赛校内报名截止 2027年1月8日。需要在校学生组队。',replace=r)
        with self.assertRaises(ValueError):self.confirm(r)
