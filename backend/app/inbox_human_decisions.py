"""Unified two-stage Human Review decisions (DEV2).

Decisions are append-only AuditEvent snapshots. They do not mutate source
evidence or canonical AI assessments and do not publish or route cases.
"""
import json
import logging
from threading import BoundedSemaphore
from time import perf_counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .auth import current_user
from .db import get_db
from .models import AuditEvent, EvidenceAssessment, SocialListeningResult, User
from .governance_persistence import _grant, _campaign, _source
from .inbox_human_corrections import _authorize, _lock_current_source, _latest_assessment
from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, source_integrity_digest, audit_payload, officer_decision_is_current

router = APIRouter(prefix="/api/inbox/human-review", tags=["inbox-human-review"])

RELEVANCE_VALUES = frozenset(("RELEVANT", "NOT_RELEVANT", "UNABLE_TO_DETERMINE", "UNCERTAIN", "INSUFFICIENT_INFORMATION"))
VIOLATION_VALUES = frozenset(("NON_VIOLATION", "POTENTIAL_VIOLATION", "UNABLE_TO_DETERMINE", "INSUFFICIENT_INFORMATION"))
LEGACY_CORRECTION_BASES = frozenset(("SOURCE_MISMATCH","WRONG_ATTRIBUTION","MISSING_CONTEXT","CONTEXT_ERROR","OUTSIDE_SCOPE","FICTION_SATIRE","INSUFFICIENT_EVIDENCE","OTHER"))
CORRECTION_BASES = frozenset(("MISINFORMATION_HOAX","HATE_SPEECH","SARA_INCITEMENT","COORDINATED_INAUTHENTIC_BEHAVIOUR","DEEPFAKE_DECEPTIVE_MEDIA","DECEPTIVE_IMPERSONATION","FALSE_ALLEGATIONS_CAMPAIGN_INSULTS","MONEY_POLITICS","POLITICIZATION_GOVERNMENT_ASSISTANCE","MISUSE_GOVERNMENT_RESOURCES_AUTHORITY","CAMPAIGN_FINANCING_VIOLATIONS","ASN_NEUTRALITY_VIOLATION","TNI_POLRI_NEUTRALITY_VIOLATION","VILLAGE_OFFICIAL_NEUTRALITY_VIOLATION","PROHIBITED_CAMPAIGN_PARTICIPATION","CAMPAIGN_OUTSIDE_SCHEDULE","QUIET_PERIOD_CAMPAIGNING","PROHIBITED_CAMPAIGN_LOCATION","SOCIAL_MEDIA_CAMPAIGN_ADVERTISING","CAMPAIGN_MATERIAL_VIOLATIONS","VOTER_INTIMIDATION_COERCION_VIOLENCE","VOTER_REGISTRATION_VOTING_IRREGULARITIES","VOTE_COUNTING_RESULT_MANIPULATION","ELECTION_ORGANIZER_MISCONDUCT","OTHER_SPECIFIED"))
DECISION_ACTION = "GATE1_UNIFIED_OFFICER_DECISION"

# Keep concurrent expensive Electoral scans below the six-connection pool.
# Waiting requests release their auth read transaction first.
_electoral_scan_slots = BoundedSemaphore(2)


class OfficerDecisionIn(BaseModel):
    election_relevance: str
    violation_assessment: str | None = None
    relevance_rationale: str = Field(default="", max_length=1500)
    violation_rationale: str = Field(default="", max_length=1500)
    correction_basis: str = Field(default="", max_length=64)
    additional_information: str = Field(default="", max_length=1500)
    revision_justification: str = Field(default="", max_length=1500)
    expected_decision_revision: int = Field(ge=0)
    expected_assessment_id: int = Field(gt=0)
    expected_source_digest: str = Field(min_length=64, max_length=64)


def validate_officer_decision(payload, *, previous_basis=None):
    """Validate the sequential decision state and conditional rationale rules."""
    relevance = str(payload.get("election_relevance") or "").strip().upper()
    violation = str(payload.get("violation_assessment") or "").strip().upper() or None
    relevance_reason = str(payload.get("relevance_rationale") or "").strip()
    violation_reason = str(payload.get("violation_rationale") or "").strip()
    correction_basis = str(payload.get("correction_basis") or "").strip().upper()
    additional_information = str(payload.get("additional_information") or "").strip()

    if relevance not in RELEVANCE_VALUES:
        raise ValueError("Invalid election relevance decision")
    if relevance == "RELEVANT":
        if violation not in VIOLATION_VALUES:
            raise ValueError("A violation assessment is required when election relevance is RELEVANT")
    elif violation is not None:
        raise ValueError("Violation assessment must be empty unless election relevance is RELEVANT")

    if relevance == "RELEVANT" and violation == "POTENTIAL_VIOLATION":
        if correction_basis not in CORRECTION_BASES and not (correction_basis in LEGACY_CORRECTION_BASES and correction_basis == previous_basis):
            raise ValueError("A valid correction basis is required for Potential Violation")
        if correction_basis == "OTHER_SPECIFIED" and not additional_information:
            raise ValueError("Additional information is required to specify the other correction basis")
    elif correction_basis:
        raise ValueError("Correction basis is only applicable to Potential Violation")
    return {
        "election_relevance": relevance,
        "violation_assessment": violation,
        "relevance_rationale": relevance_reason,
        "violation_rationale": violation_reason,
        "correction_basis": correction_basis or None,
        "additional_information": additional_information,
    }


def validate_decision_revision(previous, decision, justification, current=True):
    """Require a reason for amendments, including explicit source revalidation."""
    reason = str(justification or "").strip()
    if previous is None:
        return ""
    if current and previous == decision:
        raise ValueError("No decision changes to submit")
    if len(reason) < 10:
        raise ValueError("Revision justification must contain at least 10 characters")
    return reason


def _decision_events(db, campaign_id, result_id):
    return (db.query(AuditEvent)
            .filter_by(subject_type=GATE1_AUDIT_SUBJECT,
                       subject_id=f"{campaign_id}:{result_id}",
                       action=DECISION_ACTION)
            .order_by(AuditEvent.id.desc()))


@router.get("/campaign/{campaign_id}/source/{result_id}/officer-decision")
def get_officer_decision(campaign_id: int, result_id: int,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    officer, campaign, source = _authorize(db, user, campaign_id, result_id)
    events = _decision_events(db, campaign_id, result_id).limit(50).all()
    latest = events[0] if events else None
    current = audit_payload(latest) if latest else {}
    # Officer decisions are grounded in original evidence, not the AI output.
    # A later AI assessment/version must not invalidate an unchanged source.
    decision_current = officer_decision_is_current(current, source) if latest is not None else False
    return {
        "campaign_id": str(campaign_id), "result_id": str(result_id),
        "decision": current.get("decision"),
        "decision_current": decision_current,
        "decision_stale": bool(latest is not None and not decision_current),
        "decision_revision": latest.id if latest else 0,
        "reviewer_id": latest.actor_id if latest else None,
        "reviewed_at": latest.occurred_at if latest else None,
        "history": [{
            "revision": row.id, "reviewer_id": row.actor_id, "reviewer_name": row.actor_name,
            "reviewed_at": row.occurred_at, **audit_payload(row)
        } for row in events],
        "qa_audit_only": campaign.id == 9,
        "original_source_preserved": True,
        "automatic_publication": False,
    }


def audit_event_projection(row, latest_id, decision_current):
    payload = audit_payload(row)
    is_decision = row.action == DECISION_ACTION
    return {
        **payload, "revision": row.id, "action": row.action,
        "reviewer_id": row.actor_id, "reviewer_name": row.actor_name,
        "occurred_at": row.occurred_at,
        "event_kind": ("decision_revision" if payload.get("previous_decision") is not None
                       else "initial_decision") if is_decision else "information_event",
        "is_current_decision": bool(is_decision and row.id == latest_id and decision_current),
    }


@router.get("/campaign/{campaign_id}/source/{result_id}/routing-eligibility")
def routing_eligibility(campaign_id: int, result_id: int,
                        user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Scoped, read-only eligibility preview; no Command Centre dispatch."""
    from .inbox_publication_gate import latest_snapshot_eligibility, resolve_operational_completeness, resolve_reputation_sentiment
    officer, campaign, source = _authorize(db, user, campaign_id, result_id)
    latest = _decision_events(db, campaign_id, result_id).first()
    result = latest_snapshot_eligibility(campaign, source, latest)
    # Only Potential Violation with a current decision needs field retrieval.
    # Other outcomes already have a definitive routing result.
    if result["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
        completeness = resolve_operational_completeness(db, campaign, source)
        result = latest_snapshot_eligibility(
            campaign, source, latest, operational_complete=completeness["complete"])
    else:
        completeness = {"resolved": False, "basis": "NOT_REQUIRED", "complete": False}
    result["operational_completeness_resolved"] = completeness["resolved"]
    result["operational_completeness"] = completeness
    # Preview only: exact-one-field-group pending insights are not operational eligibility.
    from .inbox_publication_gate import additional_violation_missing_group
    missing_group = (additional_violation_missing_group(completeness)
                     if result["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE"
                     and completeness["resolved"] and not result["qa_simulation"] else None)
    result["additional_violation_insights"] = {"eligible": bool(missing_group), "missing_group": missing_group}
    result["reputation_sentiment"] = (resolve_reputation_sentiment(db, campaign, source)
                                      if result["eligibility"]["reputation"] else None)
    return result


@router.get("/campaign/{campaign_id}/source/{result_id}/audit-events")
def case_audit_events(campaign_id: int, result_id: int,
                      page: int = Query(1, ge=1),
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    officer, campaign, source = _authorize(db, user, campaign_id, result_id)
    query = db.query(AuditEvent).filter_by(
        subject_type=GATE1_AUDIT_SUBJECT, subject_id=f"{campaign_id}:{result_id}")
    total = query.count()
    latest = _decision_events(db, campaign_id, result_id).first()
    current = bool(latest and officer_decision_is_current(audit_payload(latest), source))
    page_size = 10
    page = min(page, max(1, (total + page_size - 1) // page_size))
    rows = query.order_by(AuditEvent.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "campaign_id": str(campaign_id), "result_id": str(result_id),
        "page": page, "page_size": page_size, "total": total,
        "items": [audit_event_projection(row, latest.id if latest else None, current) for row in rows],
        "original_source_preserved": True, "read_only": True,
    }


@router.post("/campaign/{campaign_id}/source/{result_id}/officer-decision")
def save_officer_decision(campaign_id: int, result_id: int, body: OfficerDecisionIn,
                          user: User = Depends(current_user), db: Session = Depends(get_db)):
    officer, campaign, source = _authorize(db, user, campaign_id, result_id, True)
    source = _lock_current_source(db, officer, source)
    assessment = _latest_assessment(db, campaign_id, result_id)
    if assessment is None or assessment.id != body.expected_assessment_id:
        raise HTTPException(409, "AI assessment changed; refresh before submitting")
    # AI output is advisory, not a prerequisite for an officer's independent
    # decision. Keep optimistic locking against the assessment row/version,
    # but allow pending or unassessed AI states. Original source evidence and
    # its integrity digest remain mandatory before a decision can be saved.
    if not (source.text_content or source.canonical_url):
        raise HTTPException(422, "Original source evidence is required before submitting an officer decision")
    digest = source_integrity_digest(source)
    if digest != body.expected_source_digest:
        raise HTTPException(409, "Original evidence changed; refresh before submitting")

    latest = _decision_events(db, campaign_id, result_id).first()
    current_revision = latest.id if latest else 0
    if body.expected_decision_revision != current_revision:
        raise HTTPException(409, "Officer decision changed; refresh before submitting")

    previous = audit_payload(latest) if latest else {}
    try:
        decision = validate_officer_decision(body.dict(), previous_basis=(previous.get('decision') or {}).get('correction_basis'))
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    try:
        revision_reason = validate_decision_revision(
            previous.get("decision") if latest else None, decision,
            body.revision_justification, officer_decision_is_current(previous, source)
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    from .inbox_publication_gate import is_routing_qa
    qa_only = is_routing_qa(campaign, source)
    event = AuditEvent(
        subject_type=GATE1_AUDIT_SUBJECT,
        subject_id=f"{campaign_id}:{result_id}",
        action=DECISION_ACTION,
        actor_id=str(user.id),
        actor_name=str(officer.get("name") or "")[:255],
        changes_json=json.dumps({
            "campaign_id": campaign_id,
            "result_id": result_id,
            "decision": decision,
            "previous_decision": previous.get("decision"),
            "previous_decision_revision": current_revision,
            "revision_justification": revision_reason,
            "submission_type": "REVISION" if latest else "INITIAL",
            "decision_version": current_revision + 1,
            "assessment_id": assessment.id,
            "assessment_version": assessment.assessment_version,
            "model_version": assessment.model_version,
            "source_integrity_digest": digest,
            "reviewer_id": str(user.id),
            "qa_audit_only": qa_only,
            "original_source_preserved": True,
            "canonical_ai_assessment_preserved": True,
            "legal_violation_confirmed": False,
            "automatic_publication": False,
            "command_centre_routing": "NOT_IMPLEMENTED",
        }, ensure_ascii=False, sort_keys=True),
        occurred_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return {
        "saved": True,
        "decision": decision,
        "revision_justification": revision_reason,
        "submission_type": "REVISION" if latest else "INITIAL",
        "decision_revision": event.id,
        "reviewer_id": str(user.id),
        "reviewed_at": event.occurred_at,
        "qa_audit_only": qa_only,
        "legal_violation_confirmed": False,
        "automatic_publication": False,
        "command_centre_routing": "NOT_IMPLEMENTED",
    }


@router.get("/command-centre/summary")
def command_centre_summary(date_from: str | None = None, date_to: str | None = None,
                           user: User = Depends(current_user), db: Session = Depends(get_db),
                           region: str = "", topic: str = "", detail_view: str = "",
                           detail_kind: str = "", detail_key: str = "", detail_offset: int = 0,
                           audit: bool = False, audit_cursor: str = "", region_basis: str = "either",
                           electoral_workspace: bool = False, electoral_compact: bool = False,
                           bawaslu_workspace: bool = False, feedback_subtopic: str = "", feedback_office: str = "",
                           feedback_status: str = "", feedback_platform: str = "", feedback_sentiment: str = "",
                           feedback_search: str = "", feedback_sort: str = "new"):
    from .inbox_human_gate import _read_enabled
    from .command_centre_reviewed import reviewed_summary
    _read_enabled()
    officer = _grant(db, user, "view_intelligence")
    def read(current_officer):
        return reviewed_summary(db, current_officer, date_from, date_to, region=region, topic=topic,
                                detail_view=detail_view, detail_kind=detail_kind,
                                detail_key=detail_key, detail_offset=detail_offset, audit=audit,
                                audit_cursor=audit_cursor, region_basis=region_basis,
                                electoral_workspace=electoral_workspace, electoral_compact=electoral_compact,
                                bawaslu_workspace=bawaslu_workspace, feedback_subtopic=feedback_subtopic,
                                feedback_office=feedback_office, feedback_status=feedback_status,
                                feedback_platform=feedback_platform, feedback_sentiment=feedback_sentiment,
                                feedback_search=feedback_search, feedback_sort=feedback_sort)
    if not (electoral_compact or bawaslu_workspace):
        return read(officer)
    started = perf_counter()
    # Wait without holding one of the shared database pool's connections.
    db.rollback()
    if not _electoral_scan_slots.acquire(timeout=20):
        raise HTTPException(503, "BAWASLU intelligence is busy; retry shortly" if bawaslu_workspace else "Electoral intelligence is busy; retry shortly")
    waited = perf_counter()-started
    try:
        # Re-check access after waiting; never return a cached authorization.
        result = read(_grant(db, user, "view_intelligence"))
        # Operational timing only: no source text, tokens, or officer identifiers.
        logging.getLogger("uvicorn.error").info(
            "%s_compact_summary complete=%s detail=%s elapsed_ms=%d wait_ms=%d",
            "bawaslu" if bawaslu_workspace else "electoral", result.get("complete"), bool(detail_view), (perf_counter()-started)*1000, waited*1000)
        return result
    finally:
        _electoral_scan_slots.release()


class SemanticBriefingIn(BaseModel):
    view: str
    language: str = "en"
    date_from: str | None = None
    date_to: str | None = None
    topic: str = Field(default="",max_length=160)


@router.post("/command-centre/semantic-briefing")
def semantic_briefing(body: SemanticBriefingIn, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    from .inbox_human_gate import _read_enabled
    from .command_centre_reviewed import reviewed_summary
    from . import command_centre_semantic as semantic
    _read_enabled()
    officer = _grant(db,user,"view_intelligence")
    if not semantic.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    if not semantic.enabled():
        semantic.reject("DISABLED","Semantic briefing is disabled or not configured",body.view,0)
    if body.view not in semantic.VIEWS or body.language not in semantic.LANGUAGES:
        raise HTTPException(422,"Invalid briefing selection")
    inputs = {"view":body.view,"records":[]}
    result = reviewed_summary(db,officer,body.date_from,body.date_to,topic=body.topic,semantic_input=inputs)
    if not result.get("complete") or "signature" not in inputs:
        semantic.reject("SELECTION_UNAVAILABLE","Authorized evidence selection unavailable",body.view,0)
    selection = {"date_from":body.date_from,"date_to":body.date_to,"topic":body.topic}
    total = result[body.view]["eligible_cases"]
    # Release connection before external model call. Only plain scoped data remains.
    db.rollback()
    return semantic.generate(officer,selection,body.view,body.language,inputs["signature"],inputs["records"],total)


class ElectoralBriefingIn(BaseModel):
    date_from: str | None = None
    date_to: str | None = None
    topic: str = Field(default="",max_length=160)
    region: str = Field(default="",max_length=160)
    signature: str = Field(min_length=64,max_length=64)
    test_refresh: bool = False


@router.post("/command-centre/electoral-briefing")
def electoral_briefing(body: ElectoralBriefingIn, user: User = Depends(current_user),
                       db: Session = Depends(get_db)):
    from .inbox_human_gate import _read_enabled
    from .command_centre_reviewed import reviewed_summary
    from . import electoral_ai_briefing as ai
    _read_enabled()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    if not ai.enabled():
        raise HTTPException(503,"Electoral AI generation is not configured")
    db.rollback()
    if not _electoral_scan_slots.acquire(timeout=20):
        raise HTTPException(503,"Electoral intelligence is busy; retry shortly")
    inputs = {}
    try:
        officer = _grant(db,user,"view_intelligence")
        if not ai.can_generate(officer):
            raise HTTPException(403,"National administrator required")
        result = reviewed_summary(db,officer,body.date_from,body.date_to,region=body.region,topic=body.topic,
                                  electoral_workspace=True,electoral_compact=True,briefing_input=inputs)
        if not result.get("complete") or "snapshot" not in inputs:
            raise HTTPException(503,"Authorized evidence selection unavailable")
    finally:
        _electoral_scan_slots.release()
    db.rollback()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    return ai.generate(db,officer,inputs["selection"],inputs["snapshot"],body.signature,test_refresh=body.test_refresh)


class ReputationClassificationIn(BaseModel):
    date_from: str | None = None
    date_to: str | None = None
    signature: str = Field(min_length=64,max_length=64)


@router.post("/command-centre/bawaslu-topic-classification")
def bawaslu_topic_classification(body: ReputationClassificationIn, user: User = Depends(current_user),
                                 db: Session = Depends(get_db)):
    from .inbox_human_gate import _read_enabled
    from .command_centre_reviewed import reviewed_summary
    from . import bawaslu_reputation_ai as ai
    _read_enabled()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    if not ai.enabled():
        raise HTTPException(503,"BAWASLU reputation AI classification is not configured")
    db.rollback()
    if not _electoral_scan_slots.acquire(timeout=20):
        raise HTTPException(503,"BAWASLU intelligence is busy; retry shortly")
    inputs = {}
    try:
        officer = _grant(db,user,"view_intelligence")
        if not ai.can_generate(officer):
            raise HTTPException(403,"National administrator required")
        result = reviewed_summary(db,officer,body.date_from,body.date_to,bawaslu_workspace=True,reputation_input=inputs)
        if not result.get("complete") or "candidates" not in inputs:
            raise HTTPException(503,"Authorized evidence selection unavailable")
    finally:
        _electoral_scan_slots.release()
    db.rollback()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    return ai.generate(db,officer,inputs["candidates"],body.signature)


class BawasluBriefingIn(BaseModel):
    date_from: str | None = None
    date_to: str | None = None
    topic: str = Field(default="",max_length=160)
    region: str = Field(default="",max_length=160)
    signature: str = Field(min_length=64,max_length=64)


@router.post("/command-centre/bawaslu-briefing")
def bawaslu_briefing(body: BawasluBriefingIn, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    from .inbox_human_gate import _read_enabled
    from .command_centre_reviewed import reviewed_summary
    from . import bawaslu_ai_briefing as ai
    _read_enabled()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    if not ai.enabled():
        raise HTTPException(503,"BAWASLU AI generation is not configured")
    db.rollback()
    if not _electoral_scan_slots.acquire(timeout=20):
        raise HTTPException(503,"BAWASLU intelligence is busy; retry shortly")
    inputs = {}
    try:
        officer = _grant(db,user,"view_intelligence")
        if not ai.can_generate(officer):
            raise HTTPException(403,"National administrator required")
        result = reviewed_summary(db,officer,body.date_from,body.date_to,region=body.region,topic=body.topic,
                                  bawaslu_workspace=True,bawaslu_briefing_input=inputs)
        if not result.get("complete") or "snapshot" not in inputs:
            raise HTTPException(503,"Authorized evidence selection unavailable")
    finally:
        _electoral_scan_slots.release()
    db.rollback()
    officer = _grant(db,user,"view_intelligence")
    if not ai.can_generate(officer):
        raise HTTPException(403,"National administrator required")
    return ai.generate(db,officer,inputs["selection"],inputs["snapshot"],body.signature)
