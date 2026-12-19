"""Mode-specific public / saved sentiment; actual fixture content, not totals."""
import pytest
from fastapi import HTTPException
from app.dania import api, sentiment, sentiment_public, web, sentiment_www
from test_dania_sentiment_2012 import fixture, setup, prepare, ask, QUESTION, QUESTION2

def source(sid, text, day="2026-12-05", status="READ"):
    return {"id":sid,"type":"PUBLIC_REPORT","title":"Election public reactions", "url":"https://example.org/"+sid,"read_status":status,"excerpt":text,"published_at":day}

QUOTES=[
    ("Ani said", "I strongly support fair and transparent election supervision.", "POSITIVE"),
    ("Budi said", "The election polling station opens at seven in the morning.", "NEUTRAL"),
    ("Citra said", "I am disappointed by the lack of transparency in the election.", "NEGATIVE"),
    ("Dani said", "The election supervision process is impressive and trustworthy.", "POSITIVE"),
]
def pages():
    return [source("WEB-P1"," ".join(f'{a}: "{q}"' for a,q,l in QUOTES[:3])),
            source("WEB-P2"," ".join(f'{a}: "{q}"' for a,q,l in [QUOTES[0],QUOTES[3]])),
            source("WEB-OLD",'Old said: "I support the election result very strongly."',day="2026-10-01"),
            source("WEB-SNIP",'Fake said: "I reject the election result entirely."',status="DISCOVERED"),
            source("WEB-UNDATED",'Fina said: "The election was conducted very well."',day="")]
def model(system,payload,schema,name,credentials):
    if name=="dania_sentiment_labels":
        return {"labels":[{"id":x["id"],"label":"NEGATIVE" if "kecewa" in x["text"] else "NEUTRAL","quote":x["text"]} for x in payload["posts"]]}
    if name=="dania_public_sentiment_quotes":
        out=[]
        for page in payload["pages"]:
            for a,q,l in QUOTES:
                passage=f'{a}: "{q}"'
                if passage in page["text"]:
                    out.append({"source_id":page["id"],"attribution":a,"quote":q,"passage":passage,"label":l})
            out.append({"source_id":page["id"],"attribution":"Fake said","quote":"Fabricated election quotation that is not on the page.","passage":"Fake said: Fabricated election quotation that is not on the page.","label":"POSITIVE"})
        return {"statements":out}
    return {"findings":[]}

def research(question,*a,**kw):
    assert "directly attributed" in question and "2026-11-19" in question
    return {"status":"READ_SOURCES_AVAILABLE","sources":pages(),"attempts":[],"as_of":None}

def arrange(monkeypatch):
    setup(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY","fixture-key")
    monkeypatch.setattr(sentiment,"_model",model)
    monkeypatch.setattr(sentiment_www,"research",research)

@pytest.mark.parametrize("question",[QUESTION,QUESTION2,QUESTION2+" WWW only"])
def test_web_sentiment_real_quotes_dates_dedup_and_no_private_access(fixture,monkeypatch,question):
    db,_=fixture;arrange(monkeypatch)
    monkeypatch.setattr(api,"saved_research",lambda *a,**kw:pytest.fail("Private retrieval forbidden"))
    result=ask(db,"WEB_ONLY",question)
    body=result["answer"]["body"]
    chart=result["answer"]["charts"][0]
    assert chart["type"]=="doughnut" and chart["sentiment_distribution"]
    assert [p["value"] for p in chart["points"]]==[2,1,1]
    assert set(chart["source_ids"])=={"WEB-P1","WEB-P2"}
    assert "50.00%" in body and "25.00%" in body and "4 distinct attributed public reactions" in body
    assert "not a representative survey" in body and "2026-11-19" in body
    assert "SmartRadar" not in body
    m=result["research_trail"]["sentiment"]["public"]
    assert (m["matched"],m["classified"],m["duplicates"],m["excluded_date"])==(4,4,1,2)

def test_mixed_separate_public_and_private_denominators(fixture,monkeypatch):
    db,ids=fixture;prepare(db,ids);arrange(monkeypatch)
    result=ask(db,"WEB_SMARTRADAR")
    assert len(result["answer"]["charts"])==2
    private,public=result["answer"]["charts"]
    assert [p["value"] for p in private["points"]]==[1,1,1]
    assert [p["value"] for p in public["points"]]==[2,1,1]
    assert "not added together" in result["answer"]["body"]
    assert result["research_trail"]["mixed_sources"]["status"]=="BOTH_CITED"
    assert "Hidden" not in str(result)

def test_mixed_private_failure_preserves_public_chart(fixture,monkeypatch):
    db,_=fixture;arrange(monkeypatch)
    def fail(*a,**kw):raise RuntimeError("private fixture unavailable")
    monkeypatch.setattr(api,"saved_research",fail)
    result=ask(db,"WEB_SMARTRADAR")
    assert len(result["answer"]["charts"])==1
    assert [p["value"] for p in result["answer"]["charts"][0]["points"]]==[2,1,1]
    assert "SmartRadar retrieval did not complete" in result["answer"]["body"]
    assert result["synthesis_status"]=="PARTIAL"

def test_private_only_does_not_fetch_web(fixture,monkeypatch):
    db,ids=fixture;prepare(db,ids);arrange(monkeypatch)
    monkeypatch.setattr(sentiment_www,"research",lambda *a,**kw:pytest.fail("WWW not permitted"))
    result=ask(db,"SMARTRADAR_ONLY")
    assert [p["value"] for p in result["answer"]["charts"][0]["points"]]==[1,1,1]
    assert "public" not in result["research_trail"]["sentiment"]

def test_explicit_internal_request_still_rejected(fixture,monkeypatch):
    db,_=fixture;arrange(monkeypatch)
    monkeypatch.setattr(sentiment_www,"research",lambda *a,**kw:pytest.fail("Private topic not sent to WWW"))
    monkeypatch.setattr(api,"saved_research",lambda *a,**kw:pytest.fail("Private access not authorized"))
    with pytest.raises(HTTPException) as exc:ask(db,"WEB_ONLY",QUESTION2+" Use SmartRadar watchlists.")
    assert exc.value.status_code==422
    assert "explicitly requested internal" in exc.value.detail

def test_small_sample_and_no_fabrication(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",model)
    a,q,_=QUOTES[0]; m=sentiment_public.collect([source("WEB-P1",f'{a}: "{q}"')],{"start":"2026-11-19","end":"2026-12-18"},QUESTION,("key","model","base"),"2026-12-18","READ_SOURCES_AVAILABLE")
    answer,charts,status=sentiment_public.answer(m,"English")
    assert m["classified"]==1 and not charts and status=="PARTIAL"
    assert "Only 1 usable" in answer["body"]
    assert "Fabricated" not in str(m)

def test_only_outdated_pages_reports_actual_limitation(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",lambda *a,**kw:pytest.fail("No usable dated page"))
    m=sentiment_public.collect([pages()[2],pages()[4]],{"start":"2026-11-19","end":"2026-12-18"},QUESTION,("key","model","base"),"2026-12-18","READ_SOURCES_AVAILABLE")
    answer,charts,status=sentiment_public.answer(m,"English")
    assert not charts and m["status"]=="NO_DATED_PAGES"
    assert "publication dates within the requested window" in answer["body"]
