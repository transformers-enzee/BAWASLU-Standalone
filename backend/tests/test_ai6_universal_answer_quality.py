"""AI6 universal answer quality: topic-independent coverage and citation guards.

Model-free synthetic tests. No AI5, DANIA, UI, private history or retrieval edit.
"""
import pytest
from app.ai5 import engine
from app.ai6 import ai5_replica, evidence_guidance, verification


def source():
    return {"id": "WEB-QA-01", "type": "PUBLIC_OFFICIAL",
            "read_status": "READ", "title": "Official read evidence",
            "url": "https://example.org/evidence",
            "excerpt": "The agency recorded 21 reports in 2024. "
                       "It described its monitoring process and assessment."}


def answer(body):
    return {"title": "Review", "body": body, "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ["WEB-QA-01"]}


@pytest.mark.parametrize("question", [
    "Explain how the monitoring process works.",
    "Give one real example of the research outcome.",
    "Analyze the advantages and limitations of the method.",
    "Jelaskan proses pemantauan dan kesimpulannya.",
    "Terangkan kelemahan pendekatan tersebut.",
    "What are the main findings?",
])
def test_all_topical_questions_receive_the_same_quality_contract(question):
    result = evidence_guidance.general_answer_contract(question, True)
    assert result["latest_question"] == question
    assert result["available_evidence"] == "READ_PUBLIC_EVIDENCE"
    assert len(result["requirements"]) == 5


def test_single_topic_answer_omission_gets_revised_and_reaudited(monkeypatch):
    cfg = {"question": "Explain this research process.",
           "source_support_audit_required": True,
           "ai6_ai5_scope_review": True,
           "research_dimensions": [], "recent": False,
           "source_verification": {"status": "MODEL_REVIEW_NO_ISSUES"}}
    initial = answer("The system reads monitoring records. [[WEB-QA-01]]")
    improved = answer("Monitoring records are read to find patterns and "
                      "evaluate evidence. [[WEB-QA-01]]")
    revisions = []
    monkeypatch.setattr(ai5_replica, "_generate_request",
                        lambda context, *args: (
                            revisions.append(context) or improved, "COMPLETE"))
    scopes = []
    def scope(cfg, candidate, *args):
        scopes.append(candidate["body"])
        return {"status": "COVERED", "missing_requests": []} if (
            "find patterns" in candidate["body"]) else {
                "status": "GAPS_FOUND", "missing_requests": [
                    "Explain how the research produces findings"]}
    monkeypatch.setattr(engine, "review_scope", scope)
    audits = []
    def audit(candidate, *args):
        audits.append(candidate["body"])
        return {"status": "MODEL_REVIEW_NO_ISSUES", "issues": []}
    monkeypatch.setattr(verification, "review", audit)
    result = ai5_replica._ai5_completeness_parity(
        initial, cfg, {"user_request": cfg["question"]},
        [source()], "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English")
    assert "find patterns" in result["body"]
    assert len(scopes) == 2
    assert audits == [improved["body"]]
    assert len(revisions) == 1
    assert cfg["source_verification"]["ai5_scope_revision"] == (
        "SUPPORTED_AND_IMPROVED")


def test_uncited_specific_facts_do_not_receive_positive_audit(monkeypatch):
    monkeypatch.setattr(verification, "review", lambda *args: {
        "status": "MODEL_REVIEW_NO_ISSUES", "issues": []})
    cfg = {"question": "What did this study find?"}
    bad = answer("The agency recorded 21 reports in 2024.\n"
                 "The agency described a monitoring approach. [[WEB-QA-01]]")
    audit = ai5_replica._positive_audit(
        bad, cfg, [source()], "key", "model", "base")
    assert audit["status"] == "UNCITED_SPECIFIC_CLAIMS"
    assert "21 reports" in audit["uncited_claims"][0]
    good = answer("The agency recorded 21 reports in 2024. [[WEB-QA-01]]")
    assert ai5_replica._positive_audit(
        good, cfg, [source()], "key", "model", "base")["status"] == (
        "MODEL_REVIEW_NO_ISSUES")


def test_uncited_heading_and_unquantified_proposal_not_misflagged():
    candidate = answer("## 1. Monitoring approach\n"
                       "Officers could improve these workflows over time.\n"
                       "The report describes monitoring. [[WEB-QA-01]]")
    assert verification.specific_uncited_claims(candidate) == []


def test_specialist_legal_gate_stays_separate(monkeypatch):
    monkeypatch.setattr(engine, "review_scope",
                        lambda *args: pytest.fail("Specialist path changed"))
    cfg = {"question": "Protected legal procedure",
           "qa04_plenary_comparison": True,
           "ai6_ai5_scope_review": True,
           "source_verification": {"status": "MODEL_REVIEW_NO_ISSUES"}}
    value = answer("The law is discussed. [[WEB-QA-01]]")
    assert ai5_replica._ai5_completeness_parity(
        value, cfg, {}, [source()], "READ_SOURCES_AVAILABLE",
        "key", "model", "base", "English") is value
