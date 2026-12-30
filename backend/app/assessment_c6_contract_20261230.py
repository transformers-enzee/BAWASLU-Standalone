"""C6 shared architecture: the Phase 1 -> Phase 2 interface, the delta contract and vocabularies.

C5 ended with one unified Phase 1 record whose ``phase2`` block is a *plan*: it names what a
targeted continuation could resolve and refuses to execute anything. C6 keeps that record as
the canonical validated Phase 1 output and adds the missing half - an executable Phase 2 that
consumes the record, and one consolidation step that produces the final assessment.

This module is the single place both halves agree on. It defines, once:

* **The Phase 1 -> Phase 2 interface** (``C6_PHASE1_TO_PHASE2_20261230_1``). :func:`phase1_view`
  reads a validated C5 record and returns only the fields Phase 2 may consume, each under a
  versioned key, plus a content digest. Phase 2 never reads the C5 record's internals directly,
  so a later Phase 1 change is a versioned interface change rather than a silent break. The
  interface is backward compatible: it reads a C5 record unchanged and refuses a technical
  failure, a record whose C5 sections were never assessed, and a plan that claims execution.
* **The field-level delta contract** (``C6_PHASE2_DELTA_20261230_1``). Every Phase 2 answer is a
  list of ``{field, value, evidence_quote, justification, confidence}`` corrections to named
  Phase 1 fields, or an explicit unresolved statement. A delta may never introduce a field
  Phase 1 did not carry, and it may never name a field its trigger does not own.
* **The final consolidated output** (``C6_CONSOLIDATED_ASSESSMENT_20261230_1``). The original
  Phase 1 record is preserved whole; the corrections are listed beside it, never in place of it.
* **Shared identifiers.** R01-R06 are the six registries, each read at its own state (R01 and
  R02 are populated from the candidate and geography snapshots, R03 is the draft violation
  taxonomy, R04 the legal/regulatory registry, R05 the platform-policy registry and R06 the
  election calendar). Evidence, confidence, authorization and diagnostics use one vocabulary
  here so a Phase 1 block and a Phase 2 delta cannot describe the same fact differently.

What this module does **not** do: it makes no provider request, reads no post into a report,
never confirms or freezes a reference, never refers anything to Human Review, and never states a
legal conclusion. ``violation_established`` and ``publication_allowed`` stay false everywhere.

``C6_CONTRACT_20261230_1``.
"""
import hashlib
import json
from pathlib import Path

from .assessment_c5_actors_20261229 import ACTOR_VERSION
from .assessment_c5_violations_20261229 import CLAIM_VERSION
from .assessment_methodology_20261207 import BR, ER, VIOLATIONS

CONTRACT = "C6_ASSESSMENT_20261230_1"
INTERFACE_VERSION = "C6_PHASE1_TO_PHASE2_20261230_1"
DELTA_CONTRACT = "C6_PHASE2_DELTA_20261230_1"
CONSOLIDATED_CONTRACT = "C6_CONSOLIDATED_ASSESSMENT_20261230_1"
PROMPT_VERSION = "C6_PHASE2_PROMPT_20261230_1"
EXECUTION_VERSION = "C6_PHASE2_EXECUTION_20261230_1"
CONSOLIDATION_VERSION = "C6_FINAL_CONSOLIDATION_20261230_1"

SEED = Path(__file__).resolve().parent / "assessment_reference_seed_20261207.json"

# The six registries, exactly as the draft bundle names them. R01 and R02 are populated from the
# officer-approved candidate and geography snapshots rather than from this seed file.
REGISTRIES = {
    "R01": "Candidate Registry",
    "R02": "Geographic Registry",
    "R03": "Violation Registry",
    "R04": "Legal & Regulatory Registry",
    "R05": "Social Media Policy Registry",
    "R06": "Election Registry",
}
REGISTRY_IDS = tuple(REGISTRIES)

TRIGGERS = {
    "P201": "Relevance Resolution",
    "P202": "Contextual Resolution",
    "P203": "Detailed Violation Assessment",
    "P204": "Evidence & Reference Verification",
}
TRIGGER_ORDER = tuple(TRIGGERS)

# Which Phase 1 fields each trigger may correct. ``<code>`` and ``<mention>`` are placeholders,
# never literal field names: :func:`field_owned` reads the shape.
TRIGGER_FIELDS = {
    "P201": ("relevance.criteria.<code>.state",),
    "P202": ("candidates.<mention>.identity", "candidates.<mention>.involvement",
             "geography.<mention>.role", "event.anchor", "event.dates"),
    "P203": ("screening.types.<code>",),
    "P204": ("reference.<id>.status",),
}

# Shared vocabularies. A value outside these is rejected, never coerced.
YES, NO, UNDETERMINED = "YES", "NO", "UNDETERMINED"
CRITERION_STATES = (YES, NO, UNDETERMINED)

HIGH, MEDIUM, LOW, NOT_APPLICABLE = "HIGH", "MEDIUM", "LOW", "NOT_APPLICABLE"
CONFIDENCE = (HIGH, MEDIUM, LOW, NOT_APPLICABLE)

POSSIBLE, NEEDS_CONTEXT, NONE = "POSSIBLE", "NEEDS_CONTEXT", "NONE"
SCREENING_STATES = (POSSIBLE, NEEDS_CONTEXT, NONE)

VERIFIED, UNRESOLVED, NOT_FOUND = "VERIFIED", "UNRESOLVED", "NOT_FOUND"
REFERENCE_STATES = (VERIFIED, UNRESOLVED, NOT_FOUND)

# The seven C5 involvement roles plus the two the corrected V6 rules added. A witness is not an
# alleged actor and a beneficiary is not a decision-maker, so both need their own name.
ROLES = ("ALLEGED_ACTOR", "SUBJECT_OF_ALLEGATION", "BENEFICIARY_OF_DECISION",
         "AFFECTED_INDIVIDUAL", "WITNESS_IN_INVESTIGATION", "ACTIVITY_PARTICIPANT",
         "SUBJECT_OF_DISCUSSION", "SUBJECT_OF_CRITICISM", "MENTIONED")

# The C4 geographic roles, the V6 proposal-rule refinements, and the C7 additions. Adding a value
# can never change a value already accepted, so the earlier contracts stay readable.
#
# HEARING_VENUE is C7's correction: a proceeding held at a place is where the proceeding happened,
# never where the alleged conduct happened. Without it a court venue is read as an incident
# location, and the venue's city is then taken as the electoral attribution.
#
# INSTITUTION_NAME and PUBLISHER_LOCATION are the names the V6 rules already emit; the contract
# carried ``PUBLISHER`` only, so a V6-shaped correction was rejected as an invalid role.
GEOGRAPHY_ROLES = ("INCIDENT_LOCATION", "AFFECTED_LOCATION", "ACTIVITY_LOCATION",
                   "INSTITUTIONAL_JURISDICTION", "MENTION_ONLY", "PUBLISHER",
                   "ELECTION_LOCATION", "HISTORICAL_OFFICE", "HEARING_VENUE",
                   "INSTITUTION_NAME", "PUBLISHER_LOCATION")

# Execution statuses, most specific first in ``STATUS_PRECEDENCE``.
EXECUTED = "EXECUTED"
EXECUTED_DETERMINISTIC = "EXECUTED_DETERMINISTIC"
PARTIAL = "PARTIAL"
NO_USEFUL_EVIDENCE = "NO_USEFUL_EVIDENCE"
REJECTED_UNSUPPORTED = "REJECTED_UNSUPPORTED"
NO_UNCERTAINTY = "NO_UNCERTAINTY"
NOT_AUTHORIZED = "NOT_AUTHORIZED"
UNAVAILABLE = "UNAVAILABLE"
BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
TECHNICAL_ERROR = "TECHNICAL_ERROR"
SKIPPED = "SKIPPED"
DEFERRED = "DEFERRED"
STATUSES = (EXECUTED, EXECUTED_DETERMINISTIC, PARTIAL, NO_USEFUL_EVIDENCE,
            REJECTED_UNSUPPORTED, NO_UNCERTAINTY, NOT_AUTHORIZED, UNAVAILABLE,
            BUDGET_EXHAUSTED, TECHNICAL_ERROR, SKIPPED, DEFERRED)
STATUS_PRECEDENCE = (TECHNICAL_ERROR, PARTIAL, EXECUTED, EXECUTED_DETERMINISTIC,
                     REJECTED_UNSUPPORTED, NO_USEFUL_EVIDENCE, NOT_AUTHORIZED, UNAVAILABLE,
                     BUDGET_EXHAUSTED, NO_UNCERTAINTY, DEFERRED, SKIPPED)

AUTHORIZATION_REQUIRED = "BAWASLU_AIA_PHASE2_TARGETED_EXECUTION_AUTHORIZATION"
P203_SCOPE_REQUIRED = "BAWASLU_AIA_PHASE2_DETAILED_VIOLATION_SCOPE_APPROVAL"

RULE = ("Phase 2 is a targeted, field-level continuation of the same assessment: it runs only "
        "when a material uncertainty has additional evidence and an authorization, it never "
        "repeats Phase 1, it never asks for a legal conclusion, and a correction without a "
        "verbatim source excerpt is rejected")


# --- registry access ---------------------------------------------------------------------------

def registry_bundle():
    """The draft registry bundle, at the state it holds. Nothing here is approved or active."""
    bundle = json.loads(SEED.read_text(encoding="utf-8"))
    if bundle.get("active") is not False:
        raise ValueError("unexpected registry state")
    return bundle


def registry_snapshot(bundle=None):
    """R01-R06 as identifiers and states, plus the records a delta may reference."""
    bundle = bundle or registry_bundle()
    registries = bundle.get("registries") or {}
    criteria = {row["id"]: {"label": row["label"], "definition": row["definition"]}
                for row in bundle.get("relevance") or []}
    violations = {row["id"]: {"label": row["label"], "definition": row["definition"],
                              "exclusion": row.get("exclusion", ""),
                              "status": row.get("status")}
                  for row in (registries.get("R03") or {}).get("records") or []}
    references = {}
    for code in ("R04", "R06"):
        references[code] = {row["id"]: {"label": row.get("label"),
                                        "definition": row.get("definition")}
                            for row in (registries.get(code) or {}).get("records") or []}
    return {
        "version": bundle.get("version"),
        "status": "DRAFT_NOT_APPROVED",
        "identifiers": dict(REGISTRIES),
        "states": {code: (registries.get(code) or {}).get("status") for code in REGISTRY_IDS},
        "criteria": criteria,
        "R03": {"version": bundle.get("version"), "status": "DRAFT_NOT_APPROVED",
                "codes": sorted(violations), "records": violations},
        "R04": {"version": bundle.get("version"), "status": "DRAFT_NOT_APPROVED",
                "codes": sorted(references["R04"]), "records": references["R04"]},
        "R06": {"version": bundle.get("version"), "status": "DRAFT_NOT_APPROVED",
                "codes": sorted(references["R06"]), "records": references["R06"]},
    }


def reference_record(registry, record_id, snapshot=None):
    """One approved reference record, or ``None`` when the registry does not carry it."""
    snapshot = snapshot or registry_snapshot()
    block = snapshot.get(registry) or {}
    return (block.get("records") or {}).get(record_id)


# --- the Phase 1 -> Phase 2 interface ----------------------------------------------------------

def _sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def digest(value):
    """A stable content digest of a JSON value, independent of key order."""
    return _sha(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str))


def phase1_view(record, snapshot=None):
    """The canonical validated Phase 1 output, reduced to what Phase 2 may consume.

    Only these keys are part of the interface. Everything else in the C5 record stays Phase 1's
    own business, so a Phase 2 implementation cannot depend on an internal field that may move.
    """
    if not isinstance(record, dict):
        raise ValueError("A validated Phase 1 record is required")
    if record.get("status") == "FAILED":
        raise ValueError("A technical failure is not a Phase 1 result Phase 2 may continue")
    if record.get("c5_status") not in ("ASSESSED_C5", "C4_COMPATIBILITY_ONLY"):
        raise ValueError("Phase 2 needs a validated Phase 1 record")
    plan = record.get("phase2") or {}
    if plan.get("execution_allowed") or plan.get("provider_calls_executed"):
        raise ValueError("The Phase 1 plan never executes anything")
    relevance = record.get("relevance") or {}
    criteria = relevance.get("criteria") or {}
    if set(criteria) != set(ER + BR):
        raise ValueError("Exactly twelve criterion results required")
    geography = record.get("geography") or {}
    screening = record.get("screening_merged") or record.get("screening") or {}
    candidates = record.get("candidates") or {}
    actors = record.get("actors") or {}
    event = record.get("event") or {}
    snapshot = snapshot or registry_snapshot()
    view = {
        "interface": INTERFACE_VERSION,
        "phase1_contract": record.get("contract"),
        "c5_status": record.get("c5_status"),
        "source": {"sha256": (record.get("source") or {}).get("sha256")
                   or _sha((record.get("source") or {}).get("text")),
                   "length": (record.get("source") or {}).get("length"),
                   "text": (record.get("source") or {}).get("text") or ""},
        "relevance": {
            "label": relevance.get("label"),
            "categories": list(relevance.get("categories") or []),
            "pending": list(relevance.get("pending") or []),
            "criteria": {code: {"state": row.get("state"),
                                "quote": row.get("quote"),
                                "evidence_kind": row.get("evidence_kind")}
                         for code, row in criteria.items()},
        },
        "event": {"anchor": event.get("anchor"),
                  "anchor_status": event.get("anchor_status"),
                  "claim_status": event.get("claim_status"),
                  "dates": list(event.get("dates") or [])},
        "geography": {"locations": [{"mention": row.get("mention"), "role": row.get("role"),
                                     "quote": row.get("quote"),
                                     "province": row.get("province"),
                                     "province_code": row.get("province_code")}
                                    for row in geography.get("locations") or []],
                      "provinces": list(geography.get("provinces") or []),
                      "post_provinces": list(geography.get("post_provinces") or [])},
        "candidates": {"status": candidates.get("status"),
                       "rows": [{"candidate_id": row.get("candidate_id"),
                                 "canonical_name": row.get("canonical_name"),
                                 "identity_status": row.get("identity_status"),
                                 "possible_candidate_ids": list(
                                     row.get("possible_candidate_ids") or []),
                                 "mentions": list(row.get("mentions") or []),
                                 "primary_role": row.get("primary_role")}
                                for row in candidates.get("candidates") or []]},
        "actors": {"status": actors.get("status"),
                   "rows": [{"mention": row.get("mention"),
                             "canonical_name": row.get("canonical_name"),
                             "identity_status": row.get("identity_status"),
                             "primary_role": row.get("primary_role"),
                             "quote": row.get("quote")}
                            for row in actors.get("actors") or []]},
        "screening": {"status": screening.get("status"),
                      "possible_types": list(screening.get("possible_types") or []),
                      "needs_context_types": list(
                          screening.get("needs_context_types") or []),
                      "types": {code: {"status": (row or {}).get("status"),
                                       "evidence": (row or {}).get("evidence")}
                                for code, row in (screening.get("types") or {}).items()
                                if code in VIOLATIONS}},
        "review": {"reasons": [row.get("code") for row in
                               (record.get("review") or {}).get("reasons") or []],
                   "pending_authorization": [row.get("code") for row in
                                             (record.get("review") or {}).get(
                                                 "pending_authorization") or []]},
        "plan": plan,
        "registry": snapshot,
        "versions": {
            "interface": INTERFACE_VERSION,
            "phase1_unified": (record.get("versions") or {}).get("unified"),
            "phase1_contract": (record.get("versions") or {}).get("c5_contract"),
            "phase1_prompt": (record.get("versions") or {}).get("c5_prompt"),
            "phase2_plan": (record.get("versions") or {}).get("phase2_plan"),
            "actor_resolution": (record.get("versions") or {}).get("actor_resolution")
            or ACTOR_VERSION,
            "claim_interpretation": (record.get("versions") or {}).get("claim_interpretation")
            or CLAIM_VERSION,
            "registry_version": (record.get("versions") or {}).get("registry_version"),
            "registry_digest": (record.get("versions") or {}).get("registry_digest"),
            "r03_registry_version": (record.get("versions") or {}).get("r03_registry_version"),
            "r03_registry_status": (record.get("versions") or {}).get("r03_registry_status"),
            "framework": (record.get("versions") or {}).get("framework"),
        },
    }
    view["digest"] = digest({key: value for key, value in view.items() if key != "digest"})
    return view


def validate_phase1_view(view):
    """Refuse a view that lost a block Phase 2 needs or invented a value."""
    if view.get("interface") != INTERFACE_VERSION:
        raise ValueError("Wrong Phase 1 -> Phase 2 interface version")
    if not view.get("source", {}).get("text"):
        raise ValueError("Phase 2 needs the source the Phase 1 record was produced from")
    if set(view["relevance"]["criteria"]) != set(ER + BR):
        raise ValueError("Exactly twelve criteria required")
    for code, row in view["relevance"]["criteria"].items():
        if row.get("state") not in CRITERION_STATES:
            raise ValueError("Unreadable criterion state: %s" % code)
        if row.get("quote") and row["quote"] not in view["source"]["text"]:
            raise ValueError("Criterion excerpt is not a source excerpt: %s" % code)
    for code in view["screening"]["possible_types"]:
        if code not in VIOLATIONS:
            raise ValueError("A shortlisted type is outside R03: %s" % code)
    if view["plan"].get("status") not in ("ELIGIBLE", "DEFERRED", "SKIPPED"):
        raise ValueError("Invalid Phase 2 plan status")
    if not view.get("digest"):
        raise ValueError("The interface digest is required")
    return True


# --- field ownership ---------------------------------------------------------------------------

def field_owned(trigger, field):
    """Whether a trigger owns a field path. The shape, not a literal name, is compared."""
    if trigger not in TRIGGER_FIELDS or not isinstance(field, str):
        return False
    parts = field.split(".")
    if trigger == "P201":
        return (len(parts) == 4 and parts[0] == "relevance" and parts[1] == "criteria"
                and parts[2] in ER + BR and parts[3] == "state")
    if trigger == "P202":
        if field in ("event.anchor", "event.dates"):
            return True
        return (len(parts) == 3 and parts[0] in ("candidates", "geography")
                and bool(parts[1]) and parts[2] in ("identity", "involvement", "role"))
    if trigger == "P203":
        return (len(parts) == 3 and parts[0] == "screening" and parts[1] == "types"
                and parts[2] in VIOLATIONS)
    return (len(parts) == 3 and parts[0] == "reference" and bool(parts[1])
            and parts[2] == "status")


def request_id(view_digest, trigger, registry_version):
    """The deterministic identity of one targeted request. A repeat is refused, not retried."""
    return _sha("|".join((view_digest or "", trigger, PROMPT_VERSION,
                          registry_version or "")))[:32]


# --- uncertainties -----------------------------------------------------------------------------

def _row(trigger, field, status, reason, *, basis="PHASE1_PLAN", material=False,
         additional_evidence=False, registry_lookup_sufficient=False, in_scope=True,
         deterministic=False, phase1_value=None, deterministic_value=None, extra=None):
    row = {
        "id": "%s:%s" % (trigger, field),
        "trigger": trigger,
        "field": field,
        "plan_status": status,
        "executable": (status == "ELIGIBLE" and bool(in_scope)
                       and (bool(additional_evidence) or bool(deterministic))),
        "basis": basis,
        "reason": reason,
        "material": bool(material),
        "additional_evidence": bool(additional_evidence),
        "registry_lookup_sufficient": bool(registry_lookup_sufficient),
        "in_scope": bool(in_scope),
        "deterministic": bool(deterministic),
        "phase1_value": phase1_value,
        "deterministic_value": deterministic_value,
    }
    if extra:
        row.update(extra)
    return row


def _normalize(text):
    return " ".join(str(text or "").lower().replace(".", " ").replace(",", " ").split())


def _identity_evidence(view, candidate_rows):
    """Whether the post itself names a registry identity that could settle a mention."""
    source = view["source"]["text"].lower()
    names = set()
    for row in candidate_rows or ():
        for value in [row.get("name")] + list(row.get("aliases") or []):
            if isinstance(value, str) and len(value.strip()) >= 4:
                names.add(value.strip())
    return sorted(name for name in names if name.lower() in source)


def deterministic_identity(mention, candidate_rows):
    """The one registry candidate a mention names, or ``None`` when it is not unique.

    A match is either the exact name or alias, or a mention whose every token appears in one
    candidate's name or alias (``Budi`` -> ``Budi Santoso``). It is deliberately narrow: two
    candidates sharing the token leave the identity unresolved, and no partial word ever
    matches, so a registry lookup cannot invent an identity the snapshot does not support.
    """
    target = _normalize(mention)
    if not target:
        return None
    tokens = set(target.split())
    matches = []
    for row in candidate_rows or ():
        values = [_normalize(row.get("name"))] + [_normalize(alias)
                                                  for alias in row.get("aliases") or []]
        if any(value == target or (tokens and tokens <= set(value.split()))
               for value in values if value) and row.get("id"):
            matches.append(row["id"])
    return matches[0] if len(matches) == 1 else None


def uncertainties(record, *, view=None, candidate_rows=()):
    """Every material uncertainty, whether it may execute, and what would settle it.

    The Phase 1 plan is authoritative for P201-P204: a trigger the plan marks ``ELIGIBLE``
    becomes an executable uncertainty, and a trigger it skips or defers is recorded as such and
    never executed. C6 adds exactly one contextual class of its own - an unresolved candidate
    identity the post itself can settle - because the C4 planner reserved identity for an
    officer while B3 makes a registry-first identity resolution part of Phase 2.
    """
    view = view or phase1_view(record)
    in_scope = bool((view["plan"].get("authorized_scope") or {}).get("in_scope"))
    rows = []
    for trigger in view["plan"].get("triggers") or []:
        code = trigger.get("code")
        status = trigger.get("status")
        if code == "P201":
            targeted = list(trigger.get("targeted_criteria") or [])
            if status == "ELIGIBLE" and targeted:
                for criterion in targeted:
                    rows.append(_row(
                        "P201", "relevance.criteria.%s.state" % criterion, status,
                        trigger.get("reason"), material=True, additional_evidence=True,
                        in_scope=in_scope,
                        phase1_value=(view["relevance"]["criteria"].get(criterion)
                                      or {}).get("state"),
                        extra={"targeted_criteria": targeted}))
            else:
                rows.append(_row("P201", (trigger.get("fields") or ["plan.P201"])[0], status,
                                 trigger.get("reason"), in_scope=in_scope,
                                 material=bool(trigger.get("material"))))
        elif code == "P202":
            concrete = []
            for field in trigger.get("fields") or []:
                if field == "geography.unknown_locations":
                    concrete.extend(
                        "geography.%s.role" % row["mention"]
                        for row in view["geography"]["locations"]
                        if not row.get("province_code") and row.get("mention"))
                elif field == "event.anchor_status":
                    concrete.append("event.anchor")
                elif field == "event.dates":
                    concrete.append("event.dates")
                else:
                    concrete.append(field)
            if status == "ELIGIBLE" and concrete:
                for field in concrete:
                    rows.append(_row("P202", field, status, trigger.get("reason"),
                                     material=True, additional_evidence=True,
                                     in_scope=in_scope))
            else:
                rows.append(_row("P202", (concrete or trigger.get("fields") or ["plan.P202"])[0],
                                 status, trigger.get("reason"), in_scope=in_scope,
                                 material=bool(trigger.get("material"))))
        elif code == "P203":
            targeted = list(trigger.get("targeted_types") or [])
            if status == "ELIGIBLE" and targeted:
                for violation in targeted:
                    rows.append(_row(
                        "P203", "screening.types.%s" % violation, status,
                        trigger.get("reason"), material=True, additional_evidence=True,
                        registry_lookup_sufficient=True, in_scope=in_scope,
                        phase1_value=(view["screening"]["types"].get(violation)
                                      or {}).get("status"),
                        extra={"targeted_types": targeted}))
            else:
                rows.append(_row("P203", (trigger.get("fields") or ["plan.P203"])[0], status,
                                 trigger.get("reason"), in_scope=in_scope,
                                 material=bool(trigger.get("material"))))
        elif code == "P204":
            targeted = list(trigger.get("targeted_types") or [])
            if status == "ELIGIBLE" and targeted:
                for violation in targeted:
                    carried = any(reference_record(registry, violation, view["registry"])
                                  for registry in ("R03", "R04", "R06"))
                    rows.append(_row(
                        "P204", "reference.%s.status" % violation, status,
                        trigger.get("reason"), material=True, additional_evidence=True,
                        registry_lookup_sufficient=True, in_scope=in_scope,
                        deterministic=not carried,
                        deterministic_value=None if carried else UNRESOLVED,
                        extra={"targeted_types": targeted,
                               "reference_carried": bool(carried)}))
            else:
                rows.append(_row("P204", (trigger.get("fields") or ["plan.P204"])[0], status,
                                 trigger.get("reason"), in_scope=in_scope,
                                 material=bool(trigger.get("material"))))
    for row in view["candidates"].get("rows") or []:
        if row.get("identity_status") not in ("AMBIGUOUS", "INFERRED", "UNIDENTIFIED"):
            continue
        mentions = [mention for mention in row.get("mentions") or [] if mention]
        if not mentions:
            continue
        mention = mentions[0]
        unique = deterministic_identity(mention, candidate_rows)
        evidence = _identity_evidence(view, candidate_rows)
        rows.append(_row(
            "P202", "candidates.%s.identity" % mention, "ELIGIBLE",
            "the post names a person the registry cannot yet place in one identity",
            basis="C6_CONTEXTUAL_EXTENSION", material=True,
            additional_evidence=bool(unique or evidence), in_scope=in_scope,
            deterministic=bool(unique), phase1_value=row.get("identity_status"),
            deterministic_value=unique,
            extra={"mention": mention,
                   "possible_candidate_ids": list(row.get("possible_candidate_ids") or []),
                   "identity_evidence": evidence}))
    return rows


def validate_uncertainties(rows):
    """Refuse an executable uncertainty that has no evidence, no scope or no owned field."""
    for row in rows:
        if row["trigger"] not in TRIGGERS:
            raise ValueError("Unknown trigger: %r" % (row.get("trigger"),))
        if row["plan_status"] not in ("ELIGIBLE", "DEFERRED", "SKIPPED"):
            raise ValueError("Unknown plan status at %s" % row["id"])
        if row["executable"]:
            if not row.get("field") or not field_owned(row["trigger"], row["field"]):
                raise ValueError("An executable uncertainty must name a field its trigger owns")
            if not row.get("in_scope"):
                raise ValueError("An out-of-scope uncertainty may not execute")
            if not row.get("material"):
                raise ValueError("A non-material uncertainty may not execute")
    return True


__all__ = ["CONTRACT", "INTERFACE_VERSION", "DELTA_CONTRACT", "CONSOLIDATED_CONTRACT",
           "PROMPT_VERSION", "EXECUTION_VERSION", "CONSOLIDATION_VERSION", "REGISTRIES",
           "REGISTRY_IDS", "TRIGGERS", "TRIGGER_ORDER", "TRIGGER_FIELDS", "YES", "NO",
           "UNDETERMINED", "CRITERION_STATES", "HIGH", "MEDIUM", "LOW", "NOT_APPLICABLE",
           "CONFIDENCE", "POSSIBLE", "NEEDS_CONTEXT", "NONE", "SCREENING_STATES", "VERIFIED",
           "UNRESOLVED", "NOT_FOUND", "REFERENCE_STATES", "ROLES", "GEOGRAPHY_ROLES",
           "STATUSES", "STATUS_PRECEDENCE", "AUTHORIZATION_REQUIRED", "P203_SCOPE_REQUIRED",
           "RULE", "registry_bundle", "registry_snapshot", "reference_record", "digest",
           "phase1_view", "validate_phase1_view", "field_owned", "request_id",
           "deterministic_identity", "uncertainties", "validate_uncertainties"]
