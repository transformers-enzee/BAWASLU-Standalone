import unittest
from app.assessment_reference_readonly_20261207 import reference_review
ADMIN={"status":"Active","permissions":{"view_intelligence":True,"administration":True}}

class ReferenceReadonlyTests(unittest.TestCase):
    def test_authorization(self):
        for p in ({},{"status":"Inactive","permissions":ADMIN["permissions"]},
                  {"status":"Active","permissions":{"view_intelligence":True}},
                  {"status":"Active","permissions":{"administration":True}}):
            with self.assertRaises(PermissionError):reference_review(p,{})
    def test_overview_and_lazy_detail(self):
        overview=reference_review(ADMIN,{})
        self.assertEqual(len(overview["sections"]),6)
        self.assertEqual(overview["counts"]["violations"],25)
        self.assertEqual(overview["counts"]["legal_documents"],6)
        self.assertFalse(overview["active"])
        self.assertFalse(overview["production_reference_allowed"])
        rows=reference_review(ADMIN,{"section":"R03"})["records"]
        self.assertEqual(len(rows),25)
        self.assertTrue(all("detailed_criteria" not in r for r in rows))
        detail=reference_review(ADMIN,{"section":"R03","violation_id":"V08"})
        self.assertEqual(detail["record"]["name_id"],"Politik Uang")
        self.assertEqual(len(detail["record"]["detailed_criteria"]),5)
        self.assertEqual(detail["digest"],overview["digest"])
    def test_all_sections_and_invalid_requests(self):
        for s in ("relevance","R01","R02","R03","R04","R05","R06"):
            r=reference_review(ADMIN,{"section":s})
            self.assertFalse(r["paid_provider_called"])
            self.assertFalse(r["active"])
        self.assertNotIn("records",reference_review(ADMIN,{"section":"R01"}))
        for d in ({"section":"bad"},{"section":"R03","violation_id":"V00"},{"section":"R01","violation_id":"V08"},{"publish":True}):
            with self.assertRaises(ValueError):reference_review(ADMIN,d)
