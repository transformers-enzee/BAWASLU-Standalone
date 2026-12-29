"""Authenticated end-to-end API flow. Synthetic provider and public page only."""

import json, io, uuid
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.main import app
from app.models import User, AccessGrant, SessionToken
from app.db import get_db, Base
from app.ai7 import engine, storage, api, reader
from app.ai7.research import Provider

PACK = json.loads(
    (Path(__file__).parents[2] / "docs/ai7/AI-7-Acceptance.json").read_text()
)


def uid():
    return str(uuid.uuid4())


@pytest.fixture
def mock(monkeypatch):
    monkeypatch.setenv("BAWASLU_AI7_ENABLED", "true")
    monkeypatch.setenv("BAWASLU_STARTUP_READ_ONLY", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-fixture")
    db = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(
        db, tables=[User.__table__, AccessGrant.__table__, SessionToken.__table__]
    )
    storage.Base.metadata.create_all(db)

    def dep():
        with Session(db) as s:
            yield s

    with Session(db) as s:
        for i in range(2):
            u = User(
                full_name="Officer",
                email=f"officer{i}@example.org",
                password_hash="fixture",
            )
            s.add(u)
            s.flush()
            s.add(
                AccessGrant(
                    user_id=u.id,
                    access_role="National Analyst",
                    geographic_scope="Nationwide",
                    status="Active",
                    permissions_json=json.dumps({"view_intelligence": True}),
                )
            )
            s.add(SessionToken(token="ai7-" + str(i), user_id=u.id))
        s.commit()
    calls = []

    async def fake(self, stage, system, packet, **kwargs):
        calls.append((stage, packet))
        if stage.startswith("discovery"):
            return [
                {
                    "type": "web_search_call",
                    "status": "completed",
                    "action": {"sources": [{"url": "https://example.org/R1"}]},
                }
            ]
        if stage == "coverage":
            return {"query": ""}
        if stage.startswith("review"):
            ref = packet["evidence"][0]["id"]
            return dict(
                complete=True,
                accepted=[0],
                issues=[],
                measures=[
                    dict(
                        block=0,
                        label=k,
                        value=v,
                        metric="Reports",
                        unit="reports",
                        population="North",
                        kind="time",
                        quote=f"{k} {v}",
                        period="2025 Q1",
                        source=ref,
                    )
                    for k, v in [("January", 120), ("February", 90), ("March", 60)]
                ],
            )
        return dict(
            title="Reports",
            blocks=[
                dict(
                    text="Reports fell by 50% from 120 in January to 60 in March.",
                    refs=[s["id"] for s in packet["evidence"]],
                )
            ],
            suggestions=["Why?"],
        )

    async def read(*args, **kwargs):
        return dict(
            group="web",
            url="https://example.org/R1",
            excerpt=PACK["fixtures"]["REG"]["read"]["R1"],
            title="North register",
        )

    monkeypatch.setattr(Provider, "call", fake)
    monkeypatch.setattr(reader, "read", read)
    app.dependency_overrides[get_db] = dep
    try:
        with TestClient(app, headers={"Authorization": "Bearer ai7-0"}) as client:
            yield client, calls, db
    finally:
        app.dependency_overrides.pop(get_db, None)
        db.dispose()


ROOT = "/api/ai-7"


def ask(c, body):
    r = c.post(ROOT + "/chat", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_chart_autosave_retry_export(mock):
    from openpyxl import load_workbook
    from docx import Document
    from pypdf import PdfReader

    c, calls, db = mock
    cid = uid()
    body = dict(
        id=uid(),
        chat_id=cid,
        question="Show monthly intake figures for North office in Q1 2025.",
    )
    first = ask(c, body)
    assert first["saved"]
    t = first["turn"]
    assert t["series"][0]["kind"] == "line"
    assert ask(c, body)["turn"] == t
    path = ROOT + "/history/" + cid
    assert c.get(path).json()["turns"] == [t]
    assert c.get(path, headers={"Authorization": "Bearer ai7-1"}).status_code == 404
    assert (
        c.get(ROOT + "/history", headers={"Authorization": "Bearer ai7-1"}).json() == []
    )
    url = path + "/" + body["id"] + "/export/"
    for kind in ["xlsx", "docx", "pdf"]:
        r = c.get(url + kind + "?trail=true")
        assert r.status_code == 200
        f = io.BytesIO(r.content)
        if kind == "xlsx":
            assert load_workbook(f)["Data 1"]["B4"].value == 60
        if kind == "docx":
            assert any("50%" in p.text for p in Document(f).paragraphs)
        if kind == "pdf":
            assert "50%" in PdfReader(f).pages[0].extract_text()
    plot = ask(c, dict(body, id=uid(), question="Plot that."))["turn"]
    assert plot["blocks"] == t["blocks"] and plot["series"] == t["series"]
    assert [s for s, _ in calls] == ["discovery0", "author", "review0"]
    assert c.patch(path, json={"title": "Revised"}).is_success
    assert c.get(ROOT + "/history").json()[0]["title"] == "Revised"
    assert c.delete(path).is_success and c.get(path).status_code == 404


def test_retry_without_research(mock, monkeypatch):
    c, calls, _ = mock
    body = dict(id=uid(), chat_id=uid(), question="Show the intake trend in Q1.")
    with monkeypatch.context() as m:

        def full(*args):
            raise OverflowError

        m.setattr(storage, "save", full)
        result = ask(c, body)
        assert not result["saved"] and result["reason"] == "full"
    count = len(calls)
    url = ROOT + "/history/" + body["chat_id"] + "/" + body["id"] + "/retry"
    for _ in range(2):
        assert c.post(url).json()["saved"]
    assert len(calls) == count


def test_files_and_removal(mock):
    c, calls, _ = mock
    cid = uid()
    path = ROOT + "/files/" + cid
    r = c.post(
        path,
        files={
            "file": ("register.txt", PACK["fixtures"]["REG"]["read"]["R1"].encode())
        },
    )
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    body = dict(
        id=uid(),
        chat_id=cid,
        question="Show the intake trend in the attached register.",
    )
    t = ask(c, body)["turn"]
    assert t["sources"][0]["group"] == "attachment"
    assert not any(s.startswith("discovery") for s, _ in calls)
    assert c.delete(path + "/" + aid).is_success
    assert c.get(ROOT + "/history/" + cid).json()["turns"][0]["unavailable"]
    assert (
        c.get(ROOT + "/history/" + cid + "/" + body["id"] + "/export/pdf").status_code
        == 403
    )
    assert (
        c.post(ROOT + "/chat", json=dict(body, id=uid(), reference=t["id"])).status_code
        == 409
    )


def test_disabled_and_management(mock, monkeypatch):
    c, _, _ = mock
    body = dict(id=uid(), chat_id=uid(), question="Hello")
    assert c.post(ROOT + "/chat", json=dict(body, mode="management")).status_code == 403
    monkeypatch.setenv("BAWASLU_AI7_ENABLED", "false")
    assert c.get(ROOT + "/history").status_code == 404


def test_chart_error_does_not_mutate_answer(mock, monkeypatch):
    c, calls, _ = mock

    def broken(*a):
        raise ValueError()

    monkeypatch.setattr(engine, "charts", broken)
    t = ask(c, dict(id=uid(), chat_id=uid(), question="Show the intake trend in Q1."))[
        "turn"
    ]
    assert (
        t["visual_error"] and t["blocks"][0]["refs"] and "50%" in t["blocks"][0]["text"]
    )


def test_transform_and_dedupe_scope(mock):
    c, calls, _ = mock
    cid = uid()
    original = ask(
        c, dict(id=uid(), chat_id=cid, question="Show the intake trend in Q1.")
    )["turn"]
    for i in range(5):
        t = ask(
            c,
            dict(
                id=uid(),
                chat_id=cid,
                question="Simplify that.",
                action="simplify",
                reference=original["id"],
            ),
        )["turn"]
        assert t["sources"] == original["sources"]
    assert sum(s.startswith("discovery") for s, _ in calls) == 1


def test_midturn_revocation(mock, monkeypatch):
    c, calls, db = mock

    async def revoke(*args):
        with Session(db) as s:
            s.query(AccessGrant).update({AccessGrant.status: "Inactive"})
            s.commit()
        return {"blocks": [], "versions": [], "sources": []}

    monkeypatch.setattr(engine, "run", revoke)
    resp = c.post(
        ROOT + "/chat", json=dict(id=uid(), chat_id=uid(), question="Show the data")
    )
    assert resp.status_code == 403
    with Session(db) as s:
        assert not s.query(storage.Entry).count()


def test_document_first_separation(mock, monkeypatch):
    from fastapi import HTTPException

    c, calls, _ = mock
    protected = PACK["fixtures"]["DOC"]
    granted = [True]

    def docs(db, user, g, versions, q="", verify=False):
        if not versions:
            return []
        if not granted[0]:
            raise HTTPException(403, "Withdrawn")
        if verify:
            return []
        assert not calls
        return [
            dict(
                title="Juniper",
                group="documents",
                version=versions[0],
                excerpt=protected["private"]["D1"],
            )
        ]

    monkeypatch.setattr(storage, "documents", docs)
    cid = uid()
    body = dict(
        id=uid(),
        chat_id=cid,
        question="Compare targets in the PDF and the public charter.",
        source="documents_web",
        versions=[uid()],
        public_query=protected["allowed_public_query"],
    )
    result = ask(c, body)
    assert result["saved"] and result["turn"]["sources"][0]["group"] == "documents"
    assert calls[0][0] == "discovery0"
    assert all(
        x not in json.dumps(calls[0][1]) for x in protected["restricted_canaries"]
    )
    granted[0] = False
    assert c.get(ROOT + "/history/" + cid).json()["turns"][0]["unavailable"]
    assert (
        c.get(ROOT + "/history/" + cid + "/" + body["id"] + "/export/pdf").status_code
        == 403
    )
    assert (
        c.get(ROOT + "/history/" + cid + "/" + body["id"] + "/access").status_code
        == 403
    )


def test_web_after_radar(mock, monkeypatch):
    c, calls, _ = mock
    marker = "DISTRICT-A"
    accesses = []

    def scoped(db, g, q):
        accesses.append(q)
        return [dict(group="radar", record="INT-A", excerpt=marker, title="A")]

    monkeypatch.setattr(storage, "radar", scoped)
    cid = uid()
    answer = ask(
        c,
        dict(
            id=uid(), chat_id=cid, question="Explain district reports.", source="radar"
        ),
    )
    assert answer["turn"]["sources"][0]["excerpt"] == marker
    assert not any(s.startswith("discovery") for s, _ in calls)
    accesses.clear()
    calls.clear()
    answer = ask(
        c,
        dict(
            id=uid(), chat_id=cid, question="Explain public reports only.", source="web"
        ),
    )
    assert not accesses and not any(marker in json.dumps(x) for x in calls)
    assert marker not in json.dumps(answer)


def test_timeout_does_not_save(mock, monkeypatch):
    import asyncio

    c, _, db = mock
    monkeypatch.setenv("AI7_DEADLINE_SECONDS", "1")

    async def stall(*args):
        await asyncio.sleep(5)

    monkeypatch.setattr(engine, "run", stall)
    res = c.post(ROOT + "/chat", json=dict(id=uid(), chat_id=uid(), question="Hello"))
    assert res.status_code == 504
    assert not api.active
    with Session(db) as s:
        assert not s.query(storage.Entry).count()


def test_switch_perspectives_without_restarting_research(mock):
    c, calls, db = mock
    with Session(db) as session:
        session.query(AccessGrant).update(
            {AccessGrant.access_role: "National Leadership"}
        )
        session.commit()
    cid = uid()
    questions = next(k["turns"] for k in PACK["cases"] if k["id"] == "MODE-01")
    prev = None
    for q, mode in zip(
        questions, ["research", "management", "operational", "research"]
    ):
        t = ask(c, dict(id=uid(), chat_id=cid, question=q, mode=mode))["turn"]
        if prev:
            assert t["reference"] == prev["id"]
            assert t["sources"] == prev["sources"]
        assert t["mode"] == mode
        prev = t
    assert sum(s.startswith("discovery") for s, _ in calls) == 1


def test_same_id_requires_same_request(mock):
    c, calls, _ = mock
    req = dict(id=uid(), chat_id=uid(), question="Explain the trend.")
    turn = ask(c, req)["turn"]
    for edit in [
        dict(output="Malay"),
        dict(public_query="other"),
        dict(reference=uid()),
    ]:
        assert c.post(ROOT + "/chat", json=dict(req, **edit)).status_code == 409
    assert ask(c, req)["turn"] == turn
    assert sum(stage == "author" for stage, _ in calls) == 1
