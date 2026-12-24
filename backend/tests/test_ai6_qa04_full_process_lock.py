"""QA04 PARTIAL-to-PASS candidate: evidence-based full process regression.

No network or real model calls. Live staging and actual claim-source review are
still required before promoting the answer-quality baseline to APPROVED.
"""
import json

import httpx

from app.ai6 import (
    ai5_brain_snapshot as frozen, qa04_full_process as full,
    law_sources, plenary_recovery, verification, research,
)
from app.ai6.reasoning import synthesize


QA04 = ("Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
        "Pemilu dari tahap penerimaan hingga tindak lanjut. "
        "Sertakan dasar hukum dan contoh kasus.")
EARLY = (
    "Pasal 15\nKajian awal memeriksa syarat formal dan materiil; kajian awal "
    "disusun dalam 2 hari.\nPasal 16\nHasil kajian awal diputuskan melalui "
    "rapat pleno Formulir B.7.\nPasal 17\nLaporan dicatat dalam buku register "
    "dan diberi nomor registrasi."
)
LATER = (
    "Pasal 36\nKajian dugaan pelanggaran memuat fakta dan analisis, "
    "daftar bukti, kesimpulan, rekomendasi; kajian tersebut diputuskan "
    "dalam rapat pleno dan Formulir Model B.13.\n"
    "Pasal 37\nHasil kajian adalah Pelanggaran Pemilu atau bukan "
    "Pelanggaran Pemilu.\n"
    "Pasal 48\nPenghentian Temuan atau Laporan yang bukan pelanggaran "
    "diputuskan dalam rapat pleno.\n"
    "Pasal 49\nRekomendasi pelanggaran peraturan lain kepada instansi "
    "berwenang diputuskan dalam rapat pleno."
)
MIDDLE = (
    "Pasal 26\nPenanganan 7 (tujuh) Hari setelah diregistrasi. "
    "Jika perlu keterangan tambahan 14 (empat belas) Hari setelah "
    "diterima dan diregistrasi.\n"
    "Pasal 27\nKajian dan klarifikasi dilakukan.\n"
    "Pasal 28\nKlarifikasi meminta Pelapor, Terlapor dan saksi dengan "
    "tatap muka atau daring.\n"
    "Pasal 29\nSurat undangan klarifikasi disampaikan.\n"
    "Pasal 30\nKlarifikasi dibuat dalam berita acara."
)
DISPOSITION = (
    "Pasal 43\nBawaslu melakukan pemberkasan Temuan atau Laporan.\n"
    "Pasal 44\nPelanggaran Kode Etik penyelenggara direkomendasikan "
    "kepada DKPP.\n"
    "Pasal 45\nKode Etik pengawas dapat berakhir dengan sanksi.\n"
    "Pasal 46\nPelanggaran Administratif Pemilu direkomendasikan kepada KPU.\n"
    "Pasal 47\nTindak Pidana Pemilu diteruskan kepada penyidik "
    "dalam Sentra Gakkumdu."
)
IDENTITY = ("PERATURAN BADAN PENGAWAS PEMILIHAN UMUM "
            "NOMOR 7 TAHUN 2022 TENTANG PENANGANAN TEMUAN "
            "DAN LAPORAN PELANGGARAN PEMILIHAN UMUM")


def primary_sources():
    common = {
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
        "url": law_sources.OFFICIAL_PDF,
        "resolved_url": law_sources.OFFICIAL_PDF,
    }
    return [
        {**common, "id": law_sources.SOURCE_ID,
         "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
         "excerpt": EARLY},
        {**common, "id": full.HANDLING_ID,
         "document_type": full.HANDLING_TYPE, "excerpt": MIDDLE},
        {**common, "id": law_sources.FOLLOWUP_SOURCE_ID,
         "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
         "excerpt": LATER},
        {**common, "id": full.DISPOSITION_ID,
         "document_type": full.DISPOSITION_TYPE, "excerpt": DISPOSITION},
    ]


def options():
    return {
        "question": QA04, "today": "2026-12-24",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
        "brain_profile": "AI5_REPLICA_V1",
        "qa04_plenary_comparison": False,
    }


def partial():
    return {
        "title": "Penanganan laporan Bawaslu",
        "body": (
            "## Kajian awal\nPasal 15 kajian awal diperiksa.\n"
            "## Pleno kajian awal\nPasal 16 pleno.\n"
            "## Registrasi\nPasal 17 registrasi. [["
            + law_sources.SOURCE_ID + "]]"),
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": [law_sources.SOURCE_ID],
    }


def test_full_procedure_question_only_not_all_bawaslu_questions():
    assert full.wants_full_report_process(QA04)
    assert not full.wants_full_report_process(
        "Jelaskan tugas Bawaslu dalam Pemilu.")
    assert not full.wants_full_report_process(
        "Bagaimana laporan pelanggaran Pilkada ditangani sampai tindak lanjut?")
    assert not full.wants_full_report_process(
        "Apa perbedaan pleno hasil kajian awal dan pleno hasil pemeriksaan?")


def test_primary_statute_groups_validated_before_becoming_evidence():
    group = (
        MIDDLE + "\nPasal 31\nBatas berikutnya.\n"
        + DISPOSITION + "\nPasal 48\nBagian berikutnya."
    )
    result = full._extract_groups(IDENTITY, group)
    assert result is not None
    assert "Pasal 26" in result[full.HANDLING_ID]
    assert "Pasal 47" in result[full.DISPOSITION_ID]
    assert full._extract_groups("Fake 2023 election law", group) is None
    assert full._extract_groups(IDENTITY, group.replace(
        "14 (empat belas) Hari", "unknown time")) is None
    assert full._extract_groups(IDENTITY, group.replace(
        "Gakkumdu", "unknown committee")) is None


def test_read_only_primary_bundle_must_include_verified_later_pleno(monkeypatch):
    pages = (MIDDLE + "\nPasal 31\nNext\n"
             "Pasal 36\nKajian dugaan pelanggaran memuat fakta dan analisis; "
             "kajian diputuskan dalam rapat pleno.\n"
             "Pasal 37\nHasil kajian meliputi bukan Pelanggaran Pemilu.\n"
             "Pasal 38\nNext\n"
             + DISPOSITION + "\n"
             "Pasal 48\nPenghentian diputuskan dalam rapat pleno.\n"
             "Pasal 49\nRekomendasi diputuskan dalam rapat pleno.\n"
             "Pasal 50\nNext")
    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", lambda url: b"%PDF-mock")
    monkeypatch.setattr(law_sources, "_pdf_followup_page_text",
                        lambda _: (IDENTITY, pages))
    # Complete enacted sections are admitted only after primary extraction.
    records = full.read_extended_report_law()
    assert len(records) == 3
    assert [r["id"] for r in records] == [
        full.HANDLING_ID, law_sources.FOLLOWUP_SOURCE_ID,
        full.DISPOSITION_ID,
    ]
    assert full._extract_groups(IDENTITY, pages) is not None
    monkeypatch.setattr(law_sources, "_pdf_followup_page_text",
                        lambda _: (IDENTITY, pages.replace(
                            "Rekomendasi diputuskan", "Recommendation cannot be checked")))
    assert full.read_extended_report_law() == []


def test_spoofed_source_marker_or_unread_group_never_unlocks_full_qa():
    originals = primary_sources()
    assert full.verified_full_sources(originals)
    fake = primary_sources()
    fake[1]["read_status"] = "SNIPPET_ONLY"
    assert full.verified_full_sources(fake) is None
    fake = primary_sources()
    fake[3]["basis"] = "SEARCH_SNIPPET"
    assert full.verified_full_sources(fake) is None
    fake = primary_sources()
    fake[1]["excerpt"] = "Pasal 26 was named in a headline"
    assert full.verified_full_sources(fake) is None


def test_partial_draft_never_passes_complete_qa04_gate():
    missing = full.missing_coverage(partial(), primary_sources(), QA04)
    assert "additional_information" in missing
    assert "later_plenary" in missing
    assert any(full.DISPOSITION_ID in key for key in missing)
    assert full.missing_coverage(partial(), primary_sources(), "Unrelated topic") == []


def test_source_bounded_recovery_covers_all_four_verified_groups():
    raw = full.source_bounded_full_answer(
        primary_sources(), "Indonesian", QA04)
    assert raw and raw["title"]
    assert "Pasal 26" in raw["body"] and "Pasal 36" in raw["body"]
    assert "Pasal 47" in raw["body"] and "Pasal 49" in raw["body"]
    assert not full.missing_coverage(raw, primary_sources(), QA04)
    fake = primary_sources()
    fake[2]["read_status"] = "SNIPPET_ONLY"
    assert full.source_bounded_full_answer(fake, "Indonesian", QA04) is None


def test_tegal_temuan_is_not_mislabeled_a_public_laporan():
    sources = primary_sources()
    case = {
        "id": "WEB-TEGAL", "type": "PUBLIC_OFFICIAL",
        "url": "https://tegalkab.bawaslu.go.id/berita/report",
        "read_status": "READ",
        "excerpt": ("Bawaslu Kabupaten Tegal mendaftarkan Temuan "
                    "002/Reg/TM/PP/Kab/14.32/II/2024 di TPS. "
                    "Putusan pengadilan 10 (sepuluh) bulan "
                    "denda Rp10.000.000."),
    }
    sources.append(case)
    raw = full.source_bounded_full_answer(sources, "Indonesian", QA04)
    assert raw is not None and "Temuan" in raw["body"]
    assert "bukan *Laporan*" in raw["body"]
    assert "WEB-TEGAL" in raw["source_ids"]
    assert not full.missing_coverage(raw, sources, QA04)
    bad = dict(raw)
    bad["body"] = raw["body"].replace("Temuan Bawaslu Kabupaten Tegal",
                                       "Kasus Bawaslu Kabupaten Tegal").replace(
        "Ini adalah *Temuan* pengawas, bukan *Laporan* warga, ", "")
    bad["body"] = bad["body"].replace("mencatat **Temuan**", "mencatat **Laporan**")
    assert "tegal_is_temuan_not_public_laporan" in full.missing_coverage(
        bad, sources, QA04)


def _mock_model(monkeypatch, answers):
    requests = []
    replies = list(answers)

    class Response:
        status_code = 200

        def __init__(self, data):
            self.data = data

        def json(self):
            return {"output": [{"type": "message", "content": [{
                "type": "output_text", "text": json.dumps(self.data)}]}]}

    class Client:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            requests.append(json)
            return Response(replies.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    return requests


def test_model_rewrites_incomplete_qa04_then_passes_only_full_output(monkeypatch):
    complete = full.source_bounded_full_answer(
        primary_sources(), "Indonesian", QA04)
    calls = _mock_model(monkeypatch, [partial(), complete])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = options()
    answer, status = synthesize(cfg, primary_sources(),
                                "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(calls) == 2
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["correction_attempted"] is True
    assert "Pasal 47" in answer["body"]
    assert not full.missing_coverage(answer, primary_sources(), QA04)
    first_packet = json.loads(calls[0]["input"][1]["content"])
    assert first_packet["requested_research_focus"]["report_vs_finding"] is None
    assert len(first_packet["sources"]) == 4
    assert "Pasal 47" in first_packet["sources"][3]["excerpt"]


def test_audit_outage_keeps_full_readable_answer_but_never_fakes_pass(monkeypatch):
    _mock_model(monkeypatch, [partial(), partial()])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = options()
    answer, status = synthesize(cfg, primary_sources(),
                                "READ_SOURCES_AVAILABLE", {},
                                "fixture-key", "fixture-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert "Pasal 49" in answer["body"]
    assert cfg["source_verification"]["status"] == (
        "SOURCE_BOUNDED_PRIMARY_UNAUDITED")
    assert cfg["source_verification"]["independently_model_verified"] is False


def test_research_promotes_complete_primary_sections_not_just_early_law(monkeypatch):
    from app.ai5 import web as ai5_web
    from app.unified_ai import web as safe_reader

    early = primary_sources()[0]
    early["_ai6_verified_direct_reader"] = True
    monkeypatch.setattr(ai5_web, "research", lambda *args: {
        "status": "NO_READABLE_PAGES", "sources": [],
    })
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(
        law_sources, "read_primary_process_provisions", lambda: dict(early))
    monkeypatch.setattr(
        full, "read_extended_report_law", lambda: primary_sources()[1:])
    monkeypatch.setattr(safe_reader, "read_page", lambda *args: {
        "read_status": "UNAVAILABLE", "excerpt": "", "type": "PUBLIC_OFFICIAL",
    })
    result = research.collect_public(
        QA04, as_of="2026-12-24", key="test-key", model="test-model",
        base="https://example.invalid/v1")
    assert result["ai6_direct_primary_pdf_read"] == "READ"
    assert result["ai6_direct_full_procedure_read"] == "READ"
    assert result["read_count"] == 4
    assert full.verified_full_sources(result["sources"]) is not None
    assert all("_ai6_verified_direct_reader" not in row
               for row in result["sources"])


def test_research_cannot_promote_fake_or_unread_complete_source(monkeypatch):
    from app.ai5 import web as ai5_web
    from app.unified_ai import web as safe_reader

    first = primary_sources()[0]
    monkeypatch.setattr(ai5_web, "research", lambda *args: {
        "status": "READ_SOURCES_AVAILABLE", "sources": [],
    })
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(safe_reader, "read_page", lambda *args: {
        "read_status": "UNAVAILABLE", "excerpt": "", "type": "PUBLIC_OFFICIAL",
    })
    monkeypatch.setattr(
        law_sources, "read_primary_process_provisions", lambda: dict(first))
    def forbidden():
        raise AssertionError("No independent primary PDF read occurred")
    monkeypatch.setattr(full, "read_extended_report_law", forbidden)
    result = research.collect_public(
        QA04, as_of="2026-12-24", key="test-key", model="test-model",
        base="https://example.invalid/v1")
    assert result["ai6_direct_full_procedure_read"] == "UNAVAILABLE"
    assert full.HANDLING_ID not in {s["id"] for s in result["sources"]}
    # User-supplied test provider can never invoke an implicit live PDF read.
    result = research.collect_public(
        QA04, as_of="2026-12-24", key="test-key", model="test-model",
        base="https://example.invalid/v1",
        provider=lambda *args: {"status": "NO_READABLE_PAGES", "sources": []})
    assert result["ai6_direct_full_procedure_read"] == "NOT_NEEDED"
