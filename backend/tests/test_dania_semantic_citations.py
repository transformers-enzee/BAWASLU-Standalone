"""Synthetic strict semantic citation QA; no OpenAI/network requests."""
from app.dania import citation_semantics as s
from app.dania import claim_evidence

PDF={"id":"FILE-QA-1","type":"ATTACHMENT_PDF","read_status":"READ",
     "basis":"OFFICER_UPLOADED_UNVERIFIED","section":"page 1",
     "title":"Synthetic training note page 1","duplicate_of":"",
     "excerpt":"The fictional training guidance recommends recording complaint date, "
        "alleged incident, source of supporting evidence, review officer, and "
        "unresolved questions. If evidence is incomplete, keep assessment pending "
        "and refer it for independent review. This is not official policy or law."}
WEB={"id":"WEB-QA-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
     "reason":"Source content retrieved and parsed","duplicate_of":"",
     "url":"https://www.bawaslu.go.id/example-qa","title":"Public oversight explanation",
     "excerpt":"Bawaslu menerima laporan dugaan pelanggaran Pemilu dan melakukan "
       "kajian awal terhadap pemenuhan syarat formal dan materiil. "
       "Petugas dapat meminta klarifikasi dan melengkapi informasi."}
OTHER={"id":"WEB-OTHER","type":"PUBLIC_REPORT","read_status":"READ",
       "reason":"Source content retrieved and parsed","duplicate_of":"",
       "url":"https://www.example.org/other","title":"Other published topic",
       "excerpt":"This unrelated publication describes climate monitoring and coastal "
         "temperature measurement across many different regions."}
CFG={"question":"Explain complaint handling using the PDF and public law",
     "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY","response_language":"English"}
CRED=("synthetic-only","test-model","https://example.invalid/v1")

def answer(txt):
    return {"body":txt,"source_ids":["WEB-QA-1","FILE-QA-1"],
            "title":"","draft":"","table":{"rows":[],"columns":[]}}

def reviewer_accept_matching(system,packet,schema,name,credentials):
    assert system==claim_evidence._SYSTEM
    assert schema==claim_evidence._SCHEMA
    assert name=="dania_www_claim_source_review"
    assert credentials==CRED
    out=[]
    for item in packet["claims"]:
        source=item["cited_sources"][0]
        is_pdf=source["id"]=="FILE-QA-1"
        is_web=source["id"]=="WEB-QA-1"
        txt=item["text"].lower()
        ok=(is_pdf and "fictional" in txt and "records" in txt
            or is_web and "bawaslu" in txt and "preliminary" in txt)
        quote=(PDF["excerpt"][:90] if is_pdf else WEB["excerpt"][:80])
        out.append({"index":item["index"],"supported":bool(ok),
                    "evidence":[{"source_id":source["id"],"quote":quote}] if ok else []})
    return {"checks":out}


def test_paraphrased_english_claim_can_cite_indonesian_official_page():
    body="Bawaslu screens incoming allegation reports by checking whether their preliminary formal and substantive information is complete."
    def reviewer(system,packet,schema,name,credentials):
        return {"checks":[{"index":item["index"],"supported":True,
            "evidence":[{"source_id":item["cited_sources"][0]["id"],
                         "quote":WEB["excerpt"][:80]}]}
            for item in packet["claims"] if item["cited_sources"][0]["id"]=="WEB-QA-1"]}
    fixed,trace=s.refine(answer(body),[WEB],CFG,CRED,reviewer=reviewer)
    assert fixed["body"]==body+" [[WEB-QA-1]]"
    assert trace["verified_attributions"]==1
    assert trace["attributions"][0]["source_id"]=="WEB-QA-1"
    assert trace["attributions"][0]["source_sha256"]


def test_pdf_and_web_claims_cannot_swap_source_types():
    body=("**Fictional PDF training recommendations:**\n"
          "- The fictional guide records the complaint date and review owner and keeps unresolved evidence questions open.\n"
          "**Official public legal context:**\n"
          "- Bawaslu conducts preliminary screening of incoming complaints to check the formal and substantive supporting information.\n")
    fixed,trace=s.refine(answer(body),[PDF,WEB],CFG,CRED,reviewer=reviewer_accept_matching)
    assert "[[FILE-QA-1]]" in fixed["body"]
    assert "[[WEB-QA-1]]" in fixed["body"]
    assert trace["verified_attributions"]==2
    assert len(set(x["source_id"] for x in trace["attributions"]))==2
    assert "Bawaslu conducts preliminary screening" in fixed["body"]


def test_irrelevant_quote_is_rejected_even_when_reviewer_claims_support():
    body="All officers must immediately imprison complainants before taking their statements."
    def false_review(system,packet,schema,name,credentials):
        return {"checks":[{"index":row["index"],"supported":True,
            "evidence":[{"source_id":row["cited_sources"][0]["id"],
                         "quote":"invented evidence not in any read excerpt"}]}
            for row in packet["claims"]]}
    fixed,trace=s.refine(answer(body),[PDF,WEB,OTHER],CFG,CRED,reviewer=false_review)
    assert fixed["body"]==body and trace["verified_attributions"]==0


def test_unread_missing_or_duplicate_sources_are_never_candidates():
    body="Bawaslu conducts preliminary screening of incoming complaints to check the formal and substantive supporting information."
    for source in [dict(WEB,read_status="SNIPPET_ONLY"),
                   dict(WEB,duplicate_of="WEB-REAL"),
                   dict(WEB,url="http://localhost/internal")]:
        fixed,trace=s.refine(answer(body),[source],CFG,CRED,
            reviewer=lambda *a: (_ for _ in ()).throw(AssertionError("review should not run")))
        assert fixed["body"]==body and trace["result"]=="NO_ELIGIBLE_READ_EVIDENCE"


def test_numeric_claim_requires_numbers_in_same_read_source():
    body="The official report counted 2144 confirmed complaints in 2025."
    def overconfident(system,packet,schema,name,credentials):
        return {"checks":[{"index":r["index"],"supported":True,
                 "evidence":[{"source_id":r["cited_sources"][0]["id"],
                              "quote":WEB["excerpt"][:80]}]} for r in packet["claims"]]}
    fixed,trace=s.refine(answer(body),[WEB],CFG,CRED,reviewer=overconfident)
    assert fixed["body"]==body and trace["verified_attributions"]==0


def test_reference_only_citations_not_pasted_into_earlier_claims():
    original=("Bawaslu conducts preliminary screening of incoming complaints to check formal and substantive information.\n\n"
          "**Sources:**\n- Public source [[WEB-QA-1]]")
    fixed,trace=s.refine(answer(original),[WEB],CFG,CRED,
       reviewer=lambda *a: {"checks":[]})
    assert fixed["body"]==original
    assert trace["verified_attributions"]==0


def test_source_provenance_excludes_quotation_or_uploaded_text():
    body="Bawaslu conducts preliminary screening of incoming complaints to check the formal and substantive supporting information."
    def review(system,packet,schema,name,credentials):
        return {"checks":[{"index":x["index"],"supported":True,
            "evidence":[{"source_id":"WEB-QA-1","quote":WEB["excerpt"][:80]}]}
            for x in packet["claims"]]}
    fixed,trace=s.refine(answer(body),[WEB],CFG,CRED,reviewer=review)
    assert trace["verified_attributions"]==1
    assert "excerpt" not in str(trace)
    assert "melakukan kajian awal" not in str(trace)
    assert trace["attributions"][0]["verification"]=="existing_strict_reviewer_exact_quote"


def test_saved_pdf_lineage_only_after_identical_section_is_reattached():
    from app.dania import state
    import hashlib
    text=PDF["excerpt"]
    digest=hashlib.sha256(text.encode()).hexdigest()
    old={**PDF,"id":"FILE-OLD","title":"Training-Report.pdf · page 1",
         "section_sha256":digest,"file_sha256":"f"*64}
    current={**old,"id":"FILE-NEW","excerpt":text,
             "section_sha256":digest,"file_sha256":"f"*64}
    previous={"question":"Describe the synthetic note",
       "answer":{"body":"The training note is not law. [[FILE-OLD]]"},
       "source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
       "used_attachment":True,"used_saved":False,"used_public":False,
       "restored_from_saved":True,"sources":[{k:v for k,v in old.items() if k!="excerpt"}]}
    assert not state.history_context([previous],"WEB_ONLY",set(),[])
    assert state.latest_relevant([previous],"WEB_ONLY",set(),[]) is None
    ctx=state.history_context([previous],"WEB_ONLY",{"FILE-NEW"},[current])
    assert len(ctx)==1
    assert "[[FILE-NEW]]" in ctx[0]["answer"]
    assert "FILE-NEW" in ctx[0]["source_ids"]
    assert state.latest_relevant([previous],"WEB_ONLY",{"FILE-NEW"},[current]) is previous
    changed={**current,"section_sha256":"0"*64}
    assert not state.history_context([previous],"WEB_ONLY",{"FILE-NEW"},[changed])
    assert state.latest_relevant([previous],"WEB_ONLY",{"FILE-NEW"},[changed]) is None


def test_saved_document_retains_only_provenance_fingerprints_not_raw_pdf():
    from app.dania import persistence
    turn={"turn_id":"a"*32,"question":"Synthetic uploaded report",
          "answer":{"body":"Document finding [[FILE-OLD]]"},
          "sources":[{"id":"FILE-OLD","type":"ATTACHMENT_PDF",
                     "title":"Training-Report.pdf · page 1",
                     "section_sha256":"c"*64,"file_sha256":"f"*64,
                     "excerpt":"Sensitive synthetic document section."},
                    {**WEB,"excerpt":"Public independently read page content."}],
          "used_attachment":True}
    retained=persistence._durable_turn(turn,"c"*8+"-1111-4111-8111-"+"c"*12)
    assert "excerpt" not in retained["sources"][0]
    assert retained["sources"][0]["section_sha256"]=="c"*64
    assert retained["sources"][0]["file_sha256"]=="f"*64
    assert retained["sources"][1]["excerpt"]=="Public independently read page content."
    assert "Sensitive synthetic document section." not in str(retained)


def test_reattached_pdf_provenance_takes_priority_over_twelve_public_sources():
    from app.dania import state
    old={**PDF,"id":"FILE-OLD","title":"QA.pdf - page 1",
         "section_sha256":"d"*64}
    new={**old,"id":"FILE-NEW","excerpt":PDF["excerpt"]}
    public=[{"id":f"WEB-{i}","type":"PUBLIC_OFFICIAL","read_status":"READ",
             "excerpt":"A source passage from the current authorized conversation."}
            for i in range(20)]
    history={"question":"Refer to the PDF and public documents",
             "mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
             "answer":{"body":"Training note [[FILE-OLD]]"},
             "sources":[*public,{k:v for k,v in old.items() if k!="excerpt"}],
             "used_attachment":True,"used_public":True,"used_saved":False,
             "restored_from_saved":True}
    rows=state.history_context([history],"WEB_ONLY",{"FILE-NEW"},[new])
    assert rows and rows[-1]["source_ids"][0]=="FILE-NEW"
    assert len(rows[-1]["source_ids"])<=12
    assert "[[FILE-NEW]]" in rows[-1]["answer"]


def test_bounded_semantic_review_tries_late_claims_not_only_early_paragraphs():
    # 15 long claims with the same three relevant sources would previously
    # exhaust the 24 candidates after the eighth sentence.
    passages=[{**WEB,"id":f"WEB-RANK-{i}",
               "url":f"https://www.bawaslu.go.id/qa-source-{i}",
               "excerpt":WEB["excerpt"]+" This complaint review passage addresses "
               "evidence intake and verification in election supervision."}
              for i in range(3)]
    rows=[]
    for n in range(15):
        rows.append("Bawaslu preliminary review carefully checks complaint "
                    f"evidence for case Alpha{n} and whether substantive "
                    "information is sufficiently documented.")
    body="\n".join(rows)
    inspected=[]
    batch_sizes=[]
    def capture(system,packet,schema,name,credentials):
        batch_sizes.append(len(packet["claims"]))
        inspected.extend(x["text"] for x in packet["claims"])
        return {"checks":[]}
    output,trace=s.refine(answer(body),passages,CFG,CRED,reviewer=capture)
    assert output["body"]==body
    assert trace["candidates_tested"]<=16
    assert trace["review_batches_requested"]==1
    assert len(batch_sizes)==1 and max(batch_sizes)<=8
    assert any("Alpha14" in x for x in inspected),(
        "The final paragraphs must get an independent source check")
    assert trace["verified_attributions"]==0


def test_attachment_followup_reuses_previously_read_public_pages_without_new_search():
    from app.dania import api
    question=("For the same uploaded document and the previously cited "
              "BAWASLU public sources, explain how officers should handle "
              "incomplete evidence while distinguishing training guidance "
              "from official rules.")
    cfg={**CFG,"question":question,"recent":False,"reference_turn_id":None}
    old={"source_mode":"WEB_ONLY","mode":"GENERAL_RESEARCH",
         "used_saved":False,"used_attachment":True,"used_public":True,
         "sources":[PDF,WEB]}
    # Reuse is permitted only because the document is still active and the
    # cited public page is independently READ with an accessible URL.
    assert api.NEW_EXTERNAL.search(question)
    assert api._CITED_EXISTING_PUBLIC.search(question)
    assert api.needs_tools(cfg,old,[PDF]) is False
    assert api.adaptive_www.applies(cfg,[PDF],False) is False
    requested=dict(cfg,question="Find new official public sources about the same uploaded document.")
    assert api.needs_tools(requested,old,[PDF]) is True
    freshness=dict(cfg,question=question+" Search the web for new information.")
    assert api.needs_tools(freshness,old,[PDF]) is True
    unverifiable=dict(old,sources=[PDF,dict(WEB,read_status="SNIPPET_ONLY")])
    assert api.needs_tools(cfg,unverifiable,[PDF]) is True
    no_prior=dict(cfg,question="Based on uploaded PDF and official public BAWASLU sources, explain complaint handling.")
    assert api.needs_tools(no_prior,None,[PDF]) is True


def test_final_citation_verification_precedes_official_fallback_gate():
    """Preserve the Build 199.9 answer before applying a sourced-depth gate."""
    import inspect
    from app.dania import api
    code=inspect.getsource(api._general_chat)
    assert code.index("citation_consistency.refine(") < code.index(
        "adaptive_www.finalize(")
    assert code.index("citation_semantics.refine(") < code.index(
        "adaptive_www.official_answer_gate(")
    assert code.index("adaptive_www.official_answer_gate(") < code.index(
        "claim_evidence.audit(")
