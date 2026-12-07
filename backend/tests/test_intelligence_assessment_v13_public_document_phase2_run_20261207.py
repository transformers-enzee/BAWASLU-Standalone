import unittest
from app.assessment_public_document_phase2_run_20261207 import parse_revision_response
class Phase2ResponseTests(unittest.TestCase):
    def test_strict_response_contract(self):
        def raw(s,finish="stop"):
            return {"choices":[{"finish_reason":finish,"message":{"content":s}}]}
        self.assertEqual(parse_revision_response(raw('{"predictions":{}}')), {})
        for s in ('{"predictions":{},"predictions":{}}','{"predictions":[]}','{"predictions":{},"extra":1}'):
            with self.assertRaises(ValueError):parse_revision_response(raw(s))
        with self.assertRaises(ValueError):parse_revision_response(raw('{"predictions":{}}',"length"))
