import unittest
import json
from datetime import datetime,timezone
from app.project_assessment_progress_v13 import receipt_diagnostic

class ProjectProgressTests(unittest.TestCase):
    def test_unconfirmed_stage_is_not_retryable(self):
        row={'state':'CLAIMED','run_id':'fixture','revision':1,'created_at':'2026-11-01T00:00:00+00:00',
             'result_json':json.dumps({'reserved_stages':[{'stage':'PRIMARY','outcome':'UNCONFIRMED','usage':{'private':'secret'}}]})}
        result=receipt_diagnostic(row,at=datetime(2026,11,2,tzinfo=timezone.utc))
        self.assertEqual(result['diagnostic'],'PROVIDER_OUTCOME_UNCONFIRMED')
        self.assertTrue(result['claim_age_exceeds_ten_minutes'])
        self.assertFalse(result['automatic_retry'])
        self.assertFalse(result['billing_outcome_verified'])
        self.assertFalse(result['worker_inactive_verified'])
        self.assertNotIn('secret',str(result))
    def test_no_receipt_is_not_proof_of_no_charge(self):
        result=receipt_diagnostic({'state':'HELD','run_id':'fixture','revision':1,'created_at':'bad','result_json':None})
        self.assertEqual(result['diagnostic'],'NO_DURABLE_STAGE_RECEIPT')
        self.assertIsNone(result['claim_age_exceeds_ten_minutes'])
        self.assertFalse(result['refund_authorized'])
    def test_invalid_receipt_and_complete_state(self):
        row={'state':'HELD','run_id':'fixture','revision':2,'created_at':'bad',
             'result_json':'{"reserved_stages":[{"stage":"VERIFIER","outcome":"RESPONSE_RECEIVED"}]}'}
        self.assertEqual(receipt_diagnostic(row)['diagnostic'],'RECEIPT_REVIEW_REQUIRED')
        with self.assertRaises(ValueError):receipt_diagnostic({**row,'state':'COMPLETE'})
