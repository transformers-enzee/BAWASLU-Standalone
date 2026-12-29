#!/usr/bin/env python3
"""Prepare the C4 independent-calibration round. Sends no provider request.

Two things, both written **outside the repository** (``/data/uploads/v5-review`` by default):

* ``--baseline`` freezes what a future evaluation has to compare itself against: the C4
  contract, wire contract, prompt, resolver and check versions, the schema enums, the
  provider configuration, the git commit, the frozen V5-079 fingerprint and the paid-call
  counters. It also measures where each C4 instruction block sits in the request a provider
  would receive.
* ``--package`` turns the six proposed references in a proposals file into one review
  package: the complete post, the exact supporting excerpts, the proposed labels, the fields
  that are uncertain and the findings the deterministic checks are expected to raise. Every
  answer is marked PROPOSED. Nothing is frozen and nothing is scored.

A proposed reference is never ground truth: it is what the developer confirms or corrects in
one round, and only that confirmation can freeze it. The 120-post holdout is refused in every
mode.

    docker compose ... exec -T api python scripts/prepare_c4_calibration_20261228.py --baseline
    docker compose ... exec -T api python scripts/prepare_c4_calibration_20261228.py \
        --package --proposals /data/uploads/v5-review/c4-calibration-20261228/proposals_input.json
    docker compose ... exec -T api python scripts/prepare_c4_calibration_20261228.py \
        --check /data/uploads/v5-review/c4-calibration-20261228/c4_proposed_references_20261228.json
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
DEFAULT_DIR = "/data/uploads/v5-review/c4-calibration-20261228"
BASELINE_NAME = "c4_baseline_20261228.json"
PACKAGE_JSON = "c4_proposed_references_20261228.json"
PACKAGE_MD = "C4-CALIBRATION-REVIEW-20261228.md"
def _load_dataset(path=None):
    """A caller's own dataset file, or the restricted private benchmark store."""
    if path is not None:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from app import benchmark_private_20261229 as store

    return store.load_dataset("BAWASLU_AI_TEST_SET_V5")


def _v5_079_ground_truth():
    """The frozen canary record, read from the restricted private benchmark store."""
    from app import benchmark_private_20261229 as store

    return store.artifact_json("review/ground_truth/V5-079_durable_ground_truth.json")


def _write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _commit(given=None):
    """The commit the baseline describes, from the caller or from git when it is available."""
    if given:
        return given.strip()
    try:
        return subprocess.run(["git", "-C", str(BACKEND.parent), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _paid_usage():
    """The paid-call counters the ceilings read, and the canary rows already recorded."""
    from app import ai_test_set_v1 as testset
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        caps = testset.limits()
        usage = {"lifetime_calls_used": testset._total_calls_used(db),
                 "daily_rounds_used": testset._used_today(db),
                 "daily_run_ceiling": caps["daily_runs"],
                 "lifetime_call_ceiling": caps["total_calls"]}
    finally:
        db.close()
    rows = list(testset._durable_runs())
    usage["canary_rows"] = [{key: row.get(key) for key in (
        "dataset_id", "run_version", "contract", "prompt_version", "status",
        "requests_used", "started_at", "completed_at")}
        for row in rows if "CANARY" in str(row.get("dataset_id") or "")]
    return usage


def _v5_079_fingerprint():
    from app.benchmark_private_20261229 import PrivateBenchmarkUnavailable

    try:
        record = _v5_079_ground_truth()
    except PrivateBenchmarkUnavailable:
        return {"found": False}
    frozen = record.get("frozen_record") or {}
    block = frozen.get("ground_truth") or {}
    return {"found": True, "artifact_version": record.get("artifact_version"),
            "post_key": record.get("post_key"),
            "content_fingerprint": record.get("content_fingerprint"),
            "ground_truth_status": block.get("status"), "version": block.get("version"),
            "frozen_at": block.get("frozen_at"), "source": block.get("source"),
            "fields": block.get("fields")}


def _baseline(args, output):
    from app import c4_calibration_20261228 as calibration
    from app import ai_test_set_v5_20261225 as v5
    dataset = _load_dataset(args.dataset)
    record = calibration.baseline(
        commit=_commit(args.commit), generated_at=datetime.now(timezone.utc).isoformat())
    record["dataset"] = {"dataset_id": dataset.get("dataset_id"),
                         "version": dataset.get("version"),
                         "spec_version": dataset.get("spec_version"),
                         "posts": len(dataset.get("tests") or []),
                         "split": {key: value for key, value in v5.split(dataset).items()
                                   if key in ("calibration_size", "holdout_size", "preserved",
                                              "disjoint", "seed")}}
    record["v5_079_reference"] = _v5_079_fingerprint()
    record["paid_usage"] = _paid_usage()
    record["selection_problems"] = calibration.selection_problems(dataset)
    record["leakage_problems"] = calibration.leakage_problems(dataset)
    output.mkdir(parents=True, exist_ok=True)
    path = output / BASELINE_NAME
    _write_json(path, record)
    print(json.dumps({
        "status": "BASELINE_FROZEN", "file": str(path),
        "commit": record["commit"], "identifiers": record["identifiers"],
        "identifier_drift": record["identifier_drift"],
        "prompt_problems": record["prompt_problems"],
        "preflight_problems": record["preflight_problems"],
        "geo_note": record["prompt_placement"]["notes"]["geo"],
        "geo_occurrences": record["prompt_placement"]["geo_occurrences"],
        "selection_problems": record["selection_problems"],
        "leakage_problems": record["leakage_problems"],
        "paid_usage": {key: record["paid_usage"][key] for key in (
            "lifetime_calls_used", "daily_rounds_used", "lifetime_call_ceiling",
            "daily_run_ceiling")},
        "paid_request_sent": False}, indent=2))
    return 0 if not (record["identifier_drift"] or record["prompt_problems"]
                     or record["preflight_problems"] or record["selection_problems"]
                     or record["leakage_problems"]) else 2


def _attach(dataset, proposals):
    """Add the snapshot, the source metadata and the PROPOSED provenance to each proposal."""
    from app import c4_calibration_20261228 as calibration
    by_key = {str(test.get("key")): test for test in dataset.get("tests") or []}
    reasons = {row["key"]: row for row in calibration.SELECTION}
    posts = []
    for row in proposals.get("posts") or []:
        key = str(row.get("key"))
        test = by_key.get(key) or {}
        snapshot = test.get("snapshot") or {}
        selected = reasons.get(key) or {}
        posts.append({
            "key": key, "reference_status": "PROPOSED",
            "stratum": test.get("stratum"), "label": test.get("label"),
            "platform": test.get("platform"),
            "axes": list(selected.get("axes") or row.get("axes") or []),
            "selection_reason": selected.get("reason"),
            "source": {"canonical_url": snapshot.get("canonical_url"),
                       "author_name": snapshot.get("author_name"),
                       "published_at": snapshot.get("published_at"),
                       "content_fingerprint": snapshot.get("content_fingerprint"),
                       "post_chars": len(snapshot.get("text_content") or "")},
            "text": snapshot.get("text_content"),
            "labels": row.get("labels") or {},
            "evidence": row.get("evidence") or {},
            "field_notes": row.get("field_notes") or {},
            "expected_warnings": row.get("expected_warnings") or [],
            "uncertain_fields": row.get("uncertain_fields") or [],
            "replacement_recommended": bool(row.get("replacement_recommended")),
            "replacement_reason": row.get("replacement_reason")})
    return posts


def _package(proposals):
    return {"calibration_id": proposals.get("calibration_id"),
            "status": "PROPOSED", "not_ground_truth": True, "frozen": False,
            "prepared_at": datetime.now(timezone.utc).isoformat(),
            "proposed_by": proposals.get("proposed_by"),
            "basis": proposals.get("basis"),
            "confirmation_required": True,
            "paid_request_sent": False,
            "posts": proposals.get("posts") or []}


def _markdown(package, baseline_path):
    lines = ["# C4 independent calibration — proposed references (%s)" % package["calibration_id"],
             "",
             "**Every answer below is PROPOSED, not frozen, and not ground truth.** An "
             "AI-generated proposal is never an independent human confirmation: confirm or "
             "correct each post, then freeze it through the existing developer-confirmation "
             "flow. Nothing here has been scored against a model output, and no paid request "
             "was sent to produce it.",
             "",
             "Baseline record: `%s`" % baseline_path,
             "",
             "## How to confirm this round in one pass",
             "",
             "1. Read each post and its proposed labels below.",
             "2. Correct any field you disagree with, in the JSON package's `labels` for that "
             "post.",
             "3. Record what you changed and why in `field_notes`; leave `evidence` quoting the "
             "post exactly.",
             "4. Tell the assistant the six keys are confirmed, or which ones to replace.",
             "",
             "Freezing stays a separate, explicit step; this round only produces the proposal.",
             "",
             "## Coverage",
             "",
             "| Key | Stratum | Axes | Post chars |",
             "| --- | --- | --- | --- |"]
    for post in package["posts"]:
        lines.append("| %s | %s | %s | %s |" % (
            post["key"], post.get("stratum"), ", ".join(post.get("axes") or []),
            (post.get("source") or {}).get("post_chars")))
    lines.append("")
    for post in package["posts"]:
        source = post.get("source") or {}
        lines += ["## %s — %s" % (post["key"], post.get("stratum")), "",
                  "Why this post: %s" % post.get("selection_reason"), "",
                  "Source: %s · %s · published %s · author %s" % (
                      source.get("canonical_url"), post.get("platform"),
                      source.get("published_at"), source.get("author_name")),
                  "Content fingerprint: `%s`" % source.get("content_fingerprint"),
                  "",
                  "### Post (complete snapshot, unchanged)", "",
                  "> " + (post.get("text") or "").replace("\n", "\n> "), "",
                  "### Proposed labels (PROPOSED)", "",
                  "| Field | Proposed |", "| --- | --- |"]
        for field, value in (post.get("labels") or {}).items():
            lines.append("| `%s` | %s |" % (field, json.dumps(value, ensure_ascii=False)))
        lines += ["", "### Supporting excerpts (verbatim)", ""]
        for field, quotes in (post.get("evidence") or {}).items():
            rendered = "; ".join("“%s”" % quote for quote in quotes) or "—"
            lines.append("- `%s`: %s" % (field, rendered))
        if post.get("field_notes"):
            lines += ["", "### Why each field says this", ""]
            for field, note in post["field_notes"].items():
                lines.append("- `%s`: %s" % (field, note))
        if post.get("expected_warnings"):
            lines += ["", "### Findings the deterministic checks are expected to raise", ""]
            for row in post["expected_warnings"]:
                lines.append("- `%s` on “%s”: %s" % (row.get("check"), row.get("mention"),
                                                     row.get("why")))
        if post.get("uncertain_fields"):
            lines += ["", "### Needs your decision", ""]
            for field in post["uncertain_fields"]:
                lines.append("- `%s`" % field)
        if post.get("replacement_recommended"):
            lines += ["", "**Replacement recommended:** %s" % post.get("replacement_reason")]
        lines += ["", "---", ""]
    return "\n".join(lines)


def _run(args, output):
    from app import c4_calibration_20261228 as calibration
    dataset = _load_dataset(args.dataset)
    problems = calibration.selection_problems(dataset)
    if problems:
        print(json.dumps({"status": "SELECTION_REFUSED", "problems": problems,
                          "paid_request_sent": False}, indent=2))
        return 2
    if args.check:
        package = json.loads(Path(args.check).read_text(encoding="utf-8"))
    else:
        if not args.proposals:
            raise SystemExit("--package needs --proposals <file>")
        input_path = Path(args.proposals)
        if BACKEND in input_path.resolve().parents or input_path.resolve() == BACKEND:
            raise SystemExit("Refusing a proposals file inside the repository")
        proposals = json.loads(input_path.read_text(encoding="utf-8"))
        proposals = dict(proposals, posts=_attach(dataset, proposals))
        package = _package(proposals)
    found = calibration.proposal_problems(package, dataset)
    if found:
        print(json.dumps({"status": "PROPOSALS_REFUSED", "problems": found,
                          "paid_request_sent": False}, indent=2))
        return 2
    output.mkdir(parents=True, exist_ok=True)
    json_path = output / PACKAGE_JSON
    _write_json(json_path, package)
    markdown_path = output / PACKAGE_MD
    markdown_path.write_text(_markdown(package, str(output / BASELINE_NAME)), encoding="utf-8")
    print(json.dumps({
        "status": "REVIEW_PACKAGE_READY", "files": [str(json_path), str(markdown_path)],
        "keys": [post["key"] for post in package["posts"]],
        "posts": len(package["posts"]), "frozen": False, "not_ground_truth": True,
        "holdout_used": False, "paid_request_sent": False, "assessment_run": False,
        "replacement_recommended": [post["key"] for post in package["posts"]
                                    if post.get("replacement_recommended")]}, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--baseline", action="store_true",
                        help="freeze the C4 baseline record")
    parser.add_argument("--package", action="store_true",
                        help="build the six-post review package from --proposals")
    parser.add_argument("--proposals", default=None, metavar="FILE",
                        help="proposals file outside the repository")
    parser.add_argument("--check", default=None, metavar="FILE",
                        help="validate an existing package and rebuild its markdown")
    parser.add_argument("--commit", default=None,
                        help="git commit the baseline describes (the container has no git)")
    parser.add_argument("--dataset", default=None,
                        help="dataset to read (default: the committed V5 dataset)")
    parser.add_argument("--output-dir", default=os.environ.get("BAWASLU_C4_CALIBRATION_DIR")
                        or DEFAULT_DIR, help="directory outside the repository")
    args = parser.parse_args(argv)

    output = Path(args.output_dir).resolve()
    if BACKEND in output.parents or output == BACKEND:
        raise SystemExit("Refusing to write calibration material inside the repository")
    if args.baseline:
        return _baseline(args, output)
    if args.package or args.check:
        return _run(args, output)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
