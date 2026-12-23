"""The suite must never be able to reach a real database.

Regression for the incident that emptied the local replica: a test module
inherited the ambient ``DATABASE_URL`` and its setup called
``Base.metadata.drop_all(engine)`` on the application engine. These checks pin
the three guarantees that make that impossible now - the suite runs on a
disposable database, the application engine is that database, and a destructive
call against any other database is refused before it connects.
"""
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from app import db as app_db


def test_the_suite_runs_on_a_disposable_database():
    url = os.environ["DATABASE_URL"]
    assert url.startswith("sqlite") or "test" in url.lower(), url
    assert app_db.DATABASE_URL == url


def test_the_application_engine_is_the_disposable_database():
    chosen = make_url(os.environ["DATABASE_URL"])
    assert app_db.engine.url.get_backend_name() == chosen.get_backend_name()
    assert app_db.engine.url.database == chosen.database


def test_drop_all_refuses_a_non_disposable_database():
    foreign = create_engine(
        "postgresql+psycopg://developer:supersecret@example.invalid/bawaslu")
    with pytest.raises(RuntimeError) as exc:
        app_db.Base.metadata.drop_all(foreign)
    message = str(exc.value)
    assert "Refusing" in message
    assert "supersecret" not in message, "the refusal must not print the password"


def test_drop_all_still_works_on_the_disposable_database():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    app_db.Base.metadata.create_all(engine)
    app_db.Base.metadata.drop_all(engine)
    app_db.Base.metadata.drop_all(engine.connect())
