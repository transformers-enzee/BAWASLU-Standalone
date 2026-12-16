"""Regression for the exact Build 198.7 live QA failure.

All public and document passages in this file are synthetic test evidence.
No external provider or actual election procedure is asserted by these tests.
"""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

from app.dania.knowledge import chat, orchestrator as o, governance
import app.access as access_module


FILENAME="BAWASLU_Laporan_Simulasi_Pengawasan_Multimodal_QA.pdf"
QA_QUESTION=(f"Based on {FILENAME}, explain in detail how BAWASLU officers should manage and verify supervision reports. "
             "Explain each stage, its purpose, practical implications and expected outcomes. "
             "Support your explanation with relevant official Indonesian WWW sources.")
FOLLOWUP=("Explain these report verification stages again using the previously referenced PDF as your primary source. "
          "Conduct additional WWW research using official BAWASLU and Indonesian government websites to explain their practical application. "
          "Combine both sources into one coherent answer with accurate document and WWW citations.")
REPORT_TOPIC=next(english for _,english,_ in chat.AUTO_TOPICS if english.startswith("Indonesian public election supervision report intake"))
ROWS=[{"filename":FILENAME,"title":"Synthetic restricted marker ZEBRA-PRIVATE-TEST"}]


def test_1988_exact_qa_question_resolves_to_relevant_safe_public_topic():
    # Reproduction: the old generic automatic classifier intentionally excludes
    # explicit WWW wording. The authorized document resolver must not stop there.
    assert chat.automatic_public_query(QA_QUESTION,ROWS) is None
    assert chat.pdf_public_query(QA_QUESTION,ROWS)==REPORT_TOPIC
    sent=chat.public_research_request(REPORT_TOPIC,QA_QUESTION)
    assert sent==REPORT_TOPIC and chat.safe_for_public(sent)
    assert FILENAME not in sent and "ZEBRA-PRIVATE-TEST" not in sent


def test_1988_explicit_support_and_followups_in_three_languages():
    assert chat.related_followup(FOLLOWUP)
    prior={"question":QA_QUESTION,"web_topic":REPORT_TOPIC,"findings":["PRIVATE NEVER SEND"]}
    assert chat.pdf_public_query(FOLLOWUP,ROWS,prior)==REPORT_TOPIC
    assert chat.pdf_public_query("Explain the same document with WWW sources.",ROWS,prior)==REPORT_TOPIC
    for q in (f"Berdasarkan {FILENAME}, jelaskan verifikasi laporan pengawasan dan gunakan sumber resmi Bawaslu di WWW.",
              f"Berdasarkan {FILENAME}, terangkan pengesahan laporan dan sokong dengan sumber rasmi daripada WWW."):
        assert chat.pdf_public_query(q,ROWS).startswith("Panduan resmi Bawaslu Indonesia mengenai penerimaan laporan pengawasan")
    assert not chat.related_followup("New topic: Explain weather forecasts using WWW.")


def test_1988_support_request_never_overrides_privacy_or_opt_out():
    for q in (QA_QUESTION+" Use only the PDF.",QA_QUESTION+" without WWW",
              QA_QUESTION+" no WWW",QA_QUESTION+" WWW only.",
              QA_QUESTION+" including confidential case details",QA_QUESTION+" case number 123456",
              QA_QUESTION+" email investigator@example.org",QA_QUESTION+" compare with Other.pdf",
              f"Based on {FILENAME}, explain reports. Then use WWW to explain what this document says."):
        assert chat.pdf_public_query(q,ROWS) is None,q
    prior={"question":QA_QUESTION,"web_topic":REPORT_TOPIC,"web_enrichment_blocked":True}
    assert chat.pdf_public_query(FOLLOWUP,ROWS,prior) is None
    assert chat.pdf_public_query(FOLLOWUP,ROWS,dict(prior,web_enrichment_blocked=False,question="Use only the document.")) is None


def test_1988_approved_route_enriches_but_owner_draft_and_denied_do_not():
    vid="11111111-1111-4111-8111-111111111111"
    doc=dict(ROWS[0],document_id=vid,version_id=vid,review_status="APPROVED",eligible=True,owner_draft=False)
    calls=[]
    db=SimpleNamespace(commit=lambda:None)
    user=SimpleNamespace(id=1)
    cfg={"question":QA_QUESTION,"mode":"GENERAL_RESEARCH","action_mode":"OPERATIONAL","source_mode":"WEB_ONLY"}
    def answer(*a,**kw):
        calls.append(kw.get("automatic_query"))
        return {"status":"NO_EVIDENCE","sources":[],"findings":[],"limitations":[]}
    with ExitStack() as ctx:
        def set_(target,name,value):ctx.enter_context(patch.object(target,name,value))
        set_(chat.api,"knowledge_enabled",lambda:True)
        set_(chat.api,"ensure_schema",lambda *a:None)
        set_(chat.api,"params",lambda *a:{})
        set_(chat,"matches",lambda *a,**kw:([[doc]],False))
        set_(chat.state,"clear_private_active",lambda *a:None)
        set_(governance,"is_library_overview",lambda *a:False)
        set_(governance,"audit",lambda *a:None)
        set_(o,"enabled",lambda:True)
        set_(o,"answer",answer)
        chat.maybe_answer(db,user,{},cfg,{})
        assert calls==[REPORT_TOPIC]
        doc.update(owner_draft=True,review_status="PENDING_REVIEW")
        chat.maybe_answer(db,user,{},cfg,{})
        assert calls==[REPORT_TOPIC,None]
        doc.update(owner_draft=False,eligible=False)
        chat.maybe_answer(db,user,{},cfg,{})
        assert calls==[REPORT_TOPIC,None]


def test_1988_exact_qa_document_and_public_pipeline():
    # Real orchestration with deterministic providers; ensure actual retrieval,
    # independent verification, combined synthesis and display source IDs.
    vid="11111111-1111-4111-8111-111111111111"
    doc_text="The fictional training example records reports and checks completeness of supporting evidence."
    web_text="A sample public checklist helps verify supporting evidence during report intake."
    row={"id":"W1","group":"WEB","title":"Synthetic public guidance","excerpt":web_text}
    doc={"version_id":vid,"document_id":vid,"chunk_id":vid,"title":"Synthetic simulation","filename":FILENAME,
         "issuer":"Synthetic issuer","document_number":"","version_label":"v1","effective_date":None,
         "expires_on":None,"locator_kind":"PDF_PAGE","page":1,"review_status":"APPROVED", "authority_rank":1,
         "scope":"NATIONAL","file_format":"PDF","pages":1,"readable_pages":1,"text_content":doc_text}
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    events=[]
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        events.append("authorization" if verify_only else "PDF")
        return [] if verify_only else [doc]
    def public_evidence(query,*a):
        assert query==REPORT_TOPIC and "PDF" in events
        assert FILENAME not in query and doc_text not in query
        events.append("WWW")
        return {"status":"READ_SOURCES_AVAILABLE","sources":[row],"warnings":[]}
    combined="**Check supporting evidence** after recording the training report; the sample public checklist provides a supporting verification practice."
    def model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            assert {s["group"] for s in packet["sources"]}=={"DOCUMENTS"}
            return {"findings":[{"group":"DOCUMENTS","text":doc_text,"evidence":[{"id":"D1","quote":doc_text}]}],"limitations":[]}
        if name=="dania_mixed_section_answer":
            assert packet["question"]==REPORT_TOPIC and packet["source_group"]=="WEB"
            assert all(p["source_id"].startswith("W") for p in packet["passages"])
            return {"findings":[{"text":web_text,"passage_ids":[packet["passages"][0]["id"]]}]}
        if name=="dania_mixed_section_review":
            assert all(s["group"]=="WEB" for s in packet["sources"])
            return {"reviews":[{"id":f["id"],"supported":True} for f in packet["candidates"]],"complete":True}
        if name=="dania_combined_dania_unified_answer":
            return {"findings":[{"group":"COMPARISON","text":combined,"evidence":[{"id":"D1","quote":doc_text},{"id":"W1","quote":web_text}]}],"limitations":[]}
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_answer_presentation":
            return {"paragraphs":[{"text":combined,"finding_ids":[f["id"] for f in packet["verified_findings"]],"source_ids":["D1","W1"],"paragraph":1,"heading":""}]}
        if name in ("dania_unified_review","dania_combined_dania_unified_review","dania_answer_presentation_review"):
            return {"supported":True,"reason":"synthetic fixture"}
        raise AssertionError(name)
    db=SimpleNamespace(rollback=lambda:None,expire_all=lambda:None)
    with ExitStack() as ctx:
        for target,name,value in ((governance,"retrieve",retrieve),(access_module,"profile",lambda *a:grant),
             (o,"processing_allowed",lambda:True),(o,"_credentials",lambda **kw:("k","m","b")),(o,"supplementary_evidence",public_evidence)):
            ctx.enter_context(patch.object(target,name,value))
        result=o.answer(db,SimpleNamespace(id=1),grant,
            {"question":QA_QUESTION,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
            {},lambda db:None,call=model,automatic_query=chat.pdf_public_query(QA_QUESTION,ROWS))
    assert events.count("PDF")==events.count("WWW")==1 and events.index("PDF")<events.index("WWW")
    assert result["automatic_enrichment"] and result["selected_sources"]==["DOCUMENTS","WEB"]
    assert result["status"]=="COMPLETE"
    assert result["presentation_findings"][0]["group"]=="COMPARISON"
    assert {e["id"] for e in result["presentation_findings"][0]["evidence"]}=={"D1","W1"}


def test_1988_display_removes_raw_passage_markers_and_evidence_dump():
    text=("**Record reports.** [D1-P1; D1-P2].\n\n"
          "**Evidence (D3):** raw page extract\n"
          "Check Article 4(2) and Pasal 5 ayat (3). [D2, W1-P1]")
    clean=o.clean_finding_text(text)
    assert "D1-P1" not in clean and "W1-P1" not in clean and "raw page extract" not in clean
    assert "Article 4(2)" in clean and "Pasal 5 ayat (3)" in clean
    assert "**Record reports.**" in clean
    assert o.PROSE_SOURCE_MARKERS.search("[D1-P1; D1-P2]")


def test_1989_presentation_preserves_question_relevant_web_with_different_pdf_terminology():
    # Reproduce the PostgreSQL integration failure: the approved PDF describes
    # categories without naming the topic, while the independently reviewed
    # public evidence explicitly explains risk classification.
    q="Based on BAWASLU ONLINE MONITORING POLICY.pdf, explain the risk classification."
    sources=[{"id":"D1","group":"DOCUMENTS","excerpt":"High: Content that may seriously affect election integrity."},
             {"id":"W1","group":"WEB","excerpt":"General risk classification can support prioritization."},
             {"id":"W2","group":"WEB","excerpt":"Rain forecasts depend on humidity."}]
    findings=[{"group":s["group"],"text":s["excerpt"],"evidence":[{"id":s["id"],"quote":s["excerpt"]}]} for s in sources]
    result={"status":"COMPLETE","automatic_enrichment":True,"sources":sources,"findings":findings,"limitations":[]}
    assert not o._presentation_themes(findings[0]["text"])&o._presentation_themes(findings[1]["text"])
    assert o._public_matches_question(findings[1],q)
    assert not o._public_matches_question(findings[2],q)
    # A failed rewrite or a rewrite that silently drops the pertinent public
    # claim must preserve it in the verified fallback, without inventing links.
    def drop_web(system,packet,schema,name,credentials):
        assert name=="dania_answer_presentation"
        return {"paragraphs":[{"text":findings[0]["text"],"finding_ids":["F1"],"source_ids":["D1"],"paragraph":1,"heading":""}]}
    for model in (lambda *a:None,drop_web):
        rows=o.present_document_answer(result,q,model,("k","m","b"))["presentation_findings"]
        assert [f["evidence"][0]["id"] for f in rows]==["D1","W1"]
        assert rows[0]["paragraph"]==rows[1]["paragraph"]
        assert all(len(f["evidence"])==1 for f in rows)


def test_1989_report_fallback_does_not_import_formal_complaint_deadlines():
    q="Explain the supervision report verification and follow-up steps using official WWW sources."
    doc={"group":"DOCUMENTS","text":"Verify supporting evidence.","evidence":[{"id":"D1","quote":"Verify supporting evidence."}]}
    unrelated={"group":"WEB","text":"A submission deadline applies to eligible reporters of formal complaints.","evidence":[{"id":"W1","quote":"A submission deadline applies to eligible reporters of formal complaints."}]}
    rows=o._presentation_fallback({"findings":[doc,unrelated],"automatic_enrichment":True},q)
    assert [f["evidence"][0]["id"] for f in rows]==["D1"]
