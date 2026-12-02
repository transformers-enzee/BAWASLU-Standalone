import unittest
from unittest.mock import patch
from app.prism_full_export import parse_export_page,export_url,cursor_key
from app.prism_discover import delivery_coverage
from app.campaigns import _manual_preflight

class D11CollectionTests(unittest.TestCase):
    def test_terminal_marker_contract(self):
        body='{"id":"a","platform":"instagram"}\n{"next_cursor":"opaque&token"}\n'
        self.assertEqual(parse_export_page(body),([{'id':'a','platform':'instagram'}],'opaque&token',False))
        self.assertEqual(parse_export_page('{"complete":true}\n'),([],None,True))
        for bad in ('','{"id":"a","platform":"x"}','{"complete":false}','{"complete":true,"next_cursor":"x"}',
                    '{"complete":true}\n{"id":"a","platform":"x"}','{"next_cursor":42}',
                    '{"id":"a"}\n{"complete":true}','{"next_cursor":" "}','{"complete":true}\n{"complete":true}'):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):parse_export_page(bad)
    def test_export_url_preserves_filters_and_encodes_cursor(self):
        self.assertEqual(export_url('https://www.socialcrawl.dev/v1/run/results.jsonl?sort=recent','a&b'),
                         'https://www.socialcrawl.dev/v1/run/results.jsonl?sort=recent&cursor=a%26b')
        self.assertNotEqual(cursor_key(None),cursor_key('None'))
    def test_coverage_never_promises_exhaustive_search(self):
        self.assertEqual(delivery_coverage('COMPLETED',{'full_export_complete':True}),'DELIVERED_EXPORT_COMPLETE')
        self.assertEqual(delivery_coverage('PARTIAL',{'full_export_complete':True}),'PROVIDER_PARTIAL')
        self.assertEqual(delivery_coverage('FAILED',{'export_incomplete':True}),'EXPORT_INCOMPLETE')
        self.assertEqual(delivery_coverage('COMPLETED',{}),'LEGACY_COVERAGE_UNVERIFIED')
        self.assertEqual(delivery_coverage('COMPLETED',{'full_export_complete':True,'provider_limit_reached':True}),'PROVIDER_LIMIT_POSSIBLE')
        self.assertEqual(delivery_coverage('COMPLETED',{'full_export_complete':True,'provider_stop_reason':'service_unavailable'}),'PROVIDER_LIMIT_POSSIBLE')
        self.assertEqual(delivery_coverage('FAILED',{'full_export_complete':True,'continuation_uncertain':True}),'SUBMISSION_UNCERTAIN')
    def test_no_default_manual_credit_cap_and_explicit_guard(self):
        from types import SimpleNamespace
        campaign=SimpleNamespace(primary_keywords_json='["pemilu"]',platforms_json='["instagram"]')
        search=[{'keyword':'pemilu','credits':25,'components':[],'duplicate_recent':None}]
        with patch('app.campaigns._keyword_search_plan',return_value=search):
            with patch.dict('os.environ',{'BAWASLU_MANUAL_CRAWL_CREDIT_LIMIT':''}):
                result=_manual_preflight(None,{},campaign)
                self.assertTrue(result['can_run'])
                self.assertIsNone(result['credit_limit'])
            with patch.dict('os.environ',{'BAWASLU_MANUAL_CRAWL_CREDIT_LIMIT':'5'}):
                self.assertFalse(_manual_preflight(None,{},campaign)['can_run'])


class EquivalentDispatchTests(unittest.TestCase):
    def setUp(self):
        import json
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.db import Base
        from app.models import MonitoringCampaign, CampaignRun, SocialListeningRun
        from app.prism_discover import search_snapshot
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        self.db=Session(self.engine)
        self.a=MonitoringCampaign(name='Fixture A',created_by='1',status='DRAFT',province='Jawa Barat')
        self.b=MonitoringCampaign(name='Fixture B',created_by='1',status='DRAFT',province='Jawa Barat')
        self.db.add_all([self.a,self.b]);self.db.flush()
        self.body={'groups':[{'id':'fixture','keywords':['sample topic'],'context':'fixture'}],
                   'platforms':['instagram'],'period':'30d','limit':5000,'max_credits':60}
        self.meta={'body':self.body,'search_snapshot':search_snapshot(self.a),'full_collection':True}
        self.run=SocialListeningRun(provider='SOCIALCRAWL_PRISM',status='QUEUED',query_json=json.dumps(self.meta))
        self.db.add(self.run);self.db.flush()
        self.db.add(CampaignRun(campaign_id=self.a.id,social_listening_run_id=self.run.id,triggered_by='PRISM_DISCOVER'))
        self.db.commit()
    def tearDown(self):
        self.db.close();self.engine.dispose()
    def check(self,body=None,production=True,cap=None):
        from app.prism_discover import assert_no_equivalent_active_collection
        return assert_no_equivalent_active_collection(self.db,self.b,body or self.body,production,cap)
    def test_same_plan_blocks_without_provider(self):
        with patch('app.prism_discover.call') as provider:
            with self.assertRaisesRegex(ValueError,'equivalent collection'):
                self.check({**self.body,'max_credits':80})
            self.run.status='RUNNING';self.db.flush()
            with self.assertRaises(ValueError):self.check()
            self.run.status='COMPLETED';self.db.flush()
            self.check()
            provider.assert_not_called()
    def test_different_coverage_or_scope_is_not_equivalence(self):
        self.check({**self.body,'platforms':['youtube']})
        self.check({**self.body,'since_watermark':'different'})
        self.check({**self.body,'period':'7d'})
        self.check({**self.body,'groups':[{'id':'fixture','keywords':['sample topic','another topic'],'context':'fixture'}]})
        self.check(production=False,cap=None)
        self.check(cap=60)
        self.b.province='Jawa Timur';self.db.flush()
        self.check()
    def test_explicit_cap_is_preserved(self):
        import json
        self.meta['development_credit_cap']=60
        self.run.query_json=json.dumps(self.meta);self.db.flush()
        with self.assertRaises(ValueError):self.check(cap=60)
        self.check({**self.body,'max_credits':80},cap=60)
