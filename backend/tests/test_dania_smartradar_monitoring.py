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
