"""Verify module registration and shared authentication in a test-only app."""
import json
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User, AccessGrant, SessionToken
from app.ai5.persistence import AI5SavedChat, AI5SharedSnapshot
from app.dania.persistence import DANIASavedChat, DANIASharedSnapshot


def test_dania_feature_switch_and_original_ai5_routes(monkeypatch, isolated_dania_app):
    app=isolated_dania_app
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    tables=[m.__table__ for m in (User,AccessGrant,SessionToken,AI5SavedChat,AI5SharedSnapshot,DANIASavedChat,DANIASharedSnapshot)]
    Base.metadata.create_all(engine,tables=tables)
    with Session(engine) as db:
        user=User(email="dania-qa@example.invalid",full_name="Synthetic QA",password_hash="unused")
        db.add(user); db.flush()
        db.add(SessionToken(token="synthetic-active-test-token",user_id=user.id))
        grant=AccessGrant(user_id=user.id,access_role="National Administrator",geographic_scope="Nationwide",status="Active",permissions_json=json.dumps({"view_intelligence":True}))
        db.add(grant); db.commit()
    def override():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db]=override
    client=TestClient(app)
    headers={"Authorization":"Bearer synthetic-active-test-token"}
    try:
        monkeypatch.delenv("BAWASLU_DANIA_ENABLED",raising=False)
        assert client.get("/api/public-settings").json()["public_settings"]["dania_enabled"] is False
        assert client.get("/api/dania-ai/saved",headers=headers).status_code==404
        assert client.get("/api/ai-5/saved",headers=headers).status_code==200
        monkeypatch.setenv("BAWASLU_DANIA_ENABLED","true")
        assert client.get("/api/public-settings").json()["public_settings"]["dania_enabled"] is True
        assert client.get("/api/dania-ai/saved").status_code==401
        response=client.get("/api/dania-ai/saved",headers=headers)
        assert response.status_code==200
        assert response.json()["saved_chats"]==[]
        assert client.get("/api/dania-ai/shared",headers=headers).status_code==200
        assert client.get("/api/ai-5/saved",headers=headers).status_code==200
        with Session(engine) as db:
            db.query(AccessGrant).update({"status":"Inactive"}); db.commit()
        assert client.get("/api/dania-ai/saved",headers=headers).status_code==403
    finally:
        client.close()
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()
