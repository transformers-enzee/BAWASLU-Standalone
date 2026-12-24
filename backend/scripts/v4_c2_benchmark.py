#!/usr/bin/env python3
"""One V4 group of five posts under the frozen C2 pair. Paid requests: opt-in only.

The V4 baseline is fifteen posts in three groups of five. This script prepares - and
only with an explicit authorisation flag sends - at most five Phase 1 requests, one per
post of the chosen group:

    contract   LAYER1_20261223_COMPACT_3
    context    PHASE1_CONTEXT_20261223_C2
    prompt     LAYER1_PROMPT_20261223_6
    schema     STRICT_JSON_SCHEMA (provider-enforced, never degraded)
    scorer     AI_TEST_SET_SCORER_20261223_2 (unchanged; extraction is measured apart)
    requests   5 (max_attempts=1: no repair re-ask, no retry, no fallback)
    phase 2    disabled

Without ``--authorize-paid-requests`` nothing leaves the machine: the strict schema is
validated offline, the group, the frozen versions and the paid-call ceilings are printed,
and the script exits 0. The whole baseline is three invocations, one per group, and no
run is scheduled or repeated automatically.

Every send joins the same safeguards as an interactive run: the daily and lifetime
ceilings are checked before each request, ``_reserve`` writes the append-only audit row,
and the round is stored under the V4 dataset id with its comparison, report and usage.

    docker compose ... exec -T api python scripts/v4_c2_benchmark.py --group A
    docker compose ... exec -T api python scripts/v4_c2_benchmark.py --group A --authorize-paid-requests
"""
import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET = "BAWASLU_AI_TEST_SET_V4"
FROZEN = {"contract": "LAYER1_20261223_COMPACT_3",
          "context": "PHASE1_CONTEXT_20261223_C2",
          "prompt_version": "LAYER1_PROMPT_20261223_6",
          "scorer": "AI_TEST_SET_SCORER_20261223_2"}
MAX_REQUESTS = 5
MODE_ENV = {"BAWASLU_LAYER1_COMPACT_CONTRACT": "1",
            "BAWASLU_LAYER1_STRICT_SCHEMA": "1",
            "BAWASLU_LAYER1_CONTEXT_CONTRACT": "C2"}


def _select_mode():
    """Fix the layer's mode before any app module is imported.

    The layer reads its mode once, at import, into module constants (``C2``,
    ``COMPACT``, ``CONTRACT``, ``PROMPT_VERSION``). A flag set after that import is
    reported by ``identifiers`` but never used by the request or the validator, which is
    how the first Group A round recorded COMPACT_3 / PROMPT_6 while answering and
    validating under COMPACT_2 / PROMPT_5. Called by ``main`` before its app imports, and
    by ``_prepare`` for a caller that loads this script late.
    """
    os.environ.update(MODE_ENV)


def _loaded_mode(layer1):
    """What the layer would actually send: its identifiers, its schema and its prompt.

    The constants alone are not enough. A process can freeze the right contract id and
    still build the wrong schema or the wrong prompt block, so the schema's contract enum
    and the two prompt markers are read from the objects a request would use.
    """
    schema = layer1.layer1_schema()
    contract_enum = ((schema.get("properties") or {}).get("contract") or {}).get("enum") or []
    messages = layer1.build_messages("probe")
    user = messages[1]["content"] if len(messages) > 1 else ""
    return {"contract": layer1.CONTRACT, "prompt_version": layer1.PROMPT_VERSION,
            "context": "C2" if layer1.C2 else "C1", "compact": bool(layer1.COMPACT),
            "schema_contract": list(contract_enum),
            "prompt_contract_line": ("contract: " + FROZEN["context"]) in user,
            "prompt_has_date_note": layer1.C2_DATE_NOTE.splitlines()[0] in user}


def _mode_problems(layer1, loaded=None):
    """Every reason the loaded mode is not the frozen pair. Empty means it matches."""
    loaded = loaded or _loaded_mode(layer1)
    problems = []
    if loaded["contract"] != FROZEN["contract"]:
        problems.append("contract %s" % loaded["contract"])
    if loaded["prompt_version"] != FROZEN["prompt_version"]:
        problems.append("prompt %s" % loaded["prompt_version"])
    if loaded["context"] != "C2":
        problems.append("context %s" % loaded["context"])
    if loaded["schema_contract"] != [FROZEN["context"]]:
        problems.append("schema %s" % ",".join(loaded["schema_contract"]))
    if not loaded["prompt_contract_line"]:
        problems.append("prompt contract line missing")
    if not loaded["prompt_has_date_note"]:
        problems.append("prompt date note missing")
    return problems


def _prepare(group, confirmed):
    """Everything the round needs before a request, and no request itself.

    ``confirmed`` is the set of test keys a developer has confirmed on the test-set
    page. The frozen dataset file keeps ``expected`` empty on purpose, so the gate has
    to read the confirmation the page stored, never the file.
    """
    _select_mode()
    from app import ai_test_set_v1 as testset
    from app import assessment_context_c2_20261223 as c2_contract
    from app import assessment_layer1_20261209 as layer1
    from app.assessment_layer1_compact_20261223 import validate_strict_schema

    dataset = testset.load_dataset(DATASET)
    problems = validate_strict_schema(c2_contract.strict_wire_schema())
    compact = layer1._compact_enabled()
    c2 = layer1._context_c2_enabled() and compact
    strict = layer1._strict_enabled() and compact
    if not (compact and c2 and strict):
        raise SystemExit("Strict C2 mode was not selected; refusing to continue")
    contract, prompt_version = layer1.identifiers(compact, c2)
    running = {"contract": contract, "context": c2_contract.WIRE_CONTRACT,
               "prompt_version": prompt_version, "scorer": testset.SCORER_VERSION}
    # ``identifiers`` reads the flags at call time; the request, the schema and the
    # validator use what the layer froze at import. A process that imported the layer
    # earlier has the two disagree, so the loaded mode is checked apart.
    layer_mode = _loaded_mode(layer1)
    layer_problems = _mode_problems(layer1, layer_mode)
    layer_matches = not layer_problems
    drift = {name: (FROZEN[name], running[name]) for name in FROZEN
             if FROZEN[name] != running[name]}
    if drift:
        raise SystemExit("The running versions differ from the frozen V4 pair: "
                         + json.dumps(drift, sort_keys=True))
    if dataset.get("scorer") != testset.SCORER_VERSION:
        raise SystemExit("The dataset scorer differs from the running scorer; stopping")
    groups = {item["id"]: item for item in dataset.get("groups") or []}
    if group not in groups:
        raise SystemExit("Unknown group %s; choose one of %s"
                         % (group, ", ".join(sorted(groups))))
    chosen = groups[group]["keys"]
    if len(chosen) > MAX_REQUESTS:
        raise SystemExit("A group may not exceed %d paid requests" % MAX_REQUESTS)
    cases = {case["key"]: case for case in dataset["tests"]}
    missing = [key for key in chosen if key not in cases]
    if missing:
        raise SystemExit("Dataset is missing %s" % ", ".join(missing))
    posts = [{"key": key, "scenario": cases[key]["scenario"],
              "confirmed": key in confirmed} for key in chosen]
    return {"group": group, "title": groups[group]["title"], "keys": chosen,
            "posts": posts, "problems": problems, "running": running,
            "plan": {"dataset": DATASET, "group": group, "posts": chosen,
                     "unconfirmed": [p["key"] for p in posts if not p["confirmed"]],
                     "versions": running, "strict_schema_problems": problems,
                     "layer_constants": layer_mode, "layer_problems": layer_problems,
                     "layer_matches_frozen": layer_matches,
                     "max_provider_requests": MAX_REQUESTS, "retries": False,
                     "fallback": False, "phase2_enabled": False}}


def _ceilings(db):
    from app import ai_test_set_v1 as testset
    caps = testset.limits()
    return {"caps": caps, "daily_used": testset._used_today(db),
            "lifetime_used": testset._total_calls_used(db)}


def _actor(db):
    from app.models import User
    email = os.getenv("BAWASLU_BOOTSTRAP_ADMIN_EMAIL", "").strip()
    user = db.query(User).filter(User.email == email).first() if email else None
    user = user or db.query(User).order_by(User.id).first()
    if user is None:
        raise SystemExit("No user to attribute the paid call to; stopping")
    return user


def main():
    parser = argparse.ArgumentParser(description="One V4 group under the frozen C2 pair")
    parser.add_argument("--group", required=True, help="A, B or C")
    parser.add_argument("--authorize-paid-requests", action="store_true",
                        help="actually send the group's five paid requests")
    args = parser.parse_args()

    # Before any app import: the layer reads its mode once, at import.
    _select_mode()
    from app import assessment_layer1_20261209 as layer1
    from app import ai_test_set_v1 as testset
    from app.db import SessionLocal
    # A process that imported the layer before this call froze the wrong mode. Stop before
    # the database, the plan and every paid path, naming what did not match.
    problems = _mode_problems(layer1)
    if problems:
        raise SystemExit("The layer did not load the frozen mode (" + "; ".join(problems)
                         + "); run the harness in a fresh process")
    db = SessionLocal()
    try:
        prepared = _prepare(args.group.strip().upper(),
                            set(testset._expectations(db, DATASET)))
        ceilings = _ceilings(db)
        plan = dict(prepared["plan"], ceilings=ceilings,
                    all_expectations_confirmed=all(p["confirmed"] for p in prepared["posts"]))
        print(json.dumps(plan, indent=2, default=str))
        if not args.authorize_paid_requests:
            print("Dry plan only: no request sent. Re-run with --authorize-paid-requests "
                  "after a developer confirms every expectation in this group.")
            return 0
        if not plan["all_expectations_confirmed"]:
            raise SystemExit("A group expectation is unconfirmed; refusing to send")
        if not plan["layer_matches_frozen"]:
            raise SystemExit("The layer froze a different mode at import: "
                             + json.dumps(plan["layer_constants"], sort_keys=True)
                             + "; run the harness in a fresh process")
        if ceilings["daily_used"] >= ceilings["caps"]["daily_runs"]:
            raise SystemExit("Daily paid-round ceiling reached; no request made")
        if ceilings["lifetime_used"] >= ceilings["caps"]["total_calls"]:
            raise SystemExit("Lifetime paid-call ceiling reached; no request made")
        body = testset.RunRequest(dataset_id=DATASET, confirm_ai_cost=True,
                                  test_keys=prepared["keys"], use_cache=True)
        out = testset.run_test_set(db, _actor(db), body)
        quality = out["report"].get("quality") or {}
        summary = {"run_version": out["run_version"], "status": out["status"],
                   "contract": out["contract"], "prompt_version": out["prompt_version"],
                   "model": out["model"], "requests_used": out["requests_used"],
                   "cache_hits": out["cache_hits"], "usage": out["usage"],
                   "scorer_version": quality.get("scorer_version"),
                   "raw": quality.get("raw"), "accepted": quality.get("accepted"),
                   "extraction": (quality.get("extraction") or {}).get("accepted"),
                   "interventions": (quality.get("interventions") or {}).get("total")}
        print(json.dumps(summary, indent=2, default=str))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
