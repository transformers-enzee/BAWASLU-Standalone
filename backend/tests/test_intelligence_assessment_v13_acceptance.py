import hashlib
import unittest
from app.assessment_acceptance_v13 import assess_readiness,wilson_lower
from app.assessment_benchmark_gate_v13 import freeze_benchmark,STRATA
from app.intelligence_assessment_v13 import PROMPT_VERSION

P='POTENTIAL_VIOLATION'
N='NO_POTENTIAL_VIOLATION_IDENTIFIED'
def corpus(n=2):
    cases=[];sources={};outputs={}
    for j in range(n):
        cid=str(j);body='Synthetic fixture '+cid
        digest=hashlib.sha256(body.encode()).hexdigest()
        split='refine' if j%2==0 else 'holdout'
        expected={'relevance':'RELEVANT','screening':P,'candidate_ids':['candidate:1'],
                  'province_code':'32','regency_city_code':'32.73'}
        cases.append({'case_id':cid,'source_digest':digest,'group_id':'fixture-'+cid,'split':split,
                      'expected':expected,'label_status':'HUMAN_VALIDATED','reviewer_references':['A','B'],
                      'label_agreement':'AGREED','reviewed_strata':sorted(STRATA)})
        sources[cid]={'source_id':cid,'text':body}
        if split=='holdout':
            outputs[cid]={'source_id':cid,'source_digest':digest,'model':'fixture','prompt_version':PROMPT_VERSION,
                          'screening':P,'primary':{'screening':P},'relevance':{'label':'RELEVANT'},
                          'candidate_identity':{'canonical_candidate_ids':['candidate:1']},
                          'incident_context':{'incident_location_proposal':{'province_code':'32','regency_city_code':'32.73'}},
                          'verification_status':'COMPLETE','output_quality':'FORMAT_VALID',
                          'publication_authorized':False,'legal_violation_confirmed':False}
    return freeze_benchmark(cases,sources,model='fixture'),cases,sources,outputs

class AcceptanceTests(unittest.TestCase):
    def test_small_perfect_corpus_is_not_ready(self):
        result=assess_readiness(*corpus())
        self.assertEqual(result['state'],'BLOCKED')
        self.assertIn('INITIAL_CORPUS_TARGET_NOT_MET',result['blockers'])
        self.assertEqual(result['target_checks']['candidate_precision']['observed'],1)
        self.assertLess(result['target_checks']['candidate_precision']['descriptive_wilson_lower_95'],1)
        self.assertFalse(result['milestone_accepted'])

    def test_missing_support_and_critical_errors(self):
        m,c,s,p=corpus()
        p['1']['candidate_identity']={'canonical_candidate_ids':['candidate:2']}
        p['1']['screening']='UNDETERMINED'
        result=assess_readiness(m,c,s,p)
        self.assertIn('CRITICAL_ERRORS_PRESENT',result['blockers'])
        self.assertEqual(result['target_checks']['potential_violation_precision']['state'],'INSUFFICIENT_SUPPORT')
        self.assertEqual(result['target_checks']['potential_violation_recall']['observed'],0)
        self.assertEqual(result['critical_error_types']['MISSED_POTENTIAL_SIGNAL'],1)

    def test_exact_manifest_and_predictions_required(self):
        m,c,s,p=corpus()
        with self.assertRaises(ValueError):assess_readiness(m,c,s,{})
        with self.assertRaises(ValueError):assess_readiness(m,c,s,{'1':{**p['1'],'model':'wrong'}})
        with self.assertRaises(ValueError):assess_readiness(m,c,{**s,'1':{**s['1'],'text':'changed'}},p)
        with self.assertRaises(ValueError):assess_readiness(m,c,s,{**p,'0':p['1']})

    def test_threshold_ready_is_not_milestone_approval(self):
        # Deliberately synthetic, mechanically complete labels. No claim of
        # representative or independently verified human corpus.
        result=assess_readiness(*corpus(300))
        self.assertEqual(result['state'],'READY_FOR_AUTHORIZED_REVIEW')
        self.assertFalse(result['reviewer_identity_verified'])
        self.assertFalse(result['prediction_provider_provenance_verified'])
        self.assertFalse(result['production_accuracy_measured'])
        self.assertFalse(result['deployment_authorized'])
        self.assertFalse(result['model_promotion_approved'])
        self.assertIsNone(wilson_lower(0,0))
