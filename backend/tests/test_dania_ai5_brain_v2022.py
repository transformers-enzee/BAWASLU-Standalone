"""DANIA response reasoning must derive from unchanged AI-5 code."""
from app.ai5 import engine as ai5
from app.dania import engine, api, www_response_quality
from app.dania.knowledge import orchestrator as kd


def test_original_ai5_is_canonical_reasoning_source():
    assert engine.SYSTEM == ai5.SYSTEM.replace("You are AI-5:", "You are DANIA AI:", 1)
    assert "Lead with the strongest finding" in engine.SYSTEM
    assert engine.main_answer_evidence_gaps is ai5.main_answer_evidence_gaps
    assert engine.undiscussed_comparative_observations is ai5.undiscussed_comparative_observations


def test_ai5_reasoning_spans_general_charts_and_documents():
    assert "AI-5" in ai5.SYSTEM
    for prompt in [kd.ANSWER_SYSTEM,kd.PASSAGE_ANSWER_SYSTEM,
                   kd.MIXED_PASSAGE_ANSWER_SYSTEM,kd.PRESENTATION_SYSTEM]:
        assert prompt.startswith(engine.SYSTEM)
    # The canonical AI-5 contract is also used in specialist WWW extraction.
    import inspect
    assert "AI5_REASONING" in inspect.getsource(www_response_quality.research)
    assert "if verified_series:" in inspect.getsource(api._general_chat)


def test_verified_specialist_outputs_do_not_invoke_secondary_synthesis():
    """Specialized model-free outputs remain authoritative; AI-5 is for synthesis."""
    import inspect
    source=inspect.getsource(api._general_chat)
    branch=source.split("if verified_series:",1)[1].split("elif cfg",1)[0]
    assert "pass" in branch
    assert "engine.generate" not in branch
    assert "ai5_explain_verified" not in source


def test_ai5_completeness_audit_is_reused(monkeypatch):
    calls=[]
    def ai5_review(*args):
        calls.append(args)
        return {"status":"COVERED","items":[],"missing_requests":[]}
    monkeypatch.setattr(ai5,"review_scope",ai5_review)
    cfg={"question":"Compare two reports"}
    output=engine.review_scope(cfg,{"body":"answer"},"key","model","base")
    assert output["status"]=="COVERED" and len(calls)==1
