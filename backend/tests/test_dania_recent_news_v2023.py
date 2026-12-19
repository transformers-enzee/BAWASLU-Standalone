"""Offline DANIA recent-news and citation guard regression."""
from app.dania import recent_news,web,api
import inspect

def cfg(q="Are there any other recent news that Bawaslu officers should be aware of"):
    return {"question":q,"mode":"GENERAL_RESEARCH","source_mode":"WEB_ONLY",
            "recent":True,"reference_turn_id":None,"today":"2026-12-19",
            "response_language":"English"}

def test_news_is_fresh_not_legal_explanation():
    assert recent_news.applies(cfg(),[],True)
    assert not recent_news.applies(cfg("Explain Bawaslu responsibilities"),[],True)
    assert not recent_news.applies(cfg("What are the latest regulations?"),[],True)
    assert not recent_news.applies(cfg("What is the latest development in AI?"),[],True)
    discourse="Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage."
    assert not recent_news.applies(cfg(discourse),[],True)
    assert not recent_news.applies({**cfg(),"source_mode":"SMARTRADAR_ONLY"},[],True)
    assert not recent_news.applies(cfg(),[{"id":"A","type":"ATTACHMENT_PDF"}],True)

def test_news_research_uses_recent_dated_readable_pages(monkeypatch):
    queries=[]
    def discover(q,*args):
        queries.append(q)
        return {"status":"FOUND","rows":[{"url":"https://bawaslu.go.id/id/news/new"}]}
    monkeypatch.setattr(web,"scoped_discover",discover)
    monkeypatch.setattr(web,"_read_batch",lambda items:[
        {"url":"https://bawaslu.go.id/id/news/new","type":"PUBLIC_OFFICIAL",
         "read_status":"READ","published_at":"2026-12-15",
         "title":"Bawaslu monitoring update",
         "excerpt":"Bawaslu published a report concerning official election supervision."}])
    r=recent_news.research(cfg()["question"],"key","model","base","2026-12-19")
    assert r["status"]=="READ_SOURCES_AVAILABLE" and r["read_count"]==1
    assert all("tugas-wewenang" not in query for query in queries)
    assert len(queries)>=2
    answer,status=recent_news.finalize(
        {"body":f"New publication [[{r['sources'][0]['id']}]]"},r,cfg(),"COMPLETE")
    assert status=="COMPLETE" and "[[WEB-" in answer["body"]

def test_old_or_undated_mandate_is_not_recent_news(monkeypatch):
    monkeypatch.setattr(web,"scoped_discover",lambda *args:{"status":"FOUND","rows":[{"url":"https://bawaslu.go.id/id/profil"}]})
    monkeypatch.setattr(web,"_read_batch",lambda items:[
        {"url":"https://bawaslu.go.id/id/profil","type":"PUBLIC_OFFICIAL",
         "read_status":"READ","published_at":"2020-05-04",
         "title":"Bawaslu duties","excerpt":"Bawaslu legal authority and elections."},
        {"url":"https://bawaslu.go.id/id/berita","type":"PUBLIC_OFFICIAL",
         "read_status":"READ","published_at":"",
         "title":"Undated article","excerpt":"Bawaslu election supervision."}])
    r=recent_news.research(cfg()["question"],"key","model","base","2026-12-19")
    assert r["read_count"]==0 and r["status"]=="NO_RECENT_DATED_SOURCES"
    assert all(s["read_status"]=="OUT_OF_NEWS_WINDOW" and not s["excerpt"] for s in r["sources"])
    a,status=recent_news.finalize({"body":"Unverified incident [[WEB-OLD-1]]"},r,cfg(),"COMPLETE")
    assert status=="PARTIAL" and not a["source_ids"]
    assert "does not establish that no new developments occurred" in a["body"]

def test_provider_failure_distinct_from_no_news():
    r={"status":"RECENT_SEARCH_UNAVAILABLE","sources":[],
       "freshness_window":{"from":"2026-11-20","to":"2026-12-19"}}
    a,status=recent_news.finalize({},r,cfg(),"MODEL_TIMEOUT")
    assert status=="PARTIAL" and "did not complete" in a["body"]

def test_model_failure_shows_dated_sources_not_invented_stories():
    r={"status":"READ_SOURCES_AVAILABLE",
       "sources":[{"id":"WEB-AAA-1","type":"PUBLIC_REPORT","read_status":"READ",
          "published_at":"2026-12-15","title":"Bawaslu news","excerpt":"Bawaslu published new supervision guidance."}]}
    a,status=recent_news.finalize({"body":"Failed response"},r,cfg(),"MODEL_TIMEOUT")
    assert status=="PARTIAL" and "[[WEB-AAA-1]]" in a["body"]
    assert "2026-12-15" in a["body"]

def test_news_path_has_its_own_router():
    source=inspect.getsource(api._general_chat)
    assert "recent_news.research(" in source
    assert "recent_news.finalize(" in source
