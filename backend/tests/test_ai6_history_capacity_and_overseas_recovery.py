"""AI6 Phase 4.3: nonfatal history capacity and evidence recovery QA.

Model-free, owner-isolated tests. The production source audit is never bypassed.
"""
import json
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import User, AccessGrant
from app.access import profile
from app.ai6 import chat, history, recovery


@pytest.fixture
def owner_and_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(email="ai6-capacity-qa@example.gov", full_name="Capacity QA",
                    password_hash="fixture-only")
        db.add(user)
        db.flush()
        db.add(AccessGrant(
            user_id=user.id, access_role="National Analyst",
            geographic_scope="Nationwide", province="",
            permissions_json=json.dumps({"view_intelligence": True}),
            status="Active"))
        db.commit()
        yield db, user, profile(db, user)
    engine.dispose()


def question(cid, text="Explain public election supervision"):
    return {
        "conversationId": cid, "requestId": str(uuid.uuid4()),
        "question": text, "mode": "GENERAL_RESEARCH",
        "sourceMode": "WEB_ONLY",
    }


def public_research(*args, **kwargs):
    return {"status": "READ_SOURCES_AVAILABLE", "sources": [{
        "id": "WEB-CAP-01", "type": "PUBLIC_REPORT", "read_status": "READ",
        "url": "https://example.org/election-public",
        "title": "Public evidence",
        "excerpt": "A public election oversight report explains transparent "
                   "supervision, reported findings, and their review.",
    }]}


def generate(cfg, sources, status, scope, key, model, base, *, history=()):
    return {
        "title": "Election oversight",
        "body": "Officers review source-backed public oversight evidence. "
                "[[WEB-CAP-01]]",
        "draft": "", "table": {"title": "", "columns": [], "rows": []},
        "open_questions": [], "source_ids": ["WEB-CAP-01"],
    }, "COMPLETE"


def test_full_saved_chat_quota_does_not_block_repeated_questions(
        owner_and_db, monkeypatch):
    db, user, grant = owner_and_db
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-no-network")
    monkeypatch.setattr(history, "MAX_CHATS", 1)
    original_cid = str(uuid.uuid4())
    first = chat.run(
        question(original_cid), db, user, grant,
        researcher=public_research, synthesizer=generate)
    assert first["save_status"] == "SAVED"
    assert first["saved_chat_id"]
    for i in range(3):
        second = chat.run(
            question(str(uuid.uuid4()), "Explain public election supervision"),
            db, user, grant,
            researcher=public_research, synthesizer=generate)
        assert second["synthesis_status"] == "COMPLETE"
        assert second["answer"]["body"].startswith("Officers review")
        assert second["save_status"] == "HISTORY_FULL"
        assert second["saved_chat_id"] is None
        assert "not saved" in second["save_error"]
        assert "WEB-CAP-01" in str(second["answer"])
    # No automatic deletion and no ghost unsaved context.
    assert db.query(history.AI6SavedChat).count() == 1
    saved = history.open_saved(db, user, grant, first["saved_chat_id"])
    assert saved["message_count"] == 2
    # Existing saved conversations can still accept turns when chat count is full.
    next_turn = chat.run(
        question(original_cid, "What else is involved?"), db, user, grant,
        researcher=public_research, synthesizer=generate)
    assert next_turn["save_status"] == "SAVED"
    assert history.open_saved(db, user, grant, first["saved_chat_id"])[
        "message_count"] == 4


def test_turn_quota_does_not_discard_completed_answer(
        owner_and_db, monkeypatch):
    db, user, grant = owner_and_db
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-no-network")
    monkeypatch.setattr(history, "MAX_TURNS", 1)
    cid = str(uuid.uuid4())
    first = chat.run(question(cid), db, user, grant,
                     researcher=public_research, synthesizer=generate)
    second = chat.run(question(cid, "What are the next steps?"), db, user,
                      grant, researcher=public_research, synthesizer=generate)
    assert first["save_status"] == "SAVED"
    assert second["save_status"] == "HISTORY_FULL"
    assert second["answer"]
    assert len(history.current_turns(db, user, grant, cid)) == 1


def test_history_permission_failure_still_fails_closed(
        owner_and_db, monkeypatch):
    db, user, grant = owner_and_db
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-no-network")
    def forbidden(*args):
        raise HTTPException(403, "access revoked")
    monkeypatch.setattr(history, "append", forbidden)
    with pytest.raises(HTTPException) as exc:
        chat.run(question(str(uuid.uuid4())), db, user, grant,
                 researcher=public_research, synthesizer=generate)
    assert exc.value.status_code == 403


def test_panwaslu_ln_read_body_can_support_exact_scoped_quotes():
    q = ("Does the election supervisor have overseas offices and "
         "responsibilities? Are these temporary or permanent?")
    source = {
        "id": "WEB-LN-01", "type": "PUBLIC_OFFICIAL",
        "url": "https://example.org/public-ln", "read_status": "READ",
        "excerpt": (
            "An election supervision office publishes information about "
            "appointed representatives for public accountability.\n\n"
            "Panwaslu LN officers supervise elections and communicate "
            "overseas findings during the voting period. "
            "Some teams coordinate with local representatives and "
            "submit reports through the election administration."
        ),
    }
    output = recovery.bounded_read_excerpts(q, [source], "English")
    assert output is not None
    assert "[[WEB-LN-01]]" in output["body"]
    assert "Panwaslu LN officers" in output["body"]
    assert output["source_ids"] == ["WEB-LN-01"]
    assert "independently verified conclusions" in output["body"]
    domestic = dict(source, id="WEB-DOMESTIC-02",
                    excerpt=(
                        "Election supervision officers work within their "
                        "domestic district to prepare public reports. "
                        "The committee meets in its local district "
                        "office to inspect evidence each week."
                    ))
    assert recovery.bounded_read_excerpts(q, [domestic], "English") is None


def test_same_read_sources_can_retry_only_with_question_relevant_evidence():
    q = ("Which overseas supervisory offices were appointed, "
         "what are their responsibilities?")
    pages = [{
        "id": "WEB-LN-01", "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "url": "https://example.org/ln-a", "excerpt": (
            "Panwaslu LN teams monitor election activities abroad and "
            "coordinate reports with authorized election supervisors. "
            "Representatives review evidence in their assigned country."
        ),
    }, {
        "id": "WEB-LN-02", "type": "PUBLIC_REPORT", "read_status": "READ",
        "url": "https://example.org/ln-b", "excerpt": (
            "A public overseas election commission records appointments "
            "to supervisory teams for election reporting. "
            "These offices have duties to monitor and document issues."
        ),
    }]
    cfg = {"question": q, "today": "2026-12-29",
           "source_verification": {"status": "EVIDENCE_LIMITED",
                                   "initial_audit_status": "UNSUPPORTED_CLAIMS"}}
    calls = []
    def no_new(q, **kwargs):
        calls.append("research")
        return {"status": "READ_SOURCES_AVAILABLE", "sources": pages}
    def audited(c, sources, status, scope, key, model, base, *, history):
        calls.append("audit")
        c["source_verification"] = {"status": "MODEL_REVIEW_NO_ISSUES"}
        return {"title": "Supported answer",
                "body": "The READ evidence supports this narrower statement.",
                "source_ids": ["WEB-LN-01"]}, "COMPLETE"
    original = {"title": "Evidence-limited answer",
                "body": "Not enough evidence."}
    reply, status, used = chat._recover_initial_evidence(
        cfg, original, "COMPLETE", pages, q, "READ_SOURCES_AVAILABLE",
        {}, "fixture-key", "fixture-model", "https://example.invalid",
        [], researcher=no_new, synthesizer=audited)
    assert status == "COMPLETE"
    assert calls == ["research", "audit"]
    assert reply["title"] == "Supported answer"
    assert len(used) == len(pages)
    assert cfg["first_attempt_recovery"]["reason"] == "VERIFIED_RECOVERY"
