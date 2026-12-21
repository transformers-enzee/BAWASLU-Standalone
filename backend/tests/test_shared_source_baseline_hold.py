"""Staging integrates DANIA routes without enabling runtime access by default."""
from app.main import app, public_settings
from fastapi.testclient import TestClient


def test_shared_staging_source_keeps_dania_disabled_by_default(monkeypatch):
    monkeypatch.delenv("BAWASLU_DANIA_ENABLED", raising=False)
    monkeypatch.delenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", raising=False)
    settings = public_settings()["public_settings"]
    assert settings["dania_enabled"] is False
    assert settings["dania_knowledge_enabled"] is False
    paths = app.openapi()["paths"]
    assert "/api/ai-5/saved" in paths
    assert "/api/dania-ai/saved" in paths
    assert "/api/dania-knowledge/documents" in paths
    assert not any(path.startswith("/api/ai-6") for path in paths)


def test_shared_staging_runtime_requires_flags_and_authentication(monkeypatch):
    client = TestClient(app)
    try:
        monkeypatch.delenv("BAWASLU_DANIA_ENABLED", raising=False)
        monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", "true")
        settings = client.get("/api/public-settings").json()["public_settings"]
        assert settings["dania_enabled"] is False
        assert settings["dania_knowledge_enabled"] is False
        assert client.get("/api/dania-ai/saved").status_code == 404
        assert client.get("/api/dania-knowledge/documents").status_code == 404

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
        assert client.get("/api/dania-ai/saved").status_code == 401
        assert client.get("/api/dania-knowledge/documents").status_code == 401

    finally:
        client.close()
