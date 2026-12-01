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
