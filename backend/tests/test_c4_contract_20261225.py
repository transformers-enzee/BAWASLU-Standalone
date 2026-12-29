"""Offline checks for the C4 event-understanding contract. No provider, database or network IO.

Twelve synthetic fixtures exercise the C4 typed event anchor: the class a post's anchor
belongs to, a null anchor when no substantive event exists, the difference between an event
and the communication activity that reported it, a proposed action that is not an incident,
a generic future election reference, court conduct versus a court proceeding, and the
demotions that keep a proposed action from becoming an established incident.

**These fixtures are not evidence of model accuracy.** The posts are synthetic, the C4
answers are written by hand, and no provider is called. A pass says the C4 contract, the
deterministic anchor checks, the date typing and the geographic roles behave as specified -
nothing about how well a model anchors events. The geographic checks are a non-regression
proof that C4 changes none of C3's geography.
"""
import json
from pathlib import Path

import pytest

from app import assessment_context_c3_20261225 as c3
from app import assessment_context_c4_20261225 as c4
from app import assessment_layer1_20261209 as layer1
from app import assessment_layer1_c3_20261225 as c3l
from app import assessment_layer1_c4_20261225 as c4l
from app import benchmark_private_20261229 as benchmark
from app import event_anchor_taxonomy_20261225 as taxonomy
from app import geography_resolution_20261225 as geo
from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED, validate_strict_schema

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "c4_event_anchor_regression_20261225.json"


def load():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


CASES = load()["cases"]
BY_KEY = {case["key"]: case for case in CASES}


def v4_01_post():
    """The V4-01 post, from the restricted private benchmark store, or a skip without it.

    The tracked V4 file is a public manifest with no post text, and there is no public copy to
    fall back to; only the two V4-01 demotion checks depend on the store.
    """
    try:
        return benchmark.texts("BAWASLU_AI_TEST_SET_V4")["V4-01"]
    except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
        pytest.skip("private benchmark store unavailable: %s" % exc)


def answer(context, post):
    """A minimal valid C4 wire answer around a context block."""
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    return {"contract": c4.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                         "reason_id": "Pengawasan pemilu", "quote": post[:15]}],
            "context": context}


def validated(case):
    return c4.validate_phase1_c4(answer(case["context"], case["post"]), case["post"])


def context_of(locations, dates=None, anchor=None, status=None, note="", activities=None):
    return {"locations": locations, "activities": activities or [], "dates": dates or [],
            "event_anchor": anchor, "anchor_status": status, "anchor_note": note,
            "summary_en": "A post.", "summary_id": "Sebuah pos.", "clues": []}


def place(mention, quote, role):
    return {"mention": mention, "quote": quote, "role": role, "province": ""}


def codes(diagnostics):
    return [row.get("code") for row in diagnostics or []]


# --- the loaded contract ----------------------------------------------------------------

def test_the_loaded_execution_pair_is_c4():
    report = c4l.preflight()
    assert report["problems"] == []
    loaded = report["loaded"]
    assert loaded["contract"] == "LAYER1_20261225_COMPACT_5"
    assert loaded["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert loaded["wire_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert loaded["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert loaded["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
    assert loaded["schema_contract"] == ["PHASE1_CONTEXT_20261225_C4"]
    assert loaded["prompt_contract_line"] is True
    assert loaded["prompt_has_anchor_note"] is True
    assert loaded["system_prompt_is_c4"] is True


def test_the_strict_schema_is_provider_valid_and_carries_the_anchor_vocabulary():
    strict = c4l.strict_layer1_schema()
    assert validate_strict_schema(strict) == []
    assert strict["properties"]["contract"]["enum"] == ["PHASE1_CONTEXT_20261225_C4"]
    properties = strict["properties"]["context"]["properties"]
    assert "incident_date" not in properties
    assert sorted(properties) == sorted(strict["properties"]["context"]["required"])
    assert properties["anchor_status"]["enum"] == sorted(c4.ANCHOR_STATUSES)
    assert properties["dates"]["items"]["properties"]["kind"]["enum"] == sorted(c4.DATE_KINDS)
    assert "STATEMENT_DATE" in c4.DATE_KINDS
    anchor = properties["event_anchor"]["anyOf"][0]
    assert anchor["properties"]["anchor_class"]["enum"] == sorted(c4.ANCHORABLE_CLASSES)
    assert set(anchor["required"]) == {"value", "quote", "anchor_class", "reported_via"}


def test_the_c4_roles_are_exactly_the_six_c3_roles():
    schema = c4l.layer1_schema()
    roles = schema["properties"]["context"]["properties"]["locations"]["items"][
        "properties"]["role"]["enum"]
    assert roles == sorted(c3.ROLE_ORDER)
    assert len(roles) == 6


def test_build_messages_assembles_the_c4_request():
    messages = c4l.build_messages("Contoh pos elektoral.")
    assert messages[0]["role"] == "system" and messages[1]["role"] == "user"
    assert c4l.C4_SYSTEM_MARKER in messages[0]["content"]
    assert "incident_date or event_anchor" not in messages[0]["content"]
    user = messages[1]["content"]
    assert "contract: PHASE1_CONTEXT_20261225_C4" in user
    for note in (c4.ANCHOR_NOTE, c4.ROLE_NOTE, c4.DATE_NOTE, c4.PROVINCE_NOTE):
        assert note.splitlines()[0] in user
    assert "PHASE1_CONTEXT_20261225_C3" not in user


def test_c1_c2_and_c3_identifiers_are_untouched():
    assert layer1.identifiers(True, True) == ("LAYER1_20261223_COMPACT_3",
                                              "LAYER1_PROMPT_20261223_6")
    assert layer1.identifiers(True, False) == ("LAYER1_20261223_COMPACT_2",
                                               "LAYER1_PROMPT_20261223_5")
    assert layer1.identifiers(False, False) == ("LAYER1_20261209_DRAFT_1",
                                                "LAYER1_PROMPT_20261223_2")
    assert c3.identifiers()["wire_contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert c3.identifiers()["contract"] == "LAYER1_20261225_COMPACT_4"
    assert c3.identifiers()["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    assert c3l.preflight()["problems"] == []


def test_the_c4_module_is_not_wired_into_a_frozen_contract_module():
    for module in (c3, c3l):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "assessment_context_c4" not in source
        assert "assessment_layer1_c4" not in source
    assert "event_anchor_taxonomy" not in Path(c4.__file__).read_text(encoding="utf-8")


# --- fixture hygiene ---------------------------------------------------------------------

def test_the_fixtures_are_synthetic_and_declare_their_own_evidence_status():
    document = load()
    assert document["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert document["contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert len(CASES) == 12
    assert len({case["key"] for case in CASES}) == 12


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_quote_in_a_fixture_is_verbatim_in_its_post(case):
    post = case["post"]
    for row in case["context"]["locations"]:
        assert row["quote"] in post and row["mention"] in row["quote"]
    for row in case["context"]["activities"]:
        assert row["quote"] in post and row["activity_quote"] in row["quote"]
    for row in case["context"]["dates"]:
        assert row["quote"] in post and row["value"] in row["quote"]
    anchor = case["context"]["event_anchor"]
    if anchor:
        assert anchor["quote"] in post and anchor["value"] in anchor["quote"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_fixture_declares_its_anchor_status_and_its_dates(case):
    assert case["expected_anchor_status"] in c4.ANCHOR_STATUSES
    assert isinstance(case["expected_incident_dates"], list)
    assert isinstance(case["forbidden_incident_dates"], list)
    assert isinstance(case["expected_date_kinds"], dict)
    assert case["notes"].strip()
    if case["expected_anchor"]:
        assert case["expected_anchor"]["anchor_class"] in c4.ANCHORABLE_CLASSES


# --- the typed anchor, per fixture -------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_the_anchor_survives_or_is_refused_exactly_as_the_fixture_declares(case):
    context = validated(case)["context"]
    expected = case["expected_anchor"]
    assert context["anchor_status"] == case["expected_anchor_status"]
    if expected is None:
        assert context["event_anchor"] is None
        return
    anchor = context["event_anchor"]
    assert anchor is not None
    assert anchor["value"] == expected["value"]
    assert anchor["anchor_class"] == expected["anchor_class"]
    assert anchor["anchor_class"] in c4.ANCHORABLE_CLASSES


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_a_rejected_anchor_is_kept_with_the_codes_that_refused_it(case):
    context = validated(case)["context"]
    rejected = [row for row in context.get("rejected_unsupported") or []
                if row.get("field") == "event_anchor"]
    if case["expected_anchor_status"] == "UNRESOLVED":
        assert rejected, "a refused anchor must stay visible in rejected_unsupported"
        assert rejected[0]["reason"] == "ANCHOR_CHECK_FAILED"
        assert rejected[0]["checks"] == case["expected_failed_checks"]
    else:
        assert rejected == []


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_no_fixture_date_crosses_into_an_incident_date(case):
    context = validated(case)["context"]
    incident = [row["iso"] for row in context["incident_dates"]]
    assert incident == case["expected_incident_dates"]
    for forbidden in case["forbidden_incident_dates"]:
        assert forbidden not in incident
        assert not any(row["value"] == forbidden
                       for row in context["dates"] if row["kind"] == "INCIDENT_DATE")


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_fixture_date_carries_the_kind_it_declares(case):
    kinds = {row["value"]: row["kind"] for row in validated(case)["context"]["dates"]}
    assert kinds == case["expected_date_kinds"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_geographic_roles_survive_the_fixture_unchanged(case):
    geography = validated(case)["context"]["geography"]
    buckets = {"event": geography["event_provinces"],
               "affected": geography["affected_provinces"],
               "activity": geography["activity_provinces"],
               "jurisdiction": geography["jurisdiction_provinces"]}
    assert buckets == case["expected_buckets"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_each_fixture_reports_the_diagnostics_it_declares(case):
    diagnostics = []
    c4.validate_phase1_c4(answer(case["context"], case["post"]), case["post"], None, diagnostics)
    assert codes(diagnostics) == case["expected_diagnostics"]


# --- the checks themselves ---------------------------------------------------------------

def test_a_reporting_activity_is_refused_however_long_it_is():
    for value in ("jumpa pers", "jumpa pers bersama awak media",
                  "konferensi pers di Kantor Bawaslu Kabupaten Bogor",
                  "merilis laporan pengawasan pemilu 2024"):
        checks = c4.anchor_checks({"value": value, "quote": value,
                                   "anchor_class": c4.FORMAL_ADMIN_EVENT,
                                   "reported_via": ""}, [])
        failed = [row["code"] for row in checks if row["result"] == c4.FAIL]
        assert "NOT_A_COMMUNICATION_ACTIVITY" in failed, value


def test_a_generic_election_reference_is_refused_and_a_named_event_is_not():
    assert c4.is_generic_reference("Pemilu 2029")
    assert c4.is_generic_reference("Pemilihan Umum 2024")
    assert not c4.is_generic_reference("Debat publik Pilkada Serentak 2024")
    checks = c4.anchor_checks({"value": "Pemilu 2029", "quote": "Menjelang Pemilu 2029",
                               "anchor_class": c4.NAMED_EVENT_REFERENCE,
                               "reported_via": ""}, [])
    assert [row["code"] for row in checks if row["result"] == c4.FAIL] == [
        "NOT_A_GENERIC_REFERENCE"]


def test_a_class_the_evidence_does_not_support_is_refused_not_guessed():
    checks = c4.anchor_checks({"value": "apel kesiapan pengawasan",
                               "quote": "menggelar apel kesiapan pengawasan di halaman kantor",
                               "anchor_class": c4.PROPOSED_ACTION, "reported_via": ""}, [])
    row = next(item for item in checks if item["code"] == "CLASS_SUPPORTED_BY_EVIDENCE")
    assert row["result"] == c4.FAIL


def test_a_class_cue_that_appears_only_in_the_quote_is_a_warning_not_a_rejection():
    checks = c4.anchor_checks({"value": "kegiatan pengawasan tahapan",
                               "quote": "kegiatan pengawasan tahapan dalam rapat pleno terbuka",
                               "anchor_class": c4.FORMAL_ADMIN_EVENT, "reported_via": ""}, [])
    assert not [row for row in checks if row["result"] == c4.FAIL]
    assert [row["code"] for row in checks if row["result"] == c4.WARN] == [
        "CLASS_SUPPORTED_BY_EVIDENCE"]


def test_reported_via_must_name_a_recorded_activity():
    activities = [{"mention": "jumpa pers", "quote": "jumpa pers", "activity_type":
                   "PUBLIC_STATEMENT", "activity_quote": "jumpa pers"}]
    linked = c4.anchor_checks({"value": "saran perbaikan yang berpotensi PSU",
                               "quote": "saran perbaikan yang berpotensi PSU",
                               "anchor_class": c4.PROPOSED_ACTION,
                               "reported_via": "jumpa pers"}, activities)
    assert not [row for row in linked if row["result"] == c4.FAIL]
    unlinked = c4.anchor_checks({"value": "saran perbaikan yang berpotensi PSU",
                                 "quote": "saran perbaikan yang berpotensi PSU",
                                 "anchor_class": c4.PROPOSED_ACTION,
                                 "reported_via": "konferensi pers"}, activities)
    assert [row["code"] for row in unlinked if row["result"] == c4.FAIL] == [
        "REPORTED_VIA_MATCHES_ACTIVITY"]
    warn = c4.anchor_checks({"value": "saran perbaikan yang berpotensi PSU",
                             "quote": "saran perbaikan yang berpotensi PSU",
                             "anchor_class": c4.PROPOSED_ACTION, "reported_via": ""}, activities)
    assert [row["code"] for row in warn if row["result"] == c4.WARN] == [
        "REPORTED_VIA_MATCHES_ACTIVITY"]


def test_the_character_floor_is_gone_and_c3_still_keeps_its_own():
    """C4 judges an anchor by its evidence, not by its length; C3 keeps its frozen rule."""
    source = "dugaan PSU di TPS 02 Nagari Pauh Kambar"
    short = {"value": "dugaan PSU", "quote": source, "anchor_class": c4.ALLEGED_CONDUCT,
             "reported_via": ""}
    kept = c4._anchor_row(short, source)
    assert kept["value"] == "dugaan PSU" and len(kept["value"]) < 12
    assert not [row for row in c4.anchor_checks(kept, []) if row["result"] == c4.FAIL]
    with pytest.raises(ValueError):
        c3._anchor_row({"value": "dugaan PSU", "quote": source}, source)


def test_an_anchor_with_a_contradictory_status_is_reported_not_trusted():
    diagnostics = []
    anchor, status, _note, _checks, _rejected = c4.resolve_anchor(
        {"value": "penetapan DPT", "quote": "penetapan DPT", "anchor_class":
         c4.FORMAL_ADMIN_EVENT, "reported_via": ""}, c4.NO_QUALIFYING, "", [], diagnostics)
    assert anchor is not None and status == c4.ANCHORED
    assert "C4_ANCHOR_STATUS_CONTRADICTION" in codes(diagnostics)
    diagnostics = []
    anchor, status, _note, _checks, _rejected = c4.resolve_anchor(
        None, c4.ANCHORED, "", [], diagnostics)
    assert anchor is None and status == c4.NO_QUALIFYING
    assert "C4_ANCHOR_STATUS_CONTRADICTION" in codes(diagnostics)


# --- date and role demotion --------------------------------------------------------------

def test_a_statement_date_typed_as_an_incident_date_is_demoted_with_its_reason():
    post = v4_01_post()
    quote = ("saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman. "
             "Selasa(20/2/2024)")
    context = context_of(
        [place("TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris",
               "TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris", "AFFECTED_LOCATION")],
        dates=[{"value": "20/2/2024", "quote": quote, "kind": "INCIDENT_DATE"}],
        anchor={"value": "potensi untuk di lakukan Pemungutan Suara Ulang (PSU)",
                "quote": "potensi untuk di lakukan Pemungutan Suara Ulang (PSU)",
                "anchor_class": c4.PROPOSED_ACTION, "reported_via": ""},
        status=c4.ANCHORED)
    diagnostics = []
    out = c4.validate_phase1_c4(answer(context, post), post, None, diagnostics)
    row = out["context"]["dates"][0]
    assert row["kind"] == "STATEMENT_DATE" and row["demoted_from"] == "INCIDENT_DATE"
    assert row["iso"] == "2024-02-20"
    assert out["context"]["incident_dates"] == []
    assert "C4_STATEMENT_DATE_AS_INCIDENT" in codes(diagnostics)


def test_a_proposed_action_never_becomes_an_established_incident():
    post = v4_01_post()
    context = context_of(
        [place("TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris",
               "TPS 02 Nagari Pauh Kambar Kecamatan Nan Sabaris", "INCIDENT_LOCATION")],
        dates=[{"value": "20/2/2024", "quote": "Selasa(20/2/2024)", "kind": "INCIDENT_DATE"}],
        anchor={"value": "potensi untuk di lakukan Pemungutan Suara Ulang (PSU)",
                "quote": "potensi untuk di lakukan Pemungutan Suara Ulang (PSU)",
                "anchor_class": c4.PROPOSED_ACTION, "reported_via": ""},
        status=c4.ANCHORED)
    diagnostics = []
    out = c4.validate_phase1_c4(answer(context, post), post, None, diagnostics)
    context_out = out["context"]
    assert context_out["locations"][0]["role"] == "AFFECTED_LOCATION"
    assert context_out["locations"][0]["role_demoted_from"] == "INCIDENT_LOCATION"
    assert context_out["geography"]["event_provinces"] == []
    assert context_out["geography"]["affected_provinces"] == ["13"]
    assert context_out["incident_dates"] == []
    assert {"C4_PROPOSED_ACTION_INCIDENT_LOCATION",
            "C4_PROPOSED_ACTION_INCIDENT_DATE"} <= set(codes(diagnostics))
    assert c4l.normalise(out, post)["location"] is None


def test_a_hearing_date_typed_as_an_incident_date_is_demoted():
    post = BY_KEY["EA-06"]["post"]
    context = context_of(
        [place("Kecamatan Coblong", "di Kecamatan Coblong", "INCIDENT_LOCATION")],
        dates=[{"value": "7/9/2023", "quote": "Sidang lanjutan perkara dugaan pelanggaran "
                                              "kampanye digelar di Pengadilan Negeri Bandung, "
                                              "Kamis (7/9/2023)", "kind": "INCIDENT_DATE"}],
        anchor={"value": "dugaan pembagian uang kepada peserta kampanye",
                "quote": "dugaan pembagian uang kepada peserta kampanye pada 12 April 2023 di "
                         "Kecamatan Coblong", "anchor_class": c4.ALLEGED_CONDUCT,
                "reported_via": ""},
        status=c4.ANCHORED)
    diagnostics = []
    out = c4.validate_phase1_c4(answer(context, post), post, None, diagnostics)
    assert out["context"]["dates"][0]["kind"] == "HEARING_DATE"
    assert "C4_HEARING_DATE_AS_INCIDENT" in codes(diagnostics)
    assert out["context"]["incident_dates"] == []


# --- C3 geographic non-regression ---------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_province_identification_and_attribution_are_the_c3_resolver_unchanged(case):
    rows = [{key: row[key] for key in ("mention", "quote", "role", "province")}
            for row in case["context"]["locations"]]
    expected = c3.attribute_geography(rows, case["post"])
    actual = validated(case)["context"]["geography"]
    assert [(row["province_code"], row["basis"]) for row in actual["provinces"]] == \
           [(row["province_code"], row["basis"]) for row in expected["provinces"]]
    assert actual["unknown_locations"] == expected["unknown_locations"]
    assert actual["multi_province"] == expected["multi_province"]
    assert actual["resolver_version"] == geo.RESOLVER_VERSION
    assert actual["post_provinces"] == expected["post_provinces"]


def test_several_provinces_and_an_unknown_place_are_all_preserved():
    post = ("Kota Surakarta dan Kota Denpasar disebut, juga Nagari Pauh Kambar, dalam laporan "
            "pengawasan Pemilu 2024.")
    context = context_of(
        [place("Kota Surakarta", "Kota Surakarta", "AFFECTED_LOCATION"),
         place("Kota Denpasar", "Kota Denpasar", "ACTIVITY_LOCATION"),
         place("Nagari Pauh Kambar", "Nagari Pauh Kambar", "MENTION_ONLY")],
        status=c4.NO_QUALIFYING)
    geography = c4.validate_phase1_c4(answer(context, post), post)["context"]["geography"]
    assert {row["province_code"] for row in geography["provinces"]} == {"33", "51"}
    assert geography["multi_province"] is True
    assert geography["affected_provinces"] == ["33"]
    assert geography["activity_provinces"] == ["51"]
    assert "Nagari Pauh Kambar" in geography["unknown_locations"]


def test_an_explicit_province_is_never_reported_as_registry_derived():
    post = ("Bawaslu Provinsi Jawa Barat mencatat dugaan pelanggaran kampanye pada 12 April "
            "2023 di Kota Bandung.")
    context = context_of(
        [place("Kota Bandung", "di Kota Bandung", "INCIDENT_LOCATION")],
        dates=[{"value": "12 April 2023", "quote": "12 April 2023", "kind": "INCIDENT_DATE"}],
        anchor={"value": "dugaan pelanggaran kampanye",
                "quote": "dugaan pelanggaran kampanye pada 12 April 2023 di Kota Bandung",
                "anchor_class": c4.ALLEGED_CONDUCT, "reported_via": ""},
        status=c4.ANCHORED)
    geography = c4.validate_phase1_c4(answer(context, post), post)["context"]["geography"]
    rows = {row["province_code"]: row["basis"] for row in geography["provinces"]}
    assert rows == {"32": "EXPLICIT"}


def test_an_out_of_scope_post_keeps_its_claim_but_anchors_nothing():
    post = ("Pemilu kita makin jauh dari harapan. Di Kota Surakarta, demokrasi sedang dijual "
            "kepada pemilik uang.")
    context = context_of([place("Kota Surakarta", "Di Kota Surakarta", "AFFECTED_LOCATION")],
                         status=c4.NO_QUALIFYING)
    payload = answer(context, post)
    payload["states"] = {code: "N" for code in CRITERIA}
    payload["states"].update({code: "NNNN" for code in NAMED})
    payload["support"] = []
    out = c4.validate_phase1_c4(payload, post)
    assert out["context"]["locations"] == []
    assert out["context"]["anchor_status"] == c4.NO_QUALIFYING
    assert out["context"]["event_anchor"] is None
    assert out["context"]["rejected_unsupported"][0]["reason"] == "POST_OUT_OF_ELECTORAL_SCOPE"
    assert out["phase2_enabled"] is False and out["phase2_plan"] is None
    assert out["status"] == "DRAFT_OFFLINE_ONLY" and out["active"] is False


# --- the recorded canary, and why C4 changes the answer shape -----------------------------

def test_the_recorded_c3_canary_anchor_is_still_a_reporting_activity():
    """The V4-01 canary anchored the press conference; the C4 vocabulary names that failure."""
    diagnosis = taxonomy.diagnose(
        "jumpa pers",
        "saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman")
    assert diagnosis["class"] == taxonomy.REPORTING_ACTIVITY
    assert diagnosis["anchorable"] is False
    checks = c4.anchor_checks({"value": "jumpa pers",
                               "quote": "saat jumpa pers bersama awak media di Kantor Bawaslu "
                                        "Kabupaten Padang Pariaman",
                               "anchor_class": c4.FORMAL_ADMIN_EVENT, "reported_via": ""}, [])
    assert "NOT_A_COMMUNICATION_ACTIVITY" in [
        row["code"] for row in checks if row["result"] == c4.FAIL]


def test_the_c4_answer_carries_no_plan_and_no_permission():
    out = validated(BY_KEY["EA-01"])
    assert out["phase2_plan"] is None and out["phase2_enabled"] is False
    assert out["publication_allowed"] is False
    assert out["contract"] == "PHASE1_CONTEXT_20261225_C4"
