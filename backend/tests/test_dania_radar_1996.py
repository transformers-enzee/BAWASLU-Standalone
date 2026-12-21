"""Synthetic QA for DANIA-only source routing, paging and analysis."""
from types import SimpleNamespace
import pytest
from app.dania import radar, web, engine, api
from app.dania.knowledge import chat, public_plan
from app import campaigns, registry, domain

GRANT={"id":1,"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide"}

def saved(id,text,**kw):
    return {"id":str(id),"text_content":text,"canonical_url":"https://example.invalid/post/"+str(id),
            "platform":"test","published_at":"2026-01-01","sentiment":"NEUTRAL",**kw}


def test_all_project_and_watchlist_pages_scanned_and_duplicates_grouped(monkeypatch):
    events=[]
    project_row=saved(1,"Synthetic netralitas issue one.",relevance_label="RELEVANT",
                     is_flagged=True,potential_issues=[{"category_name":"Synthetic topic"}])
    second=dict(project_row,id="2")
    distinct=saved(3,"Synthetic netralitas issue two.",relevance_label="RELEVANT")
    def campaign(db,g,action,data,id=None):
        assert g is GRANT
        events.append((action,data,id))
        if action=="listCampaigns":
            return {"campaigns":[{"id":"1","name":"Project Alpha","status":"ACTIVE"},
                                  {"id":"2","name":"Project Beta","status":"ACTIVE"}],"total":2}
        if action=="campaignIntelligenceInbox":
            if data["campaign_id"]=="1":
                if not data["cursor"]:return {"findings":[project_row],"pagination":{"has_more":True,"next_cursor":"7"}}
                return {"findings":[second],"pagination":{"has_more":False}}
            return {"findings":[distinct],"pagination":{"has_more":False}}
        if action=="campaignCapturedPosts":
            if id=="1" and data["page"]==1:return {"evidence":[project_row],"total":201,"has_more":True}
            if id=="1":return {"evidence":[saved(4,"Synthetic unrelated gardening.")],"total":201,"has_more":False}
            return {"evidence":[distinct],"total":1,"has_more":False}
        raise AssertionError(action)
    def watch(db,g,action,data,id=None):
        assert g is GRANT
        events.append((action,data,id))
        if action=="list":return {"items":[{"id":"8","name":"Candidate One","type":"Candidate"},
                                           {"id":"9","name":"Watchlist Two","type":"Topic"}]}
        if action=="independentWatchlistFeed":
            if data["page"]==1:return {"posts":[dict(project_row,text=project_row["text_content"],relation="OWN_POST")],"total":51}
            return {"posts":[saved(5,"Synthetic netralitas concern.",relation="THIRD_PARTY_MENTION")],"total":51}
        if action=="watchlistCapturedFeed":return {"posts":[saved(6,"Synthetic netralitas concern distinct.",relation="THIRD_PARTY_MENTION")],"total":1}
        raise AssertionError(action)
    monkeypatch.setattr(campaigns,"campaign_action",campaign)
    monkeypatch.setattr(registry,"registry_action",watch)
    monkeypatch.setattr(domain,"list_intelligence",lambda *a:[])
    rows,warnings=radar.collect(object(),GRANT,"Analyze SmartRadar netralitas",{"smartRadar":True})
    assert not warnings
    assert rows[0]["type"]=="SAVED_RADAR_SUMMARY"
    assert "2 project(s), 2 watchlist(s) checked" in rows[0]["excerpt"]
    assert "4 matched source groups" in rows[0]["excerpt"]
    assert "1 additional matching captures grouped" in rows[0]["excerpt"]
    assert "1 groups carry preliminary flags" in rows[0]["excerpt"]
    assert "not legal determinations" in rows[0]["excerpt"]
    assert {r["id"] for r in rows[1:]}=={"SOCIAL-1","SOCIAL-3","SOCIAL-5","SOCIAL-6"}
    assert "Watchlist: Candidate One" in next(r["excerpt"] for r in rows if r["id"]=="SOCIAL-1")
    assert any(a=="independentWatchlistFeed" and d.get("page")==2 for a,d,i in events)
    assert any(a=="campaignIntelligenceInbox" and d.get("cursor")=="7" for a,d,i in events)
    assert any(a=="campaignCapturedPosts" and d.get("page")==2 for a,d,i in events)


def test_smart_radar_partial_scan_and_no_fake_web_substitution(monkeypatch):
    monkeypatch.setattr(radar,"MAX_PAGES",1)
    def campaign(db,g,a,d,id=None):
        if a=="listCampaigns":return {"campaigns":[{"id":"1","name":"Project One"}],"total":1}
        return {"evidence":[saved(7,"Synthetic source netralitas")],"total":201}
    monkeypatch.setattr(campaigns,"campaign_action",campaign)
    def watch(db,g,a,d,id=None):
        if a=="list":return {"items":[{"id":"8","name":"Candidate One","type":"Candidate"}]}
        return {"posts":[saved(7,"Synthetic source netralitas")],"total":51}
    monkeypatch.setattr(registry,"registry_action",watch)
    monkeypatch.setattr(domain,"list_intelligence",lambda *a:[])
    rows,warnings=radar.collect(object(),GRANT,"SmartRadar netralitas",{"smartRadar":True})
    assert any("limit reached" in w for w in warnings)
    assert any("Not all authorized watchlists" in w for w in warnings)
    assert "Coverage: partial" in rows[0]["excerpt"]
    assert "No relevant authorized SmartRadar" in engine.no_radar_evidence({"question":"Show SmartRadar findings","response_language":"English"})["body"]


@pytest.mark.parametrize("question,country",[
    ("Explain election laws in Malaysia","malaysia"),
    ("Bagaimana prosedur pemilihan umum di Singapura?","singapura"),
    ("What is the British electoral legislation?","british"),
    ("Apakah undang-undang pengundian di Australia?","australia"),
])
def test_foreign_legal_question_routes_authoritative_country_sources(question,country):
    assert web.foreign_jurisdiction(question)==country
    assert web.international_sources_requested(question)

def test_bawaslu_question_stays_official_first_but_allows_worldwide_support():
    q="Jelaskan peraturan Bawaslu dan tugas pengawasan Pemilihan."
    assert not web.international_sources_requested(q)
    assert web.general_www_sources_allowed(q)
    assert web.indonesia_primary_topic(q)
    assert web.bawaslu_official_question(q)
    assert not web.foreign_jurisdiction("Explain tourism in Malaysia.")


def test_scenario_followups_require_authorized_semantic_context_and_preserve_fixed_topic():
    q="Jika saksi mengajukan keberatan saat penghitungan suara, apa langkah pengawas?"
    assert chat.semantic_candidate(q)
    prior={"question":"Berdasarkan Synthetic.pdf, jelaskan kerawanan penghitungan suara dalam Pemilihan.","web_topic":public_plan.POLLING_RISK_REGIONAL}
    assert chat.pdf_public_query(q,[{"filename":"Synthetic.pdf"}],prior)==public_plan.POLLING_RISK_REGIONAL
    assert chat.pdf_public_query(q+" Gunakan PDF saja, jangan gunakan WWW.",[{"filename":"Synthetic.pdf"}],prior) is None
    assert not chat.semantic_candidate("What is the weather forecast?")


def test_mixed_context_budget_retains_radar_and_public_sources():
    summary={"id":"RADAR-SUMMARY-X","type":"SAVED_RADAR_SUMMARY","read_status":"SAVED_SNAPSHOT","excerpt":"Synthetic summary"}
    saved_rows=[{"id":f"SOCIAL-{i}","type":"SAVED_SOCIAL","read_status":"SAVED_SNAPSHOT","excerpt":"Synthetic saved"} for i in range(24)]
    public=[{"id":f"WEB-TEST-{i}","type":"PUBLIC_REPORT","read_status":"READ","excerpt":"Synthetic public"} for i in range(24)]
    combined=api.source_mode_filter(public+[summary]+saved_rows,"WEB_SMARTRADAR",[])
    assert combined[0]["id"]==summary["id"]
    model=engine.model_sources({"question":"Compare findings"},combined)
    assert any(x["type"]=="SAVED_RADAR_SUMMARY" for x in model)
    assert sum(x["type"]=="SAVED_SOCIAL" for x in model)>=15
    assert sum(x["type"]=="PUBLIC_REPORT" for x in model)>=15
    assert all(r["type"]=="PUBLIC_REPORT" for r in api.source_mode_filter(combined,"WEB_ONLY",[]))
    assert all(r["type"].startswith("SAVED_") for r in api.source_mode_filter(combined,"SMARTRADAR_ONLY",[]))


def test_smart_only_without_saved_data_does_not_search_or_generate(monkeypatch):
    import uuid
    from app.dania.knowledge import api as knowledge_api
    monkeypatch.setattr(api,"profile",lambda *a:GRANT)
    monkeypatch.setattr(knowledge_api,"knowledge_enabled",lambda:False)
    monkeypatch.setattr(api,"saved_research",lambda *a:([],["No authorized matching records."]))
    def forbidden(*a,**kw):
        pytest.fail("SmartRadar-only empty scan must not substitute public search or model speculation")
    monkeypatch.setattr(web,"research",forbidden)
    monkeypatch.setattr(engine,"generate",forbidden)
    response=api.chat({"question":"Analyze SmartRadar findings","sourceMode":"SMARTRADAR_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=12345),object())
    assert "No relevant authorized SmartRadar monitoring records" in response["answer"]["body"]
    assert response["research_trail"]["saved_count"]==0
    assert not response["answer"]["source_ids"]


def test_unauthorized_smart_radar_does_not_call_existing_selectors(monkeypatch):
    def denied(*a,**kw):pytest.fail("Unauthorized request reached a saved source selector")
    monkeypatch.setattr(campaigns,"campaign_action",denied)
    monkeypatch.setattr(registry,"registry_action",denied)
    monkeypatch.setattr(domain,"list_intelligence",denied)
    rows,warnings=radar.collect(object(),{"status":"Inactive"},"SmartRadar",{"smartRadar":True})
    assert rows==[] and warnings
