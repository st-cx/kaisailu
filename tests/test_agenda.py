"""The daily view uses the same facts as the detail view. No network or user profile is needed."""
from support import *
from service import registry,source_bucket


class SourceBuckets(unittest.TestCase):
    def test_subsets(self):
        def outcome(status,**changes):
            source=dict(enabled=1,last_at=7,kind='verify',status=status)
            return source_bucket({**source,**changes},False)
        self.assertEqual(outcome('verified',enabled=0),'excluded')
        self.assertEqual(outcome('notices',kind='campus'),'excluded')
        self.assertEqual(outcome('verified',last_at=0),'unseen')
        for key in ['verified','partial','document','notices']:
            self.assertEqual(outcome(key),'content')
        for key in ['historic','empty']:
            self.assertEqual(outcome(key),'no_recent')
        for key in ['timeout','review','tls','failed','blocked','unknown']:
            self.assertEqual(outcome(key),'blocked')


class Agenda(Storage):
    def enable(self,*keys):
        with self.s.db(True) as c:
            for key in keys:
                n=copy.deepcopy(TRACKS[key]['notices'][0])
                n['registration']['verified_at']=NOW.isoformat()
                n['collection_status']='ok'
                c.execute('INSERT INTO verified VALUES(?,?,?)',(key,compact(n),int(NOW.timestamp())))

    def summary(self,key):
        return next(x for x in self.board().dashboard()['events'] if x['key']==key)

    def test_partial_and_complete_checks(self):
        key='air-photo'
        self.enable(key)
        d=self.details(key)['decision']
        rows=d['check']['rows']
        self.assertEqual(len(rows),3)
        self.assertEqual(self.summary(key)['unchecked'],3)
        self.op('check',event=key,token=d['check']['token'],answers={rows[0]['key']:'yes'})
        summary=self.summary(key)
        self.assertEqual(summary['state'],'conditional')
        self.assertEqual(summary['unchecked'],2)
        self.assertEqual(summary['check_hint'],rows[1]['text'])
        self.assertIn('2 项',self.details(key)['answers']['eligibility'])
        self.agree(key)
        self.assertEqual(self.summary(key)['unchecked'],0)
        self.assertEqual(self.summary(key)['state'],'open')
        self.assertEqual(self.summary(key)['check_hint'],'')

    def test_midnight_label_matches_plan_and_search(self):
        key='air-photo'
        self.enable(key)
        self.plan(event=key)
        board=self.board().dashboard()
        item=next(r for r in board['events'] if r['key']==key)
        self.assertIn('01-15 24:00',item['display_deadline'])
        self.assertEqual(board['plans'][0]['deadline'],item['display_deadline'])
        self.assertIn('2027-01-16T00:00',item['due'])
        self.assertEqual(item['days'],20)

    def test_mandatory_prerequisites_are_not_assumptions(self):
        requirements={'english-neccs':'本校','global-imagine-student':'企业','cdec-sky':'专业'}
        self.enable(*requirements)
        for key,phrase in requirements.items():
            d=self.details(key)
            self.assertIn(phrase,d['answers']['eligibility'])
            self.assertIn('尚未确认',d['answers']['why'])
            self.assertEqual(d['decision']['state'],'missing')
            self.assertFalse(self.summary(key)['available'])
            self.assertNotIn(key,self.board().dashboard()['soon'])

    def test_personal_no_beats_unanswered_conditions(self):
        key='global-cosmo'
        self.enable(key)
        d=self.details(key)['decision']
        self.op('check',event=key,token=d['check']['token'],answers={'newwork':'no'})
        summary=self.summary(key)
        self.assertEqual(summary['state'],'ineligible')
        self.assertFalse(summary['available'])
        self.assertNotIn(key,self.board().dashboard()['soon'])

    def test_day_log_is_opt_in_and_matches_aggregate(self):
        from store import stamp
        t=stamp()
        with self.s.db(True) as c:
            c.executemany("INSERT INTO runs(source,at,status,detail) VALUES(?,?,?,?)",
                         [('demo',t-i,'verified' if i%5==0 else 'timeout','记录') for i in range(349)]
                         +[('demo',t-90000,'historic','昨日')])
            self.assertEqual(len(registry(Mock(),c)['runs']),70)
            data=registry(Mock(),c,recent_runs=True)
            self.assertTrue(data['recent_runs'])
            self.assertEqual(len(data['runs']),349)
            self.assertEqual(data['outcomes'],{'verified':70,'timeout':279})
            self.assertEqual(data['stats']['confirmed'],70)
    def test_counts_are_exactly_the_rows_shown(self):
        with self.s.db(True) as c:
            for i,(status,checked) in enumerate([('timeout',1),('verified',1),('partial',1),('historic',1),('empty',1),('ready',0)]):
                c.execute('UPDATE sources SET last_at=?,status=?,enabled=1 WHERE id=(SELECT id FROM sources ORDER BY id LIMIT 1 OFFSET ?)',
                          (checked,status,i))
            c.execute('UPDATE sources SET enabled=0 WHERE id=(SELECT id FROM sources ORDER BY id LIMIT 1 OFFSET 7)')
            data=registry(Mock(),c)
        counts=data['coverage']
        for bucket in ['content','no_recent','blocked','unseen']:
            self.assertGreater(counts[bucket],0)
            self.assertEqual(counts[bucket],sum(r['bucket']==bucket for r in data['sources']))
        self.assertEqual(counts['total'],sum(r['bucket']!='excluded' for r in data['sources']))
        self.assertEqual(counts['attempted'],sum(counts[b] for b in ['content','no_recent','blocked']))
