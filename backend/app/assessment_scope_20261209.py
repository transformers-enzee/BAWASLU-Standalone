"""Framework relevance and potential-violation records from one validated Phase 1 result.

Both capabilities are explicit deployment switches. When a switch is off its record is
reported as NOT_ASSESSED, never as a negative finding. Screening is preliminary: it
never decides legality, never scores a person and never adds a violation count to the
Command Centre without a recorded human decision. Catalogs come from the bundled draft
registry (R03), so no violation or legal category is invented here.
"""
import os

from .assessment_methodology_20261207 import BR, ER
from .assessment_registry_cache_20261207 import DraftRegistryCache, read_bundled_review
from .assessment_registry_projection_20261207 import compact_review

RELEVANCE_ENV = "BAWASLU_SCOPE_ELECTORAL_RELEVANCE"
VIOLATION_ENV = "BAWASLU_SCOPE_POTENTIAL_VIOLATION"
HUMAN_DECISIONS = ("FLAG_CONFIRMED", "FURTHER_INVESTIGATION")
_CRITERION = {"YES": "SUPPORTED", "NO": "NOT_SUPPORTED", "UNDETERMINED": "UNRESOLVED"}


def _switch(name):
    """Deployment switch: only an explicit off value disables the capability."""
    return os.getenv(name, "1").strip().lower() not in ("0", "false", "no", "off")


def capabilities():
    return {"relevance": _switch(RELEVANCE_ENV),
            "potential_violation": _switch(VIOLATION_ENV)}


def _brief(cache=None):
    return compact_review(read_bundled_review(cache or DraftRegistryCache()))


def _dimension(codes, criteria, lookup):
    """One relevance dimension from its own criteria; never a combined score."""
    states = [criteria.get(c, "UNDETERMINED") for c in codes]
    status = ("SUPPORTED" if "YES" in states else
              "NOT_SUPPORTED" if all(s == "NO" for s in states) else "UNRESOLVED")
    return {"status": status,
            "criteria": [{"code": c, "label": lookup[c]["name_en"],
                          "label_id": lookup[c]["name_id"],
                          "definition": lookup[c]["definition"]}
                         for c in codes if criteria.get(c) == "YES"]}


def relevance_record(assessment, brief=None):
    """Automatic electoral and BAWASLU relevance, kept as separate dimensions."""
    brief = brief or _brief()
    relevance = assessment.get("relevance") or {}
    if not _switch(RELEVANCE_ENV):
        return {"status": "NOT_ASSESSED", "label": "NOT_ASSESSED",
                "electoral": {"status": "NOT_ASSESSED", "criteria": []},
                "bawaslu": {"status": "NOT_ASSESSED", "criteria": []},
                "criteria": {}, "pending": [], "reason": "CAPABILITY_DISABLED"}
    criteria = relevance.get("criteria") or {}
    lookup = {r["id"]: r for r in brief["relevance"]}
    label = relevance.get("relevance")
    if label not in ("RELEVANT", "IRRELEVANT", "UNDETERMINED"):
        label = "UNDETERMINED"
    return {"status": {"RELEVANT": "SUPPORTED", "IRRELEVANT": "NOT_SUPPORTED"}
                      .get(label, "UNRESOLVED"),
            "label": label,
            "electoral": _dimension(ER, criteria, lookup),
            "bawaslu": _dimension(BR, criteria, lookup),
            "criteria": {c: _CRITERION.get(criteria.get(c), "UNRESOLVED") for c in ER + BR},
            "pending": list(relevance.get("pending") or [])}


def violation_record(assessment, brief=None):
    """Potential violation types with their supporting quote; never a finding."""
    brief = brief or _brief()
    catalog = {"version": brief["version"], "status": brief["status"]}
    if not _switch(VIOLATION_ENV):
        return {"status": "NOT_ASSESSED", "possible": [], "context_review": [],
                "not_indicated": [], "catalog": catalog, "reason": "CAPABILITY_DISABLED",
                "legal_status": "NOT_ASSESSED", "requires_human_verification": True,
                "command_centre": "NOT_COUNTED"}
    screening = assessment.get("screening") or {}
    evidence = assessment.get("screening_evidence") or {}
    lookup = {r["id"]: r for r in brief["violations"]}

    def entries(codes):
        return [{"code": c, "label": lookup[c]["name_en"], "label_id": lookup[c]["name_id"],
                 "definition": lookup[c]["definition_en"], "quote": evidence.get(c)}
                for c in codes if c in lookup]

    possible = entries(assessment.get("possible_types") or [])
    context = entries(assessment.get("context_review_types") or [])
    status = ("POSSIBLE" if possible else "CONTEXT_REVIEW" if context else
              "UNRESOLVED" if "UNDETERMINED" in screening.values() else "NO_INDICATION")
    return {"status": status, "possible": possible, "context_review": context,
            "not_indicated": sorted(c for c, s in screening.items()
                                    if s in ("NO_INDICATION", "NOT_APPLICABLE")),
            "catalog": catalog, "legal_status": "NOT_ASSESSED",
            "requires_human_verification": True, "command_centre": "NOT_COUNTED"}


def counts_as_potential_violation(record, human_decision=None):
    """A screened type is countable only after a recorded human decision."""
    if human_decision not in HUMAN_DECISIONS:
        return False
    return bool(record and record.get("status") in ("POSSIBLE", "CONTEXT_REVIEW"))


def phase1_record(result, cache=None):
    """One framework record for a validated Phase 1 result or its assessment block."""
    cache = cache or DraftRegistryCache()
    brief = compact_review(read_bundled_review(cache))
    assessment = result.get("assessment") if isinstance(result.get("assessment"), dict) else result
    return {"contract": assessment.get("contract"),
            "registry": {"version": brief["version"], "status": brief["status"],
                         "digest": cache.identity[1]},
            "relevance": relevance_record(assessment, brief),
            "violation": violation_record(assessment, brief),
            "capabilities": capabilities(),
            "legal_status": "NOT_ASSESSED", "publication_allowed": False}


def _failed(error, detail=""):
    return {"status": "FAILED", "error": error, "detail": detail[:200],
            "possible": [], "context_review": [], "legal_status": "NOT_ASSESSED",
            "requires_human_verification": True, "command_centre": "NOT_COUNTED"}


def framework_screening(post_text, *, applicable, reserve, capacity):
    """Run Phase 1 relevance and violation screening for one post, best-effort.

    Every provider attempt is reserved before it is sent, and a provider, contract or
    budget failure is returned as an explicit failure so it never reads as a cleared
    post and never disturbs the assessment already paid for.
    """
    if not applicable or not (_switch(RELEVANCE_ENV) or _switch(VIOLATION_ENV)):
        return {"record": None, "requests": [], "attempted_requests": 0}
    from .assessment_layer1_20261209 import layer_sender, run_layer1
    try:
        send_layer = layer_sender()
    except ValueError:
        return {"record": _failed("PROVIDER_NOT_CONFIGURED"),
                "requests": [], "attempted_requests": 0}
    if capacity < 1:
        return {"record": {"status": "NOT_ASSESSED", "reason": "NO_REQUEST_CAPACITY",
                           "legal_status": "NOT_ASSESSED",
                           "requires_human_verification": True,
                           "command_centre": "NOT_COUNTED"},
                "requests": [], "attempted_requests": 0}
    usages = []
    attempted = 0

    def send(messages):
        nonlocal attempted
        if attempted >= capacity:
            raise RuntimeError("No request capacity")
        if not reserve():
            raise RuntimeError("Reservation unavailable")
        attempted += 1
        raw = send_layer(messages)
        usages.append(raw.get("usage"))
        return raw

    out = run_layer1(post_text, send)
    requests = [{"status": "ATTEMPTED", "usage": usage} for usage in usages]
    if not out["ok"]:
        return {"record": _failed(out.get("error") or "UNKNOWN", out.get("detail") or ""),
                "requests": requests, "attempted_requests": attempted}
    return {"record": out["layer"]["scope"], "requests": requests,
            "attempted_requests": attempted}
