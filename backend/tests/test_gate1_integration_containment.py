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


@pytest.mark.parametrize("history,reviewer,expected", [
    ([{"actor_id":"maker","fields":[]}], "maker", False),
    ([{"actor_id":"maker","fields":[]}], "checker", True),
    ([{"actor_id":"maker","fields":[]},
      {"actor_id":"checker","fields":[{"field":"sensitive"}]}], "checker", False),
    ([{"actor_id":"","fields":[]}], "checker", False),
    ([{"actor_id":"maker","stale":True,"fields":[]}], "checker", False),
])
def test_independent_review_fails_closed_on_conflict(history, reviewer, expected):
    from app.gate1_secondary_integrity import independent_reviewer
    assert independent_reviewer(history, {"sensitive"}, reviewer) is expected


def test_operational_write_denial_precedes_database_mutation(monkeypatch):
    monkeypatch.setenv("BAWASLU_INBOX_GATE1_OPERATIONAL_WRITE_ENABLED", "true")
    db = Mock()
    officer = {"status":"Active", "role":"National Administrator",
               "permissions":{"human_validation":True,"edit_intelligence":True}}
    campaign = SimpleNamespace(id=21, name="Ordinary fixture", status="ACTIVE")
    with patch.object(gate, "_read_enabled"), patch.object(gate, "_grant", return_value=officer), \
         patch.object(gate, "_campaign", return_value=campaign), \
         patch.object(gate, "_source", return_value=SimpleNamespace()):
        with pytest.raises(HTTPException) as exc:
            gate._authorize(db, object(), 21, 2, write=True)
        assert exc.value.status_code == 403
        db.add.assert_not_called()
        db.commit.assert_not_called()


@pytest.mark.parametrize("permitted,synthetic,disposable,promoted,expected", [
    (True, True, True, False, True),
    (False, True, True, False, False),
    (True, False, True, False, False),
    (True, True, False, False, False),
    (True, True, True, True, False),
])
def test_source_write_readiness_matches_containment(permitted,synthetic,disposable,promoted,expected):
    db = Mock()
    source = SimpleNamespace(promoted_intelligence_id=1 if promoted else None)
    with (
        patch.object(gate, "can_edit_gate1", return_value=permitted),
        patch.object(gate, "is_pilot_qa_source", return_value=synthetic),
        patch.object(gate, "_disposable_qa_database", return_value=disposable),
    ):
        assert gate.source_write_allowed(db, {}, object(), source) is expected
        db.commit.assert_not_called()


def test_manual_intake_scope_denies_non_disposable_database():
    from app import inbox_human_full_review_v1868 as full
    db = Mock()
    with (
        patch("app.inbox_human_gate._read_enabled"),
        patch.object(full, "_grant", return_value={}),
        patch.object(full, "_campaign", return_value=object()),
        patch.object(gate, "can_edit_gate1", return_value=True),
        patch.object(gate, "_disposable_qa_database", return_value=False),
    ):
        with pytest.raises(HTTPException) as exc:
            full._scope(db, object(), 9, write=True)
        assert exc.value.status_code == 403
        db.add.assert_not_called()
        db.commit.assert_not_called()


def test_readiness_denies_missing_promotion_metadata():
    with (
        patch.object(gate, "can_edit_gate1", return_value=True),
        patch.object(gate, "is_pilot_qa_source", return_value=True),
        patch.object(gate, "_disposable_qa_database", return_value=True),
    ):
        assert gate.source_write_allowed(Mock(), {}, object(), object()) is False


@pytest.mark.parametrize("source", [SimpleNamespace(), SimpleNamespace(promoted_intelligence_id=1)])
def test_write_denies_unknown_or_promoted_source_before_mutation(source):
    """Readiness and authorization both deny absent or non-null promotion metadata."""
    db = Mock()
    with (
        patch.object(gate, "_read_enabled"),
        patch.object(gate, "_grant", return_value={}),
        patch.object(gate, "_campaign", return_value=object()),
        patch.object(gate, "_source", return_value=source),
        patch.object(gate, "can_edit_gate1", return_value=True),
        patch.object(gate, "is_pilot_qa_source", return_value=True),
        patch.object(gate, "_disposable_qa_database", return_value=True),
    ):
        assert gate.source_write_allowed(db, {}, object(), source) is False
        with pytest.raises(HTTPException) as exc:
            gate._authorize(db, object(), 1, 2, write=True)
        assert exc.value.status_code == 403
        db.add.assert_not_called()
        db.commit.assert_not_called()
