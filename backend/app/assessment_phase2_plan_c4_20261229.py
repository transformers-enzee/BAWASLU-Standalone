"""Conditional Phase 2 decision planning for one unified C4 assessment. Offline only.

The framework specifies one primary AI layer with mandatory Phase 1 and *conditional,
targeted* Phase 2, for four named reasons:

* **P201 Relevance Resolution** - a relevance criterion the answer could not decide.
* **P202 Contextual Resolution** - a place, the event anchor or another contextual field.
* **P203 Detailed Violation Assessment** - a shortlisted violation type.
* **P204 Evidence & Reference Verification** - the evidence a claim rests on.

There is no second independent AI verifier: every trigger here plans a targeted, field-level
continuation of the same assessment, and nothing plans a second full pass.

The planner answers the five questions the milestone requires, per trigger, from the record's
own fields and from nothing else:

1. *What remains unresolved* - the exact field paths.
2. *Whether it is material* - only a gap that changes the record is material.
3. *Whether additional relevant evidence exists* - a place the post itself pins down, a
   criterion the post's own excerpt speaks to, a shortlisted type with a registry reference.
   A fact the post simply does not contain is not evidence.
4. *Whether the follow-up is within authorized scope* - a non-electoral post is out of scope,
   and no trigger ever asks for a legal conclusion.
5. *Whether a backend registry lookup suffices* - R03 detailed criteria do; a place the post
   does not pin down does not.

Statuses are three, and they are not the same decision:

* ``ELIGIBLE`` - a targeted continuation is justified and in scope. It is **not executed**
  here, and this module never sends a request.
* ``DEFERRED`` - a continuation is justified but blocked: no additional evidence, a registry
  that cannot decide the claim, a human decision the framework reserves to an officer, or a
  claim held for Human Review.
* ``SKIPPED`` - nothing to continue, or continuing would only repeat Phase 1.

The last rule is the important one: "do not repeat Phase 1 simply because information is
absent". A missing fact with no additional evidence stays unresolved and is recorded as such.

``C4_PHASE2_PLAN_20261229_1``.
"""

from .assessment_methodology_20261207 import VIOLATIONS

PLAN_VERSION = "C4_PHASE2_PLAN_20261229_1"
FRAMEWORK = "BAWASLU-AIA-FRAMEWORK-20261221"

SKIPPED = "SKIPPED"
DEFERRED = "DEFERRED"
ELIGIBLE = "ELIGIBLE"
STATUSES = (SKIPPED, DEFERRED, ELIGIBLE)

TRIGGERS = {
    "P201": "Relevance Resolution",
    "P202": "Contextual Resolution",
    "P203": "Detailed Violation Assessment",
    "P204": "Evidence & Reference Verification",
}

MATERIAL_LOCATION_ROLES = ("INCIDENT_LOCATION", "INSTITUTIONAL_JURISDICTION")


def _trigger(code, status, reason_code, reason, *, fields=(), material=False,
             additional_evidence=False, registry_lookup_sufficient=False,
             within_authorized_scope=True, provider_calls_required=False, extra=None):
    if status not in STATUSES:
        raise ValueError("Unknown Phase 2 status: %r" % (status,))
    row = {"code": code, "name": TRIGGERS[code], "status": status,
           "reason_code": reason_code, "reason": reason,
           "fields": [field for field in fields if field],
           "material": bool(material),
           "additional_evidence": bool(additional_evidence),
           "registry_lookup_sufficient": bool(registry_lookup_sufficient),
           "within_authorized_scope": bool(within_authorized_scope),
           "provider_calls_required": bool(provider_calls_required),
           "execution_allowed": False}
    if extra:
        row.update(extra)
    return row


def _unresolved_places(geography):
    return [row for row in geography.get("locations") or [] if not row.get("province_code")]


def _out_of_scope(code, fields, in_scope, held):
    """A non-electoral post is not re-read - unless the record contradicts itself."""
    if held:
        return _trigger(code, DEFERRED, "HELD_FOR_HUMAN_REVIEW",
                        "the post is classified non-electoral while a violation type is "
                        "shortlisted; the conflict is resolved before any continuation",
                        fields=fields, material=True)
    return _trigger(code, SKIPPED, "OUT_OF_ELECTORAL_SCOPE",
                    "a non-electoral post is not re-read", fields=fields,
                    within_authorized_scope=False)


def relevance_trigger(relevance, in_scope, held=False):
    """P201: a criterion the answer could not decide, and whether the post speaks to it."""
    undecided = [{"code": code, "quote": row.get("quote")}
                 for code, row in relevance["criteria"].items()
                 if row["state"] == "UNDETERMINED"]
    if held:
        return _out_of_scope("P201", ["relevance.relevance"], in_scope, held)
    if not undecided:
        return _trigger("P201", SKIPPED, "NO_UNDECIDED_CRITERION",
                        "every criterion is decided", within_authorized_scope=in_scope)
    fields = ["relevance.criteria.%s" % row["code"] for row in undecided]
    if not in_scope:
        return _out_of_scope("P201", fields, in_scope, held)
    with_text = [row for row in undecided if row.get("quote")]
    if with_text:
        return _trigger("P201", ELIGIBLE, "TARGETED_CRITERION_RESOLUTION",
                        "the post carries the excerpt for %s; a targeted field-level read "
                        "can decide it" % ", ".join(row["code"] for row in with_text),
                        fields=fields, material=True, additional_evidence=True,
                        provider_calls_required=True,
                        extra={"targeted_criteria": [row["code"] for row in with_text]})
    return _trigger("P201", SKIPPED, "ABSENT_NO_ADDITIONAL_EVIDENCE",
                    "no criterion excerpt exists, so the post does not contain the fact; "
                    "re-asking would only repeat Phase 1", fields=fields, material=True)


def context_trigger(event, geography, screening, in_scope, held=False):
    """P202: an unresolved place or anchor, and whether the post can settle it."""
    places = _unresolved_places(geography)
    anchor_unresolved = event.get("anchor_status") == "UNRESOLVED"
    possible = bool(screening.get("possible_types"))
    anchored_without_date = (event.get("anchor_status") == "ANCHORED" and possible
                             and not any(str(row.get("kind")) == "INCIDENT_DATE"
                                         for row in event.get("dates") or []))
    fields = []
    if places:
        fields.append("geography.unknown_locations")
    if anchor_unresolved:
        fields.append("event.anchor_status")
    if anchored_without_date:
        fields.append("event.dates")
    if not fields:
        return _trigger("P202", SKIPPED, "NO_CONTEXT_GAP",
                        "no contextual field is unresolved", within_authorized_scope=in_scope)
    if not in_scope:
        return _out_of_scope("P202", fields, in_scope, held)

    post_provinces = geography.get("post_provinces") or []
    hinted = [row for row in places if row.get("registry_hint")]
    eligible = bool(places and len(post_provinces) > 1)
    deferred_reasons = []
    if hinted:
        deferred_reasons.append({
            "code": "REGISTRY_INSUFFICIENT_AND_SOURCE_CLAIM_UNSUPPORTED",
            "detail": "; ".join(row["registry_hint"]["note"] for row in hinted)})
    if places and len(post_provinces) <= 1 and not hinted:
        deferred_reasons.append({"code": "NO_ADDITIONAL_EVIDENCE",
                                 "detail": "the post does not pin the mention to a province"})
    if anchor_unresolved:
        deferred_reasons.append({"code": "REPEATING_PHASE1_NOT_PERMITTED",
                                 "detail": "the answer's anchor was rejected; a second pass "
                                           "would repeat Phase 1"})
    if anchored_without_date:
        deferred_reasons.append({"code": "NO_ADDITIONAL_EVIDENCE",
                                 "detail": "the post carries no incident date"})
    if eligible:
        return _trigger("P202", ELIGIBLE, "TARGETED_GEOGRAPHY_DISAMBIGUATION",
                        "the post names %d provinces, so a targeted field-level question can "
                        "attribute the unresolved mention" % len(post_provinces),
                        fields=fields, material=True, additional_evidence=True,
                        provider_calls_required=True,
                        extra={"deferred_findings": deferred_reasons})
    return _trigger("P202", DEFERRED, deferred_reasons[0]["code"],
                    "; ".join(row["detail"] for row in deferred_reasons),
                    fields=fields, material=bool(
                        any(str(row.get("role") or "").upper() in MATERIAL_LOCATION_ROLES
                            for row in places) or anchor_unresolved),
                    extra={"deferred_findings": deferred_reasons})


def violation_trigger(screening, in_scope, held=False):
    """P203: shortlisted types are eligible; uncharacterised conduct is deferred."""
    possible = list(screening.get("possible_types") or [])
    needs_context = list(screening.get("needs_context_types") or [])
    unknown = [code for code in possible + needs_context if code not in VIOLATIONS]
    if unknown:
        raise ValueError("P203 cannot introduce a category outside R03: %s"
                         % ", ".join(sorted(set(unknown))))
    if not possible and not needs_context:
        return _trigger("P203", SKIPPED, "NO_SHORTLISTED_TYPE",
                        "no violation type is shortlisted or uncharacterised",
                        within_authorized_scope=in_scope)
    fields = ["screening.types.%s" % code for code in possible + needs_context]
    if not in_scope:
        return _out_of_scope("P203", fields, in_scope, held)
    if possible:
        return _trigger("P203", ELIGIBLE, "SHORTLISTED_TYPE_DETAILED_REVIEW",
                        "%s screened as possible with a source excerpt; the R03 registry "
                        "carries the detailed criteria" % ", ".join(possible),
                        fields=fields, material=True, additional_evidence=True,
                        registry_lookup_sufficient=True, provider_calls_required=True,
                        extra={"targeted_types": possible,
                               "deferred_types": needs_context})
    return _trigger("P203", DEFERRED, "NEEDS_ADDITIONAL_EVIDENCE",
                    "%s could not be characterised from the post, and no registry lookup "
                    "establishes conduct" % ", ".join(needs_context),
                    fields=fields, material=True,
                    extra={"deferred_types": needs_context})


def evidence_trigger(review, screening, candidates, event, in_scope, held=False):
    """P204: verification of the evidence a claim rests on, or a hold for a human decision."""
    codes = [row["code"] for row in review.get("reasons") or []]
    unsupported = bool(event.get("rejected_unsupported"))
    finding = (event.get("claim_status") or {}).get("status") == "REPORTED_FINDING"
    identity = candidates.get("status") in ("AMBIGUOUS", "INFERRED", "UNIDENTIFIED")
    fields = []
    if "HR01" in codes:
        fields.append("review.reasons.HR01")
    if unsupported:
        fields.append("context.rejected_unsupported")
    if finding and screening.get("possible_types"):
        fields.append("event.claim_status")
    if identity:
        fields.append("candidates.status")
    if not fields:
        return _trigger("P204", SKIPPED, "NO_EVIDENCE_GAP",
                        "no claim rests on unverified or conflicting evidence",
                        within_authorized_scope=in_scope)
    if not in_scope:
        return _out_of_scope("P204", fields, in_scope, held)
    if "HR01" in codes or unsupported:
        return _trigger("P204", DEFERRED,
                        "HELD_FOR_HUMAN_REVIEW" if "HR01" in codes else "UNSUPPORTED_CLAIM_HELD",
                        "a material conflict or unsupported record is held for the officer "
                        "who must resolve it", fields=fields, material=True)
    if finding and screening.get("possible_types"):
        return _trigger("P204", ELIGIBLE, "REPORTED_FINDING_VERIFICATION",
                        "the post reports an institutional finding; the reference for the "
                        "shortlisted type can be checked against it",
                        fields=fields, material=True, additional_evidence=True,
                        registry_lookup_sufficient=True, provider_calls_required=True,
                        extra={"targeted_types": list(screening["possible_types"])})
    return _trigger("P204", DEFERRED, "AUTHORIZED_DECISION_REQUIRED",
                    "identity is unresolved and only an authorized officer can decide it",
                    fields=fields, material=True)


def plan(relevance, event, geography, screening, candidates, missing, review):
    """The Phase 2 decision for one record. Never executes anything.

    The overall status is the strongest trigger status: any ELIGIBLE makes the plan eligible,
    otherwise any DEFERRED makes it deferred, otherwise it is skipped. ``execution_allowed``
    stays false on every plan and ``provider_calls_executed`` is always zero.
    """
    in_scope = relevance.get("label") in ("RELEVANT", "UNDETERMINED")
    # A post classified non-electoral that still shortlisted a type is a contradiction the
    # framework holds for a human, not a reason to continue automatically.
    held = not in_scope and bool(screening.get("possible_types"))
    triggers = [
        relevance_trigger(relevance, in_scope, held),
        context_trigger(event, geography, screening, in_scope, held),
        violation_trigger(screening, in_scope, held),
        evidence_trigger(review, screening, candidates, event, in_scope, held),
    ]
    statuses = [row["status"] for row in triggers]
    status = (ELIGIBLE if ELIGIBLE in statuses else
              DEFERRED if DEFERRED in statuses else SKIPPED)
    targeted = []
    for row in triggers:
        for field in row["fields"]:
            if row["status"] == ELIGIBLE and field not in targeted:
                targeted.append(field)
    return {
        "version": PLAN_VERSION,
        "framework": FRAMEWORK,
        "mode": "TARGETED_FIELD_LEVEL_CONTINUATION",
        "status": status,
        "triggers": triggers,
        "eligible": [row["code"] for row in triggers if row["status"] == ELIGIBLE],
        "deferred": [row["code"] for row in triggers if row["status"] == DEFERRED],
        "skipped": [row["code"] for row in triggers if row["status"] == SKIPPED],
        "target_fields": targeted,
        "execution_allowed": False,
        "provider_calls_executed": 0,
        "phase1_repeat": False,
        "second_ai_verifier": False,
        "authorized_scope": {
            "basis": "electoral relevance" if in_scope else "out of electoral scope",
            "in_scope": in_scope,
            "legal_conclusion_requested": False,
            "paid_provider_request_authorized": False,
        },
        "rule": "a missing fact with no additional evidence stays unresolved; a targeted "
                "continuation never repeats Phase 1 and never asks for a legal conclusion",
    }


def validate_plan(block):
    """Refuse a plan that claims execution or repeats Phase 1."""
    if block.get("version") != PLAN_VERSION:
        raise ValueError("Phase 2 plan version missing")
    if block.get("status") not in STATUSES:
        raise ValueError("Invalid Phase 2 plan status")
    if [row["code"] for row in block.get("triggers") or []] != list(TRIGGERS):
        raise ValueError("Every Phase 2 trigger must be planned once, in order")
    if block.get("execution_allowed") or block.get("provider_calls_executed"):
        raise ValueError("The Phase 2 planner never executes anything")
    if block.get("phase1_repeat") or block.get("second_ai_verifier"):
        raise ValueError("Phase 2 is a targeted continuation, not a second assessment")
    for row in block["triggers"]:
        if row["status"] not in STATUSES:
            raise ValueError("Invalid trigger status at %s" % row["code"])
        if row["execution_allowed"]:
            raise ValueError("A trigger may not allow execution")
        if row["status"] == ELIGIBLE and not row["fields"]:
            raise ValueError("An eligible trigger must name its target field")
        for field in ("targeted_types", "deferred_types"):
            for code in row.get(field) or ():
                if code not in VIOLATIONS:
                    raise ValueError(
                        "Phase 2 cannot introduce a category outside R03: %s" % code)
    if block["status"] == ELIGIBLE and not block.get("target_fields"):
        raise ValueError("An eligible plan must name the fields it would continue")
    return True
