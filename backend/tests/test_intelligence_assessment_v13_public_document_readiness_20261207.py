import unittest
from app.assessment_public_document_demo_20261207 import public_document_demo
ADMIN={"status":"Active","permissions":{"view_intelligence":True,"administration":True}}

class PublicDocumentReadinessTests(unittest.TestCase):
    def test_free_request_preview_and_comparison(self):
        for split in ("refine","validation"):
            r=public_document_demo(ADMIN,{"mode":"request_preview","split":split})
            self.assertEqual(r["preview"]["case_count"],6)
            self.assertEqual(r["preview"]["output_token_cap"],1200)
            self.assertEqual(r["actual_provider_requests"],0)
            self.assertFalse(r["browser_paid_execution_enabled"])
            self.assertEqual(r["shared_accounting_status"],"PROPOSED_NOT_PROVISIONED")
            c=public_document_demo(ADMIN,{"mode":"compare_prepared","split":split})["comparison"]
            self.assertEqual(c["left"]["correct"],3)
            self.assertEqual(c["right"]["correct"],6)
            self.assertEqual(c["changes"]["IMPROVED"],3)
            self.assertFalse(c["real_world_accuracy_measured"])
    def test_no_paid_mode(self):
        with self.assertRaises(ValueError):
            public_document_demo(ADMIN,{"mode":"paid"})
