#!/usr/bin/env python3
"""Prepare and record the V5 human confirmation round. Writes no paid request.

Builds the calibration material from the committed 150-post V5 dataset - unchanged - and
writes it **outside the repository** (``/data/uploads/v5-review`` by default), so the dataset
itself is never edited by a review round. Nothing is sent to a provider and no assessment is
run.

    # one developer confirmation sheet, with the complete post and an empty answer
    docker compose ... exec -T api python scripts/prepare_v5_review.py --developer --key V5-079

    # a sheet for every calibration post, for efficient labelling
    docker compose ... exec -T api python scripts/prepare_v5_review.py --developer --all-calibration

    # record the filled sheet and freeze that one post
    docker compose ... exec -T api python scripts/prepare_v5_review.py --confirm /data/uploads/v5-review/V5-079_developer_review.json --confirmed-by "developer-name"

    # optional independent review of a materially ambiguous post
    docker compose ... exec -T api python scripts/prepare_v5_review.py --key V5-079 --reviewer B
    docker compose ... exec -T api python scripts/prepare_v5_review.py --record-review /data/uploads/v5-review/V5-079_reviewer_B.json --slot B --confirmed-by "second-name" --dataset /data/uploads/v5-review/v5_recorded_V5-079.json
    docker compose ... exec -T api python scripts/prepare_v5_review.py --freeze --key V5-079 --dataset /data/uploads/v5-review/v5_recorded_V5-079.json

A developer sheet carries the complete original post, its source evidence, the nine review
areas and an empty editable expected answer. The agent proposal is kept apart as a reference
and is never a confirmation; ``--no-proposal`` omits it entirely. A filled sheet is recorded
with the developer's name, evidence and an append-only history, then the post's grounding
check decides whether it can freeze. The holdout is refused in every mode.
"""
import argparse
import copy
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
DEFAULT_DIR = "/data/uploads/v5-review"

INSTRUCTIONS = {
    "purpose": ("Confirm the expected assessment of each calibration post. One authorised "
                "developer is enough; an independent second review is optional, except for a "
                "post explicitly flagged as materially ambiguous. The holdout posts are "
                "reserved for the independent final evaluation and must not be discussed in "
                "this round."),
    "independence": ("A second reviewer fills only their own slot and does not see the first "
                     "reviewer's labels or the agent proposal before recording. The module "
                     "refuses the same person in both slots. A developer confirmation is "
                     "recorded with the developer's name and evidence, never copied from the "
                     "agent proposal."),
    "fields": {
        "explicit_geographic_mentions": "Every place the post names, quoted from the post.",
        "registry_derived_province": ("The province, marked EXPLICIT only when the post "
                                      "names it, REGISTRY_DERIVED when a Kabupaten/Kota "
                                      "supplies it, UNKNOWN otherwise."),
        "kabupaten_kota": "The regency or city each place belongs to, when the registry supports it.",
        "geographic_roles": ("INCIDENT_LOCATION, AFFECTED_LOCATION, ACTIVITY_LOCATION, "
                             "INSTITUTIONAL_JURISDICTION, MENTION_ONLY or PUBLISHER per place."),
        "incident_vs_affected_geography": ("Which places the incident happened at, and which "
                                           "are only affected, named or institutional. A "
                                           "potential or planned action affects a place; it "
                                           "does not happen there."),
        "unknown_outcome": ("UNKNOWN is the correct answer for a place the post and the "
                            "registry do not support, and it is not a labelling failure."),
    },
    "disagreements": ("A difference between two reviewers is recorded, never resolved by the "
                      "pipeline: both values and the agent proposal are kept, and an "
                      "adjudication is a separate attributed record."),
    "split": ("This packet is the 30-post calibration subset. The 120 holdout posts are not "
              "in it and must not be discussed in this round: they are reserved for the "
              "independent final evaluation."),
    "confirmation": ("A developer records their own labels with the basis HUMAN_DEVELOPER, "
                     "or an optional reviewer records HUMAN_INDEPENDENT. Only an attested "
                     "human basis can be frozen as ground truth; the agent's proposal is never "
                     "a confirmation, and a paid evaluation is never scored before the ground "
                     "truth is frozen."),
    "developer_confirmation": ("Fill expected_labels in the JSON sheet. Every field must be "
                               "answered; an empty list, object or string is a considered "
                               "answer. Record the post words that support each field in "
                               "evidence. Set material_ambiguity.flagged only when the answer "
                               "depends on a reading the post does not settle."),
}


# What each reviewer is asked about, field by field. The geography questions come first and
# the event questions after them, so a reviewer reads the place before judging the event.
REVIEW_SHEET = dict(INSTRUCTIONS["fields"])
REVIEW_SHEET.update({
    "relevance": ("Is the post about an electoral matter at all? Say RELEVANT, IRRELEVANT or "
                  "UNDETERMINED, and quote the sentence that decides it."),
    "event_anchor_class": ("Which C4 anchor class fits the substantive electoral matter: "
                           "PROPOSED_ELECTORAL_ACTION, FORMAL_ELECTORAL_ADMIN_EVENT, "
                           "NAMED_ELECTORAL_EVENT_REFERENCE, REPORTED_ALLEGED_CONDUCT, or "
                           "NO_QUALIFYING_SUBSTANTIVE_EVENT when the post reports no "
                           "qualifying event?"),
    "event_anchor_value": ("The exact words from the post that name that matter, copied "
                           "verbatim. A press conference, a release or an interview is the "
                           "act of reporting, never the matter itself."),
    "violation_screening": ("Should a violation type be shortlisted for review, or does the "
                            "post only report an allegation, a proposal or a general "
                            "criticism? An allegation stays an allegation."),
    "dates": ("Every date the post states, with the kind it deserves: INCIDENT_DATE only for "
              "the date of the conduct itself, otherwise STATEMENT_DATE, EVENT_DATE, "
              "HEARING_DATE, PUBLICATION_DATE or OTHER_DATE."),
    "unresolved_ambiguity": ("What the post leaves genuinely open - an unnamed place, an "
                             "unclear date, a proposal that may or may not have happened. "
                             "An ambiguity is recorded, never guessed away."),
})


def _packet_row(test, agent, review_fields=()):
    proposed = test.get("proposed_expected") or {}
    return {"key": test.get("key"), "stratum": test.get("stratum"),
            "source": {"canonical_url": (test.get("snapshot") or {}).get("canonical_url"),
                       "platform": (test.get("snapshot") or {}).get("platform"),
                       "published_at": (test.get("snapshot") or {}).get("published_at"),
                       "content_fingerprint": (test.get("snapshot") or {}).get("content_fingerprint")},
            "text": (test.get("snapshot") or {}).get("text_content"),
            "agent_geography_proposal": agent,
            "proposed_expectations": json.loads(json.dumps(proposed)),
            "review_sheet": {field: REVIEW_SHEET[field] for field in review_fields
                             if field in REVIEW_SHEET},
            "review": json.loads(json.dumps(test.get("human_review")))}


def _markdown_sheet(sheet):
    """The same blind sheet as a sheet a reviewer can read and fill in by hand."""
    lines = ["# V5 review sheet: %s, reviewer %s" % (sheet["post_key"], sheet["reviewer_slot"]),
             "",
             "Sheet version: `%s`" % sheet["sheet_version"],
             "",
             "## Post",
             "",
             "> " + (sheet["text"] or "").replace("\n", "\n> "),
             "",
             "Source: %s, published %s" % (sheet["source"].get("canonical_url"),
                                           sheet["source"].get("published_at")),
             "",
             "## What to label",
             ""]
    for row in sheet["questions"]:
        lines += ["### %d. %s" % (row["area"], ", ".join("`%s`" % field
                                                        for field in row["fields"])),
                  "",
                  row["question"],
                  ""]
    lines += ["## Label shapes", ""]
    for field, shape in sheet["label_shapes"].items():
        lines += ["- `%s`: %s" % (field, shape)]
    lines += ["", "## Your labels", "",
              "Fill only your own slot. Do not read the other reviewer's sheet.", ""]
    for field in sheet["labels"]:
        lines += ["- `%s`:" % field]
    lines += ["", "## Attestation", "", sheet["attestation"], ""]
    return "\n".join(lines)


def _load_dataset(path=None):
    """A caller's own dataset file, or the restricted private benchmark store."""
    if path is not None:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    from app import benchmark_private_20261229 as store

    return store.load_dataset("BAWASLU_AI_TEST_SET_V5")


def _write_json(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _sheet_paths(test, output):
    stem = "%s_developer_review" % test.get("key")
    return output / (stem + ".json"), output / (stem + ".md")


def _write_developer_sheet(test, output, include_proposal=True):
    from app import ai_test_set_v5_review_20261225 as review
    output.mkdir(parents=True, exist_ok=True)
    sheet = review.developer_sheet(test)
    if not include_proposal:
        sheet["reference_proposal"] = {}
        sheet["reference_proposal_is_confirmation"] = False
    json_path, markdown_path = _sheet_paths(test, output)
    sheet["sheet_file"] = str(json_path)
    _write_json(json_path, sheet)
    markdown_path.write_text(review.developer_markdown(sheet), encoding="utf-8")
    return sheet, json_path, markdown_path


def _confirmation_status(test):
    from app import ai_test_set_v5_20261225 as v5
    review = test.get("human_review") or {}
    if v5.developer_confirmation(review):
        return "CONFIRMED"
    if v5.second_review_satisfied(review):
        return "TWO_REVIEWERS"
    return "PENDING"


def _calibration_guard(key, plan):
    if key in set(plan["holdout"]):
        raise SystemExit("Refusing a holdout post (%s): it is reserved for the independent "
                         "final evaluation" % key)


def _developer_sheets(args, output, dataset, plan):
    by_key = {test.get("key"): test for test in dataset.get("tests") or []}
    if args.all_calibration:
        rows = []
        for key in plan["subset"]:
            test = by_key[key]
            json_path, markdown_path = _sheet_paths(test, output)
            if json_path.exists() and not args.overwrite:
                rows.append({"key": key, "stratum": test.get("stratum"),
                             "sheet_json": str(json_path), "sheet_md": str(markdown_path),
                             "confirmation_status": _confirmation_status(test),
                             "material_ambiguity": bool(
                                 (test.get("human_review") or {})
                                 .get("material_ambiguity_flags")),
                             "post_chars": len(
                                 (test.get("snapshot") or {}).get("text_content") or ""),
                             "sheet_state": "EXISTING"})
                continue
            sheet, json_path, markdown_path = _write_developer_sheet(
                test, output, include_proposal=not args.no_proposal)
            rows.append({"key": key, "stratum": test.get("stratum"),
                         "sheet_json": str(json_path), "sheet_md": str(markdown_path),
                         "confirmation_status": _confirmation_status(test),
                         "material_ambiguity": bool(
                             (test.get("human_review") or {}).get("material_ambiguity_flags")),
                         "post_chars": len(sheet.get("text") or ""),
                         "sheet_state": "WRITTEN"})
        index_path = output / "v5_developer_calibration_index.json"
        _write_json(index_path, {
            "dataset_id": dataset.get("dataset_id"),
            "workflow_version": _workflow_version(),
            "prepared_at": datetime.now(timezone.utc).isoformat(),
            "calibration_size": len(rows), "holdout_size": len(plan["holdout"]),
            "holdout_included": False, "posts": rows,
            "paid_request_sent": False, "assessment_run": False})
        written = sum(1 for row in rows if row.get("sheet_state") == "WRITTEN")
        print(json.dumps({"status": "DEVELOPER_SHEETS_READY", "index": str(index_path),
                          "posts": len(rows), "written": written,
                          "existing_untouched": len(rows) - written,
                          "calibration_size": len(plan["subset"]),
                          "holdout_size": len(plan["holdout"]),
                          "holdout_included": False,
                          "labels_prefilled": False, "paid_request_sent": False,
                          "assessment_run": False}, indent=2))
        return 0
    if not args.key:
        raise SystemExit("--developer needs --key or --all-calibration")
    _calibration_guard(args.key, plan)
    if args.key not in by_key:
        raise SystemExit("Unknown post key %s" % args.key)
    json_path, markdown_path = _sheet_paths(by_key[args.key], output)
    if json_path.exists() and not args.overwrite:
        print(json.dumps({"status": "DEVELOPER_SHEET_EXISTS",
                          "files": [str(json_path), str(markdown_path)],
                          "post_key": args.key,
                          "note": ("An existing sheet was left untouched so a filled answer "
                                   "cannot be lost; pass --overwrite to regenerate it."),
                          "paid_request_sent": False, "assessment_run": False}, indent=2))
        return 0
    sheet, json_path, markdown_path = _write_developer_sheet(
        by_key[args.key], output, include_proposal=not args.no_proposal)
    print(json.dumps({"status": "DEVELOPER_SHEET_READY",
                      "files": [str(json_path), str(markdown_path)],
                      "post_key": args.key, "post_chars": len(sheet.get("text") or ""),
                      "reference_proposal_included": bool(sheet.get("reference_proposal")),
                      "reference_proposal_is_confirmation": False,
                      "labels_prefilled": False, "paid_request_sent": False,
                      "assessment_run": False}, indent=2))
    return 0


def _workflow_version():
    from app import ai_test_set_v5_20261225 as v5
    return v5.REVIEW_WORKFLOW_VERSION


def _updated_dataset(dataset, updated):
    out = copy.deepcopy(dataset)
    out["tests"] = [updated if row.get("key") == updated.get("key") else row
                    for row in dataset.get("tests") or []]
    return out


def _confirm(args, output):
    from app import ai_test_set_v5_20261225 as v5
    from app import ai_test_set_v5_review_20261225 as review
    output.mkdir(parents=True, exist_ok=True)
    sheet = json.loads(Path(args.confirm).read_text(encoding="utf-8"))
    dataset = _load_dataset(args.dataset)
    plan = v5.split(dataset)
    key = sheet.get("post_key")
    _calibration_guard(key, plan)
    by_key = {test.get("key"): test for test in dataset.get("tests") or []}
    if key not in by_key:
        raise SystemExit("Unknown post key %s" % key)
    try:
        updated = review.confirm_developer_review(by_key[key], sheet, args.confirmed_by)
    except ValueError as exc:
        print(json.dumps({"status": "CONFIRMATION_REFUSED", "post_key": key,
                          "reason": str(exc), "paid_request_sent": False}, indent=2))
        return 2
    recorded = _updated_dataset(dataset, updated)
    recorded_path = output / ("v5_recorded_%s.json" % key)
    _write_json(recorded_path, recorded)
    try:
        frozen = review.freeze_post(recorded, key)
    except ValueError as exc:
        status = ("CONFIRMATION_RECORDED_SECOND_REVIEW_REQUIRED"
                  if v5.second_review_required(updated.get("human_review") or {})
                  else "CONFIRMATION_RECORDED_FREEZE_BLOCKED")
        print(json.dumps({"status": status, "post_key": key,
                          "recorded": str(recorded_path), "reason": str(exc),
                          "paid_request_sent": False}, indent=2))
        return 2
    frozen_path = output / ("v5_frozen_%s.json" % key)
    _write_json(frozen_path, frozen)
    test = next(row for row in frozen["tests"] if row.get("key") == key)
    block = test.get("ground_truth") or {}
    print(json.dumps({"status": "POST_FROZEN", "post_key": key,
                      "recorded": str(recorded_path), "frozen": str(frozen_path),
                      "source": block.get("source"),
                      "reviewers": block.get("reviewers"),
                      "reviewer_basis": block.get("reviewer_basis"),
                      "fields": block.get("fields"),
                      "material_ambiguity": block.get("material_ambiguity"),
                      "canary_ready": bool(test.get("scored_expectations")),
                      "paid_request_sent": False, "assessment_run": False}, indent=2))
    return 0


def _record_review(args, output):
    from app import ai_test_set_v5_20261225 as v5
    from app import ai_test_set_v5_review_20261225 as review
    output.mkdir(parents=True, exist_ok=True)
    if not args.slot:
        raise SystemExit("--record-review needs --slot A or B")
    sheet = json.loads(Path(args.record_review).read_text(encoding="utf-8"))
    dataset = _load_dataset(args.dataset)
    plan = v5.split(dataset)
    key = sheet.get("post_key")
    _calibration_guard(key, plan)
    by_key = {test.get("key"): test for test in dataset.get("tests") or []}
    if key not in by_key:
        raise SystemExit("Unknown post key %s" % key)
    try:
        updated = review.record_sheet_review(by_key[key], sheet, args.confirmed_by,
                                             args.slot)
    except ValueError as exc:
        print(json.dumps({"status": "REVIEW_REFUSED", "post_key": key,
                          "reason": str(exc), "paid_request_sent": False}, indent=2))
        return 2
    recorded = _updated_dataset(dataset, updated)
    recorded_path = output / ("v5_recorded_%s.json" % key)
    _write_json(recorded_path, recorded)
    review_state = updated.get("human_review") or {}
    print(json.dumps({"status": "SECOND_REVIEW_RECORDED", "post_key": key,
                      "slot": args.slot, "recorded": str(recorded_path),
                      "second_review_satisfied": v5.second_review_satisfied(review_state),
                      "status_after": review_state.get("status"),
                      "paid_request_sent": False}, indent=2))
    return 0


def _freeze(args, output):
    from app import ai_test_set_v5_review_20261225 as review
    output.mkdir(parents=True, exist_ok=True)
    if not args.key:
        raise SystemExit("--freeze needs --key")
    dataset = _load_dataset(args.dataset)
    try:
        frozen = review.freeze_post(dataset, args.key)
    except ValueError as exc:
        print(json.dumps({"status": "FREEZE_REFUSED", "post_key": args.key,
                          "reason": str(exc), "paid_request_sent": False}, indent=2))
        return 2
    frozen_path = output / ("v5_frozen_%s.json" % args.key)
    _write_json(frozen_path, frozen)
    test = next(row for row in frozen["tests"] if row.get("key") == args.key)
    block = test.get("ground_truth") or {}
    print(json.dumps({"status": "POST_FROZEN", "post_key": args.key,
                      "frozen": str(frozen_path), "source": block.get("source"),
                      "reviewers": block.get("reviewers"),
                      "material_ambiguity": block.get("material_ambiguity"),
                      "canary_ready": bool(test.get("scored_expectations")),
                      "paid_request_sent": False}, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--size", type=int, default=None,
                        help="calibration subset size (default: the module's own size)")
    parser.add_argument("--seed", type=int, default=0, help="deterministic selection seed")
    parser.add_argument("--key", default=None,
                        help="one calibration post to packet on its own (a holdout key is "
                             "refused)")
    parser.add_argument("--reviewer", default=None, choices=("A", "B"),
                        help="write the blind sheet for one reviewer slot of --key (no agent "
                             "proposal, no other reviewer's labels)")
    parser.add_argument("--developer", action="store_true",
                        help="write the single-developer confirmation sheet")
    parser.add_argument("--all-calibration", action="store_true",
                        help="with --developer, write a sheet for every calibration post")
    parser.add_argument("--no-proposal", action="store_true",
                        help="omit the agent proposal from a developer sheet")
    parser.add_argument("--overwrite", action="store_true",
                        help="regenerate a developer sheet that already exists")
    parser.add_argument("--confirm", default=None, metavar="SHEET",
                        help="record a filled developer sheet and try to freeze its post")
    parser.add_argument("--record-review", default=None, metavar="SHEET",
                        help="record an optional independent review from a filled blind sheet")
    parser.add_argument("--slot", default=None, choices=("A", "B"),
                        help="reviewer slot for --record-review")
    parser.add_argument("--confirmed-by", default=None,
                        help="the person recording the confirmation or review")
    parser.add_argument("--dataset", default=None,
                        help="dataset to read (default: the committed V5 dataset)")
    parser.add_argument("--freeze", action="store_true",
                        help="freeze --key from --dataset")
    parser.add_argument("--output-dir", default=os.environ.get("BAWASLU_V5_REVIEW_DIR")
                        or DEFAULT_DIR, help="directory outside the repository")
    args = parser.parse_args(argv)

    from app import ai_test_set_v5_20261225 as v5
    output = Path(args.output_dir).resolve()
    if BACKEND in output.parents or output == BACKEND:
        raise SystemExit("Refusing to write a review packet inside the repository")

    if args.confirm:
        return _confirm(args, output)
    if args.record_review:
        return _record_review(args, output)
    if args.freeze:
        return _freeze(args, output)

    dataset = _load_dataset(args.dataset)
    structural = v5.validate_dataset(dataset)
    plan = v5.review_subset(dataset, size=args.size or v5.REVIEW_SUBSET_SIZE, seed=args.seed)
    by_key = {test.get("key"): test for test in dataset.get("tests") or []}

    if args.developer:
        return _developer_sheets(args, output, dataset, plan)

    chosen = list(plan["subset"])
    if args.key:
        _calibration_guard(args.key, plan)
        if args.key not in by_key:
            raise SystemExit("Unknown post key %s" % args.key)
        chosen = [args.key]
    if args.reviewer:
        if not args.key:
            raise SystemExit("--reviewer needs --key: a sheet is written for one post")
        from app import ai_test_set_v5_review_20261225 as review
        sheet = review.blind_sheet(by_key[args.key], args.reviewer)
        output.mkdir(parents=True, exist_ok=True)
        stem = "%s_reviewer_%s" % (args.key, args.reviewer)
        json_path = output / (stem + ".json")
        _write_json(json_path, sheet)
        markdown_path = output / (stem + ".md")
        markdown_path.write_text(_markdown_sheet(sheet), encoding="utf-8")
        print(json.dumps({"status": "SHEET_READY", "files": [str(json_path),
                                                             str(markdown_path)],
                          "post_key": args.key, "reviewer_slot": args.reviewer,
                          "agent_proposal_included": False,
                          "other_reviewer_included": False,
                          "paid_request_sent": False, "assessment_run": False}, indent=2))
        return 0
    rows = []
    for key in chosen:
        test = by_key[key]
        row = _packet_row(test, (test.get("proposed_expected") or {}).get("geography"),
                          v5.ALL_REVIEW_FIELDS)
        if not (row["review"] or {}).get("reviewers"):
            row["review"] = v5.blank_review()
        rows.append(row)

    packet = {"dataset_id": v5.DATASET_ID, "spec_version": v5.SPEC_VERSION,
              "workflow_version": v5.REVIEW_WORKFLOW_VERSION,
              "prepared_at": datetime.now(timezone.utc).isoformat(), "seed": plan["seed"],
              "size": len(chosen), "keys": chosen, "single_post": args.key,
              "per_stratum": plan["per_stratum"],
              "holdout_per_stratum": plan["holdout_per_stratum"],
              "holdout_keys": plan["holdout"],
              "dataset_unchanged": {"posts": len(dataset.get("tests") or []),
                                    "structural_problems": structural},
              "review_fields": list(v5.ALL_REVIEW_FIELDS),
              "review_basis": list(v5.CONFIRMATION_BASES),
              "developer_confirmation_basis": list(v5.DEVELOPER_CONFIRMATION_BASES),
              "ground_truth_status": str((dataset.get("ground_truth") or {}).get("status")
                                         or "NOT_FROZEN"),
              "instructions": INSTRUCTIONS, "rows": rows}

    output.mkdir(parents=True, exist_ok=True)
    path = output / ("v5_review_packet_%s_%s.json"
                     % (plan["seed"], datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")))
    _write_json(path, packet)

    print(json.dumps({"status": "PACKET_READY", "file": str(path),
                      "posts_in_dataset": len(dataset.get("tests") or []),
                      "posts_in_packet": len(chosen), "keys": chosen,
                      "subset": plan["size"], "holdout": len(plan["holdout"]),
                      "per_stratum": plan["per_stratum"],
                      "structural_problems": structural,
                      "review_problems": len(v5.review_problems(dataset)),
                      "paid_request_sent": False, "assessment_run": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
