"""Dev3 198.7: synthetic, offline answer-generation and presentation contracts.

The fixtures below are not official BAWASLU procedures or regulations.
Retrieval, permissions and source/citation schemas are deliberately unchanged.
"""
from unittest.mock import patch

from app.dania import engine
from app.dania.knowledge import orchestrator as o


def test_1987_shared_depth_guidance_reaches_both_answer_paths():
    for prompt in (engine.SYSTEM, o.ANSWER_SYSTEM, o.MIXED_PASSAGE_ANSWER_SYSTEM):
        assert engine.ANSWER_DEPTH_GUIDANCE in prompt
        for requirement in ("responsible role", "expected record or outcome",
                            "missing information", "consequences of incorrect handling",
                            "clearly labelled placeholders", "QA exercise", "amendments"):
            assert requirement in prompt
    assert "primary" in o.DOCUMENT_DEPTH_GUIDANCE or "lead with" in o.DOCUMENT_DEPTH_GUIDANCE
    assert "do not expand retrieval" in o.DOCUMENT_DEPTH_GUIDANCE
    assert "retaining a source ID alone is not preservation" in o.AUDIT_SYSTEM


def test_1987_output_budget_is_limited_to_answer_stages():
    requests=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):return {"status":"incomplete"}
    class Client:
        def __init__(self,*a,**kw):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def post(self,*a,**kw):
            requests.append(kw["json"])
            return Response()
    names=("dania_unified_answer","dania_combined_dania_unified_answer",
           "dania_mixed_section_answer","dania_answer_presentation",
           "dania_grounded_recovery_answer","dania_general_language_repair",
           "dania_knowledge_query_expansion","dania_unified_review",
           "dania_answer_presentation_review","dania_source_relationships",
           "dania_document_screening")
    with patch.object(o.httpx,"Client",Client):
        for name in names:
            assert o._call("system",{},o.AUDIT_SCHEMA,name,("k","m","https://example.com")) is None
    budgets={r["text"]["format"]["name"]:r["max_output_tokens"] for r in requests}
    assert all(budgets[n]>3500 for n in names[:6])
    assert all(budgets[n]==3500 for n in names[6:])
    assert all(r["store"] is False and r["text"]["format"]["strict"] for r in requests)


def _detail_fixture():
    topics=("incident time", "report number", "source location", "evidence description",
            "review status", "assigned officer", "target date", "outcome note")
    sources=[]; findings=[]; rows=[]
    for index,topic in enumerate(topics,1):
        for prefix,group,claim in (
            ("D","DOCUMENTS",f"The example checklist requires the officer to record the {topic}."),
            ("W","WEB",f"A sample public checklist can help the officer verify the {topic}.")):
            sid=prefix+str(index)
            sources.append({"id":sid,"group":group,"excerpt":claim})
            findings.append({"group":group,"text":claim,"evidence":[{"id":sid,"quote":claim}]})
            rows.append({"text":claim,"finding_ids":["F"+str(len(findings))],
                         "source_ids":[sid],"paragraph":index,"heading":""})
    rows[0]["text"]=rows[0]["text"].replace("incident time","**incident time**")
    return {"sources":sources,"findings":findings,"limitations":[],"status":"COMPLETE"},rows


def test_1987_long_document_led_presentation_preserves_claims_and_citations():
    result,rows=_detail_fixture();calls=[]
    def model(system,packet,schema,name,creds):
        calls.append(name)
        if name=="dania_answer_presentation":
            assert "up to 24" in system
            assert packet["language"]=="English"
            return {"paragraphs":rows}
        assert name=="dania_answer_presentation_review"
        assert "practical implications" in system
        assert len(packet["answer"])==16
        assert all(len(f["evidence"])==1 for f in packet["answer"])
        return {"supported":True,"reason":"synthetic fixture"}
    shown=o.present_document_answer(result,"Explain the checklist and why each step matters.",model,("k","m","b"))
    assert len(shown["presentation_findings"])==16
    assert shown["findings"]==result["findings"]
    assert [f["paragraph"] for f in shown["presentation_findings"]]==[n for n in range(1,9) for _ in range(2)]
    assert [f["evidence"][0]["id"] for f in shown["presentation_findings"]]==[r["source_ids"][0] for r in rows]
    assert "**incident time**" in shown["presentation_findings"][0]["text"]
    assert calls==["dania_answer_presentation","dania_answer_presentation_review"]


def test_1987_long_presentation_does_not_bypass_independent_review():
    result,rows=_detail_fixture()
    rows[-1]=dict(rows[-1],text="An officer must submit this within 24 hours.")
    def model(system,packet,schema,name,creds):
        if name=="dania_answer_presentation":return {"paragraphs":rows}
        return {"supported":False,"reason":"fabricated deadline"}
    shown=o.present_document_answer(result,"Explain the checklist.",model,("k","m","b"))
    assert not any("24 hours" in f["text"] for f in shown["presentation_findings"])
    assert shown["findings"]==result["findings"]
    assert o.has_document_evidence(shown["presentation_findings"][0])


def test_1987_fallback_keeps_multiple_strong_public_details_without_citation_laundering():
    records=(
        ("D1","DOCUMENTS","Record the incident time and location and preserve supporting evidence."),
        ("W1","WEB","A checklist can help verify the incident time and location."),
        ("W2","WEB","Preserving supporting evidence can help verify the incident location."),
        ("W3","WEB","A weather forecast describes rainfall tomorrow."),
    )
    findings=[{"group":group,"text":claim,"evidence":[{"id":sid,"quote":claim}]}
              for sid,group,claim in records]
    shown=o._presentation_fallback({"findings":findings},"Explain how to record incidents.")
    assert [f["evidence"][0]["id"] for f in shown]==["D1","W1","W2"]
    assert all(f["paragraph"]==1 and len(f["evidence"])==1 for f in shown)
    assert [f["text"] for f in shown]==[r[2] for r in records[:3]]


def test_1987_procedural_numbering_preserved_in_three_languages():
    for question in ("Explain the workflow.","Jelaskan prosedur verifikasi.","Terangkan langkah pengesahan."):
        assert o._presentation_prose("1. Record the incident.",question)=="1. Record the incident."
    assert o._presentation_prose("1. Record the incident.","What is the requirement?")=="Record the incident."
