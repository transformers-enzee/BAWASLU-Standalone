"""Dev3 Build 202.8: worldwide WWW research and evidence-driven decisions.

All provider/page reads are synthetic. No live HTTP, data permissions,
AI-5 code changes, Knowledge Depository access or SmartRadar records.
"""
import json
from types import SimpleNamespace

from app.dania import web, adaptive_www as adaptive, research_quality as rq
from app.dania import engine, www_response_quality as quality


OVERSEAS=("As a Bawaslu officer supervising Indonesian citizens overseas, "
          "which countries should I prioritize for election monitoring, and why?")
SOURCE_MANDATE={
    "id":"WEB-MANDATE","type":"PUBLIC_OFFICIAL","read_status":"READ",
    "url":"https://bawaslu.go.id/id/profil/tugas-wewenang-dan-kewajiban",
    "title":"Bawaslu tugas wewenang","excerpt":
    ("Bawaslu mengawasi tahapan pemilihan umum serta penanganan "
     "pelanggaran sesuai wewenang resmi. "*16)}
SOURCE_MALAYSIA={
    "id":"WEB-MALAYSIA","type":"PUBLIC_OFFICIAL","read_status":"READ",
    "url":"https://www.bawaslu.go.id/id/berita/ikp-luar-negeri-malaysia",
    "title":"Laporan kerawanan pemilu luar negeri 2024",
    "excerpt":("Dalam pemilu luar negeri 2024, Malaysia termasuk lokasi yang "
               "perlu pengawasan risiko hak pilih dan data pemilih. "
               "Temuan historis ini tidak menetapkan peringkat saat ini. "*14)}
SOURCE_TAIWAN={
    "id":"WEB-TAIWAN","type":"PUBLIC_REPORT","read_status":"READ",
    "url":"https://example.org/indonesia-overseas-election-report",
    "title":"Overseas electoral supervision in Taiwan",
    "excerpt":("An election report describes a Taiwan overseas voting "
               "logistics and postal-method concern, with documented "
               "issues of scheduling and access. "*14)}
CFG={"question":OVERSEAS,"mode":"GENERAL_RESEARCH",
     "source_mode":"WEB_ONLY","response_language":"English",
     "today":"2026-12-21","recent":False,
     "_dania_bawaslu_web_required":True}


def test_worldwide_topics_are_not_automatically_restricted_to_indonesia():
    assert web.general_www_sources_allowed(
        "What is the latest science on climate change?")
    assert web.general_www_sources_allowed(
        "Compare election management in Ghana and Kenya")
    assert web.general_www_sources_allowed(
        "What are Malaysia's election laws?")
    assert web.general_www_sources_allowed("Apa tugas Bawaslu?")
    assert web.general_www_sources_allowed(
        "What are election violations in Indonesia?")
    assert web.indonesia_primary_topic("What are election violations in Indonesia?")
    assert not web.indonesia_primary_topic("What are Malaysia's election laws?")
    assert not web.general_www_sources_allowed(
        "What are Bawaslu duties? Use Indonesian sources only.")
    # The preexisting helper must retain its KD/public-document contract.
    assert not web.international_sources_requested("Apa tugas Bawaslu?")
    assert not web.international_sources_requested(
        "Public guidance on quality assurance and SOP evidence tracking")
    assert not web.bawaslu_official_question(
        "How does climate change affect African agriculture?")


def test_overseas_bawaslu_is_official_first_but_worldwide_in_scope():
    assert rq.decision_question(OVERSEAS)
    assert rq.overseas_priority_question(OVERSEAS)
    assert web.general_www_sources_allowed(OVERSEAS)
    with adaptive.context():
        assert web.bawaslu_official_question(OVERSEAS)
        assert web.bawaslu_official_entry_points(OVERSEAS)==[]
    assert rq.decision_queries(OVERSEAS)[0][0].startswith("BAWASLU")
    assert not rq.decision_question("What is the capital of Malaysia?")
    assert not web.bawaslu_official_question(
        "Compare Bawaslu authority with election commissions in other countries")


def test_discovery_keeps_worldwide_authoritative_publishers(monkeypatch):
    recorded=[]
    class FakeClient:
        def __init__(self,*a,**k):pass
        def __enter__(self):return self
        def __exit__(self,*a):return False
        def post(self,url,**kwargs):
            recorded.append(kwargs["json"]["input"][0]["content"])
            return SimpleNamespace(status_code=200,json=lambda:{
                "status":"completed","output":[{"type":"web_search_call",
                "status":"completed","action":{"sources":[
                    {"url":"https://www.who.int/news/item/global-health",
                     "title":"WHO global findings"},
                    {"url":"https://www.bawaslu.go.id/id/berita/pengawasan",
                     "title":"Bawaslu official"}]}}]})
    monkeypatch.setattr(web.httpx,"Client",FakeClient)
    international=web.scoped_discover(
        "How does WHO monitor global health?",
        "synthetic-key","model","https://invalid.example","2026-12-21",
        False,True)
    assert international["status"]=="FOUND"
    assert len(international["rows"])==2
    assert "worldwide" in recorded[-1].lower()
    indonesia=web.scoped_discover(
        "Apa tugas Bawaslu?","synthetic-key","model",
        "https://invalid.example","2026-12-21",False,False)
    assert indonesia["status"]=="FOUND"
    assert len(indonesia["rows"])==1
    assert "bawaslu.go.id" in indonesia["rows"][0]["url"]


def test_overseas_research_plans_targeted_official_evidence(monkeypatch):
    captured=[]
    monkeypatch.setattr(web,"plan_dimensions",lambda *a,**k:[
        {"name":"Full question","query":OVERSEAS}])
    monkeypatch.setattr(web,"scoped_discover",
        lambda q,key,model,base,today,newest,international:
        captured.append((q,international)) or
        {"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(web,"_read_batch",lambda *a,**k:[])
    monkeypatch.setattr(web,"evaluate_coverage",lambda *a,**k:[])
    with adaptive.context():
        result=web._research(OVERSEAS,"synthetic-key","model",
                             "https://invalid.example","2026-12-21")
    assert not result["sources"]
    assert captured
    assert all(v for _,v in captured)
    assert any("IKP" in q and "bawaslu.go.id" in q for q,_ in captured)
    assert any("PPLN" in q for q,_ in captured)


def test_readable_mandate_is_not_sufficient_for_overseas_ranking(monkeypatch):
    assert rq.decision_evidence_gap(OVERSEAS,[SOURCE_MANDATE])
    assert rq.decision_locations(OVERSEAS,[SOURCE_MANDATE])==set()
    calls=[]
    def discover(query,*args):
        calls.append(query)
        return {"status":"FOUND","rows":[{
            "url":SOURCE_MALAYSIA["url"],"title":SOURCE_MALAYSIA["title"]}]}
    monkeypatch.setattr(web,"scoped_discover",discover)
    monkeypatch.setattr(web,"_read_batch",lambda leads,*args:[
        {**lead,"type":"PUBLIC_OFFICIAL","read_status":"READ",
         "excerpt":SOURCE_MALAYSIA["excerpt"]} for lead in leads])
    result=adaptive.recover(
        {"status":"READ_SOURCES_AVAILABLE","sources":[SOURCE_MANDATE],
         "attempts":[],"coverage":[],"dimensions":[]},
        OVERSEAS,"synthetic-key","model",
        "https://invalid.example","2026-12-21")
    assert calls and any("kerawanan" in q for q in calls)
    assert any(r["url"]==SOURCE_MALAYSIA["url"] and
               r.get("read_status")=="READ" for r in result["sources"])
    # One verified country is useful evidence, but this plural-country
    # question still benefits from another independent country finding.
    assert rq.decision_locations(OVERSEAS,result["sources"])=={"malaysia"}
    assert rq.decision_evidence_gap(OVERSEAS,result["sources"])


def test_ranked_question_detects_omitted_verified_names_and_avoids_fake_ranks():
    rows=[SOURCE_MANDATE,SOURCE_MALAYSIA,SOURCE_TAIWAN]
    assert rq.decision_locations(OVERSEAS,rows)=={"malaysia","taiwan"}
    refusing={"body":"The available evidence does not support naming "
                     "or ranking specific countries yet.","table":{}}
    assert rq.decision_answer_issues(refusing,CFG,rows)
    names_only={"body":"Malaysia and Taiwan. [[WEB-MALAYSIA]] [[WEB-TAIWAN]]",
                "table":{}}
    assert rq.decision_answer_issues(names_only,CFG,rows)
    supported={"body":(
        "Malaysia is a documented historical priority from official "
        "overseas election reporting. Taiwan merits separate monitoring "
        "for the cited postal and logistics concerns. These observations "
        "do not constitute a current official ranking."
        " [[WEB-MALAYSIA]] [[WEB-TAIWAN]]"),"table":{}}
    assert rq.decision_answer_issues(supported,CFG,rows)==[]
    assert "provisional recommendation" in rq.decision_guidance(
        CFG,rows).lower()


def test_rewrite_uses_semantic_quality_not_just_paragraph_length(monkeypatch):
    rows=[SOURCE_MALAYSIA,SOURCE_TAIWAN]
    from app.dania import research_budget as budget
    raw={"body":("The available evidence does not support naming or "
                 "ranking specific countries yet."),"table":{}}
    improved={"body":("Malaysia is a documented historical priority. "
                      "Taiwan has separate evidence of logistics concerns. "
                      "[[WEB-MALAYSIA]] [[WEB-TAIWAN]]"),"table":{}}
    monkeypatch.setattr(budget,"model_call",lambda *a,**k:(improved,"COMPLETE"))
    result,status,issues=engine.ensure_general_answer_quality(
        raw,"COMPLETE",CFG,[],rows,"READ_SOURCES_AVAILABLE",
        {},"synthetic-key","model","https://invalid.example")
    assert status=="COMPLETE"
    assert not issues
    assert "Malaysia" in result["body"]
    assert "Taiwan" in result["body"]


def test_primary_answer_prompt_requires_cross_source_decision_reasoning(monkeypatch):
    recorded=[]
    class FakeClient:
        def __init__(self,*a,**k):pass
        def __enter__(self):return self
        def __exit__(self,*args):return False
        def post(self,url,**kw):
            recorded.append(kw["json"]["input"][0]["content"])
            response={"body":"Malaysia is a historic priority. [[WEB-MALAYSIA]]",
                      "draft":"","title":"","source_ids":["WEB-MALAYSIA"],
                      "table":{"title":"","columns":[],"rows":[]},
                      "open_questions":[],"follow_up_suggestions":[],
                      "charts":[]}
            return SimpleNamespace(status_code=200,json=lambda:{
                "status":"completed","output":[{"type":"message",
                "content":[{"type":"output_text",
                            "text":json.dumps(response)}]}]})
    monkeypatch.setattr(engine.httpx,"Client",FakeClient)
    answer,status=engine.generate(CFG,[],[SOURCE_MALAYSIA,SOURCE_TAIWAN],
        "READ_SOURCES_AVAILABLE",{},"synthetic-key","model",
        "https://invalid.example")
    assert status=="COMPLETE" and "Malaysia" in answer["body"]
    assert "specific named findings" in recorded[0].lower()
    assert "contrasting sources" in recorded[0].lower()


def test_unrelated_topics_receive_no_bawaslu_priority_prompt():
    global_cfg={**CFG,"question":"Which global clean-energy technologies "
                               "should cities prioritize?"}
    directive=rq.decision_guidance(global_cfg,[])
    assert directive
    assert "BAWASLU" not in directive
    assert rq.decision_answer_issues(
        {"body":"Wind and solar are useful options.","table":{}},
        global_cfg,[])==[]


def test_scope_guards_leave_other_modes_unmodified():
    for mode in ("SMARTRADAR_ONLY","WEB_SMARTRADAR"):
        cfg={**CFG,"source_mode":mode}
        assert not rq.decision_answer_issues(
            {"body":"No countries available."},cfg,[SOURCE_MALAYSIA])
        assert rq.decision_guidance(cfg,[SOURCE_MALAYSIA])==""
    assert rq.decision_guidance({**CFG,"mode":"BAWASLU_ACTION"},
                                 [SOURCE_MALAYSIA])==""


def test_named_country_bawaslu_operations_still_use_official_primary_sources():
    q=("How does Bawaslu supervise Indonesian overseas voting "
       "in Malaysia and what role does Panwaslu LN play?")
    assert rq.overseas_bawaslu_question(q)
    assert not rq.overseas_priority_question(q)
    assert web.general_www_sources_allowed(q)
    # Legacy KD/other source mode classification remains unchanged.
    assert not web.bawaslu_official_question(q)
    with adaptive.context():
        assert web.bawaslu_official_question(q)
        # The general responsibilities page should not occupy a source slot.
        assert web.bawaslu_official_entry_points(q)==[]
    assert not web.bawaslu_official_question("What are Malaysia election laws?")


def test_www_gap_recovery_keeps_global_publisher_scope_across_thread_workers(monkeypatch):
    # Explicitly exercise a new worker, where contextvars otherwise revert
    # to their default (legacy KD) values without pre-dispatch capture.
    recorded=[]
    def discover(q,key,model,base,as_of,newest,international):
        recorded.append((q,international))
        return {"status":"NO_ATTRIBUTABLE_URLS","rows":[]}
    monkeypatch.setattr(web,"scoped_discover",discover)
    monkeypatch.setattr(web,"_read_batch",lambda *a,**k:[])
    question="What sources from WHO and OECD explain global health priorities?"
    assert not web.international_sources_requested(question)
    with adaptive.context():
        result=web.fill_answer_gaps(
            question,["Global health risk assessment"],"synthetic-key",
            "test-model","https://invalid.example/v1","2026-12-21",set())
    assert recorded and all(i is True for _,i in recorded)
    assert result["sources"]==[]


def test_global_recommendation_cannot_hide_behind_generic_refusal():
    question=("Which organizations should I prioritize for "
              "global pandemic preparedness partnerships?")
    config={**CFG,"question":question,
            "_dania_bawaslu_web_required":False}
    rows=[
      {"id":"WEB-WHO","type":"PUBLIC_OFFICIAL","read_status":"READ",
       "url":"https://www.who.int/global-health",
       "title":"WHO preparedness strategy",
       "excerpt":("WHO documents technical preparedness guidance, "
                  "coordination priorities and implementation support. "*6)},
      {"id":"WEB-IFRC","type":"PUBLIC_REPORT","read_status":"READ",
       "url":"https://www.ifrc.org/health",
       "title":"IFRC preparedness partnerships",
       "excerpt":("IFRC reports emergency preparedness and "
                  "community-response coordination programs. "*6)}
    ]
    evasion={"body":"The available evidence does not support naming "
                    "or ranking specific organizations yet.","table":{}}
    assert rq.decision_answer_issues(evasion,config,rows)
    # A verified partial answer with reasons must not be rejected simply
    # because no universal institution-by-institution ranking exists.
    sensible={"body":("WHO is a strong source of technical health "
                      "coordination guidance. IFRC documents community "
                      "response partnerships, so each serves a different "
                      "operational function. [[WEB-WHO]] [[WEB-IFRC]]"),
              "table":{}}
    assert rq.decision_answer_issues(sensible,config,rows)==[]
    assert rq.decision_answer_issues(evasion,
              {**config,"source_mode":"SMARTRADAR_ONLY"},rows)==[]


def test_official_mandate_citation_cannot_validate_country_ranking():
    rows=[SOURCE_MANDATE,SOURCE_MALAYSIA]
    wrong={"body":("Malaysia should be prioritized because of documented "
                   "overseas voting risks. [[WEB-MANDATE]]"),"table":{}}
    assert "Cite" in rq.decision_answer_issues(wrong,CFG,rows)[0]
    right={"body":("Malaysia is a reasonable historical starting point "
                   "because BAWASLU documented overseas voter risks in "
                   "its election supervision. [[WEB-MALAYSIA]]"),"table":{}}
    assert rq.decision_answer_issues(right,CFG,rows)==[]


def test_plural_country_question_triggers_recovery_if_only_one_country_found():
    assert rq.decision_evidence_gap(OVERSEAS,[SOURCE_MALAYSIA])
    assert not rq.decision_evidence_gap(OVERSEAS,
                                        [SOURCE_MALAYSIA,SOURCE_TAIWAN])


def test_source_discovery_does_not_preselect_malaysia_as_recommended_country():
    planned=rq.decision_queries(OVERSEAS)
    assert planned and "site:bawaslu.go.id" in planned[0][1]
    assert all("Malaysia" not in q for _,q in planned)


def test_adaptive_presentation_does_not_replace_good_short_answer_with_length():
    cfg={**CFG,"question":("Which organizations should cities prioritize "
                          "for local flood preparedness partnerships?"),
         "_dania_bawaslu_web_required":False}
    source={**SOURCE_TAIWAN,
        "id":"WEB-FLOOD",
        "title":"Flood preparedness report",
        "excerpt":("Water utilities and emergency responders coordinate "
                   "stormwater flood preparation and evacuation planning. "*12)}
    good={"body":("City water utilities manage drainage, while emergency "
                  "responders coordinate evacuations. [[WEB-FLOOD]]"),
          "draft":"","source_ids":["WEB-FLOOD"],"table":{}}
    old_recovery=quality.research
    try:
        quality.research=lambda *a,**k:{
            "findings":[{"source_id":"WEB-FLOOD",
                         "finding":"Water utilities and emergency responders coordinate.",
                         "quote":"Water utilities and emergency responders coordinate "
                                 "stormwater flood preparation and evacuation planning."}],
            "overview":"FLOOD RECOVERY LONG ANSWER "+("generic filler "*80),
            "sections":[],"conclusion":""}
        out,_,_=adaptive.finalize(
            good,cfg,{"status":"READ_SOURCES_AVAILABLE"},[source],
            "COMPLETE",("synthetic-key","model","https://invalid.example"))
        assert "FLOOD RECOVERY LONG ANSWER" not in out["body"]
        assert out["body"]==good["body"]
    finally:
        quality.research=old_recovery


def test_unlisted_country_names_from_read_evidence_are_usable_worldwide():
    zambia={
        "id":"WEB-ZAMBIA","type":"PUBLIC_REPORT","read_status":"READ",
        "url":"https://example.org/overseas-voter-logistics-zambia",
        "title":"External election monitoring study",
        "excerpt":("An election study documents risks involving overseas "
                   "Indonesian voters in Zambia, including access to "
                   "voting places and local logistics. "*8)}
    norway={
        "id":"WEB-NORWAY","type":"PUBLIC_OFFICIAL","read_status":"READ",
        "url":"https://example.gov/no/election-report",
        "title":"Overseas election access report",
        "excerpt":("Election observers documented overseas voter "
                   "registration issues for Indonesian voters in Norway "
                   "and identified accessibility concerns. "*8)}
    names=rq.decision_locations(OVERSEAS,[zambia,norway])
    assert "zambia" in names and "norway" in names
    assert not rq.decision_evidence_gap(OVERSEAS,[zambia,norway])
    answer={"body":("Zambia has documented voting-location access risks. "
                   "[[WEB-ZAMBIA]] Norway has reported registration and "
                   "accessibility concerns. [[WEB-NORWAY]]"),
            "table":{}}
    assert rq.decision_answer_issues(answer,CFG,[zambia,norway])==[]


def test_unrelated_general_page_cannot_create_country_ranking_leads():
    page={"id":"WEB-GENERIC","type":"PUBLIC_OFFICIAL",
          "read_status":"READ","url":"https://example.gov/info",
          "title":"World travel information",
          "excerpt":("A guide describes public travel in Zambia "
                     "and tourism in Norway without election-voting "
                     "risk statistics or election-oversight findings. "*5)}
    assert rq.decision_locations(OVERSEAS,[page])==set()


# Build 202.8 worldwide source-discovery regression: exact live QA phrasing.
ORIGINAL_GLOBAL_2028 = (
    "What are the main challenges facing election management bodies around the world?"
)
ORIGINAL_BAWASLU_2028 = (
    "How does Bawaslu detect, prevent and handle election violations on social media in Indonesia?"
)


def test_exact_worldwide_question_has_multiple_searches_and_primary_source_leads():
    from app.dania import www_response_quality as quality
    with adaptive.context():
        assert web.worldwide_research_question(ORIGINAL_GLOBAL_2028)
        assert not web.bawaslu_official_question(ORIGINAL_GLOBAL_2028)
        assert quality.depth(ORIGINAL_GLOBAL_2028)>=1
        queries=web.worldwide_research_queries(ORIGINAL_GLOBAL_2028)
        assert len(queries)>=2
        assert any("idea.int" in q for _,q in queries)
        leads=web.worldwide_source_leads(ORIGINAL_GLOBAL_2028)
        assert len(leads)>=3
        assert all(web.safe_url(x["url"]) and not x["indonesia_only"]
                   for x in leads)
        assert all("bawaslu.go.id" not in x["url"] for x in leads)


def test_exact_bawaslu_question_preserves_existing_official_leads():
    with adaptive.context():
        assert web.bawaslu_official_question(ORIGINAL_BAWASLU_2028)
        assert not web.worldwide_research_question(ORIGINAL_BAWASLU_2028)
        assert web.worldwide_source_leads(ORIGINAL_BAWASLU_2028)==[]
        assert len(web.bawaslu_official_entry_points(
            ORIGINAL_BAWASLU_2028))>=2


def test_worldwide_no_provider_results_still_reads_verified_primary_leads(monkeypatch):
    import re
    discovered=[]
    attempted=[]
    def no_provider_results(q,*args):
        discovered.append(q)
        return {"status":"NO_ATTRIBUTABLE_URLS","rows":[]}
    def independently_read(items,*args):
        attempted.extend(items)
        return [{**item,"type":"PUBLIC_REPORT","read_status":"READ",
                 "excerpt":("Election management bodies face documented "
                            "challenges in institutional trust, operational "
                            "funding, misinformation and election administration. "*10)}
                for item in items]
    monkeypatch.setattr(web,"scoped_discover",no_provider_results)
    monkeypatch.setattr(web,"_read_batch",independently_read)
    monkeypatch.setattr(web,"evaluate_coverage",lambda *a,**k:[])
    monkeypatch.setattr(web,"_provider_json",lambda *a,**k:None)
    with adaptive.context():
        result=web._research(ORIGINAL_GLOBAL_2028,"synthetic-key",
                            "model","https://invalid.example","2026-12-21")
    assert len(discovered)>=3
    assert any("idea.int" in x["url"] for x in attempted)
    assert result["status"]=="READ_SOURCES_AVAILABLE"
    assert result["failure_stage"]=="NONE"
    assert result["read_count"]>=2
    assert all("bawaslu.go.id" not in x["url"] for x in result["sources"])


def test_unreadable_global_leads_are_never_fabricated_as_citations(monkeypatch):
    monkeypatch.setattr(web,"scoped_discover",
                        lambda *a,**k:{"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(web,"_provider_json",lambda *a,**k:None)
    monkeypatch.setattr(web,"_read_batch",
        lambda items,*a:[{**item,"type":"PUBLIC_REPORT",
                          "read_status":"INACCESSIBLE",
                          "excerpt":"","reason":"HTTP 403"} for item in items])
    monkeypatch.setattr(web,"evaluate_coverage",lambda *a,**k:[])
    with adaptive.context():
        result=web._research(ORIGINAL_GLOBAL_2028,"synthetic-key",
                            "model","https://invalid.example","2026-12-21")
    assert result["read_count"]==0
    assert result["failure_stage"]=="PUBLIC_PAGE_READING"
    assert not any(adaptive.readable(row) for row in result["sources"])


def test_additional_unrelated_worldwide_queries_use_topic_matched_sources():
    for q,expected in (
      ("What are the main climate adaptation challenges globally?","ipcc.ch"),
      ("What are the major global public health challenges?","who.int"),
      ("What are the main risks to the global economy?","worldbank.org")):
        with adaptive.context():
            assert web.worldwide_research_question(q)
            leads=web.worldwide_source_leads(q)
            assert any(expected in x["url"] for x in leads)
            assert not any("bawaslu" in x["url"] for x in leads)
            assert len(web.worldwide_research_queries(q))>=2
    # Worldly research does not become dependent on a finite topic catalogue.
    q="What are the major challenges facing international shipping?"
    with adaptive.context():
        assert web.worldwide_research_question(q)
        assert web.worldwide_source_leads(q)==[]
        assert len(web.worldwide_research_queries(q))>=2


def test_worldwide_entry_points_are_web_only_and_respect_source_constraints():
    q=ORIGINAL_GLOBAL_2028
    assert web.worldwide_source_leads(q)==[]
    assert not web.worldwide_research_question(q)
    with adaptive.context():
        assert web.worldwide_source_leads(q)
        assert not web.worldwide_source_leads(
            q+" Use Reuters sources only.")
    assert not web.worldwide_source_leads(
        "What are the main challenges facing election management bodies "
        "in Malaysia?")  # Not a worldwide analysis request.


def test_global_fallback_uses_distinct_backup_publications_without_provider_urls(monkeypatch):
    question=ORIGINAL_GLOBAL_2028
    with adaptive.context():
        bootstrap=web.worldwide_source_leads(question)
    assert len(bootstrap)>=5
    unavailable=[{**p,"type":"PUBLIC_REPORT","read_status":"INACCESSIBLE",
                  "excerpt":"","reason":"HTTP 403"} for p in bootstrap[:3]]
    seen=[]
    monkeypatch.setattr(web,"scoped_discover",
                        lambda *a,**k:{"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    def read_alternates(items,*args):
        seen.extend(x["url"] for x in items)
        return [{**x,"type":"PUBLIC_REPORT","read_status":"READ",
                 "excerpt":("Original international electoral management "
                            "research describes election administration "
                            "challenges and operational safeguards. "*10)}
                for x in items]
    monkeypatch.setattr(web,"_read_batch",read_alternates)
    # The production web.research() invokes recovery within Web Only context.
    with adaptive.context():
        result=adaptive.recover(
            {"status":"NO_READABLE_PAGES","sources":unavailable,
             "attempts":[],"coverage":[],"dimensions":[]},
            question,"synthetic-key","model","https://invalid.example",
            "2026-12-21")
    assert any(x==bootstrap[3]["url"] for x in seen)
    assert result["status"]=="READ_SOURCES_AVAILABLE"
    assert result["failure_stage"]=="NONE"
    assert result["read_count"]>=1
    assert any(x.get("phase")=="worldwide alternate primary recovery"
               for x in result["attempts"])
    assert all(x not in [p["url"] for p in bootstrap[:3]] for x in seen)


def test_www_recovery_does_not_touch_bawaslu_or_other_source_modes(monkeypatch):
    with adaptive.context():
        assert web.worldwide_source_leads(ORIGINAL_BAWASLU_2028)==[]
    assert web.worldwide_source_leads(ORIGINAL_GLOBAL_2028)==[]
