"""Database-backed Watchlist boundary tests. No live database or provider."""
import json
import os
import unittest
from unittest.mock import patch
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import WatchlistItem,SourceAccount,SocialListeningRun,SocialListeningResult
from app.registry import registry_action

def actor(id='1',province='Jawa Barat',manage=True):
    return {'id':id,'name':'Fixture','status':'Active','role':'Provincial Administrator',
            'geographic_scope':'Province','province':province,
            'permissions':{'view_intelligence':True,'manage_watchlist':manage}}

class IndependentDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        Base.metadata.create_all(self.engine)
        self.db=Session(self.engine)
        self.actor=actor()
        self.w=WatchlistItem(name='Example Person',type='Candidate',province='Jawa Barat',
                            candidate_aliases_json='["Example"]',status='Active')
        self.other=WatchlistItem(name='Other Person',type='Candidate',province='Jawa Timur',status='Active')
        self.db.add_all([self.w,self.other]);self.db.flush()
        self.a=SourceAccount(watchlist_id=self.w.id,platform='instagram',handle='example',
                       url='https://instagram.com/example',province='Jawa Barat')
        self.hidden=SourceAccount(watchlist_id=self.w.id,platform='instagram',handle='other',
                       url='https://instagram.com/other',province='Jawa Timur')
        self.db.add_all([self.a,self.hidden]);self.db.commit()
    def tearDown(self):
        self.db.close();self.engine.dispose()
    def action(self,name,data=None,id=None,p=None):
        return registry_action(self.db,p or self.actor,name,data or {},str(id or self.w.id))
    def source(self,province,text,handle,url):
        run=SocialListeningRun(query_json=json.dumps({'province':province}),status='COMPLETED')
        self.db.add(run);self.db.flush()
        row=SocialListeningResult(run_id=run.id,platform='instagram',content_type='post',
              text_content=text,observed_handle=handle,canonical_url=url)
        self.db.add(row);self.db.commit()
        return row.id
    def test_registry_and_status_do_not_leak_out_of_scope_accounts(self):
        for data in ({},{'view':'candidate_watchlist'}):
            listing=self.action('list',data)
            self.assertEqual([x['id'] for x in listing['accounts']],[str(self.a.id)])
        result=self.action('watchlistSyncStatus')
        self.assertEqual([x['account_id'] for x in result['accounts']],[str(self.a.id)])
        for action in ('updateAccount','removeAccount'):
            with self.assertRaises(PermissionError):self.action(action,id=self.hidden.id)
        with self.assertRaises(ValueError):
            self.action('requestAccountFetch',{'account_id':str(self.hidden.id)})
    def test_reference_readiness_is_exact_scoped_and_read_only(self):
        from app.watchlist_reference_readiness_v13 import fingerprint,ACCOUNT_REFERENCES
        from datetime import date
        ref={'account_id':str(self.a.id),'account_fingerprint':fingerprint(self.w,self.a),
             'reference_url':'https://kpu.go.id/fixture-document','reference_id':'SYNTHETIC-ONLY',
             'reviewed_on':date.today().isoformat(),'reviewed':True}
        with patch.dict(os.environ,{ACCOUNT_REFERENCES:json.dumps([ref]),'BAWASLU_REVIEWED_CANDIDATE_REFERENCES':''}):
            result=self.action('watchlistReferenceReadiness')
            self.assertEqual([x['account_id'] for x in result['accounts']],[str(self.a.id)])
            self.assertEqual(result['accounts'][0]['state'],'MATCHING_REVIEWED_REFERENCE')
            self.assertFalse(result['accounts'][0]['official_ownership_independently_verified'])
            self.assertFalse(result['spending_authorized'])
            self.assertFalse(result['paid_provider_called'])
            self.a.handle='updated';self.a.url='https://instagram.com/updated';self.db.commit()
            result=self.action('watchlistReferenceReadiness')
            self.assertEqual(result['accounts'][0]['state'],'REFERENCE_INPUT_CHANGED')
            self.assertIsNone(result['accounts'][0]['reviewed_reference'])
            with self.assertRaises(PermissionError):self.action('watchlistReferenceReadiness',id=self.other.id)
            os.environ[ACCOUNT_REFERENCES]=json.dumps([ref,{**ref,'reference_url':'https://kpu.go.id.example.invalid/doc'}])
            self.assertEqual(self.action('watchlistReferenceReadiness')['account_reference_configuration'],'INVALID_CONFIGURATION')

    def test_feed_independent_of_project_and_deduplicated(self):
        own=self.source('Jawa Barat','Public update','example','https://instagram.com/p/1')
        self.source('Jawa Barat','Public update','example','https://instagram.com/p/1')
        related=self.source('Jawa Barat','Media mentions Example Person','news','https://instagram.com/p/2')
        self.source('Jawa Timur','Example Person','example','https://instagram.com/p/3')
        self.source('Jawa Barat','Examples only','news','https://instagram.com/p/4')
        self.source('Jawa Barat','Unrelated','other','https://instagram.com/p/5')
        result=self.action('independentWatchlistFeed')
        self.assertEqual((result['own_posts'],result['related_posts'],result['total']),(1,1,2))
        directory=self.action('independentWatchlistCounts',{'candidate_ids':[str(self.w.id)]})
        self.assertEqual(directory['counts'][str(self.w.id)],{'own_posts':1,'related_posts':1})
        self.assertFalse(directory['paid_provider_called'])
        with self.assertRaises(PermissionError):
            self.action('independentWatchlistCounts',{'candidate_ids':[str(self.other.id)]})
        self.assertFalse(result['paid_provider_called'])
        self.assertFalse(result['publication_authorized'])
        self.assertEqual(self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})['posts'][0]['id'],str(related))
        self.assertEqual(self.action('independentWatchlistFeed',{'relation':'OWN_POST'})['total'],1)
        with self.assertRaises(PermissionError):self.action('independentWatchlistFeed',id=self.other.id)
    def test_related_paid_routes_blocked_even_with_old_confirmation(self):
        with patch('app.socialcrawl.search_preflight') as preview,patch('app.socialcrawl.execute_search') as provider:
            for action in ('previewWatchlistRelatedSearch','runWatchlistRelatedSearch'):
                with self.assertRaisesRegex(ValueError,'disabled'):
                    self.action(action,{'alias':'Example','confirmed':True,'preview_key':'old'})
                with self.assertRaises(PermissionError):self.action(action,id=self.other.id)
            preview.assert_not_called()
            provider.assert_not_called()

    def test_independent_assessment_adapter_has_no_campaign_dependency(self):
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.models import WatchlistAccountEvidence
        actor={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        own=self.source('Jawa Barat','Public update','example','https://instagram.com/p/1')
        evidence,resolver,channel=load_independent_watchlist_evidence(self.db,actor,self.w.id,own)
        self.assertEqual(evidence.monitoring_context['kind'],'WATCHLIST')
        self.assertIsNone(channel)
        self.db.add(WatchlistAccountEvidence(account_id=self.a.id,result_id=own));self.db.commit()
        evidence,resolver,channel=load_independent_watchlist_evidence(self.db,actor,self.w.id,own)
        self.assertEqual(channel['account_id'],str(self.a.id))
        related=self.source('Jawa Barat','Example Person spoke','news','https://instagram.com/p/2')
        self.assertIsNone(load_independent_watchlist_evidence(self.db,actor,self.w.id,related)[2])
        hidden=self.source('Jawa Timur','Example Person spoke','example','https://instagram.com/p/3')
        unrelated=self.source('Jawa Barat','No match','news','https://instagram.com/p/4')
        for source_id in (hidden,unrelated):
            with self.assertRaises(PermissionError):
                load_independent_watchlist_evidence(self.db,actor,self.w.id,source_id)
        with self.assertRaises(PermissionError):
            load_independent_watchlist_evidence(self.db,self.actor,self.w.id,own)

    def test_strict_profile_registration_and_identity_conflict(self):
        with self.assertRaises(ValueError):
            self.action('addAccount',{'platform':'instagram','url':'https://instagram.com/p/post1','handle':'example'})
        with self.assertRaises(ValueError):
            self.action('addAccount',{'platform':'instagram','url':'https://instagram.com/newperson','handle':'wrong'})
        saved=self.action('addAccount',{'platform':'instagram','url':'https://instagram.com/newperson'})['account']
        self.assertEqual(saved['handle'],'@newperson')
        with self.assertRaises(ValueError):
            self.action('addAccount',{'platform':'instagram','url':'https://www.instagram.com/newperson/'})
        from app.models import WatchlistAccountEvidence
        source=self.source('Jawa Barat','Public update','newperson','https://instagram.com/p/real')
        self.db.add(WatchlistAccountEvidence(account_id=int(saved['id']),result_id=source));self.db.commit()
        with self.assertRaises(ValueError):
            self.action('updateAccount',{'platform':'instagram','url':'https://instagram.com/different','handle':'different'},id=int(saved['id']))

    def test_saved_date_filter_and_all_date_counts(self):
        from datetime import datetime,timezone,timedelta
        recent=self.source('Jawa Barat','Example Person recent','news','https://instagram.com/p/date1')
        older=self.source('Jawa Barat','Example Person older','news','https://instagram.com/p/date2')
        unknown=self.source('Jawa Barat','Example Person unknown','news','https://instagram.com/p/date3')
        today=datetime.now(timezone.utc).date()
        self.db.get(SocialListeningResult,recent).published_at=today.isoformat()
        self.db.get(SocialListeningResult,older).published_at=(today-timedelta(days=60)).isoformat()
        self.db.commit()
        with patch('app.socialcrawl.execute_search') as provider:
            all_dates=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})
            self.assertEqual(all_dates['total'],3)
            filtered=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION','related_lookback_days':7})
            self.assertEqual([p['id'] for p in filtered['posts']],[str(recent)])
            self.assertEqual(filtered['related_posts'],3)
            self.assertEqual(filtered['additional_collection_credits'],0)
            for bad in (True,0,366,'7'):
                with self.assertRaises(ValueError):self.action('independentWatchlistFeed',{'related_lookback_days':bad})
            provider.assert_not_called()

    def test_per_candidate_schedule_is_explicit_and_fail_closed(self):
        from app.watchlist_coverage_v13 import interval_for_candidate
        from app.watchlist_auto import candidate_interval
        from unittest.mock import patch
        import os
        self.assertEqual(interval_for_candidate(None,self.w.id,60),60)
        self.assertIsNone(interval_for_candidate('{}',self.w.id,60))
        config=json.dumps({str(self.w.id):120,str(self.other.id):None})
        with patch.dict(os.environ,{'BAWASLU_WATCHLIST_CANDIDATE_INTERVALS':config}):
            self.assertEqual(candidate_interval(self.w.id),120)
            self.assertIsNone(candidate_interval(self.other.id))
            self.assertEqual(self.action('watchlistSyncStatus')['candidate_interval_minutes'],120)
        with patch.dict(os.environ,{'BAWASLU_WATCHLIST_CANDIDATE_INTERVALS':'{bad'}):
            self.assertIsNone(candidate_interval(self.w.id))
            self.assertFalse(self.action('watchlistSyncStatus')['candidate_recurring_enabled'])

    def test_recovery_fence_blocks_manual_collection(self):
        import os
        from app.models import WatchlistAccountSync
        self.db.add(WatchlistAccountSync(account_id=self.a.id,state='RECOVERY_REQUIRED'))
        self.db.commit()
        with patch.dict(os.environ,{'SOCIALCRAWL_API_KEY':'offline','BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'100'}):
            response=self.action('requestAccountFetch',{'account_id':str(self.a.id)})
            self.assertEqual(response['status'],'BLOCKED')
            self.assertFalse(response['paid_provider_called'])

    def test_reviewed_references_scoped_to_existing_identity(self):
        from app.candidate_references_v13 import load_participations,participations_for
        from app.candidate_identity_v13 import CandidateResolver
        candidate='candidate:'+str(self.w.id)
        record={'candidate_id':candidate,'canonical_name':self.w.name,'election_year':2024,
                'election_type':'Pilkada','position':'Governor','constituency':'Example region',
                'ballot_number':2,'source_url':'https://example.kpu.go.id/fixture-document',
                'reference_id':'SYNTHETIC-QA-ONLY','verified':True}
        references=load_participations(json.dumps([record]))
        self.assertEqual(participations_for(references,candidate,'Wrong Person'),[])
        resolver=CandidateResolver([{'id':candidate,'name':self.w.name,'participations':participations_for(references,candidate,self.w.name)}])
        context={key:record[key] for key in ('election_year','election_type','position','constituency','verified')}
        self.assertEqual(resolver.resolve('Paslon nomor 2',election_context=context)['canonical_candidate_ids'],[candidate])
        self.assertEqual(resolver.resolve('Paslon nomor 2',election_context={**context,'election_year':2025})['canonical_candidate_ids'],[])
        self.assertEqual(resolver.resolve('Paslon nomor 2',election_context={**context,'verified':False})['canonical_candidate_ids'],[])
        for change in ({'verified':False},{'source_url':'https://kpu.go.id.example.com/doc'},{'reference_id':''}):
            with self.assertRaises(ValueError):load_participations(json.dumps([{**record,**change}]))

    def test_watchlist_feed_distinguishes_linked_and_handle_only_evidence(self):
        from app.models import WatchlistAccountEvidence
        own=self.source('Jawa Barat','Public update','example','https://instagram.com/p/linked')
        hint=self.source('Jawa Barat','Different update','example','https://instagram.com/p/hint')
        self.db.add(WatchlistAccountEvidence(account_id=self.a.id,result_id=own));self.db.commit()
        feed=self.action('independentWatchlistFeed',{'relation':'OWN_POST'})
        posts={x['id']:x for x in feed['posts']}
        self.assertTrue(posts[str(own)]['account_evidence_link_verified'])
        self.assertFalse(posts[str(hint)]['account_evidence_link_verified'])
        self.assertEqual(feed['canonical_candidate_id'],'candidate:'+str(self.w.id))
        self.assertFalse(feed['paid_provider_called'])

    def test_legacy_related_schedule_config_cannot_enable_collection(self):
        import os
        with patch.dict(os.environ,{'BAWASLU_WATCHLIST_RELATED_POLICIES':json.dumps({str(self.w.id):{'interval_minutes':60,'lookback_days':7,'aliases':['Example']}})}),patch('app.socialcrawl.execute_search') as provider:
            result=self.action('watchlistRelatedSchedule')
            self.assertEqual(result['state'],'SAVED_EVIDENCE_ONLY')
            self.assertEqual(result['items'],[])
            self.assertFalse(result['automatic_dispatch'])
            provider.assert_not_called()
        with self.assertRaises(PermissionError):self.action('watchlistRelatedSchedule',id=self.other.id)

    def test_watchlist_to_central_assessment_fixture_without_campaign_or_replay(self):
        from pathlib import Path
        from sqlalchemy import text
        from app.assessment_lifecycle_v13 import AssessmentStore
        from app.candidate_assessment_runner_v13 import run_independent_watchlist_fixture,prepare_independent_watchlist_assessment
        from app.models import WatchlistAccountEvidence,MonitoringCampaign
        principal={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        body='Public community update from the registered channel.'
        source=self.source('Jawa Barat',body,'example','https://instagram.com/p/fixture')
        self.db.add(WatchlistAccountEvidence(account_id=self.a.id,result_id=source));self.db.commit()
        assessment_engine=create_engine('sqlite:///:memory:')
        try:
            ddl=Path(__file__).resolve().parents[2]/'docs/architecture/PROPOSED-V13-ASSESSMENT-STORE.sql'
            with assessment_engine.begin() as connection:
                for statement in ddl.read_text().split(';'):
                    if statement.strip():connection.execute(text(statement))
            store=AssessmentStore(assessment_engine);calls=[]
            def fixture(model,messages):
                calls.append(messages)
                payload=json.loads(messages[1]['content'])
                self.assertEqual(payload['monitoring_context']['kind'],'WATCHLIST')
                self.assertEqual(payload['source_text'],body)
                self.assertIsNone(payload['candidate_id'])
                return {'choices':[{'message':{'content':json.dumps({
                    'categories':['ELECTORAL_OPERATIONS'],
                    'screening':'NO_POTENTIAL_VIOLATION_IDENTIFIED','risk':'HIGH','fields':{},
                    'relevance':{'label':'RELEVANT','quote':body,'reason':'Registered account fixture'}
                })}}]}
            args={'watchlist_id':self.w.id,'result_id':source,'revision':1,'model':'fixture','send':fixture}
            with self.assertRaises(PermissionError):
                run_independent_watchlist_fixture(self.db,self.actor,store,**args)
            with self.assertRaises(PermissionError):
                run_independent_watchlist_fixture(self.db,principal,AssessmentStore(self.engine),**args)
            self.assertEqual(calls,[])
            preflight=lambda model='fixture':prepare_independent_watchlist_assessment(self.db,principal,store,watchlist_id=self.w.id,result_id=source,model=model)
            self.assertEqual(preflight()['state'],'NOT_ASSESSED')
            self.assertEqual(calls,[])
            result=run_independent_watchlist_fixture(self.db,principal,store,**args)
            self.assertEqual(result['state'],'COMPLETE')
            self.assertEqual(result['attempted_requests'],2)
            scope=f"watchlist:{self.w.id}:actor:{principal['id']}"
            row=store.get(scope,str(source),1)
            assessment=json.loads(row['result_json'])['shadow']['assessment']
            self.assertEqual(assessment['candidate_identity']['canonical_candidate_ids'],['candidate:'+str(self.w.id)])
            self.assertFalse(assessment['publication_authorized'])
            self.assertEqual(self.db.query(MonitoringCampaign).count(),0)
            again=run_independent_watchlist_fixture(self.db,principal,store,**args)
            self.assertEqual(again['run_id'],result['run_id'])
            self.assertEqual(again['attempted_requests'],0)
            self.assertEqual(len(calls),2)
            duplicate=run_independent_watchlist_fixture(self.db,principal,store,**{**args,'revision':2,'previous_run_id':result['run_id']})
            self.assertTrue(duplicate['reused'])
            self.assertEqual(duplicate['revision'],1)
            self.assertEqual(duplicate['attempted_requests'],0)
            self.assertEqual(len(calls),2)
            self.assertIsNone(store.get(scope,str(source),2))
            self.assertIsNone(store.get('other-scope',str(source),1))
            status=preflight()
            self.assertEqual(status['state'],'COMPATIBLE_SAVED_ASSESSMENT')
            self.assertTrue(status['reuse_available'])
            self.assertFalse(status['dispatch_authorized'])
            from app.candidate_assessment_runner_v13 import current_watchlist_handoff
            handoff=current_watchlist_handoff(self.db,principal,store,watchlist_id=self.w.id,result_id=source,model='fixture')
            self.assertTrue(handoff['available'])
            self.assertFalse(handoff['publication_authorized'])
            self.assertFalse(handoff['eligible_for_reviewed_statistics'])
            self.assertNotIn('primary',handoff['assessment'])
            from app.candidate_assessment_runner_v13 import current_watchlist_correlation
            correlation=lambda ids:current_watchlist_correlation(self.db,principal,store,watchlist_id=self.w.id,result_ids=ids,model='fixture')
            preview=correlation([source])
            self.assertTrue(preview['available'])
            self.assertEqual(preview['pair_count'],0)
            self.assertFalse(preview['publication_authorized'])
            self.assertFalse(preview['paid_provider_called'])
            self.assertEqual(len(calls),2)
            self.assertEqual(preflight('different-model')['state'],'INPUT_CHANGED')
            # A changed source snapshot invalidates the saved result even when
            # the assessed text excerpt is unchanged.
            capture=self.db.get(SocialListeningResult,source)
            capture.published_at='2026-11-29T12:00:00Z';self.db.commit()
            self.assertEqual(preflight()['state'],'INPUT_CHANGED')
            self.assertEqual(correlation([source])['state'],'ASSESSMENTS_NOT_CURRENT')
            capture.published_at='';self.db.commit()
            self.assertEqual(len(calls),2)
            with self.assertRaises(PermissionError):
                prepare_independent_watchlist_assessment(self.db,self.actor,store,watchlist_id=self.w.id,result_id=source,model='fixture')
            self.action('updateWatchlist',{'candidate_aliases':['New Alias']})
            self.assertEqual(preflight()['state'],'INPUT_CHANGED')
            self.assertEqual(len(calls),2)
            with assessment_engine.begin() as connection:
                connection.execute(text("UPDATE dev1_v13_assessment_runs SET state='HELD' WHERE run_id=:id"),{'id':result['run_id']})
            self.assertEqual(preflight()['state'],'RECONCILIATION_REQUIRED')
            self.assertEqual(len(calls),2)
        finally:assessment_engine.dispose()

    def test_feed_echo_and_multi_alias_dedup(self):
        self.action('updateWatchlist',{'candidate_aliases':['Example','Example Friend','example friend']})
        source=self.source('Jawa Barat','Example Person also known as Example Friend','news','https://instagram.com/p/multiple')
        self.source('Jawa Barat','Example Friend appeared in a report','news','https://instagram.com/p/multiple')
        own=self.source('Jawa Barat','No name needed','example','https://instagram.com/p/own')
        related=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})
        self.assertEqual(related['relation'],'THIRD_PARTY_MENTION')
        self.assertEqual(related['total'],1)
        self.assertTrue(all(p['relation']=='THIRD_PARTY_MENTION' for p in related['posts']))
        account=self.action('independentWatchlistFeed',{'relation':'OWN_POST'})
        self.assertEqual(account['relation'],'OWN_POST')
        self.assertEqual([p['id'] for p in account['posts']],[str(own)])
        self.assertEqual(related['canonical_candidate_id'],account['canonical_candidate_id'])

    def test_normalized_nickname_is_discovery_not_confirmed_identity(self):
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        self.action('updateWatchlist',{'candidate_aliases':['Pak Wowo','Mas Bowo']})
        weak=self.source('Jawa Barat','Wowo spoke about an election.','news','https://instagram.com/p/weak')
        literal=self.source('Jawa Barat','Pak Wowo attended.','news','https://instagram.com/p/literal')
        unrelated=self.source('Jawa Barat','My cat is called Wowo.','news','https://instagram.com/p/cat')
        self.source('Jawa Barat','Wowowowo is a word.','news','https://instagram.com/p/substring')
        feed=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})
        posts={p['id']:p for p in feed['posts']}
        self.assertEqual(set(posts),{str(weak),str(literal),str(unrelated)})
        self.assertEqual(posts[str(weak)]['match_method'],'NORMALIZED_ALIAS')
        self.assertEqual(posts[str(weak)]['alias_matches'][0]['observed_reference'],'Wowo')
        self.assertEqual(posts[str(weak)]['alias_matches'][0]['registered_alias'],'Pak Wowo')
        self.assertEqual(posts[str(literal)]['match_method'],'EXACT_REGISTERED_ALIAS')
        self.assertFalse(any(p['candidate_identity_confirmed'] for p in posts.values()))
        self.assertTrue(all(p['candidate_attribution_status']=='CONTEXT_ASSESSMENT_PENDING' for p in posts.values()))
        principal={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        evidence,resolver,channel=load_independent_watchlist_evidence(self.db,principal,self.w.id,weak)
        self.assertIsNone(channel)
        self.assertEqual(resolver.resolve(evidence.text)['canonical_candidate_ids'],[])
        self.assertIn('discovery hint',evidence.monitoring_context['objective'])

    def test_reference_conflicts_fail_closed(self):
        from app.candidate_references_v13 import load_participations
        base={'candidate_id':'candidate:1','canonical_name':'Example Person','election_year':2024,
              'election_type':'PEMILU','position':'PRESIDENT','constituency':'NATIONAL',
              'ballot_number':2,'source_url':'https://jdih.kpu.go.id/example','reference_id':'fixture','verified':True}
        for duplicate in ({**base,'ballot_number':3},
                          {**base,'candidate_id':'candidate:2','canonical_name':'Other Person'},
                          {**base,'canonical_name':'Different Name'}):
            with self.assertRaises(ValueError):load_participations(json.dumps([base,duplicate]))
        # The same slate number for two distinct offices is legitimate.
        other={**base,'candidate_id':'candidate:2','canonical_name':'Other Person','position':'VICE_PRESIDENT'}
        self.assertEqual(len(load_participations(json.dumps([base,other]))),2)

    def test_literal_alias_variants_are_saved_and_match_historical_evidence(self):
        from app.candidate_registry import aliases_for
        source=self.source('Jawa Barat','Wowo attended a meeting.','news','https://instagram.com/p/new-alias')
        self.assertEqual(self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})['total'],0)
        self.action('updateWatchlist',{'candidate_aliases':['Pak Wowo','Wowo','wowo']})
        self.assertEqual(aliases_for(self.w),['Pak Wowo','Wowo'])
        with patch('app.socialcrawl.execute_search') as provider:
            result=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})
            self.assertEqual([p['id'] for p in result['posts']],[str(source)])
            self.assertEqual(result['posts'][0]['match_method'],'EXACT_REGISTERED_ALIAS')
            provider.assert_not_called()

    def test_saved_ai_leads_across_authorized_projects_without_name_in_text(self):
        from app.models import MonitoringCampaign,CampaignEvidence,EvidenceAssessment
        first=self.source('Jawa Barat','The leader attended a meeting.','news','https://instagram.com/p/context1')
        second=self.source('Jawa Barat','He visited the community.','news','https://instagram.com/p/context2')
        stale=self.source('Jawa Barat','A third leader spoke.','news','https://instagram.com/p/stale')
        hidden=self.source('Jawa Barat','A private project post.','news','https://instagram.com/p/hidden-project')
        campaigns=[MonitoringCampaign(name='Fixture '+str(j),province=province,status='ACTIVE',created_by='1')
                   for j,province in enumerate(['Jawa Barat','Jawa Barat','Jawa Timur'])]
        self.db.add_all(campaigns);self.db.flush()
        for source,campaign in [(first,campaigns[0]),(second,campaigns[1]),(stale,campaigns[0]),(hidden,campaigns[2])]:
            self.db.add(CampaignEvidence(campaign_id=campaign.id,result_id=source,match_method='KEYWORD'))
            self.db.add(EvidenceAssessment(campaign_id=campaign.id,result_id=source,assessment_version=1,
                model_version='fixture',relevance_label='RELEVANT',candidate_signals_json='["Example Person"]'))
        self.db.add(EvidenceAssessment(campaign_id=campaigns[0].id,result_id=stale,assessment_version=2,
            model_version='fixture',relevance_label='RELEVANT',candidate_signals_json='[]'))
        self.db.commit()
        # Test the authorized saved-signal discovery projection independently of
        # richer legacy classification formatting.
        with patch('app.saved_assessment_views.saved_classifications_for_posts',return_value={}),patch('app.socialcrawl.execute_search') as provider:
            result=self.action('independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'})
            self.assertEqual({p['id'] for p in result['posts']},{str(first),str(second)})
            self.assertTrue(all(p['match_method']=='SAVED_AI_CANDIDATE_SIGNAL' and not p['candidate_identity_confirmed'] for p in result['posts']))
            provider.assert_not_called()

    def provision_review_fixture(self):
        from pathlib import Path
        from sqlalchemy import text
        root=Path(__file__).resolve().parents[2]/'docs/architecture'
        with self.engine.begin() as conn:
            for filename in ('PROPOSED-V13-ASSESSMENT-STORE.sql','PROPOSED-DEV1-WATCHLIST-REVIEW.sql'):
                for sql in (root/filename).read_text().split(';'):
                    if sql.strip():conn.execute(text(sql))

    def test_policy_draft_gated_revision_and_scope(self):
        import os
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'false'}):
            self.assertFalse(self.action('watchlistPolicyDraft')['available'])
            with self.assertRaises(ValueError):self.action('saveWatchlistPolicyDraft',{})
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true'}):
            self.assertFalse(self.action('watchlistPolicyDraft')['available'])
            self.provision_review_fixture()
            payload={'expected_revision':0,'enabled':True,'own_interval_minutes':60}
            result=self.action('saveWatchlistPolicyDraft',payload)
            self.assertEqual(result['revision'],1)
            self.assertFalse(result['automatic_dispatch'])
            self.assertFalse(result['spending_authorized'])
            self.assertEqual(self.action('watchlistPolicyDraft')['policy']['own_interval_minutes'],60)
            with self.assertRaises(ValueError):self.action('saveWatchlistPolicyDraft',payload)
            with self.assertRaises(PermissionError):self.action('saveWatchlistPolicyDraft',{**payload,'expected_revision':1},p=actor(manage=False))
            with self.assertRaises(PermissionError):self.action('watchlistPolicyDraft',id=self.other.id)
            with self.assertRaises(ValueError):self.action('saveWatchlistPolicyDraft',{**payload,'expected_revision':1,'related_interval_minutes':120})

    def test_review_approval_uses_stored_current_evidence_and_audit(self):
        import os,hashlib
        from sqlalchemy import text
        from app.models import AuditEvent
        from app.candidate_registry import aliases_for
        principal={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        self.provision_review_fixture()
        body='Example Person dikenal sebagai New Nickname. Example Person alias Declined Nickname.'
        source=self.source('Jawa Barat',body,'news','https://instagram.com/p/alias-review')
        digest=hashlib.sha256(body.encode()).hexdigest()
        proposal={'candidate_id':'candidate:'+str(self.w.id),'alias':'New Nickname','source_id':str(source),
                  'source_digest':digest,'status':'PENDING_OFFICER_REVIEW','automatic_registration':False,
                  'evidence':[{'assessor':'PRIMARY','quote':body}]}
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.assessment_lifecycle_v13 import input_key
        from app.intelligence_assessment_v13 import PROMPT_VERSION
        evidence,resolver,channel=load_independent_watchlist_evidence(self.db,principal,self.w.id,source)
        key=input_key(evidence,'fixture',PROMPT_VERSION,resolver.rows,channel)
        result={'handoff':{'status':'ADVISORY_ONLY','publication_authorized':False},'shadow':{'assessment':{'source_id':str(source),'source_digest':digest,
             'model':'fixture','prompt_version':PROMPT_VERSION,'output_quality':'FORMAT_VALID','legal_violation_confirmed':False,
             'publication_authorized':False,'verification_status':'COMPLETE','alias_review_proposals':[
                 proposal,{**proposal,'evidence':[{'assessor':'VERIFIER','quote':body}]},
                 {**proposal,'alias':'Declined Nickname'},
                 {**proposal,'evidence':None},{**proposal,'alias':None}]}}}
        self.db.execute(text("""INSERT INTO dev1_v13_assessment_runs
           (run_id,scope_id,source_id,revision,input_key,state,result_json,created_at)
           VALUES ('run-fixture',:scope,:source,1,:key,'COMPLETE',:result,'2026-12-02')"""),
           {'scope':f'watchlist:{self.w.id}:actor:1','source':str(source),'key':key,'result':json.dumps(result)})
        self.db.commit()
        with patch.dict(os.environ,{'BAWASLU_DEV1_ALIAS_REVIEW_ENABLED':'true','BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture'}),patch('app.socialcrawl.execute_search') as provider:
            rows=self.action('watchlistAliasReview',p=principal)['items']
            self.assertEqual(len(rows),2)
            rejected=next(x for x in rows if x['alias']=='Declined Nickname')
            rejected_args={k:rejected[k] for k in ('run_id','alias_key','review_token')}
            before=list(aliases_for(self.w))
            self.assertEqual(self.action('decideWatchlistAlias',{**rejected_args,'decision':'REJECT','confirmed':True},p=principal)['decision'],'REJECT')
            self.assertEqual(aliases_for(self.w),before)
            self.assertEqual(self.db.query(AuditEvent).filter_by(action='ALIAS_PROPOSAL_REJECT').count(),1)
            with self.assertRaises(ValueError):self.action('decideWatchlistAlias',{**rejected_args,'decision':'APPROVE','confirmed':True},p=principal)
            rows=self.action('watchlistAliasReview',p=principal)['items']
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['alias'],'New Nickname')
            self.assertTrue(rows[0]['assessor_agreement'])
            self.assertEqual(len(rows[0]['evidence']),2)
            args={k:rows[0][k] for k in ('run_id','alias_key','review_token')}
            with self.assertRaises(ValueError):self.action('decideWatchlistAlias',{**args,'decision':'APPROVE'},p=principal)
            other={**principal,'id':'2'}
            self.assertEqual(self.action('watchlistAliasReview',p=other)['items'],[])
            capture=self.db.get(SocialListeningResult,source)
            original=capture.published_at
            capture.published_at='2026-12-03';self.db.commit()
            self.assertEqual(self.action('watchlistAliasReview',p=principal)['items'],[])
            with self.assertRaises(ValueError):self.action('decideWatchlistAlias',{**args,'decision':'APPROVE','confirmed':True},p=principal)
            capture.published_at=original;self.db.commit()
            with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'different-model'}):
                self.assertEqual(self.action('watchlistAliasReview',p=principal)['items'],[])
            self.assertEqual(self.action('decideWatchlistAlias',{**args,'decision':'APPROVE','confirmed':True},p=principal)['decision'],'APPROVE')
            self.assertIn('New Nickname',aliases_for(self.w))
            self.assertEqual(self.action('watchlistAliasReview',p=principal)['items'],[])
            self.assertEqual(self.db.query(AuditEvent).filter_by(action='ALIAS_PROPOSAL_APPROVE').count(),1)
            with self.assertRaises(ValueError):self.action('decideWatchlistAlias',{**args,'decision':'APPROVE','confirmed':True},p=principal)
            provider.assert_not_called()

    def test_persisted_account_policy_requires_revision_actor_and_exact_account(self):
        import os
        from app.models import User,AccessGrant
        from app.access import profile
        from app.watchlist_auto import effective_policy,account_dispatch_snapshot
        self.provision_review_fixture()
        user=User(email='policy-qa@example.invalid',password_hash='fixture')
        self.db.add(user);self.db.flush()
        grant=AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',
            permissions_json=json.dumps({'view_intelligence':True,'manage_watchlist':True}),status='Active')
        self.db.add(grant);self.db.commit()
        principal=profile(self.db,user)
        payload={'enabled':True,'own_interval_minutes':60,'expected_revision':0}
        from app.watchlist_reference_readiness_v13 import fingerprint
        def approval(revision):return {str(self.w.id):{'revision':revision,'accounts':{str(self.a.id):'instagram:example'},
                        'account_fingerprints':{str(self.a.id):fingerprint(self.w,self.a)}}}
        approvals=json.dumps(approval(1))
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true','BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES':approvals}):
            self.assertIsNone(effective_policy(self.db,self.w,self.a)['interval'])
            self.action('saveWatchlistPolicyDraft',payload,p=principal)
            self.assertEqual(effective_policy(self.db,self.w,self.a)['interval'],60)
            original_snapshot=account_dispatch_snapshot(self.db,self.w,self.a)
            self.assertEqual(original_snapshot['policy']['revision'],1)
            self.assertIsNone(effective_policy(self.db,self.w,self.hidden)['interval'])
            self.a.handle='changed';self.db.commit()
            self.assertIsNone(effective_policy(self.db,self.w,self.a)['interval'])
            self.a.handle='example';self.db.commit()
            original_url=self.a.url
            self.a.url='https://www.instagram.com/example';self.db.commit()
            self.assertIsNone(effective_policy(self.db,self.w,self.a)['interval'])
            self.a.url=original_url;self.db.commit()
            grant.status='Inactive';self.db.commit()
            self.assertIsNone(effective_policy(self.db,self.w,self.a)['interval'])
            grant.status='Active';self.db.commit()
            self.action('saveWatchlistPolicyDraft',{**payload,'expected_revision':1},p=principal)
            self.assertIsNone(effective_policy(self.db,self.w,self.a)['interval'])
            self.assertIsNone(account_dispatch_snapshot(self.db,self.w,self.a))
            os.environ['BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES']=json.dumps(approval(2))
            revised_snapshot=account_dispatch_snapshot(self.db,self.w,self.a)
            self.assertEqual(revised_snapshot['policy']['revision'],2)
            self.assertNotEqual(original_snapshot,revised_snapshot)

    def test_dev1_approved_worker_never_uses_legacy_global_policy(self):
        import os
        from app.watchlist_auto import approved_worker_configured,recurring_policy
        from app.dev1_startup import start_approved_account_worker
        config={'BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED':'true','BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true',
                'BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED':'true','BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'10',
                'SOCIALCRAWL_API_KEY':'fixture-only','BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES':'{}',
                'BAWASLU_WATCHLIST_RECURRING_CAMPAIGNS':''}
        with patch.dict(os.environ,config),patch('threading.Thread') as thread:
            self.assertFalse(approved_worker_configured())
            self.assertFalse(start_approved_account_worker())
            self.assertIsNone(recurring_policy(self.db,self.w,self.a,approved_only=True)['interval'])
            thread.assert_not_called()
            os.environ['BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES']='{"1":{"revision":1,"accounts":{"1":"instagram:example"}}}'
            self.assertFalse(approved_worker_configured())
            os.environ['BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES']=json.dumps({'1':{'revision':1,'accounts':{'1':'instagram:example'},'account_fingerprints':{'1':'a'*64}}})
            self.assertTrue(approved_worker_configured())
            self.assertIsNone(recurring_policy(self.db,self.w,self.a,approved_only=True)['interval'])
            self.assertTrue(start_approved_account_worker())
            thread.return_value.start.assert_called_once()
            os.environ['BAWASLU_WATCHLIST_RECURRING_CAMPAIGNS']='{"1":1}'
            self.assertFalse(approved_worker_configured())
            self.assertIsNone(recurring_policy(self.db,self.w,self.a,approved_only=True)['interval'])


    def test_duplicate_capture_prefers_original_account_link_and_preserves_variants(self):
        from app.models import WatchlistAccountEvidence
        linked=self.source('Jawa Barat','Original account update','example','https://instagram.com/p/same')
        newer=self.source('Jawa Barat','Edited account update','example','https://instagram.com/p/same')
        self.db.add(WatchlistAccountEvidence(account_id=self.a.id,result_id=linked));self.db.commit()
        result=self.action('independentWatchlistFeed',{'relation':'OWN_POST'})
        self.assertEqual(result['total'],1)
        post=result['posts'][0]
        self.assertEqual(post['id'],str(linked))
        self.assertTrue(post['account_evidence_link_verified'])
        self.assertEqual(post['source_group']['record_count'],2)
        self.assertIn('CONTENT_VARIANT',post['source_group']['reasons'])
        self.assertEqual(post['source_group']['other_captures'][0]['id'],str(newer))
        self.assertFalse(post['source_group']['automatic_merge'])
        self.assertFalse(post['source_group']['assessment_reuse_authorized'])

    def test_duplicate_permalink_does_not_suppress_conflicting_relation_or_leak_scope(self):
        self.source('Jawa Barat','Example Person update','example','https://instagram.com/p/conflict')
        self.source('Jawa Barat','Report about Example Person','news','https://instagram.com/p/conflict')
        self.source('Jawa Timur','Restricted Example Person content','news','https://instagram.com/p/conflict')
        result=self.action('independentWatchlistFeed')
        self.assertEqual((result['own_posts'],result['related_posts'],result['total']),(1,1,2))
        self.assertTrue(all('RELATION_CONFLICT' in p['source_group']['reasons'] for p in result['posts']))
        self.assertNotIn('Restricted',json.dumps(result))
        self.assertTrue(all(p['source_group']['record_count']==1 for p in result['posts']))

    def test_batch_assessment_readiness_scope_validation_and_no_dispatch(self):
        from pathlib import Path
        from sqlalchemy import text
        from app.models import SocialListeningRun
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.assessment_lifecycle_v13 import input_key
        from app.intelligence_assessment_v13 import PROMPT_VERSION
        principal={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        first=self.source('Jawa Barat','Example Person '+('a'*5000)+'original','news','https://instagram.com/p/full')
        second=self.source('Jawa Barat','Example Person in a report','news','https://instagram.com/p/second')
        restricted=self.source('Jawa Timur','Example Person restricted','news','https://instagram.com/p/restricted')
        def snapshot():
            e,r,c=load_independent_watchlist_evidence(self.db,principal,self.w.id,first)
            return e.text,input_key(e,'fixture',PROMPT_VERSION,r.rows,c)
        prefix,key=snapshot()
        self.db.get(SocialListeningResult,first).text_content='Example Person '+('a'*5000)+'changed'
        self.db.commit()
        after,new_key=snapshot()
        self.assertEqual(prefix,after);self.assertNotEqual(key,new_key)
        action=lambda ids,p=principal:self.action('watchlistAssessmentBatchStatus',{'result_ids':ids},p=p)
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED':'true','BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture'}):
            self.assertFalse(action([first])['available'])
            ddl=Path(__file__).resolve().parents[2]/'docs/architecture/PROPOSED-V13-ASSESSMENT-STORE.sql'
            with self.engine.begin() as conn:
                for statement in ddl.read_text().split(';'):
                    if statement.strip():conn.execute(text(statement))
            result=action([first,second])
            self.assertEqual(result['counts'],{'NOT_ASSESSED':2})
            self.assertEqual(result['coverage'],{'basis':'EXPLICIT_SELECTED_CAPTURES_ONLY','selected_count':2,'compatible_count':0,'unresolved_count':2,'compatible_result_ids':[],'complete_candidate_coverage':False})
            self.assertEqual([x['result_id'] for x in result['items']],[str(first),str(second)])
            self.assertTrue(result['items'][0]['capture_text_truncated'])
            self.assertFalse(result['paid_provider_called'])
            self.assertFalse(result['dispatch_authorized'])
            self.assertFalse(result['publication_authorized'])
            with self.assertRaises(PermissionError):action([first,restricted])
            with self.assertRaises(PermissionError):action([first],self.actor)
            for invalid in ([first,str(first)],[],[True],[0],['bad'],list(range(1,22))):
                with self.assertRaises(ValueError):action(invalid)
            self.assertEqual(self.db.execute(text('SELECT count(*) FROM dev1_v13_assessment_runs')).scalar(),0)


    def test_configured_provider_adapter_no_network_and_valid_usage(self):
        from app.assessment_provider_v13 import configured_sender,usage_summary
        from app.intelligence_assessment_v13 import PROMPT_A
        self.assertEqual(usage_summary({'prompt_tokens':9,'completion_tokens':3})['input_tokens'],9)
        self.assertFalse(usage_summary({'prompt_tokens':9})['usage_reported'])
        self.assertIsNone(usage_summary({'prompt_tokens':True})['input_tokens'])
        env={'OPENAI_API_KEY':'fixture-only','OPENAI_BASE_URL':'https://example.invalid/v1',
             'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture'}
        with patch.dict(os.environ,env),patch('httpx.Client') as http:
            send=configured_sender()
            self.assertEqual(http.call_count,0)
            messages=[{'role':'system','content':PROMPT_A},{'role':'user','content':'{}'}]
            with self.assertRaises(PermissionError):send('other-model',messages)
            http.assert_not_called()
            client=http.return_value.__enter__.return_value
            client.post.return_value.json.return_value={'choices':[]}
            self.assertEqual(send('fixture',messages),{'choices':[]})
            self.assertEqual(client.post.call_count,1)
            self.assertEqual(client.post.call_args.args[0],'https://example.invalid/v1/chat/completions')
            self.assertFalse(http.call_args.kwargs['follow_redirects'])
            os.environ['OPENAI_BASE_URL']='http://example.invalid/v1'
            with self.assertRaises(ValueError):configured_sender()


    def test_readiness_and_correlation_are_read_only_and_fail_closed(self):
        admin={**self.actor,'role':'National Administrator','geographic_scope':'Nationwide',
               'permissions':{**self.actor['permissions'],'administration':True}}
        with self.assertRaises(PermissionError):self.action('dev1ActivationReadiness')
        result=self.action('dev1ActivationReadiness',p=admin)
        self.assertEqual(result['state'],'POSTGRESQL_REQUIRED')
        self.assertFalse(result['activation_authorized'])
        self.assertFalse(result['paid_provider_called'])
        with self.assertRaises(PermissionError):self.action('watchlistCorrelationPreview',{'result_ids':[1]})
        reviewer={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED':'false'}):
            result=self.action('watchlistCorrelationPreview',{'result_ids':[1]},p=reviewer)
            self.assertEqual(result['state'],'COORDINATED_ACTIVATION_REQUIRED')
            self.assertFalse(result['paid_provider_called'])
            with self.assertRaises(PermissionError):self.action('watchlistCorrelationPreview',{'result_ids':[1]},id=self.other.id,p=reviewer)


    def test_account_schedule_preview_is_exact_and_non_dispatching(self):
        from app.models import User,AccessGrant
        from app.access import profile
        self.provision_review_fixture()
        user=User(email='schedule-preview@example.invalid',password_hash='fixture')
        self.db.add(user);self.db.flush()
        self.db.add(AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',
            permissions_json=json.dumps({'view_intelligence':True,'manage_watchlist':True}),status='Active'))
        self.db.commit()
        p=profile(self.db,user)
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true',
                'BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES':'{}','BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED':'false'}),patch('app.socialcrawl.execute_search') as provider:
            self.action('saveWatchlistPolicyDraft',{'enabled':True,'own_interval_minutes':60,'expected_revision':0},p=p)
            r=self.action('watchlistAccountSchedulePreview',{'account_ids':[str(self.a.id)]},p=p)
            self.assertEqual(r['state'],'ADMINISTRATOR_REVIEW_REQUIRED')
            from app.watchlist_reference_readiness_v13 import fingerprint
            self.assertEqual(r['approval_request'],{str(self.w.id):{'revision':1,'accounts':{str(self.a.id):'instagram:example'},'account_fingerprints':{str(self.a.id):fingerprint(self.w,self.a)}}})
            self.assertFalse(r['spending_authorized'])
            self.assertFalse(r['automatic_dispatch'])
            self.assertFalse(r['worker_configured'])
            with self.assertRaises(ValueError):self.action('watchlistAccountSchedulePreview',{'account_ids':[str(self.hidden.id)]},p=p)
            self.assertFalse(self.action('watchlistSyncStatus',p=p)['candidate_recurring_enabled'])
            provider.assert_not_called()

    def test_alias_read_only_gate_does_not_authorize_decision(self):
        self.provision_review_fixture()
        p={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED':'true','BAWASLU_DEV1_ALIAS_REVIEW_ENABLED':'false'}):
            r=self.action('watchlistAliasReview',p=p)
            self.assertTrue(r['available'])
            self.assertFalse(r['decision_writes_enabled'])
            with self.assertRaises(ValueError):self.action('decideWatchlistAlias',{'confirmed':True,'decision':'APPROVE'},p=p)


    def test_internal_batch_handoff_keeps_unassessed_and_cross_scope_out(self):
        from app.candidate_assessment_runner_v13 import current_watchlist_handoff_batch
        from app.assessment_lifecycle_v13 import AssessmentStore
        self.provision_review_fixture()
        principal={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        first=self.source('Jawa Barat','Example Person report','news','https://instagram.com/p/handoffbatch')
        restricted=self.source('Jawa Timur','Example Person report','news','https://instagram.com/p/handoffhidden')
        def batch(ids,p=principal):
            return current_watchlist_handoff_batch(self.db,p,AssessmentStore(self.engine),watchlist_id=self.w.id,result_ids=ids,model='fixture')
        r=batch([first])
        self.assertFalse(r['all_current'])
        self.assertEqual(r['counts'],{'NOT_ASSESSED':1})
        self.assertFalse(r['items'][0]['available'])
        self.assertFalse(r['publication_authorized'])
        self.assertFalse(r['paid_provider_called'])
        with self.assertRaises(PermissionError):batch([first,restricted])
        with self.assertRaises(PermissionError):batch([first],self.actor)
        with self.assertRaises(ValueError):batch([first,str(first)])


    def test_sync_bootstrap_is_idempotent_and_preserves_existing_checkpoint(self):
        from app.watchlist_auto import ensure_sync_row
        from app.models import WatchlistAccountSync
        ensure_sync_row(self.db,self.a.id);self.db.commit()
        state=self.db.get(WatchlistAccountSync,self.a.id)
        self.assertEqual(state.state,'PENDING')
        state.state='OUTCOME_UNCERTAIN';state.last_post_id='saved-checkpoint'
        self.db.commit()
        ensure_sync_row(self.db,self.a.id);self.db.commit()
        self.assertEqual(state.state,'OUTCOME_UNCERTAIN')
        self.assertEqual(state.last_post_id,'saved-checkpoint')
        self.assertEqual(self.db.query(WatchlistAccountSync).count(),1)

    def test_account_dispatch_snapshot_changes_on_identity_and_scope(self):
        from app.watchlist_auto import account_dispatch_snapshot
        first=account_dispatch_snapshot(self.db,self.w,self.a,manual=True)
        self.assertEqual(first['handle'],'example')
        self.a.handle='updated';self.a.url='https://instagram.com/updated';self.db.commit()
        updated=account_dispatch_snapshot(self.db,self.w,self.a,manual=True)
        self.assertNotEqual(first,updated)
        self.a.province='Jawa Timur';self.db.commit()
        self.assertIsNone(account_dispatch_snapshot(self.db,self.w,self.a,manual=True))
        self.assertIsNone(account_dispatch_snapshot(self.db,None,self.a,manual=True))


    def test_cross_project_candidate_projection_uses_exact_links_and_one_assessment(self):
        from app.models import MonitoringCampaign,CampaignEvidence
        from app.candidate_assessment_runner_v13 import current_project_candidate_evidence
        from app.assessment_lifecycle_v13 import AssessmentStore
        self.provision_review_fixture()
        p={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        sid=self.source('Jawa Barat','Example Person spoke','news','https://instagram.com/p/project-reuse')
        unlinked=self.source('Jawa Barat','Example Person spoke','news','https://instagram.com/p/project-other')
        campaigns=[MonitoringCampaign(name='Fixture '+str(i),province=province,status='DRAFT',created_by='1')
                   for i,province in enumerate(['Jawa Barat','Jawa Barat','Jawa Timur'])]
        self.db.add_all(campaigns);self.db.flush()
        for c in campaigns:self.db.add(CampaignEvidence(campaign_id=c.id,result_id=sid,match_method='KEYWORD'))
        self.db.commit()
        def call(projects,sources):
            return current_project_candidate_evidence(self.db,p,AssessmentStore(self.engine),
                watchlist_id=self.w.id,project_ids=projects,result_ids=sources,model='fixture')
        selected=[x.id for x in campaigns[:2]]
        result=call(selected,[sid])
        self.assertEqual(result['distinct_source_count'],1)
        self.assertEqual(result['project_link_count'],2)
        self.assertEqual(result['compatible_candidate_assessment_count'],0)
        self.assertEqual(result['items'][0]['state'],'NOT_ASSESSED')
        self.assertFalse(result['paid_provider_called'])
        self.assertFalse(result['items'][0]['project_relevance_reused'])
        with self.assertRaises(PermissionError):call([campaigns[2].id],[sid])
        with self.assertRaises(PermissionError):call(selected,[unlinked])
        with self.assertRaises(ValueError):call(selected,[sid,str(sid)])
        with patch('app.candidate_assessment_runner_v13.current_watchlist_handoff',return_value={'available':True,'state':'ADVISORY_ONLY','run_id':'fixture-run','revision':1}) as handoff:
            projected=call(selected,[sid])
            handoff.assert_called_once()
            self.assertEqual(projected['compatible_candidate_assessment_count'],1)
            self.assertEqual(projected['project_link_count'],2)
            self.assertFalse(projected['publication_authorized'])
            self.assertFalse(projected['items'][0]['publication_date_is_activity_date'])
            self.assertFalse(projected['items'][0]['project_human_decision_reused'])


    def test_inventory_projects_use_exact_current_source_and_hide_restricted_projects(self):
        import hashlib
        from sqlalchemy import text
        from app.models import MonitoringCampaign,CampaignEvidence
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.assessment_lifecycle_v13 import input_key
        from app.intelligence_assessment_v13 import PROMPT_VERSION
        self.provision_review_fixture()
        p={**self.actor,'permissions':{**self.actor['permissions'],'review_ai_suggestions':True}}
        source=self.source('Jawa Barat','Example Person reported an activity','news','https://instagram.com/p/inventory')
        other=self.source('Jawa Barat','Example Person other report','news','https://instagram.com/p/inventory-other')
        projects=[MonitoringCampaign(name=name,province=province,status=status,created_by='1')
                  for name,province,status in [('Visible A','Jawa Barat','DRAFT'),('Visible B','Jawa Barat','DRAFT'),
                    ('Restricted','Jawa Timur','DRAFT'),('Archived','Jawa Barat','ARCHIVED'),('Unlinked','Jawa Barat','DRAFT')]]
        self.db.add_all(projects);self.db.flush()
        for project in projects[:4]:self.db.add(CampaignEvidence(campaign_id=project.id,result_id=source,match_method='KEYWORD'))
        self.db.add(CampaignEvidence(campaign_id=projects[4].id,result_id=other,match_method='KEYWORD'))
        self.db.commit()
        e,resolver,channel=load_independent_watchlist_evidence(self.db,p,self.w.id,source)
        key=input_key(e,'fixture',PROMPT_VERSION,resolver.rows,channel)
        saved={'handoff':{'status':'ADVISORY_ONLY','publication_authorized':False,'review_required':False},
               'shadow':{'assessment':{'source_id':str(source),'source_digest':hashlib.sha256(e.text.encode()).hexdigest(),
               'model':'fixture','prompt_version':PROMPT_VERSION,'publication_authorized':False,
               'verification_status':'COMPLETE','output_quality':'FORMAT_VALID','screening':'NO_POTENTIAL_VIOLATION_IDENTIFIED'}}}
        self.db.execute(text("""INSERT INTO dev1_v13_assessment_runs
          (run_id,scope_id,source_id,revision,input_key,state,result_json,created_at)
          VALUES ('inventory-fixture',:scope,:source,1,:key,'COMPLETE',:result,'2026-12-02')"""),
          {'scope':f'watchlist:{self.w.id}:actor:1','source':str(source),'key':key,'result':json.dumps(saved)})
        self.db.commit()
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED':'true','BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture'}):
            result=self.action('watchlistAssessmentInventory',p=p)
            self.assertTrue(result['available'])
            self.assertEqual(result['project_link_count'],2)
            self.assertEqual(result['advisory_reuse_source_count'],1)
            item=result['items'][0]
            self.assertEqual(item['result_id'],str(source))
            self.assertEqual({x['project_name'] for x in item['project_links']},{'Visible A','Visible B'})
            self.assertFalse(item['project_sentiment_reused'])
            self.assertFalse(item['project_human_decision_reused'])
            self.assertFalse(result['paid_provider_called'])
            self.assertEqual(self.action('watchlistAssessmentInventory',p={**p,'id':'2'})['items'],[])
            self.db.get(SocialListeningResult,source).published_at='2026-12-03';self.db.commit()
            stale=self.action('watchlistAssessmentInventory',p=p)
            self.assertEqual(stale['advisory_reuse_source_count'],0)
            self.assertIsNone(stale['items'][0]['summary'])
            self.assertEqual(stale['items'][0]['state'],'INPUT_CHANGED')
            self.assertEqual(stale['project_link_count'],2)
            with self.assertRaises(PermissionError):self.action('watchlistAssessmentInventory',p=self.actor)


    def test_recurring_approval_excludes_held_account_and_reports_only_current_policy_cycle(self):
        from app.models import User,AccessGrant,WatchlistAccountSync
        from app.access import profile
        from app.watchlist_reference_readiness_v13 import fingerprint
        self.provision_review_fixture()
        user=User(email='recurring-receipt@example.invalid',password_hash='fixture')
        self.db.add(user);self.db.flush()
        self.db.add(AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',
            permissions_json=json.dumps({'view_intelligence':True,'manage_watchlist':True}),status='Active'))
        sync=WatchlistAccountSync(account_id=self.a.id,state='RECOVERY_REQUIRED',last_post_id='retained')
        self.db.add(sync);self.db.commit()
        principal=profile(self.db,user)
        with patch.dict(os.environ,{'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true','BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED':'false'}):
            self.action('saveWatchlistPolicyDraft',{'enabled':True,'own_interval_minutes':60,'expected_revision':0},p=principal)
            preview=self.action('watchlistAccountSchedulePreview',p=principal)
            self.assertFalse(preview['accounts'][0]['eligible_for_approval'])
            self.assertTrue(preview['accounts'][0]['blocking_reason'])
            with self.assertRaises(ValueError):
                self.action('watchlistAccountSchedulePreview',{'account_ids':[str(self.a.id)]},p=principal)
            sync.state='WAITING';self.db.commit()
            q={'account_id':self.a.id,'watchlist_id':self.w.id,'platform':'instagram','handle':'example',
                'province':'Jawa Barat','regency_city':'','dispatch_mode':'APPROVED_RECURRING',
                'approved_policy_revision':1,'approved_policy_actor_id':str(user.id),
                'approved_account_fingerprint':fingerprint(self.w,self.a)}
            run=SocialListeningRun(executed_by='watchlist-auto',query_json=json.dumps(q),status='COMPLETED')
            self.db.add(run);self.db.commit()
            result=self.action('watchlistAccountSchedulePreview',p=principal)
            self.assertTrue(result['accounts'][0]['eligible_for_approval'])
            self.assertEqual(result['accounts'][0]['current_policy_recurring_receipt']['run_id'],str(run.id))
            self.action('saveWatchlistPolicyDraft',{'enabled':True,'own_interval_minutes':120,'expected_revision':1},p=principal)
            self.assertIsNone(self.action('watchlistAccountSchedulePreview',p=principal)['accounts'][0]['current_policy_recurring_receipt'])
