"""Successor model-output contract C5: design plus a compatible adapter to frozen C4.

The unified assessment needs three things the frozen C4 wire contract never asks for, and this
module states that boundary instead of pretending the answer contains them:

* **An actor block.** C4 has no field for a person, so candidate identity is today derived
  deterministically from the officer-approved registry. A person who is not registered, or who
  is named only by a description, cannot be found at all.
* **A per-type claim status.** C4 gives one quote per shortlisted type, so whether that quote
  alleges conduct or reports a finding is inferred from cue words. The model could say it.
* **Confidence.** C4 asks for no confidence value anywhere, so no record may report one.

``PHASE1_CONTEXT_20261229_C5`` adds exactly those three blocks and nothing else. It is a
**design plus adapter**, not a live contract: no prompt, no schema and no cache identity in the
C4 path changes, no paid request uses C5, and the frozen C4 answer stays what every stored run
and benchmark holds. ``to_c4`` turns a C5 answer into the C4 answer it extends, so the existing
validator, the unified assembler and every historical comparison keep working; the C5-only
blocks come back separately and are never silently folded into a C4 field.

``C5_TO_C4_ADAPTER_20261229_1``.
"""

CONTRACT = "PHASE1_CONTEXT_20261229_C5"
ADAPTER_VERSION = "C5_TO_C4_ADAPTER_20261229_1"
SUPERSEDES = "PHASE1_CONTEXT_20261225_C4"

# The model's own vocabulary, mapped onto the seven derived roles so a consumer reads one
# vocabulary. An actor the model describes with a relationship outside this map is rejected
# rather than guessed at.
ACTOR_RELATIONSHIPS = {
    "MENTIONED": "MENTIONED",
    "DISCUSSED": "SUBJECT_OF_DISCUSSION",
    "PARTICIPANT": "ACTIVITY_PARTICIPANT",
    "AFFECTED": "AFFECTED_INDIVIDUAL",
    "ALLEGED_ACTOR": "ALLEGED_ACTOR",
    "ALLEGATION_SUBJECT": "SUBJECT_OF_ALLEGATION",
    "CRITICISED": "SUBJECT_OF_CRITICISM",
}
CLAIM_STATES = ("ALLEGATION", "REPORTED_FINDING", "REPORTED_EVENT", "UNSPECIFIED")
CONFIDENCE_STATES = ("HIGH", "MEDIUM", "LOW")
ACTOR_KEYS = ("mention", "quote", "relationship", "identity_hint", "confidence")
C5_ONLY_KEYS = ("actors", "type_claims", "confidence", "contract_version")


def wire_schema():
    """The C5-only blocks, described so a future prompt change is reviewable on its own.

    The rest of the schema is C4's, unchanged: C5 is C4 plus these three blocks, so a reviewer
    reads the diff rather than a rewritten contract.
    """
    return {
        "contract": CONTRACT,
        "supersedes": SUPERSEDES,
        "adapter": ADAPTER_VERSION,
        "additions": {
            "actors": {"type": "array", "maxItems": 8, "items": {
                "type": "object", "required": list(ACTOR_KEYS),
                "properties": {
                    "mention": {"type": "string"},
                    "quote": {"type": "string",
                              "description": "verbatim source excerpt naming the person"},
                    "relationship": {"type": "string", "enum": sorted(ACTOR_RELATIONSHIPS)},
                    "identity_hint": {"type": "string",
                                      "description": "role, office or ballot reference the "
                                                     "post states; never a guess"},
                    "confidence": {"type": "string", "enum": list(CONFIDENCE_STATES)}}}},
            "type_claims": {"type": "object",
                            "description": "per violation type, the kind of claim its own "
                                           "supporting excerpt carries",
                            "additionalProperties": {"type": "string",
                                                     "enum": list(CLAIM_STATES)}},
            "confidence": {"type": "object", "additionalProperties": {
                "type": "string", "enum": list(CONFIDENCE_STATES)}},
        },
        "unchanged": ["relevance", "screening", "others", "context"],
    }


def _text(value, field, limit=200):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("%s needs a bounded non-empty string" % field)
    return value.strip()


def validate_c5(parsed, source):
    """Structural check of the C5-only blocks against the post they claim to quote."""
    if not isinstance(parsed, dict):
        raise ValueError("A C5 answer must be an object")
    actors = parsed.get("actors") or []
    if not isinstance(actors, list) or len(actors) > 8:
        raise ValueError("actors must be a list of at most eight entries")
    checked = []
    for row in actors:
        if not isinstance(row, dict) or set(row) != set(ACTOR_KEYS):
            raise ValueError("an actor needs exactly %s" % ", ".join(ACTOR_KEYS))
        mention = _text(row["mention"], "actor.mention")
        quote = _text(row["quote"], "actor.quote", 400)
        if quote not in source:
            raise ValueError("actor quote is not a source excerpt: %r" % mention)
        if row["relationship"] not in ACTOR_RELATIONSHIPS:
            raise ValueError("unknown actor relationship: %r" % (row["relationship"],))
        if row["confidence"] not in CONFIDENCE_STATES:
            raise ValueError("unknown confidence: %r" % (row["confidence"],))
        checked.append({"mention": mention, "quote": quote,
                        "relationship": row["relationship"],
                        "involvement": ACTOR_RELATIONSHIPS[row["relationship"]],
                        "identity_hint": _text(row["identity_hint"], "actor.identity_hint"),
                        "confidence": row["confidence"]})
    claims = parsed.get("type_claims") or {}
    if not isinstance(claims, dict):
        raise ValueError("type_claims must be an object")
    for code, state in claims.items():
        if state not in CLAIM_STATES:
            raise ValueError("unknown claim state at %s: %r" % (code, state))
    confidence = parsed.get("confidence") or {}
    if not isinstance(confidence, dict):
        raise ValueError("confidence must be an object")
    for field, state in confidence.items():
        if state not in CONFIDENCE_STATES:
            raise ValueError("unknown confidence at %s: %r" % (field, state))
    return {"actors": checked, "type_claims": dict(claims),
            "confidence": dict(confidence)}


def to_c4(parsed, source):
    """A C5 answer -> the C4 answer it extends, plus the C5-only blocks.

    The C4 answer is the input with the C5-only keys removed, so every C4 field keeps its own
    value and the frozen validator sees exactly the contract it was written for. Nothing is
    inferred in either direction: a C4 field is never filled from an actor block, and an actor
    is never written into ``context`` or ``assessment``.
    """
    if not isinstance(parsed, dict):
        raise ValueError("A C5 answer must be an object")
    blocks = validate_c5(parsed, source)
    answer = {key: value for key, value in parsed.items() if key not in C5_ONLY_KEYS}
    return {"answer": answer, "c5": dict(blocks, adapter_version=ADAPTER_VERSION,
                                         contract=CONTRACT, supersedes=SUPERSEDES)}


def unregistered_mentions(blocks):
    """The actors C4 could not have found, so the data boundary is visible per answer."""
    return [{"mention": row["mention"], "involvement": row["involvement"],
             "identity_hint": row["identity_hint"], "quote": row["quote"],
             "source": "MODEL_ACTOR_BLOCK_C5"}
            for row in blocks.get("actors") or []]
