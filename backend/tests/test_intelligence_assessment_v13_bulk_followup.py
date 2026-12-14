"""Bulk-release regressions discovered by the assessment-core unittest gate."""
import json
import os
import unittest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import WatchlistItem,SourceAccount,WatchlistAccountSync,SocialListeningRun,SocialListeningProviderUsage,WatchlistAccountEvidence

class BulkFollowupTests(unittest.TestCase):
    def test_native_instagram_diagnostic_reports_author_conflicts_without_raw_identity(self):
        from app.watchlist_instagram_probe import summarize,ENDPOINT
        env={'success':True,'endpoint':ENDPOINT,'request_id':'fixture-native',
             'credits_used':1,'data':{'items':[
                 {'post':{'author':{'username':'example','id':'123'}}},
                 {'post':{'author':{'username':'other_fixture_author'},'ext':{'author_id':'456'}}},
                 {'post':{'platform':'facebook','author':{'username':'example'}}}
             ]},'pagination':{'has_more':True,'next_cursor':'secret-fixture-cursor'}}
        result=summarize(env,'example','123')
        assert result['returned_items']==3 and result['author_identity_matches']==1
        assert result['reasons']=={'EXACT_AUTHOR_HANDLE':1,'AUTHOR_HANDLE_CONFLICT':1,'SOURCE_PLATFORM_CONFLICT':1}
        assert result['rejected_author_fields']['POST_EXT_AUTHOR_ID:DIFFERENT']==1
        assert result['cursor_present'] is True
        output=json.dumps(result)
        assert 'other_fixture_author' not in output and 'secret-fixture-cursor' not in output

    def test_routine_account_report_timeline_uses_saved_fields_without_inventing_participant(self):
        from copy import deepcopy
        from app.incident_correlation_v13 import activity_publication_timeline,preview_current_links
        quote='Menerima para tamu di Balai Kota.'
        a={'source_id':'793','source_digest':'fixture-digest','assessment_profile':'REGISTERED_ACCOUNT_ACTIVITY',
           'verification_status':'NOT_SELECTED','output_quality':'FORMAT_VALID','screening':'NOT_APPLICABLE',
           'requires_human_review':False,'differences':[],'review_reasons':[],
           'verification_selection':{'mandatory':False,'quality_sample':False},
           'candidate_identity':{'status':'MATCHED','canonical_candidate_ids':['candidate:6'],
              'attribution_disagreement':False,'requires_identity_review':False,
              'candidates':[{'candidate_id':'candidate:6',
                 'relationships':[{'type':'REGISTERED_CHANNEL','status':'ACCOUNT_LINK_ONLY_NOT_PERSONAL_AUTHORSHIP'}],
                 'references':[{'method':'REGISTERED_ACCOUNT_EVIDENCE_LINK','source':'CHANNEL'}]}]},
           'fields':{'activity_type':{'value':'OFFICIAL_DUTY','quote':quote},
                     'activity_summary':{'value':'The account reports receiving guests.','quote':quote}},
           'incident_context':{'activities':[],'locations':[{'role':'ACTIVITY','status':'SINGLE_ASSESSOR_UNVERIFIED',
              'resolution':'MATCHED','source_quotes':[{'assessor':'PRIMARY','quote':quote}],
              'options':[{'province_code':'31','regency_city_code':None,'province':'DKI Jakarta','regency_city':None}]}]}}
        p={'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','available':True,'publication_authorized':False,
           'scope_id':'watchlist:6:actor:1','run_id':'fixture-run','revision':3,'published_at':'2026-10-30T12:47:00Z','assessment':a}
        out=activity_publication_timeline([p],candidate_id='candidate:6')
        assert len(out['entries'])==1
        entry=out['entries'][0]
        assert entry['status']=='SINGLE_ASSESSOR_UNVERIFIED' and entry['attribution_basis']=='REGISTERED_ACCOUNT_REPORT'
        assert entry['personal_participation_verified'] is False and entry['activity_date'] is None
        assert entry['source_quote']==quote and entry['publication_date']=='2026-10-30'
        assert entry['reported_location_context']['province']=='DKI Jakarta'
        assert entry['location_context_status']=='SAME_QUOTE_SINGLE_ASSESSOR'
        assert entry['activity_location_verified'] is False and out['paid_provider_called'] is False
        assert preview_current_links([p])['activity_observations']==[]
        assert preview_current_links([p])['links']==[]
        for key,value in [('screening','POTENTIAL_VIOLATION'),('assessment_profile','THIRD_PARTY_COMPREHENSIVE'),
                          ('requires_human_review',True),('verification_status','ERROR')]:
            bad=deepcopy(p);bad['assessment'][key]=value
            assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
        bad=deepcopy(p);bad['assessment']['candidate_identity']['candidates'][0]['references']=[]
        assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
        bad=deepcopy(p);bad['assessment']['fields']['activity_summary']['quote']='Different quote'
        assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries']==[]
        for role in ('PUBLISHER','INCIDENT'):
            bad=deepcopy(p);bad['assessment']['incident_context']['locations'][0]['role']=role
            assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries'][0]['reported_location_context'] is None
        bad=deepcopy(p);bad['assessment']['incident_context']['locations'][0]['source_quotes'][0]['quote']='Different quote'
        assert activity_publication_timeline([bad],candidate_id='candidate:6')['entries'][0]['reported_location_context'] is None

    def test_assessment_inventory_recent_sources_are_distinct_and_scope_bound(self):
        from sqlalchemy import create_engine,text
        from app.assessment_lifecycle_v13 import AssessmentStore
        engine=create_engine('sqlite:///:memory:')
        with engine.begin() as conn:
            conn.execute(text('CREATE TABLE dev1_v13_assessment_runs (scope_id TEXT, source_id TEXT, created_at TEXT)'))
            for scope,source,date in [('watchlist:6:actor:1','793','2026-12-01'),('watchlist:6:actor:1','4053','2026-12-02'),
                                      ('watchlist:6:actor:1','793','2026-12-03'),('watchlist:6:actor:2','99','2026-12-04')]:
                conn.execute(text('INSERT INTO dev1_v13_assessment_runs VALUES (:s,:i,:d)'),{'s':scope,'i':source,'d':date})
        store=AssessmentStore(engine)
        assert store.recent_source_ids('watchlist:6:actor:1')==['793','4053']
        assert store.recent_source_ids('watchlist:6:actor:1',1)==['793']
        assert store.recent_source_ids('watchlist:6:actor:2')==['99']
        assert store.recent_source_ids('watchlist:7:actor:1')==[]
        engine.dispose()

    def test_two_exact_pilot_grants_do_not_authorize_a_third_or_changed_revision(self):
        from app.candidate_assessment_runner_v13 import exact_assessment_approved
        first={'actor_id':'1','watchlist_id':'6','result_id':'793','revision':3,'input_key':'a'*64}
        second={**first,'result_id':'4053','input_key':'b'*64}
        assert exact_assessment_approved([first,second],first)
        assert exact_assessment_approved([first,second],second)
        assert not exact_assessment_approved([first,second],{**second,'revision':4})
        assert not exact_assessment_approved([first,first],first)
        assert not exact_assessment_approved([first,second,{**first,'result_id':'999'}],first)

    def test_native_diagnostic_is_one_shot_and_never_advances_collection(self):
        from app.watchlist_native_diagnostic_v13 import action,EXECUTOR
        from app.watchlist_instagram_probe import ENDPOINT
        engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            actor={'id':'1','name':'Fixture','status':'Active','role':'National Administrator',
                   'geographic_scope':'Nationwide','permissions':{'view_intelligence':True,'manage_watchlist':True,'administration':True}}
            w=WatchlistItem(name='Example Person',type='Candidate',status='Active')
            db.add(w);db.flush()
            a=SourceAccount(watchlist_id=w.id,platform='instagram',handle='example',url='https://instagram.com/example')
            db.add(a);db.flush()
            db.add(WatchlistAccountSync(account_id=a.id,state='RECOVERY_REQUIRED',last_post_id='retained'))
            for _ in range(2):
                q={'account_id':a.id,'watchlist_id':w.id,'platform':'instagram','handle':'example','province':'','regency_city':'','campaign_id':None,
                    'watchlist_collection_progress':{'attribution_gap':True,'previous_checkpoint':'retained','returned_items':1,
                     'skipped_attribution':1,'attribution_reasons':{'AUTHOR_HANDLE_CONFLICT':1},'verified_profile_id':'123'}}
                run=SocialListeningRun(executed_by='watchlist-auto',status='PARTIAL',credits_used=1,result_count=0,query_json=json.dumps(q))
                db.add(run);db.flush()
            db.commit()
            data={'account_id':str(a.id),'hold_run_id':str(run.id),'confirmed':True}
            calls=[]
            def provider(params):
                calls.append(params)
                return {'success':True,'endpoint':ENDPOINT,'credits_used':1,
                    'data':{'items':[{'post':{'author':{'username':'example','id':'123'}}}]}}
            with patch.dict(os.environ,{'SOCIALCRAWL_API_KEY':'fixture','BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'10'}):
                self.assertEqual(action(db,actor,w.id,data)['state'],'READY')
                with self.assertRaises(ValueError):
                    action(db,actor,w.id,{**data,'confirmed':False},execute=True,client=provider)
                with self.assertRaises(PermissionError):
                    action(db,{**actor,'role':'Provincial Administrator'},w.id,data,execute=True,client=provider)
                receipt=action(db,actor,w.id,data,execute=True,client=provider)
                self.assertEqual(receipt['state'],'COMPLETED')
                self.assertEqual(receipt['summary']['author_identity_matches'],1)
                self.assertEqual(action(db,actor,w.id,data,execute=True,client=provider),receipt)
                self.assertEqual(len(calls),1)
                self.assertEqual(calls[0],{'handle':'example','max_pages':1,'max_credits':1})
                self.assertEqual(db.query(SocialListeningRun).filter_by(executed_by=EXECUTOR).count(),1)
                self.assertEqual(db.query(SocialListeningProviderUsage).filter_by(user_id=EXECUTOR).count(),1)
                self.assertEqual(db.query(WatchlistAccountEvidence).count(),0)
                self.assertEqual(db.get(WatchlistAccountSync,a.id).state,'RECOVERY_REQUIRED')
                self.assertEqual(db.get(WatchlistAccountSync,a.id).last_post_id,'retained')
        engine.dispose()


    def test_expired_diagnostic_reservations_remain_in_shared_account_budget(self):
        from datetime import datetime,timedelta
        from app.watchlist_auto import unresolved_native_diagnostic_credits
        engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            now=datetime.utcnow()
            for status,age,credits in [('RUNNING',25,1),('OUTCOME_UNCERTAIN',48,3),('COMPLETED',48,5),('RUNNING',1,1)]:
                db.add(SocialListeningRun(executed_by='watchlist-native-diagnostic',status=status,
                    executed_at=now-timedelta(hours=age),credits_used=credits))
            db.commit()
            self.assertEqual(unresolved_native_diagnostic_credits(db,now),4)
        engine.dispose()


    def test_facebook_documented_numeric_author_id_only_and_conflicts(self):
        from app.watchlist_author_v13 import profile_identity,post_attribution
        pid=profile_identity({'username':'example','id':'123456789'},'example')
        item={'author':{'username':None,'id':None},'ext':{'author_id':'123456789'}}
        def assess(post,platform='facebook',endpoint='/v1/facebook/profile/posts',profile=pid):
            return post_attribution(post,'example',profile,platform=platform,endpoint=endpoint)
        self.assertEqual(assess(item),(True,'EXACT_FACEBOOK_POST_AUTHOR_ID'))
        self.assertEqual(assess(item,platform='instagram'),(False,'AUTHOR_IDENTITY_MISSING'))
        self.assertEqual(assess(item,endpoint='/v1/facebook/group/posts'),(False,'AUTHOR_IDENTITY_MISSING'))
        self.assertEqual(assess(item,profile=''),(False,'AUTHOR_IDENTITY_MISSING'))
        self.assertEqual(assess({'ext':{'author_id':'abc'}},profile='abc'),(False,'AUTHOR_IDENTITY_MISSING'))
        self.assertEqual(assess({'ext':{'author_id':'987'}}),(False,'AUTHOR_ID_CONFLICT'))
        self.assertEqual(assess({**item,'author':{'username':'other'}}),(False,'AUTHOR_HANDLE_CONFLICT'))
        self.assertEqual(assess({**item,'author':{'id':'987'}}),(False,'AUTHOR_ID_FIELDS_CONFLICT'))

    def test_facebook_repair_requires_fresh_first_page_without_bypassing_holds(self):
        from copy import deepcopy
        from app.watchlist_auto import facebook_author_id_replay_required,continuation_for,restart_for
        engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            w=WatchlistItem(name='Example Person',type='Candidate',status='Active')
            db.add(w);db.flush()
            a=SourceAccount(watchlist_id=w.id,platform='facebook',handle='example',url='https://facebook.com/example')
            db.add(a);db.flush()
            state=WatchlistAccountSync(account_id=a.id,state='RECOVERY_REQUIRED',last_post_id='retained')
            db.add(state)
            p={'endpoint':'/v1/facebook/profile/posts','coverage_status':'PARTIAL','next_cursor':'fixture-cursor',
                'previous_checkpoint':'retained','verified_profile_id':'123456789','requires_recovery':True,
                'attribution_gap':True,'returned_items':3,'skipped_attribution':3,
                'attribution_reasons':{'AUTHOR_IDENTITY_MISSING':3},'author_field_diagnostics':{
                    **{f+':ABSENT':3 for f in ('AUTHOR_ID','AUTHOR_USERNAME','AUTHOR_HANDLE','POST_USERNAME','POST_HANDLE')},
                    'POST_EXT_AUTHOR_ID:MATCH':3}}
            q={'account_id':a.id,'watchlist_id':w.id,'platform':'facebook','handle':'example',
               'province':'','regency_city':'','campaign_id':None,'watchlist_collection_progress':p}
            run=SocialListeningRun(executed_by='watchlist-auto',status='PARTIAL',credits_used=2,
                result_count=0,query_json=json.dumps(q))
            db.add(run);db.commit()
            self.assertTrue(facebook_author_id_replay_required(q,'retained'))
            self.assertIsNone(continuation_for(db,a,state))
            self.assertEqual(restart_for(db,a,state),{'run_id':run.id,'mode':'RESTART_TERMINAL_GAP'})
            self.assertEqual(state.last_post_id,'retained')
            for changes in ({'provider_outcome_uncertain':True},{'attribution_reasons':{'AUTHOR_HANDLE_CONFLICT':3}},
                            {'verified_profile_id':''},{'previous_checkpoint':'different'},
                            {'author_field_diagnostics':{'POST_EXT_AUTHOR_ID:MATCH':2}}):
                altered=deepcopy(q);altered['watchlist_collection_progress'].update(changes)
                self.assertFalse(facebook_author_id_replay_required(altered,'retained'))
            self.assertFalse(facebook_author_id_replay_required({**q,'continuation_of':'prior'},'retained'))
            self.assertFalse(facebook_author_id_replay_required({**q,'platform':'instagram'},'retained'))
            run.status='RUNNING';db.commit()
            self.assertIsNone(restart_for(db,a,state))
        engine.dispose()


    def test_two_project_approval_batches_remain_exact_and_separate(self):
        from app.project_assessment_v13 import configured_project_grant,project_grant_approved
        from app.project_assessment_dispatch_v13 import batch_start_allowed
        from copy import deepcopy
        a={'actor_id':'1','campaign_id':'13','result_id':'2698','model':'fixture-model',
           'revision':1,'input_key':'a'*64,'previous_run_id':None}
        b={**a,'campaign_id':'14','result_id':'3112','input_key':'b'*64}
        second={**a,'result_id':'2700','input_key':'c'*64}
        grants={'13':[a,second],'14':[b]}
        self.assertEqual(configured_project_grant(grants,13),[a,second])
        self.assertEqual(configured_project_grant(grants,14),[b])
        self.assertIsNone(configured_project_grant(grants,15))
        self.assertTrue(project_grant_approved(grants,a))
        self.assertTrue(project_grant_approved(grants,b))
        self.assertFalse(project_grant_approved(grants,{**a,'campaign_id':'14'}))
        self.assertFalse(project_grant_approved(grants,{**a,'input_key':'d'*64}))
        self.assertFalse(project_grant_approved({'13':[a,a],'14':[b]},b))
        self.assertFalse(project_grant_approved({'13':[a],'14':[a]},a))
        self.assertFalse(project_grant_approved({'13':[a],'14':[b],'15':[b]},a))
        self.assertTrue(project_grant_approved(a,a))
        self.assertTrue(project_grant_approved([a,second],a))
        actor={'id':'1','permissions':{'view_intelligence':True,'review_ai_suggestions':True}}
        env={'BAWASLU_DEV1_PROJECT_ASSESSMENT_HTTP_START_ENABLED':'true',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED':'true',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_EXECUTION_ENABLED':'true',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_MODEL':'fixture-model',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL':json.dumps(grants),
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED':'true',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS':'[13,14]',
             'OPENAI_API_KEY':'offline-test-only'}
        with patch.dict(os.environ,env),patch('app.access.has',return_value=True):
            self.assertTrue(batch_start_allowed(actor,13,[a,second],4))
            self.assertTrue(batch_start_allowed(actor,14,[b],2))
            self.assertFalse(batch_start_allowed(actor,13,[a],2))
            self.assertFalse(batch_start_allowed(actor,14,[a],2))
            self.assertFalse(batch_start_allowed(actor,13,[second,a],4))
            self.assertFalse(batch_start_allowed(actor,13,[a,second],2))
            self.assertFalse(batch_start_allowed({**actor,'id':'2'},14,[b],2))
            with patch.dict(os.environ,{'BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED':'false'}):
                self.assertFalse(batch_start_allowed(actor,14,[b],2))
            with patch.dict(os.environ,{'BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS':'[13]'}):
                self.assertFalse(batch_start_allowed(actor,14,[b],2))
