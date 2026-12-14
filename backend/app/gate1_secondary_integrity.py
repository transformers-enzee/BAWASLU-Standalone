"""Pure maker-checker safeguards for the existing audit-only Gate 1 workflow."""


def independent_reviewer(history, sensitive_fields, reviewer_id):
    """Exclude the latest batch author and all current sensitive contributors.

    History is newest first. Missing actor identity fails closed for any
    applicable batch; stale rows cannot grant or remove authorization.
    """
    reviewer = str(reviewer_id or "").strip()
    if not reviewer or not history or history[0].get("stale"):
        return False
    for index, row in enumerate(history):
        if row.get("stale"):
            continue
        sensitive = any(isinstance(patch, dict) and patch.get("field") in sensitive_fields
                        for patch in row.get("fields", []))
        if index == 0 or sensitive:
            maker = str(row.get("actor_id") or "").strip()
            if not maker or maker == reviewer:
                return False
    return True


def validated_secondary_state(state, history, sensitive_fields):
    """Keep valid decisions; invalidate legacy decisions by a conflicted maker."""
    if state.get("status") in ("APPROVED", "REJECTED") and not independent_reviewer(
            history, sensitive_fields, state.get("reviewer_id")):
        return {"status": "PENDING", "reviewer_id": None, "reason": None,
                "integrity_reason": "INDEPENDENT_REVIEW_REQUIRED"}
    return state
