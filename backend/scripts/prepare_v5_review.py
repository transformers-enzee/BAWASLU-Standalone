#!/usr/bin/env python3
"""Prepare the V5 two-reviewer geographic labelling round. Writes no paid request.

Builds the calibration packet from the committed 150-post V5 dataset - unchanged - and
writes it **outside the repository** (``/data/uploads/v5-review`` by default), so the
dataset itself is never edited by a review round. Nothing is sent to a provider and no
assessment is run.

    docker compose ... exec -T api python scripts/prepare_v5_review.py
    docker compose ... exec -T api python scripts/prepare_v5_review.py --size 30 --seed 0
    docker compose ... exec -T api python scripts/prepare_v5_review.py --key V5-079

Each packet row carries the post, its source evidence, the agent's geography proposal, an
empty two-slot review record and the six fields a reviewer confirms. Recorded reviews stay
in the reviewed copy of the dataset the packet names, so the committed dataset and its
disagreement history are never rewritten by this script.
"""
import argparse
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
    "purpose": ("Label the geography of each post independently. This is the calibration "
                "subset; the holdout posts are reserved for the independent final "
                "evaluation and must not be discussed in this round."),
    "independence": ("Two different people label every post. Each reviewer fills only their "
                     "own slot and does not see the other reviewer's labels before "
                     "recording. The module refuses the same person in both slots."),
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
    "disagreements": ("A difference between the two reviewers is recorded, never resolved by "
                      "the pipeline: both values and the agent proposal are kept, and an "
                      "adjudication is a separate attributed record."),
    "split": ("This packet is the 30-post calibration subset. The 120 holdout posts are not "
              "in it and must not be discussed in this round: they are reserved for the "
              "independent final evaluation."),
    "confirmation": ("Each reviewer records their own labels with the basis "
                     "HUMAN_INDEPENDENT. Only that attested basis can be frozen as ground "
                     "truth; the agent's geography proposal is never a confirmation, and a "
                     "paid evaluation is never scored before the ground truth is frozen."),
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
    parser.add_argument("--output-dir", default=os.environ.get("BAWASLU_V5_REVIEW_DIR")
                        or DEFAULT_DIR, help="directory outside the repository")
    args = parser.parse_args(argv)

    from app import ai_test_set_v5_20261225 as v5
    output = Path(args.output_dir).resolve()
    if BACKEND in output.parents or output == BACKEND:
        raise SystemExit("Refusing to write a review packet inside the repository")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    structural = v5.validate_dataset(dataset)
    plan = v5.review_subset(dataset, size=args.size or v5.REVIEW_SUBSET_SIZE, seed=args.seed)
    by_key = {test.get("key"): test for test in dataset.get("tests") or []}
    chosen = list(plan["subset"])
    if args.key:
        if args.key in set(plan["holdout"]):
            raise SystemExit("Refusing to packet a holdout post (%s): it is reserved for the "
                             "independent final evaluation" % args.key)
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
        json_path.write_text(json.dumps(sheet, ensure_ascii=False, indent=2), encoding="utf-8")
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
              "prepared_at": datetime.now(timezone.utc).isoformat(), "seed": plan["seed"],
              "size": len(chosen), "keys": chosen, "single_post": args.key,
              "per_stratum": plan["per_stratum"],
              "holdout_per_stratum": plan["holdout_per_stratum"],
              "holdout_keys": plan["holdout"],
              "dataset_unchanged": {"posts": len(dataset.get("tests") or []),
                                    "structural_problems": structural},
              "review_fields": list(v5.ALL_REVIEW_FIELDS),
              "review_basis": list(v5.CONFIRMATION_BASES),
              "ground_truth_status": str((dataset.get("ground_truth") or {}).get("status")
                                         or "NOT_FROZEN"),
              "instructions": INSTRUCTIONS, "rows": rows}

    output.mkdir(parents=True, exist_ok=True)
    path = output / ("v5_review_packet_%s_%s.json"
                     % (plan["seed"], datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")))
    path.write_text(json.dumps(packet, ensure_ascii=False, indent=2), encoding="utf-8")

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
