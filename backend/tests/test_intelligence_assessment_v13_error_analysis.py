import unittest
from app.assessment_error_analysis_v13 import analyze_benchmark_errors,screening_outcome

P='POTENTIAL_VIOLATION'
N='NO_POTENTIAL_VIOLATION_IDENTIFIED'
U='UNDETERMINED'
NA='NOT_APPLICABLE'

def case(cid,gold=P,**fields):
    return {'case_id':cid,'group_id':'group-'+cid,'source_digest':'digest-'+cid,'split':'holdout',
            'reviewed_strata':['KEYWORD'],'expected':{'screening':gold,'relevance':'RELEVANT',
            'candidate_ids':[],'province_code':None,'regency_city_code':None,**fields}}

def pred(c,final,primary=N,**fields):
    return {'source_digest':c['source_digest'],'screening':final,'primary':{'screening':primary},
            'relevance':{'label':'RELEVANT'},'publication_authorized':False,
            'legal_violation_confirmed':False,**fields}

class ErrorAnalysisTests(unittest.TestCase):
    def test_abstention_and_not_applicable_are_distinct(self):
        self.assertEqual(screening_outcome(P,U),'ABSTAINED_POSITIVE')
        self.assertEqual(screening_outcome(NA,P),'FP')
        self.assertEqual(screening_outcome(U,P),'GOLD_UNCERTAIN')
        self.assertEqual(screening_outcome(N,NA),'TN')

    def test_paired_verifier_rescue_and_regression(self):
        cases=[case('a'),case('b',NA),case('c',U),case('d')]
        outputs={'a':pred(cases[0],P),'b':pred(cases[1],P),'c':pred(cases[2],P),
                 'd':pred(cases[3],U,primary=P)}
        routed={'a':pred(cases[0],N),'b':pred(cases[1],NA),'c':pred(cases[2],U),'d':pred(cases[3],P)}
        out=analyze_benchmark_errors(cases,outputs,routed_outputs=routed)
        self.assertEqual(out['primary_to_final']['outcomes'],{'INCORRECT_TO_CORRECT':1,'CORRECT_TO_INCORRECT':2,'GOLD_UNCERTAIN':1})
        self.assertEqual(out['routed_to_full_verification']['outcomes'],out['primary_to_final']['outcomes'])
        self.assertEqual(out['error_occurrences'],{'SCREENING_FP':1,'SCREENING_ABSTAINED_POSITIVE':1})
        self.assertEqual(out['additional_provider_requests'],0)

    def test_multi_axis_errors_and_strata(self):
        c=case('x',candidate_ids=['candidate:1'],candidate_roles=[['candidate:1','MENTIONED']],province_code='32',regency_city_code='32.73')
        a=pred(c,N,relevance={'label':'UNDETERMINED'},
            candidate_identity={'canonical_candidate_ids':['candidate:2','candidate:3']},
            incident_context={'incident_location_proposal':{'province_code':'35'}},
            verification_status='ERROR',output_quality='FORMAT_REVIEW_REQUIRED')
        out=analyze_benchmark_errors([c],{'x':a})
        self.assertEqual(out['error_occurrences']['CANDIDATE_FALSE_POSITIVE'],2)
        self.assertEqual(out['cases_with_each_error']['CANDIDATE_FALSE_POSITIVE'],1)
        for key in ('CANDIDATE_FALSE_NEGATIVE','RELATIONSHIP_FALSE_NEGATIVE','PROVINCE_WRONG_OR_UNSUPPORTED',
                    'REGENCY_CITY_UNRESOLVED','SCREENING_FN','RELEVANCE_ABSTAINED_POSITIVE',
                    'PROVIDER_OR_VERIFICATION_ERROR','OUTPUT_FORMAT_REVIEW_REQUIRED'):
            self.assertEqual(out['reviewed_strata']['KEYWORD']['cases_with_each_error'][key],1)
        self.assertFalse(out['production_accuracy_measured'])

    def test_missing_and_mismatched_predictions_rejected(self):
        c=case('a')
        a=pred(c,P)
        for outputs,routed in [({},None),({'a':{**a,'source_digest':'wrong'}},None),
                               ({'a':a},{}),({'a':a},{'a':{**a,'source_digest':'wrong'}})]:
            with self.assertRaises(ValueError):analyze_benchmark_errors([c],outputs,routed_outputs=routed)
