"""Offline checks for the V5 confirmation gate. No provider, database or network IO.

The 150-post V5 selection is split into a 30-post calibration subset and a 120-post
evaluation holdout, and no paid evaluation may be scored against anything but a frozen
two-reviewer ground truth. These tests use synthetic posts: they check the gate, never the
quality of a label.
"""
import copy

import pytest

from app import ai_test_set_v5_20261225 as v5

STRATA = ("PROVINCE_EXPLICIT", "REGENCY_RESOLUTION", "MULTI_OR_AMBIGUOUS",
          "ROLE_COVERAGE", "NO_GEOGRAPHY_OR_OUT_OF_SCOPE")

LABELS = {"provinces": ["13"],
          "geographic_roles": {"Kota Surakarta": "AFFECTED_LOCATION"},
          "unknown_outcome": False}


def post(key, stratum, fingerprint):
    return {"key": key, "stratum": stratum,
            "snapshot": {"text_content": "pos %s" % key,
                         "canonical_url": "https://example.test/%s" % key,
                         "content_fingerprint": fingerprint},
            "expected": {},
            "proposed_expected": {"geography": {"provinces": ["13"], "unknown": False}},
            "human_review": v5.blank_review()}


def dataset(count=150):
    return {"dataset_id": "BAWASLU_AI_TEST_SET_V5",
            "tests": [post("V5-%03d" % index, STRATA[index % len(STRATA)], "fp-%03d" % index)
                      for index in range(count)]}


def reviewed(document, labels_a=None, labels_b=None, basis="HUMAN_INDEPENDENT"):
    out = copy.deepcopy(document)
    out["tests"] = [
        v5.record_review(
            v5.record_review(test, "A", "reviewer-one", labels_a or LABELS, basis=basis),
            "B", "reviewer-two", labels_b or LABELS, basis=basis)
        for test in out["tests"]]
    return out


# --- the 30/120 split ---------------------------------------------------------------------

def test_the_split_is_30_calibration_and_120_untouched_holdout():
    document = dataset()
    split = v5.split(document)
    assert split["calibration_size"] == 30 and split["holdout_size"] == 120
    assert split["preserved"] is True and split["disjoint"] is True
    assert set(split["calibration"]) | set(split["holdout"]) == {
        test["key"] for test in document["tests"]}
    assert v5.CALIBRATION_SIZE == 30 and v5.HOLDOUT_SIZE == 120


def test_the_split_is_deterministic_and_does_not_mutate_the_dataset():
    document = dataset()
    before = copy.deepcopy(document)
    assert v5.split(document) == v5.split(document)
    assert document == before


def test_the_calibration_subset_covers_every_stratum():
    document = dataset()
    split = v5.split(document)
    strata = {test["stratum"] for test in document["tests"]
              if test["key"] in set(split["calibration"])}
    assert strata == set(STRATA)


# --- the confirmation gate ---------------------------------------------------------------

def test_a_model_proposal_alone_is_never_a_confirmation():
    document = dataset()
    assert document["tests"][0]["proposed_expected"]["geography"]["provinces"] == ["13"]
    problems = v5.confirmation_problems(document)
    assert problems and any(row["problem"].startswith("awaiting reviewer") for row in problems)
    with pytest.raises(ValueError):
        v5.freeze_ground_truth(document)


def test_an_unattested_review_cannot_be_frozen_as_ground_truth():
    document = reviewed(dataset(), basis="UNATTESTED")
    problems = v5.confirmation_problems(document)
    assert any("not an attested independent human review" in row["problem"]
               for row in problems)
    with pytest.raises(ValueError):
        v5.freeze_ground_truth(document)


def test_a_field_only_one_reviewer_labelled_is_not_confirmed():
    left = dict(LABELS, relevance="RELEVANT")
    document = reviewed(dataset(count=5), labels_a=left, labels_b=LABELS)
    assert "relevance" in v5.unconfirmed_fields(document["tests"][0])
    problems = v5.confirmation_problems(document)
    assert any(row["problem"] == "field relevance is not confirmed" for row in problems)
    with pytest.raises(ValueError):
        v5.freeze_ground_truth(document)


def test_two_attested_reviewers_freeze_a_versioned_ground_truth():
    document = reviewed(dataset())
    frozen = v5.freeze_ground_truth(document, frozen_at="2026-12-25T00:00:00+00:00")
    block = frozen["ground_truth"]
    assert block["status"] == "FROZEN"
    assert block["version"] == "AI_TEST_SET_V5_GROUND_TRUTH_20261225_1"
    assert block["source"] == "TWO_INDEPENDENT_HUMAN_REVIEWERS"
    assert block["frozen_at"] == "2026-12-25T00:00:00+00:00"
    assert block["reviewer_basis"] == ["HUMAN_INDEPENDENT"]
    assert len(block["calibration"]) == 30 and len(block["holdout"]) == 120
    assert frozen["tests"][0]["expected"]["provinces"] == ["13"]
    assert frozen["tests"][0]["expected"]["geographic_roles"] == LABELS["geographic_roles"]
    # The input dataset is untouched: freezing is a copy, not an edit.
    assert document["tests"][0]["expected"] == {}


def test_a_frozen_dataset_validates_and_opens_the_paid_run_gate():
    frozen = v5.freeze_ground_truth(reviewed(dataset()))
    assert v5.validate_dataset(frozen) == []
    assert v5.ready_to_run(frozen)["ready"] is True
    assert v5.ready_to_run(reviewed(dataset()))["ready"] is True


def test_a_tampered_expectation_is_refused_even_when_the_dataset_is_frozen():
    frozen = v5.freeze_ground_truth(reviewed(dataset()))
    frozen["tests"][0]["expected"]["provinces"] = ["14"]
    problems = v5.validate_dataset(frozen)
    assert any(row["problem"] == "expected.provinces is not the confirmed reviewer value"
               for row in problems)


def test_an_adjudication_settles_a_field_and_the_disagreement_stays_visible():
    left = dict(LABELS, provinces=["13"])
    right = dict(LABELS, provinces=["13", "14"])
    document = reviewed(dataset(count=5), labels_a=left, labels_b=right)
    assert v5.confirmation_problems(document)
    settled = copy.deepcopy(document)
    settled["tests"] = [v5.record_adjudication(test, "provinces", ["13"], "lead-reviewer",
                                               "the post names one province")
                        for test in settled["tests"]]
    frozen = v5.freeze_ground_truth(settled)
    row = frozen["tests"][0]["human_review"]["disagreements"][0]
    assert row["reviewer_b_value"] == ["13", "14"]
    assert frozen["tests"][0]["expected"]["provinces"] == ["13"]


def test_the_secondary_review_fields_come_after_the_geography():
    assert v5.ALL_REVIEW_FIELDS[:len(v5.REVIEW_FIELDS)] == v5.REVIEW_FIELDS
    assert "event_anchor_class" in v5.ALL_REVIEW_FIELDS
    assert "relevance" in v5.ALL_REVIEW_FIELDS
    assert "violation_screening" in v5.ALL_REVIEW_FIELDS
