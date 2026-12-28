#!/usr/bin/env python3
"""Offline replay of C4 Calibration Batch 1 through the corrected deterministic pipeline.

The three paid answers of Batch 1 are already persisted - the parsed raw answer, the exact
provider text, the validated answer and the diagnostics, each tied to its run id. This script
replays those *stored* answers, and never calls a provider: the model's contribution is read
from disk exactly as it arrived, so a replay measures the validator and the comparison, not
the model.

For every post it reports the frozen reference, the original raw prediction, the original
validated output, the replay-validated output, both comparison results, and the deterministic
corrections that account for any change. The original paid run records are read, never
rewritten, so the batch's own reported score stays its own.

    docker compose ... exec -T api python scripts/c4_replay_batch1.py
    docker compose ... exec -T api python scripts/c4_replay_batch1.py --out /tmp/replay.json

Nothing here is evidence of model accuracy: a replay can only show what the deterministic
pipeline does with an answer that was already paid for.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

REPLAY_VERSION = "C4_BATCH1_REPLAY_20261228_1"
CANARY_DATASET = "BAWASLU_AI_TEST_SET_V5_C4_CANARY"
DEFAULT_DATASET = ("/data/uploads/v5-review/c4-calibration-20261228-frozen/"
                   "v5_frozen_C4_BATCH1_20261228.json")
DEFAULT_RESULTS = "/data/uploads/v5-review/c4-calibration-20261228-batch1"
DEFAULT_HISTORY = "/data/uploads/history"
RUNS = {"V5-103": "BAWASLU_AI_TEST_SET_V5_C4_CANARY/000003",
        "V5-043": "BAWASLU_AI_TEST_SET_V5_C4_CANARY/000004",
        "V5-096": "BAWASLU_AI_TEST_SET_V5_C4_CANARY/000005"}


def _canary():
    """The canary's own comparison and reporting helpers, imported by path."""
    path = Path(__file__).with_name("c4_canary.py")
    spec = importlib.util.spec_from_file_location("c4_canary_replay", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _versions():
    from app import assessment_context_c4_20261225 as c4
    from app import c4_comparison_20261228 as comparison
    from app import c4_screening_derivation_20261228 as derivation
    return {"prompt_version": c4.PROMPT_VERSION, "wire_contract": c4.WIRE_CONTRACT,
            "anchor_checks": c4.ANCHOR_CHECKS_VERSION,
            "date_checks": c4.DATE_CHECKS_VERSION, "geo_checks": c4.GEO_CHECKS_VERSION,
            "resolver": c4.RESOLVER_VERSION,
            "comparison": comparison.COMPARISON_VERSION,
            "screening_derivation": derivation.DERIVATION_VERSION}


def _diagnostic_line(path, run_id):
    """The stored answer for one run: the parsed raw answer and the exact provider text."""
    found = None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("run_id") == run_id:
                found = row
    return found


def _original(directory, key):
    path = Path(directory) / ("%s.result.json" % key)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _raw_actual(raw, source):
    """The model's own prediction in the comparison's shape, before any deterministic check.

    It reads only what the model wrote: its roles, anchor, relevance, screening states and
    dates. Two things are still deterministic and are stated as such in the report - the
    province codes come from the frozen resolver applied to the model's own mentions, and the
    screening states are folded by the versioned derivation - because the answer carries no
    province list and no single screening label of its own.
    """
    from app import c4_screening_derivation_20261228 as derivation
    from app.assessment_phase1_contract_20261207 import validate_phase1
    from app.geography_resolution_20261225 import attribute_geography
    from app import assessment_context_c4_20261225 as c4
    canonical = c4.expand_c4(raw, [])
    assessment = validate_phase1(canonical["assessment"], source, True, [])
    context = canonical["context"]
    locations = [row for row in context.get("locations") or [] if isinstance(row, dict)]
    geography = attribute_geography(locations, source)
    anchor = context.get("event_anchor") if isinstance(context.get("event_anchor"), dict) else {}
    folded = derivation.derive(assessment.get("screening"), assessment.get("possible_types"),
                               assessment.get("relevance"))
    return {"provinces": [row.get("province_code") for row in geography.get("provinces") or []],
            "basis": {row.get("province_code"): row.get("basis")
                      for row in geography.get("provinces") or []},
            "roles": {row.get("mention"): row.get("role") for row in locations},
            "anchor_class": anchor.get("anchor_class"),
            "anchor_status": context.get("anchor_status"),
            "anchor_value": anchor.get("value"),
            "unknown": not (geography.get("provinces") or []),
            "relevance": (assessment.get("relevance") or {}).get("relevance"),
            "violation": folded["status"],
            "violation_derivation": folded,
            "dates": [{"value": row.get("value"), "kind": row.get("kind")}
                      for row in context.get("dates") or [] if isinstance(row, dict)],
            "incident_dates": [row.get("iso") for row in context.get("dates") or []
                               if isinstance(row, dict) and row.get("kind") == "INCIDENT_DATE"],
            "event_provinces": geography.get("event_provinces") or [],
            "affected_provinces": geography.get("affected_provinces") or []}


def _changes(before, after):
    """The validated fields the corrected pipeline moved, with both values."""
    moved = []
    for field in sorted(set(before) | set(after)):
        if field in ("violation_derivation",):
            continue
        if json.dumps(before.get(field), sort_keys=True) != json.dumps(after.get(field),
                                                                      sort_keys=True):
            moved.append({"field": field, "before": before.get(field),
                          "after": after.get(field)})
    return moved


def _codes(diagnostics):
    return sorted({str(row.get("code")) for row in diagnostics or []})


def replay(key, dataset, run_id, diagnostics_path, results_dir):
    """One post: stored answer → corrected validator → comparison, twice."""
    from app import assessment_context_c4_20261225 as c4
    canary = _canary()
    case = next((row for row in dataset["tests"] if str(row.get("key")) == str(key)), None)
    if case is None:
        raise SystemExit("post %s is not in the frozen dataset" % key)
    source = (case.get("snapshot") or {}).get("text_content") or ""
    expected = case.get("scored_expectations") or case.get("expected") or {}
    line = _diagnostic_line(diagnostics_path, run_id)
    if line is None:
        raise SystemExit("no stored answer for run %s" % run_id)
    if line.get("post_sha256") != hashlib.sha256(source.encode("utf-8")).hexdigest():
        raise SystemExit("stored answer for %s does not match the frozen post text" % key)
    if line.get("raw") is None:
        raise SystemExit("stored answer for %s carries no parsed raw answer" % key)

    diagnostics = []
    result = c4.validate_phase1_c4(line["raw"], source, None, diagnostics)
    actual = canary._actual(result)
    checks = canary._compare(expected, actual)
    raw_actual = _raw_actual(line["raw"], source)
    raw_checks = canary._compare(expected, raw_actual)
    original = _original(results_dir, key) or {}
    original_actual = original.get("actual") or {}
    return {"key": key, "run_id": run_id, "stratum": case.get("stratum"),
            "reference": expected,
            "raw_prediction": (original.get("report") or {}).get("raw_interpretation"),
            "original_validated": original_actual,
            "replay_validated": actual,
            "changed_fields": _changes(original_actual, actual),
            "original_comparison": original.get("comparison") or [],
            "original_score": (original.get("report") or {}).get("score"),
            "raw_validated_shape": raw_actual,
            "raw_comparison": raw_checks, "raw_score": canary._score(raw_checks),
            "replay_comparison": checks, "replay_score": canary._score(checks),
            "diagnostics": {"original": _codes(
                                [dict(row, code=row.get("code"))
                                 for row in original.get("diagnostics") or []]),
                            "replay": _codes(diagnostics)},
            "replay_diagnostic_detail": diagnostics,
            "replay_anchor_checks": (result.get("context") or {}).get("anchor_checks") or []}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--results", default=DEFAULT_RESULTS)
    parser.add_argument("--history", default=os.environ.get("BAWASLU_DURABLE_HISTORY_DIR")
                        or DEFAULT_HISTORY)
    parser.add_argument("--out", default=None, help="where to write the replay record")
    args = parser.parse_args(argv)

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    diagnostics_path = Path(args.history) / "ai_assessment_diagnostics.jsonl"
    posts = [replay(key, dataset, run_id, diagnostics_path, args.results)
             for key, run_id in RUNS.items()]
    totals = {
        "original_matched": sum(int((p["original_score"] or {}).get("matched") or 0)
                                for p in posts),
        "original_scored": sum(int((p["original_score"] or {}).get("scored_fields") or 0)
                               for p in posts),
        "raw_matched": sum(p["raw_score"]["matched"] for p in posts),
        "raw_scored": sum(p["raw_score"]["scored_fields"] for p in posts),
        "replay_matched": sum(p["replay_score"]["matched"] for p in posts),
        "replay_scored": sum(p["replay_score"]["scored_fields"] for p in posts),
        "not_comparable": sorted({row.get("field") for p in posts
                                  for row in p["replay_comparison"]
                                  if row.get("status") == "NOT_COMPARABLE"})}
    record = {"replay_version": REPLAY_VERSION, "dataset": CANARY_DATASET,
              "provider_requests": 0, "versions": _versions(), "posts": posts,
              "totals": totals}
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(record, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    print(json.dumps({"replay_version": REPLAY_VERSION, "versions": record["versions"],
                      "totals": totals,
                      "posts": [{"key": p["key"], "original": p["original_score"],
                                 "raw": p["raw_score"], "replay": p["replay_score"],
                                 "changed_fields": [c["field"] for c in p["changed_fields"]]}
                                for p in posts]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
