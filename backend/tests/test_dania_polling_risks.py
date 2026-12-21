"""Regression for the reported Indonesian polling/counting risk question.

Synthetic excerpts, no real institutional records or legal assertions.
"""
from app.dania.knowledge import chat, orchestrator as o, public_plan as p

QUESTION="Berdasarkan QA_POLLING_RULES_SYNTHETIC.pdf, Apa saja potensi kerawanan yang perlu diawasi Bawaslu selama tahapan pemungutan dan penghitungan suara dalam Pemilihan?"
FILENAME="QA_POLLING_RULES_SYNTHETIC.pdf"
SECRET="PRIVATE_TEST_IDENTIFIER_739811"

def finding(group,id,text):
    return {"group":group,"text":text,"evidence":[{"id":id,"quote":text}]}

DOCS=[
    finding("DOCUMENTS","D1","Kelayakan pemilih dan data DPT di TPS perlu diperiksa."),
    finding("DOCUMENTS","D2","Akurasi penghitungan suara dan formulir hasil di TPS perlu diperiksa."),
]
PUBLIC=[
    finding("WEB","W1","Periksa kelayakan pemilih dalam DPT dan hak pilih di TPS."),
    finding("WEB","W2","Penghitungan suara di TPS dapat dibandingkan dengan formulir hasil."),
]
DRIFT=finding("WEB","W3","Kampanye media sosial dicatat dalam laporan pengawasan.")
POST=finding("WEB","W4","Penetapan hasil dan rekapitulasi tingkat kabupaten dilakukan setelah tahapan kampanye.")

def test_reported_question_has_fixed_regional_official_risk_plan():
    topic=chat.pdf_public_query(QUESTION,[{"filename":FILENAME}])
    assert topic==p.POLLING_RISK_REGIONAL
    plan=p.plan(topic,QUESTION,[{"excerpt":"Kampanye media sosial, pencalonan dan rekapitulasi "+SECRET}])
    assert [f for f,q in plan]==["polling_eligibility","polling_materials","polling_conduct","polling_count"]
    for facet,q in plan:
        assert "Pilkada" in q and "jdih.bawaslu.go.id" in q
        assert "status berlaku" in q and "jangan campurkan peraturan Pemilu dan Pemilihan" in q
        assert FILENAME not in q and SECRET not in q
        assert o.safe_for_public(q) and not o.PRIVATE_HINT.search(q) and not o.DOC_HINT.search(q)
    assert chat.pdf_public_query(QUESTION+" Gunakan PDF saja, jangan gunakan WWW.",[{"filename":FILENAME}]) is None
    assert chat.pdf_public_query(QUESTION+" Use only the document.",[{"filename":FILENAME}]) is None
    assert p.polling_risk_topic("What are the risks of vote counting in general elections?")==p.POLLING_RISK_GENERAL
    assert p.polling_risk_topic("Apa risiko pemungutan suara dalam pemilihan umum?")==p.POLLING_RISK_GENERAL
    assert p.polling_risk_topic("Explain campaign risks.") is None

def test_stage_scope_excludes_irrelevant_public_evidence_and_keeps_its_true_citations():
    assert o.relevant_supplementary_findings(p.POLLING_RISK_REGIONAL,PUBLIC+[DRIFT,POST])==PUBLIC
    assert p.covers("polling_eligibility",PUBLIC[0])
    assert p.covers("polling_count",PUBLIC[1])
    assert not p.polling_finding_relevant(DRIFT)
    assert not p.polling_finding_relevant(POST)
    # A directly linked campaign violation at a polling station is not discarded.
    assert not p.outside_polling_stage("Politik uang pada saat pemungutan suara di TPS.")
    assert not p.covers("polling_eligibility",finding("WEB","W5","Kampanye menyasar pemilih."))

def test_fallback_keeps_relevant_evidence_with_document_risk_and_bold_emphasis():
    result={"findings":DOCS+PUBLIC,"sources":[{"id":f["evidence"][0]["id"],"group":f["group"],"excerpt":f["text"]} for f in DOCS+PUBLIC],
            "automatic_enrichment":True,"public_research_facets":["polling_eligibility","polling_count"]}
    out=o.present_document_answer(result,QUESTION,lambda *a:None,("","",""))
    rows=out["presentation_findings"]
    assert o.document_led_paragraphs(rows)
    assert o.supplementary_topics_preserved(rows,out["supplementary_topics"])
    assert len({f["paragraph"] for f in rows})==2
    for paragraph in (1,2):
        group=[f for f in rows if f["paragraph"]==paragraph]
        assert o.has_document_evidence(group[0]) and "**" in group[0]["text"]
        assert any(o.has_web_evidence(f) for f in group)
    assert {e["id"] for f in rows for e in f["evidence"]}=={"D1","D2","W1","W2"}


def test_isolated_off_stage_sentence_dropped_without_reassigning_evidence():
    mixed=finding("DOCUMENTS","D7",DOCS[0]["text"]+" "+DRIFT["text"])
    rows=o._focus_polling_findings([mixed,POST,DOCS[1]])
    assert rows[0]["text"]==DOCS[0]["text"]
    assert rows[0]["evidence"]==mixed["evidence"]
    assert rows[1]==DOCS[1]
    assert len(rows)==2


import pytest
from types import SimpleNamespace

@pytest.mark.parametrize("first_answer",["empty","off_stage"])
@pytest.mark.parametrize("with_public",[True,False])
def test_polling_pdf_recovers_before_ww_fallback(monkeypatch,first_answer,with_public):
    """Recover independently supported D evidence even if public research succeeds first."""
    import app.access as access
    from app.dania.knowledge import governance
    vid="11111111-1111-4111-8111-111111111111"
    passages=[f["text"] for f in DOCS]+[DRIFT["text"]]
    documents=[{"version_id":vid,"document_id":vid,"chunk_id":str(i),"title":"Synthetic polling training",
        "filename":FILENAME,"issuer":"Synthetic issuer","document_number":"","version_label":"v1",
        "effective_date":None,"expires_on":None,"locator_kind":"PDF_PAGE","page":i,"review_status":"APPROVED",
        "authority_rank":1,"scope":"NATIONAL","file_format":"PDF","pages":3,"readable_pages":3,"text_content":t}
        for i,t in enumerate(passages,1)]
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    events=[]
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        return [] if verify_only else documents
    def public(query,plan,call,creds):
        assert FILENAME not in query
        assert all(FILENAME not in q for _,q in plan)
        events.append("public")
        return "READ_SOURCES_AVAILABLE",[{"id":f["evidence"][0]["id"],"group":"WEB","title":"Synthetic","url":"https://example.invalid/"+str(i),"excerpt":f["text"]} for i,f in enumerate(PUBLIC)],PUBLIC,True,[]
    def model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            events.append("initial")
            if first_answer=="empty":return {"findings":[],"limitations":[]}
            return {"findings":[finding("DOCUMENTS","D3",DRIFT["text"])],"limitations":[]}
        if name=="dania_unified_review":return {"supported":True}
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="DOCUMENTS"
            events.append("recovery")
            return {"findings":[{"text":x["text"],"passage_ids":[x["id"]]} for x in packet["passages"] if x["source_id"] in ("D1","D2")]}
        if name=="dania_mixed_section_review":
            return {"reviews":[{"id":x["id"],"supported":True} for x in packet["candidates"]],"complete":True}
        if name=="dania_source_relationships":return {"comparisons":[]}
        return None
    monkeypatch.setattr(governance,"retrieve",retrieve)
    monkeypatch.setattr(access,"profile",lambda *a:grant)
    monkeypatch.setattr(o,"processing_allowed",lambda:True)
    monkeypatch.setattr(o,"_credentials",lambda **kw:("key","model","base"))
    monkeypatch.setattr(o,"planned_supplementary_findings",public)
    result=o.answer(SimpleNamespace(rollback=lambda:None,expire_all=lambda:None),SimpleNamespace(id=1),grant,
        {"question":QUESTION,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
        {},lambda db:None,call=model,automatic_query=p.POLLING_RISK_REGIONAL if with_public else None)
    assert "recovery" in events
    assert ("public" in events)==with_public
    assert not result.get("document_gap")
    rows=result["presentation_findings"]
    assert o.has_document_evidence(rows[0])
    assert all("Kampanye media sosial" not in f["text"] for f in rows)
    assert {e["id"] for f in rows for e in f["evidence"] if e["id"].startswith("D")}=={"D1","D2"}
    assert any(o.has_web_evidence(f) for f in rows)==with_public
    if with_public:assert o.document_led_paragraphs(rows)
