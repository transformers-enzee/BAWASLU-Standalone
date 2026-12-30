#!/usr/bin/env python3
"""Run one post through the complete C6 engine, offline, and print the consolidated record.

Usage, from ``backend``::

    python -m scripts.c6_unified_assessment input.json
    python -m scripts.c6_unified_assessment input.json --summary
    python -m scripts.c6_unified_assessment input.json --mock-phase2 phase2.json --summary
    python -m scripts.c6_unified_assessment input.json --c7 c7.json --summary

The input is the raw post plus the Phase 1 answer the assessment produced for it (or the answer
a person authored for a fixture), so this replays a stored run or a synthetic one without a
provider, a database or a network call::

    {"post": "...",
     "answer": {...PHASE1_CONTEXT_20261229_C5...},      # or a stored C4 answer
     "candidates": [{"id": "C-1", "name": "...", "aliases": ["..."]}],
     "stream": "SOCIAL_LISTENING",
     "authorized_review": {"matter_id": "...", "kind": "POTENTIAL_VIOLATION",
                           "approved_by": "..."},
     "classification_mode": "EVALUATION",
     "classification_authorization": {"matter_id": "...", "approved_by": "..."},
     "phase2_authorization": {"matter_id": "...", "approved_by": "...",
                              "detailed_violation_scope": true},
     "phase2_budget": {"max_requests": 4},
     "phase2_responses": {"P201": {...}, "P203": {...}}}

``phase2_responses`` is an authored, offline answer per trigger - the mocked provider this
milestone runs on. Without it the runner still plans and consolidates, and a Phase 2 that needs
an answer reports ``UNAVAILABLE`` instead of failing. No paid request is made.

``--c7`` runs the same entrypoint through the C7 path with offline discovery and page fixtures::

    {"enrichment_authorization": {"matter_id": "...", "approved_by": "...",
                                  "retrieval_authorized": true},
     "discovery_authorization": {"matter_id": "...", "approved_by": "...",
                                 "discovery_authorized": true},
     "discovery": [{"match": "sidang pemeriksaan", "rows": [{"url": "https://...", "title": ""}]}],
     "pages": {"https://...": {"html": "<html>...</html>", "published": "2026-10-05"}},
     "reference_date": "2026-10-05"}

The fixtures stand in for the search provider and the network; the assessment, discovery,
retrieval, validation and consolidation code that runs is the production code. Without ``--c7``
the C6 record is produced exactly as before.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import assessment_c6_runner_20261230 as runner  # noqa: E402
from app import assessment_c7_offline_replay_20261230 as replay  # noqa: E402
from app import assessment_c7_runner_20261230 as c7_runner  # noqa: E402


class AuthoredPhase2:
    """A sender that returns one authored Phase 2 answer per trigger. No network, no model."""

    last_status = 200

    def __init__(self, responses):
        self.responses = responses or {}
        self.calls = []

    def __call__(self, messages):
        user = messages[1]["content"]
        trigger = next(line.split(":", 1)[1].strip() for line in user.splitlines()
                       if line.startswith("trigger:"))
        self.calls.append(trigger)
        payload = self.responses.get(trigger)
        if payload is None:
            raise KeyError("no authored Phase 2 answer for %s" % trigger)
        return {"choices": [{"message": {"content": json.dumps(payload)}}]}


def load(path):
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "post" not in payload or "answer" not in payload:
        raise SystemExit("input needs 'post' and 'answer'")
    return payload


def c7_transports(payload):
    """The offline search and fetch a C7 fixture stands in for, or nothing at all."""
    rows = {str(row.get("match") or ""): row.get("rows") or []
            for row in payload.get("discovery") or []}
    search = replay.FixtureSearch(rows) if rows else None
    fetch = replay.fixture_fetch(payload.get("pages") or {}) if payload.get("pages") else None
    return search, fetch


def c7_summary(result):
    """What C7 did, in the same short shape as the C6 summary."""
    block = result.get("enrichment") or {}
    plan = block.get("plan") or {}
    lines = ["c7: %s | eligible %d | %s" % (block.get("status"),
                                            plan.get("eligible_count") or 0,
                                            block.get("summary") or "")]
    if block.get("discovery"):
        lines.append("  discovery: %s | queries %d | candidates %d" % (
            block["discovery"].get("status"), len(block["discovery"].get("queries") or []),
            block["discovery"].get("candidate_count") or 0))
    for row in block.get("findings") or []:
        lines.append("  finding %s: %r (%s)" % (row.get("field"), row.get("value"),
                                                row.get("basis")))
    for row in block.get("rejected") or []:
        lines.append("  rejected %s: %s" % (row.get("field"), row.get("code")))
    for row in block.get("conflicts") or []:
        lines.append("  conflict %s: %s" % (row.get("field"), ", ".join(row.get("values") or [])))
    return "\n".join(lines)


def summary(result):
    if result.get("status") == "FAILED":
        technical = result["technical_status"]
        return "FAILED (%s): %s" % (technical["stage"], technical["detail"])
    phase1 = result["phase1"]
    execution = result["phase2_execution"]
    final = result["final"]
    changes = final["changes"]
    lines = [
        "phase1: %s | relevance %s | screening %s%s" % (
            phase1["c5_status"], phase1["relevance"]["label"],
            phase1["screening"]["status"],
            " -> " + ", ".join(phase1["screening"]["possible_types"])
            if phase1["screening"]["possible_types"] else ""),
        "plan: %s%s" % (phase1["phase2"]["status"],
                        " (%s)" % ", ".join(phase1["phase2"]["eligible"])
                        if phase1["phase2"]["eligible"] else ""),
        "phase2: %s | requests %d | accepted %d | rejected %d" % (
            execution["status"], execution["provider_calls_executed"],
            execution["deltas"]["accepted_count"], execution["deltas"]["rejected_count"]),
        "final: %s | %d change(s) | %d rejected | validation %s" % (
            final["status"], final["change_count"], final["rejected_count"],
            final.get("validation", "VALID")),
    ]
    for change in changes:
        lines.append("  change %s: %r -> %r (%s)" % (
            change["field"], change["before"], change["after"], change["trigger"]))
    for row in final["rejected"]:
        lines.append("  rejected %s: %s" % (row.get("field"), row.get("code")))
    if result.get("enrichment"):
        lines.append(c7_summary(result))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON file with post, answer and optional candidates")
    parser.add_argument("--summary", action="store_true", help="print the reviewer summary only")
    parser.add_argument("--mock-phase2", help="JSON file of authored Phase 2 answers per trigger")
    parser.add_argument("--c7", help="JSON file of C7 authorizations, discovery and page fixtures")
    args = parser.parse_args(argv)
    payload = load(args.input)
    responses = {}
    if args.mock_phase2:
        responses = json.loads(Path(args.mock_phase2).read_text(encoding="utf-8"))
    elif payload.get("phase2_responses"):
        responses = payload["phase2_responses"]
    c7 = json.loads(Path(args.c7).read_text(encoding="utf-8")) if args.c7 else None
    common = dict(
        send=AuthoredPhase2(responses) if responses else None,
        candidate_rows=payload.get("candidates") or (),
        stream=payload.get("stream", "SOCIAL_LISTENING"),
        authorized_review=payload.get("authorized_review"),
        classification_mode=payload.get("classification_mode"),
        classification_authorization=payload.get("classification_authorization"),
        phase2_authorization=payload.get("phase2_authorization"),
        budget=payload.get("phase2_budget"))
    if c7 is None:
        result = runner.assess_or_fail(payload["post"], payload["answer"], **common)
    else:
        search, fetch = c7_transports(c7)
        result = c7_runner.assess_or_fail(
            payload["post"], payload["answer"], **common,
            enrichment_authorization=c7.get("enrichment_authorization"),
            discovery_authorization=c7.get("discovery_authorization"),
            search=search, fetch=fetch, reference_date=c7.get("reference_date") or "")
    print(summary(result) if args.summary else json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status") != "FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
