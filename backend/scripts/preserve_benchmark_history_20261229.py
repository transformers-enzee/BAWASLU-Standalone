#!/usr/bin/env python3
"""Preserve the durable evaluation artifacts inside the restricted benchmark store.

The store already holds the datasets, frozen references and real-post records. The paid run
logs, the usage ledger, the C4 diagnostics and the per-post review sheets live beside it in the
durable uploads volume and were **not** covered by the store manifest, so a backup of the store
alone would have missed them. This tool copies them in, without ever overwriting a preserved
artifact with different bytes, and refreshes the manifest digests.

Nothing here prints record content: it reports store-relative paths, byte counts and digests.

Run inside the api container:

    docker compose … exec -T api sh -c 'cd /workspace/backend && \
        python scripts/preserve_benchmark_history_20261229.py'
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import benchmark_private_20261229 as store  # noqa: E402

PRESERVE_VERSION = "BENCHMARK_HISTORY_PRESERVATION_20261229_1"
DEFAULT_UPLOADS = "/data/uploads"
DEFAULT_MIRROR = "/data/uploads/history/benchmark-private-backup-20261229"

# (source, relative to the uploads root) -> (destination, relative to the store)
FILES = (
    ("history/ai_assessment_diagnostics.jsonl", "history/ai_assessment_diagnostics.jsonl"),
    ("history/ai_test_set_runs.jsonl", "history/ai_test_set_runs.jsonl"),
    ("history/ai_test_set_expectations.jsonl", "history/ai_test_set_expectations.jsonl"),
    ("history/assessment_ai_usage.jsonl", "history/assessment_ai_usage.jsonl"),
    ("v5-review/v5_frozen_V5-079.json", "review/frozen/v5_frozen_V5-079.json"),
    ("v5-review/c4-calibration-20261228-frozen/v5_frozen_C4_BATCH1_20261228.json",
     "review/frozen/v5_frozen_C4_BATCH1_20261228.json"),
    ("history/c5-holdout-quarantine/c4-example-a-real-v5-125-20261229.json",
     "quarantine/c4-example-a-real-v5-125-20261229.json"),
)
# Whole directories preserved as confirmation records.
DIRECTORIES = (("v5-review", "review/v5-review"),)


def _write(target, payload):
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(target.parent, 0o700)
    target.write_bytes(payload)
    os.chmod(target, 0o600)


def preserve(uploads, override=None):
    """Copy the durable artifacts in. Returns (copied, unchanged, conflicts, missing)."""
    uploads = Path(uploads)
    root = store.directory(override)
    copied, unchanged, conflicts, missing = [], [], [], []
    for source_relative, store_relative in FILES:
        source = uploads / source_relative
        if not source.is_file():
            missing.append(source_relative)
            continue
        payload = source.read_bytes()
        target = root / store_relative
        if target.is_file():
            if target.read_bytes() == payload:
                unchanged.append(store_relative)
            else:
                conflicts.append(store_relative)
            continue
        _write(target, payload)
        copied.append(store_relative)
    for source_relative, store_relative in DIRECTORIES:
        source = uploads / source_relative
        if not source.is_dir():
            missing.append(source_relative)
            continue
        for path in sorted(source.rglob("*")):
            if not path.is_file():
                continue
            payload = path.read_bytes()
            target = root / store_relative / path.relative_to(source)
            if target.is_file():
                if target.read_bytes() == payload:
                    unchanged.append(str(target.relative_to(root)))
                else:
                    conflicts.append(str(target.relative_to(root)))
                continue
            _write(target, payload)
            copied.append(str(target.relative_to(root)))
    return copied, unchanged, conflicts, missing


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uploads", default=DEFAULT_UPLOADS)
    parser.add_argument("--mirror", default=DEFAULT_MIRROR,
                        help="second on-host copy to refresh (it is not independent storage)")
    parser.add_argument("--no-mirror", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    copied, unchanged, drift, missing = preserve(args.uploads)
    if not args.no_mirror:
        store.sync_mirror(args.mirror)
    recorded = store.refresh_manifest(mirror=None if args.no_mirror else args.mirror)
    if not args.no_mirror:
        store.sync_mirror(args.mirror)
    report = {"preservation": PRESERVE_VERSION, "store": str(store.directory()),
              "store_version": recorded["store_version"],
              "copied": len(copied), "unchanged": len(unchanged),
              "drift_since_preservation": drift, "missing": missing,
              "files_in_store": len(recorded["files"]),
              "mirror": None if args.no_mirror else args.mirror,
              "problems": store.verify()}
    print(json.dumps(report, indent=2))
    return 1 if missing or report["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
