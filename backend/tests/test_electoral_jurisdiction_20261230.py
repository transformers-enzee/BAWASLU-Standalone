"""Offline tests for the electoral jurisdiction boundaries.

Each text here is synthetic and names only the institution or event that decides the boundary.
"""
import pytest

from app import electoral_jurisdiction_20261230 as jurisdiction

PEMILU = ("KPU Kota Contoh menetapkan jadwal pemungutan suara untuk Pemilu 2029 pada 27 November. "
          "Bawaslu Kota Contoh mengawasi setiap TPS.")
PILKADA = ("Pilkada Kabupaten Contoh digelar pada 27 November. Pasangan calon bupati mendaftar "
           "ke KPUD Kabupaten Contoh.")
PILKADES = ("Pilkades di Desa Contoh berlangsung bulan ini. Warga mempertanyakan transparansi "
            "pemungutan suara di desa.")
CONSTITUTIONAL = ("MPR menggelar sidang paripurna untuk mengisi kekosongan kursi wakil presiden. "
                  "Pelantikan wakil presiden dijadwalkan pada 11 Desember.")
CRIME = ("KPK memeriksa seorang menteri sebagai saksi dalam kasus dugaan korupsi. "
         "Penyidikan berlangsung di Jakarta.")
POLITICS = ("Karier politik seorang tokoh menjadi sorotan setelah survei elektabilitas turun. "
            "Koalisi partai politik membahas langkah berikutnya.")


@pytest.mark.parametrize("text,expected", [
    (PEMILU, jurisdiction.PEMILU),
    (PILKADA, jurisdiction.PILKADA),
    (PILKADES, jurisdiction.PILKADES),
    (CONSTITUTIONAL, jurisdiction.CONSTITUTIONAL_SUCCESSION),
    (CRIME, jurisdiction.NON_ELECTORAL_CRIME),
    (POLITICS, jurisdiction.GENERAL_POLITICS),
])
def test_each_jurisdiction_is_recognised(text, expected):
    assert jurisdiction.classify(text)["primary"] == expected


def test_pilkades_is_outside_the_supervisory_mandate():
    result = jurisdiction.classify(PILKADES)
    assert result["mandate"] == jurisdiction.COORDINATION_ONLY
    assert result["in_bawaslu_scope"] is False
    assert result["r03_applicable"] is False
    assert "no operational jurisdiction" in result["note"]


def test_pemilu_and_pilkada_carry_the_supervisory_mandate():
    for text in (PEMILU, PILKADA):
        result = jurisdiction.classify(text)
        assert result["in_bawaslu_scope"] is True
        assert result["r03_applicable"] is True


def test_a_constitutional_succession_is_not_an_election():
    result = jurisdiction.classify(CONSTITUTIONAL)
    assert result["in_bawaslu_scope"] is False
    assert result["r03_applicable"] is False
    assert "constitutional body" in result["note"]


def test_a_non_electoral_criminal_case_is_not_electoral():
    result = jurisdiction.classify(CRIME)
    assert result["in_bawaslu_scope"] is False
    assert "not an electoral act" in result["note"]


def test_a_post_with_no_marker_stays_unknown_rather_than_guessed():
    result = jurisdiction.classify("Warga berkumpul di balai kota membahas harga pasar.")
    assert result["primary"] == jurisdiction.UNKNOWN
    assert result["in_bawaslu_scope"] is None
    assert result["identified"] is False


def test_pilkades_wins_over_a_generic_electoral_word_in_the_same_post():
    result = jurisdiction.classify(PILKADES)
    assert result["primary"] == jurisdiction.PILKADES
    assert result["tie_broken_by_precedence"] is True


def test_the_markers_that_decided_the_classification_are_recorded():
    result = jurisdiction.classify(PILKADES)
    assert "pilkades" in result["markers"][jurisdiction.PILKADES]
    assert result["evidence"]


def test_electoral_scope_is_three_valued():
    assert jurisdiction.electoral_scope(PEMILU) is True
    assert jurisdiction.electoral_scope(PILKADES) is False
    assert jurisdiction.electoral_scope("Warga berkumpul di balai kota.") is None
