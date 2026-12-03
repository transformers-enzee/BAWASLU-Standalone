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
