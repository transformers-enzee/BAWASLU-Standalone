#!/usr/bin/env python3
"""Replay the recorded real C4 posts through the real runner, offline, and print or save them.

Usage, from ``backend``::

    python -m scripts.c4_unified_replay_20261229 --summary
    python -m scripts.c4_unified_replay_20261229 --out-dir /tmp/c4-real
    python -m scripts.c4_unified_replay_20261229 --authorized-matter QA-V5-096

Each post is a real V5 calibration post; each answer is the complete C4 wire answer a paid
provider returned for that same post, copied into
``fixtures/c4_real_provider_answers_20261229.json`` in the restricted private benchmark store
(``/data/uploads/history/benchmark-private``; read through ``app.benchmark_private_20261229``).
The runner is
:func:`assessment_layer1_c4_20261225.run` - the prompt assembly, the wire validation, the
deterministic corrections and the unified assembly are the production code paths; only the
provider call is replaced. No request is sent, nothing is written to the database, and no
frozen reference is read or changed.

``--authorized-matter`` supplies a potential-violation review authorization, which is the only
thing that turns a shortlisted type's pending HR02 into a recommendation. Without it the
record keeps the referral pending, as the framework requires.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import assessment_c4_replay_20261229 as replay  # noqa: E402
from scripts.c4_unified_assessment import summary  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", action="store_true",
                        help="print the reviewer summary instead of the whole record")
    parser.add_argument("--out-dir", help="write one complete JSON record per post here")
    parser.add_argument("--authorized-matter",
                        help="potential-violation review matter id the caller authorizes")
    args = parser.parse_args(argv)

    authorized = None
    if args.authorized_matter:
        authorized = {"matter_id": args.authorized_matter, "kind": "POTENTIAL_VIOLATION",
                      "approved_by": "caller-supplied authorization"}
    payload = replay.load()
    out_dir = Path(args.out_dir) if args.out_dir else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    failures = 0
    for key in sorted(replay.entries(payload)):
        out = replay.replay(key, payload, authorized_review=authorized)
        if not out.get("ok"):
            failures += 1
            print("%s FAILED: %s" % (key, out.get("detail") or out.get("error")))
            continue
        record = out["unified"]
        if out_dir:
            path = out_dir / ("c4-real-%s-20261229.json" % key.lower())
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
            print("%s -> %s" % (key, path))
        if args.summary or not out_dir:
            print("== %s" % key)
            print(summary(record))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
