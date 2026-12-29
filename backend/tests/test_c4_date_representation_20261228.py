"""Deterministic C4 date representation: weekday prefixes, weekday-only references, version.

No provider, database or network IO. Two things are checked, and they are different:

* the eighteen synthetic fixtures show what the corrected parser and validator do with each
  source-supported date form - a weekday prefix, a weekday alone, a weekday with its date in
  brackets, a weekday that contradicts its date, a partial date, a date belonging to another
  event, a relative word, a value the post does not contain;
* the frozen V5-079 date expectations, read from the durable ground-truth record preserved in
  the restricted private benchmark store, now pass through the same pipeline without changing
  the reference.

**Neither is evidence of model accuracy.** Every fixture post is synthetic and no provider is
called. A weekday the validator can now represent does not make a model more likely to report
one: the prompt-level omission described in the proposal stays open.
"""
import importlib.util
import json
from pathlib import Path

import pytest

from app import ai_test_set_c4_20261225 as c4_route
from app import assessment_context_c3_20261225 as c3
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_c4_20261225 as c4l
from app import benchmark_private_20261229 as benchmark
from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "c4_date_representation_fixtures_20261228.json"
CANARY = BACKEND / "scripts" / "c4_canary.py"
# The durable V5-079 record left the repository: it is read from the private benchmark store
# through the reference below. A checkout without the store raises the store's own controlled
# PrivateBenchmarkUnavailable from the frozen-reference tests, never a silent empty record.
DURABLE = "review/ground_truth/V5-079_durable_ground_truth.json"

DOCUMENT = json.loads(FIXTURES.read_text(encoding="utf-8"))
CASES = DOCUMENT["cases"]
BY_KEY = {case["key"]: case for case in CASES}
SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}


def raw_context(case):
    return {"locations": [], "activities": [], "dates": case.get("dates") or [],
            "event_anchor": None, "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
            "anchor_note": "fixture: dates only", **SUMMARY}


def validated(case):
    diagnostics = []
    context = c4.validate_context_c4(raw_context(case), case["post"], True, diagnostics)
    return context, diagnostics


def canonical(row):
    """A kept row's derived fields, without the source text and the model's own kind."""
    return {key: value for key, value in row.items()
            if key not in ("value", "quote", "kind", "demoted_from")}


def codes(diagnostics):
    return [row.get("code") for row in diagnostics or []]


def canary():
    spec = importlib.util.spec_from_file_location("c4_canary_script", CANARY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def artifact():
    return benchmark.artifact_json(DURABLE)


def frozen():
    return artifact()["frozen_record"]


def answer(context, post):
    """A minimal valid C4 wire answer around a context block."""
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    return {"contract": c4.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                         "reason_id": "Pengawasan pemilu", "quote": post[:15]}],
            "context": context}


# --- fixture hygiene ---------------------------------------------------------------------

def test_the_fixture_set_is_marked_synthetic_and_complete():
    assert DOCUMENT["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert DOCUMENT["contract"] == c4.WIRE_CONTRACT
    assert DOCUMENT["date_checks"] == c4.DATE_CHECKS_VERSION
    assert len(CASES) == 18
    assert len({case["key"] for case in CASES}) == 18
    assert DOCUMENT["note"].strip()


@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_every_fixture_quote_is_verbatim_in_its_post(case):
    for row in case["dates"]:
        assert row["quote"] in case["post"], case["key"]


# --- the thirteen date fixtures -----------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[case["key"] for case in CASES])
def test_each_date_fixture_lands_where_it_declares(case):
    context, diagnostics = validated(case)
    expected = case["expect"]
    rows = {row["value"]: row for row in context["dates"]}
    assert {value: row["kind"] for value, row in rows.items()} == expected["kinds"]
    assert {value: canonical(row) for value, row in rows.items()} == expected["canonical"]
    assert {value: row["demoted_from"] for value, row in rows.items()
            if row.get("demoted_from")} == expected["demoted_from"]
    assert [row["iso"] for row in context["incident_dates"]] == expected["incident_iso"]
    for row in context["dates"]:
        assert row["precision"] in c4.DATE_PRECISIONS
    assert sorted(set(codes(diagnostics))) == sorted(set(expected["diagnostics"]))
    rejected = codes(diagnostics).count("C4_DATE_REJECTED")
    assert rejected == len(expected["rejected"])
    for value in expected["rejected"]:
        assert value not in rows


def test_a_complete_date_with_its_weekday_keeps_both_parts():
    context = validated(BY_KEY["R-01"])[0]
    row = context["dates"][0]
    assert row["value"] == "Rabu, 20 Maret 2024"
    assert row["iso"] == "2024-03-20"
    assert row["precision"] == "DAY"
    assert row["weekday"] == "WEDNESDAY"
    assert row["weekday_consistent"] is True


def test_a_weekday_alone_never_becomes_a_calendar_date():
    context = validated(BY_KEY["R-02"])[0]
    row = context["dates"][0]
    assert row["precision"] == "WEEKDAY"
    assert row["weekday"] == "TUESDAY"
    assert row["iso"] == ""
    assert context["incident_dates"] == []


def test_a_weekday_that_contradicts_its_date_is_reported_not_repaired():
    context, diagnostics = validated(BY_KEY["R-04"])
    row = context["dates"][0]
    assert row["value"] == "Rabu, 21 Maret 2024"
    assert row["iso"] == "2024-03-21"
    assert row["weekday"] == "WEDNESDAY"
    assert row["weekday_consistent"] is False
    mismatch = next(item for item in diagnostics
                    if item["code"] == "C4_DATE_WEEKDAY_MISMATCH")
    assert mismatch["iso"] == "2024-03-21"
    assert mismatch["weekday"] == "WEDNESDAY"
    assert row["value"].startswith("Rabu")


def test_a_weekday_only_incident_date_keeps_its_kind_and_is_not_a_derived_incident_date():
    context, diagnostics = validated(BY_KEY["R-13"])
    row = context["dates"][0]
    assert row["kind"] == "INCIDENT_DATE"
    assert "demoted_from" not in row
    assert row["precision"] == "WEEKDAY"
    assert context["incident_dates"] == []
    assert "C4_INCIDENT_DATE_UNSUPPORTED" in codes(diagnostics)


def test_no_date_kind_is_rewritten_to_make_a_form_fit():
    """The only rewrites left are the evidence-based demotions the contract already had."""
    rewritten = {}
    for case in CASES:
        for row in validated(case)[0]["dates"]:
            if row.get("demoted_from"):
                rewritten[row["value"]] = (row["demoted_from"], row["kind"])
    assert rewritten == {"5 Januari 2024": ("INCIDENT_DATE", "STATEMENT_DATE"),
                         "7 September 2023": ("INCIDENT_DATE", "HEARING_DATE")}
    kinds = {row["kind"] for case in CASES for row in validated(case)[0]["dates"]}
    assert "OTHER_DATE" not in kinds


def test_a_supported_incident_date_is_still_a_derived_incident_date():
    context = validated(BY_KEY["R-05"])[0]
    assert [row["iso"] for row in context["incident_dates"]] == ["2023-04-12"]
    assert {row["value"]: row["kind"] for row in context["dates"]} == {
        "12 April 2023": "INCIDENT_DATE", "7 September 2023": "HEARING_DATE"}


# --- the correction is C4-local ----------------------------------------------------------

def test_the_c3_parser_is_untouched():
    assert c4.parse_source_date is c3.parse_source_date
    assert c3.parse_source_date("Rabu, 20 Maret 2024", "pada Rabu, 20 Maret 2024") is None
    assert c3.parse_source_date("Selasa", "Jakarta, Selasa") is None
    assert c3.parse_source_date("20 Maret 2024", "pada 20 Maret 2024") == {
        "iso": "2024-03-20", "precision": "DAY"}


def test_the_c4_parser_reads_the_same_calendar_forms_through_the_c3_parser():
    assert c4.parse_c4_date("Rabu, 20 Maret 2024", "pada Rabu, 20 Maret 2024") == {
        "iso": "2024-03-20", "precision": "DAY", "weekday": "WEDNESDAY",
        "weekday_consistent": True}
    assert c4.parse_c4_date("Selasa", "Jakarta, Selasa") == {
        "iso": "", "precision": "WEEKDAY", "weekday": "TUESDAY"}
    assert c4.parse_c4_date("Rabu, 20 Maret 2024", "KPU menetapkan hasil") is None


def test_the_weekday_table_covers_the_indonesian_and_the_english_names():
    assert c4.WEEKDAYS["rabu"] == "WEDNESDAY"
    assert c4.WEEKDAYS["jum'at"] == "FRIDAY"
    assert c4.WEEKDAYS["ahad"] == "SUNDAY"
    assert c4.WEEKDAYS["wednesday"] == "WEDNESDAY"
    assert set(c4.WEEKDAYS.values()) == set(c4.WEEKDAY_ORDER)


def test_minggu_is_a_weekday_only_when_it_prefixes_a_date():
    assert c4._split_weekday("Minggu, 20 Maret 2024") == ("SUNDAY", "20 Maret 2024")
    assert c4._split_weekday("minggu") == ("", "minggu")
    assert c4.parse_c4_date("minggu", "pekan depan minggu") is None


# --- the bracketed weekday form ------------------------------------------------------------

BRACKET_POST = ("Hal tersebut diungkap Ketua Bawaslu saat ditanya Hakim Mahkamah Konstitusi "
                "dalam sidang di Gedung MK, Jakarta, Rabu (23/9/2026) malam.")


def test_the_bracketed_weekday_form_is_read_as_its_bare_form():
    """``Rabu (23/9/2026)`` states what ``Rabu, 23/9/2026`` states; the brackets change nothing."""
    assert c4.parse_c4_date("Rabu (23/9/2026)", BRACKET_POST) == {
        "iso": "2026-09-23", "precision": "DAY", "weekday": "WEDNESDAY",
        "weekday_consistent": True}
    assert c4.parse_c4_date("Rabu (23/9/2026)", BRACKET_POST) == c4.parse_c4_date(
        "Rabu, 23/9/2026", "pada Rabu, 23/9/2026")


def test_a_bracketed_date_with_no_weekday_invents_no_weekday():
    parsed = c4.parse_c4_date("(23/9/2026)", "pada (23/9/2026)")
    assert parsed == {"iso": "2026-09-23", "precision": "DAY"}
    assert "weekday" not in parsed


def test_a_bracketed_weekday_that_contradicts_its_date_is_reported_not_repaired():
    post = "Penetapan hasil dilakukan pada Rabu (24/9/2026)."
    diagnostics = []
    row = c4._date_row({"value": "Rabu (24/9/2026)", "quote": "pada Rabu (24/9/2026)",
                        "kind": "EVENT_DATE"}, post, diagnostics)
    assert row["iso"] == "2026-09-24"
    assert row["weekday"] == "WEDNESDAY"
    assert row["weekday_consistent"] is False
    assert codes(diagnostics) == ["C4_DATE_WEEKDAY_MISMATCH"]


def test_a_weekday_alone_never_borrows_the_date_written_beside_it():
    """The row states ``Rabu``; the bracketed date in the same sentence is not its own."""
    row = c4._date_row({"value": "Rabu", "quote": "Jakarta, Rabu (23/9/2026) malam",
                        "kind": "HEARING_DATE"}, BRACKET_POST)
    assert row["precision"] == "WEEKDAY"
    assert row["weekday"] == "WEDNESDAY"
    assert row["iso"] == ""


def test_a_relative_word_with_a_bracketed_date_is_still_not_a_stated_date():
    assert c4.parse_c4_date("kemarin (23/9/2026)", "Rapat digelar kemarin (23/9/2026).") is None


def test_a_bracketed_date_the_post_does_not_state_is_refused():
    with pytest.raises(ValueError):
        c4._date_row({"value": "Rabu (23/9/2026)", "quote": "pada Rabu malam",
                      "kind": "HEARING_DATE"}, "Sidang digelar di Jakarta pada Rabu malam.")


def test_the_brackets_are_removed_only_when_they_wrap_the_whole_remainder():
    assert c4._unbracketed("(23/9/2026)") == "23/9/2026"
    assert c4._unbracketed("(23/9/2026) malam") == ""
    assert c4._unbracketed("23/9/2026") == ""


def test_the_c3_parser_still_reads_no_bracketed_form():
    assert c3.parse_source_date("(23/9/2026)", "pada (23/9/2026)") is None
    assert c3.parse_source_date("Rabu (23/9/2026)", BRACKET_POST) is None
    assert c3.parse_source_date("23/9/2026", "pada (23/9/2026)") == {
        "iso": "2026-09-23", "precision": "DAY"}


# --- the version -------------------------------------------------------------------------

def test_the_date_checks_version_is_recorded_in_the_identifiers_and_the_context():
    assert c4.DATE_CHECKS_VERSION == "C4_DATE_CHECKS_20261228_2"
    assert c4.identifiers()["date_checks"] == c4.DATE_CHECKS_VERSION
    context = validated(BY_KEY["R-01"])[0]
    assert context["date_checks_version"] == c4.DATE_CHECKS_VERSION


def test_the_preflight_loads_and_drift_checks_the_date_checks_version():
    report = c4l.preflight()
    assert report["loaded"]["date_checks"] == c4.DATE_CHECKS_VERSION
    assert c4l.EXPECTED_DATE_CHECKS == c4.DATE_CHECKS_VERSION
    assert report["problems"] == []


def test_the_canary_expects_the_date_checks_version_and_reports_it():
    module = canary()
    assert module.EXPECTED["date_checks"] == c4.DATE_CHECKS_VERSION
    plan = module._prepare(None, json.loads(
        (BACKEND / "app" / "ai_test_set_v5_dataset.json").read_text(encoding="utf-8")))["plan"]
    assert plan["date_checks"] == c4.DATE_CHECKS_VERSION
    assert plan["identifier_drift"] == {}


def test_the_cache_identity_names_the_date_checks_version():
    identity = c4_route.cache_identity()
    assert identity["date_checks"] == c4.DATE_CHECKS_VERSION
    report = c4_route.preflight()
    assert report["loaded"]["cache_identity"]["date_checks"] == c4.DATE_CHECKS_VERSION
    assert report["problems"] == []


# --- the frozen V5-079 reference ---------------------------------------------------------

def frozen_context():
    record = frozen()
    post = record["snapshot"]["text_content"]
    quotes = {"Rabu, 20 Maret 2024": "pada Rabu, 20 Maret 2024", "Selasa": "Jakarta, Selasa"}
    dates = [{"value": row["value"], "quote": quotes[row["value"]], "kind": row["kind"]}
             for row in record["expected"]["dates"]]
    assert all(row["quote"] in post for row in dates)
    return record, post, {"locations": [], "activities": [], "dates": dates,
                          "event_anchor": None,
                          "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                          "anchor_note": "reference dates only", **SUMMARY}


def test_the_frozen_reference_is_unchanged_and_still_names_two_date_rows():
    record = frozen()
    post = record["snapshot"]["text_content"]
    assert artifact()["content_fingerprint"] == record["snapshot"]["content_fingerprint"]
    assert record["ground_truth"]["status"] == "FROZEN"
    assert record["expected"]["dates"] == [
        {"value": "Rabu, 20 Maret 2024", "kind": "EVENT_DATE"},
        {"value": "Selasa", "kind": "HEARING_DATE"}]
    assert "pada Rabu, 20 Maret 2024" in post
    assert "Jakarta, Selasa" in post


def test_the_frozen_reference_dates_now_pass_the_deterministic_pipeline():
    record, post, context = frozen_context()
    diagnostics = []
    out = c4.validate_phase1_c4(answer(context, post), post, None, diagnostics)
    kept = {row["value"]: row for row in out["context"]["dates"]}
    assert set(kept) == {"Rabu, 20 Maret 2024", "Selasa"}
    assert {value: row["kind"] for value, row in kept.items()} == {
        row["value"]: row["kind"] for row in record["expected"]["dates"]}
    assert canonical(kept["Rabu, 20 Maret 2024"]) == {
        "iso": "2024-03-20", "precision": "DAY", "weekday": "WEDNESDAY",
        "weekday_consistent": True}
    assert canonical(kept["Selasa"]) == {
        "iso": "", "precision": "WEEKDAY", "weekday": "TUESDAY"}
    assert out["context"]["incident_dates"] == []
    assert "C4_DATE_REJECTED" not in codes(diagnostics)
    assert "C4_DATE_WEEKDAY_MISMATCH" not in codes(diagnostics)
    assert "C4_INCIDENT_DATE_UNSUPPORTED" not in codes(diagnostics)


def test_the_frozen_reference_dates_now_match_the_canary_comparison():
    record, post, context = frozen_context()
    out = c4.validate_phase1_c4(answer(context, post), post)
    actual = {"dates": [{"value": row["value"], "kind": row["kind"]}
                        for row in out["context"]["dates"]]}
    checks = [row for row in canary()._compare({"dates": record["expected"]["dates"]}, actual)
              if row["field"] == "dates"]
    assert [row["status"] for row in checks] == ["MATCH"]
