"""Mixed-mode regression with the existing real database selectors.

All data are synthetic, scoped to isolated ORM fixtures. No public network,
provider crawl, assessment jobs, or production database writes.
"""
import uuid
from types import SimpleNamespace
import pytest
from app.dania import api,engine,radar,web,mixed_sources
from test_dania_radar_1997 import fixture, ACTOR

QUESTION="Analyze and summarize the main public conversations collected in all Social Listening projects and watchlists and integrate relevant official WWW sources."
TOPIC="Compare public reporting about civil servant neutrality with authorized SmartRadar monitoring records."
PUBLIC={"id":"WEB-SYNTHETIC-OFFICIAL","type":"PUBLIC_OFFICIAL","read_status":"READ","title":"Synthetic public guidance",
        "url":"https://example.invalid/public","excerpt":"Synthetic official guidance describes independent monitoring verification.","basis":"LIVE_PUBLIC_LOOKUP"}

def capture(db,q=QUESTION):
    return radar.collect(db,ACTOR,q,{"smartRadar":True,"mixed_mode":True})

def test_mixed_request_bilingual_topic_and_both_actual_authorized_feeds(fixture):
    db,ids=fixture
    assert radar.mixed_query_terms(QUESTION)==set()
    assert "netralitas" in radar.mixed_query_terms(TOPIC)
    rows,warnings=capture(db)
    assert rows[0]["type"]=="SAVED_RADAR_SUMMARY"
    assert rows[0]["monitoring_stats"]["matched_groups"]==4
    assert rows[0]["monitoring_stats"]["projects"]==2
    assert rows[0]["monitoring_stats"]["watchlists"]==2
    sources={r["id"] for r in rows}
    assert {"SOCIAL-"+ids[k] for k in ("two","own","related")}<=sources
    assert not {"SOCIAL-"+ids[k] for k in ("outside","irrelevant")}&sources
    assert "Hidden" not in str(rows)
    selected,_=capture(db,TOPIC)
    assert len([r for r in selected if r["type"]=="SAVED_SOCIAL"])==1
    assert "netralitas ASN" in str(selected)
    assert not db.new and not db.dirty and not db.deleted

def test_mixed_does_not_replace_unmatched_topic_or_unauthorized_scope(fixture):
    db,ids=fixture
    rows,warnings=capture(db,"Analyze SmartRadar monitoring records about volcanic eruptions in Iceland.")
    assert not any(r["type"] in mixed_sources.MONITORING for r in rows)
    assert any("No matching saved monitoring" in w for w in warnings)
    rows,warnings=capture(db,"Analyze Social Listening project "+ids["hidden"]+" and official public sources.")
    assert not any(r["type"] in mixed_sources.MONITORING for r in rows)
    assert any("unavailable within authorized scope" in w for w in warnings)

def test_mixed_lightweight_project_read_survives_optional_dashboard_failure(fixture,monkeypatch):
    from app import campaigns
    db,ids=fixture
    original=campaigns.campaign_action
    def fail_optional(db,g,a,data,id=None):
        if a in ("listCampaigns","campaignCapturedPosts","campaignIntelligenceInbox"):
            raise RuntimeError("Synthetic enrichment failure")
        return original(db,g,a,data,id)
    monkeypatch.setattr(campaigns,"campaign_action",fail_optional)
    rows,warnings=capture(db)
    assert rows[0]["monitoring_stats"]["matched_groups"]==4
    assert rows[0]["monitoring_stats"]["relevant_groups"]>=1
    assert rows[0]["monitoring_stats"]["partial"]
    assert "Netralitas" in str(rows)
    assert "Hidden" not in str(rows)
    assert any("assessed inbox" in w for w in warnings)

def setup_api(monkeypatch):
    from app.dania.knowledge import api as kd
    monkeypatch.setattr(api,"profile",lambda *_:ACTOR)
    monkeypatch.setattr(kd,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(api.persistence,"auto_append",lambda *a:{"status":"NOT_SAVED"})
    monkeypatch.setenv("OPENAI_API_KEY","synthetic")
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*a:(raw,status,[]))
    monkeypatch.setattr(engine,"general_quality_issues",lambda *a:[])
    monkeypatch.setattr(engine,"review_scope",lambda *a:{"status":"COMPLETE","items":[],"missing_requests":[]})
    monkeypatch.setattr(engine,"repair_answer_language",lambda raw,*a:raw)

def call(db,q=QUESTION):
    return api.chat({"question":q,"sourceMode":"WEB_SMARTRADAR","conversationId":str(uuid.uuid4())},SimpleNamespace(id=927011),db)

def integrated(sources):
    summary=next(r for r in sources if r["type"]=="SAVED_RADAR_SUMMARY")
    post=next(r for r in sources if r["type"]=="SAVED_SOCIAL")
    public=next((r for r in sources if r["type"]=="PUBLIC_OFFICIAL"),None)
    body=f"Authorized saved conversations contain actual captured evidence. [[{summary['id']}]] [[{post['id']}]]"
    if public:body+=f" Public guidance provides a separate verification context. [[{public['id']}]]"
    return {"title":"Monitoring evidence","body":body,"draft":"","table":{},"source_ids":[summary["id"],post["id"]]+([public["id"]] if public else [])},"COMPLETE"

def test_real_mixed_api_integrates_both_sources_and_repairs_omission(fixture,monkeypatch):
    db,ids=fixture;setup_api(monkeypatch)
    queries=[]
    def public(q,*a):
        queries.append(q)
        return {"status":"READ_SOURCES_AVAILABLE","sources":[PUBLIC],"attempts":[],"as_of":"2026-12-17"}
    monkeypatch.setattr(web,"research",public)
    calls=[]
    def generate(cfg,hist,sources,*a):
        calls.append(cfg)
        assert any(r["type"]=="SAVED_SOCIAL" for r in sources)
        assert any(r["type"]=="PUBLIC_OFFICIAL" for r in sources)
        if len(calls)==1:
            return {"body":"Official public guidance provides context. [[WEB-SYNTHETIC-OFFICIAL]]","source_ids":[PUBLIC["id"]]},"COMPLETE"
        return integrated(sources)
    monkeypatch.setattr(engine,"generate",generate)
    out=call(db,TOPIC)
    assert queries and "ASN neutrality" in queries[0] and "authorized SmartRadar" not in queries[0]
    assert len(calls)==2
    assert out["research_trail"]["mixed_sources"]["status"]=="BOTH_CITED"
    assert out["research_trail"]["mixed_sources"]["monitoring_posts"]==1
    assert out["research_trail"]["mixed_sources"]["public_cited"]==1
    assert "SOCIAL-" in out["answer"]["body"] and "[[WEB-SYNTHETIC-OFFICIAL]]" in out["answer"]["body"]

def test_public_failure_does_not_prevent_real_saved_monitoring(fixture,monkeypatch):
    db,ids=fixture;setup_api(monkeypatch)
    def fail(*a):raise RuntimeError("synthetic WWW outage")
    monkeypatch.setattr(web,"research",fail)
    monkeypatch.setattr(engine,"generate",lambda cfg,hist,sources,*a:integrated(sources))
    out=call(db)
    assert out["research_trail"]["public_status"]=="RESEARCH_UNAVAILABLE"
    assert out["research_trail"]["mixed_sources"]["status"]=="PUBLIC_UNAVAILABLE"
    assert "SOCIAL-" in out["answer"]["body"]
    assert "No relevant readable public source" in out["answer"]["body"]

def test_model_omission_retains_actual_saved_counts_and_never_invents(fixture,monkeypatch):
    db,ids=fixture;setup_api(monkeypatch)
    monkeypatch.setattr(web,"research",lambda *a:{"status":"READ_SOURCES_AVAILABLE","sources":[PUBLIC],"attempts":[]})
    monkeypatch.setattr(engine,"generate",lambda *a:({"body":"Public guidance provides context. [[WEB-SYNTHETIC-OFFICIAL]]","source_ids":[PUBLIC["id"]]},"COMPLETE"))
    out=call(db)
    assert out["synthesis_status"]=="PARTIAL"
    assert "4 matching saved source groups" in out["answer"]["body"]
    assert "not unique incidents or confirmed violations" in out["answer"]["body"]
    assert "RADAR-SUMMARY-" in out["answer"]["body"]
    assert any(r["type"]=="SAVED_SOCIAL" for r in out["research_trail"]["sources"])

def test_registry_metadata_is_not_falsely_counted_as_monitoring():
    info={"id":"RADAR-WATCHLIST-1","type":"SAVED_RADAR_PROFILE","read_status":"SAVED_SNAPSHOT","excerpt":"Configuration only"}
    counts=mixed_sources.contribution({"body":"[[RADAR-WATCHLIST-1]]"},[PUBLIC,info])
    assert counts["monitoring_available"]==0
    assert counts["public_available"]==1
    assert mixed_sources.supported_monitoring_note([info],"English")==("",None)
    assert mixed_sources.contribution({"body":"Sources: [[WEB-SYNTHETIC-OFFICIAL]]"},[PUBLIC])["public_cited"]==0

def test_mixed_operational_context_never_sends_private_ids_or_names_to_web():
    assert radar.MIXED_OPERATIONAL.search("Compare internal monitoring data")
    assert not radar.MIXED_OPERATIONAL.search("Explain an internal combustion engine")
    q=radar.public_context_query("Compare internal monitoring data in watchlist SECRET-XYZ SOCIAL-999 about money politics")
    assert "vote buying" in q and "SECRET" not in q and "999" not in q
