"""Test-only application fixtures. Never imported by the shared runtime."""
import pytest


@pytest.fixture
def isolated_dania_app():
    """Mount module routes only in an ephemeral in-process test app."""
    from fastapi import FastAPI
    from app.db import get_db
    from app.ai5.api import router as ai5_router
    from app.dania.api import router as dania_router, dania_enabled
    from app.dania.knowledge.api import router as knowledge_router, knowledge_enabled

    test_app = FastAPI()
    test_app.include_router(ai5_router)
    test_app.include_router(dania_router)
    test_app.include_router(knowledge_router)

    def deny_default_database():
        raise AssertionError("DANIA tests must supply their own disposable database")

    test_app.dependency_overrides[get_db] = deny_default_database

    @test_app.get("/api/public-settings")
    def module_feature_settings():
        return {"id": "dania-test-only", "public_settings": {
            "dania_enabled": dania_enabled(),
            **({"dania_knowledge_enabled": True} if knowledge_enabled() else {}),
        }}

    yield test_app
    test_app.dependency_overrides.clear()
