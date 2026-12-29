"""Deterministic corrections after C4 Calibration Batch 1. No provider, database or network IO.

Four deterministic problems lowered the validated result of the first three-post batch while the
model's own answers were largely right. Each correction is pinned here with the cases the
correction must and must not change:

* ``C4_ANCHOR_CHECKS_20261228_4`` - source-supported physical conduct is a reported-conduct cue,
  gated on electoral scope, a physical venue, whole words, clause-scoped negation and no
  hypothetical framing;
* ``C4_SCREENING_DERIVATION_20261228_1`` - an undecided screening question on an electorally
  relevant post is ``NEEDS_CONTEXT``, not a cleared ``NONE``;
* ``C4_COMPARISON_20261228_3`` - dates compare as an order-independent multiset of
  ``(value, kind)``;
* ``C4_GEO_CHECKS_20261228_2`` - an unsupported province claim is dropped, and the supported
  mention and role are kept.

Every post here is synthetic. A pass says the validator and the comparison behave as specified,
nothing about model accuracy.
"""
import pytest

from app import assessment_context_c4_20261225 as c4
from app import c4_comparison_20261228 as comparison
from app import c4_screening_derivation_20261228 as derivation

SUMMARY = {"summary_en": "Synthetic fixture summary.",
           "summary_id": "Ringkasan fixture sintetis."}


def _anchor(value, quote, anchor_class="REPORTED_ALLEGED_CONDUCT"):
    return {"value": value, "quote": quote, "anchor_class": anchor_class, "reported_via": ""}


def _verdicts(value, quote):
    checks = c4.anchor_checks(_anchor(value, quote), [])
    return {row["code"]: row["result"] for row in checks}


def _context(post, locations, **extra):
    return dict({"locations": locations, "activities": [], "dates": [],
                 "event_anchor": None,
                 "anchor_status": "NO_QUALIFYING_SUBSTANTIVE_EVENT",
                 "anchor_note": "fixture"}, **SUMMARY, **extra)


def _validate(post, locations, **extra):
    diagnostics = []
    context = c4.validate_context_c4(_context(post, locations, **extra), post, True,
                                     diagnostics)
    return context, diagnostics


# --- 1. physical conduct as a reported-conduct cue ---------------------------------------

def test_a_reported_storming_of_a_bawaslu_office_supports_the_conduct_class():
    """V5-103's anchor: the model's own value, accepted on its own evidence."""
    post = ("Ratusan massa menyerbu kantor Bawaslu Kabupaten Bulukumba. Mereka protes adanya "
            "dugaan pelanggaran Pilkada.")
    value = "Ratusan massa menyerbu kantor Bawaslu Kabupaten Bulukumba"
    assert _verdicts(value, post)["CLASS_SUPPORTED_BY_EVIDENCE"] == c4.PASS


def test_the_storming_is_not_confused_with_the_allegation_it_protests():
    """The anchor stays the reported conduct; the separate alleged violation is not anchored."""
    post = ("Ratusan massa menyerbu kantor Bawaslu Kabupaten Bulukumba. Mereka protes adanya "
            "dugaan pelanggaran Pilkada.")
    assert c4._physical_conduct_cue(post) == "menyerbu"
    # The allegation sentence carries no physical venue, so it is never the physical cue.
    assert c4._physical_conduct_cue("Mereka protes adanya dugaan pelanggaran Pilkada.") == ""


@pytest.mark.parametrize("value,quote", [
    ("Sekelompok pemuda menyerang warga di jalan desa.",
     "Sekelompok pemuda menyerang warga di jalan desa."),
    ("Ratusan orang menyerbu pasar malam di kota.",
     "Ratusan orang menyerbu pasar malam di kota."),
    ("Ratusan massa menyerbu kantor kecamatan.",
     "Ratusan massa menyerbu kantor kecamatan."),
    ("Ia menyerang kebijakan pemilu pemerintah.",
     "Ia menyerang kebijakan pemilu pemerintah."),
    ("Massa menyerbukan bunga di kantor Bawaslu.",
     "Massa menyerbukan bunga di kantor Bawaslu."),
])
def test_ordinary_crowds_criticism_and_whole_word_neighbours_are_not_conduct(value, quote):
    assert _verdicts(value, quote)["CLASS_SUPPORTED_BY_EVIDENCE"] == c4.FAIL


@pytest.mark.parametrize("value,quote", [
    ("Jika massa menyerbu kantor KPU",
     "Jika massa menyerbu kantor KPU, petugas akan mengevakuasi."),
    ('massa akan menyerbu kantor Bawaslu',
     'Warga mengatakan "massa akan menyerbu kantor Bawaslu" kepada wartawan.'),
    ("Massa tidak menyerbu kantor Bawaslu",
     "Massa tidak menyerbu kantor Bawaslu."),
])
def test_hypothetical_quoted_and_negated_conduct_is_not_reported_conduct(value, quote):
    assert _verdicts(value, quote)["CLASS_SUPPORTED_BY_EVIDENCE"] == c4.FAIL


def test_physical_conduct_never_reaches_violation_screening():
    """The anchor check reads context only; the fold reads the assessment block only."""
    import inspect
    source = inspect.getsource(c4._physical_conduct_cue)
    assert "screening" not in source and "possible" not in source
    assert "screening" not in inspect.getsource(c4.anchor_checks)


# --- 2. screening derivation --------------------------------------------------------------

def _derive(screening, possible=(), relevance="RELEVANT"):
    return derivation.derive(screening, list(possible), {"relevance": relevance})


def test_explicit_potential_misconduct_stays_possible():
    result = _derive({"V10": "POSSIBLE"}, ["V10"])
    assert result["status"] == derivation.POSSIBLE


def test_an_unspecified_electoral_allegation_needs_context():
    """V5-103: relevant, nothing screened as possible, one question undecided."""
    result = _derive({"V01": "NOT_APPLICABLE", "V21": "UNDETERMINED"})
    assert result["status"] == derivation.NEEDS_CONTEXT
    assert result["undetermined"] == ["V21"]


def test_a_training_about_money_politics_is_cleared_on_its_own_states():
    """V5-043: every criterion answered negatively, so no false positive appears."""
    result = _derive({"V01": "NOT_APPLICABLE", "V10": "NOT_APPLICABLE"})
    assert result["status"] == derivation.NONE


def test_irrelevant_content_is_never_a_potential_violation():
    result = _derive({"V21": "UNDETERMINED"}, relevance="IRRELEVANT")
    assert result["status"] == derivation.NONE


def test_all_applicable_criteria_negative_is_none():
    assert _derive({"V01": "NO", "V02": "NO"})["status"] == derivation.NONE


def test_mixed_no_and_undetermined_needs_context():
    assert _derive({"V01": "NO", "V21": "UNDETERMINED"})["status"] == derivation.NEEDS_CONTEXT


def test_all_not_applicable_is_none():
    assert _derive({"V01": "NOT_APPLICABLE", "V99": "NOT_APPLICABLE"})["status"] == (
        derivation.NONE)


def test_allegation_vocabulary_without_an_incident_needs_context():
    """A post that names a kind of allegation but no incident cannot be cleared."""
    assert _derive({"V13": "UNDETERMINED"})["status"] == derivation.NEEDS_CONTEXT


def test_the_fold_never_invents_a_type_or_a_legal_conclusion():
    result = _derive({"V21": "UNDETERMINED"})
    assert result["possible_types"] == []
    assert set(result) == {"derivation_version", "possible_types", "undetermined",
                           "relevance", "status", "reason"}


# --- 3. order-independent date comparison -------------------------------------------------

def test_reordered_dates_match():
    expected = [{"value": "18 Oktober 1960", "kind": "OTHER_DATE"},
                {"value": "2013", "kind": "INCIDENT_DATE"}]
    actual = [{"value": "2013", "kind": "INCIDENT_DATE"},
              {"value": "18 Oktober 1960", "kind": "OTHER_DATE"}]
    assert comparison.compare_dates(expected, actual)["status"] == comparison.MATCH


def test_a_duplicated_date_is_not_equal_to_a_single_one():
    expected = [{"value": "2013", "kind": "INCIDENT_DATE"}]
    actual = [{"value": "2013", "kind": "INCIDENT_DATE"},
              {"value": "2013", "kind": "INCIDENT_DATE"}]
    row = comparison.compare_dates(expected, actual)
    assert row["status"] == comparison.MISMATCH
    assert row["unexpected"] == [{"value": "2013", "kind": "INCIDENT_DATE"}]


def test_the_same_value_with_a_different_kind_is_a_mismatch():
    row = comparison.compare_dates([{"value": "2013", "kind": "INCIDENT_DATE"}],
                                   [{"value": "2013", "kind": "OTHER_DATE"}])
    assert row["status"] == comparison.MISMATCH


def test_a_partial_date_is_never_read_as_a_fuller_one():
    row = comparison.compare_dates([{"value": "2013", "kind": "INCIDENT_DATE"}],
                                   [{"value": "2013-05", "kind": "INCIDENT_DATE"}])
    assert row["status"] == comparison.MISMATCH


def test_missing_dates_compare_as_empty_not_as_a_match_on_content():
    assert comparison.compare_dates([], None)["status"] == comparison.MATCH
    assert comparison.compare_dates(None, [])["status"] == comparison.MATCH
    row = comparison.compare_dates([{"value": "2013", "kind": "INCIDENT_DATE"}], None)
    assert row["status"] == comparison.MISMATCH
    assert row["missing"] == [{"value": "2013", "kind": "INCIDENT_DATE"}]


# --- 4. a supported location survives an unsupported province -----------------------------

PONTIANAK = ("Setelah menyelesaikan pendidikan menengah di Pontianak, Akil melanjutkan kuliah "
             "di Fakultas Hukum Universitas Panca Bhakti.")
SEMARANG = "Bawaslu Kabupaten Semarang Ikuti Pendalaman Materi Politik Uang dan Klientelisme Elektoral"


def test_a_correct_mention_keeps_its_role_when_its_province_is_unsupported():
    context, diagnostics = _validate(PONTIANAK, [
        {"mention": "Pontianak", "quote": PONTIANAK, "role": "MENTION_ONLY",
         "province": "Kalimantan Barat"}])
    assert [row["mention"] for row in context["locations"]] == ["Pontianak"]
    assert context["locations"][0]["role"] == "MENTION_ONLY"
    assert context["locations"][0]["province"] == ""
    assert "C4_PROVINCE_UNSUPPORTED" in [row["code"] for row in diagnostics]
    assert "C4_LOCATION_REJECTED" not in [row["code"] for row in diagnostics]


def test_a_supported_province_is_kept_untouched():
    post = "Akil Mochtar lahir di Putussibau, Kalimantan Barat, pada 18 Oktober 1960."
    context, diagnostics = _validate(post, [
        {"mention": "Putussibau", "quote": post, "role": "MENTION_ONLY",
         "province": "Kalimantan Barat"}])
    assert context["locations"][0]["province"] == "Kalimantan Barat"
    assert "C4_PROVINCE_UNSUPPORTED" not in [row["code"] for row in diagnostics]


def test_the_dropped_province_is_attributed_by_the_registry_with_its_own_provenance():
    context, _ = _validate(PONTIANAK, [
        {"mention": "Pontianak", "quote": PONTIANAK, "role": "MENTION_ONLY",
         "province": "Kalimantan Barat"}])
    provinces = {row["province_code"]: row for row in context["geography"]["provinces"]}
    assert "61" in provinces
    assert provinces["61"]["basis"] in ("EXPLICIT", "REGISTRY_DERIVED")
    # The role is not re-derived from the registry match.
    assert context["locations"][0]["role"] == "MENTION_ONLY"


def test_an_incorrect_mention_is_still_rejected():
    post = "Bawaslu Kota Semarang mengikuti rapat koordinasi."
    context, diagnostics = _validate(post, [
        {"mention": "Kabupaten Semarang", "quote": post, "role": "INSTITUTIONAL_JURISDICTION",
         "province": ""}])
    assert context["locations"] == []
    assert "C4_LOCATION_REJECTED" in [row["code"] for row in diagnostics]


def test_an_ambiguous_place_is_kept_without_an_invented_province():
    post = "Balai Warga menggelar rapat koordinasi bersama warga."
    context, _ = _validate(post, [
        {"mention": "Balai Warga", "quote": post, "role": "ACTIVITY_LOCATION",
         "province": ""}])
    assert context["locations"][0]["mention"] == "Balai Warga"
    assert context["locations"][0].get("province_code") in (None, "")
    assert context["geography"]["provinces"] == []


def test_a_registry_derived_province_never_changes_the_role():
    context, _ = _validate(SEMARANG, [
        {"mention": "Kabupaten Semarang", "quote": SEMARANG,
         "role": "INSTITUTIONAL_JURISDICTION", "province": ""}])
    assert context["locations"][0]["role"] == "INSTITUTIONAL_JURISDICTION"
    assert {row["province_code"] for row in context["geography"]["provinces"]} == {"33"}


def test_an_incorrect_semantic_role_is_reported_and_not_silently_altered():
    context, _ = _validate(PONTIANAK, [
        {"mention": "Pontianak", "quote": PONTIANAK, "role": "PUBLISHER", "province": ""}])
    assert context["locations"][0]["role"] == "PUBLISHER"
    assert context["locations"][0]["role_raw"] == "PUBLISHER"
    assert "ROLE_UNSUPPORTED" in [row["code"] for row in context["geo_checks"]]


def test_a_location_in_a_quote_without_the_province_name_is_kept():
    context, diagnostics = _validate(PONTIANAK, [
        {"mention": "Pontianak", "quote": PONTIANAK, "role": "MENTION_ONLY",
         "province": "Kalimantan Barat"}])
    assert context["locations"][0]["quote"] == PONTIANAK
    assert context["locations"][0]["province"] == ""
    assert "C4_PROVINCE_UNSUPPORTED" in [row["code"] for row in diagnostics]


# --- the versions this change pins --------------------------------------------------------

def test_the_corrected_contracts_are_versioned_and_recorded():
    assert c4.ANCHOR_CHECKS_VERSION == "C4_ANCHOR_CHECKS_20261228_4"
    assert c4.GEO_CHECKS_VERSION == "C4_GEO_CHECKS_20261228_3"
    assert comparison.COMPARISON_VERSION == "C4_COMPARISON_20261228_3"
    assert derivation.DERIVATION_VERSION == "C4_SCREENING_DERIVATION_20261228_1"
    assert c4.identifiers()["anchor_checks"] == c4.ANCHOR_CHECKS_VERSION
    assert c4.identifiers()["geo_checks"] == c4.GEO_CHECKS_VERSION


def test_the_prompt_wire_schema_and_reference_vocabulary_are_unchanged():
    identifiers = c4.identifiers()
    assert identifiers["prompt_version"] == "LAYER1_PROMPT_20261225_10"
    assert identifiers["wire_contract"] == "PHASE1_CONTEXT_20261225_C4"
    assert identifiers["contract"] == "LAYER1_20261225_COMPACT_5"
    assert identifiers["anchor_vocabulary"] == "C4_EVENT_ANCHOR_20261225_1"
