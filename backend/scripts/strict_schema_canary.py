#!/usr/bin/env python3
"""One-post canary for provider-enforced strict schema output. Paid request: opt-in only.

Prepares - and only with an explicit authorisation flag sends - exactly one Phase 1
request:

    contract   LAYER1_20261223_COMPACT_2
    prompt     LAYER1_PROMPT_20261223_5
    schema     STRICT_JSON_SCHEMA (enforced by the provider, never degraded)
    requests   1  (max_attempts=1: no repair re-ask, no seed retry, no mode fallback)
    phase 2    disabled

Without ``--authorize-paid-request`` nothing leaves the machine: the strict schema is
validated offline, the plan is printed and the script exits 0.

A send joins the same safeguards as an interactive run:

* the daily paid-round ceiling and the lifetime paid-call ceiling are checked before
  the request, and a refused reservation stops the script without sending;
* ``_reserve`` writes the same append-only ``AI_TEST_SET`` audit row, so the paid call
  counts toward the lifetime ceiling even if the replica is refreshed;
* the paid call is appended to the durable run history the ceilings read as a floor
  (``ai_test_set_runs.jsonl``), under its own dataset id so the V1-V3 round history and
  the test-set run list are untouched.

With the flag, the single answer is validated and the run record is printed: the schema
mode actually used, the provider status, the validation diagnostics, tokens, duration,
and the comparison against the dataset expectation.

Run it inside the API container so the deployment provider settings apply:

    docker compose ... exec -T api python scripts/strict_schema_canary.py
    docker compose ... exec -T api python scripts/strict_schema_canary.py --authorize-paid-request

No operational record, campaign budget, Human Review entry or test-set run row is
created, and no previous round is modified.
"""
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET = "BAWASLU_AI_TEST_SET_V3"
# Its own dataset id: the durable usage row counts toward both ceilings without
# colliding with a real V3 round version or appearing in the test-set run list.
CANARY_DATASET = "BAWASLU_AI_TEST_SET_V3_CANARY"
DEFAULT_KEY = "V3-01"


def _prepare(key, c2=False):
    """Everything the canary needs before a request, and no request itself."""
    os.environ["BAWASLU_LAYER1_COMPACT_CONTRACT"] = "1"
    os.environ["BAWASLU_LAYER1_STRICT_SCHEMA"] = "1"
    os.environ["BAWASLU_LAYER1_CONTEXT_CONTRACT"] = "C2" if c2 else ""
    from app import ai_test_set_v1 as testset
    from app import assessment_context_c2_20261223 as c2_contract
    from app import assessment_layer1_20261209 as layer1
    from app.assessment_layer1_compact_20261223 import (
        COMPACT_CONTRACT, validate_strict_schema, wire_schema,
    )
    if layer1.schema_mode() != layer1.SCHEMA_MODE_STRICT:
        raise SystemExit("Strict schema mode is not active; refusing to prepare a canary "
                         "that would measure JSON-object mode.")
    dataset = testset.load_dataset(DATASET)
    case = next((t for t in dataset["tests"] if t["key"] == key), None)
    if case is None:
        raise SystemExit("Unknown test key %r in %s" % (key, DATASET))
    text = case["snapshot"]["text_content"]
    schema = c2_contract.wire_schema() if c2 else wire_schema()
    return {"case": case, "text": text,
            "plan": {"dataset": DATASET, "test_key": key,
                     "contract": layer1.CONTRACT,
                     "prompt_version": layer1.PROMPT_VERSION,
                     "context_contract": c2_contract.WIRE_CONTRACT if c2 else COMPACT_CONTRACT,
                     "schema_mode": layer1.schema_mode(),
                     "strict_schema_problems": validate_strict_schema(
                         c2_contract.strict_wire_schema() if c2 else None),
                     "states_required": len(schema["properties"]["states"]["required"]),
                     "max_provider_requests": 1, "fallback": False, "retries": False,
                     "phase2_enabled": False, "post_chars": len(text)}}


def _actor(db):
    """The account the paid call is attributed to in the audit log."""
    from app.models import User
    email = os.getenv("BAWASLU_BOOTSTRAP_ADMIN_EMAIL", "").strip()
    user = db.query(User).filter(User.email == email).first() if email else None
    user = user or db.query(User).order_by(User.id).first()
    if user is None:
        raise SystemExit("No user to attribute the paid call to; refusing to send")
    return user


def _reserve(db, prepared):
    """Join the existing paid-call reservation before anything is sent."""
    from app import ai_provider_config
    from app import ai_test_set_v1 as testset
    caps = testset.limits()
    used_today = testset._used_today(db)
    calls_used = testset._total_calls_used(db)
    if used_today >= caps["daily_runs"]:
        raise SystemExit("Daily paid-round ceiling reached (%d of %d); not sending"
                         % (used_today, caps["daily_runs"]))
    if calls_used >= caps["total_calls"]:
        raise SystemExit("Lifetime paid-call ceiling reached (%d of %d); not sending"
                         % (calls_used, caps["total_calls"]))
    model = ai_provider_config.model("OPENAI_MODEL")
    if not testset._reserve(db, _actor(db), prepared["plan"]["test_key"], model,
                            dataset_id=DATASET):
        raise SystemExit("The lifetime ceiling refused the reservation; not sending")
    return {"model": model, "caps": caps, "daily_rounds_before": used_today,
            "lifetime_calls_before": calls_used, "started_at": datetime.utcnow()}


def _log_durable(record, reserved):
    """Append the paid call to the durable history the ceilings read as a floor."""
    from app import ai_test_set_v1 as testset
    directory = Path(os.environ.get("BAWASLU_DURABLE_HISTORY_DIR") or "/data/uploads/history")
    path = directory / "ai_test_set_runs.jsonl"
    rows = list(testset._durable_runs())
    version = 1 + max([int(r.get("run_version") or 0) for r in rows
                       if r.get("dataset_id") == CANARY_DATASET] or [0])
    row = {"dataset_id": CANARY_DATASET, "run_version": version,
           "contract": record.get("contract"), "prompt_version": record.get("prompt_version"),
           "model": reserved["model"], "status": record.get("status"),
           "requests_used": 1, "cache_hits": 0, "usage": record.get("tokens") or {},
           "started_at": reserved["started_at"].isoformat(),
           "completed_at": datetime.utcnow().isoformat(),
           "comparison": [], "results": [],
           "report": {"schema_mode": record.get("schema_mode"),
                      "provider_status": record.get("provider_status"),
                      "ok": record.get("ok"), "error": record.get("error"),
                      "diagnostics": record.get("diagnostics") or []}}
    merged = {"%s/%06d" % (r.get("dataset_id"), int(r.get("run_version") or 0)): r
              for r in rows}
    merged["%s/%06d" % (CANARY_DATASET, version)] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(merged[k], ensure_ascii=False) + "\n"
                                 for k in sorted(merged)), encoding="utf-8")
    os.replace(temporary, path)
    return {"dataset_id": CANARY_DATASET, "run_version": version, "requests_used": 1,
            "file": str(path)}


def _run(prepared, db):
    """Reserve, send the single request, then log the paid call durably."""
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_20261209 as layer1
    reserved = _reserve(db, prepared)
    send = layer1.layer_sender()
    out = layer1.run_layer1(prepared["text"], send, max_attempts=1)
    record = {"schema_mode": out.get("schema_mode"),
              "provider_status": out.get("provider_status"),
              "contract": out.get("contract"), "prompt_version": out.get("prompt_version"),
              "ok": out.get("ok"), "error": out.get("error"), "detail": out.get("detail"),
              "attempts": out.get("attempts"), "duration_ms": out.get("duration_ms"),
              "tokens": out.get("usage"), "diagnostics": out.get("diagnostics") or []}
    result = out.get("result") or {}
    plan = result.get("phase2_plan") or {}
    record["phase2_execution_allowed"] = plan.get("execution_allowed")
    if out.get("ok"):
        expected = prepared["case"]["expected"] or prepared["case"]["proposed_expected"]
        record["comparison"] = testset.compare(prepared["case"], expected, result)
        record["actual"] = testset._actual(result, prepared["text"])
    record["status"] = ("STRICT_SCHEMA_CONFIRMED" if record["ok"]
                        else "STRICT_SCHEMA_REJECTED" if record["provider_status"] else
                        "PROVIDER_FAILURE")
    record["reservation"] = {"daily_rounds_before": reserved["daily_rounds_before"],
                             "lifetime_calls_before": reserved["lifetime_calls_before"],
                             "caps": reserved["caps"]}
    record["durable_usage"] = _log_durable(record, reserved)
    record["lifetime_calls_after"] = testset._total_calls_used(db)
    record["daily_rounds_after"] = testset._used_today(db)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=DEFAULT_KEY,
                        help="test key to send (default %s, the post the V99 defect lost)"
                             % DEFAULT_KEY)
    parser.add_argument("--authorize-paid-request", action="store_true",
                        help="actually send the single paid provider request")
    parser.add_argument("--context-c2", action="store_true",
                        help="use the C2 approximate-date context contract "
                             "(LAYER1_20261223_COMPACT_3 / LAYER1_PROMPT_20261223_6)")
    args = parser.parse_args(argv)

    prepared = _prepare(args.key, args.context_c2)
    if prepared["plan"]["strict_schema_problems"]:
        print(json.dumps({"status": "STRICT_SCHEMA_UNSUPPORTED",
                          "problems": prepared["plan"]["strict_schema_problems"]}, indent=2))
        return 2
    if not args.authorize_paid_request:
        print(json.dumps({"status": "READY_NOT_SENT", **prepared["plan"]}, indent=2))
        return 0

    from app.db import SessionLocal
    db = SessionLocal()
    try:
        record = _run(prepared, db)
    finally:
        db.close()
    print(json.dumps(record, indent=2))
    if not record["ok"]:
        return 3
    return 0 if record.get("phase2_execution_allowed") is False else 4


if __name__ == "__main__":
    raise SystemExit(main())
