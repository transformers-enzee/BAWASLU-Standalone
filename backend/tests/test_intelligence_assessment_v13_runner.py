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
