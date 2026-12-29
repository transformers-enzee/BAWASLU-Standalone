#!/usr/bin/env python3
"""Run one post through the unified C5 assessment, offline, and print the record.

Usage, from ``backend``::

    python -m scripts.c5_unified_assessment input.json
    python -m scripts.c5_unified_assessment input.json --summary
    python -m scripts.c5_unified_assessment input.json --persist --test-key V5-103

The input is the raw post plus the model answer the assessment produced for it (or the answer a
person authored for a fixture), so this replays a stored run or a synthetic one without a
provider, a database or a network call::

    {"post": "...",
     "answer": {...PHASE1_CONTEXT_20261229_C5...},      # or a stored C4 answer
     "candidates": [{"id": "C-1", "name": "...", "aliases": ["..."]}],
     "stream": "SOCIAL_LISTENING",
     "authorized_review": {"matter_id": "...", "kind": "POTENTIAL_VIOLATION",
                           "approved_by": "..."},
     "classification_mode": "EVALUATION",
     "classification_authorization": {"matter_id": "...", "approved_by": "..."},
     "phase2_authorization": {"matter_id": "...", "approved_by": "..."}}

Every authorization block is optional and is only ever what the caller supplies: without a
potential-violation review authorization a shortlisted type stays ``PENDING_AUTHORIZATION``;
without the detailed-violation scope approval P203 is never executable; and in
``PRODUCTION`` mode a category proposal is withheld unless the classification authorization is
established. A stored C4 answer is accepted through the explicit compatibility adapter and its
actor and claim blocks come back ``NOT_ASSESSED``.

``--persist`` writes the complete evaluation record to the restricted store (off unless
``BAWASLU_C5_EVALUATION_PERSISTENCE`` is enabled, or ``--evaluation-dir`` is given). No paid
request is made.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import assessment_c5_persistence_20261229 as store  # noqa: E402
from app import assessment_unified_c5_20261229 as unified  # noqa: E402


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
    claims = record["violation_claims"] or {}
    actors = record["actors"] or {}
    lines = [
        "contract: %s (c5 status %s)" % (record["contract"], record["c5_status"]),
        "framework: %s" % record["framework"]["document_id"],
        "outcome: %s (%s)" % (record["outcome"]["status"],
                              ", ".join(record["outcome"]["leading_areas"]) or "no area"),
        "relevance: %s (ER %s, BR %s)" % (record["relevance"]["label"],
                                          record["relevance"]["er"], record["relevance"]["br"]),
        "event: %s / %s" % (record["event"]["anchor_status"],
                            record["event"]["claim_status"]["status"]),
        "geography: %s" % (", ".join(
            "%s%s" % (row["province"], row["roles"]) for row in record["geography"]["provinces"])
            or "no place resolved"),
        "actors: %s" % (", ".join(
            "%s [%s, %s]" % (row["canonical_name"] or row["mention"], row["identity_status"],
                             row["primary_role"])
            for row in actors.get("actors") or []) or actors.get("status")),
        "involvement: %d event(s), %d without an event" % (
            record["involvement"]["counts"]["events"],
            record["involvement"]["counts"]["without_event"]),
        "c4 screening: %s%s" % (record["screening"]["status"],
                                " -> %s" % ", ".join(record["screening"]["possible_types"])
                                if record["screening"]["possible_types"] else ""),
        "c5 claims: %s%s" % (claims.get("status"), " -> %s"
                             % ", ".join(claims.get("possible_types") or [])
                             if claims.get("possible_types") else ""),
        "merged screening: %s%s" % (record["screening_merged"]["status"],
                                    " -> %s" % ", ".join(
                                        record["screening_merged"]["possible_types"])
                                    if record["screening_merged"]["possible_types"] else ""),
        "review: %s" % _review_line(record),
        "phase2: %s%s (executable %s)" % (
            record["phase2"]["status"],
            " (%s)" % ", ".join(record["phase2"]["eligible"])
            if record["phase2"]["eligible"] else "",
            ", ".join(record["phase2"].get("executable_triggers") or []) or "none"),
        "unknowns: %d (essential %d)" % (len(record["unknowns"]),
                                         len(record["critical_missing"])),
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file with post, answer and optional candidates")
    parser.add_argument("--summary", action="store_true", help="print the reviewer summary only")
    parser.add_argument("--persist", action="store_true",
                        help="write the evaluation record to the restricted store")
    parser.add_argument("--evaluation-dir", help="override the evaluation store directory")
    parser.add_argument("--test-key", help="dataset key or fixture key for the record")
    parser.add_argument("--dataset-id", help="dataset identity for the record")
    args = parser.parse_args(argv)
    payload = load(args.input)
    record = unified.assess(payload["post"], payload["answer"],
                            candidate_rows=payload.get("candidates") or (),
                            stream=payload.get("stream", "SOCIAL_LISTENING"),
                            authorized_review=payload.get("authorized_review"),
                            classification_mode=payload.get("classification_mode"),
                            classification_authorization=payload.get(
                                "classification_authorization"),
                            phase2_authorization=payload.get("phase2_authorization"))
    if args.persist:
        written = store.save(record, raw=payload["answer"],
                             override_directory=args.evaluation_dir, test_key=args.test_key,
                             dataset_id=args.dataset_id)
        if written is None:
            print("evaluation store is off; set BAWASLU_C5_EVALUATION_PERSISTENCE=1 or pass "
                  "--evaluation-dir", file=sys.stderr)
        else:
            print("evaluation record: %s" % written["path"], file=sys.stderr)
    print(summary(record) if args.summary else json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
