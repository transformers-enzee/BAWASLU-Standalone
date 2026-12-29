"""V5-079 review sheets, per-post ground truth and the final canary readiness checks.

Offline only: no provider, no database and no network IO. These checks prove that a reviewer's
sheet carries no proposal and no other reviewer's labels, that a single post can be frozen on
its own only when two attested reviewers agree on every required field and every value is
supported by the post, and that the canary then reads that one frozen record while the rest of
the calibration subset stays pending and the holdout stays untouched.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

from app import ai_test_set_c4_20261225 as route
from app import ai_test_set_v5_20261225 as v5
from app import ai_test_set_v5_review_20261225 as review
from app import benchmark_private_20261229 as benchmark

BACKEND = Path(__file__).resolve().parents[1]
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. It stays the
# record a review round must never write to.
DATASET_PATH = BACKEND / "app" / "ai_test_set_v5_dataset.json"
KEY = "V5-079"
# The post text, the labels and the recorded V5-079 answer live in the restricted private
# benchmark store, and there is no public copy to fall back to, so a checkout without the
# store skips the module.
try:
    DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
    V5_079_ANSWER = benchmark.artifact_json(
        "fixtures/v5_079_c4_offline_answer_20261225.json")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def dataset():
    """A fresh copy of the hydrated dataset, so a test may edit it without touching others."""
    return copy.deepcopy(DATASET)


def post_of(document, key=KEY):
    return next(test for test in document["tests"] if test["key"] == key)


def labels(post=None):
    """Grounded V5-079 labels, as two reviewers could each record them independently."""
    post = post or post_of(dataset())["snapshot"]["text_content"]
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


def reviewed(document=None, first=None, second=None, slot_b=True):
    document = copy.deepcopy(document or dataset())
    test = post_of(document)
    test = v5.record_review(test, "A", "reviewer-one", first or labels(),
                            basis="HUMAN_INDEPENDENT")
    if slot_b:
        test = v5.record_review(test, "B", "reviewer-two", second or labels(),
                                basis="HUMAN_INDEPENDENT")
    document["tests"] = [test if row["key"] == KEY else row for row in document["tests"]]
    return document


def canary():
    spec = importlib.util.spec_from_file_location(
        "c4_canary_script", BACKEND / "scripts" / "c4_canary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- 1. the blind reviewer sheets --------------------------------------------------------

def test_a_blind_sheet_carries_no_proposal_and_no_other_reviewer():
    test = post_of(dataset())
    sheet = review.blind_sheet(test, "A")
    assert sheet["reviewer_slot"] == "A"
    assert sheet["post_key"] == KEY
    assert sheet["text"] == test["snapshot"]["text_content"]
    assert sheet["agent_proposal_included"] is False
    assert sheet["other_reviewer_included"] is False
    assert "proposed_expected" not in sheet
    assert "human_review" not in sheet
    assert "expected" not in sheet
    assert all(value == "" for value in sheet["labels"].values())
    assert set(sheet["labels"]) == set(v5.ALL_REVIEW_FIELDS)
    assert [row["area"] for row in sheet["questions"]] == list(range(1, 10))


def test_the_two_sheets_differ_only_by_their_slot():
    test = post_of(dataset())
    first, second = review.blind_sheet(test, "A"), review.blind_sheet(test, "B")
    first.pop("reviewer_slot")
    second.pop("reviewer_slot")
    assert first == second


def test_the_script_writes_one_blind_sheet_per_reviewer_outside_the_repository(tmp_path):
    from scripts import prepare_v5_review as script

    before = DATASET_PATH.read_text(encoding="utf-8")
    for slot in ("A", "B"):
        assert script.main(["--key", KEY, "--reviewer", slot,
                            "--output-dir", str(tmp_path)]) == 0
    files = sorted(path.name for path in tmp_path.iterdir())
    assert files == ["V5-079_reviewer_A.json", "V5-079_reviewer_A.md",
                     "V5-079_reviewer_B.json", "V5-079_reviewer_B.md"]
    sheet = json.loads((tmp_path / "V5-079_reviewer_A.json").read_text(encoding="utf-8"))
    assert sheet["agent_proposal_included"] is False
    assert "proposed_expected" not in sheet
    markdown = (tmp_path / "V5-079_reviewer_B.md").read_text(encoding="utf-8")
    assert "reviewer B" in markdown
    assert "proposed_expected" not in markdown
    assert "Majelis Sidang" in markdown
    assert DATASET_PATH.read_text(encoding="utf-8") == before


def test_a_reviewer_sheet_for_a_holdout_post_is_refused(tmp_path):
    from scripts import prepare_v5_review as script

    with pytest.raises(SystemExit):
        script.main(["--key", v5.split(dataset())["holdout"][0], "--reviewer", "A",
                     "--output-dir", str(tmp_path)])


# --- 2. ground truth verification ---------------------------------------------------------

def test_one_attested_review_cannot_be_frozen():
    document = reviewed(slot_b=False)
    with pytest.raises(ValueError, match="reviewer B"):
        review.freeze_post(document, KEY)


def test_an_unattested_review_cannot_be_frozen():
    document = copy.deepcopy(dataset())
    test = post_of(document)
    test = v5.record_review(test, "A", "reviewer-one", labels())
    test = v5.record_review(test, "B", "reviewer-two", labels())
    document["tests"] = [test if row["key"] == KEY else row for row in document["tests"]]
    with pytest.raises(ValueError, match="attested independent human review"):
        review.freeze_post(document, KEY)


def test_an_open_disagreement_blocks_the_freeze_and_keeps_both_label_sets():
    other = dict(labels(), registry_derived_province={
        "Jakarta": {"province_code": "31", "basis": "EXPLICIT"}})
    document = reviewed(second=other)
    with pytest.raises(ValueError, match="open disagreement"):
        review.freeze_post(document, KEY)
    test = post_of(document)
    rows = {row["slot"]: row["labels"] for row in test["human_review"]["reviewers"]}
    assert rows["A"]["registry_derived_province"] != rows["B"]["registry_derived_province"]


def test_an_adjudicated_disagreement_freezes_the_resolved_value_and_keeps_the_record():
    other = dict(labels(), registry_derived_province={
        "Jakarta": {"province_code": "31", "basis": "EXPLICIT"}})
    document = reviewed(second=other)
    settled = [v5.record_adjudication(test, "registry_derived_province",
                                      labels()["registry_derived_province"], "lead-reviewer",
                                      "the post names Jawa Timur VI")
               if test["key"] == KEY else test for test in document["tests"]]
    document["tests"] = settled
    frozen = review.freeze_post(document, KEY)
    test = post_of(frozen)
    assert test["expected"]["registry_derived_province"] == \
        labels()["registry_derived_province"]
    assert test["human_review"]["disagreements"][0]["reviewer_b_value"] == {
        "Jakarta": {"province_code": "31", "basis": "EXPLICIT"}}
    assert test["ground_truth"]["adjudications"] == 1


def test_an_unconfirmed_field_blocks_the_freeze():
    partial = labels()
    partial.pop("dates")
    document = reviewed(first=partial, second=partial)
    with pytest.raises(ValueError, match="field dates is not confirmed"):
        review.freeze_post(document, KEY)


def test_an_expectation_the_post_does_not_support_is_refused():
    invented = labels()
    invented["event_anchor_value"] = "penggelembungan suara di Kabupaten Bogor"
    document = reviewed(first=invented, second=invented)
    with pytest.raises(ValueError, match="not found in the post"):
        review.freeze_post(document, KEY)


def test_an_unsupported_province_is_refused():
    invented = labels()
    invented["registry_derived_province"] = {
        "Jakarta": {"province_code": "31", "basis": "EXPLICIT"},
        "Jawa Timur VI": {"province_code": "35", "basis": "EXPLICIT"},
        "Bali": {"province_code": "51", "basis": "EXPLICIT"}}
    document = reviewed(first=invented, second=invented)
    with pytest.raises(ValueError, match="establishes neither the province"):
        review.freeze_post(document, KEY)


def test_a_grounded_post_freezes_alone_and_leaves_the_rest_pending():
    document = reviewed()
    before = json.dumps(document, sort_keys=True)
    frozen = review.freeze_post(document, KEY, frozen_at="2026-12-25T00:00:00+00:00")
    assert json.dumps(document, sort_keys=True) == before, "the input must not be mutated"
    test = post_of(frozen)
    assert test["ground_truth"]["status"] == "FROZEN"
    assert test["ground_truth"]["post_key"] == KEY
    assert test["ground_truth"]["reviewers"] == ["reviewer-one", "reviewer-two"]
    assert test["expected"]["event_anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert test["scored_expectations"]["provinces"] == ["31", "35"]
    assert test["scored_expectations"]["provinces_basis"] == {"31": "EXPLICIT",
                                                             "35": "EXPLICIT"}
    # The dataset-level block is untouched and every other post stays pending.
    assert frozen.get("ground_truth") is None
    others = [row for row in frozen["tests"] if row["key"] != KEY]
    assert len(others) == 149
    assert all(not row.get("expected") and not row.get("ground_truth") for row in others)
    assert all((row.get("human_review") or {}).get("status") == "PENDING" for row in others)


def test_the_scored_view_is_derived_from_the_confirmed_labels():
    frozen = review.freeze_post(reviewed(), KEY)
    view = post_of(frozen)["scored_expectations"]
    assert view["geographic_roles"] == {"Jakarta": "INSTITUTIONAL_JURISDICTION",
                                        "Jawa Timur VI": "AFFECTED_LOCATION"}
    assert view["relevance"] == "RELEVANT"
    assert view["violation_screening"] == "POSSIBLE"
    assert view["dates"] == [{"value": "20 Maret 2024", "kind": "EVENT_DATE"}]
    assert "unresolved_ambiguity" not in view


# --- 3. final preflight and canary readiness ---------------------------------------------

def test_the_preflight_pins_the_frozen_pair_and_one_request():
    assert route.preflight()["problems"] == []
    plan = canary()._prepare(KEY, dataset())["plan"]
    assert plan["contract"] == "LAYER1_20261225_COMPACT_5"
    assert plan["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert plan["context_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert plan["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert plan["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    assert plan["schema_mode"] == "STRICT_JSON_SCHEMA"
    assert plan["strict_schema_problems"] == [] and plan["preflight_problems"] == []
    assert plan["max_provider_requests"] == 1
    assert plan["retries"] is False and plan["fallback"] is False
    assert plan["phase2_enabled"] is False


def test_the_canary_opens_on_the_one_frozen_post_and_still_sends_nothing(tmp_path, capsys):
    module = canary()
    frozen = review.freeze_post(reviewed(), KEY)
    path = tmp_path / "v5_frozen.json"
    path.write_text(json.dumps(frozen), encoding="utf-8")
    prepared = module._prepare(KEY, frozen)
    assert prepared["ground_truth"]["frozen"] is True
    assert prepared["ground_truth"]["scope"] == "POST"
    assert prepared["expected"]["provinces"] == ["31", "35"]
    assert module.main(["--key", KEY, "--dataset", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "READY_NOT_SENT"


def test_the_canary_still_refuses_the_unfrozen_committed_post(capsys):
    module = canary()
    assert module.main(["--key", KEY]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == (
        "BLOCKED_GROUND_TRUTH_NOT_CONFIRMED")


# --- 4. the canary report's nine views ---------------------------------------------------

def _answer():
    body = copy.deepcopy(V5_079_ANSWER["answer"])
    from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    body["states"] = states
    return body


def _out(post, payload):
    from app import assessment_layer1_c4_20261225 as c4l
    sender = lambda messages: {"usage": {"prompt_tokens": 900, "completion_tokens": 300},
                               "choices": [{"message": {"content": json.dumps(payload)}}]}
    return c4l.run(post, sender, max_attempts=1)


def test_the_report_separates_the_quality_views():
    post = post_of(dataset())["snapshot"]["text_content"]
    out = _out(post, _answer())
    actual = canary()._actual(out["result"])
    report = canary()._report(labels(), dict(out, source_text=post), actual)
    assert report["raw_interpretation"]["anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert report["validated_interpretation"]["provinces"] == ["31", "35"]
    assert report["correctly_rejected"] == [] and report["incorrectly_rejected"] == []
    assert report["ambiguous_retained"] == []
    assert report["evidence"]["unsupported_quotes"] == []
    assert report["cost"]["provider_requests"] == 1
    assert report["cost"]["input_tokens"] == 900
    assert report["cost"]["duration_ms"] is not None


def test_a_rejected_anchor_the_ground_truth_wanted_is_an_incorrect_rejection():
    case = json.loads((BACKEND / "tests" / "fixtures"
                       / "c4_event_anchor_regression_20261225.json")
                      .read_text(encoding="utf-8"))["cases"]
    case = next(row for row in case if row["key"] == "EA-08")
    out = _out(case["post"], _answer_for(case))
    actual = canary()._actual(out["result"])
    expected = {"event_anchor_class": "FORMAL_ELECTORAL_ADMIN_EVENT"}
    report = canary()._report(expected, dict(out, source_text=case["post"]), actual)
    assert len(report["incorrectly_rejected"]) == 1
    assert report["correctly_rejected"] == []
    rejected = canary()._report({}, dict(out, source_text=case["post"]), actual)
    assert rejected["correctly_rejected"] and not rejected["incorrectly_rejected"]


def test_an_anchor_kept_with_a_warning_is_reported_as_ambiguous():
    from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED
    post = ("Bawaslu Kota Bogor menyampaikan keterangan bahwa pihaknya mencatat adanya "
            "laporan masyarakat terkait dugaan pelanggaran di Kecamatan Tanah Sareal.")
    anchor = {"value": "Kecamatan Tanah Sareal",
              "quote": "laporan masyarakat terkait dugaan pelanggaran di Kecamatan Tanah Sareal",
              "anchor_class": "REPORTED_ALLEGED_CONDUCT", "reported_via": ""}
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    payload = {"contract": "PHASE1_CONTEXT_20261225_C4", "states": states, "others": "NNN",
               "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                            "reason_id": "Pengawasan pemilu", "quote": post[:15]}],
               "context": {"locations": [], "activities": [], "dates": [],
                           "event_anchor": anchor, "anchor_status": "ANCHORED",
                           "anchor_note": "", "summary_en": "A report.",
                           "summary_id": "Sebuah laporan.", "clues": []}}
    out = _out(post, payload)
    report = canary()._report({}, dict(out, source_text=post),
                              canary()._actual(out["result"]))
    assert [row["code"] for row in report["ambiguous_retained"]] == [
        "CLASS_SUPPORTED_BY_EVIDENCE"]


def _answer_for(case):
    from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    return {"contract": "PHASE1_CONTEXT_20261225_C4", "states": states, "others": "NNN",
            "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                         "reason_id": "Pengawasan pemilu", "quote": case["post"][:15]}],
            "context": case["context"]}
