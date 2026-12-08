"""Read-only bibliographic audit of bundled public documents.

Checks metadata structure and provenance only, not external source availability,
legal applicability, political activity, or any person-level records.
No provider, external requests, or changes to the pinned reference manifest.
"""
from datetime import date
from urllib.parse import urlsplit
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text

VERSION="PUBLIC_REFERENCE_METADATA_AUDIT_20261207_V2"
HOSTS={"peraturan.bpk.go.id","jdih.kpu.go.id","jdih.bawaslu.go.id"}

def _present(v):
    return isinstance(v,str) and bool(v.strip())

def _valid_date(v):
    if not _present(v):return False
    try:return date.fromisoformat(v).isoformat()==v
    except ValueError:return False

def _source_host(url):
    if not _present(url) or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in url) or "\\" in url:return None
    try:
        u=urlsplit(url)
        if u.scheme=="https" and u.netloc in HOSTS and u.path not in ("","/") and not u.fragment:
            return u.netloc
    except ValueError:pass
    return None

def _row(r,origin,reviewed_on=None):
    url=r.get("source_url") or r.get("url")
    review_date=r.get("reviewed_on") or reviewed_on
    host=_source_host(url)
    checks={"identifier":_present(r.get("id")),
        "indonesian_title":_present(r.get("name_id")),
        "english_title":_present(r.get("name_en")),
        "source_url_format":host is not None,
        "recorded_review_date":_valid_date(review_date),
        "recorded_publication_or_effective_date":any(_valid_date(r.get(k)) for k in ("promulgated_on","document_effective_date"))}
    return {"id":r["id"],"name_id":r.get("name_id"),"name_en":r.get("name_en"),
        "origin":origin,"source_url":url,"source_host":host,
        "reviewed_on":review_date,"promulgated_on":r.get("promulgated_on"),
        "document_effective_date":r.get("document_effective_date"),
        "record_digest":digest_text(canonical_json(r)),"checks":checks,
        "missing_or_invalid":[k for k,v in checks.items() if not v],
        "approval_status":"NOT_APPROVED","external_source_verified":False}

def review_tasks(rows):
    """Bibliographic completeness tasks only, not legal or case assessment."""
    fields={
        "identifier":"Record identifier",
        "indonesian_title":"Indonesian document title",
        "english_title":"English document title",
        "source_url_format":"Official source URL format",
        "recorded_review_date":"Recorded metadata review date",
        "recorded_publication_or_effective_date":"Recorded publication or effective date",
    }
    groups=[]
    for key,label in fields.items():
        ids=sorted(r["id"] for r in rows if not r["checks"][key])
        if ids:
            groups.append({"field":key,"label":label,"document_ids":ids,
                           "missing_count":len(ids)})
    return {"groups":groups,"missing_field_count":sum(g["missing_count"] for g in groups),
            "complete_metadata_count":sum(not r["missing_or_invalid"] for r in rows),
            "metadata_only":True,"source_verification_performed":False,
            "production_reference_allowed":False}

def metadata_audit(snapshot,manifest,addendum,review_identity):
    """Internal fixed-bundle input only; never accepts officer-supplied records."""
    original=snapshot["catalog"]["registries"]["R04"]["source_documents"]
    ids={r["id"] for r in original}
    rows=[_row(r,"BASE_DRAFT" if r["id"] in ids else "LEGAL_METADATA_LEAD") for r in manifest["legal_document_leads"]]
    rows.extend(_row(r,"PUBLIC_DOCUMENT_ADDENDUM",addendum["reviewed_on"]) for r in addendum["legal_documents"])
    if len({r["id"] for r in rows})!=len(rows):raise ValueError("Duplicate bibliography ID")
    inventory=snapshot["geographic_inventory"]
    return {"audit_version":VERSION,"review_version":review_identity["version"],
        "review_digest":digest_text(canonical_json(review_identity)),
        "base_snapshot_digest":manifest["base_snapshot_digest"],
        "addendum_digest":review_identity["addendum_digest"],
        "geographic_source_digest":inventory["source_digest"],
        "geographic_source_status":inventory["status"],
        "document_count":len(rows),"documents_with_metadata_gaps":sum(bool(r["missing_or_invalid"]) for r in rows),
        "checks_present":{k:sum(r["checks"][k] for r in rows) for k in rows[0]["checks"]} if rows else {},
        "documents":rows,"review_tasks":review_tasks(rows),"external_sources_checked_in_this_audit":0,
        "legal_applicability":"NOT_ESTABLISHED","production_reference_allowed":False,
        "status":"DRAFT_METADATA_AUDIT_ONLY"}
