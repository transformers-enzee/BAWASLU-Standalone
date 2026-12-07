import unittest
from app.assessment_reference_metadata_audit_20261207 import metadata_audit,_source_host,_valid_date
from app.assessment_registry_cache_20261207 import DraftRegistryCache,read_bundled_review
from app.assessment_registry_manifest_20261207 import build_manifest
from app.assessment_public_document_addendum_20261207 import load_addendum,review_manifest
from app.assessment_registry_snapshot_20261207 import canonical_json,digest_text
from app.assessment_reference_readonly_20261207 import reference_review

class ReferenceMetadataAuditTests(unittest.TestCase):
    def test_bundled_bibliographic_audit_preserves_identity(self):
        cache=DraftRegistryCache()
        snapshot=read_bundled_review(cache)
        manifest=build_manifest(cache);addendum=load_addendum()
        identity=review_manifest(cache)
        result=metadata_audit(snapshot,manifest,addendum,identity)
        self.assertEqual(result["document_count"],8)
        self.assertEqual(result["checks_present"]["source_url_format"],8)
        self.assertEqual(result["checks_present"]["recorded_review_date"],5)
        self.assertEqual(result["checks_present"]["recorded_publication_or_effective_date"],4)
        self.assertEqual(result["external_sources_checked_in_this_audit"],0)
        self.assertFalse(result["production_reference_allowed"])
        self.assertEqual(result["review_digest"],digest_text(canonical_json(identity)))
        self.assertEqual(identity,review_manifest(cache))
        by={r["id"]:r for r in result["documents"]}
        self.assertEqual(by["PKPU-25-2023"]["reviewed_on"],"2026-12-07")
        self.assertEqual(by["UU-7-2017"]["missing_or_invalid"],["recorded_review_date","recorded_publication_or_effective_date"])
        self.assertTrue(all(r["approval_status"]=="NOT_APPROVED" for r in result["documents"]))
    def test_url_and_date_checks(self):
        for s in ("http://jdih.kpu.go.id/a","https://jdih.kpu.go.id.evil.invalid/a","https://jdih.kpu.go.id@evil.invalid/a","https://jdih.kpu.go.id/","https://user@jdih.kpu.go.id/a"):
            self.assertIsNone(_source_host(s))
        self.assertEqual(_source_host("https://jdih.kpu.go.id/a"),"jdih.kpu.go.id")
        self.assertFalse(_valid_date("2025-02-30"))
        self.assertFalse(_valid_date("20250101"))
    def test_existing_access_gate(self):
        profile={"status":"Active","permissions":{"administration":True,"view_intelligence":True}}
        response=reference_review(profile,{"section":"R04"})
        self.assertEqual(response["metadata_audit"]["review_digest"],response["digest"])
        with self.assertRaises(PermissionError):reference_review({"status":"Active","permissions":{}},{"section":"R04"})
