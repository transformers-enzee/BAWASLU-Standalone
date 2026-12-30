import copy
import hashlib
import json
import unittest
from pathlib import Path
from sqlalchemy import create_engine,text
from app.assessment_lifecycle_v13 import AssessmentStore,review_handoff,input_key
from app.assessment_v13_pilot import run_shadow
from app.intelligence_assessment_v13 import Evidence,PROMPT_VERSION,POTENTIAL,OPERATIONS,NEGATIVE
from app.candidate_identity_v13 import CandidateResolver

DDL=Path(__file__).resolve().parents[2]/'docs/architecture/PROPOSED-V13-ASSESSMENT-STORE.sql'
SCOPE='campaign:1:actor:9'
BODY='Laporan dugaan pelanggaran di Kota Bandung, Jawa Barat pada 2026-11-25, laporan bernomor 1234.'
LOC={'mention':'Kota Bandung','quote':BODY,'role':'INCIDENT','province':'Jawa Barat'}

def fake_response(model,messages):
    return {'usage':{'prompt_tokens':20,'completion_tokens':10},'choices':[{'message':{'content':json.dumps({
       'categories':[OPERATIONS],'screening':POTENTIAL,'risk':'LOW','fields':{'violation_type':{'value':'dugaan pelanggaran','quote':BODY}},
       'evidence_quote':'dugaan pelanggaran','locations':[LOC],
       'incident_date':{'value':'2026-11-25','quote':BODY},
       'event_anchor':{'value':'laporan bernomor 1234','quote':BODY}})}}]}

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine('sqlite:///:memory:')
        with self.engine.begin() as c:
            for statement in DDL.read_text().split(';'):
                if statement.strip():c.execute(text(statement))
        self.store=AssessmentStore(self.engine)
    def tearDown(self):self.engine.dispose()

    def test_claim_committed_between_read_snapshots(self):
        # Model READ COMMITTED: the exact revision lookup missed the winner,
        # but the following statement can already see its committed row.
        from unittest.mock import patch
        winner, claimed = self.store.claim(SCOPE, 'race', 1, 'a' * 64)
        self.assertTrue(claimed)
        lookup = self.store._row
        for key in ('a' * 64, 'b' * 64):
            misses = [True]
            def first_read_misses(*args):
                return None if misses and misses.pop() else lookup(*args)
            with patch.object(self.store, '_row', side_effect=first_read_misses):
                if key == winner['input_key']:
                    row, acquired = self.store.claim(SCOPE, 'race', 1, key)
                    self.assertEqual((row['run_id'], acquired), (winner['run_id'], False))
                else:
                    with self.assertRaisesRegex(ValueError, 'input changed'):
                        self.store.claim(SCOPE, 'race', 1, key)

    def test_candidate_tracking_full_fixture_handoff_and_no_replay(self):
        calls=[]
        r=CandidateResolver([{'id':'candidate:1','name':'Example Person','aliases':[],
            'channels':[{'account_id':'10','platform':'instagram','handle':'example','registered':True}]}])
        channel={'account_id':'10','platform':'instagram','handle':'example','evidence_link_verified':True}
        e=Evidence('1',BODY,'CANDIDATE_TRACKING')
        key=input_key(e,'fixture',PROMPT_VERSION,r.rows,channel)
        row,claimed=self.store.claim(SCOPE,'1',1,key)
        self.assertTrue(claimed)
        shadow=run_shadow(e,model='fixture',reserve=lambda:True,
           send=lambda *args:(calls.append(args) or fake_response(*args)),
           request_capacity=2,candidate_resolver=r,channel=channel)
        saved=self.store.finish(SCOPE,'1',1,row['run_id'],shadow)
        self.assertEqual(saved['state'],'COMPLETE')
        output=json.loads(saved['result_json'])
        self.assertEqual(len(calls),2)
        self.assertEqual(output['shadow']['assessment']['candidate_identity']['canonical_candidate_ids'],['candidate:1'])
        self.assertEqual(output['handoff']['review_lane'],'STANDARD')
        self.assertFalse(output['handoff']['publication_authorized'])
        self.assertFalse(output['handoff']['eligible_for_reviewed_statistics'])
        replay,claimed=self.store.claim(SCOPE,'1',1,key)
        self.assertFalse(claimed)
        self.assertEqual(replay['run_id'],row['run_id'])
        self.assertIsNone(self.store.get('other-scope','1',1))
        with self.assertRaises(ValueError):self.store.finish(SCOPE,'1',1,row['run_id'],shadow)

    def test_claim_is_not_replayed_and_revision_conflicts(self):
        key='a'*64
        row,claimed=self.store.claim(SCOPE,'2',1,key)
        self.assertFalse(self.store.claim(SCOPE,'2',1,key)[1])
        with self.assertRaises(ValueError):self.store.claim(SCOPE,'2',1,'b'*64)
        with self.assertRaises(ValueError):self.store.claim(SCOPE,'2',2,key,row['run_id'])

    def test_held_on_quota_failure(self):
        e=Evidence('3',BODY,'CANDIDATE_TRACKING')
        row,_=self.store.claim(SCOPE,'3',1,'a'*64)
        shadow=run_shadow(e,model='fixture',reserve=lambda:False,send=lambda *a:self.fail('provider must not run'),
                          request_capacity=2)
        done=self.store.finish(SCOPE,'3',1,row['run_id'],shadow)
        self.assertEqual(done['state'],'HELD')
        with self.assertRaises(ValueError):self.store.claim(SCOPE,'3',2,'b'*64,row['run_id'])

    def test_persisted_edges_and_revision_staleness(self):
        def save(source,body,revision=1,previous=None):
            e=Evidence(source,body,'KEYWORD_SEARCH')
            key=hashlib.sha256(body.encode()).hexdigest()
            r,_=self.store.claim(SCOPE,source,revision,key,previous)
            # Same excerpt on two different stored sources is a duplicate proposal.
            shadow=run_shadow(e,model='fixture',reserve=lambda:True,send=fake_response,request_capacity=2)
            return self.store.finish(SCOPE,source,revision,r['run_id'],shadow)
        a=save('1',BODY);b=save('2',BODY)
        result=self.store.link_latest(SCOPE,'1','2')
        self.assertEqual(result['status'],'DUPLICATE_CONTENT_PROPOSAL')
        self.assertEqual(len(self.store.current_edge_proposals(SCOPE)),1)
        self.store.link_latest(SCOPE,'2','1')
        self.assertEqual(len(self.store.current_edge_proposals(SCOPE)),1)
        self.assertEqual(self.store.current_edge_proposals('other'),[])
        save('1',BODY+' Tambahan.',2,a['run_id'])
        self.assertEqual(self.store.current_edge_proposals(SCOPE),[])

    def test_no_automatic_publication_for_negative_or_unknown(self):
        for screen in (NEGATIVE,'UNDETERMINED','unknown'):
            r=review_handoff({'screening':screen,'verification_status':'COMPLETE'})
            self.assertFalse(r['publication_authorized'])
            self.assertFalse(r['eligible_for_reviewed_statistics'])
        self.assertEqual(review_handoff({'screening':POTENTIAL,'verification_status':'COMPLETE',
              'review_reasons':['HIGH_RISK']})['review_lane'],'ENHANCED')

    def test_identical_next_revision_reuses_only_current_complete_result(self):
        e=Evidence('5',BODY,'CANDIDATE_TRACKING')
        key=input_key(e,'fixture',PROMPT_VERSION,{},None)
        row,claimed=self.store.claim(SCOPE,'5',1,key)
        self.assertTrue(claimed)
        shadow=run_shadow(e,model='fixture',reserve=lambda:True,send=fake_response,request_capacity=2)
        done=self.store.finish(SCOPE,'5',1,row['run_id'],shadow)
        self.assertEqual(done['state'],'COMPLETE')
        reused,claimed=self.store.claim(SCOPE,'5',2,key,done['run_id'])
        self.assertFalse(claimed)
        self.assertEqual(reused['run_id'],done['run_id'])
        self.assertEqual(reused['revision'],1)
        self.assertIsNone(self.store.get(SCOPE,'5',2))
        with self.assertRaises(ValueError):self.store.claim(SCOPE,'5',2,key,'wrong')
        with self.assertRaises(ValueError):self.store.claim(SCOPE,'5',3,key,done['run_id'])
        other,claimed=self.store.claim('campaign:2:actor:9','5',1,key)
        self.assertTrue(claimed)
        self.assertNotEqual(other['run_id'],done['run_id'])
        changed,claimed=self.store.claim(SCOPE,'5',2,'b'*64,done['run_id'])
        self.assertTrue(claimed)
        self.assertEqual(changed['revision'],2)
