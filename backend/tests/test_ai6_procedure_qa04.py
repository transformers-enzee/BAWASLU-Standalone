"""AI6 QA04: Indonesian case-handling source safety and useful recovery.

All READ passages here are synthetic fixtures; no external model/search calls.
Tests check truthful attribution, not the current legal validity of a provision.
"""
import json

import httpx

from app.ai5 import engine, web as ai5_web
from app.ai6 import procedure, verification
from app.ai6.reasoning import synthesize
from app.ai6.research import collect_public


QA04 = (
    "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
    "Pemilu dari tahap penerimaan hingga tindak lanjut. "
    "Sertakan dasar hukum dan contoh kasus."
)

OFFICIAL_URL = (
    "https://bandarlampung.bawaslu.go.id/berita/"
    "bawaslupedia-bawaslu-jelaskan-enam-tahapan-"
    "penanganan-pelanggaran-pemilu"
)

PROCESS_TEXT = (
    "Bawaslu menjelaskan penanganan dugaan pelanggaran Pemilu. "
    "Tahap pertama ialah temuan atau laporan dugaan pelanggaran dari masyarakat "
    "atau pengawas pemilu. Tahap kedua adalah kajian awal untuk melihat "
    "persyaratan yang perlu diperiksa. Setelah itu terdapat registrasi dan "
    "pemeriksaan dengan memanggil pihak terkait serta mengumpulkan alat bukti. "
    "Hasil pemeriksaan kemudian dibahas dalam rapat pleno. "
    "Tahap lain yang dijelaskan adalah putusan dan rekomendasi serta "
    "tindak lanjut oleh pihak terkait sesuai ketentuan. "
    "Penjelasan juga menyebut Undang-Undang Nomor 7 Tahun 2017."
)


def page(*, url=OFFICIAL_URL, read_status="READ",
         kind="PUBLIC_OFFICIAL", excerpt=PROCESS_TEXT, sid="WEB-QA04-1"):
    return {
        "id": sid,
        "type": kind,
        "read_status": read_status,
        "url": url,
        "title": "BawasluPedia: Enam Tahapan Penanganan Pelanggaran Pemilu",
        "excerpt": excerpt,
    }


def config(question=QA04):
    return {
        "question": question, "today": "2026-12-23",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
    }


def raw(body):
    return {
        "title": "Penanganan",
        "body": body,
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-QA04-1"],
    }


def fake_synthesis_client(monkeypatch, answers):
    calls = []

    class Response:
        status_code = 200
        def __init__(self, response):
            self.response = response
        def json(self):
            return {"raw": self.response}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            calls.append(json)
            return Response(answers.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda data: json.dumps(data["raw"]))
    return calls


def test_qa04_recover_indonesian_case_process_after_two_failed_claim_audits(monkeypatch):
    bad = raw("Bawaslu otomatis menjatuhkan vonis pidana. [[WEB-QA04-1]]")
    calls = fake_synthesis_client(monkeypatch, [bad, bad])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "UNSUPPORTED_CLAIMS",
        "issues": [{
            "line_index": 0,
            "statement": bad["body"],
            "reason": "Bukti tidak menyebut vonis pidana Bawaslu.",
        }],
    })
    cfg = config()
    result, status = synthesize(
        cfg, [page()], "READ_SOURCES_AVAILABLE", {},
        "synthetic-key", "synthetic-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(calls) == 2
    assert "otomatis menjatuhkan vonis pidana" not in result["body"]
    for phrase in ("Kajian awal", "Registrasi", "Pemeriksaan", "Rapat pleno",
                   "Tindak lanjut", "Contoh hipotetis", "Batasan sumber"):
        assert phrase.lower() in result["body"].lower()
    assert "[[WEB-QA04-1]]" in result["body"]
    assert result["source_ids"] == ["WEB-QA04-1"]
    assert "2 hari kerja" not in result["body"]
    assert "Pasal 15" not in result["body"]
    assert cfg["source_verification"]["status"] == "SOURCE_BOUNDED_OFFICIAL_PROCEDURE"
    assert cfg["source_verification"]["independently_model_verified"] is False


def test_qa04_normal_verified_answer_is_untouched(monkeypatch):
    good = raw("Bawaslu menerima laporan untuk pemeriksaan. [[WEB-QA04-1]]")
    calls = fake_synthesis_client(monkeypatch, [good])
    monkeypatch.setattr(verification, "review", lambda *a: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = config()
    result, status = synthesize(
        cfg, [page()], "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(calls) == 1
    assert result["body"] == good["body"]
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"


def test_qa04_unread_third_party_and_metadata_never_authorize_recovery():
    for unsafe in (
        page(read_status="SNIPPET_ONLY"),
        page(kind="PUBLIC_REPORT"),
        page(url="https://unknown.example.org/bawaslu"),
        page(excerpt="Bawaslu announces an event. " * 12),
    ):
        assert procedure.read_source_process(QA04, [unsafe], "Indonesian") is None
        assert procedure.has_official_process([unsafe]) is False


def test_qa04_unrelated_and_wrong_language_do_not_force_procedure():
    assert procedure.read_source_process(
        "Explain worldwide climate trends", [page()], "Indonesian") is None
    assert procedure.read_source_process(QA04, [page()], "English") is None
    assert procedure.read_source_process(QA04, [page()], "Malay") is None
    assert procedure.is_process_question(QA04)
    assert not procedure.is_process_question("What are the duties of Bawaslu?")


def test_qa04_source_bound_fallback_does_not_fabricate_legal_basis():
    no_law = page(excerpt=PROCESS_TEXT.replace(
        "Undang-Undang Nomor 7 Tahun 2017", "ketentuan yang berlaku"))
    output = procedure.read_source_process(QA04, [no_law], "Indonesian")
    assert output is not None
    assert "Undang-Undang Nomor 7 Tahun 2017" not in output["body"]
    assert "7 hari" not in output["body"]


def test_qa04_enriches_only_eligible_official_read_passages():
    cfg = config()
    row = page()
    source_rows = [row, page(sid="WEB-QA04-2", kind="PUBLIC_REPORT")]
    model_packet = [
        {"id": "WEB-QA04-1", "eligible": True, "excerpt": "trimmed"},
        {"id": "WEB-QA04-2", "eligible": True, "excerpt": "trimmed"},
    ]
    adjusted = procedure.enrich_model_packet(cfg, source_rows, model_packet)
    assert "kajian awal" in adjusted[0]["excerpt"]
    assert adjusted[1]["excerpt"] == "trimmed"
    assert model_packet[0]["excerpt"] == "trimmed"


def test_qa04_direct_official_read_uses_existing_guarded_page_reader(monkeypatch):
    from app.unified_ai import web as safe_reader
    from app.ai6 import law_sources
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", lambda: None)

    irrelevant = {
        "id": "WEB-IRRELEVANT", "type": "PUBLIC_REPORT",
        "read_status": "READ", "url": "https://example.org/general",
        "title": "General Bawaslu commentary",
        "excerpt": "Bawaslu comments on election public awareness.",
    }
    called = []
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "READ_SOURCES_AVAILABLE",
                                       "sources": [irrelevant]})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})

    def read_page(lead):
        called.append(lead["url"])
        return page(sid="WEB-OTHER-1")

    monkeypatch.setattr(safe_reader, "read_page", read_page)
    result = collect_public(QA04, as_of="2026-12-23",
                            key="fixture-key", model="fixture-model",
                            base="https://example.invalid/v1")
    assert called[0] == OFFICIAL_URL
    assert len(called) == 3  # Two bounded national case URLs can be attempted.
    assert "sumenep.bawaslu.go.id" in called[1]
    assert "sumsel.bawaslu.go.id" in called[2]
    assert result["ai6_direct_official_process_read"] == "READ"
    assert result["read_count"] == 2
    assert procedure.has_official_process(result["sources"])
    assert result["sources"][1]["id"] == "WEB-AI6-PROCEDURE-1"


def test_qa04_unread_direct_result_is_never_used(monkeypatch):
    from app.unified_ai import web as safe_reader
    from app.ai6 import law_sources
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", lambda: None)
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "READ_SOURCES_AVAILABLE",
                                       "sources": []})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    monkeypatch.setattr(safe_reader, "read_page",
                        lambda lead: page(read_status="SNIPPET_ONLY"))
    result = collect_public(QA04, as_of="2026-12-23",
                            key="fixture-key", model="fixture-model",
                            base="https://example.invalid/v1")
    assert result["read_count"] == 0
    assert result["ai6_direct_official_process_read"] == "UNAVAILABLE"
    assert result["sources"] == []


def test_qa04_backup_official_page_recovers_when_primary_cannot_be_read(monkeypatch):
    from app.unified_ai import web as safe_reader
    from app.ai6 import law_sources
    monkeypatch.setattr(law_sources, "read_primary_process_provisions", lambda: None)
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "NO_READABLE_PAGES", "sources": []})
    monkeypatch.setattr(ai5_web, "fill_answer_gaps",
                        lambda *args: {"sources": [], "attempts": []})
    calls = []

    def read_page(lead):
        calls.append(lead["url"])
        if "bandarlampung" in lead["url"]:
            return page(read_status="SNIPPET_ONLY")
        return page(url=lead["url"], sid="WEB-QA04-BOJONEGORO")

    monkeypatch.setattr(safe_reader, "read_page", read_page)
    result = collect_public(
        QA04, as_of="2026-12-23", key="fixture-key",
        model="fixture-model", base="https://example.invalid/v1")
    assert len(calls) == 4  # Two procedure and two national-case probes.
    assert "bandarlampung.bawaslu.go.id" in calls[0]
    assert "bojonegoro.bawaslu.go.id" in calls[1]
    assert "sumenep.bawaslu.go.id" in calls[2]
    assert "sumsel.bawaslu.go.id" in calls[3]
    assert result["ai6_direct_official_process_read"] == "READ"
    assert result["read_count"] == 1
    assert result["sources"][0]["id"] == "WEB-AI6-PROCEDURE-1"
    assert procedure.has_official_process(result["sources"])
