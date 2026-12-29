#!/usr/bin/env python3
"""Run one post through the unified C4 assessment, offline, and print the record.

Usage, from ``backend``::

    python -m scripts.c4_unified_assessment input.json
    python -m scripts.c4_unified_assessment input.json --summary

The input is the raw post plus the C4 wire answer the assessment produced for it (or the
answer a person authored for a fixture), so this replays a stored run or a synthetic one
without a provider, a database or a network call::

    {"post": "...", "answer": {...PHASE1_CONTEXT_20261225_C4...},
     "candidates": [{"id": "C-1", "name": "...", "aliases": ["..."]}],
     "stream": "SOCIAL_LISTENING",
     "authorized_review": {"matter_id": "...", "kind": "POTENTIAL_VIOLATION",
                           "approved_by": "..."}}

``authorized_review`` is optional and is only ever what the caller supplies: without it a
shortlisted violation stays ``PENDING_AUTHORIZATION`` and no HR02/HR03 recommendation is
raised. ``--summary`` prints the parts a reviewer reads first instead of the whole record.
No paid request is made and nothing is written back.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import assessment_unified_c4_20261229 as unified  # noqa: E402


def load(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "post" not in payload or "answer" not in payload:
        raise SystemExit("input needs 'post' and 'answer'")
    return payload


def _review_line(record):
    codes = [row["code"] for row in record["review"]["reasons"]]
    pending = ["%s pending authorization" % row["code"]
               for row in record["review"]["pending_authorization"]]
    parts = [", ".join(codes) if codes else "none"] + pending
    return "; ".join(parts)


def summary(record):
    lines = [
        "contract: %s" % record["contract"],
        "framework: %s" % record["framework"]["document_id"],
        "outcome: %s (%s)" % (record["outcome"]["status"],
                              ", ".join(record["outcome"]["leading_areas"]) or "no area"),
        "relevance: %s (ER %s, BR %s, pending %s)" % (
            record["relevance"]["label"], record["relevance"]["er"], record["relevance"]["br"],
            ", ".join(record["relevance"]["pending"]) or "none"),
        "evidence kinds: %s" % record["relevance"]["evidence_kind_counts"],
        "event: %s / %s" % (record["event"]["anchor_status"],
                            record["event"]["claim_status"]["status"]),
        "geography: %s" % (", ".join(
            "%s%s" % (row["province"], row["roles"]) for row in record["geography"]["provinces"])
            or "no place resolved"),
        "candidates: %s" % (", ".join(
            "%s [%s, %s]" % (row["canonical_name"] or "(unresolved)", row["identity_status"],
                             row["primary_role"])
            for row in record["candidates"]["candidates"]) or "none identified"),
        "screening: %s%s" % (record["screening"]["status"],
                             " -> %s" % ", ".join(record["screening"]["possible_types"])
                             if record["screening"]["possible_types"] else ""),
        "review: %s" % _review_line(record),
        "phase2: %s%s" % (record["phase2"]["status"],
                          " (%s)" % ", ".join(record["phase2"]["eligible"])
                          if record["phase2"]["eligible"] else ""),
        "unknowns: %d (essential %d)" % (len(record["unknowns"]),
                                         len(record["critical_missing"])),
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file with post, answer and optional candidates")
    parser.add_argument("--summary", action="store_true", help="print the reviewer summary only")
    args = parser.parse_args(argv)
    payload = load(args.input)
    record = unified.assess(payload["post"], payload["answer"],
                            candidate_rows=payload.get("candidates") or (),
                            stream=payload.get("stream", "SOCIAL_LISTENING"),
                            authorized_review=payload.get("authorized_review"))
    print(summary(record) if args.summary else json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
