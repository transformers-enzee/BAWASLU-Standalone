"""Immutable draft manifest combining the old snapshot and new legal leads.
No approval, activation, external retrieval or database mutation.
"""
import copy
from .assessment_registry_cache_20261207 import read_bundled_review
from .assessment_registry_snapshot_20261207 import canonical_json, digest_text
from .assessment_document_review_20261207 import load_legal_leads

VERSION="20261207-review-manifest.1"

def build_manifest(cache):
    snapshot=read_bundled_review(cache)
    leads=load_legal_leads()
    original=snapshot["catalog"]["registries"]["R04"]["source_documents"]
    merged=copy.deepcopy(original)+copy.deepcopy(leads["records"])
    if len({r["id"] for r in merged})!=len(merged):
        raise ValueError("Duplicate legal reference ID")
    return {"version":VERSION,"status":"DRAFT_NOT_APPROVED","active":False,
        "base_snapshot_version":cache.identity[0],"base_snapshot_digest":cache.identity[1],
        "legal_leads_version":leads["version"],"legal_leads_digest":digest_text(canonical_json(leads)),
        "legal_document_leads":merged,"approval_status":"NOT_APPROVED",
        "production_reference_allowed":False}

def manifest_identity(cache):
    m=build_manifest(cache)
    return m["version"],digest_text(canonical_json(m))
