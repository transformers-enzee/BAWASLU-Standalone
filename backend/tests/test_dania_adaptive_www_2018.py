"""Build 201.8: WWW-only adaptive research and useful, auditable fallback."""
from app.dania import adaptive_www as a, web, sentiment
from app.dania import engine
import pytest

Q="Compare the number of election-related disputes handled by BAWASLU during the 2019 and 2024 elections."
D="Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage."
TODAY="2026-12-18"
CRED=("test-key","test-model","https://api.example.test")
CFG={"question":Q,"source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH","today":TODAY,"recent":True,"response_language":"English","reference_turn_id":None}
GOOD={"id":"WEB-2018-QA","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://bawaslu.go.id/news/qa","excerpt":"Public report identifies the review procedure for election dispute applications, including registration and handling. The published report records 17 applications in 2024.","published_at":"2026-12-12","title":"Election dispute applications"}
FAIL={"status":"TIMEOUT","sources":[],"attempts":[],"as_of":None}
EMPTY={"body":"Public statistical research did not complete successfully.","source_ids":[],"table":{},"open_questions":[]}

def test_mode_and_permission_isolation():
    assert a.applies(CFG,[],True)
    for change in [{"source_mode":"WEB_SMARTRADAR"},{"source_mode":"SMARTRADAR_ONLY"},{"mode":"BAWASLU_ACTION"},{"reference_turn_id":"a"*32}]:
        assert not a.applies(dict(CFG,**change),[],True)
    assert not a.applies(CFG,[{"id":"ATTACHMENT-X"}],True)
    assert not a.applies(CFG,[],False)
    assert not a.active()
    with a.context():assert a.active()
    assert not a.active()

def test_adaptive_retry_recovers_actual_reads_without_snippets(monkeypatch):
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(web,"_research",lambda *_:FAIL)
    seen=[]
    def discover(query,*_):
        seen.append(query)
        return {"status":"FOUND","rows":[{"url":GOOD["url"],"title":GOOD["title"]},
                   {"url":"http://foreign.example/news","title":"non-HTTPS URL rejected"}]}
    monkeypatch.setattr(web,"scoped_discover",discover)
    def reader(candidates,question):
        assert len(candidates)==1 and candidates[0]["url"]==GOOD["url"]
        assert question==Q
        return [{**GOOD,"search_dimensions":candidates[0]["search_dimensions"]}]
    monkeypatch.setattr(web,"_read_batch",reader)
    with a.context():out=web.research(Q,*CRED,TODAY,False)
    assert out["status"]=="READ_SOURCES_AVAILABLE" and out["read_count"]==1
    assert out["sources"][0]["excerpt"]==GOOD["excerpt"]
    assert len(seen)==2 and all("2019" in x and "2024" in x for x in seen)
    assert out["adaptive_recovery"]["initial_status"]=="TIMEOUT"
    assert not a.active()

def test_blocked_and_successful_search_are_not_retried(monkeypatch):
    monkeypatch.setattr(web,"scoped_discover",lambda *_:pytest.fail("Unexpected search"))
    for state in ("SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED","PROVIDER_HTTP_401","PROVIDER_HTTP_403"):
        f=dict(FAIL,status=state)
        assert a.recover(f,Q,*CRED,TODAY)==f
    p=dict(FAIL,status="READ_SOURCES_AVAILABLE",sources=[GOOD])
    assert a.recover(p,"What is an official report?",*CRED,TODAY)==p

def test_official_source_request_not_broadened(monkeypatch):
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    q=Q+" Use official sources only."
    calls=[]
    def discover(query,*_):
        calls.append(query);return {"status":"FOUND","rows":[{"url":"https://kompas.com/news/a","title":"News"},{"url":GOOD["url"],"title":"Official"}]}
    monkeypatch.setattr(web,"scoped_discover",discover)
    def read(rows,*_):
        assert [r["url"] for r in rows]==[GOOD["url"]]
        return [GOOD]
    monkeypatch.setattr(web,"_read_batch",read)
    p=a.recover(FAIL,q,*CRED,TODAY)
    assert len(calls)==1 and p["read_count"]==1

def test_use_grounded_findings_before_coverage_note(monkeypatch):
    def model(*args):
        return {"findings":[{"source_id":GOOD["id"],"quote":"The published report records 17 applications in 2024.","finding":"The public report records 17 applications in 2024."},
                            {"source_id":"WEB-INVENTED","quote":"Not a real source","finding":"999 cases"}]}
    monkeypatch.setattr(sentiment,"_model",model)
    answer,status,trace=a.finalize(EMPTY,CFG,dict(FAIL,status="READ_SOURCES_AVAILABLE"),[GOOD],"MODEL_TIMEOUT",CRED)
    assert answer["body"].startswith("The public report records 17 applications in 2024.")
    assert "[[WEB-2018-QA]]" in answer["body"] and "999 cases" not in answer["body"]
    assert status=="PARTIAL" and trace["type"]=="WWW_DEEP_RESEARCH" and trace["original_synthesis_status"]=="MODEL_TIMEOUT"
    assert not answer["charts"] and "Research basis" not in answer["body"]

def test_never_count_snippet_or_hallucinated_number(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",lambda *_:{"findings":[{"source_id":GOOD["id"],"quote":"The published report records 17 applications in 2024.","finding":"The report records 500 applications in 2024."}]})
    answer,status,trace=a.finalize(EMPTY,CFG,FAIL,[GOOD],"MODEL_TIMEOUT",CRED)
    assert trace["type"]=="GENERAL_GUIDANCE" and "500 applications" not in answer["body"]
    assert not answer["source_ids"] and not answer["charts"]
    monkeypatch.setattr(sentiment,"_model",lambda *_:pytest.fail("Snippet is not evidence"))
    answer,_,trace=a.finalize(EMPTY,CFG,FAIL,[dict(GOOD,read_status="SNIPPET_ONLY")],"PARTIAL",CRED)
    assert trace["type"]=="GENERAL_GUIDANCE"
    assert "search failed" not in answer["body"].lower()

def test_successful_cited_answer_and_validated_chart_remain_unchanged():
    # Brief factual answers still remain untouched; broad WWW questions are
    # deliberately eligible for the new depth/research-quality pass.
    cfg=dict(CFG,question="What are election dispute applications?")
    ans={"body":"The original verified publication records 17 applications. [[WEB-2018-QA]]","source_ids":[GOOD["id"]]}
    assert a.finalize(ans,cfg,FAIL,[GOOD],"PARTIAL",CRED)==(ans,"PARTIAL",None)
    ans=dict(ans,charts=[{"type":"bar","points":[{"value":17}]}])
    assert a.finalize(ans,cfg,FAIL,[GOOD],"PARTIAL",CRED)==(ans,"PARTIAL",None)

def test_theme_question_has_useful_guidance_and_no_invented_ranking():
    answer,status,trace=a.finalize(EMPTY,dict(CFG,question=D),FAIL,[],"PARTIAL",CRED,special="discourse",metrics={"status":"RETRIEVAL_FAILED"})
    assert "available verified WWW evidence" in answer["body"]
    assert trace["type"]=="PRESERVED_DISCOURSE_DIAGNOSTIC"
    assert trace["public_status"]=="TIMEOUT" and trace["classification_status"]=="RETRIEVAL_FAILED"
    assert not answer["source_ids"] and not answer.get("charts")

def test_localized_fallback_answer():
    for lang,term in [("Indonesian","Belum dapat memberikan jawaban"),("Malay","Jawapan berasaskan sumber")]:
        answer,status,trace=a.finalize(EMPTY,dict(CFG,response_language=lang),FAIL,[],"PARTIAL",CRED)
        assert term in answer["body"] and status=="PARTIAL" and not answer["charts"]
        assert "Research basis" not in answer["body"] and "Dasar analisis" not in answer["body"]
