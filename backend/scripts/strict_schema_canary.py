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
validated offline, the plan is printed and the script exits 0. With the flag, the single
answer is validated and the run record is printed: the schema mode actually used, the
provider status, the validation diagnostics, tokens, duration, and the comparison against
the dataset expectation.

Run it inside the API container so the deployment provider settings apply:

    docker compose ... exec -T api python scripts/strict_schema_canary.py
    docker compose ... exec -T api python scripts/strict_schema_canary.py --authorize-paid-request

Nothing is written: no database row, no run-history entry, no staging or production
change. Existing history is untouched.
"""
import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET = "BAWASLU_AI_TEST_SET_V3"
DEFAULT_KEY = "V3-01"


def _prepare(key):
    """Everything the canary needs before a request, and no request itself."""
    os.environ["BAWASLU_LAYER1_COMPACT_CONTRACT"] = "1"
    os.environ["BAWASLU_LAYER1_STRICT_SCHEMA"] = "1"
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_20261209 as layer1
    from app.assessment_layer1_compact_20261223 import (
        validate_strict_schema, wire_schema,
    )
    if layer1.schema_mode() != layer1.SCHEMA_MODE_STRICT:
        raise SystemExit("Strict schema mode is not active; refusing to prepare a canary "
                         "that would measure JSON-object mode.")
    dataset = testset.load_dataset(DATASET)
    case = next((t for t in dataset["tests"] if t["key"] == key), None)
    if case is None:
        raise SystemExit("Unknown test key %r in %s" % (key, DATASET))
    text = case["snapshot"]["text_content"]
    return {"case": case, "text": text,
            "plan": {"dataset": DATASET, "test_key": key,
                     "contract": layer1.CONTRACT,
                     "prompt_version": layer1.PROMPT_VERSION,
                     "schema_mode": layer1.schema_mode(),
                     "strict_schema_problems": validate_strict_schema(),
                     "states_required": len(wire_schema()["properties"]["states"]["required"]),
                     "max_provider_requests": 1, "fallback": False, "retries": False,
                     "phase2_enabled": False, "post_chars": len(text)}}


def _run(prepared):
    """Send the single authorized request and describe exactly what came back."""
    from app import ai_test_set_v1 as testset
    from app import assessment_layer1_20261209 as layer1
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
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--key", default=DEFAULT_KEY,
                        help="test key to send (default %s, the post the V99 defect lost)"
                             % DEFAULT_KEY)
    parser.add_argument("--authorize-paid-request", action="store_true",
                        help="actually send the single paid provider request")
    args = parser.parse_args(argv)

    prepared = _prepare(args.key)
    if prepared["plan"]["strict_schema_problems"]:
        print(json.dumps({"status": "STRICT_SCHEMA_UNSUPPORTED",
                          "problems": prepared["plan"]["strict_schema_problems"]}, indent=2))
        return 2
    if not args.authorize_paid_request:
        print(json.dumps({"status": "READY_NOT_SENT", **prepared["plan"]}, indent=2))
        return 0

    record = _run(prepared)
    record["status"] = ("STRICT_SCHEMA_CONFIRMED" if record["ok"]
                        else "STRICT_SCHEMA_REJECTED" if record["provider_status"] else
                        "PROVIDER_FAILURE")
    print(json.dumps(record, indent=2))
    if not record["ok"]:
        return 3
    return 0 if record.get("phase2_execution_allowed") is False else 4


if __name__ == "__main__":
    raise SystemExit(main())
