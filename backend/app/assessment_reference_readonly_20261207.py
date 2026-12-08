"""Authorized, read-only reference-document review. No evidence or identity data.
Only bundled draft reference content; no approval, publication or AI execution.
"""
import json
from functools import lru_cache
from .assessment_registry_cache_20261207 import DraftRegistryCache,read_bundled_review
from .assessment_registry_manifest_20261207 import build_manifest
from .assessment_public_document_addendum_20261207 import load_addendum,review_manifest
from .assessment_registry_snapshot_20261207 import canonical_json,digest_text
from .assessment_registry_projection_20261207 import detailed_review
from .assessment_geographic_directory_20261207 import geographic_directory
from .assessment_reference_metadata_audit_20261207 import metadata_audit

@lru_cache(maxsize=1)
def _cache():
    return DraftRegistryCache()

@lru_cache(maxsize=1)
def _bundled_context():
    """Cache only immutable image-bundled draft metadata, never user responses.

    Deploy a new image to change bundled references. Return serialized data so
    each authorized request receives a fresh object graph. No DB or network.
    """
    cache=_cache()
    snapshot=read_bundled_review(cache)
    manifest=build_manifest(cache)
    addendum=load_addendum()
    versioned=review_manifest(cache)
    if (manifest["base_snapshot_digest"]!=digest_text(canonical_json(snapshot))
            or versioned["base_manifest_digest"]!=digest_text(canonical_json(manifest))
            or versioned["addendum_digest"]!=digest_text(canonical_json(addendum))):
        raise ValueError("Bundled reference identity mismatch")
    if any(x.get("active") is not False for x in (snapshot,manifest,addendum,versioned)):
        raise ValueError("Only inactive bundled references may be cached")
    return canonical_json({"snapshot":snapshot,"manifest":manifest,
                           "addendum":addendum,"versioned":versioned})


def reference_review(profile,data):
    permissions=profile.get("permissions") if isinstance(profile,dict) else None
    if (not isinstance(profile,dict) or profile.get("status")!="Active"
            or not isinstance(permissions,dict)
            or permissions.get("view_intelligence") is not True
            or permissions.get("administration") is not True):
        raise PermissionError("Reference review requires active administration access")
    if not isinstance(data,dict) or not set(data)<= {"section","violation_id","province_code"}:
        raise ValueError("Invalid reference review request")
    section=data.get("section","overview")
    code=data.get("violation_id")
    if not isinstance(section,str) or section not in ("overview","relevance","R01","R02","R03","R04","R05","R06"):
        raise ValueError("Unknown reference section")
    if code is not None and (section!="R03" or not isinstance(code,str)):
        raise ValueError("Invalid reference ID")
    province_code=data.get("province_code")
    if province_code is not None and (section!="R02" or not isinstance(province_code,str)):
        raise ValueError("Invalid province selection")
    context=json.loads(_bundled_context())
    snapshot=context["snapshot"];catalog=snapshot["catalog"];regs=catalog["registries"]
    manifest=context["manifest"];addendum=context["addendum"]
    versioned=context["versioned"]
    version,digest=versioned["version"],digest_text(canonical_json(versioned))
    legal=list(manifest["legal_document_leads"])+[
        {**r,"status":"SOURCE_METADATA_CHECKED_APPLICABILITY_PENDING"} for r in addendum["legal_documents"]]
    if len({r["id"] for r in legal})!=len(legal):
        raise ValueError("Duplicate legal document reference")
    out={"section":section,"version":version,"digest":digest,
         "status":"DRAFT_NOT_APPROVED","active":False,"paid_provider_called":False,
         "production_reference_allowed":False}
    if section=="overview":
        out["sections"]=[{"id":key,"name_id":r["name_id"],"name_en":r["name_en"],
          "status":r["status"]} for key,r in regs.items()]
        out["counts"]={"relevance":len(catalog["relevance"]),"violations":len(regs["R03"]["records"]),
            "legal_documents":len(legal),"policy_documentation":len(addendum["policy_documentation"]),
            "platforms":len(regs["R05"]["records"]),
            "election_stages":len(snapshot["historical_schedules"]["records"]),
            "provinces":snapshot["geographic_inventory"]["province_count"],
            "regencies_cities":snapshot["geographic_inventory"]["regency_city_count"]}
    elif section=="relevance":
        out["records"]=catalog["relevance"]
    elif section=="R01":
        out["note_en"]="The draft Candidate Registry has no populated reference records. Existing source integration and approval are pending. Individual records are not exposed in this review."
        out["note_id"]="Registri calon draf belum berisi referensi. Integrasi dan persetujuan sumber tertunda. Data individu tidak ditampilkan."
        out["readiness"]={"draft_records":len(regs["R01"]["records"]),
            "source_status":"EXISTING_SOURCE_AUDIT_REQUIRED",
            "reference_requirements":[
                {"name_en":"Official election nomination document","name_id":"Dokumen pencalonan resmi","status":"REVIEW_PENDING"},
                {"name_en":"Election type and year","name_id":"Jenis dan tahun pemilihan","status":"REVIEW_PENDING"},
                {"name_en":"Official constituency and contest","name_id":"Daerah dan jenis pemilihan resmi","status":"REVIEW_PENDING"},
                {"name_en":"Source date and amendment history","name_id":"Tanggal sumber dan riwayat perubahan","status":"REVIEW_PENDING"}]}
    elif section=="R02":
        out["inventory"]=snapshot["geographic_inventory"]
        out["directory"]=geographic_directory(out["inventory"],province_code)
    elif section=="R03":
        if code is None:
            out["records"]=[{k:r[k] for k in ("id","name_id","name_en","status")} for r in regs["R03"]["records"]]
        else:
            out["record"]=detailed_review(snapshot,[code])["records"][0]
    elif section=="R04":
        out["classifications"]=regs["R04"]["records"]
        out["records"]=legal
        out["metadata_audit"]=metadata_audit(snapshot,manifest,addendum,versioned)
    elif section=="R05":
        out["records"]=regs["R05"]["records"]
        out["documentation"]=[{**r,"status":"METADATA_REVIEW_ONLY"} for r in addendum["policy_documentation"]]
    elif section=="R06":
        out["records"]=regs["R06"]["records"]
        out["stages"]=snapshot["historical_schedules"]["records"]
    return out
