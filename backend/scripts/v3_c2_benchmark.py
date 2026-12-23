#!/usr/bin/env python3
"""Five-post C2 benchmark for the V3 dataset. Paid requests: opt-in only.

Prepares - and only with an explicit authorisation flag sends - at most five Phase 1
requests, one per V3 post:

    contract   LAYER1_20261223_COMPACT_3
    context    PHASE1_CONTEXT_20261223_C2
    prompt     LAYER1_PROMPT_20261223_6
    schema     STRICT_JSON_SCHEMA (enforced by the provider, never degraded)
    requests   at most 5 (one per post; max_attempts=1: no repair re-ask, no retry, no
               fallback to JSON-object mode)
    phase 2    disabled

Without ``--authorize-paid-requests`` nothing leaves the machine: the strict schema is
validated offline, the plan and the untouched V3 expectations are printed, and the script
exits 0.

Every send joins the same safeguards as an interactive run: the daily and lifetime
ceilings are checked before each request, ``_reserve`` writes the append-only audit row,
and the round is appended to the durable history under its own dataset id
(``BAWASLU_AI_TEST_SET_V3_C2``), so the V1-V3 round history and both canary rows are
untouched.

Diagnostics are switched on for this process only, so the raw answer, the validated
answer and every rejected field stay in the restricted owner-only store. The durable
usage row keeps only counts, verdicts and token totals - never a raw excerpt.

    docker compose ... exec -T api python scripts/v3_c2_benchmark.py
    docker compose ... exec -T api python scripts/v3_c2_benchmark.py --authorize-paid-requests
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET = "BAWASLU_AI_TEST_SET_V3"
BENCHMARK_DATASET = "BAWASLU_AI_TEST_SET_V3_C2"
KEYS = ("V3-01", "V3-02", "V3-03", "V3-04", "V3-05")
MAX_REQUESTS = 5
# Diagnostics that mean the validator, not the model, produced the accepted answer.
CORRECTING = ("DOWNGRADED", "DROPPED", "QUOTE_NOT_IN_SOURCE", "REJECTED", "NORMALISED")


def _prepare():
    """Everything the benchmark needs before a request, and no request itself."""
    os.environ["BAWASLU_LAYER1_COMPACT_CONTRACT"] = "1"
    os.environ["BAWASLU_LAYER1_STRICT_SCHEMA"] = "1"
    os.environ["BAWASLU_LAYER1_CONTEXT_CONTRACT"] = "C2"
    from app import ai_test_set_v1 as testset
    from app import assessment_context_c2_20261223 as c2_contract
    from app import assessment_layer1_20261209 as layer1
    from app.assessment_layer1_compact_20261223 import validate_strict_schema

    problems = validate_strict_schema(c2_contract.strict_wire_schema())
    # The mode is read from the environment rather than from a module constant an earlier
    # import in the same process may have frozen; _send_one refuses a stale module.
    compact = layer1._compact_enabled()
    c2 = layer1._context_c2_enabled() and compact
    strict = layer1._strict_enabled() and compact
    if not (compact and c2 and strict):
        raise SystemExit("Strict C2 mode was not selected; refusing to continue")
    contract, prompt_version = layer1.identifiers(compact, c2)
    cases = {case["key"]: case for case in testset.load_dataset(DATASET)["tests"]}
    missing = [key for key in KEYS if key not in cases]
    if missing:
        raise SystemExit("Dataset is missing %s" % ", ".join(missing))
    posts = [{"key": key, "case": cases[key],
              "text": cases[key]["snapshot"]["text_content"],
              "expected": cases[key]["expected"] or cases[key]["proposed_expected"]}
             for key in KEYS]
    return {"posts": posts, "problems": problems,
            "plan": {"dataset": DATASET, "posts": list(KEYS),
                     "contract": contract, "prompt_version": prompt_version,
                     "context_contract": c2_contract.WIRE_CONTRACT,
                     "schema_mode": layer1.SCHEMA_MODE_STRICT,
                     "strict_schema_problems": problems,
                     "max_provider_requests": MAX_REQUESTS, "retries": False,
                     "fallback": False, "phase2_enabled": False}}


def _actor(db):
    """The account the paid call is attributed to in the audit log."""
    from app.models import User
    email = os.getenv("BAWASLU_BOOTSTRAP_ADMIN_EMAIL", "").strip()
    user = db.query(User).filter(User.email == email).first() if email else None
    user = user or db.query(User).order_by(User.id).first()
    if user is None:
        raise SystemExit("No user to attribute the paid call to; stopping")
    return user


def _reserve(db, key):
    from app import ai_provider_config
    from app import ai_test_set_v1 as testset
    caps = testset.limits()
    used_today = testset._used_today(db)
    calls_used = testset._total_calls_used(db)
    if used_today >= caps["daily_runs"]:
        raise SystemExit("Daily paid-round ceiling reached (%d of %d); stopping"
                         % (used_today, caps["daily_runs"]))
    if calls_used >= caps["total_calls"]:
        raise SystemExit("Lifetime paid-call ceiling reached (%d of %d); stopping"
                         % (calls_used, caps["total_calls"]))
    model = ai_provider_config.model("OPENAI_MODEL")
    if not testset._reserve(db, _actor(db), key, model, dataset_id=DATASET):
        raise SystemExit("The lifetime ceiling refused the reservation; stopping")
    return {"model": model, "daily_rounds_before": used_today,
            "lifetime_calls_before": calls_used, "caps": caps,
            "started_at": datetime.utcnow()}


def _corrections(diagnostics):
    return [item for item in diagnostics or []
            if any(token in str(item.get("code") or "") for token in CORRECTING)]


def _send_one(db, post):
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_20261209 as layer1
    if not (layer1.C2 and layer1.COMPACT):
        raise SystemExit("The layer module is not in strict C2 mode; refusing to send")
    reserved = _reserve(db, post["key"])
    started = time.monotonic()
    out = layer1.run_layer1(post["text"], layer1.layer_sender(), max_attempts=1)
    duration_ms = int((time.monotonic() - started) * 1000)
    result = out.get("result") or {}
    record = {"key": post["key"], "scenario": post["case"].get("scenario"),
              "contract": out.get("contract"), "prompt_version": out.get("prompt_version"),
              "ok": bool(out.get("ok")), "error": out.get("error"),
              "detail": out.get("detail"), "provider_status": out.get("provider_status"),
              "schema_mode": out.get("schema_mode"), "attempts": out.get("attempts"),
              "duration_ms": duration_ms, "tokens": out.get("usage") or {},
              "diagnostics": out.get("diagnostics") or [],
              "corrections": _corrections(out.get("diagnostics")),
              "raw": out.get("raw"), "validated": result,
              "reservation": {"daily_rounds_before": reserved["daily_rounds_before"],
                              "lifetime_calls_before": reserved["lifetime_calls_before"]},
              "started_at": reserved["started_at"].isoformat()}
    if out.get("ok"):
        record["comparison"] = testset.compare(post["case"], post["expected"], result)
        record["actual"] = testset._actual(result, post["text"])
    else:
        record["comparison"] = None
        record["actual"] = None
    return record


def _raw_view(record):
    """What the model itself said, before the validator touched anything."""
    raw = record.get("raw") or {}
    context = raw.get("context") or {}
    date = context.get("incident_date")
    return {"relevance_yes": [code for code, letters in (raw.get("states") or {}).items()
                              if isinstance(letters, str) and letters.startswith("Y")],
            "others": raw.get("others"),
            "support_entries": len(raw.get("support") or []),
            "incident_date": date,
            "event_anchor": context.get("event_anchor"),
            "locations": context.get("locations") or [],
            "activities": context.get("activities") or []}


def _validated_view(record):
    validated = record.get("validated") or {}
    assessment = validated.get("assessment") or {}
    context = validated.get("context") or {}
    date = context.get("incident_date") or {}
    return {"relevance": (assessment.get("relevance") or {}).get("relevance"),
            "possible_types": assessment.get("possible_types") or [],
            "context_review_types": assessment.get("context_review_types") or [],
            "unclassified_conduct": assessment.get("unclassified_conduct"),
            "incident_date": ({"precision": date.get("precision"), "iso": date.get("iso"),
                               "value": date.get("value"), "uncertainty": date.get("uncertainty"),
                               "establishes_date": date.get("establishes_date"),
                               "about": date.get("about")} if date else None),
            "event_anchor": context.get("event_anchor"),
            "locations": context.get("locations") or [],
            "activities": context.get("activities") or [],
            "clues": context.get("clues") or [],
            "diagnostic_codes": [item.get("code") for item in record.get("diagnostics") or []]}


def _report(results):
    """The raw, validated and comparison views of one round, for review."""
    usable = [r for r in results if r["ok"]]
    checks = {"matched": 0, "mismatched": 0, "corrected": 0}
    for record in usable:
        comparison = record.get("comparison") or {}
        checks["matched"] += len(comparison.get("correct") or [])
        checks["mismatched"] += len(comparison.get("incorrect") or [])
        if record["corrections"]:
            checks["corrected"] += len(comparison.get("correct") or [])
    tokens = {"input_tokens": 0, "output_tokens": 0}
    for record in results:
        for key in tokens:
            tokens[key] += int((record.get("tokens") or {}).get(key) or 0)
    return {"usable_posts": len(usable), "posts_requested": len(results),
            "expectation_checks": checks,
            "validator_corrected_posts": [r["key"] for r in usable if r["corrections"]],
            "tokens": tokens,
            "duration_ms": sum(int(r.get("duration_ms") or 0) for r in results),
            "per_post": [{"key": r["key"], "status": ("OK" if r["ok"] else "FAILED"),
                          "provider_status": r.get("provider_status"),
                          "raw": _raw_view(r), "validated": _validated_view(r),
                          "comparison": r.get("comparison"),
                          "actual": r.get("actual"),
                          "corrections": r.get("corrections"),
                          "tokens": r.get("tokens"),
                          "duration_ms": r.get("duration_ms")} for r in results]}


def _log_durable(results, model):
    """Append the round to the durable history the ceilings read as a floor."""
    from app import ai_test_set_v1 as testset
    directory = Path(os.environ.get("BAWASLU_DURABLE_HISTORY_DIR") or "/data/uploads/history")
    path = directory / "ai_test_set_runs.jsonl"
    rows = list(testset._durable_runs())
    version = 1 + max([int(r.get("run_version") or 0) for r in rows
                       if r.get("dataset_id") == BENCHMARK_DATASET] or [0])
    report = _report(results)
    row = {"dataset_id": BENCHMARK_DATASET, "run_version": version,
           "contract": results[0].get("contract") if results else None,
           "prompt_version": results[0].get("prompt_version") if results else None,
           "model": model, "status": "C2_BENCHMARK_COMPLETE",
           "requests_used": len(results),
           "cache_hits": 0,
           "usage": {"input_tokens": report["tokens"]["input_tokens"],
                     "output_tokens": report["tokens"]["output_tokens"],
                     "usage_reported": True},
           "started_at": results[0]["started_at"] if results else datetime.utcnow().isoformat(),
           "completed_at": datetime.utcnow().isoformat(),
           "comparison": [], "results": [],
           "report": {"usable_posts": report["usable_posts"],
                      "expectation_checks": report["expectation_checks"],
                      "validator_corrected_posts": report["validator_corrected_posts"],
                      "per_post": [{"key": r["key"], "status": ("OK" if r["ok"] else "FAILED"),
                                    "provider_status": r.get("provider_status"),
                                    "actual": r.get("actual"),
                                    "comparison": r.get("comparison"),
                                    "diagnostics": [item.get("code") for item
                                                    in r.get("diagnostics") or []]}
                                   for r in results]}}
    merged = {"%s/%06d" % (r.get("dataset_id"), int(r.get("run_version") or 0)): r
              for r in rows}
    merged["%s/%06d" % (BENCHMARK_DATASET, version)] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(merged[key], ensure_ascii=False) + "\n"
                                 for key in sorted(merged)), encoding="utf-8")
    os.replace(temporary, path)
    return {"dataset_id": BENCHMARK_DATASET, "run_version": version,
            "requests_used": len(results), "file": str(path)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--authorize-paid-requests", action="store_true",
                        help="send the five paid provider requests (one per post)")
    args = parser.parse_args(argv)

    prepared = _prepare()
    if prepared["problems"]:
        print(json.dumps({"status": "STRICT_SCHEMA_UNSUPPORTED",
                          "problems": prepared["problems"]}, indent=2))
        return 2
    if not args.authorize_paid_requests:
        print(json.dumps({"status": "READY_NOT_SENT", "plan": prepared["plan"],
                          "expectations": {post["key"]: post["expected"]
                                           for post in prepared["posts"]}}, indent=2))
        return 0

    # Restricted diagnostics, this process only: the raw answers stay in the owner-only
    # store, and the durable usage row keeps counts and verdicts only.
    os.environ["BAWASLU_ASSESSMENT_DIAGNOSTICS"] = "1"
    from app.db import SessionLocal
    db = SessionLocal()
    results = []
    try:
        for post in prepared["posts"]:
            if len(results) >= MAX_REQUESTS:
                break
            record = _send_one(db, post)
            results.append(record)
            if not record["ok"] and not record.get("provider_status"):
                break  # a provider outage is not retried; the round stops here
        record_usage = _log_durable(results, os.getenv("OPENAI_MODEL") or "unknown")
    finally:
        db.close()
    print(json.dumps({"status": "BENCHMARK_COMPLETE", "durable_usage": record_usage,
                      "report": _report(results)}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
