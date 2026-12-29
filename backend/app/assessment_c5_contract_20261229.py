"""Successor model-output contract C5: C4's answer plus actors, type claims and confidence.

C4 asks for relevance, a typed event anchor, six-role geography and a four-question screening
for 24 named violation types. Three things it never asks for are the reason the assessment
could not name a person or interpret a claim on its own:

* **An actor block.** C4 has no field for a person, so candidate identity is derived
  deterministically from the officer-approved registry. A person who is not registered, or who
  is named only by a description, cannot be found at all.
* **A per-type claim.** C4 gives one quote per shortlisted type, so whether that quote alleges
  conduct, reports an official finding, discusses misconduct or teaches about it is inferred
  from cue words. The model can say which it is, and which reported act the type refers to.
* **Confidence.** C4 asks for no confidence value anywhere, so no record may report one.

``PHASE1_CONTEXT_20261229_C5`` is C4 plus exactly those three blocks. Nothing else in the wire
shape changes: the twelve criteria, the screening questions, the others block, the event anchor,
the dates, the six geographic roles and the support list are C4's own and are validated by C4's
own frozen validator. The C4 prompt, its schema, its cache identity and every frozen reference
are untouched, so a stored C4 answer keeps its contract and no provider answer is reused under a
new identity.

The contract deliberately stops where the model's authority stops:

* an actor is a **mention in the source**, never a verdict - the backend resolves the canonical
  registry identity and no field here may assert political affiliation, motive, guilt or a
  legal finding;
* a type claim is a **source-supported proposal**, never a finding - ``reported_act`` says what
  the post reports was done, and ``claim_nature`` says what kind of statement carried it;
* a person mentioned in a post is not thereby an alleged actor: the model states the
  relationship it read, and the backend downgrades an unsupported one.

``C5_CONTRACT_20261229_3`` adds exactly one optional field to a type claim: ``taxonomy_gap``,
the model's explanation of why the reported conduct falls outside the 24 named R03 types. It
exists because ``V99`` Others may only be proposed with a stated taxonomy gap, and the version-2
claim shape had nowhere to put one. The extension is additive and compatibility-protected: a
version-2 claim (no ``taxonomy_gap``) still validates, and the claim interpreter refuses to
accept ``V99`` from it, so an old answer can never produce a catch-all category. The C4 wire
contract, the C4 prompt, the C4 schema and every frozen reference are unchanged.

Versions:

    wire contract   PHASE1_CONTEXT_20261229_C5
    contract        C5_CONTRACT_20261229_3
    prompt          LAYER1_PROMPT_20261229_12
    adapter C5->C4  C5_TO_C4_ADAPTER_20261229_3
    adapter C4->C5  C4_TO_C5_COMPATIBILITY_20261229_1

The two adapters are explicit and one-way each. ``to_c4`` turns a C5 answer into the C4 answer
it extends so the frozen validator, the unified C4 assembler and every historical comparison
keep working. ``from_c4`` turns a stored C4 answer into the C5 shape with its actor and claim
blocks marked ``NOT_ASSESSED_C4_COMPATIBILITY`` - a C4 result is never silently presented as a
fully assessed C5 result.
"""
import copy

from .assessment_context_c4_20261225 import (
    WIRE_CONTRACT as C4_WIRE_CONTRACT,
    strict_wire_schema as _c4_strict_schema,
    wire_schema as _c4_wire_schema,
)
from .assessment_methodology_20261207 import VIOLATIONS
from .assessment_phase1_contract_20261207 import _object as _obj

CONTRACT = "PHASE1_CONTEXT_20261229_C5"
CONTRACT_VERSION = "C5_CONTRACT_20261229_3"
PROMPT_VERSION = "LAYER1_PROMPT_20261229_12"
ADAPTER_VERSION = "C5_TO_C4_ADAPTER_20261229_3"
C4_COMPATIBILITY_VERSION = "C4_TO_C5_COMPATIBILITY_20261229_1"
SUPERSEDES = C4_WIRE_CONTRACT

# The model's own vocabulary, mapped onto the seven derived roles so a consumer reads one
# vocabulary. A relationship outside this map is rejected rather than guessed at.
ACTOR_RELATIONSHIPS = {
    "MENTIONED": "MENTIONED",
    "DISCUSSED": "SUBJECT_OF_DISCUSSION",
    "PARTICIPANT": "ACTIVITY_PARTICIPANT",
    "AFFECTED": "AFFECTED_INDIVIDUAL",
    "ALLEGED_ACTOR": "ALLEGED_ACTOR",
    "ALLEGATION_SUBJECT": "SUBJECT_OF_ALLEGATION",
    "CRITICISED": "SUBJECT_OF_CRITICISM",
}

# What kind of statement carried a proposed type. The six the milestone names, and nothing
# else: an alleged act, an officially reported finding, a general discussion of misconduct,
# training or educational material, a hypothetical example, and an unclear or unsupported
# allegation.
ALLEGATION = "ALLEGATION"
OFFICIAL_FINDING = "OFFICIAL_FINDING"
GENERAL_DISCUSSION = "GENERAL_DISCUSSION"
TRAINING_OR_EDUCATION = "TRAINING_OR_EDUCATION"
HYPOTHETICAL = "HYPOTHETICAL"
UNCLEAR = "UNCLEAR"
CLAIM_NATURES = (ALLEGATION, OFFICIAL_FINDING, GENERAL_DISCUSSION, TRAINING_OR_EDUCATION,
                 HYPOTHETICAL, UNCLEAR)

HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"
NOT_APPLICABLE = "NOT_APPLICABLE"
CONFIDENCE_STATES = (HIGH, MEDIUM, LOW, NOT_APPLICABLE)

ACTOR_KEYS = ("mention", "quote", "identity_hint", "relationship", "event_ref", "confidence")
TYPE_CLAIM_KEYS = ("code", "claim_nature", "quote", "reported_act", "event_ref", "actors")
# Version 3 adds the V99 taxonomy gap. A version-2 claim has no such field, which is why the
# claim interpreter accepts both shapes and refuses V99 from the older one.
TYPE_CLAIM_KEYS_V3 = TYPE_CLAIM_KEYS + ("taxonomy_gap",)
TYPE_CLAIM_KEY_SETS = (frozenset(TYPE_CLAIM_KEYS_V3), frozenset(TYPE_CLAIM_KEYS))
CONFIDENCE_KEYS = ("relevance", "geography", "screening", "actors")
C5_ONLY_KEYS = ("actors", "type_claims", "confidence")

MAX_ACTORS = 8
MAX_TYPE_CLAIMS = 8
MAX_ACTORS_PER_CLAIM = 4


def additions():
    """The C5-only blocks, described so a future prompt change is reviewable on its own."""
    return {
        "actors": {
            "description": "public people the post names, with the relationship the source "
                           "states; never an affiliation, motive or finding",
            "maxItems": MAX_ACTORS,
            "items": {
                "mention": "the name exactly as the post writes it",
                "quote": "verbatim source excerpt naming the person",
                "identity_hint": "the role, office or ballot reference the post itself states; "
                                 "empty when the post states none",
                "relationship": "one of " + ", ".join(sorted(ACTOR_RELATIONSHIPS)),
                "event_ref": "the event this person is tied to: the anchor value, a reported "
                             "activity's mention, or empty when the post reports no event",
                "confidence": "HIGH, MEDIUM or LOW",
            },
        },
        "type_claims": {
            "description": "source-supported proposals, one per violation type, with the "
                           "reported act and the nature of the statement that carried it",
            "maxItems": MAX_TYPE_CLAIMS,
            "items": {
                "code": "one of " + ", ".join(VIOLATIONS),
                "claim_nature": ", ".join(CLAIM_NATURES),
                "quote": "verbatim source excerpt carrying the claim",
                "reported_act": "what the post reports was done; never a legal conclusion",
                "event_ref": "the event the claim belongs to, or empty",
                "actors": "the mentions from the actor block that this claim is about",
                "taxonomy_gap": "V99 only: why the reported conduct falls outside every named "
                                "type; empty for a named type",
            },
        },
        "confidence": {
            "description": "the model's own confidence per block; NOT_APPLICABLE when the post "
                           "carries nothing to judge",
            "keys": list(CONFIDENCE_KEYS),
            "values": list(CONFIDENCE_STATES),
        },
    }


def _blocks_schema():
    text = {"type": "string"}
    actor = _obj({"mention": text, "quote": text, "identity_hint": text,
                  "relationship": {"type": "string", "enum": sorted(ACTOR_RELATIONSHIPS)},
                  "event_ref": text,
                  "confidence": {"type": "string", "enum": sorted(CONFIDENCE_STATES)}})
    claim = _obj({"code": {"type": "string", "enum": list(VIOLATIONS)},
                  "claim_nature": {"type": "string", "enum": list(CLAIM_NATURES)},
                  "quote": text, "reported_act": text, "event_ref": text,
                  "actors": {"type": "array", "items": text}, "taxonomy_gap": text})
    confidence = _obj({key: {"type": "string", "enum": sorted(CONFIDENCE_STATES)}
                       for key in CONFIDENCE_KEYS})
    return {"actors": {"type": "array", "items": actor},
            "type_claims": {"type": "array", "items": claim},
            "confidence": confidence}


def wire_schema(strict=False):
    """The C5 wire schema: the C4 schema, the C5 contract enum and the three added blocks."""
    schema = copy.deepcopy(_c4_strict_schema() if strict else _c4_wire_schema())
    schema["properties"]["contract"]["enum"] = [CONTRACT]
    schema["properties"].update(_blocks_schema())
    schema["required"] = list(schema["properties"])
    return schema


def strict_wire_schema():
    """The provider-enforced form of :func:`wire_schema`."""
    return wire_schema(strict=True)


def _text(value, field, limit=200, allow_empty=False):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("%s needs a bounded string" % field)
    if not allow_empty and not value.strip():
        raise ValueError("%s needs a non-empty string" % field)
    return value.strip()


def validate_c5(parsed, source, diagnostics=None):
    """Structural check of the C5-only blocks against the post they claim to quote.

    Every excerpt must be a verbatim slice of the source, every relationship and claim nature
    must come from the contract's vocabulary, every proposed type must be a registry identity,
    and every mention a claim names must be a mention the actor block actually carries. A
    failure raises: a malformed C5 block is a contract rejection, not a partially usable
    answer. ``diagnostics`` receives the tolerated normalisations (a duplicate actor or claim
    row) instead of dropping them silently.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    if not isinstance(parsed, dict):
        raise ValueError("A C5 answer must be an object")
    if parsed.get("contract") != CONTRACT:
        raise ValueError("Wrong C5 contract: %r" % (parsed.get("contract"),))
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")

    actors = parsed.get("actors")
    if not isinstance(actors, list) or len(actors) > MAX_ACTORS:
        raise ValueError("actors must be a list of at most %d entries" % MAX_ACTORS)
    checked = []
    seen = set()
    for row in actors:
        if not isinstance(row, dict) or set(row) != set(ACTOR_KEYS):
            raise ValueError("an actor needs exactly %s" % ", ".join(ACTOR_KEYS))
        mention = _text(row["mention"], "actor.mention", 120)
        quote = _text(row["quote"], "actor.quote", 400)
        if quote not in source:
            raise ValueError("actor quote is not a source excerpt: %r" % mention)
        if mention not in quote:
            raise ValueError("actor mention is not inside its own quote: %r" % mention)
        if row["relationship"] not in ACTOR_RELATIONSHIPS:
            raise ValueError("unknown actor relationship: %r" % (row["relationship"],))
        if row["confidence"] not in CONFIDENCE_STATES:
            raise ValueError("unknown confidence: %r" % (row["confidence"],))
        key = (mention, quote, row["relationship"])
        if key in seen:
            diagnostics.append({"code": "C5_DUPLICATE_ACTOR", "path": "actors",
                                "detail": "duplicate actor row ignored: %r" % (mention,)})
            continue
        seen.add(key)
        checked.append({"mention": mention, "quote": quote,
                        "relationship": row["relationship"],
                        "involvement": ACTOR_RELATIONSHIPS[row["relationship"]],
                        "identity_hint": _text(row["identity_hint"], "actor.identity_hint",
                                               200, allow_empty=True),
                        "event_ref": _text(row["event_ref"], "actor.event_ref", 300,
                                           allow_empty=True),
                        "confidence": row["confidence"]})

    claims = parsed.get("type_claims")
    if not isinstance(claims, list) or len(claims) > MAX_TYPE_CLAIMS:
        raise ValueError("type_claims must be a list of at most %d entries" % MAX_TYPE_CLAIMS)
    mentions = {row["mention"] for row in checked}
    checked_claims = []
    seen_codes = set()
    for row in claims:
        if not isinstance(row, dict) or frozenset(row) not in TYPE_CLAIM_KEY_SETS:
            raise ValueError("a type claim needs exactly %s" % ", ".join(TYPE_CLAIM_KEYS_V3))
        code = row["code"]
        if code not in VIOLATIONS:
            raise ValueError("type claim is not a registry identity: %r" % (code,))
        if row["claim_nature"] not in CLAIM_NATURES:
            raise ValueError("unknown claim nature at %s: %r" % (code, row["claim_nature"]))
        quote = _text(row["quote"], "type_claims.%s.quote" % code, 600)
        if quote not in source:
            raise ValueError("type claim quote is not a source excerpt: %s" % code)
        if code in seen_codes:
            diagnostics.append({"code": "C5_DUPLICATE_TYPE_CLAIM", "path": "type_claims",
                                "detail": "duplicate claim for %s ignored" % code})
            continue
        seen_codes.add(code)
        named = row["actors"]
        if not isinstance(named, list) or len(named) > MAX_ACTORS_PER_CLAIM:
            raise ValueError("type claim actors must be a list of at most %d mentions"
                             % MAX_ACTORS_PER_CLAIM)
        kept = []
        for mention in named:
            mention = _text(mention, "type_claims.%s.actors" % code, 120)
            if mention in mentions:
                kept.append(mention)
            else:
                diagnostics.append({"code": "C5_CLAIM_ACTOR_NOT_IN_BLOCK",
                                    "path": "type_claims.%s.actors" % code,
                                    "detail": "mention %r is not in the actor block and was "
                                              "dropped" % (mention,)})
        checked_claims.append({"code": code, "claim_nature": row["claim_nature"],
                               "quote": quote,
                               "reported_act": _text(row["reported_act"],
                                                     "type_claims.%s.reported_act" % code, 300),
                               "event_ref": _text(row["event_ref"],
                                                  "type_claims.%s.event_ref" % code, 300,
                                                  allow_empty=True),
                               "actors": kept,
                               # Empty on a version-2 claim, which is how the claim
                               # interpreter knows a V99 proposal states no taxonomy gap.
                               "taxonomy_gap": _text(row.get("taxonomy_gap", ""),
                                                     "type_claims.%s.taxonomy_gap" % code, 400,
                                                     allow_empty=True)})

    confidence = parsed.get("confidence")
    if not isinstance(confidence, dict):
        raise ValueError("confidence must be an object")
    if set(confidence) != set(CONFIDENCE_KEYS):
        raise ValueError("confidence needs exactly %s" % ", ".join(CONFIDENCE_KEYS))
    for key, state in confidence.items():
        if state not in CONFIDENCE_STATES:
            raise ValueError("unknown confidence at %s: %r" % (key, state))

    return {"contract": CONTRACT, "contract_version": CONTRACT_VERSION,
            "actors": checked, "type_claims": checked_claims,
            "confidence": dict(confidence)}


def to_c4(parsed, source, diagnostics=None):
    """A C5 answer -> the C4 answer it extends, plus the validated C5-only blocks.

    The C4 answer is the input with the C5-only keys removed and the contract enum set to C4's
    own, so the frozen validator sees exactly the contract it was written for. Nothing is
    inferred in either direction: a C4 field is never filled from an actor block, and an actor
    is never written into ``context`` or ``assessment``.
    """
    blocks = validate_c5(parsed, source, diagnostics)
    answer = {key: value for key, value in parsed.items() if key not in C5_ONLY_KEYS}
    answer["contract"] = C4_WIRE_CONTRACT
    return {"answer": answer,
            "c5": dict(blocks, adapter_version=ADAPTER_VERSION, supersedes=SUPERSEDES,
                       source_contract=parsed.get("contract"))}


def from_c4(c4_answer, source=None):
    """A stored C4 answer -> the C5 shape, with the C5-only blocks explicitly NOT_ASSESSED.

    This is the compatibility adapter the unified engine uses when it is handed a historical
    C4 result. The answer part is the C4 answer unchanged; the actor and claim blocks say
    ``NOT_ASSESSED_C4_COMPATIBILITY`` with the reason, so no reader can mistake a C4 record for
    one that interpreted actors or claims. Nothing is filled in from C4's own fields: a person
    is never reconstructed from a quote and a type is never re-derived here.
    """
    if not isinstance(c4_answer, dict) or c4_answer.get("contract") != C4_WIRE_CONTRACT:
        raise ValueError("A stored %s answer is required" % C4_WIRE_CONTRACT)
    reason = ("a %s answer carries no actor block and no per-type claim; the C5 blocks are "
              "not assessed for it" % C4_WIRE_CONTRACT)
    return {"answer": c4_answer,
            "c5": {"contract": CONTRACT, "contract_version": CONTRACT_VERSION,
                   "adapter_version": C4_COMPATIBILITY_VERSION,
                   "source_contract": C4_WIRE_CONTRACT,
                   "compatibility_status": "NOT_ASSESSED_C4_COMPATIBILITY",
                   "compatibility_reason": reason,
                   "actors": [], "type_claims": [],
                   "confidence": {key: NOT_APPLICABLE for key in CONFIDENCE_KEYS}}}


def unregistered_mentions(blocks):
    """The actors C4 could not have found, so the data boundary is visible per answer."""
    return [{"mention": row["mention"], "involvement": row["involvement"],
             "identity_hint": row["identity_hint"], "quote": row["quote"],
             "event_ref": row["event_ref"], "source": "MODEL_ACTOR_BLOCK_C5"}
            for row in blocks.get("actors") or []]


def identifiers():
    """Every version a C5 request records, read from the objects that own them."""
    from .assessment_context_c4_20261225 import identifiers as c4_identifiers

    loaded = c4_identifiers()
    loaded.update({"contract": CONTRACT, "wire_contract": CONTRACT,
                   "prompt_version": PROMPT_VERSION,
                   "c5_contract_version": CONTRACT_VERSION,
                   "c5_adapter": ADAPTER_VERSION})
    return loaded


__all__ = ["CONTRACT", "CONTRACT_VERSION", "PROMPT_VERSION", "ADAPTER_VERSION",
           "C4_COMPATIBILITY_VERSION", "SUPERSEDES", "ACTOR_RELATIONSHIPS", "CLAIM_NATURES",
           "CONFIDENCE_STATES", "ACTOR_KEYS", "TYPE_CLAIM_KEYS", "TYPE_CLAIM_KEYS_V3",
           "TYPE_CLAIM_KEY_SETS", "CONFIDENCE_KEYS",
           "C5_ONLY_KEYS", "MAX_ACTORS", "MAX_TYPE_CLAIMS", "additions", "wire_schema",
           "strict_wire_schema", "validate_c5", "to_c4", "from_c4", "unregistered_mentions",
           "identifiers"]
