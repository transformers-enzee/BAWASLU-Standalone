"""Focused, offline answer-depth and research-breadth regressions for DANIA.

Only synthetic source passages and mocked model calls are used.
"""
from app.dania import adaptive_www, engine, explanation_quality, web

QUESTION=(
    "Explain how a public institution reviews reported incidents, which roles "
    "coordinate each process and why the outcomes and limitations matter to "
    "residents. Distinguish evidence from preliminary assessment."
)
CFG={"question":QUESTION,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
     "response_language":"English","today":"2026-12-22","recent":False}
SOURCES=[
    {"id":"WEB-A","type":"PUBLIC_OFFICIAL","read_status":"READ",
     "url":"https://authority-a.example/public-process",
     "excerpt":("This institution records incoming reports, gathers supporting "
                "documentation and distinguishes preliminary review from final "
                "determination. Decisions remain subject to defined procedures. ")*8},
    {"id":"WEB-B","type":"PUBLIC_OFFICIAL","read_status":"READ",
     "url":"https://authority-b.example/coordination",
     "excerpt":("The separate review office has documented responsibility for "
                "assessing evidence and coordinating referrals when a case "
                "falls outside its authority. The process protects accountability. ")*8},
    {"id":"WEB-C","type":"PUBLIC_REPORT","read_status":"READ",
     "url":"https://research-c.example/limits",
     "excerpt":("A public analysis identifies why incomplete evidence, unclear "
                "responsibility and premature conclusions create practical "
                "risks for residents and require explicit qualification. ")*8},
]
SHORT={"body":"Public institutions review reports and coordinate responsibility. [[WEB-A]]",
       "draft":"","table":{},"source_ids":["WEB-A"],"charts":[]}


def test_explicit_explanatory_facets_are_research_dimensions(monkeypatch):
    assert len(explanation_quality.dimensions(QUESTION))==3
    monkeypatch.setattr(web,"_provider_json",lambda *args,**kwargs:{
        "dimensions":[{"name":"Generic institutional overview",
                       "query":"public institution overview"}]})
    with adaptive_www.context():
        dims=web.plan_dimensions(QUESTION,"test-key","test-model","https://api.invalid")
    assert [d["name"] for d in dims[:3]]==[
        "Process and decision points","Roles and coordination",
        "Reasons implications and limits"]
    assert dims[-1]["name"]=="Generic institutional overview"
    assert len(dims)<=web.MAX_DIMENSIONS


def test_source_priority_spreads_across_publishers_when_possible():
    a="https://first.example/articles/"
    buckets=[("research",[{"url":a+str(i),"title":"Source "+str(i)}
                          for i in range(5)]+
                         [{"url":"https://second.example/evidence",
                           "title":"Distinct publisher"}])]
    initial=web._select_candidates(buckets,set(),3)
    balanced=web._select_candidates(buckets,set(),3,prefer_publishers=True)
    assert [x["url"] for x in initial]==[a+"0",a+"1",a+"2"]
    assert [x["url"] for x in balanced]==[
        a+"0","https://second.example/evidence",a+"1"]


def test_depth_retries_only_when_evidence_and_requested_aspects_exist():
    assert explanation_quality.depth_issues(SHORT,CFG,SOURCES)
    assert not explanation_quality.depth_issues(
        SHORT,{**CFG,"question":"Briefly explain the process and roles."},SOURCES)
    assert not explanation_quality.depth_issues(SHORT,CFG,SOURCES[:1])
    assert not explanation_quality.depth_issues(
        SHORT,{**CFG,"source_mode":"WEB_SMARTRADAR"},SOURCES)
    assert not explanation_quality.depth_issues(
        SHORT,CFG,[{**s,"read_status":"SNIPPET_ONLY"} for s in SOURCES])
    lengthy={**SHORT,"body":("Records are reviewed through a documented process. "
                             "Relevant evidence must remain distinguished from "
                             "an unverified allegation and each role is assigned "
                             "within an institutional limit. ")*11+" [[WEB-A]]"}
    assert not explanation_quality.depth_issues(lengthy,CFG,SOURCES)


def test_existing_model_revision_develops_evidence_based_answer(monkeypatch):
    revised={**SHORT,"body":(
        "Reports are recorded and reviewed with supporting material. [[WEB-A]]\n\n"
        +("The documented review office considers what information was "
          "actually available and coordinates action within its own "
          "responsibility; this matters because uncertain allegations "
          "must never be represented as established outcomes. [[WEB-B]] "
          "The public analysis explains why qualification remains important "
          "when evidence or responsibility is incomplete. [[WEB-C]] ")*5)}
    observed=[]
    monkeypatch.setattr(engine.budget,"request_remaining",lambda *a:40)
    def model_call(*args):
        observed.append(args)
        return revised,"COMPLETE"
    monkeypatch.setattr(engine.budget,"model_call",model_call)
    out,status,issues=engine.ensure_general_answer_quality(
        SHORT,"COMPLETE",CFG,[],SOURCES,"READ_SOURCES_AVAILABLE",{},
        "test-key","test-model","https://api.invalid")
    assert observed and not issues and status=="COMPLETE"
    assert out["body"]==revised["body"]


def test_time_limited_depth_retry_keeps_original_not_fallback(monkeypatch):
    monkeypatch.setattr(engine.budget,"request_remaining",lambda *a:0)
    out,status,issues=engine.ensure_general_answer_quality(
        SHORT,"COMPLETE",CFG,[],SOURCES,"READ_SOURCES_AVAILABLE",{},
        "test-key","test-model","https://api.invalid")
    assert out==SHORT and status=="COMPLETE" and issues


def test_recovery_does_not_replace_explanation_with_article_list(monkeypatch):
    # Compare raises the depth requirement; the source fallback must still
    # preserve the substantive answer, not swap it for short article blurbs.
    cfg={**CFG,"question":"Compare how processes, roles and impacts work in this institution.",
         "_dania_bawaslu_web_required":False}
    detailed={**SHORT,"body":(
        "A review first records the allegation and preserves evidence. [[WEB-A]] "
        +"Different offices can coordinate documented responsibilities while "
        +"retaining their independent assessment. [[WEB-B]] "
        +"Practical limitations should be explained rather than converting "
        +"incomplete evidence into a final finding. [[WEB-C]] ")*3,
        "source_ids":["WEB-A","WEB-B","WEB-C"]}
    findings=[{"source_id":"WEB-A","finding":"One report was recorded.",
               "quote":"This institution records incoming reports","date":""}]
    result={"findings":findings,"sections":[],"overview":"",
            "conclusion":""}
    monkeypatch.setattr(adaptive_www.quality,"research",lambda *a,**k:result)
    monkeypatch.setattr(adaptive_www.quality,"format_answer",
                        lambda *a:("One article summarizes reports. [[WEB-A]]",["WEB-A"]))
    output,status,trace=adaptive_www.finalize(
        detailed,cfg,{"status":"READ_SOURCES_AVAILABLE"},SOURCES,
        "COMPLETE",("key","model","base"))
    assert output["body"]==detailed["body"]
    assert status=="COMPLETE"
    assert trace is None


def test_comparison_question_receives_depth_review_without_inventing_procedure():
    q=("Explain the difference between a reported election violation "
       "and a verified finding in BAWASLU oversight. Cite relevant "
       "independently readable official pages.")
    cfg={**CFG,"question":q}
    assert explanation_quality.depth_issues(SHORT,cfg,SOURCES)
    assert not explanation_quality.depth_issues(
        SHORT,{**cfg,"question":"What is the name of the institution?"},SOURCES)


def test_read_evidence_navigation_is_aspect_scoped_and_not_citation_proof():
    packet=[
        {"id":"WEB-A","eligible":True,"type":"PUBLIC_OFFICIAL",
         "excerpt":"The documented process has several distinct steps.",
         "search_dimensions":["Process and decision points"]},
        {"id":"WEB-B","eligible":True,"type":"PUBLIC_OFFICIAL",
         "excerpt":"Roles and referrals are documented independently.",
         "search_dimensions":["Roles and coordination"]},
        {"id":"WEB-UNREAD","eligible":False,"type":"PUBLIC_OFFICIAL",
         "excerpt":"A search provider snippet only.",
         "search_dimensions":["Reasons implications and limits"]},
        {"id":"FILE-PRIVATE","eligible":True,"type":"ATTACHMENT_PDF",
         "excerpt":"A private document passage.",
         "search_dimensions":["Reasons implications and limits"]},
    ]
    mapping=explanation_quality.source_navigation(CFG,packet)
    assert [r["requested_aspect"] for r in mapping]==[
        "Process and decision points","Roles and coordination",
        "Reasons implications and limits"]
    assert [r["candidate_read_source_ids"] for r in mapping]==[
        ["WEB-A"],["WEB-B"],[]]
    assert all("verify actual passage" in r["meaning"] for r in mapping)
    assert explanation_quality.source_navigation(
        {**CFG,"source_mode":"WEB_SMARTRADAR"},packet)==[]


def test_long_article_digests_trigger_synthesis_even_when_word_count_is_high():
    article_style=(
        "**Source 1: First publication**\n\n"+
        ("The first publication notes that reports can be recorded and "
         "supported with documents. [[WEB-A]] ")*12+
        "\n\n**Article 2: Second publication**\n\n"+
        ("The second publication describes coordination and possible "
         "referrals to another office. [[WEB-B]] ")*12)
    raw={**SHORT,"body":article_style,"source_ids":["WEB-A","WEB-B"]}
    assert len(article_style.split())>130
    assert explanation_quality.narrative_issues(raw,CFG,SOURCES)
    assert not explanation_quality.depth_issues(raw,CFG,SOURCES)
    rewritten={**raw,"body":article_style+"\n\n"
        "The distinction matters because the documents describe separate "
        "roles. In practice the report is an allegation and the review "
        "process is not itself an established finding. [[WEB-A]] [[WEB-B]]"}
    assert explanation_quality.narrative_issues(rewritten,CFG,SOURCES)==[]
    assert explanation_quality.narrative_issues(
        raw,{**CFG,"source_mode":"SMARTRADAR_ONLY"},SOURCES)==[]
    assert explanation_quality.narrative_issues(
        raw,CFG,[{**row,"read_status":"SNIPPET_ONLY"} for row in SOURCES])==[]


def test_facet_coverage_precedes_unrelated_publisher_diversity():
    one="https://bawaslu.example/research/"
    buckets=[
        ("Process and decision points",
         [{"url":one+"process","title":"Documented process"},
          {"url":one+"other-process","title":"Second process page"}]),
        ("Roles and coordination",
         [{"url":one+"roles","title":"Documented roles"}]),
        ("Unrelated headline",
         [{"url":"https://another.example/general","title":"General headline"}]),
    ]
    selected=web._select_candidates(
        buckets,set(),2,prefer_publishers=True)
    assert [r["url"] for r in selected]==[one+"process",one+"roles"]
    assert [r["search_dimensions"][0] for r in selected]==[
        "Process and decision points","Roles and coordination"]


def test_narrative_issues_use_existing_single_revision_path(monkeypatch):
    raw={**SHORT,"body":(
        "**Source 1: Procedures**\n\n"+("The first document records "
        "allegations and preliminary review. [[WEB-A]] ")*10+
        "\n\n**Source 2: Coordination**\n\n"+("The second publication "
        "describes separate authorities. [[WEB-B]] ")*10),
        "source_ids":["WEB-A","WEB-B"]}
    improved={**raw,"body":(
        "The first stage records the report and the supporting material. "
        "[[WEB-A]]\n\nBecause assessment and resolution are distinct, "
        "the next documented stage is coordination across responsible "
        "offices. [[WEB-B]]\n\nAs a result, it is important to separate "
        "the receipt of an allegation from a supported determination. "
        "[[WEB-A]] [[WEB-B]] ")*5}
    calls=[]
    monkeypatch.setattr(engine.budget,"request_remaining",lambda *a:40)
    def model_call(*args):
        calls.append(args)
        return improved,"COMPLETE"
    monkeypatch.setattr(engine.budget,"model_call",model_call)
    answer,status,issues=engine.ensure_general_answer_quality(
        raw,"COMPLETE",CFG,[],SOURCES,"READ_SOURCES_AVAILABLE",{},
        "test-key","test-model","https://api.invalid")
    assert len(calls)==1 and status=="COMPLETE" and issues==[]
    assert answer["body"]==improved["body"]
