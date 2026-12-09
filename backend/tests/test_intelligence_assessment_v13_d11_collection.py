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


class ProductionSavedReuseTests(unittest.TestCase):
    def test_only_exact_complete_production_export_is_eligible(self):
        from app.prism_discover import eligible_saved_collection
        params={'groups':[{'keywords':['sample'],'context':'sample'}],'platforms':['instagram'],'period':'30d','limit':5000,'depth':'deep','pages_per_platform':10}
        meta={'body':{**params,'max_credits':500},'full_collection':True,'full_export_complete':True}
        self.assertTrue(eligible_saved_collection(meta,params,True))
        for change in ({'full_export_complete':False},{'provider_limit_reached':True},{'provider_stop_reason':'max_credits'},{'development_credit_cap':50},{'submission_uncertain':True},{'continuation_uncertain':True},{'full_export_cursor':'cursor'},{'local_reuse':True},{'continuation_plan':{'pending':True}}):
            with self.subTest(change=change):
                self.assertFalse(eligible_saved_collection({**meta,**change},params,True))
        self.assertFalse(eligible_saved_collection(meta,{**params,'period':'7d'},True))
        self.assertFalse(eligible_saved_collection(meta,{**params,'since_watermark':'new'},True))
        self.assertFalse(eligible_saved_collection(meta,params,True,50))
        self.assertFalse(eligible_saved_collection(meta,params,False))

    def test_identical_complete_bounded_export_only(self):
        from app.prism_discover import eligible_saved_collection
        params={'groups':[{'keywords':['sample'],'context':'sample'}],'platforms':['instagram'],
                'period':'30d','limit':5000,'depth':'deep','pages_per_platform':1,'max_credits':100}
        meta={'body':params,'full_collection':True,'full_export_complete':True,'development_credit_cap':100}
        self.assertTrue(eligible_saved_collection(meta,params,True,100))
        self.assertFalse(eligible_saved_collection(meta,params,True))
        self.assertFalse(eligible_saved_collection(meta,{**params,'max_credits':101},True,101))
        self.assertFalse(eligible_saved_collection(meta,{**params,'pages_per_platform':2},True,100))
        self.assertFalse(eligible_saved_collection(meta,{**params,'period':'7d'},True,100))
        self.assertFalse(eligible_saved_collection(meta,{**params,'max_credits':99},True,100))
        for changes in ({'development_credit_cap':True},{'development_credit_cap':None},
                        {'provider_limit_reached':True},{'provider_stop_reason':'max_credits'},
                        {'full_export_complete':False},{'export_incomplete':True},
                        {'full_export_cursor':'next'},{'continuation_uncertain':True},
                        {'submission_uncertain':True},{'local_reuse':True},
                        {'continuation_plan':{'pending':True}}):
            with self.subTest(changes=changes):
                self.assertFalse(eligible_saved_collection({**meta,**changes},params,True,100))

    def test_authorized_production_reuse_does_not_copy_assessments_or_charge(self):
        import json,sys
        from types import ModuleType
        from sqlalchemy import create_engine
        from sqlalchemy.orm import Session
        from app.db import Base
        from app.models import MonitoringCampaign,CampaignRun,SocialListeningRun,SocialListeningResult,CampaignEvidence,EvidenceAssessment
        from app.prism_discover import search_snapshot,snapshot_signature,recent_reuse_offer,reuse_collection
        engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            a=MonitoringCampaign(name='Fixture A',created_by='1',status='DRAFT',province='Jawa Barat',primary_keywords_json='["sample"]',platforms_json='["instagram"]')
            b=MonitoringCampaign(name='Fixture B',created_by='1',status='DRAFT',province='Jawa Barat',primary_keywords_json='["sample"]',platforms_json='["instagram"]')
            db.add_all([a,b]);db.flush()
            run=SocialListeningRun(provider='SOCIALCRAWL_PRISM',status='COMPLETED',provider_request_id='run_fixture',result_count=1,credits_used=45)
            db.add(run);db.flush()
            post=SocialListeningResult(run_id=run.id,text_content='sample topic')
            db.add(post);db.flush()
            db.add(CampaignRun(campaign_id=a.id,social_listening_run_id=run.id,triggered_by='PRISM_DISCOVER'))
            db.add(CampaignEvidence(campaign_id=a.id,result_id=post.id,match_method='PRISM_DISCOVER'))
            params={'groups':[{'keywords':['sample']}],'platforms':['instagram'],'period':'30d','limit':5000}
            meta={'full_collection':True,'full_export_complete':True,'province':'Jawa Barat','regency_city':'','body':{**params,'max_credits':45},
                  'query_revision':snapshot_signature(search_snapshot(a)),'assessment_result_ids':[post.id],
                  'collection_diagnostics':{'accepted_boolean_matches':1}}
            run.query_json=json.dumps(meta);db.commit()
            # Scope logic itself has separate tests. Inject authorized source scope
            # so this fixture isolates reuse eligibility and write-side provenance.
            radar=ModuleType('app.smart_radar')
            from unittest.mock import Mock
            radar.invalidate_dashboard_cache=Mock()
            with patch.dict(sys.modules,{'app.smart_radar':radar}),patch('app.prism_discover.allowed',return_value=True),patch('app.socialcrawl._result_in_scope',return_value=True),patch('app.prism_discover.call') as provider,patch('app.inbox_read_cache.invalidate'):
                offer,_,_=recent_reuse_offer(db,{'id':'1'},b,params,production=True)
                self.assertEqual(offer['posts'],1)
                meta['collection_diagnostics']['identity_conflict_occurrences']=1
                run.query_json=json.dumps(meta);db.commit()
                self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0])
                meta['collection_diagnostics'].pop('identity_conflict_occurrences')
                run.query_json=json.dumps(meta);db.commit()
                # Valid saved signature does not override missing original scope.
                for scope in ({'province':'Jawa Timur','regency_city':''},{'province':'Jawa Barat','regency_city':None}):
                    run.query_json=json.dumps({**meta,**scope});db.commit()
                    self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0])
                    with self.assertRaises(ValueError):
                        reuse_collection(db,{'id':'1'},b,params,{'source_run_id':run.id},production=True)
                run.query_json=json.dumps(meta);db.commit()
                # A link to a different original provider run must also have
                # compatible immutable provenance, not merely a valid link.
                original=SocialListeningRun(provider='SOCIALCRAWL',status='COMPLETED',query_json='{}')
                db.add(original);db.flush();post.run_id=original.id;db.commit()
                self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0])
                original.query_json=json.dumps({'province':'Jawa Timur','regency_city':''});db.commit()
                self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0])
                original.query_json=json.dumps({'province':'Jawa Barat','regency_city':''});db.commit()
                self.assertEqual(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0]['posts'],1)
                capped_params={**params,'max_credits':100}
                capped_meta={**meta,'body':capped_params,'development_credit_cap':100}
                run.credits_used=100;run.query_json=json.dumps(capped_meta);db.commit()
                self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,capped_params,production=True,development_cap=100)[0])
                run.credits_used=47;db.commit()
                self.assertIsNone(recent_reuse_offer(db,{'id':'1'},b,params,production=True)[0])
                capped_offer,_,_=recent_reuse_offer(db,{'id':'1'},b,capped_params,production=True,development_cap=100)
                self.assertEqual(capped_offer['coverage'],'BOUNDED_QA_EXPORT')
                result=reuse_collection(db,{'id':'1'},b,capped_params,{'source_run_id':run.id},production=True,development_cap=100)
                self.assertEqual(result['coverage'],'BOUNDED_QA_EXPORT')
                self.assertFalse(result['unrestricted_coverage'])
                receipt=json.loads(db.get(SocialListeningRun,result['run_id']).query_json)
                self.assertEqual(receipt['development_credit_cap'],100)
                self.assertEqual(receipt['reuse_coverage'],'BOUNDED_QA_EXPORT')
                self.assertEqual(result['credits_used'],0)
                self.assertEqual(db.query(CampaignEvidence).filter_by(campaign_id=b.id).count(),1)
                self.assertEqual(db.query(EvidenceAssessment).filter_by(campaign_id=b.id).count(),0)
                self.assertFalse(db.get(SocialListeningRun,result['run_id']).provider_request_id)
                provider.assert_not_called()
        engine.dispose()


class SourceIdentityConflictTests(unittest.TestCase):
    def row(self,rid,provider='SOCIALCRAWL',platform='instagram',kind='post',source='id-1',url='https://example.org/post/1'):
        from types import SimpleNamespace
        return SimpleNamespace(id=rid,provider=provider,platform=platform,content_type=kind,provider_result_id=source,canonical_url=url)
    def test_same_key_multiple_stored_rows_are_ambiguous(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys,ambiguous,remember
        a=self.row(1);b=self.row(2)
        index=index_rows([a,b])
        self.assertTrue(ambiguous(index,row_keys(a)))
        self.assertIsNone(pick(index,row_keys(a)))
        remember(index,row_keys(a),a)
        self.assertIsNone(pick(index,row_keys(a)))
    def test_disagreeing_id_and_url_never_merge(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys,ambiguous
        a=self.row(1,url='https://example.org/post/other')
        b=self.row(2,source='id-2')
        incoming=self.row(3)
        index=index_rows([a,b])
        self.assertTrue(ambiguous(index,row_keys(incoming)))
        self.assertIsNone(pick(index,row_keys(incoming)))
    def test_cross_provider_url_only_and_record_kind(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys
        a=self.row(1)
        index=index_rows([a])
        self.assertIs(pick(index,row_keys(self.row(2,provider='SOCIALCRAWL_PRISM',source='other'))),a)
        self.assertIsNone(pick(index,row_keys(self.row(3,provider='SOCIALCRAWL_PRISM',url=''))))
        self.assertIsNone(pick(index,row_keys(self.row(4,kind='comment'))))
        self.assertIsNone(pick(index,row_keys(self.row(5,platform='youtube'))))
    def test_no_source_identity_is_not_a_match(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys
        a=self.row(1,source='',url='')
        self.assertIsNone(pick(index_rows([a]),row_keys(a)))


class ContradictoryIdentityTests(unittest.TestCase):
    def test_single_match_with_conflicting_id_or_url_is_not_reused(self):
        from types import SimpleNamespace
        from app.collection_identity_v13 import index_rows,pick,ambiguous,source_keys
        row=SimpleNamespace(id=1,provider='SOCIALCRAWL',platform='instagram',content_type='post',provider_result_id='a',canonical_url='https://example.org/p/a')
        index=index_rows([row])
        for rid,url in [('b','https://example.org/p/a'),('a','https://example.org/p/b')]:
            keys=source_keys('SOCIALCRAWL','instagram','post',rid,url)
            self.assertIsNone(pick(index,keys));self.assertTrue(ambiguous(index,keys))
        keys=source_keys('SOCIALCRAWL_PRISM','instagram','post','b','https://example.org/p/a')
        self.assertIs(pick(index,keys),row);self.assertFalse(ambiguous(index,keys))


class AlternateProviderIdentityTests(unittest.TestCase):
    def test_exact_permalink_and_complete_unchanged_snapshot_required(self):
        from types import SimpleNamespace
        from app.collection_identity_v13 import source_keys,index_rows,pick,ambiguous
        row=SimpleNamespace(id=1,provider='SOCIALCRAWL',platform='instagram',content_type='post',provider_result_id='a',canonical_url='https://example.org/p/a',text_content='Original text',observed_handle='@fixture',published_at='2026-11-01T00:00:00Z')
        index=index_rows([row]);keys=source_keys('SOCIALCRAWL','instagram','post','b',row.canonical_url)
        snapshot={'text_content':row.text_content,'observed_handle':'fixture','published_at':row.published_at}
        self.assertIs(pick(index,keys,snapshot),row);self.assertFalse(ambiguous(index,keys,snapshot))
        for changed in ({'text_content':'Edited text'},{'observed_handle':'other'},{'published_at':''}):
            self.assertIsNone(pick(index,keys,{**snapshot,**changed}))
        self.assertIsNone(pick(index,source_keys('SOCIALCRAWL','instagram','post','a','https://example.org/p/b'),snapshot))
        self.assertIsNone(pick(index,source_keys('SOCIALCRAWL','instagram','comment','b',row.canonical_url),snapshot))


class ScopeIdentityTests(unittest.TestCase):
    def test_explicit_scope_does_not_infer_national_from_legacy_metadata(self):
        from app.collection_identity_v13 import explicit_scope
        for metadata in ({},{'province':''},{'province':None,'regency_city':''},
                         {'province':'','regency_city':'Bandung'},[]):
            self.assertIsNone(explicit_scope(metadata))
        self.assertEqual(explicit_scope({'province':'','regency_city':''}),('',''))
        self.assertEqual(explicit_scope({'province':' Jawa Barat ','regency_city':''}),('jawa barat',''))
    def test_scoped_identity_candidates_do_not_compete_across_regions(self):
        import json
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app.collection_identity_v13 import scoped_rows
        rows=[SimpleNamespace(id=i,run_id=i) for i in range(1,5)]
        db=Mock()
        db.get.side_effect=lambda model,rid:SimpleNamespace(query_json=json.dumps(
            {1:{'province':'','regency_city':''},2:{'province':'Jawa Barat','regency_city':''},3:{}}[rid]))
        cache={}
        self.assertEqual([x.id for x in scoped_rows(db,rows,4,('jawa barat',''),cache)],[2,4])
        self.assertEqual([x.id for x in scoped_rows(db,rows,4,('',''),cache)],[1,4])
        self.assertEqual([x.id for x in scoped_rows(db,rows,4,None,cache)],[4])
        self.assertEqual(db.get.call_count,3)


class CaptureVersionTests(unittest.TestCase):
    def fixture(self,id,text='original',handle='@fixture',published='2026-11-01T00:00:00Z',url='https://example.org/p/one'):
        from types import SimpleNamespace
        return SimpleNamespace(id=id,provider='SOCIALCRAWL',platform='instagram',content_type='post',
            provider_result_id='one',canonical_url=url,text_content=text,observed_handle=handle,published_at=published)

    def test_known_changes_preserve_distinct_capture(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys,ambiguous
        old=self.fixture(1)
        for changed in (self.fixture(2,text='edited'),self.fixture(2,handle='@different'),self.fixture(2,published='2026-11-02T00:00:00Z')):
            self.assertIsNone(pick(index_rows([old]),row_keys(changed),vars(changed)))
            self.assertTrue(ambiguous(index_rows([old]),row_keys(changed),vars(changed)))

    def test_unique_complete_version_reused_without_discarding_other_version(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys
        old=self.fixture(1);new=self.fixture(2,text='edited')
        index=index_rows([old,new])
        self.assertIs(pick(index,row_keys(new),vars(new)),new)
        self.assertIs(pick(index,row_keys(old),vars(old)),old)
        self.assertIsNone(pick(index,row_keys(new),{**vars(new),'published_at':''}))
        self.assertIsNone(pick(index_rows([old,new,self.fixture(3,text='edited')]),row_keys(new),vars(new)))
        self.assertIsNone(pick(index_rows([old,new,self.fixture(3,url='https://example.org/p/conflicting')]),row_keys(new),vars(new)))

    def test_missing_input_does_not_claim_snapshot_difference(self):
        from app.collection_identity_v13 import index_rows,pick,row_keys
        old=self.fixture(1)
        self.assertIs(pick(index_rows([old]),row_keys(old),{'text_content':'','observed_handle':'','published_at':''}),old)
