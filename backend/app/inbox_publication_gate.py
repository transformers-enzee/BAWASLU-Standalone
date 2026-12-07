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
