"""C5 actor identification: model mentions resolved against the approved candidate registry.

The C4 pipeline could only find people the registry already knew, because the frozen C4 wire
contract has no field for a person. C5 asks the model for the people the post names, and this
module does the part the model may not do: decide who they are.

Three authorities are kept apart and never merged:

* **The model reads the post.** ``mention``, ``quote``, ``identity_hint``, ``relationship`` and
  ``event_ref`` are what the answer says. A mention is recorded as the post writes it.
* **The backend resolves identity.** ``CandidateResolver`` matches the observed mention against
  the officer-approved registry snapshot - official name, approved aliases and nicknames,
  verified contest ballots - and returns MATCHED, AMBIGUOUS, INFERRED, UNIDENTIFIED or
  UNREGISTERED. Nothing here creates, merges or approves an identity, and an unresolved name
  keeps its own status instead of being guessed at.
* **The backend validates the relationship.** A role that asserts conduct is checked against
  the quote the answer supplied: ``ALLEGED_ACTOR`` needs an allegation cue *and* a conduct cue
  in the same excerpt, with the name before the cue, or it is downgraded to
  ``SUBJECT_OF_ALLEGATION``. ``ACTIVITY_PARTICIPANT`` needs the reported activity it is tied to
  to name the person. Every downgrade is recorded with its reason, so a reviewer sees what the
  model claimed and what the pipeline accepted.

A person named in a post is never an alleged actor by proximity: the model has to state the
relationship and the excerpt has to carry it. No field here records a political affiliation,
a motive, guilt or a legal finding, and an account link proves an account, never authorship.

Every actor is associated with **one** event - the anchor or one reported activity - or with
none. Where a post reports several events, an actor is not attached to all of them, and an
official account's authorship does not make the account owner a participant in anything.

``C5_ACTOR_RESOLUTION_20261229_1``.
"""
import json

from .assessment_c5_contract_20261229 import ACTOR_RELATIONSHIPS
from .assessment_candidate_involvement_20261229 import (
    ACTIVITY_PARTICIPANT, AFFECTED_INDIVIDUAL, ALLEGED_ACTOR, INVOLVEMENT_ORDER, MENTIONED,
    SUBJECT_OF_ALLEGATION, SUBJECT_OF_CRITICISM, SUBJECT_OF_DISCUSSION, STREAMS,
    _status_basis,
)
from .assessment_context_c4_20261225 import WIRE_CONTRACT as C4_WIRE_CONTRACT
from .assessment_context_c4_20261225 import _has, _plain
from .candidate_identity_v13 import CandidateResolver

ACTOR_VERSION = "C5_ACTOR_RESOLUTION_20261229_1"
CONTRACT = "BAWASLU_C5_ACTORS_20261229_1"
PROVENANCE = "OFFICER_APPROVED_REGISTRY_SNAPSHOT"

# Cue words, kept narrow on purpose: an unfamiliar synonym loses a role instead of inventing
# one. They only ever validate a relationship the model already asserted.
ALLEGATION_CUES = ("diduga", "dituduh", "dituding", "menuduh", "menuding", "dugaan",
                   "terduga", "terlapor", "dilaporkan", "alleged", "accused", "suspected")
CONDUCT_CUES = ("membagi", "membagikan", "memberikan", "memberi", "menerima", "melakukan",
                "menjanjikan", "mengarahkan", "meminta", "memaksa", "mengancam", "membayar",
                "menyerahkan", "menggunakan", "memanfaatkan", "memobilisasi", "mengumpulkan",
                "distributed", "gave", "received", "promised", "threatened", "paid",
                "bribed", "intimidated", "mobilised", "mobilized")

# How the identity decision is described in the record.
DECISIONS = {
    "MATCHED": "RESOLVED_TO_REGISTRY_IDENTITY",
    "AMBIGUOUS": "PRESERVED_AMBIGUOUS",
    "INFERRED": "PROPOSAL_ONLY_NOT_APPLIED",
    "UNIDENTIFIED": "PRESERVED_INDETERMINATE",
    "UNREGISTERED": "PRESERVED_UNREGISTERED",
    "NO_CANDIDATE": "PRESERVED_UNREGISTERED",
}

EVENT_ANCHOR = "EVENT_ANCHOR"
REPORTED_ACTIVITY = "REPORTED_ACTIVITY"
EVENT_STATUSES = ("ANCHORED_EVENT", "REPORTED_ACTIVITY", "UNRESOLVED_REFERENCE",
                  "NO_EVENT_REFERENCE")
# A C4 answer carries no actor block, so its actor section is not "no candidate named": it was
# never asked. The status says so instead of leaving an empty list to be misread.
NOT_ASSESSED = "NOT_ASSESSED"


def events(result):
    """The post's events as the validated answer already established them.

    The anchor is one event; each reported activity is another. Nothing new is derived: a
    post with no anchor and no activity has no event, and an actor may then carry no event.
    """
    context = result.get("context") or {}
    rows = []
    anchor = context.get("event_anchor")
    if isinstance(anchor, dict) and isinstance(anchor.get("value"), str) and anchor["value"]:
        rows.append({"id": EVENT_ANCHOR, "kind": EVENT_ANCHOR, "value": anchor["value"],
                     "quote": anchor.get("quote"),
                     "anchor_class": anchor.get("anchor_class")})
    for index, activity in enumerate(context.get("activities") or []):
        rows.append({"id": "ACTIVITY:%d" % index, "kind": REPORTED_ACTIVITY,
                     "value": activity.get("mention"), "quote": activity.get("quote"),
                     "activity_type": activity.get("activity_type")})
    return rows


def _event_for(reference, rows):
    """The one event a reference names, or an explicit unresolved result.

    A reported activity is checked before the anchor, because the anchor usually summarises
    one of the activities: a person named inside a reported activity belongs to that activity,
    not to the summary of it.
    """
    if not reference:
        return {"ref": "", "id": None, "status": "NO_EVENT_REFERENCE",
                "basis": "the actor is not tied to any reported event"}
    plain_ref = _plain(reference)
    ordered = ([row for row in rows if row["kind"] == REPORTED_ACTIVITY]
               + [row for row in rows if row["kind"] != REPORTED_ACTIVITY])
    for row in ordered:
        for value in (row.get("value"), row.get("quote")):
            if isinstance(value, str) and value and _plain(value) == plain_ref:
                return {"ref": reference, "id": row["id"],
                        "status": ("ANCHORED_EVENT" if row["kind"] == EVENT_ANCHOR
                                   else "REPORTED_ACTIVITY"),
                        "kind": row["kind"],
                        "basis": "the reference matches the validated %s"
                                 % ("event anchor" if row["kind"] == EVENT_ANCHOR
                                    else "reported activity")}
    return {"ref": reference, "id": None, "status": "UNRESOLVED_REFERENCE",
            "basis": "the reference matches no validated event anchor or reported activity"}


def _hint_supported(hint, quote):
    if not hint:
        return True
    return _plain(hint) in _plain(quote)


def _identity(resolver, row, identity_context=None):
    """Resolve one observed mention through the existing resolver. Never creates identity."""
    reference = ({"mention": row["mention"], "quote": row["mention"],
                  "relationship": "MENTIONED"},)
    return resolver.resolve(row["mention"], reference, election_context=identity_context)


def _roles(row, event, rows, diagnostics):
    """The roles the model asserted, each validated against its own excerpt.

    ``MENTIONED`` is always present: the post names the person. Anything stronger keeps the
    model's relationship when the excerpt supports it and is downgraded with a recorded reason
    when it does not - never silently kept and never silently dropped.
    """
    # A validated C5 block already carries the mapped role; a caller may also pass the model's
    # own vocabulary, so both are accepted and the record always stores the mapped one.
    model_role = ACTOR_RELATIONSHIPS.get(row["involvement"], row["involvement"])
    quote = row["quote"]
    roles = [{"role": MENTIONED, "basis": "the post names the person",
              "asserted_by": "C5_MODEL_ACTOR_BLOCK",
              "validated_by": ACTOR_VERSION}]
    accepted = model_role
    reason = "the model's relationship is kept; it asserts no finding"
    if model_role == ALLEGED_ACTOR:
        allegation = _has(quote, ALLEGATION_CUES)
        conduct = _has(quote, CONDUCT_CUES)
        plain_quote = _plain(quote)
        at = plain_quote.find(_plain(row["mention"]))
        cue_at = plain_quote.find(_plain(allegation)) if allegation else -1
        if allegation and conduct and at >= 0 and cue_at >= 0 and at < cue_at:
            reason = ("allegation cue %r and conduct cue %r share the excerpt, with the name "
                      "before the cue" % (allegation, conduct))
        else:
            accepted = SUBJECT_OF_ALLEGATION
            diagnostics.append({
                "code": "C5_ALLEGED_ACTOR_UNSUPPORTED", "path": "actors",
                "detail": "the excerpt does not carry an allegation and a conduct cue with the "
                          "name as their subject; recorded as SUBJECT_OF_ALLEGATION",
                "value": row["mention"], "original_state": ALLEGED_ACTOR,
                "final_state": accepted})
            reason = ("the excerpt does not support the person as the actor; the person is "
                      "the subject of the allegation, not its actor")
    elif model_role == ACTIVITY_PARTICIPANT:
        activity = next((item for item in rows if item["id"] == event.get("id")
                         and item["kind"] == REPORTED_ACTIVITY), None)
        if activity is None or _plain(row["mention"]) not in _plain(activity.get("quote") or ""):
            accepted = MENTIONED
            diagnostics.append({
                "code": "C5_PARTICIPANT_NOT_IN_ACTIVITY", "path": "actors",
                "detail": "the tied event is not a reported activity naming the person; "
                          "participation is not established",
                "value": row["mention"], "original_state": ACTIVITY_PARTICIPANT,
                "final_state": accepted})
            reason = "no reported activity names the person, so no participation is recorded"
        else:
            reason = "named inside reported %s" % activity.get("activity_type")
    if accepted != MENTIONED:
        roles.append({"role": accepted, "basis": reason,
                      "asserted_by": "C5_MODEL_ACTOR_BLOCK",
                      "validated_by": ACTOR_VERSION})
    if accepted != model_role:
        roles[-1]["model_relationship"] = model_role
    roles.sort(key=lambda item: INVOLVEMENT_ORDER.index(item["role"]))
    return roles, accepted


def actor_block(source, blocks, result, *, candidate_rows=(), resolver=None,
                stream="SOCIAL_LISTENING", channel=None, identity_context=None,
                diagnostics=None):
    """Identify the people the C5 answer names and validate each relationship.

    ``blocks`` is the validated C5 actor list (``assessment_c5_contract_20261229``);
    ``candidate_rows`` is the read-only registry snapshot. Nothing is written back: this never
    creates an identity, approves an alias or links an account.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    if stream not in STREAMS:
        raise ValueError("Unknown assessment input stream: %r" % (stream,))
    resolver = resolver or CandidateResolver(tuple(candidate_rows or ()))
    rows = events(result)
    by_event = {row["id"]: {"id": row["id"], "kind": row["kind"], "value": row.get("value"),
                            "quote": row.get("quote"), "actors": [], "roles": {}}
                for row in rows}
    actors = []
    decisions = []
    for row in blocks:
        identity = _identity(resolver, row, identity_context)
        entry = (identity.get("candidates") or [{}])[0] if identity.get("candidates") else {}
        status = entry.get("identity_status") or identity.get("status") or "UNREGISTERED"
        candidate_id = entry.get("candidate_id")
        possible = entry.get("possible_candidate_ids") or []
        methods = [ref.get("method") for ref in entry.get("references") or []
                   if ref.get("method")]
        event = _event_for(row["event_ref"], rows)
        roles, primary = _roles(row, event, rows, diagnostics)
        hint_ok = _hint_supported(row["identity_hint"], row["quote"])
        if not hint_ok:
            diagnostics.append({"code": "C5_IDENTITY_HINT_UNSUPPORTED", "path": "actors",
                                "detail": "the stated role/office is not in the excerpt and "
                                          "was dropped", "value": row["mention"]})
        actors.append({
            "mention": row["mention"],
            "canonical_name": entry.get("canonical_name"),
            "candidate_id": candidate_id,
            "identity_status": status,
            "identity_decision": DECISIONS.get(status, "PRESERVED_INDETERMINATE"),
            "possible_candidate_ids": list(possible),
            "matching_methods": sorted({method for method in methods if method}),
            "identity_resolved_by": PROVENANCE if resolver.rows else "NO_REGISTRY_SNAPSHOT",
            "quote": row["quote"],
            "identity_hint": row["identity_hint"] if hint_ok else "",
            "identity_hint_supported": hint_ok,
            "source_attribution": "POST_TEXT",
            "model_relationship": row["involvement"],
            "roles": roles,
            "primary_role": primary,
            "event": event,
            "confidence": row["confidence"],
            "unresolved_reason": (None if status == "MATCHED" else
                                  "identity is %s and only an authorized officer can resolve it"
                                  % status),
        })
        decisions.append({"mention": row["mention"],
                          "canonical_name": entry.get("canonical_name"),
                          "decision": DECISIONS.get(status, "PRESERVED_INDETERMINATE"),
                          "identity_status": status,
                          "candidate_id": candidate_id,
                          "possible_candidate_ids": list(possible),
                          "method": (sorted({m for m in methods if m}) or [None])[0],
                          "decided_by": ACTOR_VERSION})
        if event["id"] in by_event:
            by_event[event["id"]]["actors"].append(row["mention"])
            by_event[event["id"]]["roles"][row["mention"]] = [item["role"] for item in roles]
    actors.sort(key=lambda item: (item["canonical_name"] or item["mention"], item["mention"]))
    statuses = {row["identity_status"] for row in actors}
    status = ("NO_CANDIDATE" if not actors else
              "MIXED" if len(statuses) > 1 else next(iter(statuses)))
    unresolved = [{"mention": row["mention"], "identity_status": row["identity_status"],
                   "reason": row["unresolved_reason"]}
                  for row in actors if row["identity_status"] != "MATCHED"]
    return {
        "contract": CONTRACT,
        "version": ACTOR_VERSION,
        "input_stream": stream,
        "status": status,
        "status_basis": _status_basis(status, len(resolver.rows)),
        "registry_row_count": len(resolver.rows),
        "registry_provenance": PROVENANCE if resolver.rows else "NO_REGISTRY_SNAPSHOT",
        "actor_extraction": "MODEL_C5_ACTOR_BLOCK",
        "actors": actors,
        "candidate_decisions": decisions,
        "events": [by_event[key] for key in by_event],
        "unresolved": unresolved,
        "counts": {"actors": len(actors),
                   "resolved": sum(1 for row in actors
                                   if row["identity_status"] == "MATCHED"),
                   "unresolved": len(unresolved),
                   "events": len(by_event)},
        "canonical_candidate_ids": sorted({row["candidate_id"] for row in actors
                                           if row["candidate_id"]}),
        "roles_are_model_asserted": True,
        "roles_validated_by_backend": True,
        "affiliation_inferred": False,
        "guilt_or_legal_finding_asserted": False,
        "involvement_legally_verified": False,
        "publication_authorized": False,
    }


def unassessed_block(reason, *, stream="SOCIAL_LISTENING"):
    """The actor section of a record built from a C4 answer: not asked, not empty."""
    if stream not in STREAMS:
        raise ValueError("Unknown assessment input stream: %r" % (stream,))
    return {
        "contract": CONTRACT, "version": ACTOR_VERSION, "input_stream": stream,
        "status": NOT_ASSESSED,
        "status_basis": reason or ("a %s answer carries no actor block, so no person was "
                                   "asked for" % C4_WIRE_CONTRACT),
        "registry_row_count": 0, "registry_provenance": "NO_REGISTRY_SNAPSHOT",
        "actor_extraction": "NOT_ASKED_C4_COMPATIBILITY",
        "actors": [], "candidate_decisions": [], "events": [], "unresolved": [],
        "counts": {"actors": 0, "resolved": 0, "unresolved": 0, "events": 0},
        "canonical_candidate_ids": [],
        "roles_are_model_asserted": False, "roles_validated_by_backend": True,
        "affiliation_inferred": False, "guilt_or_legal_finding_asserted": False,
        "involvement_legally_verified": False, "publication_authorized": False,
    }


def validate_actor_block(block):
    """Reject an actor block that is not evidence-backed, so no placeholder can ship."""
    if block.get("contract") != CONTRACT or block.get("version") != ACTOR_VERSION:
        raise ValueError("Wrong C5 actor contract")
    if block.get("input_stream") not in STREAMS:
        raise ValueError("Unknown assessment input stream")
    if not isinstance(block.get("actors"), list):
        raise ValueError("Actor list required")
    if block.get("status") == NOT_ASSESSED:
        if block["actors"]:
            raise ValueError("A NOT_ASSESSED actor block cannot carry actors")
        return True
    if block["counts"]["actors"] != len(block["actors"]):
        raise ValueError("Actor count does not match the list")
    if not isinstance(block.get("registry_row_count"), int):
        raise ValueError("The registry snapshot size must be recorded")
    if block.get("roles_are_model_asserted") is not True:
        raise ValueError("C5 roles come from the model and must say so")
    if block.get("involvement_legally_verified") or block.get("guilt_or_legal_finding_asserted"):
        raise ValueError("An actor block never asserts a finding")
    for row in block["actors"]:
        if not row.get("quote"):
            raise ValueError("Every actor needs its source excerpt")
        if row.get("identity_status") not in DECISIONS:
            raise ValueError("Unknown identity status: %r" % (row.get("identity_status"),))
        if not any(role.get("role") == MENTIONED for role in row.get("roles") or []):
            raise ValueError("Every actor needs a MENTIONED role")
        if row["primary_role"] != row["roles"][0]["role"]:
            raise ValueError("The primary role must be the first role")
        for role in row["roles"]:
            if role.get("role") not in INVOLVEMENT_ORDER:
                raise ValueError("Unknown involvement role: %r" % (role.get("role"),))
            if role.get("validated_by") != ACTOR_VERSION:
                raise ValueError("An actor role carries a stale version")
        if row.get("event", {}).get("status") not in EVENT_STATUSES:
            raise ValueError("Unknown event status at %r" % (row.get("mention"),))
        if row["identity_status"] == "MATCHED" and not row.get("candidate_id"):
            raise ValueError("A matched identity needs a registry id")
        if row["identity_status"] in ("AMBIGUOUS", "INFERRED") and not row[
                "possible_candidate_ids"]:
            raise ValueError("An unresolved identity needs its possible candidate ids")
    return True


def registry_snapshot(db):
    """Read-only snapshot of the officer-approved candidate registry (shared with C4)."""
    from .assessment_candidate_involvement_20261229 import registry_snapshot as read_rows

    return read_rows(db)


def dumps(block):
    """A stable rendering for a persisted evaluation record."""
    return json.dumps(block, ensure_ascii=False, sort_keys=True, default=str)


__all__ = ["ACTOR_VERSION", "CONTRACT", "EVENT_STATUSES", "NOT_ASSESSED", "actor_block",
           "events", "unassessed_block", "validate_actor_block", "registry_snapshot", "dumps"]
