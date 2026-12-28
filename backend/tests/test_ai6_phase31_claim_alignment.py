"""AI6 QA3.1: source-passage alignment and recurring fallback diagnostics.

Synthetic offline tests only; no external research, credentials, deployment,
modification of AI5/DANIA AI, or loosening of verification.
"""
import re

from app.ai6 import ai5_replica, evidence_guidance, recovery, verification


def source(sid, text, **kw):
    return {
        "id": sid, "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Synthetic page title is not evidence",
        "url": "https://example.org/official/" + sid,
        "excerpt": text, **kw,
    }


def test_locations_in_actual_read_text_not_only_country_city_keywords():
    q = ("Where are the overseas election supervision offices located? "
         "Which countries and cities have them?")
    article = source(
        "WEB-LOCATION",
        "Bawaslu melantik Panwaslu LN Kuala Lumpur untuk melakukan "
        "pengawasan pemilu luar negeri. Anggota menjalankan kegiatan "
        "pengawasan bersama perwakilan Republik Indonesia.")
    plan = evidence_guidance.requested_part_evidence(q, [article])
    loc = next(item for item in plan
               if item["requested_part"] == "locations")
    assert loc["evidence_status"] == "READ_PASSAGE_FOUND"
    assert loc["candidate_passages_not_verified_claims"][0][
        "read_excerpt"] in article["excerpt"]
    assert loc["candidate_passages_not_verified_claims"][0][
        "id"] == article["id"]


def test_location_only_in_title_never_promoted_to_read_evidence():
    q = "Which overseas election offices are in which cities?"
    article = source(
        "WEB-TITLE-ONLY", "Pengawasan pemilu luar negeri menjadi "
        "tanggung jawab petugas pengawas. Rapat pembekalan membahas "
        "tata cara dan prosedur pengawasan pemilihan umum.",
        title="Panwaslu LN Kuala Lumpur locations")
    loc = next(part for part in evidence_guidance.requested_part_evidence(
        q, [article]) if part["requested_part"] == "locations")
    assert loc["evidence_status"] == "NO_MATCHING_READ_PASSAGE"


def test_ineligible_location_snippets_never_become_evidence():
    q = "Which overseas election supervisory offices have locations abroad?"
    article = source(
        "WEB-SNIPPET",
        "Bawaslu melantik Panwaslu LN Kuala Lumpur untuk melakukan "
        "pengawasan pemilu luar negeri. Anggota menerima pembekalan "
        "sebelum bertugas pada periode pemilu.", read_status="SNIPPET_ONLY")
    assert all(p["evidence_status"] == "NO_MATCHING_READ_PASSAGE"
               for p in evidence_guidance.requested_part_evidence(q, [article]))


def test_long_indonesian_source_aligns_english_claim_to_original_passage():
    introduction = (
        "Laporan administrasi tentang dokumentasi kegiatan regional. " * 82)
    actual = (
        "Pengawasan pemilu di luar negeri dilakukan melalui kantor "
        "pengawas sementara yang bekerja pada masa pemilihan. "
        "Panitia pengawas menjalankan pengawasan dan mencatat "
        "laporan kegiatan selama tahapan pemilu.")
    article = source("WEB-LANG-01", introduction + "\n" + actual +
                     "\n" + "Lampiran administrasi umum. " * 65)
    line = ("Overseas election supervisory offices operate temporarily "
            "during the electoral period. [[WEB-LANG-01]]")
    excerpt = verification.claim_aligned_excerpt(article, [line])
    assert len(excerpt) <= 3300
    assert "Pengawasan pemilu di luar negeri" in excerpt
    assert "kantor pengawas sementara" in excerpt
    for segment in excerpt.split(" […] "):
        assert segment in article["excerpt"]


def test_other_source_claim_does_not_change_cross_language_alignment():
    long = "Pendahuluan laporan umum dan administrasi. " * 110
    actual = ("Petugas pengawas pemilu luar negeri berkedudukan "
              "sementara di kantor pengawasan pemilihan.")
    article = source("WEB-A", long + actual)
    claim = "Temporary overseas election supervisory offices. [[WEB-A]]"
    unrelated = ("Other unrelated source says 99 offices opened. "
                 "[[WEB-B]]")
    one = verification.claim_aligned_excerpt(article, [claim])
    two = verification.claim_aligned_excerpt(article, [claim, unrelated])
    assert actual[:45] in one and actual[:45] in two


def test_rejected_claims_remain_unaudited_and_report_safe_diagnostics(
        monkeypatch):
    question = ("Do overseas election offices operate permanently, and "
                "what are their responsibilities?")
    article = source(
        "WEB-STATUS", "Bawaslu membentuk Panwaslu LN sementara untuk "
        "pengawasan pemilu luar negeri. Petugas bertanggung jawab "
        "mengawasi penyelenggaraan pemilihan selama masa tugas.")
    cfg = {
        "question": question, "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "research_dimensions": [],
        "recent": False, "source_support_audit_required": True,
        "ai6_ai5_scope_review": False,
    }
    raw = {
        "title": "Research", "body": (
            "Every overseas election office is a permanent organization, "
            "regardless of the election period. [[WEB-STATUS]]"),
        "draft": "", "table": {
            "title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-STATUS"],
    }
    monkeypatch.setattr(
        ai5_replica, "_generate_request",
        lambda *args: (dict(raw), "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "UNSUPPORTED_CLAIMS",
        "issues": [{"line_index": 0, "statement": "Permanent.",
                    "reason": "Not supported by this source."}],
    })
    answer, status = ai5_replica.synthesize(
        cfg, [article], "READ_SOURCES_AVAILABLE", {},
        "key", "model", "https://mock.invalid")
    assert status == "COMPLETE"
    assert "permanent organization" not in answer["body"]
    meta = cfg["source_verification"]
    assert meta["independently_model_verified"] is False
    assert meta["initial_audit_status"] == "UNSUPPORTED_CLAIMS"
    assert meta["initial_audit_issue_count"] == 1
    assert meta["post_correction_audit_issue_count"] == 1
    assert isinstance(meta["requested_part_evidence_count"], int)
    assert isinstance(meta["requested_part_missing_evidence_count"], int)
    assert "Not supported by this source." not in str(meta)


def test_legal_specialist_verification_passage_stays_exact(monkeypatch):
    from app.ai6 import law_sources
    url = next(iter(law_sources.PRIMARY_PDF_URLS))
    provision = source(
        "WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17",
        "Pasal 15 kajian awal. " * 500,
        document_type="PDF_VERIFIED_PLENARY_ARTICLE_PAGES")
    provision["url"] = url
    content = verification.claim_aligned_excerpt(
        provision, ["Pasal 15 [[WEB-AI6-PERBAWASLU-7-2022-ARTICLES-15-17]]"])
    assert content == provision["excerpt"][:12000]


def test_last_resort_quote_uses_requested_geographic_fact_not_generic_intro():
    q = ("Which cities have overseas election supervisory offices, "
         "and what are their responsibilities?")
    general = (
        "Overseas election monitoring offices supervise administrative "
        "duties and electoral responsibilities for citizens abroad.")
    actual = (
        "Panwaslu LN Kuala Lumpur bertugas mengawasi pemilu luar negeri "
        "di kantor perwakilan Republik Indonesia selama tahapan pemilihan.")
    page = source("WEB-PLACE", general + "\n" + actual)
    # Both sentences qualify for the original topic/READ gate. Location
    # deserves the *location* sentence even when general intro scores higher.
    recovered = recovery.bounded_read_excerpts(
        q, [page], "English", max_sources=1)
    assert recovered is not None
    assert "Kuala Lumpur" in recovered["body"]
    assert "WEB-PLACE" in recovered["source_ids"]
    assert general not in recovered["body"]
    assert recovered["human_review_required"] is True


def test_last_resort_still_excludes_unread_and_private_pages():
    q = "Which cities host overseas election monitoring offices?"
    snippet = source(
        "WEB-UNREAD", "Panwaslu LN Kuala Lumpur bekerja dalam "
        "pengawasan pemilu luar negeri di kantor perwakilan.",
        read_status="SNIPPET_ONLY")
    assert recovery.bounded_read_excerpts(q, [snippet], "English") is None
