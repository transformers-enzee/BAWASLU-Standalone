"""One unified C5 assessment record: C4's findings plus actors, claims and involvement.

The C5 record is the whole assessment in one place, and every part of it is produced by the
pipeline that produced the C4 record - the same prompt assembly, the same frozen C4 validator,
the same deterministic corrections, the same review taxonomy and the same Phase 2 planner. What
C5 adds is the two blocks the C4 wire contract never carried:

* **Actors** (``assessment_c5_actors_20261229``): the people the post names, resolved against
  the officer-approved registry, each tied to one event with the roles its own excerpt supports.
* **Type claims** (``assessment_c5_violations_20261229``): the source-supported potential
  categories with the nature of the statement, the reported act and the people involved.

Both are validated deterministically, and both are merged into the *existing* review and Phase 2
logic rather than replacing it: the screening view the planners read is the C4 fold plus the C5
claims, so HR01-HR03 and P201-P204 see one coherent shortlist and nothing from C4 is deleted.

A historical C4 answer is accepted through an explicit adapter
(``assessment_c5_contract_20261229.from_c4``) and its actor and claim blocks are marked
``NOT_ASSESSED_C4_COMPATIBILITY``. A C4 result is therefore never presented as a fully assessed
C5 result: ``c5_status`` says which of the two the record is, and ``actor_extraction`` says
whether the model was asked about people at all.

Nothing here refers, triggers or writes the Human Review module, the Command Center or Case
Management. ``automatic_referral``, ``review_task_created`` and ``human_review_module_touched``
are false, ``publication_allowed`` is false and ``violation_established`` is false on every
record. ``provider_calls_executed`` is zero: the assembler is offline and deterministic.

``C5_UNIFIED_ASSESSMENT_20261229_1``.
"""
import hashlib

from . import assessment_c5_actors_20261229 as actors_module
from . import assessment_c5_contract_20261229 as contract
from . import assessment_c5_violations_20261229 as claims_module
from . import assessment_unified_c4_20261229 as c4_unified
from .assessment_candidate_involvement_20261229 import candidate_block
from .assessment_context_c4_20261225 import WIRE_CONTRACT as C4_WIRE_CONTRACT
from .assessment_context_c4_20261225 import validate_phase1_c4
from .assessment_outcome_c4_20261229 import FAILED, area, roll_up
from . import assessment_registry_identity_20261230 as registry_identity
from .assessment_phase2_plan_c4_20261229 import PLAN_VERSION, plan, validate_plan
from .assessment_review_c4_20261229 import (
    FRAMEWORK, REVIEW_RECOMMENDATION_VERSION, review_block, validate_review,
)
from .assessment_methodology_20261207 import BR, ER, VIOLATIONS

CONTRACT = "C5_UNIFIED_ASSESSMENT_20261229_1"
P203_APPROVAL = "BAWASLU_AIA_PHASE2_DETAILED_VIOLATION_SCOPE_APPROVAL"

ASSESSED = "ASSESSED_C5"
COMPATIBILITY = "C4_COMPATIBILITY_ONLY"


def _sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _relevance_label(result):
    """The C4 relevance label, read from the validated assessment block."""
    block = (result.get("assessment") or {}).get("relevance") or {}
    return block.get("relevance") if isinstance(block, dict) else None


def evidence_block(relevance, screening, actors, claims, event, geography):
    """Every excerpt the record rests on, with the field it supports.

    A reviewer can audit the record from this list alone: each entry names the field path, the
    kind of evidence and the verbatim excerpt the pipeline validated. Nothing is added that the
    validated answer did not already contain.
    """
    refs = []

    def add(field, kind, quote, **extra):
        if isinstance(quote, str) and quote.strip():
            refs.append(dict({"field": field, "kind": kind, "quote": quote}, **extra))

    for code, row in (relevance.get("criteria") or {}).items():
        add("relevance.criteria.%s" % code, row.get("evidence_kind"), row.get("quote"))
    for code in screening.get("possible_types") or []:
        add("screening.types.%s" % code, "SCREENING_EXCERPT",
            (screening["types"].get(code) or {}).get("evidence"))
    for row in actors.get("actors") or []:
        add("actors.%s" % row["mention"], "ACTOR_MENTION", row["quote"],
            identity_status=row["identity_status"], roles=[item["role"]
                                                           for item in row["roles"]])
    for row in claims.get("proposals") or []:
        add("violation_claims.%s" % row["code"], "TYPE_CLAIM", row["quote"],
            claim_nature=row["claim_nature"], status=row["status"])
    for row in (geography.get("locations") or []):
        add("geography.%s" % row.get("role"), "LOCATION", row.get("quote"))
    for row in event.get("dates") or []:
        add("event.dates.%s" % row.get("kind"), "DATE", row.get("quote"))
    anchor = event.get("anchor") or {}
    add("event.anchor", "EVENT_ANCHOR", anchor.get("quote"))
    return {"count": len(refs), "refs": refs,
            "rule": "every excerpt is a verbatim slice of the post the pipeline validated"}


def involvement_block(actors, claims):
    """Per-event involvement: who the post ties to each event, and which claims belong to it.

    The block is keyed by event id, so an actor appears under the one event its own reference
    named. An actor with no event reference is listed separately instead of being attached to
    every event the post reports.
    """
    events = []
    for row in actors.get("events") or []:
        events.append({"id": row["id"], "kind": row["kind"], "value": row.get("value"),
                       "quote": row.get("quote"),
                       "actors": [{"mention": mention, "roles": roles}
                                  for mention, roles in sorted((row.get("roles") or {}).items())],
                       "claims": [claim["code"] for claim in claims.get("proposals") or []
                                  if claim["event_ref"] and claim["event_ref"] == row.get("value")]})
    unattached = [{"mention": row["mention"], "canonical_name": row["canonical_name"],
                   "primary_role": row["primary_role"], "event_status": row["event"]["status"]}
                  for row in actors.get("actors") or []
                  if row["event"]["status"] != "REPORTED_ACTIVITY"
                  and row["event"]["status"] != "ANCHORED_EVENT"]
    return {"events": events, "without_event": unattached,
            "counts": {"events": len(events), "without_event": len(unattached)},
            "rule": "an actor is tied to the one event its reference names, or to none"}


def _p203_gate(phase2, authorization):
    """P203 stays planned-only until the detailed-violation scope approval is established."""
    established = isinstance(authorization, dict) and bool(
        str(authorization.get("approved_by") or "").strip()) and bool(
        str(authorization.get("matter_id") or "").strip())
    for row in phase2.get("triggers") or []:
        if row["code"] != "P203":
            continue
        row["execution_authorization_required"] = P203_APPROVAL
        row["execution_authorized"] = bool(established)
    phase2["executable_triggers"] = [
        row["code"] for row in phase2.get("triggers") or []
        if row["status"] == "ELIGIBLE"
        and (row["code"] != "P203" or established)]
    phase2["scope_authorization"] = {
        "approval_required": P203_APPROVAL,
        "established": bool(established),
        "matter_id": (authorization or {}).get("matter_id") if established else None,
        "applies_to": ["P203"],
        "note": ("P203 never becomes executable without the detailed-violation scope "
                 "approval; no trigger executes anything in this pipeline"),
    }
    phase2["execution_allowed"] = False
    return phase2


def assemble(result, source, *, actors=None, claims=None, candidates=None, answers=None,
             authorized_review=None, phase2_authorization=None, c5_status=ASSESSED,
             diagnostics=None):
    """Wrap one validated C4 result and its C5 blocks in the unified C5 record.

    ``result`` is the frozen C4 validator's output, so the twelve criteria, the anchor, the
    dates, the six-role geography and the four-question screening are C4's own. ``actors`` and
    ``claims`` are the validated C5 blocks (or the compatibility placeholders). Nothing is
    written or published.
    """
    if not isinstance(result, dict) or result.get("contract") != C4_WIRE_CONTRACT:
        raise ValueError("A validated %s result is required" % C4_WIRE_CONTRACT)
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    actors = actors if actors is not None else actors_module.actor_block(source, (), result)
    claims = claims if claims is not None else claims_module.claim_block(
        source, (), actors, relevance_label=_relevance_label(result))
    candidates = candidates if candidates is not None else candidate_block(source, result)
    actors_module.validate_actor_block(actors)
    claims_module.validate_claim_block(claims)
    base = c4_unified.assemble(result, source, candidates=candidates, answers=answers,
                               authorized_review=authorized_review)
    merged = claims_module.screening_view(claims, base["screening"])
    missing = c4_unified.missing_information(base["relevance"], merged, base["candidates"],
                                             base["event"], base["geography"])
    review = review_block(base["relevance"], merged, base["candidates"], base["event"],
                          base["geography"], missing, authorized_review=authorized_review)
    validate_review(review)
    phase2 = _p203_gate(plan(base["relevance"], base["event"], base["geography"], merged,
                             base["candidates"], missing, review), phase2_authorization)
    validate_plan(phase2)
    outcome = c4_unified.outcome_block(base["relevance"], base["event"], base["geography"],
                                       base["candidates"], merged)
    record = {
        "contract": CONTRACT,
        "status": "DRAFT_OFFLINE_ONLY",
        "active": False,
        "c5_status": c5_status,
        "source": {"text": source, "length": len(source), "sha256": _sha(source),
                   "input_stream": actors.get("input_stream"),
                   "instruction_injection": base["source"]["instruction_injection"],
                   "source_attribution": "POST_TEXT"},
        "framework": dict(FRAMEWORK),
        "outcome": outcome,
        "relevance": base["relevance"],
        "event": base["event"],
        "geography": base["geography"],
        "candidates": base["candidates"],
        "actors": actors,
        "involvement": involvement_block(actors, claims),
        "screening": base["screening"],
        "screening_merged": merged,
        "violation_claims": claims,
        "claim_status": base["event"]["claim_status"],
        "dates": {"all": base["event"]["dates"],
                  "incident": base["event"]["incident_dates"],
                  "temporal_precision": sorted({row.get("precision")
                                                for row in base["event"]["dates"]
                                                if row.get("precision")}),
                  "note": "a weekday alone is never expanded into a calendar date"},
        "evidence": evidence_block(base["relevance"], base["screening"], actors, claims,
                                   base["event"], base["geography"]),
        "unknowns": missing,
        "critical_missing": c4_unified.critical_missing(missing),
        "review": review,
        "phase2": phase2,
        "versions": {
            "unified": CONTRACT,
            "c5_contract": contract.CONTRACT_VERSION,
            "c5_wire": contract.CONTRACT,
            "c5_prompt": contract.PROMPT_VERSION,
            "c5_adapter": contract.ADAPTER_VERSION,
            "actor_resolution": actors_module.ACTOR_VERSION,
            "claim_interpretation": claims_module.CLAIM_VERSION,
            "c4_wire": result.get("contract"),
            "c4_unified": c4_unified.CONTRACT,
            "c4_context": (result.get("context") or {}).get("geo_checks_version"),
            "relevance_evidence": c4_unified.EVIDENCE_KIND_VERSION,
            "screening_derivation": base["screening"]["derivation_version"],
            "candidate_involvement": base["candidates"]["version"],
            "outcome": c4_unified.OUTCOME_VERSION,
            "review_recommendation": REVIEW_RECOMMENDATION_VERSION,
            "phase2_plan": PLAN_VERSION,
            "framework": FRAMEWORK["document_id"],
            "registry_version": result.get("registry_version"),
            "registry_digest": result.get("registry_digest"),
            # The cache identity above is the composed review snapshot (draft.3). Phase 2
            # validates a category against the executable R03 vocabulary, so the record names
            # that authoritative version separately and both phases resolve to the same one.
            "r03_registry_version": registry_identity.AUTHORITATIVE,
            "r03_registry_status": registry_identity.STATUS,
            "registry_identity": registry_identity.identity(),
        },
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "human_verification_required": True,
    }
    record["diagnostics"] = list(diagnostics or [])
    validate_unified_c5(record)
    return record


def assess(source, parsed, *, candidate_rows=(), cache=None, resolver=None,
           stream="SOCIAL_LISTENING", identity_context=None, channel=None, diagnostics=None,
           authorized_review=None, classification_mode=None, classification_authorization=None,
           phase2_authorization=None):
    """Raw post + one C5 or C4 wire answer -> the unified C5 record. No provider, no database."""
    diagnostics = diagnostics if diagnostics is not None else []
    if not isinstance(parsed, dict):
        raise ValueError("A parsed answer is required")
    if parsed.get("contract") == contract.CONTRACT:
        adapted = contract.to_c4(parsed, source, diagnostics)
        c5_status = ASSESSED
    elif parsed.get("contract") == C4_WIRE_CONTRACT:
        adapted = contract.from_c4(parsed, source)
        c5_status = COMPATIBILITY
        diagnostics.append({"code": "C5_C4_COMPATIBILITY_ADAPTER", "path": "contract",
                            "detail": "a %s answer carries no actor or claim block; the C5 "
                                      "blocks are NOT_ASSESSED" % C4_WIRE_CONTRACT})
    else:
        raise ValueError("Unknown assessment contract: %r" % (parsed.get("contract"),))
    answers = {}
    result = validate_phase1_c4(adapted["answer"], source, cache, diagnostics, answers=answers)
    actors = (actors_module.actor_block(source, adapted["c5"]["actors"], result,
                                        candidate_rows=candidate_rows, resolver=resolver,
                                        stream=stream, channel=channel,
                                        identity_context=identity_context,
                                        diagnostics=diagnostics)
              if c5_status == ASSESSED else
              actors_module.unassessed_block(adapted["c5"].get("compatibility_reason"),
                                             stream=stream))
    claims = (claims_module.claim_block(
        source, adapted["c5"]["type_claims"], actors,
        relevance_label=_relevance_label(result),
        classification_mode=classification_mode,
        classification_authorization=classification_authorization,
        c4_possible=(result.get("assessment") or {}).get("possible_types") or (),
        diagnostics=diagnostics)
              if c5_status == ASSESSED else
              claims_module.unassessed_block(adapted["c5"].get("compatibility_reason")))
    # The deterministic candidate block is C4's own and runs on the same registry snapshot,
    # so a record never shows a resolved actor beside a zero-row candidate block.
    candidates = candidate_block(source, result, candidate_rows=candidate_rows,
                                 resolver=resolver, stream=stream,
                                 identity_context=identity_context, channel=channel)
    return assemble(result, source, actors=actors, claims=claims, candidates=candidates,
                    answers=answers, authorized_review=authorized_review,
                    phase2_authorization=phase2_authorization, c5_status=c5_status,
                    diagnostics=diagnostics)


def failed_record(source, error, *, stage="VALIDATION", diagnostics=None):
    """A technical failure, recorded as a technical status and never as a review case."""
    return {
        "contract": CONTRACT,
        "status": FAILED,
        "active": False,
        "c5_status": FAILED,
        "technical_status": {"status": FAILED, "stage": stage,
                             "error": type(error).__name__,
                             "detail": str(error)[:500],
                             "diagnostics": list(diagnostics or []),
                             "review_reason_raised": False},
        "source": {"text": source if isinstance(source, str) else "",
                   "length": len(source) if isinstance(source, str) else 0,
                   "sha256": _sha(source if isinstance(source, str) else ""),
                   "instruction_injection": c4_unified.instruction_injection(source)},
        "framework": dict(FRAMEWORK),
        "outcome": roll_up({"technical": area(FAILED, "the assessment could not be produced")}),
        "relevance": None, "event": None, "geography": None, "candidates": None,
        "actors": None, "involvement": None, "screening": None, "screening_merged": None,
        "violation_claims": None, "claim_status": None, "dates": None, "evidence": None,
        "review": {"version": REVIEW_RECOMMENDATION_VERSION,
                   "taxonomy_source": FRAMEWORK["document_id"],
                   "reasons": [], "pending_authorization": [], "review_required": False,
                   "automatic_referral": False, "internal_recommendation_only": True,
                   "review_task_created": False, "human_review_module_touched": False,
                   "rule": "a technical failure is not an officer-review case"},
        "phase2": {"version": PLAN_VERSION, "status": "SKIPPED", "triggers": [],
                   "execution_allowed": False, "provider_calls_executed": 0,
                   "executable_triggers": [], "scope_authorization": {"established": False},
                   "reason": "no assessment to continue"},
        "unknowns": [], "critical_missing": [],
        "versions": {"unified": CONTRACT, "c5_contract": contract.CONTRACT_VERSION,
                     "c5_wire": contract.CONTRACT, "c5_prompt": contract.PROMPT_VERSION,
                     "actor_resolution": actors_module.ACTOR_VERSION,
                     "claim_interpretation": claims_module.CLAIM_VERSION,
                     "c4_unified": c4_unified.CONTRACT, "outcome": c4_unified.OUTCOME_VERSION,
                     "review_recommendation": REVIEW_RECOMMENDATION_VERSION,
                     "phase2_plan": PLAN_VERSION,
                     "framework": FRAMEWORK["document_id"]},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "human_verification_required": False,
    }


def assess_or_fail(source, parsed, **kwargs):
    """``assess`` with a technical-failure record instead of an exception."""
    try:
        return assess(source, parsed, **kwargs)
    except ValueError as exc:
        return failed_record(source, exc, stage="VALIDATION",
                             diagnostics=kwargs.get("diagnostics"))


def validate_unified_c5(record):
    """Refuse a record whose C5 sections are placeholders rather than evidence-backed facts."""
    if record.get("contract") != CONTRACT:
        raise ValueError("Wrong unified C5 contract")
    if record.get("c5_status") not in (ASSESSED, COMPATIBILITY):
        raise ValueError("A record must say whether C5 was assessed or only adapted")
    relevance = record.get("relevance") or {}
    if set(relevance.get("criteria") or {}) != set(ER + BR):
        raise ValueError("Exactly twelve criterion results required")
    for code, row in relevance["criteria"].items():
        if row.get("quote") and row["quote"] not in record["source"]["text"]:
            raise ValueError("Criterion excerpt is not a source excerpt: %s" % code)
    screening = record.get("screening") or {}
    if set(screening.get("types") or {}) != set(VIOLATIONS):
        raise ValueError("Every violation type needs a C4 state")
    merged = record.get("screening_merged") or {}
    for code in merged.get("possible_types") or []:
        if not (merged.get("types", {}).get(code) or {}).get("evidence"):
            raise ValueError("A merged possible type needs its excerpt: %s" % code)
    actors = record.get("actors") or {}
    actors_module.validate_actor_block(actors)
    claims = record.get("violation_claims") or {}
    claims_module.validate_claim_block(claims)
    if record["c5_status"] == COMPATIBILITY:
        if actors.get("status") != "NOT_ASSESSED" or claims.get("status") != "NOT_ASSESSED":
            raise ValueError("A C4-compatibility record must mark its C5 blocks NOT_ASSESSED")
    if record["c5_status"] == ASSESSED and not claims.get("restricted_classification"):
        raise ValueError("An assessed record must state its classification mode")
    validate_review(record.get("review") or {})
    validate_plan(record.get("phase2") or {})
    phase2 = record["phase2"]
    if phase2.get("execution_allowed") or phase2.get("provider_calls_executed"):
        raise ValueError("The Phase 2 planner never executes anything")
    if "P203" in (phase2.get("executable_triggers") or []) and not (
            phase2.get("scope_authorization") or {}).get("established"):
        raise ValueError("P203 cannot be executable without the scope approval")
    outcome = record.get("outcome") or {}
    if outcome.get("status") == FAILED:
        raise ValueError("A validated record cannot carry a failed outcome")
    if record.get("publication_allowed") or record.get("violation_established"):
        raise ValueError("The unified C5 record is advisory only")
    if record.get("review", {}).get("review_task_created") or record.get(
            "review", {}).get("human_review_module_touched"):
        raise ValueError("The pipeline never touches the live Human Review module")
    return True


__all__ = ["CONTRACT", "P203_APPROVAL", "ASSESSED", "COMPATIBILITY", "assess",
           "assess_or_fail", "assemble", "failed_record", "validate_unified_c5",
           "involvement_block", "evidence_block"]
