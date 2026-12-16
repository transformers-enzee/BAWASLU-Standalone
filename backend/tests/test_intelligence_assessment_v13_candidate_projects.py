"""Isolated candidate Project association and cost boundary regressions."""
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import create_engine,text
from sqlalchemy.orm import Session
from app.db import Base
from app.models import MonitoringCampaign,WatchlistItem,CampaignEvidence,SocialListeningRun,SocialListeningResult
from app.registry import registry_action
from app.campaigns import campaign_action
from app.candidate_projects_v13 import guard_collection

class CandidateProjectsTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        sql=Path(__file__).resolve().parents[2]/'docs/architecture/PROPOSED-DEV1-CANDIDATE-PROJECTS.sql'
        with self.engine.begin() as conn:
            for statement in sql.read_text().split(';'):
                if statement.strip():conn.execute(text(statement))
        self.db=Session(self.engine)
        self.p={'id':'1','name':'Fixture','status':'Active','role':'Provincial Administrator',
                'geographic_scope':'Province','province':'Jawa Barat','permissions':{
                    'view_intelligence':True,'manage_watchlist':True,'add_intelligence':True}}
        self.w=WatchlistItem(name='Example Person',type='Candidate',province='Jawa Barat',status='Active',candidate_aliases_json='["Pak Wowo","Wowo"]')
        self.db.add(self.w);self.db.commit()
        self.flags=patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'true'})
        self.flags.start()
    def tearDown(self):
        self.flags.stop();self.db.close();self.engine.dispose()
    def action(self,verb,data=None,p=None):
        return registry_action(self.db,p or self.p,verb,data or {},str(self.w.id))
    def create(self):
        return self.action('createCandidateProject',{'confirmed':True,'platforms':['instagram']})
    def test_create_sync_and_pause_without_provider(self):
        with patch('app.prism_discover.call') as provider:
            self.assertEqual(self.action('candidateProjectStatus')['state'],'NOT_LINKED')
            with self.assertRaises(ValueError):self.action('createCandidateProject')
            result=self.create()
            self.assertEqual(result['state'],'READY')
            self.assertFalse(result['paid_provider_called'])
            cid=int(result['project']['id']);c=self.db.get(MonitoringCampaign,cid)
            self.assertEqual(json.loads(c.primary_keywords_json),['Example Person','Pak Wowo','Wowo'])
            self.assertEqual(c.status,'DRAFT')
            with self.assertRaises(ValueError):self.create()
            guard_collection(self.db,c,self.p)
            with self.assertRaises(ValueError):guard_collection(self.db,c,self.p,legacy=True)
            with self.assertRaises(ValueError):campaign_action(self.db,self.p,'updateCampaign',{'primary_keywords':['unrelated']},str(cid))
            self.db.rollback()
            self.w.candidate_aliases_json='["Pak Wowo","New Alias"]';self.db.commit()
            self.assertEqual(self.action('candidateProjectStatus')['state'],'KEYWORDS_STALE')
            with self.assertRaises(ValueError):guard_collection(self.db,c,self.p)
            with self.assertRaises(ValueError):self.action('syncCandidateProject',{'expected_revision':0})
            synced=self.action('syncCandidateProject',{'expected_revision':1})
            self.assertEqual(synced['project']['revision'],2)
            self.assertEqual(synced['project']['keywords'],['Example Person','Pak Wowo','New Alias'])
            campaign_action(self.db,self.p,'updateCampaign',{'status':'PAUSED'},str(cid))
            self.assertEqual(self.action('candidateProjectStatus')['state'],'PAUSED')
            with self.assertRaises(ValueError):guard_collection(self.db,c,self.p)
            campaign_action(self.db,self.p,'updateCampaign',{'status':'DRAFT'},str(cid))
            self.w.status='Inactive';self.db.commit()
            with self.assertRaises(ValueError):guard_collection(self.db,c,self.p)
            provider.assert_not_called()
    def test_signed_candidate_credit_cap_without_development_flag(self):
        """Only a linked Candidate Project may select a capped provider plan.

        Preview is free, start is queued after the same signed preview and
        explicit credit consent, and no provider collection runs during QA.
        """
        from app.prism_discover import action as discover,validate_development_cap
        created=self.create()
        cid=created['project']['id']
        info={'valid':True,'estimate':{'min_max_credits':2},'suggested_max_credits':20}
        with patch.dict(os.environ,{'BAWASLU_DEV1_QA_CREDIT_OPTIONS':'0',
                'BAWASLU_DEV1_QA_DEFAULT_CREDIT_CAP':''}),patch('app.prism_discover.call',
                return_value=(info,{})) as provider:
            with self.assertRaises(ValueError):
                validate_development_cap(5,True)
            with self.assertRaises(ValueError):
                discover(self.db,self.p,'campaignDiscoverStart',
                    {'production_collection':True,'confirm_cost':True},cid)
            self.db.rollback()
            settings={'production_collection':True,'development_budget_mode':'CAPPED',
                'development_credit_cap':5,'search_pages':1}
            preview=discover(self.db,self.p,'campaignDiscoverPreview',settings,cid)
            self.assertFalse(preview['paid_collection_blocked'])
            self.assertTrue(preview['candidate_credit_limit_required'])
            self.assertTrue(preview['development_credit_options'])
            self.assertEqual(preview['credit_cap'],5)
            self.assertEqual(preview['development_budget_mode'],'CAPPED')
            self.assertIsNotNone(preview['signature'])
            with self.assertRaises(ValueError):
                discover(self.db,self.p,'campaignDiscoverStart',
                    {**settings,'confirmed_credit_estimate':6,
                        'signature':preview['signature'],'confirm_cost':True},cid)
            self.db.rollback()
            result=discover(self.db,self.p,'campaignDiscoverStart',
                {**settings,'confirmed_credit_estimate':5,
                    'signature':preview['signature'],'confirm_cost':True},cid)
            self.assertEqual(result['status'],'QUEUED')
            self.assertEqual(result['credit_cap'],5)
            run=self.db.get(SocialListeningRun,result['run_id'])
            body=json.loads(run.query_json)['body']
            self.assertEqual(body['max_credits'],5)
            self.assertEqual(body['pages_per_platform'],1)
            self.assertEqual(provider.call_count,3)
            self.assertTrue(all(call.args[2].get('dry_run') is True for call in provider.call_args_list))

    def test_collection_coverage_edit_preserves_candidate_keywords(self):
        with patch('app.prism_discover.call') as provider:
            initial=self.create();cid=initial['project']['id']
            self.assertEqual(initial['project']['platforms'],['instagram'])
            self.assertIn('youtube',initial['supported_platforms'])
            campaign_action(self.db,self.p,'updateCampaign',{'platforms':['youtube'],'language':'id','date_from':'2026-11-01','date_to':'2026-11-30'},cid)
            result=self.action('candidateProjectStatus')
            self.assertEqual(result['project']['platforms'],['youtube'])
            self.assertEqual(result['project']['language'],'id')
            self.assertEqual(str(result['project']['date_from']),'2026-11-01')
            self.assertEqual(result['project']['keywords'],initial['project']['keywords'])
            self.assertEqual(result['state'],'READY')
            provider.assert_not_called()
    def test_equivalent_link_and_preserved_history(self):
        c=MonitoringCampaign(name='Existing exact project',created_by='1',province='Jawa Barat',status='DRAFT',
            primary_keywords_json='["Example Person","Pak Wowo","Wowo"]',platforms_json='["instagram"]')
        self.db.add(c);self.db.flush()
        run=SocialListeningRun(status='COMPLETED',query_json='{"province":"Jawa Barat"}')
        self.db.add(run);self.db.flush()
        source=SocialListeningResult(run_id=run.id,text_content='Example Person')
        self.db.add(source);self.db.flush()
        self.db.add(CampaignEvidence(campaign_id=c.id,result_id=source.id));self.db.commit()
        with self.assertRaises(ValueError):self.create()
        link=self.action('linkCandidateProject',{'campaign_id':str(c.id),'confirmed':True})
        self.assertEqual(link['project']['id'],str(c.id))
        self.assertEqual(self.db.query(CampaignEvidence).count(),1)
        campaign_action(self.db,self.p,'deleteCampaign',{'confirm_name':c.name},str(c.id))
        self.assertEqual(self.action('candidateProjectStatus')['state'],'NOT_LINKED')
        self.assertEqual(self.db.query(CampaignEvidence).count(),1)
        self.assertEqual(self.db.execute(text('SELECT count(*) FROM dev1_candidate_projects WHERE retired_at IS NOT NULL')).scalar(),1)
    def test_feature_permission_scope_and_old_paths_fail_closed(self):
        with patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'false'}):
            self.assertFalse(self.action('candidateProjectStatus')['available'])
            with self.assertRaises(ValueError):self.create()
        denied={**self.p,'permissions':{**self.p['permissions'],'add_intelligence':False}}
        with self.assertRaises(PermissionError):self.action('createCandidateProject',{'confirmed':True},p=denied)
        with self.assertRaises(PermissionError):self.action('candidateProjectStatus',p={**self.p,'province':'Jawa Timur'})
        result=self.create();c=self.db.get(MonitoringCampaign,int(result['project']['id']))
        with patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'false'}):
            with self.assertRaises(ValueError):guard_collection(self.db,c,self.p)
        with patch('app.prism_discover.call') as provider:
            from app.prism_discover import action
            self.w.candidate_aliases_json='["New Alias"]';self.db.commit()
            with self.assertRaises(ValueError):action(self.db,self.p,'campaignDiscoverPreview',{},str(c.id))
            with self.assertRaises(ValueError):action(self.db,self.p,'campaignDiscoverStart',{},str(c.id))
            provider.assert_not_called()


    def test_preview_while_activation_disabled_is_free_and_nonmutating(self):
        with patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'false'}),patch('app.prism_discover.call') as provider:
            c=MonitoringCampaign(name='Equivalent',created_by='1',province='Jawa Barat',status='PAUSED',
                primary_keywords_json='["Example Person","Pak Wowo","Wowo"]',platforms_json='["instagram"]')
            self.db.add(c);self.db.commit()
            result=self.action('candidateProjectSetupPreview',{'platforms':['instagram','youtube']})
            self.assertTrue(result['preview_only'])
            self.assertFalse(result['feature_enabled'])
            self.assertFalse(result['activation_authorized_by_preview'])
            self.assertFalse(result['writer_compatibility_verified'])
            self.assertEqual(result['approved_keywords'],['Example Person','Pak Wowo','Wowo'])
            self.assertEqual(result['equivalent_projects'][0]['id'],str(c.id))
            self.assertEqual(self.db.query(MonitoringCampaign).count(),1)
            self.assertEqual(self.db.execute(text('SELECT count(*) FROM dev1_candidate_projects')).scalar(),0)
            with self.assertRaises(ValueError):self.action('createCandidateProject',{'confirmed':True})
            with self.assertRaises(PermissionError):self.action('candidateProjectSetupPreview',p={**self.p,'province':'Jawa Timur'})
            provider.assert_not_called()

    def test_revision_checked_lifecycle_and_stale_aliases(self):
        with patch('app.prism_discover.call') as provider:
            created=self.create();cid=created['project']['id']
            paused=self.action('pauseCandidateProject',{'confirmed':True,'expected_revision':1})
            self.assertEqual(paused['state'],'PAUSED')
            self.assertEqual(paused['project']['revision'],2)
            with self.assertRaises(ValueError):self.action('resumeCandidateProject',{'confirmed':True,'expected_revision':1})
            self.w.candidate_aliases_json='["New Alias"]';self.db.commit()
            with self.assertRaises(ValueError):self.action('resumeCandidateProject',{'confirmed':True,'expected_revision':2})
            synced=self.action('syncCandidateProject',{'expected_revision':2})
            self.assertEqual(synced['project']['revision'],3)
            resumed=self.action('resumeCandidateProject',{'confirmed':True,'expected_revision':3})
            self.assertEqual(resumed['state'],'READY')
            self.assertEqual(resumed['project']['revision'],4)
            retired=self.action('retireCandidateProject',{'confirmed':True,'expected_revision':4,'confirm_name':resumed['project']['name']})
            self.assertEqual(retired['state'],'NOT_LINKED')
            self.assertEqual(self.db.get(MonitoringCampaign,int(cid)).status,'DELETED')
            self.assertEqual(self.db.execute(text('SELECT count(*) FROM dev1_candidate_projects WHERE retired_at IS NOT NULL')).scalar(),1)
            provider.assert_not_called()


    def test_legacy_account_link_cannot_bypass_candidate_project_guard(self):
        from app.candidate_project_compat_v13 import linked_project_exists,reject_linked_project
        from app.models import SourceAccount,WatchlistAccountSync
        from app.watchlist_auto import _claim
        result=self.create();cid=int(result['project']['id'])
        account=SourceAccount(watchlist_id=self.w.id,platform='instagram',handle='example',
            url='https://instagram.com/example',province='Jawa Barat')
        self.db.add(account);self.db.flush()
        self.db.add(WatchlistAccountSync(account_id=account.id,state='PENDING'))
        self.db.commit()
        self.assertTrue(linked_project_exists(self.db,cid))
        self.assertFalse(linked_project_exists(self.db,None))
        with patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'false',
                'SOCIALCRAWL_API_KEY':'fixture','BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'10'}),patch('app.prism_discover.call') as provider:
            with self.assertRaises(ValueError):reject_linked_project(self.db,cid)
            with self.assertRaises(ValueError):self.action('requestAccountFetch',{'account_id':str(account.id),'campaign_id':str(cid),'confirmed':True})
            self.assertFalse(_claim(self.db,account.id,manual=True,campaign_id=cid))
            self.assertEqual(self.db.get(WatchlistAccountSync,account.id).state,'PENDING')
            provider.assert_not_called()
        self.action('retireCandidateProject',{'expected_revision':1,'confirmed':True,'confirm_name':result['project']['name']})
        self.assertTrue(linked_project_exists(self.db,cid))
        with self.assertRaises(ValueError):reject_linked_project(self.db,cid)


    def test_generic_project_edits_invalidate_stale_watchlist_revision(self):
        with patch('app.prism_discover.call') as provider:
            created=self.create();cid=created['project']['id']
            campaign_action(self.db,self.p,'updateCampaign',{'platforms':['youtube']},cid)
            edited=self.action('candidateProjectStatus')
            self.assertEqual(edited['project']['revision'],2)
            with self.assertRaises(ValueError):
                self.action('pauseCandidateProject',{'confirmed':True,'expected_revision':1})
            self.db.rollback()
            campaign_action(self.db,self.p,'updateCampaign',{'status':'PAUSED'},cid)
            self.assertEqual(self.action('candidateProjectStatus')['project']['revision'],3)
            self.w.candidate_aliases_json='["New Alias"]';self.db.commit()
            with self.assertRaises(ValueError):
                campaign_action(self.db,self.p,'updateCampaign',{'status':'DRAFT'},cid)
            self.db.rollback()
            self.assertEqual(self.db.get(MonitoringCampaign,int(cid)).status,'PAUSED')
            self.assertEqual(self.action('candidateProjectStatus')['project']['revision'],3)
            self.action('syncCandidateProject',{'expected_revision':3})
            campaign_action(self.db,self.p,'updateCampaign',{'status':'DRAFT'},cid)
            result=self.action('candidateProjectStatus')
            self.assertEqual(result['state'],'READY')
            self.assertEqual(result['project']['revision'],5)
            provider.assert_not_called()

    def test_collection_binding_invalidated_by_lifecycle_revision(self):
        from app.candidate_projects_v13 import collection_binding,require_collection_binding
        initial=self.create()
        c=self.db.get(MonitoringCampaign,int(initial['project']['id']))
        binding=collection_binding(self.db,c)
        self.assertEqual(binding,{'watchlist_id':str(self.w.id),'revision':1})
        meta={'candidate_collection_binding':binding}
        self.assertEqual(require_collection_binding(self.db,c,meta),binding)
        with self.assertRaises(ValueError):require_collection_binding(self.db,c,{})
        self.action('pauseCandidateProject',{'confirmed':True,'expected_revision':1})
        self.action('resumeCandidateProject',{'confirmed':True,'expected_revision':2})
        with self.assertRaises(ValueError):require_collection_binding(self.db,c,meta)
        fresh=collection_binding(self.db,c)
        self.assertEqual(fresh['revision'],3)
        require_collection_binding(self.db,c,{'candidate_collection_binding':fresh})

    def test_malformed_linked_configuration_remains_visible_and_blocks_collection(self):
        initial=self.create()
        c=self.db.get(MonitoringCampaign,int(initial['project']['id']))
        c.platforms_json='invalid json';self.db.commit()
        status=self.action('candidateProjectStatus')
        self.assertEqual(status['state'],'PLATFORM_REVIEW_REQUIRED')
        self.assertEqual(status['project']['platforms'],[])
        with self.assertRaises(ValueError):guard_collection(self.db,c,self.p)
        from app.campaigns import _view
        self.assertTrue(_view(self.db,c,self.p)['platform_review_required'])
        self.assertEqual(_view(self.db,c,self.p)['platforms'],[])
        with self.assertRaises(ValueError):campaign_action(self.db,self.p,'updateCampaign',{'language':'id'},str(c.id))
        self.db.rollback()
        with self.assertRaises(ValueError):campaign_action(self.db,self.p,'updateCampaign',{'platforms':[{}]},str(c.id))
        self.db.rollback()
        self.assertEqual(c.platforms_json,'invalid json')
        repaired=campaign_action(self.db,self.p,'updateCampaign',{'platforms':['youtube']},str(c.id))
        self.assertFalse(repaired['campaign']['platform_review_required'])
        self.assertEqual(repaired['campaign']['platforms'],['youtube'])
        self.assertEqual(self.action('candidateProjectStatus')['state'],'READY')

    def test_held_project_rejects_legacy_single_and_topic_processing(self):
        initial=self.create();cid=initial['project']['id']
        with patch.dict(os.environ,{'BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS':json.dumps([int(cid)])}),patch('app.prism_discover.httpx.Client') as client:
            for action in ('campaignSingleAssessmentPreview','campaignSingleAssessmentStart','campaignSingleReanalysisPreview','campaignSingleReanalysisStart','campaignTopicRefresh'):
                with self.assertRaisesRegex(ValueError,'Legacy assessment is held'):
                    campaign_action(self.db,self.p,action,{'result_id':'1','confirm_ai_cost':True},cid)
            from app.prism_discover import enrich
            enrich(self.db,self.db.get(MonitoringCampaign,int(cid)),[])
            client.assert_not_called()

    def test_ordinary_project_update_does_not_create_candidate_association(self):
        c=MonitoringCampaign(name='Ordinary monitoring',created_by='1',province='Jawa Barat',
            status='DRAFT',primary_keywords_json='["Topic"]',platforms_json='["instagram"]')
        self.db.add(c);self.db.commit()
        campaign_action(self.db,self.p,'updateCampaign',{'status':'PAUSED'},str(c.id))
        self.assertEqual(c.status,'PAUSED')
        self.assertEqual(self.db.execute(text('SELECT count(*) FROM dev1_candidate_projects')).scalar(),0)


    def test_preview_canonicalizes_legacy_x_alias_without_collection(self):
        with patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'false'}),patch('app.prism_discover.call') as provider:
            result=self.action('candidateProjectSetupPreview',{'platforms':['twitter','instagram','twitter-ai-search','facebook']})
            self.assertEqual(result['platforms'],['twitter-ai-search','instagram','facebook'])
            self.assertNotIn('twitter',result['supported_platforms'])
            self.assertEqual(result['supported_platforms'].count('twitter-ai-search'),1)
            self.assertEqual(result['plan_fingerprint'],self.action('candidateProjectSetupPreview',{'platforms':['twitter-ai-search','instagram','facebook']})['plan_fingerprint'])
            self.assertEqual(self.db.query(MonitoringCampaign).count(),0)
            provider.assert_not_called()


    def test_reviewed_setup_requires_current_fingerprint_and_preserves_coverage(self):
        with patch('app.prism_discover.call') as provider:
            plan=self.action('candidateProjectSetupPreview',{'platforms':['instagram','facebook']})
            with self.assertRaises(ValueError):
                self.action('createCandidateProject',{'confirmed':True,'platforms':['youtube'],
                    'plan_fingerprint':plan['plan_fingerprint']})
            self.db.rollback()
            self.assertEqual(self.db.query(MonitoringCampaign).count(),0)
            self.w.candidate_aliases_json='["New Alias"]';self.db.commit()
            with self.assertRaises(ValueError):
                self.action('createCandidateProject',{'confirmed':True,'platforms':['instagram','facebook'],
                    'plan_fingerprint':plan['plan_fingerprint']})
            self.db.rollback()
            fresh=self.action('candidateProjectSetupPreview',{'platforms':['instagram','facebook']})
            created=self.action('createCandidateProject',{'confirmed':True,'platforms':['instagram','facebook'],
                'plan_fingerprint':fresh['plan_fingerprint']})
            self.assertEqual(created['project']['platforms'],['instagram','facebook'])
            self.assertEqual(created['project']['keywords'],['Example Person','New Alias'])
            self.assertEqual(created['project']['status'],'DRAFT')
            self.assertFalse(created['paid_provider_called'])
            provider.assert_not_called()


    def test_link_and_registry_sync_clear_inherited_legacy_schedule(self):
        from datetime import datetime
        c=MonitoringCampaign(name='Existing exact project',created_by='1',province='Jawa Barat',status='DRAFT',
            primary_keywords_json='["Example Person","Pak Wowo","Wowo"]',platforms_json='["instagram"]',
            next_run_at=datetime(2026,12,4,1,0))
        self.db.add(c);self.db.commit()
        with patch('app.prism_discover.call') as provider:
            linked=self.action('linkCandidateProject',{'confirmed':True,'campaign_id':str(c.id)})
            self.assertEqual(linked['state'],'READY')
            self.assertIsNone(c.next_run_at)
            c.next_run_at=datetime(2026,12,4,2,0)
            self.w.candidate_aliases_json='["Updated Alias"]';self.db.commit()
            synced=self.action('syncCandidateProject',{'expected_revision':1})
            self.assertEqual(synced['project']['keywords'],['Example Person','Updated Alias'])
            self.assertIsNone(c.next_run_at)
            provider.assert_not_called()
