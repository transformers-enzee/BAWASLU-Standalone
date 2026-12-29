"""Offline tests of the private V6 preparation workflow, on synthetic fixtures only.

No V6 pool has been collected or inspected: every post here is authored for the test, the store
is a temporary directory, and no provider request is made. What the tests prove is the
infrastructure - deterministic split, private-from-the-first-write storage, keyed public
projection, blank review package, and coverage accounting - never model accuracy.
"""
import json
import os
import stat
from pathlib import Path

import pytest

from app import benchmark_private_20261229 as store
from app import benchmark_v6_prep_20261229 as v6

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FIXTURE = json.loads((BACKEND / "tests" / "fixtures" /
                      "v6_prep_synthetic_pool_20261229.json").read_text(encoding="utf-8"))
POOL = FIXTURE["pool"]


@pytest.fixture()
def directory(tmp_path):
    target = tmp_path / "store"
    target.mkdir()
    assert store.new_identifier_key(override=str(target)) is True
    return str(target)


def prepared(directory, calibration=6, holdout=3, seed=0):
    return v6.prepare(POOL, calibration=calibration, holdout=holdout, seed=seed,
                      directory=directory)


def test_the_fixture_is_synthetic_and_makes_no_request():
    assert FIXTURE["provenance"]["kind"] == "SYNTHETIC_AUTHORED_FOR_TEST"
    assert FIXTURE["provenance"]["provider_requests_made"] == 0
    assert FIXTURE["provenance"]["real_posts_used"] == 0
    assert FIXTURE["provenance"]["holdout_posts_used"] == 0


def test_preparation_is_deterministic_and_the_split_is_disjoint(directory):
    first = prepared(directory)
    second = prepared(directory)
    assert [row["key"] for row in first["tests"]] == [row["key"] for row in second["tests"]]
    assert first["calibration"] == second["calibration"]
    assert not set(first["calibration"]) & set(first["holdout"])
    assert len(first["calibration"]) == 6 and len(first["holdout"]) == 3
    assert {row["split"] for row in first["tests"]} == {"CALIBRATION", "HOLDOUT"}


def test_a_different_seed_orders_the_pool_differently(directory):
    base = prepared(directory, seed=0)
    other = prepared(directory, seed=11)
    assert ([row["content_fingerprint"] for row in base["tests"]]
            != [row["content_fingerprint"] for row in other["tests"]])


def test_a_duplicate_post_is_refused(directory):
    with pytest.raises(ValueError):
        v6.prepare([POOL[0], dict(POOL[0])], calibration=1, directory=directory)


def test_a_split_larger_than_the_pool_is_refused(directory):
    with pytest.raises(ValueError):
        v6.prepare(POOL, calibration=9, holdout=9, directory=directory)


def test_every_post_carries_a_keyed_identifier_and_a_fingerprint(directory):
    dataset = prepared(directory)
    for row in dataset["tests"]:
        assert len(row["public_id"]) == 16 and int(row["public_id"], 16) >= 0
        assert len(row["content_fingerprint"]) == 64
    assert len({row["public_id"] for row in dataset["tests"]}) == len(dataset["tests"])


def test_coverage_plan_is_met_by_the_synthetic_pool(directory):
    report = v6.coverage_report(prepared(directory))
    assert report["ok"] is True
    assert report["dimensions"]["LANGUAGES"]["actual"] == 2
    assert report["dimensions"]["PLATFORMS"]["actual"] >= 2
    assert report["dimensions"]["NO_VIOLATION"]["actual"] >= 1


def test_a_missing_case_class_is_reported_as_a_gap(directory):
    pool = [dict(row, ambiguous=False) for row in POOL
            if row["case_class"] != "AMBIGUOUS_ALLEGATION"]
    dataset = v6.prepare(pool, calibration=4, holdout=2, directory=directory)
    report = v6.coverage_report(dataset)
    assert report["ok"] is False
    assert report["dimensions"]["AMBIGUOUS_ALLEGATION"] == {
        "required": 1, "actual": 0, "ok": False}


def test_a_category_outside_r03_is_refused(directory):
    dataset = prepared(directory)
    dataset["tests"][0]["violation_types"] = ["X01"]
    with pytest.raises(ValueError):
        v6.validate_dataset(dataset)


def test_writing_into_the_repository_is_refused(directory):
    dataset = prepared(directory)
    with pytest.raises(SystemExit):
        v6.write_private(dataset, directory=str(ROOT))


def test_the_private_store_write_is_owner_only_and_round_trips(directory):
    dataset = prepared(directory)
    written = v6.write_private(dataset, directory=directory)
    for path in (written["dataset"], written["membership"]):
        mode = stat.S_IMODE(os.stat(path).st_mode)
        assert mode == 0o600, path
    assert Path(written["dataset"]).parent.name == "datasets"
    reloaded = v6.load_private(directory=directory)
    assert reloaded["calibration"] == dataset["calibration"]
    assert [row["text"] for row in reloaded["tests"]] == [row["text"] for row in dataset["tests"]]


def test_a_store_without_a_v6_dataset_says_so(directory):
    with pytest.raises(store.PrivateBenchmarkUnavailable):
        v6.load_private(directory=directory)


def test_the_public_manifest_carries_no_content_labels_or_join_keys(directory):
    dataset = prepared(directory)
    manifest = v6.public_manifest(dataset)
    payload = json.dumps(manifest)
    for row in dataset["tests"]:
        assert row["text"] not in payload
        assert row["content_fingerprint"] not in payload
        assert row["public_id"] in payload
    for row in manifest["tests"]:
        assert set(row["snapshot"]) == {"content_digest", "length_bucket"}
        assert len(row["snapshot"]["content_digest"]) == 32
    assert "violation_types" not in payload and "candidate_refs" not in payload
    assert manifest["split"]["calibration"] == dataset["calibration"]
    assert manifest["split"]["holdout"] == dataset["holdout"]


def test_the_reference_package_is_blank_and_pending(directory):
    dataset = prepared(directory)
    package = v6.reference_package(dataset)
    assert package["status"] == v6.PENDING
    assert [case["key"] for case in package["cases"]] == dataset["calibration"]
    for case in package["cases"]:
        assert set(case["confirmation"]) == set(v6.REVIEW_FIELDS)
        assert all(value is None for value in case["confirmation"].values())
        assert case["reviewer"] is None and case["confirmed_at"] is None
        assert case["status"] == v6.PENDING


def test_the_first_batch_is_small_diverse_and_calibration_only(directory):
    dataset = prepared(directory)
    batch = v6.calibration_batch(dataset, size=5)
    assert batch["size"] == 5
    assert set(batch["keys"]) <= set(dataset["calibration"])
    assert len(set(batch["case_classes"])) == 5
    assert v6.calibration_batch(dataset, size=5)["keys"] == batch["keys"]


def test_a_holdout_post_cannot_enter_the_batch(directory):
    dataset = prepared(directory)
    batch = v6.calibration_batch(dataset, size=len(dataset["calibration"]))
    assert not set(batch["keys"]) & set(dataset["holdout"])
