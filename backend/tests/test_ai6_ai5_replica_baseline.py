"""Offline AI6-only protection of the frozen AI5 research/answer brain.

These are contract and scenario tests, NOT claims of passing live WWW or
Knowledge Depository retrieval. Production/staging QA remains mandatory.
"""
import json

import httpx

from app.ai5 import engine as ai5_engine
from app.ai6 import (
    ai5_brain_snapshot as pinned, ai5_replica, chat, law_sources,
    plenary_recovery, verification,
)
from app.ai6.reasoning import synthesize


QA04B = (
    "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
    "hasil kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan fungsi, "
    "waktu pelaksanaan, dan hasil masing-masing tahap berdasarkan "
    "Perbawaslu Nomor 7 Tahun 2022."
)
EARLY = (
    "Pasal 15 Kajian awal dilaksanakan untuk meneliti syarat formal, syarat "
    "materiil dan jenis dugaan pelanggaran Pemilu. Kajian awal disusun paling "
    "lama 2 (dua) hari setelah laporan disampaikan. "
    "Pasal 16 Hasil kajian awal disimpulkan melalui rapat pleno Bawaslu, "
    "hasil kajian awal diputuskan melalui rapat pleno dan Formulir Model B.7. "
    "Pasal 17 Laporan memenuhi syarat dicatat pada buku register "
    "dan diberi nomor registrasi."
)
LATER = (
    "Pasal 36 Kajian dugaan pelanggaran memuat kasus posisi, fakta dan "
    "analisis, kesimpulan dan rekomendasi, diputuskan dalam rapat pleno, "
    "serta Formulir Model B.13. "
    "Pasal 37 Hasil kajian: Pelanggaran Pemilu atau bukan Pelanggaran Pemilu. "
    "Pasal 48 Penghentian temuan atau laporan karena tidak terbukti diputuskan "
    "dalam rapat pleno Bawaslu. "
    "Pasal 49 Rekomendasi dugaan pelanggaran peraturan perundang-undangan lain "
    "diputuskan dalam rapat pleno Bawaslu."
)


def official_pair():
    common = {"type": "PUBLIC_OFFICIAL", "read_status": "READ",
              "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
              "url": law_sources.OFFICIAL_PDF}
    return [
        {**common, "id": law_sources.SOURCE_ID,
         "title": "Perbawaslu 7/2022 Pasal 15-17",
         "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
         "excerpt": EARLY},
        {**common, "id": law_sources.FOLLOWUP_SOURCE_ID,
         "title": "Perbawaslu 7/2022 Pasal 36/37/48/49",
         "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
         "excerpt": LATER},
    ]


def full_answer():
    return {"title": "Perbandingan dua pleno", "body": (
        "Pleno hasil kajian awal sebelum registrasi memutuskan kelayakan "
        "laporan pada Pasal 16. [[" + law_sources.SOURCE_ID + "]]\n\n"
        "Setelah pemeriksaan, kajian dugaan pelanggaran diputuskan dalam "
        "pleno sesuai Pasal 36, dan hasilnya dibedakan dalam Pasal 37. "
        "[[" + law_sources.FOLLOWUP_SOURCE_ID + "]]"),
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": [
            law_sources.SOURCE_ID, law_sources.FOLLOWUP_SOURCE_ID]}


def brief_answer():
    return {"title": "Pleno awal", "body": (
        "Kajian awal diputuskan sebelum registrasi. [["
        + law_sources.SOURCE_ID + "]]"),
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": [law_sources.SOURCE_ID]}


def options(question=QA04B, *, audit=True):
    return {"question": question, "today": "2026-12-24",
            "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
            "source_mode": "WEB_ONLY", "recent": False,
            "qa04_plenary_comparison": question == QA04B,
            "source_support_audit_required": audit,
            "brain_profile": ai5_replica.PROFILE}


def fake_responses(monkeypatch, answers):
    """Intercept outbound AI6 model calls without contacting the network."""
    sent = []
    responses = list(answers)

    class Response:
        status_code = 200

        def __init__(self, raw):
            self.raw = raw

        def json(self):
            return {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": json.dumps(
                    self.raw, ensure_ascii=False)}]}]}

    class Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, json, headers):
            sent.append(json)
            return Response(responses.pop(0))

    monkeypatch.setattr(httpx, "Client", Client)
    return sent


def test_frozen_ai5_brain_matches_original_except_identity():
    assert pinned.SYSTEM.replace(
        "You are AI-6:", "You are AI-5:", 1) == ai5_engine.SYSTEM
    assert pinned._schema() == ai5_engine._schema()
    cfg = {"question": "How are cases handled?"}
    assert pinned.model_sources(cfg, official_pair()) == (
        ai5_engine.model_sources(cfg, official_pair()))
    raw = full_answer()
    assert pinned.sanitize(raw, official_pair(), {
        "question": "Explain", "recent": False
    }, "READ_SOURCES_AVAILABLE") == ai5_engine.sanitize(
        raw, official_pair(), {"question": "Explain", "recent": False},
        "READ_SOURCES_AVAILABLE")
    assert "You are AI-5:" not in pinned.SYSTEM


def test_ai5_replica_uses_original_model_contract_and_preserves_history(
        monkeypatch):
    sent = fake_responses(monkeypatch, [full_answer()])
    options_ = options(audit=False)
    history = [{"question": "Earlier Pemilu report",
                "answer": "Earlier answer, not evidence"}]
    answer, status = synthesize(
        options_, official_pair(), "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1",
        history=history)
    assert status == "COMPLETE"
    assert answer["source_ids"] == [
        law_sources.SOURCE_ID, law_sources.FOLLOWUP_SOURCE_ID]
    assert "rapat" in answer["body"] or "kajian" in answer["body"]
    assert len(sent) == 1
    request = sent[0]
    assert request["store"] is False
    assert request["max_output_tokens"] == 6500
    assert request["model"] == "fake-model"
    assert request["input"][0]["content"] == pinned.SYSTEM
    packet = json.loads(request["input"][1]["content"])
    assert packet["prior_conversation_not_independent_evidence"] == history
    assert packet["source_mode"] == "WEB_ONLY"
    assert len(packet["sources"]) == 2
    assert all(row["eligible"] for row in packet["sources"])
    assert "Pasal 49" in packet["sources"][1]["excerpt"]
    assert options_["source_verification"]["status"] == "NOT_RUN"


def test_qa04b_missing_second_plenary_restored_from_genuine_read_law(monkeypatch):
    assert plenary_recovery.verified_pair(official_pair())
    sent = fake_responses(monkeypatch, [brief_answer()])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = options()
    result, status = synthesize(
        cfg, official_pair(), "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1")
    assert status == "COMPLETE" and len(sent) == 1
    assert "Pasal 16" in result["body"] and "Pasal 36" in result["body"]
    assert law_sources.FOLLOWUP_SOURCE_ID in result["source_ids"]
    assert "Jawaban terbatas" not in result["title"]
    assert cfg["source_verification"]["status"] == (
        "SOURCE_BOUNDED_PRIMARY_UNAUDITED")
    assert cfg["source_verification"]["independently_model_verified"] is False


def test_qa04b_auditor_outage_does_not_erase_verified_primary_evidence(
        monkeypatch):
    sent = fake_responses(monkeypatch, [full_answer()])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = options()
    result, status = synthesize(
        cfg, official_pair(), "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(sent) == 1
    assert "Pasal 16" in result["body"] and "Pasal 36" in result["body"]
    assert "Jawaban terbatas" not in str(result)
    assert cfg["source_verification"]["status"] == (
        "SOURCE_BOUNDED_PRIMARY_UNAUDITED")
    assert cfg["source_verification"]["reason"] == "AUDIT_UNAVAILABLE"


def test_unread_pdf_cannot_become_legal_evidence(monkeypatch):
    sources = official_pair()
    sources[1]["read_status"] = "SNIPPET_ONLY"
    assert plenary_recovery.verified_pair(sources) is None
    fake_responses(monkeypatch, [brief_answer(), brief_answer()])
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    cfg = options()
    result, status = synthesize(
        cfg, sources, "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert law_sources.FOLLOWUP_SOURCE_ID not in result.get("source_ids", [])
    assert cfg["source_verification"]["status"] != "MODEL_REVIEW_NO_ISSUES"


def test_replica_respects_english_and_malay_question_language(monkeypatch):
    question = "How can Bawaslu handle reports of alleged election violations?"
    raw = {"title": "Evidence-based supervision",
           "body": ("Election supervisors review official reports and "
                    "evidence before reaching legal conclusions. "
                    "[[WEB-ONE]]"),
           "draft": "", "table": {"title": "", "columns": [], "rows": []},
           "open_questions": [], "source_ids": ["WEB-ONE"]}
    fake_responses(monkeypatch, [raw])
    cfg = options(question, audit=False)
    sources = [{"id": "WEB-ONE", "type": "PUBLIC_OFFICIAL",
                "url": "https://bawaslu.go.id/example",
                "read_status": "READ",
                "excerpt": "Election supervisors review official reports and evidence."}]
    answer, status = synthesize(
        cfg, sources, "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert answer["title"] == raw["title"]
    assert "Election supervisors" in answer["body"]
    assert cfg["source_verification"]["brain_profile"] == ai5_replica.PROFILE


def test_authenticated_ai6_chat_is_pinned_to_replica_profile():
    import inspect
    source = inspect.getsource(chat.run)
    assert 'cfg["brain_profile"] = "AI5_REPLICA_V1"' in source


def test_qa04b_verified_primary_recovery_passes_independent_audit(monkeypatch):
    fake_responses(monkeypatch, [brief_answer()])
    seen = []
    def reviewer(answer, *_):
        seen.append(answer["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": [],
                "examined_claims": 7, "total_cited_claims": 7}
    monkeypatch.setattr(verification, "review", reviewer)
    cfg = options()
    result, status = synthesize(
        cfg, official_pair(), "READ_SOURCES_AVAILABLE", {},
        "fake-key", "fake-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert seen and "Pasal 36" in seen[0]
    assert "Pasal 16" in result["body"]
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["source_bound_primary_recovery"] is True
    assert cfg["source_verification"]["independently_model_verified"] is True
