import unittest
import hashlib
from app.intelligence_assessment_v13 import Evidence,assess,OPERATIONS,POTENTIAL,NEGATIVE
from app.candidate_identity_v13 import CandidateResolver
from app.incident_context_v13 import clean_context,resolve_context
from app.assessment_dimensions_v13 import evaluate_dimensions,validate_dataset
from app.assessment_lifecycle_v13 import input_key

BODY='Laporan dugaan pembagian uang di Kota Bandung, Jawa Barat.'
SCOPE={'kind':'PROJECT','name':'Pengawasan pemilu','main_keywords':['pemilu']}
def reply(screen=NEGATIVE,relevance='RELEVANT'):
    return {'categories':[OPERATIONS],'screening':screen,'risk':'LOW','fields':{},
            'evidence_quote':'dugaan pembagian uang',
            'relevance':{'label':relevance,'quote':BODY,'reason':'fixture'}}

class DimensionTests(unittest.TestCase):
    def run_assessment(self,outputs,scope=SCOPE):
        calls=[]
        def provider(model,messages):
            calls.append(messages)
            return outputs[len(calls)-1]
        a=assess(Evidence('1',BODY,'KEYWORD_SEARCH',monitoring_context=scope),
                 model='fixture',provider=provider,sample_percent=0)
        return a,calls
    def test_negative_relevance_is_independently_checked(self):
        a,calls=self.run_assessment([reply(relevance='IRRELEVANT'),reply(relevance='IRRELEVANT')])
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][1],calls[1][1])
        self.assertEqual(a['relevance']['label'],'IRRELEVANT')
        self.assertFalse(a['relevance']['auto_discard'])
    def test_verifier_rescues_missed_electoral_signal(self):
        a,calls=self.run_assessment([reply(relevance='IRRELEVANT'),reply(POTENTIAL)])
        self.assertEqual(a['screening'],POTENTIAL)
        self.assertEqual(a['relevance']['label'],'UNDETERMINED')
        self.assertTrue(a['requires_human_review'])
    def test_missing_relevance_cannot_discard(self):
        x=reply();del x['relevance']
        a,calls=self.run_assessment([x,x])
        self.assertEqual(len(calls),2)
        self.assertTrue(a['relevance']['retain_evidence'])
        self.assertTrue(a['relevance']['inspection_required'])
        self.assertFalse(a['relevance']['auto_discard'])
        self.assertEqual(a['relevance']['label'],'UNDETERMINED')
        self.assertFalse(a['requires_human_review'])
    def test_agreed_geography_aliases_and_hierarchy(self):
        body='Laporan di Kota Bandung, Jawa Barat (Kota Bandung).'
        def l(name):return {'mention':name,'quote':body,'role':'INCIDENT','province':'Jawa Barat'}
        p=clean_context({'locations':[l('Kota Bandung'),l('Jawa Barat')]},body)
        v=clean_context({'locations':[l('Kota Bandung'),l('Jawa Barat')]},body)
        a=resolve_context(p,v,{'candidates':[]})
        self.assertEqual(a['incident_location_proposal']['regency_city'],'Kota Bandung')
        self.assertFalse(a['jurisdiction_verified'])
        self.assertFalse(a['location_disagreement'])
    def test_scope_changes_assessment_key(self):
        a=Evidence('1',BODY,'KEYWORD_SEARCH',monitoring_context=SCOPE)
        b=Evidence('1',BODY,'KEYWORD_SEARCH',monitoring_context={**SCOPE,'name':'Other'})
        self.assertNotEqual(input_key(a,'m','p',{},None),input_key(b,'m','p',{},None))
    def test_four_dimensions_and_holdout_leakage(self):
        a,_=self.run_assessment([reply(relevance='IRRELEVANT'),reply(POTENTIAL)])
        digest=hashlib.sha256(BODY.encode()).hexdigest()
        c={'case_id':'1','group_id':'incident-1','source_digest':digest,'split':'holdout',
           'expected':{'relevance':'RELEVANT','screening':POTENTIAL,'candidate_ids':[],
                       'province_code':'32','regency_city_code':'32.73'}}
        report=evaluate_dimensions([c],{'1':a})
        self.assertEqual(report['relevance']['recall'],0)
        self.assertEqual(report['screening']['recall_including_abstentions'],1)
        self.assertEqual(report['primary_screening']['recall_including_abstentions'],0)
        self.assertEqual(report['geography']['regency_city_code']['recall'],0)
        self.assertFalse(report['production_accuracy_measured'])
        with self.assertRaises(ValueError):validate_dataset([c,{**c,'case_id':'2','split':'refine'}])

    def test_non_electoral_gold_counts_in_violation_precision(self):
        cases=[];outputs={}
        for i,(gold,primary,final) in enumerate([(POTENTIAL,POTENTIAL,POTENTIAL),('NOT_APPLICABLE','NOT_APPLICABLE',POTENTIAL),('NOT_APPLICABLE','NOT_APPLICABLE','NOT_APPLICABLE'),('UNDETERMINED',POTENTIAL,POTENTIAL),(POTENTIAL,'NOT_APPLICABLE','NOT_APPLICABLE')]):
            cid=str(i);digest='digest-'+cid
            cases.append({'case_id':cid,'group_id':'g-'+cid,'source_digest':digest,'split':'holdout',
                          'expected':{'screening':gold,'relevance':'RELEVANT','candidate_ids':[]}})
            outputs[cid]={'source_digest':digest,'screening':final,'primary':{'screening':primary},
                          'publication_authorized':False,'legal_violation_confirmed':False}
        report=evaluate_dimensions(cases,outputs)
        self.assertEqual(report['screening']['fixture_count'],4)
        self.assertEqual(report['screening']['fp'],1)
        self.assertEqual(report['screening']['tn'],1)
        self.assertEqual(report['screening']['fn'],1)
        self.assertEqual(report['screening']['precision'],0.5)
        self.assertEqual(report['primary_screening']['precision'],1.0)
        self.assertEqual(report['primary_screening']['tn'],2)
        self.assertEqual(sum(x['count'] for x in report['screening_matrix']),5)


class ReversibleRelevanceBenchmarkTests(unittest.TestCase):
    def test_paired_false_exclusion_recovery_and_abstention(self):
        from app.relevance_benchmark_v13 import paired_relevance
        def label(x):return {'label':x}
        cases=[{'case_id':'a','expected':{'relevance':'RELEVANT','relevance_dimensions':{'electoral':'RELEVANT'}}},
               {'case_id':'b','expected':{'relevance':'IRRELEVANT','relevance_dimensions':{'electoral':'IRRELEVANT'}}}]
        outputs={'a':{'verification_status':'COMPLETE','primary':{'relevance':label('IRRELEVANT')},
                      'verifier':{'relevance':label('RELEVANT')},'relevance':label('UNDETERMINED'),
                      'relevance_dimensions':{'electoral':{**label('UNDETERMINED'),'primary':label('IRRELEVANT'),'verifier':label('RELEVANT')}}},
                 'b':{'verification_status':'NOT_SELECTED','primary':{'relevance':label('IRRELEVANT')},
                      'relevance':label('UNDETERMINED')}}
        report=paired_relevance(cases,outputs)
        m=report['monitoring']
        self.assertEqual(m['stages']['primary']['fn'],1)
        self.assertEqual(m['stages']['verifier']['abstained_negative'],1)
        self.assertEqual(m['stages']['combined']['abstained_positive'],1)
        self.assertEqual(m['stages']['combined']['recall_including_abstentions'],0)
        self.assertEqual(m['stages']['combined']['false_exclusion_rate'],0)
        self.assertEqual(m['recovery']['verifier_positive_recovery'],1)
        self.assertEqual(m['recovery']['combined_retained_uncertain'],1)
        self.assertEqual(report['electoral']['stages']['combined']['gold_cases'],2)
        self.assertIsNone(report['candidate']['stages']['combined']['recall_including_abstentions'])
        outputs['a']['relevance']['label']='IRRELEVANT'
        self.assertEqual(paired_relevance(cases,outputs)['monitoring']['critical_errors'][0]['type'],'FALSE_EXCLUSION')
