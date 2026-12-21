"""Read-only demo authentication and real-data authorization (no providers)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.db import Base, get_db
from app.main import app
from app.models import MonitoringCampaign
from app.live_demo import DEMO_EMAIL, DEMO_REQUEST, issue_demo_token, valid_demo_token, demo_request_allowed


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("BAWASLU_DEMO_PASSWORD", "synthetic-fixture-password")
    monkeypatch.setenv("BAWASLU_DEMO_SESSION_SECRET", "synthetic-fixture-signing-secret-32-characters")


def test_demo_sessions_expire_and_rotate(configured, monkeypatch):
    token = issue_demo_token(now=100)
    assert valid_demo_token(token, now=100)
    assert not valid_demo_token(token, now=21700)
    assert not valid_demo_token(token[:-1] + ("a" if token[-1] != "a" else "b"), now=100)
    monkeypatch.setenv("BAWASLU_DEMO_PASSWORD", "rotated")
    assert not valid_demo_token(token, now=100)


def test_allowlist_is_fail_closed():
    assert demo_request_allowed("POST", "/api/functions/socialListening", {"action": "listCampaigns"})
    assert demo_request_allowed("POST", "/api/functions/registry", {"action": "independentWatchlistFeed"})
    assert demo_request_allowed("GET", "/api/inbox/human-review/campaign/1/source/2/full-review")
    for path, action in [
        ("/api/functions/socialListening", "createCampaign"),
        ("/api/functions/socialListening", "campaignDiscoverStart"),
        ("/api/functions/socialListening", "campaignAssessmentAllStart"),
        ("/api/functions/registry", "updateWatchlist"),
        ("/api/functions/registry", "requestAccountFetch"),
        ("/api/functions/registry", "users"),
        ("/api/functions/intelligence", "update"),
        ("/api/functions/registry", "futureOperation"),
    ]:
        assert not demo_request_allowed("POST", path, {"action": action})
    assert not demo_request_allowed("GET", "/api/dania-ai/saved")
    assert not demo_request_allowed("POST", "/api/dania-ai/chat", {})
    assert not demo_request_allowed("GET", "/api/demo-feedback/admin")
    assert not demo_request_allowed("PUT", "/api/relevance-gates/1")


def test_live_demo_reads_real_campaign_fixture_and_blocks_mutations(configured):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(MonitoringCampaign(name="Actual database QA project", status="DRAFT", created_by="fixture"))
        db.commit()

    def override():
        with Session(engine) as db:
            yield db

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    client = TestClient(app)
    try:
        assert client.post("/api/demo/login", json={"email": DEMO_EMAIL, "password": "wrong"}).status_code == 401
        token_response = client.post("/api/demo/login", json={"email": DEMO_EMAIL, "password": "synthetic-fixture-password"})
        assert token_response.status_code == 200
        auth = {"Authorization": "Bearer " + token_response.json()["access_token"]}
        me = client.get("/api/auth/me", headers=auth)
        assert me.status_code == 200 and me.json()["email"] == DEMO_EMAIL
        grant = client.post("/api/functions/getMyEffectiveAccess", json={}, headers=auth).json()["access"]
        assert grant["read_only_demo"] is True and grant["geographic_scope"] == "Nationwide"
        assert [key for key, enabled in grant["permissions"].items() if enabled] == ["view_intelligence"]
        response = client.post("/api/functions/socialListening", json={"action": "listCampaigns"}, headers=auth)
        assert response.status_code == 200, response.text
        assert [c["name"] for c in response.json()["campaigns"]] == ["Actual database QA project"]
        assert response.headers["Cache-Control"] == "no-store"
        denied = client.post("/api/functions/socialListening", json={"action": "deleteCampaign", "id": 1}, headers=auth)
        assert denied.status_code == 403
        assert client.post("/api/dania-ai/chat", json={"question": "test"}, headers=auth).status_code == 403
        assert client.get("/api/demo-feedback/admin", headers=auth).status_code == 403
        assert client.post("/api/functions/registry", json={"action": "setUser"}, headers=auth).status_code == 403
        assert client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "synthetic-fixture-password"}).status_code == 401
        with Session(engine) as db:
            assert db.query(MonitoringCampaign).count() == 1
    finally:
        client.close()
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        engine.dispose()


def test_demo_orm_flush_denied():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[MonitoringCampaign.__table__])
    marker = DEMO_REQUEST.set(True)
    try:
        with Session(engine) as db:
            db.add(MonitoringCampaign(name="Must never persist", created_by="fixture"))
            with pytest.raises(PermissionError, match="read-only"):
                db.flush()
    finally:
        DEMO_REQUEST.reset(marker)
        engine.dispose()
