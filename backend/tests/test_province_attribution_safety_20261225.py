"""Post-level province attribution safety. Offline only: no provider, database or network IO.

Six scenarios for the rule that matters most when a post names several places: a province is
assigned only where the post supports it, every role keeps its own bucket, and a place with no
supporting evidence stays UNKNOWN instead of inheriting a province from an unrelated context.
"""
import pytest

from app import geography_resolution_20261225 as geo

SUMBAR, JATENG, JABAR, BANTEN, BALI = "13", "33", "32", "36", "51"


def place(mention, quote, role, province=""):
    return {"mention": mention, "quote": quote, "role": role, "province": province}


def by_mention(geography):
    return {row["mention"]: row for row in geography["locations"]}


# --- 1. several provinces in one post ----------------------------------------------------

def test_several_provinces_in_one_post_are_all_preserved_and_none_is_picked():
    source = ("Bawaslu menemukan dugaan pelanggaran di Kota Padang dan Kota Surakarta "
              "pada hari yang sama.")
    geography = geo.attribute_geography(
        [place("Kota Padang", "di Kota Padang", "INCIDENT_LOCATION"),
         place("Kota Surakarta", "Kota Surakarta", "INCIDENT_LOCATION")], source)
    assert geography["event_provinces"] == [SUMBAR, JATENG]
    assert geography["multi_province"] is True
    assert {row["province_code"] for row in geography["provinces"]} == {SUMBAR, JATENG}
    for row in geography["provinces"]:
        assert row["evidence"], "every province keeps the evidence that produced it"


# --- 2. incident and affected geography in different provinces ----------------------------

def test_an_incident_and_an_affected_place_never_swap_buckets():
    source = ("Insiden terjadi di Kota Bandung, sementara dampaknya dirasakan di "
              "Kota Semarang.")
    geography = geo.attribute_geography(
        [place("Kota Bandung", "di Kota Bandung", "INCIDENT_LOCATION"),
         place("Kota Semarang", "di Kota Semarang", "AFFECTED_LOCATION")], source)
    assert geography["event_provinces"] == [JABAR]
    assert geography["affected_provinces"] == [JATENG]
    assert JATENG not in geography["event_provinces"]
    assert JABAR not in geography["affected_provinces"]
    rows = by_mention(geography)
    assert rows["Kota Bandung"]["role"] == "INCIDENT_LOCATION"
    assert rows["Kota Semarang"]["role"] == "AFFECTED_LOCATION"


# --- 3. an institution in one province, the incident in another ---------------------------

def test_an_institutional_jurisdiction_never_establishes_incident_geography():
    source = ("Bawaslu Provinsi Bali di Denpasar menangani laporan dugaan pelanggaran "
              "yang terjadi di Kota Surakarta.")
    geography = geo.attribute_geography(
        [place("Bawaslu Provinsi Bali", "Bawaslu Provinsi Bali", "INSTITUTIONAL_JURISDICTION"),
         place("Kota Surakarta", "di Kota Surakarta", "INCIDENT_LOCATION")], source)
    assert geography["jurisdiction_provinces"] == [BALI]
    assert geography["event_provinces"] == [JATENG]
    assert BALI not in geography["event_provinces"]
    assert JATENG not in geography["jurisdiction_provinces"]


def test_an_unresolved_place_in_a_two_province_post_gets_no_province_at_all():
    """The post-level scan is refused when the post supports more than one province."""
    source = ("Bawaslu Provinsi Bali dan Bawaslu Kota Surakarta membahas laporan warga "
              "Desa Sukamaju.")
    geography = geo.attribute_geography(
        [place("Bawaslu Provinsi Bali", "Bawaslu Provinsi Bali",
               "INSTITUTIONAL_JURISDICTION"),
         place("Bawaslu Kota Surakarta", "Bawaslu Kota Surakarta",
               "INSTITUTIONAL_JURISDICTION"),
         place("Desa Sukamaju", "laporan warga Desa Sukamaju", "INCIDENT_LOCATION")], source)
    rows = by_mention(geography)
    assert rows["Desa Sukamaju"]["province_code"] == ""
    assert rows["Desa Sukamaju"]["basis"] == geo.UNKNOWN
    assert geography["event_provinces"] == []
    assert "Desa Sukamaju" in geography["unknown_locations"]
    assert geography["jurisdiction_provinces"] == [BALI, JATENG]


# --- 4. Kabupaten/Kota aliases ------------------------------------------------------------

@pytest.mark.parametrize("mention,quote,province,regency", [
    ("Kab. Padang Pariaman", "Laporan dari Kab. Padang Pariaman", SUMBAR,
     "Kabupaten Padang Pariaman"),
    ("Kabupaten Padang Pariaman", "Kabupaten Padang Pariaman", SUMBAR,
     "Kabupaten Padang Pariaman"),
    ("Solo", "dari Solo", JATENG, "Kota Surakarta"),
    ("Kota Surakarta", "di Kota Surakarta", JATENG, "Kota Surakarta"),
])
def test_a_kabupaten_or_kota_alias_resolves_to_its_own_registry_row(mention, quote,
                                                                   province, regency):
    resolved = geo.resolve_place(mention, quote)
    assert resolved["province_code"] == province
    assert resolved["regency_city"] == regency
    assert resolved["basis"] == geo.REGISTRY_DERIVED
    assert resolved["evidence_source"] in ("MENTION", "QUOTE")


def test_a_short_alias_never_turns_a_kabupaten_into_the_city_of_the_same_word():
    """'Padang Pariaman' is the regency, not Kota Padang plus Kota Pariaman."""
    resolved = geo.resolve_place("Kabupaten Padang Pariaman", "Kabupaten Padang Pariaman")
    assert resolved["regency_city"] == "Kabupaten Padang Pariaman"
    assert [row["regency_city"] for row in resolved["candidates"]] == [
        "Kabupaten Padang Pariaman"]


# --- 5. ambiguous village or district names -----------------------------------------------

def test_a_district_name_the_registry_does_not_hold_stays_unknown():
    resolved = geo.resolve_place("Kecamatan Sukaraja", "Warga Kecamatan Sukaraja melapor")
    assert resolved["province_code"] == ""
    assert resolved["basis"] == geo.UNKNOWN
    assert resolved["candidates"] == []


def test_a_quote_that_names_two_provinces_is_ambiguous_and_picks_neither():
    resolved = geo.resolve_place("Kecamatan Sukaraja",
                                 "Kecamatan Sukaraja di Jawa Barat dan Banten")
    assert resolved["ambiguity"] == "MULTIPLE_PROVINCES"
    assert resolved["province_code"] == ""
    assert resolved["basis"] == geo.UNKNOWN


def test_a_village_name_is_not_read_as_the_regency_that_contains_it():
    """'Padang Toboh' is a village, never Kota Padang."""
    resolved = geo.resolve_place("TPS 05 Padang Toboh Ulakan",
                                 "TPS 05 Padang Toboh Ulakan Kecamatan Ulakan")
    assert resolved["regency_city"] != "Kota Padang"
    assert resolved["province_code"] == ""


# --- 6. no supported administrative geography ---------------------------------------------

def test_a_post_with_no_supported_geography_reports_unknown_and_no_bucket():
    source = "Warga Desa Sukamaju mengeluh soal pelayanan."
    geography = geo.attribute_geography(
        [place("Desa Sukamaju", "Warga Desa Sukamaju", "INCIDENT_LOCATION")], source)
    assert geography["provinces"] == []
    assert geography["post_provinces"] == []
    assert geography["event_provinces"] == []
    assert geography["affected_provinces"] == []
    assert geography["activity_provinces"] == []
    assert geography["jurisdiction_provinces"] == []
    assert geography["unknown_locations"] == ["Desa Sukamaju"]
    assert geography["multi_province"] is False


# --- evidence and role attribution survive every case -------------------------------------

def test_every_resolved_place_keeps_its_role_quote_and_basis():
    source = ("Insiden terjadi di Kota Bandung, sementara dampaknya dirasakan di "
              "Kota Semarang.")
    geography = geo.attribute_geography(
        [place("Kota Bandung", "di Kota Bandung", "INCIDENT_LOCATION"),
         place("Kota Semarang", "di Kota Semarang", "AFFECTED_LOCATION"),
         place("Desa Sukamaju", "Desa Sukamaju", "MENTION_ONLY")], source)
    for row in geography["locations"]:
        assert row["mention"] and row["quote"] and row["role"]
        assert row["basis"] in (geo.EXPLICIT, geo.REGISTRY_DERIVED, geo.UNKNOWN)
        assert row["evidence_source"] in ("MENTION", "QUOTE", "")
        assert isinstance(row["candidates"], list)
    # A MENTION_ONLY place fills no bucket even when it does resolve.
    assert "Desa Sukamaju" in geography["unknown_locations"]
