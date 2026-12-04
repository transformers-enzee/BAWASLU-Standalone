"""BAWASLU Gate 1 v188.2: explainable, read-only attention selection.

Needs Attention is a work-priority subset of All Information. It contains
material AI/source exceptions, unresolved officer decisions, stale decisions,
and a bounded false-negative audit sample. A current officer decision of
Not Relevant or Relevant + Non-Violation resolves AI triage flags; held or
stale information still requires attention. No source data is modified.
"""
import hashlib
from .intelligence_assessment_v11 import project_assessment


def _confidence(raw):
    if raw is None or isinstance(raw, bool):
        return None
    val = str(raw).strip()
    if not val:
        return None
    try:
        parsed = float(val[:-1]) / 100 if val.endswith("%") else float(val)
    except (ValueError, TypeError):
        return None
    return parsed if 0 <= parsed <= 1 else None


def _sampled_exclusion(campaign_id, source_id):
    """Stable 4% safety audit, never a claim that the post is incorrect."""
    digest = hashlib.sha256(f"{campaign_id}:{source_id}:gate1-excluded-1882".encode()).digest()
    return int.from_bytes(digest[:4], "big") % 25 == 0


def attention_reasons(label, state, source, assessment, campaign_id,
                      officer_decision=None, officer_decision_current=False):
    """Return explainable reasons why a record belongs in the priority queue.

    A current final officer outcome resolves AI-only triage:
    - NOT_RELEVANT
    - RELEVANT + NON_VIOLATION

    Uncertain/insufficient decisions remain actionable. Potential violations
    remain prioritized for the operational workflow. Stale officer decisions
    and stale/held information are never treated as resolved.
    """
    reasons = []
    action = str(label.get("action") or "")
    relevance = str(label.get("relevance") or "").upper()
    status = str(state.get("information_review_status") or "").upper()
    confidence = _confidence(label.get("relevance_confidence"))

    def add(code, description, kind="EXCEPTION"):
        if code not in {x["code"] for x in reasons}:
            reasons.append({"code": code, "label": description, "kind": kind})

    if status == "REVALIDATION_REQUIRED":
        add("REVALIDATION_REQUIRED", "Saved assessment or correction needs revalidation")
    elif status == "HELD":
        add("HELD_FOR_VERIFICATION", "Previously held information needs verification")

    decision = officer_decision if isinstance(officer_decision, dict) else {}
    resolved_final_decision = False
    if decision and not officer_decision_current:
        add("OFFICER_DECISION_STALE", "Officer decision no longer matches the saved evidence or AI assessment")
    elif officer_decision_current:
        decision_relevance = str(decision.get("election_relevance") or "").upper()
        decision_violation = str(decision.get("violation_assessment") or "").upper()
        if decision_relevance == "NOT_RELEVANT" or (
            decision_relevance == "RELEVANT" and decision_violation == "NON_VIOLATION"
        ):
            # Resolve AI-only triage while retaining independent evidence
            # quality exceptions and the bounded false-negative QA sample.
            resolved_final_decision = True
        if decision_relevance in ("UNCERTAIN", "INSUFFICIENT_INFORMATION") or (
            decision_relevance == "RELEVANT" and decision_violation == "INSUFFICIENT_INFORMATION"
        ):
            add("OFFICER_DECISION_PENDING", "Officer decision requires more information")
            return reasons
        if decision_relevance == "RELEVANT" and decision_violation == "POTENTIAL_VIOLATION":
            add("POTENTIAL_VIOLATION_OPERATIONAL", "Potential violation requires operational follow-up")
            # Continue checking independent evidence-quality exceptions.

    if not resolved_final_decision:
        if action == "VERIFY_UNASSESSED":
            add("UNASSESSED", "AI election relevance assessment is not yet available")
        elif action == "REVIEW_UNCERTAIN":
            add("UNCERTAIN", "AI election relevance is uncertain")
        elif action == "REVIEW_UNKNOWN_LABEL":
            add("UNKNOWN_LABEL", "Unrecognized AI relevance assessment")

    if relevance in ("RELEVANT", "HIGHLY_RELEVANT"):
        if not str(getattr(source, "text_content", "") or "").strip() and not str(
            getattr(source, "canonical_url", "") or ""
        ).strip():
            add("MISSING_PRIMARY_EVIDENCE", "Both post content and source link are missing")
        if confidence is not None and confidence < 0.55:
            add("LOW_RELEVANCE_CONFIDENCE", "AI election relevance confidence is low")
    elif relevance == "IRRELEVANT":
        if confidence is not None and confidence < 0.70:
            add("LOW_CONFIDENCE_EXCLUSION", "Low-confidence exclusion: check for missed election context")
        elif _sampled_exclusion(campaign_id, getattr(source, "id", 0)):
            add("EXCLUDED_QUALITY_SAMPLE", "Sampled excluded post for false-negative quality check", "SAMPLE")

    projection = project_assessment(
        assessment, getattr(source, "text_content", ""), effective_relevance=relevance)
    if not resolved_final_decision and (status != "OFFICER_VERIFIED" or state.get("information_review_stale")):
        descriptions = {
            "POTENTIAL_VIOLATION_REVIEW_REQUIRED": "Potential violation: verify the evidence, type, actors and incident location",
            "UNSUPPORTED_SAVED_SIGNAL": "Saved violation signal lacks usable source evidence or a recognized type",
            "SIGNAL_RELEVANCE_CONFLICT": "Potential violation conflicts with the saved relevance decision",
            "CATEGORY_UNDETERMINED": "Relevant information has no supported intelligence category",
            "SCREENING_DATA_UNAVAILABLE": "Saved violation screening data is incomplete or unreadable",
        }
        for code in projection["review_reasons"]:
            add(code, descriptions[code])
    return reasons
