"""V4 dataset and the extraction-completeness measurement. No provider call.

The V4 baseline is fifteen previously unused posts in three groups of five, frozen
against the C2 pair (COMPACT_3 / PROMPT_20261223_6). These tests pin the properties a
paid round depends on: the groups, the single-value expectations, the duplicate guard,
and the fact that the scorer version every historical score was recorded under is not
changed by the new measurement.
"""
import json

from app import ai_test_set_v1 as ts

V4 = "BAWASLU_AI_TEST_SET_V4"
PREVIOUS = ("BAWASLU_AI_TEST_SET_V1", "BAWASLU_AI_TEST_SET_V2", "BAWASLU_AI_TEST_SET_V3")


def _v4():
    return ts.load_dataset(V4)


def _payload():
    return {
        "assessment": {"relevance": {"relevance": "RELEVANT"}, "screening": {},
                       "possible_types": [], "context_review_types": [],
                       "screening_evidence": {"VS01": "Bawaslu Padang Pariaman"}},
        "context": {
            "locations": [
                {"mention": "Nagari Pauh Kambar", "quote": "TPS 02 Nagari Pauh Kambar",
                 "role": "INCIDENT", "province": "Sumatra Barat"},
                {"mention": "Bawaslu Padang Pariaman", "quote": "Bawaslu Padang Pariaman",
                 "role": "ORGANIZATION", "province": ""}],
            "activities": [
                {"mention": "Azwar Mardin", "quote": "Ketua Bawaslu Padang Pariaman,Azwar Mardin",
                 "activity_type": "PUBLIC_STATEMENT",
                 "activity_quote": "saran perbaikan"}],
            "incident_date": None,
            "event_anchor": {"value": "Pemungutan Suara Ulang", "quote": "Pemungutan Suara Ulang"},
            "summary_en": "", "rejected_unsupported": []}}


def test_v4_dataset_is_fifteen_posts_in_three_groups_of_five():
    dataset = _v4()
    assert dataset["dataset_id"] == V4
    assert dataset["version"] == 4
    assert len(dataset["tests"]) == 15
    assert [t["key"] for t in dataset["tests"]] == [f"V4-{i:02d}" for i in range(1, 16)]
    groups = {group["id"]: group["keys"] for group in dataset["groups"]}
    assert set(groups) == {"A", "B", "C"}
    assert all(len(keys) == 5 for keys in groups.values())
    assert sorted(sum(groups.values(), [])) == sorted(t["key"] for t in dataset["tests"])
    for test in dataset["tests"]:
        assert test["key"] in groups[test["group"]]
        assert test["coverage"] and test["uncertainty"] and test["rationale"]


def test_v4_keeps_the_frozen_contract_and_the_original_scorer():
    dataset = _v4()
    assert dataset["contract"] == "LAYER1_20261223_COMPACT_3"
    assert dataset["context"] == "PHASE1_CONTEXT_20261223_C2"
    assert dataset["prompt_version"] == "LAYER1_PROMPT_20261223_6"
    assert dataset["scorer"] == "AI_TEST_SET_SCORER_20261223_2"
    assert ts.SCORER_VERSION == "AI_TEST_SET_SCORER_20261223_2", "historical scores keep their version"
    assert dataset["safeguards"]["lifetime_call_limit"] == 60
    assert dataset["safeguards"]["paid_calls_planned"] == 15
    assert dataset["safeguards"]["retries"] == 0
    assert dataset["safeguards"]["automatic_runs"] is False
    assert dataset["safeguards"]["phase2"] == "disabled"


def test_v4_expectations_are_single_valued_and_still_unconfirmed():
    dataset = _v4()
    assert dataset["ground_truth_status"] == "AWAITING_DEVELOPER_CONFIRMATION"
    for test in dataset["tests"]:
        assert test["expected"] == {}
        assert test["confirmation_status"] == "PROPOSED"
        for dimension, values in test["proposed_expected"].items():
            assert dimension in ts.ALLOWED, (test["key"], dimension)
            assert values, (test["key"], dimension)
            assert set(values) <= set(ts.ALLOWED[dimension]), (test["key"], dimension, values)
            if dimension != "unknown":
                assert len(values) == 1, (test["key"], dimension, values)


def test_v4_does_not_reuse_a_previous_post_or_a_near_duplicate():
    dataset = _v4()
    previous_ids = set()
    for dataset_id in PREVIOUS:
        previous_ids |= {t["result_id"] for t in ts.load_dataset(dataset_id)["tests"]}
    assert not ({t["result_id"] for t in dataset["tests"]} & previous_ids)
    assert len({t["result_id"] for t in dataset["tests"]}) == 15
    for test in dataset["tests"]:
        assert test["max_similarity_to_v1_v2_v3"] < 0.45, test["key"]
        assert test["closest_previous_post"], test["key"]


def test_v4_extraction_expectations_quote_the_frozen_snapshot():
    for test in _v4()["tests"]:
        extraction = test["proposed_extraction"]
        assert extraction["actors"] is not None
        for excerpt in test["supporting_excerpts"] + extraction["evidence"]:
            assert excerpt in test["snapshot"]["text_content"], (test["key"], excerpt)


def test_extraction_counts_actors_places_dates_and_evidence():
    expected = {"actors": ["Azwar Mardin", "Bawaslu Padang Pariaman"],
                "locations": ["Nagari Pauh Kambar"],
                "dates": ["Pemungutan Suara Ulang"],
                "evidence": ["Bawaslu Padang Pariaman"]}
    view = ts._extraction(expected, _payload())
    assert view["actors"] == {"expected": 2, "found": ["Azwar Mardin", "Bawaslu Padang Pariaman"],
                              "missing": []}
    assert view["locations"]["found"] == ["Nagari Pauh Kambar"]
    assert view["dates"]["found"] == ["Pemungutan Suara Ulang"]
    assert view["evidence"]["found"] == ["Bawaslu Padang Pariaman"]


def test_an_organization_is_not_counted_as_geography():
    expected = {"actors": ["Bawaslu Padang Pariaman"], "locations": ["Bawaslu Padang Pariaman"],
                "dates": [], "evidence": []}
    view = ts._extraction(expected, _payload())
    assert view["actors"]["missing"] == [], "the organization is still an actor"
    assert view["locations"]["missing"] == ["Bawaslu Padang Pariaman"], "but never a place"


def test_report_measures_extraction_without_changing_the_scorer_version():
    comparison = {"test_key": "V4-01", "scenario": "", "result_id": 165,
                  "dimensions": [{"dimension": "relevance", "expected": ["RELEVANT"],
                                  "actual": "RELEVANT", "status": "MATCH"}],
                  "actual": {"unsupported_quotes": []}, "matched": 1, "mismatched": 0,
                  "correct": ["relevance"], "incorrect": [], "unsupported": [],
                  "should_be_unknown": []}
    expected = {"actors": ["Azwar Mardin"], "locations": ["Nagari Pauh Kambar"],
                "dates": ["Pemungutan Suara Ulang"], "evidence": ["Bawaslu Padang Pariaman"]}
    without_locations = _payload()
    without_locations["context"] = {**without_locations["context"], "locations": []}
    comparison["extraction"] = {"accepted": ts._extraction(expected, _payload()),
                                "raw": ts._extraction(expected, without_locations)}
    report = ts.build_report([comparison])
    quality = report["quality"]
    assert quality["scorer_version"] == "AI_TEST_SET_SCORER_20261223_2"
    assert quality["extraction"]["version"] == ts.EXTRACTION_VERSION
    assert quality["extraction"]["accepted"]["actors"]["completeness"] == 1.0
    assert quality["extraction"]["accepted"]["locations"]["completeness"] == 1.0
    assert quality["extraction"]["raw"]["locations"]["expected"] == 1
    assert quality["extraction"]["raw"]["locations"]["found"] == 0
    assert quality["extraction"]["raw"]["locations"]["missing"] == ["Nagari Pauh Kambar"]
    assert quality["extraction"]["per_post"][0]["test_key"] == "V4-01"


def test_a_round_without_extraction_expectations_has_no_extraction_block():
    comparison = {"test_key": "T01", "scenario": "", "result_id": 1,
                  "dimensions": [], "actual": {"unsupported_quotes": []},
                  "matched": 0, "mismatched": 0, "correct": [], "incorrect": [],
                  "unsupported": [], "should_be_unknown": []}
    assert "extraction" not in ts.build_report([comparison])["quality"]


def test_structured_output_rate_ignores_posts_that_were_never_attempted():
    results = [{"test_key": "A", "status": "OK", "attempts": 1},
               {"test_key": "B", "status": "FAILED", "attempts": 1, "error": "schema"},
               {"test_key": "C", "status": "NOT_RUN", "attempts": 0}]
    metrics = ts.build_report([], [], results)["metrics"]
    assert metrics["structured_output"] == {"valid": 1, "invalid": 2, "first_attempt": 1,
                                            "success_rate": 0.5}


def test_a_v4_group_fits_the_five_request_ceiling():
    assert ts.MAX_CALLS_PER_RUN == 5
    for group in _v4()["groups"]:
        assert len(group["keys"]) <= ts.MAX_CALLS_PER_RUN
    assert len(_v4()["groups"]) * ts.MAX_CALLS_PER_RUN == 15


def test_catalog_exposes_the_v4_groups_for_review():
    dataset = _v4()
    assert dataset["groups"][0]["title"] == "Relevance"
    assert json.dumps(dataset["groups"])  # plain JSON, stored with the dataset
