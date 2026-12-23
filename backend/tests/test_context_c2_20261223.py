"""Offline checks for the C2 context contract. No provider request is sent.

Pins the four things C2 must guarantee:

* an approximate date (month and year, or a year alone) is carried without inventing a day,
  and an exact day stays exact;
* a date belongs to a claimed event, and a date that cannot be validated is dropped with
  its reason named;
* the fallback category never becomes a screened violation type, while a reported event
  still survives without one;
* the wire contract, prompt and strict schema are versioned, and C1 stays untouched.
"""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from app import ai_test_set_v1 as testset
from app import assessment_context_c2_20261223 as c2
from app import assessment_diagnostics_20261223 as diagnostics
from app import assessment_layer1_20261209 as layer1
from app.assessment_layer1_compact_20261223 import (
    COMPACT_CONTRACT, validate_strict_schema,
)
from app.assessment_methodology_20261207 import BR, ER
from app.assessment_phase1_contract_20261207 import NAMED
from app.assessment_registry_cache_20261207 import DraftRegistryCache
from app.incident_date_precision_20261223 import (
    PRECISION_DAY, PRECISION_MONTH, PRECISION_YEAR, parse_precision, uncertainty_before,
)

CACHE = DraftRegistryCache()
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ai_test_set_v3_recorded_round1.json"
DATASET = Path(__file__).resolve().parents[1] / "app" / "ai_test_set_v3_dataset.json"
TEXT = ("BAWASLU di hack, minimal sejak september 2023 oh... namanya kan Badan Pengawas Pemilu. "
        "Mungkin dekat2 pemilu 2024 bawaslu baru bersih2 dari serangan hacker")


def packet(others="YNY", others_quotes=False, context=None):
    states = {code: "N" for code in ER + BR}
    states["ER01"] = "Y"
    states.update({code: "NNNN" for code in NAMED})
    support = [{"ref": "ER01", "reason_en": "names the electoral body",
                "reason_id": "menyebut badan pemilu", "quote": "Badan Pengawas Pemilu"}]
    if others_quotes:
        support += [
            {"ref": "others.specific_conduct", "reason_en": "names the act",
             "reason_id": "menyebut perbuatan", "quote": "BAWASLU di hack"},
            {"ref": "others.in_scope", "reason_en": "electoral body",
             "reason_id": "badan pemilu", "quote": "Badan Pengawas Pemilu"},
            {"ref": "others.not_covered", "reason_en": "no listed type",
             "reason_id": "tidak ada jenis", "quote": "BAWASLU di hack"}]
    return {"contract": c2.WIRE_CONTRACT, "states": states, "others": others,
            "support": support, "context": context or context_row()}


def context_row(date=True, about="BAWASLU di hack", anchor=True, value="september 2023"):
    return {"locations": [], "activities": [],
            "incident_date": ({"value": value, "quote": "minimal sejak september 2023",
                               "about": about} if date else None),
            "event_anchor": ({"value": "BAWASLU di hack", "quote": "BAWASLU di hack"}
                             if anchor else None),
            "summary_en": "s", "summary_id": "s", "clues": []}


class TestDatePrecision:
    def test_a_month_and_year_keeps_its_precision(self):
        assert parse_precision("september 2023", "minimal sejak september 2023") == \
            (PRECISION_MONTH, "2023-09", False)

    def test_a_value_is_matched_verbatim(self):
        with pytest.raises(ValueError):
            parse_precision("September 2023", "minimal sejak september 2023")

    def test_a_year_alone_stays_a_year(self):
        assert parse_precision("2023", "sejak 2023") == (PRECISION_YEAR, "2023", False)

    def test_an_exact_day_is_exact(self):
        assert parse_precision("11 September 2023", "pada 11 September 2023") == \
            (PRECISION_DAY, "2023-09-11", True)

    def test_a_value_must_be_a_verbatim_part_of_its_quote(self):
        with pytest.raises(ValueError):
            parse_precision("September 2024", "minimal sejak september 2023")

    def test_an_unrecognisable_span_is_reported_not_truncated(self):
        with pytest.raises(ValueError):
            parse_precision("minimal sejak", "minimal sejak september 2023")

    def test_the_uncertainty_words_are_preserved(self):
        assert uncertainty_before("minimal sejak september 2023", "september 2023") == \
            "minimal sejak"


class TestV301:
    def test_the_approximate_breach_date_survives(self):
        found = []
        result = c2.validate_compact_phase1_c2(packet(), TEXT, CACHE, found)
        date = result["context"]["incident_date"]
        assert date["precision"] == PRECISION_MONTH
        assert date["iso"] == "2023-09"
        assert date["uncertainty"] == "minimal sejak"
        assert date["establishes_date"] is False, "an approximate date is not a moment"
        assert date["about"] == "BAWASLU di hack"
        actual = testset._actual(result, TEXT)
        assert actual["incident"] == "ASSERTED", "the reported event must not disappear"
        assert actual["violation"] == "NONE", "a breach claim is not a screened violation"
        assert "V99" not in actual["possible_types"]

    def test_a_date_without_a_claimed_event_is_named(self):
        found = []
        result = c2.validate_compact_phase1_c2(packet(context=context_row(about="")),
                                               TEXT, CACHE, found)
        codes = [item["code"] for item in found]
        assert "DATE_WITHOUT_CLAIMED_EVENT" in codes
        assert result["context"]["incident_date"]["precision"] == PRECISION_MONTH

    def test_an_unusable_date_is_dropped_with_its_reason(self):
        found = []
        result = c2.validate_compact_phase1_c2(
            packet(context=context_row(anchor=False, value="minimal sejak")), TEXT, CACHE, found)
        dropped = [item for item in found if item["code"] == "INCIDENT_DATE_DROPPED"]
        assert dropped and dropped[0]["detail"], "the reason must be recorded, not just a count"
        assert result["context"]["incident_date"] is None
        assert testset._actual(result, TEXT)["incident"] == "NOT_ASSERTED"


class TestFallbackSemantics:
    def test_the_fallback_category_is_never_a_screened_violation(self):
        found = []
        result = c2.validate_compact_phase1_c2(packet(others="YYY", others_quotes=True),
                                               TEXT, CACHE, found)
        assert result["assessment"]["screening"]["V99"] == "POSSIBLE"
        assert result["assessment"]["possible_types"] == [], \
            "V99 must not enter the violation shortlist"
        assert result["assessment"]["unclassified_conduct"]["state"] == "POSSIBLE"
        actual = testset._actual(result, TEXT)
        assert actual["violation"] == "NONE"
        assert actual["incident"] == "ASSERTED", "the event survives without a violation type"

    def test_the_named_registry_still_shortlists(self):
        states = packet()["states"]
        states["V08"] = "YYYN"
        body = packet()
        body["states"] = states
        body["support"] = body["support"] + [
            {"ref": "V08.VS01", "reason_en": "gives money", "reason_id": "memberi uang",
             "quote": "BAWASLU di hack"},
            {"ref": "V08.VS02", "reason_en": "electoral body", "reason_id": "badan pemilu",
             "quote": "Badan Pengawas Pemilu"},
            {"ref": "V08.VS03", "reason_en": "stated", "reason_id": "tertulis",
             "quote": "BAWASLU di hack"}]
        result = c2.validate_compact_phase1_c2(body, TEXT, CACHE, [])
        assert "V08" in result["assessment"]["possible_types"]


class TestVersioning:
    def test_the_wire_contract_is_a_new_version(self):
        assert c2.wire_schema()["properties"]["contract"]["enum"] == [c2.WIRE_CONTRACT]
        assert c2.WIRE_CONTRACT != COMPACT_CONTRACT

    def test_the_strict_schema_is_still_acceptable(self):
        assert validate_strict_schema(c2.strict_wire_schema()) == []

    def test_the_date_row_is_required_and_closed(self):
        node = c2.strict_wire_schema()["properties"]["context"]["properties"]["incident_date"]
        row = node["anyOf"][0]
        assert sorted(row["required"]) == ["about", "quote", "value"]
        assert row["additionalProperties"] is False

    def test_the_c1_pair_is_untouched(self):
        assert layer1.identifiers(True, False) == ("LAYER1_20261223_COMPACT_2",
                                                   "LAYER1_PROMPT_20261223_5")
        assert layer1.identifiers(True, True) == ("LAYER1_20261223_COMPACT_3",
                                                  "LAYER1_PROMPT_20261223_6")

    def test_the_prompt_note_states_the_three_precisions(self):
        assert "month with a year" in c2.DATE_NOTE and "year alone" in c2.DATE_NOTE
        assert "exact day" in c2.DATE_NOTE

    def test_a_c1_answer_is_not_accepted_as_c2(self):
        body = packet()
        body["contract"] = COMPACT_CONTRACT
        with pytest.raises(ValueError):
            c2.expand_c2(body)


class TestRecordedV3:
    """Recorded V3 answers revalidated under C2: no accepted classification moves."""

    @pytest.mark.parametrize("key", ["V3-03", "V3-04", "V3-05"])
    def test_the_recorded_payload_keeps_its_classification(self, key):
        recorded = json.loads(FIXTURE.read_text(encoding="utf-8"))["posts"][key]
        text = next(t["snapshot"]["text_content"] for t in
                    json.loads(DATASET.read_text(encoding="utf-8"))["tests"]
                    if t["key"] == key)
        before = testset._actual(recorded, text)
        after = testset._actual(c2.revalidate_c2(copy.deepcopy(recorded), text, CACHE), text)
        for field in ("relevance", "violation", "incident", "geography", "evidence", "legal"):
            assert after[field] == before[field], "%s moved for %s" % (field, key)


class TestDiagnostics:
    def test_a_record_is_written_outside_the_repository_without_the_post(self, tmp_path,
                                                                          monkeypatch):
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
        monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
        where = diagnostics.record(
            source=TEXT, contract=c2.WIRE_CONTRACT, prompt_version="LAYER1_PROMPT_TEST",
            schema_mode="STRICT_JSON_SCHEMA", ok=True, raw={"states": {"ER01": "Y"}},
            validated={"assessment": {"screening_evidence": {"V08": "BAWASLU di hack"}}},
            diagnostics=[{"code": "INCIDENT_DATE_DROPPED", "path": "incident_date",
                          "detail": "date value is not an exact day"}])
        assert where and Path(where["file"]).exists()
        body = Path(where["file"]).read_text(encoding="utf-8")
        assert TEXT not in body, "post content must not be copied into the diagnostic store"
        assert hashlib.sha256(TEXT.encode("utf-8")).hexdigest() in body
        entry = json.loads(body.splitlines()[-1])
        assert entry["prompt_version"] == "LAYER1_PROMPT_TEST"
        assert entry["rejected"][0]["code"] == "INCIDENT_DATE_DROPPED"
        assert entry["evidence_refs"] == [{"field": "V08", "quote": "BAWASLU di hack"}]

    def test_a_downgrade_names_its_field_reference_reason_and_states(self):
        found = []
        c2.validate_compact_phase1_c2(packet(others="YYY"), TEXT, CACHE, found)
        rows = [item for item in found if item["code"] == "YES_DOWNGRADED_TO_UNDETERMINED"]
        assert rows
        row = rows[0]
        assert row["field"] == "others.specific_conduct"
        assert row["reference"] == "others.specific_conduct"
        assert row["reason"] == "no supporting quote supplied"
        assert row["original_state"] == "YES"
        assert row["final_state"] == "UNDETERMINED"
        assert "original YES" in row["detail"]

    def test_a_downgrade_names_a_quote_that_is_not_in_the_post(self):
        body = packet(others="YYY")
        body["support"] = body["support"] + [
            {"ref": "others.specific_conduct", "reason_en": "x", "reason_id": "y",
             "quote": "tidak ada di dalam postingan"}]
        found = []
        c2.validate_compact_phase1_c2(body, TEXT, CACHE, found)
        row = next(item for item in found
                   if item["code"] == "YES_DOWNGRADED_TO_UNDETERMINED"
                   and item["reference"] == "others.specific_conduct")
        assert row["reason"] == "quote is not a verbatim part of the post"

    def test_the_stored_record_keeps_the_downgrade_detail(self, tmp_path, monkeypatch):
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
        monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
        found = []
        c2.validate_compact_phase1_c2(packet(others="YYY"), TEXT, CACHE, found)
        diagnostics.record(source=TEXT, contract=c2.WIRE_CONTRACT, prompt_version="p",
                           schema_mode="STRICT_JSON_SCHEMA", ok=True, diagnostics=found)
        entry = json.loads((tmp_path / diagnostics.FILE_NAME).read_text().splitlines()[-1])
        row = next(item for item in entry["rejected"]
                   if item["code"] == "YES_DOWNGRADED_TO_UNDETERMINED")
        assert row["reference"] == "others.specific_conduct"
        assert row["reason"] == "no supporting quote supplied"
        assert row["original_state"] == "YES"
        assert row["final_state"] == "UNDETERMINED"

    def test_the_store_keeps_only_the_newest_entries(self, tmp_path, monkeypatch):
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
        monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS_MAX_ENTRIES", "2")
        for index in range(4):
            diagnostics.record(source=TEXT, contract="c", prompt_version="p%d" % index,
                               schema_mode="m", ok=True)
        lines = (tmp_path / diagnostics.FILE_NAME).read_text(encoding="utf-8").splitlines()
        assert len(lines) == 2
        assert json.loads(lines[-1])["prompt_version"] == "p3"
        assert oct((tmp_path / diagnostics.FILE_NAME).stat().st_mode & 0o777) == "0o600"

    def test_an_entry_older_than_the_retention_window_is_dropped(self, tmp_path, monkeypatch):
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", "1")
        monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
        monkeypatch.setenv("BAWASLU_ASSESSMENT_DIAGNOSTICS_MAX_AGE_DAYS", "1")
        path = tmp_path / diagnostics.FILE_NAME
        path.write_text(json.dumps({"recorded_at": "2020-01-01T00:00:00",
                                    "prompt_version": "old"}) + "\n", encoding="utf-8")
        diagnostics.record(source=TEXT, contract="c", prompt_version="new",
                           schema_mode="m", ok=True)
        versions = [json.loads(line)["prompt_version"]
                    for line in path.read_text(encoding="utf-8").splitlines()]
        assert versions == ["new"]

    def test_no_application_module_publishes_the_diagnostic_store(self):
        app_dir = Path(__file__).resolve().parents[1] / "app"
        importers = sorted(path.name for path in app_dir.glob("*.py")
                           if "assessment_diagnostics_20261223" in
                           path.read_text(encoding="utf-8")
                           and path.name != "assessment_diagnostics_20261223.py")
        assert importers == ["assessment_layer1_20261209.py"], \
            "only the layer may write diagnostics; no API or export module reads it"

    def test_the_store_lives_outside_the_repository(self, monkeypatch):
        monkeypatch.delenv("BAWASLU_DURABLE_HISTORY_DIR", raising=False)
        root = Path(__file__).resolve().parents[2]
        store = diagnostics.directory().resolve()
        assert str(store).startswith("/data/")
        assert not str(store).startswith(str(root))

    def test_the_store_is_off_unless_enabled(self, tmp_path, monkeypatch):
        monkeypatch.delenv("BAWASLU_ASSESSMENT_DIAGNOSTICS", raising=False)
        monkeypatch.setenv("BAWASLU_DURABLE_HISTORY_DIR", str(tmp_path))
        assert diagnostics.record(source=TEXT, contract="c", prompt_version="p",
                                  schema_mode="m", ok=True) is None
        assert not (tmp_path / diagnostics.FILE_NAME).exists()
