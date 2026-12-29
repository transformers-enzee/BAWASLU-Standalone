"""Offline checks for the prepared C4 canary. No provider, database or network IO.

The canary is prepared, not run: these tests read its plan, its refusals and its comparison,
and never authorise a request. Nothing here measures model accuracy.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import benchmark_private_20261229 as benchmark

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND / "scripts" / "c4_canary.py"
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The canary
# reads a post, so the dataset comes from the restricted private benchmark store and a
# checkout without it skips the module.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def canary():
    spec = importlib.util.spec_from_file_location("c4_canary_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def calibration_key():
    return v5.split(DATASET)["calibration"][0]


def holdout_key():
    return v5.split(DATASET)["holdout"][0]


def test_the_plan_reads_the_loaded_c4_identifiers_and_the_30_120_split():
    module = canary()
    plan = module._prepare(None, DATASET)["plan"]
    assert plan["identifier_drift"] == {}
    assert plan["preflight_problems"] == []
    assert plan["strict_schema_problems"] == []
    assert plan["contract"] == "LAYER1_20261225_COMPACT_5"
    assert plan["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert plan["context_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert plan["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    assert plan["max_provider_requests"] == 1
    assert plan["retries"] is False and plan["fallback"] is False
    assert plan["phase2_enabled"] is False
    assert plan["calibration_size"] == 30 and plan["holdout_size"] == 120
    assert plan["split_preserved"] is True


def test_a_holdout_post_is_refused_before_anything_else():
    module = canary()
    prepared = module._prepare(holdout_key(), DATASET)
    assert prepared["plan"]["refusal"] == "HOLDOUT_POST"
    assert prepared["case"] is None


def test_the_committed_dataset_has_no_frozen_ground_truth_yet():
    module = canary()
    prepared = module._prepare(calibration_key(), DATASET)
    assert prepared["ground_truth"]["frozen"] is False
    assert prepared["expected"] == {}
    assert prepared["text"].strip()


def test_a_frozen_calibration_post_opens_the_plan_but_still_needs_authorisation():
    module = canary()
    document = copy.deepcopy(DATASET)
    key = calibration_key()
    labels = {"provinces": ["13"], "geographic_roles": {"Kota": "AFFECTED_LOCATION"},
              "unknown_outcome": False}
    for test in document["tests"]:
        if test["key"] == key:
            test["human_review"] = v5.record_review(
                v5.record_review(test, "A", "reviewer-one", labels, basis="HUMAN_INDEPENDENT"),
                "B", "reviewer-two", labels, basis="HUMAN_INDEPENDENT")
    # A partial freeze is not enough to make the whole dataset runnable, but the canary only
    # needs this post's ground truth to be frozen.
    document["ground_truth"] = {"status": "FROZEN", "version": "TEST_ONLY",
                                "frozen_at": "2026-12-25T00:00:00+00:00",
                                "calibration": v5.split(document)["calibration"]}
    document["tests"] = [dict(test, expected=({"provinces": ["13"],
                                               "geographic_roles": {"Kota": "AFFECTED_LOCATION"},
                                               "unknown_outcome": False}
                                              if test["key"] == key else test["expected"]))
                         for test in document["tests"]]
    prepared = module._prepare(key, document)
    assert prepared["ground_truth"]["frozen"] is True
    assert sorted(prepared["expected"]) == ["geographic_roles", "provinces", "unknown_outcome"]


def test_the_script_sends_nothing_without_an_authorised_request(capsys):
    module = canary()
    assert module.main([]) == 2
    status = json.loads(capsys.readouterr().out)["status"]
    assert status in ("NO_POST_SELECTED", "BLOCKED_GROUND_TRUTH_NOT_CONFIRMED")
    assert module.main(["--key", calibration_key()]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == (
        "BLOCKED_GROUND_TRUTH_NOT_CONFIRMED")


def test_the_comparison_reports_matches_mismatches_and_missing_labels():
    module = canary()
    actual = {"provinces": ["13"], "roles": {"Kota": "AFFECTED_LOCATION"},
              "anchor_class": "PROPOSED_ELECTORAL_ACTION", "unknown": False}
    checks = {row["field"]: row for row in module._compare(
        {"provinces": ["13"], "geographic_roles": {"Kota": "AFFECTED_LOCATION"}}, actual)}
    assert checks["provinces"]["status"] == "MATCH"
    assert checks["geographic_roles"]["status"] == "MATCH"
    assert checks["event_anchor_class"]["status"] == "NO_GROUND_TRUTH"
    mismatched = {row["field"]: row for row in module._compare(
        {"provinces": ["14"]}, actual)}
    assert mismatched["provinces"]["status"] == "MISMATCH"
    assert mismatched["provinces"]["actual"] == ["13"]
