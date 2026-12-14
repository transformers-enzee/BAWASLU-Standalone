import unittest
from app.prism_continuation_v13 import (continuation_plan,signature,reset_export,
    queue_continuation,begin_continuation,confirm_continuation,abandon_unsubmitted,require_run_identity,
    reject_continuation,free_budget_refusal)

class ContinuationTests(unittest.TestCase):
    def payload(self,state='completed',kind='more'):
        return {'run':{'run_id':'run_test','status':state,'version':4,'credits':{'spent':30}},
                'next':{kind+'_url':'https://www.socialcrawl.dev/v1/prism/discover/runs/run_test/'+kind,
                        'resume_body':{'max_credits':60}}}
    def test_more_and_resume_budget(self):
        more=continuation_plan('run_test',self.payload(),20)
        self.assertEqual(more['body'],{'pages':10,'max_credits':50})
        resume=continuation_plan('run_test',self.payload('paused','resume'),30)
        self.assertEqual(resume['body'],{'max_credits':60})
        with self.assertRaises(ValueError):continuation_plan('run_test',self.payload('paused','resume'),29)
        self.assertNotEqual(signature(more,'a',1,'rev'),signature(more,'b',1,'rev'))
    def test_reject_untrusted_url_and_running_run(self):
        p=self.payload();p['next']['more_url']='https://example.com/v1/prism/discover/runs/run_test/more'
        with self.assertRaises(ValueError):continuation_plan('run_test',p,20)
        with self.assertRaises(ValueError):continuation_plan('run_test',self.payload('running'),20)
    def test_export_restart_keeps_evidence(self):
        m=reset_export({'assessment_result_ids':[1,2],'full_export_screened_ids':[1,2,3],
          'full_export_cursor':'old','full_export_cursor_history':['old'],'full_export_complete':True,
          'collection_diagnostics':{'raw_provider_items':3,'unique_candidates':3,'new_evidence_links':2}})
        self.assertEqual(m['assessment_result_ids'],[1,2])
        self.assertEqual(m['full_export_screened_ids'],[1,2,3])
        self.assertEqual(m['collection_diagnostics']['unique_candidates'],3)
        self.assertEqual(m['collection_diagnostics']['raw_provider_items'],0)
        self.assertFalse(m['full_export_complete'])
        self.assertIsNone(m['full_export_cursor'])

    def test_checkpoint_retained_until_acknowledged(self):
        plan=continuation_plan('run_test',self.payload(),20)
        m={'full_export_complete':True,'full_export_cursor_history':['old'],
           'full_export_screened_ids':[1,2],'assessment_result_ids':[2]}
        queue_continuation(m,plan,'COMPLETED')
        self.assertTrue(m['full_export_complete'])
        self.assertEqual(abandon_unsubmitted(m),'COMPLETED')
        self.assertEqual(m['full_export_cursor_history'],['old'])
        queue_continuation(m,plan,'COMPLETED')
        begin_continuation(m,plan)
        self.assertTrue(m['continuation_uncertain'])
        self.assertTrue(m['full_export_complete'])
        self.assertIsNone(abandon_unsubmitted(m))
        with self.assertRaises(ValueError):begin_continuation(m,plan)
        with self.assertRaises(ValueError):confirm_continuation(m,plan,{'run':{'run_id':'run_other'}})
        self.assertTrue(m['continuation_uncertain'])
        self.assertTrue(m['full_export_complete'])
        confirm_continuation(m,plan,self.payload())
        self.assertFalse(m['continuation_uncertain'])
        self.assertFalse(m['full_export_complete'])
        self.assertEqual(m['full_export_cursor_history'],[])
        self.assertEqual(m['assessment_result_ids'],[2])
        self.assertEqual(m['full_export_screened_ids'],[1,2])
        self.assertNotIn('pending_continuation',m)

    def test_known_run_identity_cannot_be_replaced(self):
        require_run_identity('run_test',{'run_id':'run_test'})
        for status in ({},{'run_id':'run_other'}):
            with self.assertRaises(ValueError):require_run_identity('run_test',status)

    def test_explicit_page_count_and_confirmed_free_refusal(self):
        plan=continuation_plan('run_test',self.payload(),20,1)
        self.assertEqual(plan['body'],{'pages':1,'max_credits':50})
        with self.assertRaises(ValueError):continuation_plan('run_test',self.payload(),20,0)
        self.assertTrue(free_budget_refusal(400,{'details':{'reason':'max_credits_below_estimate'}}))
        self.assertFalse(free_budget_refusal(400,{}))
        meta={'full_export_complete':True,'assessment_result_ids':[1]}
        queue_continuation(meta,plan,'COMPLETED');begin_continuation(meta,plan)
        changed=dict(self.payload()['run'],version=5)
        self.assertIsNone(reject_continuation(meta,plan,changed))
        self.assertTrue(meta['continuation_uncertain'])
        self.assertEqual(reject_continuation(meta,plan,self.payload()['run']),'COMPLETED')
        self.assertFalse(meta['continuation_uncertain'])
        self.assertTrue(meta['full_export_complete'])
        self.assertEqual(meta['assessment_result_ids'],[1])


    def test_explicit_no_more_preserves_verified_export(self):
        plan=continuation_plan('run_test',self.payload(),20,1)
        meta={'full_export_complete':True,'full_export_cursor_history':['saved'],'assessment_result_ids':[1]}
        queue_continuation(meta,plan,'COMPLETED');begin_continuation(meta,plan)
        confirm_continuation(meta,plan,{**self.payload(),'more':{'nothing_more':True}})
        self.assertTrue(meta['full_export_complete'])
        self.assertEqual(meta['full_export_cursor_history'],['saved'])
        self.assertEqual(meta['last_continuation']['outcome'],'NO_MORE_RESULTS')
        self.assertTrue(meta['provider_exhausted'])

    def test_budget_suggestion_is_additional_not_new_total(self):
        from app.prism_continuation_v13 import continuation_budget_suggestion
        plan=continuation_plan('run_test',self.payload(),20,1)
        self.assertEqual(continuation_budget_suggestion({'details':{'suggested_max_credits':60}},plan),
                         {'total':60,'additional':30,'pages':1})
