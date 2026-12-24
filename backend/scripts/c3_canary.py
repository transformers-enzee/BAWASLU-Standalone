#!/usr/bin/env python3
"""One-post canary for the full C3 request and response cycle. Paid request: opt-in only.

Prepares - and only with an explicit authorisation flag sends - exactly one C3 request:

    wire contract   PHASE1_CONTEXT_20261225_C3
    contract        LAYER1_20261225_COMPACT_4
    prompt          LAYER1_PROMPT_20261225_7
    resolver        BAWASLU_GEO_RESOLVER_20261225_1
    schema          STRICT_JSON_SCHEMA (enforced by the provider, never degraded)
    requests        1  (max_attempts=1: no repair re-ask, no seed retry, no mode fallback)
    phase 2         disabled

Without ``--authorize-paid-request`` nothing leaves the machine: the preflight guard
inspects the objects a request would actually use - the loaded prompt, the schema's
contract enum, the context version and the resolver version - and the plan is printed.

If any of those identifiers differs from the C3 pair, the canary aborts before sending.

A send joins the same safeguards as the C1/C2 canaries:

* the daily paid-round ceiling and the lifetime paid-call ceiling are checked before the
  request, and a refused reservation stops the script without sending;
* ``_reserve`` writes the same append-only ``AI_TEST_SET`` audit row, so the paid call
  counts toward the lifetime ceiling even if the replica is refreshed;
* the paid call is appended to the durable run history the ceilings read as a floor, under
  its own dataset id (``BAWASLU_AI_TEST_SET_V4_C3_CANARY``) so the V4 round history and the
  test-set run list are untouched;
* the restricted diagnostic record (raw answer, validated answer, diagnostics, versions)
  is written by the layer, outside the repository.

Run it inside the API container so the deployment provider settings apply:

    docker compose ... exec -T api python scripts/c3_canary.py
    docker compose ... exec -T api python scripts/c3_canary.py --authorize-paid-request

No operational record, campaign budget, Human Review entry or test-set run row is created,
and no previous round is modified.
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

DATASET = "BAWASLU_AI_TEST_SET_V4"
# Its own dataset id: the durable usage row counts toward both ceilings without colliding
# with a real V4 round version or appearing in the test-set run list.
CANARY_DATASET = "BAWASLU_AI_TEST_SET_V4_C3_CANARY"
DEFAULT_KEY = "V4-01"
EXPECTED = {"contract": "LAYER1_20261225_COMPACT_4",
            "prompt_version": "LAYER1_PROMPT_20261225_7",
            "wire_contract": "PHASE1_CONTEXT_20261225_C3",
            "resolver": "BAWASLU_GEO_RESOLVER_20261225_1"}


def _prepare(key):
    """Everything the canary needs before a request, and no request itself."""
    os.environ["BAWASLU_LAYER1_STRICT_SCHEMA"] = "1"
    os.environ["BAWASLU_LAYER1_CONTEXT_CONTRACT"] = "C3"
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_c3_20261225 as c3_layer
    preflight = c3_layer.preflight()
    loaded = preflight["loaded"]
    dataset = testset.load_dataset(DATASET)
    case = next((t for t in dataset["tests"] if t["key"] == key), None)
    if case is None:
        raise SystemExit("Unknown test key %r in %s" % (key, DATASET))
    text = case["snapshot"]["text_content"]
    drift = {name: {"expected": want, "loaded": loaded.get(name)}
             for name, want in EXPECTED.items() if loaded.get(name) != want}
    return {"case": case, "text": text, "preflight": preflight, "drift": drift,
            "plan": {"dataset": DATASET, "test_key": key,
                     "contract": loaded.get("contract"),
                     "prompt_version": loaded.get("prompt_version"),
                     "context_contract": loaded.get("wire_contract"),
                     "resolver": loaded.get("resolver"),
                     "schema_mode": loaded.get("schema_mode"),
                     "schema_contract_enum": loaded.get("schema_contract"),
                     "strict_schema_contract_enum": loaded.get("strict_schema_contract"),
                     "strict_schema_problems": loaded.get("strict_schema_problems"),
                     "preflight_problems": preflight["problems"],
                     "identifier_drift": drift,
                     "max_provider_requests": 1, "retries": False, "fallback": False,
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
    from app import assessment_layer1_c3_20261225 as c3_layer
    reserved = _reserve(db, prepared)
    send = c3_layer.layer_sender()
    out = c3_layer.run(prepared["text"], send, max_attempts=1)
    record = {"schema_mode": out.get("schema_mode"),
              "provider_status": out.get("provider_status"),
              "contract": out.get("contract"), "prompt_version": out.get("prompt_version"),
              "ok": out.get("ok"), "error": out.get("error"), "detail": out.get("detail"),
              "attempts": out.get("attempts"), "duration_ms": out.get("duration_ms"),
              "tokens": out.get("usage"), "diagnostics": out.get("diagnostics") or [],
              "diagnostics_file": out.get("diagnostics_file")}
    result = out.get("result") or {}
    record["phase2_plan"] = result.get("phase2_plan")
    record["phase2_enabled"] = result.get("phase2_enabled")
    if out.get("ok"):
        context = result.get("context") or {}
        geography = context.get("geography") or {}
        record["geography"] = {"provinces": [{"province_code": row.get("province_code"),
                                              "basis": row.get("basis")}
                                             for row in geography.get("provinces") or []],
                               "event_provinces": geography.get("event_provinces") or [],
                               "affected_provinces": geography.get("affected_provinces") or [],
                               "unknown_locations": geography.get("unknown_locations") or [],
                               "incident_dates": [row.get("iso")
                                                  for row in context.get("incident_dates") or []],
                               "resolver_version": geography.get("resolver_version")}
        expected = prepared["case"]["expected"] or prepared["case"]["proposed_expected"]
        record["comparison"] = testset.compare(prepared["case"], expected, result)
        record["actual"] = testset._actual(result, prepared["text"])
    record["status"] = ("C3_CANARY_CONFIRMED" if record["ok"]
                        else "C3_CANARY_REJECTED" if record["provider_status"] else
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
                        help="test key to send (default %s, the C3 regression post)"
                             % DEFAULT_KEY)
    parser.add_argument("--authorize-paid-request", action="store_true",
                        help="actually send the single paid provider request")
    args = parser.parse_args(argv)

    prepared = _prepare(args.key)
    plan = prepared["plan"]
    if plan["identifier_drift"] or plan["preflight_problems"] or plan["strict_schema_problems"]:
        print(json.dumps({"status": "PREFLIGHT_ABORTED", **plan}, indent=2))
        return 2
    if not args.authorize_paid_request:
        print(json.dumps({"status": "READY_NOT_SENT", **plan}, indent=2))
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
    return 0 if record.get("phase2_enabled") is False else 4


if __name__ == "__main__":
    raise SystemExit(main())
