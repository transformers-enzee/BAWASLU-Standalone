import unittest
from unittest.mock import patch
from app.assessment_neutral_notice_readiness_20261207 import readiness
from app.assessment_neutral_notice_review_20261207 import review_pack,prepared_scoring_demo
from app.assessment_public_document_pair_diagnostics_20261207 import prepared_diagnostics

class NeutralReadinessTests(unittest.TestCase):
    def test_ready_for_review_not_execution(self):
        out=readiness()
        self.assertEqual(out["local_checks_passed"],5)
        self.assertEqual(out["local_checks_total"],5)
        self.assertEqual(out["independent_review_pending"],12)
        self.assertEqual(out["dataset_digest"],review_pack()["digest"])
        self.assertEqual(out["status"],"LOCAL_CHECKS_PASSED_REVIEW_PENDING")
        self.assertFalse(out["execution_allowed"])
        self.assertFalse(out["model_evaluation_performed"])
        self.assertFalse(out["independent_review_verified"])
        self.assertEqual(out["actual_provider_requests"],0)
    def test_source_tamper_and_incompatible_scores(self):
        p=review_pack()
        p["cases"][0]["source_digest"]="tampered"
        demo=prepared_scoring_demo()
        demo["reference"]["dataset_digest"]="different"
        with patch("app.assessment_neutral_notice_readiness_20261207.review_pack",return_value=p),patch("app.assessment_neutral_notice_readiness_20261207.prepared_scoring_demo",return_value=demo):
            result=readiness()
        self.assertFalse(result["local_checks"]["source_fingerprints"])
        self.assertFalse(result["local_checks"]["scorer_dataset_compatibility"])
        self.assertEqual(result["status"],"LOCAL_CHECKS_FAILED")
        self.assertFalse(result["execution_allowed"])
    def test_attached_to_advanced_diagnostics_only(self):
        self.assertEqual(prepared_diagnostics("challenge")["neutral_notice_readiness"]["local_checks_passed"],5)
        self.assertIsNone(prepared_diagnostics("validation")["neutral_notice_readiness"])
