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
