"""Disposable PostgreSQL activation proof. Never use shared Supabase here."""
import json
import os
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from sqlalchemy import create_engine,text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import Base
from app.models import WatchlistItem,MonitoringCampaign
# Runtime registers this model through the sentiment router; the isolated
# PostgreSQL fixture must register it before Base.metadata.create_all too.
from app.officer_sentiment import OfficerSentimentCorrection
from app.registry import registry_action
from app.campaigns import campaign_action
from app.candidate_projects_v13 import guard_collection
from app.assessment_lifecycle_v13 import AssessmentStore

URL='postgresql+psycopg://qa:qa_local_only@127.0.0.1:5432/bawaslu_dev1_activation_qa'
TABLES=["dev1_v13_assessment_runs","dev1_v13_incident_edges","dev1_watchlist_policy_revisions","dev1_watchlist_alias_decisions","dev1_candidate_projects"]
ARCH=Path(__file__).resolve().parents[2]/'docs/architecture'

class PostgreSQLActivationProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv('BAWASLU_DEV1_DISPOSABLE_POSTGRES')!='YES' or os.getenv('BAWASLU_TEST_DATABASE_URL')!=URL:
            raise RuntimeError('Explicit disposable loopback CI database required')
        cls.engine=create_engine(URL)
        with cls.engine.begin() as c:
            if c.execute(text('SELECT current_database()')).scalar_one()!='bawaslu_dev1_activation_qa':
                raise RuntimeError('Unexpected database')
            if c.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")).scalar_one()!=0:
                raise RuntimeError('Fresh disposable database required')
            for role in ('anon','authenticated','service_role'):
                c.execute(text('CREATE ROLE '+role+' NOLOGIN'))
                c.execute(text('GRANT USAGE ON SCHEMA public TO '+role))
            # Emulate old Supabase default grants on newly created objects.
            c.execute(text('ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO anon, authenticated, service_role'))
        Base.metadata.create_all(cls.engine)
        with cls.engine.begin() as c:
            for filename in ('PROPOSED-V13-ASSESSMENT-STORE.sql','PROPOSED-DEV1-WATCHLIST-REVIEW.sql','PROPOSED-DEV1-CANDIDATE-PROJECTS.sql','PROPOSED-DEV1-STORAGE-SECURITY.sql'):
                # Proposal files contain ordinary SQL plus full-line comments.
                # Execute each complete trusted repository script with psycopg,
                # rather than splitting on semicolons inside comments/literals.
                c.exec_driver_sql((ARCH/filename).read_text(encoding='utf-8'))
    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def test_01_storage_access_and_constraints(self):
        with self.engine.connect() as c:
            for table in TABLES:
                self.assertTrue(c.execute(text('SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass(:t)'),{'t':'public.'+table}).scalar_one())
                for role in ('anon','authenticated','service_role'):
                    for privilege in ('SELECT','INSERT','UPDATE','DELETE'):
                        self.assertFalse(c.execute(text('SELECT has_table_privilege(:r,:t,:p)'),{'r':role,'t':'public.'+table,'p':privilege}).scalar_one())
            self.assertEqual(c.execute(text('SELECT count(*) FROM dev1_candidate_projects')).scalar_one(),0)

    def test_01b_activation_readiness_does_not_approve_activation(self):
        admin={'id':'1','role':'National Administrator','geographic_scope':'Nationwide','status':'Active',
               'permissions':{'administration':True,'view_intelligence':True}}
        with Session(self.engine) as db:
            result=registry_action(db,admin,'dev1ActivationReadiness',{})
            self.assertEqual(result['provisioned_count'],5)
            self.assertTrue(result['catalog_checks_passed'])
            self.assertFalse(result['activation_authorized'])
            self.assertFalse(result['shared_writer_compatibility_verified'])
            self.assertFalse(result['database_modified'])
            with self.assertRaises(PermissionError):
                registry_action(db,{**admin,'role':'Provincial Administrator'},'dev1ActivationReadiness',{})
            # Simulate an accidental direct grant without modifying shared storage.
            db.execute(text('GRANT SELECT ON public.dev1_candidate_projects TO authenticated'))
            exposed=registry_action(db,admin,'dev1ActivationReadiness',{})
            self.assertFalse(exposed['catalog_checks_passed'])
            self.assertFalse(exposed['activation_authorized'])
            db.rollback()

    def test_02_concurrent_assessment_claim(self):
        store=AssessmentStore(self.engine)
        gate=Barrier(2)
        def attempt():
            gate.wait(timeout=10)
            return store.claim('fixture-scope','fixture-source',1,'a'*64)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(attempt) for _ in range(2)]
            claims=[f.result(timeout=20) for f in futures]
        self.assertEqual(sum(int(claimed) for _,claimed in claims),1)
        self.assertEqual(claims[0][0]['run_id'],claims[1][0]['run_id'])
        self.assertEqual(store.latest('fixture-scope','fixture-source')['state'],'CLAIMED')

    def test_03_candidate_link_and_coverage_lifecycle(self):
        actor={'id':'1','name':'Fixture','status':'Active','role':'Provincial Administrator','geographic_scope':'Province','province':'Jawa Barat','permissions':{'view_intelligence':True,'manage_watchlist':True,'add_intelligence':True}}
        with Session(self.engine) as db,patch.dict(os.environ,{'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'true'}),patch('app.prism_discover.call') as provider:
            w=WatchlistItem(name='Fixture Person',type='Candidate',province='Jawa Barat',status='Active',candidate_aliases_json='["Fixture Alias"]')
            db.add(w);db.commit()
            wid=str(w.id)
            def action(verb,data=None):
                return registry_action(db,actor,verb,data or {},wid)
            self.assertEqual(action('candidateProjectStatus')['state'],'NOT_LINKED')
            created=action('createCandidateProject',{'confirmed':True,'platforms':['instagram']})
            cid=created['project']['id']
            self.assertEqual(created['state'],'READY')
            c=db.get(MonitoringCampaign,int(cid))
            guard_collection(db,c,actor)
            with self.assertRaises(ValueError):guard_collection(db,c,actor,legacy=True)
            with self.assertRaises(ValueError):action('createCandidateProject',{'confirmed':True,'platforms':['instagram']})
            db.rollback()
            campaign_action(db,actor,'updateCampaign',{'platforms':['youtube'],'language':'id'},cid)
            self.assertEqual(action('candidateProjectStatus')['project']['platforms'],['youtube'])
            self.assertEqual(action('candidateProjectStatus')['project']['revision'],2)
            w.candidate_aliases_json='["New Fixture Alias"]';db.commit()
            self.assertEqual(action('candidateProjectStatus')['state'],'KEYWORDS_STALE')
            with self.assertRaises(ValueError):guard_collection(db,c,actor)
            with self.assertRaises(ValueError):action('syncCandidateProject',{'expected_revision':1})
            db.rollback()
            synced=action('syncCandidateProject',{'expected_revision':2})
            self.assertEqual(synced['state'],'READY')
            self.assertEqual(synced['project']['revision'],3)
            campaign_action(db,actor,'updateCampaign',{'status':'PAUSED'},cid)
            self.assertEqual(action('candidateProjectStatus')['state'],'PAUSED')
            self.assertEqual(action('candidateProjectStatus')['project']['revision'],4)
            with self.assertRaises(ValueError):guard_collection(db,c,actor)
            campaign_action(db,actor,'updateCampaign',{'status':'DRAFT'},cid)
            self.assertEqual(action('candidateProjectStatus')['state'],'READY')
            self.assertEqual(action('candidateProjectStatus')['project']['revision'],5)
            # The partial unique index independently blocks a second active link.
            extra=MonitoringCampaign(name='Duplicate fixture',created_by='1',status='DRAFT',province='Jawa Barat')
            db.add(extra);db.flush()
            with self.assertRaises(IntegrityError):
                with db.begin_nested():
                    db.execute(text("INSERT INTO dev1_candidate_projects(campaign_id,watchlist_id,revision,created_by,created_at) VALUES (:c,:w,1,'1','fixture')"),{'c':extra.id,'w':w.id})
            db.rollback()
            campaign_action(db,actor,'deleteCampaign',{'confirm_name':c.name},cid)
            self.assertEqual(action('candidateProjectStatus')['state'],'NOT_LINKED')
            provider.assert_not_called()


    def test_04_stage_reservation_is_atomic_and_non_replayable(self):
        store=AssessmentStore(self.engine)
        row,claimed=store.claim('receipt-fixture','source',1,'b'*64)
        self.assertTrue(claimed)
        args=('receipt-fixture','source',1,row['run_id'],'b'*64)
        self.assertFalse(store.reserve_stage(*args,'VERIFIER'))
        gate=Barrier(2)
        def attempt():
            gate.wait(timeout=10)
            return store.reserve_stage(*args,'PRIMARY')
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(attempt) for _ in range(2)]
            self.assertEqual(sum(int(f.result(timeout=20)) for f in futures),1)
        self.assertFalse(store.reserve_stage(*args,'VERIFIER'))
        self.assertTrue(store.record_stage_outcome(*args,'PRIMARY','RESPONSE_RECEIVED',{'prompt_tokens':14,'completion_tokens':5}))
        self.assertFalse(store.record_stage_outcome(*args,'PRIMARY','RESPONSE_RECEIVED',{}))
        self.assertTrue(store.reserve_stage(*args,'VERIFIER'))
        self.assertFalse(store.reserve_stage(*args,'VERIFIER'))
        self.assertFalse(store.reserve_stage(*args,'PRIMARY'))
        saved=store.latest('receipt-fixture','source')
        self.assertEqual([x['stage'] for x in json.loads(saved['result_json'])['reserved_stages']],['PRIMARY','VERIFIER'])
        self.assertFalse(store.claim('receipt-fixture','source',1,'b'*64)[1])
        with self.assertRaises(ValueError):store.claim('receipt-fixture','source',2,'c'*64,row['run_id'])

    def test_05_exact_approved_assessment_with_injected_responder(self):
        from app.models import User,AccessGrant,SocialListeningRun,SocialListeningResult
        from app.access import profile
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.assessment_lifecycle_v13 import input_key
        from app.intelligence_assessment_v13 import PROMPT_VERSION
        from app.candidate_assessment_runner_v13 import run_approved_watchlist_assessment
        body='Approved Fixture Person community activity report.'
        with Session(self.engine) as db:
            user=User(email='dispatch-fixture@example.invalid',password_hash='fixture')
            db.add(user);db.flush()
            grant=AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',
                permissions_json=json.dumps({'view_intelligence':True,'review_ai_suggestions':True}),status='Active')
            w=WatchlistItem(name='Approved Fixture Person',type='Candidate',province='Jawa Barat',status='Active')
            run=SocialListeningRun(query_json=json.dumps({'province':'Jawa Barat','regency_city':''}),status='COMPLETED')
            db.add_all([grant,w,run]);db.flush()
            source=SocialListeningResult(run_id=run.id,platform='instagram',content_type='post',text_content=body,observed_handle='news')
            db.add(source);db.commit()
            aid,wid,sid=user.id,w.id,source.id
            e,r,c=load_independent_watchlist_evidence(db,profile(db,user),wid,sid)
            key=input_key(e,'fixture',PROMPT_VERSION,r.rows,c)
        from app.candidate_assessment_runner_v13 import exact_assessment_approved,assessment_pilot_action
        approvals={'actor_id':str(aid),'watchlist_id':str(wid),'result_id':str(sid),'model':'fixture',
                   'revision':1,'input_key':key,'previous_run_id':None}
        self.assertTrue(exact_assessment_approved([approvals,{**approvals,'result_id':'999'}],approvals))
        self.assertFalse(exact_assessment_approved([approvals,approvals],approvals))
        self.assertFalse(exact_assessment_approved([approvals,{},{}],approvals))
        with Session(self.engine) as db:
            with self.assertRaises(PermissionError):assessment_pilot_action(db,profile(db,db.get(User,aid)),wid,{'result_id':sid})
        calls=[]
        def send(model,messages):
            calls.append(messages)
            # Force mandatory verifier; return a well-formed fixture output.
            return {'choices':[{'message':{'content':json.dumps({
                'categories':['ELECTORAL_OPERATIONS'],'screening':'UNDETERMINED','risk':'HIGH','fields':{},
                'relevance':{'label':'RELEVANT','quote':body,'reason':'Fixture only'}
            })}}]}
        store=AssessmentStore(self.engine)
        args={'actor_id':aid,'watchlist_id':wid,'result_id':sid,'revision':1,'expected_input_key':key,'confirmed':True,'send':send}
        env={'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture','BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED':'false',
             'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_APPROVAL':json.dumps(approvals)}
        with patch.dict(os.environ,env):
            with self.assertRaises(PermissionError):run_approved_watchlist_assessment(self.engine,store,**args)
            self.assertEqual(calls,[])
            os.environ['BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED']='true'
            os.environ['BAWASLU_DEV1_WATCHLIST_ASSESSMENT_APPROVAL']=json.dumps([approvals,{**approvals,'result_id':'999'}])
            with self.assertRaises(PermissionError):run_approved_watchlist_assessment(self.engine,store,**{**args,'confirmed':False})
            result=run_approved_watchlist_assessment(self.engine,store,**args)
            self.assertEqual(result['attempted_requests'],2)
            self.assertEqual(result['state'],'COMPLETE')
            self.assertFalse(result['publication_authorized'])
            again=run_approved_watchlist_assessment(self.engine,store,**args)
            self.assertEqual(again['attempted_requests'],0)
            self.assertEqual(len(calls),2)
            stored=store.latest(f'watchlist:{wid}:actor:{aid}',str(sid))
            saved=json.loads(stored['result_json'])
            self.assertEqual([x['stage'] for x in saved['reserved_stages']],['PRIMARY','VERIFIER'])
            self.assertFalse(saved['handoff']['publication_authorized'])
            self.assertTrue(all(x['outcome']=='RESPONSE_RECEIVED' for x in saved['reserved_stages']))
            self.assertTrue(all(x['usage']['usage_reported'] is False for x in saved['reserved_stages']))
            # Exercise the real registry interface on the same persisted fixture.
            os.environ['BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED']='true'
            with Session(self.engine) as db:
                actor=profile(db,db.get(User,aid))
                feed=registry_action(db,actor,'independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'},str(wid))
                self.assertIn(str(sid),[x['id'] for x in feed['posts']])
                status=registry_action(db,actor,'watchlistAssessmentBatchStatus',{'result_ids':[sid]},str(wid))
                self.assertEqual(status['counts'],{'COMPATIBLE_SAVED_ASSESSMENT':1})
                preview=registry_action(db,actor,'watchlistCorrelationPreview',{'result_ids':[sid]},str(wid))
                self.assertTrue(preview['available'])
                self.assertEqual(preview['source_count'],1)
                self.assertFalse(preview['publication_authorized'])
                self.assertEqual(len(calls),2)
                # Current-source mutation invalidates the persisted assessment and correlation.
                db.get(SocialListeningResult,sid).published_at='2026-12-01';db.commit()
                preview=registry_action(db,actor,'watchlistCorrelationPreview',{'result_ids':[sid]},str(wid))
                self.assertEqual(preview['state'],'ASSESSMENTS_NOT_CURRENT')
                self.assertFalse(preview['available'])
                self.assertEqual(len(calls),2)


    def test_06_collection_to_positive_assessment_and_cross_project_reuse(self):
        """Combined actual persistence/authorization path; both providers are fixtures."""
        from app.models import User,AccessGrant,SocialListeningRun,SocialListeningResult,CampaignRun,CampaignEvidence,EvidenceAssessment
        from app.access import profile
        from app.prism_discover import store as ingest
        from app.candidate_evidence_v13 import load_independent_watchlist_evidence
        from app.assessment_lifecycle_v13 import input_key
        from app.intelligence_assessment_v13 import PROMPT_VERSION
        from app.candidate_assessment_runner_v13 import run_approved_watchlist_assessment,current_project_candidate_evidence
        name='Pipeline Fixture Person'
        activity=name+' menghadiri pertemuan warga di Kota Bandung, Jawa Barat.'
        incident='Laporan dugaan politik uang di Kota Bandung, Jawa Barat pada 2026-11-25.'
        anchor='Laporan bernomor PIPELINE-1234'
        bodies=[activity+' '+incident+' '+anchor+'. Sumber pertama.',activity+' '+incident+' '+anchor+'. Sumber kedua.']
        env={'BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED':'true',
             'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL':'fixture',
             'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED':'true',
             'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED':'true','OPENAI_API_KEY':'','SOCIALCRAWL_API_KEY':''}
        calls=[]
        with patch.dict(os.environ,env),patch('app.prism_discover.call',side_effect=AssertionError('Unexpected paid collection')):
            with Session(self.engine) as db:
                user=User(email='pipeline-fixture@example.invalid',password_hash='fixture')
                db.add(user);db.flush()
                db.add(AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',status='Active',
                    permissions_json=json.dumps({'view_intelligence':True,'manage_watchlist':True,'add_intelligence':True,'review_ai_suggestions':True})))
                w=WatchlistItem(name=name,type='Candidate',province='Jawa Barat',status='Active')
                db.add(w);db.commit()
                aid,wid=user.id,w.id
                principal=profile(db,user)
                created=registry_action(db,principal,'createCandidateProject',{'confirmed':True,'platforms':['instagram']},str(wid))
                cid=int(created['project']['id'])
                second=MonitoringCampaign(name='Pipeline second fixture',primary_keywords_json=json.dumps([name]),
                    province='Jawa Barat',platforms_json='["instagram"]',created_by=str(aid),status='DRAFT')
                db.add(second);db.commit();cid2=second.id
                items=[{'id':'pipeline-fixture-'+str(i),'platform':'instagram','url':'https://instagram.com/p/pipeline-fixture-'+str(i),
                    'text':body,'published_at':'2026-11-'+str(26+i)+'T09:00:00Z','author':{'username':'fixture_news'},
                    'judgments':{'relevance':{'p':0.95},'stance':{'label':'negative','confidence':0.9}}} for i,body in enumerate(bodies)]
                for project_id in (cid,cid2):
                    campaign=db.get(MonitoringCampaign,project_id)
                    run=SocialListeningRun(provider='SOCIALCRAWL_PRISM',status='COMPLETED',executed_by=str(aid),
                        query_json=json.dumps({'province':'Jawa Barat','regency_city':'','campaign_id':project_id}))
                    db.add(run);db.flush()
                    db.add(CampaignRun(campaign_id=project_id,social_listening_run_id=run.id,triggered_by='PRISM_DISCOVER'))
                    db.commit()
                    self.assertEqual(ingest(db,run,campaign,items+[items[0]],full_assessment=True),2)
                sources=db.query(SocialListeningResult).filter(SocialListeningResult.provider_result_id.in_([x['id'] for x in items])).order_by(SocialListeningResult.id).all()
                self.assertEqual(len(sources),2)
                ids=[x.id for x in sources]
                self.assertEqual(db.query(CampaignEvidence).filter(CampaignEvidence.campaign_id.in_([cid,cid2])).count(),4)
                # Existing project-specific human decision must survive the candidate pipeline.
                project_assessment=db.query(EvidenceAssessment).filter_by(campaign_id=cid,result_id=ids[0]).one()
                # Keep original provider stance and append a human override,
                # exactly as the existing officer correction model expects.
                project_assessment.model_version='HUMAN_OVERRIDE'
                correction=OfficerSentimentCorrection(campaign_id=cid,result_id=ids[0],sentiment='NEUTRAL',
                    rationale='Synthetic officer correction for isolated pipeline QA',actor_id=aid)
                db.add(correction);db.commit()
                human_id=project_assessment.id;correction_id=correction.id
                original_sentiment=project_assessment.sentiment
                approvals=[]
                for sid in ids:
                    e,r,ch=load_independent_watchlist_evidence(db,principal,wid,sid)
                    approvals.append({'actor_id':str(aid),'watchlist_id':str(wid),'result_id':str(sid),'model':'fixture',
                        'revision':1,'input_key':input_key(e,'fixture',PROMPT_VERSION,r.rows,ch),'previous_run_id':None})
                feed=registry_action(db,principal,'independentWatchlistFeed',{'relation':'THIRD_PARTY_MENTION'},str(wid))
                self.assertEqual({x['id'] for x in feed['posts']},{str(x) for x in ids})
                reviewed=next(x for x in feed['posts'] if x['id']==str(ids[0]))
                classification=next(x for x in reviewed['saved_assessments'] if x['campaign_id']==str(cid))
                self.assertEqual(classification['sentiment'],'NEUTRAL')
                self.assertEqual(classification['sentiment_origin'],'OFFICER_CORRECTION')
                self.assertEqual(classification['ai_sentiment_original'],original_sentiment)
            os.environ['BAWASLU_DEV1_WATCHLIST_ASSESSMENT_APPROVAL']=json.dumps(approvals)
            def send(model,messages):
                calls.append(messages)
                body=json.loads(messages[1]['content'])['source_text']
                return {'choices':[{'message':{'content':json.dumps({
                    'categories':['ELECTORAL_OPERATIONS'],'screening':'POTENTIAL_VIOLATION','risk':'HIGH',
                    'evidence_quote':incident,'fields':{'violation_type':{'value':'politik uang','quote':incident}},
                    'candidate_references':[{'mention':name,'quote':activity,'relationship':'ACTIVITY_PARTICIPANT'}],
                    'activities':[{'mention':name,'quote':activity,'activity_type':'MEETING','activity_quote':'menghadiri pertemuan warga'}],
                    'locations':[{'mention':'Kota Bandung','quote':incident,'role':'INCIDENT','province':'Jawa Barat'},
                                 {'mention':'Kota Bandung','quote':activity,'role':'ACTIVITY','province':'Jawa Barat'}],
                    'incident_date':{'value':'2026-11-25','quote':incident},'event_anchor':{'value':anchor,'quote':anchor},
                    'issue_proposals':[{'code':'MONEY','priority':'PRIMARY','quote':incident}],
                    'relevance':{'label':'RELEVANT','quote':body,'reason':'Fixture only'},
                    'sentiment':{'label':'NEUTRAL','quote':activity}
                })}}]}
            store=AssessmentStore(self.engine)
            for sid,approval in zip(ids,approvals):
                args={'actor_id':aid,'watchlist_id':wid,'result_id':sid,'revision':1,
                    'expected_input_key':approval['input_key'],'confirmed':True,'send':send}
                result=run_approved_watchlist_assessment(self.engine,store,**args)
                self.assertEqual(result['state'],'COMPLETE')
                self.assertEqual(result['attempted_requests'],2)
                self.assertEqual(run_approved_watchlist_assessment(self.engine,store,**args)['attempted_requests'],0)
            self.assertEqual(len(calls),4)
            with Session(self.engine) as db:
                principal=profile(db,db.get(User,aid))
                status=registry_action(db,principal,'watchlistAssessmentBatchStatus',{'result_ids':ids},str(wid))
                self.assertEqual(status['counts'],{'COMPATIBLE_SAVED_ASSESSMENT':2})
                result=current_project_candidate_evidence(db,principal,store,watchlist_id=wid,
                    project_ids=[cid,cid2],result_ids=ids,model='fixture')
                self.assertEqual(result['compatible_candidate_assessment_count'],2)
                self.assertEqual(result['project_link_count'],4)
                for item in result['items']:
                    self.assertEqual(item['assessment']['screening'],'POTENTIAL_VIOLATION')
                    self.assertTrue(item['handoff']['review_required'])
                    self.assertFalse(item['legal_violation_confirmed'])
                    self.assertFalse(item['project_human_decision_reused'])
                preview=registry_action(db,principal,'watchlistCorrelationPreview',{'result_ids':ids},str(wid))
                self.assertTrue(preview['available'])
                self.assertEqual(len(preview['links']),1)
                self.assertEqual(preview['links'][0]['status'],'POSSIBLE_SAME_INCIDENT')
                self.assertFalse(preview['links'][0]['independent_corroboration_established'])
                timeline=preview['activity_timeline']['entries']
                self.assertEqual(len(timeline),2)
                self.assertEqual([x['source_id'] for x in timeline],[str(ids[1]),str(ids[0])])
                self.assertEqual(timeline[0]['reported_location_context']['regency_city'],'Kota Bandung')
                self.assertIsNone(timeline[0]['activity_date'])
                human=db.get(EvidenceAssessment,human_id)
                self.assertEqual((human.model_version,human.sentiment),('HUMAN_OVERRIDE',original_sentiment))
                correction=db.get(OfficerSentimentCorrection,correction_id)
                self.assertEqual(correction.sentiment,'NEUTRAL')
                self.assertEqual(db.query(OfficerSentimentCorrection).filter_by(campaign_id=cid,result_id=ids[0]).count(),1)
                self.assertFalse(preview['publication_authorized'])
                db.get(SocialListeningResult,ids[0]).published_at='2026-12-02';db.commit()
                stale=registry_action(db,principal,'watchlistCorrelationPreview',{'result_ids':ids},str(wid))
                self.assertFalse(stale['available'])
                self.assertEqual(stale['state'],'ASSESSMENTS_NOT_CURRENT')
                self.assertEqual(len(calls),4)



    def test_07_standard_boolean_project_assessments_are_context_bound(self):
        from app.models import User,AccessGrant,SocialListeningRun,SocialListeningResult,CampaignEvidence,EvidenceAssessment
        from app.access import profile
        from app.project_boolean import encode_boolean_project_query
        from app.project_assessment_v13 import current_project_status,run_approved_project_assessment,project_scope
        from app.project_assessment_batch_v13 import project_coverage,current_project_advisory,run_approved_project_batch
        from app.models import AIAssessmentJob,AIBudgetReservation
        from app.auto_relevance import assess_pending_campaign
        body='Fixture election meeting in Kota Bandung, Jawa Barat.'
        env={'BAWASLU_DEV1_PROJECT_ASSESSMENT_MODEL':'fixture','BAWASLU_DEV1_PROJECT_ASSESSMENT_EXECUTION_ENABLED':'false',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL':'{}','OPENAI_API_KEY':'','SOCIALCRAWL_API_KEY':'',
             'BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN':'2','BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN':'2',
             'BAWASLU_AI_ASSESSMENTS_PER_RUN':'2','BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED':'false',
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS':'[]'}
        calls=[];store=AssessmentStore(self.engine)
        with patch.dict(os.environ,env):
            with Session(self.engine) as db:
                user=User(email='project-v13-fixture@example.invalid',password_hash='fixture');db.add(user);db.flush()
                db.add(AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',status='Active',
                    permissions_json=json.dumps({'view_intelligence':True,'review_ai_suggestions':True})))
                projects=[MonitoringCampaign(name='Standard fixture',primary_keywords_json='["election"]',province='Jawa Barat',created_by=str(user.id)),
                          MonitoringCampaign(name='Boolean fixture',primary_keywords_json=encode_boolean_project_query('election AND meeting'),province='Jawa Barat',created_by=str(user.id))]
                run=SocialListeningRun(query_json=json.dumps({'province':'Jawa Barat','regency_city':''}),status='COMPLETED')
                db.add_all([run,*projects]);db.flush()
                source=SocialListeningResult(run_id=run.id,platform='instagram',text_content=body);db.add(source);db.flush()
                extra=SocialListeningResult(run_id=run.id,platform='instagram',text_content=body+' Second capture.');db.add(extra);db.flush()
                db.add(CampaignEvidence(campaign_id=projects[0].id,result_id=extra.id,match_method='KEYWORD'))
                extra_id=extra.id
                for project in projects:db.add(CampaignEvidence(campaign_id=project.id,result_id=source.id,match_method='KEYWORD'))
                human=EvidenceAssessment(campaign_id=projects[0].id,result_id=source.id,model_version='HUMAN_OVERRIDE',sentiment='NEUTRAL',relevance_label='RELEVANT')
                db.add(human);db.commit()
                aid,sid,human_id=user.id,source.id,human.id;cids=[x.id for x in projects]
                actor=profile(db,user)
                previews=[current_project_status(db,actor,store,campaign_id=c,result_id=sid,model='fixture') for c in cids]
                self.assertEqual([x['provenance'] for x in previews],['KEYWORD_SEARCH','BOOLEAN_SEARCH'])
                self.assertNotEqual(previews[0]['input_key'],previews[1]['input_key'])
                self.assertTrue(all(x['state']=='NOT_ASSESSED' for x in previews))
                with self.assertRaises(PermissionError):current_project_status(db,{**actor,'id':'999999'},store,campaign_id=cids[0],result_id=sid,model='fixture')
            def send(model,messages):
                calls.append(json.loads(messages[1]['content']))
                return {'choices':[{'message':{'content':json.dumps({'categories':['ELECTORAL_OPERATIONS'],
                    'screening':'NO_POTENTIAL_VIOLATION_IDENTIFIED','risk':'HIGH','fields':{},
                    'relevance':{'label':'RELEVANT','quote':body,'reason':'fixture'}})}}]}
            os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS']=json.dumps(cids)
            for cid,preview in zip(cids,previews):
                args={'actor_id':aid,'campaign_id':cid,'result_id':sid,'revision':1,'expected_input_key':preview['input_key'],'confirmed':True,'send':send}
                grant={'actor_id':str(aid),'campaign_id':str(cid),'result_id':str(sid),'model':'fixture','revision':1,'input_key':preview['input_key'],'previous_run_id':None}
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL']=json.dumps(grant)
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_EXECUTION_ENABLED']='false'
                with self.assertRaises(PermissionError):run_approved_project_assessment(self.engine,store,**args)
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_EXECUTION_ENABLED']='true'
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED']='false'
                with self.assertRaises(PermissionError):run_approved_project_assessment(self.engine,store,**args)
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED']='true'
                with self.assertRaises(PermissionError):run_approved_project_assessment(self.engine,store,**{**args,'confirmed':False})
                self.assertEqual(assess_pending_campaign(cid)['reason'],'PROJECT_ASSESSMENT_TRANSITION_HOLD')
                with Session(self.engine) as db:
                    job=AIAssessmentJob(campaign_id=cid,result_id=sid,state='PROCESSING',attempts=1);db.add(job);db.commit();job_id=job.id
                with self.assertRaises(PermissionError):run_approved_project_assessment(self.engine,store,**args)
                with Session(self.engine) as db:
                    db.get(AIAssessmentJob,job_id).state='PENDING';db.commit()
                os.environ['BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN']='1'
                with self.assertRaises(PermissionError):run_approved_project_assessment(self.engine,store,**args)
                os.environ['BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN']='2'
                result=run_approved_project_assessment(self.engine,store,**args)
                self.assertEqual(result['state'],'COMPLETE');self.assertEqual(result['attempted_requests'],2)
                reused=run_approved_project_assessment(self.engine,store,**args)
                self.assertTrue(reused['reused']);self.assertEqual(reused['attempted_requests'],0)
                self.assertEqual(store.latest(project_scope(cid,aid),str(sid))['run_id'],result['run_id'])
                with Session(self.engine) as db:
                    reservations=db.query(AIBudgetReservation).filter_by(campaign_id=cid).all()
                    self.assertEqual(sorted(x.reserved_requests for x in reservations),[2,2])
                    self.assertEqual(db.get(AIAssessmentJob,job_id).state,'PENDING')
            self.assertEqual(len(calls),4)
            self.assertEqual(calls[0]['monitoring_context']['boolean_query'],'')
            self.assertEqual(calls[2]['monitoring_context']['boolean_query'],'election AND meeting')
            with Session(self.engine) as db:
                actor=profile(db,db.get(User,aid))
                coverage=project_coverage(db,actor,store,campaign_id=cids[0],result_ids=[sid,extra_id],model='fixture')
                self.assertEqual((coverage['compatible_count'],coverage['unresolved_count']),(1,1))
                advisory=current_project_advisory(db,actor,store,campaign_id=cids[0],result_ids=[sid,extra_id],model='fixture')
                self.assertEqual([x['available'] for x in advisory['items']],[True,False])
                self.assertFalse(advisory['publication_authorized'])
                grant_list=[{'actor_id':str(aid),'campaign_id':str(cids[0]),'result_id':str(result_id),'model':'fixture',
                    'revision':1,'input_key':status['input_key'],'previous_run_id':None} for result_id,status in zip([sid,extra_id],coverage['items'])]
            os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL']=json.dumps(grant_list)
            os.environ['BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN']='4'
            os.environ['BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN']='4'
            batch_args={'actor_id':aid,'campaign_id':cids[0],'grants':grant_list,'confirmed':True,'send':send}
            with self.assertRaises(PermissionError):run_approved_project_batch(self.engine,store,max_requests=1,**batch_args)
            self.assertEqual(len(calls),4)
            result=run_approved_project_batch(self.engine,store,max_requests=2,**batch_args)
            self.assertEqual(result['processed_count'],2)
            self.assertEqual(result['attempted_requests'],2)
            self.assertEqual(result['exit_reason'],'SELECTION_PROCESSED')
            self.assertEqual(run_approved_project_batch(self.engine,store,max_requests=0,**batch_args)['attempted_requests'],0)
            self.assertEqual(len(calls),6)
            with Session(self.engine) as db:
                actor=profile(db,db.get(User,aid))
                self.assertEqual(current_project_status(db,actor,store,campaign_id=cids[0],result_id=sid,model='fixture')['state'],'COMPATIBLE_SAVED_ASSESSMENT')
                db.get(MonitoringCampaign,cids[0]).description='Changed monitoring objective';db.commit()
                self.assertEqual(current_project_status(db,actor,store,campaign_id=cids[0],result_id=sid,model='fixture')['state'],'INPUT_CHANGED')
                self.assertEqual(current_project_status(db,actor,store,campaign_id=cids[1],result_id=sid,model='fixture')['state'],'COMPATIBLE_SAVED_ASSESSMENT')
                saved=db.get(EvidenceAssessment,human_id)
                self.assertEqual((saved.model_version,saved.sentiment,saved.relevance_label),('HUMAN_OVERRIDE','NEUTRAL','RELEVANT'))
                self.assertEqual(len(calls),6)
                from app.project_assessment_progress_v13 import project_progress_page
                page=project_progress_page(db,actor,store,campaign_id=cids[0],model='fixture',page_size=1)
                self.assertEqual(page['counts'],{'INPUT_CHANGED':1})
                self.assertIsNotNone(page['next_after_link_id'])
                second=project_progress_page(db,actor,store,campaign_id=cids[0],model='fixture',page_size=1,
                    after_link_id=page['next_after_link_id'],through_link_id=page['through_link_id'])
                self.assertEqual(second['counts'],{'INPUT_CHANGED':1})
                self.assertTrue(second['scan_page_finished'])
                self.assertFalse(second['complete_project_coverage'])
                status=current_project_status(db,actor,store,campaign_id=cids[0],result_id=sid,model='fixture')
                scope=project_scope(cids[0],aid)
                row,claimed=store.claim(scope,str(sid),2,status['input_key'],status['previous_run_id'])
                self.assertTrue(claimed)
                self.assertTrue(store.reserve_stage(scope,str(sid),2,row['run_id'],status['input_key'],'PRIMARY'))
                progress=project_progress_page(db,actor,store,campaign_id=cids[0],model='fixture')
                interrupted=next(x for x in progress['items'] if x['result_id']==str(sid))
                self.assertEqual(interrupted['state'],'RECONCILIATION_REQUIRED')
                self.assertEqual(interrupted['reconciliation']['diagnostic'],'PROVIDER_OUTCOME_UNCONFIRMED')
                self.assertFalse(interrupted['reconciliation']['automatic_retry'])
                self.assertEqual(store.latest(scope,str(sid))['state'],'CLAIMED')
                self.assertEqual(len(calls),6)
                from app.project_assessment_queue_v13 import pending_project_preview,run_approved_queue_selection
                # Standard project's existing HUMAN_OVERRIDE makes its first job
                # ineligible; use a new unassessed saved source and actual queue.
                queued=SocialListeningResult(run_id=db.get(SocialListeningResult,sid).run_id,platform='instagram',text_content=body+' Queue fixture.')
                db.add(queued);db.flush();qid=queued.id
                db.add(CampaignEvidence(campaign_id=cids[0],result_id=qid,match_method='KEYWORD'))
                db.add(AIAssessmentJob(campaign_id=cids[0],result_id=qid,state='PENDING',attempts=0))
                db.commit()
                qp=pending_project_preview(db,actor,store,campaign_id=cids[0],model='fixture')
                self.assertEqual([g['result_id'] for g in qp['approval_request']],[str(qid)])
                self.assertEqual(qp['maximum_new_requests'],2)
                self.assertFalse(qp['dispatch_authorized'])
                from app.project_assessment_queue_v13 import project_queue_action
                with patch.dict(os.environ,{'BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED':'true'}):
                    view=project_queue_action(db,actor,cids[0],{'limit':1})
                    self.assertTrue(view['available'])
                    self.assertEqual(view['approval_request'],qp['approval_request'])
                    self.assertFalse(view['paid_provider_called'])
                    with self.assertRaises(PermissionError):project_queue_action(db,{**actor,'id':'999999'},cids[0],{})
                os.environ['BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL']=json.dumps(qp['approval_request'])
                os.environ['BAWASLU_AI_DAILY_REQUEST_LIMIT_PER_CAMPAIGN']='6'
                os.environ['BAWASLU_AI_LIFETIME_REQUEST_LIMIT_PER_CAMPAIGN']='6'
                from app.project_assessment_dispatch_v13 import start_action
                request={'approval_request':qp['approval_request'],'max_requests':2,'confirmed':True}
                with patch.dict(os.environ,{'BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED':'true','BAWASLU_DEV1_PROJECT_ASSESSMENT_HTTP_START_ENABLED':'true','OPENAI_API_KEY':'fixture-only'}):
                    with self.assertRaises(PermissionError):start_action(db,actor,cids[0],{**request,'confirmed':False})
                    with self.assertRaises(PermissionError):start_action(db,actor,cids[0],{**request,'max_requests':4})
                    accepted=start_action(db,actor,cids[0],request)
                    self.assertEqual(accepted['state'],'DISPATCH_ACCEPTED')
                    self.assertFalse(accepted['paid_provider_called'])
                    self.assertEqual(len(calls),6)
                queued_args={'actor_id':aid,'campaign_id':cids[0],'grants':qp['approval_request'],'confirmed':True,'send':send}
                outcome=run_approved_queue_selection(self.engine,store,max_requests=2,**queued_args)
                self.assertEqual(outcome['attempted_requests'],2)
                self.assertFalse(outcome['legacy_queue_modified'])
                self.assertEqual(run_approved_queue_selection(self.engine,store,max_requests=0,**queued_args)['attempted_requests'],0)
                self.assertEqual(len(calls),8)
                self.assertEqual(db.query(AIAssessmentJob).filter_by(campaign_id=cids[0],result_id=qid).one().state,'PENDING')
                with self.assertRaises(PermissionError):
                    project_progress_page(db,{**actor,'id':'999999'},store,campaign_id=cids[0],model='fixture')

    def test_08_approved_recurring_worker_persists_and_respects_schedule(self):
        """Exercise real scheduler, claim, source persistence and budget receipts."""
        from datetime import datetime,timedelta
        from sqlalchemy.orm import sessionmaker
        from app import watchlist_auto as worker
        from app.access import profile
        from app.models import (User,AccessGrant,SourceAccount,WatchlistAccountSync,
                                WatchlistAccountEvidence,SocialListeningProviderUsage)
        from app.watchlist_reference_readiness_v13 import fingerprint
        with Session(self.engine) as db:
            user=User(email='recurring-proof@example.invalid',password_hash='fixture')
            db.add(user);db.flush()
            grant=AccessGrant(user_id=user.id,geographic_scope='Province',province='Jawa Barat',
                permissions_json=json.dumps({'view_intelligence':True,'manage_watchlist':True}),status='Active')
            w=WatchlistItem(name='Recurring Fixture',type='Candidate',province='Jawa Barat',status='Active')
            db.add_all([grant,w]);db.flush()
            account=SourceAccount(watchlist_id=w.id,platform='instagram',handle='recurring_fixture',
                                  url='https://instagram.com/recurring_fixture',province='Jawa Barat')
            other=SourceAccount(watchlist_id=w.id,platform='instagram',handle='not_approved_fixture',
                                url='https://instagram.com/not_approved_fixture',province='Jawa Barat')
            db.add_all([account,other]);db.commit()
            aid,oid,wid,uid=account.id,other.id,w.id,user.id
            approval={str(wid):{'revision':1,'accounts':{str(aid):'instagram:recurring_fixture'},
                      'account_fingerprints':{str(aid):fingerprint(w,account)}}}
            config={'BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED':'true',
                'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED':'true','BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED':'true',
                'BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'100','SOCIALCRAWL_API_KEY':'fixture-only',
                'BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES':json.dumps(approval),
                'BAWASLU_WATCHLIST_RECURRING_CAMPAIGNS':''}
            with patch.dict(os.environ,config):
                registry_action(db,profile(db,user),'saveWatchlistPolicyDraft',
                                {'enabled':True,'own_interval_minutes':60,'expected_revision':0},str(wid))
        calls=[]
        def response(payload):
            calls.append(payload)
            return {'success':True,'data':{'results':[{'status':'ok',
                'data':{'author':{'username':'recurring_fixture'}},
                'posts':{'status':'ok','pagination':{'has_more':False},'items':[{'post':{
                    'id':'recurring-proof-source','url':'https://instagram.com/p/recurring-proof/',
                    'author':{'username':'recurring_fixture','display_name':'Fixture'},
                    'content':{'text':'An ordinary public activity without monitored keywords'},
                    'published_at':'2026-11-01T00:00:00Z'}}]}}]},
                'credits_used':2,'credits_remaining':80,'request_id':'recurring-proof-'+str(len(calls))}
        real_sync=worker.sync_account
        def sync(account_id,**kwargs):
            self.assertEqual(account_id,aid)
            self.assertTrue(kwargs.get('approved_only'))
            return real_sync(account_id,client=response,**kwargs)
        with patch.dict(os.environ,config),patch.object(worker,'SessionLocal',sessionmaker(bind=self.engine)),patch.object(worker,'sync_account',side_effect=sync),patch.object(worker.httpx,'Client',side_effect=AssertionError('Real network forbidden')):
            worker.run_due_cycle(approved_only=True)
            self.assertEqual(len(calls),1)
            with Session(self.engine) as db:
                state=db.get(WatchlistAccountSync,aid)
                self.assertEqual(state.state,'WAITING')
                self.assertEqual(state.last_post_id,'recurring-proof-source')
                self.assertEqual(db.query(WatchlistAccountEvidence).filter_by(account_id=aid).count(),1)
                self.assertIsNone(db.get(WatchlistAccountSync,oid))
            worker.run_due_cycle(approved_only=True)
            self.assertEqual(len(calls),1,'Not due; no additional provider request')
            with Session(self.engine) as db:
                state=db.get(WatchlistAccountSync,aid)
                state.last_checked_at=datetime.utcnow()-timedelta(minutes=61)
                state.next_check_at=datetime.utcnow()-timedelta(minutes=1)
                db.commit()
            worker.run_due_cycle(approved_only=True)
            self.assertEqual(len(calls),2)
            self.assertEqual(calls[1]['items'][0]['stop_at_id'],'recurring-proof-source')
            with Session(self.engine) as db:
                self.assertEqual(db.query(WatchlistAccountEvidence).filter_by(account_id=aid).count(),1)
                self.assertEqual(db.query(SocialListeningProviderUsage).filter(SocialListeningProviderUsage.provider_request_id.in_(['recurring-proof-1','recurring-proof-2'])).count(),2)
                state=db.get(WatchlistAccountSync,aid)
                state.last_checked_at=datetime.utcnow()-timedelta(minutes=61)
                state.next_check_at=datetime.utcnow()-timedelta(minutes=1)
                user=db.get(User,uid)
                registry_action(db,profile(db,user),'saveWatchlistPolicyDraft',
                                {'enabled':False,'own_interval_minutes':60,'expected_revision':1},str(wid))
                db.commit()
            worker.run_due_cycle(approved_only=True)
            self.assertEqual(len(calls),2,'Revoked policy must not dispatch')

    def test_09_scoped_changed_capture_and_assessment_link_integrity(self):
        """Actual write-side path on disposable PostgreSQL, no provider calls."""
        from app.models import SocialListeningRun,SocialListeningResult,CampaignRun,CampaignEvidence,EvidenceAssessment
        from app.prism_discover import store
        with Session(self.engine) as db,patch.dict(os.environ,{'OPENAI_API_KEY':'','SOCIALCRAWL_API_KEY':''}),patch('app.prism_discover.call',side_effect=AssertionError('Provider forbidden')):
            body='Scoped fixture monitoring public activity'
            raw={'id':'d13-pg-scope-proof','platform':'instagram','url':'https://instagram.com/p/d13-pg-scope-proof',
                 'text':body,'published_at':'2026-11-01T00:00:00Z','author':{'username':'d13_fixture'}}
            def setup(province):
                campaign=MonitoringCampaign(name='D13 provenance '+(province or 'National'),province=province,
                    primary_keywords_json='["Scoped fixture"]',platforms_json='["instagram"]',created_by='1',status='DRAFT')
                db.add(campaign);db.flush()
                run=SocialListeningRun(provider='SOCIALCRAWL_PRISM',status='COMPLETED',
                    query_json=json.dumps({'province':province,'regency_city':'','campaign_id':campaign.id}))
                db.add(run);db.flush()
                db.add(CampaignRun(campaign_id=campaign.id,social_listening_run_id=run.id))
                db.commit();return campaign,run
            national,nr=setup('')
            regional,rr=setup('Jawa Barat')
            self.assertEqual(store(db,nr,national,[raw],full_assessment=True),1)
            self.assertEqual(store(db,rr,regional,[raw,raw],full_assessment=True),1)
            a=db.query(SocialListeningResult).filter_by(run_id=nr.id).one()
            b=db.query(SocialListeningResult).filter_by(run_id=rr.id).one()
            self.assertNotEqual(a.id,b.id)
            human=db.query(EvidenceAssessment).filter_by(campaign_id=regional.id,result_id=b.id).one()
            human.model_version='HUMAN';human.sentiment='NEUTRAL';db.commit()
            changed={**raw,'text':body+' Updated content.'}
            self.assertEqual(store(db,rr,regional,[changed,changed],full_assessment=True),1)
            self.assertEqual(store(db,rr,regional,[changed],full_assessment=True),1)
            db.refresh(human);self.assertEqual(human.model_version,'HUMAN')
            self.assertEqual(human.sentiment,'NEUTRAL')
            self.assertEqual(b.text_content,body)
            rows=db.query(SocialListeningResult).filter_by(provider_result_id=raw['id']).all()
            self.assertEqual(len(rows),3)
            self.assertEqual(db.query(CampaignEvidence).filter_by(campaign_id=national.id).count(),1)
            self.assertEqual(db.query(CampaignEvidence).filter_by(campaign_id=regional.id).count(),2)

    def test_document_fixture_shared_budget(self):
        from app.assessment_public_document_shared_budget_20261207 import reserve,finish
        with self.engine.begin() as c:
            c.exec_driver_sql((ARCH/'PROPOSED-DEV1-DOCUMENT-QA-BUDGET.sql').read_text(encoding='utf-8'))
            self.assertTrue(c.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('dev1_document_qa.attempts')")).scalar_one())
            for role in ('anon','authenticated','service_role'):
                self.assertFalse(c.execute(text("SELECT has_schema_privilege(:r,'dev1_document_qa','USAGE')"),{'r':role}).scalar_one())
                for privilege in ('SELECT','INSERT','UPDATE','DELETE'):
                    self.assertFalse(c.execute(text("SELECT has_table_privilege(:r,'dev1_document_qa.attempts',:p)"),{'r':role,'p':privilege}).scalar_one())
        gate=Barrier(3)
        def attempt():
            gate.wait(timeout=10)
            try:
                return reserve(self.engine,request_digest='a'*64,dataset_digest='b'*64,model='gpt-4o-mini',split='validation')
            except PermissionError:
                return None
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures=[pool.submit(attempt) for _ in range(3)]
            ids=[f.result(timeout=20) for f in futures]
        ids=[x for x in ids if x]
        self.assertEqual(len(ids),2)
        finish(self.engine,ids[0],status='COMPLETED',input_tokens=300,output_tokens=120,response_digest='c'*64)
        finish(self.engine,ids[1],status='FAILED_OR_UNCERTAIN')
        with self.assertRaises(ValueError):
            finish(self.engine,ids[1],status='FAILED_OR_UNCERTAIN')
        with self.assertRaises(PermissionError):
            reserve(self.engine,request_digest='a'*64,dataset_digest='b'*64,model='gpt-4o-mini',split='validation')
        with self.engine.connect() as c:
            self.assertEqual(c.execute(text("SELECT count(*) FROM dev1_document_qa.attempts")).scalar_one(),2)

    def test_notice_receipt_reuse_guard(self):
        from app.assessment_public_notice_eval_20261207 import _reserve,_receipt,_read_receipt
        from app.assessment_public_notice_reference_20261207 import result_receipt
        from app.assessment_registry_snapshot_20261207 import digest_text
        approval={"campaign_id":"1","result_id":"2","source_digest":digest_text("fictional institutional notice"),"expected":{}}
        digest="d"*64
        with Session(self.engine) as db:
            self.assertEqual(_read_receipt(db,digest,approval)["status"],"NOT_RESERVED")
            _reserve(db,digest)
            self.assertEqual(_read_receipt(db,digest,approval)["status"],"RESERVED_OR_UNCERTAIN")
            with self.assertRaises(PermissionError):_reserve(db,digest)
            summary=result_receipt([{"field":f,"status":"MATCH"} for f in ("event_date","administrative_location","regulation_id")],approval,digest)
            _receipt(db,digest,"COMPLETED",{"input_tokens":20,"output_tokens":10},summary)
            result=_read_receipt(db,digest,approval)
            self.assertEqual(result["status"],"COMPLETED")
            self.assertEqual(result["evaluation_summary"]["matched_fields"],3)
            changed={**approval,"result_id":"3"}
            self.assertIsNone(_read_receipt(db,digest,changed)["evaluation_summary"])

    def test_public_notice_saved_capture_readiness(self):
        from app.models import MonitoringCampaign,SocialListeningRun,SocialListeningResult,CampaignEvidence
        from app.assessment_public_notice_eval_20261207 import action,APPROVALS,FLAG
        from app.assessment_registry_snapshot_20261207 import digest_text
        p={"id":"1","role":"National Administrator","geographic_scope":"Nationwide","status":"Active",
            "permissions":{"administration":True,"view_intelligence":True}}
        source="Fictional institutional QA example: Pemungutan suara 14 Februari 2024."
        url="https://jdih.kpu.go.id/fictional-qa-only"
        with Session(self.engine) as db,patch.dict(os.environ,{FLAG:"false",APPROVALS:"[]","OPENAI_API_KEY":""}),patch("app.assessment_public_notice_eval_20261207._send",side_effect=AssertionError("No provider call")) as sender:
            c=MonitoringCampaign(name="Fictional public document QA",created_by="1",status="DRAFT")
            other=MonitoringCampaign(name="Unlinked public document QA",created_by="1",status="DRAFT")
            run=SocialListeningRun(provider="SOCIALCRAWL_PRISM",status="COMPLETED",query_json="{}")
            db.add_all([c,other,run]);db.flush()
            item=SocialListeningResult(run_id=run.id,platform="online_news",canonical_url=url,text_content=source)
            ordinary=SocialListeningResult(run_id=run.id,platform="facebook",canonical_url="https://www.facebook.com/fictional-qa",text_content="Fictional ordinary post")
            db.add_all([item,ordinary]);db.flush()
            db.add_all([CampaignEvidence(campaign_id=c.id,result_id=item.id),CampaignEvidence(campaign_id=c.id,result_id=ordinary.id)])
            db.commit()
            cid,rid=str(c.id),str(item.id)
            args={"result_id":rid}
            empty=action(db,p,cid,{"mode":"catalog"})
            self.assertEqual(empty["documents"],[])
            self.assertEqual(empty["actual_provider_requests"],0)
            blocked=action(db,p,cid,args)
            self.assertEqual(blocked["status"],"SOURCE_APPROVAL_REQUIRED")
            self.assertFalse(blocked["run_available"])
            self.assertEqual(action(db,p,cid,{"result_id":str(ordinary.id)})["status"],"OFFICIAL_DOCUMENT_REVIEW_REQUIRED")
            self.assertFalse(action(db,p,cid,{"result_id":str(ordinary.id)})["run_available"])
            with self.assertRaises(PermissionError):action(db,p,str(other.id),args)
            with self.assertRaises(PermissionError):action(db,{**p,"role":"Provincial Administrator"},cid,args)
            approval={"campaign_id":cid,"result_id":rid,"source_url":url,"source_digest":digest_text(source),"excerpt":source,
                "scope":"REVIEWED_INSTITUTIONAL_NOTICE_NO_PERSON_DATA","expected":{
                    "event_date":{"value":"2024-02-14","quote":"14 Februari 2024"},
                    "administrative_location":{"value":None,"quote":None},
                    "regulation_id":{"value":None,"quote":None}}}
            with patch.dict(os.environ,{APPROVALS:json.dumps([approval])}):
                catalog=action(db,p,cid,{"mode":"catalog"})
                self.assertEqual([r["id"] for r in catalog["documents"]],[rid])
                self.assertEqual(action(db,p,str(other.id),{"mode":"catalog"})["documents"],[])
                with self.assertRaises(ValueError):action(db,p,cid,{"mode":"catalog","result_id":rid})
                ready=action(db,p,cid,args)
                self.assertTrue(ready["source_approved"])
                self.assertEqual(ready["status"],"EXECUTION_DISABLED")
                self.assertEqual(ready["reference_review"]["basis"],"REVIEWER_REFERENCE_ANSWER")
                self.assertFalse(ready["run_available"])
                self.assertEqual(ready["actual_provider_requests"],0)
                with self.assertRaises(PermissionError):
                    action(db,p,cid,{**args,"mode":"run","confirmed":True,"request_digest":ready["request_digest"]})
            sender.assert_not_called()

    def test_synthetic_pair_paid_gate_and_mocked_execution(self):
        from app.assessment_public_document_pair_20261207 import action,FLAG
        from app.assessment_public_document_benchmark_20261207 import load_cases
        p={"role":"National Administrator","geographic_scope":"Nationwide","status":"Active",
            "permissions":{"administration":True,"view_intelligence":True}}
        pred={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in load_cases()["cases"] if c["split"]=="validation"}
        fake={"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"predictions":pred})}}],"usage":{"prompt_tokens":50,"completion_tokens":25}}
        with Session(self.engine) as db,patch.dict(os.environ,{FLAG:"false","OPENAI_API_KEY":"mock-only"}),patch("app.assessment_public_document_pair_20261207._send",return_value=fake) as sender:
            plan=action(db,p,{"mode":"preview","split":"validation"})
            self.assertFalse(plan["run_available"])
            self.assertIn("EXECUTION_DISABLED",plan["execution_blockers"])
            self.assertNotIn("UTC_DAILY_ALLOWANCE_EXHAUSTED",plan["execution_blockers"])
            self.assertEqual(plan["actual_provider_requests"],0)
            args={"mode":"run","split":"validation","confirmed":True,"pair_digest":plan["pair_digest"]}
            with self.assertRaises(PermissionError):action(db,p,args)
            with self.assertRaises(PermissionError):action(db,{**p,"role":"Other"},{"mode":"preview"})
            sender.assert_not_called()
            with patch.dict(os.environ,{FLAG:"true","BAWASLU_DEV1_SYNTHETIC_CHALLENGE_EVAL_ENABLED":"false"}):
                challenge=action(db,p,{"mode":"preview","split":"challenge"})
                self.assertFalse(challenge["run_available"])
                self.assertEqual(challenge["case_count"],12)
                with self.assertRaises(PermissionError):action(db,p,{"mode":"run","split":"challenge","confirmed":True,"pair_digest":challenge["pair_digest"]})
                sender.assert_not_called()
                with self.assertRaises(PermissionError):action(db,p,{**args,"confirmed":False})
                with self.assertRaises(PermissionError):action(db,p,{**args,"pair_digest":"wrong"})
                result=action(db,p,args)
                self.assertEqual(sender.call_count,2)
                self.assertEqual(result["receipt"]["result"]["comparison"]["layer1_score"]["correct"],6)
                self.assertEqual(result["receipt"]["result"]["comparison"]["layer2_score"]["correct"],6)
                receipt=action(db,p,{"mode":"preview","split":"validation"})
                self.assertEqual(receipt["receipt"]["status"],"COMPLETED")
                self.assertEqual(receipt["diagnostics"]["outcomes"]["BOTH_CORRECT"],6)
                self.assertEqual(receipt["diagnostics"]["basis"],"SAVED_MODEL_FIXTURES")
                self.assertFalse(receipt["run_available"])
                self.assertIn("EXISTING_RECEIPT",receipt["execution_blockers"])
                self.assertIn("UTC_DAILY_ALLOWANCE_EXHAUSTED",receipt["execution_blockers"])
                with self.assertRaises(PermissionError):action(db,p,args)
                from app.assessment_public_document_quota_20261207 import PAIR_DAILY,PAIR_TOTAL
                with patch.dict(os.environ,{PAIR_DAILY:"10",PAIR_TOTAL:"50","BAWASLU_DEV1_SYNTHETIC_CHALLENGE_EVAL_ENABLED":"true"}):
                    next_plan=action(db,p,{"mode":"preview","split":"challenge"})
                    self.assertTrue(next_plan["run_available"])
                    self.assertEqual(next_plan["budget"],{"pairs_remaining_today":9,"pairs_remaining_total":49})
                    self.assertFalse(action(db,p,{"mode":"preview","split":"validation"})["run_available"])
                    with self.assertRaises(PermissionError):action(db,p,args)
                with patch.dict(os.environ,{PAIR_DAILY:"unlimited"}):
                    bad=action(db,p,{"mode":"preview","split":"refine"})
                    self.assertIn("INVALID_QUOTA_CONFIGURATION",bad["execution_blockers"])
                    self.assertFalse(bad["run_available"])
                self.assertEqual(sender.call_count,2)

    def test_advanced_fictional_phase2_runtime(self):
        from app.assessment_public_document_pair_20261207 import prepare,compare,_reserve as reserve_pair,_finish as finish_pair,KIND as PAIR_KIND
        from app.assessment_public_document_phase2_run_20261207 import action,FLAG,KIND as PHASE2_KIND
        from app.models import AuditEvent
        # Only these test-owned fictional receipts are cleaned up, on the
        # explicitly verified disposable loopback CI database in setUpClass.
        # Preserve the real shared-budget rules within each test.
        _,owned_plan=prepare("challenge")
        def cleanup_fixture_receipts():
            with Session(self.engine) as cleanup:
                cleanup.query(AuditEvent).filter_by(subject_type=PAIR_KIND,subject_id=owned_plan["pair_digest"]).delete(synchronize_session=False)
                cleanup.query(AuditEvent).filter_by(subject_type=PHASE2_KIND).delete(synchronize_session=False)
                cleanup.commit()
        self.addCleanup(cleanup_fixture_receipts)
        from app.assessment_public_document_benchmark_20261207 import load_cases,evaluate
        p={"role":"National Administrator","geographic_scope":"Nationwide","status":"Active",
            "permissions":{"administration":True,"view_intelligence":True}}
        gold={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in load_cases("challenge")["cases"]}
        a={k:dict(v) for k,v in gold.items()}
        a["AD01"]={"value":None,"quote":None}
        def fake(req,key):
            rows=json.loads(req["messages"][1]["content"])["cases"]
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"predictions":{c["id"]:gold[c["id"]] for c in rows}})}}],
                "usage":{"prompt_tokens":50,"completion_tokens":25}}
        with Session(self.engine) as db,patch.dict(os.environ,{FLAG:"false","OPENAI_API_KEY":"mock-only"}),patch("app.assessment_public_document_phase2_run_20261207._send",side_effect=fake) as sender:
            blocked=action(db,p,{"mode":"preview"})
            self.assertEqual(blocked["status"],"ADVANCED_PHASE1_REQUIRED")
            self.assertIn("ADVANCED_PHASE1_REQUIRED",blocked["execution_blockers"])
            with self.assertRaises(PermissionError):action(db,p,{"mode":"run","confirmed":True,"execution_digest":"wrong"})
            _,source=prepare("challenge")
            result={**{k:source[k] for k in ("pair_digest","dataset_digest","version")},
                "actual_provider_requests":2,"comparison":compare("challenge",[(a,evaluate(a,split="challenge")),(gold,evaluate(gold,split="challenge"))])}
            reserve_pair(db,source["pair_digest"])
            finish_pair(db,source["pair_digest"],"COMPLETED",result)
            recovery=action(db,p,{"mode":"preview","variant":"recovery"})
            self.assertIn("ORIGINAL_FAILURE_REQUIRED",recovery["execution_blockers"])
            self.assertFalse(recovery["run_available"])
            preview=action(db,p,{"mode":"preview"})
            self.assertFalse(preview["run_available"])
            self.assertEqual(preview["planned_requests"],2)
            args={"mode":"run","confirmed":True,"execution_digest":preview["execution_digest"]}
            with self.assertRaises(PermissionError):action(db,p,args)
            sender.assert_not_called()
            with patch.dict(os.environ,{FLAG:"true"}):
                self.assertTrue(action(db,p,{"mode":"preview"})["run_available"])
                with self.assertRaises(PermissionError):action(db,p,{**args,"confirmed":False})
                with self.assertRaises(PermissionError):action(db,p,{**args,"execution_digest":"stale"})
                with self.assertRaises(ValueError):action(db,p,{**args,"text":"arbitrary"})
                result=action(db,p,args)
                self.assertEqual(sender.call_count,2)
                self.assertEqual(result["comparison"][0]["before"]["correct"],11)
                self.assertEqual(result["comparison"][0]["after"]["correct"],12)
                self.assertEqual(result["batches_remaining"],0)
                saved=action(db,p,{"mode":"preview"})
                self.assertEqual(saved["receipt"]["status"],"COMPLETED")
                self.assertEqual(saved["actual_provider_requests"],0)
                self.assertEqual(saved["comparison"],result["comparison"])
                with self.assertRaises(PermissionError):action(db,p,args)
                from app.assessment_public_document_quota_20261207 import PHASE2_TOTAL
                with patch.dict(os.environ,{PHASE2_TOTAL:"50"}):
                    raised=action(db,p,{"mode":"preview"})
                    self.assertEqual(raised["batches_remaining"],49)
                    self.assertFalse(raised["run_available"])
                    with self.assertRaises(PermissionError):action(db,p,args)
                self.assertEqual(sender.call_count,2)
                recovery=action(db,p,{"mode":"preview","variant":"recovery"})
                self.assertFalse(recovery["run_available"])
                self.assertIn("ORIGINAL_FAILURE_REQUIRED",recovery["execution_blockers"])
                # Exercise a separate failed-original scenario only on the disposable CI DB.
                cleanup_fixture_receipts()
                reserve_pair(db,source["pair_digest"])
                finish_pair(db,source["pair_digest"],"COMPLETED",{**{k:source[k] for k in ("pair_digest","dataset_digest","version")},
                    "actual_provider_requests":2,"comparison":compare("challenge",[(a,evaluate(a,split="challenge")),(gold,evaluate(gold,split="challenge"))])})
                from app.assessment_public_document_phase2_run_20261207 import _reserve,_write
                legacy=action(db,p,{"mode":"preview"})
                _reserve(db,legacy["execution_digest"])
                _write(db,legacy["execution_digest"],"FAILED_OR_UNCERTAIN",{"execution_digest":legacy["execution_digest"],"attempted_requests":1,"token_usage":[]})
                with patch.dict(os.environ,{PHASE2_TOTAL:"2"}):
                    recovery=action(db,p,{"mode":"preview","variant":"recovery"})
                    self.assertTrue(recovery["run_available"])
                    self.assertEqual(recovery["batches_remaining"],1)
                    self.assertEqual(recovery["original_receipt_status"],"FAILED_OR_UNCERTAIN")
                    self.assertNotEqual(recovery["execution_digest"],legacy["execution_digest"])
                    rargs={"mode":"run","variant":"recovery","confirmed":True,"execution_digest":recovery["execution_digest"]}
                    recovered=action(db,p,rargs)
                    self.assertEqual(recovered["receipt"]["status"],"COMPLETED")
                    self.assertEqual(recovered["batches_remaining"],0)
                    self.assertEqual(sender.call_count,4)
                    self.assertEqual(action(db,p,{"mode":"preview"})["receipt"]["status"],"FAILED_OR_UNCERTAIN")
                    with self.assertRaises(PermissionError):action(db,p,rargs)

if __name__=='__main__':unittest.main()
