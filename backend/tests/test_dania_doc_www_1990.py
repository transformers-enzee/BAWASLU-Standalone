"""Regression for the Build 198.9 live DOCX + WWW quality failure.
All source excerpts and provider outputs here are synthetic fixtures.
"""
from unittest.mock import patch
from app.dania.knowledge import chat, orchestrator as o

FILE="BAWASLU_Election_Supervision_Reference.docx"
QUESTION=f"Based on {FILE}, explain the main responsibilities of BAWASLU officers before, during and after an election. Provide detailed explanations and practical examples."
META=[{"filename":FILE,"title":"Synthetic election supervision reference","document_number":"KD-PRIVATE-ONLY"}]
TOPIC=o.ELECTION_DUTIES_TOPIC_EN


def test_1990_exact_docx_lifecycle_question_selects_official_election_duties():
    assert chat.pdf_public_query(QUESTION,META)==TOPIC
    assert chat.automatic_public_query(QUESTION,META)==TOPIC
    assert chat.public_research_request(TOPIC,QUESTION)==TOPIC
    assert chat.safe_for_public(TOPIC)
    assert not o.PRIVATE_HINT.search(TOPIC) and not o.DOC_HINT.search(TOPIC)
    assert FILE not in TOPIC and "KD-PRIVATE-ONLY" not in TOPIC
    assert TOPIC in chat.PUBLIC_TOPICS
    assert chat.pdf_public_query("Give me practical examples.",META,{"question":QUESTION,"web_topic":TOPIC})==TOPIC
    for q in (f"Berdasarkan {FILE}, jelaskan tanggung jawab petugas Bawaslu sebelum, selama dan setelah pemilu.",
              f"Berdasarkan {FILE}, terangkan tanggungjawab pegawai Bawaslu sebelum, semasa dan selepas pilihan raya."):
        assert chat.pdf_public_query(q,META)==o.ELECTION_DUTIES_TOPIC_ID
    for tail in (" Use only the document."," No WWW."," including confidential case details."," case number 123456"," Compare Other.pdf"):
        assert chat.pdf_public_query(QUESTION+tail,META) is None
    assert chat.pdf_public_query(QUESTION,META,{"question":"Use only the document.","web_enrichment_blocked":True}) is None
    assert chat.pdf_public_query(f"Based on {FILE}, explain the duties of BAWASLU officers during voting and vote counting.",META)==chat.VOTING_TOPIC_EN


def _row(id_,group,text):
    return {"id":id_,"group":group,"title":"Synthetic "+id_,"excerpt":text,"url":"https://example.invalid/"+id_}


def _finding(row):
    return {"group":row["group"],"text":row["excerpt"],"evidence":[{"id":row["id"],"quote":row["excerpt"]}]}


WEB_PRE="Public guidance describes election campaign supervision and voter list checks."
WEB_DURING="Public guidance describes voting and vote counting procedures at polling stations."
WEB_POST="Public guidance describes supervision of recapitulation and determination of results."
WEB_ENFORCE="Public guidance describes handling alleged election violations and election disputes."
WEB_OFFTOPIC="The Bawaslu public-service standard provides information requests and a response deadline of 10 working days."


def test_1990_relevance_and_bounded_public_recovery_preserves_real_source_ids():
    events=[]
    def public(query,*args):
        events.append(query)
        assert FILE not in query and "KD-PRIVATE-ONLY" not in query and chat.safe_for_public(query)
        if query==TOPIC:return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[_row("bad","WEB",WEB_OFFTOPIC),_row("pre","WEB",WEB_PRE)]}
        by_query={o.election_stage_public_query(TOPIC,i):_row(key,"WEB",text) for i,(key,text) in enumerate((("pre",WEB_PRE),("during",WEB_DURING),("post",WEB_POST),("enforce",WEB_ENFORCE)))}
        return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[by_query[query]]}
    def public_section(query,group,rows,*args):
        assert group=="WEB" and all(s["group"]=="WEB" for s in rows)
        return [_finding(s) for s in rows],True
    with patch.object(o,"supplementary_evidence",public),patch.object(o,"mixed_section",public_section):
        status,rows,findings,covered,_=o.supplementary_findings(TOPIC,lambda *a:None,("key","model","base"))
    assert set(events)=={TOPIC,*(o.election_stage_public_query(TOPIC,i) for i in (1,2,3))} and status=="READ_SOURCES_AVAILABLE" and covered
    assert len(findings)==4 and not any("information requests" in f["text"] for f in findings)
    assert o.election_stage_coverage(findings)=={0,1,2,3}
    byid={s["id"]:s for s in rows}
    assert len(byid)==len(rows)
    assert all(e["quote"] in byid[e["id"]]["excerpt"] for f in findings for e in f["evidence"])
    assert WEB_OFFTOPIC not in [s["excerpt"] for s in rows]


def test_1990_recovery_failure_retains_verified_public_and_fails_partial():
    def public(query,*args):
        if query==TOPIC:return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[_row("pre","WEB",WEB_PRE)]}
        raise ValueError("temporary synthetic search failure")
    with patch.object(o,"supplementary_evidence",public),patch.object(o,"mixed_section",lambda query,group,rows,*a:([_finding(s) for s in rows],True)),patch.object(o,"election_registry_source",lambda stage:None):
        _,_,findings,covered,_=o.supplementary_findings(TOPIC,lambda *a:None,("key","model","base"))
    assert len(findings)==1 and not covered and findings[0]["text"]==WEB_PRE


def test_1990_fallback_integrates_each_stage_and_bolds_existing_words():
    source_rows=[_row("D1","DOCUMENTS","Before the Election—supervising preparations. Officers monitor voter registration and campaigns."),
           _row("D2","DOCUMENTS","During the Election—monitoring voting and vote counting at polling stations."),
           _row("D3","DOCUMENTS","After voting—supervising recapitulation and determination of results."),
           _row("D4","DOCUMENTS","Officers handle alleged violations and election disputes."),
           _row("W1","WEB",WEB_PRE),_row("W2","WEB",WEB_DURING),_row("W3","WEB",WEB_POST),_row("W4","WEB",WEB_ENFORCE)]
    findings=[_finding(s) for s in source_rows]
    result={"automatic_enrichment":True,"election_duties_enrichment":True,"sources":source_rows,"findings":findings,"status":"COMPLETE","limitations":[]}
    shown=o.present_document_answer(result,QUESTION,lambda *a:None,("key","model","base"))["presentation_findings"]
    assert o.has_document_evidence(shown[0])
    for i in range(1,5):
        d=next(f for f in shown if f["evidence"][0]["id"]=="D"+str(i))
        w=next(f for f in shown if f["evidence"][0]["id"]=="W"+str(i))
        assert d["paragraph"]==w["paragraph"]
        assert "**" in d["text"]
        assert len(d["evidence"])==len(w["evidence"])==1
    assert o.preserves_election_web_stages(findings,shown)
    assert not o.preserves_election_web_stages(findings,[f for f in shown if f["evidence"][0]["id"]!="W3"])


def test_1990_raw_evidence_removed_from_prose_only_not_the_evidence_field():
    text=("During the Election—handling alleged violations. Officers distinguish the type of problem before taking action. (Articles 93 and 95)\n\n"
          "“BAWASLU receives and follows up on reports of alleged violations.”\n"
          "D9: “Educational summary, not an official regulatory text.”")
    cleaned=o._presentation_prose(text,QUESTION)
    assert "D9:" not in cleaned and "“BAWASLU" not in cleaned
    assert "Educational summary, not an official regulatory text" in cleaned
    assert "(Articles 93 and 95)" in cleaned
    assert "distinguish the type" in cleaned
    assert "“BAWASLU" in o._presentation_prose(text,"Quote the exact wording in the document.")
    assert "Educational summary" in o._presentation_prose('D9: “Educational summary, not an official regulatory text.”',QUESTION)


def test_1990_rejects_ppid_even_when_it_mentions_election():
    for topic in (TOPIC,next(english for _,english,_ in chat.AUTO_TOPICS if english.startswith("Indonesian public election supervision report intake"))):
        bad=_finding(_row("W1","WEB",WEB_OFFTOPIC+" Election information requests have a three-day deadline."))
        assert o.relevant_supplementary_findings(topic,[bad])==[]


def test_1990_docx_pipeline_preserves_all_verified_stages_through_fallback():
    from contextlib import ExitStack
    from types import SimpleNamespace
    import app.access as access
    from app.dania.knowledge import governance
    vid="11111111-1111-4111-8111-111111111111"
    doc_texts=["Before the Election—monitoring campaign and voter registration.", "During the Election—monitoring voting and vote counting.",
               "After voting—supervising recapitulation and determination of results.", "Handling alleged election violations and election disputes."]
    docs=[{"version_id":vid,"document_id":vid,"chunk_id":str(i),"title":"Synthetic election supervision reference","filename":FILE,
           "issuer":"Synthetic issuer","document_number":"","version_label":"v1","effective_date":None,"expires_on":None,
           "locator_kind":"SECTION","section_label":"Section "+str(i),"review_status":"APPROVED","authority_rank":1,
           "scope":"NATIONAL","file_format":"DOCX","pages":1,"readable_pages":1,"text_content":t}
          for i,t in enumerate(doc_texts,1)]
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    events=[]
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        events.append("authorization" if verify_only else "DOCX")
        return [] if verify_only else docs
    def public(topic,*a):
        assert "DOCX" in events and FILE not in topic
        events.append("WWW")
        return {"status":"READ_SOURCES_AVAILABLE","warnings":[],"sources":[_row(str(i),"WEB",t) for i,t in enumerate((WEB_PRE,WEB_DURING,WEB_POST,WEB_ENFORCE,WEB_OFFTOPIC),1)]}
    def model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            assert all(s["group"]=="DOCUMENTS" for s in packet["sources"])
            return {"findings":[_finding(s) for s in packet["sources"]],"limitations":[]}
        if name=="dania_mixed_section_answer":
            assert all(p["source_id"].startswith("W") for p in packet["passages"]) and FILE not in packet["question"]
            return {"findings":[{"text":p["text"],"passage_ids":[p["id"]]} for p in packet["passages"]]}
        if name=="dania_mixed_section_review":
            return {"reviews":[{"id":f["id"],"supported":True} for f in packet["candidates"]],"complete":True}
        if name=="dania_combined_dania_unified_answer":
            assert WEB_OFFTOPIC not in [s["excerpt"] for s in packet["sources"]]
            # Simulate a combined rewrite that drops three public stages; the
            # server must retain the original verified findings instead.
            doc_rows=[s for s in packet["sources"] if s["group"]=="DOCUMENTS"]
            pub=next(s for s in packet["sources"] if s["group"]=="WEB")
            return {"findings":[_finding(s) for s in doc_rows]+[_finding(pub)],"limitations":[]}
        if name in ("dania_unified_review","dania_combined_dania_unified_review"):return {"supported":True,"reason":"synthetic fixture"}
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_answer_presentation":return None
        raise AssertionError(name)
    with ExitStack() as stack:
        for target,key,value in ((governance,"retrieve",retrieve),(access,"profile",lambda *a:grant),
                                 (o,"processing_allowed",lambda:True),(o,"_credentials",lambda **kw:("k","m","b")),(o,"supplementary_evidence",public)):
            stack.enter_context(patch.object(target,key,value))
        result=o.answer(SimpleNamespace(rollback=lambda:None,expire_all=lambda:None),SimpleNamespace(id=1),grant,
            {"question":QUESTION,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
            {},lambda db:None,call=model,automatic_query=chat.pdf_public_query(QUESTION,META))
    assert events.count("DOCX")==1 and events.count("WWW")==1
    assert result["selected_sources"]==["DOCUMENTS","WEB"]
    assert result["status"]=="COMPLETE"
    assert o.election_web_stage_evidence(result["presentation_findings"]).keys()=={0,1,2,3}
    assert not result["public_stage_gap"]
    assert not any(WEB_OFFTOPIC in f["text"] for f in result["presentation_findings"])
    assert all("**" in f["text"] for f in result["presentation_findings"] if f["group"]=="DOCUMENTS")
