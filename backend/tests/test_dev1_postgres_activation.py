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
            w.candidate_aliases_json='["New Fixture Alias"]';db.commit()
            self.assertEqual(action('candidateProjectStatus')['state'],'KEYWORDS_STALE')
            with self.assertRaises(ValueError):guard_collection(db,c,actor)
            synced=action('syncCandidateProject',{'expected_revision':1})
            self.assertEqual(synced['state'],'READY')
            self.assertEqual(synced['project']['revision'],2)
            campaign_action(db,actor,'updateCampaign',{'status':'PAUSED'},cid)
            self.assertEqual(action('candidateProjectStatus')['state'],'PAUSED')
            with self.assertRaises(ValueError):guard_collection(db,c,actor)
            campaign_action(db,actor,'updateCampaign',{'status':'DRAFT'},cid)
            self.assertEqual(action('candidateProjectStatus')['state'],'READY')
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

if __name__=='__main__':unittest.main()
