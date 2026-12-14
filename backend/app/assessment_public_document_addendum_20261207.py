"""Versioned, inactive public-document metadata addendum. No live decisions."""
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_registry_manifest_20261207 import manifest_identity

VERSION="20261207-public-document-addendum.1"

def load_addendum():
    data=json.loads(Path(__file__).with_name("assessment_public_document_addendum_20261207.json").read_text(encoding="utf-8"))
    if data["version"]!=VERSION or data["active"] is not False or data["status"]!="METADATA_REVIEW_ONLY":
        raise ValueError("Inactive metadata only")
    date.fromisoformat(data["reviewed_on"])
    seen=set()
    for key,host in (("legal_documents","jdih.kpu.go.id"),("policy_documentation","support.google.com")):
        for row in data[key]:
            u=urlsplit(row["source_url"])
            if u.scheme!="https" or u.netloc!=host or not u.path or row["id"] in seen:
                raise ValueError("Unexpected official source or duplicate ID")
            if row["approval_status"]!="NOT_APPROVED" or row["source_status"]!="METADATA_REVIEWED":
                raise ValueError("No active reference rules")
            if not row["name_en"].strip() or not row["name_id"].strip():
                raise ValueError("Bilingual reference names required")
            if key=="legal_documents":
                date.fromisoformat(row["promulgated_on"])
            seen.add(row["id"])
    return data

def review_manifest(cache):
    base_version,base_digest=manifest_identity(cache)
    addendum=load_addendum()
    return {"version":"20261207-public-document-review.1","status":"DRAFT_NOT_APPROVED",
        "active":False,"base_manifest_version":base_version,"base_manifest_digest":base_digest,
        "addendum_version":addendum["version"],"addendum_digest":digest_text(canonical_json(addendum)),
        "additional_legal_documents":len(addendum["legal_documents"]),
        "additional_policy_documentation":len(addendum["policy_documentation"]),
        "production_reference_allowed":False}
