"""Reference metadata and non-content receipts for reviewed institutional notices.
No legal applicability, raw source storage, identity analysis or provider calls.
"""
from functools import lru_cache
from .assessment_registry_cache_20261207 import DraftRegistryCache
from .assessment_registry_manifest_20261207 import build_manifest
from .assessment_public_document_addendum_20261207 import load_addendum,review_manifest
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

@lru_cache(maxsize=1)
def _catalog():
    cache=DraftRegistryCache()
    manifest=review_manifest(cache)
    records=build_manifest(cache)["legal_document_leads"]+load_addendum()["legal_documents"]
    lookup={}
    for row in records:
        if row["id"] in lookup:raise ValueError("Duplicate document reference")
        lookup[row["id"]]={"id":row["id"],"name_id":row["name_id"],"name_en":row["name_en"],
            "source_url":row.get("source_url") or row.get("url"),"regime":row.get("regime"),
            "applicability":"NOT_ESTABLISHED"}
    return manifest["version"],digest_text(canonical_json(manifest)),lookup

def reference_match(document_id):
    version,digest,records=_catalog()
    row=records.get(document_id)
    return {"version":version,"digest":digest,"status":"DRAFT_METADATA_MATCH" if row else "NO_DRAFT_METADATA_MATCH",
        "document":dict(row) if row else None,"legal_applicability":"NOT_ESTABLISHED","approval_status":"NOT_APPROVED"}

def evaluation_identity(approval,request_digest):
    version,digest,_=_catalog()
    identity={"request_digest":request_digest,"source_digest":approval["source_digest"],
        "campaign_id":str(approval["campaign_id"]),"result_id":str(approval["result_id"]),
        "expected":approval["expected"],"reference_version":version,"reference_digest":digest}
    if approval.get("official_document_url"):
        identity["official_document_url"]=approval["official_document_url"]
        identity["independent_review_date"]=approval["independent_review_date"]
        identity["document_kind"]=approval["document_kind"]
    return digest_text(canonical_json(identity))

def result_receipt(results,approval,request_digest):
    if len(results)!=3 or {r["field"] for r in results}!={"event_date","administrative_location","regulation_id"}:
        raise ValueError("Invalid receipt result fields")
    statuses={r["field"]:r["status"] for r in results}
    if any(s not in ("MATCH","REVIEW_REQUIRED") for s in statuses.values()):
        raise ValueError("Invalid receipt status")
    version,digest,_=_catalog()
    return {"evaluation_digest":evaluation_identity(approval,request_digest),
        "reference_version":version,"reference_digest":digest,
        "fields":statuses,"matched_fields":sum(s=="MATCH" for s in statuses.values()),"field_count":3,
        "real_world_accuracy_measured":False}
