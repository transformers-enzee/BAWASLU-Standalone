"""Deterministic two-layer reconciliation and routing decision.

Pure functions only: no provider call, no database, no identity scoring and no
publication path. The AI layers produce bounded answers; this module decides
whether the two layers agree and where the post is routed.

Routing targets follow the decision methodology:
  DISCARD      both layers irrelevant - never enters the Inbox
  AUTO_CLEAR   relevant, no plausible violation, layers agree, nothing missing
  INTEL_INBOX  relevant with a plausible violation (HR02)
  HUMAN_REVIEW material layer mismatch (HR01) or critical information missing (HR03)
  RETRY        technical failure - never auto-cleared
"""
from .assessment_methodology_20261207 import three_state_or

VERSION = "20261209-draft.1"
CONTRACT = "RECONCILIATION_20261209_DRAFT_1"

TARGETS = ("DISCARD", "AUTO_CLEAR", "INTEL_INBOX", "HUMAN_REVIEW", "RETRY")
AGREEMENTS = ("AGREE", "MINOR", "MATERIAL")
SCREEN_STATES = ("NOT_APPLICABLE", "NO_INDICATION", "NEEDS_CONTEXT", "POSSIBLE", "UNDETERMINED")
UNRESOLVED = ("NEEDS_CONTEXT", "UNDETERMINED")

HR_MISMATCH = "HR01"
HR_VIOLATION = "HR02"
HR_MISSING = "HR03"

LAYER_KEYS = ("relevance", "screening", "candidates", "location", "critical_missing")


def _layer(raw, name):
    if not isinstance(raw, dict):
        raise ValueError(f"{name} layer must be an object")
    missing = [k for k in LAYER_KEYS if k not in raw]
    if missing:
        raise ValueError(f"{name} layer missing {', '.join(missing)}")
    relevance = raw["relevance"]
    if not isinstance(relevance, dict) or "relevance" not in relevance:
        raise ValueError(f"{name} relevance result required")
    if relevance["relevance"] not in ("RELEVANT", "IRRELEVANT", "UNDETERMINED"):
        raise ValueError(f"{name} relevance classification invalid")
    screening = raw["screening"]
    if not isinstance(screening, dict) or not screening:
        raise ValueError(f"{name} screening answers required")
    for key, value in screening.items():
        if not isinstance(key, str) or not key:
            raise ValueError(f"{name} screening key invalid")
        if value not in SCREEN_STATES:
            raise ValueError(f"{name} screening state invalid for {key}")
    candidates = raw["candidates"]
    if not isinstance(candidates, (list, tuple)) or any(not isinstance(c, str) for c in candidates):
        raise ValueError(f"{name} candidates must be reference ids")
    location = raw["location"]
    if location is not None:
        if not isinstance(location, dict):
            raise ValueError(f"{name} location must be an object or null")
        for key in ("province_code", "regency_code"):
            if location.get(key) is not None and not isinstance(location[key], str):
                raise ValueError(f"{name} {key} must be text or null")
    critical = raw["critical_missing"]
    if not isinstance(critical, (list, tuple)) or any(not isinstance(c, str) for c in critical):
        raise ValueError(f"{name} critical_missing must be text items")
    return {"relevance": relevance, "screening": screening, "candidates": sorted(set(candidates)),
            "location": location, "critical_missing": [c for c in critical if c]}


def _combined_relevance(first, second):
    states = {"RELEVANT": "YES", "IRRELEVANT": "NO", "UNDETERMINED": "UNDETERMINED"}
    return three_state_or((states[first], states[second]))


def plausible_violations(layer):
    return sorted(k for k, v in layer["screening"].items() if v == "POSSIBLE")


def unresolved_violations(layer):
    return sorted(k for k, v in layer["screening"].items() if v in UNRESOLVED)


def reconcile(layer1, layer2):
    """Compare two independent layers field by field."""
    a = _layer(layer1, "layer1")
    b = _layer(layer2, "layer2")
    material = []
    minor = []
    if a["relevance"]["relevance"] != b["relevance"]["relevance"]:
        material.append("relevance")
    plausible_a, plausible_b = set(plausible_violations(a)), set(plausible_violations(b))
    if plausible_a != plausible_b:
        material.append("violations")
    elif set(unresolved_violations(a)) != set(unresolved_violations(b)):
        minor.append("violation_context")
    if a["candidates"] != b["candidates"]:
        minor.append("candidates")
    if (a["location"] or {}) != (b["location"] or {}):
        minor.append("location")
    agreement = "MATERIAL" if material else ("MINOR" if minor else "AGREE")
    return {"contract": CONTRACT, "agreement": agreement,
            "mismatches": material + minor, "material": material, "minor": minor,
            "plausible": sorted(plausible_a | plausible_b)}


def route(layer1, layer2, technical_failure=False):
    """Decide the routing target for one post from both layer results."""
    if type(technical_failure) is not bool:
        raise ValueError("technical_failure must be Boolean")
    if technical_failure:
        return {"contract": CONTRACT, "target": "RETRY", "reason_codes": [],
                "agreement": None, "mismatches": [], "plausible": []}
    a = _layer(layer1, "layer1")
    b = _layer(layer2, "layer2")
    result = reconcile(a, b)
    codes = []
    if result["agreement"] == "MATERIAL":
        target = "HUMAN_REVIEW"
        codes.append(HR_MISMATCH)
    else:
        combined = _combined_relevance(a["relevance"]["relevance"], b["relevance"]["relevance"])
        if combined == "NO":
            target = "DISCARD"
        elif combined == "UNDETERMINED":
            target = "HUMAN_REVIEW"
            codes.append(HR_MISSING)
        elif result["plausible"]:
            target = "INTEL_INBOX"
            codes.append(HR_VIOLATION)
        elif (a["critical_missing"] or b["critical_missing"]
              or unresolved_violations(a) or unresolved_violations(b)):
            target = "HUMAN_REVIEW"
            codes.append(HR_MISSING)
        else:
            target = "AUTO_CLEAR"
    result.update({"target": target, "reason_codes": codes})
    return result
