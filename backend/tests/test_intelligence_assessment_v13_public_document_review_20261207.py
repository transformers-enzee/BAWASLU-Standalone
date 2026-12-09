import unittest
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.assessment_public_document_addendum_20261207 import load_addendum,review_manifest
from app.assessment_public_document_benchmark_20261207 import load_cases,evaluate

class PublicDocumentReviewTests(unittest.TestCase):
    def test_addendum_version_and_inactive_manifest(self):
        cache=DraftRegistryCache();before=cache.identity
        a=load_addendum();m=review_manifest(cache)
        self.assertEqual(len(a["legal_documents"]),2)
        self.assertEqual(len(a["policy_documentation"]),2)
        self.assertEqual(m["additional_legal_documents"],2)
        self.assertEqual(cache.identity,before)
        self.assertFalse(m["production_reference_allowed"])
        self.assertEqual(m,review_manifest(cache))
    def test_fixture_oracle_and_error_cases(self):
        data=load_cases()
        self.assertEqual(len(data["cases"]),12)
        rows=[c for c in data["cases"] if c["split"]=="validation"]
        p={c["id"]:{"value":c["expected"],"quote":c["quote"]} for c in rows}
        r=evaluate(p,split="validation")
        self.assertEqual(r["summary"]["correct"],6)
        self.assertFalse(r["real_world_accuracy_measured"])
        self.assertEqual(r["actual_provider_requests"],0)
        p["PD07"]={"value":"2024-11-27","quote":"invented"}
        p["PD08"]={"value":"2024-11-12","quote":"12 November 2024"}
        p["PD09"]={"value":None,"quote":None}
        r=evaluate(p,split="validation")
        for status in ("UNSUPPORTED_EVIDENCE","FALSE_ASSERTION","MISSED_FACT"):
            self.assertEqual(r["summary"]["errors"][status],1)
        self.assertEqual(r["summary"]["correct"],3)
        del p["PD12"]
        with self.assertRaises(ValueError):evaluate(p,split="validation")
