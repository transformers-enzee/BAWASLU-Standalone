"""QA04 stability: user-observed failures, source support, legal order and language.

All model responses and source passages are offline synthetic fixtures.
This does not represent a live web/Render acceptance test.
"""
import json
import re

import httpx

from app.ai5 import engine
from app.ai6 import presentation, procedure, quality, recovery, verification
from app.ai6.reasoning import synthesize


QA04 = ("Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
        "Pemilu dari tahap penerimaan hingga tindak lanjut. "
        "Sertakan dasar hukum dan contoh kasus.")

PRIMARY = (
    "Peraturan Bawaslu Nomor 7 Tahun 2022 tentang penanganan laporan pelanggaran "
    "Pemilu. Pasal 15 Bawaslu menyusun kajian awal terhadap Laporan, meneliti "
    "syarat formal dan materiel serta jenis dugaan pelanggaran. "
    "Pasal 16 hasil kajian awal diputuskan melalui rapat pleno. "
    "Pasal 17 hasil kajian awal dicatatkan dalam buku register Laporan "
    "dan diberi nomor registrasi. "
    "Setelah itu ada pemeriksaan dengan memanggil pihak terkait, "
    "penerbitan rekomendasi atau putusan, dan tindak lanjut."
)


def source(*, text=PRIMARY, url="https://peraturan.bpk.go.id/Download/311279/perbawaslu_2022_7.pdf",
           read_status="READ"):
    return {
        "id": "WEB-PRIMARY", "type": "PUBLIC_OFFICIAL",
        "read_status": read_status, "url": url,
        "title": "Perbawaslu Nomor 7 Tahun 2022",
        "excerpt": text,
    }


def answer(body):
    return {"title": "Penanganan pelanggaran pemilu", "body": body,
            "draft": "", "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-PRIMARY"]}


def config():
    return {"question": QA04, "today": "2026-12-23",
            "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
            "source_mode": "WEB_ONLY", "recent": False,
            "source_support_audit_required": True}


BAD_BODY = (
    "Proses pelaporan Bawaslu pada umumnya dijelaskan dalam tahapan berikut. "
    "[[WEB-PRIMARY]]\n\n"
    "### 1. Registrasi\n\n"
    "Laporan kemudian diregistrasi. [[WEB-PRIMARY]]\n\n"
    "### 2. Kajian awal\n\n"
    "Bawaslu meneliti laporan. [[WEB-PRIMARY]]"
)

GOOD_BODY = (
    "Berdasarkan pasal yang benar-benar terbaca, kajian awal mendahului "
    "registrasi laporan Pemilu. [[WEB-PRIMARY]]\n\n"
    "### 1. Kajian awal\n\n"
    "Persyaratan diperiksa. [[WEB-PRIMARY]]\n\n"
    "### 2. Rapat pleno hasil kajian awal\n\n"
    "Hasil kajian awal dibahas. [[WEB-PRIMARY]]\n\n"
    "### 3. Registrasi\n\n"
    "Laporan yang memenuhi syarat diberi nomor registrasi. [[WEB-PRIMARY]]"
)


def fake_model(monkeypatch, drafts):
    called = []

    class Response:
        status_code = 200
        def __init__(self, draft):
            self.draft = draft
        def json(self):
            return {"raw": self.draft}

    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            called.append(json)
            return Response(drafts.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text", lambda payload: json.dumps(payload["raw"]))
    return called


def test_qa04_source_note_no_unrelated_ai_language():
    for language in ("Indonesian", "Malay", "English"):
        note = recovery.support_note(language, 2)
        assert len(note) > 30
        assert "AI" not in note
        assert "saran penggunaan AI" not in note
    assert "diverifikasi" in recovery.support_note("Indonesian", 2)


def test_qa04_post_audit_removed_heading_is_marked_partial_without_fake_step():
    original = answer(
        "## Jawaban singkat\n\nLaporan dugaan pelanggaran ditelaah. [[WEB-PRIMARY]]\n\n"
        "### 1. Penerimaan laporan\n\n"
        "Penerimaan otomatis membuktikan kesalahan. [[WEB-PRIMARY]]\n\n"
        "### 2. Registrasi\n\n"
        "Registrasi tidak menetapkan kesalahan. [[WEB-PRIMARY]]\n\n"
        "### 3. Kajian awal\n\n"
        "Persyaratan diperiksa. [[WEB-PRIMARY]]"
    )
    partial = answer(
        "## Jawaban singkat\n\nLaporan dugaan pelanggaran ditelaah. [[WEB-PRIMARY]]\n\n"
        "### 2. Registrasi\n\n"
        "Registrasi tidak menetapkan kesalahan. [[WEB-PRIMARY]]\n\n"
        "### 3. Kajian awal\n\n"
        "Persyaratan diperiksa. [[WEB-PRIMARY]]"
    )
    fixed = presentation.repair_after_evidence_removal(
        partial, original=original, language="Indonesian")
    body = fixed["body"]
    assert "### 2. Registrasi" not in body
    assert "### 3. Kajian awal" not in body
    assert "### Registrasi" in body
    assert "### Kajian awal" in body
    assert "**Batasan tahapan:**" in body
    assert "otomatis membuktikan kesalahan" not in body
    assert fixed["source_ids"] == original["source_ids"]


def test_qa04_numbered_heading_repair_does_not_invent_deleted_stage():
    draft = answer(
        "### 2. Kajian awal\n\nPemeriksaan persyaratan. [[WEB-PRIMARY]]\n\n"
        "### 4. Registrasi\n\nPencatatan nomor. [[WEB-PRIMARY]]"
    )
    fixed = presentation.repair_after_evidence_removal(draft)
    assert re.findall(r"(?m)^### (\d+)\.", fixed["body"]) == ["1", "2"]
    assert fixed["source_ids"] == ["WEB-PRIMARY"]


def test_qa04_dasar_hukum_triggers_primary_procedure_research():
    assert quality.is_legal_request(QA04)
    contract = presentation.build_contract(QA04)
    assert contract["case_lifecycle"] and contract["depth"] == "substantial"
    instructions = " ".join(contract["instructions"]).lower()
    assert "pasal 15" in instructions and "pasal 16" in instructions
    assert "pasal 17" in instructions
    assert "do not state registration comes before kajian awal" in instructions
    gaps = quality.gaps_to_research(QA04, [])
    assert any("Perbawaslu Nomor 7 Tahun 2022" in item for item in gaps)
    assert any("Pasal 15" in item and "Pasal 17" in item for item in gaps)


def test_qa04_primary_evidence_mandatory_for_chronology_gate():
    assert procedure.has_primary_report_sequence([source()])
    assert procedure.report_timeline_misordered(answer(BAD_BODY), [source()], QA04)
    assert not procedure.report_timeline_misordered(answer(GOOD_BODY), [source()], QA04)
    assert not procedure.report_timeline_misordered(
        answer(BAD_BODY), [source(read_status="SNIPPET_ONLY")], QA04)
    assert not procedure.report_timeline_misordered(
        answer(BAD_BODY), [source(url="https://news.example.org/overview")], QA04)
    assert not procedure.report_timeline_misordered(
        answer(BAD_BODY), [source()], "What are Bawaslu's duties?")


def test_qa04_model_rewrites_misordered_general_statutory_timeline(monkeypatch):
    requests = fake_model(monkeypatch, [answer(BAD_BODY), answer(GOOD_BODY)])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = config()
    result, status = synthesize(cfg, [source()], "READ_SOURCES_AVAILABLE", {},
                                "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(requests) == 2
    assert result["body"] == GOOD_BODY
    assert "Registrasi\n\nLaporan kemudian" not in result["body"]
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"


def test_qa04_fallback_after_second_misordered_draft_is_source_bound(monkeypatch):
    requests = fake_model(monkeypatch, [answer(BAD_BODY), answer(BAD_BODY)])
    cfg = config()
    result, status = synthesize(cfg, [source()], "READ_SOURCES_AVAILABLE", {},
                                "offline-key", "offline-model",
                                "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(requests) == 2
    assert cfg["source_verification"]["status"] == "SOURCE_BOUNDED_OFFICIAL_PROCEDURE"
    assert "Kajian awal" in result["body"]
    assert "Registrasi" in result["body"]
    assert result["body"].index("Kajian awal") < result["body"].index("Registrasi")
    assert "otomatis membuktikan" not in result["body"]
    assert "2 hari kerja" not in result["body"]
