"""Offline public-document review, provenance and applicability guardrails.

No live provider, monitoring, personal attribution, publication or database IO.
A human reviewer supplies comparisons; matching excerpts is not fact verification.
"""
import copy
import json
from pathlib import Path
from datetime import date
from .assessment_methodology_20261207 import ER, BR, STATES, classify_relevance
from .assessment_phase1_contract_20261207 import _keys, _answer
from .assessment_registry_snapshot_20261207 import canonical_json, digest_text
from .assessment_contextual_phase1_20261207 import validate_contextual_phase1

CONTRACT="DOCUMENT_REVIEW_20261207_DRAFT_1"
COMPARISONS=("SUPPORTS","CONTRADICTS","PARTIAL","NOT_COMPARABLE","UNDETERMINED")

def _text(value,limit=1200):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError("Bounded nonempty text required")
    return value

def _quote(value,source):
    if _text(value) not in source:
        raise ValueError("Exact source excerpt required")
    return value

def load_legal_leads():
    data=json.loads(Path(__file__).with_name("assessment_legal_source_leads_20261207.json").read_text(encoding="utf-8"))
    if data.get("active") is not False or data.get("status")!="METADATA_REVIEW_ONLY":
        raise ValueError("Draft source leads only")
    rows=data["records"]
    if len({x["id"] for x in rows})!=len(rows):
        raise ValueError("Duplicate source ID")
    for r in rows:
        if r["status"]!="APPLICABILITY_PENDING" or not r["url"].startswith(("https://peraturan.bpk.go.id/","https://jdih.kpu.go.id/")):
            raise ValueError("Invalid draft source")
    return data

def compare_public_documents(*, original, comparison, original_quote, comparison_quote,
                             original_source_id, comparison_source_id, relation,
                             same_subject, same_period, same_scope, rationale):
    """Validate a supplied comparison; never infer reliability or corroboration."""
    _text(original,20000);_text(comparison,20000)
    a=_text(original_source_id,100);b=_text(comparison_source_id,100)
    if a==b or digest_text(original)==digest_text(comparison):
        raise ValueError("Separate source required")
    _quote(original_quote,original);_quote(comparison_quote,comparison)
    if relation not in COMPARISONS or any(type(v) is not bool for v in (same_subject,same_period,same_scope)):
        raise ValueError("Invalid comparison declaration")
    _text(rationale,800)
    comparable=all((same_subject,same_period,same_scope))
    return {"status":"REVIEWER_COMPARISON_UNVERIFIED",
            "relation":relation if comparable else "NOT_COMPARABLE",
            "original_source_id":a,"comparison_source_id":b,
            "original_digest":digest_text(original),"comparison_digest":digest_text(comparison),
            "original_quote":original_quote,"comparison_quote":comparison_quote,
            "rationale":rationale,"independence_verified":False,
            "factual_verification":"UNVERIFIED","publication_allowed":False}

def review_relevance(phase1_raw,source,cache,updates):
    """Preserve initial answers; allow only unresolved criteria in draft review.
    Contradictory already-conclusive scope requires separate authorized review.
    No automatic change to screening, source retention or routing.
    """
    phase1=validate_contextual_phase1(phase1_raw,source,cache)
    if phase1["phase2_plan"]["status"]!="TARGETED_REVIEW_PLANNED" or "P201" not in phase1["phase2_plan"]["triggers"]:
        raise ValueError("No eligible relevance review planned")
    previous=phase1_raw["assessment"]["relevance"]
    if not isinstance(updates,dict) or not updates or not set(updates)<=set(ER+BR):
        raise ValueError("Explicit unresolved criteria required")
    revised=copy.deepcopy(previous)
    for key,item in updates.items():
        if previous[key]["state"]!="UNDETERMINED":
            raise ValueError("Conclusive criterion cannot be silently replaced")
        _answer(item,source)
        if item["state"] in ("YES","NO") and item["quote"] is None:
            raise ValueError("Resolved criterion requires original source evidence")
        revised[key]=copy.deepcopy(item)
    summary=classify_relevance({k:v["state"] for k,v in revised.items()})
    return {"contract":CONTRACT,"status":"DRAFT_REVIEW_PROPOSAL",
            "active":False,"registry_version":cache.identity[0],"registry_digest":cache.identity[1],
            "original_digest":digest_text(canonical_json(phase1_raw)),
            "original_relevance":copy.deepcopy(previous),"proposed_relevance":revised,
            "proposed_summary":summary,"publication_allowed":False}

def legal_source_review(document_id, election_regime, incident_date):
    """Metadata review only; date and regime match never establish legal applicability."""
    data=load_legal_leads()
    row=next((r for r in data["records"] if r["id"]==document_id),None)
    if row is None:
        raise ValueError("Unknown legal source lead")
    try:
        day=date.fromisoformat(incident_date)
        if day.isoformat()!=incident_date:raise ValueError()
    except (ValueError,TypeError):
        day=None
    effective=row.get("document_effective_date")
    pre_effective=bool(day and effective and day<date.fromisoformat(effective))
    reasons=[]
    if election_regime!=row["regime"]:reasons.append("REGIME_NOT_MATCHED")
    if day is None:reasons.append("INCIDENT_DATE_UNRESOLVED")
    if not effective:reasons.append("EFFECTIVE_DATE_REVIEW_REQUIRED")
    if pre_effective:reasons.append("BEFORE_DOCUMENT_EFFECTIVE_DATE")
    reasons.extend(("CONSOLIDATED_PROVISION_REVIEW_REQUIRED","APPROVAL_REQUIRED"))
    return {"document":copy.deepcopy(row),"status":"APPLICABILITY_NOT_ESTABLISHED",
            "reasons":reasons,"legal_conclusion":None,"execution_allowed":False,
            "source_leads_version":data["version"]}
