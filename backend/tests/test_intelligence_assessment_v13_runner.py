import hashlib
import json
import unittest
from app.assessment_run_v13 import run_benchmark

TEXT='Laporan dugaan pembagian uang di Kota Bandung, Jawa Barat.'
DIGEST=hashlib.sha256(TEXT.encode()).hexdigest()
SCOPE={'kind':'PROJECT','name':'Pengawasan pemilu'}
LABEL={'case_id':'fixture','group_id':'g','split':'refine','source_digest':DIGEST,
       'expected':{'relevance':'RELEVANT','screening':'POTENTIAL_VIOLATION','candidate_ids':[],
                   'province_code':None,'regency_city_code':None}}
SOURCE={'source_id':'fixture','text':TEXT,'provenance':'KEYWORD_SEARCH','monitoring_context':SCOPE}

class RunnerTests(unittest.TestCase):
    def test_bounded_execution_does_not_send_gold(self):
        calls=[]
        def send(model,messages):
            calls.append(messages)
            payload=json.loads(messages[1]['content'])
            self.assertNotIn('expected',payload)
            self.assertNotIn('label_status',payload)
            return {'choices':[{'message':{'content':json.dumps({
                'categories':['ELECTORAL_OPERATIONS'],'screening':'POTENTIAL_VIOLATION',
                'risk':'LOW','fields':{},'evidence_quote':'dugaan pembagian uang',
                'relevance':{'label':'RELEVANT','quote':TEXT,'reason':'fixture'}})}}]}
        result=run_benchmark([LABEL],{'fixture':SOURCE},model='fixture',send=send,max_requests=2)
        self.assertEqual(len(calls),2)
        self.assertEqual(result['report']['attempted_requests'],2)
        self.assertEqual(result['report']['screening']['recall_including_abstentions'],1)
        self.assertFalse(result['report']['production_accuracy_measured'])
    def test_bad_budget_or_digest_blocks_before_provider(self):
        for budget,source in [(1,SOURCE),(2,{**SOURCE,'text':'wrong'})]:
            with self.assertRaises(ValueError):
                run_benchmark([LABEL],{'fixture':source},model='fixture',send=lambda *a:self.fail('sent'),max_requests=budget)


    def test_full_verification_comparison_reuses_recorded_responses(self):
        calls=[]
        def send(model,messages):
            calls.append(messages)
            return {'choices':[{'message':{'content':json.dumps({
                'categories':['ELECTORAL_OPERATIONS'],'screening':'POTENTIAL_VIOLATION',
                'risk':'LOW','fields':{},'evidence_quote':'dugaan pembagian uang',
                'relevance':{'label':'RELEVANT','quote':TEXT,'reason':'fixture'}})}}]}
        result=run_benchmark([LABEL],{'fixture':SOURCE},model='fixture',send=send,max_requests=2)
        paired=result['report']['paired_routing_replay']
        self.assertEqual(len(calls),2)
        self.assertEqual(paired['simulated_requests'],2)
        self.assertEqual(paired['simulated_requests_avoided'],0)
        self.assertEqual(paired['metrics']['screening']['recall_including_abstentions'],1)

    def test_frozen_benchmark_rejects_mutation_and_unreviewed_cases(self):
        from app.assessment_benchmark_gate_v13 import freeze_benchmark,run_frozen_benchmark
        text2=TEXT+' Laporan berbeda.'
        label2={**LABEL,'case_id':'holdout','group_id':'g2','split':'holdout',
                'source_digest':hashlib.sha256(text2.encode()).hexdigest()}
        meta={'label_status':'HUMAN_VALIDATED','reviewer_references':['reviewer-a','reviewer-b'],
              'label_agreement':'AGREED','reviewed_strata':['POTENTIAL_VIOLATION','KEYWORD']}
        cases=[{**LABEL,**meta},{**label2,**meta}]
        sources={'fixture':SOURCE,'holdout':{**SOURCE,'source_id':'holdout','text':text2}}
        frozen=freeze_benchmark(cases,sources,model='fixture')
        self.assertEqual(frozen['counts'],{'refine':1,'holdout':1})
        for bad in ([{**cases[0],'label_status':'PENDING_HUMAN_REVIEW'},cases[1]],
                    [{**cases[0],'reviewer_references':['same','SAME']},cases[1]]):
            with self.assertRaises(ValueError):freeze_benchmark(bad,sources,model='fixture')
        with self.assertRaises(ValueError):
            run_frozen_benchmark(frozen,cases,{**sources,'holdout':{**sources['holdout'],'monitoring_context':{'kind':'PROJECT','name':'changed'}}},
                model='fixture',send=lambda *a:self.fail('sent'),max_requests=2)
        calls=[]
        def send(model,messages):
            calls.append(messages)
            return {'choices':[{'message':{'content':json.dumps({
                'categories':['ELECTORAL_OPERATIONS'],'screening':'POTENTIAL_VIOLATION',
                'risk':'LOW','fields':{},'evidence_quote':'dugaan pembagian uang',
                'relevance':{'label':'RELEVANT','quote':text2,'reason':'fixture'}})}}]}
        out=run_frozen_benchmark(frozen,cases,sources,model='fixture',send=send,max_requests=2)
        self.assertEqual(len(calls),2)
        self.assertEqual(out['report']['reviewed_strata']['KEYWORD']['cases'],1)
        self.assertFalse(out['report']['milestone_accepted'])
        self.assertFalse(out['report']['production_accuracy_measured'])
