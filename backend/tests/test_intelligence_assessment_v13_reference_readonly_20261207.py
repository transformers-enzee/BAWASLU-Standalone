import unittest
from unittest.mock import patch
from app import assessment_reference_readonly_20261207 as review_module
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
        self.assertEqual(overview["counts"]["legal_documents"],8)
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

    def test_bundled_context_reused_without_sharing_mutable_responses(self):
        review_module._bundled_context.cache_clear()
        self.addCleanup(review_module._bundled_context.cache_clear)
        with patch.object(review_module,"load_addendum",wraps=review_module.load_addendum) as loader:
            first=reference_review(ADMIN,{"section":"R04"})
            first["records"][0]["name_en"]="changed"
            first["metadata_audit"]["documents"].clear()
            second=reference_review(ADMIN,{"section":"R04"})
            overview=reference_review(ADMIN,{})
            self.assertEqual(loader.call_count,1)
            self.assertNotEqual(second["records"][0]["name_en"],"changed")
            self.assertEqual(len(second["metadata_audit"]["documents"]),8)
            self.assertEqual(second["digest"],overview["digest"])
            self.assertFalse(second["production_reference_allowed"])

    def test_access_checked_even_after_cache_is_warm(self):
        reference_review(ADMIN,{})
        for profile in (None,[],{"status":"Active","permissions":None},
                        {"status":"Active","permissions":[]},
                        {"status":"Active","permissions":{"view_intelligence":1,"administration":True}}):
            with self.subTest(profile=profile),self.assertRaises(PermissionError):
                reference_review(profile,{"section":"R04"})

    def test_denied_request_does_not_load_context(self):
        with patch.object(review_module,"_bundled_context") as load:
            with self.assertRaises(PermissionError):
                reference_review({},{"section":"R04"})
            load.assert_not_called()
            with self.assertRaises(ValueError):
                reference_review(ADMIN,{"section":"unknown"})
            load.assert_not_called()

    def test_mismatched_manifest_not_cached(self):
        review_module._bundled_context.cache_clear()
        self.addCleanup(review_module._bundled_context.cache_clear)
        original=review_module.review_manifest
        def wrong_manifest(cache):
            result=original(cache)
            result["addendum_digest"]="0"*64
            return result
        with patch.object(review_module,"review_manifest",side_effect=wrong_manifest):
            with self.assertRaises(ValueError):
                reference_review(ADMIN,{})
            self.assertEqual(review_module._bundled_context.cache_info().currsize,0)
        self.assertEqual(reference_review(ADMIN,{})["counts"]["legal_documents"],8)
