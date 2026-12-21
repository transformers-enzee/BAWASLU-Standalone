"""Regression for the reported Indonesian SmartRadar QA question.

Real project and candidate selectors on an isolated ORM database. All content
is synthetic, no production queries, provider collection, or model calls.
"""
import json
import uuid
from types import SimpleNamespace
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.db import Base
from app.models import (MonitoringCampaign, CampaignEvidence, EvidenceAssessment,
                        SocialListeningRun, SocialListeningResult, WatchlistItem,
                        SourceAccount, WatchlistAccountEvidence)
from app.dania import api, engine, radar, web
from app import officer_sentiment, governance_persistence, candidate_registry, jurisdiction_review

QUESTION = "Analisis dan rangkum percakapan publik utama yang dikumpulkan dalam proyek Social Listening BAWASLU."
ACTOR = {"id":"1","name":"Fixture","role":"Provincial Analyst","status":"Active",
         "geographic_scope":"Province","province":"Jawa Barat",
         "permissions":{"view_intelligence": True}}

@pytest.fixture
def fixture():
    db_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(db_engine)
    with Session(db_engine) as db:
        def campaign(name, province):
            row = MonitoringCampaign(name=name, created_by="1", province=province,
                                     status="ACTIVE", primary_keywords_json='["pemilu"]')
            db.add(row); db.flush()
            return row
        def watchlist(name, province, handle):
            w = WatchlistItem(name=name, type="Candidate", province=province, status="Active")
            db.add(w); db.flush()
            a = SourceAccount(watchlist_id=w.id, platform="instagram", handle=handle,
                              province=province, url="https://instagram.com/"+handle)
            db.add(a); db.flush()
            return w, a
        def post(text, province, slug, handle="news"):
            run = SocialListeningRun(query_json=json.dumps({"province":province}), status="COMPLETED")
            db.add(run); db.flush()
            row = SocialListeningResult(run_id=run.id, text_content=text, platform="instagram",
                     content_type="post", observed_handle=handle, published_at="2026-12-01",
                     canonical_url="https://example.invalid/post/"+slug)
            db.add(row); db.flush()
            return row
        def link(c, r, relevance=None):
            db.add(CampaignEvidence(campaign_id=c.id,result_id=r.id))
            if relevance:
                db.add(EvidenceAssessment(campaign_id=c.id,result_id=r.id, model_version="SYNTHETIC",
                    relevance_label=relevance,sentiment="NEUTRAL",topic_labels_json='["Netralitas"]'))
        c1=campaign("Synthetic Project One","Jawa Barat")
        c2=campaign("Synthetic Project Two","Jawa Barat")
        hidden=campaign("Synthetic Hidden Project","Jawa Timur")
        w1,a1=watchlist("Synthetic Candidate One","Jawa Barat","candidateone")
        w2,a2=watchlist("Synthetic Candidate Two","Jawa Barat","candidatetwo")
        hidden_w,hidden_a=watchlist("Synthetic Hidden Candidate","Jawa Timur","hidden")
        one=post("Petugas mendiskusikan netralitas ASN.","Jawa Barat","one")
        duplicate=post(one.text_content,"Jawa Barat","one")
        two=post("Warga membahas akses TPS dan hak pilih.","Jawa Barat","two")
        irrelevant=post("Resep kue untuk acara keluarga.","Jawa Barat","irrelevant")
        outside=post("Hidden provincial evidence.","Jawa Timur","hidden","hidden")
        own=post("Jadwal kegiatan warga.","Jawa Barat","own","candidateone")
        related=post("Media melaporkan Synthetic Candidate Two dalam debat.","Jawa Barat","related")
        link(c1,one,"RELEVANT"); link(c1,duplicate,"RELEVANT")
        link(c2,two) # unassessed actual capture still matters
        link(c2,irrelevant,"NOT_RELEVANT"); link(hidden,outside,"RELEVANT")
        db.add(WatchlistAccountEvidence(account_id=a1.id,result_id=own.id))
        db.add(WatchlistAccountEvidence(account_id=hidden_a.id,result_id=outside.id))
        db.commit()
        yield db, {k: str(v.id) for k,v in locals().copy().items() if isinstance(v,(SocialListeningResult,MonitoringCampaign,WatchlistItem))}
    db_engine.dispose()

def test_reported_question_uses_real_saved_project_and_watchlist_data(fixture):
    db, ids=fixture
    assert radar.retrieval_terms(QUESTION)==set()
    rows,warnings=radar.collect(db, ACTOR, QUESTION, {"smartRadar":True})
    assert not warnings, warnings
    assert rows[0]["type"]=="SAVED_RADAR_SUMMARY"
    assert "2 project(s), 2 watchlist(s) checked" in rows[0]["excerpt"]
    assert "4 matched source groups" in rows[0]["excerpt"]
    assert "1 additional matching captures grouped" in rows[0]["excerpt"]
    original={x["id"] for x in rows[1:]}
    assert {"SOCIAL-"+ids[k] for k in ("two","own","related")} <= original
    assert original.intersection({"SOCIAL-"+ids["one"],"SOCIAL-"+ids["duplicate"]})
    assert not original.intersection({"SOCIAL-"+ids["outside"],"SOCIAL-"+ids["irrelevant"]})
    assert "OWN_POST" in next(x["excerpt"] for x in rows if x["id"]=="SOCIAL-"+ids["own"])
    assert "THIRD_PARTY_MENTION" in next(x["excerpt"] for x in rows if x["id"]=="SOCIAL-"+ids["related"])
    assert "not legal determinations" in rows[0]["excerpt"]
    assert "Hidden" not in str(rows)
    assert not db.new and not db.dirty and not db.deleted

def test_specific_topic_scope_and_profile_metadata(fixture):
    db, ids=fixture
    rows,_=radar.collect(db, ACTOR, "Analisis SmartRadar netralitas ASN", {"smartRadar":True})
    assert len([r for r in rows if r["type"]=="SAVED_SOCIAL"])==1
    assert "4 matched source groups" not in rows[0]["excerpt"]
    rows,_=radar.collect(db, ACTOR, "List registered accounts in all watchlists", {"smartRadar":True})
    profiles=[x for x in rows if x["type"]=="SAVED_RADAR_PROFILE"]
    assert len(profiles)==2
    assert "candidateone" in str(profiles) and "candidatetwo" in str(profiles)
    assert "hidden" not in str(profiles).lower()
    assert all("not evidence" in x["excerpt"] for x in profiles)

def test_fresh_summary_invokes_retrieval_and_real_evidence_reaches_dania_model(fixture,monkeypatch):
    db,ids=fixture
    from app.dania.knowledge import api as knowledge_api
    monkeypatch.setattr(api,"profile",lambda *a:ACTOR)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(web,"research",lambda *a:pytest.fail("SmartRadar-only must not use WWW"))
    monkeypatch.setenv("OPENAI_API_KEY","")
    called=[]
    def generate(cfg, history, sources, *args):
        called.extend(sources)
        summary=next(r for r in sources if r["type"]=="SAVED_RADAR_SUMMARY")
        evidence=next(r for r in sources if r["id"]=="SOCIAL-"+ids["two"])
        return {"body":f"**Empat kelompok percakapan tersimpan.** [[{summary['id']}]] Warga membahas akses TPS dan hak pilih. [[{evidence['id']}]]",
                "source_ids":[summary["id"],evidence["id"]]}, "COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*a:(raw,status,[]))
    monkeypatch.setattr(engine,"repair_answer_language",lambda raw,*a:raw)
    monkeypatch.setattr(api.persistence,"auto_append",lambda *a:{"status":"NOT_SAVED"})
    response=api.chat({"question":"Ringkas percakapan publik utama dari Social Listening BAWASLU",
                       "sourceMode":"SMARTRADAR_ONLY","conversationId":str(uuid.uuid4())},
                       SimpleNamespace(id=1),db)
    assert called
    assert response["research_trail"]["saved_count"]>=5
    assert "akses TPS" in response["answer"]["body"]
    assert "SOCIAL-"+ids["two"] in response["answer"]["source_ids"]
    assert "Tidak ada catatan" not in response["answer"]["body"]

def test_mixed_monitoring_public_query_excludes_internal_names_and_ids():
    query=radar.public_context_query("Analyze SmartRadar watchlist SECRET NAME SOCIAL-123 for netralitas ASN")
    assert "ASN neutrality" in query and "SECRET" not in query and "123" not in query

def test_default_web_access_does_not_opt_in_to_monitoring(monkeypatch):
    from app.dania.knowledge import api as knowledge_api
    from fastapi import HTTPException
    monkeypatch.setattr(api,"profile",lambda *a:ACTOR)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(api,"saved_research",lambda *a:pytest.fail("No implicit SmartRadar opt-in"))
    monkeypatch.setattr(web,"research",lambda *a:pytest.fail("Private operational request must not go to public search"))
    with pytest.raises(HTTPException) as exc:
        api.chat({"question":QUESTION,"sourceMode":"WEB_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=1),object())
    assert exc.value.status_code==422


def test_optional_dashboard_failure_does_not_drop_authorized_raw_captures(fixture,monkeypatch):
    from app import campaigns, registry
    db, ids=fixture
    old_campaign=campaigns.campaign_action
    old_registry=registry.registry_action
    def campaign(db,g,action,data,id=None):
        if action in {"listCampaigns","campaignCapturedPosts"}:
            raise RuntimeError("Synthetic optional view failure")
        return old_campaign(db,g,action,data,id)
    def watch(db,g,action,data,id=None):
        if action=="list":
            raise RuntimeError("Synthetic optional view failure")
        return old_registry(db,g,action,data,id)
    monkeypatch.setattr(campaigns,"campaign_action",campaign)
    monkeypatch.setattr(registry,"registry_action",watch)
    rows,warnings=radar.collect(db,ACTOR,QUESTION,{"smartRadar":True})
    assert "4 matched source groups" in rows[0]["excerpt"]
    assert any("without optional dashboard enrichment" in w for w in warnings)
    assert "Hidden" not in str(rows)
    assert "SOCIAL-"+ids["two"] in {x["id"] for x in rows}


def test_real_pagination_in_both_project_and_candidate_feeds(fixture):
    db,ids=fixture
    # 205 additional project captures and 53 own-account posts require two
    # pages from both real selectors; the model receives an aggregate, not
    # all raw rows. New records are entirely synthetic.
    run=SocialListeningRun(query_json='{"province":"Jawa Barat"}',status="COMPLETED")
    db.add(run); db.flush()
    for i in range(205):
        r=SocialListeningResult(run_id=run.id,text_content=f"Synthetic polling question {i}",platform="instagram",
                    canonical_url=f"https://example.invalid/paged/{i}",content_type="post",published_at="2026-12-01")
        db.add(r); db.flush()
        db.add(CampaignEvidence(campaign_id=int(ids["c2"]),result_id=r.id))
    for i in range(53):
        db.add(SocialListeningResult(run_id=run.id,text_content=f"Synthetic own source {i}",platform="instagram",
                    observed_handle="candidateone",canonical_url=f"https://instagram.com/p/syntheticqa{i}/",
                    content_type="post",published_at="2026-12-01"))
    db.commit()
    rows,warnings=radar.collect(db,ACTOR,QUESTION,{"smartRadar":True})
    assert not warnings, warnings
    assert "262 matched source groups" in rows[0]["excerpt"]
    assert "OWN_POST: 54" in rows[0]["excerpt"]
    assert len(rows)==1+radar.MAX_EXAMPLES


COMPOSITE_2027 = (
    "Summarize the monitored posts from BAWASLU Project ID 1 only. "
    "Exclude all other projects and watchlists. Show the total posts, "
    "relevance classifications, sentiment distribution, and main topics "
    "based on existing AI assessments."
)


def test_project_only_composite_summary_2027_uses_existing_assessments(fixture):
    from app.dania import sentiment
    db, ids = fixture
    q=COMPOSITE_2027.replace("Project ID 1", "Project ID "+ids["c1"])
    assert sentiment.multifaceted_radar_request(q)
    assert radar.assessment_overview_requested(q)
    rows,warnings=radar.collect(db, ACTOR, q,
                                {"smartRadar":True,"assessment_intent":True})
    assert rows and rows[0]["type"]=="SAVED_RADAR_SUMMARY"
    excerpt=rows[0]["excerpt"]
    assert "1 project(s), 0 watchlist(s) checked" in excerpt
    assert "RELEVANT: 1" in excerpt
    assert "NEUTRAL: 1" in excerpt
    assert "Netralitas: 1" in excerpt
    assert "Synthetic Project Two" not in str(rows)
    assert "Synthetic Candidate" not in str(rows)
    assert "SOCIAL-"+ids["two"] not in {x["id"] for x in rows}
    assert all(r["type"] in {"SAVED_RADAR_SUMMARY","SAVED_SOCIAL","SAVED_INTELLIGENCE"} for r in rows)
    assert not any("date" in w.lower() for w in warnings)


def test_2027_composite_summary_routes_to_regular_dania_synthesis(fixture,monkeypatch):
    from app.dania import sentiment
    from app.dania.knowledge import api as knowledge_api
    db,ids=fixture
    q=COMPOSITE_2027.replace("Project ID 1", "Project ID "+ids["c1"])
    monkeypatch.setattr(api,"profile",lambda *a:ACTOR)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(web,"research",lambda *a:pytest.fail("SmartRadar-only cannot read WWW"))
    monkeypatch.setattr(sentiment,"answer",lambda *a:pytest.fail("Composite question hijacked into sentiment-only route"))
    monkeypatch.setattr(engine,"ensure_general_answer_quality",lambda raw,status,*a:(raw,status,[]))
    monkeypatch.setattr(engine,"repair_answer_language",lambda raw,*a:raw)
    monkeypatch.setattr(api.persistence,"auto_append",lambda *a:{"status":"NOT_SAVED"})
    observed=[]
    def generate(cfg,history,sources,*args):
        observed.extend(sources)
        summary=next(s for s in sources if s["type"]=="SAVED_RADAR_SUMMARY")
        return {"body":"Project assessment overview. [["+summary["id"]+"]]",
                "source_ids":[summary["id"]]},"COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    monkeypatch.setenv("OPENAI_API_KEY","")
    result=api.chat({"question":q,"sourceMode":"SMARTRADAR_ONLY",
                     "conversationId":str(uuid.uuid4())},SimpleNamespace(id=1),db)
    assert observed
    assert "Recorded relevance classifications" in next(
        x["excerpt"] for x in observed if x["type"]=="SAVED_RADAR_SUMMARY")
    assert "dates could not be interpreted" not in result["answer"]["body"]
    assert "Project assessment overview" in result["answer"]["body"]
    assert result["research_trail"]["saved_count"]>=2
