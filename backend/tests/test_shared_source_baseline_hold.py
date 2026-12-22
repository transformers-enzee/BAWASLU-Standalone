"""Verify Dev3 DANIA runtime registration is restored but remains feature-gated."""
from fastapi.testclient import TestClient

from app.main import app, public_settings


def test_dania_routes_are_registered_but_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BAWASLU_DANIA_ENABLED", raising=False)
    monkeypatch.delenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", raising=False)
    monkeypatch.delenv("BAWASLU_AI6_ENABLED", raising=False)

    settings = public_settings()["public_settings"]
    assert settings["dania_enabled"] is False
    assert settings["dania_knowledge_enabled"] is False

    paths = app.openapi()["paths"]
    assert "/api/ai-5/saved" in paths
    assert "/api/dania-ai/saved" in paths
    assert "/api/dania-knowledge/documents" in paths
    # AI-6 is intentionally registered, but disabled until approved.
    assert "/api/ai-6/chat" in paths
    assert "/api/ai-6/saved" in paths
    assert settings["ai6_enabled"] is False

    client = TestClient(app)
    try:
        assert client.get("/api/dania-ai/saved").status_code == 404
        assert client.get("/api/dania-knowledge/documents").status_code == 404
        # AI-5 remains independently mounted and unchanged.
        assert client.get("/api/ai-5/saved").status_code == 401
    finally:
        client.close()


def test_dania_assistant_and_knowledge_flags_activate_independently(monkeypatch):
    client = TestClient(app)
    try:
        monkeypatch.setenv("BAWASLU_DANIA_ENABLED", "true")
        monkeypatch.delenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", raising=False)

        settings = client.get("/api/public-settings").json()["public_settings"]
        assert settings["dania_enabled"] is True
        assert settings["dania_knowledge_enabled"] is False
        assert client.get("/api/dania-ai/saved").status_code == 401
        assert client.get("/api/dania-knowledge/documents").status_code == 404

        monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", "true")
        settings = client.get("/api/public-settings").json()["public_settings"]
        assert settings["dania_enabled"] is True
        assert settings["dania_knowledge_enabled"] is True
        # Both routes now pass their feature gates and proceed to authentication.
        assert client.get("/api/dania-ai/saved").status_code == 401
        assert client.get("/api/dania-knowledge/documents").status_code == 401

        # AI-5 continues to use its own route and feature controls.
        assert client.get("/api/ai-5/saved").status_code == 401
    finally:
        client.close()
