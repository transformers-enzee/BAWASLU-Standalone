"""Offline DANIA monitoring contract tests; no provider, model or production DB."""
from types import SimpleNamespace

import pytest

from app.dania import monitoring, state


@pytest.fixture
def corpus(monkeypatch):
    from app import campaigns, registry
    grant = {"status": "Active", "geographic_scope": "Province", "province_code": "32"}
    calls = []
    db = SimpleNamespace(rollback=lambda: None)
    projects = [
        {"id": "10", "name": "Election oversight", "status": "Draft", "search_mode": "KEYWORDS"},
        {"id": "11", "name": "Archived test", "status": "Archived"},
        {"id": "12", "name": "Hidden candidate project", "status": "Draft", "candidate_project": {"type": "CANDIDATE_MONITORING"}},
    ]
    profiles = [{"id": "20", "name": "Example Public Profile", "candidate_aliases": ["Example Alias"],
                 "type": "Candidate", "status": "Active"}]
    accounts = [{"watchlist_id": "20", "platform": "tiktok"}]

    def campaign_action(session, principal, action, data, ident=None):
        assert session is db and principal is grant
        calls.append((action, data, ident))
        if action == "listCampaigns":
            return {"campaigns": projects, "total": len(projects)}
        assert action == "campaignCapturedPosts" and ident == "10"
        return {"total": 394, "evidence": [
            {"id": "30", "platform": "x", "text_content": "Synthetic public discussion",
             "canonical_url": "https://example.org/post/30", "published_at": "2026-12-12",
             "sentiment": "Neutral"}]}

    def registry_action(session, principal, action, data, ident=None):
        assert session is db and principal is grant
        calls.append((action, data, ident))
        if action == "list":
            assert data == {"view": "candidate_watchlist"}
            return {"items": profiles, "accounts": accounts}
        assert action == "independentWatchlistFeed" and ident == "20"
        assert not data.get("campaign_id")
        if data.get("relation") == "THIRD_PARTY_MENTION":
            return {"own_posts": 1, "related_posts": 1, "posts": [
                {"id": "31", "relation": "THIRD_PARTY_MENTION", "text": "Synthetic mention",
                 "url": "https://example.org/post/31", "published_at": "2026-12-13",
                 "match_method": "candidate_text_mention_unverified"}]}
        return {"own_posts": 1, "related_posts": 1, "posts": [
            {"id": "32", "relation": "OWN_POST", "text": "Synthetic public statement",
             "url": "https://example.org/post/32", "published_at": "2026-12-14",
             "match_method": "registered_account", "platform": "tiktok"}]}

    monkeypatch.setattr(campaigns, "campaign_action", campaign_action)
    monkeypatch.setattr(registry, "registry_action", registry_action)
    return db, grant, calls, projects, profiles


def test_project_scope_count_and_archive_filter(corpus):
    db, grant, calls, _, _ = corpus
    rows, warnings, handled = monitoring.collect(db, grant, "How many posts in the Election oversight project?",
                                                  today="2026-12-15")
    assert handled
    assert any(r["id"] == "SL-PROJECT-10" and "394" in r["excerpt"] for r in rows)
    assert any(r["id"] == "SL-10-30" and r["url"] == "https://example.org/post/30" for r in rows)
    assert not any(r["id"] in ("SL-PROJECT-11", "SL-PROJECT-12") for r in rows)
    assert not any(c[0] == "independentWatchlistFeed" for c in calls)
    assert any("bounded evidence samples" in w for w in warnings)


def test_alias_own_posts_mentions_and_date_range(corpus):
    db, grant, calls, _, _ = corpus
    rows, warnings, handled = monitoring.collect(db, grant, "Show Example Alias own posts and mentions in the last 7 days",
                                          today="2026-12-15")
    assert handled
    assert any(r["id"] == "CL-20-32" for r in rows)
    mention = next(r for r in rows if r["id"] == "CL-M-20-31")
    assert "candidate_text_mention_unverified" in mention["review_status"]
    assert mention["url"] == "https://example.org/post/31"
    feeds = [c for c in calls if c[0] == "independentWatchlistFeed"]
    assert {c[1]["relation"] for c in feeds} == {"OWN_POST", "THIRD_PARTY_MENTION"}
    assert any("date filtering covers the retrieved sample only" in w for w in warnings)
    assert any("All saved dates: 1" in r["excerpt"] for r in rows if r["id"] == "CL-OWN-20")


def test_unknown_profile_never_substitutes_an_individual(corpus):
    db, grant, calls, _, _ = corpus
    rows, warnings, handled = monitoring.collect(db, grant, "Summarize Unknown Person candidate listening own posts")
    assert handled
    assert not any(c[0] == "independentWatchlistFeed" for c in calls)
    assert any("No uniquely named" in w for w in warnings)


def test_unknown_quoted_project_no_substitution(corpus):
    db, grant, calls, _, _ = corpus
    rows, warnings, handled = monitoring.collect(db, grant, 'Summarize project "Unknown Project"')
    assert handled
    assert not any(c[0] == "campaignCapturedPosts" for c in calls)
    assert any("not found" in w for w in warnings)


def test_empty_authorized_registry_is_zero(corpus):
    db, grant, calls, projects, profiles = corpus
    projects.clear()
    profiles.clear()
    rows, _, handled = monitoring.collect(db, grant, "List monitoring projects and candidate watchlist")
    assert handled
    assert any(r["id"] == "CL-REGISTRY" and "profiles: 0" in r["excerpt"] for r in rows)
    assert any(r["id"] == "SL-PROJECTS" and "list: 0" in r["excerpt"] for r in rows)
    assert not any(c[0] in ("campaignCapturedPosts", "independentWatchlistFeed") for c in calls)


def test_source_mode_isolation(corpus):
    db, grant, _, _, _ = corpus
    rows, _, _ = monitoring.collect(db, grant, "Election oversight project posts")
    public = {"id": "W1", "type": "PUBLIC_WEB", "basis": "LIVE_PUBLIC_READ"}
    assert state.filter_evidence(rows + [public], "WEB_ONLY", set()) == [public]
    assert all(r["id"] != "W1" for r in state.filter_evidence(rows + [public], "SMARTRADAR_ONLY", set()))
    assert len(state.filter_evidence(rows + [public], "WEB_SMARTRADAR", set())) == len(rows) + 1


def test_candidate_followup_uses_allowed_prior_question(corpus):
    db, grant, calls, _, _ = corpus
    rows, _, handled = monitoring.collect(db, grant, "What about mentions?",
                                          prior_question="Show Example Alias own posts",
                                          today="2026-12-15")
    assert handled and any(r["id"] == "CL-M-20-31" for r in rows)
    assert any(c[0] == "independentWatchlistFeed" for c in calls)

def test_topic_filter_runs_against_saved_project_search(corpus):
    db, grant, calls, _, _ = corpus
    rows, _, handled = monitoring.collect(db, grant, "Show collected posts about money politics in the last 7 days", today="2026-12-15")
    assert handled
    search = next(c[1]["search"] for c in calls if c[0] == "campaignCapturedPosts")
    assert search["query"] == "money politics"
    assert (search["from"], search["to"]) == ("2026-12-09", "2026-12-15")


def test_actual_independent_feed_permissions_and_scope():
    import json
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import WatchlistItem, SourceAccount, SocialListeningRun, SocialListeningResult
    from app.officer_sentiment import OfficerSentimentCorrection
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            grant = {"id": "1", "name": "Fixture", "status": "Active", "role": "Provincial Administrator",
                     "geographic_scope": "Province", "province": "Jawa Barat",
                     "permissions": {"view_intelligence": True, "manage_watchlist": True}}
            profile = WatchlistItem(name="Example Person", type="Candidate", province="Jawa Barat", status="Active")
            other = WatchlistItem(name="Private Fixture", type="Candidate", province="Jawa Timur", status="Active")
            db.add_all([profile, other]); db.flush()
            db.add(SourceAccount(watchlist_id=profile.id, platform="instagram", handle="example",
                                url="https://instagram.com/example", province="Jawa Barat"))
            def source(province, content, handle, url):
                run = SocialListeningRun(query_json=json.dumps({"province": province}), status="COMPLETED")
                db.add(run); db.flush()
                row = SocialListeningResult(run_id=run.id, platform="instagram", content_type="post",
                         text_content=content, observed_handle=handle, canonical_url=url)
                db.add(row); db.flush()
                return row.id
            own = source("Jawa Barat", "Public update", "example", "https://instagram.com/p/own")
            mention = source("Jawa Barat", "Example Person spoke", "news", "https://instagram.com/p/mention")
            denied = source("Jawa Timur", "Example Person spoke", "example", "https://instagram.com/p/denied")
            db.commit()
            before = db.query(SocialListeningResult).count()
            rows, warnings, handled = monitoring.collect(db, grant, "Show Example Person own posts and related mentions")
            assert handled
            urls = {r.get("url") for r in rows}
            assert "https://instagram.com/p/own" in urls
            assert "https://instagram.com/p/mention" in urls
            assert "https://instagram.com/p/denied" not in urls
            assert "Private Fixture" not in str(rows)
            assert db.query(SocialListeningResult).count() == before
    finally:
        engine.dispose()


def test_screenshot_question_answers_directly_in_smartradar_only(corpus, monkeypatch):
    import uuid
    from app.dania import api
    from app.dania.knowledge import chat as knowledge_chat
    db, grant, calls, projects, _ = corpus
    projects.append({"id": "13", "name": "Second authorized fixture", "status": "Draft"})
    grant.update({"role": "Provincial Administrator", "province": "Jawa Barat",
                  "permissions": {"view_intelligence": True}})
    monkeypatch.setattr(api, "grant_for", lambda *args: grant)
    monkeypatch.setattr(knowledge_chat, "maybe_answer", lambda *args, **kwargs: None)
    def forbidden(*args, **kwargs):
        raise AssertionError("Exact monitoring inventory must not invoke web or AI generation")
    monkeypatch.setattr(api.web, "research", forbidden)
    monkeypatch.setattr(api.engine, "generate", forbidden)
    monkeypatch.setattr(api.engine, "ensure_general_answer_quality", forbidden)
    question = "How many Social Listening projects are available, and what are their names?"
    result = api.chat({"question": question, "sourceMode": "SMARTRADAR_ONLY",
                       "conversationId": str(uuid.uuid4())}, SimpleNamespace(id=41), db)
    assert "Available authorized Social Listening projects: 2." in result["answer"]["body"]
    assert "Election oversight" in result["answer"]["body"]
    assert "Second authorized fixture" in result["answer"]["body"]
    assert "Hidden candidate project" not in result["answer"]["body"]
    assert "Archived test" not in result["answer"]["body"]
    assert "[[SL-PROJECTS]]" in result["answer"]["body"]
    assert result["research_trail"]["read_public_count"] == 0
    assert result["research_trail"]["saved_count"] == 1
    assert result["research_trail"]["public_status"] == "NOT_SELECTED"
    assert not any(c[0] == "campaignCapturedPosts" for c in calls)


def test_inventory_distinguishes_empty_unavailable_and_truncated(corpus, monkeypatch):
    from app import campaigns
    db, grant, _, projects, _ = corpus
    question = "How many Social Listening projects are available, and what are their names?"
    projects.clear()
    rows, _, _ = monitoring.collect(db, grant, question, force=True)
    assert "projects: 0" in monitoring.inventory_answer(question, rows)["body"]
    def unavailable(*args):
        raise RuntimeError("synthetic database outage")
    monkeypatch.setattr(campaigns, "campaign_action", unavailable)
    rows, warnings, _ = monitoring.collect(db, grant, question, force=True)
    answer = monitoring.inventory_answer(question, rows)
    assert "could not be retrieved" in answer["body"]
    assert answer["source_ids"] == []
    assert any("project list unavailable" in w for w in warnings)
    monkeypatch.setattr(campaigns, "campaign_action", lambda *args: {
        "campaigns": [{"id": "10", "name": "Visible fixture"}], "total": 5})
    rows, _, _ = monitoring.collect(db, grant, question, force=True)
    assert "complete total is not verified" in monitoring.inventory_answer(question, rows)["body"]


def test_qa02_exact_project_count_uses_project_card_not_post_payload(corpus, monkeypatch):
    import uuid
    from app.dania import api
    from app.dania.knowledge import chat as knowledge_chat
    db, grant, calls, projects, _ = corpus
    projects[0].update(name="BAWASLU", evidence_count=123)
    projects.append({"id": "13", "name": "Second authorized fixture", "status": "Draft", "evidence_count": 456})
    grant.update({"role": "Provincial Administrator", "province": "Jawa Barat",
                  "permissions": {"view_intelligence": True}})
    monkeypatch.setattr(api, "grant_for", lambda *args: grant)
    monkeypatch.setattr(knowledge_chat, "maybe_answer", lambda *args, **kwargs: None)
    def forbidden(*args, **kwargs):
        raise AssertionError("Exact project count must not invoke public research or model")
    monkeypatch.setattr(api.web, "research", forbidden)
    monkeypatch.setattr(api.engine, "generate", forbidden)
    monkeypatch.setattr(api.engine, "ensure_general_answer_quality", forbidden)
    conversation = str(uuid.uuid4())
    def ask(question):
        return api.chat({"question": question, "sourceMode": "SMARTRADAR_ONLY",
                         "conversationId": conversation}, SimpleNamespace(id=42), db)
    first = ask("How many Social Listening projects are available, and what are their names?")
    assert "Available authorized Social Listening projects: 2." in first["answer"]["body"]
    result = ask("How many captured posts are available in the BAWASLU Social Listening project?")
    assert "Captured posts available in BAWASLU: **123**." in result["answer"]["body"]
    assert "[[SL-PROJECT-10]]" in result["answer"]["body"]
    assert "456" not in result["answer"]["body"]
    assert result["research_trail"]["read_public_count"] == 0
    assert result["research_trail"]["public_status"] == "NOT_SELECTED"
    assert not any(c[0] == "campaignCapturedPosts" for c in calls)
    projects[0]["evidence_count"] = 0
    zero = ask("How many captured posts are available in the BAWASLU Social Listening project?")
    assert "BAWASLU: **0**." in zero["answer"]["body"]
    unknown = ask("How many captured posts are available in the Unknown project?")
    assert "count could not be verified" in unknown["answer"]["body"]
    assert unknown["answer"]["source_ids"] == []


def test_qa02_does_not_substitute_unfiltered_count_for_filtered_query(corpus):
    db, grant, calls, projects, _ = corpus
    projects[0]["evidence_count"] = 987
    question = "How many captured posts in the Election oversight project in the last 7 days?"
    rows, _, _ = monitoring.collect(db, grant, question, today="2026-12-15", force=True)
    assert monitoring.inventory_answer(question, rows) is None
    search = next(c[1]["search"] for c in calls if c[0] == "campaignCapturedPosts")
    assert (search["from"], search["to"]) == ("2026-12-09", "2026-12-15")
    assert any("394" in r["excerpt"] for r in rows if r["id"] == "SL-PROJECT-10")


def test_smartradar_only_real_db_both_modules_reach_answer_model(monkeypatch):
    import json
    import uuid
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import (MonitoringCampaign, CampaignEvidence, WatchlistItem, SourceAccount,
                            SocialListeningRun, SocialListeningResult)
    from app.officer_sentiment import OfficerSentimentCorrection
    from app.dania import api, engine as reasoning, monitoring_read
    from app.dania.knowledge import chat as knowledge_chat
    db_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(db_engine)
    try:
        with Session(db_engine) as db:
            grant = {"id": "1", "name": "Fixture", "status": "Active", "role": "Provincial Administrator",
                     "geographic_scope": "Province", "province": "Jawa Barat",
                     "permissions": {"view_intelligence": True, "manage_watchlist": True}}
            project = MonitoringCampaign(name="BAWASLU", province="Jawa Barat", created_by="1")
            other_project = MonitoringCampaign(name="Private Project", province="Jawa Timur", created_by="2")
            profile = WatchlistItem(name="Example Person", type="Candidate", province="Jawa Barat", status="Active")
            db.add_all([project, other_project, profile]); db.flush()
            db.add(SourceAccount(watchlist_id=profile.id, platform="instagram", handle="example",
                                 url="https://instagram.com/example", province="Jawa Barat"))
            def source(province, text, handle, suffix, day):
                run = SocialListeningRun(query_json=json.dumps({"province": province}), status="COMPLETED")
                db.add(run); db.flush()
                row = SocialListeningResult(run_id=run.id, platform="instagram", content_type="post",
                      text_content=text, observed_handle=handle, canonical_url="https://instagram.com/p/" + suffix,
                      published_at=day)
                db.add(row); db.flush()
                return row
            social = source("Jawa Barat", "Synthetic oversight discussion about money politics", "news", "social", "2026-12-14")
            own = source("Jawa Barat", "Synthetic registered account public update", "example", "own", "2026-12-14")
            mention = source("Jawa Barat", "Synthetic report mentions Example Person", "news", "related", "2026-12-13")
            denied = source("Jawa Timur", "Example Person confidential fixture", "example", "denied", "2026-12-14")
            db.add_all([CampaignEvidence(campaign_id=project.id, result_id=social.id),
                        CampaignEvidence(campaign_id=project.id, result_id=denied.id),
                        CampaignEvidence(campaign_id=other_project.id, result_id=denied.id),
                        CampaignEvidence(campaign_id=project.id, result_id=own.id, match_method="WATCHLIST_ACCOUNT")])
            db.commit()
            from app.campaigns import campaign_action
            from app.registry import registry_action
            expected_project = campaign_action(db, grant, "campaignCapturedPosts", {"page":1,"page_size":50}, str(project.id))
            expected_candidate = registry_action(db, grant, "independentWatchlistFeed", {}, str(profile.id))
            projected = monitoring_read.project_posts(db, grant, str(project.id))
            assert projected["total"] == expected_project["total"] == 1
            assert {r["id"] for r in projected["evidence"]} == {r["id"] for r in expected_project["evidence"]}
            projected_cl = monitoring_read.candidate_posts(db, grant, str(profile.id))
            assert projected_cl["totals"]["OWN_POST"] == expected_candidate["own_posts"] == 1
            assert projected_cl["totals"]["THIRD_PARTY_MENTION"] == expected_candidate["related_posts"] == 1
            limited_cl = monitoring_read.candidate_posts(db, grant, str(profile.id), start="2026-12-14", end="2026-12-14")
            assert limited_cl["totals"] == {"OWN_POST": 1, "THIRD_PARTY_MENTION": 0}
            with pytest.raises(PermissionError):
                monitoring_read.project_posts(db, grant, str(other_project.id))
            monkeypatch.setattr(api, "grant_for", lambda *args: grant)
            monkeypatch.setattr(knowledge_chat, "maybe_answer", lambda *args, **kwargs: None)
            def forbidden(*args, **kwargs):
                raise AssertionError("No public research in SmartRadar only")
            monkeypatch.setattr(api.web, "research", forbidden)
            monkeypatch.setattr(api.persistence, "auto_append", lambda *args: {"status": "NOT_SAVED"})
            seen = []
            def generate(cfg, history, sources, *args):
                packet = reasoning.model_sources(cfg, sources)
                seen.extend(packet)
                ids = [s["id"] for s in packet if s["type"] == "SAVED_SOCIAL" and s["eligible"]]
                return {"title": "Synthetic monitoring summary", "body": "Saved public evidence: " +
                        " ".join("[[" + x + "]]" for x in ids), "draft": "",
                        "table": {"title": "", "columns": [], "rows": []},
                        "open_questions": [], "source_ids": ids, "follow_up_suggestions": []}, "COMPLETE"
            monkeypatch.setattr(api.engine, "generate", generate)
            monkeypatch.setattr(api.engine, "ensure_general_answer_quality", lambda raw,status,*args: (raw,status,[]))
            monkeypatch.setenv("OPENAI_API_KEY", "")
            answer = api.chat({"question": "Summarize BAWASLU Social Listening and Example Person Candidate Listening public posts and related mentions",
                               "sourceMode": "SMARTRADAR_ONLY", "conversationId": str(uuid.uuid4())},
                              SimpleNamespace(id=45), db)
            texts = " ".join(s["excerpt"] for s in seen if s["eligible"])
            assert "Synthetic oversight discussion" in texts
            assert "Synthetic registered account public update" in texts
            assert "Synthetic report mentions Example Person" in texts
            assert "confidential fixture" not in texts
            assert "Private Project" not in texts
            assert answer["research_trail"]["public_status"] == "NOT_SELECTED"
            assert answer["research_trail"]["read_public_count"] == 0
            assert len(answer["answer"]["source_ids"]) == 3
            assert db.query(SocialListeningResult).count() == 4
    finally:
        db_engine.dispose()


def test_qa07_all_twelve_own_posts_exclude_related_and_reach_review(corpus, monkeypatch):
    import uuid
    from app import registry
    from app.dania import api, engine
    from app.dania.knowledge import chat as knowledge_chat
    db, grant, calls, _, profiles = corpus
    profiles[0]["name"] = "Example Public Profile"
    original = registry.registry_action
    def feed(session, principal, action, data, ident=None):
        if action != "independentWatchlistFeed":
            return original(session, principal, action, data, ident)
        calls.append((action, data, ident))
        assert data["relation"] == "OWN_POST"
        return {"own_posts": 12, "related_posts": 262, "posts": [
            {"id": str(100+i), "relation":"OWN_POST", "text":"Synthetic own activity "+str(i),
             "url":"https://example.org/post/"+str(i), "published_at":"2026-11-"+str(i+1).zfill(2),
             "platform":"tiktok"} for i in range(12)]}
    monkeypatch.setattr(registry, "registry_action", feed)
    grant.update({"role":"Provincial Administrator","permissions":{"view_intelligence":True}})
    monkeypatch.setattr(api,"grant_for",lambda *a:grant)
    monkeypatch.setattr(knowledge_chat,"maybe_answer",lambda *a,**k:None)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-offline-key")
    def forbidden(*a,**k):
        raise AssertionError("Public research is not permitted")
    monkeypatch.setattr(api.web,"research",forbidden)
    reviewed=[]
    def generate(cfg, history, sources, *a):
        packet=engine.model_sources(cfg,sources)
        originals=[s for s in packet if s["type"]=="SAVED_SOCIAL" and s["eligible"]]
        if originals:
            reviewed.extend(s["id"] for s in originals)
            return {"title":"Batch","body":"Reviewed synthetic posts","draft":"",
                    "table":{"title":"Records","columns":["Source ID","Relevant finding"],
                             "rows":[[s["id"],s["excerpt"]] for s in originals]},
                    "open_questions":[],"follow_up_suggestions":[],"source_ids":[]}, "COMPLETE"
        assert cfg["monitoring_batch_synthesis"]
        assert any("CL-20-111" in s["excerpt"] for s in packet)
        return {"title":"Own posts","body":"Synthetic activity summary [[SR-BATCH-1]]","draft":"",
                "table":{"title":"","columns":[],"rows":[]},"open_questions":[],
                "source_ids":["SR-BATCH-1"],"follow_up_suggestions":[]}, "COMPLETE"
    monkeypatch.setattr(api.engine,"generate",generate)
    result=api.chat({"question":"Analyze all 12 own-account posts collected for Example Public Profile. Summarize the activity timeline with original source citations.",
                     "sourceMode":"SMARTRADAR_ONLY","conversationId":str(uuid.uuid4())},SimpleNamespace(id=52),db)
    assert len(set(reviewed))==12
    assert len(result["answer"]["table"]["rows"])==12
    assert result["research_trail"]["monitoring_coverage"]["reviewed"]==12
    assert result["research_trail"]["monitoring_coverage"]["matching"]==12
    assert "Reviewed in completed batches: 12" in result["answer"]["body"]
    assert result["research_trail"]["read_public_count"]==0
    assert all(not s["id"].startswith("CL-M-") for s in result["research_trail"]["sources"])


def test_full_review_batches_cover_large_corpus_and_disclose_partial_failure(monkeypatch):
    from app.dania import engine, monitoring_analysis
    from app.unified_ai.saved import make
    rows=[make("SL-1-"+str(i),"SAVED_SOCIAL","Synthetic post","Saved evidence "+str(i),
               "https://example.org/"+str(i)) for i in range(194)]
    received=[]
    def generate(cfg,history,sources,*args):
        packet=engine.model_sources(cfg,sources)
        original=[s for s in packet if s["type"]=="SAVED_SOCIAL"]
        if original:
            received.extend(s["id"] for s in original)
            return {"table":{"rows":[[s["id"],"Synthetic fact"] for s in original]}},"COMPLETE"
        assert cfg["monitoring_batch_synthesis"]
        assert sum(len(s.get("excerpt","").splitlines()) for s in packet if s["type"]=="SAVED_MONITORING_BATCH")==194
        return {"body":"Synthetic final summary"},"COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    cfg={"question":"Analyze all posts","source_mode":"SMARTRADAR_ONLY","monitoring_coverage":{"matching":194}}
    raw,status,sources,meta=monitoring_analysis.analyze(cfg,[],rows,{},"offline","fixture","")
    assert status=="COMPLETE" and len(set(received))==194 and len(meta["reviewed_ids"])==194
    assert not meta["failures"] and len([r for r in sources if r["type"]=="SAVED_MONITORING_BATCH"])==10
    def partial(cfg,history,sources,*args):
        if sources[0]["id"].startswith("SL-1-") and int(sources[0]["id"].split("-")[-1])<20:
            return {"table":{"rows":[]}},"COMPLETE"
        if cfg.get("monitoring_batch_synthesis"):
            return {"body":"Partial summary"},"COMPLETE"
        return {"table":{"rows":[[s["id"],"Synthetic fact"] for s in sources]}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",partial)
    raw,status,sources,meta=monitoring_analysis.analyze(cfg,[],rows,{},"offline","fixture","")
    assert len(meta["reviewed_ids"])==174
    assert len(meta["failures"])==1 and meta["failures"][0]["batch"]==1
    assert meta["failures"][0]["records"]==20 and meta["unresolved_records"]==20
    assert set(meta["failures"][0]["missing_ids"])=={"SL-1-"+str(i) for i in range(20)}
    assert meta["retry_calls"]<=monitoring_analysis.MAX_RECOVERY_PER_BATCH


@pytest.mark.parametrize("question, expected", [
    ("Analyze all 12 own-account posts collected for Example Public Profile.", {"OWN_POST"}),
    ("Summarize the related mentions for Example Public Profile.", {"THIRD_PARTY_MENTION"}),
    ("Summarize BAWASLU Social Listening and Example Person Candidate Listening public posts and related mentions", {"OWN_POST", "THIRD_PARTY_MENTION"}),
    ("Compare own-account posts and related mentions", {"OWN_POST", "THIRD_PARTY_MENTION"}),
])
def test_smartradar_relation_selection_preserves_inclusive_requests(question, expected):
    from app.dania.monitoring import requested_relations
    assert requested_relations(question) == expected


def test_qa03_05_08_exact_scope_and_complete_review_in_one_conversation(corpus, monkeypatch):
    """Replay the user's conditional tests, including the QA07 -> QA08 scope switch."""
    import uuid
    from app import campaigns, registry
    from app.dania import api, engine
    from app.dania.knowledge import chat as knowledge_chat
    db, grant, calls, projects, profiles = corpus
    projects[0]["name"] = "BAWASLU"
    projects.append({"id":"13","name":"QA D1.1 Standard Search","status":"Draft"})
    profiles[0].update(name="Example Public Profile",candidate_aliases=["Example Alias"])
    original_campaign = campaigns.campaign_action
    original_registry = registry.registry_action
    def campaign(session, principal, action, data, ident=None):
        if action != "campaignCapturedPosts":
            return original_campaign(session,principal,action,data,ident)
        calls.append((action,data,ident))
        total = {"10":194,"13":200}[ident]
        return {"total":total,"evidence":[{"id":str(i),"platform":"x",
            "text_content":"Synthetic project "+ident+" evidence "+str(i),
            "canonical_url":"https://example.org/sl/"+ident+"/"+str(i),
            "published_at":"2026-12-01","sentiment":"NEUTRAL"} for i in range(total)]}
    def registry_feed(session,principal,action,data,ident=None):
        if action != "independentWatchlistFeed":
            return original_registry(session,principal,action,data,ident)
        calls.append((action,data,ident))
        relation = data["relation"]
        count = 12 if relation=="OWN_POST" else 262
        return {"own_posts":12,"related_posts":262,"posts":[{"id":str(i),
            "relation":relation,"text":"Synthetic "+relation+" evidence "+str(i),
            "url":"https://example.org/cl/"+relation+"/"+str(i),
            "published_at":"2026-11-01","platform":"tiktok"} for i in range(count)]}
    monkeypatch.setattr(campaigns,"campaign_action",campaign)
    monkeypatch.setattr(registry,"registry_action",registry_feed)
    grant.update({"role":"Provincial Administrator","permissions":{"view_intelligence":True}})
    monkeypatch.setattr(api,"grant_for",lambda *a:grant)
    monkeypatch.setattr(knowledge_chat,"maybe_answer",lambda *a,**k:None)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-offline-key")
    def forbidden(*a,**k):
        raise AssertionError("SmartRadar only cannot call public research")
    monkeypatch.setattr(api.web,"research",forbidden)
    packets=[]
    fail_once=set()
    def generate(cfg,history,sources,*a):
        assert not history, "Fresh scope must not inherit unrelated answer text"
        packet=engine.model_sources(cfg,sources)
        originals=[s for s in packet if s["type"]=="SAVED_SOCIAL" and s["eligible"]]
        if originals:
            if len(originals)==20 and not fail_once:
                fail_once.add(originals[0]["id"])
                return {"table":{"rows":[]}},"COMPLETE"
            packets.extend(s["id"] for s in originals)
            return {"table":{"rows":[[s["id"],"Synthetic scoped finding","AMBIGUOUS_CONTEXT"] for s in originals]}},"COMPLETE"
        assert cfg.get("monitoring_batch_synthesis")
        delivered=sum(len(s["excerpt"].splitlines()) for s in packet if s["type"]=="SAVED_MONITORING_BATCH")
        assert delivered==len(packets)
        return {"title":"Scoped monitoring summary","body":"Synthetic evidence-based answer",
                "draft":"","table":{"title":"Incorrect model counts","columns":["Dataset","Reviewed"],"rows":[["Wrong","99999"]]},"open_questions":[],
                "source_ids":[],"follow_up_suggestions":[]},"COMPLETE"
    monkeypatch.setattr(api.engine,"generate",generate)
    conversation=str(uuid.uuid4())
    def ask(question):
        packets.clear()
        calls.clear()
        fail_once.clear()
        result=api.chat({"question":question,"sourceMode":"SMARTRADAR_ONLY",
            "conversationId":conversation},SimpleNamespace(id=56),db)
        assert result["research_trail"]["public_status"]=="NOT_SELECTED"
        assert result["research_trail"]["read_public_count"]==0
        cov=result["research_trail"]["monitoring_coverage"]
        if cov["retrieved"]>30:
            assert result["answer"]["table"]["title"]=="Verified monitoring coverage"
            assert "99999" not in str(result["answer"]["table"])
            assert sum(int(r[3]) for r in result["answer"]["table"]["rows"])==cov["reviewed"]
            assert sum(int(r[4]) for r in result["answer"]["table"]["rows"])==cov["matching"]-cov["reviewed"]
            assert cov["recovered_batches"]>=1
            assert "supplied_directly" not in cov
        return cov, result["answer"]["body"]
    cov,body=ask("Analyze all 12 own-account posts collected for Example Public Profile on 2026-11-01.")
    assert cov["matching"]==cov["reviewed"]==12
    assert all(x.startswith("CL-20-") for x in packets)
    # Exact QA-08 style wording, immediately after a candidate question.
    cov,body=ask("Analyze all captured posts in the BAWASLU Social Listening project. Identify the main topics, public concerns, recurring narratives, sentiment patterns and key findings. Provide supporting original source citations and report how many posts were actually analysed.")
    assert cov["matching"]==cov["retrieved"]==cov["reviewed"]==194
    assert cov["successful_batches"]==10 and not cov["failures"]
    assert len(set(packets))==194 and all(x.startswith("SL-10-") for x in packets)
    assert not any(c[0]=="independentWatchlistFeed" for c in calls)
    assert all(not c[1]["search"]["from"] for c in calls if c[0]=="campaignCapturedPosts")
    # QA-03 broad summary must review all records without requiring "all".
    cov,body=ask("Analyze and summarize the main public conversations collected in the BAWASLU Social Listening project.")
    assert cov["matching"]==cov["reviewed"]==194
    # QA-05 combined summary must include BOTH projects, own posts and related records.
    cov,body=ask("Summarize the information collected from both Social Listening and Candidate Listening.")
    assert cov["matching"]==cov["retrieved"]==cov["reviewed"]==668
    assert cov["successful_batches"]==34 and not cov["failures"]
    assert len(set(packets))==668
    expected={"SL-PROJECT-10":194,"SL-PROJECT-13":200,"CL-OWN-20":12,"CL-MENTIONS-20":262}
    assert {x["source_id"]:x["delivered_or_reviewed"] for x in cov["scopes"]}==expected
    assert "QA D1.1 Standard Search" in body
    assert "Completed batches: 34" in body


def test_explicit_project_scope_does_not_pull_named_candidate_topic(corpus):
    db,grant,calls,projects,_=corpus
    rows,_,_=monitoring.collect(db,grant,"Analyze all posts about Example Alias in the Election oversight project.",
        prior_question="Show Example Alias own posts",force=True)
    assert all(not r["id"].startswith("CL-") for r in rows)
    assert not any(c[0]=="independentWatchlistFeed" for c in calls)


def test_dependent_followup_keeps_profile_without_reusing_own_post_filter(corpus):
    db,grant,calls,_,_=corpus
    rows,_,_=monitoring.collect(db,grant,"What about mentions?",
        prior_question="Analyze all own-account posts for Example Alias",force=True)
    assert any(r["id"]=="CL-M-20-31" for r in rows)
    assert not any(r["id"]=="CL-20-32" for r in rows)
    assert not any(c[0]=="campaignCapturedPosts" for c in calls)


def test_saved_sentiment_reuses_latest_assessment_and_officer_override():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import MonitoringCampaign, SocialListeningRun, SocialListeningResult, EvidenceAssessment
    from app.officer_sentiment import OfficerSentimentCorrection
    from app.dania.monitoring_read import _saved_sentiment
    db_engine=create_engine("sqlite:///:memory:")
    Base.metadata.create_all(db_engine)
    try:
        with Session(db_engine) as db:
            project=MonitoringCampaign(name="Synthetic sentiment project",created_by="1")
            run=SocialListeningRun(query_json="{}",status="COMPLETED")
            db.add_all([project,run]);db.flush()
            posts=[SocialListeningResult(run_id=run.id,platform="x",content_type="post",text_content="Fixture "+str(i)) for i in range(3)]
            db.add_all(posts);db.flush()
            db.add_all([
                EvidenceAssessment(campaign_id=project.id,result_id=posts[0].id,assessment_version=1,sentiment="NEGATIVE"),
                EvidenceAssessment(campaign_id=project.id,result_id=posts[0].id,assessment_version=2,sentiment="POSITIVE"),
                EvidenceAssessment(campaign_id=project.id,result_id=posts[1].id,assessment_version=1,sentiment="NEGATIVE"),
                OfficerSentimentCorrection(campaign_id=project.id,result_id=posts[1].id,sentiment="NEUTRAL",rationale="Synthetic QA correction",actor_id=1)])
            db.commit()
            rows=[{"id":str(p.id)} for p in posts]
            counts,available=_saved_sentiment(db,project.id,rows)
            assert available
            assert counts=={"POSITIVE":1,"NEGATIVE":0,"NEUTRAL":1,"UNCLASSIFIED":1}
            assert [r["sentiment"] for r in rows]==["POSITIVE","NEUTRAL","UNCLASSIFIED"]
    finally:
        db_engine.dispose()


def test_related_candidate_review_marks_missing_context_as_ambiguous(monkeypatch):
    from app.dania import engine, monitoring_analysis
    from app.unified_ai.saved import make
    row=make("CL-M-20-1","SAVED_SOCIAL","Synthetic name match","Generic finance content","https://example.org/1")
    row["monitoring_relation"]="THIRD_PARTY_MENTION"
    row["monitoring_scope_id"]="CL-MENTIONS-20"
    monkeypatch.setattr(engine,"generate",lambda *a:({"table":{"rows":[[row["id"],"Generic finance reference"]]}},"COMPLETE"))
    notes,ids,status=monitoring_analysis._batch({"question":"Review related mentions"},[row],{},"offline","fixture","")
    assert status=="COMPLETE" and ids==[row["id"]]
    assert notes[row["id"]].startswith("AMBIGUOUS_CONTEXT:")


def test_recovery_preserves_partial_rows_and_splits_missing_ids(monkeypatch):
    from app.dania import engine, monitoring_analysis as ma
    from app.unified_ai.saved import make
    rows=[make("SL-1-"+str(i),"SAVED_SOCIAL","Synthetic","Fixture "+str(i),"https://example.org/"+str(i)) for i in range(20)]
    calls=[]
    def generate(cfg,history,sources,*args):
        ids=[r["id"] for r in sources]
        calls.append(ids)
        if len(calls)==1:
            ids=ids[:8]
        elif len(ids)>6:
            ids=[]
        return {"table":{"rows":[[i,"Validated fixture note"] for i in ids]}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    notes,ids,status,stats=ma._recover({"question":"Review all posts"},rows,{},"offline","fixture","",ma.RecoveryBudget())
    assert status=="COMPLETE" and len(ids)==len(notes)==20 and not stats["missing_ids"]
    assert len(calls)>2
    assert all(not set(c).intersection(calls[0][:8]) for c in calls[1:])
    assert set(ids)=={r["id"] for r in rows}


def test_recovery_single_unresolved_record_not_counted_or_cited(monkeypatch):
    from app.dania import engine, monitoring_analysis as ma
    from app.unified_ai.saved import make
    rows=[make("SL-1-"+str(i),"SAVED_SOCIAL","Synthetic","Fixture "+str(i),"https://example.org/"+str(i)) for i in range(20)]
    def generate(cfg,history,sources,*args):
        if cfg.get("monitoring_batch_synthesis"):
            return {"body":"Partial findings"},"COMPLETE"
        return {"table":{"rows":[[r["id"],"Validated note"] for r in sources if r["id"]!="SL-1-7"]}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    cfg={"question":"Analyze all posts","source_mode":"SMARTRADAR_ONLY","monitoring_coverage":{"matching":20}}
    raw,status,sources,meta=ma.analyze(cfg,[],rows,{},"offline","fixture","")
    assert len(meta["reviewed_ids"])==19 and meta["unresolved_records"]==1
    assert meta["successful_batches"]==0 and len(meta["failures"])==1
    assert meta["failures"][0]["missing_ids"]==["SL-1-7"]
    assert "SL-1-7" not in raw["source_ids"]
    assert len(raw["table"]["rows"])==19


def test_non_retryable_model_error_stops_recovery(monkeypatch):
    from app.dania import engine, monitoring_analysis as ma
    calls=[]
    def generate(*args):
        calls.append(1)
        return None,"MODEL_HTTP_401"
    monkeypatch.setattr(engine,"generate",generate)
    rows=[{"id":"fixture"}]
    notes,ids,status,stats=ma._recover({"question":"Review"},rows,{},"offline","fixture","",ma.RecoveryBudget())
    assert status=="MODEL_HTTP_401" and not ids and len(calls)==1 and stats["missing_ids"]==["fixture"]


def test_qa09_followup_revises_incomplete_answer_and_preserves_original_citations(corpus,monkeypatch):
    import uuid
    from app import campaigns
    from app.dania import api,engine
    from app.dania.knowledge import chat as knowledge_chat
    db,grant,calls,projects,_=corpus
    projects[0]["name"]="BAWASLU"
    original=campaigns.campaign_action
    def campaign(session,principal,action,data,ident=None):
        if action!="campaignCapturedPosts":
            return original(session,principal,action,data,ident)
        assert ident=="10"
        calls.append((action,data,ident))
        return {"total":194,"evidence":[{"id":str(i),"platform":"x",
            "text_content":"Synthetic original monitoring evidence "+str(i),
            "canonical_url":"https://example.org/qa09/"+str(i),
            "published_at":"2026-11-01","sentiment":"NEUTRAL"} for i in range(194)]}
    monkeypatch.setattr(campaigns,"campaign_action",campaign)
    grant.update({"role":"Provincial Administrator","permissions":{"view_intelligence":True}})
    monkeypatch.setattr(api,"grant_for",lambda *a:grant)
    monkeypatch.setattr(knowledge_chat,"maybe_answer",lambda *a,**k:None)
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-offline-key")
    def forbidden(*a,**k):
        raise AssertionError("No public research")
    monkeypatch.setattr(api.web,"research",forbidden)
    reviewed=[]
    attempts=[]
    audits=[]
    def generate(cfg,history,sources,*a):
        packet=engine.model_sources(cfg,sources)
        originals=[s for s in packet if s["type"]=="SAVED_SOCIAL" and s["eligible"]]
        if originals:
            reviewed.extend(s["id"] for s in originals)
            return {"table":{"rows":[[s["id"],"Synthetic oversight finding"] for s in originals]}},"COMPLETE"
        assert cfg["monitoring_batch_synthesis"]
        if "five key issues" not in cfg["question"]:
            return {"title":"Project analysis","body":"Prior project analysis","source_ids":[],"table":{"columns":[],"rows":[]}},"COMPLETE"
        attempts.append(cfg.get("answer_revision"))
        if len(attempts)==1:
            return {"title":"Incomplete","body":"Five issues only.","table":{"columns":[],"rows":[]},"source_ids":[]},"COMPLETE"
        rows=[["Issue "+str(i),"This matters because it affects transparency of electoral oversight.",
               "The saved monitoring record reports an allegation requiring verification. [[SL-10-"+str(i)+"]]",
               "Check the original record and relevant official documentation."] for i in range(5)]
        return {"title":"Verification priorities","body":"Do not use this abbreviated prose.",
                "table":{"columns":["Issue","Why","Evidence","Verification"],"rows":rows},"source_ids":[]},"COMPLETE"
    def audit(cfg,raw,*a):
        audits.append(raw)
        assert raw["body"].count("**Why it matters:**")==5
        assert raw["body"].count("**Supporting evidence:**")==5
        assert all("[[SL-10-"+str(i)+"]]" in raw["body"] for i in range(5))
        return {"status":"COVERED","items":[{"request":"Explain each issue and provide evidence","status":"ANSWERED","reason":"Synthetic test"}],"missing_requests":[]}
    monkeypatch.setattr(engine,"generate",generate)
    monkeypatch.setattr(engine,"review_scope",audit)
    conversation=str(uuid.uuid4())
    def ask(question):
        return api.chat({"question":question,"sourceMode":"SMARTRADAR_ONLY","conversationId":conversation},SimpleNamespace(id=77),db)
    ask("Analyze all captured posts in the BAWASLU Social Listening project.")
    reviewed.clear()
    calls.clear()
    result=ask("Based on your previous analysis, what are the five key issues that BAWASLU should prioritize for further verification? Explain why each issue matters and provide supporting evidence.")
    assert len(reviewed)==len(set(reviewed))==194
    assert len(attempts)==2 and attempts[1]["unanswered_parts_to_address_or_explicitly_disclose"]
    assert len(audits)==1
    assert result["answer"]["body"].count("**Why it matters:**")==5
    assert result["answer"]["body"].count("**Supporting evidence:**")==5
    assert result["answer"]["body"].count("**Further verification:**")==5
    assert result["answer"]["table"]["title"]=="Verified monitoring coverage"
    assert all("[[SL-10-"+str(i)+"]]" in result["answer"]["body"] for i in range(5))
    assert result["research_trail"]["answer_audit"]["status"]=="COVERED"
    assert result["research_trail"]["answer_audit"]["structural_items"]==5
    assert result["research_trail"]["monitoring_coverage"]["reviewed"]==194
    assert result["research_trail"]["read_public_count"]==0
    assert not any(c[0]=="independentWatchlistFeed" for c in calls)


def test_qa09_rejects_batch_only_unreviewed_and_duplicate_issue_citations(monkeypatch):
    from app.dania import monitoring_quality as mq,engine
    from app.unified_ai.saved import make
    question="Explain why five key issues matter and provide supporting evidence."
    cfg={"question":question,"response_language":"English","source_mode":"SMARTRADAR_ONLY","monitoring_batch_synthesis":True}
    assert mq.item_count(question)==5
    row=["A verification issue","A substantial rationale for checking the underlying documentation.",
         "A saved record reports an unverified claim. [[SL-10-1]]","Check the original records."]
    valid,issues=mq._validated_rows({"table":{"rows":[row,row]}},{"SL-10-1"})
    assert len(valid)==1 and issues
    for invalid in ("SR-BATCH-1","SL-10-999"):
        bad=[*row[:2],"A record alleges an event. [["+invalid+"]]",row[3]]
        valid,issues=mq._validated_rows({"table":{"rows":[bad]}},{"SL-10-1"})
        assert not valid and issues
    attempts=[]
    def generate(*args):
        attempts.append(1)
        return {"body":"Unsupported abbreviated answer","table":{"rows":[]}},"COMPLETE"
    monkeypatch.setattr(engine,"generate",generate)
    src=make("SR-BATCH-1","SAVED_MONITORING_BATCH","Review","SL-10-1: saved evidence")
    raw,status,audit=mq.synthesize(cfg,[],[src],{},"offline","fixture","",["SL-10-1"])
    assert len(attempts)==3 and audit["status"]=="GAPS_FOUND"
    assert audit["structural_items"]==0
    assert "Unsupported abbreviated answer" not in raw["body"]


def test_qa09_semantic_audit_requires_revision_without_new_retrieval(monkeypatch):
    from app.dania import monitoring_quality as mq,engine
    from app.unified_ai.saved import make
    cfg={"question":"Explain why three key findings matter and provide evidence.","response_language":"English",
         "source_mode":"SMARTRADAR_ONLY","monitoring_batch_synthesis":True}
    rows=[["Finding "+str(i),"The issue matters for the accuracy of the oversight record.",
           "A saved post contains an allegation needing corroboration. [[SL-1-"+str(i)+"]]",
           "Compare with the official documents."] for i in range(3)]
    monkeypatch.setattr(engine,"generate",lambda *a:({"table":{"rows":rows}},"COMPLETE"))
    audits=[]
    def review(*args):
        audits.append(1)
        if len(audits)==1:
            return {"status":"GAPS_FOUND","items":[],"missing_requests":["Qualify the evidence."]}
        return {"status":"COVERED","items":[{"request":"Findings","status":"ANSWERED","reason":"Fixture"}],"missing_requests":[]}
    monkeypatch.setattr(engine,"review_scope",review)
    src=make("SR-BATCH-1","SAVED_MONITORING_BATCH","Review","Saved notes")
    raw,status,audit=mq.synthesize(cfg,[],[src],{},"offline","fixture","",["SL-1-"+str(i) for i in range(3)])
    assert audit["status"]=="COVERED" and audit["synthesis_attempts"]==2
    assert raw["body"].count("**Supporting evidence:**")==3
