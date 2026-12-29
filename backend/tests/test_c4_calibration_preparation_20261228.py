"""C4 independent-calibration preparation: baseline, selection and diagnostic readiness.

Nothing here sends a provider request, reads the holdout or scores a model. The tests read the
assembled request the provider would receive, the six-post selection against the committed
split, the proposed-reference validator, and the restricted diagnostic store written with a
synthetic answer.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import assessment_diagnostics_20261223 as diagnostics
from app import assessment_layer1_c4_20261225 as layer
from app import benchmark_private_20261229 as benchmark
from app import c4_calibration_20261228 as calibration

BACKEND = Path(__file__).resolve().parents[1]
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The leakage and
# selection checks read a post, and the frozen V5-079 record left the repository, so both come
# from the restricted private benchmark store. Without it the module skips: there is no public
# copy of a post or a label to fall back to.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
    V5_079 = benchmark.artifact_json("review/ground_truth/V5-079_durable_ground_truth.json")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)

# A synthetic post and a complete proposed reference for the validator only. It is never a
# calibration label: no dataset key, no snapshot and no ground truth.
POST = "Bawaslu Kabupaten Semarang menggelar rapat di kantor, Selasa (3/11/2026)."
LABELS = {
    "relevance": "RELEVANT",
    "violation_screening": "NONE",
    "event_anchor_class": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
    "event_anchor_value": "NONE",
    "explicit_geographic_mentions": ["Kabupaten Semarang"],
    "registry_derived_province": {
        "Kabupaten Semarang": {"province_code": "33", "basis": "REGISTRY_DERIVED"}},
    "kabupaten_kota": {"Kabupaten Semarang": "Kabupaten Semarang"},
    "geographic_roles": {"Kabupaten Semarang": "INSTITUTIONAL_JURISDICTION"},
    "incident_vs_affected_geography": {"incident": [], "affected": [], "named_only": [],
                                       "institutional": ["Kabupaten Semarang"]},
    "dates": [{"value": "Selasa (3/11/2026)", "kind": "HEARING_DATE"}],
    "unknown_outcome": {"provinces": [], "fields": ["activity_purpose"]},
    "unresolved_ambiguity": "A synthetic post used only to exercise the validator.",
}
EVIDENCE = {
    "relevance": ["rapat"],
    "violation_screening": ["rapat"],
    "event_anchor_class": ["rapat"],
    "explicit_geographic_mentions": ["Kabupaten Semarang"],
    "registry_derived_province": ["Kabupaten Semarang"],
    "kabupaten_kota": ["Kabupaten Semarang"],
    "geographic_roles": [POST],
    "incident_vs_affected_geography": [POST],
    "dates": ["Selasa (3/11/2026)"],
}


def _labels(**changes):
    labels = json.loads(json.dumps(LABELS))
    labels.update(changes)
    return labels


# --- the frozen baseline -------------------------------------------------------------------

def test_the_frozen_baseline_still_matches_the_live_c4_objects():
    record = calibration.baseline(commit="test")
    assert record["identifier_drift"] == {}
    assert record["preflight_problems"] == []
    assert record["identifiers"] == calibration.EXPECTED
    assert record["schema_mode"] in ("JSON_OBJECT", "STRICT_JSON_SCHEMA")
    assert record["provider"]["model_env"] == "OPENAI_MODEL"
    assert "OPENAI_API_KEY" not in json.dumps(record)


def test_the_baseline_pins_the_completed_milestone_versions():
    assert calibration.EXPECTED["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert calibration.EXPECTED["anchor_checks"] == "C4_ANCHOR_CHECKS_20261228_4"
    assert calibration.EXPECTED["date_checks"] == "C4_DATE_CHECKS_20261228_2"
    assert calibration.EXPECTED["geo_checks"] == "C4_GEO_CHECKS_20261228_3"
    assert calibration.EXPECTED["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"


def test_the_geo_note_sits_once_in_the_user_message_and_never_in_the_system_prompt():
    placement = calibration.prompt_placement()
    assert calibration.prompt_problems(placement) == []
    assert placement["roles"] == ["system", "user"]
    assert placement["notes"]["geo"] == {"in_system": 0, "in_user": 1,
                                         "first_line_in_system": 0, "first_line_in_user": 1}
    assert placement["geo_occurrences"] == 1
    assert placement["geo_after_criteria"] and placement["geo_before_schema"]
    assert placement["geo_before_post"]


def test_no_c4_instruction_block_is_duplicated_across_the_request():
    placement = calibration.prompt_placement()
    for name, row in placement["notes"].items():
        assert row["in_user"] == 1, name
        assert row["in_system"] == 0, name


def test_the_assembled_request_carries_no_reference_label():
    assert calibration.leakage_problems(DATASET) == []


def test_the_holdout_is_never_selected():
    plan = v5.split(DATASET)
    keys = [row["key"] for row in calibration.SELECTION]
    assert len(keys) == 6 and len(set(keys)) == 6
    assert set(keys) <= set(plan["calibration"])
    assert not set(keys) & set(plan["holdout"])
    assert "V5-079" not in keys
    assert calibration.selection_problems(DATASET) == []


def test_every_coverage_axis_is_claimed_by_a_selected_post():
    claimed = {axis for row in calibration.SELECTION for axis in row["axes"]}
    assert claimed == set(calibration.COVERAGE_AXES)
    assert all(row["reason"].strip() for row in calibration.SELECTION)


def test_the_frozen_v5_079_reference_is_untouched():
    record = V5_079
    assert record["post_key"] == "V5-079"
    assert record["content_fingerprint"] == (
        "1adcf378c1bb338605d21d6b797f2e7dd048bf0169fbb5960d26fe4ec1d00595")
    assert (record["frozen_record"]["ground_truth"] or {})["status"] == "FROZEN"


# --- the proposed-reference validator -------------------------------------------------------

def test_a_complete_proposal_grounded_in_its_post_is_accepted():
    assert calibration._post_problems(POST, LABELS, EVIDENCE) == []


def test_an_excerpt_the_post_does_not_contain_is_refused():
    evidence = dict(EVIDENCE, relevance=["dugaan pelanggaran"])
    problems = calibration._post_problems(POST, LABELS, evidence)
    assert any(row["field"] == "evidence.relevance" for row in problems)


def test_a_date_the_post_does_not_state_is_refused():
    labels = _labels(dates=[{"value": "Rabu, 20 Maret 2024", "kind": "EVENT_DATE"}])
    problems = calibration._post_problems(POST, labels, EVIDENCE)
    assert any(row["field"] == "dates" for row in problems)


def test_an_unknown_geographic_role_is_refused():
    labels = _labels(geographic_roles={"Kabupaten Semarang": "NEARBY_PLACE"})
    problems = calibration._post_problems(POST, labels, EVIDENCE)
    assert any(row["field"] == "geographic_roles" for row in problems)


def test_a_province_the_post_does_not_support_is_refused():
    labels = _labels(registry_derived_province={
        "Kabupaten Semarang": {"province_code": "31", "basis": "REGISTRY_DERIVED"}})
    problems = calibration._post_problems(POST, labels, EVIDENCE)
    assert any(row["field"] == "registry_derived_province" for row in problems)


def test_an_anchor_value_that_is_not_in_the_post_is_refused():
    labels = _labels(event_anchor_class="REPORTED_ALLEGED_CONDUCT",
                     event_anchor_value="dugaan pelanggaran Pilkada")
    problems = calibration._post_problems(POST, labels, EVIDENCE)
    assert any(row["field"] == "event_anchor_value" for row in problems)


def test_a_missing_review_field_is_refused():
    labels = json.loads(json.dumps(LABELS))
    labels.pop("unresolved_ambiguity")
    problems = calibration._post_problems(POST, labels, EVIDENCE)
    assert any(row["field"] == "unresolved_ambiguity" for row in problems)


def test_a_label_without_a_supporting_excerpt_is_refused():
    evidence = json.loads(json.dumps(EVIDENCE))
    evidence.pop("geographic_roles")
    problems = calibration._post_problems(POST, LABELS, evidence)
    assert any(row["field"] == "geographic_roles" for row in problems)


def test_a_package_that_claims_to_be_ground_truth_is_refused():
    package = {"status": "FROZEN", "frozen": True, "not_ground_truth": False, "posts": []}
    problems = calibration.proposal_problems(package, DATASET)
    assert {row["field"] for row in problems} >= {"status", "provenance"}


def test_a_holdout_post_in_a_package_is_refused():
    holdout = v5.split(DATASET)["holdout"][0]
    package = {"status": "PROPOSED", "frozen": False, "not_ground_truth": True,
               "posts": [{"key": holdout, "reference_status": "PROPOSED"}]}
    problems = calibration.proposal_problems(package, DATASET)
    assert any(row["problem"] == "a holdout post" for row in problems)


def test_a_package_must_carry_exactly_the_six_selected_posts():
    package = {"status": "PROPOSED", "frozen": False, "not_ground_truth": True,
               "posts": [{"key": calibration.SELECTION[0]["key"],
                          "reference_status": "PROPOSED"}]}
    problems = calibration.proposal_problems(package, DATASET)
    assert any(row["field"] == "posts" for row in problems)


# --- diagnostic readiness, offline ---------------------------------------------------------

class _Sender:
    """A synthetic provider response. No network, no key, no model."""

    last_status = 200
    last_schema_mode = "STRICT_JSON_SCHEMA"

    def __init__(self, content):
        self.content = content

    def __call__(self, messages):
        assert [row["role"] for row in messages] == ["system", "user"]
        return {"choices": [{"message": {"content": self.content}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}}


def _store(tmp_path, monkeypatch):
    monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    return tmp_path / diagnostics.FILE_NAME


def _entries(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_the_raw_answer_and_the_validated_answer_are_preserved_side_by_side(
        tmp_path, monkeypatch):
    validated = {"status": "DRAFT_OFFLINE_ONLY", "marker": "VALIDATED"}
    monkeypatch.setattr(layer, "validate_phase1_c4",
                        lambda parsed, source, cache, diagnostics: validated)
    monkeypatch.setattr(layer, "normalise", lambda result, post_text=None, cache=None: {})
    path = _store(tmp_path, monkeypatch)
    # Deliberately odd spacing and key order: the store must keep the provider's own text.
    content = '{"contract": "PHASE1_CONTEXT_20261225_C4",   "assessment": {}}'
    out = layer.run(POST, _Sender(content), diagnostic_context={
        "run_id": "BAWASLU_AI_TEST_SET_V5_C4_CANARY/000001", "test_key": "V5-001",
        "dataset_id": "BAWASLU_AI_TEST_SET_V5_C4_CANARY"})
    assert out["ok"] is True
    entry = _entries(path)[-1]
    assert entry["raw_text"] == content
    assert entry["raw"] == json.loads(content)
    assert entry["validated"] == validated
    assert entry["raw"] != entry["validated"]
    assert entry["run_id"] == "BAWASLU_AI_TEST_SET_V5_C4_CANARY/000001"
    assert entry["test_key"] == "V5-001"
    assert entry["dataset_id"] == "BAWASLU_AI_TEST_SET_V5_C4_CANARY"
    assert entry["post_sha256"] == hashlib.sha256(POST.encode("utf-8")).hexdigest()
    assert entry["post_chars"] == len(POST)
    assert POST not in path.read_text(encoding="utf-8")
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_an_unparseable_answer_is_still_preserved_verbatim(tmp_path, monkeypatch):
    path = _store(tmp_path, monkeypatch)
    out = layer.run(POST, _Sender("not json at all"))
    assert out["ok"] is False
    entry = _entries(path)[-1]
    assert entry["raw"] is None
    assert entry["raw_text"] == "not json at all"
    assert entry["ok"] is False
    assert entry["error"] == "JSONDecodeError"


def test_a_later_run_never_rewrites_an_earlier_record(tmp_path, monkeypatch):
    monkeypatch.setattr(layer, "validate_phase1_c4",
                        lambda parsed, source, cache, diagnostics: {"status": "OK"})
    monkeypatch.setattr(layer, "normalise", lambda result, post_text=None, cache=None: {})
    path = _store(tmp_path, monkeypatch)
    layer.run(POST, _Sender('{"a": 1}'))
    first = path.read_text(encoding="utf-8")
    layer.run(POST, _Sender('{"a": 2}'))
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[0] + "\n" == first
    assert _entries(path)[1]["raw"] == {"a": 2}


def test_no_credential_reaches_the_store(tmp_path, monkeypatch):
    path = _store(tmp_path, monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-synthetic-not-a-real-key")
    layer.run(POST, _Sender("not json"))
    text = path.read_text(encoding="utf-8")
    assert "sk-synthetic-not-a-real-key" not in text
    entry = _entries(path)[-1]
    assert not {"api_key", "authorization", "token", "password"} & set(entry)


def test_the_store_sits_in_the_uploads_tree_that_is_never_served(monkeypatch):
    monkeypatch.delenv("BAWASLU_DURABLE_HISTORY_DIR", raising=False)
    store = diagnostics.directory()
    assert store.parts[:3] == ("/", "data", "uploads")
    head = store.relative_to(Path("/data/uploads")).parts[0]
    source = (BACKEND / "app" / "main.py").read_text(encoding="utf-8")
    assert "PRIVATE_UPLOAD_TREES=('history','v5-review')" in source
    assert head == "history"


def test_the_store_is_off_unless_the_switch_is_on(tmp_path, monkeypatch):
    monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
    monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
    assert layer.run(POST, _Sender("not json"))["diagnostics_file"] is None
    assert not (tmp_path / diagnostics.FILE_NAME).exists()


def test_a_canary_always_preserves_its_own_raw_answer(monkeypatch):
    import importlib.util
    monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
    spec = importlib.util.spec_from_file_location(
        "c4_canary_calibration", BACKEND / "scripts" / "c4_canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._prepare(None, DATASET)
    assert os.environ["BAWASLU_ASSESSMENT_DIAGNOSTICS"] == "1"
