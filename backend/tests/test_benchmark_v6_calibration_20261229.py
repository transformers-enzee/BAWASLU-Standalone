"""Offline tests of the private V6 calibration package, on synthetic fixtures only.

No calibration post is collected or read here: every text is authored for the test, the store is
a temporary directory, and no provider request is made. What the tests prove is the
infrastructure - exposure screening, deterministic one-per-class selection, proposed-not-confirmed
references, and a private write that refuses the repository - never model accuracy.
"""
import json
import os
import stat
from pathlib import Path

import pytest

from app import benchmark_private_20261229 as store
from app import benchmark_v6_calibration_20261229 as cal

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent

POSTS = {
    "CANDIDATE_SUPPORTED": (
        "Penyelenggara kota mengumumkan tahapan pendaftaran calon untuk pemilihan mendatang. "
        "Seorang kandidat mendaftarkan berkasnya di kantor penyelenggara dan menerima tanda "
        "terima resmi. Berkas itu akan diverifikasi sebelum penetapan daftar calon."),
    "CANDIDATE_NOT_INVOLVED": (
        "Seorang tokoh menghadiri acara organisasi kepemudaan di kota contoh. Dalam acara itu "
        "ia menyampaikan sambutan singkat tentang pendidikan. Panitia menyebut kehadirannya "
        "sebagai undangan biasa, tanpa kaitan dengan kegiatan pemilihan."),
    "R03_CATEGORY": (
        "Petugas lingkungan diduga membagikan bantuan kepada warga menjelang hari pemungutan "
        "suara di dua kelurahan. Laporan warga menyebut pembagian dilakukan di lima titik dan "
        "pengawas setempat telah meminta keterangan dari pihak terkait."),
    "AMBIGUOUS_ALLEGATION": (
        "Warga membahas sejumlah isu yang beredar di lingkungan mereka: dugaan keterlibatan "
        "petugas, dugaan bantuan yang tidak tepat sasaran, dan isu lain yang belum jelas. "
        "Warga diminta menyalurkan laporan melalui saluran resmi yang tersedia."),
    "MULTI_GEOGRAPHY_OR_ALIAS": (
        "Seorang pejabat daerah menghadiri rapat koordinasi di ibu kota provinsi. Ia juga "
        "disebut dalam laporan pemeriksaan sebuah lembaga negara, menurut keterangan yang "
        "dikutip media. Pejabat lain menilai laporan itu belum berkaitan dengan tugasnya."),
}


def row(case_class, index=0, **overrides):
    text = POSTS[case_class]
    payload = {"result_id": 900 + index, "platform": "tiktok", "language": "id",
               "published_at": "2026-12-20T10:00:00.000Z", "text": text,
               "content_fingerprint": "fp-%s-%d" % (case_class, index),
               "case_class": case_class}
    payload.update(overrides)
    return payload


def exposed(texts=(), fingerprints=(), result_ids=()):
    return {"version": cal.EXPOSURE_VERSION, "fingerprints": set(fingerprints),
            "result_ids": set(result_ids), "texts": list(texts), "datasets": []}


@pytest.fixture()
def directory(tmp_path):
    target = tmp_path / "store"
    target.mkdir()
    assert store.new_identifier_key(override=str(target)) is True
    return str(target)


# --- exposure screening ---------------------------------------------------------------------

def test_harvest_collects_ids_fingerprints_and_texts_from_one_dataset():
    dataset = {"dataset_id": "SYNTHETIC", "tests": [
        {"result_id": "42", "snapshot": {"content_fingerprint": "fp-42", "text_content": "abc"}},
        {"source": {"result_id": "43"}, "snapshot": {"content_fingerprint": "fp-43"}}]}
    fingerprints, result_ids, texts = set(), set(), []
    summary = cal.harvest(dataset, "TEST", fingerprints, result_ids, texts)
    assert summary == {"dataset_id": "SYNTHETIC", "rows": 2, "source": "TEST"}
    assert fingerprints == {"fp-42", "fp-43"}
    assert result_ids == {"42", "43"}
    assert texts == ["abc"]


def test_the_exposure_screen_covers_the_tracked_public_datasets():
    exposed = cal.exposed_corpus()
    assert {row["dataset_id"] for row in exposed["datasets"]} >= set(cal.PUBLIC_DATASETS)
    assert "PUBLIC_REPOSITORY" in {row["source"] for row in exposed["datasets"]}
    assert exposed["result_ids"] and exposed["fingerprints"]


def test_a_post_matching_an_exposed_fingerprint_is_refused():
    out = cal.screen([row("R03_CATEGORY", 1, content_fingerprint="exposed")],
                     exposed(fingerprints=["exposed"]))
    assert out["eligible"] == []
    assert out["counts"]["by_reason"] == {"EXPOSED_FINGERPRINT": 1}


def test_a_post_matching_an_exposed_result_id_is_refused():
    out = cal.screen([row("R03_CATEGORY", 7)], exposed(result_ids=["907"]))
    assert out["counts"]["by_reason"] == {"EXPOSED_RESULT_ID": 1}


def test_a_near_duplicate_of_an_exposed_text_is_refused():
    out = cal.screen([row("CANDIDATE_NOT_INVOLVED")],
                     exposed(texts=[POSTS["CANDIDATE_NOT_INVOLVED"]]))
    assert out["counts"]["by_reason"] == {"NEAR_DUPLICATE_OF_EXPOSED": 1}


def test_an_already_assessed_post_is_refused():
    out = cal.screen([row("R03_CATEGORY", 3)], exposed(), assessed_ids={"903"})
    assert out["counts"]["by_reason"] == {"ALREADY_ASSESSED": 1}


@pytest.mark.parametrize("overrides,reason", [
    ({"text": "  "}, "EMPTY_TEXT"),
    ({"text": "terlalu pendek"}, "LENGTH_OUT_OF_RANGE"),
    ({"language": "fr"}, "LANGUAGE_OUT_OF_SCOPE"),
    ({"platform": ""}, "MISSING_METADATA"),
])
def test_a_post_without_the_required_metadata_is_refused(overrides, reason):
    out = cal.screen([row("R03_CATEGORY", 2, **overrides)], exposed())
    assert out["counts"]["by_reason"] == {reason: 1}


def test_a_clean_post_is_eligible_and_the_rule_is_recorded():
    out = cal.screen([row("R03_CATEGORY", 5)], exposed(texts=["something else entirely"]))
    assert out["counts"] == {"examined": 1, "eligible": 1, "rejected": 0, "by_reason": {}}
    assert out["eligible"][0]["result_id"] == 905
    assert out["rule"]


# --- selection ------------------------------------------------------------------------------

def test_selection_covers_each_case_class_once_and_is_deterministic():
    eligible = [row(name, index) for index, name in enumerate(cal.CASE_CLASSES)]
    first = cal.select(eligible, seed=0)
    second = cal.select(eligible, seed=0)
    assert first["size"] == 5
    assert first["covered"] == list(cal.CASE_CLASSES)
    assert first["missing"] == [] and first["shortages"] == []
    assert [r["result_id"] for r in first["chosen"]] == [
        r["result_id"] for r in second["chosen"]]


def test_a_missing_case_class_is_reported_as_a_shortage_not_substituted():
    eligible = [row(name, index) for index, name in enumerate(cal.CASE_CLASSES)
                if name != "MULTI_GEOGRAPHY_OR_ALIAS"]
    out = cal.select(eligible)
    assert out["size"] == 4
    assert out["missing"] == ["MULTI_GEOGRAPHY_OR_ALIAS"]
    assert out["shortages"] == [{"case_class": "MULTI_GEOGRAPHY_OR_ALIAS",
                                 "reason": "NO_ELIGIBLE_POST", "available": 0}]


def test_a_near_duplicate_candidate_is_skipped_rather_than_selected_twice():
    duplicate = row("CANDIDATE_SUPPORTED", 11, text=POSTS["CANDIDATE_SUPPORTED"])
    eligible = [row(name, index) for index, name in enumerate(cal.CASE_CLASSES)] + [duplicate]
    out = cal.select(eligible)
    assert out["size"] == 5
    assert 911 not in [item["result_id"] for item in out["chosen"]]


# --- proposed references --------------------------------------------------------------------

def build(directory, size=5):
    eligible = [row(name, index) for index, name in enumerate(cal.CASE_CLASSES)][:size]
    for item in eligible:
        item["public_id"] = store.public_identifier(cal.DATASET_ID, item["result_id"],
                                                    directory)
    selection = cal.select(eligible)
    cases = [cal.proposed_case(item, {"relevance": {"proposed": "RELEVANT"},
                                      "r03_categories": {"proposed": []}},
                               "V6-CAL-%02d" % (index + 1))
             for index, item in enumerate(selection["chosen"])]
    return cal.proposed_package(cases, selection)


def test_every_proposed_reference_is_proposed_and_unconfirmed(directory):
    package = build(directory)
    assert cal.validate_package(package) is True
    assert package["status"] == cal.PENDING
    assert package["reference_status"] == cal.PROPOSED
    assert package["reviewer"] == {"name": cal.REVIEWER, "status": cal.REVIEWER_STATUS}
    for case in package["cases"]:
        assert case["proposed_reference"]["status"] == cal.PROPOSED
        assert set(case["proposed_reference"]) >= set(cal.REFERENCE_FIELDS) | {
            "status", "provenance"}
        assert case["human_confirmed"] is False and case["frozen"] is False
        assert all(value is None for value in case["confirmation"].values())


def test_a_package_that_claims_a_confirmation_is_refused(directory):
    package = build(directory)
    with pytest.raises(ValueError):
        cal.validate_package(dict(package, status=cal.HUMAN_CONFIRMED))
    broken = json.loads(json.dumps(package))
    broken["cases"][0]["human_confirmed"] = True
    with pytest.raises(ValueError):
        cal.validate_package(broken)
    broken = json.loads(json.dumps(package))
    broken["cases"][0]["confirmation"]["relevance"] = "RELEVANT"
    with pytest.raises(ValueError):
        cal.validate_package(broken)
    broken = json.loads(json.dumps(package))
    broken["reviewer"]["status"] = cal.HUMAN_CONFIRMED
    with pytest.raises(ValueError):
        cal.validate_package(broken)


def test_the_package_provenance_states_no_request_and_no_holdout(directory):
    package = build(directory)
    assert package["provenance"]["provider_requests_made"] == 0
    assert package["provenance"]["holdout_posts_inspected"] == 0
    assert package["provenance"]["committed_to_repository"] is False


def test_writing_into_the_repository_is_refused(directory):
    package = build(directory)
    with pytest.raises(SystemExit):
        cal.write_private(package, directory=str(ROOT))


def test_the_private_write_is_owner_only_and_round_trips(directory):
    package = build(directory)
    written = cal.write_private(package, directory=directory)
    assert stat.S_IMODE(os.stat(written["path"]).st_mode) == 0o600
    assert len(written["sha256"]) == 64
    reloaded = cal.load_private(directory=directory)
    assert [case["key"] for case in reloaded["cases"]] == [
        case["key"] for case in package["cases"]]


def test_a_store_without_a_package_says_so(directory):
    with pytest.raises(store.PrivateBenchmarkUnavailable):
        cal.load_private(directory=directory)
