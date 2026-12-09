"""Regression checks for document-led synthesis and public publisher scope."""
from app.dania import web
from app.dania.knowledge import orchestrator


def test_indonesian_publisher_scope_and_explicit_override():
    assert web.indonesian_publisher("https://jdih.bawaslu.go.id/peraturan/1")
    assert web.indonesian_publisher("https://www.mkri.id/")
    assert web.indonesian_publisher("https://nasional.kompas.com/article")
    assert not web.indonesian_publisher("https://kompas.com.foreign.example/article")
    assert not web.indonesian_publisher("https://www.bbc.com/news")
    assert not web.international_sources_requested("Compare elections in Indonesia and Malaysia")
    assert web.international_sources_requested("Use sources from Malaysia")
    assert web.international_sources_requested("Gunakan sumber internasional")
    assert not web.international_sources_requested("Avoid foreign sources")
    assert not web.international_sources_requested("Use Indonesian sources only, not foreign sources")


def test_discovery_filters_publisher_and_resolved_destination(monkeypatch):
    rows=[{"url":"https://www.bbc.com/news","title":"Foreign"},
          {"url":"https://www.kompas.com/article","title":"Indonesian reporting"},
          {"url":"https://www.kpu.go.id/article","title":"Official"}]
    payload={"output":[{"type":"web_search_call","status":"completed",
                        "action":{"sources":rows}}]}
    class Response:
        status_code=200
        def json(self):return payload
    class Client:
        def __init__(self,*args,**kwargs):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,*args,**kwargs):return Response()
    monkeypatch.setattr(web.httpx,"Client",Client)
    out=web.discover("Public election procedure","k","m","https://example.com","2026-12-09")
    assert [x["url"] for x in out["rows"]]==[rows[2]["url"],rows[1]["url"]]
    assert all(x["indonesia_only"] for x in out["rows"])
    foreign=web.discover("Use foreign sources","k","m","https://example.com","2026-12-09")
    assert len(foreign["rows"])==3
    candidates=web._select_candidates([("topic",out["rows"])],set(),5)
    monkeypatch.setattr(web,"read_page",lambda item:dict(item,resolved_url=rows[0]["url"] if item["url"]==rows[1]["url"] else item["url"],read_status="READ"))
    assert [x["url"] for x in web._read_batch(candidates)]==[rows[2]["url"]]


def test_public_topic_is_specific_and_does_not_copy_private_metadata():
    from app.dania.knowledge import chat
    filename="BAWASLU_Pengawasan_Pemungutan_Suara_Example-123.pdf"
    topic=chat.default_pdf_topic("Summarize "+filename,[{"filename":filename}])
    assert topic==chat.VOTING_TOPIC_EN
    assert "Example-123" not in topic and ".pdf" not in topic
    public=chat.public_research_request(topic,"Use sources from Malaysia")
    assert web.international_sources_requested(public)
    assert filename not in public


def test_integrated_answer_is_audited_and_preserves_sources():
    sources=[{"id":"D1","group":"DOCUMENTS","excerpt":"Record the event time."},
             {"id":"W1","group":"WEB","excerpt":"A checklist helps record required information."}]
    findings=[{"group":s["group"],"text":s["excerpt"],
               "evidence":[{"id":s["id"],"quote":s["excerpt"]}]} for s in sources]
    original={"status":"COMPLETE","mixed_sections":True,"findings":findings,
              "sources":sources,"limitations":[]}
    combined={"group":"COMPARISON",
              "text":"**Record the event time.** A checklist can help record required information.",
              "evidence":[e for f in findings for e in f["evidence"]]}
    def model(system,packet,schema,name,creds):
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_combined_dania_unified_answer":
            assert packet["verified_findings"]==findings
            assert "document is the primary reference" in packet["answer_scope"]
            return {"findings":[combined],"limitations":[]}
        if name=="dania_combined_dania_unified_review":return {"supported":True,"reason":"fixture"}
        raise AssertionError(name)
    result=orchestrator.integrate_verified_sources(original,"What should I record?",model,("k","m","b"))
    assert result["findings"]==[combined]
    assert orchestrator.has_document_evidence(result["findings"][0])
    assert {e["id"] for e in result["findings"][0]["evidence"]}=={"D1","W1"}
    def reject(system,packet,schema,name,creds):
        if name=="dania_combined_dania_unified_review":return {"supported":False,"reason":"fixture"}
        return model(system,packet,schema,name,creds)
    fallback=orchestrator.integrate_verified_sources(original,"What should I record?",reject,("k","m","b"))
    assert fallback["findings"]==findings


def test_combination_rejects_unverified_or_missing_document_citations():
    sources=[{"id":"D1","group":"DOCUMENTS","excerpt":"First requirement is mandatory."},
             {"id":"D2","group":"DOCUMENTS","excerpt":"Second requirement is mandatory."},
             {"id":"W1","group":"WEB","excerpt":"A public checklist may help."}]
    findings=[{"group":s["group"],"text":s["excerpt"],
               "evidence":[{"id":s["id"],"quote":s["excerpt"]}]} for s in sources]
    original={"status":"COMPLETE","mixed_sections":True,"findings":findings,
              "sources":sources,"limitations":[]}
    def model(system,packet,schema,name,creds):
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_combined_dania_unified_answer":
            return {"findings":[{"group":"COMPARISON","text":"First requirement and public checklist.",
                "evidence":[findings[0]["evidence"][0],findings[2]["evidence"][0]]}],"limitations":[]}
        if name=="dania_combined_dania_unified_review":return {"supported":True,"reason":"fixture"}
        raise AssertionError(name)
    result=orchestrator.integrate_verified_sources(original,"What are both requirements?",model,("k","m","b"))
    assert result["findings"]==findings
