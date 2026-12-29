#!/usr/bin/env python3
"""Restore one frozen V5 ground-truth post from its durable, committed record.

The frozen record and the confirmation it came from are version controlled; the 150-post
dataset is not. This rebuilds a dataset in which exactly the named post is frozen, so the C4
canary can be pointed at it from a fresh checkout:

    docker compose ... exec -T api python scripts/restore_v5_ground_truth.py
    docker compose ... exec -T api python scripts/c4_canary.py --key V5-079 \
        --dataset /data/uploads/v5-review/v5_frozen_V5-079.json

The record is checked before it is used: it must belong to the named post's own content
fingerprint, carry a frozen block from an attested developer confirmation whose label
fingerprint recomputes, and agree with the confirmation record stored beside it. A holdout
post is refused. Nothing is regenerated - the frozen labels are copied as they are, and the
committed dataset is never written.
"""
import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

REPO = BACKEND.parent
ARTIFACT = "review/ground_truth/V5-079_durable_ground_truth.json"
DATASET = "BAWASLU_AI_TEST_SET_V5"
DEFAULT_OUT = "/data/uploads/v5-review"


def _fingerprint(labels):
    """The confirmation's own label fingerprint, recomputed from the labels it stored."""
    return hashlib.sha256(json.dumps(labels, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def _confirmation(test):
    return ((test.get("human_review") or {}).get("developer_confirmation") or {})


def _verify(artifact, dataset, key):
    """Every reason this record may not be restored. Provenance, not a fresh judgement."""
    from app import ai_test_set_v5_20261225 as v5
    problems = []

    def bad(problem):
        problems.append(problem)

    frozen = artifact.get("frozen_record") or {}
    confirmation = artifact.get("confirmation_record") or {}
    if str(artifact.get("post_key")) != str(key):
        bad("the artifact is for %s, not %s" % (artifact.get("post_key"), key))
    if artifact.get("dataset_id") != dataset.get("dataset_id"):
        bad("the artifact belongs to another dataset")
    if artifact.get("spec_version") != dataset.get("spec_version"):
        bad("the artifact was built under another specification version")
    base_post = next((row for row in dataset.get("tests") or []
                      if str(row.get("key")) == str(key)), None)
    if base_post is None:
        bad("the dataset has no post %s" % key)
    fingerprint = str((frozen.get("snapshot") or {}).get("content_fingerprint") or "")
    if not fingerprint:
        bad("the frozen record carries no content fingerprint")
    elif base_post is not None and fingerprint != str(
            (base_post.get("snapshot") or {}).get("content_fingerprint") or ""):
        bad("the record belongs to a different version of the post")
    if str(artifact.get("content_fingerprint") or "") != fingerprint:
        bad("the artifact's fingerprint does not match the frozen record")
    block = frozen.get("ground_truth") or {}
    if str(block.get("status") or "") != "FROZEN":
        bad("the record is not frozen ground truth")
    if str(block.get("version") or "") != v5.GROUND_TRUTH_VERSION:
        bad("the frozen record uses another ground-truth version")
    if [str(base) for base in block.get("reviewer_basis") or []] != ["HUMAN_DEVELOPER"]:
        bad("the frozen record is not an attested developer confirmation")
    confirmed = _confirmation(frozen)
    if str(confirmed.get("basis") or "") != "HUMAN_DEVELOPER":
        bad("the confirmation is not attested as HUMAN_DEVELOPER")
    if not str(confirmed.get("reviewer") or "").strip():
        bad("the confirmation names no reviewer")
    expected = frozen.get("expected") or {}
    missing = [field for field in v5.ALL_REVIEW_FIELDS if field not in expected]
    if missing:
        bad("the frozen record is missing %s" % ", ".join(missing))
    labels = confirmed.get("labels") or {}
    if _fingerprint(labels) != str(confirmed.get("labels_fingerprint") or ""):
        bad("the confirmation's label fingerprint does not recompute")
    if json.dumps(labels, sort_keys=True, ensure_ascii=False) != json.dumps(
            expected, sort_keys=True, ensure_ascii=False):
        bad("the frozen labels differ from the confirmed labels")
    other = _confirmation(confirmation)
    if (str(other.get("reviewer")), str(other.get("at")),
            str(other.get("labels_fingerprint"))) != (str(confirmed.get("reviewer")),
                                                      str(confirmed.get("at")),
                                                      str(confirmed.get("labels_fingerprint"))):
        bad("the confirmation record and the frozen record disagree on provenance")
    if str(key) in set(v5.split(dataset)["holdout"]):
        bad("holdout posts are never restored for a canary")
    return problems


def restore(artifact, dataset, key="V5-079"):
    """The dataset with exactly this post frozen, plus a summary of what was restored."""
    problems = _verify(artifact, dataset, key)
    if problems:
        raise ValueError("; ".join(problems))
    frozen = copy.deepcopy(artifact["frozen_record"])
    out = copy.deepcopy(dataset)
    out["tests"] = [frozen if str(row.get("key")) == str(key) else row
                    for row in dataset.get("tests") or []]
    block = frozen.get("ground_truth") or {}
    confirmed = _confirmation(frozen)
    return out, {"post_key": str(key),
                 "reviewer": confirmed.get("reviewer"),
                 "basis": confirmed.get("basis"),
                 "frozen_at": block.get("frozen_at"),
                 "source": block.get("source"),
                 "labels_fingerprint": confirmed.get("labels_fingerprint"),
                 "fields": sorted(frozen.get("expected") or {}),
                 "posts": len(out["tests"]),
                 "frozen_posts": sum(1 for row in out["tests"]
                                     if (row.get("ground_truth") or {}).get("status")
                                     == "FROZEN")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--artifact", default=None,
                        help="durable record: default is the restricted private benchmark store")
    parser.add_argument("--dataset", default=None,
                        help="150-post V5 dataset: default is the restricted private store")
    parser.add_argument("--key", default="V5-079", help="post to restore")
    parser.add_argument("--out", default=None,
                        help="where to write the restored dataset (default: %s)" % DEFAULT_OUT)
    args = parser.parse_args(argv)

    from app import benchmark_private_20261229 as store

    artifact = (json.loads(Path(args.artifact).read_text(encoding="utf-8"))
                if args.artifact else store.artifact_json(ARTIFACT))
    dataset = (json.loads(Path(args.dataset).read_text(encoding="utf-8"))
               if args.dataset else store.load_dataset(DATASET))
    out_path = Path(args.out) if args.out else Path(DEFAULT_OUT) / (
        "v5_frozen_%s.json" % args.key)
    try:
        restored, summary = restore(artifact, dataset, args.key)
    except ValueError as exc:
        print(json.dumps({"status": "RESTORE_REFUSED", "post_key": args.key,
                          "reason": str(exc)}, indent=2))
        return 2
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(restored, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "RESTORED", "artifact": args.artifact or ARTIFACT,
                      "out": str(out_path), **summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
