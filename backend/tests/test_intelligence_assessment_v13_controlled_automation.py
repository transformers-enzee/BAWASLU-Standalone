import os,unittest
from unittest.mock import patch
from app.project_assessment_automation_v13 import approved_plan,execute,AUTOMATION_ENV
from app.project_assessment_v13 import APPROVAL_ENV,EXECUTION_ENV,MODEL_ENV

def grant(cid,sid,actor='1'):
    return {'actor_id':actor,'campaign_id':cid,'result_id':sid,'model':'fixture','revision':1,'input_key':'key-'+sid,'previous_run_id':None}

class ControlledAutomationTests(unittest.TestCase):
    def test_exact_two_projects_and_combined_budget(self):
        config={'1':[grant('1','10')],'2':[grant('2','20')]}
        plan=approved_plan(config,'fixture',4)
        self.assertEqual([x['campaign_id'] for x in plan],['1','2'])
        self.assertEqual(sum(x['max_requests'] for x in plan),4)
        with self.assertRaises(PermissionError):approved_plan(config,'fixture',3)
        with self.assertRaises(PermissionError):approved_plan(config,'different',4)
        with self.assertRaises(PermissionError):approved_plan({'1':[grant('1','10'),grant('1','11','2')]},'fixture',4)
    def test_no_automatic_execution_by_default(self):
        with patch.dict(os.environ,{AUTOMATION_ENV:'false',EXECUTION_ENV:'true'}):
            with self.assertRaises(PermissionError):execute(None,max_requests=4,confirmed=True)
    def test_stops_on_first_uncertain_result(self):
        import json
        config={'1':[grant('1','10')],'2':[grant('2','20')]}
        env={AUTOMATION_ENV:'true',EXECUTION_ENV:'true',MODEL_ENV:'fixture',APPROVAL_ENV:json.dumps(config),
             'BAWASLU_DEV1_PROJECT_ASSESSMENT_COORDINATED':'true','BAWASLU_DEV1_PROJECT_ASSESSMENT_LEGACY_HOLD_IDS':'[1,2]'}
        with patch.dict(os.environ,env),patch('app.assessment_lifecycle_v13.AssessmentStore'),patch('app.project_assessment_queue_v13.run_approved_queue_selection',return_value={'attempted_requests':1,'exit_reason':'RECONCILIATION_OR_QUALITY_REVIEW_REQUIRED','processed_count':1}) as run:
            result=execute(None,max_requests=4,confirmed=True,send=lambda *_:None)
            self.assertEqual(run.call_count,1)
            self.assertEqual(result['attempted_requests'],1)
            self.assertFalse(result['publication_authorized'])
            self.assertFalse(result['automatic_retry'])

if __name__=='__main__':unittest.main()
