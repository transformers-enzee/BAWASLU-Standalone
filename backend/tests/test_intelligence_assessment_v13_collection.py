import unittest
from types import SimpleNamespace
from app.watchlist_coverage_v13 import page_coverage,checkpoint,recurring_bindings,same_collection_scope
from app.assessment_benchmark_v13 import evaluate_cases

class CollectionTests(unittest.TestCase):
    def test_partial_or_unknown_never_advances(self):
        for p in ({},{'pagination':{'has_more':True}},{'pagination':{'next_cursor':'opaque'}}):
            self.assertNotEqual(page_coverage(p),'COMPLETE')
            self.assertEqual(checkpoint('old','new',page_coverage(p)),'old')
        self.assertEqual(checkpoint('old','new',page_coverage({'pagination':{'has_more':False,'stopped_at':'known_id'}})),'new')
    def test_binding_is_explicit(self):
        self.assertEqual(recurring_bindings('{"12":34}'),{12:34})
        self.assertEqual(recurring_bindings(''),{})
        for raw in ('[]','{"0":1}','{"1":true}','{"1":0}'):
            with self.assertRaises(ValueError):recurring_bindings(raw)
    def test_scope_does_not_expand(self):
        a=SimpleNamespace(province='Jawa Barat',regency_city='Kota Bandung',status='Active')
        b=SimpleNamespace(province='Jawa Barat',regency_city='',status='Active')
        self.assertTrue(same_collection_scope(a,a,a))
        self.assertFalse(same_collection_scope(a,a,b))
    def test_benchmark_counts_abstention_as_missed_positive(self):
        result=evaluate_cases([{'case_id':'a','expected':True,'actual':'POTENTIAL_VIOLATION'},
          {'case_id':'b','expected':True,'actual':'UNDETERMINED'},
          {'case_id':'c','expected':False,'actual':'POTENTIAL_VIOLATION'},
          {'case_id':'d','expected':False,'actual':'NO_POTENTIAL_VIOLATION_IDENTIFIED'}])
        self.assertEqual((result['tp'],result['fp'],result['tn'],result['abstained_positive']),(1,1,1,1))
        self.assertEqual(result['recall_including_abstentions'],0.5)
        self.assertEqual(result['decision_coverage'],0.75)
        self.assertFalse(result['production_accuracy_measured'])

    def test_coverage_recovery_records_cursor_without_advancing(self):
        from app.watchlist_coverage_v13 import coverage_record,blocked_collection_reason
        value=coverage_record({'pagination':{'has_more':True,'next_cursor':'opaque'}},'old','new')
        self.assertTrue(value['requires_recovery'])
        self.assertEqual(value['next_cursor'],'opaque')
        self.assertEqual(value['previous_checkpoint'],'old')
        self.assertTrue(blocked_collection_reason('RECOVERY_REQUIRED'))
        self.assertTrue(blocked_collection_reason('OUTCOME_UNCERTAIN'))
        self.assertIsNone(blocked_collection_reason('WAITING'))

    def test_flat_provider_pagination_and_cursor_cycle(self):
        from app.watchlist_coverage_v13 import coverage_record,continuation_plan
        p=coverage_record({'endpoint':'/v1/instagram/profile/posts','has_more':True,'next_cursor':'sc.fixture'},'old','new')
        q={'account_id':1,'platform':'instagram','handle':'example','province':'','regency_city':'','campaign_id':None,'watchlist_collection_progress':p}
        self.assertEqual(p['coverage_status'],'PARTIAL')
        plan=continuation_plan(q,1,'instagram','example','','','old')
        self.assertEqual(plan['params'],{'handle':'example','cursor':'sc.fixture','stop_at_id':'old'})
        self.assertIsNone(continuation_plan(q,1,'instagram','other','','','old'))
        p['seen_cursors']=['sc.fixture']
        self.assertIsNone(continuation_plan(q,1,'instagram','example','','','old'))
        self.assertEqual(page_coverage({'has_more':False,'stopped_at':'end'}),'COMPLETE')

    def test_native_continuation_allowlist(self):
        from app.watchlist_coverage_v13 import FEED_ENDPOINTS,continuation_plan,coverage_record
        for platform,endpoint in FEED_ENDPOINTS.items():
            with self.subTest(platform=platform):
                progress=coverage_record({'endpoint':endpoint,'has_more':True,'next_cursor':'sc.fixture'},'old','new')
                progress['attribution_gap']=True
                query={'account_id':1,'platform':platform,'handle':'example','province':'','regency_city':'','campaign_id':None,'watchlist_collection_progress':progress}
                plan=continuation_plan(query,1,platform,'example','','','old',profile_url='https://facebook.com/example')
                self.assertEqual(plan['endpoint'],endpoint)
                self.assertEqual(plan['params']['cursor'],'sc.fixture')
                if platform=='reddit':
                    self.assertNotIn('stop_at_id',plan['params'])
                else:
                    self.assertEqual(plan['params']['stop_at_id'],'old')
                self.assertTrue(plan['attribution_gap'])
                self.assertEqual(plan['params'].get('url' if platform=='facebook' else 'handle'),'https://facebook.com/example' if platform=='facebook' else 'example')
                progress['endpoint']='/v1/instagram/profile/posts/full'
                self.assertIsNone(continuation_plan(query,1,platform,'example','','','old',profile_url='https://facebook.com/example'))
        self.assertIn('reddit',FEED_ENDPOINTS)
