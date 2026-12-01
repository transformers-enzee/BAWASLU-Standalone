import unittest
from app.prism_continuation_v13 import continuation_plan,signature,reset_export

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
