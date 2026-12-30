"""Offline tests for the C6 relevance and geography semantics.

Four defects the Phase 1 engine still carried are each a test here:

* a candidacy dispute ("sengketa pencalonan") read as ``UNDETERMINED`` because the sentence that
  carried the relation had no separate jurisdiction anchor beside it;
* a discussion of who selects the head of a region ("dipilih DPRD", "revisi undang-undang pemilu")
  read as ``NO`` because it used no keyword the rule knew;
* a ``BOTH`` relevance outcome shipping with the authored overlay's categories instead of the two
  categories the derived label requires;
* a province inside an institution's own name ("Bawaslu Provinsi Jawa Timur") read as a place where
  something happened.

The sufficiency test still has to hold: a bare "sengketa" or a bare "DPRD" is a mention, never
support. Every sentence here is synthetic and written for this file; no post text from the
restricted store is used.
"""
import pytest

from app import assessment_relevance_20261230 as overall
from app import electoral_jurisdiction_20261230 as jurisdiction
from app import v6_criteria_20261230 as criteria
from app import v6_reference_builder_20261230 as builder
from app import v6_reference_rules_20261230 as rules
from app import v6_review_20261230 as review

REGISTRY = review.registry_records()["criteria"]

CANDIDACY_DISPUTE = (
    "Sengketa pencalonan Gibran Rakabuming Raka sebagai calon wali kota Solo berlanjut. "
    "KPU Kota Solo menetapkan Gibran sebagai calon dalam Pilwalkot 2020. "
    "Putusan sengketa pencalonan dibacakan majelis.")
SELECTION_MECHANISM = (
    "Wacana pemilihan kepala daerah oleh DPRD kembali menguat. "
    "Sejumlah partai mengusulkan agar gubernur dan bupati dipilih DPRD, bukan melalui Pilkada "
    "langsung. Usulan ini akan dibahas dalam revisi undang-undang pemilu.")
PERSONAL_DISPUTE = "Sengketa warisan keluarga Hartono berlanjut di pengadilan negeri."
BARE_DPRD = "Anggota DPRD Kota Contoh membahas anggaran daerah tahun ini."
PILKADES = ("Pilkades di Desa Contoh berlangsung dengan dugaan serangan fajar. "
            "Warga mempertanyakan transparansi pemungutan suara.")
CRIME = ("KPK memeriksa seorang menteri sebagai saksi dalam kasus dugaan korupsi. "
         "Penyidikan berlangsung di Jakarta.")
PEMILU = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
          "Bawaslu Kota Contoh melakukan pengawasan di setiap TPS.")
INSTITUTION_PILKADES = (
    "Bawaslu Kota Contoh menyatakan pengawasan Pilkades diserahkan kepada pemerintah daerah, "
    "sementara pengawasan pemilu tetap menjadi kewenangannya.")
GEOGRAPHY = ("Bawaslu Provinsi Jawa Timur menggelar rapat koordinasi pengawasan pemilu. "
             "Penyidikan kasus dugaan korupsi berlangsung di Jawa Barat.")


def _derive(text, authored=None):
    proposals, jur = criteria.derive_all({"text": text}, REGISTRY, authored)
    return proposals, jur


def _reference(text, overlay=None):
    return builder.build_reference(text, [], overlay or {}, REGISTRY)


# --- (a) a candidacy dispute is electoral governance --------------------------------------------

def test_a_candidacy_dispute_is_electoral_governance_relevance():
    proposals, jur = _derive(CANDIDACY_DISPUTE)
    assert jur["primary"] == "PEMILU" and jur["in_bawaslu_scope"] is True
    assert proposals["ER03"]["state"] == criteria.YES
    assert proposals["ER03"]["basis"] == criteria.TEXT
    assert proposals["ER03"]["evidence"]
    for span in proposals["ER03"]["evidence"]:
        assert span.strip("…").strip() in CANDIDACY_DISPUTE
    assert criteria.overall_relevance(proposals)["label"] == overall.ELECTORAL


@pytest.mark.parametrize("sentence", [
    "Sengketa pencalonan calon wali kota itu berlanjut ke majelis.",
    "Sengketa pemilu di Kota Contoh dibahas oleh penyelenggara.",
    "Sengketa hasil pemilihan dibacakan majelis.",
    "Perselisihan hasil pemilu menjadi perkara baru.",
    "Gugatan pencalonan diajukan ke pengadilan.",
    "Gugatan hasil pemilihan diterima majelis.",
    "Putusan sengketa dibacakan hari ini.",
])
def test_an_inherently_electoral_dispute_relation_carries_its_own_context(sentence):
    proposals, _ = _derive(sentence)
    assert proposals["ER03"]["state"] == criteria.YES, sentence
    assert proposals["ER03"]["basis"] == criteria.TEXT


def test_an_electoral_post_gives_a_governance_sentence_its_context():
    """A dispute sentence inside an electoral post need not repeat the electoral token.

    The real calibration case reports a court ruling on a candidacy dispute in a post whose
    jurisdiction is Pemilu; the ruling sentence itself carries no "pemilu"/"pilkada" token, so
    requiring one there left ER03 UNDETERMINED. The post's own jurisdiction supplies the
    context, and only for governance terms.
    """
    post = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
            "Mahkamah Konstitusi membacakan putusan atas gugatan perselisihan hasil itu.")
    proposals, jur = _derive(post)
    assert jur["in_bawaslu_scope"] is True
    assert proposals["ER03"]["state"] == criteria.YES, proposals["ER03"]
    assert proposals["ER03"]["basis"] == criteria.TEXT


def test_a_governance_sentence_outside_an_electoral_post_stays_unresolved():
    proposals, jur = _derive("Mahkamah Konstitusi membacakan putusan atas gugatan perselisihan "
                             "itu pekan lalu.")
    assert jur["in_bawaslu_scope"] is not True or jur["primary"] == jurisdiction.UNKNOWN
    assert proposals["ER03"]["state"] != criteria.YES


def test_the_self_anchor_mechanism_is_declared_per_rule_and_not_a_hardcoded_sentence():
    assert criteria.RULES["ER03"]["self_anchor"]
    assert all(isinstance(pattern, str) for pattern in criteria.RULES["ER03"]["self_anchor"])
    assert "self_anchor" not in criteria.RULES["ER02"]
    # A rule without declared self-anchors still needs the jurisdiction anchor beside it.
    proposals, _ = _derive("Panitia menggelar kampanye kebersihan lingkungan di Kota Contoh.")
    assert proposals["ER02"]["state"] == criteria.UNDETERMINED
    assert proposals["ER02"]["basis"] == criteria.UNANCHORED


# --- (b) who selects the head of a region is electoral governance -------------------------------

def test_the_proposed_dprd_selection_mechanism_is_electoral_governance():
    proposals, jur = _derive(SELECTION_MECHANISM)
    assert jur["in_bawaslu_scope"] is True
    assert proposals["ER03"]["state"] == criteria.YES
    assert proposals["ER03"]["basis"] == criteria.TEXT
    assert criteria.overall_relevance(proposals)["label"] == overall.ELECTORAL


@pytest.mark.parametrize("sentence", [
    "Gubernur dan bupati dipilih DPRD dalam usulan itu.",
    "Gubernur dipilih oleh DPRD menurut wacana terbaru.",
    "DPRD memilih kepala daerah tanpa pilkada langsung.",
    "DPRD menentukan gubernur melalui mekanisme baru.",
    "Mekanisme pemilihan kepala daerah oleh DPRD dibahas partai.",
    "Revisi undang-undang pemilu akan mengubah mekanismenya.",
    "Usulan perubahan mekanisme pemilihan beredar di parlemen.",
])
def test_a_selection_mechanism_relation_is_yes(sentence):
    proposals, _ = _derive(sentence)
    assert proposals["ER03"]["state"] == criteria.YES, sentence


# --- (c) a bare keyword is still only a mention -------------------------------------------------

def test_a_personal_dispute_is_not_electoral_governance():
    proposals, _ = _derive(PERSONAL_DISPUTE)
    assert proposals["ER03"]["state"] != criteria.YES
    assert proposals["ER03"]["basis"] in (criteria.UNANCHORED, criteria.OTHER_SUBJECT,
                                          criteria.UNCLASSIFIED)


def test_a_bare_dprd_mention_is_not_electoral_governance():
    proposals, _ = _derive(BARE_DPRD)
    assert proposals["ER03"]["state"] != criteria.YES
    assert proposals["ER03"]["state"] == criteria.NO
    assert proposals["ER03"]["basis"] == criteria.OTHER_SUBJECT


# --- (d) a village election stays outside the electoral mandate ---------------------------------

def test_pilkades_stays_out_of_the_electoral_mandate():
    proposals, jur = _derive(PILKADES)
    assert jur["primary"] == "PILKADES"
    assert proposals["ER03"]["state"] == criteria.NO
    assert proposals["ER03"]["basis"] == criteria.OUT_OF_SCOPE
    assert proposals["ER03"]["basis"] == "JURISDICTION_OUT_OF_SCOPE"
    assert criteria.overall_relevance(proposals)["label"] == overall.IRRELEVANT


# --- (e) the overall outcome still comes from the twelve states ---------------------------------

def test_all_twelve_no_is_irrelevant():
    proposals, _ = _derive(CRIME)
    assert all(proposal["state"] == criteria.NO for proposal in proposals.values())
    result = criteria.overall_relevance(proposals)
    assert result["label"] == overall.IRRELEVANT
    assert result["legacy_label"] == "IRRELEVANT"


def test_an_electoral_and_an_institutional_yes_pair_derives_both():
    proposals, _ = _derive(PEMILU)
    assert proposals["ER01"]["state"] == criteria.YES
    assert proposals["BR01"]["state"] == criteria.YES
    result = criteria.overall_relevance(proposals)
    assert result["label"] == overall.BOTH
    assert result["er_yes"] and result["br_yes"]


# --- (f) the derived label and its categories cannot disagree -----------------------------------

def _categories(reference):
    return reference["relevance"]["proposed"]["categories"]


def _issue_names(reference):
    return [issue["issue"] for issue in builder.consistency(reference)]


def test_a_both_outcome_ships_with_both_derived_categories():
    reference = _reference(PEMILU, {"categories": ["ELECTORAL_OPERATIONS"]})
    assert reference["relevance"]["proposed"]["label"] == overall.BOTH
    assert _categories(reference) == ["ELECTORAL_OPERATIONS", "BAWASLU_REPUTATION"]
    assert "RELEVANCE_CATEGORIES_INCONSISTENT" not in _issue_names(reference)


def test_a_one_sided_overlay_is_corrected_from_the_derived_label():
    reference = _reference(INSTITUTION_PILKADES, {"categories": ["ELECTORAL_OPERATIONS"]})
    assert reference["relevance"]["proposed"]["label"] == overall.BAWASLU
    assert _categories(reference) == ["BAWASLU_REPUTATION"]
    assert "RELEVANCE_CATEGORIES_INCONSISTENT" not in _issue_names(reference)


def test_an_overlay_cannot_add_categories_to_an_irrelevant_outcome():
    reference = _reference(CRIME, {"categories": ["ELECTORAL_OPERATIONS", "BAWASLU_REPUTATION"]})
    assert reference["relevance"]["proposed"]["label"] == overall.IRRELEVANT
    assert _categories(reference) == []
    assert "RELEVANCE_CATEGORIES_INCONSISTENT" not in _issue_names(reference)


def test_a_category_list_that_does_not_match_the_derived_label_is_reported():
    reference = _reference(PEMILU)
    reference["relevance"]["proposed"]["categories"] = ["ELECTORAL_OPERATIONS"]
    issues = builder.consistency(reference)
    assert "RELEVANCE_CATEGORIES_INCONSISTENT" in [issue["issue"] for issue in issues]
    detail = next(issue["detail"] for issue in issues
                  if issue["issue"] == "RELEVANCE_CATEGORIES_INCONSISTENT")
    assert "BOTH" in detail and "BAWASLU_REPUTATION" in detail


def test_every_derived_label_maps_to_the_categories_the_rule_requires():
    assert builder.relevance_categories(overall.ELECTORAL) == ["ELECTORAL_OPERATIONS"]
    assert builder.relevance_categories(overall.BAWASLU) == ["BAWASLU_REPUTATION"]
    assert builder.relevance_categories(overall.BOTH) == ["ELECTORAL_OPERATIONS",
                                                          "BAWASLU_REPUTATION"]
    assert builder.relevance_categories(overall.IRRELEVANT) == []
    assert builder.relevance_categories(overall.UNDETERMINED) == []


# --- (g) an institution's own name is not a geographic location ---------------------------------

def test_a_province_inside_an_institution_name_is_the_institution():
    places = {item["mention"]: item for item in rules.geography(GEOGRAPHY)}
    assert places["Jawa Timur"]["role"] == rules.INSTITUTION_NAME
    assert "institution's own name" in places["Jawa Timur"]["reason"]
    assert "Bawaslu Provinsi Jawa Timur" in places["Jawa Timur"]["reason"]


def test_a_true_incident_location_keeps_its_geographic_role():
    places = {item["mention"]: item for item in rules.geography(GEOGRAPHY)}
    assert places["Jawa Barat"]["role"] == rules.INCIDENT_LOCATION
    assert rules.provincial_attribution(rules.geography(GEOGRAPHY))["province"] == "Jawa Barat"


def test_an_institution_named_place_never_becomes_the_province_attribution():
    text = "Bawaslu Provinsi Jawa Timur menggelar rapat koordinasi pengawasan pemilu."
    attribution = rules.provincial_attribution(rules.geography(text))
    assert attribution["province"] is None
    assert attribution["attribution"] == "UNRESOLVED_MULTIPLE_OR_ABSENT"


@pytest.mark.parametrize("sentence,place", [
    ("Bawaslu Provinsi Jawa Timur menggelar rapat.", "Jawa Timur"),
    ("KPU Kabupaten Bogor menetapkan jadwal pemungutan suara.", "Bogor"),
    ("Panwaslu Kota Malang menggelar patroli pengawasan.", "Malang"),
])
def test_an_institution_name_built_around_a_place_is_recognised(sentence, place):
    assert rules.institution_named_place(sentence, place)


@pytest.mark.parametrize("sentence,place", [
    ("Penyidikan kasus itu berlangsung di Kabupaten Bogor.", "Bogor"),
    ("KPU menetapkan jadwal pemungutan suara di Kota Malang.", "Malang"),
    ("Pilkada Jawa Timur digelar pada 27 November.", "Jawa Timur"),
])
def test_a_place_outside_an_institution_name_is_not_recognised_as_one(sentence, place):
    assert rules.institution_named_place(sentence, place) is None
