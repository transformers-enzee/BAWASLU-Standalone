"""C7 contextual enrichment contract: evidence bases, targets and the reference record.

C6 answers one question from the post alone, and it refuses every correction it cannot quote from
that post. That is correct for an assessment, and it is exactly why a post that never states where
a hearing happened cannot be completed by C6. C7 is a separate, optional capability that may add
context from an authorized external source - and it may never touch what C6 produced.

Four rules shape this contract:

* **A finding is not a correction.** C7 never rewrites the consolidated record. Its output is an
  ``enrichment`` block *beside* the C6 record, so the source-only assessment stays exactly as
  readable as it was, and a reader can always tell which claim came from which evidence.
* **Evidence has a basis.** ``SOURCE_EXPLICIT``, ``EXTERNALLY_VERIFIED``, ``INFERRED`` and
  ``UNRESOLVED`` are different claims. Only the first two may be presented as established; an
  ``INFERRED`` item is a hypothesis and is never rendered as a verified fact.
* **A venue is not a violation location.** An externally verified court venue answers where a
  proceeding happened. It never answers where an alleged electoral violation happened, and it may
  never populate the source-only ``province_regency`` attribution.
* **No evidence, no finding.** A target whose retrieval is unauthorized, unavailable, stale,
  ambiguous or contradicted is recorded as unresolved. It is never filled with a plausible guess.

``C7_ENRICHMENT_20261230_1``.
"""
import hashlib
import json

CONTRACT = "C7_ENRICHMENT_20261230_1"
INTERFACE_VERSION = "C6_TO_C7_20261230_1"
REFERENCE_VERSION = "C7_REFERENCE_20261230_1"
ENRICHMENT_VERSION = "C7_ENRICHMENT_EXEC_20261230_1"

# --- evidence bases -----------------------------------------------------------------------------

SOURCE_EXPLICIT = "SOURCE_EXPLICIT"
EXTERNALLY_VERIFIED = "EXTERNALLY_VERIFIED"
INFERRED = "INFERRED"
UNRESOLVED = "UNRESOLVED"
BASES = (SOURCE_EXPLICIT, EXTERNALLY_VERIFIED, INFERRED, UNRESOLVED)

# A basis that may be stated as established fact. INFERRED and UNRESOLVED may not.
ESTABLISHED_BASES = (SOURCE_EXPLICIT, EXTERNALLY_VERIFIED)

# --- plan and execution statuses ----------------------------------------------------------------

ELIGIBLE = "ELIGIBLE"
SKIPPED = "SKIPPED"
DEFERRED = "DEFERRED"

ENRICHED = "ENRICHED"
PARTIAL = "PARTIAL"
CONFLICTING = "CONFLICTING"
UNAVAILABLE = "UNAVAILABLE"
NOT_AUTHORIZED = "NOT_AUTHORIZED"
NO_TARGETS = "NO_TARGETS"
TECHNICAL_ERROR = "TECHNICAL_ERROR"

VERIFIED = "VERIFIED"
PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
REJECTED = "REJECTED"
VERIFICATION_STATES = (VERIFIED, PARTIALLY_VERIFIED, CONFLICTING, UNRESOLVED, REJECTED)

RETRIEVED = "RETRIEVED"
CACHED = "CACHED"

# --- what C7 may and may not say ----------------------------------------------------------------

# Each target owns exactly one field. A finding that names any other field is rejected, so C7 can
# never smuggle a correction into the assessment through an enrichment path.
TARGETS = {
    "LOCATION_EVENT": {
        "field": "location.event_venue",
        "role": "HEARING_VENUE",
        "question": "where the hearing, proceeding or event the post describes took place",
        "material_when": "an event the post describes has no stated venue",
    },
    "LOCATION_INCIDENT_JURISDICTION": {
        "field": "location.incident_jurisdiction",
        "role": None,
        "question": "which administrative area the reported incident belongs to",
        "material_when": "the post names an incident place the registry cannot attribute",
    },
    "EVENT_DATE": {
        "field": "event.date",
        "role": None,
        "question": "the date of the event the post describes",
        "material_when": "the post describes an anchored event without a usable date",
    },
    "CLAIM_NATURE": {
        "field": "claim.nature",
        "role": None,
        "question": "whether the report describes an allegation or an official finding",
        "material_when": "the post attributes a claim without saying what kind of claim it is",
    },
    "IDENTITY_ALIAS": {
        "field": "identity.alias",
        "role": None,
        "question": "the registered identity behind a name the post gives",
        "material_when": "a named person or body is unresolved against the registry",
    },
    "OFFICIAL_DOCUMENT": {
        "field": "reference.document",
        "role": None,
        "question": "the official document the reported matter is recorded in",
        "material_when": "the post reports an official process with no reference record",
    },
}
TARGET_ORDER = tuple(TARGETS)
ENRICHABLE_FIELDS = tuple(row["field"] for row in TARGETS.values())

# The source-only fields. C7 reads them and may never write them: the province attribution is the
# electoral reading of the post, and an externally verified venue is not evidence about it.
FORBIDDEN_PREFIXES = ("province_regency", "relevance", "screening", "candidates", "actors",
                      "geography", "references", "review", "outcome", "legal_status",
                      "violation_established", "publication_allowed")

# Bounded work: at most this many targets are planned, and the retrieval budget is separate.
MAX_TARGETS = 3

# --- the reference record -----------------------------------------------------------------------

# Every externally verified finding carries all of these. A missing field is a rejection, not a
# default: provenance that can be omitted cannot be trusted.
REQUIRED_REFERENCE = ("url", "publisher", "published_at", "retrieved_at", "excerpt", "subject",
                      "digest", "verification")


def forbidden(field):
    """True when C7 may not write this field at all."""
    text = str(field or "").strip()
    return not text or any(text == prefix or text.startswith(prefix + ".")
                           for prefix in FORBIDDEN_PREFIXES)


def digest(value):
    """A stable digest of a record or a piece of text."""
    if isinstance(value, str):
        text = value
    else:
        text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def reference_problems(reference):
    """Everything wrong with a reference record, as codes. Empty means complete."""
    ref = reference or {}
    problems = []
    for key in REQUIRED_REFERENCE:
        if not str(ref.get(key) or "").strip():
            problems.append("MISSING_%s" % key.upper())
    url = str(ref.get("url") or "")
    if url and not url.startswith("https://"):
        problems.append("REFERENCE_NOT_HTTPS")
    snapshot = str(ref.get("digest") or "")
    if snapshot and (len(snapshot) != 64 or any(char not in "0123456789abcdef" for char in snapshot)):
        problems.append("DIGEST_NOT_SHA256")
    verification = str(ref.get("verification") or "").upper()
    if verification and verification not in VERIFICATION_STATES:
        problems.append("INVALID_VERIFICATION_STATE")
    if verification in (REJECTED, CONFLICTING):
        problems.append("REFERENCE_NOT_USABLE")
    return problems


def finding(field, *, basis, value, reference=None, confidence="MEDIUM", role=None,
            place=None, note=""):
    """One enrichment finding, in the one shape the validator and the reader both expect."""
    return {"field": field, "basis": basis, "value": value, "role": role, "place": place,
            "reference": reference, "confidence": confidence, "note": note}


def rejected(field, code, detail, *, reference=None):
    """A refused finding, with the reason kept instead of the value."""
    return {"field": field, "code": code, "detail": detail,
            "reference": reference, "applied": False}


def hypothesis(field, value, note, *, confidence="LOW"):
    """An inferred item. Recorded so it is not lost, never presented as verified."""
    return {"field": field, "basis": INFERRED, "value": value, "note": note,
            "confidence": confidence, "presented_as_verified": False}


def empty_block(status, *, authorization=None, plan=None, diagnostics=None, reason=""):
    """The block a skipped, refused or failed enrichment produces. Always complete."""
    return {
        "contract": CONTRACT,
        "version": ENRICHMENT_VERSION,
        "interface": INTERFACE_VERSION,
        "reference_contract": REFERENCE_VERSION,
        "status": status,
        "reason": reason,
        "authorization": authorization,
        "plan": plan,
        "requests": [],
        "findings": [],
        "hypotheses": [],
        "rejected": [],
        "conflicts": [],
        "unresolved": [],
        "places": [],
        "provenance": {"contract": CONTRACT, "reference_contract": REFERENCE_VERSION,
                       "retrieval": "NONE", "paid_provider_request_authorized": False},
        "diagnostics": list(diagnostics or []),
        "automatic_referral": False,
        "human_review_module_touched": False,
        "source_only_untouched": True,
        "rule": ("C7 adds nothing to the assessment record: its findings live in this block, the "
                 "source-only record and the Phase 2 record stay exactly as consolidated"),
    }


def validate(block):
    """Reject a block that breaks a C7 guarantee. Raises ValueError, never returns a status."""
    if block.get("contract") != CONTRACT:
        raise ValueError("Not a C7 enrichment block")
    if block.get("automatic_referral") or block.get("human_review_module_touched"):
        raise ValueError("C7 must never trigger Human Review or Case Management")
    if block.get("provenance", {}).get("paid_provider_request_authorized"):
        raise ValueError("C7 never authorizes a paid provider request")
    if block.get("status") not in (ENRICHED, PARTIAL, CONFLICTING, UNAVAILABLE, NOT_AUTHORIZED,
                                  NO_TARGETS, TECHNICAL_ERROR):
        raise ValueError("Unknown C7 status: %r" % (block.get("status"),))
    for row in block.get("findings") or []:
        if row.get("field") not in ENRICHABLE_FIELDS:
            raise ValueError("C7 finding names a field it does not own: %r" % (row.get("field"),))
        if forbidden(row.get("field")):
            raise ValueError("C7 finding writes a source-only field: %r" % (row.get("field"),))
        if row.get("basis") not in ESTABLISHED_BASES:
            raise ValueError("A finding must rest on source or external evidence, not %r"
                             % (row.get("basis"),))
        problems = reference_problems(row.get("reference"))
        if problems:
            raise ValueError("C7 finding has an incomplete reference: %s" % ", ".join(problems))
    for row in block.get("hypotheses") or []:
        if row.get("presented_as_verified"):
            raise ValueError("An inferred item must never be presented as verified")
    if block.get("status") in (ENRICHED, PARTIAL) and not block.get("findings"):
        raise ValueError("An enriched block with no finding is not enriched")
    return block


def summary(block):
    """A one-line, reader-facing statement of what enrichment did."""
    status = block.get("status")
    if status == NOT_AUTHORIZED:
        return "contextual enrichment was not authorized, so nothing was retrieved"
    if status == UNAVAILABLE:
        return "contextual enrichment found no usable authoritative reference"
    if status == NO_TARGETS:
        return "the post left no contextual gap worth researching"
    if status in (ENRICHED, PARTIAL):
        return ("%d finding(s) from authorized external references; the source-only assessment is "
                "unchanged" % len(block.get("findings") or []))
    if status == CONFLICTING:
        return "authoritative references disagree, so no finding was applied"
    return "contextual enrichment did not complete"
