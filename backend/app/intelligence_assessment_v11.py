"""Read-only V1.1 projection of persisted social intelligence assessments.

A classification and a potential violation are distinct from a formal finding.
This compatibility layer deliberately uses existing EvidenceAssessment fields;
no new database columns, paid calls, authorizations or publication writes.
"""
from __future__ import annotations

import json

CONTRACT = "BAWASLU_INTELLIGENCE_V1_1"
OPERATIONS = "ELECTORAL_OPERATIONS"
REPUTATION = "BAWASLU_REPUTATION"
OPERATIONS_TOPICS = frozenset((
    "Public Information", "Voter Registration", "Electoral Operations",
    "Campaign Rules", "Public Concern",
))
SIGNAL_TYPES = frozenset(("POTENTIAL_VIOLATION", "REPORTED_INCIDENT"))
RELEVANT = frozenset(("RELEVANT", "HIGHLY_RELEVANT"))
PRELIMINARY_MODELS = frozenset(("PRISM_PENDING_OPENAI", "PRISM_OPENAI_TOPIC_CLASSIFIER"))


def _array(raw):
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return None
        return value if isinstance(value, list) else None
    return None


def project_assessment(assessment, source_text, *, effective_relevance=None):
    """Classify saved annotations, never infer a candidate or location.

    A malformed or unsupported saved signal is a QA exception, not proof of
    misconduct and not a clean negative. A verified source quotation proves
    only that the source contains the words; not that the allegation is true.
    """
    relevance = str(effective_relevance or getattr(assessment, "relevance_label", "")
                    or "UNASSESSED").upper()
    model = str(getattr(assessment, "model_version", "") or "").upper()
    if assessment is None or model in PRELIMINARY_MODELS:
        relevance = "UNASSESSED"
    topics = _array(getattr(assessment, "topic_labels_json", None))
    raw_signals = _array(getattr(assessment, "potential_issue_signals_json", None))
    categories = []
    safe_signals = []
    invalid = False
    source = str(source_text or "").casefold()
    if raw_signals is not None:
        for item in raw_signals:
            if not isinstance(item, dict):
                invalid = True
                continue
            quote = item.get("evidence_quote")
            category_id = item.get("category_id")
            kind = item.get("signal_type")
            if (kind not in SIGNAL_TYPES or type(category_id) is not int
                    or category_id <= 0 or not isinstance(quote, str)
                    or len(quote.strip()) < 12 or quote.strip().casefold() not in source):
                invalid = True
                continue
            safe_signals.append({
                "category_id": category_id,
                "signal_type": kind,
                "time_context": item.get("time_context") if item.get("time_context") in
                    ("CURRENT", "HISTORICAL", "UNKNOWN") else "UNKNOWN",
            })
    if topics is not None and relevance in RELEVANT:
        if any(isinstance(t, str) and t in OPERATIONS_TOPICS for t in topics):
            categories.append(OPERATIONS)
        if "BAWASLU Reputation" in topics:
            categories.append(REPUTATION)
    if safe_signals and OPERATIONS not in categories:
        categories.insert(0, OPERATIONS)

    if safe_signals:
        screening = "POTENTIAL_VIOLATION"
    elif (invalid or raw_signals is None or relevance not in RELEVANT):
        screening = "UNDETERMINED"
    elif OPERATIONS in categories:
        screening = "NO_POTENTIAL_VIOLATION_IDENTIFIED"
    elif REPUTATION in categories:
        screening = "NOT_APPLICABLE"
    else:
        screening = "UNDETERMINED"

    review_reasons = []
    if safe_signals:
        review_reasons.append("POTENTIAL_VIOLATION_REVIEW_REQUIRED")
    if invalid:
        review_reasons.append("UNSUPPORTED_SAVED_SIGNAL")
    if safe_signals and relevance not in RELEVANT:
        review_reasons.append("SIGNAL_RELEVANCE_CONFLICT")
    if assessment is not None and relevance in RELEVANT and topics is not None and not categories:
        review_reasons.append("CATEGORY_UNDETERMINED")
    if assessment is not None and relevance in RELEVANT and raw_signals is None and topics is not None:
        review_reasons.append("SCREENING_DATA_UNAVAILABLE")

    return {
        "contract": CONTRACT,
        "categories": categories,
        "classification_status": "CLASSIFIED" if categories else (
            "EXCLUDED" if relevance == "IRRELEVANT" and not invalid else "UNDETERMINED"),
        "relevance": relevance,
        "violation_screening": screening,
        "potential_violation_signals": safe_signals,
        "requires_human_review": bool(review_reasons),
        "review_reasons": review_reasons,
        "legal_violation_confirmed": False,
        "publication_authorized": False,
        "assessment_version": getattr(assessment, "assessment_version", None),
    }
