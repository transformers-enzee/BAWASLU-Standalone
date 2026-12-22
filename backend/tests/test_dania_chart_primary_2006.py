"""Chart-first official category data; no changed permissions or KD logic."""
import uuid
from types import SimpleNamespace
from app.dania import api,engine,web,charts,bawaslu_series as b,statistical_leads
from app.dania.knowledge import api as knowledge_api

Q="How many election monitoring activities were conducted by BAWASLU during the 2024 General Election? Present the statistics by monitoring category in a bar chart."
TODAY="2026-12-17"
EXPECTED=[53735,39225,30976,10986,3765,3765,3060]
def public(sources=(),status="NO_READABLE_PAGES"):
    return {"status":status,"sources":list(sources),"as_of":TODAY,"attempts":[]}

def test_actual_bawaslu_category_chart_and_reconciled_scope():
    assert statistical_leads.bawaslu_prevention_request(Q)
    assert statistical_leads.leads(Q)[0]["url"].endswith("#page=13")
    p=b.augment(public(),Q,TODAY)
    assert p["status"]=="PRIOR_READ_SNAPSHOT"
    a,c=b.recover(p["sources"],Q,"English")
    assert c["type"]=="bar" and [p["value"] for p in c["points"]]==EXPECTED
    assert "147,946" in a["body"] and "145,512" in a["body"]
    assert "not a total of all election monitoring activities" in a["body"]
    assert len(a["source_ids"])==1

def test_native_table_live_preferred_over_archive():
    a=b.augment(public(),Q,TODAY)["sources"][0]
    # Native PDF layout preserves the two adjacent year columns.
    live={**a,"id":"WEB-LIVE-RENSTRA","read_status":"READ","basis":"LIVE_PUBLIC_LOOKUP","excerpt":a["excerpt"].replace(" | ","    ")}
    assert len(b.observations(live)[0])==7
    p=b.augment(public([live],"READ_SOURCES_AVAILABLE"),Q,TODAY)
    assert len(p["sources"])==1
    assert all(x["source_id"]=="WEB-LIVE-RENSTRA" for x in b.recover(p["sources"],Q,"English")[1]["points"])

def test_no_mixed_metrics_or_unauthorized_scope():
    bad={"id":"WEB-MIXED", "type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://www.bawaslu.go.id/id/example",
         "excerpt":"141.008 prevention efforts; 355 monitored posts; 3.474 alleged violations; 1.692 polling stations."}
    assert b.recover([bad],Q,"English") is None
    for status in ["SEARCH_DISABLED","SEARCH_NOT_CONFIGURED","PUBLIC_QUERY_BLOCKED","NOT_SELECTED"]:
        assert not b.augment(public(status=status),Q,TODAY)["sources"]
    for q in [Q.replace("2024","2025"),Q.replace("General Election","Pilkada"),Q+" Province of Bali",Q+" latest"]:
        assert not b.augment(public(),q,TODAY)["sources"]
    live=b.augment(public(),Q,TODAY)["sources"][0]
    assert not b.observations({**live,"url":"https://example.com","resolved_url":"https://example.com"})[0]

def test_explicit_bar_and_trend_preserve_verified_data():
    pts=[{"label":"2022","value":10,"source_id":"WEB-A"},{"label":"2023","value":20,"source_id":"WEB-A"}]
    chart={"type":"line","points":pts,"unit":"people"}
    result=charts.prefer_type([chart],"Present as a bar chart")
    assert result[0]["type"]=="bar" and result[0]["points"]==pts
    assert charts.prefer_type(result,"Show the trend in a line chart")[0]["type"]=="line"
    assert charts.prefer_type(result,"No chart")==[]
    assert charts.prefer_type([{**result[0],"missing_periods":["2021"]}],"line chart")[0]["type"]=="bar"
    assert charts.table_requested("show in a table")
    assert not charts.table_requested("show in a bar chart, no table")

def test_api_primary_bar_not_table_and_only_public_sources(monkeypatch):
    grant={"role":"National Leadership","status":"Active","geographic_scope":"Nationwide","permissions":{"view_intelligence":True}}
    monkeypatch.setattr(api,"profile",lambda *_:grant)
    monkeypatch.setattr(api,"has",lambda *_:True)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(web,"research",lambda *_:public())
    calls=[]
    def general_model(*_):
        calls.append("general")
        return {"body":"No independently read public source supplied a verified category breakdown.","source_ids":[],"table":{}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",general_model)
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*_:(raw,status,[]))
    reply=api.chat({"question":Q,"sourceMode":"WEB_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=927006),object())
    assert calls==["general"]  # no mandatory chart-first bypass of original answer engine
    assert not reply["answer"].get("charts")
    assert not reply["answer"].get("source_ids")
    assert reply["research_trail"]["read_public_count"]==0

def test_generic_official_table_comparison_requires_identical_measure_and_scope():
    q="Compare the number of reported cases by province in 2024, bar chart."
    source={"id":"WEB-OFFICIAL","type":"PUBLIC_OFFICIAL","read_status":"READ","url":"https://example.go.id/statistics","excerpt":"[Table 1 row 2] Province | Reported cases 2024 | Unit :: East | 130 | cases\n[Table 1 row 3] Province | Reported cases 2024 | Unit :: West | 100 | cases"}
    answer={"body":"Reported cases differ by province. [[WEB-OFFICIAL]]","table":{"title":"Reported cases 2024","columns":["Province","Reported cases 2024"],"rows":[["East","130 [[WEB-OFFICIAL]]"],["West","100 [[WEB-OFFICIAL]]"]]}}
    chart=charts.official_column_chart(answer,[source],q,"English")[0]
    assert chart["type"]=="bar" and [p["value"] for p in chart["points"]]==[130,100]
    assert not charts.official_column_chart(answer,[{**source,"excerpt":source["excerpt"].replace("West | 100 | cases","West | 100 | people")}],q,"English")
    assert not charts.official_column_chart(answer,[{**source,"excerpt":source["excerpt"].replace("West | 100","West | 999")}],q,"English")
    assert not charts.official_column_chart(answer,[{**source,"read_status":"SNIPPET_ONLY"}],q,"English")
