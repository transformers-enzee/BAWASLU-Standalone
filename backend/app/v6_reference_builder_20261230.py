"""Build one complete proposed reference from the corrected rules.

The reference a reviewer reads is assembled here rather than typed out case by case, so every
proposal carries the rule and the evidence that produced it:

* the twelve criteria and the overall outcome come from :mod:`v6_criteria_20261230`, which reads
  the post's jurisdiction first and then tests each criterion's subject and relation;
* candidate roles come from :mod:`v6_reference_rules_20261230`, merged across every mention of
  the same person so an alias carries the role the post gives it;
* the relevance *categories* come from the derived label, not from the authored overlay: a ``BOTH``
  outcome ships with both categories, ``ELECTORAL`` and ``BAWASLU`` with their own, and
  ``IRRELEVANT``/``UNDETERMINED`` with none, so a label and its categories cannot disagree;
* geography comes from the same module, with an institution name kept out of the jurisdiction
  list, a place inside an institution's own name kept as that name, and a historical office kept
  apart from an incident location;
* the review recommendation and the Phase 2 plan are constrained by the rules, not by the
  presence of a missing date.

Only the case-specific reading that no rule can decide - what the post is screening for, which
R03 category it supports, how the claim is attributed, which dates it carries and what stays
unknown - is supplied as an authored overlay, and it is marked as authored in the record.

``BAWASLU_V6_REFERENCE_BUILDER_20261230_1``.
"""
from . import assessment_relevance_20261230 as overall
from . import electoral_jurisdiction_20261230 as jurisdiction
from . import v6_criteria_20261230 as criteria
from . import v6_reference_rules_20261230 as rules

BUILDER_VERSION = "BAWASLU_V6_REFERENCE_BUILDER_20261230_1"
PROPOSED = "PROPOSED_AI_ASSISTED"

# The categories each derived label requires. The label is derived from the twelve criteria, so the
# categories are derived from the label; an authored overlay can no longer ship a BOTH outcome with
# one category or with none.
CATEGORIES_BY_LABEL = {
    overall.ELECTORAL: ("ELECTORAL_OPERATIONS",),
    overall.BAWASLU: ("BAWASLU_REPUTATION",),
    overall.BOTH: ("ELECTORAL_OPERATIONS", "BAWASLU_REPUTATION"),
    overall.IRRELEVANT: (),
    overall.UNDETERMINED: (),
}


def relevance_categories(label):
    """The category list the derived label requires, in a stable order."""
    return list(CATEGORIES_BY_LABEL.get(label, ()))

PROVENANCE = ("AI-assisted proposal rebuilt from the post text, the jurisdiction and the "
              "deterministic rules; no provider request was made")


def _block(proposed, *, excerpt=None, confidence="MEDIUM", note=None, kind="AUTHORED_PROPOSAL"):
    return {"status": PROPOSED, "proposed": proposed, "basis_excerpt": excerpt,
            "confidence": confidence, "note": note, "basis_kind": kind}


def _candidate_rows(text, people, registry_rows):
    rows = []
    for person in people or []:
        mentions = [mention for mention in person.get("mentions") or [] if mention]
        if not mentions:
            continue
        merged, seen = [], set()
        for mention in mentions:
            for item in rules.involvement(text, mention)["roles"]:
                key = (item["role"], item["quote"])
                if key not in seen:
                    seen.add(key)
                    merged.append(item)
        if not merged:
            continue
        order = {role: index for index, role in enumerate(rules.ROLE_ORDER)}
        merged.sort(key=lambda item: (order.get(item["role"], len(order)), item["quote"]))
        identity = rules.identity(person.get("identity_mention") or mentions[0], registry_rows)
        row = {
            "mention": person.get("display") or mentions[0],
            "observed_identities": mentions,
            "identity_status": identity["identity_status"],
            "candidate_id": identity.get("candidate_id"),
            "canonical_name": identity.get("canonical_name"),
            "method": identity["method"],
            "r01_status": identity["r01_status"],
            "involvement": merged[0]["role"],
            "roles": merged,
            "role_note": person.get("role_note") or _role_note(merged),
            "derived_by": BUILDER_VERSION,
        }
        if identity.get("possible_candidate_ids"):
            row["possible_candidate_ids"] = identity["possible_candidate_ids"]
        if identity.get("note"):
            row["identity_note"] = identity["note"]
        rows.append(row)
    return rows


def _role_note(roles):
    names = [item["role"] for item in roles]
    if rules.WITNESS_IN_INVESTIGATION in names:
        return ("named as a witness in a reported investigation; the post does not make this "
                "person a suspect or a perpetrator")
    if rules.BENEFICIARY_OF_DECISION in names:
        return ("named as the beneficiary of a decision; the post does not say this person made "
                "or carried out the decision")
    if rules.AFFECTED_INDIVIDUAL in names:
        return "named as affected by the conduct, not as the person who did it"
    if names == [rules.MENTIONED]:
        return "named in the post with no conduct attributed"
    return None


def build_reference(text, registry_rows, overlay, registry_criteria):
    """The complete proposed reference for one post."""
    overlay = overlay or {}
    proposals, jur = criteria.derive_all({"text": text}, registry_criteria,
                                         overlay.get("criteria"))
    overall = criteria.overall_relevance(proposals)
    places = rules.geography(text, registry_rows)
    screening = overlay.get("screening") or {"status": "NONE", "possible_types": [],
                                             "needs_context_types": [], "reason": ""}
    r03 = overlay.get("r03") or {"proposed": [], "rule": "no category proposed"}
    claim = overlay.get("claim") or {"speaker": None, "nature": "REPORT", "alleged_actor": None}
    dates = overlay.get("dates") or {"dates": [], "temporal_precision": "NONE"}
    unknowns = overlay.get("unknowns") or []
    categories = [row.get("code") for row in r03.get("proposed") or []]
    excerpts = overlay.get("excerpts") or {}

    review = rules.review_recommendation(
        screening_status=screening.get("status"), categories=categories,
        claim_nature=claim.get("nature"), unknowns=unknowns,
        data_integrity_conflict=bool(overlay.get("data_integrity_conflict")))
    plan = rules.phase2(screening_status=screening.get("status"), categories=categories,
                        unknowns=unknowns,
                        scope_authorized=bool(overlay.get("phase2_scope_authorized")))

    return {
        "status": PROPOSED,
        "provenance": PROVENANCE,
        "builder_version": BUILDER_VERSION,
        "jurisdiction": jur,
        "relevance": _block(
            {"label": overall["label"], "legacy_label": overall["legacy_label"],
             "categories": relevance_categories(overall["label"]),
             "criteria": {code: proposal["state"] for code, proposal in proposals.items()},
             "reason": overall["basis"], "derived_by": overall["version"],
             "counts": overall["counts"]},
            excerpt=None, confidence=overlay.get("relevance_confidence", "MEDIUM"),
            note=("the label and its categories are derived from the twelve criteria; an authored "
                  "overlay's categories are replaced by the derived ones"),
            kind="DERIVED_FROM_CRITERIA"),
        "geography": _block(places, confidence="MEDIUM",
                            note="roles are read from the clause around each mention",
                            kind="DERIVED_BY_RULE"),
        "province_regency": _block(rules.provincial_attribution(places),
                                   confidence="MEDIUM", kind="DERIVED_BY_RULE"),
        "candidate_identity": _block(_candidate_rows(text, overlay.get("people"), registry_rows),
                                     confidence="MEDIUM", kind="DERIVED_BY_RULE"),
        "screening": _block(screening, excerpt=excerpts.get("screening"),
                            confidence=overlay.get("screening_confidence", "MEDIUM")),
        "r03_categories": _block(r03, excerpt=excerpts.get("r03_categories"),
                                 confidence=overlay.get("r03_confidence", "MEDIUM")),
        "claim_attribution": _block(claim, excerpt=excerpts.get("claim_attribution"),
                                    confidence=overlay.get("claim_confidence", "MEDIUM")),
        "dates": _block(dates, excerpt=excerpts.get("dates"), confidence="MEDIUM"),
        "unknowns": _block(unknowns, confidence="MEDIUM"),
        "phase2": _block(plan, confidence="MEDIUM", kind="DERIVED_BY_RULE"),
        "human_review": _block(review, confidence="MEDIUM", kind="DERIVED_BY_RULE"),
    }


def consistency(reference, text=None):
    """Every internal disagreement this record could carry, listed rather than hidden."""
    issues = []
    relevance = (reference.get("relevance") or {}).get("proposed") or {}

    verdict = overall.check(relevance.get("label"), relevance.get("criteria") or {})
    if not verdict["consistent"]:
        issues.append({"issue": "OVERALL_RELEVANCE_INCONSISTENT",
                       "detail": verdict["reason"]})
    expected = relevance_categories(verdict["expected"]["label"])
    stated = list(relevance.get("categories") or [])
    if sorted(stated) != sorted(expected):
        issues.append({"issue": "RELEVANCE_CATEGORIES_INCONSISTENT",
                       "detail": "the categories %s do not match the derived label %s, which "
                                 "requires %s" % (stated or "[]", verdict["expected"]["label"],
                                                  expected or "[]")})
    candidates = (reference.get("candidate_identity") or {}).get("proposed") or []
    for row in candidates:
        if row.get("identity_status") == "MATCHED" and not row.get("candidate_id"):
            issues.append({"issue": "MATCHED_WITHOUT_REGISTRY_ID",
                           "detail": row.get("mention")})
        if row.get("identity_status") != "MATCHED" and not row.get("observed_identities"):
            issues.append({"issue": "UNRESOLVED_WITHOUT_OBSERVED_IDENTITY",
                           "detail": row.get("mention")})
        if row.get("involvement") == rules.ALLEGED_ACTOR and not row.get("roles"):
            issues.append({"issue": "ACTOR_WITHOUT_EVIDENCE", "detail": row.get("mention")})
    places = (reference.get("geography") or {}).get("proposed") or []
    for place in places:
        if place.get("role") == rules.INSTITUTION_NAME and place.get("mention") in {
                item.get("mention") for item in places
                if item.get("role") in (rules.ELECTION_LOCATION, rules.INCIDENT_LOCATION)}:
            issues.append({"issue": "INSTITUTION_TREATED_AS_LOCATION",
                           "detail": place.get("mention")})
    plan = (reference.get("phase2") or {}).get("proposed") or {}
    if plan.get("P203") == "PLANNED_NOT_EXECUTED" and not plan.get("provider_call_made") is False:
        issues.append({"issue": "PHASE2_PLAN_WITHOUT_CALL_GUARD", "detail": "P203"})
    review = (reference.get("human_review") or {}).get("proposed") or {}
    screening = (reference.get("screening") or {}).get("proposed") or {}
    if review.get("recommendation") == rules.HR03 and screening.get("status") != "POSSIBLE":
        issues.append({"issue": "HR03_WITHOUT_AUTHORIZED_MATTER",
                       "detail": screening.get("status")})
    return issues


__all__ = ["BUILDER_VERSION", "PROPOSED", "PROVENANCE", "CATEGORIES_BY_LABEL",
           "relevance_categories", "build_reference", "consistency"]
