#!/usr/bin/env python3
"""Verify the restricted benchmark store: integrity, coverage, permissions, independence.

Answers one question without printing a single record: **is the preserved copy complete and
intact, and would it survive losing this host?** The last part is the one that fails today -
every copy lives on the same filesystem in the same sandbox, so the second copy is a mirror,
not disaster recovery.

Nothing here prints post text, labels or digests of protected content: it reports store-relative
paths, counts, and pass/fail per category.

Run inside the api container:

    docker compose … exec -T api sh -c 'cd /workspace/backend && \
        python scripts/verify_benchmark_store_20261229.py'
"""
import argparse
import json
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import benchmark_private_20261229 as store  # noqa: E402

VERIFY_VERSION = "BENCHMARK_STORE_VERIFICATION_20261229_1"
DEFAULT_MIRROR = "/data/uploads/history/benchmark-private-backup-20261229"

# What a complete store must hold, by category. A glob entry must match at least one file.
REQUIRED = {
    "v5_dataset": ["datasets/ai_test_set_v5_dataset.json"],
    "v4_dataset": ["datasets/ai_test_set_v4_dataset.json"],
    "v5_membership": ["manifest.json"],
    "canary_v5_079_frozen_reference": ["review/frozen/v5_frozen_V5-079.json"],
    "canary_v5_079_durable_record": ["review/ground_truth/V5-079_durable_ground_truth.json"],
    "canary_v5_079_developer_review": ["review/V5-079_developer_review.json",
                                       "review/V5-079_developer_review.md"],
    "canary_v5_079_offline_answer": ["fixtures/v5_079_c4_offline_answer_20261225.json"],
    "c4_batch1_frozen_reference": ["review/frozen/v5_frozen_C4_BATCH1_20261228.json"],
    "c4_batch1_posts": ["samples/c4-real-v5-103-20261229.json",
                        "samples/c4-real-v5-043-20261229.json",
                        "samples/c4-real-v5-096-20261229.json"],
    "recorded_provider_answers": ["fixtures/c4_real_provider_answers_20261229.json"],
    "paid_run_ledger": ["history/ai_test_set_runs.jsonl"],
    "paid_usage_ledger": ["history/assessment_ai_usage.jsonl"],
    "test_set_expectations": ["history/ai_test_set_expectations.jsonl"],
    "c4_diagnostics": ["history/ai_assessment_diagnostics.jsonl"],
    "confirmation_records": ["review/v5-review/*_developer_review.json"],
    "confirmation_sheets": ["review/v5-review/*_developer_review.md"],
    "content_fingerprints": ["identifiers/index.json"],
    "quarantined_holdout_record": ["quarantine/c4-example-a-real-v5-125-20261229.json"],
}


def _exists(relative, override=None):
    if any(char in relative for char in "*?"):
        return sorted(store.directory(override).glob(relative))
    path = store.directory(override) / relative
    return [path] if path.is_file() else []


def coverage(override=None):
    """Category -> {present, files, missing}. Never returns content."""
    report = {}
    for category, patterns in sorted(REQUIRED.items()):
        found, missing = [], []
        for pattern in patterns:
            matches = _exists(pattern, override)
            if matches:
                found.extend(str(path.relative_to(store.directory(override)))
                             for path in matches)
            else:
                missing.append(pattern)
        report[category] = {"present": not missing, "files": len(found),
                            "missing": missing}
    return report


def permissions(override=None):
    """Every directory 0700 and every file 0600, or the store is readable by others."""
    root = store.directory(override)
    problems = []
    if root.stat().st_mode & 0o077:
        problems.append("store directory is not owner-only")
    for path in root.rglob("*"):
        mode = path.stat().st_mode
        if path.is_dir() and mode & 0o077:
            problems.append("directory is not owner-only: %s" % path.relative_to(root))
        elif path.is_file() and mode & 0o077:
            problems.append("file is not owner-only: %s" % path.relative_to(root))
    return problems


def independence(mirror=None, override=None):
    """Whether the second copy could survive losing this host. Today it could not."""
    root = store.directory(override)
    target = Path(mirror or DEFAULT_MIRROR)
    report = {"store": str(root), "mirror": str(target), "mirror_present": target.is_dir(),
              "copies": []}
    devices = {}
    for name, path in (("store", root), ("mirror", target)):
        if path.exists():
            devices[name] = os.stat(path).st_dev
            report["copies"].append({"name": name, "path": str(path),
                                     "device": devices[name]})
    same_device = len(set(devices.values())) <= 1
    report["same_filesystem"] = same_device
    report["independent_disaster_recovery"] = False if same_device else True
    report["note"] = ("Both copies are on one filesystem in one sandbox: a host loss removes "
                      "both. Only the encrypted off-platform backup is independent."
                      if same_device else "Copies are on separate filesystems.")
    return report


def verify(mirror=None, override=None):
    problems = store.verify(override)
    covered = coverage(override)
    missing = {name: row["missing"] for name, row in covered.items() if not row["present"]}
    perms = permissions(override)
    return {"verification": VERIFY_VERSION, "store": str(store.directory(override)),
            "store_version": store.manifest(override).get("store_version"),
            "files_in_manifest": len(store.manifest(override).get("files") or []),
            "problems": problems, "missing_categories": missing,
            "permission_problems": perms, "coverage": covered,
            "independence": independence(mirror, override),
            "ok": not (problems or missing or perms)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mirror", default=DEFAULT_MIRROR)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = verify(args.mirror)
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
