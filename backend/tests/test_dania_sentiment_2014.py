"""DANIA public sentiment: use actual fixture HTML and the real search/reader
orchestration, not a prebuilt sentiment total. No credentials/live network."""
import httpx
import pytest
from app.dania import api, sentiment, sentiment_public, sentiment_www, web
from app.unified_ai import web as shared_web
from test_dania_sentiment_2012 import fixture, setup, ask, QUESTION

PERIOD={"start":"2026-11-19","end":"2026-12-18"}
BASE="https://berita.example.co.id/"
ARTICLE='''<!doctype html><html><head><title>Diskusi Pemilu Indonesia</title>
<script type="application/ld+json">{"@type":"NewsArticle","datePublished":"2026-12-05"}</script>
</head><body><p>Warga membahas pemilu dan penyelenggaraan pemungutan suara di Indonesia.</p>{comments}</body></html>'''
def comment(k,text,date,author="User",extra=""):
    time=f'<time datetime="{date}"></time>' if date else ""
    return f'<div class="comment-item" id="{k}" {extra}><span class="comment-author">{author}</span>{time}<div class="comment-text">{text}</div></div>'

P1=ARTICLE.replace("{comments}",
    comment("a","Pemilu bagus dan transparan!","2026-12-04","Ani")+
    comment("b","Pemilu tidak adil!","2026-12-04","Budi")+
    comment("old","Pemilu sangat buruk!","2026-10-04","C")+
    comment("undated","Pemilu sangat bagus!","","D")+
    comment("hidden","Pemilu palsu dan disembunyikan!","2026-12-04","X","hidden")+
    comment("fake","The election is fantastic.","2026-12-04","Z",'aria-hidden="true"'))
P2=ARTICLE.replace("{comments}",
    comment("a2","Pemilu bagus dan transparan!","2026-12-04","Ani")+
    comment("c","Pemilu berlangsung hari Minggu.","2026-12-06","Dewi")+
    comment("d","Saya mendukung pemilu yang jujur.","2026-12-07","Dani"))
PSTATS=ARTICLE.replace("{comments}","").replace("Warga membahas pemilu dan penyelenggaraan pemungutan suara di Indonesia.","Statistik sentimen pemilu: positif 60%, negatif 30%, netral 10%. Data percakapan tidak disediakan.")
HTMLS={"one":P1,"two":P2,"published":PSTATS}

def mock_classifier(system,payload,schema,name,credentials):
    if name=="dania_public_sentiment_records":
        labels=[]
        for r in payload["posts"]:
            text=r["text"]
            label="NEGATIVE" if "tidak adil" in text else "NEUTRAL" if "Minggu" in text else "POSITIVE"
            labels.append({"id":r["id"],"label":label,"quote":text})
        return {"labels":labels}
    if name=="dania_public_sentiment_quotes":return {"statements":[]}
    return {"findings":[]}

def row(path,html):
    url=BASE+path
    return {**sentiment_www.parse_discussion(html.encode(),url),"id":"WEB-"+path.upper(),"url":url,"type":"PUBLIC_REPORT","read_status":"READ"}

def test_short_visible_content_and_calendar_metadata():
    data=sentiment_www.parse_discussion(P1.encode(),BASE+"one")
    assert data["published_at"]=="2026-12-05"
    assert len(data["sentiment_records"])==4
    assert "Pemilu tidak adil!" in [r["text"] for r in data["sentiment_records"]]
    assert "Hidden" not in str(data) and "disembunyikan" not in str(data)
    assert "fantastic" not in str(data)
    assert sentiment_public._date("5 Desember 2026")=="2026-12-05"
    assert sentiment_public._date("3 hari lalu")==""

def test_no_article_date_inferred_from_comment():
    data=sentiment_www.parse_discussion(b'<title>Pemilu</title><div class="comment-item"><time datetime="2026-12-08"></time><p>Pemilu bagus!</p></div>',BASE+"thread")
    assert data["published_at"]==""
    assert data["sentiment_records"][0]["date"]=="2026-12-08"

def test_independent_records_date_dedup_stats_and_chart(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",mock_classifier)
    m=sentiment_public.collect([row(path,html) for path,html in HTMLS.items()],PERIOD,QUESTION,("key","model","base"),"2026-12-18","READ_SOURCES_AVAILABLE")
    assert m["counts"]=={"POSITIVE":2,"NEUTRAL":1,"NEGATIVE":1}
    assert m["classified"]==4 and m["duplicates"]==1 and m["record_date_exclusions"]==2
    assert m["direct_records_examined"]==7 and m["date_basis"]=={"record_date":4,"publication_date":0}
    assert [r["source_id"] for r in m["published_statistics"]]==["WEB-PUBLISHED"]
    a,charts,status=sentiment_public.answer(m,"English")
    assert "50.00%" in a["body"] and "25.00%" in a["body"]
    assert "Externally published sentiment figures" in a["body"]
    assert "WEB-PUBLISHED" in a["source_ids"] and "WEB-PUBLISHED" not in charts[0]["source_ids"]
    assert [p["value"] for p in charts[0]["points"]]==[2,1,1]

def test_only_published_stats_no_chart(monkeypatch):
    monkeypatch.setattr(sentiment,"_model",mock_classifier)
    m=sentiment_public.collect([row("published",PSTATS)],PERIOD,QUESTION,("key","model","base"),"2026-12-18","READ_SOURCES_AVAILABLE")
    a,c,status=sentiment_public.answer(m,"English")
    assert m["status"]=="PUBLISHED_STATISTICS_ONLY" and m["classified"]==0 and not c
    assert "external evidence" in a["body"] and "WEB-PUBLISHED" in a["source_ids"]

def test_untrusted_provider_snippets_not_records_and_scope(monkeypatch):
    class Client:
        def __init__(self,*a,**kw):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def post(self,*a,**kw):
            assert kw["json"]["tool_choice"]=="required"
            assert "direct quotes" in kw["json"]["input"][0]["content"]
            return httpx.Response(200,json={"output":[{"type":"web_search_call","status":"completed","action":{"sources":[
                {"url":BASE+"one","title":"Pemilu","snippet":"Fake positive counts 99%"},
                {"url":"https://reddit.com/r/indonesia/comments/123/test/"},
                {"url":"https://reddit.com/r/unrelated/comments/123/test/"},
                {"url":"https://127.0.0.1/private"}]}}]})
    monkeypatch.setattr(sentiment_www.httpx,"Client",Client)
    r=sentiment_www.discover("Public Indonesian election reactions","key","model","https://provider.example","2026-12-18")
    assert r["status"]=="FOUND" and len(r["rows"])==2
    assert all("127.0.0.1" not in x["url"] for x in r["rows"])
    assert sentiment_www.canonical(BASE+"one?utm_source=abc")==BASE+"one"

def test_original_https_reader_and_retry_end_to_end(fixture,monkeypatch):
    db,_=fixture;setup(monkeypatch);monkeypatch.setenv("OPENAI_API_KEY","fixture-key")
    monkeypatch.setattr(sentiment,"_model",mock_classifier)
    monkeypatch.setattr(web,"research",lambda *a,**kw:pytest.fail("No generic planner for sentiment"))
    monkeypatch.setattr(api,"saved_research",lambda *a,**kw:pytest.fail("No internal retrieval in Web Only"))
    queries=[]
    def discover(query,*a,**kw):
        queries.append(query)
        if "alternative original" not in query:return {"status":"TIMEOUT","rows":[]}
        return {"status":"FOUND","rows":[{"url":BASE+path,"title":"Pemilu","snippet":"Unverified 90% positive"} for path in HTMLS]}
    monkeypatch.setattr(sentiment_www,"discover",discover)
    monkeypatch.setattr(shared_web,"addresses",lambda host:["93.184.216.34"])
    def transport(request):
        assert request.url.host=="93.184.216.34"
        assert request.headers["host"]=="berita.example.co.id"
        path=request.url.path.strip("/")
        return httpx.Response(200,headers={"content-type":"text/html"},text=HTMLS[path])
    original=shared_web.read_page
    monkeypatch.setattr(sentiment_www,"read_page",lambda item,**kw:original(item,client_factory=lambda:httpx.Client(transport=httpx.MockTransport(transport)),**kw))
    answer=ask(db,"WEB_ONLY")
    assert len(queries)==5
    assert any("alternative original" in q for q in queries) and any("berita Indonesia" in q for q in queries)
    assert [p["value"] for p in answer["answer"]["charts"][0]["points"]]==[2,1,1]
    assert "90%" not in answer["answer"]["body"]
    assert "Externally published sentiment figures" in answer["answer"]["body"]
    m=answer["research_trail"]["sentiment"]["public"]
    assert m["read_pages"]==3 and m["record_date_exclusions"]==2
    assert any(x["phase"]=="sentiment follow-up" for x in m["discovery_attempts"])
    assert all(x.get("type")!="SAVED_RADAR_SUMMARY" for x in answer["research_trail"]["sources"])

def test_provider_timeout_has_distinct_diagnosis(monkeypatch):
    monkeypatch.setattr(sentiment_www,"discover",lambda *a,**kw:{"status":"TIMEOUT","rows":[]})
    monkeypatch.setattr(sentiment_www,"read_page",lambda *a,**kw:pytest.fail("No URL returned"))
    r=sentiment_www.research("public election reactions","key","model","base","2026-12-18",period=PERIOD)
    m=sentiment_public.collect(r["sources"],PERIOD,QUESTION,("key","model","base"),"2026-12-18",r["status"])
    a,c,status=sentiment_public.answer(m,"English")
    assert r["status"]=="TIMEOUT" and not c
    assert "provider timed out" in a["body"]

def test_existing_reader_default_unchanged(monkeypatch):
    html=b'<title>Article</title><p>'+b'An independently readable article paragraph. '*8+b'</p><div class="comment-item"><p>Short comment.</p></div>'
    monkeypatch.setattr(shared_web,"addresses",lambda _:["93.184.216.34"])
    def client():
        return httpx.Client(transport=httpx.MockTransport(lambda _:httpx.Response(200,headers={"content-type":"text/html"},content=html)))
    data=shared_web.read_page({"url":BASE+"article"},client_factory=client)
    assert data["read_status"]=="READ" and "sentiment_records" not in data

def test_nested_replies_and_old_article_current_record(monkeypatch):
    sample='<title>Diskusi Pemilu</title><meta property="article:published_time" content="2026-10-01"><div class="comment-item" id="p"><span class="author">Rani</span><time datetime="2026-12-08"></time><p>Pemilu bagus!</p><div class="reply-item" id="r"><span class="author">Budi</span><time datetime="2026-12-09"></time><p>Pemilu tidak adil!</p></div></div>'
    data=row("nested",sample)
    assert data["published_at"]=="2026-10-01"
    texts={r["text"] for r in data["sentiment_records"]}
    assert texts=={"Pemilu bagus!","Pemilu tidak adil!"}
    monkeypatch.setattr(sentiment,"_model",mock_classifier)
    m=sentiment_public.collect([data],PERIOD,QUESTION,("key","model","base"),"2026-12-18","READ_SOURCES_AVAILABLE")
    assert m["classified"]==2 and m["date_basis"]["record_date"]==2
    assert m["article_chunks_examined"]==0
