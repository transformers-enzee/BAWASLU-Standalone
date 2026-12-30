"""One unified C4 assessment record: relevance, event, geography, candidates, screening, review.

The C4 answer already carries the twelve relevance criteria with a verbatim quote each, the
typed event anchor, the six-role geography and the four-question screening for 24 named
violation types plus the ``others`` catch-all. Three things were never put in one place:

* the three-way screening fold (``c4_screening_derivation_20261228``) ran only in scripts;
* the candidate block was missing entirely - C4 wrote ``candidates: []``;
* no review recommendation existed, because the repository has no HR01-HR03 taxonomy at all.

This module assembles those into one versioned record and adds nothing to the prompt, the wire
schema, the cache identity or any frozen reference. A stored C4 answer keeps its own contract;
the unified record wraps it under ``C4_UNIFIED_ASSESSMENT_20261229_2``, so historical outputs,
preflights and benchmarks stay valid and no provider answer is reused under a new identity.

What is derived here, and by which version:

* ``C4_EVIDENCE_KIND_20261229_2`` - one evidence kind per criterion, read from the criterion's
  own validated quote: EXPLICIT, ALLEGATION, OPINION, BACKGROUND, or NONE/INSUFFICIENT when
  the answer carries no quote. It never changes the criterion state; it tells a reviewer what
  kind of statement carried it.
* ``C4_SCREENING_DERIVATION_20261229_2`` - the existing POSSIBLE / NEEDS_CONTEXT / NONE fold,
  extended once so a type the answer marked NEEDS_CONTEXT is not read as "no violation".
* ``C4_CANDIDATE_INVOLVEMENT_20261229_2`` - the candidate block, built by
  ``assessment_candidate_involvement_20261229`` from the registry and the answer's evidence,
  with the observed mention, matching method and provenance for each identity.
* ``C4_OUTCOME_STATUS_20261229_1`` - one outcome per assessed area and one overall outcome, so
  supported, unresolved, conflicting, not applicable, not assessed and failed stay distinct.
* ``C4_REVIEW_RECOMMENDATION_20261229_2`` - HR01-HR03 as the finalized framework defines them.
* ``C4_PHASE2_PLAN_20261229_1`` - the conditional Phase 2 decision for P201-P204. Planned
  only: no provider call is made and nothing is executed.

Nothing here refers, triggers or writes the Human Review module. ``automatic_referral`` is
false, ``review_task_created`` is false, ``human_review_module_touched`` is false and
``publication_authorized`` is false.
"""
import json
from collections import Counter
from pathlib import Path

from .assessment_context_c4_20261225 import (
    ALLEGED_CONDUCT, WIRE_CONTRACT, _adjudicated_conduct, _has, validate_phase1_c4,
)
from .assessment_candidate_involvement_20261229 import (
    INVOLVEMENT_VERSION, candidate_block, validate_candidate_block,
)
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS
from .assessment_registry_identity_20261230 import AUTHORITATIVE
from .assessment_outcome_c4_20261229 import (
    FAILED, NOT_APPLICABLE, OUTCOME_VERSION, STATUSES, area, candidate_area, critical_missing,
    event_area, geography_area, instruction_injection, missing_information, registry_hint,
    relevance_area, roll_up, screening_area,
)
from .assessment_phase2_plan_c4_20261229 import PLAN_VERSION, plan, validate_plan
from .assessment_review_c4_20261229 import (
    FRAMEWORK, REVIEW_RECOMMENDATION_VERSION, review_block, validate_review,
)
from .c4_screening_derivation_20261228 import derive
from .c4_screening_derivation_20261228 import NEEDS_CONTEXT, NONE, POSSIBLE

CONTRACT = "C4_UNIFIED_ASSESSMENT_20261229_2"
EVIDENCE_KIND_VERSION = "C4_EVIDENCE_KIND_20261229_2"
# The successor fold. ``C4_SCREENING_DERIVATION_20261228_1`` returns NONE when no type is
# POSSIBLE and no screening *question* is UNDETERMINED, which reads a type the answer marked
# NEEDS_CONTEXT - conduct described, support missing - as "no evidence of a violation". The
# framework keeps those apart, so the unified record folds once more: on a relevant post, a
# type the answer could not characterise is NEEDS_CONTEXT. The earlier fold is untouched and
# still scores the frozen calibration replays, so no historical label moves.
FOLD_VERSION = "C4_SCREENING_DERIVATION_20261229_2"

EXPLICIT = "EXPLICIT"
ALLEGATION = "ALLEGATION"
OPINION = "OPINION"
BACKGROUND = "BACKGROUND"
INSUFFICIENT = "INSUFFICIENT"
ABSENT = "ABSENT"
EVIDENCE_KINDS = (EXPLICIT, ALLEGATION, OPINION, BACKGROUND, INSUFFICIENT, ABSENT)

ALLEGATION_CUES = ("diduga", "dituduh", "dituding", "menuduh", "dugaan", "terduga",
                   "terlapor", "dilaporkan", "menurut keterangan", "diancam", "mengancam",
                   "intimidasi", "diintimidasi", "dipaksa")
OPINION_CUES = ("menurut saya", "saya rasa", "saya kira", "seharusnya", "sebaiknya",
                "hemat saya", "opini", "tampaknya", "rasanya", "mestinya")
BACKGROUND_CUES = ("tahun lalu", "sebelumnya", "sejarah", "latar belakang", "masa lalu",
                   "sejak dulu", "pada 2019", "pada 2020", "pada 2024", "dalam konteks")

# The screening questions as the answer was asked them, so the record is readable on its own.
SCREENING_QUESTIONS = {
    "VS01": "Does the post describe a specific act, with an actor and something done?",
    "VS02": "Is that act within electoral or Bawaslu supervision scope?",
    "VS03": "Does the post's own wording support it, without inference?",
    "VS04": "Does the post itself show this type's excluded situation?",
}

# A type's evidence is read the same way a criterion's is: the kind of statement that carried
# it. REPORTED_FINDING is a decision or finding by an institution as the post reports it - the
# pipeline never verifies it and never turns it into an independent legal conclusion.
REPORTED_FINDING = "REPORTED_FINDING"
REPORTED_ALLEGATION = "REPORTED_ALLEGATION"
REPORTED_EVENT = "REPORTED_EVENT"
UNSPECIFIED = "UNSPECIFIED"

_LABELS = None


def violation_labels():
    """The draft registry's labels and definitions, keyed by code, loaded once."""
    global _LABELS
    if _LABELS is not None:
        return _LABELS
    path = Path(__file__).with_name("assessment_reference_seed_20261207_draft2.json")
    bundle = json.loads(path.read_text(encoding="utf-8"))
    records = bundle["registries"]["R03"]["records"]
    if tuple(row["id"] for row in records) != VIOLATIONS:
        raise ValueError("Violation registry does not match the assessment vocabulary")
    registry_version = bundle.get("version")
    _LABELS = {row["id"]: {"name_en": row.get("name_en") or row["label"],
                           "name_id": row.get("name_id"),
                           "definition": row.get("definition_en") or row.get("definition"),
                           "exclusion": row.get("exclusion_en") or row.get("exclusion"),
                           "status": row.get("status"),
                           # The catalog this label was read from, and the executable R03
                           # vocabulary it describes. A proposal cites both, so a reader never
                           # has to guess which of the two versions a row means.
                           "registry_version": registry_version,
                           "r03_registry_version": AUTHORITATIVE,
                           "evidence_requirements": list(
                               row.get("evidence_requirements") or ())}
               for row in records}
    return _LABELS


def evidence_kind(state, quote):
    """What kind of statement carried one criterion, from its own validated quote.

    A NO answer carries no quote by contract, so it is ABSENT: the post shows nothing for the
    criterion. An UNDETERMINED answer without a quote is INSUFFICIENT. With a quote, the kind
    names the statement: an allegation cue, an opinion cue, a background cue, or EXPLICIT.
    """
    if state not in ("YES", "NO", "UNDETERMINED"):
        raise ValueError("Unknown criterion state: %r" % (state,))
    if not isinstance(quote, str) or not quote.strip():
        return ABSENT if state == "NO" else INSUFFICIENT
    for kind, cues in ((ALLEGATION, ALLEGATION_CUES), (OPINION, OPINION_CUES),
                       (BACKGROUND, BACKGROUND_CUES)):
        if _has(quote, cues):
            return kind
    return EXPLICIT


def relevance_block(assessment, answers=None):
    """The twelve criteria with their state, evidence kind, reason and verbatim quote.

    ``answers`` is the validated criterion-answer map that ``validate_phase1_c4`` fills through
    its ``answers`` out-parameter. The assessment block keeps only states, so without it the
    record would show twelve states and no evidence - which is exactly the placeholder this
    milestone must not ship.
    """
    relevance = assessment.get("relevance") or {}
    criteria = relevance.get("criteria") or {}
    answers = answers or {}
    rows = {}
    for code in ER + BR:
        state = criteria.get(code)
        answer = answers.get(code) or {}
        quote = answer.get("quote")
        rows[code] = {"state": state, "evidence_kind": evidence_kind(state, quote),
                      "reason_en": answer.get("reason_en"), "quote": quote}
    counts = Counter(row["evidence_kind"] for row in rows.values())
    return {
        "version": EVIDENCE_KIND_VERSION,
        "label": relevance.get("relevance"),
        "er": relevance.get("er"),
        "br": relevance.get("br"),
        "categories": relevance.get("categories") or [],
        "pending": relevance.get("pending") or [],
        "criteria": rows,
        "evidence_kind_counts": {kind: counts.get(kind, 0) for kind in EVIDENCE_KINDS},
        "rule": "twelve criteria combine as OR: any YES is RELEVANT, all NO is IRRELEVANT, "
                "otherwise UNDETERMINED",
    }


def claim_status(context):
    """Allegation, reported finding or reported event - never an independent verification."""
    anchor = context.get("event_anchor") or {}
    anchor_class = anchor.get("anchor_class")
    quote = anchor.get("quote") or ""
    if not anchor_class:
        return {"status": "NO_EVENT_REPORTED", "anchor_class": None,
                "basis": "no qualifying event anchor survived validation",
                "independently_verified": False}
    if _adjudicated_conduct(quote):
        return {"status": REPORTED_FINDING, "anchor_class": anchor_class,
                "basis": "the anchor reports a decision or finding by an institution",
                "independently_verified": False}
    if anchor_class == ALLEGED_CONDUCT:
        return {"status": REPORTED_ALLEGATION, "anchor_class": anchor_class,
                "basis": "the anchor reports or alleges conduct",
                "independently_verified": False}
    return {"status": REPORTED_EVENT, "anchor_class": anchor_class,
            "basis": "the anchor names an event the post reports",
            "independently_verified": False}


def evidence_claim_status(quote):
    """Whether one type's supporting excerpt alleges conduct or reports a finding."""
    if not isinstance(quote, str) or not quote.strip():
        return UNSPECIFIED
    if _adjudicated_conduct(quote):
        return REPORTED_FINDING
    if _has(quote, ALLEGATION_CUES):
        return REPORTED_ALLEGATION
    return REPORTED_EVENT


def fold_screening(assessment):
    """The three-way fold, extended once by ``C4_SCREENING_DERIVATION_20261229_2``.

    The frozen fold decides POSSIBLE and NEEDS_CONTEXT from the possible types and the
    UNDETERMINED questions. A type the answer marked NEEDS_CONTEXT - a specific act described,
    the post's own support missing - reaches neither, so it falls to NONE. On a relevant post
    that is the framework's "an allegation that cannot be properly characterized", and it is
    folded to NEEDS_CONTEXT here. The earlier fold's own result is kept as ``base_version`` so
    a reader can see both.
    """
    base = derive(assessment.get("screening"), assessment.get("possible_types"),
                  assessment.get("relevance"))
    folded = dict(base, derivation_version=FOLD_VERSION, base_version=base["derivation_version"])
    if folded["status"] != NONE:
        return folded
    relevance = (assessment.get("relevance") or {}).get("relevance")
    pending = sorted(code for code, state in (assessment.get("screening") or {}).items()
                     if state == NEEDS_CONTEXT)
    if relevance == "RELEVANT" and pending:
        folded.update(status=NEEDS_CONTEXT, needs_context_types=pending,
                      reason="the post is electorally relevant and %s could not be "
                             "characterised from the post" % ", ".join(pending))
    return folded


def screening_block(assessment, relevance_label):
    """Every violation type's state, the three-way fold, and the evidence behind each type."""
    folded = fold_screening(assessment)
    labels = violation_labels()
    evidence = assessment.get("screening_evidence") or {}
    types = {}
    for code in VIOLATIONS:
        status = (assessment.get("screening") or {}).get(code)
        row = {"status": status}
        if status in (POSSIBLE, NEEDS_CONTEXT):
            quote = evidence.get(code)
            row.update(label=labels[code]["name_en"], definition=labels[code]["definition"],
                       exclusion=labels[code]["exclusion"], evidence=quote,
                       claim_status=evidence_claim_status(quote),
                       uncertainty=(["the post does not support this type from its own "
                                     "wording"] if status == NEEDS_CONTEXT else []))
            if code == "V99":
                row["evidence_source"] = "OTHERS_BLOCK"
        elif status == "UNDETERMINED":
            row["uncertainty"] = ["a screening question could not be decided"]
        types[code] = row
    counts = Counter(row["status"] for row in types.values())
    claims = Counter(row.get("claim_status") for row in types.values()
                     if row.get("claim_status"))
    if folded["status"] == NONE:
        no_category = ("every applicable screening question was answered negatively; no "
                       "category is recorded")
    elif folded["status"] == NEEDS_CONTEXT:
        no_category = ("an allegation is described but not characterised; no specific "
                       "category is recorded")
    else:
        no_category = None
    return {
        "derivation_version": folded["derivation_version"],
        "base_derivation_version": folded["base_version"],
        "needs_context_types": folded.get("needs_context_types") or [],
        "status": folded["status"],
        "reason": folded["reason"],
        "possible_types": folded["possible_types"],
        "undetermined": folded["undetermined"],
        "relevance_read": folded["relevance"],
        "types": types,
        "counts": {state: counts.get(state, 0) for state in
                   ("POSSIBLE", "NEEDS_CONTEXT", "UNDETERMINED", "NO_INDICATION",
                    "NOT_APPLICABLE")},
        "claim_status_counts": {state: claims.get(state, 0) for state in
                                (REPORTED_ALLEGATION, REPORTED_FINDING, REPORTED_EVENT,
                                 UNSPECIFIED)},
        "no_category_reason": no_category,
        "screening_questions": dict(SCREENING_QUESTIONS),
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": "V99",
                     "registry_status": labels["V99"]["status"]},
        "legal_status": assessment.get("legal_status", "NOT_ASSESSED"),
        "legal_classification": NOT_APPLICABLE,
        "violation_established": False,
    }


def outcome_block(relevance, event, geography, candidates, screening):
    """One outcome per assessed area, plus the roll-up that names the overall outcome."""
    return roll_up({
        "relevance": relevance_area(relevance),
        "event": event_area(event),
        "geography": geography_area(geography),
        "candidates": candidate_area(candidates),
        "screening": screening_area(screening, relevance.get("label")),
    })


def assemble(result, source, *, candidates=None, answers=None, authorized_review=None):
    """Wrap one validated C4 result in the unified record. Nothing is written or published.

    ``answers`` carries the twelve validated criterion answers (state, reasons, exact quote).
    ``assess`` fills it from the same run; a caller replaying a stored record passes the map it
    re-derived from that record's own wire answer, because the assessment block keeps only the
    states. ``authorized_review`` is a caller-supplied authorization record for a potential
    violation review; without it HR02 stays pending and HR03 cannot arise.
    """
    if not isinstance(result, dict) or result.get("contract") != WIRE_CONTRACT:
        raise ValueError("A validated %s result is required" % WIRE_CONTRACT)
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    assessment = result.get("assessment") or {}
    context = result.get("context") or {}
    candidates = candidates if candidates is not None else candidate_block(source, result)
    validate_candidate_block(candidates)
    relevance = relevance_block(assessment, answers)
    screening = screening_block(assessment, relevance["label"])
    event = {"anchor": context.get("event_anchor"),
             "anchor_status": context.get("anchor_status"),
             "anchor_note": context.get("anchor_note"),
             "anchor_checks_version": context.get("anchor_checks_version"),
             "claim_status": claim_status(context),
             "dates": context.get("dates") or [],
             "incident_dates": context.get("incident_dates") or [],
             "activities": context.get("activities") or [],
             "rejected_unsupported": context.get("rejected_unsupported") or []}
    geography = context.get("geography") or {}
    missing = missing_information(relevance, screening, candidates, event, geography)
    review = review_block(relevance, screening, candidates, event, geography, missing,
                          authorized_review=authorized_review)
    phase2 = plan(relevance, event, geography, screening, candidates, missing, review)
    outcome = outcome_block(relevance, event, geography, candidates, screening)
    record = {
        "contract": CONTRACT,
        "status": "DRAFT_OFFLINE_ONLY",
        "active": False,
        "source": {"text": source, "length": len(source),
                   "input_stream": candidates["input_stream"],
                   "instruction_injection": instruction_injection(source)},
        "framework": dict(FRAMEWORK),
        "outcome": outcome,
        "relevance": relevance,
        "event": event,
        "geography": geography,
        "candidates": candidates,
        "screening": screening,
        "review": review,
        "phase2": phase2,
        "unknowns": missing,
        "critical_missing": critical_missing(missing),
        "versions": {"unified": CONTRACT,
                     "c4_wire": result.get("contract"),
                     "c4_context": context.get("geo_checks_version"),
                     "relevance_evidence": EVIDENCE_KIND_VERSION,
                     "screening_derivation": screening["derivation_version"],
                     "screening_base_derivation": screening["base_derivation_version"],
                     "candidate_involvement": INVOLVEMENT_VERSION,
                     "outcome": OUTCOME_VERSION,
                     "review_recommendation": REVIEW_RECOMMENDATION_VERSION,
                     "phase2_plan": PLAN_VERSION,
                     "framework": FRAMEWORK["document_id"],
                     "registry_version": result.get("registry_version"),
                     "registry_digest": result.get("registry_digest")},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "human_verification_required": True,
    }
    validate_unified(record)
    return record


def failed_record(source, error, *, stage="VALIDATION", diagnostics=None):
    """A technical failure, recorded as a technical status and never as a review case.

    A validation rejection, a provider error or a broken adapter produces this record instead
    of an exception escaping into a caller that would read an empty assessment as "nothing
    found". It carries no relevance, no screening and no review reason: the framework's HR
    codes are officer-review matters, and a technical failure is not one.
    """
    return {
        "contract": CONTRACT,
        "status": FAILED,
        "active": False,
        "technical_status": {"status": FAILED, "stage": stage,
                             "error": type(error).__name__,
                             "detail": str(error)[:500],
                             "diagnostics": list(diagnostics or []),
                             "review_reason_raised": False},
        "source": {"text": source if isinstance(source, str) else "",
                   "length": len(source) if isinstance(source, str) else 0,
                   "instruction_injection": instruction_injection(source)},
        "framework": dict(FRAMEWORK),
        "outcome": roll_up({"technical": area(FAILED, "the assessment could not be produced")}),
        "relevance": None,
        "event": None,
        "geography": None,
        "candidates": None,
        "screening": None,
        "review": {"version": REVIEW_RECOMMENDATION_VERSION,
                   "taxonomy_source": FRAMEWORK["document_id"],
                   "reasons": [], "pending_authorization": [], "review_required": False,
                   "automatic_referral": False, "internal_recommendation_only": True,
                   "review_task_created": False, "human_review_module_touched": False,
                   "rule": "a technical failure is not an officer-review case"},
        "phase2": {"version": PLAN_VERSION, "status": "SKIPPED", "triggers": [],
                   "execution_allowed": False, "provider_calls_executed": 0,
                   "reason": "no assessment to continue"},
        "unknowns": [],
        "critical_missing": [],
        "versions": {"unified": CONTRACT, "outcome": OUTCOME_VERSION,
                     "review_recommendation": REVIEW_RECOMMENDATION_VERSION,
                     "phase2_plan": PLAN_VERSION,
                     "framework": FRAMEWORK["document_id"]},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "human_verification_required": False,
    }


def validate_unified(record):
    """Refuse a record whose new fields are placeholders rather than evidence-backed facts."""
    if record.get("contract") != CONTRACT:
        raise ValueError("Wrong unified assessment contract")
    relevance = record.get("relevance") or {}
    if set(relevance.get("criteria") or {}) != set(ER + BR):
        raise ValueError("Exactly twelve criterion results required")
    for code, row in relevance["criteria"].items():
        if row.get("state") not in ("YES", "NO", "UNDETERMINED"):
            raise ValueError("Invalid criterion state at %s" % code)
        if row.get("evidence_kind") not in EVIDENCE_KINDS:
            raise ValueError("Invalid evidence kind at %s" % code)
        if row["state"] == "YES" and not row.get("quote"):
            raise ValueError("A YES criterion needs its supporting excerpt: %s" % code)
        if row.get("quote") and row["quote"] not in record["source"]["text"]:
            raise ValueError("Criterion excerpt is not a source excerpt: %s" % code)
    screening = record.get("screening") or {}
    if set(screening.get("types") or {}) != set(VIOLATIONS):
        raise ValueError("Every violation type needs a state")
    if screening.get("status") not in (POSSIBLE, NEEDS_CONTEXT, NONE):
        raise ValueError("Invalid screening status")
    for code in screening["possible_types"]:
        row = screening["types"][code]
        if row.get("evidence_source") == "OTHERS_BLOCK":
            # The catch-all is answered by the others block, whose three quotes the frozen
            # validator validates but does not retain per type. The row says so instead of
            # carrying an empty field that would read as "no evidence".
            continue
        if not row.get("evidence"):
            raise ValueError("A possible type needs its supporting excerpt: %s" % code)
        if row.get("claim_status") not in (REPORTED_ALLEGATION, REPORTED_FINDING,
                                           REPORTED_EVENT, UNSPECIFIED):
            raise ValueError("A possible type needs its claim status: %s" % code)
    candidates = record.get("candidates") or {}
    validate_candidate_block(candidates)
    validate_review(record.get("review") or {})
    validate_plan(record.get("phase2") or {})
    outcome = record.get("outcome") or {}
    if outcome.get("status") not in STATUSES:
        raise ValueError("Invalid overall outcome")
    if outcome.get("status") == FAILED:
        raise ValueError("A validated record cannot carry a failed outcome")
    if set(outcome.get("areas") or {}) != {"relevance", "event", "geography", "candidates",
                                           "screening"}:
        raise ValueError("Every assessed area needs an outcome")
    missing = record.get("unknowns") or []
    if record.get("critical_missing") != critical_missing(missing):
        raise ValueError("critical_missing must be the essential rows of unknowns")
    if record.get("publication_allowed") or record.get("violation_established"):
        raise ValueError("The unified record is advisory only")
    return True


def assess(source, parsed, *, candidate_rows=(), cache=None, resolver=None,
           stream="SOCIAL_LISTENING", identity_context=None, channel=None, diagnostics=None,
           authorized_review=None):
    """Raw post + one C4 wire answer -> the unified record. No provider, database or network."""
    diagnostics = diagnostics if diagnostics is not None else []
    answers = {}
    result = validate_phase1_c4(parsed, source, cache, diagnostics, answers=answers)
    candidates = candidate_block(source, result, candidate_rows=candidate_rows,
                                 resolver=resolver, identity_context=identity_context,
                                 channel=channel, stream=stream)
    record = assemble(result, source, candidates=candidates, answers=answers,
                      authorized_review=authorized_review)
    record["diagnostics"] = list(diagnostics)
    return record


def assess_or_fail(source, parsed, **kwargs):
    """``assess`` with a technical-failure record instead of an exception.

    Callers that must never lose a post - a batch replay, a queue worker, a canary - use this
    so a rejected answer is recorded as ``FAILED`` with its diagnostics, not dropped and not
    mistaken for a clean assessment.
    """
    try:
        return assess(source, parsed, **kwargs)
    except ValueError as exc:
        return failed_record(source, exc, stage="VALIDATION",
                             diagnostics=kwargs.get("diagnostics"))


__all__ = ["CONTRACT", "FOLD_VERSION", "EVIDENCE_KIND_VERSION", "FRAMEWORK",
           "REVIEW_RECOMMENDATION_VERSION", "PLAN_VERSION", "OUTCOME_VERSION",
           "assess", "assess_or_fail", "assemble", "failed_record", "validate_unified",
           "relevance_block", "screening_block", "outcome_block", "claim_status",
           "evidence_claim_status", "evidence_kind", "fold_screening", "violation_labels",
           "registry_hint", "instruction_injection", "missing_information"]
