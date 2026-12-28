"""AI6 general question-intent and recovery relevance regressions.

No hard-coded answer for overseas locations; only question-subject routing,
generic geographic inventory, and all-topic final-answer coverage safeguards.
Mocks are synthetic and do not access WWW, Supabase, AI5 or DANIA state.
"""
import pytest
from unittest.mock import Mock

from app.ai5 import engine
from app.ai6 import ai5_replica, legal, quality, research, recovery, verification


CENTRAL = "What are the main responsibilities of Bawaslu under Indonesian election laws?"
SCOPED = ("Does Bawaslu have election supervisory offices outside Indonesia? "
          "If yes, which countries and cities have them, and what are their responsibilities?")


def official_duties():
    return {
        "id": "WEB-DUTIES-01", "type": "PUBLIC_OFFICIAL",
        "read_status": "READ",
        "title": "Official duties",
        "url": "https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban",
        "excerpt": (
            "Bawaslu bertugas menyusun standar tata laksana pengawasan. "
            "Bawaslu melakukan pencegahan dan penindakan terhadap pelanggaran "
            "Pemilu. Bawaslu mengawasi tahapan penyelenggaraan pemilu."),
    }


def answer(body):
    return {"title": "Official duties", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-DUTIES-01"]}


def config(question=SCOPED):
    return {
        "question": question, "today": "2026-12-28",
        "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
        "source_mode": "WEB_ONLY", "recent": False,
        "source_support_audit_required": True,
        "ai6_ai5_scope_review": True, "research_dimensions": [],
        "source_verification": {"status": "MODEL_REVIEW_NO_ISSUES"},
    }


@pytest.mark.parametrize("question,expected", [
    (CENTRAL, True),
    ("What duties does Bawaslu have in general?", True),
    ("Explain Bawaslu's main responsibilities.", True),
    ("Apa tugas dan wewenang Bawaslu dalam Pemilu?", True),
    ("Apakah Bawaslu memiliki tugas pengawasan?", True),
    (SCOPED, False),
    ("Explain the responsibilities of Bawaslu offices abroad.", False),
    ("What are the responsibilities of Panwaslu LN under Bawaslu?", False),
    ("What are their responsibilities, and which locations does Bawaslu cover?", False),
    ("What are the duties of Bawaslu contractors?", False),
    ("Explain the duties of an election court, unlike Bawaslu.", False),
    ("How do satellites support monitoring and what are their limitations?", False),
])
def test_duties_subject_is_grammatical_not_a_mention(question, expected):
    assert legal.is_duties_question(question) is expected


@pytest.mark.parametrize("question", [
    SCOPED,
    "Explain the responsibilities of regional Bawaslu offices abroad.",
    "What are the duties of Bawaslu contractors?",
    "Where are the election oversight offices, and what are their mandates?",
])
def test_scope_restricted_question_never_gets_central_duties_outline(question):
    assert legal.read_source_outline(question, [official_duties()], "English") is None


def test_original_general_bawaslu_duties_recovery_still_available():
    overview = legal.read_source_outline(CENTRAL, [official_duties()], "English")
    assert overview and "Set standards" in overview["body"]
    assert "Prevent and address" in overview["body"]


def test_geographic_inventory_triggers_targeted_gap_not_unrelated_legal_rescue():
    gaps = quality.gaps_to_research(SCOPED, [official_duties()])
    assert any("geographic" in x.lower() and "locations" in x.lower()
               for x in gaps)
    assert not any("Articles 93" in x for x in gaps)
    assert not any("Tugas Wewenang" in x for x in gaps)


@pytest.mark.parametrize("q", [
    "Which countries and cities host the research institutes?",
    "List the cities and office locations of the company.",
    "Sebutkan negara dan kota lokasi kantor pengawasan.",
    "Senaraikan negara dan kota pejabat pemantauan.",
])
def test_geographic_inventory_trigger_generalizes_across_topics_and_languages(q):
    gaps = quality.gaps_to_research(q, [])
    assert any("geographic" in x.lower() for x in gaps)


def test_scoped_research_adds_geographic_search_without_duties_page(monkeypatch):
    from app.ai5 import web as ai5_web
    from app.unified_ai import web as public_reader
    calls = []
    monkeypatch.setattr(ai5_web, "research",
                        lambda *args: {"status": "READ_SOURCES_AVAILABLE",
                                       "sources": [official_duties()]})
    def filler(query, gaps, *args):
        calls.append(list(gaps))
        return {"sources": [], "attempts": []}
    monkeypatch.setattr(ai5_web, "fill_answer_gaps", filler)
    monkeypatch.setattr(public_reader, "read_page",
                        lambda *_args: pytest.fail(
                            "Unrelated central-duties page must not be forced"))
    result = research.collect_public(
        SCOPED, as_of="2026-12-28", key="fixture", model="mock",
        base="https://model.invalid", public_guard=lambda _: True)
    assert calls and any("locations" in x for x in calls[0])
    assert result["ai6_direct_official_duties_read"] == "NOT_NEEDED"


def test_scoped_answer_omit_all_obligations_does_not_return_referenced_wrong_topic(
        monkeypatch):
    cfg = config()
    unrelated = answer("Bawaslu supervises domestic elections. [[WEB-DUTIES-01]]")
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "GAPS_FOUND",
        "items": [
            {"request": "Provide countries and cities", "status": "OMITTED"},
            {"request": "Explain overseas bodies", "status": "OMITTED"},
        ],
        "missing_requests": ["Provide countries and cities",
                             "Explain overseas bodies"],
    })
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (unrelated, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    result = ai5_replica._ai5_completeness_parity(
        unrelated, cfg, {"user_request": cfg["question"]},
        [official_duties()], "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English")
    assert "domestic elections" not in result["body"]
    assert cfg["source_verification"]["status"] == "QUESTION_SCOPE_MISMATCH"
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "UNRELATED_DRAFT_WITHHELD")


def test_partially_answered_requests_preserve_supported_material(monkeypatch):
    cfg = config()
    partial = answer("Bawaslu supervises elections. [[WEB-DUTIES-01]]")
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "GAPS_FOUND",
        "items": [{"request": "Explain duties", "status": "ANSWERED"},
                  {"request": "List locations", "status": "OMITTED"}],
        "missing_requests": ["List locations"],
    })
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (None, "MODEL_TIMEOUT"))
    result = ai5_replica._ai5_completeness_parity(
        partial, cfg, {}, [official_duties()], "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English")
    assert "Bawaslu supervises" in result["body"]
    assert "List locations" in str(result["open_questions"])


def test_recovery_off_topic_is_blocked_by_scope_check(monkeypatch):
    cfg = config(CENTRAL)
    cfg["question"] = "What responsibilities does Bawaslu have for voter registration abroad?"
    source = official_duties()
    bad = answer("Bawaslu directly sentences all voters. [[WEB-DUTIES-01]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (bad, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "UNSUPPORTED_CLAIMS", "issues": [{
            "line_index": 0, "statement": "sentences all voters",
            "reason": "not in the readable official source"}]})
    def check_scope(config, candidate, *args):
        return {"status": "GAPS_FOUND",
                "items": [{"request": "overseas registration duties",
                           "status": "OMITTED"}],
                "missing_requests": ["overseas registration duties"]}
    monkeypatch.setattr(engine, "review_scope", check_scope)
    result, status = ai5_replica.synthesize(
        cfg, [source], "READ_SOURCES_AVAILABLE", {},
        "key", "model", "base")
    assert status == "COMPLETE"
    assert "Set standards" not in str(result)
    assert cfg["source_verification"]["status"] in (
        "RECOVERY_SCOPE_MISMATCH", "EVIDENCE_LIMITED")


def test_unavailable_scope_reviewer_cannot_falsely_mark_fallback_verified(
        monkeypatch):
    cfg = config(CENTRAL)
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "UNAVAILABLE", "missing_requests": []})
    bad = answer("Bawaslu directly sentences all voters. [[WEB-DUTIES-01]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (bad, "COMPLETE"))
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "AUDIT_UNAVAILABLE", "issues": []})
    value, status = ai5_replica.synthesize(
        cfg, [official_duties()], "READ_SOURCES_AVAILABLE", {},
        "key", "model", "base")
    assert status == "COMPLETE"
    assert "Set standards" in value["body"]
    assert cfg["source_verification"]["independently_model_verified"] is False
    assert cfg["source_verification"]["recovery_scope_review"] == "UNAVAILABLE"
