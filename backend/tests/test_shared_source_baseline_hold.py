"""Source-only integration must not register new DANIA runtime capabilities."""
from app.main import app, public_settings


def test_shared_source_baseline_is_not_runtime_activation(monkeypatch):
    monkeypatch.setenv("BAWASLU_DANIA_ENABLED", "true")
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", "true")
    settings = public_settings()["public_settings"]
    assert settings["dania_enabled"] is False
    assert settings["dania_knowledge_enabled"] is False
    paths = app.openapi()["paths"]
    assert "/api/ai-5/saved" in paths
    assert not any(path.startswith(("/api/dania-ai", "/api/dania-knowledge", "/api/ai-6")) for path in paths)


def test_shared_runtime_denies_new_routes_even_with_flags(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setenv("BAWASLU_DANIA_ENABLED", "true")
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED", "true")
    client = TestClient(app)
    try:
        settings = client.get("/api/public-settings").json()["public_settings"]
        assert settings["dania_enabled"] is False
        assert settings["dania_knowledge_enabled"] is False
        assert client.get("/api/dania-ai/saved").status_code == 404
        assert client.get("/api/dania-knowledge/documents").status_code == 404
    finally:
        client.close()
