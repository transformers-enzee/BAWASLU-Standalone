"""AI6 topic-general source-preserving recovery and QA diagnostics."""
import pytest
from app.ai5 import engine
from app.ai6 import ai5_replica, chat, recovery, verification


def source():
    return {"id": "WEB-R1", "type": "PUBLIC_OFFICIAL", "read_status": "READ",
            "url": "https://example.org/report", "title": "Public research report",
            "excerpt": ("Researchers document monitoring methods and field "
                        "activities. Analysts examine each record against evidence.")}


def answer(body):
    return {"title": "Research", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-R1"]}


def cfg(question="How are field findings analyzed?"):
    return {"question": question, "today": "2026-12-28",
            "mode": "GENERAL_RESEARCH", "action_mode": "OPERATIONAL",
            "source_mode": "WEB_ONLY", "recent": False,
            "source_support_audit_required": True,
            "ai6_ai5_scope_review": True,
            "research_dimensions": [], "source_verification": {}}


def test_correction_indexes_must_map_to_corrected_draft(monkeypatch):
    initial = answer("The original explanation documents monitoring methods "
                     "and the role of human review. [[WEB-R1]]")
    revised = answer("An invented claim says the system convicts all reported "
                     "users automatically. [[WEB-R1]]\n"
                     "The research records document field activities, "
                     "and analysts examine the collected evidence. [[WEB-R1]]")
    candidates = [initial, revised]
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (candidates.pop(0), "COMPLETE"))
    calls = []
    def audit(candidate, *args):
        content = candidate["body"]
        calls.append(content)
        if content == initial["body"]:
            return {"status": "NO_READABLE_CITED_SOURCE", "issues": []}
        if "invented claim" in content:
            return {"status": "UNSUPPORTED_CLAIMS", "issues": [{
                "line_index": 0, "statement": "invented claim",
                "reason": "not in cited passage"}]}
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", audit)
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "COVERED", "items": [], "missing_requests": []})
    result, status = ai5_replica.synthesize(
        cfg(), [source()], "READ_SOURCES_AVAILABLE",
        {}, "key", "model", "base")
    assert status == "COMPLETE"
    assert "research records document field activities" in result["body"]
    assert "invented claim" not in result["body"]
    assert "original explanation" not in result["body"]
    assert len(calls) >= 3


def test_uncited_claim_stripped_and_surviving_citations_reaudited(monkeypatch):
    content = ("A monitoring system reported 98% detection in 2024.\n"
               "Researchers document monitoring methods and field "
               "activities, while analysts examine the recorded "
               "evidence. [[WEB-R1]]")
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda *args: (answer(content), "COMPLETE"))
    calls = []
    def audit(candidate, *args):
        calls.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", audit)
    monkeypatch.setattr(engine, "review_scope", lambda *args: {
        "status": "COVERED", "items": [], "missing_requests": []})
    result, status = ai5_replica.synthesize(
        cfg("What does the source actually document?"),
        [source()], "READ_SOURCES_AVAILABLE", {}, "key", "model", "base")
    assert status == "COMPLETE"
    assert "98%" not in result["body"]
    assert "Researchers document monitoring methods" in result["body"]
    assert len(calls) >= 3


@pytest.mark.parametrize("code,expected", [
    ("UNSUPPORTED_CLAIMS", "CLAIM_SUPPORT_FAILED"),
    ("UNCITED_SPECIFIC_CLAIMS", "CLAIM_SUPPORT_FAILED"),
    ("AUDIT_UNAVAILABLE", "REVIEWER_OR_MODEL_UNAVAILABLE"),
    ("AUDIT_LIMIT_EXCEEDED", "CITATION_OR_AUDIT_INPUT"),
    ("RECOVERY_SCOPE_MISMATCH", "QUESTION_COVERAGE_FAILED"),
])
def test_bounded_diagnostic_categories(code, expected):
    assert verification.failure_category(code) == expected


def test_retain_scope_partial_only_if_a_subquestion_was_answered():
    value = answer("Documents show monitoring methods. [[WEB-R1]]")
    covered = recovery.retain_scope_supported(value, {
        "status": "GAPS_FOUND",
        "items": [{"request": "methods", "status": "ANSWERED"},
                  {"request": "cities", "status": "OMITTED"}],
        "missing_requests": ["list cities"]})
    assert covered and "list cities" in covered["open_questions"][0]
    assert recovery.retain_scope_supported(value, {
        "status": "GAPS_FOUND",
        "items": [{"request": "cities", "status": "OMITTED"}],
        "missing_requests": ["list cities"]}) is None


@pytest.mark.parametrize("verify,coverage,expected", [
    ("MODEL_REVIEW_NO_ISSUES", "COVERED", "VERIFIED_COMPLETE"),
    ("MODEL_REVIEW_NO_ISSUES", "UNAVAILABLE", "VERIFIED_COVERAGE_UNASSESSED"),
    ("PARTIAL_SOURCED_ANSWER", "GAPS_FOUND", "VERIFIED_PARTIAL"),
    ("EVIDENCE_LIMITED", "NOT_RUN", "EVIDENCE_LIMITED"),
    ("SOURCE_BOUNDED_PARTIAL_UNAUDITED", "GAPS_FOUND", "SOURCE_BOUNDED_UNAUDITED"),
])
def test_quality_metadata_does_not_conflate_generation_and_support(
        verify, coverage, expected):
    out = chat.answer_quality_status("COMPLETE", {
        "status": verify, "ai5_scope_review": coverage}, 15)
    assert out["status"] == expected
    assert out["generation_completed"] is True
    assert out["read_public_pages"] == 15
    assert out["independently_verified"] is expected.startswith("VERIFIED_")


def test_failed_generation_not_a_quality_pass():
    value = chat.answer_quality_status("MODEL_TIMEOUT", {}, 0)
    assert value["status"] == "GENERATION_INCOMPLETE"
    assert value["independently_verified"] is False
