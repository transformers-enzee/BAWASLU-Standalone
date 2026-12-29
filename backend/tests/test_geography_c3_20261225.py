"""Offline checks for the C3 geographic baseline. No provider, database or network IO.

Covers the resolver (province first, longest match, aliases, ambiguity, UNKNOWN, several
provinces), the C3 contract (roles, typed dates, derived geography, out-of-scope parity),
the V4-01 development regression fixture, and the evaluation-only metrics.
"""
import json
from pathlib import Path

import pytest

from app import ai_test_set_geography_20261225 as metrics
from app import assessment_context_c3_20261225 as c3
from app import benchmark_private_20261229 as benchmark
from app import geography_resolution_20261225 as geo
from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED
from app.assessment_registry_cache_20261207 import DraftRegistryCache

BACKEND = Path(__file__).resolve().parents[1]
FIXTURE = BACKEND / "tests" / "fixtures" / "v4_01_c3_answer_20261225.json"


def v4_01_source():
    """The V4-01 post, from the restricted private benchmark store, or a skip without it.

    The tracked V4 file is a public manifest with no post text, and there is no public copy to
    fall back to; only the V4-01 regression depends on the store.
    """
    try:
        return benchmark.texts("BAWASLU_AI_TEST_SET_V4")["V4-01"]
    except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
        pytest.skip("private benchmark store unavailable: %s" % exc)


def answer(context, relevant=True, quote=""):
    """A minimal valid C3 wire answer around a context block."""
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    support = []
    if relevant:
        states["ER01"] = "Y"
        support.append({"ref": "ER01", "reason_en": "Electoral supervision",
                        "reason_id": "Pengawasan pemilu", "quote": quote})
    return {"contract": c3.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": support, "context": context}


def context_of(locations, dates=None, anchor=None, summary="A post."):
    return {"locations": locations, "activities": [], "dates": dates or [],
            "event_anchor": anchor, "summary_en": summary, "summary_id": "Ringkasan.",
            "clues": []}


def place(mention, quote, role, province=""):
    return {"mention": mention, "quote": quote, "role": role, "province": province}


# --- contract identity ---------------------------------------------------------------

def test_the_c3_pair_is_versioned_apart_from_c2():
    identifiers = c3.identifiers()
    assert identifiers["wire_contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert identifiers["contract"] == "LAYER1_20261225_COMPACT_4"
    assert identifiers["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    assert c3.wire_schema()["properties"]["contract"]["enum"] == ["PHASE1_CONTEXT_20261225_C3"]


def test_the_schema_carries_the_six_roles_and_typed_dates():
    schema = c3.wire_schema()
    properties = schema["properties"]["context"]["properties"]
    roles = properties["locations"]["items"]["properties"]["role"]["enum"]
    assert roles == sorted(["INCIDENT_LOCATION", "AFFECTED_LOCATION", "ACTIVITY_LOCATION",
                            "INSTITUTIONAL_JURISDICTION", "MENTION_ONLY", "PUBLISHER"])
    assert "incident_date" not in properties
    assert properties["dates"]["items"]["properties"]["kind"]["enum"] == sorted(c3.DATE_KINDS)
    assert "dates" in schema["properties"]["context"]["required"]


# --- resolver ------------------------------------------------------------------------

@pytest.mark.parametrize("mention,province,regency", [
    ("Kabupaten Padang Pariaman", "13", "13.05"),
    ("Padang Pariaman", "13", "13.05"),
    ("Kab. Padang Pariaman", "13", "13.05"),
    ("Kota Surakarta", "33", "33.72"),
    ("Solo", "33", "33.72"),
    ("Denpasar", "51", "51.71"),
    ("Jakarta Selatan", "31", "31.74"),
])
def test_registry_resolution_examples(mention, province, regency):
    place_row = geo.resolve_place(mention, mention)
    assert (place_row["province_code"], place_row["regency_city_code"]) == (province, regency)
    assert place_row["basis"] == geo.REGISTRY_DERIVED
    assert place_row["province_name_id"]


def test_a_short_alias_never_matches_inside_a_longer_place_name():
    """Padang Toboh is a village: it must not become Kota Padang."""
    assert geo.resolve_place("TPS 05 Padang Toboh Ulakan Kecamatan Ulakan",
                             "TPS 05 Padang Toboh Ulakan Kecamatan Ulakan")["basis"] == geo.UNKNOWN
    assert geo.resolve_place("Kantor Bawaslu Kabupaten Padang Pariaman",
                             "Kantor Bawaslu Kabupaten Padang Pariaman")["regency_city_code"] == "13.05"


def test_ambiguous_name_keeps_the_province_and_marks_the_regency():
    place_row = geo.resolve_place("Tangerang", "Tangerang")
    assert place_row["province_code"] == "36"
    assert place_row["regency_city_code"] == ""
    assert place_row["ambiguity"] == "AMBIGUOUS_REGENCY"


def test_a_registry_derived_province_is_never_reported_as_explicit():
    derived = geo.resolve_place("Kabupaten Padang Pariaman", "Kabupaten Padang Pariaman")
    assert derived["basis"] == geo.REGISTRY_DERIVED
    explicit = geo.resolve_place("Bawaslu Sumatera Barat", "Bawaslu Sumatera Barat",
                                "Sumatera Barat")
    assert explicit["basis"] == geo.EXPLICIT
    assert explicit["province_code"] == "13"


def test_several_provinces_are_preserved_and_never_picked():
    source = "Bawaslu Kota Surakarta dan Bawaslu Kota Denpasar menyampaikan hal itu."
    geography = geo.attribute_geography([
        place("Kota Surakarta", "Kota Surakarta", "MENTION_ONLY"),
        place("Kota Denpasar", "Kota Denpasar", "MENTION_ONLY"),
        place("Kecamatan Nan Sabaris", "Kecamatan Nan Sabaris", "MENTION_ONLY"),
    ], source)
    assert [row["province_code"] for row in geography["provinces"]] == ["33", "51"]
    assert geography["multi_province"] is True
    assert geography["unknown_locations"] == ["Kecamatan Nan Sabaris"]
    assert geography["event_provinces"] == []


def test_a_post_level_scan_supplies_a_province_but_never_a_regency_or_an_incident():
    source = "Saran perbaikan disampaikan di wilayah Kabupaten Padang Pariaman, Selasa."
    rows = [place("Kecamatan Nan Sabaris", "Kecamatan Nan Sabaris", "MENTION_ONLY")]
    geography = geo.attribute_geography(rows, source)
    row = geography["locations"][0]
    assert (row["province_code"], row["regency_city_code"]) == ("13", "")
    assert row["derived_from"] == "POST_LEVEL"
    assert geography["event_provinces"] == []


def test_a_place_no_registry_row_covers_is_unknown_not_guessed():
    geography = geo.attribute_geography(
        [place("Nagari Pauh Kambar", "Nagari Pauh Kambar", "INCIDENT_LOCATION")],
        "Nagari Pauh Kambar mengadakan rapat.")
    assert geography["locations"][0]["basis"] == geo.UNKNOWN
    assert geography["locations"][0]["province_code"] == ""
    assert geography["event_provinces"] == []


# --- dates ---------------------------------------------------------------------------

@pytest.mark.parametrize("value,quote,iso,precision", [
    ("29/9/2026", "pada 29/9/2026", "2026-09-29", "DAY"),
    ("20/2/2024", "Selasa(20/2/2024)", "2024-02-20", "DAY"),
    ("2023-09-11", "sejak 2023-09-11", "2023-09-11", "DAY"),
    ("11 September 2023", "pada 11 September 2023", "2023-09-11", "DAY"),
    ("September 2023", "minimal sejak September 2023", "2023-09", "MONTH"),
    ("2023", "sepanjang 2023", "2023", "YEAR"),
])
def test_numeric_and_named_dates_are_read_day_first(value, quote, iso, precision):
    assert c3.parse_source_date(value, quote) == {"iso": iso, "precision": precision}


@pytest.mark.parametrize("value,quote", [
    ("31/2/2026", "pada 31/2/2026"),
    ("kemarin", "kemarin pagi"),
    ("2026", "tahun 2027"),
])
def test_a_date_the_post_does_not_support_is_refused(value, quote):
    assert c3.parse_source_date(value, quote) is None


def test_incident_dates_are_separated_from_publication_and_hearing_dates():
    source = ("Rapat digelar 3/3/2026 lalu diberitakan 4/3/2026, sidang pada 5 Maret 2026. "
              "Peristiwa itu terjadi pada 1/3/2026.")
    dates = [{"value": "3/3/2026", "quote": "Rapat digelar 3/3/2026", "kind": "EVENT_DATE"},
             {"value": "4/3/2026", "quote": "diberitakan 4/3/2026", "kind": "PUBLICATION_DATE"},
             {"value": "5 Maret 2026", "quote": "sidang pada 5 Maret 2026", "kind": "HEARING_DATE"}]
    context = c3.validate_context_c3(context_of([], dates=dates), source)
    assert context["incident_dates"] == []
    assert [row["kind"] for row in context["dates"]] == ["EVENT_DATE", "PUBLICATION_DATE",
                                                         "HEARING_DATE"]
    dates.append({"value": "1/3/2026", "quote": "terjadi pada 1/3/2026", "kind": "INCIDENT_DATE"})
    context = c3.validate_context_c3(context_of([], dates=dates), source)
    assert [row["iso"] for row in context["incident_dates"]] == ["2026-03-01"]


# --- V4-01 development regression ----------------------------------------------------

def test_v4_01_keeps_the_affected_polling_places_and_derives_the_province():
    """A development regression fixture, not independent validation of C3."""
    source = v4_01_source()
    parsed = json.loads(FIXTURE.read_text(encoding="utf-8"))
    diagnostics = []
    result = c3.validate_phase1_c3(parsed, source, DraftRegistryCache(), diagnostics)
    context = result["context"]
    geography = context["geography"]

    roles = {row["mention"]: row["role"] for row in context["locations"]}
    polling = [mention for mention in roles if mention.startswith("TPS ")]
    assert len(polling) == 3
    assert {roles[mention] for mention in polling} == {"AFFECTED_LOCATION"}
    assert roles["Kantor Bawaslu Kabupaten Padang Pariaman"] == "INSTITUTIONAL_JURISDICTION"
    assert "INCIDENT_LOCATION" not in roles.values()

    assert [(row["province_code"], row["province_name_id"], row["basis"])
            for row in geography["provinces"]] == [("13", "Sumatera Barat", geo.REGISTRY_DERIVED)]
    assert geography["affected_provinces"] == ["13"]
    assert geography["jurisdiction_provinces"] == ["13"]
    assert geography["event_provinces"] == []
    assert geography["unknown_locations"] == []
    office = next(row for row in geography["locations"]
                  if row["mention"] == "Kantor Bawaslu Kabupaten Padang Pariaman")
    assert office["role"] == "INSTITUTIONAL_JURISDICTION"

    # The recommendation stays a recommendation: no incident location, no violation type.
    assert result["assessment"]["possible_types"] == []
    assert result["phase2_plan"] is None and result["phase2_enabled"] is False


def test_v4_01_keeps_the_press_conference_date_out_of_the_incident():
    source = v4_01_source()
    parsed = json.loads(FIXTURE.read_text(encoding="utf-8"))
    context = c3.validate_phase1_c3(parsed, source, DraftRegistryCache(), [])["context"]
    assert [(row["value"], row["kind"], row["iso"]) for row in context["dates"]] == [
        ("20/2/2024", "EVENT_DATE", "2024-02-20")]
    assert context["incident_dates"] == []
    assert context["event_anchor"]["value"].startswith("potensi untuk di lakukan")


def test_an_irrelevant_post_cannot_report_electoral_geography():
    source = "Harga cabai naik di Kota Surakarta bulan ini."
    parsed = answer(context_of([place("Kota Surakarta", "Kota Surakarta", "AFFECTED_LOCATION")],
                               dates=[{"value": "bulan ini", "quote": "bulan ini",
                                       "kind": "EVENT_DATE"}]),
                    relevant=False, quote="Harga cabai")
    result = c3.validate_phase1_c3(parsed, source, DraftRegistryCache(), [])
    assert result["assessment"]["relevance"]["relevance"] == "IRRELEVANT"
    assert result["context"]["locations"] == []
    assert result["context"]["geography"]["provinces"] == []
    assert {item["field"] for item in result["context"]["rejected_unsupported"]} == {"locations"}


# --- evaluation-only metrics ---------------------------------------------------------

def test_geography_metrics_score_provinces_regencies_roles_and_unknown():
    expected = {"provinces": ["13"], "regencies": ["13.05"],
                "roles": [{"mention": "Padang Pariaman", "role": "AFFECTED_LOCATION"}]}
    actual = {"provinces": [{"province_code": "13", "basis": "REGISTRY_DERIVED"}],
              "locations": [{"mention": "Padang Pariaman", "role": "AFFECTED_LOCATION",
                             "province_code": "13", "regency_city_code": "13.05",
                             "basis": "REGISTRY_DERIVED"}]}
    measured = metrics.measure(expected, actual)
    assert measured["provinces"]["recall"] == 1.0 and measured["provinces"]["precision"] == 1.0
    assert measured["regencies"]["recall"] == 1.0
    assert measured["roles"]["accuracy"] == 1.0
    assert measured["unknown"]["correct"] is True
    assert measured["attribution"]["locations"]["REGISTRY_DERIVED"] == 1
    assert measured["attribution"]["locations"]["EXPLICIT"] == 0


def test_an_unsupported_province_is_a_false_positive_and_unknown_is_a_correct_answer():
    guessed = {"provinces": [{"province_code": "31", "basis": "REGISTRY_DERIVED"}],
               "locations": [{"mention": "Jakarta", "role": "MENTION_ONLY",
                              "province_code": "31", "basis": "REGISTRY_DERIVED"}]}
    measured = metrics.measure({"provinces": [], "unknown": True}, guessed)
    assert measured["provinces"]["false_positive"] == 1
    assert measured["unknown"]["correct"] is False
    correct = metrics.measure({"provinces": [], "unknown": True},
                              {"provinces": [], "locations": []})
    assert correct["unknown"]["correct"] is True


def test_the_geographic_metrics_are_their_own_versions():
    assert metrics.GEOGRAPHY_METRIC_VERSION == "AI_TEST_SET_GEOGRAPHY_20261225_1"
    assert metrics.CANDIDATE_METRIC_VERSION == "AI_TEST_SET_CANDIDATES_20261225_1"


def test_candidate_extraction_is_conditional_and_a_missing_candidate_is_not_a_miss():
    assert metrics.candidate_scores([], [])["status"] == "NOT_APPLICABLE"
    scored = metrics.candidate_scores(
        [{"mention": "Azwar Mardin", "involvement": "EVENT_PARTICIPANT"}],
        [{"mention": "Azwar Mardin", "involvement": "EVENT_PARTICIPANT"}])
    assert scored["applicable"] is True and scored["recall"] == 1.0
    assert scored["involvement_accuracy"] == 1.0


def test_aggregate_reports_micro_precision_and_recall_apart_from_the_dimensions():
    rows = [metrics.measure({"provinces": ["13"]},
                            {"provinces": [{"province_code": "13"}], "locations": []}),
            metrics.measure({"provinces": ["51"]},
                            {"provinces": [{"province_code": "13"}], "locations": []})]
    totals = metrics.aggregate(rows)
    assert totals["provinces"]["true_positive"] == 1
    assert totals["provinces"]["false_positive"] == 1
    assert totals["provinces"]["false_negative"] == 1
    assert "relevance" not in totals
