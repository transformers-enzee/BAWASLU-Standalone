"""Read-only internal routing eligibility; never publishes or dispatches evidence.

Identity is campaign + result. Consumers must use the latest decision snapshot
and recompute completeness from current effective, authorized case data.
"""
from .inbox_gate_integrity import audit_payload, officer_decision_is_current


def evaluate_eligibility(campaign_id, result_id, decision, *, current=False,
                         operational_complete=False, qa_only=False):
    decision = decision if isinstance(decision, dict) else {}
    relevance = decision.get("election_relevance")
    violation = decision.get("violation_assessment")
    reputation = bool(current and relevance == "RELEVANT"
                      and violation in ("NON_VIOLATION", "POTENTIAL_VIOLATION"))
    operations = bool(reputation and violation == "POTENTIAL_VIOLATION"
                      and operational_complete)
    if not decision:
        reason = "NOT_REVIEWED"
    elif not current:
        reason = "STALE_DECISION"
    elif relevance == "NOT_RELEVANT":
        reason = "NOT_RELEVANT"
    elif not reputation:
        reason = "PENDING_DECISION"
    elif violation == "POTENTIAL_VIOLATION" and not operations:
        reason = "OPERATIONAL_INFORMATION_INCOMPLETE"
    else:
        reason = "ELIGIBLE"
    # Campaign 9 is reserved for controlled QA. Never rely solely on a caller
    # supplying the QA flag.
    simulation = bool(qa_only or str(campaign_id) == "9")
    return {
        "case_key": f"{campaign_id}:{result_id}",
        "campaign_id": str(campaign_id), "result_id": str(result_id),
        "reason": reason, "qa_simulation": simulation,
        "eligibility": {"electoral_operations": operations, "reputation": reputation},
        "operational_eligibility": {
            "electoral_operations": operations and not simulation,
            "reputation": reputation and not simulation,
        },
        "automatic_publication": False,
        "dispatch_performed": False,
    }


def latest_snapshot_eligibility(campaign, source, event, *, operational_complete=False):
    payload = audit_payload(event)
    result = evaluate_eligibility(
        campaign.id, source.id, payload.get("decision"),
        current=bool(event and officer_decision_is_current(payload, source)),
        operational_complete=operational_complete,
        qa_only=bool(payload.get("qa_audit_only")),
    )
    result["decision_revision"] = event.id if event else 0
    return result



def _structured(value, expected_type):
    import json
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return expected_type()
    return value if isinstance(value, expected_type) else expected_type()


def _present(value):
    return isinstance(value, str) and bool(value.strip()) and value.strip().lower() not in (
        "unknown", "unavailable", "not available", "n/a", "none", "null", "-", "—",
    )


def operational_completeness(fields):
    """Require explicit effective country, province and a named party with role/type."""
    fields = fields if isinstance(fields, dict) else {}

    def effective(key):
        field = fields.get(key)
        if not isinstance(field, dict) or field.get("mode") == "UNAVAILABLE":
            return None
        return field.get("effective")

    jurisdiction = _structured(effective("incident_jurisdiction"), dict)
    country = _present(jurisdiction.get("country"))
    province = _present(jurisdiction.get("province"))
    party = False
    for key in ("candidate_names", "political_parties", "organizations"):
        for row in _structured(effective(key), list):
            if isinstance(row, dict) and _present(row.get("name") or row.get("label")) and _present(row.get("role") or row.get("type")):
                party = True
    return {
        "country": country, "province": province, "involved_party": party,
        "complete": country and province and party,
    }


def resolve_operational_completeness(db, campaign, source):
    """Use existing persisted QA effective fields, never unsaved frontend state.

    Ordinary campaigns currently have no supported full-field persistence.
    Fail closed rather than substituting campaign geography or AI guesses.
    """
    from .inbox_gate_real_qa_v1867 import is_qa_campaign
    if not is_qa_campaign(campaign):
        return {"resolved": False, "basis": "OPERATIONAL_FIELD_STORAGE_NOT_AVAILABLE",
                **operational_completeness({})}
    from .inbox_human_corrections import _latest_assessment
    from .inbox_human_full_review_v1868 import full_projection
    assessment = _latest_assessment(db, campaign.id, source.id)
    if assessment is None:
        return {"resolved": False, "basis": "ASSESSMENT_NOT_AVAILABLE",
                **operational_completeness({})}
    projection = full_projection(db, campaign.id, source.id, assessment, source)
    if projection.get("history_truncated"):
        return {"resolved": False, "basis": "FIELD_HISTORY_TRUNCATED",
                **operational_completeness({})}
    return {"resolved": True, "basis": "QA_EFFECTIVE_FIELDS",
            **operational_completeness(projection.get("fields"))}
