"""Verify integration containment without external providers or live records."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy.engine import make_url
from app import inbox_human_corrections as gate


@pytest.mark.parametrize("url,expected", [
    ("sqlite:///:memory:", True),
    ("sqlite:///shared.db", False),
    ("postgresql://qa@127.0.0.1:5432/bawaslu_gate1_pilot_ci", True),
    ("postgresql://qa@127.0.0.1:5432/production", False),
    ("postgresql://qa@example.invalid:5432/bawaslu_gate1_pilot_ci", False),
])
def test_disposable_database_boundary(monkeypatch, url, expected):
    monkeypatch.setenv("BAWASLU_ALLOW_ISOLATED_DB_TEST", "YES")
    db = Mock()
    db.get_bind.return_value.url = make_url(url)
    assert gate._disposable_qa_database(db) is expected


def test_operational_flag_cannot_enable_writes(monkeypatch):
    monkeypatch.setenv("BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED", "true")
    assert gate.operational_write_enabled() is False


@pytest.mark.parametrize("synthetic,disposable", [(False, True), (True, False)])
def test_write_requires_both_source_and_database(synthetic, disposable):
    db = Mock()
    with patch.object(gate, "_read_enabled"), patch.object(gate, "_grant", return_value={}), \
         patch.object(gate, "_campaign", return_value=SimpleNamespace()), \
         patch.object(gate, "_source", return_value=SimpleNamespace()), \
         patch.object(gate, "can_edit_gate1", return_value=True), \
         patch.object(gate, "is_pilot_qa_source", return_value=synthetic), \
         patch.object(gate, "_disposable_qa_database", return_value=disposable):
        with pytest.raises(HTTPException) as exc:
            gate._authorize(db, object(), 1, 2, write=True)
        assert exc.value.status_code == 403
        db.commit.assert_not_called()
