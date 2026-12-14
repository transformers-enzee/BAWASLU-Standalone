import unittest
from app.project_assessment_routing_v13 import held_projects,legacy_relevance_held,require_project_transition,HOLD_ENV,COORDINATION_ENV

class ProjectRoutingTests(unittest.TestCase):
    def test_default_does_not_change_legacy(self):
        self.assertEqual(held_projects({}),set())
        self.assertFalse(legacy_relevance_held(3,{}))
        with self.assertRaises(PermissionError):require_project_transition(3,{})
    def test_only_explicit_coordinated_projects(self):
        env={HOLD_ENV:'[3,4]',COORDINATION_ENV:'true'}
        self.assertTrue(legacy_relevance_held(3,env))
        self.assertFalse(legacy_relevance_held(5,env))
        require_project_transition(3,env)
        with self.assertRaises(PermissionError):require_project_transition(5,env)
        with self.assertRaises(PermissionError):require_project_transition(3,{HOLD_ENV:'[3]'})
    def test_malformed_configuration_blocks_legacy_and_new_execution(self):
        for raw in ('{}','[true]','[0]','[3,3]','["3"]','broken'):
            env={HOLD_ENV:raw,COORDINATION_ENV:'true'}
            self.assertTrue(legacy_relevance_held(3,env))
            with self.assertRaises(ValueError):require_project_transition(3,env)
