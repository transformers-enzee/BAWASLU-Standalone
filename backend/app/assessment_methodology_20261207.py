"""Isolated 20261207 methodology primitives. No network, DB writes or live dispatch.
Draft references are intentionally not usable as approved runtime knowledge.
"""
import json
from pathlib import Path

VERSION = "20261207-draft.1"
ER = tuple(f"ER{i:02}" for i in range(1, 7))
BR = tuple(f"BR{i:02}" for i in range(1, 7))
VIOLATIONS = tuple(f"V{i:02}" for i in range(1, 25)) + ("V99",)
STATES = frozenset(("YES", "NO", "UNDETERMINED"))

def load_draft_bundle():
    bundle = json.loads(Path(__file__).with_name("assessment_reference_seed_20261207.json").read_text(encoding="utf-8"))
    if bundle.get("version") != VERSION or bundle.get("active") is not False:
        raise ValueError("Unexpected draft reference state")
    if tuple(x["id"] for x in bundle["relevance"]) != ER + BR:
        raise ValueError("Invalid relevance criteria")
    if set(bundle["registries"]) != {f"R{i:02}" for i in range(1, 7)}:
        raise ValueError("Invalid registry set")
    if tuple(x["id"] for x in bundle["registries"]["R03"]["records"]) != VIOLATIONS:
        raise ValueError("Invalid violation catalog")
    return bundle

def three_state_or(values):
    values = tuple(values)
    if not values or any(not isinstance(v, str) or v not in STATES for v in values):
        raise ValueError("Invalid criterion state")
    if "YES" in values:
        return "YES"
    if "UNDETERMINED" in values:
        return "UNDETERMINED"
    return "NO"

def classify_relevance(answers):
    if not isinstance(answers, dict) or set(answers) != set(ER + BR):
        raise ValueError("Exactly twelve criterion answers required")
    er = three_state_or(answers[k] for k in ER)
    br = three_state_or(answers[k] for k in BR)
    overall = three_state_or((er, br))
    categories = [k for k, v in (("ELECTORAL_OPERATIONS", er), ("BAWASLU_REPUTATION", br)) if v == "YES"]
    pending = [k for k, v in (("ER", er), ("BR", br)) if v == "UNDETERMINED"]
    return {"er": er, "br": br, "relevance": {"YES":"RELEVANT","NO":"IRRELEVANT","UNDETERMINED":"UNDETERMINED"}[overall],
            "categories": categories, "pending": pending,
            # Per-criterion states are kept so a reviewer can see which criterion
            # carried a relevance decision; they are not a score.
            "criteria": {k: answers[k] for k in ER + BR}}

def further_assessment(*, eligible, relevance=False, context=False, violation=False, verification=False, ai_needed=False):
    values = (eligible, relevance, context, violation, verification, ai_needed)
    if any(type(v) is not bool for v in values):
        raise ValueError("Resolved Boolean gate inputs required")
    reasons = [k for k,v in (("P201",relevance),("P202",context),("P203",violation),("P204",verification)) if v]
    return {"further_assessment": eligible and bool(reasons),
            "phase2_ai": eligible and bool(reasons) and ai_needed,
            "reasons": reasons if eligible else []}

def nominal_request_ceiling(unique_posts):
    if type(unique_posts) is not int or unique_posts < 0:
        raise ValueError("Nonnegative unique post count required")
    return 4 * unique_posts
