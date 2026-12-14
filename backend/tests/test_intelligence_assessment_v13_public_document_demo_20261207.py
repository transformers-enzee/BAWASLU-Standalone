import unittest
from app.assessment_public_document_demo_20261207 import public_document_demo
from app.assessment_reference_readonly_20261207 import reference_review
ADMIN={"status":"Active","permissions":{"view_intelligence":True,"administration":True}}

class PublicDocumentDemoTests(unittest.TestCase):
    def test_consolidated_reference_view(self):
        o=reference_review(ADMIN,{})
        self.assertEqual(o["counts"]["legal_documents"],8)
        self.assertEqual(o["counts"]["policy_documentation"],2)
        self.assertEqual(o["version"],"20261207-public-document-review.1")
        legal=reference_review(ADMIN,{"section":"R04"})
        policy=reference_review(ADMIN,{"section":"R05"})
        self.assertEqual(len(legal["records"]),8)
        self.assertEqual(len(policy["records"]),9)
        self.assertEqual(len(policy["documentation"]),2)
        self.assertEqual(o["digest"],legal["digest"])
        self.assertEqual(o["digest"],policy["digest"])
        self.assertFalse(o["production_reference_allowed"])
    def test_demos_and_catalogue(self):
        for split in ("refine","validation"):
            cat=public_document_demo(ADMIN,{"split":split})
            self.assertEqual(len(cat["cases"]),6)
            self.assertNotIn("result",cat)
            full=public_document_demo(ADMIN,{"mode":"reference","split":split})
            error=public_document_demo(ADMIN,{"mode":"example_errors","split":split})
            self.assertEqual(full["result"]["summary"]["correct"],6)
            self.assertEqual(error["result"]["summary"]["correct"],3)
            for code in ("UNSUPPORTED_EVIDENCE","MISSED_FACT","FALSE_ASSERTION"):
                self.assertEqual(error["result"]["summary"]["errors"][code],1)
            self.assertFalse(error["provider_enabled"])
            self.assertEqual(error["actual_provider_requests"],0)
            self.assertFalse(error["real_world_accuracy_measured"])
    def test_reject_unapproved_inputs(self):
        with self.assertRaises(PermissionError):public_document_demo({"status":"Active","permissions":{"view_intelligence":True}}, {})
        for d in ({"mode":"live"},{"split":"holdout"},{"source":"arbitrary text"},{"predictions":{}}):
            with self.assertRaises(ValueError):public_document_demo(ADMIN,d)
