"""Regression tests for the 29 December 2026 benchmark data-protection remediation.

They fail if protected content comes back into the tracked tree, if the public manifest stops
being a manifest, if the private store is bypassed, or if the calibration/holdout boundary stops
being enforced. The content checks need the restricted private store and skip without it; the
structural checks always run.
"""
import json
import subprocess
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import benchmark_private_20261229 as store
from app import assessment_c4_replay_20261229 as replay

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
MANIFESTS = {
    "BAWASLU_AI_TEST_SET_V5": BACKEND / "app" / "ai_test_set_v5_dataset.json",
    "BAWASLU_AI_TEST_SET_V4": BACKEND / "app" / "ai_test_set_v4_dataset.json",
}


def manifest(dataset_id):
    return json.loads(MANIFESTS[dataset_id].read_text(encoding="utf-8"))


def tracked_files():
    """Tracked paths, or None when git is not installed in this container."""
    try:
        out = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True)
    except FileNotFoundError:
        return None
    if out.returncode != 0:
        return None
    return [line for line in out.stdout.splitlines() if line.strip()]


# --- the public tree carries no protected content -------------------------------------------

@pytest.mark.parametrize("dataset_id", sorted(MANIFESTS))
def test_the_tracked_dataset_is_a_manifest_not_a_dataset(dataset_id):
    payload = manifest(dataset_id)
    assert payload["public_manifest_version"] == store.PUBLIC_MANIFEST_VERSION
    assert payload["private_store"]["store_version"] == store.STORE_VERSION
    assert payload["private_store"]["sha256"]
    assert payload["private_store"]["identifier_key_id"] == store.identifier_key_id()
    for test in payload["tests"]:
        assert set(test) <= {"public_id", "stratum", "group", "snapshot"}
        assert set(test["snapshot"]) <= {"content_digest", "length_bucket"}
        assert len(test["public_id"]) == 16
        assert len(test["snapshot"]["content_digest"]) == 32
        assert test["snapshot"]["length_bucket"]


@pytest.mark.parametrize("dataset_id", sorted(MANIFESTS))
def test_no_reference_proposals_or_labels_are_tracked(dataset_id):
    payload = manifest(dataset_id)
    assert "ground_truth" not in payload
    for test in payload["tests"]:
        assert set(test) <= {"public_id", "stratum", "group", "snapshot"}
        assert set(test["snapshot"]) <= {"content_digest", "length_bucket"}


@pytest.mark.parametrize("dataset_id", sorted(MANIFESTS))
def test_the_tree_publishes_no_join_key_back_to_the_real_dataset(dataset_id):
    payload = manifest(dataset_id)
    private = store.dataset(dataset_id)
    keys = {str(test["key"]) for test in private["tests"]}
    fingerprints = {str(test["snapshot"]["content_fingerprint"]) for test in private["tests"]}
    blob = json.dumps(payload)
    for key in keys:
        assert ('"%s"' % key) not in blob, key
    for fingerprint in fingerprints:
        assert fingerprint not in blob


PROTECTED_PATHS = ("backend/tests/fixtures/c4_real_provider_answers_20261229.json",
                   "backend/tests/fixtures/c4_real_text_candidate_fixtures_20261229.json",
                   "backend/tests/fixtures/c5_real_text_candidate_fixtures_20261229.json",
                   "backend/tests/fixtures/v5_079_c4_offline_answer_20261225.json",
                   "docs/review/ground_truth/V5-079_durable_ground_truth.json",
                   "docs/review/V5-079_developer_review.json")


def test_no_real_post_fixture_or_ground_truth_is_tracked():
    files = tracked_files()
    if files is None:  # no git in this container: the checkout itself is the evidence
        for path in PROTECTED_PATHS:
            assert not (REPO / path).exists(), path
        assert not (REPO / "docs" / "review").exists()
        return
    assert not [path for path in files if path.startswith("docs/review/")]
    assert not [path for path in files if "-real-v5-" in path]
    for path in PROTECTED_PATHS:
        assert path not in files, path


def test_the_privacy_check_script_passes_on_the_current_tree():
    script = BACKEND / "scripts" / "check_benchmark_privacy_20261229.py"
    out = subprocess.run(["python3", str(script)], capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


# --- membership survives the sanitisation ---------------------------------------------------

def test_the_tracked_tree_cannot_reproduce_the_holdout_membership():
    """The split orders a stratum by sha256(seed, stratum, key): publishing keys leaked it."""
    with pytest.raises(ValueError):
        v5.split(manifest("BAWASLU_AI_TEST_SET_V5"), 30, 0)
    recorded = store.membership()
    assert len(recorded["calibration"]) == 30 and len(recorded["holdout"]) == 120
    split = v5.split(store.load_dataset("BAWASLU_AI_TEST_SET_V5"), 30, 0)
    assert sorted(split["calibration"]) == sorted(recorded["calibration"])
    assert sorted(split["holdout"]) == sorted(recorded["holdout"])
    assert split["disjoint"] and split["preserved"]


# --- the private store is the only source of protected content ------------------------------

def test_the_store_hydrates_every_key_with_its_text_and_labels():
    full = store.load_dataset("BAWASLU_AI_TEST_SET_V5")
    assert len(full["tests"]) == 150
    for test in full["tests"]:
        assert test["snapshot"]["text_content"].strip()
        assert "proposed_expected" in test and "human_review" in test


def test_missing_store_raises_instead_of_falling_back(tmp_path):
    with pytest.raises(store.PrivateBenchmarkUnavailable):
        store.load_dataset("BAWASLU_AI_TEST_SET_V5", override=tmp_path)
    with pytest.raises(store.PrivateBenchmarkUnavailable):
        store.texts(override=tmp_path)
    with pytest.raises(FileNotFoundError):
        replay.dataset_texts(tmp_path / "nope.json")


def test_a_changed_private_dataset_is_refused(tmp_path):
    import shutil

    target = tmp_path / "datasets"
    target.mkdir()
    source = store.directory() / "datasets" / "ai_test_set_v5_dataset.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["tests"][0]["snapshot"]["text_content"] = "tampered"
    (target / "ai_test_set_v5_dataset.json").write_text(json.dumps(payload), encoding="utf-8")
    shutil.copy(store.directory() / "manifest.json", tmp_path / "manifest.json")
    with pytest.raises(store.PrivateBenchmarkIntegrityError):
        store.load_dataset("BAWASLU_AI_TEST_SET_V5", override=tmp_path)


def test_the_store_is_owner_only_and_outside_the_repository():
    root = store.directory()
    assert REPO.resolve() not in root.resolve().parents
    assert root.stat().st_mode & 0o077 == 0
    for path in root.rglob("*"):
        if path.is_file():
            assert path.stat().st_mode & 0o077 == 0, path


def test_the_store_verifies():
    assert store.verify() == []


# --- holdout posts never reach a development fixture ---------------------------------------

def test_every_committed_fixture_is_synthetic_or_calibration_only():
    holdout = set(store.membership()["holdout"])
    fixtures = (BACKEND / "tests" / "fixtures").glob("*.json")
    texts = store.texts()
    for path in fixtures:
        blob = path.read_text(encoding="utf-8")
        for key in holdout:
            text = " ".join(texts[key].split())[:60]
            assert text not in blob, "%s carries holdout post %s" % (path.name, key)


def test_the_c5_examples_are_synthetic():
    samples = REPO / "docs" / "architecture" / "samples"
    texts = store.texts()
    for path in samples.glob("c5-example-*.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        for text in texts.values():
            assert " ".join(text.split())[:60] not in record["source"]["text"], path.name


def test_the_demo_bundle_and_samples_carry_no_dataset_identifier():
    """A post key in a demo asset or a sample is a join key back to the real dataset."""
    import re

    pattern = re.compile(r"\bV[45]-\d{2,3}\b")
    targets = [REPO / "frontend/src/demo/currentSnapshot.js",
               REPO / "frontend/public/demo/smart-radar.html",
               REPO / "frontend/public/demo/watchlist.html",
               REPO / "frontend/public/demo/snapshot-bridge.js"]
    targets += sorted((REPO / "docs" / "architecture" / "samples").glob("*.json"))
    for path in targets:
        blob = path.read_text(encoding="utf-8", errors="ignore")
        assert not pattern.findall(blob), path.name


def test_the_store_verification_reports_a_complete_store():
    import importlib.util

    script = BACKEND / "scripts" / "verify_benchmark_store_20261229.py"
    spec = importlib.util.spec_from_file_location("verify_benchmark_store_script", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.verify()
    assert report["problems"] == []
    assert report["missing_categories"] == {}
    assert report["permission_problems"] == []
    assert report["ok"] is True


def test_the_demo_bundle_carries_no_holdout_post():
    texts = store.texts()
    holdout = set(store.membership()["holdout"])
    targets = [REPO / "frontend/src/demo/currentSnapshot.js",
               REPO / "frontend/public/demo/smart-radar.html",
               REPO / "frontend/public/demo/watchlist.html",
               REPO / "frontend/public/demo/snapshot-bridge.js"]
    for path in targets:
        blob = path.read_text(encoding="utf-8", errors="ignore")
        for key in holdout:
            needle = " ".join(texts[key].split())[:60]
            assert needle not in blob, "%s carries holdout post %s" % (path.name, key)
