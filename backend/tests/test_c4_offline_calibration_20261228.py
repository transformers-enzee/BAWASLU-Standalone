"""Offline C4 calibration fixtures. No provider, database or network IO.

Three synthetic fixture sets, run through the frozen C4 validator, the frozen geographic
resolver and the frozen anchor checks:

* geography: eight hand-written posts covering incident, affected, activity, jurisdiction
  and unknown-place handling;
* anchors: one post per frozen anchor class, plus two that reproduce the V5-079 shape (a
  formal adjudication of underlying conduct);
* dates: the six frozen date kinds, a weekday-only reference, a mis-typed date from another
  event, and a post that states no date at all.

**These fixtures are not evidence of model accuracy.** Every post is synthetic, every
context block is written by hand, and no provider is called. A pass says the frozen
validator and resolver behave as specified - nothing about how well a model reads a post.

A-07 records behaviour of the anchor vocabulary that is a defect in the reference
representation, not a rule to preserve: it asserts what the validator does today so a later
fix is visible as a deliberate change. D-06 and D-09 recorded the same kind of defect for
dates and were corrected on 2026-12-28 by ``C4_DATE_CHECKS_20261228_1``; they now assert the
corrected behaviour.
"""
import json
from pathlib import Path

import pytest

from app import assessment_context_c4_20261225 as c4
from app import benchmark_private_20261229 as benchmark
from app import event_anchor_taxonomy_20261225 as taxonomy

BACKEND = Path(__file__).resolve().parents[1]
FIXTURES = BACKEND / "tests" / "fixtures"
GEOGRAPHY = FIXTURES / "c4_geography_fixtures_20261228.json"
ANCHORS = FIXTURES / "c4_anchor_class_fixtures_20261228.json"
DATES = FIXTURES / "c4_date_fixtures_20261228.json"
# The tracked V5 file is a public manifest: keys, strata and fingerprints only. The post the
# two reachability checks read and the frozen V5-079 reference live in the restricted private
# benchmark store, and there is no public copy to fall back to, so a checkout without the
# store skips the module.
try:
    V5_DATASET = benchmark.load_dataset("BAWASLU_AI_TEST_SET_V5")
    FROZEN_V5_079 = benchmark.artifact_json(
        "review/ground_truth/V5-079_durable_ground_truth.json")
except benchmark.PrivateBenchmarkUnavailable as exc:  # pragma: no cover - environment
    pytest.skip("private benchmark store unavailable: %s" % exc, allow_module_level=True)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


GEO_CASES = load(GEOGRAPHY)["cases"]
ANCHOR_CASES = load(ANCHORS)["cases"]
DATE_CASES = load(DATES)["cases"]


SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}


def raw_context(case):
    """The date fixtures declare only their dates; the others declare a full context."""
    if "context" in case:
        return dict(case["context"], **SUMMARY)
    return {"locations": [], "activities": [], "dates": case.get("dates") or [],
            "event_anchor": None, "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
            "anchor_note": "fixture: dates only", **SUMMARY}


def validated(case):
    diagnostics = []
    context = c4.validate_context_c4(raw_context(case), case["post"], True, diagnostics)
    return context, diagnostics


# --- fixture hygiene ---------------------------------------------------------------------

@pytest.mark.parametrize("path,count", [(GEOGRAPHY, 8), (ANCHORS, 8), (DATES, 9)])
def test_the_fixture_sets_are_marked_synthetic_and_complete(path, count):
    document = load(path)
    assert document["evidence_status"] == "SYNTHETIC_FIXTURE_NOT_ACCURACY_EVIDENCE"
    assert document["contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert len(document["cases"]) == count
    assert len({case["key"] for case in document["cases"]}) == count
    assert document["note"].strip()


@pytest.mark.parametrize("fixture", GEO_CASES + ANCHOR_CASES,
                         ids=[c["key"] for c in GEO_CASES + ANCHOR_CASES])
def test_every_quote_is_verbatim_in_its_own_post(fixture):
    """A fixture quote that is not in its post would test nothing but the rejection path."""
    post = fixture["post"]
    for row in fixture["context"]["locations"]:
        assert row["quote"] in post
        assert row["mention"] in row["quote"]
    anchor = fixture["context"]["event_anchor"]
    if anchor:
        assert anchor["quote"] in post
        assert anchor["value"] in anchor["quote"]


@pytest.mark.parametrize("case", DATE_CASES, ids=[c["key"] for c in DATE_CASES])
def test_every_date_quote_is_verbatim_in_its_own_post(case):
    for row in case["dates"]:
        assert row["quote"] in case["post"]
        assert row["value"] in row["quote"]


# --- geography ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", GEO_CASES, ids=[c["key"] for c in GEO_CASES])
def test_geography_buckets_follow_the_reported_roles(case):
    geography = validated(case)[0]["geography"]
    expected = case["expect"]["buckets"]
    assert {"event": geography["event_provinces"],
            "affected": geography["affected_provinces"],
            "activity": geography["activity_provinces"],
            "jurisdiction": geography["jurisdiction_provinces"]} == expected


@pytest.mark.parametrize("case", GEO_CASES, ids=[c["key"] for c in GEO_CASES])
def test_every_reported_place_resolves_as_the_fixture_declares(case):
    geography = validated(case)[0]["geography"]
    resolved = {row["mention"]: row for row in geography["locations"]}
    for mention, expected in case["expect"]["resolved"].items():
        row = resolved[mention]
        assert row["province_code"] == expected["code"], mention
        assert row["basis"] == expected["basis"], mention
        assert row["regency_city"] == expected["regency"], mention
        if "derived_from" in expected:
            assert row["derived_from"] == expected["derived_from"], mention
    assert geography["unknown_locations"] == case["expect"]["unknown_locations"]


def test_an_explicit_incident_location_keeps_its_province_explicit():
    geography = validated(GEO_CASES[0])[0]["geography"]
    assert geography["provinces"][0]["province_code"] == "35"
    assert geography["provinces"][0]["basis"] == "EXPLICIT"


def test_an_affected_constituency_is_never_an_incident_province():
    geography = validated(next(c for c in GEO_CASES if c["key"] == "G-02"))[0]["geography"]
    assert geography["affected_provinces"] == ["35"]
    assert geography["event_provinces"] == []


def test_a_hearing_location_does_not_become_an_incident_location():
    geography = validated(next(c for c in GEO_CASES if c["key"] == "G-04"))[0]["geography"]
    assert geography["event_provinces"] == ["32"]
    assert "35" not in geography["event_provinces"]


def test_an_institutional_headquarters_reports_no_incident():
    geography = validated(next(c for c in GEO_CASES if c["key"] == "G-05"))[0]["geography"]
    assert geography["event_provinces"] == []
    assert geography["jurisdiction_provinces"] == ["32"]


def test_unnamed_regencies_leave_the_kabupaten_unknown_but_keep_the_supported_province():
    """G-08: the post supports Jawa Timur, never a regency, so no regency is ever named."""
    row = {r["mention"]: r for r in validated(
        next(c for c in GEO_CASES if c["key"] == "G-08"))[0]["geography"]["locations"]}
    unnamed = row["empat kabupaten/kota"]
    assert unnamed["province_code"] == "35"
    assert unnamed["derived_from"] == "POST_LEVEL"
    assert unnamed["regency_city"] == ""


def test_the_validator_does_not_catch_a_mislabelled_role_without_a_proposed_anchor():
    """Documented gap: role consistency is only enforced when the anchor is proposed.

    The same hearing place that G-04 correctly marks ACTIVITY_LOCATION survives unchanged
    when it is marked INCIDENT_LOCATION, because no deterministic check compares a row's
    role with what its own quote says. This is why V5-079's INCIDENT/AFFECTED confusion
    reached the scored answer untouched.
    """
    case = next(c for c in GEO_CASES if c["key"] == "G-04")
    context = dict(json.loads(json.dumps(case["context"])), **SUMMARY)
    context["locations"][1]["role"] = "INCIDENT_LOCATION"
    validated_context = c4.validate_context_c4(context, case["post"], True, [])
    roles = {row["mention"]: row["role"] for row in validated_context["locations"]}
    assert roles["Pengadilan Negeri Surabaya"] == "INCIDENT_LOCATION"
    assert validated_context["geography"]["event_provinces"] == ["32", "35"]


def test_a_proposed_action_demotes_both_its_place_and_its_date():
    context, diagnostics = validated(next(c for c in ANCHOR_CASES if c["key"] == "A-01"))
    assert {row["mention"]: row["role"] for row in context["locations"]} == {
        "tiga TPS": "AFFECTED_LOCATION"}
    assert {row["value"]: row["kind"] for row in context["dates"]} == {"20/2/2024": "OTHER_DATE"}
    codes = {item["code"] for item in diagnostics}
    assert "C4_PROPOSED_ACTION_INCIDENT_LOCATION" in codes
    assert "C4_PROPOSED_ACTION_INCIDENT_DATE" in codes


# --- anchors -----------------------------------------------------------------------------

@pytest.mark.parametrize("case", ANCHOR_CASES, ids=[c["key"] for c in ANCHOR_CASES])
def test_each_anchor_class_lands_where_the_fixture_declares(case):
    context = validated(case)[0]
    expected = case["expect"]
    anchor = context["event_anchor"]
    if not expected["anchor_accepted"]:
        assert anchor is None
        assert context["anchor_status"] == expected["anchor_status"]
        if expected["failed_checks"]:
            rejected = context["rejected_unsupported"][0]
            assert rejected["reason"] == "ANCHOR_CHECK_FAILED"
            assert rejected["checks"] == expected["failed_checks"]
        return
    assert anchor is not None
    assert anchor["anchor_class"] == expected["anchor_class"]
    assert context["anchor_status"] == expected["anchor_status"]
    failed = [c["code"] for c in context["anchor_checks"] if c["result"] == "FAIL"]
    warned = [c["code"] for c in context["anchor_checks"] if c["result"] == "WARN"]
    assert failed == expected["failed_checks"]
    assert warned == expected["warn_checks"]


def test_every_frozen_anchor_class_is_represented_once():
    classes = {c["expect"]["anchor_class"] for c in ANCHOR_CASES if c["expect"]["anchor_class"]}
    assert classes == {"PROPOSED_ELECTORAL_ACTION", "FORMAL_ELECTORAL_ADMIN_EVENT",
                       "NAMED_ELECTORAL_EVENT_REFERENCE", "REPORTED_ALLEGED_CONDUCT"}


def test_an_adjudicated_violation_is_representable_as_reported_conduct():
    """A-06, A-07, A-08: the conduct sentence is accepted, and still refused as a formal event.

    The V5-079 failure was a validator cue gap, not a misread of the post: an adjudication
    sentence is conduct evidence once its verb ("melanggar") counts. The same sentence stays
    refused as FORMAL_ELECTORAL_ADMIN_EVENT, so the correction never relabels the model.
    """
    accepted = validated(next(c for c in ANCHOR_CASES if c["key"] == "A-06"))[0]
    adjudicated = validated(next(c for c in ANCHOR_CASES if c["key"] == "A-07"))[0]
    warned = validated(next(c for c in ANCHOR_CASES if c["key"] == "A-08"))[0]
    assert accepted["event_anchor"]["value"] == "KPU terbukti melakukan pelanggaran"
    assert adjudicated["event_anchor"]["anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert [c["code"] for c in warned["anchor_checks"] if c["result"] == "WARN"] == [
        "CLASS_SUPPORTED_BY_EVIDENCE"]
    formal_cues = c4.CLASS_CUES["FORMAL_ELECTORAL_ADMIN_EVENT"]
    for cue in ("memutuskan", "terbukti", "majelis", "sidang", "putusan"):
        assert not c4._has("Majelis Sidang memutuskan KPU terbukti melakukan pelanggaran",
                           formal_cues)


def test_the_review_taxonomy_and_the_frozen_vocabulary_disagree_on_the_same_anchor():
    """Diagnosis, not a rule: the review taxonomy calls it conduct, the model said formal."""
    assert taxonomy.classify("KPU terbukti melakukan pelanggaran") == taxonomy.ALLEGED_CONDUCT
    assert taxonomy.ALLEGED_CONDUCT in taxonomy.ANCHORABLE_CLASSES
    assert c4._has("KPU terbukti melakukan pelanggaran",
                   c4.CLASS_CUES["REPORTED_ALLEGED_CONDUCT"])


def test_a_generic_election_reference_is_never_accepted_as_an_anchor():
    post = ANCHOR_CASES[4]["post"]
    row = {"value": "Pemilu 2029", "quote": "Pemilu 2029 masih jauh", "anchor_class":
           "NAMED_ELECTORAL_EVENT_REFERENCE", "reported_via": ""}
    context = c4.validate_context_c4(
        {"locations": [], "activities": [], "dates": [], "event_anchor": row,
         "anchor_status": "ANCHORED", "anchor_note": "", **SUMMARY}, post, True, [])
    assert context["event_anchor"] is None
    assert context["anchor_status"] == "UNRESOLVED"


# --- dates -------------------------------------------------------------------------------

@pytest.mark.parametrize("case", DATE_CASES, ids=[c["key"] for c in DATE_CASES])
def test_each_date_kind_lands_where_the_fixture_declares(case):
    context, diagnostics = validated(case)
    expected = case["expect"]
    if expected.get("rejected"):
        assert context["dates"] == []
        assert any(item["code"] == "C4_DATE_REJECTED" for item in diagnostics)
        return
    assert {row["value"]: row["kind"] for row in context["dates"]} == expected["kinds"]
    assert [row["iso"] for row in context["incident_dates"]] == expected["incident_iso"]


def test_a_weekday_only_reference_is_a_date_row_with_no_calendar_date():
    """D-06, corrected: a weekday the post states is a date reference, not a day."""
    row = c4._date_row({"value": "Selasa", "quote": "pada Selasa", "kind": "HEARING_DATE"},
                       "Sidang digelar pada Selasa.")
    assert row["precision"] == "WEEKDAY"
    assert row["weekday"] == "TUESDAY"
    assert row["iso"] == ""


def test_a_date_belonging_to_another_event_is_demoted_not_deleted():
    context = validated(next(c for c in DATE_CASES if c["key"] == "D-07"))[0]
    row = context["dates"][0]
    assert row["kind"] == "HEARING_DATE"
    assert row["demoted_from"] == "INCIDENT_DATE"
    assert row["iso"] == "2023-09-07"
    assert context["incident_dates"] == []


def test_a_post_with_no_date_produces_no_date_and_no_invented_incident_date():
    context = validated(next(c for c in DATE_CASES if c["key"] == "D-08"))[0]
    assert context["dates"] == []
    assert context["incident_dates"] == []


def test_an_incident_date_is_kept_when_the_post_really_dates_the_incident():
    context = validated(next(c for c in DATE_CASES if c["key"] == "D-01"))[0]
    assert [row["iso"] for row in context["incident_dates"]] == ["2023-04-12"]


# --- the frozen reference itself ---------------------------------------------------------

def frozen_reference():
    """The frozen V5-079 reference answer, read from the private store's durable record."""
    return FROZEN_V5_079["frozen_record"]["expected"]


def test_the_reference_date_forms_are_representable_in_c4_and_still_not_in_c3():
    """Corrected 2026-12-28: the reference's two date forms are now C4 date rows.

    "Rabu, 20 Maret 2024" carries a weekday prefix and "Selasa" is a weekday alone. C3's
    parser still rejects both, which is what keeps the correction C4-local; C4's own parser
    reads them, so the reference's representation is reachable by a schema-valid answer.
    """
    expected = frozen_reference()
    post = next(t for t in V5_DATASET["tests"]
                if t["key"] == "V5-079")["snapshot"]["text_content"]
    for row in expected["dates"]:
        assert c4.parse_source_date(row["value"], post) is None, row["value"]
        assert c4.parse_c4_date(row["value"], post) is not None, row["value"]
        assert c4._date_row({"value": row["value"], "quote": row["value"],
                             "kind": row["kind"]}, post)["kind"] == row["kind"]


def test_the_reference_anchor_is_accepted_when_quoted_from_the_adjudication_sentence():
    """Corrected 2026-12-28: the frozen expected anchor now passes its own class-cue check.

    The sentence states the violation with the verb "melanggar", so the conduct cue list now
    sees it and the reference answer is representable. Its date forms became representable on
    2026-12-28 with the C4 date correction (the test above).
    """
    expected = frozen_reference()
    post = next(t for t in V5_DATASET["tests"]
                if t["key"] == "V5-079")["snapshot"]["text_content"]
    value = expected["event_anchor_value"]
    assert value in post
    sentence = "Memutuskan, menyatakan terlapor terbukti secara sah dan meyakinkan " \
               "melakukan perbuatan yang melanggar tata cara prosedur dan mekanisme pada " \
               "pelaksanaan rekapitulasi hasil penghitungan perolehan suara tingkat nasional"
    assert sentence in post
    checks = c4.anchor_checks({"value": value, "quote": sentence,
                               "anchor_class": expected["event_anchor_class"],
                               "reported_via": ""}, [])
    results = {row["code"]: row["result"] for row in checks}
    assert expected["event_anchor_class"] == "REPORTED_ALLEGED_CONDUCT"
    assert results["CLASS_SUPPORTED_BY_EVIDENCE"] == "PASS"


# --- the frozen contract is untouched ----------------------------------------------------

def test_the_fixtures_leave_every_c4_identifier_unchanged_apart_from_the_checks():
    assert c4.identifiers() == {
        "contract": "LAYER1_20261225_COMPACT_5",
        "wire_contract": "PHASE1_CONTEXT_20261225_C4",
        "prompt_version": "LAYER1_PROMPT_20261225_10",
        "resolver": "BAWASLU_GEO_RESOLVER_20261225_1",
        "aliases": "BAWASLU_GEO_ALIASES_20261225_1",
        "anchor_vocabulary": "C4_EVENT_ANCHOR_20261225_1",
        "anchor_checks": "C4_ANCHOR_CHECKS_20261228_4",
        "date_checks": "C4_DATE_CHECKS_20261228_2",
        "geo_checks": "C4_GEO_CHECKS_20261228_3"}


def test_the_review_taxonomy_is_not_wired_into_the_frozen_c4_modules():
    from app import assessment_layer1_c4_20261225 as c4l
    for module in (c4, c4l):
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "event_anchor_taxonomy" not in source
