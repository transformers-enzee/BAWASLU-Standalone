#!/usr/bin/env python3
"""Write evaluation history and API usage to durable storage OUTSIDE the repository.

Two things are lost when the sandbox database is refreshed or recreated:

* the developer test-set rounds, which exist only in the sandbox (the deployment
  database has no such table), and
* the API usage ledger, whose 1,657 paid-call rows live only in the replica.

This script copies both to a directory that is neither the source tree nor the database,
so a replica refresh cannot touch them and nothing sensitive enters public GitHub
history. The target defaults to the app's own data volume; override it with
`BAWASLU_DURABLE_HISTORY_DIR`.

    docker compose ... exec -T api python scripts/export_durable_history.py

Files are rewritten atomically and merged by natural key, so running it twice does not
duplicate a row and a round recorded earlier survives a database that later lost it.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    AITestSetExpectation, AITestSetRun, AssessmentAIUsage,
)

DEFAULT_DIR = "/data/uploads/history"
# The repository's own comparison history is a second source: a round recorded there
# still belongs in the durable store after a refresh has emptied the replica.
HISTORY = Path(__file__).resolve().parents[1] / "app" / "ai_test_set_run_history.json"


def target_dir():
    return Path(os.environ.get("BAWASLU_DURABLE_HISTORY_DIR") or DEFAULT_DIR)


def _merge(path, rows, key):
    """Union of what is already on disk and what the database holds, by natural key."""
    merged = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                merged[key(record)] = record
    for record in rows:
        merged[key(record)] = record
    ordered = [merged[k] for k in sorted(merged)]
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ordered),
                         encoding="utf-8")
    os.replace(temporary, path)
    return len(ordered)


def history_rows():
    """Rounds recorded in the repository's comparison history, oldest first."""
    if not HISTORY.exists():
        return []
    try:
        payload = json.loads(HISTORY.read_text(encoding="utf-8"))
    except ValueError:
        return []
    return payload.get("runs") or []


def run_rows(db):
    for run in db.query(AITestSetRun).order_by(AITestSetRun.dataset_id,
                                               AITestSetRun.run_version).all():
        yield {"dataset_id": run.dataset_id, "run_version": run.run_version,
               "contract": run.contract, "prompt_version": run.prompt_version or "",
               "model": run.model, "status": run.status,
               "requests_used": run.requests_used, "cache_hits": run.cache_hits,
               "usage": json.loads(run.usage_json or "{}"),
               "started_at": run.started_at.isoformat() if run.started_at else None,
               "completed_at": run.completed_at.isoformat() if run.completed_at else None,
               "comparison": json.loads(run.comparison_json or "[]"),
               "report": json.loads(run.report_json or "{}"),
               "results": json.loads(run.results_json or "[]")}


def expectation_rows(db):
    for row in (db.query(AITestSetExpectation)
                .order_by(AITestSetExpectation.dataset_id,
                          AITestSetExpectation.test_key).all()):
        yield {"dataset_id": row.dataset_id, "test_key": row.test_key,
               "expected": json.loads(row.expected_json or "{}"),
               "status": row.status, "note": row.note,
               "confirmed_by": row.confirmed_by,
               "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
               "updated_at": row.updated_at.isoformat() if row.updated_at else None}


def usage_rows(db):
    for row in db.query(AssessmentAIUsage).order_by(AssessmentAIUsage.id).all():
        yield {"assessment_id": row.assessment_id, "campaign_id": row.campaign_id,
               "provider_model": row.provider_model, "request_kind": row.request_kind,
               "input_tokens": row.input_tokens, "output_tokens": row.output_tokens,
               "usage_reported": row.usage_reported, "cost_usd": row.cost_usd,
               "cost_status": row.cost_status,
               "created_at": row.created_at.isoformat() if row.created_at else None}


def main():
    directory = target_dir()
    db = SessionLocal()
    try:
        recorded = history_rows()
        from_db = list(run_rows(db))
        runs = _merge(directory / "ai_test_set_runs.jsonl", recorded + from_db,
                      key=lambda r: "%s/%06d" % (r["dataset_id"], r["run_version"]))
        usage = _merge(directory / "assessment_ai_usage.jsonl", list(usage_rows(db)),
                       key=lambda r: "%012d" % r["assessment_id"])
        expectations = _merge(directory / "ai_test_set_expectations.jsonl",
                              list(expectation_rows(db)),
                              key=lambda r: "%s/%s" % (r["dataset_id"], r["test_key"]))
    finally:
        db.close()
    print("durable history in %s" % directory)
    print("  ai_test_set_runs.jsonl: %d round(s) (%d from the repository history, %d from the database)"
          % (runs, len(recorded), len(from_db)))
    print("  ai_test_set_expectations.jsonl: %d confirmed expectation(s)" % expectations)
    print("  assessment_ai_usage.jsonl: %d paid call(s)" % usage)
    return 0


if __name__ == "__main__":
    sys.exit(main())
