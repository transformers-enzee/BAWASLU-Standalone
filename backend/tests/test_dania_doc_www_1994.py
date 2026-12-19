"""199.4 public-safe topic planning and document-led evidence QA.

Fixtures are synthetic. No actual BAWASLU procedure or legal status is asserted.
"""
from unittest.mock import patch
from contextlib import ExitStack
from types import SimpleNamespace
from app.dania.knowledge import chat, orchestrator as o, public_plan as p, governance

FILENAME="SOP_Simulasi_Pengawasan_Media_Sosial.pdf"
Q=f"Berdasarkan {FILENAME}, jelaskan tujuan utama dan tahapan prosedur dengan contoh praktis."
BASE=chat.PUBLIC_SOP_TOPIC
CREDS=("key","model","base")
PRIVATE="UNIQUE-PRIVATE-CASE-7381829"
DOCS=[
    "BAWASLU simulasi fiktif untuk latihan pengawasan media sosial, bukan SOP resmi.",
    "Menerima informasi dan melakukan pencatatan laporan.",
    "Mengamankan bukti digital melalui tangkapan layar.",
    "Memeriksa kelengkapan dan melakukan verifikasi.",
    "Melakukan eskalasi dan mencatat tindak lanjut melalui pejabat yang berwenang.",
]
PUBLIC={
    "online":"Pengawasan media sosial dilakukan sesuai pedoman pengawasan kampanye.",
    "intake":"Penerimaan laporan perlu dibedakan dari informasi awal hasil pengawasan.",
    "evidence":"Bukti elektronik dan tangkapan layar didokumentasikan untuk penelaahan.",
    "verification":"Pemeriksaan kelengkapan dan verifikasi dilakukan terhadap informasi yang dapat diperiksa.",
    "referral":"Tindak lanjut dan rujukan dilakukan sesuai kewenangan.",
}

def row(facet):
    return {"group":"WEB","title":"Synthetic public test","url":"https://example.go.id/"+facet,"excerpt":PUBLIC[facet]}

def finding(source):
    return {"group":source["group"],"text":source["excerpt"],"evidence":[{"id":source["id"],"quote":source["excerpt"]}]}

def test_1994_social_media_sop_selects_distinct_public_facets_without_private_identifiers():
    plan=p.plan(BASE,Q,[{"excerpt":" ".join(DOCS)+" "+PRIVATE,"title":PRIVATE,"filename":FILENAME}])
    assert [x for x,_ in plan]==list(PUBLIC)
    assert len({query for _,query in plan})==5
    for _,query in plan:
        assert "jdih.bawaslu.go.id" in query and "status berlaku" in query
        assert "media sosial" in query and FILENAME not in query and PRIVATE not in query
        assert o.safe_for_public(query) and not o.PRIVATE_HINT.search(query) and not o.DOC_HINT.search(query)

def test_1994_other_documents_and_targeted_followup_do_not_get_irrelevant_election_context():
    text="Pengadaan barang dan jasa pemerintah memerlukan dokumentasi dan pengelolaan arsip."
    plan=p.plan(chat.PUBLIC_PDF_TOPIC,"Explain the procurement and records management process in Guide.docx.",[{"excerpt":text}])
    assert {facet for facet,_ in plan}=={"procurement","records"}
    assert all("pemerintah Indonesia" in q and "Pemilu" not in q for _,q in plan)
    follow=p.plan(BASE,"Berapa tenggatnya?\nPrevious discussion (reference only, not evidence): "+PRIVATE,
                  [{"excerpt":" ".join(DOCS)}])
    assert [facet for facet,_ in follow]==["deadlines"]
    assert "media sosial" in follow[0][1] and PRIVATE not in follow[0][1]

def test_1994_explicit_source_optout_and_followup_routing():
    rows=[{"filename":FILENAME}]
    assert chat.pdf_public_query(Q,rows)
    assert chat.pdf_public_query(Q+" Use only the document.",rows) is None
    assert chat.pdf_public_query(Q+" Jangan gunakan WWW.",rows) is None
    assert chat.pdf_public_query(Q+" with confidential case details.",rows) is None
    assert chat.pdf_public_query(Q+" compare Other.pdf",rows) is None
    assert chat.pdf_public_query(Q+" Use official Indonesian sources only.",rows)
    for q in ("What about its deadlines?","Berapa tenggatnya?","Apa risiko tersebut?"):
        assert chat.related_followup(q)
        assert chat.pdf_public_query(q,rows,{"question":Q,"web_topic":BASE})
    assert not chat.related_followup("What is the weather forecast?")

def test_1994_retries_missing_facet_and_rejects_wrong_domain_and_unread_evidence():
    plan=p.plan(BASE,Q,[{"excerpt":" ".join(DOCS)}]);calls=[]
    lookup={q:facet for facet,q in plan}
    def research(query,call,credentials):
        calls.append(query)
        original=next(q for q in lookup if query.startswith(q))
        facet=lookup[original]
        if facet=="evidence" and query==original:
            # Wrong service cannot count as election evidence.
            fake={"group":"WEB","id":"W1","text":"PPID menyimpan bukti digital untuk permohonan informasi.",
                  "evidence":[{"id":"W1","quote":"PPID menyimpan bukti digital untuk permohonan informasi."}]}
            return "READ_SOURCES_AVAILABLE",[],[fake],True,[]
        source=dict(row(facet),id="W1")
        return "READ_SOURCES_AVAILABLE",[source],[finding(source)],True,[]
    with patch.object(o,"supplementary_findings",research):
        status,rows,findings,covered,_=o.planned_supplementary_findings(BASE,plan,lambda *a:None,CREDS)
    assert covered and status=="READ_SOURCES_AVAILABLE" and len(calls)==6
    assert len(rows)==5 and len({s["id"] for s in rows})==5
    assert {facet for facet in PUBLIC if any(p.covers(facet,f) for f in findings)}==set(PUBLIC)
    assert all(e["quote"]==next(s["excerpt"] for s in rows if s["id"]==e["id"]) for f in findings for e in f["evidence"])
    assert not any("PPID" in f["text"] for f in findings)

def test_1994_coverage_requires_actual_web_evidence_not_topic_words_in_document():
    f={"group":"COMPARISON","text":DOCS[2]+" "+PUBLIC["online"],
       "evidence":[{"id":"D1","quote":DOCS[2]},{"id":"W1","quote":PUBLIC["online"]}]}
    assert not p.covers("evidence",f) and p.covers("online",f)

def test_1994_full_pipeline_authorizes_document_then_integrates_all_verified_topics():
    import app.access as access
    vid="11111111-1111-4111-8111-111111111111"
    docs=[{"version_id":vid,"document_id":vid,"chunk_id":str(i),"title":"Synthetic training doc","filename":FILENAME,
           "issuer":"Synthetic issuer","document_number":"","version_label":"v1","effective_date":None,"expires_on":None,
           "locator_kind":"PDF_PAGE","page":i,"review_status":"APPROVED","authority_rank":1,"scope":"NATIONAL",
           "file_format":"PDF","pages":5,"readable_pages":5,"text_content":t} for i,t in enumerate(DOCS,1)]
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    events=[]
    plan=p.plan(BASE,Q,[{"excerpt":" ".join(DOCS)}])
    lookup={query:facet for facet,query in plan}
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid];events.append("authorization" if verify_only else "PDF")
        return [] if verify_only else docs
    def research(query,*args):
        assert "PDF" in events and FILENAME not in query and query in lookup
        events.append("WWW")
        return {"status":"READ_SOURCES_AVAILABLE","sources":[row(lookup[query])],"warnings":[]}
    def model(system,packet,schema,name,credentials):
        if name in ("dania_unified_answer","dania_combined_dania_unified_answer"):
            return {"findings":[finding(s) for s in packet["sources"]],"limitations":[]}
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="WEB" and packet["question"] in lookup
            return {"findings":[{"text":p["text"],"passage_ids":[p["id"]]} for p in packet["passages"]]}
        if name=="dania_mixed_section_review":
            assert all(s["group"]=="WEB" for s in packet["sources"])
            return {"reviews":[{"id":x["id"],"supported":True} for x in packet["candidates"]],"complete":True}
        if name in ("dania_unified_review","dania_combined_dania_unified_review"):return {"supported":True}
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_answer_presentation":return None  # exercise safe fallback
        return None
    with ExitStack() as stack:
        for target,key,value in ((governance,"retrieve",retrieve),(access,"profile",lambda *a:grant),
                                 (o,"processing_allowed",lambda:True),(o,"_credentials",lambda **kw:CREDS),(o,"supplementary_evidence",research)):
            stack.enter_context(patch.object(target,key,value))
        result=o.answer(SimpleNamespace(rollback=lambda:None,expire_all=lambda:None),SimpleNamespace(id=1),grant,
            {"question":Q,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
            {},lambda db:None,call=model,automatic_query=BASE)
    assert events[0]=="PDF" and events.count("WWW")==5
    assert result["selected_sources"]==["DOCUMENTS","WEB"]
    rows=result["presentation_findings"]
    assert o.document_led_paragraphs(rows)
    assert all(any(p.covers(facet,f) for f in rows) for facet in PUBLIC)
    assert not result["public_research_gaps"]
    assert all(any(o.has_document_evidence(d) and d["paragraph"]==w["paragraph"] for d in rows) for w in rows if o.has_web_evidence(w))
