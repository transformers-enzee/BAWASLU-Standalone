"""Raw WWW thematic analysis: actual source records, not supplied totals."""
from types import SimpleNamespace
import uuid
import pytest
from app.dania import api, engine, web, public_discourse as d, sentiment, sentiment_www as sw
from app.dania.knowledge import api as kd

Q="Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage."
TODAY="2026-12-18"
PERIOD={"start":"2026-11-19","end":TODAY,"kind":"DEFAULT_30_DAYS"}
CRED=("synthetic","model","base")
# Synthetic source-reader outputs; the model stub intentionally never returns
# any count. Source text and dates determine all observed values.
A="Warga menyampaikan kekhawatiran tentang netralitas aparatur sipil negara dalam pengawasan Pemilu Indonesia."
B="Masyarakat mengkhawatirkan praktik politik uang menjelang pemungutan suara dalam Pemilu Indonesia."
C="Pengamat menilai transparansi penghitungan suara perlu dijamin untuk menjaga integritas Pemilu Indonesia."
def article(i,text,day="2026-12-05",official=False):
    return {"id":"WEB-A"+str(i),"type":"PUBLIC_OFFICIAL" if official else "PUBLIC_REPORT","read_status":"READ",
        "url":"https://"+("example.go.id" if official else "news.example.co.id")+"/article/"+str(i),"title":"Pemilu report "+str(i),
        "sentiment_article_text":text+" "+("Laporan asli berisi uraian pengawasan dan tanggapan masyarakat mengenai penyelenggaraan pemilihan umum. " * 2)+str(i),
        "sentiment_news_article":not official,"document_type":"PUBLIC_DISCUSSION_HTML","published_at":day,"excerpt":text}
def post(i,text,day="2026-12-06",rid=None):
    return {"kind":"public_comment","date":day,"text":text,"record_id":rid or str(i),"author":"test reader"}
POST={"id":"WEB-P1","type":"PUBLIC_REPORT","read_status":"READ","url":"https://www.reddit.com/r/indonesia/comments/12345/discussion","title":"Pemilu Indonesia discussion","excerpt":"Public thread", "sentiment_records":[post(1,A+" Saya berharap pengawas bertindak adil."),post(2,B+" Harus diawasi secara ketat."),post(3,B+" Saya mendukung penindakan pelanggaran."),post(2,B+" Harus diawasi secara ketat."),post(5,C,None),post(6,C,"2026-01-01")]}
SOURCES=[article(1,A+" "+B),article(2,A+" "+C,day="2026-12-12",official=True),article(3,B+" "+C,day="2026-12-18"),POST]
# Separate sources with clearly distinguishable articles; retain source-local
# record-level quotes for every measured tag.
LABELS=[("ASN neutrality",A),("Money politics",B),("Vote-count transparency",C)]
def fake_model(system,payload,schema,name,creds):
    rows=payload["records"]
    if name.endswith("taxonomy"):
        return {"topics":[{"label":label,"record_id":r["id"],"quote":q} for label,q in LABELS for r in [next((r for r in rows if q in r["text"]),None)] if r]}
    if name.endswith("labels"):
        topics=payload["taxonomy"];results=[]
        for r in rows:
            hits=[{"topic_id":t["id"],"quote":q} for t in topics for label,q in LABELS if label==t["label"] and q in r["text"]]
            evidence=next((q for _,q in LABELS if q in r["text"]),None)
            results.append({"record_id":r["id"],"status":"RELEVANT" if evidence else "UNRELATED","relevance_quote":evidence or "",
                "primary_topic_id":hits[0]["topic_id"] if hits else "","topics":hits})
        return {"records":results}
    raise AssertionError("Unexpected model path "+name)

def test_intent_and_dates():
    assert d.requested(Q)
    assert d.requested("What are the top 5 issues discussed in online news coverage?")
    assert d.requested("Show weekly trends in the volume of public election discussions over the past 30 days.")
    for q in ["Compare the number of electoral violations reported by BAWASLU during 2019 and 2024.",
              "Identify BAWASLU's duties in election oversight.", "What is the sentiment distribution of public conversations?",
              "How many cases were recorded according to the news?", "Provide an example of the most frequently discussed concerns in news"]:
        assert not d.requested(q)
    assert d.requested_period(Q,TODAY)==(PERIOD,True)
    assert d.requested_period(Q+" from 2026-12-01 to 2026-12-15",TODAY)[0]["start"]=="2026-12-01"
    assert d.requested_period(Q+" since January 2026",TODAY)==(None,False)

def test_real_record_counts_and_separate_denominators(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",fake_model)
    bad=[article(4,A,"2025-01-01"),dict(article(5,C),read_status="SNIPPET_ONLY"),
         dict(article(6,C),type="SAVED_SOCIAL"),dict(SOURCES[0],id="WEB-DUP")]
    m=d.collect(SOURCES+bad,PERIOD,Q,"English",CRED,TODAY,"READ_SOURCES_AVAILABLE")
    assert m["status"]=="COMPLETE"
    a=m["groups"]["articles"];p=m["groups"]["posts"]
    assert a["classified"]==3 and p["classified"]==3,m
    assert {v["label"]:v["value"] for v in a["counts"]}=={"ASN neutrality":2,"Money politics":2,"Vote-count transparency":2}
    assert {v["label"]:v["value"] for v in p["counts"]}=={"ASN neutrality":1,"Money politics":2}
    assert m["duplicates"]>=2 and m["date_excluded"]>=3
    ans,charts,status=d.answer(m,"English",Q)
    assert status=="COMPLETE" and len(charts)==2 and all(c["type"]=="bar" for c in charts)
    assert all(c["public_discourse"] for c in charts)
    assert {p["source_id"] for p in charts[0]["points"]} <= {"WEB-A1","WEB-A2","WEB-A3"}
    assert set(charts[1]["source_ids"])=={"WEB-P1"}
    assert "Themes may overlap" in ans["body"] and "not from search-result totals" in ans["body"]
    assert "66.7%" in ans["body"] and "WEB-A2" in ans["body"] and "WEB-P1" in ans["body"]
    assert not d.answer(m,"English",Q+" Do not show a chart.")[1]

def test_reject_fabricated_topics_values_and_quotes(monkeypatch):
    def bad(system,payload,schema,name,creds):
        result=fake_model(system,payload,schema,name,creds)
        if name.endswith("labels"):
            for r in result["records"]:
                if r["record_id"]=="A1":r["topics"][0]["quote"]="This is entirely invented by the model"
                if r["record_id"]=="A2":r["topics"][0]["topic_id"]="INVALID"
                if r["record_id"]=="P1":r["relevance_quote"]="Invented public discussion"
            # duplicate row and nonexistent record ID: both must be rejected
            result["records"].extend([dict(result["records"][0],record_id="UNKNOWN")])
        return result
    monkeypatch.setattr(sentiment,"_model",bad)
    m=d.collect(SOURCES,PERIOD,Q,"English",CRED,TODAY,"READ_SOURCES_AVAILABLE")
    assert m["groups"]["articles"]["classified"]==1 and m["groups"]["articles"]["unclassified"]==2
    assert m["groups"]["posts"]["classified"]==2 and m["groups"]["posts"]["unclassified"]==1
    assert not d.answer(m,"English",Q)[1]

def test_no_statistic_from_inaccessible_or_undated_records(monkeypatch):
    def never(*a):raise AssertionError("No records means no classifier call")
    monkeypatch.setattr(sentiment,"_model",never)
    m=d.collect([dict(article(1,A),read_status="SNIPPET_ONLY"),article(2,B,None)],PERIOD,Q,"English",CRED,TODAY,"NO_READABLE_PAGES")
    assert m["candidate_records"]==0 and not d.answer(m,"English",Q)[1]
    assert "Readable pages" in d.answer(m,"English",Q)[0]["body"]
    m=d.collect([],PERIOD,Q,"English",CRED,TODAY,"TIMEOUT")
    assert m["status"]=="RETRIEVAL_FAILED"
    assert "discovery or reading did not finish" in d.answer(m,"English",Q)[0]["body"]
    m=d.collect([],PERIOD,Q,"English",CRED,TODAY,"SEARCH_DISABLED")
    assert m["status"]=="SOURCE_UNAVAILABLE"

def test_trend_only_observed_periods_not_fabricated_zeros(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",fake_model)
    q="Show weekly trends in the volume of public election discussions and news coverage over the past 30 days."
    m=d.collect(SOURCES,PERIOD,q,"English",CRED,TODAY,"READ_SOURCES_AVAILABLE")
    assert m["groups"]["articles"]["classified"]==3
    answer,charts,_=d.answer(m,"English",q)
    assert all(c["discourse_time"] for c in charts)
    assert [p["label"] for p in charts[0]["points"]]==["2026-11-30","2026-12-07","2026-12-14"]
    assert charts[0]["type"]=="line" and [p["value"] for p in charts[0]["points"]]==[1,1,1]
    assert "unobserved periods are missing, not zero" in answer["body"]

GRANT={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
def setup(monkeypatch):
    monkeypatch.setattr(api,"profile",lambda *_:GRANT)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(sentiment,"_model",fake_model)
    calls=[]
    def research(q,*a,**kw):
        calls.append((q,kw))
        return {"status":"READ_SOURCES_AVAILABLE","sources":SOURCES,"as_of":TODAY,"attempts":[]}
    monkeypatch.setattr(sw,"research",research)
    def fail(*a,**k):raise AssertionError("Discourse request must use the raw WWW record route, not generic statistical synthesis or saved data.")
    monkeypatch.setattr(web,"research",fail);monkeypatch.setattr(api,"saved_research",fail);monkeypatch.setattr(engine,"generate",fail)
    monkeypatch.setattr(d,"requested_period",lambda q,t:(PERIOD,True))
    # Pin collection's current date fixture using real implementation.
    original=d.collect
    monkeypatch.setattr(d,"collect",lambda s,p,q,l,c,t,r:original(s,p,q,l,c,TODAY,r))
    return calls

def ask(q=Q):
    return api.chat({"question":q,"sourceMode":"WEB_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=927017),object())

def test_exact_failed_live_prompt_new_route_actual_charts_and_citations(monkeypatch):
    calls=setup(monkeypatch)
    result=ask();a=result["answer"]
    assert calls and calls[0][1]["purpose"]=="discourse"
    assert len(a["charts"])==2 and a["hide_statistical_table"]
    assert "66.7%" in a["body"] and result["research_trail"]["public_discourse"]["groups"]["articles"]["classified"]==3
    assert all(p["source_id"] in {s["id"] for s in result["research_trail"]["sources"]} for c in a["charts"] for p in c["points"])
    assert "Public statistical research did not complete" not in a["body"]

def test_api_actual_retrieval_failure_not_generic_official_dataset_error(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setattr(sw,"research",lambda *a,**kw:{"status":"TIMEOUT","sources":[],"attempts":[],"as_of":None})
    result=ask();a=result["answer"]
    assert not a.get("charts") and "discovery or reading did not finish" in a["body"]
    assert "official data release" not in a["body"]
    assert result["research_trail"]["public_status"]=="TIMEOUT"
    assert result["research_trail"]["adaptive_www"]["presentation"]["type"]=="PRESERVED_DISCOURSE_DIAGNOSTIC"

def test_original_unsafe_question_never_reaches_public_search(monkeypatch):
    calls=setup(monkeypatch)
    monkeypatch.setattr(web,"safe_for_public",lambda q:False)
    result=ask()
    assert not calls and not result["answer"].get("charts")
    assert result["research_trail"]["public_status"]=="PUBLIC_QUERY_BLOCKED"

def test_discovery_uses_separate_public_source_queries(monkeypatch):
    calls=[]
    def discover(q,*a,**kw):
        calls.append((q,kw.get("purpose")))
        return {"status":"FOUND","rows":[{"url":"https://example.go.id/story/"+str(len(calls)),"title":"source"}]}
    def read(lead,**kw):
        return {**article(1,A,official=True),"url":lead["url"]}
    monkeypatch.setattr(sw,"discover",discover)
    monkeypatch.setattr(web,"scoped_discover",lambda *a,**k:{"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    monkeypatch.setattr(sw,"read_page",read)
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    r=sw.research(d.discovery_query(Q,PERIOD),*CRED,TODAY,period=PERIOD,purpose="discourse")
    assert r["status"]=="READ_SOURCES_AVAILABLE" and len(calls)>=3
    assert all(p=="discourse" for _,p in calls)
    assert any("BAWASLU KPU" in q for q,_ in calls)

def test_classifier_failure_keeps_grounded_qualitative_anchors_without_counts(monkeypatch):
    def fail_labels(system,payload,schema,name,creds):
        return fake_model(system,payload,schema,name,creds) if name.endswith("taxonomy") else None
    monkeypatch.setattr(sentiment,"_model",fail_labels)
    m=d.collect(SOURCES,PERIOD,Q,"English",CRED,TODAY,"READ_SOURCES_AVAILABLE")
    a,c,_=d.answer(m,"English",Q)
    assert m["status"]=="CLASSIFIER_UNAVAILABLE" and not c
    assert "frequencies not established" in a["body"] and "Money politics" in a["body"] and a["source_ids"]

def test_public_discourse_export_requires_all_actual_cited_owners():
    from app.dania import export
    chart={"type":"bar","public_discourse":True,"source_ids":["WEB-A1","WEB-A2","WEB-A3"],
           "title":"Sample themes","unit":"Articles","points":[{"label":"Neutrality","value":2,"source_id":"WEB-A1"},{"label":"Money politics","value":2,"source_id":"WEB-A2"}]}
    # Export validates every contributing source, including one that is
    # not the representative source ID on a particular bar.
    from unittest.mock import patch
    turn={"answer":{"charts":[chart]}}
    with patch.object(export,"_displayed_sources",return_value=[{"id":"WEB-A1"},{"id":"WEB-A2"}]):
        assert not export._export_charts(turn,None,0)
    with patch.object(export,"_displayed_sources",return_value=[{"id":"WEB-A1"},{"id":"WEB-A2"},{"id":"WEB-A3"}]):
        assert export._export_charts(turn,None,0)


def test_discovery_subject_preserves_topic_not_ranking_instruction():
    subject=sw.discourse_subject(d.discovery_query(Q,PERIOD))
    assert subject=="election integrity in Indonesia"
    assert "most frequently discussed" not in subject.lower()
    assert sw.discourse_subject("Show weekly trends in public election discussions from 2026-11-01 to 2026-12-01").startswith("Show weekly")


def test_semantic_original_article_without_og_or_json_ld():
    html=b"""<html><head><meta property="article:published_time" content="2026-12-12"></head>
    <body><article><h1>Pengawasan Integritas Pemilu</h1>
    <p>Warga menyampaikan kekhawatiran tentang netralitas aparatur sipil negara
    dan transparansi penghitungan suara selama pemilihan di Indonesia.</p>
    <p>Peliputan menyertakan pendapat pengamat, informasi waktu serta lokasi,
    dan penjelasan mengenai proses pengawasan oleh penyelenggara pemilu.</p>
    <p>Pernyataan masyarakat dapat diperiksa terhadap rekaman peristiwa terkait.</p>
    </article></body></html>"""
    doc=sw.parse_discussion(html,"https://news.example.co.id/berita/pemilu-integritas")
    assert doc["sentiment_news_article"] is True
    assert doc["published_at"]=="2026-12-12"
    row={"id":"WEB-ORIGINAL","url":"https://news.example.co.id/berita/pemilu-integritas",
         "type":"PUBLIC_REPORT","read_status":"READ",**doc}
    items,diag=d.records([row],PERIOD,TODAY,Q)
    assert len(items["articles"])==1 and items["articles"][0]["source_id"]=="WEB-ORIGINAL"
    # Article wrappers containing visible comments without source-date
    # attribution must not be silently upgraded to news observations.
    forum=sw.parse_discussion(b'<article><h1>Forum</h1><div class="comment"><p>A sample post without an attributable date.</p></div></article>',"https://www.reddit.com/r/indonesia/comments/example")
    assert not forum or not forum["sentiment_news_article"]


def test_second_public_discovery_prompt_rescues_empty_specialized_leads(monkeypatch):
    calls=[]
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(sw,"discover",lambda *a,**kw:{"status":"NO_ATTRIBUTABLE_URLS","rows":[]})
    def fallback(q,*args):
        calls.append(q)
        return {"status":"FOUND","rows":[{"url":"https://news.example.co.id/berita/"+str(len(calls)),"title":"Artikel sumber"}]}
    monkeypatch.setattr(web,"scoped_discover",fallback)
    monkeypatch.setattr(sw,"read_page",lambda lead,**kw:{**article(1,A),"url":lead["url"]})
    out=sw.research(d.discovery_query(Q,PERIOD),*CRED,TODAY,period=PERIOD,purpose="discourse")
    assert out["read_count"]>=1 and out["status"]=="READ_SOURCES_AVAILABLE"
    assert calls and "election integrity in Indonesia" in calls[0]
    assert any(a.get("fallback_discovery") for a in out["attempts"])



def test_regression_research_depth_for_election_integrity(monkeypatch):
    """End-to-end offline fixture: actual source-linked answer, not a canned paragraph."""
    setup(monkeypatch)
    sources=[]
    examples=[
        (A+" "+B,"2026-12-02"),
        (B+" "+C,"2026-12-05"),
        (A+" "+C,"2026-12-08"),
        (A+" "+B+" "+C,"2026-12-11"),
        (B+" "+C,"2026-12-15"),
        (A+" "+C,"2026-12-17"),
    ]
    for i,(content,day) in enumerate(examples,1):
        row=article(i,content,day=day)
        row["url"]="https://publisher"+str(i)+".example.co.id/berita/pemilu-"+str(i)
        row["title"]="Laporan integritas pemilu "+str(i)
        sources.append(row)
    sources.append(POST)
    monkeypatch.setattr(sw,"research",lambda *a,**kw:{
        "status":"READ_SOURCES_AVAILABLE","sources":sources,"as_of":TODAY,"attempts":[],
        "read_count":len(sources),"independent_publishers":len(sources)})
    answer=ask()["answer"]
    body=answer["body"]
    assert len(body)>1800
    assert "**What the retrieved sources actually report**" in body
    assert "**Cross-source comparison:**" in body
    assert "**Implications for BAWASLU:**" in body
    assert "Themes may overlap" in body
    # Near-duplicate synthetic articles are intentionally collapsed; five distinct
    # cited owners are sufficient to demonstrate source-diverse synthesis.
    assert len(set(answer["source_ids"]))>=5
    assert len(answer["charts"])==2
    assert all(x["public_discourse"] for x in answer["charts"])
    assert "nationally most discussed" not in body.lower()
    print("\n=== DANIA RESEARCH DEPTH REGRESSION ANSWER (OFFLINE SOURCE FIXTURE) ===\n"+
          body+"\n=== END REGRESSION ANSWER ===")


def test_discovery_diversifies_publishers(monkeypatch):
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    def leads(q,*args,**kwargs):
        return {"status":"FOUND","rows":[
            {"url":"https://same.example.co.id/news/"+str(i),"title":"Syndicated story"}
            for i in range(10)]+[
            {"url":"https://independent"+str(i)+".example.co.id/news/"+str(i),"title":"Independent story"}
            for i in range(1,5)]}
    monkeypatch.setattr(sw,"discover",leads)
    monkeypatch.setattr(web,"scoped_discover",leads)
    monkeypatch.setattr(sw,"read_page",lambda row,**kw:{**article(1,A),"url":row["url"],
        "resolved_url":row["url"],"read_status":"READ"})
    result=sw.research(d.discovery_query(Q,PERIOD),*CRED,TODAY,period=PERIOD,purpose="discourse")
    hosts=[sw.publisher(x["url"]) for x in result["sources"] if x["read_status"]=="READ"]
    from collections import Counter
    assert max(Counter(hosts).values())<=2
    assert len(set(hosts))>=4
    assert result["independent_publishers"]>=4


def test_fallback_discourse_multiple_sources_are_explained(monkeypatch):
    from app.dania import adaptive_www as adaptive
    rows=[dict(article(i,A+" "+B),id="WEB-A"+str(i),
               url="https://outlet"+str(i)+".example.co.id/story",
               title="Public election reporting "+str(i)) for i in range(1,6)]
    def findings(system,payload,schema,name,creds):
        assert len(payload["sources"])==5
        assert "up to 8" in system
        return {"findings":[{"source_id":source["source_id"],"quote":A,
                             "finding":"The report describes concerns about ASN neutrality."}
                            for source in payload["sources"]]}
    monkeypatch.setattr(sentiment,"_model",findings)
    cfg={"question":Q,"today":TODAY,"response_language":"English","recent":True}
    ans,_,trace=adaptive.finalize({"body":"Initial evidence classification unavailable.","source_ids":[]},
        cfg,{"status":"READ_SOURCES_AVAILABLE"},rows,"PARTIAL",CRED,
        special="discourse",metrics={"status":"CLASSIFIER_UNAVAILABLE"},period=PERIOD)
    assert trace["type"]=="CITED_CONTEXT"
    assert len(ans["source_ids"])==5
    assert "Cross-source assessment" in ans["body"]
    assert ans["body"].count("Public election reporting")>=5
    assert "national frequency distribution" in ans["body"]
