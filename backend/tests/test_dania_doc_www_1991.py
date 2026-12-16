"""General document-first integration regressions; all evidence is synthetic."""
from unittest.mock import patch
from app.dania.knowledge import chat, orchestrator as o

DOC="Synthetic_Election_Supervision_SOP.pdf"
META=[{"filename":DOC,"title":"Synthetic election supervision SOP","document_number":"CONF-PRIVATE-ONLY"}]
Q=f"Based on {DOC}, explain risk classification. Then use WWW to explain these requirements in practice. Do not separate PDF and WWW."
CREDS=("key","model","base")


def source(id_,text):
    return {"id":id_,"group":"DOCUMENTS" if id_.startswith("D") else "WEB",
            "title":"Synthetic "+id_,"excerpt":text,"url":"https://example.invalid/"+id_}


def finding(s,p=None):
    f={"group":s["group"],"text":s["excerpt"],"evidence":[{"id":s["id"],"quote":s["excerpt"]}]}
    if p is not None:f["paragraph"]=p
    return f


def example():
    sources=[source("D1","Officers classify safety risks into High, Medium and Low categories."),
             source("D2","Officers check the completeness of evidence and document missing attachments."),
             source("W1","Public guidance describes safety risk classification using severity and likelihood."),
             source("W2","Public guidance describes completeness of evidence checks and missing attachments."),
             source("W3","The public information service handles information requests and website accessibility.")]
    return {"status":"COMPLETE","automatic_enrichment":True,"findings":[finding(s) for s in sources],"sources":sources,"limitations":[]}


def test_1991_explicit_support_routes_to_authorized_document_plus_public_topic():
    assert chat.integrated_support_intent(Q)
    topic=chat.pdf_public_query(Q,META)
    assert topic and topic in chat.PUBLIC_TOPICS and chat.safe_for_public(topic)
    assert chat.integrated_support_intent(f"Based on {DOC}, explain risk classification. Then use WWW to find applicable regulations.")
    assert chat.pdf_public_query(f"Based on {DOC}, explain risk classification. Then use WWW to find applicable regulations.",META) in chat.PUBLIC_TOPICS
    assert DOC not in topic and "CONF-PRIVATE-ONLY" not in topic
    assert chat.pdf_public_query(Q+" Use only the document.",META) is None
    assert chat.pdf_public_query(Q+" Include confidential case details.",META) is None
    assert not chat.integrated_support_intent(f"Based on {DOC}, explain risk classification. Then use WWW to explain what this document says.")


def test_1991_followup_support_uses_same_safe_topic_and_honors_opt_out():
    prior={"question":Q,"web_topic":chat.pdf_public_query(Q,META)}
    assert chat.related_followup("Can you expand each point using official WWW sources?")
    assert chat.related_followup("Jelaskan setiap langkah menggunakan sumber resmi.")
    assert chat.related_followup("Terangkan langkah tersebut menggunakan sumber rasmi.")
    assert chat.pdf_public_query("Can you expand each point using official WWW sources?",META,prior)==prior["web_topic"]
    assert chat.pdf_public_query("Use WWW to explain these responsibilities in practice.",META,prior)==prior["web_topic"]
    assert chat.pdf_public_query("Expand each point using WWW.",META,dict(prior,web_enrichment_blocked=True)) is None


def test_1991_fallback_places_only_relevant_web_inside_document_topic():
    r=example()
    out=o.present_document_answer(r,"Explain risk classification and evidence completeness.",lambda *a:None,CREDS)
    rows=out["presentation_findings"]
    assert o.document_led_paragraphs(rows)
    assert {e["id"] for f in rows for e in f["evidence"]}=={"D1","D2","W1","W2"}
    assert o.supplementary_topics_preserved(rows,out["supplementary_topics"])
    byid={e["id"]:f for f in rows for e in f["evidence"]}
    assert byid["D1"]["paragraph"]==byid["W1"]["paragraph"]
    assert byid["D2"]["paragraph"]==byid["W2"]["paragraph"]
    assert byid["D1"]["paragraph"]!=byid["D2"]["paragraph"]
    assert all(len(f["evidence"])==1 for f in rows)
    assert all(e["quote"]==next(s["excerpt"] for s in r["sources"] if s["id"]==e["id"]) for f in rows for e in f["evidence"])


def test_1991_structural_rejection_of_detached_or_swapped_public_topics():
    r=example();d1,d2,w1,w2,bad=r["sources"]
    pairs=o._supplementary_topic_requirements(r,"Explain the risk classification and evidence checks.")
    assert len(pairs)==2
    detached=[finding(d1,1),finding(w1,1),finding(d2,2),finding(w2,2),finding(bad,3)]
    assert not o.document_led_paragraphs(detached)
    swapped=[finding(d1,1),finding(w2,1),finding(d2,2),finding(w1,2)]
    assert o.document_led_paragraphs(swapped)
    assert not o.supplementary_topics_preserved(swapped,pairs)
    missing=[finding(d1,1),finding(w1,1),finding(d2,2)]
    assert not o.supplementary_topics_preserved(missing,pairs)


def test_1991_presentation_rejects_orphan_paragraph_even_if_model_review_approves():
    result=example();calls=[]
    def model(system,packet,schema,name,credentials):
        calls.append(name)
        if name=="dania_answer_presentation":
            return {"paragraphs":[{"text":s["excerpt"],"finding_ids":["F"+str(i)],"source_ids":[s["id"]],"paragraph":p,"heading":""}
                    for i,(s,p) in enumerate(zip(result["sources"],[1,2,3,4,5]),1)]}
        if name=="dania_answer_presentation_review":return {"supported":True,"reason":"synthetic"}
        return None
    out=o.present_document_answer(result,"Explain risk classification and evidence checks.",model,CREDS)
    assert calls.count("dania_answer_presentation")==2
    assert "dania_answer_presentation_review" not in calls
    assert o.document_led_paragraphs(out["presentation_findings"])
    assert o.supplementary_topics_preserved(out["presentation_findings"],out["supplementary_topics"])
    assert not any("website accessibility" in f["text"] for f in out["presentation_findings"])


def test_1991_combined_synthesis_cannot_erase_a_verified_public_topic():
    r=example()
    merged={"findings":r["findings"][:3],"limitations":[]}
    with patch.object(o,"compare_verified_sources",lambda result,*a:result),patch.object(o,"synthesize",lambda *a,**k:(merged,"",False)):
        out=o.integrate_verified_sources(r,"Explain risk classification and evidence checks.",lambda *a:None,CREDS)
    assert out["findings"]==r["findings"]
    assert len(out["supplementary_topics"])==2


def test_1991_source_group_heading_is_not_an_answer_heading_and_language_gap_drops_orphan():
    assert o._presentation_prose("**WWW Findings**\nPublic guidance explains the check.","Explain the check.")=="Public guidance explains the check."
    assert o._presentation_prose("## Temuan Dokumen\nPetugas memeriksa bukti.","Jelaskan langkahnya.")=="Petugas memeriksa bukti."
    r=example();d1,d2,w1,w2,_=r["sources"]
    assert o._drop_orphan_public_rows([finding(w1,1),finding(d1,2),finding(w2,2)])==[finding(d1,2),finding(w2,2)]


def test_1991_accepts_coherent_document_led_rewrite_with_verified_legal_context():
    r=example()
    calls=[]
    rows=[
        {"text":"Officers classify safety risks into High, Medium and Low categories.","finding_ids":["F1"],"source_ids":["D1"],"paragraph":1,"heading":""},
        {"text":"Public guidance describes safety risk classification using severity and likelihood.","finding_ids":["F3"],"source_ids":["W1"],"paragraph":1,"heading":""},
        {"text":"Officers check the completeness of evidence and document missing attachments.","finding_ids":["F2"],"source_ids":["D2"],"paragraph":2,"heading":""},
        {"text":"Public guidance describes completeness of evidence checks and missing attachments.","finding_ids":["F4"],"source_ids":["W2"],"paragraph":2,"heading":""},
    ]
    def model(system,packet,schema,name,credentials):
        calls.append(name)
        if name=="dania_answer_presentation":return {"paragraphs":rows}
        if name=="dania_answer_presentation_review":
            assert packet["supplementary_document_mode"]
            assert len(packet["document_web_topics"])==2
            return {"supported":True,"reason":"Synthetic evidence supports the answer."}
        return None
    out=o.present_document_answer(r,"Explain the risk classification and evidence checks.",model,CREDS)
    assert calls==["dania_answer_presentation","dania_answer_presentation_review"]
    findings=out["presentation_findings"]
    assert [(f["paragraph"],f["evidence"][0]["id"]) for f in findings]==[(1,"D1"),(1,"W1"),(2,"D2"),(2,"W2")]
    assert o.document_led_paragraphs(findings)
    assert o.supplementary_topics_preserved(findings,out["supplementary_topics"])
