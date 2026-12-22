"""DANIA uses its historical Build 199.9 prompt while retaining AI-5 shared audit helpers."""
from app.ai5 import engine as ai5
from app.dania import engine, api, www_response_quality
from app.dania.knowledge import orchestrator as kd


def test_historical_dania_brain_is_distinct_from_unmodified_ai5_reasoning():
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert "open-ended general-purpose research" in engine.SYSTEM
    assert "Do NOT force election" in engine.SYSTEM
    assert "Lead with the strongest finding" in engine.SYSTEM
    assert engine.SYSTEM != ai5.SYSTEM.replace("You are AI-5:", "You are DANIA AI:", 1)
    assert engine.main_answer_evidence_gaps is ai5.main_answer_evidence_gaps
    assert engine.undiscussed_comparative_observations is ai5.undiscussed_comparative_observations


def test_historical_prompts_are_used_without_the_later_ai5_overlay():
    assert "AI-5" in ai5.SYSTEM
    for prompt in [kd.ANSWER_SYSTEM,kd.PASSAGE_ANSWER_SYSTEM,
                   kd.MIXED_PASSAGE_ANSWER_SYSTEM,kd.PRESENTATION_SYSTEM]:
        assert isinstance(prompt,str) and len(prompt)>100
        assert "Automatically supply one or two charts" not in prompt
    import inspect
    assert "AI5_REASONING" not in inspect.getsource(www_response_quality.research)
    assert "chart_guidance" not in inspect.getsource(engine.generate)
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
         "mode":"GENERAL_RESEARCH","recent":False,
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



def test_related_followup_reuses_cited_public_source_after_failed_retrieval():
    """Regress the Bawaslu three-question exchange that lost its sources."""
    first={"question":"What are the main types of election violations monitored by Bawaslu?",
           "source_mode":"WEB_ONLY","used_saved":False,"used_attachment":False,
           "answer":{"body":("Administrative violations, electoral crimes, "
               "election-organizer ethics, money politics, neutrality, and process "
               "disputes have different legal routes and authorities.")},
           "sources":[{"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
                       "excerpt":("The institution reviews administrative violations "
                           "and money politics, refers organizer ethics to the DKPP, "
                           "and suspected election crimes to Gakkumdu."),
                       "title":"Official election supervisory duties",
                       "url":"https://example.org/official-duties"}],
           "searched_at":"2026-12-18T09:00:00Z"}
    second={"**synthetic**":True,**first,
            "question":"You mentioned three categories, but listed six types.",
            "answer":{"body":("Money politics can overlap with administrative "
                  "violations; election-organizer ethics and administrative "
                  "violations follow distinct institution procedures.")}}
    fallback={"question":"I could not read relevant public sources",
              "source_mode":"WEB_ONLY","used_saved":False,
              "sources":[],"answer":{"body":"No sources available."}}
    cfg={"question":("Compare how suspected money politics, election-organizer "
                     "ethics violations, and administrative election violations "
                     "are handled. Explain which institutions have authority "
                     "and distinguish investigation, referral, recommendation, "
                     "and decision."),
         "source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
         "recent":False,"reference_turn_id":None}
    missing={"status":"NO_READABLE_PAGES","sources":[],
             "attempts":[{"phase":"fresh research","status":"NO_READABLE_PAGES"}]}
    recovered=api._recover_related_public_sources(
        cfg,[first,second,fallback],[],missing)
    assert recovered["status"]=="PRIOR_READ_SNAPSHOT"
    assert recovered["fresh_research_status"]=="NO_READABLE_PAGES"
    assert recovered["prior_evidence_reused"] is True
    assert recovered["sources"][0]["id"]=="WEB-1"
    assert recovered["as_of"]==first["searched_at"]
    assert engine.model_sources(cfg,recovered["sources"])[0]["eligible"] is True


def test_related_followup_does_not_launder_sources_or_override_new_research():
    earlier={"question":"Explain election monitoring in Indonesia",
             "source_mode":"WEB_ONLY","used_saved":False,
             "answer":{"body":("Administrative violations, money politics, "
                             "election-organizer ethics and criminal referrals "
                             "are monitored by Bawaslu.")},
             "sources":[{"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
                         "title":"Duties","excerpt":("Money politics, "
                             "administrative violations and election "
                             "organizer ethics are distinct issues.")}]}
    q="Compare money politics, administrative violations, and organizer ethics."
    cfg={"question":q,"source_mode":"WEB_ONLY",
         "recent":False,"reference_turn_id":None}
    missing={"status":"RESEARCH_UNAVAILABLE","sources":[]}
    assert api._recover_related_public_sources(
        cfg,[earlier],[],missing)["prior_evidence_reused"]
    assert api._recover_related_public_sources(
        cfg,[earlier],[],{"status":"READ_SOURCES_AVAILABLE",
                         "sources":[{"id":"WEB-2","type":"PUBLIC_REPORT",
                                     "read_status":"READ","excerpt":"Fresh."}]}
        )["sources"][0]["id"]=="WEB-2"
    for changed in [
        {**cfg,"question":"Explain rainfall trends and temperature readings."},
        {**cfg,"question":"Compare money politics, administrative violations, and organizer ethics in 2024."},
        {**cfg,"question":"Verify money politics, administrative violations, and organizer ethics with new sources."},
        {**cfg,"recent":True},
        {**cfg,"source_mode":"SMARTRADAR_ONLY"},
    ]:
        assert api._recover_related_public_sources(
            changed,[earlier],[],missing)==missing
    assert api._recover_related_public_sources(
        cfg,[{**earlier,"used_saved":True}],[],missing)==missing
    assert api._recover_related_public_sources(
        cfg,[{**earlier,"sources":[{**earlier["sources"][0],
                                   "read_status":"SNIPPET_ONLY"}]}],[],
        missing)==missing
    assert api._recover_related_public_sources(
        cfg,[earlier],[{"id":"ATT-1","type":"ATTACHMENT_PDF"}],
        missing)==missing
    assert api._recover_related_public_sources(
        cfg,[earlier],[],{"status":"PUBLIC_QUERY_BLOCKED","sources":[]}
        )["status"]=="PUBLIC_QUERY_BLOCKED"



def test_related_followup_first_reuses_sources_without_repeat_www_search():
    """The actual third Bawaslu question is a same-topic continuation."""
    earlier={
        "question":"What election violations does Bawaslu monitor and how are they handled?",
        "source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH","used_saved":False,
        "used_attachment":False,
        "sources":[{"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
                    "excerpt":"Money politics, organizer ethics and administrative violations.",
                    "url":"https://example.org/legal-supervision"}],
        "answer":{"body":("Administrative violations, election-organizer ethics, "
             "money politics, electoral crimes and neutrality are handled by "
             "different institutions, involving referral and decisions.")}}
    q=("Compare how suspected money politics, election-organizer ethics "
       "violations, and administrative election violations are handled. "
       "Explain which institutions have authority at each stage, and "
       "distinguish investigation, referral, recommendation, and decision.")
    cfg={"question":q,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
         "recent":False,"reference_turn_id":None}
    assert api._same_public_topic(q,earlier)
    assert api._prior_public_followup_turn(cfg,[earlier],[]) is earlier
    assert api.needs_tools(cfg,earlier,[]) is False
    for changed in [
        {**cfg,"question":"How did voter turnout change in 2024?"},
        {**cfg,"question":"Verify money politics, administrative violations, and organizer ethics with current official sources."},
        {**cfg,"recent":True},
        {**cfg,"source_mode":"SMARTRADAR_ONLY"},
    ]:
        assert api._prior_public_followup_turn(changed,[earlier],[]) is None
        assert api.needs_tools(changed,earlier,[]) is True
    assert api.needs_tools(cfg,{**earlier,"used_saved":True},[]) is True
    assert api.needs_tools(cfg,{**earlier,"sources":[]},[]) is True
