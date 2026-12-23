"""QA04 national Pemilu evidence robustness, with offline, synthetic sources.

These tests verify source identity, extraction boundaries and correct AI6
behaviour; they do not claim the current Render site has passed live QA.
"""
import json

import httpx

from app.ai5 import engine, web as ai5_web
from app.ai6 import law_sources, orchestrator, procedure, reasoning
from app.ai6.research import collect_public

QA04 = ("Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
        "Pemilu dari tahap penerimaan hingga tindak lanjut. "
        "Sertakan dasar hukum dan contoh kasus.")
IDENTITY = ("PERATURAN BADAN PENGAWAS PEMILIHAN UMUM NOMOR 7 TAHUN 2022 "
            "TENTANG PENANGANAN TEMUAN DAN LAPORAN PELANGGARAN PEMILIHAN UMUM")
ARTICLES = (
    "Pasal 14\nPembahasan awal tentang keterangan sebagaimana dimaksud "
    "dalam Pasal 15.\n"
    "Pasal 15\n(1) Bawaslu menyusun kajian awal terhadap Laporan. "
    "Kajian awal menilai syarat formal dan syarat materiel.\n"
    "Pasal 16\n(1) Hasil kajian awal berupa kesimpulan. "
    "(2) Hasil kajian awal diputuskan melalui rapat pleno.\n"
    "Pasal 17\n(1) Hasil kajian awal dicatatkan dalam buku register "
    "Laporan dan diberi nomor registrasi.\n"
    "Pasal 18\n(1) Tahap berikutnya sesuai aturan."
)


def official_case(*, url="https://sumsel.bawaslu.go.id/berita/"
                          "gakkumdu-sumsel-keputusan-perkara-kades-di-oi-"
                          "hasil-pembahasan-bersama",
                  status="READ", sid="WEB-CASE-NATIONAL"):
    passage = (
        "Bawaslu Sumsel menerangkan laporan dugaan tindak pidana Pemilu "
        "2024 terkait kepala desa, yang diregistrasi Bawaslu Ogan Ilir. "
        "Bawaslu, Kepolisian, dan Kejaksaan membahas dugaan tindak pidana "
        "Pemilu dalam Sentra Gakkumdu, melakukan klarifikasi dan kajian, "
        "lalu meneruskan laporan kepada penyidik Polres Ogan Ilir. "
    ) * 2
    return {"id": sid, "type": "PUBLIC_OFFICIAL", "read_status": status,
            "url": url, "title": "Bawaslu Sumsel: perkara pidana Pemilu 2024",
            "excerpt": passage}


def official_primary():
    return {"id": law_sources.SOURCE_ID, "type": "PUBLIC_OFFICIAL",
            "read_status": "READ", "title": "Perbawaslu Nomor 7 Tahun 2022",
            "url": law_sources.OFFICIAL_PDF,
            "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
            "excerpt": " ".join(ARTICLES.split())}


def patch_search(monkeypatch, rows=()):
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "READ_SOURCES_AVAILABLE",
                                       "sources": list(rows)})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})


def test_qa04_pdf_heading_selection_ignores_prior_article_reference():
    excerpt = law_sources._extract_verified_articles(IDENTITY, ARTICLES)
    assert excerpt and excerpt.startswith("Pasal 15")
    assert "Pasal 16" in excerpt and "Pasal 17" in excerpt
    assert "Pasal 14" not in excerpt and "Pasal 18" not in excerpt
    misleading = ARTICLES.replace(
        "Pasal 16\n(1)", "Pasal 16\n(1) Hasilnya dinyatakan tanpa pleno. ")
    assert law_sources._extract_verified_articles(IDENTITY, misleading) is not None
    invalid = ARTICLES.replace(
        "(2) Hasil kajian awal diputuskan melalui rapat pleno.",
        "(2) Hasil kajian awal diumumkan dalam berita.")
    assert law_sources._extract_verified_articles(IDENTITY, invalid) is None


def test_qa04_pdf_reader_tries_second_validated_public_ip(monkeypatch):
    from app.unified_ai import web as guard

    monkeypatch.setattr(guard, "safe_url",
                        lambda url: url == law_sources.OFFICIAL_PDF)
    monkeypatch.setattr(guard, "addresses",
                        lambda host: ["198.51.100.15", "198.51.100.16"])
    hits = []

    class Response:
        headers = {"content-type": "application/octet-stream",
                   "content-length": "17"}
        def __init__(self, code):
            self.status_code = code
        def iter_bytes(self, chunk_size):
            yield b"%PDF-mock-document"
        def close(self):
            pass

    class Client:
        def __init__(self, **kwargs):
            assert kwargs["trust_env"] is False
            assert kwargs["follow_redirects"] is False
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def build_request(self, method, url, headers, extensions):
            hits.append((url, extensions.get("sni_hostname")))
            return (method, url)
        def send(self, request, stream, follow_redirects):
            assert stream is True and follow_redirects is False
            return Response(503 if len(hits) == 1 else 200)

    monkeypatch.setattr(law_sources.httpx, "Client", Client)
    raw = law_sources._fetch_pdf_bytes()
    assert raw == b"%PDF-mock-document"
    assert len(hits) == 2
    assert all(sni == "peraturan.bpk.go.id" for _, sni in hits)


def test_qa04_bounded_reader_rejects_wrong_mime_or_html(monkeypatch):
    from app.unified_ai import web as guard
    monkeypatch.setattr(guard, "safe_url", lambda url: True)
    monkeypatch.setattr(guard, "addresses", lambda _: ["198.51.100.3"])

    class Response:
        status_code = 200
        headers = {"content-type": "text/html", "content-length": "100"}
        def iter_bytes(self, chunk_size):
            yield b"<html>Not a real primary law</html>"
        def close(self):
            pass
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def build_request(self, *args, **kwargs):
            return {}
        def send(self, *args, **kwargs):
            return Response()
    monkeypatch.setattr(law_sources.httpx, "Client", Client)
    assert law_sources._fetch_pdf_bytes() is None


def test_qa04_sumsel_backup_selected_after_unread_sumenep(monkeypatch):
    from app.unified_ai import web as safe_reader

    patch_search(monkeypatch)
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        lambda: None)
    calls = []

    def read_page(lead):
        calls.append(lead["url"])
        if "sumsel.bawaslu.go.id" in lead["url"]:
            return official_case()
        return {"read_status": "INACCESSIBLE", "type": "PUBLIC_OFFICIAL",
                "url": lead["url"], "excerpt": "", "reason": "HTTP 403"}

    monkeypatch.setattr(safe_reader, "read_page", read_page)
    result = collect_public(QA04, as_of="2026-12-23",
                            key="offline-key", model="offline-model",
                            base="https://example.invalid/v1")
    assert result["ai6_direct_pemilu_case_read"] == "READ"
    assert result["ai6_priority_pemilu_case_id"] == "WEB-AI6-PEMILU-CASE-1"
    assert result["sources"][0]["ai6_verified_pemilu_case"] is True
    assert "sumenep.bawaslu.go.id" in calls[-2]
    assert "sumsel.bawaslu.go.id" in calls[-1]
    assert result["ai6_pemilu_case_probes"] == [
        {"case": "SUMENEP", "result": "REJECTED_INACCESSIBLE"},
        {"case": "SUMSEL", "result": "READ_ELIGIBLE"},
    ]


def test_qa04_unread_both_cases_cannot_be_promoted(monkeypatch):
    from app.unified_ai import web as safe_reader
    patch_search(monkeypatch)
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        lambda: None)
    monkeypatch.setattr(safe_reader, "read_page",
                        lambda lead: official_case(
                            url=lead["url"], status="SNIPPET_ONLY"))
    result = collect_public(QA04, as_of="2026-12-23",
                            key="offline-key", model="offline-model",
                            base="https://example.invalid/v1")
    assert result["ai6_direct_pemilu_case_read"] == "UNAVAILABLE"
    assert result["ai6_priority_pemilu_case_id"] == ""
    assert not result["sources"]


def test_qa04_existing_read_national_case_preferred_without_extra_fetch(monkeypatch):
    from app.unified_ai import web as safe_reader
    patch_search(monkeypatch, [official_case(sid="WEB-EXISTING")])
    monkeypatch.setattr(law_sources, "read_primary_process_provisions",
                        lambda: None)
    monkeypatch.setattr(
        safe_reader, "read_page", lambda lead: (_ for _ in ()).throw(
            AssertionError("Do not re-fetch verified national case")))
    result = collect_public(QA04, as_of="2026-12-23",
                            key="offline-key", model="offline-model",
                            base="https://example.invalid/v1")
    assert result["ai6_direct_pemilu_case_read"] == "EXISTING_READ"
    assert result["ai6_priority_pemilu_case_id"] == "WEB-EXISTING"
    assert result["sources"][0]["ai6_verified_pemilu_case"] is True


def test_qa04_retrieval_status_survives_ai6_orchestration():
    def researcher(*args, **kwargs):
        return {
            "status": "READ_SOURCES_AVAILABLE", "sources": [official_case()],
            "ai6_direct_primary_pdf_read": "UNAVAILABLE",
            "ai6_direct_pemilu_case_read": "READ",
            "ai6_priority_pemilu_case_id": "WEB-CASE-NATIONAL",
            "ai6_pemilu_case_probes": [
                {"case": "SUMSEL", "result": "READ_ELIGIBLE"}],
        }

    def synthesizer(cfg, sources, *args):
        assert cfg["ai6_qa04_retrieval"]["national_pemilu_case"] == "READ"
        assert cfg["ai6_qa04_retrieval"]["primary_pdf"] == "UNAVAILABLE"
        assert sources[0]["id"] == "WEB-CASE-NATIONAL"
        return {"body": "Source-bound answer."}, "COMPLETE"

    result = orchestrator.respond(
        QA04, as_of="2026-12-23", key="offline",
        model="offline", base="https://example.invalid/v1",
        public_clearance="PUBLIC",
        researcher=researcher, synthesizer=synthesizer)
    assert result["ai6_qa04_retrieval"]["national_pemilu_case"] == "READ"
    assert result["ai6_qa04_retrieval"]["case_read_probes"][0]["case"] == "SUMSEL"


def test_qa04_model_input_marks_actual_primary_and_case_sources(monkeypatch):
    supplied = [official_primary(), official_case()]
    supplied[1]["ai6_verified_pemilu_case"] = True
    calls = []

    class Response:
        status_code = 200
        def json(self):
            return {"raw": {"title": "Penanganan", "body": (
                "Kajian awal dan pleno mendahului registrasi. [["
                + law_sources.SOURCE_ID + "]] "
                "Perkara Pemilu dalam sumber resmi diteruskan kepada "
                "penyidik. [[WEB-CASE-NATIONAL]]"),
                "draft": "", "table": {"title": "", "columns": [], "rows": []},
                "open_questions": [], "source_ids": [
                    law_sources.SOURCE_ID, "WEB-CASE-NATIONAL"]}}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            calls.append(json)
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda response: json.dumps(response["raw"]))
    # This test targets the evidence packet, not the shared AI5 sanitizer.
    # Existing integration tests separately cover sanitizer and citation gates.
    monkeypatch.setattr(engine, "sanitize",
                        lambda raw, sources, cfg, web_status: raw)
    monkeypatch.setattr(reasoning.verification, "review",
                        lambda *args: {"status": "MODEL_REVIEW_NO_ISSUES",
                                       "issues": []})
    cfg = {"question": QA04, "today": "2026-12-23",
           "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
           "source_mode": "WEB_ONLY",
           "source_support_audit_required": True}
    result, status = reasoning.synthesize(
        cfg, supplied, "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE" and result is not None
    packet = json.loads(calls[0]["input"][1]["content"])
    priority = packet["priority_evidence"]
    assert priority["primary_law_source_ids"] == [law_sources.SOURCE_ID]
    assert priority["national_pemilu_case_source_ids"] == ["WEB-CASE-NATIONAL"]


def test_qa04_secondary_jdih_pdf_preserves_actual_citation_url(monkeypatch):
    requested = []

    def fetch(url=law_sources.OFFICIAL_PDF):
        requested.append(url)
        return None if url == law_sources.OFFICIAL_PDF else b"%PDF-fixture"

    monkeypatch.setattr(law_sources, "_fetch_pdf_bytes", fetch)
    monkeypatch.setattr(law_sources, "_pdf_page_text",
                        lambda raw: (IDENTITY, ARTICLES))
    row = law_sources.read_primary_process_provisions()
    assert requested == [law_sources.OFFICIAL_PDF, law_sources.JDIH_PDF]
    assert row is not None and row["url"] == law_sources.JDIH_PDF
    assert row["resolved_url"] == law_sources.JDIH_PDF
    assert row["read_status"] == "READ"
    assert procedure.has_primary_report_sequence([row])


def test_qa04_pdf_reader_rejects_unapproved_download_location():
    assert law_sources._fetch_pdf_bytes(
        "https://untrusted.example.org/Download/311279/perbawaslu_2022_7.pdf"
    ) is None


def test_qa04_jdih_pdf_keeps_primary_generation_priority(monkeypatch):
    supplied = official_primary()
    supplied["url"] = law_sources.JDIH_PDF
    supplied["resolved_url"] = law_sources.JDIH_PDF
    calls = []

    class Response:
        status_code = 200
        def json(self):
            return {"raw": {
                "title": "Penanganan", "body":
                    "Prosedur hukum meliputi kajian awal dan registrasi. [["
                    + law_sources.SOURCE_ID + "]]",
                "draft": "", "table": {"title": "", "columns": [], "rows": []},
                "open_questions": [], "source_ids": [law_sources.SOURCE_ID],
            }}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            calls.append(json)
            return Response()

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda response: json.dumps(response["raw"]))
    monkeypatch.setattr(engine, "sanitize",
                        lambda raw, sources, cfg, web_status: raw)
    monkeypatch.setattr(reasoning.verification, "review",
                        lambda *args: {"status": "MODEL_REVIEW_NO_ISSUES",
                                       "issues": []})
    cfg = {"question": QA04, "today": "2026-12-23",
           "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
           "source_mode": "WEB_ONLY",
           "source_support_audit_required": True}
    reasoning.synthesize(cfg, [supplied], "READ_SOURCES_AVAILABLE", {},
                         "offline-key", "offline-model",
                         "https://example.invalid/v1")
    packet = json.loads(calls[0]["input"][1]["content"])
    assert packet["priority_evidence"]["primary_law_source_ids"] == [
        law_sources.SOURCE_ID]
