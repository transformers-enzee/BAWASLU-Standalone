"""Build 201.5: actual user prompts, real archived table and synthetic
public reader/classifier fixtures. No production credentials or private data."""
import json
from pathlib import Path
from app.dania import sentiment, sentiment_public as public, sentiment_www as www, provincial_series as provincial, statistical_leads as leads

TODAY="2026-12-18"
PERIOD={"start":"2026-11-19","end":TODAY}
SENTIMENT="Analyse public sentiment towards elections in Indonesia over the past 30 days. Retrieve actual publicly accessible discussions and reactions, calculate the Positive, Neutral and Negative distribution, and present the results in a donut chart. Include the total classified sample size, coverage and citations."
PROVINCES="Compare the number of reported electoral violations across Indonesian provinces during the 2024 General Election. Present the top 10 provinces with the highest number of reports in a bar chart."

def page(sid,text,day="2026-12-05",news=False):
    return {"id":sid,"title":"Pemilu Indonesia "+sid,"url":"https://example.co.id/"+sid,"type":"PUBLIC_REPORT","read_status":"READ","published_at":day,"excerpt":text,"sentiment_article_text":text,"sentiment_news_article":news}

def test_public_topic_is_not_output_instructions():
    assert public.public_terms(SENTIMENT)==sentiment.ELECTION_TERMS
    assert public.requested("What is the public sentiment distribution about elections in Indonesia?")
    assert public._date("Senin, Desember 14, 2026 - 08:49")=="2026-12-14"
    sample=www.parse_discussion(b'<title>Pemilu Indonesia</title><span class="article-date">Senin, Desember 14, 2026</span><p>A longer public report about election oversight in Indonesia.</p>',"https://example.co.id/article")
    assert sample["published_at"]=="2026-12-14"
    no_date=www.parse_discussion(b'<title>Pemilu Indonesia</title><p>Election news mentions December 14, 2026 as an event date but not a publication date.</p>',"https://example.co.id/article")
    assert not no_date["published_at"]
    assert not public.requested("Explain a published opinion poll sentiment distribution")
    assert www.allowed("https://x.com/somepublicaccount/status/123456")
    assert not www.allowed("https://x.com/somepublicaccount")
    assert not www.allowed("https://reddit.com/r/unrelated/comments/123/test/")
    assert not www.local_social_evidence({"title":"US election","sentiment_records":[{"text":"The election was fair"}]})
    assert www.local_social_evidence({"title":"Pemilu Indonesia","sentiment_records":[{"text":"Pemilu harus adil","date":"2026-12-01"}]})
    assert "Indonesian elections" in public.discovery_query(SENTIMENT,PERIOD)
    assert "money politics" in public.public_terms("Analyse public sentiment towards money politics in Indonesian elections over the past 30 days. Show a donut chart.")

def test_exact_source_anchored_indirect_and_direct_reactions(monkeypatch):
    parts=[("Ani","Ani mengatakan pemilu harus lebih transparan.","NEGATIVE"),
           ("Budi","Pemilu yang jujur membantu masyarakat.","POSITIVE"),
           ("Citra","Citra menyatakan jadwal pemilu sudah diumumkan.","NEUTRAL")]
    rows=[page("WEB-1",parts[0][1]+" Demikian wawancara hari ini."),
          page("WEB-2",'“'+parts[1][1]+'” ujar Budi dalam diskusi pemilu.'),
          page("WEB-3",parts[2][1])]
    def model(system,payload,schema,name,credentials):
        if name!="dania_public_sentiment_quotes":return {"labels":[]}
        return {"statements":[{"source_id":r["id"],"quote":parts[int(r["id"][-1])-1][1],"attribution":parts[int(r["id"][-1])-1][0],"passage":"model reformatted this passage","label":parts[int(r["id"][-1])-1][2]} for r in payload["pages"]]+[{"source_id":payload["pages"][0]["id"],"quote":"An invented election reaction.","attribution":"Ani","passage":"","label":"POSITIVE"}]}
    monkeypatch.setattr(sentiment,"_model",model)
    metrics=public.collect(rows,PERIOD,SENTIMENT,("key","model","base"),TODAY,"READ_SOURCES_AVAILABLE")
    assert metrics["classified"]==3 and metrics["counts"]=={"POSITIVE":1,"NEUTRAL":1,"NEGATIVE":1}
    assert metrics["unanchored_reactions"]>=1
    answer,chart,_=public.answer(metrics,"English")
    assert [p["value"] for p in chart[0]["points"]]==[1,1,1] and chart[0]["type"]=="doughnut"
    assert "33.33%" in answer["body"]
    assert set(chart[0]["source_ids"])=={"WEB-1","WEB-2","WEB-3"}
    assert not public._anchored_reaction(rows[0]["excerpt"],"fabricated words","Ani")

def test_retrieval_rescue_even_when_12_pages_read(monkeypatch):
    calls=[]
    def discover(q,*a,**kw):
        calls.append(q)
        if "independently accessible news" in q:
            return {"status":"FOUND","rows":[{"url":"https://example.co.id/extra","title":"Reactions"}]}
        return {"status":"FOUND","rows":[{"url":f"https://example.co.id/{i}","title":"Article"} for i in range(12)]}
    def read(lead,**kw):
        return {**page(lead["url"].rsplit("/",1)[-1],"Pemilu Indonesia. Jadwal dan regulasi tanpa reaksi."),"url":lead["url"]}
    monkeypatch.setattr(www,"discover",discover);monkeypatch.setattr(www,"read_page",read)
    research=www.research(public.discovery_query(SENTIMENT,PERIOD),"key","model","base",TODAY,period=PERIOD)
    assert research["read_count"]==13 and len(calls)==4
    assert any(a["phase"]=="sentiment follow-up" for a in research["attempts"])

def test_news_tone_is_separate_and_cited(monkeypatch):
    rows=[page("WEB-"+str(i),f"Pemilu Indonesia: artikel berita nomor {i}. "+v*8,news=True)
          for i,v in enumerate(("Warga menyambut pelaksanaan pemilu yang tertib dan damai. ","Pemberitaan kritis mengangkat kekhawatiran atas keadilan proses pemilu. ","Komisi pemilihan mengumumkan jadwal, lokasi, serta ketentuan pemungutan suara. "))]
    labels=["POSITIVE","NEGATIVE","NEUTRAL"]
    monkeypatch.setattr(sentiment,"_model",lambda s,p,sc,n,c:{"labels":[{"id":r["id"],"label":labels[int(r["id"][-1])],"quote":r["text"][:65]} for r in p["articles"]]})
    m=public.coverage_sample(rows,PERIOD,SENTIMENT,("key","model","base"),TODAY)
    assert m["classified"]==3
    body,chart=public.coverage_answer(m,"English")
    assert "NOT people's opinions" in body and "not public opinion" in chart["title"]
    assert chart["unit"]=="Classified news articles" and chart["type"]=="doughnut"
    assert sum(p["value"] for p in chart["points"])==3
    assert not public.coverage_sample([dict(r,published_at="2026-10-01") for r in rows],PERIOD,SENTIMENT,("key","model","base"),TODAY)

def test_provincial_reconciles_and_ranks_exact_reports():
    assert leads.provincial_reports_request(PROVINCES)==10
    assert any("statistik-politik-2024.html#page=238" in r["url"] for r in leads.leads(PROVINCES))
    assert leads.provincial_dimensions(PROVINCES)
    p=provincial.augment({"status":"TIMEOUT","sources":[],"attempts":[]},PROVINCES,TODAY)
    a,c=provincial.recover(p["sources"],PROVINCES,"English")
    assert c["type"]=="bar" and len(c["points"])==10
    assert [x["value"] for x in c["points"]]==[283,283,282,235,162,138,125,107,106,97]
    assert "3,025" in a["body"] and "873" in a["body"] and "missing, not zero" in a["body"]
    assert "public copy" in a["body"] and "not independently compared" in a["body"]
    assert c["partial_coverage"] and c["points"][0]["source_id"]==p["sources"][0]["id"]
    assert p["sources"][0]["type"]=="PUBLIC_REPORT" and p["sources"][0]["read_status"]=="SAVED_SNAPSHOT"
    # Primary live table takes precedence; data mismatch or missing column fails closed.
    original={**p["sources"][0],"id":"WEB-LIVE","type":"PUBLIC_OFFICIAL","url":leads._BPS_POLITICS_2024,"resolved_url":leads._BPS_POLITICS_2024,"read_status":"READ","basis":"LIVE_PUBLIC_LOOKUP"}
    assert provincial.table(original)
    assert provincial.recover([*p["sources"],original],PROVINCES,"English")[1]["points"][0]["source_id"]=="WEB-LIVE"
    assert not provincial.table(dict(original,excerpt=original["excerpt"].replace("47 | 70 | 92","47 | 71 | 92")))
    assert not provincial.table(dict(original,excerpt=original["excerpt"].replace("Pemilu","Pilkada")))
    for q in (PROVINCES.replace("2024","2019"),PROVINCES+" (Pilkada)",PROVINCES+" by month",PROVINCES+" findings and reports",PROVINCES+" Jawa Barat"):
        assert not leads.provincial_reports_request(q)
    assert not provincial.augment({"status":"SEARCH_DISABLED","sources":[]},PROVINCES,TODAY)["sources"]
    assert not provincial.augment({"status":"TIMEOUT","sources":[]},PROVINCES+" official sources only",TODAY)["sources"]

def test_province_route_and_chart_without_model(monkeypatch):
    import uuid
    from types import SimpleNamespace
    from app.dania import api,engine,web
    from app.dania.knowledge import api as kd
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    # The application clock is fixed for this archival QA fixture.
    from app.dania import provincial_series as module
    actual=module.augment
    monkeypatch.setattr(module,"augment",lambda p,q,t:actual(p,q,TODAY))
    monkeypatch.setattr(web,"research",lambda q,*a:{"status":"TIMEOUT","sources":[],"as_of":TODAY,"attempts":[]})
    calls=[]
    def original_model(*args):
        calls.append("model")
        return {"body":"The public search did not supply a verified provincial comparison.","source_ids":[],"table":{}},"COMPLETE"
    def private_read(*args,**kwargs):
        raise AssertionError("WEB_ONLY must not access private SmartRadar data")
    monkeypatch.setattr(engine,"generate",original_model)
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*_:(raw,status,[]))
    monkeypatch.setattr(api,"saved_research",private_read)
    result=api.chat({"question":PROVINCES,"sourceMode":"WEB_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=927015),object())
    a=result["answer"]
    assert calls==["model"] and a["body"]
    assert not a.get("charts") and not a.get("source_ids")
    assert "public copy" not in a["body"]
