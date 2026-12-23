"""Test-only application fixtures. Never imported by the shared runtime.

The suite runs against a disposable database and nothing else.

``app.db`` resolves ``DATABASE_URL`` once, when the module is imported, so this
file pins it *before* any test module imports the app. Without that pin a test
module that forgets to set its own URL inherits the ambient one - inside the
development container that is the local replica of the deployment database, and
a module whose setup calls ``Base.metadata.drop_all(engine)`` then empties it.
That happened once and cost the restored Social Listening rows.

A guard on ``MetaData.drop_all`` closes the remaining hole: a test that passes
some other engine explicitly still cannot drop tables outside the disposable
database - it raises instead.

Set ``BAWASLU_TEST_DATABASE_URL`` to run the suite against a dedicated
disposable Postgres database; its database name must contain ``test``.
"""
import os
import tempfile

import sqlalchemy
from sqlalchemy.engine import make_url

DEFAULT_TEST_DATABASE_URL = "sqlite:///:memory:"


def _disposable(url):
    """sqlite, or a database whose own name marks it as a test database."""
    text = str(url or "")
    if text.startswith("sqlite"):
        return True
    try:
        name = make_url(text).database or ""
    except Exception:
        return False
    return "test" in name.lower()


def _hide(url):
    """A URL that is safe to print: the password never reaches a log."""
    try:
        return make_url(str(url)).render_as_string(hide_password=True)
    except Exception:
        return "<unprintable database url>"


def _pin_test_database():
    chosen = os.environ.get("BAWASLU_TEST_DATABASE_URL") or DEFAULT_TEST_DATABASE_URL
    if not _disposable(chosen):
        raise RuntimeError(
            "BAWASLU_TEST_DATABASE_URL must point at a disposable database "
            "(sqlite, or a database whose name contains 'test'); refusing to run "
            "the suite against " + _hide(chosen))
    os.environ["DATABASE_URL"] = chosen
    return chosen


TEST_DATABASE_URL = _pin_test_database()

# The durable history on the data volume holds real paid rounds. The suite must not
# read it, or the spend ceilings would trip on history the test did not create.
os.environ.setdefault("BAWASLU_DURABLE_HISTORY_DIR",
                      tempfile.mkdtemp(prefix="bawaslu-test-history-"))

# The sandbox runs the compact wire contract; the suite pins the full one so it is
# deterministic wherever it runs. Tests that exercise the compact mode switch it on
# themselves with monkeypatch.
os.environ["BAWASLU_LAYER1_COMPACT_CONTRACT"] = "0"


def _url_of(bind):
    url = getattr(bind, "url", None)
    if url is None:
        url = getattr(getattr(bind, "engine", None), "url", None)
    return str(url) if url is not None else str(bind)


_original_drop_all = sqlalchemy.MetaData.drop_all


def _guarded_drop_all(self, bind=None, **kwargs):
    if not _disposable(_url_of(bind)):
        raise RuntimeError(
            "Refusing MetaData.drop_all against %s: tests may only drop the "
            "disposable test database (%s)."
            % (_hide(_url_of(bind)), _hide(TEST_DATABASE_URL)))
    return _original_drop_all(self, bind=bind, **kwargs)


sqlalchemy.MetaData.drop_all = _guarded_drop_all


import pytest  # noqa: E402  (after the pin, so nothing imports the app early)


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
