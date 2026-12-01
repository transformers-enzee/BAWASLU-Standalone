import json
import unittest
from app.assessment_v13_pilot import pilot_selected, run_shadow, combined_usage
from app.intelligence_assessment_v13 import Evidence, POTENTIAL, NEGATIVE, OPERATIONS

EVIDENCE=Evidence('42','Source reports alleged cash distribution during a campaign.',
                  'KEYWORD_SEARCH')
ENV={'BAWASLU_DEV1_V13_SHADOW':'true','BAWASLU_DEV1_ISOLATED_TEST_ENV':'true',
     'BAWASLU_DEV1_TEST_CAMPAIGN_ID':'7','BAWASLU_DEV1_TEST_RESULT_ID':'42'}

def reply(screening):
    return {'usage':{'prompt_tokens':12,'completion_tokens':5},'choices':[{'message':{
        'content':json.dumps({'screening':screening,'risk':'LOW','categories':[OPERATIONS],
            'fields':{},'evidence_quote':'alleged cash distribution'})}}]}

class PilotTests(unittest.TestCase):
    def test_explicit_target_only(self):
        self.assertTrue(pilot_selected(ENV,7,42,42,False,None))
        for args in [(7,42,None,False,None),(7,42,42,True,None),(8,42,42,False,None),
                     (7,41,41,False,None),(7,42,42,False,[42])]:
            self.assertFalse(pilot_selected(ENV,*args))
        self.assertFalse(pilot_selected({},7,42,42,False,None))
        self.assertFalse(pilot_selected({**ENV,'BAWASLU_DEV1_ISOLATED_TEST_ENV':'false'},7,42,42,False,None))

    def test_both_requests_reserved_separately(self):
        events=[]
        def reserve():
            events.append('reserve');return True
        def send(model,messages):
            events.append('send')
            return reply(POTENTIAL if events.count('send')==1 else NEGATIVE)
        result=run_shadow(EVIDENCE,model='fake',reserve=reserve,send=send,request_capacity=2)
        self.assertEqual(events,['reserve','send','reserve','send'])
        self.assertEqual(result['attempted_requests'],2)
        self.assertTrue(result['assessment']['requires_human_review'])
        self.assertFalse(result['publication_authorized'])
        self.assertIsNotNone(result['assessment']['verifier'])

    def test_blocked_verifier_never_sent(self):
        calls=[]
        result=run_shadow(EVIDENCE,model='fake',reserve=lambda:True,
                          send=lambda *a:(calls.append(a) or reply(POTENTIAL)),request_capacity=1)
        self.assertEqual(len(calls),1)
        self.assertEqual(result['requests'][1]['status'],'RUN_LIMIT_BLOCKED')
        self.assertTrue(result['assessment']['requires_human_review'])

    def test_reservation_denial_sends_nothing(self):
        result=run_shadow(EVIDENCE,model='fake',reserve=lambda:False,
                          send=lambda *a:self.fail('must not send'),request_capacity=2)
        self.assertEqual(result['attempted_requests'],0)
        self.assertEqual(result['requests'][0]['status'],'RESERVATION_BLOCKED')

    def test_provider_failure_no_replay(self):
        calls=[]
        def send(*a):
            calls.append(a);raise RuntimeError('simulated failure')
        result=run_shadow(EVIDENCE,model='fake',reserve=lambda:True,send=send,request_capacity=2)
        self.assertEqual(len(calls),1)
        self.assertEqual(result['attempted_requests'],1)
        self.assertEqual(result['requests'][0]['status'],'RESPONSE_ERROR')

    def test_aggregate_usage_and_partial_accounting(self):
        legacy={'input_tokens':10,'output_tokens':3,'usage_reported':True,'cost_usd':'',
                'cost_status':'NOT_REPORTED_BY_PROVIDER'}
        records=[{'status':'RESPONSE_RECEIVED','usage':{'prompt_tokens':12,'completion_tokens':5}},
                 {'status':'RESPONSE_ERROR','usage':None}]
        result=combined_usage(legacy,records)
        self.assertEqual((result['input_tokens'],result['output_tokens']),(22,8))
        self.assertFalse(result['usage_reported'])
        self.assertEqual(result['cost_status'],'PARTIAL_OR_UNREPORTED_USAGE')
