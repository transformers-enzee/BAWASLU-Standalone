"""Offline checks for the durable V5-079 ground truth. No provider, database or network IO.

The durable record is the preserved copy of one confirmed calibration post. It carries the post
text and its confirmed labels, so it lives in the restricted private benchmark store, outside
the repository. These tests read it through the store, prove it still describes the post it
claims, and prove a restore rebuilds exactly one frozen post without touching the 150-post
dataset or regenerating a label.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import benchmark_private_20261229 as benchmark

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
# The durable record's path inside the private store; it is never a served upload tree.
ARTIFACT = "review/ground_truth/V5-079_durable_ground_truth.json"
# The tracked dataset file is a public manifest, and restore() only needs its keys, its
# fingerprints and its specification version - never a post or a label.
DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
SCRIPT = BACKEND / "scripts" / "restore_v5_ground_truth.py"


def restore_module():
    spec = importlib.util.spec_from_file_location("restore_v5_ground_truth_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def artifact():
    """The durable record, from the private store. Raises the store's own controlled error."""
    return benchmark.artifact_json(ARTIFACT)


def dataset():
    """The hydrated dataset: restore() splits it, and a public manifest carries no keys."""
    return benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")


def fingerprint(labels):
    return hashlib.sha256(json.dumps(labels, sort_keys=True, ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def test_the_durable_record_keeps_every_confirmed_field():
    frozen = artifact()["frozen_record"]
    assert sorted(frozen["expected"]) == sorted(v5.ALL_REVIEW_FIELDS)
    assert frozen["ground_truth"]["status"] == "FROZEN"
    assert frozen["ground_truth"]["version"] == v5.GROUND_TRUTH_VERSION
    assert frozen["ground_truth"]["source"] == "SINGLE_DEVELOPER_CONFIRMATION"


def test_the_record_carries_its_attested_provenance():
    confirmed = artifact()["frozen_record"]["human_review"]["developer_confirmation"]
    assert confirmed["basis"] == "HUMAN_DEVELOPER"
    assert confirmed["reviewer"].strip()
    assert confirmed["at"].strip()
    assert fingerprint(confirmed["labels"]) == confirmed["labels_fingerprint"]


def test_the_confirmation_record_agrees_with_the_frozen_record():
    record = artifact()
    frozen = record["frozen_record"]["human_review"]["developer_confirmation"]
    confirmation = record["confirmation_record"]["human_review"]["developer_confirmation"]
    assert (confirmation["reviewer"], confirmation["at"], confirmation["labels_fingerprint"]) \
        == (frozen["reviewer"], frozen["at"], frozen["labels_fingerprint"])
    assert record["content_fingerprint"] == \
        record["frozen_record"]["snapshot"]["content_fingerprint"]


def test_restore_rebuilds_one_frozen_post_and_leaves_the_dataset_alone():
    base = dataset()
    before = json.dumps(base, sort_keys=True)
    restored, summary = restore_module().restore(artifact(), base)
    assert summary["frozen_posts"] == 1
    assert summary["posts"] == len(base["tests"]) == 150
    assert sorted(summary["fields"]) == sorted(v5.ALL_REVIEW_FIELDS)
    assert json.dumps(base, sort_keys=True) == before, "the input dataset was mutated"
    assert not [row for row in base["tests"] if row.get("expected")], \
        "the committed dataset still carries no expectation"


def test_restore_refuses_a_record_that_belongs_to_another_post():
    changed = artifact()
    changed["content_fingerprint"] = "0" * 64
    with pytest.raises(ValueError):
        restore_module().restore(changed, dataset())


def test_the_c4_request_carries_no_expected_labels():
    from app import assessment_layer1_c4_20261225 as c4_layer
    frozen = artifact()["frozen_record"]
    text = frozen["snapshot"]["text_content"]
    messages = c4_layer.build_messages(text)
    blob = json.dumps(messages, ensure_ascii=False)
    assert [row["role"] for row in messages] == ["system", "user"]
    assert messages[1]["content"].endswith("POST\n" + text)
    for marker in ("expected_labels", "scored_expectations", "ground_truth",
                   "HUMAN_DEVELOPER", "labels_fingerprint", "kabupaten_kota",
                   "incident_location", "registry_derived_province"):
        assert marker not in blob, "the C4 request carries the label %s" % marker
    reviewer = frozen["human_review"]["developer_confirmation"]["reviewer"]
    assert reviewer and reviewer not in blob


def test_the_durable_artifact_is_not_in_a_served_upload_tree(monkeypatch):
    """The record carries a post and its labels, so no public route may ever reach it."""
    assert "uploads" not in Path(ARTIFACT).parts
    # It is not tracked in the repository any more, only preserved in the private store.
    assert not (REPO / "docs" / ARTIFACT).exists()
    # It lives in the private store, which sits under an uploads tree the app refuses to serve.
    monkeypatch.delenv(benchmark.ENV_DIR, raising=False)
    store = benchmark.directory()
    assert store.parts[:3] == ("/", "data", "uploads")
    assert store.relative_to(Path("/data/uploads")).parts[0] == "history"
    source = (BACKEND / "app" / "main.py").read_text(encoding="utf-8")
    assert "PRIVATE_UPLOAD_TREES=('history','v5-review')" in source
