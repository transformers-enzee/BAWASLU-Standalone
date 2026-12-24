"""Offline checks for V5 evaluation preparation. No provider, database or network IO.

The dataset built here is a tooling fixture for the sampler, the two-reviewer workflow and
the validators. It is not real collected posts and it is not evidence of model accuracy.
"""
import pytest

from app import ai_test_set_geography_20261225 as metrics
from app import ai_test_set_v5_20261225 as v5

STRATA = ("PROVINCE_EXPLICIT", "REGENCY_RESOLUTION", "MULTI_OR_AMBIGUOUS",
          "ROLE_COVERAGE", "NO_GEOGRAPHY_OR_OUT_OF_SCOPE")


def pool_post(key, stratum, fingerprint):
    return {"key": key, "stratum": stratum,
            "snapshot": {"text_content": "pos %s" % key,
                         "canonical_url": "https://example.test/%s" % key,
                         "content_fingerprint": fingerprint}}


def test_the_spec_defines_the_five_strata_and_the_150_target():
    spec = v5.load_spec()
    assert spec["dataset_id"] == "BAWASLU_AI_TEST_SET_V5"
    assert spec["status"] == "PROPOSED_AWAITING_DEVELOPER_CONFIRMATION"
    assert spec["target_size"] == 150
    assert sum(row["target_posts"] for row in spec["strata"]) == 150
    assert set(v5.strata(spec)) == set(STRATA)
    # The two-reviewer rule is part of the specification, not only of the module.
    assert "Two independent human reviewers" in spec["review_rule"]


def test_an_empty_specification_is_refused_as_a_dataset():
    problems = v5.validate_dataset(v5.load_spec())
    assert any(row["problem"].startswith("no posts") for row in problems)


def test_stratified_sampling_is_deterministic_and_keeps_source_evidence():
    pool = [pool_post("p%d" % i, "PROVINCE_EXPLICIT" if i % 2 else "REGENCY_RESOLUTION",
                      "fp%d" % i) for i in range(20)]
    per = {"PROVINCE_EXPLICIT": 4, "REGENCY_RESOLUTION": 4}
    first = v5.stratified_sample(pool, per, seed=7)
    second = v5.stratified_sample(pool, per, seed=7)
    assert [t["key"] for t in first["tests"]] == [t["key"] for t in second["tests"]]
    assert first["complete"] is True and len(first["tests"]) == 8
    # The chosen rows are the pool's own objects: source evidence is not rebuilt or lost.
    assert all(any(t is p for p in pool) for t in first["tests"])


def test_sampling_excludes_seen_fingerprints_and_reports_a_shortage():
    pool = [pool_post("p%d" % i, "MULTI_OR_AMBIGUOUS", "fp%d" % i) for i in range(3)]
    out = v5.stratified_sample(pool, {"MULTI_OR_AMBIGUOUS": 5}, exclude_fingerprints={"fp0"})
    assert {t["key"] for t in out["tests"]} == {"p1", "p2"}
    assert out["shortages"]["MULTI_OR_AMBIGUOUS"] == {"wanted": 5, "available": 2}
    assert out["complete"] is False


def _post(key="x", stratum="PROVINCE_EXPLICIT"):
    return {"key": key, "stratum": stratum,
            "snapshot": {"text_content": "pos", "canonical_url": "https://e.test/x",
                         "content_fingerprint": "fp-%s" % key},
            "expected": {},
            "proposed_expected": {"geography": {"provinces": ["13"], "unknown": False}},
            "human_review": v5.blank_review()}


def test_a_blank_review_has_two_independent_empty_slots():
    review = v5.blank_review()
    assert [row["slot"] for row in review["reviewers"]] == ["A", "B"]
    assert all(row["reviewer"] == "" and row["labels"] == {} for row in review["reviewers"])
    assert review["status"] == "PENDING" and review["disagreements"] == []


def test_one_review_leaves_the_post_pending_until_the_second_arrives():
    once = v5.record_review(_post(), "A", "reviewer-one", {"provinces": ["13"]})
    assert once["human_review"]["status"] == "PENDING"
    assert v5.review_problems({"tests": [once]})[0]["problem"] == "awaiting reviewer B"


def test_two_agreeing_reviewers_settle_the_post():
    test = v5.record_review(_post(), "A", "reviewer-one", {"provinces": ["13"]})
    test = v5.record_review(test, "B", "reviewer-two", {"provinces": ["13"]})
    assert test["human_review"]["status"] == "AGREED"
    assert test["human_review"]["disagreements"] == []
    assert v5.review_problems({"tests": [test]}) == []


def test_different_labels_are_kept_as_a_disagreement_with_both_values():
    test = v5.record_review(_post(), "A", "reviewer-one", {"provinces": ["13"]})
    test = v5.record_review(test, "B", "reviewer-two", {"provinces": ["13", "14"]})
    review = test["human_review"]
    assert review["status"] == "DISAGREEMENT"
    row = review["disagreements"][0]
    assert row["field"] == "provinces"
    assert row["reviewer_a_value"] == ["13"] and row["reviewer_b_value"] == ["13", "14"]
    assert row["agent_value"] == ["13"]      # the agent proposal stays visible beside both
    assert v5.review_problems({"tests": [test]})[0]["problem"] == "open disagreement on provinces"


def test_the_same_person_cannot_fill_both_slots():
    test = v5.record_review(_post(), "A", "reviewer-one", {"provinces": ["13"]})
    with pytest.raises(ValueError):
        v5.record_review(test, "B", "Reviewer-One", {"provinces": ["13"]})


def test_an_adjudication_closes_the_gate_without_rewriting_the_disagreement():
    test = v5.record_review(_post(), "A", "reviewer-one", {"provinces": ["13"]})
    test = v5.record_review(test, "B", "reviewer-two", {"provinces": []})
    settled = v5.record_adjudication(test, "provinces", ["13"], "lead-reviewer", "source names it")
    assert settled["human_review"]["disagreements"][0]["reviewer_b_value"] == []
    assert settled["human_review"]["adjudications"][0]["resolved_value"] == ["13"]
    assert v5.review_problems({"tests": [settled]}) == []
    # Append only: the record passed in is untouched.
    assert test["human_review"]["adjudications"] == []


def test_a_manual_disagreement_keeps_the_agent_value():
    updated = v5.record_disagreement(_post(), "role", "AFFECTED_LOCATION",
                                     "INCIDENT_LOCATION", "AFFECTED_LOCATION",
                                     "text reads as an incident")
    assert updated["human_review"]["status"] == "DISAGREEMENT"
    row = updated["human_review"]["disagreements"][0]
    assert row["agent_value"] == "AFFECTED_LOCATION"
    assert row["reviewer_a_value"] == "AFFECTED_LOCATION"
    assert row["reviewer_b_value"] == "INCIDENT_LOCATION"


def _populated():
    tests = []
    for index, stratum in enumerate(STRATA):
        row = _post("V5-%03d" % index, stratum)
        row["snapshot"]["content_fingerprint"] = "fp-%s" % stratum
        tests.append(row)
    return {"dataset_id": "BAWASLU_AI_TEST_SET_V5", "tests": tests}


def test_a_fully_evidenced_dataset_validates_and_summarises():
    dataset = _populated()
    assert v5.validate_dataset(dataset) == []
    summary = v5.summary(dataset)
    assert summary["posts"] == len(STRATA)
    assert summary["review_status"]["PENDING"] == len(STRATA)
    assert summary["reviewers_recorded"] == {"A": 0, "B": 0}
    assert summary["disagreements"] == 0
    # Prepared is not reviewed: the gate refuses a run on an unreviewed set.
    assert v5.ready_to_run(dataset)["ready"] is False


def test_a_post_without_source_evidence_or_review_is_refused():
    dataset = _populated()
    dataset["tests"][0]["snapshot"]["content_fingerprint"] = ""
    dataset["tests"][1]["human_review"] = {}
    problems = v5.validate_dataset(dataset)
    paths = {row["path"] for row in problems}
    assert "tests[0]" in paths and "tests[1]" in paths


def test_a_confirmed_expectation_is_refused_before_both_reviewers_agree():
    dataset = _populated()
    dataset["tests"][0]["expected"] = {"provinces": ["13"]}
    problems = v5.validate_dataset(dataset)
    assert any(row["problem"].startswith("expected must stay empty") for row in problems)


def test_province_coverage_excludes_a_post_with_no_identifiable_geography():
    with_province = metrics.measure({"provinces": ["13"]},
                                    {"provinces": [{"province_code": "13"}], "locations": []})
    no_geography = metrics.measure({"provinces": [], "unknown": True},
                                   {"provinces": [], "locations": []})
    totals = metrics.aggregate([with_province, no_geography])
    coverage = totals["coverage"]
    assert coverage["posts"] == 2
    assert coverage["province_identifiable"] == 1
    assert coverage["province_identified"] == 1
    assert coverage["identification_rate"] == 1.0
    assert coverage["unknown_expected"] == 1 and coverage["unknown_correct"] == 1
    # The no-geography post is not a province-extraction failure.
    assert totals["provinces"]["false_negative"] == 0
    assert totals["provinces"]["precision"] == 1.0
