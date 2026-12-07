import unittest
from app.assessment_neutral_notice_review_20261207 import review_pack
from app.assessment_public_document_pair_diagnostics_20261207 import prepared_diagnostics
from app.assessment_public_document_benchmark_20261207 import load_cases

class NeutralNoticeReviewTests(unittest.TestCase):
    def test_review_inventory(self):
        p=review_pack()
        self.assertEqual(p["case_count"],12)
        self.assertEqual(sum(c["expected"] is None for c in p["cases"]),6)
        self.assertEqual(p["actual_provider_requests"],0)
        self.assertFalse(p["reference_labels_independently_reviewed"])
        self.assertFalse(p["execution_allowed"])
        self.assertEqual(p["digest"],review_pack()["digest"])
        old={c["text"] for s in ("challenge","validation") for c in load_cases(s)["cases"]}
        self.assertFalse(old.intersection(c["text"] for c in p["cases"]))
    def test_diagnostic_attachment_keeps_old_scores(self):
        d=prepared_diagnostics("challenge")
        self.assertEqual(d["neutral_notice_review_pack"]["case_count"],12)
        self.assertEqual(d["outcomes"]["BOTH_CORRECT"],9)
        self.assertEqual(d["new_provider_requests"],0)
        self.assertIsNone(prepared_diagnostics("validation")["neutral_notice_review_pack"])
