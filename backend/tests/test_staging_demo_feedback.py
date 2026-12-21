"""Showcase feedback may be written by valid demo sessions only."""
import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.main import app
from app.db import Base, get_db
from app.models import StagingDemoFeedback, User, AccessGrant, MonitoringCampaign
from app.auth import create_session, hash_password
from app.access import default_permissions
from app.live_demo import issue_demo_token


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("BAWASLU_STARTUP_READ_ONLY","1")
    monkeypatch.setenv("BAWASLU_DEMO_PASSWORD", "test-only-password")
    monkeypatch.setenv("BAWASLU_DEMO_SESSION_SECRET", "test-only-secret-longer-than-32-characters")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    def override():
        with Session(engine) as db:
            yield db
    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    def auth(role):
        with Session(engine) as db:
            user = User(email=role.replace(" ", "-")+"@qa.test",full_name="QA",password_hash=hash_password("test"))
            db.add(user); db.flush()
            db.add(AccessGrant(user_id=user.id,access_role=role,geographic_scope="Nationwide",
                               permissions_json=json.dumps(default_permissions(role)),status="Active"))
            db.commit()
            return {"Authorization": "Bearer "+create_session(db,user)}
    try:
        with TestClient(app) as client:
            yield client, auth, {"Authorization":"Bearer "+issue_demo_token()}, engine
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db,None)
        else:
            app.dependency_overrides[get_db]=previous
        engine.dispose()


def test_feedback_is_single_scoped_write(setup):
    client, auth, demo, engine = setup
    payload = {"message":"  Add a province filter.\nThank you.  ","page_path":"/demo/smart-radar"}
    admin = auth("National Administrator")
    viewer = auth("Viewer")
    assert client.post("/api/demo/feedback",json=payload).status_code==401
    assert client.post("/api/demo/feedback",json=payload,headers=admin).status_code==401
    assert client.post("/api/demo/feedback",json={**payload,"message":" "},headers=demo).status_code==422
    assert client.post("/api/demo/feedback",json={**payload,"page_path":"/administration"},headers=demo).status_code==422
    r=client.post("/api/demo/feedback",json=payload,headers=demo)
    assert r.status_code==201,r.text
    assert r.json()=={"ok":True}
    assert client.post("/api/demo/feedback",json=payload,headers=demo).status_code==409
    assert client.get("/api/admin/demo-feedback",headers=demo).status_code==403
    assert client.get("/api/admin/demo-feedback",headers=viewer).status_code==403
    assert client.get("/api/admin/demo-feedback").status_code==401
    assert client.get("/api/admin/demo-feedback/export.csv",headers=demo).status_code==403
    assert client.post("/api/demo-feedback",json=payload,headers=demo).status_code==403
    assert client.post("/api/functions/socialListening",json={"action":"createCampaign"},headers=demo).status_code==403
    report=client.get("/api/admin/demo-feedback",headers=admin).json()
    assert report["total"]==report["unread"]==1
    row=report["rows"][0]
    assert row["message"]=="Add a province filter.\nThank you."
    assert "session_hash" not in row
    review=f"/api/admin/demo-feedback/{row['id']}/review"
    assert client.post(review,headers=demo).status_code==403
    assert client.post(review,headers=viewer).status_code==403
    assert client.post(review,headers=admin).status_code==200
    assert client.get("/api/admin/demo-feedback?status=unread",headers=admin).json()["filtered_total"]==0
    assert client.get("/api/admin/demo-feedback?status=reviewed",headers=admin).json()["filtered_total"]==1
    assert client.get("/api/admin/demo-feedback?page=%2Fdemo%2Fmonitoring",headers=admin).json()["filtered_total"]==0
    assert client.post("/api/demo/feedback",json={**payload,"message":"=SUM(1,2)"},headers=demo).status_code==201
    export=client.get("/api/admin/demo-feedback/export.csv",headers=admin)
    assert export.status_code==200 and "'=SUM(1,2)" in export.text and "session_hash" not in export.text
    with Session(engine) as db:
        assert db.query(StagingDemoFeedback).count()==2
        assert db.query(MonitoringCampaign).count()==0


def test_dedicated_feedback_is_general_and_admin_filterable(setup):
    client, auth, demo, engine = setup
    payload = {"message":"General showcase suggestion","page_path":"/demo/feedback"}
    assert client.post("/api/demo/feedback",json=payload).status_code==401
    response = client.post("/api/demo/feedback",json=payload,headers=demo)
    assert response.status_code==201,response.text
    admin=auth("National Administrator")
    result=client.get("/api/admin/demo-feedback?page=%2Fdemo%2Ffeedback",headers=admin)
    assert result.status_code==200
    assert result.json()["filtered_total"]==1
    assert result.json()["rows"][0]["page_path"]=="/demo/feedback"
    assert client.get("/api/admin/demo-feedback?page=%2Fdemo%2Ffeedback",headers=demo).status_code==403
