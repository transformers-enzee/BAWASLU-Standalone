"""Dev3 203.1: Web Only publisher routing and claim verification.

Offline synthetic evidence only. No WWW network calls, KD records, or AI5 edits.
"""
from app.dania import web, claim_evidence as guard
from app.dania import adaptive_www as adaptive
from app.dania.knowledge import chat as kd_chat

GLOBAL="What are the main challenges facing election management bodies around the world?"
BAWASLU="How does Bawaslu detect, prevent and handle election violations on social media in Indonesia?"
CFG={"question":GLOBAL,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
     "response_language":"English"}
EVIDENCE={"id":"WEB-1","type":"PUBLIC_OFFICIAL","read_status":"READ",
          "reason":"Source content retrieved and parsed",
          "url":"https://www.idea.int/publications/catalogue/electoral-management-design-revised-edition",
          "title":"Election management study",
          "excerpt":("Election management bodies face limited funding and "
                     "independence challenges during election administration. "
                     "A table records 24000 registered voters in Region North. ")*5}

def reviewer(system,payload,schema,name,credentials):
    assert name=="dania_www_claim_source_review"
    assert payload["claims"][0]["cited_sources"][0]["id"]=="WEB-1"
    return {"checks":[{"index":0,"supported":True,"evidence":[
        {"source_id":"WEB-1",
         "quote":"Election management bodies face limited funding"}]}]}

def test_exact_original_questions_use_distinct_source_routes():
    with adaptive.context():
        assert web.web_only_source_policy(GLOBAL)["kind"]=="WORLDWIDE"
        assert not web.bawaslu_official_question(GLOBAL)
        assert web.general_www_sources_allowed(GLOBAL)
        assert web.web_only_source_policy(BAWASLU)["kind"]=="BAWASLU"
        assert web.bawaslu_official_question(BAWASLU)

def test_no_country_default_vs_malaysia_and_global():
    with adaptive.context():
        q="What are effective election supervision methods?"
        assert web.web_only_source_policy(q)["kind"]=="DEFAULT_BAWASLU"
        assert web.bawaslu_official_question(q)
        assert web.general_www_sources_allowed(q)
        assert web.web_only_source_policy("Explain Malaysian election laws")["kind"]=="MALAYSIA"
        assert web.general_www_sources_allowed("Explain Malaysian election laws")
        assert web.web_only_source_policy("What causes global inflation?")["kind"]=="WORLDWIDE"
        assert web.web_only_source_policy("Explain Indonesia's voting laws")["kind"]=="INDONESIA"

def test_explicit_bawaslu_country_comparison_includes_both_jurisdictions():
    q="Compare Bawaslu election monitoring with Malaysia's election authority."
    with adaptive.context():
        scope=web.web_only_source_policy(q)
        assert scope["kind"]=="BAWASLU_COMPARISON"
        assert scope["bawaslu_first"] and scope["international"]
        assert web.bawaslu_official_question(q)

def test_default_bawaslu_does_not_promote_irrelevant_official_publication():
    mandate={"url":"https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban",
             "title":"BAWASLU duties",
             "read_status":"READ",
             "excerpt":"Bawaslu melakukan pengawasan pemilu dan mengawasi tahapan pemilihan."}
    with adaptive.context():
        assert not web.bawaslu_official_entry_points("How do plants photosynthesize?")
        assert not web.default_bawaslu_relevant("How do plants photosynthesize?",mandate)
        assert web.default_bawaslu_relevant("What is election supervision?",mandate)
        assert not web.default_bawaslu_relevant(
            "What is election supervision?",
            {**mandate,"url":"https://www.example.org/article",
             "excerpt":"A coastal flood management study discusses flood barriers."})

def test_document_reference_context_still_routes_to_pdf_first():
    assert kd_chat.explicit_reference("Based on PERATURAN BAWASLU.pdf, list three rules.")
    assert kd_chat.related_followup("Explain the first requirement further.")
    assert web.web_only_source_policy("What is election supervision?")["kind"]=="LEGACY"

def test_reviewer_confirms_claim_against_actual_quoted_source():
    a={"body":"Election management bodies face limited funding. [[WEB-1]]",
       "source_ids":["WEB-1"],"table":{}}
    out,status,audit=guard.audit(a,CFG,[EVIDENCE],"COMPLETE",("key","model","base"),reviewer)
    assert audit["result"]=="PASSED" and status=="COMPLETE"
    assert out["body"]==a["body"]

def test_citation_id_valid_but_claim_unsupported_is_blocked():
    a={"body":"All election commissions abolished voting in 2025. [[WEB-1]]"}
    reject=lambda *args:{"checks":[{"index":0,"supported":False,"evidence":[]}]}
    out,status,audit=guard.audit(a,CFG,[EVIDENCE],"COMPLETE",("key","m","base"),reject)
    assert status=="PARTIAL"
    assert audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "abolished" not in out["body"]
    assert not out["source_ids"]

def test_fake_citation_and_unread_page_not_accepted():
    a={"body":"Election institutions face funding limitations. [[WEB-FAKE]]"}
    for rows in ([EVIDENCE],[{**EVIDENCE,"read_status":"INACCESSIBLE"}]):
        out,status,audit=guard.audit(a,CFG,rows,"COMPLETE",("key","m","base"),reviewer)
        assert status=="PARTIAL"
        assert not out.get("source_ids")
        assert audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"

def test_number_cannot_be_invented_even_with_real_citation():
    a={"body":"The study recorded 999999 voters. [[WEB-1]]"}
    out,status,audit=guard.audit(a,CFG,[EVIDENCE],"COMPLETE",("key","m","base"),reviewer)
    assert audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"
    assert "999999" not in out["body"]

def test_table_numeric_values_and_charts_fail_closed():
    a={"body":"Election management bodies face limited funding. [[WEB-1]]",
       "source_ids":["WEB-1"],
       "table":{"title":"Voters","columns":["Region","Voters"],
                "rows":[["South","999999 [[WEB-1]]"]]},
       "charts":[{"type":"bar","points":[{"label":"South","value":999999}]}]}
    out,status,audit=guard.audit(a,CFG,[EVIDENCE],"COMPLETE",("key","m","base"),reviewer)
    assert status=="PARTIAL"
    assert audit["result"]=="REJECTED_UNSUPPORTED_NUMERICAL_TABLE"
    assert not out["table"]["rows"] and not out["charts"]

def test_when_reviewer_unavailable_public_claim_is_not_released():
    a={"body":"Election management bodies face limited funding. [[WEB-1]]"}
    out,status,audit=guard.audit(a,CFG,[EVIDENCE],"COMPLETE",("key","m","base"),
                                 lambda *x:None)
    assert status=="PARTIAL" and audit["result"]=="BLOCKED_UNVERIFIED_CLAIMS"

def test_other_source_modes_unchanged():
    answer={"body":"Existing KD and SmartRadar answer."}
    for mode in ("WEB_SMARTRADAR","SMARTRADAR_ONLY","DOCUMENTS_ONLY"):
        out,status,audit=guard.audit(answer,{**CFG,"source_mode":mode},[],"COMPLETE",("", "", ""))
        assert out is answer and status=="COMPLETE" and audit["result"]=="NOT_APPLICABLE"
