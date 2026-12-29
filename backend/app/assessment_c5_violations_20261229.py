"""C5 per-type potential-violation interpretation, validated against the R03 registry.

C4 asked four screening questions per violation type and kept one quote per shortlisted type,
so the pipeline could only *infer* from cue words whether that quote alleges conduct, reports an
official finding, discusses misconduct or teaches about it. C5 asks the model for the claim
itself - the type, the nature of the statement, the reported act and the people it concerns -
and this module decides whether the source supports it.

What the backend validates, and why each check exists:

* **Registry identity.** A proposed code must be one of the 24 named types or ``V99`` in the
  authoritative R03 registry. Anything else is rejected and recorded, never coerced to a
  neighbouring type. The registry's own status (``DRAFT_NOT_APPROVED``) travels with every
  proposal, so no reader can mistake a draft category for an approved legal test.
* **Exact supporting evidence.** The quote must be a verbatim slice of the post (the contract
  already refuses anything else) and it must actually carry the claim: the reported act has to
  be readable in the quote or in the answer's own wording of the act.
* **The reported act.** ``reported_act`` must say what was done. A vague statement such as
  "dugaan pelanggaran" with no act is not a category proposal: it stays NEEDS_CONTEXT with
  ``GENERIC_ALLEGATION_NO_ACT`` recorded, which is exactly the false positive this check
  exists to prevent.
* **Applicable actors.** A claim may name people only from the C5 actor block; the names are
  matched to the resolved identities there, and an unknown mention is dropped with a
  diagnostic rather than invented.
* **Whether several categories are independent.** Two proposals resting on the same excerpt and
  the same reported act are not independent support: the first stands and the later ones are
  marked ``INDEPENDENT: false`` with the duplicate named.
* **POSSIBLE, NEEDS_CONTEXT or NONE.** The nature of the statement decides it together with the
  support: an alleged act or an official finding with adequate support is POSSIBLE; a general
  discussion, an unclear claim, or an allegation the excerpt cannot carry is NEEDS_CONTEXT;
  training material and a hypothetical example are NONE, because a topic is not a reported act.

Restricted electoral classification: every R03 type is ``DRAFT_NOT_APPROVED``, so a category
proposal is a restricted classification. In ``EVALUATION`` mode - offline development and
evaluation, which is all this pipeline does - it is produced. In ``PRODUCTION`` mode it is
``NOT_ASSESSED_PENDING_AUTHORIZATION`` unless the caller supplies the classification
authorization record, and then nothing becomes a shortlist. No mode produces a legal finding:
``legal_status`` is NOT_ASSESSED, ``violation_established`` is false and ``confirmed_finding``
is false on every proposal.

``C5_CLAIM_INTERPRETATION_20261229_1``.
"""
from .assessment_c5_contract_20261229 import (
    ALLEGATION, GENERAL_DISCUSSION, HYPOTHETICAL, OFFICIAL_FINDING, TRAINING_OR_EDUCATION,
    UNCLEAR,
)
from .assessment_context_c4_20261225 import WIRE_CONTRACT as C4_WIRE_CONTRACT
from .assessment_context_c4_20261225 import _has, _plain
from .assessment_unified_c4_20261229 import violation_labels
from .assessment_methodology_20261207 import VIOLATIONS

CLAIM_VERSION = "C5_CLAIM_INTERPRETATION_20261229_1"
CONTRACT = "BAWASLU_C5_CLAIM_INTERPRETATION_20261229_1"

POSSIBLE = "POSSIBLE"
NEEDS_CONTEXT = "NEEDS_CONTEXT"
NONE = "NONE"
PENDING_AUTHORIZATION = "NOT_ASSESSED_PENDING_AUTHORIZATION"
# A C4 answer carries no per-type claim, so its claim section was never asked for.
NOT_ASSESSED = "NOT_ASSESSED"
STATUSES = (POSSIBLE, NEEDS_CONTEXT, NONE, PENDING_AUTHORIZATION, NOT_ASSESSED)

EVALUATION = "EVALUATION"
PRODUCTION = "PRODUCTION"
MODES = (EVALUATION, PRODUCTION)

RESTRICTED_APPROVAL = "BAWASLU_AIA_RESTRICTED_ELECTORAL_CLASSIFICATION_AUTHORIZATION"
AUTHORIZATION_KEYS = ("matter_id", "approved_by")

# A conduct word in the reported act is what separates "what was done" from "there was a
# violation". Kept narrow: an unfamiliar verb costs a POSSIBLE and leaves NEEDS_CONTEXT.
ACT_CUES = ("membagi", "membagikan", "memberikan", "memberi", "menerima", "melakukan",
            "menjanjikan", "mengarahkan", "meminta", "memaksa", "mengancam", "membayar",
            "menyerahkan", "menggunakan", "memanfaatkan", "memobilisasi", "mengumpulkan",
            "menyebarkan", "membuat", "mengunggah", "memasang", "merusak", "menghalangi",
            "menetapkan", "memutuskan", "menyatakan", "melanggar", "mendistribusikan",
            "membawa", "memakai", "mencoblos", "memalsukan", "mengubah", "menghapus",
            "menolak", "mendatangi", "menyuruh", "melarang",
            "distributed", "gave", "received", "promised", "threatened", "paid", "bribed",
            "intimidated", "spread", "published", "removed", "blocked", "ruled", "decided")

# The bare-allegation forms the pipeline must not turn into a category on their own.
GENERIC_FORMS = ("dugaan pelanggaran", "dugaan", "alleged violation", "suspected violation",
                 "diduga melanggar", "dugaan tindak pidana", "suspected electoral violation")


def validate_authorization(authorization):
    """Accept only an explicit, complete classification authorization; never invent one."""
    if authorization is None:
        return None
    if not isinstance(authorization, dict):
        raise ValueError("classification authorization must be an object")
    missing = [key for key in AUTHORIZATION_KEYS
               if not isinstance(authorization.get(key), str)
               or not authorization[key].strip()]
    if missing:
        raise ValueError("classification authorization is missing %s" % ", ".join(missing))
    return {key: authorization[key] for key in AUTHORIZATION_KEYS}


def _support(claim):
    """What the excerpt and the reported act actually support, check by check."""
    quote = claim["quote"]
    act = claim["reported_act"]
    plain_quote = _plain(quote)
    plain_act = _plain(act)
    act_in_quote = bool(plain_act) and plain_act in plain_quote
    act_cue = _has(act, ACT_CUES) or _has(quote, ACT_CUES)
    # The guard the milestone asks for: a bare "dugaan pelanggaran" is not a category. The
    # conduct cue is recorded beside it, but it is not a requirement - a campaign that "ran
    # without a permit" names no verb from any list and is still a reported act. What makes a
    # claim adequate is that it says what was done and that the excerpt carries substance.
    generic = any(form in plain_quote for form in GENERIC_FORMS) and not act_cue
    vague_act = len(plain_act.split()) < 3
    thin_excerpt = len(plain_quote.split()) < 5
    checks = {
        "excerpt_verbatim": True,
        "act_readable_in_excerpt": act_in_quote,
        "act_names_conduct": bool(act_cue),
        "act_has_detail": not vague_act,
        "excerpt_has_substance": not thin_excerpt,
        "generic_allegation": generic,
    }
    failures = []
    if generic:
        failures.append("GENERIC_ALLEGATION_NO_ACT")
    if vague_act:
        failures.append("REPORTED_ACT_TOO_GENERIC")
    if thin_excerpt:
        failures.append("EXCERPT_TOO_GENERIC")
    return {"checks": checks, "failures": failures, "adequate": not failures}


def _status(nature, support):
    """The type's status from the nature of the statement and the support behind it."""
    if nature in (TRAINING_OR_EDUCATION, HYPOTHETICAL):
        return NONE, ("the type appears as %s, not as a reported act"
                      % nature.lower().replace("_", " "))
    if nature == GENERAL_DISCUSSION:
        return NEEDS_CONTEXT, "misconduct is discussed without a reported act"
    if nature == UNCLEAR:
        return NEEDS_CONTEXT, "the claim cannot be characterised from the post"
    if support["adequate"]:
        if nature == OFFICIAL_FINDING:
            return POSSIBLE, ("the post reports an institutional finding; the pipeline does "
                              "not verify it")
        return POSSIBLE, "the excerpt carries an alleged act the post reports"
    return NEEDS_CONTEXT, ("the type is named but the excerpt does not carry a specific act: %s"
                           % ", ".join(support["failures"]))


def _actor_refs(names, actors):
    """Match claimed mentions to the resolved actor block; drop an unknown name explicitly."""
    by_mention = {row["mention"]: row for row in actors}
    found, dropped = [], []
    for name in names or ():
        row = by_mention.get(name)
        if row is None:
            dropped.append(name)
            continue
        found.append({"mention": row["mention"], "canonical_name": row["canonical_name"],
                      "candidate_id": row["candidate_id"],
                      "identity_status": row["identity_status"],
                      "primary_role": row["primary_role"]})
    return found, dropped


def claim_block(source, claims, actors_block, *, relevance_label=None, classification_mode=None,
                classification_authorization=None, c4_possible=(), diagnostics=None):
    """Interpret the C5 type claims into a validated, versioned claim block.

    ``claims`` is the validated C5 claim list, ``actors_block`` the resolved actor block (so a
    claim's people are the resolved identities, not fresh strings), ``c4_possible`` the types
    the frozen screening already shortlisted so the two reads can be compared. Nothing here
    makes a provider call, writes a record or changes a C4 field.
    """
    diagnostics = diagnostics if diagnostics is not None else []
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Bounded original text required")
    mode = (classification_mode or EVALUATION).upper()
    if mode not in MODES:
        raise ValueError("Unknown classification mode: %r" % (classification_mode,))
    authorization = validate_authorization(classification_authorization)
    applied = mode == EVALUATION or authorization is not None
    labels = violation_labels()
    actors = (actors_block or {}).get("actors") or []

    proposals, rejected = [], []
    seen = {}
    for claim in claims:
        code = claim["code"]
        if code not in VIOLATIONS:
            rejected.append({"code": code, "reason": "NOT_A_REGISTRY_IDENTITY"})
            diagnostics.append({"code": "C5_TYPE_NOT_IN_REGISTRY", "path": "type_claims",
                                "detail": "proposed code %r is not in R03 and was rejected"
                                          % (code,), "value": code})
            continue
        if claim["quote"] not in source:
            rejected.append({"code": code, "reason": "EXCERPT_NOT_IN_SOURCE"})
            diagnostics.append({"code": "C5_CLAIM_EXCERPT_REJECTED", "path": "type_claims",
                                "detail": "the claim excerpt is not a source slice",
                                "value": code})
            continue
        support = _support(claim)
        status, reason = _status(claim["claim_nature"], support)
        named, dropped = _actor_refs(claim["actors"], actors)
        if dropped:
            diagnostics.append({"code": "C5_CLAIM_ACTOR_UNKNOWN", "path": "type_claims.%s"
                                % code, "detail": "mention(s) not in the actor block: %s"
                                % ", ".join(dropped)})
        key = (_plain(claim["quote"]), _plain(claim["reported_act"]))
        independent = key not in seen
        row = {
            "code": code,
            "label": labels[code]["name_en"],
            "definition": labels[code]["definition"],
            "exclusion": labels[code]["exclusion"],
            "registry_status": labels[code]["status"],
            "registry_version": labels[code].get("registry_version"),
            "evidence_requirements": list(labels[code].get("evidence_requirements") or ()),
            "claim_nature": claim["claim_nature"],
            "status": status,
            "reason": reason,
            "quote": claim["quote"],
            "reported_act": claim["reported_act"],
            "actors": named,
            "event_ref": claim["event_ref"],
            "support": support,
            "independent": independent,
            "duplicate_of": seen.get(key),
            "uncertainty": ([] if status == POSSIBLE else [reason]),
            "confirmed_finding": False,
            "legal_status": "NOT_ASSESSED",
        }
        if not independent:
            diagnostics.append({"code": "C5_CLAIM_NOT_INDEPENDENT",
                                "path": "type_claims.%s" % code,
                                "detail": "the same excerpt and reported act support %s"
                                          % seen[key], "value": code})
        else:
            seen[key] = code
        if not applied:
            row["provisional_status"] = status
            row["status"] = PENDING_AUTHORIZATION
            row["reason"] = ("restricted electoral classification is disabled in %s without "
                             "the classification authorization" % mode)
        proposals.append(row)

    possible = sorted({row["code"] for row in proposals if row["status"] == POSSIBLE})
    needs = sorted({row["code"] for row in proposals if row["status"] == NEEDS_CONTEXT})
    none = sorted({row["code"] for row in proposals if row["status"] == NONE})
    if possible:
        status = POSSIBLE
    elif needs:
        status = NEEDS_CONTEXT
    elif none:
        status = NONE
    elif not applied:
        status = PENDING_AUTHORIZATION
    else:
        status = NONE
    scope_conflict = relevance_label == "IRRELEVANT" and bool(possible)
    counts = {state: sum(1 for row in proposals if row["status"] == state)
              for state in STATUSES}
    return {
        "contract": CONTRACT,
        "version": CLAIM_VERSION,
        "status": status,
        "possible_types": possible,
        "needs_context_types": needs,
        "none_types": none,
        "proposals": proposals,
        "rejected": rejected,
        "counts": counts,
        "independent_categories": [row["code"] for row in proposals if row["independent"]],
        "natures": {nature: sum(1 for row in proposals if row["claim_nature"] == nature)
                    for nature in (ALLEGATION, OFFICIAL_FINDING, GENERAL_DISCUSSION,
                                   TRAINING_OR_EDUCATION, HYPOTHETICAL, UNCLEAR)},
        "scope_conflict": scope_conflict,
        "agreement_with_c4": _agreement(sorted(set(c4_possible or ())), possible),
        "restricted_classification": {
            "mode": mode,
            "authorization_required": RESTRICTED_APPROVAL,
            "authorization_established": authorization is not None,
            "applied": applied,
            "registry_status": labels["V01"]["status"],
            "note": ("every R03 type is DRAFT_NOT_APPROVED; a proposal is a screening aid, "
                     "never a legal classification"),
        },
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": "V99"},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "autonomous_enforcement": False,
    }


def _agreement(c4_possible, c5_possible):
    """Whether the two reads of the same post shortlist the same types."""
    only_c4 = sorted(set(c4_possible) - set(c5_possible))
    only_c5 = sorted(set(c5_possible) - set(c4_possible))
    if not only_c4 and not only_c5:
        verdict = "FULL" if c4_possible else "NONE_PROPOSED"
    elif set(c4_possible) & set(c5_possible):
        verdict = "PARTIAL"
    else:
        verdict = "DISAGREEMENT"
    return {"c4_possible": list(c4_possible), "c5_possible": list(c5_possible),
            "only_c4": only_c4, "only_c5": only_c5, "verdict": verdict,
            "rule": "a disagreement is recorded, never reconciled by deleting either read"}


def screening_view(claims, c4_screening):
    """The merged screening view the review and Phase 2 planners read.

    It keeps the C4 fold's own shape - status, possible types, needs-context types and a
    per-type row with its evidence - so the existing HR01-HR03 and P201-P204 logic works
    unchanged on a C5 record. A type the C5 claims shortlisted but C4 did not is added with its
    own excerpt and claim status; nothing from C4 is removed.
    """
    merged = {key: (value if key != "types" else dict(value))
              for key, value in (c4_screening or {}).items()}
    types = merged.setdefault("types", {})
    possible = sorted(set(merged.get("possible_types") or []) | set(claims["possible_types"]))
    needs = sorted(set(merged.get("needs_context_types") or [])
                   | set(claims["needs_context_types"]))
    for row in claims["proposals"]:
        if row["status"] not in (POSSIBLE, NEEDS_CONTEXT):
            continue
        current = types.get(row["code"]) or {}
        if not current.get("evidence"):
            types[row["code"]] = dict(
                current, status=row["status"], label=row["label"],
                definition=row["definition"], exclusion=row["exclusion"],
                evidence=row["quote"], claim_status=_claim_status(row["claim_nature"]),
                source="C5_CLAIM_BLOCK",
                uncertainty=([] if row["status"] == POSSIBLE else [row["reason"]]))
    if possible:
        status = POSSIBLE
    elif needs:
        status = NEEDS_CONTEXT
    else:
        status = merged.get("status") or NONE
    merged.update(status=status, possible_types=possible, needs_context_types=needs,
                  merged_from=["C4_SCREENING_FOLD", "C5_CLAIM_BLOCK"])
    return merged


def _claim_status(nature):
    return {ALLEGATION: "REPORTED_ALLEGATION", OFFICIAL_FINDING: "REPORTED_FINDING",
            GENERAL_DISCUSSION: "REPORTED_EVENT", TRAINING_OR_EDUCATION: "UNSPECIFIED",
            HYPOTHETICAL: "UNSPECIFIED", UNCLEAR: "UNSPECIFIED"}[nature]


def unassessed_block(reason):
    """The claim section of a record built from a C4 answer: not asked, not empty."""
    return {
        "contract": CONTRACT, "version": CLAIM_VERSION, "status": NOT_ASSESSED,
        "status_basis": reason or ("a %s answer carries no per-type claim, so no category was "
                                   "asked for" % C4_WIRE_CONTRACT),
        "possible_types": [], "needs_context_types": [], "none_types": [], "proposals": [],
        "rejected": [], "counts": {state: 0 for state in STATUSES},
        "independent_categories": [],
        "natures": {nature: 0 for nature in (ALLEGATION, OFFICIAL_FINDING, GENERAL_DISCUSSION,
                                             TRAINING_OR_EDUCATION, HYPOTHETICAL, UNCLEAR)},
        "scope_conflict": False,
        "agreement_with_c4": {"c4_possible": [], "c5_possible": [], "only_c4": [],
                              "only_c5": [], "verdict": "NOT_ASSESSED",
                              "rule": "a C4 answer was not asked for a per-type claim"},
        "restricted_classification": {"mode": None, "applied": False,
                                      "authorization_established": False,
                                      "registry_status": "DRAFT_NOT_APPROVED",
                                      "note": "no classification was produced"},
        "taxonomy": {"named_types": len(VIOLATIONS) - 1, "catch_all": "V99"},
        "legal_status": "NOT_ASSESSED", "violation_established": False,
        "autonomous_enforcement": False,
    }


def validate_claim_block(block):
    """Reject a claim block that overstates its evidence or its authority."""
    if block.get("contract") != CONTRACT or block.get("version") != CLAIM_VERSION:
        raise ValueError("Wrong C5 claim contract")
    if block.get("status") not in STATUSES:
        raise ValueError("Invalid claim status")
    if block.get("status") == NOT_ASSESSED:
        if block.get("proposals"):
            raise ValueError("A NOT_ASSESSED claim block cannot carry proposals")
        return True
    if block.get("violation_established") or block.get("autonomous_enforcement"):
        raise ValueError("A claim block never establishes a violation")
    for row in block.get("proposals") or []:
        if row["code"] not in VIOLATIONS:
            raise ValueError("A proposal must be a registry identity")
        if row["status"] not in STATUSES:
            raise ValueError("Invalid proposal status at %s" % row["code"])
        if row["status"] == POSSIBLE and not row.get("quote"):
            raise ValueError("A possible type needs its excerpt: %s" % row["code"])
        if row.get("confirmed_finding"):
            raise ValueError("A proposal is never a confirmed finding")
        if not row.get("support", {}).get("checks"):
            raise ValueError("A proposal must record its support checks: %s" % row["code"])
    for code in block.get("possible_types") or []:
        row = next((item for item in block["proposals"] if item["code"] == code), None)
        if row is None or row["status"] != POSSIBLE:
            raise ValueError("possible_types must be the POSSIBLE proposals")
    return True


__all__ = ["CLAIM_VERSION", "CONTRACT", "POSSIBLE", "NEEDS_CONTEXT", "NONE",
           "PENDING_AUTHORIZATION", "NOT_ASSESSED", "STATUSES", "EVALUATION", "PRODUCTION",
           "MODES", "RESTRICTED_APPROVAL", "validate_authorization", "claim_block",
           "screening_view", "unassessed_block", "validate_claim_block"]
