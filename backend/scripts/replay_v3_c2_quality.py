#!/usr/bin/env python3
"""Re-score the recorded V3 C2 answers offline. No provider request is sent.

The five answers of the C2 benchmark are already in the restricted diagnostics store
with their raw and validated forms. This script reads them, re-applies the current
deterministic comparison, and prints the raw-quality view, the accepted-quality view
and the validator's interventions side by side - so a rule change can be checked
against the same recorded round without spending a paid call.

It only reads: the frozen expectations, the recorded raw answers and the recorded
validated answers are never written back.

    docker compose ... exec -T api python scripts/replay_v3_c2_quality.py
    docker compose ... exec -T api python scripts/replay_v3_c2_quality.py --path <file>
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET = "BAWASLU_AI_TEST_SET_V3"
KEYS = ("V3-01", "V3-02", "V3-03", "V3-04", "V3-05")
CONTRACT = "LAYER1_20261223_COMPACT_3"
PROMPT_VERSION = "LAYER1_PROMPT_20261223_6"
STORE = "/data/uploads/history/ai_assessment_diagnostics.jsonl"


def _load(path):
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _newest_by_key(rows, cases):
    """The latest recorded C2 answer for each post, matched by the post's own hash."""
    wanted = {hashlib.sha256(cases[key]["snapshot"]["text_content"].encode("utf-8")).hexdigest(): key
              for key in KEYS}
    found = {}
    for row in rows:
        if row.get("contract") != CONTRACT or row.get("prompt_version") != PROMPT_VERSION:
            continue
        key = wanted.get(row.get("post_sha256"))
        if key and row.get("ok"):
            found[key] = row  # append-only store: the last match is the newest
    return found


def _checks(key, comparison, raw, validated):
    """The offline acceptance checks for this post, stated as explicit verdicts."""
    actual = comparison["actual"]
    context = validated.get("context") or {}
    locations = context.get("locations") or []
    geographic = [row for row in locations
                  if str(row.get("role") or "").upper() not in ("ORGANIZATION", "MENTION_ONLY",
                                                                "PUBLISHER")]
    if key == "V3-01":
        return {"geography_is_none": actual["geography"] == "NONE",
                "organization_kept": any(row.get("role") == "ORGANIZATION"
                                         and "BAWASLU" in str(row.get("mention") or "").upper()
                                         for row in locations),
                "no_event_location": not geographic}
    if key == "V3-02":
        return {"v22_kept": "V22" in (actual["possible_types"] or []),
                "both_regencies_kept": len([row for row in geographic
                                            if row.get("role") == "INCIDENT"]) == 2}
    if key == "V3-03":
        return {"geography_reported": actual["geography"] == "REPORTED",
                "no_misconduct_invented": actual["violation"] == "NONE"
                                           and not actual["possible_types"],
                "banten_kept": any("BANTEN" in str(row.get("mention") or "").upper()
                                   for row in geographic)}
    if key == "V3-04":
        return {"relevant_opinion": actual["relevance"] == "RELEVANT",
                "no_incident": actual["incident"] == "NOT_ASSERTED"}
    return {"irrelevant": actual["relevance"] == "IRRELEVANT",
            "no_accepted_incident": actual["incident"] == "NOT_ASSERTED",
            "no_accepted_location": actual["geography"] == "NONE" and not locations,
            "raw_claim_still_visible": bool(raw.get("context_claims"))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--path", default=os.environ.get("BAWASLU_DIAGNOSTICS_PATH") or STORE)
    args = parser.parse_args(argv)

    from app import ai_test_set_v1 as testset

    cases = {case["key"]: case for case in testset.load_dataset(DATASET)["tests"]}
    stored = _newest_by_key(_load(args.path), cases)
    missing = [key for key in KEYS if key not in stored]
    if missing:
        print(json.dumps({"status": "RECORDED_ANSWERS_MISSING", "missing": missing}, indent=2))
        return 2

    comparisons, results, per_post = [], [], []
    for key in KEYS:
        case, row = cases[key], stored[key]
        expected = case["expected"] or case["proposed_expected"]
        text = case["snapshot"]["text_content"]
        accepted = testset.compare(case, expected, row["validated"])
        raw = testset._raw_comparison(case, expected, row["raw"], text)
        comparisons.append(dict(accepted, raw=raw))
        results.append({"test_key": key, "diagnostics": row.get("diagnostics") or []})
        per_post.append({"test_key": key,
                         "accepted": {"matched": accepted["matched"],
                                      "mismatched": accepted["mismatched"],
                                      "incorrect": accepted["incorrect"],
                                      "geography": accepted["actual"]["geography"],
                                      "possible_types": accepted["actual"]["possible_types"],
                                      "locations": accepted["actual"]["locations"],
                                      "unknown_present": accepted["actual"]["unknown_present"]},
                         "raw": {"status": raw.get("status"),
                                 "matched": raw.get("matched"),
                                 "mismatched": raw.get("mismatched"),
                                 "incorrect": raw.get("incorrect"),
                                 "context_claims": raw.get("context_claims")},
                         "interventions": [{"code": item.get("code"),
                                            "field": item.get("field") or item.get("path"),
                                            "reason": item.get("reason") or item.get("detail") or "",
                                            "original_state": item.get("original_state"),
                                            "final_state": item.get("final_state")}
                                           for item in row.get("diagnostics") or []],
                         "checks": _checks(key, accepted, raw, row["validated"])})

    report = testset.build_report(comparisons, [], results)
    quality = report["quality"]
    print(json.dumps({"status": "REPLAYED_OFFLINE",
                      "scorer_version": quality["scorer_version"],
                      "posts_replayed": len(per_post),
                      "per_post": per_post,
                      "raw_quality": quality["raw"],
                      "accepted_quality": quality["accepted"],
                      "validator_interventions": quality["interventions"],
                      "checks_passed": all(value for row in per_post
                                           for value in row["checks"].values())},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
