"""QA04B real failure reproduction: fallback must use verified legal evidence.

All tests are offline; no live API, registry publication or Render mutation.
A source-grounded explanation is still independently audited, never blindly
marked PASS, and is unavailable for unread or spoofed documents.
"""
import json

import httpx

from app.ai5 import engine
from app.ai6 import law_sources, plenary_recovery, presentation, verification
from app.ai6.reasoning import synthesize


QA04B = (
    "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno hasil "
    "kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan fungsi, waktu "
    "pelaksanaan, dan hasil masing-masing tahap berdasarkan Perbawaslu "
    "Nomor 7 Tahun 2022."
)
EARLY = (
    "Pasal 15 Kajian awal dilaksanakan untuk meneliti syarat formal, syarat "
    "materiil, dan jenis dugaan pelanggaran Pemilu. Kajian awal disusun "
    "paling lama 2 (dua) hari setelah Laporan disampaikan. "
    "Pasal 16 Hasil kajian awal meliputi laporan memenuhi syarat atau "
    "tidak memenuhi syarat. Hasil kajian awal diputuskan melalui rapat pleno "
    "Bawaslu dan dituangkan dalam Formulir Model B.7. "
    "Pasal 17 Laporan yang memenuhi syarat dicatat pada buku register "
    "dan diberikan nomor registrasi setelah hasil kajian awal."
)
LATER = (
    "Pasal 36 Kajian dugaan pelanggaran memuat kasus posisi, daftar bukti, "
    "fakta dan analisis, kesimpulan, serta rekomendasi. Kajian dugaan "
    "pelanggaran diputuskan dalam rapat pleno dan dituangkan dalam "
    "Formulir Model B.13. "
    "Pasal 37 Hasil kajian dikategorikan sebagai Pelanggaran Pemilu atau "
    "bukan Pelanggaran Pemilu. "
    "Pasal 48 Penghentian temuan atau laporan karena tidak terbukti "
    "diputuskan dalam rapat pleno Bawaslu. "
    "Pasal 49 Rekomendasi terhadap pelanggaran peraturan perundang-undangan "
    "lain diputuskan dalam rapat pleno Bawaslu."
)


def vetted_sources():
    common = {
        "type": "PUBLIC_OFFICIAL",
        "read_status": "READ",
        "basis": "LIVE_PRIMARY_PDF_PROVISION_READ",
        "url": law_sources.OFFICIAL_PDF,
    }
    return [
        {**common, "id": law_sources.SOURCE_ID,
         "title": "Perbawaslu 7 Tahun 2022 Pasal 15-17",
         "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
         "excerpt": EARLY},
        {**common, "id": law_sources.FOLLOWUP_SOURCE_ID,
         "title": "Perbawaslu 7 Tahun 2022 Pasal 36-49",
         "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
         "excerpt": LATER},
    ]


def options():
    return {
        "question": QA04B, "today": "2026-12-24",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
        "qa04_plenary_comparison": True,
    }


def fake_model(monkeypatch, replies):
    posts = []
    class Response:
        status_code = 200
        def __init__(self, raw):
            self.raw = raw
        def json(self):
            return {"raw": self.raw}
    class Client:
        def __init__(self, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def post(self, url, json, headers):
            posts.append(json)
            return Response(replies.pop(0))
    monkeypatch.setattr(httpx, "Client", Client)
    monkeypatch.setattr(engine, "_text",
                        lambda payload: json.dumps(payload["raw"]))
    return posts


def short_reply():
    return {
        "title": "Pleno kajian awal",
        "body": ("Hasil kajian awal diputuskan melalui rapat pleno "
                 "sebelum registrasi. [[" + law_sources.SOURCE_ID + "]]"),
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": [law_sources.SOURCE_ID],
    }


def test_qa04b_source_recovery_contains_both_explanations_and_citations():
    sources = vetted_sources()
    result = plenary_recovery.source_bounded_comparison(
        sources, "Indonesian")
    assert result is not None
    assert presentation.plenary_comparison_missing_parts(result) == []
    assert result["source_ids"] == [
        law_sources.SOURCE_ID, law_sources.FOLLOWUP_SOURCE_ID]
    assert "## 1." in result["body"] and "## 2." in result["body"]
    assert "**Fungsi.**" in result["body"]
    assert result["body"].count("**Waktu pelaksanaan.**") == 2
    assert result["body"].count("**Hasil.**") == 2
    assert "Pasal 48" in result["body"] and "Pasal 49" in result["body"]
    assert "2 hari" in result["body"]
    assert "[unverified citation removed]" not in result["body"]
    assert "Jawaban terbatas" not in result["body"]
    assert "Catatan sumber" not in result["body"]


def test_qa04b_missing_unread_wrong_law_or_incomplete_excerpts_do_not_recover():
    sources = vetted_sources()
    assert plenary_recovery.verified_pair(sources) is not None
    for change in (
        {"read_status": "SNIPPET_ONLY"},
        {"type": "PRIVATE_REPORT"},
        {"basis": "SEARCH_SNIPPET"},
        {"url": "https://example.com/unverified-statute.pdf"},
        {"document_type": "HTML"},
        {"excerpt": "Pasal 36 Pasal 37 Pasal 48 Pasal 49"},
    ):
        copy = [{**row} for row in sources]
        copy[1].update(change)
        assert plenary_recovery.source_bounded_comparison(
            copy, "Indonesian") is None
    copy = [{**row} for row in sources]
    copy[0]["excerpt"] = "Peraturan tidak lengkap."
    assert plenary_recovery.source_bounded_comparison(
        copy, "Indonesian") is None
    assert plenary_recovery.source_bounded_comparison(
        sources, "English") is None


def test_qa04b_real_limited_answer_trigger_is_now_recovered_from_law(
        monkeypatch):
    # Exactly the observed failure: three independent drafts omit the
    # second plenary even though both official primary-law groups are READ.
    requests = fake_model(monkeypatch, [short_reply()] * 3)
    audits = []
    def reviewer(candidate, *args):
        audits.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", reviewer)
    cfg = options()
    result, status = synthesize(
        cfg, vetted_sources(), "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(requests) == 3
    assert len(audits) == 4  # initial, two repairs, independent final review
    assert "## 1." in result["body"] and "## 2." in result["body"]
    assert presentation.plenary_comparison_missing_parts(result) == []
    assert cfg["source_verification"]["status"] == "MODEL_REVIEW_NO_ISSUES"
    assert cfg["source_verification"]["source_bound_primary_recovery"] is True
    assert cfg["source_verification"]["primary_evidence_coverage"] == (
        "BOTH_VERIFIED_GROUPS")
    assert "Jawaban terbatas" not in str(result)
    assert "Catatan sumber" not in str(result)
    assert "[unverified citation removed]" not in str(result)


def test_qa04b_verified_recovery_still_fails_closed_if_auditor_disagrees(
        monkeypatch):
    requests = fake_model(monkeypatch, [short_reply()] * 3)
    def reviewer(candidate, *args):
        if "## 2." in candidate["body"]:
            return {"status": "UNSUPPORTED_CLAIMS", "issues": [
                {"line_index": 0,
                 "statement": "Plenary claim",
                 "reason": "Cannot verify against actual source"}]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", reviewer)
    cfg = options()
    result, status = synthesize(
        cfg, vetted_sources(), "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(requests) == 3
    assert "## 2." not in result["body"]
    assert cfg["source_verification"]["status"] != "MODEL_REVIEW_NO_ISSUES"
    assert not cfg["source_verification"].get("source_bound_primary_recovery")


def test_qa04b_unread_source_never_becomes_automatic_answer(
        monkeypatch):
    sources = vetted_sources()
    sources[1]["read_status"] = "SNIPPET_ONLY"
    requests = fake_model(monkeypatch, [short_reply()] * 2)
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = options()
    result, status = synthesize(
        cfg, sources, "READ_SOURCES_AVAILABLE", {},
        "offline-key", "offline-model", "https://example.invalid/v1")
    assert status == "COMPLETE"
    assert len(requests) <= 2
    assert not cfg.get("source_verification", {}).get(
        "source_bound_primary_recovery", False)
    assert "## 2." not in result["body"]
