"""QA-05 cross-question follow-up evidence quality tests (offline only).

Test user-originated follow-up referencing previous official public evidence.
No Render login, external network request, AI5/DANIA modification or deploy.
"""
from app.ai6 import context
from app.ai6 import law_sources
from app.ai6 import verification


FIRST = (
    "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran Pemilu "
    "dari tahap penerimaan hingga tindak lanjut. Sertakan dasar hukum."
)
SECOND = (
    "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
    "hasil kajian awal dan rapat pleno hasil pemeriksaan? "
    "Jelaskan hasil masing-masing tahap berdasarkan Perbawaslu Nomor 7 Tahun 2022."
)
THIRD = "Mengapa laporan tersebut bisa dihentikan?"
FOURTH = "Apa dasar hukumnya dan siapa yang memutuskan penghentian tersebut?"


def official(sid=law_sources.FOLLOWUP_SOURCE_ID, *, url=None):
    return {
        "id": sid,
        "read_status": "READ",
        "type": "PUBLIC_OFFICIAL",
        "url": url or law_sources.JDIH_PDF,
        "title": "Perbawaslu Nomor 7 Tahun 2022",
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": (
            "Pasal 36(3) kajian dugaan pelanggaran diputuskan dalam rapat pleno. "
            "Pasal 37 memuat kategori hasil kajian pelanggaran Pemilu. "
            "Pasal 48(2) penghentian laporan yang tidak terbukti diputuskan "
            "dalam rapat pleno Bawaslu. "
            "Pasal 49(2) rekomendasi pelanggaran peraturan lain "
            "diputuskan dalam rapat pleno Bawaslu."
        ),
    }


def test_qa05_indonesian_case_followup_reuses_immediate_read_source():
    previous = {"question": SECOND, "sources": [official()]}
    query, antecedent = context.research_query(THIRD, [previous])
    assert antecedent is previous
    assert query.startswith(THIRD)
    assert FIRST not in query
    merged = context.append_prior_public_sources([], antecedent)
    assert [row["id"] for row in merged] == [law_sources.FOLLOWUP_SOURCE_ID]
    assert "Pasal 48" in merged[0]["excerpt"]


def test_qa05_third_and_fourth_turns_keep_evidence_context():
    old = {"question": SECOND, "sources": [official()]}
    query, antecedent = context.research_query(THIRD, [old])
    assert antecedent is old
    newer = {"question": THIRD, "sources": context.append_prior_public_sources(
        [], antecedent)}
    query2, next_anchor = context.research_query(FOURTH, [old, newer])
    assert next_anchor is newer
    assert FOURTH in query2
    assert [s["id"] for s in context.append_prior_public_sources(
        [], next_anchor)] == [law_sources.FOLLOWUP_SOURCE_ID]


def test_qa05_do_not_reuse_unrelated_or_cross_country_sources():
    source = official()
    for prompt in (
        "Apa yang terjadi dengan kontrak tersebut di Malaysia?",
        "Bagaimana klaim tersebut berkaitan dengan software deployment?",
        "Bagaimana laporan tersebut dalam kasus Pilkada?",
    ):
        older = {"question": SECOND, "sources": [source]}
        query, antecedent = context.research_query(prompt, [older])
        assert antecedent is None and query == prompt
    swapped = {"question": "Explain a mortgage statement.",
               "sources": [source]}
    query, antecedent = context.research_query(THIRD, [swapped])
    assert antecedent is None and query == THIRD


def test_qa05_fresh_law_amendment_never_inherits_stale_sources():
    previous = {"question": SECOND, "sources": [official()]}
    for prompt in (
        "Apakah aturan tersebut masih berlaku saat ini?",
        "Apa perubahan terbaru terkait ketentuan tersebut?",
    ):
        query, antecedent = context.research_query(prompt, [previous])
        assert antecedent is None and query == prompt


def test_qa05_previous_assistant_text_never_counts_as_public_evidence():
    old = {"question": SECOND, "sources": [
        {**official(), "read_status": "SNIPPET_ONLY"},
        {**official("WEB-PRIVATE"), "type": "PRIVATE_REPORT",
         "excerpt": "PRIVATE EVIDENCE"},
    ], "answer": {"body": "Invented legal outcome with [[WEB-PRIVATE]]."}}
    query, antecedent = context.research_query(THIRD, [old])
    if antecedent is not None:
        merged = context.append_prior_public_sources([], antecedent)
        assert merged == []
    assert FIRST not in query
    assert "PRIVATE EVIDENCE" not in query


def test_qa05_unread_citation_cannot_pass_source_audit():
    answer = {
        "title": "Tahap Pemilu",
        "body": "Bawaslu memutuskan perkara. [[" + law_sources.FOLLOWUP_SOURCE_ID + "]]",
        "draft": "",
        "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [],
        "source_ids": [law_sources.FOLLOWUP_SOURCE_ID],
    }
    unread = {**official(), "read_status": "SNIPPET_ONLY"}
    result = verification.review(
        answer, [unread], THIRD, "test-key", "test-model",
        "https://example.invalid/v1")
    assert result["status"] == "NO_READABLE_CITED_SOURCE"
