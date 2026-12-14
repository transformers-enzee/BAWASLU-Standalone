import unittest
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
from app.project_assessment_queue_v13 import enroll_selected_project_sources
from app.project_assessment_routing_v13 import MANUAL_MODE_ENV,HOLD_ENV,COORDINATION_ENV

class ManualSampleEnrollmentTests(unittest.TestCase):
    def test_noncoordinated_scope_never_writes(self):
        db=MagicMock();p=SimpleNamespace(id=17)
        with patch.dict('os.environ',{MANUAL_MODE_ENV:'true',HOLD_ENV:'[13]',COORDINATION_ENV:'true'}),patch('app.project_assessment_queue_v13.has',return_value=True),patch('app.assessment_job_reconcile.enqueue_scoped_jobs') as enqueue:
            with self.assertRaises(PermissionError):enroll_selected_project_sources(db,{},p,{'confirmed':True,'result_ids':['42']})
            enqueue.assert_not_called()
    def test_exact_sources_validated_before_enqueue(self):
        db=MagicMock();p=SimpleNamespace(id=17)
        db.query.return_value.filter_by.return_value.first.return_value=None
        db.query.return_value.filter_by.return_value.one_or_none.return_value=SimpleNamespace(match_method='PRISM_DISCOVER')
        with patch.dict('os.environ',{MANUAL_MODE_ENV:'true',HOLD_ENV:'[17]',COORDINATION_ENV:'true'}),patch('app.project_assessment_queue_v13.has',return_value=True),patch('app.project_assessment_v13.load_project_evidence') as validate,patch('app.assessment_job_reconcile.enqueue_scoped_jobs',return_value=2) as enqueue:
            validate.side_effect=[None,PermissionError('out of scope')]
            with self.assertRaises(PermissionError):enroll_selected_project_sources(db,{},p,{'confirmed':True,'result_ids':['42','43']})
            enqueue.assert_not_called()
            validate.side_effect=None
            result=enroll_selected_project_sources(db,{},p,{'confirmed':True,'result_ids':['42','43']})
            enqueue.assert_called_once_with(db,17,[42,43])
            self.assertEqual(result['created_pending_jobs'],2)
            self.assertFalse(result['paid_provider_called'])
            self.assertFalse(result['dispatch_authorized'])
    def test_explicit_confirmation_required(self):
        with patch.dict('os.environ',{MANUAL_MODE_ENV:'true',HOLD_ENV:'[17]',COORDINATION_ENV:'true'}),patch('app.project_assessment_queue_v13.has',return_value=True):
            with self.assertRaises(PermissionError):enroll_selected_project_sources(MagicMock(),{},SimpleNamespace(id=17),{'result_ids':['42']})

if __name__=='__main__':unittest.main()
