"""HR01-HR03 review recommendations from the finalized framework, not from a guess.

The previous milestone declared its three review reasons from the repository's own review
semantics and marked them ``DECLARED_PENDING_FRAMEWORK_CONFIRMATION``, because the framework
document was not in the repository. The milestone brief supplied the authoritative definitions
from **BAWASLU AI Assessment Framework v1.0, 21 December 2026
(``BAWASLU-AIA-FRAMEWORK-20261221``)**, and this module replaces the declared taxonomy with
them, quoted verbatim below:

* **HR01 - Material Evidence or Data Inconsistency.** Triggered by material evidence
  conflicts, irreconcilable source information or unsupported records requiring officer
  resolution.
* **HR02 - Potential Violation Review.** Potential violations may require authorized human
  review. Automated referrals must remain disabled unless the applicable approval has been
  established.
* **HR03 - Critical Incomplete Information.** Essential information missing from an already
  authorized review matter, where officer judgment can resolve the consequential gap.

Three consequences follow from the wording, and they change behaviour rather than relabel it:

1. **HR02 needs an approval.** A shortlisted violation type does not by itself create a review
   recommendation: the record carries it under ``pending_authorization`` with the approval
   that would be required, and ``automatic_referral`` stays false. Only a caller that supplies
   an authorized matter (``authorized_review``) gets an HR02 recommendation.
2. **HR03 nests under an authorized matter.** "Missing from an already authorized review
   matter" means no authorization, no HR03 - a gap is recorded as essential information and
   stays there. Noncritical gaps (no candidate named, an incidental place mention, an unknown
   non-incident date) never raise any reason, which is what the framework's "noncritical
   missing fields must NOT automatically create Human Review recommendations" requires.
3. **Technical failures are not review cases.** A failed validation, provider error or
   adapter rejection produces a technical status, never an HR reason; this module has no code
   path that turns an exception into a recommendation.

Nothing here imports, calls or writes the Human Review module: no task is created, no officer
is assigned, and ``review_task_created`` is false on every record.

``C4_REVIEW_RECOMMENDATION_20261229_2``.
"""

from .assessment_outcome_c4_20261229 import ESSENTIAL, NONCRITICAL

REVIEW_RECOMMENDATION_VERSION = "C4_REVIEW_RECOMMENDATION_20261229_2"

FRAMEWORK = {
    "document": "BAWASLU AI Assessment Framework v1.0",
    "document_id": "BAWASLU-AIA-FRAMEWORK-20261221",
    "dated": "2026-12-21",
    "status": "FINALIZED",
    "availability": "supplied in the milestone brief; the PDF is not present in this "
                    "repository, so the requirement text is quoted rather than re-read",
}

HR01 = "HR01"
HR02 = "HR02"
HR03 = "HR03"
CODES = (HR01, HR02, HR03)

REASONS = {
    HR01: {
        "label": "MATERIAL_EVIDENCE_OR_DATA_INCONSISTENCY",
        "definition": "Triggered by material evidence conflicts, irreconcilable source "
                      "information or unsupported records requiring officer resolution.",
        "human_action": "resolve the conflict or the unsupported record against the source "
                        "before the assessment is relied on",
    },
    HR02: {
        "label": "POTENTIAL_VIOLATION_REVIEW",
        "definition": "Potential violations may require authorized human review. Automated "
                      "referrals must remain disabled unless the applicable approval has "
                      "been established.",
        "human_action": "an authorized officer verifies the reported conduct, the applicable "
                        "rule and the party involved; screening is not a finding",
    },
    HR03: {
        "label": "CRITICAL_INCOMPLETE_INFORMATION",
        "definition": "Essential information missing from an already authorized review "
                      "matter, where officer judgment can resolve the consequential gap.",
        "human_action": "resolve the consequential gap in the authorized matter from the "
                        "source and any authorized reference",
    },
}

# The approval an HR02 recommendation depends on. Naming it in the record is what lets a
# governance owner establish it without this module ever assuming it.
APPROVAL_CODE = "BAWASLU_AIA_POTENTIAL_VIOLATION_REVIEW_AUTHORIZATION"
AUTHORIZED_KINDS = ("POTENTIAL_VIOLATION",)
AUTHORIZATION_KEYS = ("matter_id", "kind", "approved_by")


def validate_authorization(authorized_review):
    """Accept only an explicit, complete authorization record; never invent one."""
    if authorized_review is None:
        return None
    if not isinstance(authorized_review, dict):
        raise ValueError("authorized_review must be an object")
    missing = [key for key in AUTHORIZATION_KEYS
               if not isinstance(authorized_review.get(key), str)
               or not authorized_review[key].strip()]
    if missing:
        raise ValueError("authorized_review is missing %s" % ", ".join(missing))
    if authorized_review["kind"] not in AUTHORIZED_KINDS:
        raise ValueError("Unsupported authorized review kind: %r"
                         % (authorized_review["kind"],))
    return {key: authorized_review[key] for key in AUTHORIZATION_KEYS}


def _reason(code, fields, excerpts, uncertainty, candidates=(), locations=(), basis=None):
    row = {"code": code, "label": REASONS[code]["label"],
           "definition": REASONS[code]["definition"], "why": REASONS[code]["definition"],
           "fields": [field for field in fields if field],
           "candidates": list(candidates), "locations": list(locations),
           "excerpts": _excerpts(*excerpts), "uncertainty": _excerpts(*uncertainty),
           "human_action": REASONS[code]["human_action"]}
    if basis:
        row["basis"] = basis
    return row


def _excerpts(*values):
    found = []
    for value in values:
        if isinstance(value, str) and value.strip() and value not in found:
            found.append(value)
    return found


def conflict_findings(relevance, screening, candidates, rejected, missing):
    """Every material conflict or unsupported record the record itself shows."""
    found = []
    if relevance.get("label") == "IRRELEVANT" and screening.get("possible_types"):
        found.append({"code": "SCOPE_CONTRADICTION",
                      "fields": ["relevance.relevance", "screening.possible_types"],
                      "detail": "the post is classified irrelevant while %s screened as "
                                "possible" % ", ".join(screening["possible_types"]),
                      "excerpts": _excerpts(*[screening["types"][code].get("evidence")
                                              for code in screening["possible_types"]]),
                      "material": True})
    if candidates.get("status") in ("AMBIGUOUS", "MIXED"):
        found.append({"code": "IDENTITY_IRRECONCILABLE",
                      "fields": ["candidates.status"],
                      "detail": "a mention matches more than one registry identity",
                      "excerpts": _excerpts(*[(row.get("roles") or [{}])[0].get("quote")
                                              for row in candidates.get("candidates") or []]),
                      "material": True})
    for row in rejected or []:
        # A field dropped because the post is out of electoral scope is the pipeline's own
        # decision, not an unsupported claim by the answer.
        if row.get("reason") == "POST_OUT_OF_ELECTORAL_SCOPE":
            continue
        found.append({"code": "UNSUPPORTED_RECORD",
                      "fields": ["context.rejected_unsupported"],
                      "detail": "the answer claimed %s that the source does not support"
                                % row.get("field"),
                      "excerpts": _excerpts(row.get("quote")),
                      "material": True})
    for row in missing or []:
        hint = row.get("registry_hint")
        if not hint or row.get("essentiality") != ESSENTIAL:
            continue
        found.append({"code": "REGISTRY_DATA_INCONSISTENCY",
                      "fields": [row["field"]],
                      "detail": hint["note"],
                      "excerpts": _excerpts(row.get("excerpt")),
                      "material": True})
    return found


def review_block(relevance, screening, candidates, event, geography, missing,
                 authorized_review=None):
    """HR01-HR03 recommendations, each backed by the field and evidence that raised it.

    ``missing`` is the classified missing-information list; only its ESSENTIAL rows can raise
    HR03. ``authorized_review`` is the caller's own authorization record, never inferred.
    """
    authorization = validate_authorization(authorized_review)
    essential = [row for row in missing or [] if row.get("essentiality") == ESSENTIAL]
    noncritical = [row for row in missing or [] if row.get("essentiality") == NONCRITICAL]
    reasons = []
    pending = []

    conflicts = conflict_findings(relevance, screening, candidates,
                                  (event.get("rejected_unsupported") or []), missing)
    if conflicts:
        reasons.append(_reason(
            HR01,
            [field for row in conflicts for field in row["fields"]],
            [excerpt for row in conflicts for excerpt in row["excerpts"]],
            ["%s: %s" % (row["code"], row["detail"]) for row in conflicts],
            candidates=[{"candidate_id": row.get("candidate_id"),
                         "canonical_name": row.get("canonical_name"),
                         "identity_status": row.get("identity_status"),
                         "possible_candidate_ids": row.get("possible_candidate_ids")}
                        for row in candidates.get("candidates") or []
                        if row.get("identity_status") != "MATCHED"],
            locations=[row["detail"] for row in conflicts
                       if row["code"] == "REGISTRY_DATA_INCONSISTENCY"],
            basis="conflicts: " + ", ".join(row["code"] for row in conflicts)))

    # A non-electoral post that shortlisted a type is a scope contradiction: HR01 already
    # holds it, and a potential-violation review cannot be authorized on a post the record
    # says is out of scope.
    potential = bool(screening.get("possible_types")) and relevance.get("label") != "IRRELEVANT"
    authorized = authorization is not None and potential
    if potential:
        if authorized:
            reasons.append(_reason(
                HR02, ["screening.possible_types"],
                [screening["types"][code].get("evidence")
                 for code in screening["possible_types"]],
                ["screening is not a finding; the applicable rule is not assessed",
                 "authorized matter %s" % authorization["matter_id"]],
                basis="potential violation review authorized for matter %s"
                      % authorization["matter_id"]))
        else:
            pending.append({
                "code": HR02, "label": REASONS[HR02]["label"],
                "status": "PENDING_AUTHORIZATION",
                "approval_required": APPROVAL_CODE,
                "definition": REASONS[HR02]["definition"],
                "fields": ["screening.possible_types"],
                "possible_types": list(screening["possible_types"]),
                "excerpts": _excerpts(*[screening["types"][code].get("evidence")
                                        for code in screening["possible_types"]]),
                "reason": "a potential violation is shortlisted, but no potential-violation "
                          "review authorization has been established, so automated referral "
                          "stays disabled",
            })
    if authorized and essential:
        reasons.append(_reason(
            HR03,
            [row["field"] for row in essential],
            [row.get("excerpt") for row in essential],
            ["%s: %s" % (row["field"], row["detail"]) for row in essential],
            locations=[row["detail"] for row in essential
                       if row["field"] == "geography.unknown_locations"],
            basis="essential gaps inside authorized matter %s" % authorization["matter_id"]))

    codes = [row["code"] for row in reasons]
    if len(codes) != len(set(codes)):
        raise ValueError("A review reason is duplicated")
    return {
        "version": REVIEW_RECOMMENDATION_VERSION,
        "taxonomy_source": FRAMEWORK["document_id"],
        "framework": dict(FRAMEWORK),
        "reasons": reasons,
        "pending_authorization": pending,
        "review_required": bool(reasons),
        "automatic_referral": False,
        "internal_recommendation_only": True,
        "review_task_created": False,
        "human_review_module_touched": False,
        "authorized_matter": authorization,
        "essential_missing": [{"field": row["field"], "detail": row["detail"],
                               "excerpt": row.get("excerpt")} for row in essential],
        "noncritical_missing_count": len(noncritical),
        "rule": "HR01 for a material conflict or unsupported record; HR02 only when a "
                "potential-violation review authorization is established; HR03 only for an "
                "essential gap inside that authorized matter",
    }


def validate_review(block):
    """Refuse a review block that overstates what it is."""
    if block.get("version") != REVIEW_RECOMMENDATION_VERSION:
        raise ValueError("Review recommendation version missing")
    if block.get("taxonomy_source") != FRAMEWORK["document_id"]:
        raise ValueError("Review taxonomy is not the finalized framework")
    codes = [row["code"] for row in block.get("reasons") or []]
    if len(codes) != len(set(codes)):
        raise ValueError("A review reason is duplicated")
    for row in block.get("reasons") or []:
        if row["code"] not in CODES:
            raise ValueError("Unknown review reason: %s" % row["code"])
        if not row.get("fields") and not row.get("candidates"):
            raise ValueError("A review reason must name the field it concerns")
    if HR03 in codes and not block.get("authorized_matter"):
        raise ValueError("HR03 requires an authorized review matter")
    if HR02 in codes and not block.get("authorized_matter"):
        raise ValueError("HR02 requires an established authorization")
    if block.get("automatic_referral") or block.get("human_review_module_touched"):
        raise ValueError("Review recommendations must stay standalone")
    if block.get("review_task_created"):
        raise ValueError("No review task may be created by the assessment")
    if block.get("review_required") != bool(codes):
        raise ValueError("review_required must match the reasons")
    return True
