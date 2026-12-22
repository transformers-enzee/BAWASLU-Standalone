"""Offline regression: stronger research without reducing AI5 reasoning."""
import inspect
from unittest.mock import patch
from app.ai5 import engine as ai5
from app.dania import api,web,engine,research_quality as q

LEGAL=("Compare how suspected money politics, election-organizer ethics "
       "violations, and administrative election violations are handled by Bawaslu. "
       "Distinguish investigation, referral, recommendation and decision.")
PRIORITY="Dari ini, berita mana yang BAWASLU officer perlu prioritaskan untuk diamati"

def cfg(question):
    return {"question":question,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
            "action_mode":"OPERATIONAL","today":"2026-12-19",
            "response_language":"English","reference_turn_id":None,"recent":False}

def test_ai5_contract_and_presentation_depth_preserved():
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert engine.SYSTEM!=ai5.SYSTEM.replace("You are AI-5:","You are DANIA AI:",1)
    text=q.presentation_guidance(cfg(LEGAL))
    assert "full analytical intelligence" in text and "fixed word count" in text
    assert "Omit a table" in text and "drop citations" in text
    assert not q.presentation_guidance({**cfg(LEGAL),"mode":"BAWASLU_ACTION"})
    assert "evidence confidence" in q.priority_guidance(cfg(PRIORITY))
    assert "numerical risk scores" in q.priority_guidance(cfg(PRIORITY))
    assert q.priority_guidance(cfg("Explain an election process."))==""

def test_research_legal_scope_and_queries():
    assert q.legal_primary_question(LEGAL)
    assert q.legal_primary_question("Apa tata cara penanganan pelanggaran Pemilu menurut Perbawaslu?")
    assert not q.legal_primary_question("What is the latest Bawaslu news?")
    assert not q.legal_primary_question("How many Bawaslu violations occurred in 2024?")
    assert not q.legal_primary_question("How does German employment law work?")
    queries=q.legal_queries(LEGAL)
    assert any("site:jdih.bawaslu.go.id" in text for _,text in queries)
    assert any("site:peraturan.bpk.go.id" in text for _,text in queries)
    assert any("dkpp.go.id" in text for _,text in queries)

def test_only_read_official_legal_text_counts():
    row={"id":"WEB-L","type":"PUBLIC_OFFICIAL","read_status":"READ",
         "url":"https://jdih.bawaslu.go.id/peraturan/contoh",
         "excerpt":"Peraturan Bawaslu mengenai pengawasan. Pasal 1. "*10}
    assert q.primary_legal_source(row)
    for changed in ({"read_status":"SNIPPET_ONLY"},
                    {"type":"PUBLIC_REPORT"},
                    {"url":"https://bawaslu.go.id/id/profil/tugas-wewenang"},
                    {"url":"https://example.com/legal-text"},
                    {"excerpt":"Peraturan"},{"duplicate_of":"WEB-A"}):
        assert not q.primary_legal_source({**row,**changed})

def test_followup_seeks_law_instead_of_only_reusing_mandate():
    mandate={"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
        "url":"https://bawaslu.go.id/id/profil/tugas-wewenang",
        "excerpt":"Bawaslu handles money politics, organizer ethics and administrative election violations."}
    prior={"question":"Compare money politics, organizer ethics and administrative election violations.",
           "source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
           "used_saved":False,"used_attachment":False,
           "sources":[mandate],
           "answer":{"body":"Money politics, organizer ethics, administrative election violations and referrals."}}
    assert api.needs_tools(cfg(LEGAL),prior,[]) is True
    law={**mandate,"url":"https://jdih.bawaslu.go.id/peraturan/contoh",
         "id":"WEB-L","excerpt":"Peraturan Bawaslu mengenai pengawasan. Pasal 1. "*10}
    assert api.needs_tools(cfg(LEGAL),{**prior,"sources":[mandate,law]},[]) is False

def test_discovery_targets_primary_legal_sources(monkeypatch):
    question="Bagaimana tata cara penanganan pelanggaran Pemilu oleh Bawaslu menurut peraturan?"
    searches=[]
    monkeypatch.setattr(web,"plan_dimensions",lambda *a,**k:[{"name":"Full question","query":question}])
    monkeypatch.setattr(web,"scoped_discover",
        lambda term,*a,**k:searches.append(term) or {"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(web,"evaluate_coverage",
        lambda ds,*a:[{"name":d["name"],"status":"MISSING","reason":"test"} for d in ds])
    monkeypatch.setattr(web,"_read_batch",
        lambda rows,*a:[{**row,"read_status":"READ","type":"PUBLIC_OFFICIAL",
                          "excerpt":"Bawaslu memiliki kewenangan untuk mengawasi pelanggaran. "*7} for row in rows])
    web._research(question,"key","model","https://api.test.invalid","2026-12-19")
    assert any("site:jdih.bawaslu.go.id" in search for search in searches)
    assert any("site:peraturan.bpk.go.id" in search for search in searches)

def test_engine_instructions_preserve_intelligence_and_rank_honestly():
    captured=[]
    class Response:
        status_code=200
        def json(self):return {"status":"incomplete"}
    class Client:
        def __init__(self,*a,**kw):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def post(self,*a,**kw):captured.append(kw["json"]);return Response()
    with patch.object(engine.httpx,"Client",Client):
        _,status=engine.generate(cfg(PRIORITY),[],[],"READ_SOURCES_AVAILABLE",
                                 {},"key","model","https://api.test.invalid")
    assert status=="MODEL_INCOMPLETE"
    prompt=captured[0]["input"][0]["content"]
    assert prompt.startswith(engine.SYSTEM)
    assert "full analytical intelligence" in prompt
    assert "urgency/time sensitivity" in prompt
    assert captured[0]["max_output_tokens"]==8500
