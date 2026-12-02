import hashlib
import unittest
from copy import deepcopy
from app.assessment_review_merge_v13 import reconcile_reviews
from app.assessment_benchmark_gate_v13 import freeze_benchmark

def case(cid,split):
    return {'case_id':cid,'group_id':'group-'+cid,'split':split,
            'source_digest':hashlib.sha256(('Fixture '+cid).encode()).hexdigest()}
def reviewed(row):
    return {**row,'label_status':'HUMAN_VALIDATED','reviewed_strata':['KEYWORD','ORDINARY_ACTIVITY'],
            'expected':{'relevance':'RELEVANT','candidate_ids':[],'candidate_roles':[],
                        'province_code':None,'regency_city_code':None,'screening':'NO_POTENTIAL_VIOLATION_IDENTIFIED'}}
def packet(ref,rows):
    return {'reviewer_reference':ref,'cases':rows}

class ReviewMergeTests(unittest.TestCase):
    def setUp(self):
        self.base=[case('a','refine'),case('b','holdout')]
        self.a=packet('Reviewer 1',[reviewed(x) for x in self.base])
        self.b=deepcopy(self.a);self.b['reviewer_reference']='Reviewer 2'

    def test_agreed_labels_freeze_compatible(self):
        self.b['cases'][0]['reviewed_strata'].reverse()
        result=reconcile_reviews(self.base,self.a,self.b)
        self.assertTrue(result['report']['labels_ready_for_freeze_validation'])
        self.assertFalse(result['report']['initial_target_met'])
        self.assertEqual(result['report']['status_counts'],{'AGREED':2})
        sources={x['case_id']:{'source_id':x['case_id'],'text':'Fixture '+x['case_id']} for x in self.base}
        self.assertEqual(freeze_benchmark(result['gold_cases'],sources,model='fixture')['counts'],{'refine':1,'holdout':1})
        self.assertFalse(result['report']['provider_called'])

    def test_missing_review_never_emits_partial_gold(self):
        self.b['cases'].pop()
        result=reconcile_reviews(self.base,self.a,self.b)
        self.assertIsNone(result['gold_cases'])
        self.assertEqual(result['report']['validated_cases'],1)
        self.assertEqual(result['report']['pending'],[{'case_id':'b','state':'AWAITING_SECOND_REVIEW'}])

    def test_disagreement_and_independent_adjudication(self):
        self.b['cases'][1]['expected']['screening']='UNDETERMINED'
        result=reconcile_reviews(self.base,self.a,self.b)
        self.assertEqual(result['report']['status_counts']['AWAITING_ADJUDICATION'],1)
        self.assertIsNone(result['gold_cases'])
        third=packet('Reviewer 3',[reviewed(self.base[1])])
        result=reconcile_reviews(self.base,self.a,self.b,third)
        self.assertEqual(result['gold_cases'][1]['label_agreement'],'ADJUDICATED')
        self.assertEqual(result['gold_cases'][1]['adjudicator_reference'],'Reviewer 3')
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,self.b,{**third,'reviewer_reference':' REVIEWER 1 '})

    def test_reject_changed_identity_duplicate_reviewer_and_consensus_overwrite(self):
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,{**self.b,'reviewer_reference':'reviewer 1'})
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,self.b,packet('Reviewer 3',[reviewed(self.base[0])]))
        self.b['cases'][0]['split']='holdout'
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,self.b)

    def test_reject_incomplete_or_unbound_candidate_roles(self):
        self.b['cases'][0]['expected']['candidate_roles']=[['unlabelled','MENTIONED']]
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,self.b)
        del self.b['cases'][0]['expected']['candidate_roles']
        with self.assertRaises(ValueError):reconcile_reviews(self.base,self.a,self.b)

    def test_one_partition_never_ready(self):
        result=reconcile_reviews(self.base[:1],packet('A',self.a['cases'][:1]),packet('B',self.b['cases'][:1]))
        self.assertFalse(result['report']['labels_ready_for_freeze_validation'])
        self.assertIsNone(result['gold_cases'])
