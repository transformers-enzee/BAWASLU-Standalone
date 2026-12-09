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


    def test_explicit_pending_project_selection_is_exact_and_no_provider(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from app.project_assessment_queue_v13 import pending_project_preview
        actor={'id':'1','status':'Active','geographic_scope':'Nationwide',
               'permissions':{'view_intelligence':True,'review_ai_suggestions':True}}
        db=Mock();db.get.return_value=SimpleNamespace(id=2,status='DRAFT',created_by='1')
        def coverage(db,actor,store,*,campaign_id,result_ids,model):
            return {'items':[{'result_id':sid,'state':'NOT_ASSESSED','reuse_available':False,
                'next_revision':1,'input_key':'a'*64,'previous_run_id':None} for sid in result_ids],
                'counts':{'NOT_ASSESSED':len(result_ids)}}
        with patch('app.project_assessment_queue_v13.pending_campaign_job_links',
                   return_value=[SimpleNamespace(id=10,result_id=3),SimpleNamespace(id=11,result_id=4)]) as links,patch(
                   'app.project_assessment_queue_v13.project_coverage',side_effect=coverage):
            result=pending_project_preview(db,actor,Mock(),campaign_id=2,model='fixture',result_ids=['4','3'])
            self.assertEqual(result['selection_mode'],'EXACT_SAVED_SOURCES')
            self.assertEqual(result['selected_result_ids'],['4','3'])
            self.assertEqual([g['result_id'] for g in result['approval_request']],['4','3'])
            self.assertEqual(result['maximum_new_requests'],4)
            self.assertFalse(result['paid_provider_called'])
            self.assertFalse(result['dispatch_authorized'])
            self.assertIsNone(result['next_after_link_id'])
            links.assert_called_once_with(db,2,limit=2,result_ids=[4,3])
            for ids in (['4','4'],['4','5'],[]):
                with self.assertRaises(ValueError):pending_project_preview(db,actor,Mock(),campaign_id=2,model='fixture',result_ids=ids)
            with self.assertRaises(ValueError):pending_project_preview(db,actor,Mock(),campaign_id=2,model='fixture',result_ids=['4'],after_link_id=1)

    def test_dispatch_recomputes_exact_selection_and_rejects_changed_grant(self):
        from unittest.mock import Mock
        from app.project_assessment_dispatch_v13 import start_action
        actor={'id':'1','status':'Active','permissions':{'view_intelligence':True,'review_ai_suggestions':True}}
        grant={'actor_id':'1','campaign_id':'2','result_id':'3','model':'fixture','revision':1,'input_key':'a'*64,'previous_run_id':None}
        payload={'result_ids':['3'],'approval_request':[grant],'max_requests':2,'confirmed':True}
        db=Mock()
        with patch('app.project_assessment_queue_v13.project_queue_action',return_value={
            'available':True,'approval_request':[{**grant,'input_key':'b'*64}],'maximum_new_requests':2}) as preview:
            with self.assertRaises(PermissionError):start_action(db,actor,2,payload)
            preview.assert_called_once_with(db,actor,2,{'after_link_id':0,'limit':20,'result_ids':['3']})
            db.query.assert_not_called()
