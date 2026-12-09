import unittest
from app.assessment_reference_review_20261207 import load_review_catalog, VERSION

class DraftReferenceReviewTests(unittest.TestCase):
    def test_bilingual_draft_content(self):
        b = load_review_catalog()
        self.assertEqual(b["version"], VERSION)
        self.assertFalse(b["active"])
        rows = b["registries"]["R03"]["records"]
        self.assertEqual(len(rows),25)
        self.assertEqual(sum(len(r["detailed_criteria"]) for r in rows),122)
        self.assertEqual(rows[7]["name_id"],"Politik Uang")
        self.assertEqual(rows[-1]["id"],"V99")
        self.assertTrue(all(not r["legal_mappings"] for r in rows))
    def test_reference_leads_not_approved(self):
        b = load_review_catalog()
        self.assertEqual(len(b["registries"]["R04"]["source_documents"]),3)
        self.assertEqual(len(b["registries"]["R05"]["records"]),9)
        self.assertEqual(len(b["registries"]["R06"]["records"]),2)
        self.assertTrue(all(not x["provisions"] for x in b["registries"]["R05"]["records"]))
        self.assertTrue(all(not x["stages"] for x in b["registries"]["R06"]["records"]))
    def test_reason_contract(self):
        c = load_review_catalog()["finding_explanation_contract"]
        self.assertEqual(c["status"],"DRAFT_NOT_ACTIVE")
        self.assertTrue({"reason_en","reason_id","evidence_references","criterion_results","unresolved_conditions"} <= set(c["required"]))
