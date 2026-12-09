import unittest
from unittest.mock import patch
from app.project_assessment_routing_v13 import manual_assessment_mode,legacy_relevance_held,require_project_transition,MANUAL_MODE_ENV,HOLD_ENV,COORDINATION_ENV
from app.watchlist_auto import auto_enabled,readiness,run_due_cycle,initial_collection_once

class ManualModeTests(unittest.TestCase):
    def test_hold_blocks_legacy_without_granting_central_scope(self):
        env={MANUAL_MODE_ENV:'true',HOLD_ENV:'[13]',COORDINATION_ENV:'true'}
        self.assertTrue(manual_assessment_mode(env))
        self.assertTrue(legacy_relevance_held(17,env))
        require_project_transition(13,env)
        with self.assertRaises(PermissionError):require_project_transition(17,env)
        self.assertFalse(legacy_relevance_held(17,{HOLD_ENV:'[13]'}))
    def test_manual_collection_remains_available_while_recurring_blocked(self):
        with patch.dict('os.environ',{MANUAL_MODE_ENV:'true','BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED':'true','BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET':'100','SOCIALCRAWL_API_KEY':'fixture'}):
            self.assertFalse(auto_enabled())
            self.assertFalse(readiness()['enabled'])
            self.assertTrue(readiness()['manual_fetch_available'])
            self.assertTrue(manual_assessment_mode())
            with patch('app.watchlist_auto.SessionLocal') as db:
                run_due_cycle()
                self.assertEqual(initial_collection_once('1','1')['status'],'BLOCKED')
                db.assert_not_called()

if __name__=='__main__':unittest.main()

class ManualBatchPolicyTests(unittest.TestCase):
    def test_explicit_limits_fail_closed(self):
        from app.manual_assessment_batch_v13 import limits,ENABLE,DAILY,LIFETIME,administrator
        env={MANUAL_MODE_ENV:'true',ENABLE:'true',DAILY:'40',LIFETIME:'100'}
        self.assertEqual(limits(env),(40,100))
        for key,value in [(MANUAL_MODE_ENV,'false'),(ENABLE,'false'),(DAILY,'0'),(DAILY,'bad'),(LIFETIME,'39'),(LIFETIME,'10001')]:
            self.assertIsNone(limits({**env,key:value}))
        actor={'status':'Active','role':'National Administrator','geographic_scope':'Nationwide','permissions':{k:True for k in ('administration','review_ai_suggestions','view_intelligence')}}
        self.assertTrue(administrator(actor))
        self.assertFalse(administrator({**actor,'status':'Inactive'}))
        self.assertFalse(administrator({**actor,'role':'Provincial Administrator'}))
    def test_preview_cannot_start_without_confirmation_or_exact_grants(self):
        from app.manual_assessment_batch_v13 import start
        with patch('app.manual_assessment_batch_v13.preview') as preview:
            with self.assertRaises(PermissionError):start(None,{},'project',13,{})
            preview.assert_not_called()
            preview.return_value={'dispatch_authorized':True,'approval_request':[{'result_id':'1'}],'maximum_new_requests':2}
            with self.assertRaises(PermissionError):start(None,{},'project',13,{'confirmed':True,'approval_request':[{'result_id':'2'}],'max_requests':2})
            with self.assertRaises(PermissionError):start(None,{},'project',13,{'confirmed':True,'approval_request':[{'result_id':'1'}],'max_requests':1})

    def test_unlimited_is_explicit_and_development_only(self):
        from app.manual_assessment_batch_v13 import limits,available_requests,ENABLE,UNLIMITED,UNLIMITED_LIMITS
        env={MANUAL_MODE_ENV:'true',ENABLE:'true',UNLIMITED:'true'}
        self.assertEqual(limits(env),UNLIMITED_LIMITS)
        self.assertIsNone(available_requests(None,UNLIMITED_LIMITS))
        for key in (MANUAL_MODE_ENV,ENABLE,UNLIMITED):
            self.assertIsNone(limits({**env,key:'false'}))

    def test_receipt_progress_only_current_input(self):
        from app.manual_assessment_batch_v13 import receipt_progress
        import json
        row={'input_key':'current','state':'CLAIMED','result_json':json.dumps({'reserved_stages':[{'stage':'PRIMARY','outcome':'RESPONSE_RECEIVED'},{'stage':'VERIFIER','outcome':'UNCONFIRMED'}]})}
        self.assertEqual(receipt_progress(row,'old')['reserved_requests'],0)
        self.assertEqual(receipt_progress(row,'current'),{'receipt_state':'CLAIMED','reserved_requests':2,'received_responses':1})
        self.assertEqual(receipt_progress(None,'current')['receipt_state'],None)

    def test_read_only_status_never_dispatches(self):
        from app.manual_assessment_batch_v13 import start
        with patch('app.manual_assessment_batch_v13.preview') as preview:
            with self.assertRaises(PermissionError):start(None,{},'project',13,{'confirmed':True,'status_only':True})
            preview.assert_not_called()
