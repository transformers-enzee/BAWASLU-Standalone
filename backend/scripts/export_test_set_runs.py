#!/usr/bin/env python3
"""Export AI test-set run history to a file that survives a database refresh.

The sandbox database is a replica: ``refresh-replica.py`` deletes and re-inserts
every table it finds in the deployment database, and recreating the volume
empties the local one. A paid evaluation round stored only there can therefore
disappear. This script writes the run history - metadata, prompt version, usage
and the field-by-field comparison - into the repository, which is the durable
record. Run it after every paid round:

    docker compose ... exec -T api python scripts/export_test_set_runs.py

The export never writes to the database and never deletes anything.

The repository is public, so the record keeps deterministic verdicts only: raw post
text, model-written summaries and evidence quotes are replaced by a count, and the
operator's identity is left out entirely. The full payload stays on the data volume,
written by ``export_durable_history.py``.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import SessionLocal  # noqa: E402
from app.models import AITestSetRun  # noqa: E402

TARGET = Path(__file__).resolve().parents[1] / "app" / "ai_test_set_run_history.json"

# Keys that carry post text or a model-written quote. A count keeps the shape of the
# record auditable without publishing the words. ``value`` is here because the
# unsupported-context diagnostic names the claim the model made (a quoted event anchor
# or place), and that claim is post text.
QUOTE_KEYS = ("unsupported", "unsupported_quotes", "quote", "quotes", "summary_en",
              "summary_id", "locations", "text", "text_content", "value")

# Who ran the round is operational information, not part of the public record: the
# run version, contract, prompt version and usage identify it well enough.
OPERATOR_KEYS = ("actor_name", "actor_id", "actor_email")


def scrub(value):
    """Replace quote-bearing values with a count or a presence flag."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if key in OPERATOR_KEYS:
                continue
            if key in QUOTE_KEYS:
                if isinstance(item, (list, dict)):
                    cleaned[key + "_count"] = len(item)
                elif item:
                    cleaned[key + "_present"] = True
                continue
            cleaned[key] = scrub(item)
        return cleaned
    if isinstance(value, list):
        return [scrub(item) for item in value]
    return value


def run_record(run):
    return {"dataset_id": run.dataset_id, "run_version": run.run_version,
            "contract": run.contract, "prompt_version": run.prompt_version or "",
            "model": run.model, "status": run.status,
            "requests_used": run.requests_used, "cache_hits": run.cache_hits,
            "usage": json.loads(run.usage_json or "{}"),
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "comparison": json.loads(run.comparison_json or "[]"),
            "report": json.loads(run.report_json or "{}")}


def main():
    db = SessionLocal()
    try:
        rows = (db.query(AITestSetRun)
                .order_by(AITestSetRun.dataset_id, AITestSetRun.run_version).all())
        existing = {}
        if TARGET.exists():
            for record in json.loads(TARGET.read_text(encoding="utf-8")).get("runs", []):
                existing[(record["dataset_id"], record["run_version"])] = scrub(record)
        for run in rows:
            existing[(run.dataset_id, run.run_version)] = scrub(run_record(run))
        ordered = [existing[key] for key in sorted(existing)]
        payload = {"note": "Durable copy of the AI test-set run history. Written by "
                           "scripts/export_test_set_runs.py; the database is only a "
                           "replica and can be refreshed.",
                   "runs": ordered}
        TARGET.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print("exported %d runs to %s" % (len(ordered), TARGET))
    finally:
        db.close()


if __name__ == "__main__":
    main()
