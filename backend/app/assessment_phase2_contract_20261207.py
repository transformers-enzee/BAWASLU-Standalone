"""Offline Phase 2 draft reference review. No provider, network, live routing or DB writes.
Only synthetic fixtures and document-level review; not a legal finding or a person score.
"""
from datetime import date
from .assessment_contextual_phase1_20261207 import validate_contextual_phase1
from .assessment_phase1_contract_20261207 import _object, _keys
from .assessment_registry_cache_20261207 import read_bundled_review

CONTRACT = "PHASE2_20261207_DRAFT_1"
CRITERION_STATES = ("MET","NOT_MET","UNKNOWN","NOT_APPLICABLE")
CLAIM_STATES = ("REPORTED","ALLEGED","UNVERIFIED","NOT_APPLICABLE")

def _bounded(value, limit=800):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError("Nonempty bounded text required")
    return value

def _exact(value, source):
    if _bounded(value,1200) not in source:
        raise ValueError("Evidence must be an exact source excerpt")
    return value

def _target_records(phase1, cache):
    if (phase1["registry_version"],phase1["registry_digest"]) != cache.identity:
        raise ValueError("Reference snapshot mismatch")
    plan=phase1["phase2_plan"]
    if plan["status"] != "TARGETED_REVIEW_PLANNED" or not plan["targeted_types"]:
        return []
    from .assessment_registry_projection_20261207 import detailed_review
    return detailed_review(read_bundled_review(cache),plan["targeted_types"])["records"]

def phase2_schema(phase1_raw, source, cache):
    """Exact requested IDs only. Recompute plan from original Phase 1 input."""
    phase1=validate_contextual_phase1(phase1_raw,source,cache)
    records=_target_records(phase1,cache)
    answer=_object({"state":{"type":"string","enum":list(CRITERION_STATES)},
        "reason_en":{"type":"string"},"reason_id":{"type":"string"},
        "evidence_ids":{"type":"array","items":{"type":"string"}}})
    evidence=_object({"id":{"type":"string"},"quote":{"type":"string"}})
    result={}
    for row in records:
        result[row["id"]]=_object({
            "criteria":_object({c["id"]:answer for c in row["detailed_criteria"]}),
            "claim_status":{"type":"string","enum":list(CLAIM_STATES)},
            "reason_en":{"type":"string"},"reason_id":{"type":"string"}})
    return _object({"contract":{"type":"string","enum":[CONTRACT]},
        "evidence":{"type":"array","items":evidence},"findings":_object(result)})

def schedule_reference(cache, election_id, incident_date):
    """Historical date overlap only. Explicit regime; never infer by date alone."""
    snapshot=read_bundled_review(cache)
    rows=snapshot["historical_schedules"]["records"]
    allowed={r["election_id"] for r in rows}
    if election_id not in allowed or not isinstance(incident_date,str):
        return {"status":"UNRESOLVED","matches":[],"applicability":"NOT_ESTABLISHED"}
    try:
        day=date.fromisoformat(incident_date)
        if day.isoformat()!=incident_date:
            raise ValueError("Use ISO calendar date")
    except ValueError:
        return {"status":"UNRESOLVED","matches":[],"applicability":"NOT_ESTABLISHED"}
    matches=[{k:r[k] for k in ("id","name_id","name_en","start_date","end_date",
        "source_document","source_url","source_locator")} for r in rows
        if r["election_id"]==election_id and date.fromisoformat(r["start_date"])<=day<=date.fromisoformat(r["end_date"])]
    return {"status":"DRAFT_DATE_OVERLAP" if matches else "NO_DRAFT_DATE_OVERLAP",
        "matches":matches,"applicability":"NOT_ESTABLISHED",
        "registry_version":cache.identity[0],"registry_digest":cache.identity[1],
        "legal_conclusion":None}

def validate_phase2(raw, phase1_raw, source, cache):
    """Check targeted answers and provenance; never execute draft legal rules."""
    phase1=validate_contextual_phase1(phase1_raw,source,cache)
    records=_target_records(phase1,cache)
    _keys(raw,("contract","evidence","findings"))
    if raw["contract"]!=CONTRACT:
        raise ValueError("Wrong Phase 2 contract")
    if not records:
        raise ValueError("No targeted detailed review planned")
    rows=raw["evidence"]
    if not isinstance(rows,list) or len(rows)>64:
        raise ValueError("Bounded evidence list required")
    evidence={}
    for item in rows:
        _keys(item,("id","quote"))
        ident=_bounded(item["id"],32)
        if ident in evidence:
            raise ValueError("Duplicate evidence ID")
        evidence[ident]=_exact(item["quote"],source)
    _keys(raw["findings"],[r["id"] for r in records])
    findings=[]
    used=set()
    for row in records:
        finding=raw["findings"][row["id"]]
        _keys(finding,("criteria","claim_status","reason_en","reason_id"))
        if finding["claim_status"] not in CLAIM_STATES:
            raise ValueError("No independently verified claim status supported")
        _bounded(finding["reason_en"]);_bounded(finding["reason_id"])
        criteria=row["detailed_criteria"]
        _keys(finding["criteria"],[c["id"] for c in criteria])
        unresolved=[]
        exclusion=[]
        for c in criteria:
            cid=c["id"];a=finding["criteria"][cid]
            _keys(a,("state","reason_en","reason_id","evidence_ids"))
            state=a["state"]
            if state not in CRITERION_STATES:
                raise ValueError("Invalid criterion state")
            _bounded(a["reason_en"]);_bounded(a["reason_id"])
            ids=a["evidence_ids"]
            if not isinstance(ids,list) or len(ids)>8 or any(not isinstance(i,str) or i not in evidence for i in ids) or len(set(ids))!=len(ids):
                raise ValueError("Unknown, duplicate or excessive evidence IDs")
            if state=="MET" and not ids:
                raise ValueError("MET requires source evidence")
            used.update(ids)
            if state in ("UNKNOWN","NOT_APPLICABLE"):
                unresolved.append(cid)
            if c["kind"]=="EXCLUSION" and state=="MET":
                exclusion.append(cid)
        findings.append({"violation_id":row["id"],
            "criterion_count":len(criteria),"unresolved_criteria":unresolved,
            "reported_exclusion_criteria":exclusion,
            "claim_status":finding["claim_status"],
            "reason_en":finding["reason_en"],"reason_id":finding["reason_id"],
            "decision_status":"DRAFT_CRITERIA_REVIEW_ONLY",
            "legal_classification":None,"legal_reference_status":"APPROVAL_PENDING"})
    if set(evidence)!=used:
        raise ValueError("Unused evidence references")
    return {"contract":CONTRACT,"active":False,"status":"DRAFT_OFFLINE_ONLY",
        "registry_version":cache.identity[0],"registry_digest":cache.identity[1],
        "findings":findings,"publication_allowed":False,
        "legal_rule_execution_allowed":False}
