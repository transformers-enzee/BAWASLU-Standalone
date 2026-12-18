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

def test_all_dania_source_modes_construct_model_request(monkeypatch):
    """Prevent WEB_ONLY and SMART_RADAR_ONLY /chat 500 on unbound model_req."""
    import json

    calls=[]
    class Reply:
        status_code=200
        def json(self):
            return {"status":"completed","output":[{"type":"message",
                    "content":[{"type":"output_text","text":json.dumps({"body":"OK"})}]}]}

    class Client:
        def __init__(self,**kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return False
        def post(self,url,json,headers):
            calls.append(json)
            return Reply()

    monkeypatch.setattr(engine.httpx,"Client",Client)
    for mode in ("WEB_ONLY","WEB_SMARTRADAR","SMARTRADAR_ONLY"):
        cfg={"question":"Explain the cited evidence.",
             "mode":"GENERAL_RESEARCH","source_mode":mode,
             "action_mode":"OPERATIONAL","response_language":"English",
             "today":"2026-12-19","recent":False}
        answer,status=engine.generate(
            cfg,[],[],"NOT_NEEDED",{},"test-key","test-model",
            "https://example.invalid")
        assert status=="COMPLETE", mode
        assert answer["body"]=="OK"
        assert calls[-1]["input"][0]["role"]=="system"
        assert json.loads(calls[-1]["input"][1]["content"])["source_mode"]==mode
    assert len(calls)==3


def test_previous_answer_challenge_reuses_read_public_evidence_only():
    """A challenge to a cited earlier answer must not discard its evidence."""
    from app.dania import state
    old={"question":"What election violations does Bawaslu monitor?",
         "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
         "answer":{"body":"Three principal legal categories; the table also includes subtypes."},
         "sources":[{"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
                     "excerpt":"Example evidence for a hypothetical source.",
                     "url":"https://example.org/report"}],
         "used_saved":False,"used_public":True}
    cfg={"question":("You mentioned three principal categories, but your table "
                     "lists six types. Are the six mutually exclusive?"),
         "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
         "reference_turn_id":None}
    assert api.needs_tools(cfg,old,[]) is False
    kept=api.source_mode_filter(old["sources"],cfg["source_mode"],[])
    assert len(kept)==1
    assert engine.model_sources(cfg,kept)[0]["eligible"] is True

    assert api.needs_tools(cfg,None,[]) is True
    assert api.needs_tools({**cfg,"question":"Verify your previous answer with current official sources."},old,[]) is True
    assert api.needs_tools({**cfg,"question":"Which new law replaced the old one?"},old,[]) is True

    without_read={**old,"sources":[{**old["sources"][0],"read_status":"SNIPPET_ONLY"}]}
    assert api.needs_tools(cfg,without_read,[]) is True
    assert api.needs_tools({**cfg,"source_mode":"WEB_SMARTRADAR"},old,[]) is True
    assert not state.filter_evidence([{"id":"S-1","type":"SAVED_SOCIAL"}],"WEB_ONLY",set())


def test_challenge_after_fallback_recovers_recent_verified_public_turn():
    """A source-free fallback must not mask the immediately earlier cited turn."""
    first={"source_mode":"WEB_ONLY","used_saved":False,"used_attachment":False,
           "sources":[{"id":"WEB-123","type":"PUBLIC_REPORT","read_status":"READ",
                       "excerpt":"Example evidence in an independently read public publication."}]}
    fallback={"source_mode":"WEB_ONLY","used_saved":False,"used_attachment":False,
              "sources":[],"answer":{"body":"Unable to read sources."}}
    cfg={"question":"You mentioned three categories, but your table has six. Why?",
         "source_mode":"WEB_ONLY","reference_turn_id":None}
    assert api._prior_public_followup_turn(cfg,[first,fallback],[]) is first
    assert api._prior_public_followup_turn(
        {**cfg,"question":"Verify your previous answer with current sources."},
        [first,fallback],[]) is None
    assert api._prior_public_followup_turn(
        {**cfg,"source_mode":"SMARTRADAR_ONLY"},[first,fallback],[]) is None
    assert api._prior_public_followup_turn(
        cfg,[{**first,"used_saved":True},fallback],[]) is None
    assert api._prior_public_followup_turn(
        cfg,[first,fallback], [{"id":"ATT-1","type":"ATTACHMENT_PDF"}]) is None
    assert api._prior_public_followup_turn(cfg,[first,*([fallback]*4)],[]) is None
