#!/usr/bin/env python3
"""Replay the durable evaluation history into a refreshed local database.

`export_durable_history.py` copies test-set rounds, confirmed expectations and the API
usage ledger out of the replica. This is the other direction: after a replica refresh has
emptied the local database, put the developer history back.

    docker compose ... exec -T api python scripts/export_durable_history.py
    docker compose --profile tools run --rm replica-refresh
    docker compose ... exec -T api python scripts/realign_sequences.py
    docker compose ... exec -T api python scripts/restore_test_set_history.py

It only inserts a round or an expectation that is missing; an existing row is never
updated or deleted, so a live record always wins over the stored copy.
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import SessionLocal  # noqa: E402
from app.models import AITestSetExpectation, AITestSetRun  # noqa: E402

DEFAULT_DIR = "/data/uploads/history"


def target_dir():
    return Path(os.environ.get("BAWASLU_DURABLE_HISTORY_DIR") or DEFAULT_DIR)


def _rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def _when(value):
    return datetime.fromisoformat(value) if value else None


def restore_runs(db, rows):
    restored = skipped = 0
    for record in rows:
        exists = (db.query(AITestSetRun)
                  .filter(AITestSetRun.dataset_id == record["dataset_id"],
                          AITestSetRun.run_version == record["run_version"]).first())
        if exists:
            skipped += 1
            continue
        db.add(AITestSetRun(
            dataset_id=record["dataset_id"], run_version=record["run_version"],
            contract=record.get("contract") or "", prompt_version=record.get("prompt_version") or "",
            model=record.get("model") or "", status=record.get("status") or "COMPLETED",
            requests_used=record.get("requests_used") or 0,
            cache_hits=record.get("cache_hits") or 0,
            usage_json=json.dumps(record.get("usage") or {}),
            results_json=json.dumps(record.get("results") or [], ensure_ascii=False),
            comparison_json=json.dumps(record.get("comparison") or [], ensure_ascii=False),
            report_json=json.dumps(record.get("report") or {}, ensure_ascii=False),
            actor_name=record.get("actor_name") or "durable history",
            started_at=_when(record.get("started_at")) or datetime.utcnow(),
            completed_at=_when(record.get("completed_at"))))
        restored += 1
    return restored, skipped


def restore_expectations(db, rows):
    restored = skipped = 0
    for record in rows:
        exists = (db.query(AITestSetExpectation)
                  .filter(AITestSetExpectation.dataset_id == record["dataset_id"],
                          AITestSetExpectation.test_key == record["test_key"]).first())
        if exists:
            skipped += 1
            continue
        db.add(AITestSetExpectation(
            dataset_id=record["dataset_id"], test_key=record["test_key"],
            expected_json=json.dumps(record.get("expected") or {}, ensure_ascii=False),
            status=record.get("status") or "CONFIRMED", note=record.get("note") or "",
            confirmed_by=record.get("confirmed_by") or "",
            confirmed_at=_when(record.get("confirmed_at")) or datetime.utcnow(),
            updated_at=_when(record.get("updated_at")) or datetime.utcnow()))
        restored += 1
    return restored, skipped


def main():
    directory = target_dir()
    runs = _rows(directory / "ai_test_set_runs.jsonl")
    expectations = _rows(directory / "ai_test_set_expectations.jsonl")
    db = SessionLocal()
    try:
        run_added, run_kept = restore_runs(db, runs)
        expectation_added, expectation_kept = restore_expectations(db, expectations)
        db.commit()
    finally:
        db.close()
    print("restored from %s" % directory)
    print("  rounds: %d restored, %d already present" % (run_added, run_kept))
    print("  expectations: %d restored, %d already present"
          % (expectation_added, expectation_kept))
    return 0


if __name__ == "__main__":
    sys.exit(main())
