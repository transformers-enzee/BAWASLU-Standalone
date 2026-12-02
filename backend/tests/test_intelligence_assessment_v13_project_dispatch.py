import json
import unittest
from unittest.mock import patch
from app.project_assessment_dispatch_v13 import batch_start_allowed,HTTP_ENV,READ_ENV
from app.project_assessment_v13 import MODEL_ENV,EXECUTION_ENV,APPROVAL_ENV
from app.project_assessment_routing_v13 import HOLD_ENV,COORDINATION_ENV

class ProjectDispatchTests(unittest.TestCase):
    def test_exact_grant_and_flags_required(self):
        actor={'id':'1','status':'Active','permissions':{'view_intelligence':True,'review_ai_suggestions':True}}
        grant={'actor_id':'1','campaign_id':'2','result_id':'3','model':'fixture','revision':1,'input_key':'a'*64,'previous_run_id':None}
        grants=[grant]
        config={HTTP_ENV:'true',READ_ENV:'true',EXECUTION_ENV:'true',MODEL_ENV:'fixture',APPROVAL_ENV:json.dumps(grants),
                HOLD_ENV:'[2]',COORDINATION_ENV:'true','OPENAI_API_KEY':'fixture-only'}
        with patch.dict('os.environ',config,clear=True):
            self.assertTrue(batch_start_allowed(actor,2,grants,2))
            self.assertFalse(batch_start_allowed(actor,2,grants,True))
            self.assertFalse(batch_start_allowed(actor,2,grants,4))
            self.assertFalse(batch_start_allowed(actor,2,[{**grant,'result_id':'4'}],2))
            self.assertFalse(batch_start_allowed({**actor,'id':'9'},2,grants,2))
            for flag in (HTTP_ENV,READ_ENV,EXECUTION_ENV,COORDINATION_ENV):
                with patch.dict('os.environ',{flag:'false'}):
                    self.assertFalse(batch_start_allowed(actor,2,grants,2))
