"""One unified C4 assessment record: relevance, event, geography, candidates, screening, review.

The C4 answer already carries the twelve relevance criteria with a verbatim quote each, the
typed event anchor, the six-role geography and the four-question screening for 24 named
violation types plus the ``others`` catch-all. Three things were never put in one place:

* the three-way screening fold (``c4_screening_derivation_20261228``) ran only in scripts;
* the candidate block was missing entirely - C4 wrote ``candidates: []``;
* no review recommendation existed, because the repository has no HR01-HR03 taxonomy at all.

This module assembles those into one versioned record and adds nothing to the prompt, the wire
schema, the cache identity or any frozen reference. A stored C4 answer keeps its own contract;
the unified record wraps it under ``C4_UNIFIED_ASSESSMENT_20261229_1``, so historical outputs,
preflights and benchmarks stay valid and no provider answer is reused under a new identity.

What is derived here, and by which version:

* ``C4_EVIDENCE_KIND_20261229_1`` - one evidence kind per criterion, read from the criterion's
  own validated quote: EXPLICIT, ALLEGATION, OPINION, BACKGROUND, or NONE/INSUFFICIENT when
  the answer carries no quote. It never changes the criterion state; it tells a reviewer what
  kind of statement carried it.
* ``C4_SCREENING_DERIVATION_20261228_1`` - the existing POSSIBLE / NEEDS_CONTEXT / NONE fold,
  now attached to the record instead of living in a script.
* ``C4_CANDIDATE_INVOLVEMENT_20261229_1`` - the candidate block, built by
  ``assessment_candidate_involvement_20261229`` from the registry and the answer's evidence.
* ``C4_REVIEW_RECOMMENDATION_20261229_1`` - standalone HR01/HR02/HR03 recommendations.

**Framework discrepancy, stated rather than invented.** The finalized BAWASLU AI Assessment
Framework PDF is not in this repository (``docs/qa`` holds unrelated QA PDFs), and the strings
HR01, HR02 and HR03 appear nowhere in code or documentation. The review codes below are
therefore declared from the repository's established review semantics - identity/attribution
review (``CANDIDATE_ATTRIBUTION_REVIEW``), unresolved screening (``UNRESOLVED_SCREENING``) and
potential-violation review (``POTENTIAL_VIOLATION``) in ``assessment_lifecycle_v13`` - and
marked ``PENDING_FRAMEWORK_CONFIRMATION``. If the PDF defines HR01-HR03 differently, the
mapping in ``REVIEW_REASONS`` is the single place to change, and the record's
``review.taxonomy_source`` says which state it was written under.

Nothing here refers, triggers or writes the Human Review module. ``automatic_referral`` is
false, ``human_review_module_touched`` is false and ``publication_authorized`` is false.
"""
import json
from collections import Counter
from pathlib import Path

from .assessment_context_c4_20261225 import (
    ALLEGED_CONDUCT, WIRE_CONTRACT, _adjudicated_conduct, _has, _plain, validate_phase1_c4,
)
from .assessment_candidate_involvement_20261229 import (
    INVOLVEMENT_VERSION, candidate_block, validate_candidate_block,
)
from .assessment_methodology_20261207 import ER, BR, VIOLATIONS
from .geography import REGENCIES
from .c4_screening_derivation_20261228 import derive
from .c4_screening_derivation_20261228 import NEEDS_CONTEXT, NONE, POSSIBLE

CONTRACT = "C4_UNIFIED_ASSESSMENT_20261229_1"
EVIDENCE_KIND_VERSION = "C4_EVIDENCE_KIND_20261229_1"
REVIEW_RECOMMENDATION_VERSION = "C4_REVIEW_RECOMMENDATION_20261229_1"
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
                   "terlapor", "dilaporkan", "menurut keterangan")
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

REVIEW_TAXONOMY_SOURCE = "DECLARED_PENDING_FRAMEWORK_CONFIRMATION"
REVIEW_REASONS = (
    {"code": "HR01", "label": "IDENTITY_OR_ATTRIBUTION_UNCERTAINTY",
     "why": "a candidate mention could not be resolved to one registry identity, or the "
            "post's attribution of a person to the reported event is unresolved",
     "human_action": "confirm the person's identity and their relationship to the reported "
                     "event before any downstream use"},
    {"code": "HR02", "label": "CLASSIFICATION_UNCERTAINTY",
     "why": "the post is relevant but a relevance criterion, a screening question, the event "
            "anchor or a location could not be decided",
     "human_action": "resolve the undecided field from the source post and any authorized "
                     "reference before the record is relied on"},
    {"code": "HR03", "label": "POTENTIAL_VIOLATION_VERIFICATION",
     "why": "the answer screened at least one violation type as possible",
     "human_action": "verify the reported conduct, the applicable rule and the party involved; "
                     "screening is not a finding"},
)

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
    _LABELS = {row["id"]: {"name_en": row.get("name_en") or row["label"],
                           "name_id": row.get("name_id"),
                           "definition": row.get("definition_en") or row.get("definition"),
                           "exclusion": row.get("exclusion_en") or row.get("exclusion"),
                           "status": row.get("status")}
               for row in records}
    return _LABELS


def _whole(value):
    import re
    return r"(?<!\w)" + r"\W+".join(re.escape(word) for word in _plain(value).split()) + r"(?!\w)"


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
        return {"status": "REPORTED_FINDING", "anchor_class": anchor_class,
                "basis": "the anchor reports a decision or finding by an institution",
                "independently_verified": False}
    if anchor_class == ALLEGED_CONDUCT:
        return {"status": "REPORTED_ALLEGATION", "anchor_class": anchor_class,
                "basis": "the anchor reports or alleges conduct",
                "independently_verified": False}
    return {"status": "REPORTED_EVENT", "anchor_class": anchor_class,
            "basis": "the anchor names an event the post reports",
            "independently_verified": False}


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
            row.update(label=labels[code]["name_en"], definition=labels[code]["definition"],
                       exclusion=labels[code]["exclusion"], evidence=evidence.get(code))
            if code == "V99":
                row["evidence_source"] = "OTHERS_BLOCK"
        types[code] = row
    counts = Counter(row["status"] for row in types.values())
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
        "screening_questions": dict(SCREENING_QUESTIONS),
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": "V99",
                     "registry_status": labels["V99"]["status"]},
        "legal_status": assessment.get("legal_status", "NOT_ASSESSED"),
        "violation_established": False,
    }


def registry_hint(mention):
    """Why an unresolved place may be unresolved, when the registry has the other type.

    A post that writes "Kota Bulukumba" names a city the registry does not have: Bulukumba is
    ``73.02 Kabupaten Bulukumba``. The resolver is right to leave it unresolved - mapping a city
    mention onto a kabupaten would invent a place - but an unresolved location with no reason
    is a dead end for a reviewer. This reports the row that does exist, without changing any
    mapping, so the discrepancy is visible per post instead of only in a document.
    """
    plain = _plain(mention)
    for prefix, opposite in (("kota", "kabupaten"), ("kabupaten", "kota")):
        if not plain.startswith(prefix + " "):
            continue
        rest = plain[len(prefix):].strip()
        for row in REGENCIES:
            name = _plain(row.get("name"))
            if name.startswith(opposite + " ") and name[len(opposite):].strip() == rest:
                return {"mention": mention, "registry_name": row.get("name"),
                        "regency_city_code": str(row.get("code")),
                        "province_code": str(row.get("province_code")),
                        "note": "the registry has no %s named %r; only %r, so the mention "
                                "stays unresolved and no mapping is invented"
                                % (prefix, rest, row.get("name"))}
    return None


def _excerpts(*values):
    found = []
    for value in values:
        if isinstance(value, str) and value.strip() and value not in found:
            found.append(value)
    return found


def review_block(relevance, screening, candidates, context):
    """Standalone HR01/HR02/HR03 recommendations, each backed by what triggered it."""
    reasons = []
    identity_status = (candidates or {}).get("status")
    unresolved_identity = identity_status in ("AMBIGUOUS", "INFERRED", "MIXED", "UNIDENTIFIED")
    if unresolved_identity or (candidates or {}).get("requires_identity_review"):
        reasons.append({
            "code": "HR01", "label": REVIEW_REASONS[0]["label"], "why": REVIEW_REASONS[0]["why"],
            "fields": ["candidates.status", "candidates.candidates[].identity_status"],
            "candidates": [{"candidate_id": row.get("candidate_id"),
                            "canonical_name": row.get("canonical_name"),
                            "identity_status": row.get("identity_status"),
                            "possible_candidate_ids": row.get("possible_candidate_ids")}
                           for row in (candidates or {}).get("candidates") or []
                           if row.get("identity_status") != "MATCHED"],
            "locations": [],
            "excerpts": _excerpts(*[role.get("quote") for row in
                                    (candidates or {}).get("candidates") or []
                                    for role in row.get("roles") or []]),
            "uncertainty": ["identity_status=%s" % identity_status],
            "human_action": REVIEW_REASONS[0]["human_action"],
        })
    undecided = [code for code, row in relevance["criteria"].items()
                 if row["state"] == "UNDETERMINED"]
    geography = context.get("geography") or {}
    unresolved_locations = list(geography.get("unknown_locations") or [])
    anchor_status = context.get("anchor_status")
    if (screening["status"] == NEEDS_CONTEXT or undecided
            or anchor_status == "UNRESOLVED" or unresolved_locations):
        reasons.append({
            "code": "HR02", "label": REVIEW_REASONS[1]["label"], "why": REVIEW_REASONS[1]["why"],
            "fields": _excerpts(*(["relevance.criteria.%s" % code for code in undecided]
                                  + (["screening"] if screening["status"] == NEEDS_CONTEXT else [])
                                  + (["context.anchor_status"] if anchor_status == "UNRESOLVED"
                                     else [])
                                  + (["geography.unknown_locations"]
                                     if unresolved_locations else []))),
            "candidates": [],
            "locations": unresolved_locations,
            "excerpts": _excerpts(*[relevance["criteria"][code]["quote"] for code in undecided]),
            "uncertainty": _excerpts(
                *(["screening=%s" % screening["status"]] if screening["status"] == NEEDS_CONTEXT
                  else []),
                *(["anchor_status=%s" % anchor_status] if anchor_status == "UNRESOLVED" else []),
                *["location unresolved: %s" % name for name in unresolved_locations]),
            "human_action": REVIEW_REASONS[1]["human_action"],
        })
    if screening["possible_types"]:
        reasons.append({
            "code": "HR03", "label": REVIEW_REASONS[2]["label"], "why": REVIEW_REASONS[2]["why"],
            "fields": ["screening.possible_types"],
            "candidates": [],
            "locations": [],
            "excerpts": _excerpts(*[screening["types"][code]["evidence"]
                                    for code in screening["possible_types"]]),
            "uncertainty": ["screening is not a finding; the applicable rule is not assessed"],
            "human_action": REVIEW_REASONS[2]["human_action"],
        })
    return {
        "version": REVIEW_RECOMMENDATION_VERSION,
        "taxonomy_source": REVIEW_TAXONOMY_SOURCE,
        "reasons": reasons,
        "review_required": bool(reasons),
        "automatic_referral": False,
        "human_review_module_touched": False,
        "human_decision_owned_by": "DEVELOPER_2_GOVERNANCE",
    }


def unknowns(relevance, screening, candidates, context):
    """Everything the record could not settle, named by field, so nothing is silently empty."""
    found = []
    for code, row in relevance["criteria"].items():
        if row["state"] == "UNDETERMINED":
            found.append({"field": "relevance.criteria.%s" % code,
                          "detail": "criterion undetermined", "excerpt": row["quote"]})
    for code, row in screening["types"].items():
        if row["status"] in ("NEEDS_CONTEXT", "UNDETERMINED"):
            found.append({"field": "screening.types.%s" % code,
                          "detail": "screening state %s" % row["status"],
                          "excerpt": row.get("evidence")})
    for name in (context.get("geography") or {}).get("unknown_locations") or []:
        row = {"field": "geography.unknown_locations", "detail": name, "excerpt": None}
        hint = registry_hint(name)
        if hint:
            row["registry_hint"] = hint
        found.append(row)
    if context.get("anchor_status") == "UNRESOLVED":
        found.append({"field": "context.anchor_status", "detail": "event anchor unresolved",
                      "excerpt": (context.get("event_anchor") or {}).get("quote")})
    for row in (candidates or {}).get("candidates") or []:
        if row.get("identity_status") != "MATCHED":
            found.append({"field": "candidates.%s" % (row.get("canonical_name")
                                                      or row.get("identity_status")),
                          "detail": "identity %s" % row.get("identity_status"),
                          "excerpt": (row.get("roles") or [{}])[0].get("quote")})
    if (candidates or {}).get("unregistered_person_extraction") == "NOT_IMPLEMENTED":
        found.append({"field": "candidates.unregistered_person_extraction",
                      "detail": "unregistered persons are not extracted deterministically",
                      "excerpt": None})
    return found


def assemble(result, source, *, candidates=None, answers=None):
    """Wrap one validated C4 result in the unified record. Nothing is written or published.

    ``answers`` carries the twelve validated criterion answers (state, reasons, exact quote).
    ``assess`` fills it from the same run; a caller replaying a stored record passes the map it
    re-derived from that record's own wire answer, because the assessment block keeps only the
    states.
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
    record = {
        "contract": CONTRACT,
        "status": "DRAFT_OFFLINE_ONLY",
        "active": False,
        "source": {"text": source, "length": len(source),
                   "input_stream": candidates["input_stream"]},
        "relevance": relevance,
        "event": {"anchor": context.get("event_anchor"),
                  "anchor_status": context.get("anchor_status"),
                  "anchor_note": context.get("anchor_note"),
                  "anchor_checks_version": context.get("anchor_checks_version"),
                  "claim_status": claim_status(context),
                  "dates": context.get("dates") or [],
                  "activities": context.get("activities") or []},
        "geography": context.get("geography") or {},
        "candidates": candidates,
        "screening": screening,
        "review": review_block(relevance, screening, candidates, context),
        "versions": {"unified": CONTRACT,
                     "c4_wire": result.get("contract"),
                     "c4_context": context.get("geo_checks_version"),
                     "relevance_evidence": EVIDENCE_KIND_VERSION,
                     "screening_derivation": screening["derivation_version"],
                     "screening_base_derivation": screening["base_derivation_version"],
                     "candidate_involvement": INVOLVEMENT_VERSION,
                     "review_recommendation": REVIEW_RECOMMENDATION_VERSION,
                     "registry_version": result.get("registry_version"),
                     "registry_digest": result.get("registry_digest")},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "human_verification_required": True,
    }
    record["unknowns"] = unknowns(relevance, screening, candidates, context)
    validate_unified(record)
    return record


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
    candidates = record.get("candidates") or {}
    validate_candidate_block(candidates)
    review = record.get("review") or {}
    if review.get("version") != REVIEW_RECOMMENDATION_VERSION:
        raise ValueError("Review recommendation version missing")
    codes = [row["code"] for row in review.get("reasons") or []]
    if len(codes) != len(set(codes)):
        raise ValueError("A review reason is duplicated")
    for row in review.get("reasons") or []:
        if row["code"] not in [reason["code"] for reason in REVIEW_REASONS]:
            raise ValueError("Unknown review reason: %s" % row["code"])
        if not row.get("fields") and not row.get("candidates"):
            raise ValueError("A review reason must name the field it concerns")
    if review.get("automatic_referral") or review.get("human_review_module_touched"):
        raise ValueError("Review recommendations must stay standalone")
    if record.get("publication_allowed") or record.get("violation_established"):
        raise ValueError("The unified record is advisory only")
    return True


def assess(source, parsed, *, candidate_rows=(), cache=None, resolver=None, stream="SOCIAL_LISTENING",
           identity_context=None, channel=None, diagnostics=None):
    """Raw post + one C4 wire answer -> the unified record. No provider, database or network."""
    diagnostics = diagnostics if diagnostics is not None else []
    answers = {}
    result = validate_phase1_c4(parsed, source, cache, diagnostics, answers=answers)
    candidates = candidate_block(source, result, candidate_rows=candidate_rows,
                                 resolver=resolver, identity_context=identity_context,
                                 channel=channel, stream=stream)
    record = assemble(result, source, candidates=candidates, answers=answers)
    record["diagnostics"] = list(diagnostics)
    return record
