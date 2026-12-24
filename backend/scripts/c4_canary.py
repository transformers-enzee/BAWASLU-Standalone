#!/usr/bin/env python3
"""One-post canary for the C4 request and response cycle. Prepared; never sent on its own.

Prepares - and only with an explicit authorisation flag sends - exactly one C4 request:

    wire contract      PHASE1_CONTEXT_20261225_C4
    contract           LAYER1_20261225_COMPACT_5
    prompt             LAYER1_PROMPT_20261225_8
    resolver           BAWASLU_GEO_RESOLVER_20261225_1
    anchor vocabulary  C4_EVENT_ANCHOR_20261225_1
    schema             STRICT_JSON_SCHEMA (enforced by the provider, never degraded)
    requests           1  (max_attempts=1: no repair re-ask, no seed retry, no mode fallback)
    phase 2            disabled

The post must come from the V5 calibration subset and must carry a **frozen** two-reviewer
ground truth. Until that exists the script reports ``BLOCKED_GROUND_TRUTH_NOT_CONFIRMED``
and sends nothing: a paid evaluation is never scored against a proposal, and a holdout post
is never used for a canary.

Without ``--authorize-paid-request`` nothing leaves the machine: the preflight guard
inspects the objects a request would actually use - the loaded prompt, the schema's contract
enum, the anchor vocabulary, the context version and the resolver version - and the plan is
printed. If any identifier differs from the C4 pair the canary aborts before sending.

A send joins the same safeguards as the C1/C2/C3 canaries:

* the daily paid-round ceiling and the lifetime paid-call ceiling are checked before the
  request, and a refused reservation stops the script without sending;
* the reservation writes the same append-only ``AI_TEST_SET`` audit row, so the paid call
  counts toward the lifetime ceiling even if the replica is refreshed;
* the paid call is appended to the durable run history the ceilings read as a floor, under
  its own dataset id (``BAWASLU_AI_TEST_SET_V5_C4_CANARY``);
* the restricted diagnostic record (raw answer, validated answer, diagnostics, versions) is
  written by the layer, outside the repository.

Run it inside the API container so the deployment provider settings apply:

    docker compose ... exec -T api python scripts/c4_canary.py
    docker compose ... exec -T api python scripts/c4_canary.py --key V5-004 --dataset /path/to/frozen.json
    docker compose ... exec -T api python scripts/c4_canary.py --key V5-004 --authorize-paid-request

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

DATASET = "BAWASLU_AI_TEST_SET_V5"
DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
CANARY_DATASET = "BAWASLU_AI_TEST_SET_V5_C4_CANARY"
EXPECTED = {"contract": "LAYER1_20261225_COMPACT_5",
            "prompt_version": "LAYER1_PROMPT_20261225_8",
            "wire_contract": "PHASE1_CONTEXT_20261225_C4",
            "resolver": "BAWASLU_GEO_RESOLVER_20261225_1",
            "anchor_vocabulary": "C4_EVENT_ANCHOR_20261225_1"}


def _load(path=None):
    return json.loads(Path(path or DATASET_PATH).read_text(encoding="utf-8"))


def _ground_truth(dataset):
    block = dataset.get("ground_truth") or {}
    frozen = str(block.get("status") or "") == "FROZEN"
    return {"status": block.get("status") or "NOT_FROZEN", "version": block.get("version"),
            "frozen_at": block.get("frozen_at"), "source": block.get("source"),
            "frozen": frozen, "calibration": list(block.get("calibration") or [])}


def _prepare(key, dataset):
    """Everything the canary needs before a request, and no request itself."""
    os.environ["BAWASLU_LAYER1_STRICT_SCHEMA"] = "1"
    from app import ai_test_set_v5_20261225 as v5
    from app import assessment_layer1_c4_20261225 as c4_layer
    preflight = c4_layer.preflight()
    loaded = preflight["loaded"]
    drift = {name: {"expected": want, "loaded": loaded.get(name)}
             for name, want in EXPECTED.items() if loaded.get(name) != want}
    split = v5.split(dataset)
    ground_truth = _ground_truth(dataset)
    cases = {str(test.get("key")): test for test in dataset.get("tests") or []}
    plan = {"dataset": DATASET, "test_key": key, "calibration_size": split["calibration_size"],
            "holdout_size": split["holdout_size"], "split_preserved": split["preserved"],
            "contract": loaded.get("contract"), "prompt_version": loaded.get("prompt_version"),
            "context_contract": loaded.get("wire_contract"), "resolver": loaded.get("resolver"),
            "anchor_vocabulary": loaded.get("anchor_vocabulary"),
            "schema_mode": loaded.get("schema_mode"),
            "schema_contract_enum": loaded.get("schema_contract"),
            "strict_schema_contract_enum": loaded.get("strict_schema_contract"),
            "schema_anchor_classes": loaded.get("schema_anchor_classes"),
            "schema_date_kinds": loaded.get("schema_date_kinds"),
            "strict_schema_problems": loaded.get("strict_schema_problems"),
            "preflight_problems": preflight["problems"], "identifier_drift": drift,
            "max_provider_requests": 1, "retries": False, "fallback": False,
            "phase2_enabled": False, "ground_truth": ground_truth,
            "candidates": split["calibration"]}
    prepared = {"plan": plan, "dataset": dataset, "case": None, "text": None,
                "expected": {}, "ground_truth": ground_truth}
    if key is None:
        return prepared
    case = cases.get(str(key))
    if case is None:
        prepared["plan"]["refusal"] = "UNKNOWN_TEST_KEY"
        return prepared
    if str(key) not in set(split["calibration"]):
        prepared["plan"]["refusal"] = "HOLDOUT_POST"
        return prepared
    prepared.update(case=case, text=(case.get("snapshot") or {}).get("text_content"),
                    expected=case.get("expected") or {})
    prepared["plan"]["stratum"] = case.get("stratum")
    prepared["plan"]["post_chars"] = len(prepared["text"] or "")
    prepared["plan"]["ground_truth_fields"] = sorted(prepared["expected"])
    return prepared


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
    version = 1 + max([int(row.get("run_version") or 0) for row in rows
                       if row.get("dataset_id") == CANARY_DATASET] or [0])
    row = {"dataset_id": CANARY_DATASET, "run_version": version,
           "contract": record.get("contract"), "prompt_version": record.get("prompt_version"),
           "model": reserved["model"], "status": record.get("status"),
           "requests_used": 1, "cache_hits": 0, "usage": record.get("tokens") or {},
           "started_at": reserved["started_at"].isoformat(),
           "completed_at": datetime.utcnow().isoformat(),
           "comparison": record.get("comparison") or [], "results": [],
           "report": {"schema_mode": record.get("schema_mode"),
                      "provider_status": record.get("provider_status"),
                      "ok": record.get("ok"), "error": record.get("error"),
                      "anchor_vocabulary": EXPECTED["anchor_vocabulary"],
                      "diagnostics": record.get("diagnostics") or []}}
    merged = {"%s/%06d" % (item.get("dataset_id"), int(item.get("run_version") or 0)): item
              for item in rows}
    merged["%s/%06d" % (CANARY_DATASET, version)] = row
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(merged[key], ensure_ascii=False) + "\n"
                                 for key in sorted(merged)), encoding="utf-8")
    os.replace(temporary, path)
    return {"dataset_id": CANARY_DATASET, "run_version": version, "requests_used": 1,
            "file": str(path)}


def _actual(result):
    """The C4 facts the canary reports, read from the validated answer."""
    context = result.get("context") or {}
    geography = context.get("geography") or {}
    anchor = context.get("event_anchor") or {}
    return {"provinces": [row.get("province_code") for row in geography.get("provinces") or []],
            "basis": {row.get("province_code"): row.get("basis")
                      for row in geography.get("provinces") or []},
            "roles": {row.get("mention"): row.get("role")
                      for row in context.get("locations") or []},
            "anchor_class": anchor.get("anchor_class"),
            "anchor_status": context.get("anchor_status"),
            "anchor_value": anchor.get("value"),
            "unknown": not (geography.get("provinces") or []),
            "incident_dates": [row.get("iso") for row in context.get("incident_dates") or []],
            "event_provinces": geography.get("event_provinces") or [],
            "affected_provinces": geography.get("affected_provinces") or []}


def _compare(expected, actual):
    """Deterministic comparison of the answer against the frozen ground truth labels."""
    checks = []

    def check(field, got):
        if field not in expected:
            checks.append({"field": field, "status": "NO_GROUND_TRUTH", "actual": got})
            return
        want = expected[field]
        same = json.dumps(want, sort_keys=True) == json.dumps(got, sort_keys=True)
        checks.append({"field": field, "status": "MATCH" if same else "MISMATCH",
                       "expected": want, "actual": got})

    check("provinces", actual["provinces"])
    check("geographic_roles", actual["roles"])
    check("event_anchor_class", actual["anchor_class"] or actual["anchor_status"])
    check("unknown_outcome", actual["unknown"])
    check("relevance", None)
    return checks


def _run(prepared, db):
    """Reserve, send the single request, then log the paid call durably."""
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_c4_20261225 as c4_layer
    reserved = _reserve(db, prepared)
    send = c4_layer.layer_sender()
    out = c4_layer.run(prepared["text"], send, max_attempts=1)
    record = {"schema_mode": out.get("schema_mode"),
              "provider_status": out.get("provider_status"),
              "contract": out.get("contract"), "prompt_version": out.get("prompt_version"),
              "ok": out.get("ok"), "error": out.get("error"), "detail": out.get("detail"),
              "attempts": out.get("attempts"), "duration_ms": out.get("duration_ms"),
              "tokens": out.get("usage"), "diagnostics": out.get("diagnostics") or [],
              "diagnostics_file": out.get("diagnostics_file"),
              "test_key": prepared["plan"]["test_key"],
              "anchor_vocabulary": EXPECTED["anchor_vocabulary"]}
    result = out.get("result") or {}
    record["phase2_plan"] = result.get("phase2_plan")
    record["phase2_enabled"] = result.get("phase2_enabled")
    if out.get("ok"):
        record["actual"] = _actual(result)
        record["anchor_checks"] = (result.get("context") or {}).get("anchor_checks") or []
        record["comparison"] = _compare(prepared["expected"], record["actual"])
    record["status"] = ("C4_CANARY_CONFIRMED" if record["ok"]
                        else "C4_CANARY_REJECTED" if record["provider_status"] else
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
    parser.add_argument("--key", default=None,
                        help="V5 calibration post to send (default: the first calibration "
                             "post with a frozen ground truth)")
    parser.add_argument("--dataset", default=None,
                        help="frozen V5 dataset (default: the committed V5 dataset)")
    parser.add_argument("--authorize-paid-request", action="store_true",
                        help="actually send the single paid provider request")
    args = parser.parse_args(argv)

    dataset = _load(args.dataset)
    prepared = _prepare(args.key, dataset)
    plan = prepared["plan"]
    if plan["identifier_drift"] or plan["preflight_problems"] or plan["strict_schema_problems"]:
        print(json.dumps({"status": "PREFLIGHT_ABORTED", **plan}, indent=2))
        return 2
    if plan.get("refusal"):
        print(json.dumps({"status": plan["refusal"], **plan}, indent=2))
        return 2
    if prepared["case"] is None:
        print(json.dumps({"status": "NO_POST_SELECTED", **plan}, indent=2))
        return 2
    if not prepared["ground_truth"]["frozen"] or not prepared["expected"]:
        print(json.dumps({"status": "BLOCKED_GROUND_TRUTH_NOT_CONFIRMED", **plan,
                          "reason": ("the calibration post has no frozen two-reviewer ground "
                                     "truth; a paid evaluation is never scored against a "
                                     "proposal")}, indent=2))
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
