"""Offline tests for the corrected criterion sufficiency rules.

The three defects the first engine shipped are each a test here: a criminal allegation about
political figures read as electoral, a passing mention of an election read as an electoral
process, and a post without electoral keywords read as UNDETERMINED instead of NO.
"""
import pytest

from app import v6_criteria_20261230 as criteria

REGISTRY = {code: {"label": "Criterion %s" % code, "definition": "synthetic definition"}
            for code in criteria.ER + criteria.BR}

PEMILU = ("KPU Kota Contoh menetapkan jadwal pemungutan suara pada 27 November. "
          "Bawaslu Kota Contoh melakukan pengawasan di setiap TPS.")
PILKADES = ("Pilkades di Desa Contoh berlangsung dengan dugaan serangan fajar. "
            "Warga mempertanyakan transparansi pemungutan suara.")
CRIME = ("KPK memeriksa seorang menteri sebagai saksi dalam kasus dugaan korupsi. "
         "Penyidikan berlangsung di Jakarta.")
CONSTITUTIONAL = ("MPR menggelar sidang paripurna untuk mengisi kekosongan kursi wakil presiden "
                  "pada 11 Desember.")
UNANCHORED = ("Pemilu 2029 berlangsung tenang di Kota Contoh. "
              "Namun seorang pengamat menyebut adanya dugaan kecurangan di banyak negara.")


def _derive(text, authored=None):
    proposals, jur = criteria.derive_all({"text": text}, REGISTRY, authored)
    return proposals, jur


def test_an_electoral_post_gets_yes_only_where_the_relation_is_stated():
    proposals, jur = _derive(PEMILU)
    assert jur["primary"] == "PEMILU"
    assert proposals["ER01"]["state"] == criteria.YES
    assert proposals["ER01"]["basis"] == criteria.TEXT
    assert proposals["ER02"]["state"] == criteria.NO


def test_an_institutional_statement_is_yes_for_the_institution_criterion():
    proposals, _ = _derive(PEMILU)
    assert proposals["BR01"]["state"] == criteria.YES
    assert proposals["BR06"]["state"] == criteria.NO


def test_a_criminal_allegation_about_public_figures_is_not_electoral():
    proposals, jur = _derive(CRIME)
    assert jur["primary"] == "NON_ELECTORAL_CRIME"
    for code in criteria.ER:
        assert proposals[code]["state"] == criteria.NO, code
        assert proposals[code]["basis"] == criteria.OUT_OF_SCOPE


def test_a_passing_election_reference_is_not_an_electoral_process():
    proposals, jur = _derive(UNANCHORED)
    assert jur["primary"] == "PEMILU"
    assert proposals["ER04"]["state"] == criteria.UNDETERMINED
    assert proposals["ER04"]["basis"] == criteria.UNANCHORED


def test_a_post_about_another_subject_is_no_rather_than_undetermined():
    proposals, _ = _derive(PEMILU)
    for code in ("ER02", "ER05"):
        assert proposals[code]["state"] == criteria.NO, code
        assert proposals[code]["basis"] == criteria.OTHER_SUBJECT
    assert not any(proposal["state"] == criteria.UNDETERMINED
                   for proposal in proposals.values())


def test_a_village_election_is_out_of_scope_for_electoral_criteria():
    proposals, jur = _derive(PILKADES)
    assert jur["primary"] == "PILKADES"
    for code in criteria.ER:
        assert proposals[code]["state"] == criteria.NO, code
        assert proposals[code]["basis"] == criteria.OUT_OF_SCOPE
        assert "outside the electoral mandate" in proposals[code]["justification"]


def test_a_constitutional_succession_is_out_of_scope_for_electoral_criteria():
    proposals, jur = _derive(CONSTITUTIONAL)
    assert jur["primary"] == "CONSTITUTIONAL_SUCCESSION"
    assert all(proposals[code]["state"] == criteria.NO for code in criteria.ER)


def test_an_institutional_criterion_needs_the_institution_named():
    proposals, _ = _derive(PILKADES)
    for code in criteria.BR:
        assert proposals[code]["state"] == criteria.NO, code
        assert proposals[code]["basis"] == criteria.ABSENCE


def test_bawaslu_discussion_of_a_village_election_stays_institutionally_relevant():
    text = ("Bawaslu Kota Contoh menyatakan pengawasan Pilkades diserahkan kepada pemerintah "
            "daerah, sementara pengawasan pemilu tetap menjadi kewenangannya.")
    proposals, jur = _derive(text)
    assert jur["primary"] == "PILKADES"
    assert proposals["BR01"]["state"] == criteria.YES
    assert proposals["BR01"]["basis"] == criteria.TEXT


def test_a_yes_always_carries_the_sentence_it_read():
    proposals, _ = _derive(PEMILU)
    for code, proposal in proposals.items():
        if proposal["state"] != criteria.YES:
            continue
        assert proposal["evidence"], code
        for span in proposal["evidence"]:
            assert span.strip("…").strip() in PEMILU, code


def test_the_overall_outcome_comes_from_the_criteria():
    proposals, _ = _derive(PEMILU)
    result = criteria.overall_relevance(proposals)
    assert result["label"] == "BOTH"
    assert result["er_yes"] and result["br_yes"]


def test_counts_separate_affirmative_support_from_other_subject_negatives():
    proposals, _ = _derive(PEMILU)
    tally = criteria.counts(proposals)
    assert tally["total"] == 12
    assert tally["affirmative"] + tally["negative"] + tally["undetermined"] == 12
    assert tally["from_other_subject"] >= 1
    assert tally["from_out_of_scope"] == 0


def test_a_scheduled_court_hearing_is_not_electoral_information():
    """ER06 is the election schedule, result or voter education, not "dijadwalkan" in a hearing."""
    text = ("Mahkamah Konstitusi menggelar sidang pemeriksaan pendahuluan atas perkara pemilu. "
            "Sidang selanjutnya dijadwalkan pada Rabu dengan agenda mendengarkan jawaban KPU.")
    proposals, _ = _derive(text)
    assert proposals["ER06"]["state"] == criteria.NO


def test_a_proposal_to_select_the_regional_head_through_dprd_is_governance():
    """ER03 covers who selects the head of a region, however the sentence phrases it."""
    text = ("Ketua Umum Partai Contoh mengusulkan agar pemilihan kepala daerah (Pilkada) "
            "dilakukan melalui DPRD karena mahalnya ongkos politik dalam pemilihan langsung.")
    proposals, _ = _derive(text)
    assert proposals["ER03"]["state"] == criteria.YES


@pytest.mark.parametrize("code", list(criteria.RULES))
def test_every_criterion_can_be_decided_and_names_its_basis(code):
    proposals, _ = _derive(PEMILU)
    proposal = proposals[code]
    assert proposal["state"] in criteria.STATES
    assert proposal["basis"] in (criteria.AUTHORED, criteria.TEXT, criteria.ABSENCE,
                                criteria.OUT_OF_SCOPE, criteria.OTHER_SUBJECT,
                                criteria.SUBJECT_ONLY, criteria.UNANCHORED,
                                criteria.UNCLASSIFIED)
    assert proposal["justification"]
