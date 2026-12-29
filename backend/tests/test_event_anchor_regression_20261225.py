"""Offline event-anchor regression. No provider, database or network IO.

Six synthetic fixtures exercise the anchor rule the V4-01 canary missed: the anchor names the
electoral matter, never the reporting activity that carried it, and a reporting date never
becomes an incident date.

**These fixtures are not evidence of model accuracy.** The posts are synthetic, the C3
context blocks are written by hand, and no provider is called. A pass says the frozen C3
validator, the date typing, the geographic roles and the anchor taxonomy behave as
specified - nothing about how well a model anchors events.
"""
import json
from pathlib import Path

import pytest

from app import assessment_context_c3_20261225 as c3
from app import assessment_layer1_c3_20261225 as c3l
from app import benchmark_private_20261229 as benchmark
from app import event_anchor_taxonomy_20261225 as taxonomy
from app.assessment_layer1_compact_20261223 import CRITERIA, NAMED

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures" / "event_anchor_regression_20261225.json"
V4_01_ANSWER = BACKEND / "tests" / "fixtures" / "v4_01_c3_answer_20261225.json"


def load():
    return json.loads(FIXTURES.read_text(encoding="utf-8"))


CASES = load()["cases"]
BY_KEY = {case["key"]: case for case in CASES}


def v4_01_post():
    """The V4-01 post, from the restricted private benchmark store, or a skip without it.

    The tracked V4 file is a public manifest with no post text, and there is no public copy to
    fall back to; only the tests that read a real post depend on the store.
    """
    try:
        return benchmark.texts("BAWASLU_AI_TEST_SET_V4")["V4-01"]
    except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
        pytest.skip("private benchmark store unavailable: %s" % exc)


def answer(context, post):
    """A minimal valid C3 wire answer around a context block."""
    states = {code: "N" for code in CRITERIA}
    states.update({code: "NNNN" for code in NAMED})
    states["ER01"] = "Y"
    return {"contract": c3.WIRE_CONTRACT, "states": states, "others": "NNN",
            "support": [{"ref": "ER01", "reason_en": "Electoral supervision",
                         "reason_id": "Pengawasan pemilu", "quote": post[:15]}],
            "context": context}


def validated(case):
    return c3.validate_phase1_c3(answer(case["context"], case["post"]), case["post"])


# --- fixture hygiene ---------------------------------------------------------------------

def test_the_fixtures_are_marked_as_synthetic_not_accuracy_evidence():
    document = load()
    assert document["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert len(CASES) == 6
    assert len({case["key"] for case in CASES}) == 6


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_quote_in_a_fixture_is_verbatim_in_its_post(case):
    post = case["post"]
    for row in case["context"]["locations"]:
        assert row["quote"] in post
        assert row["mention"] in row["quote"]
    for row in case["context"]["activities"]:
        assert row["quote"] in post
        assert row["activity_quote"] in row["quote"]
    for row in case["context"]["dates"]:
        assert row["quote"] in post
        assert row["value"] in row["quote"]
    anchor = case["context"]["event_anchor"]
    if anchor:
        assert anchor["quote"] in post
        assert anchor["value"] in anchor["quote"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_every_fixture_states_the_anchor_it_expects_and_the_dates_it_forbids(case):
    """Task 2: each fixture names its expected anchor and the dates it must not confuse."""
    assert "expected_anchor" in case
    assert "expected_anchor_accepted" in case
    assert "forbidden_incident_dates" in case
    assert "expected_incident_dates" in case
    assert case["notes"].strip()
    if case["expected_anchor"]:
        assert case["expected_anchor"]["class"] in taxonomy.CLASSES


# --- the taxonomy itself -----------------------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_the_expected_anchor_carries_the_class_the_fixture_declares(case):
    expected = case["expected_anchor"]
    if expected is None:
        assert taxonomy.classify("", "") == taxonomy.NO_ANCHOR
        return
    diagnosis = taxonomy.diagnose(expected["value"], case["context"]["event_anchor"]["quote"])
    assert diagnosis["class"] == expected["class"]
    assert diagnosis["matched_cue"]


def test_a_reporting_activity_is_never_an_anchorable_class():
    for value in ("jumpa pers", "jumpa pers bersama awak media",
                  "konferensi pers di Kantor Bawaslu", "siaran pers Bawaslu Kota Bandung"):
        assert taxonomy.classify(value) == taxonomy.REPORTING_ACTIVITY
        assert taxonomy.classify(value) not in taxonomy.ANCHORABLE_CLASSES
        assert taxonomy.is_reporting_activity(value) is True


def test_a_generic_electoral_reference_is_not_an_anchorable_class():
    assert taxonomy.classify("Pemilu 2029") == taxonomy.GENERIC_REFERENCE
    assert taxonomy.classify("Pemilu kita makin jauh dari harapan") == taxonomy.GENERIC_REFERENCE
    assert taxonomy.GENERIC_REFERENCE not in taxonomy.ANCHORABLE_CLASSES


def test_the_taxonomy_is_versioned_and_describes_its_own_cues():
    described = taxonomy.describe()
    assert described["version"] == "EVENT_ANCHOR_TAXONOMY_20261225_1"
    assert described["anchorable_classes"] == [taxonomy.SUBSTANTIVE_EVENT,
                                               taxonomy.ALLEGED_CONDUCT,
                                               taxonomy.INSTITUTIONAL_ACTIVITY]
    assert set(described["cues"]) == set(taxonomy.CLASSES)


# --- the frozen C3 validator, per fixture ------------------------------------------------

@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_the_fixture_validates_with_the_anchor_its_own_rules_allow(case):
    context = validated(case)["context"]
    expected = case["expected_anchor"]
    anchor = context["event_anchor"]
    if expected is None:
        assert anchor is None
        return
    if not case["expected_anchor_accepted"]:
        # EA-05: a generic future reference. The frozen validator refuses it, and it must
        # stay refused: the class is recorded so the refusal is never mistaken for a rule
        # that would accept a generic anchor once it is long enough.
        assert anchor is None
        assert expected["class"] == taxonomy.GENERIC_REFERENCE
        return
    assert anchor is not None, "the fixture's anchor should survive the frozen validator"
    assert anchor["value"] == expected["value"]
    for forbidden in case["anchor_must_not_be"]:
        assert anchor["value"] != forbidden
    assert taxonomy.classify(anchor["value"]) in taxonomy.ANCHORABLE_CLASSES


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_no_fixture_date_crosses_into_an_incident_date(case):
    incident = [row["iso"] for row in validated(case)["context"]["incident_dates"]]
    for forbidden in case["forbidden_incident_dates"]:
        assert forbidden not in incident
        assert not any(row["value"] == forbidden
                       for row in validated(case)["context"]["dates"]
                       if row["kind"] == "INCIDENT_DATE")
    assert incident == case["expected_incident_dates"]


@pytest.mark.parametrize("case", CASES, ids=[c["key"] for c in CASES])
def test_geographic_roles_survive_the_fixture_unchanged(case):
    geography = validated(case)["context"]["geography"]
    buckets = {"event": geography["event_provinces"],
               "affected": geography["affected_provinces"],
               "activity": geography["activity_provinces"],
               "jurisdiction": geography["jurisdiction_provinces"]}
    assert buckets == case["expected_buckets"]


def test_a_press_conference_that_reports_an_issue_anchors_the_issue():
    case = BY_KEY["EA-01"]
    context = validated(case)["context"]
    assert taxonomy.classify(context["event_anchor"]["value"]) == taxonomy.SUBSTANTIVE_EVENT
    assert any(row["activity_type"] == "PUBLIC_STATEMENT" for row in context["activities"])
    assert [row["iso"] for row in context["incident_dates"]] == []


def test_an_ordinary_bawaslu_meeting_is_an_institutional_anchor_not_an_incident():
    case = BY_KEY["EA-02"]
    context = validated(case)["context"]
    assert taxonomy.classify(context["event_anchor"]["value"]) == taxonomy.INSTITUTIONAL_ACTIVITY
    assert [row["iso"] for row in context["incident_dates"]] == []
    assert context["geography"]["event_provinces"] == []


def test_a_formal_administration_event_anchors_the_matter_not_the_plenary():
    case = BY_KEY["EA-03"]
    context = validated(case)["context"]
    assert "Penetapan" in context["event_anchor"]["value"]
    assert taxonomy.classify(context["event_anchor"]["value"]) == taxonomy.SUBSTANTIVE_EVENT
    assert any("pleno" in row["mention"] for row in context["activities"])


def test_general_criticism_needs_no_anchor_and_a_null_anchor_is_valid():
    case = BY_KEY["EA-04"]
    context = validated(case)["context"]
    assert context["event_anchor"] is None
    assert [row["iso"] for row in context["incident_dates"]] == []
    assert taxonomy.classify(case["generic_reference"]["value"]) == (
        case["generic_reference"]["class"])


def test_a_future_election_year_is_never_an_incident_date():
    case = BY_KEY["EA-05"]
    context = validated(case)["context"]
    assert [row["kind"] for row in context["dates"]] == ["OTHER_DATE"]
    assert [row["iso"] for row in context["incident_dates"]] == []


def test_a_court_hearing_anchors_the_conduct_it_reports_not_the_hearing():
    case = BY_KEY["EA-06"]
    context = validated(case)["context"]
    assert taxonomy.classify(context["event_anchor"]["value"]) == taxonomy.ALLEGED_CONDUCT
    assert [row["iso"] for row in context["incident_dates"]] == ["2023-04-12"]
    assert not any(row["value"] == "7/9/2023" for row in context["incident_dates"])
    assert {row["kind"] for row in context["dates"]} == {"HEARING_DATE", "INCIDENT_DATE"}


# --- the recorded canary, and why the length rule is not the fix --------------------------

def test_the_corrected_v4_01_anchor_is_a_substantive_electoral_matter():
    recorded = json.loads(V4_01_ANSWER.read_text(encoding="utf-8"))
    anchor = recorded["context"]["event_anchor"]
    diagnosis = taxonomy.diagnose(anchor["value"], anchor["quote"])
    assert diagnosis["class"] == taxonomy.SUBSTANTIVE_EVENT
    assert diagnosis["anchorable"] is True


def test_the_recorded_canary_anchor_is_a_reporting_activity():
    """The live V4-01 canary anchored the press conference, not the PSU recommendation.

    The raw answer lives in the restricted diagnostic record outside the repository; the
    anchor value and quote below are copied from it (C3-EXECUTION-INTEGRATION.md, section 7).
    """
    value = "jumpa pers"
    quote = ("saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman")
    diagnosis = taxonomy.diagnose(value, quote)
    assert diagnosis["class"] == taxonomy.REPORTING_ACTIVITY
    assert diagnosis["anchorable"] is False


def test_the_frozen_length_rule_is_not_a_semantic_guard():
    """A longer press-conference anchor passes the validator, so length alone never decides.

    This is why the fix cannot be 'accept shorter anchors': the same wrong anchor passes as
    soon as it is spelled out, and a correct short one would still be refused.
    """
    post = v4_01_post()
    longer = {"value": "jumpa pers bersama awak media",
              "quote": "saat jumpa pers bersama awak media di Kantor Bawaslu Kabupaten Padang Pariaman"}
    kept = c3._anchor_row(longer, post)
    assert kept["value"] == longer["value"]
    assert taxonomy.classify(kept["value"]) == taxonomy.REPORTING_ACTIVITY
    with pytest.raises(ValueError):
        c3._anchor_row({"value": "jumpa pers", "quote": longer["quote"]}, post)


# --- the frozen contract is untouched ----------------------------------------------------

def test_the_regression_suite_changes_no_c3_identifier():
    identifiers = c3.identifiers()
    assert identifiers["wire_contract"] == "PHASE1_CONTEXT_20261225_C3"
    assert identifiers["contract"] == "LAYER1_20261225_COMPACT_4"
    assert identifiers["prompt_version"] == "LAYER1_PROMPT_20261225_7"
    assert identifiers["resolver"] == "BAWASLU_GEO_RESOLVER_20261225_1"
    assert c3l.preflight()["problems"] == []


def test_the_taxonomy_is_not_wired_into_a_frozen_contract_module():
    for module in (c3, c3l):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "event_anchor_taxonomy" not in source
