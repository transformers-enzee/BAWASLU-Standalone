"""Final consolidation: Phase 1's record plus only the validated Phase 2 corrections.

The consolidation step is where "never silently overwrite original findings" becomes a
structural fact rather than a promise. The Phase 1 record is kept whole under ``phase1``, every
accepted correction is listed with its before and after value, its trigger, its verbatim
evidence and its confidence, and the ``final`` block carries the corrected view a consumer reads.
A rejected correction is not in ``final`` at all - it is in the execution's rejection list and in
this record's ``rejected`` summary, with the reason it failed.

What is recomputed, and from what:

* **Relevance** - the twelve criterion states (Phase 1 plus accepted P201 corrections) are fed to
  the one shared rule in :mod:`assessment_relevance_20261230`, so the overall label, the
  ``BOTH`` category and the ``categories`` list can never disagree with the criteria. The Phase 1
  label is kept beside the final one.
* **Screening** - the merged type states (Phase 1 plus accepted P203 refinements) decide
  ``POSSIBLE`` / ``NEEDS_CONTEXT`` / ``NONE``; the R03 label and definition come from the
  registry, never from the answer.
* **Candidates, actors, geography, event** - the accepted field corrections are applied to a copy
  of the Phase 1 block, and each keeps the Phase 1 value it replaced.
* **Human Review recommendations** - carried from Phase 1. When a P203 correction changes the
  shortlist and the caller supplied the same review authorization Phase 1 used, the HR01-HR03
  block is recomputed with the existing rule; otherwise it is carried with a note saying so.

Nothing here refers to Human Review, the Command Center or Case Management. ``violation_established``
and ``publication_allowed`` stay false, ``automatic_referral`` stays false, and a technical Phase 2
error leaves every Phase 1 value exactly as it was.

``C6_FINAL_CONSOLIDATION_20261230_1``.
"""
import copy

from . import assessment_c6_contract_20261230 as contract
from . import assessment_registry_identity_20261230 as registry_identity
from . import assessment_relevance_20261230 as overall
from .assessment_methodology_20261207 import VIOLATIONS
from .assessment_review_c4_20261229 import review_block
from .assessment_unified_c4_20261229 import evidence_kind

CATEGORY_MAP = {
    overall.ELECTORAL: ["ELECTORAL_OPERATIONS"],
    overall.BAWASLU: ["BAWASLU_REPUTATION"],
    overall.BOTH: ["ELECTORAL_OPERATIONS", "BAWASLU_REPUTATION"],
    overall.IRRELEVANT: [],
    overall.UNDETERMINED: [],
}

NO_CHANGE_STATUSES = (contract.NO_UNCERTAINTY, contract.NOT_AUTHORIZED, contract.UNAVAILABLE,
                      contract.BUDGET_EXHAUSTED, contract.TECHNICAL_ERROR)


def _change(field, before, after, delta):
    return {"field": field, "before": before, "after": after,
            "trigger": delta.get("trigger"),
            "evidence_quote": delta.get("evidence_quote"),
            "confidence": delta.get("confidence"),
            "request_id": delta.get("request_id"),
            "source": delta.get("source") or "AI"}


def _relevance(record, deltas):
    block = copy.deepcopy(record.get("relevance") or {})
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P201":
            continue
        code = delta["field"].split(".")[2]
        row = block["criteria"].get(code) or {}
        changes.append(_change(delta["field"], row.get("state"), delta["value"], delta))
        block["criteria"][code] = {
            "state": delta["value"],
            "evidence_kind": evidence_kind(delta["value"], delta.get("evidence_quote")),
            "reason_en": delta.get("justification"),
            "quote": delta.get("evidence_quote"),
            "source": "PHASE2",
            "phase1_state": row.get("state"),
        }
    states = {code: row.get("state") for code, row in block["criteria"].items()}
    derived = overall.derive(states)
    block["derived"] = derived
    block["category_label"] = derived["label"]
    block["label"] = derived["legacy_label"]
    block["categories"] = list(CATEGORY_MAP[derived["label"]])
    block["pending"] = [group for group, codes in (("ER", overall.ER), ("BR", overall.BR))
                        if any(states.get(code) == contract.UNDETERMINED for code in codes)]
    block["phase1_label"] = (record.get("relevance") or {}).get("label")
    block["phase1_category_label"] = (record.get("relevance") or {}).get("category_label")
    block["rule"] = ("the overall outcome is derived from the twelve criteria; BOTH carries "
                     "both category names and no other label carries one")
    return block, changes


def _screening(record, deltas, snapshot):
    block = copy.deepcopy(record.get("screening_merged") or record.get("screening") or {})
    block["types"] = dict(block.get("types") or {})
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P203":
            continue
        code = delta["field"].split(".")[2]
        if code not in VIOLATIONS:
            raise ValueError("A consolidated screening type is outside R03: %s" % code)
        definition = ((snapshot.get("R03") or {}).get("records") or {}).get(code) or {}
        before = block["types"].get(code) or {}
        changes.append(_change(delta["field"], before.get("status"), delta["value"], delta))
        block["types"][code] = {
            "status": delta["value"],
            "label": definition.get("label"),
            "definition": definition.get("definition"),
            "exclusion": definition.get("exclusion"),
            "evidence": delta.get("evidence_quote"),
            "taxonomy_gap": delta.get("taxonomy_gap"),
            "source": "PHASE2",
            "phase1_status": before.get("status"),
        }
    possible = sorted(code for code, row in block["types"].items()
                      if (row or {}).get("status") == contract.POSSIBLE)
    needs = sorted(code for code, row in block["types"].items()
                   if (row or {}).get("status") == contract.NEEDS_CONTEXT)
    block["possible_types"] = possible
    block["needs_context_types"] = needs
    block["status"] = (contract.POSSIBLE if possible else
                       contract.NEEDS_CONTEXT if needs else contract.NONE)
    block["phase2_applied"] = bool(changes)
    block["registry_version"] = (snapshot.get("R03") or {}).get("version")
    block["registry_identity"] = registry_identity.identity()
    block["phase1_registry_version"] = (record.get("versions") or {}).get("registry_version")
    return block, changes


def _candidates(record, deltas):
    block = copy.deepcopy(record.get("candidates") or {})
    rows = list(block.get("candidates") or [])
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P202":
            continue
        parts = delta["field"].split(".")
        mention = parts[1]
        row = next((item for item in rows
                    if mention in (item.get("mentions") or [])
                    or (item.get("canonical_name") or "").lower() == mention.lower()), None)
        if row is None:
            continue
        if parts[2] == "identity":
            before = {"identity_status": row.get("identity_status"),
                      "candidate_id": row.get("candidate_id")}
            if delta["value"] == "UNRESOLVED":
                row.update({"identity_status": "UNIDENTIFIED", "candidate_id": None,
                            "canonical_name": None, "identity_source": "PHASE2_UNRESOLVED",
                            "identity_evidence": delta.get("evidence_quote")})
            else:
                row.update({"identity_status": "MATCHED", "candidate_id": delta["value"],
                            "canonical_name": delta.get("canonical_name"),
                            "identity_source": "PHASE2_REGISTRY_MATCH",
                            "identity_evidence": delta.get("evidence_quote")})
            changes.append(_change(delta["field"], before,
                                   {"identity_status": row["identity_status"],
                                    "candidate_id": row.get("candidate_id")}, delta))
        elif parts[2] == "involvement":
            roles = list(row.get("roles") or [])
            before = row.get("primary_role")
            roles.insert(0, {"role": delta["value"], "quote": delta.get("evidence_quote"),
                             "basis": "PHASE2", "source": "PHASE2"})
            row["roles"] = roles
            row["primary_role"] = delta["value"]
            changes.append(_change(delta["field"], before, delta["value"], delta))
    if any(row.get("identity_status") == "MATCHED" for row in rows):
        block["status"] = "MATCHED"
    elif any(row.get("identity_status") == "AMBIGUOUS" for row in rows):
        block["status"] = "AMBIGUOUS"
    elif any(row.get("identity_status") == "INFERRED" for row in rows):
        block["status"] = "INFERRED"
    elif any(row.get("identity_status") == "UNIDENTIFIED" for row in rows):
        block["status"] = "UNIDENTIFIED"
    block["candidates"] = rows
    return block, changes


def _actors(record, deltas):
    block = copy.deepcopy(record.get("actors") or {})
    rows = list(block.get("actors") or [])
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P202":
            continue
        parts = delta["field"].split(".")
        if parts[2] != "involvement":
            continue
        row = next((item for item in rows if item.get("mention") == parts[1]), None)
        if row is None:
            continue
        before = row.get("primary_role")
        row["roles"] = [{"role": delta["value"], "quote": delta.get("evidence_quote"),
                         "basis": "PHASE2", "source": "PHASE2"}] + list(row.get("roles") or [])
        row["primary_role"] = delta["value"]
        changes.append(_change(delta["field"], before, delta["value"], delta))
    block["actors"] = rows
    return block, changes


def _geography(record, deltas):
    block = copy.deepcopy(record.get("geography") or {})
    rows = list(block.get("locations") or [])
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P202":
            continue
        parts = delta["field"].split(".")
        if parts[0] != "geography":
            continue
        row = next((item for item in rows
                    if (item.get("mention") or "").lower() == parts[1].lower()), None)
        if row is None:
            continue
        before = row.get("role")
        row.update({"role": delta["value"], "role_raw": delta["value"],
                    "phase2_evidence": delta.get("evidence_quote"), "source": "PHASE2",
                    "phase1_role": before})
        changes.append(_change(delta["field"], before, delta["value"], delta))
    block["locations"] = rows
    return block, changes


def _event(record, deltas):
    block = copy.deepcopy(record.get("event") or {})
    changes = []
    for delta in deltas:
        if delta["trigger"] != "P202":
            continue
        if delta["field"] == "event.anchor":
            before = (block.get("anchor") or {}).get("value")
            block["anchor"] = {"value": delta["value"], "quote": delta.get("evidence_quote"),
                               "anchor_class": (block.get("anchor") or {}).get("anchor_class"),
                               "source": "PHASE2"}
            block["anchor_status"] = "ANCHORED"
            changes.append(_change(delta["field"], before, delta["value"], delta))
        elif delta["field"] == "event.dates":
            iso = delta.get("iso") or ""
            block.setdefault("dates", []).append(
                {"value": delta["value"], "quote": delta.get("evidence_quote"),
                 "kind": "INCIDENT_DATE", "iso": iso, "precision": "DAY",
                 "source": "PHASE2"})
            block.setdefault("incident_dates", []).append(block["dates"][-1])
            changes.append(_change(delta["field"], None, delta["value"], delta))
    return block, changes


def _references(deltas):
    rows, changes = [], []
    for delta in deltas:
        if delta["trigger"] != "P204":
            continue
        rows.append({"reference": delta["field"].split(".")[1], "status": delta["value"],
                     "provenance": delta.get("provenance"),
                     "evidence_quote": delta.get("evidence_quote"),
                     "justification": delta.get("justification"),
                     "confidence": delta.get("confidence"),
                     "request_id": delta.get("request_id")})
        if delta["value"] != contract.UNRESOLVED:
            changes.append(_change(delta["field"], None, delta["value"], delta))
    return rows, changes


def consolidate(record, execution, *, authorized_review=None, view=None):
    """Phase 1 record + validated Phase 2 deltas -> the final consolidated assessment."""
    view = view or contract.phase1_view(record)
    if execution.get("phase1_digest") != view["digest"]:
        raise ValueError("The Phase 2 execution belongs to a different Phase 1 record")
    accepted = list((execution.get("deltas") or {}).get("accepted") or [])
    rejected = list((execution.get("deltas") or {}).get("rejected") or [])
    snapshot = view["registry"]

    relevance, relevance_changes = _relevance(record, accepted)
    screening, screening_changes = _screening(record, accepted, snapshot)
    candidates, candidate_changes = _candidates(record, accepted)
    actors, actor_changes = _actors(record, accepted)
    geography, geography_changes = _geography(record, accepted)
    event, event_changes = _event(record, accepted)
    references, reference_changes = _references(accepted)
    changes = (relevance_changes + screening_changes + candidate_changes + actor_changes
               + geography_changes + event_changes + reference_changes)

    review = copy.deepcopy(record.get("review") or {})
    recomputed = False
    if screening_changes and authorized_review:
        try:
            review = review_block(relevance, screening, candidates, event, geography,
                                  record.get("unknowns") or [], authorized_review)
            recomputed = True
        except ValueError as exc:
            review["recompute_note"] = "recomputation refused: %s" % str(exc)[:200]
    review["phase2_recomputed"] = recomputed
    review["automatic_referral"] = False
    review["review_task_created"] = False
    review["human_review_module_touched"] = False

    unresolved = [dict(row) if isinstance(row, dict) else {"detail": str(row)}
                  for row in record.get("unknowns") or []]
    unresolved.extend({"field": row.get("field"), "reason": row.get("reason"),
                       "source": "PHASE2"} for row in
                      (execution.get("deltas") or {}).get("unresolved") or [])
    unresolved.extend({"field": "reference.%s.status" % row["reference"],
                       "reason": row.get("justification"), "source": "PHASE2"}
                      for row in references if row["status"] == contract.UNRESOLVED)
    for row in rejected:
        unresolved.append({"field": row.get("field"), "reason": row.get("detail"),
                           "source": "PHASE2_REJECTED"})

    final = {
        "contract": contract.CONSOLIDATED_CONTRACT,
        "version": contract.CONSOLIDATION_VERSION,
        "phase1_digest": view["digest"],
        "phase1_contract": record.get("contract"),
        "status": ("FINAL_OFFLINE_ONLY" if execution.get("status") != contract.TECHNICAL_ERROR
                   else "PHASE1_ONLY_TECHNICAL_ERROR"),
        "relevance": relevance,
        "screening": screening,
        "candidates": candidates,
        "actors": actors,
        "geography": geography,
        "event": event,
        "references": references,
        "review": review,
        "changes": changes,
        "change_count": len(changes),
        "rejected": rejected,
        "rejected_count": len(rejected),
        "unresolved": unresolved,
        "phase2": {"status": execution.get("status"),
                   "provider_calls_executed": execution.get("provider_calls_executed"),
                   "accepted": len(accepted), "rejected": len(rejected),
                   "real_provider": execution.get("real_provider"),
                   "technical_errors": len(execution.get("technical_errors") or [])},
        "outcome": {"status": (record.get("outcome") or {}).get("status"),
                    "leading_areas": (record.get("outcome") or {}).get("leading_areas"),
                    "derived_from": "PHASE1_AREAS",
                    "note": "area outcomes are Phase 1's; Phase 2 corrections are listed "
                            "separately and never rewritten into an area status"},
        "legal_status": "NOT_ASSESSED",
        "violation_established": False,
        "publication_allowed": False,
        "automatic_referral": False,
        "human_review_module_touched": False,
        "rule": ("only validated corrections are applied; the Phase 1 record is preserved and "
                 "every change names the evidence that supports it"),
    }
    result = {
        "contract": contract.CONTRACT,
        "version": contract.CONSOLIDATION_VERSION,
        "phase1": record,
        "phase1_record_digest": contract.digest(record),
        "phase2_execution": execution,
        "final": final,
        "versions": {
            "c6": contract.CONTRACT,
            "interface": contract.INTERFACE_VERSION,
            "delta": contract.DELTA_CONTRACT,
            "prompt": contract.PROMPT_VERSION,
            "execution": contract.EXECUTION_VERSION,
            "consolidation": contract.CONSOLIDATION_VERSION,
            "overall_relevance": overall.OVERALL_VERSION,
            "registry": (snapshot.get("R03") or {}).get("version"),
            "registry_identity": registry_identity.identity(),
        },
    }
    validate_consolidated(result)
    return result


def _value_at(record, field):
    """The Phase 1 value a field names, for the rejected-correction comparison."""
    parts = field.split(".") if field else []
    if parts[:3] == ["relevance", "criteria"] and len(parts) == 4:
        return ((record.get("relevance") or {}).get("criteria") or {}).get(parts[2], {}).get(
            "state")
    if parts[:2] == ["screening", "types"] and len(parts) == 3:
        return ((record.get("screening_merged") or {}).get("types") or {}).get(
            parts[2], {}).get("status")
    if len(parts) == 3 and parts[0] == "candidates":
        for row in (record.get("candidates") or {}).get("candidates") or []:
            if parts[1] in (row.get("mentions") or []):
                return row.get(parts[2])
        return None
    if len(parts) == 3 and parts[0] == "geography":
        for row in (record.get("geography") or {}).get("locations") or []:
            if (row.get("mention") or "").lower() == parts[1].lower():
                return row.get("role")
        return None
    return None


def _value_in_final(result, field):
    final = result["final"]
    parts = field.split(".") if field else []
    if parts[:3] == ["relevance", "criteria"] and len(parts) == 4:
        return ((final["relevance"].get("criteria") or {}).get(parts[2]) or {}).get("state")
    if parts[:2] == ["screening", "types"] and len(parts) == 3:
        return ((final["screening"].get("types") or {}).get(parts[2]) or {}).get("status")
    if len(parts) == 3 and parts[0] == "candidates":
        for row in (final["candidates"].get("candidates") or []):
            if parts[1] in (row.get("mentions") or []):
                return row.get(parts[2])
        return None
    if len(parts) == 3 and parts[0] == "geography":
        for row in final["geography"].get("locations") or []:
            if (row.get("mention") or "").lower() == parts[1].lower():
                return row.get("role")
        return None
    return None


def validate_consolidated(result):
    """Refuse a final record whose corrections are unevidenced, inconsistent or unauthorised."""
    if result.get("contract") != contract.CONTRACT:
        raise ValueError("Wrong C6 contract")
    final = result.get("final") or {}
    if final.get("contract") != contract.CONSOLIDATED_CONTRACT:
        raise ValueError("Wrong consolidated contract")
    phase1 = result.get("phase1") or {}
    execution = result.get("phase2_execution") or {}
    if execution.get("phase1_digest") != final.get("phase1_digest"):
        raise ValueError("The final record and the execution disagree on the Phase 1 digest")
    source = ((phase1.get("source") or {}).get("text")) or ""
    criteria = (final.get("relevance") or {}).get("criteria") or {}
    derived = overall.derive({code: row.get("state") for code, row in criteria.items()})
    if final["relevance"].get("label") != derived["legacy_label"]:
        raise ValueError("The final relevance label contradicts the twelve criteria")
    if final["relevance"].get("category_label") != derived["label"]:
        raise ValueError("The final category label contradicts the twelve criteria")
    if final["relevance"].get("categories") != CATEGORY_MAP[derived["label"]]:
        raise ValueError("The final categories contradict the derived relevance")
    for change in final.get("changes") or []:
        if not contract.field_owned(change.get("trigger"), change.get("field")):
            raise ValueError("A change names a field its trigger does not own")
        quote = change.get("evidence_quote")
        if not isinstance(quote, str) or not quote or quote not in source:
            raise ValueError("A change is not supported by a verbatim source excerpt")
    for code in (final.get("screening") or {}).get("possible_types") or []:
        if code not in VIOLATIONS:
            raise ValueError("A final screening type is outside R03: %s" % code)
    for row in final.get("rejected") or []:
        field = row.get("field")
        if not field:
            continue
        if _value_in_final(result, field) != _value_at(phase1, field):
            raise ValueError("A rejected correction was applied anyway: %s" % field)
    if execution.get("status") in NO_CHANGE_STATUSES and final.get("changes"):
        raise ValueError("A record with no executed Phase 2 may not carry corrections")
    if final.get("publication_allowed") or final.get("violation_established"):
        raise ValueError("The consolidated assessment is advisory only")
    if final.get("automatic_referral") or final.get("human_review_module_touched"):
        raise ValueError("The pipeline never touches the live Human Review module")
    if result.get("phase1_record_digest") != contract.digest(phase1):
        raise ValueError("The Phase 1 record was modified")
    return True


__all__ = ["CATEGORY_MAP", "NO_CHANGE_STATUSES", "consolidate", "validate_consolidated"]
