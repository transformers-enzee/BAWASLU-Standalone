import unittest
from app.assessment_neutral_notice_review_20261207 import review_pack,score_prepared,prepared_scoring_demo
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

    def test_prepared_scoring_and_provenance(self):
        from app.assessment_registry_snapshot_20261207 import digest_text
        p=review_pack()
        for c in p["cases"]:self.assertEqual(c["source_digest"],digest_text(c["text"]))
        demo=prepared_scoring_demo()
        self.assertEqual(demo["basis"],"PREPARED_EXAMPLES_ONLY")
        self.assertEqual(demo["reference"]["summary"]["strict_correct"],12)
        bad=demo["deliberate_errors"]
        self.assertEqual(bad["summary"]["strict_correct"],8)
        self.assertEqual(bad["summary"]["value_correct"],9)
        self.assertEqual(bad["summary"]["exact_quote_or_paired_null"],10)
        self.assertEqual(bad["fact_present"]["strict_correct"],4)
        self.assertEqual(bad["fact_absent"]["strict_correct"],4)
        self.assertEqual({r["id"]:r["status"] for r in bad["details"] if not r["strict_correct"]},
            {"NR01":"INCORRECT_VALUE","NR05":"NONVERBATIM_QUOTE","NR11":"UNSUPPORTED_ASSERTION","NR12":"UNPAIRED_ANSWER"})
        with self.assertRaises(ValueError):score_prepared({})
        valid={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in p["cases"]}
        with self.assertRaises(ValueError):score_prepared({**valid,"unknown":{"value":None,"quote":None}})
        with self.assertRaises(ValueError):score_prepared({**valid,"NR01":{"value":[],"quote":None}})
        self.assertEqual(score_prepared(valid)["summary"]["strict_correct"],12)
        self.assertFalse(bad["real_world_accuracy_measured"])
