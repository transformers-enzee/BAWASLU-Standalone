"""Build 201.2: actual authorized ORM captures and isolated sentiment charts."""
from datetime import date
from types import SimpleNamespace
import uuid
import pytest
from fastapi import HTTPException

from app.dania import api, engine, radar, sentiment, web, chart_image, sentiment_www
from app.models import EvidenceAssessment, SocialListeningResult
from test_dania_radar_1997 import fixture, ACTOR

QUESTION="whats the sentiment distribution of the overall conversation in indonesia about election in the past 30 dsys?"
QUESTION2="whats the sentiment distribution for the conversation regarding election in indonesia for the past 30 days?"
ID_QUESTION="Analisis distribusi sentimen percakapan tentang Pemilu di Indonesia selama 30 hari terakhir."


@pytest.mark.parametrize("question",[QUESTION,QUESTION2,ID_QUESTION])
def test_reported_queries(question):
    assert sentiment.requested(question)
    bounds,valid=sentiment.period(question,"2026-12-18")
    assert valid and bounds["start"]=="2026-11-19" and bounds["end"]=="2026-12-18"
    assert sentiment.query_terms(question)==sentiment.ELECTION_TERMS


@pytest.mark.parametrize("question",[
    "What was the official survey sentiment distribution of election conversations?",
    "What is sentiment analysis of election conversations?",
    "Compare daily sentiment distribution of election conversations",
    "Compare the number of registered voters in 2014 and 2024",
])
def test_preserves_other_retrieval(question):
    assert not sentiment.requested(question)


def test_unparsed_period_not_widened():
    assert sentiment.period("sentiment distribution of conversations for the last month","2026-12-18")== (None,False)
    assert sentiment.period("sentiment distribution of conversations in 2024","2026-12-18")[0]["end"]=="2024-12-31"


def setup(monkeypatch):
    from app.dania.knowledge import api as knowledge_api
    monkeypatch.setattr(api,"profile",lambda *a,**kw:ACTOR)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(api.persistence,"auto_append",lambda *a,**kw:{"status":"NOT_SAVED"})
    orig=engine.validate
    def validate(*a):
        cfg=orig(*a);cfg["today"]="2026-12-18";return cfg
    monkeypatch.setattr(engine,"validate",validate)
    monkeypatch.setattr(engine,"generate",lambda *a,**kw:pytest.fail("Use deterministic sentiment answer"))
    monkeypatch.setenv("OPENAI_API_KEY","")


def ask(db,mode,question=QUESTION):
    return api.chat({"question":question,"sourceMode":mode,"conversationId":str(uuid.uuid4())},SimpleNamespace(id=1),db)


def prepare(db,ids):
    for name,text in [("one","Pemilu: saya mendukung penyelenggaraan yang jujur."),("duplicate","Pemilu: saya mendukung penyelenggaraan yang jujur."),("two","Pemilu: warga membahas akses TPS."),("own","Pemilu: saya kecewa."),("related","Jadwal kegiatan warga.")]:
        db.get(SocialListeningResult,int(ids[name])).text_content=text
    for r in db.query(EvidenceAssessment).filter(EvidenceAssessment.result_id.in_([int(ids["one"]),int(ids["duplicate"])])):
        r.sentiment="POSITIVE"
    db.commit()


def test_real_records_dedup_and_web_context(fixture,monkeypatch):
    db,ids=fixture;prepare(db,ids);setup(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY","fixture-key")
    calls=[]
    def research(question,*a,**kw):
        calls.append(question)
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"id":"WEB-TEST-1","type":"PUBLIC_OFFICIAL","title":"Verified fixture","url":"https://example.org/official","read_status":"READ","excerpt":"Election monitoring requires careful verification of public submissions."}],"attempts":[],"as_of":None}
    def model(system,payload,schema,name,credentials):
        if name=="dania_sentiment_labels":
            return {"labels":[{"id":x["id"],"label":"NEGATIVE" if "kecewa" in x["text"] else "NEUTRAL","quote":x["text"]} for x in payload["posts"]]}
        return {"findings":[{"id":"WEB-TEST-1","quote":"Election monitoring requires careful verification of public submissions.","finding":"Public guidance emphasizes careful verification of submissions."}]}
    monkeypatch.setattr(sentiment_www,"research",research)
    monkeypatch.setattr(sentiment,"_model",model)
    result=ask(db,"WEB_SMARTRADAR")
    assert calls and "official" in calls[0].lower() and "dsys" not in calls[0]
    a=result["answer"];chart=a["charts"][0]
    assert chart["type"]=="doughnut" and chart["sentiment_distribution"]
    assert [p["value"] for p in chart["points"]]==[1,1,1]
    assert a["visual_primary"] is False
    assert "3 matching conversations" in a["body"] and "33.33%" in a["body"]
    assert "2026-11-19" in a["body"] and "[[WEB-TEST-1]]" in a["body"]
    assert result["research_trail"]["mixed_sources"]["status"]=="BOTH_CITED"
    assert "Hidden" not in str(result)
    assert not db.new and not db.dirty and not db.deleted
    image,width,height=chart_image.png(chart)
    assert image.getvalue().startswith(b"\x89PNG") and width>0 and height>0


def test_web_only_no_implicit_private_access(fixture,monkeypatch):
    db,_=fixture;setup(monkeypatch)
    monkeypatch.setattr(sentiment_www,"research",lambda *a,**kw:{"status":"SEARCH_NOT_CONFIGURED","sources":[],"attempts":[],"as_of":None})
    monkeypatch.setattr(api,"saved_research",lambda *a,**kw:pytest.fail("No implicit opt-in"))
    result=ask(db,"WEB_ONLY")
    assert "Assess sentiment by collecting" in result["answer"]["body"]
    assert result["research_trail"]["public_status"]=="SEARCH_NOT_CONFIGURED"
    assert "SmartRadar" not in result["answer"]["body"]
    assert not result["answer"].get("charts")


def test_www_failure_does_not_suppress_private_chart(fixture,monkeypatch):
    db,ids=fixture;prepare(db,ids);setup(monkeypatch)
    def fail(*a,**kw):raise RuntimeError("fixture unavailable")
    monkeypatch.setattr(sentiment_www,"research",fail)
    result=ask(db,"WEB_SMARTRADAR")
    assert [p["value"] for p in result["answer"]["charts"][0]["points"]]==[1,0,0]
    assert "100.00%" in result["answer"]["body"] and "2 unclassified" in result["answer"]["body"]
    assert "No independently verified" in result["answer"]["body"]
    assert result["synthesis_status"]=="PARTIAL"


def test_no_matches_and_no_www_leak(fixture,monkeypatch):
    db,ids=fixture;prepare(db,ids);setup(monkeypatch)
    monkeypatch.setattr(sentiment_www,"research",lambda *a,**kw:pytest.fail("SmartRadar-only cannot fetch WWW"))
    result=ask(db,"SMARTRADAR_ONLY","Sentiment distribution of election conversations from 2025-01-01 to 2025-01-31")
    assert not result["answer"].get("charts")
    assert "no matching conversations" in result["answer"]["body"].lower()
    assert result["research_trail"]["sentiment"]["status"]=="NO_MATCHES"


def test_retrieval_failures_specific(fixture,monkeypatch):
    db,ids=fixture;setup(monkeypatch)
    def fail(*a,**kw):raise RuntimeError("fixture retrieval exception")
    monkeypatch.setattr(api,"saved_research",fail)
    result=ask(db,"SMARTRADAR_ONLY")
    assert "SmartRadar retrieval did not complete" in result["answer"]["body"]
    assert "Public statistical" not in result["answer"]["body"]
    assert not result["answer"].get("charts")


def test_invalid_period_no_scan(fixture,monkeypatch):
    db,ids=fixture;setup(monkeypatch)
    monkeypatch.setattr(api,"saved_research",lambda *a,**kw:pytest.fail("Uninterpretable window must not scan all records"))
    result=ask(db,"SMARTRADAR_ONLY","Sentiment distribution of election conversations last month")
    assert "dates could not be interpreted" in result["answer"]["body"]


def test_officer_correction_conflicts_and_unknown_not_neutral():
    rows=[{"id":"1","sentiments":{"NEGATIVE"},"corrected_sentiments":{"POSITIVE"},"date":"2026-12-01"},
          {"id":"2","sentiments":{"POSITIVE","NEGATIVE"},"date":"2026-12-02"},
          {"id":"3","sentiments":set(),"date":"2026-12-03"}]
    m=sentiment.summarize(rows,{"projects":1,"watchlists":0,"scanned":3})
    assert m["counts"]=={"POSITIVE":1,"NEUTRAL":0,"NEGATIVE":0}
    assert (m["classified"],m["unclassified"],m["conflicting"])==(1,1,1)


def test_classifier_rejects_duplicates_unknown_ids_and_made_up_quote(monkeypatch):
    rows=[{"id":str(i),"text":"Actual captured election text "+str(i)} for i in range(4)]
    monkeypatch.setattr(sentiment,"_model",lambda *a,**kw:{"labels":[
        {"id":"0","label":"NEUTRAL","quote":"Actual captured election text 0"},
        {"id":"1","label":"POSITIVE","quote":"Actual captured election text 1"},
        {"id":"1","label":"NEGATIVE","quote":"Actual captured election text 1"},
        {"id":"2","label":"POSITIVE","quote":"Not in original"},
        {"id":"99","label":"POSITIVE","quote":"Actual captured election text 3"},
        {"id":"3","label":"UNKNOWN","quote":"Actual captured election text 3"}]})
    assert sentiment.classify(rows,("fixture","fixture","fixture"))=={"0":"NEUTRAL"}


def test_project_scope_from_is_not_a_date_cue_2027():
    from app.dania import sentiment
    q=("Summarize the monitored posts from BAWASLU Project ID 1 only. "
       "Show relevance classifications, sentiment distribution and main topics.")
    assert sentiment.period(q,"2026-12-21")== (None,True)
    assert sentiment.multifaceted_radar_request(q)
    assert sentiment.period("Sentiment distribution of monitored posts from Project ID 1",
                            "2026-12-21")== (None,True)
    assert sentiment.period("Sentiment distribution of posts last month",
                            "2026-12-21")== (None,False)
    assert sentiment.period("Sentiment distribution from 2026-11-01 to 2026-11-30",
                            "2026-12-21")[1] is True
