"""Offline checks for V5 evaluation preparation. No provider, database or network IO.

The dataset built here is a tooling fixture for the sampler and the validator. It is not
real collected posts and it is not evidence of model accuracy.
"""
import pytest

from app import ai_test_set_geography_20261225 as metrics
from app import ai_test_set_v5_20261225 as v5


def pool_post(key, stratum, fingerprint):
    return {"key": key, "stratum": stratum,
            "snapshot": {"text_content": "pos %s" % key,
                         "canonical_url": "https://example.test/%s" % key,
                         "content_fingerprint": fingerprint}}


def test_the_spec_defines_the_strata_and_the_150_target():
    spec = v5.load_spec()
    assert spec["dataset_id"] == "BAWASLU_AI_TEST_SET_V5"
    assert spec["status"] == "SPECIFICATION_ONLY_NOT_POPULATED"
    assert spec["target_size"] == 150
    assert sum(row["target_posts"] for row in spec["strata"]) == 150
    assert set(v5.strata(spec)) == {"PROVINCE_NAMED", "REGENCY_NAMED",
                                    "SUBDISTRICT_OR_VILLAGE_ONLY", "MULTI_PROVINCE",
                                    "NO_IDENTIFIABLE_GEOGRAPHY", "ROLE_AMBIGUOUS"}


def test_an_empty_specification_is_refused_as_a_dataset():
    problems = v5.validate_dataset(v5.load_spec())
    assert any(row["problem"].startswith("no posts") for row in problems)


def test_stratified_sampling_is_deterministic_and_keeps_source_evidence():
    pool = [pool_post("p%d" % i, "PROVINCE_NAMED" if i % 2 else "REGENCY_NAMED", "fp%d" % i)
            for i in range(20)]
    first = v5.stratified_sample(pool, {"PROVINCE_NAMED": 4, "REGENCY_NAMED": 4}, seed=7)
    second = v5.stratified_sample(pool, {"PROVINCE_NAMED": 4, "REGENCY_NAMED": 4}, seed=7)
    assert [t["key"] for t in first["tests"]] == [t["key"] for t in second["tests"]]
    assert first["complete"] is True and len(first["tests"]) == 8
    # The chosen rows are the pool's own objects: source evidence is not rebuilt or lost.
    assert all(any(t is p for p in pool) for t in first["tests"])


def test_sampling_excludes_seen_fingerprints_and_reports_a_shortage():
    pool = [pool_post("p%d" % i, "MULTI_PROVINCE", "fp%d" % i) for i in range(3)]
    out = v5.stratified_sample(pool, {"MULTI_PROVINCE": 5}, exclude_fingerprints={"fp0"})
    assert {t["key"] for t in out["tests"]} == {"p1", "p2"}
    assert out["shortages"]["MULTI_PROVINCE"] == {"wanted": 5, "available": 2}
    assert out["complete"] is False


def test_a_disagreement_is_recorded_beside_the_agent_value():
    test = {"key": "x", "human_review": {"status": "PENDING", "reviewer": "r1"}}
    updated = v5.record_disagreement(test, "r1", "role", "AFFECTED_LOCATION",
                                     "INCIDENT_LOCATION", "text reads as an incident")
    assert updated["human_review"]["status"] == "DISAGREEMENT"
    assert updated["human_review"]["disagreements"][0]["agent_value"] == "AFFECTED_LOCATION"
    assert updated["human_review"]["disagreements"][0]["reviewer_value"] == "INCIDENT_LOCATION"
    # Append only: the original is not mutated.
    assert test["human_review"]["status"] == "PENDING"


def _populated():
    spec = v5.load_spec()
    tests = []
    for index, stratum in enumerate(v5.strata(spec)):
        tests.append({"key": "V5-%02d" % index, "stratum": stratum,
                      "snapshot": {"text_content": "pos", "canonical_url": "https://e.test/x",
                                   "content_fingerprint": "fp-%s" % stratum},
                      "expected": {},
                      "proposed_expected": {"geography": {"provinces": ["13"], "unknown": False}},
                      "human_review": {"status": "PENDING", "reviewer": "human-1"}})
    return {"dataset_id": "BAWASLU_AI_TEST_SET_V5", "tests": tests}


def test_a_fully_evidenced_dataset_validates_and_summarises():
    dataset = _populated()
    assert v5.validate_dataset(dataset) == []
    summary = v5.summary(dataset)
    assert summary["posts"] == len(v5.strata())
    assert summary["review_status"]["PENDING"] == len(v5.strata())
    assert summary["disagreements"] == 0


def test_a_post_without_source_evidence_or_review_is_refused():
    dataset = _populated()
    dataset["tests"][0]["snapshot"]["content_fingerprint"] = ""
    dataset["tests"][1]["human_review"] = {}
    problems = v5.validate_dataset(dataset)
    paths = {row["path"] for row in problems}
    assert "tests[0]" in paths and "tests[1]" in paths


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
