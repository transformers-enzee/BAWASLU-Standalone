"""DANIA isolation tests using synthetic data, no service credentials."""
import uuid
from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.ai5 import state as original_state, persistence as original_persistence
from app.dania import state, persistence, api, engine, attachments


def test_dania_independent_table_and_cache_names():
    assert persistence.DANIASavedChat.__tablename__ == "dania_saved_chats"
    assert persistence.DANIASharedSnapshot.__tablename__ == "dania_shared_snapshots"
    assert original_persistence.AI5SavedChat.__tablename__ == "ai5_saved_chats"
    assert original_persistence.AI5SharedSnapshot.__tablename__ == "ai5_shared_snapshots"
    assert state.storage.STORES is not original_state.storage.STORES
    assert state.storage is attachments
    assert state.owner(SimpleNamespace(id=1)) != original_state.owner(SimpleNamespace(id=1))


def test_conversations_isolated_even_for_same_user_and_id():
    user = SimpleNamespace(id=123)
    cid = str(uuid.uuid4())
    grant = {"status":"Active","role":"National Analyst","geographic_scope":"Nationwide",
             "permissions":{"view_intelligence":True}}
    original_state.add_turn(user,cid,grant,{"turn_id":"original"})
    state.add_turn(user,cid,grant,{"turn_id":"dania"})
    assert original_state.turns(user,cid,grant)[0]["turn_id"] == "original"
    assert state.turns(user,cid,grant)[0]["turn_id"] == "dania"
    state.remove_conversation(user,cid,grant)
    assert original_state.turns(user,cid,grant)[0]["turn_id"] == "original"
    original_state.remove_conversation(user,cid,grant)


def test_dania_routes_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BAWASLU_DANIA_ENABLED",raising=False)
    app = FastAPI()
    app.include_router(api.router)
    client = TestClient(app)
    assert client.get("/api/dania-ai/saved").status_code == 404
    assert client.get("/api/ai-5/saved").status_code == 404


def test_dania_prompt_identity():
    from app.ai5 import engine as ai5_engine
    assert engine.SYSTEM.startswith("You are DANIA AI:")
    assert engine.SYSTEM != ai5_engine.SYSTEM.replace("You are AI-5:", "You are DANIA AI:", 1)
    assert "open-ended general-purpose research" in engine.SYSTEM
