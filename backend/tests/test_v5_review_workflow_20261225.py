"""Offline checks for the V5 two-reviewer labelling workflow. No provider, no database.

The 150-post dataset stays exactly as committed: the review round works on a deterministic
calibration subset and the remaining posts are held back untouched for the independent final
evaluation. The tracked V5 file is a public manifest, so the posts a review round reads come
from the restricted private benchmark store; without that store the module skips, because
there is no public copy of a post to fall back to.
"""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import benchmark_private_20261229 as benchmark

BACKEND = Path(__file__).resolve().parents[1]
# The tracked manifest stays the record of what the repository publishes; nothing may write it.
DATASET = BACKEND / "app" / "ai_test_set_v5_dataset.json"

try:
    COMMITTED = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def load():
    """A fresh copy of the hydrated dataset, so a test may edit it without touching others."""
    return copy.deepcopy(COMMITTED)


def digest():
    """The tracked manifest's own digest: a review round must never write the repository."""
    return hashlib.sha256(DATASET.read_bytes()).hexdigest()


def test_the_committed_dataset_is_unchanged_and_still_holds_150_posts():
    dataset = load()
    assert dataset["dataset_id"] == "BAWASLU_AI_TEST_SET_V5"
    assert len(dataset["tests"]) == 150
    assert v5.validate_dataset(dataset) == []


def test_the_review_subset_is_deterministic_disjoint_and_representative():
    dataset = load()
    plan = v5.review_subset(dataset, size=30, seed=0)
    assert plan["size"] == 30
    assert plan["subset"] == v5.review_subset(dataset, size=30, seed=0)["subset"]
    assert len(set(plan["subset"])) == 30
    assert not set(plan["subset"]) & set(plan["holdout"])
    assert set(plan["subset"]) | set(plan["holdout"]) == {t["key"] for t in dataset["tests"]}
    assert len(plan["holdout"]) == 120
    for stratum, count in plan["per_stratum"].items():
        assert count >= 1, stratum
    assert sum(plan["per_stratum"].values()) == 30


def test_a_different_seed_selects_a_different_subset():
    dataset = load()
    assert (v5.review_subset(dataset, size=30, seed=0)["subset"]
            != v5.review_subset(dataset, size=30, seed=1)["subset"])


def test_the_subset_does_not_mutate_the_dataset():
    dataset = load()
    before = json.dumps(dataset, sort_keys=True)
    v5.review_subset(dataset, size=30, seed=0)
    assert json.dumps(dataset, sort_keys=True) == before


def test_the_review_fields_are_the_six_things_a_reviewer_confirms():
    assert len(v5.REVIEW_FIELDS) == 6
    assert "incident_vs_affected_geography" in v5.REVIEW_FIELDS
    assert "unknown_outcome" in v5.REVIEW_FIELDS


def test_the_packet_is_written_outside_the_repository_and_leaves_the_dataset_alone(tmp_path):
    from scripts import prepare_v5_review as script

    before = digest()
    before_store = json.dumps(benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5"), sort_keys=True)
    output = tmp_path / "v5-review"
    assert script.main(["--size", "30", "--seed", "0", "--output-dir", str(output)]) == 0
    files = list(output.glob("v5_review_packet_*.json"))
    assert len(files) == 1
    packet = json.loads(files[0].read_text(encoding="utf-8"))
    assert packet["size"] == 30
    assert len(packet["rows"]) == 30
    assert len(packet["holdout_keys"]) == 120
    assert packet["dataset_unchanged"]["structural_problems"] == []
    assert packet["dataset_unchanged"]["posts"] == 150
    for row in packet["rows"]:
        assert [slot["slot"] for slot in row["review"]["reviewers"]] == ["A", "B"]
        assert all(not slot["reviewer"] and not slot["labels"]
                   for slot in row["review"]["reviewers"])
        assert row["text"] and row["source"]["canonical_url"]
    assert digest() == before, "the committed dataset must not change"
    # Nor the dataset the script actually read from the restricted store.
    assert json.dumps(benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5"),
                      sort_keys=True) == before_store


def test_the_packet_refuses_to_write_inside_the_repository():
    from scripts import prepare_v5_review as script

    with pytest.raises(SystemExit):
        script.main(["--output-dir", str(BACKEND / "review-packet")])
    assert not (BACKEND / "review-packet").exists()


def _subset_post(dataset, key):
    return next(t for t in dataset["tests"] if t["key"] == key)


def test_two_reviewers_who_agree_produce_an_agreed_record():
    dataset = load()
    key = v5.review_subset(dataset, size=30, seed=0)["subset"][0]
    post = _subset_post(dataset, key)
    labels = {"provinces": ["31"], "roles": ["AFFECTED_LOCATION"], "unknown": False}
    reviewed = v5.record_review(post, "A", "Reviewer One", labels)
    reviewed = v5.record_review(reviewed, "B", "Reviewer Two", labels)
    assert reviewed["human_review"]["status"] == "AGREED"
    assert reviewed["human_review"]["disagreements"] == []
    assert v5.review_problems({"tests": [reviewed]}) == []
    assert post["human_review"]["status"] == "PENDING", "the input record is not mutated"


def test_a_difference_is_kept_with_both_values_and_the_agent_proposal():
    dataset = load()
    key = v5.review_subset(dataset, size=30, seed=0)["subset"][0]
    post = _subset_post(dataset, key)
    reviewed = v5.record_review(post, "A", "Reviewer One",
                                {"provinces": ["31"], "unknown": False})
    reviewed = v5.record_review(reviewed, "B", "Reviewer Two",
                                {"provinces": ["31", "32"], "unknown": False})
    review = reviewed["human_review"]
    assert review["status"] == "DISAGREEMENT"
    assert review["disagreements"][0]["field"] == "provinces"
    assert review["disagreements"][0]["reviewer_a_value"] == ["31"]
    assert review["disagreements"][0]["reviewer_b_value"] == ["31", "32"]
    assert review["disagreements"][0]["agent_value"] == (
        post["proposed_expected"]["geography"]["provinces"])
    assert v5.review_problems({"tests": [reviewed]}) == [
        {"path": "tests[0]", "problem": "open disagreement on provinces"}]


def test_an_adjudication_is_a_separate_record_and_never_rewrites_the_disagreement():
    dataset = load()
    key = v5.review_subset(dataset, size=30, seed=0)["subset"][0]
    post = _subset_post(dataset, key)
    reviewed = v5.record_review(post, "A", "Reviewer One", {"provinces": ["31"]})
    reviewed = v5.record_review(reviewed, "B", "Reviewer Two", {"provinces": ["32"]})
    adjudicated = v5.record_adjudication(reviewed, "provinces", ["31"], "Adjudicator Three",
                                        "The post names DKI Jakarta only.")
    review = adjudicated["human_review"]
    assert review["disagreements"][0]["reviewer_b_value"] == ["32"]
    assert review["adjudications"][0]["resolved_value"] == ["31"]
    assert review["adjudications"][0]["adjudicator"] == "Adjudicator Three"
    assert v5.review_problems({"tests": [adjudicated]}) == []


def test_the_same_person_cannot_fill_both_slots():
    dataset = load()
    key = v5.review_subset(dataset, size=30, seed=0)["subset"][0]
    post = _subset_post(dataset, key)
    reviewed = v5.record_review(post, "A", "Reviewer One", {"provinces": ["31"]})
    with pytest.raises(ValueError):
        v5.record_review(reviewed, "B", "reviewer one", {"provinces": ["31"]})


def test_the_holdout_posts_stay_unreviewed_and_outside_the_packet():
    dataset = load()
    plan = v5.review_subset(dataset, size=30, seed=0)
    holdout = set(plan["holdout"])
    for test in dataset["tests"]:
        if test["key"] in holdout:
            assert test["human_review"]["status"] == "PENDING"
            assert all(not slot["reviewer"] for slot in test["human_review"]["reviewers"])
    assert not holdout & set(plan["subset"])
