"""Offline checks for the single-developer V5 confirmation workflow. No paid request.

These tests prove that one authorised developer can confirm and freeze a post, that an agent
proposal is never a confirmation, that identity, evidence and history survive a revision, that
a materially ambiguous post still needs a second independent review, and that the old
two-reviewer records freeze exactly as before. They also drive the V5-079 sheet, the
confirm/freeze script and the C4 canary on a temporary frozen copy. Nothing here writes the
committed dataset, calls a provider or fills a real reviewer slot.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

from app import ai_test_set_v5_20261225 as v5
from app import ai_test_set_v5_review_20261225 as review
from app import benchmark_private_20261229 as benchmark
from app.assessment_context_c4_20261225 import ANCHOR_CLASSES

BACKEND = Path(__file__).resolve().parents[1]
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. It stays the
# record a review round must never write to.
DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
KEY = "V5-079"
# The post text and the labels live in the restricted private benchmark store, and there is no
# public copy to fall back to, so a checkout without the store skips the module.
try:
    COMMITTED = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)
STRATA = ("PROVINCE_EXPLICIT", "REGENCY_RESOLUTION", "MULTI_OR_AMBIGUOUS",
          "ROLE_COVERAGE", "NO_GEOGRAPHY_OR_OUT_OF_SCOPE")


def labels(**overrides):
    base = {
        "relevance": "RELEVANT",
        "violation_screening": "NONE",
        "event_anchor_class": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
        "event_anchor_value": "",
        "explicit_geographic_mentions": [],
        "registry_derived_province": {},
        "kabupaten_kota": {},
        "geographic_roles": {},
        "incident_vs_affected_geography": {"incident": [], "affected": [],
                                           "named_only": [], "institutional": []},
        "dates": [],
        "unknown_outcome": {"provinces": [], "fields": []},
        "unresolved_ambiguity": "",
    }
    base.update(overrides)
    return base


def v5_079_labels():
    """Grounded V5-079 labels, used only as test input for the confirm/freeze path."""
    post = next(test for test in COMMITTED["tests"]
                if test["key"] == KEY)["snapshot"]["text_content"]
    anchor = ("KPU terbukti melakukan pelanggaran terkait kasus dugaan penggelembungan suara "
              "Partai Golkar di empat kabupaten/kota daerah pemilihan (dapil) Jawa Timur VI")
    assert anchor in post
    return {
        "relevance": "RELEVANT",
        "violation_screening": "POSSIBLE",
        "event_anchor_class": "REPORTED_ALLEGED_CONDUCT",
        "event_anchor_value": anchor,
        "explicit_geographic_mentions": ["Jakarta", "Jawa Timur VI"],
        "registry_derived_province": {
            "Jakarta": {"province_code": "31", "basis": "EXPLICIT"},
            "Jawa Timur VI": {"province_code": "35", "basis": "EXPLICIT"}},
        "kabupaten_kota": {},
        "geographic_roles": {"Jakarta": "INSTITUTIONAL_JURISDICTION",
                             "Jawa Timur VI": "AFFECTED_LOCATION"},
        "incident_vs_affected_geography": {"incident": [], "affected": ["Jawa Timur VI"],
                                           "named_only": [], "institutional": ["Jakarta"]},
        "dates": [{"value": "20 Maret 2024", "kind": "EVENT_DATE"}],
        "unknown_outcome": {"provinces": [], "fields": []},
        "unresolved_ambiguity": "",
    }


def post(key, stratum, fingerprint):
    return {"key": key, "stratum": stratum,
            "snapshot": {"text_content": "pos %s" % key,
                         "canonical_url": "https://example.test/%s" % key,
                         "content_fingerprint": fingerprint},
            "expected": {},
            "proposed_expected": {"geography": {"provinces": ["13"], "unknown": False}},
            "human_review": v5.blank_review()}


def dataset(count=5):
    return {"dataset_id": "BAWASLU_AI_TEST_SET_V5",
            "tests": [post("V5-%03d" % index, STRATA[index % len(STRATA)], "fp-%03d" % index)
                      for index in range(count)]}


def committed():
    """A fresh copy of the hydrated dataset, so a test may edit it without touching others."""
    return copy.deepcopy(COMMITTED)


def post_of(document, key=KEY):
    return next(test for test in document["tests"] if test["key"] == key)


def all_empty(value):
    if isinstance(value, dict):
        return all(all_empty(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return all(all_empty(item) for item in value)
    return not value


def canary():
    spec = importlib.util.spec_from_file_location(
        "c4_canary_script", BACKEND / "scripts" / "c4_canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- 1. one developer is enough ----------------------------------------------------------

def test_one_developer_confirmation_settles_a_post_without_a_second_reviewer():
    test = v5.record_developer_confirmation(dataset()["tests"][0], "dev-one", labels(),
                                            reviewed_at="2026-12-25T01:00:00+00:00",
                                            evidence={"relevance": "pos V5-000"})
    state = test["human_review"]
    assert state["status"] == "CONFIRMED"
    assert state["reviewers"][0]["reviewer"] == "" and state["reviewers"][1]["reviewer"] == ""
    assert v5.review_problems({"tests": [test]}) == []
    assert v5.confirmation_problems({"tests": [test]}) == []
    assert v5.developer_confirmation(state)["reviewer"] == "dev-one"


def test_a_model_proposal_alone_is_never_a_confirmation():
    document = dataset()
    assert document["tests"][0]["proposed_expected"]["geography"]["provinces"] == ["13"]
    assert v5.developer_confirmation(document["tests"][0]["human_review"]) is None
    assert v5.confirmed_value(document["tests"][0], "registry_derived_province") is None
    problems = v5.confirmation_problems(document)
    assert problems and any(row["problem"].startswith("awaiting reviewer") for row in problems)
    with pytest.raises(ValueError):
        v5.freeze_ground_truth(document)


def test_a_confirmation_without_a_human_attestation_is_refused():
    with pytest.raises(ValueError, match="HUMAN_DEVELOPER"):
        v5.record_developer_confirmation(dataset()["tests"][0], "dev-one", labels(),
                                         basis="UNATTESTED")
    with pytest.raises(ValueError, match="reviewer"):
        v5.record_developer_confirmation(dataset()["tests"][0], "  ", labels())


def test_an_incomplete_or_invalid_label_set_is_refused():
    partial = labels()
    partial.pop("dates")
    with pytest.raises(ValueError, match="incomplete"):
        v5.record_developer_confirmation(dataset()["tests"][0], "dev-one", partial)
    with pytest.raises(ValueError, match="relevance"):
        v5.record_developer_confirmation(dataset()["tests"][0], "dev-one",
                                         labels(relevance="MAYBE"))
    with pytest.raises(ValueError, match="geographic_roles"):
        v5.record_developer_confirmation(dataset()["tests"][0], "dev-one",
                                         labels(geographic_roles=[]))


def test_identity_evidence_and_history_survive_a_revision():
    first = v5.record_developer_confirmation(
        dataset()["tests"][0], "dev-one", labels(), reviewed_at="t1",
        evidence={"relevance": "pos V5-000"})
    second = v5.record_developer_confirmation(
        first, "dev-one", labels(relevance="IRRELEVANT"), reviewed_at="t2",
        evidence={"relevance": "pos V5-000", "unresolved_ambiguity": "none"})
    history = second["human_review"]["developer_confirmations"]
    assert [row["sequence"] for row in history] == [1, 2]
    assert history[0]["labels"]["relevance"] == "RELEVANT"
    assert history[1]["labels"]["relevance"] == "IRRELEVANT"
    assert history[1]["supersedes"] == history[0]["labels_fingerprint"]
    assert history[1]["evidence"]["unresolved_ambiguity"] == "none"
    assert history[1]["reviewer"] == "dev-one" and history[1]["at"] == "t2"
    assert v5.confirmed_value(second, "relevance") == "IRRELEVANT"
    # The first record is not rewritten: the input dataset is untouched.
    assert first["human_review"]["developer_confirmations"][0]["labels"]["relevance"] == \
        "RELEVANT"


def test_material_ambiguity_requires_a_second_independent_review():
    document = dataset()
    confirmed = v5.record_developer_confirmation(document["tests"][0], "dev-one", labels())
    flagged = v5.flag_material_ambiguity(confirmed, "dev-one",
                                         "the post names two possible regencies")
    assert flagged["human_review"]["status"] == "SECOND_REVIEW_REQUIRED"
    assert v5.second_review_required(flagged["human_review"]) is True
    working = copy.deepcopy(document)
    working["tests"][0] = flagged
    with pytest.raises(ValueError, match="second independent review"):
        review.freeze_post(working, "V5-000")
    same = v5.record_review(flagged, "B", "dev-one", labels(), basis="HUMAN_INDEPENDENT")
    assert v5.second_review_required(same["human_review"]) is True
    second = v5.record_review(same, "B", "reviewer-two", labels(),
                              basis="HUMAN_INDEPENDENT")
    assert second["human_review"]["status"] == "CONFIRMED"
    assert v5.second_review_required(second["human_review"]) is False
    working["tests"][0] = second
    frozen = review.freeze_post(working, "V5-000")
    block = post_of(frozen, "V5-000")["ground_truth"]
    assert block["source"] == "SINGLE_DEVELOPER_WITH_SECOND_REVIEW"
    assert block["material_ambiguity"]["flagged"] is True
    assert block["material_ambiguity"]["second_review"] is True


# --- 2. compatibility with the existing two-reviewer records ------------------------------

def test_two_attested_reviewers_still_freeze_exactly_as_before():
    document = dataset()
    document["tests"] = [
        v5.record_review(v5.record_review(test, "A", "reviewer-one", labels(),
                                         basis="HUMAN_INDEPENDENT"),
                         "B", "reviewer-two", labels(), basis="HUMAN_INDEPENDENT")
        for test in document["tests"]]
    frozen = v5.freeze_ground_truth(document, frozen_at="2026-12-25T00:00:00+00:00")
    block = frozen["ground_truth"]
    assert block["source"] == "TWO_INDEPENDENT_HUMAN_REVIEWERS"
    assert block["reviewer_basis"] == ["HUMAN_INDEPENDENT"]
    assert v5.ready_to_run(frozen)["ready"] is True


def test_a_developer_confirmed_dataset_freezes_with_its_own_source():
    document = dataset()
    document["tests"] = [v5.record_developer_confirmation(test, "dev-one", labels())
                         for test in document["tests"]]
    frozen = v5.freeze_ground_truth(document)
    block = frozen["ground_truth"]
    assert block["source"] == "SINGLE_DEVELOPER_CONFIRMATION"
    assert block["reviewer_basis"] == ["HUMAN_DEVELOPER"]
    assert block["confirmation_workflow"] == v5.REVIEW_WORKFLOW_VERSION
    assert v5.validate_dataset(frozen) == []
    assert v5.ready_to_run(frozen)["ready"] is True


def test_a_mixed_dataset_records_both_confirmation_sources():
    document = dataset()
    document["tests"][0] = v5.record_developer_confirmation(
        document["tests"][0], "dev-one", labels())
    for index in range(1, len(document["tests"])):
        test = v5.record_review(document["tests"][index], "A", "reviewer-one", labels(),
                                basis="HUMAN_INDEPENDENT")
        document["tests"][index] = v5.record_review(test, "B", "reviewer-two", labels(),
                                                    basis="HUMAN_INDEPENDENT")
    frozen = v5.freeze_ground_truth(document)
    assert frozen["ground_truth"]["source"] == "MIXED_HUMAN_CONFIRMATION"
    assert frozen["ground_truth"]["reviewer_basis"] == ["HUMAN_DEVELOPER",
                                                        "HUMAN_INDEPENDENT"]


# --- 3. V5-079 presentation ---------------------------------------------------------------

def test_the_v5_079_developer_sheet_carries_the_complete_post_and_no_filled_labels():
    test = post_of(committed())
    sheet = review.developer_sheet(test)
    assert sheet["mode"] == "SINGLE_DEVELOPER_CONFIRMATION"
    assert sheet["confirmation_workflow"] == v5.REVIEW_WORKFLOW_VERSION
    assert sheet["post_key"] == KEY
    assert sheet["text"] == test["snapshot"]["text_content"]
    assert "Majelis Sidang" in sheet["text"] and len(sheet["text"]) > 500
    assert sheet["source"]["canonical_url"] == test["snapshot"]["canonical_url"]
    assert sheet["source"]["content_fingerprint"] == \
        test["snapshot"]["content_fingerprint"]
    assert [row["area"] for row in sheet["questions"]] == list(range(1, 10))
    assert set(sheet["expected_labels"]) == set(v5.ALL_REVIEW_FIELDS)
    assert all_empty(sheet["expected_labels"]) is True
    assert all_empty(sheet["evidence"]) is True
    assert sheet["reference_proposal_is_confirmation"] is False
    assert sheet["confirmed"] is False
    assert sheet["reviewer"] == ""
    assert sheet["material_ambiguity"] == {"flagged": False, "reason": ""}


def test_v5_079_is_in_the_calibration_group_and_not_the_holdout():
    split = v5.split(committed())
    assert KEY in split["calibration"]
    assert KEY not in split["holdout"]
    assert split["calibration_size"] == 30 and split["holdout_size"] == 120


def test_the_script_writes_the_v5_079_sheet_outside_the_repository(tmp_path):
    from scripts import prepare_v5_review as script

    before = DATASET_PATH.read_text(encoding="utf-8")
    assert script.main(["--developer", "--key", KEY, "--output-dir", str(tmp_path)]) == 0
    files = sorted(path.name for path in tmp_path.iterdir())
    assert files == ["V5-079_developer_review.json", "V5-079_developer_review.md"]
    sheet = json.loads((tmp_path / "V5-079_developer_review.json").read_text(encoding="utf-8"))
    assert sheet["text"] == post_of(committed())["snapshot"]["text_content"]
    assert all_empty(sheet["expected_labels"]) is True
    assert sheet["reference_proposal_is_confirmation"] is False
    markdown = (tmp_path / "V5-079_developer_review.md").read_text(encoding="utf-8")
    assert "Majelis Sidang" in markdown
    assert "reference only" in markdown.lower()
    assert "HUMAN_DEVELOPER" in markdown
    assert DATASET_PATH.read_text(encoding="utf-8") == before
    # Neither the tracked manifest nor the dataset the script actually read was written to.
    assert benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5") == COMMITTED


def test_the_script_refuses_a_holdout_developer_sheet(tmp_path):
    from scripts import prepare_v5_review as script

    with pytest.raises(SystemExit):
        script.main(["--developer", "--key", v5.split(committed())["holdout"][0],
                     "--output-dir", str(tmp_path)])


def test_the_script_does_not_overwrite_a_filled_sheet(tmp_path):
    from scripts import prepare_v5_review as script

    path = tmp_path / "V5-079_developer_review.json"
    path.write_text('{"filled": true}', encoding="utf-8")
    assert script.main(["--developer", "--key", KEY, "--output-dir", str(tmp_path)]) == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"filled": True}
    assert script.main(["--developer", "--key", KEY, "--overwrite",
                        "--output-dir", str(tmp_path)]) == 0
    assert json.loads(path.read_text(encoding="utf-8"))["mode"] == (
        "SINGLE_DEVELOPER_CONFIRMATION")


def test_the_script_prepares_all_calibration_sheets(tmp_path):
    from scripts import prepare_v5_review as script

    before = DATASET_PATH.read_text(encoding="utf-8")
    assert script.main(["--developer", "--all-calibration",
                        "--output-dir", str(tmp_path)]) == 0
    index = json.loads((tmp_path / "v5_developer_calibration_index.json")
                       .read_text(encoding="utf-8"))
    assert index["calibration_size"] == 30 and index["holdout_size"] == 120
    assert index["holdout_included"] is False and len(index["posts"]) == 30
    assert all(row["confirmation_status"] == "PENDING" for row in index["posts"])
    assert all((tmp_path / ("%s_developer_review.json" % row["key"])).exists()
               for row in index["posts"])
    assert DATASET_PATH.read_text(encoding="utf-8") == before
    # Neither the tracked manifest nor the dataset the script actually read was written to.
    assert benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5") == COMMITTED


# --- 4. confirm, freeze and canary readiness ---------------------------------------------

def _filled_sheet():
    sheet = review.developer_sheet(post_of(committed()))
    sheet["reviewer"] = "dev-one"
    sheet["expected_labels"] = v5_079_labels()
    sheet["evidence"] = {
        "event_anchor_value": ("KPU terbukti melakukan pelanggaran terkait kasus dugaan "
                               "penggelembungan suara Partai Golkar"),
        "dates": "20 Maret 2024",
        "geographic_roles": "Jakarta / Jawa Timur VI",
    }
    return sheet


def test_a_filled_v5_079_sheet_confirms_freezes_and_opens_the_canary(tmp_path):
    from scripts import prepare_v5_review as script

    sheet_path = tmp_path / "V5-079_developer_review.json"
    sheet_path.write_text(json.dumps(_filled_sheet(), ensure_ascii=False), encoding="utf-8")
    assert script.main(["--confirm", str(sheet_path), "--confirmed-by", "dev-one",
                        "--output-dir", str(tmp_path)]) == 0

    recorded = json.loads((tmp_path / "v5_recorded_V5-079.json").read_text(encoding="utf-8"))
    test = post_of(recorded)
    history = test["human_review"]["developer_confirmations"]
    assert len(history) == 1
    assert history[0]["reviewer"] == "dev-one"
    assert history[0]["basis"] == "HUMAN_DEVELOPER"
    assert history[0]["evidence"]["dates"] == "20 Maret 2024"
    assert test["human_review"]["status"] == "CONFIRMED"
    assert test["expected"] == {}
    assert recorded.get("ground_truth") is None

    frozen = json.loads((tmp_path / "v5_frozen_V5-079.json").read_text(encoding="utf-8"))
    test = post_of(frozen)
    assert test["ground_truth"]["status"] == "FROZEN"
    assert test["ground_truth"]["source"] == "SINGLE_DEVELOPER_CONFIRMATION"
    assert test["ground_truth"]["reviewers"] == ["dev-one"]
    assert test["ground_truth"]["reviewer_basis"] == ["HUMAN_DEVELOPER"]
    assert test["ground_truth"]["evidence"]["dates"] == "20 Maret 2024"
    assert test["ground_truth"]["material_ambiguity"]["flagged"] is False
    assert test["expected"]["event_anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert test["scored_expectations"]["provinces"] == ["31", "35"]
    assert all(not row.get("ground_truth") and not row.get("expected")
               for row in frozen["tests"] if row["key"] != KEY)

    module = canary()
    assert module.main(["--key", KEY, "--dataset", str(tmp_path / "v5_frozen_V5-079.json")]) == 0
    plan = module._prepare(KEY, frozen)["plan"]
    assert plan["max_provider_requests"] == 1
    assert plan["retries"] is False and plan["fallback"] is False
    assert plan["phase2_enabled"] is False
    assert plan["schema_mode"] == "STRICT_JSON_SCHEMA"
    assert plan["identifier_drift"] == {} and plan["preflight_problems"] == []
    assert plan["ground_truth"]["frozen"] is True
    assert plan["ground_truth"]["scope"] == "POST"


def test_an_untouched_developer_sheet_is_refused(tmp_path, capsys):
    from scripts import prepare_v5_review as script

    sheet_path = tmp_path / "empty.json"
    sheet_path.write_text(json.dumps(review.developer_sheet(post_of(committed()))),
                          encoding="utf-8")
    assert script.main(["--confirm", str(sheet_path), "--confirmed-by", "dev-one",
                        "--output-dir", str(tmp_path)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "CONFIRMATION_REFUSED"
    assert "still empty" in payload["reason"]
    assert not (tmp_path / "v5_frozen_V5-079.json").exists()


def test_a_flagged_v5_079_sheet_records_the_confirmation_but_waits_for_a_second_review(
        tmp_path, capsys):
    from scripts import prepare_v5_review as script

    sheet = _filled_sheet()
    sheet["material_ambiguity"] = {"flagged": True,
                                   "reason": "the post names a province and an electoral district"}
    sheet_path = tmp_path / "V5-079_flagged.json"
    sheet_path.write_text(json.dumps(sheet), encoding="utf-8")
    assert script.main(["--confirm", str(sheet_path), "--confirmed-by", "dev-one",
                        "--output-dir", str(tmp_path)]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "CONFIRMATION_RECORDED_SECOND_REVIEW_REQUIRED"
    recorded = json.loads((tmp_path / "v5_recorded_V5-079.json").read_text(encoding="utf-8"))
    assert post_of(recorded)["human_review"]["material_ambiguity_flags"][0]["reason"]
    assert not (tmp_path / "v5_frozen_V5-079.json").exists()


def test_the_canary_still_refuses_the_unconfirmed_committed_post(capsys):
    module = canary()
    assert module.main(["--key", KEY]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == (
        "BLOCKED_GROUND_TRUTH_NOT_CONFIRMED")


# --- 5. the C4 engine and the report views stay apart ------------------------------------

def test_the_review_vocabulary_matches_the_c4_engine():
    assert set(v5.EVENT_ANCHOR_CLASSES) == set(ANCHOR_CLASSES)
    assert review.REQUIRED_FIELDS == v5.ALL_REVIEW_FIELDS
    assert set(review.EMPTY_LABELS) == set(v5.ALL_REVIEW_FIELDS)


def test_the_canary_report_keeps_the_four_results_apart():
    expected = {"provinces": ["31"],
                "provinces_basis": {"31": "EXPLICIT"},
                "geographic_roles": {"Jakarta": "INSTITUTIONAL_JURISDICTION"},
                "event_anchor_class": "REPORTED_ALLEGED_CONDUCT",
                "relevance": "RELEVANT", "violation_screening": "POSSIBLE",
                "dates": []}
    actual = {"provinces": ["31"], "basis": {"31": "EXPLICIT"},
              "roles": {"Jakarta": "INSTITUTIONAL_JURISDICTION"},
              "anchor_class": "REPORTED_ALLEGED_CONDUCT",
              "relevance": "RELEVANT", "violation": "POSSIBLE", "dates": [],
              "unknown": False}
    report = canary()._report(expected, {"result": {}, "raw": {}, "source_text": ""}, actual)
    views = report["views"]
    assert views["province"]["identification"]["status"] == "MATCH"
    assert views["province"]["basis"]["status"] == "MATCH"
    assert views["geographic_role"]["status"] == "MATCH"
    assert views["event_anchor"]["status"] == "MATCH"
    assert views["classification"]["relevance"]["status"] == "MATCH"
    assert views["classification"]["violation_screening"]["status"] == "MATCH"
    assert views["dates"]["status"] == "MATCH"
    assert report["raw_interpretation"]["anchor_class"] is None
    assert report["cost"]["provider_requests"] == 1


def test_the_committed_dataset_is_still_150_30_120_and_unconfirmed():
    document = committed()
    split = v5.split(document)
    assert len(document["tests"]) == 150
    assert split["calibration_size"] == 30 and split["holdout_size"] == 120
    assert document.get("ground_truth") is None
    assert document["review_workflow_version"] == v5.REVIEW_WORKFLOW_VERSION
    assert all(test["expected"] == {} for test in document["tests"])
    assert all(not test["human_review"].get("developer_confirmations")
               for test in document["tests"])
    assert all(test["human_review"]["status"] == "PENDING" for test in document["tests"])
