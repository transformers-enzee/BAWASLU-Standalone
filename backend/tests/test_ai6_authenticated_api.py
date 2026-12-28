"""Authenticated AI-6 HTTP + private SQLite persistence regression.

Real FastAPI auth and API dependencies; synthetic data and mocked model only.
No Supabase, live web calls, or Render changes.
"""
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db import Base,get_db
from app.models import User,SessionToken,AccessGrant
from app.ai6 import chat,history
from app.ai5.persistence import AI5SavedChat
from app.dania.persistence import DANIASavedChat


@pytest.fixture
def fixture(monkeypatch):
    monkeypatch.setenv("BAWASLU_AI6_ENABLED","true")
    monkeypatch.setenv("BAWASLU_STARTUP_READ_ONLY","1")
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-only")
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    users=[]
    with Session(engine) as session:
        for i in (1,2):
            user=User(email=f"ai6-http-{i}@example.invalid",full_name=f"Test officer {i}",password_hash="fixture")
            session.add(user);session.flush()
            session.add(AccessGrant(user_id=user.id,access_role="National Analyst",
                geographic_scope="Nationwide",status="Active",
                permissions_json=json.dumps({"view_intelligence":True})))
            token=f"ai6-fixture-token-{i}"
            session.add(SessionToken(token=token,user_id=user.id))
            users.append({"id":user.id,"token":token})
        session.commit()
    def get_fixture_db():
        with Session(engine) as session:yield session
    def research(*args,**kwargs):
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{
            "id":"WEB-FIXTURE-1","type":"PUBLIC_REPORT","read_status":"READ",
            "title":"Fixture page","url":"https://example.org/fixture",
            "excerpt":"Synthetic evidence solely for the offline test"}]}
    def synthesize(cfg,sources,status,scope,key,model,base,*,history=()):
        return {"title":"Synthetic public answer","body":"A fixture finding [[WEB-FIXTURE-1]].",
            "draft":"","table":{"title":"","columns":[],"rows":[]},
            "open_questions":[],"source_ids":["WEB-FIXTURE-1"]},"COMPLETE"
    monkeypatch.setattr(chat.research,"collect_public",research)
    monkeypatch.setattr(chat.reasoning,"synthesize",synthesize)
    app.dependency_overrides[get_db]=get_fixture_db
    try:
        with TestClient(app) as client:yield client,engine,users
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()


def auth(user):return {"Authorization":"Bearer "+user["token"]}


def question(cid=None,rid=None):
    return {"conversationId":cid or str(uuid.uuid4()),
            "requestId":rid or str(uuid.uuid4()),
            "question":"Explain impartial election observation",
            "sourceMode":"WEB_ONLY","mode":"GENERAL_RESEARCH"}


def test_real_auth_and_isolated_saved_history(fixture):
    client,engine,users=fixture
    first,other=users
    assert client.get("/api/ai-6/saved").status_code==401
    req=question()
    r=client.post("/api/ai-6/chat",headers=auth(first),json=req)
    assert r.status_code==200,r.text
    result=r.json()
    assert result["assistant"]=="AI-6" and result["save_status"]=="SAVED"
    sid=result["saved_chat_id"]
    replay=client.post("/api/ai-6/chat",headers=auth(first),json=req)
    assert replay.status_code==200 and replay.json()["saved_chat_id"]==sid
    assert replay.json()["turn_id"]==result["turn_id"]
    assert replay.json()["synthesis_status"]=="SAVED_SNAPSHOT"
    assert client.get("/api/ai-6/saved",headers=auth(other)).json()["saved_chats"]==[]
    assert client.get("/api/ai-6/saved/"+sid,headers=auth(other)).status_code==404
    view=client.get("/api/ai-6/saved/"+sid,headers=auth(first))
    assert view.status_code==200 and view.json()["message_count"]==2
    assert view.json()["messages"][1]["data"]["saved_chat_id"]==sid
    assert "Synthetic evidence solely" not in str(view.json())
    with Session(engine) as session:
        assert session.query(history.AI6SavedChat).count()==1
        assert session.query(AI5SavedChat).count()==0
        assert session.query(DANIASavedChat).count()==0
    amended={**req,"mode":"BAWASLU_ACTION"}
    assert client.post("/api/ai-6/chat",headers=auth(first),json=amended).status_code==409


def test_rename_delete_access_revocation_and_flag(fixture,monkeypatch):
    client,engine,users=fixture
    first,other=users
    r=client.post("/api/ai-6/chat",headers=auth(first),json=question())
    assert r.status_code==200
    sid=r.json()["saved_chat_id"]
    path="/api/ai-6/saved/"+sid
    assert client.patch(path,headers=auth(other),json={"title":"Other title"}).status_code==404
    renamed=client.patch(path,headers=auth(first),json={"title":"  AI-6 revised title "})
    assert renamed.status_code==200 and renamed.json()["title"]=="AI-6 revised title"
    with Session(engine) as session:
        session.query(AccessGrant).filter_by(user_id=first["id"]).update({"status":"Inactive"})
        session.commit()
    assert client.get(path,headers=auth(first)).status_code==403
    with Session(engine) as session:
        session.query(AccessGrant).filter_by(user_id=first["id"]).update({"status":"Active"})
        session.commit()
    monkeypatch.setenv("BAWASLU_AI6_ENABLED","false")
    assert client.get(path,headers=auth(first)).status_code==404
    assert client.get("/api/ai-5/saved",headers=auth(first)).status_code==200
    monkeypatch.setenv("BAWASLU_AI6_ENABLED","true")
    assert client.delete(path,headers=auth(first)).json()["ok"] is True
    assert client.get(path,headers=auth(first)).status_code==404


def test_authentication_ready_but_database_not_provisioned(monkeypatch):
    monkeypatch.setenv("BAWASLU_AI6_ENABLED","true")
    monkeypatch.setenv("BAWASLU_STARTUP_READ_ONLY","1")
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine,tables=[User.__table__,SessionToken.__table__,AccessGrant.__table__])
    with Session(engine) as session:
        user=User(email="ai6-missing@example.invalid",full_name="Fixture",password_hash="fixture")
        session.add(user);session.flush()
        session.add(AccessGrant(user_id=user.id,access_role="National Analyst",
            geographic_scope="Nationwide",status="Active",permissions_json='{"view_intelligence":true}'))
        session.add(SessionToken(token="ai6-missing-table-token",user_id=user.id))
        session.commit()
    def get_fixture_db():
        with Session(engine) as session:yield session
    app.dependency_overrides[get_db]=get_fixture_db
    try:
        with TestClient(app) as client:
            r=client.get("/api/ai-6/saved",headers={"Authorization":"Bearer ai6-missing-table-token"})
            assert r.status_code==503 and "not provisioned" in r.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()



def test_showcase_preflight_requires_identity_and_model(fixture,monkeypatch):
    client,engine,users=fixture
    assert client.get("/api/ai-6/readiness").status_code==401
    ready=client.get("/api/ai-6/readiness",headers=auth(users[0]))
    assert ready.status_code==200
    assert ready.json()=={"assistant":"AI-6","status":"READY","model_configured":True,
       "persistence":"READY","research_scope":"PUBLIC_WEB_ONLY",
       "internal_sources":False,"actions_executed":False}
    monkeypatch.delenv("OPENAI_API_KEY",raising=False)
    not_ready=client.get("/api/ai-6/readiness",headers=auth(users[0]))
    assert not_ready.status_code==200
    assert not_ready.json()["status"]=="MODEL_NOT_CONFIGURED"
    monkeypatch.setenv("BAWASLU_AI6_ENABLED","false")
    assert client.get("/api/ai-6/readiness",headers=auth(users[0])).status_code==404


def test_qa04_real_chat_api_reports_safe_pdf_and_case_read_diagnostics(
        fixture, monkeypatch):
    client, _engine, users = fixture

    def observed_research(*args, **kwargs):
        return {
            "status": "READ_SOURCES_AVAILABLE",
            "sources": [{
                "id": "WEB-PRIMARY-REAL", "type": "PUBLIC_OFFICIAL",
                "read_status": "READ",
                "url": "https://jdih.bawaslu.go.id/peraturan/download?"
                       "id=perbawaslu_2022_1_salinanperaturanbawaslunomor7tahun2022.pdf",
                "title": "Perbawaslu 7/2022",
                "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
                "excerpt": "Actual provision content would be here. "
                           "Pasal 15 kajian awal, Pasal 16 pleno, "
                           "Pasal 17 registrasi."
            }],
            "ai6_direct_primary_pdf_read": "READ",
            "ai6_direct_pemilu_case_read": "UNAVAILABLE",
            "ai6_priority_pemilu_case_id": "",
            "ai6_pemilu_case_probes": [
                {"case": "SUMENEP", "result": "REJECTED_INACCESSIBLE"},
                {"case": "SUMSEL", "result": "READER_FAILED"},
            ],
        }

    monkeypatch.setattr(chat.research, "collect_public", observed_research)
    req = question()
    req["question"] = (
        "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
        "Pemilu dari tahap penerimaan sampai tindak lanjut. "
        "Sertakan dasar hukum dan contoh kasus."
    )
    result = client.post("/api/ai-6/chat", headers=auth(users[0]), json=req)
    assert result.status_code == 200, result.text
    output = result.json()
    evidence = output["ai6_qa04_retrieval"]
    assert evidence["primary_pdf"] == "READ"
    assert evidence["national_pemilu_case"] == "UNAVAILABLE"
    assert evidence["primary_pdf_source_url"].startswith(
        "https://jdih.bawaslu.go.id/peraturan/download?")
    assert evidence["case_read_probes"] == [
        {"case": "SUMENEP", "result": "REJECTED_INACCESSIBLE"},
        {"case": "SUMSEL", "result": "READER_FAILED"},
    ]
    assert "Actual provision content would be here" not in str(output)
    assert output["synthesis_status"] == "COMPLETE"


def test_qa04b_authenticated_followup_keeps_previous_primary_law(
        fixture, monkeypatch):
    """Real /chat: new plenary PDF plus old owner-checked law, no topic leak."""
    from app.ai6 import law_sources

    client, _engine, users = fixture
    qa04 = (
        "Jelaskan bagaimana Bawaslu menangani laporan dugaan pelanggaran "
        "Pemilu dari tahap penerimaan hingga tindak lanjut. Sertakan "
        "dasar hukum dan contoh kasus."
    )
    qa04b = (
        "Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
        "hasil kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan "
        "fungsi, waktu pelaksanaan, dan hasil masing-masing tahap "
        "berdasarkan Perbawaslu Nomor 7 Tahun 2022."
    )
    early = {
        "id": law_sources.SOURCE_ID,
        "read_status": "READ", "type": "PUBLIC_OFFICIAL",
        "url": law_sources.OFFICIAL_PDF,
        "title": "Perbawaslu 7/2022 Pasal 15-17",
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "excerpt": "Pasal 15 kajian awal dan persyaratan laporan. "
                   "Pasal 16 hasil kajian awal diputuskan dalam rapat pleno. "
                   "Pasal 17 laporan dicatatkan dalam register.",
    }
    late = {
        "id": law_sources.FOLLOWUP_SOURCE_ID,
        "read_status": "READ", "type": "PUBLIC_OFFICIAL",
        "url": law_sources.JDIH_PDF,
        "title": "Perbawaslu 7/2022 Pasal 36, 37, 48, 49",
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": (
            "Pasal 36 Kajian dugaan pelanggaran berisi daftar bukti, "
            "fakta dan analisis serta kesimpulan. Kajian diputuskan "
            "dalam rapat pleno Bawaslu. Pasal 37 mengatur hasil kajian. "
            "Pasal 48 penghentian dibahas dalam rapat pleno. "
            "Pasal 49 rekomendasi kepada instansi berwenang "
            "diputuskan melalui rapat pleno."
        ),
    }
    seen = []

    def research(query, *args, **kwargs):
        seen.append(query)
        if len(seen) == 1:
            return {
                "status": "READ_SOURCES_AVAILABLE", "sources": [early],
                "ai6_direct_primary_pdf_read": "READ",
            }
        return {
            "status": "READ_SOURCES_AVAILABLE", "sources": [late],
            "ai6_direct_later_plenary_pdf_read": "READ",
        }

    synthesized = []

    def synthesize(cfg, sources, status, scope, key, model, base, *, history=()):
        synthesized.append({
            "question": cfg["question"],
            "ids": [row["id"] for row in sources],
            "history": history,
        })
        return {
            "title": "Perbandingan pleno Pemilu",
            "body": (
                "Tahapan kajian awal sebelum registrasi dan "
                "kajian pemeriksaan setelah klarifikasi. "
                "[[" + sources[0]["id"] + "]]"),
            "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [],
            "source_ids": [sources[0]["id"]],
        }, "COMPLETE"

    monkeypatch.setattr(chat.research, "collect_public", research)
    monkeypatch.setattr(chat.reasoning, "synthesize", synthesize)

    cid = str(uuid.uuid4())
    first = question(cid=cid)
    first["question"] = qa04
    r1 = client.post("/api/ai-6/chat", headers=auth(users[0]), json=first)
    assert r1.status_code == 200, r1.text
    assert r1.json()["save_status"] == "SAVED"

    follow = question(cid=cid)
    follow["question"] = qa04b
    r2 = client.post("/api/ai-6/chat", headers=auth(users[0]), json=follow)
    assert r2.status_code == 200, r2.text
    out = r2.json()
    assert out["save_status"] == "SAVED"
    assert len(seen) == 2
    assert qa04b in seen[1]
    assert "Bawaslu election supervision" in seen[1]
    assert qa04 not in seen[1]  # no previous question sent to public search
    assert synthesized[-1]["ids"] == [
        law_sources.FOLLOWUP_SOURCE_ID, law_sources.SOURCE_ID]
    assert out["ai6_qa04_retrieval"]["later_plenary_pdf"] == "READ"
    assert out["ai6_qa04_retrieval"]["later_plenary_pdf_source_url"] == (
        law_sources.JDIH_PDF)
    assert out["source_verification"]["status"] == "NOT_RUN"


def test_qa05_authenticated_four_turn_public_context_and_topic_switch(
        fixture, monkeypatch):
    """Actual AI6 chat contract, forcing fresh WWW for every turn.

    A follow-up must carry only READ public source excerpts from this
    owner's immediate conversation, not stale assistant prose or metadata.
    """
    from app.ai6 import law_sources

    client, _db_engine, users = fixture
    cid = str(uuid.uuid4())
    q1 = ("Jelaskan bagaimana Bawaslu menangani laporan dugaan "
          "pelanggaran Pemilu dari tahap penerimaan sampai tindak lanjut.")
    q2 = ("Berdasarkan penjelasan sebelumnya, apa perbedaan antara rapat pleno "
          "hasil kajian awal dan rapat pleno hasil pemeriksaan? Jelaskan "
          "berdasarkan Perbawaslu Nomor 7 Tahun 2022.")
    q3 = "Mengapa laporan tersebut bisa dihentikan?"
    q4 = "Apa dasar hukumnya dan siapa yang memutuskan penghentian tersebut?"
    q5 = "Explain customer retention strategies in English."

    primary = {
        "id": law_sources.SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Perbawaslu 7/2022 Pasal 15-17",
        "url": law_sources.OFFICIAL_PDF,
        "document_type": "PDF_VERIFIED_SELECTED_ARTICLE_PAGES",
        "excerpt": ("Pasal 15 kajian awal memeriksa syarat laporan. "
                    "Pasal 16 hasil kajian awal diputuskan melalui pleno. "
                    "Pasal 17 registrasi laporan setelah kajian awal.")
    }
    later = {
        "id": law_sources.FOLLOWUP_SOURCE_ID,
        "type": "PUBLIC_OFFICIAL", "read_status": "READ",
        "title": "Perbawaslu 7/2022 Pasal 36/37/48/49",
        "url": law_sources.JDIH_PDF,
        "document_type": "PDF_VERIFIED_PLENARY_ARTICLE_PAGES",
        "excerpt": ("Pasal 36 kajian lengkap dengan fakta dan rekomendasi. "
                    "Pasal 37 klasifikasi hasil. Pasal 48 penghentian "
                    "laporan diputuskan oleh pleno. Pasal 49 rekomendasi "
                    "pelanggaran peraturan lain diputuskan melalui pleno.")
    }
    unrelated = {
        "id": "WEB-UNRELATED-RETENTION",
        "type": "PUBLIC_REPORT", "read_status": "READ",
        "title": "Public customer retention case study",
        "url": "https://example.org/customer-retention",
        "excerpt": "Customer retention improves with reliable onboarding."
    }
    captured = []

    def fake_research(query, *args, **kwargs):
        if query.startswith(q1):
            rows = [primary]
        elif query.startswith(q2):
            rows = [later]
        elif query.startswith(q3):
            rows = []
        elif query.startswith(q4):
            rows = []
        elif query.startswith(q5):
            rows = [unrelated]
        else:
            raise AssertionError("Unexpected research query")
        return {"status": "READ_SOURCES_AVAILABLE",
                "sources": [dict(x) for x in rows]}

    def fake_synthesis(cfg, sources, status, scope, key, model, base,
                       *, history=()):
        ids = [s["id"] for s in sources]
        captured.append({"question": cfg["question"],
                         "ids": ids, "history_size": len(history)})
        return {
            "title": "Synthetic QA05", "body": "Evidence-bound test result.",
            "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [], "source_ids": ids,
        }, "COMPLETE"

    monkeypatch.setattr(chat.research, "collect_public", fake_research)
    monkeypatch.setattr(chat.reasoning, "synthesize", fake_synthesis)
    monkeypatch.setattr(chat, "needs_tools",
                        lambda *args, **kwargs: True)

    outputs = []
    for prompt in (q1, q2, q3, q4, q5):
        req = question(cid=cid)
        req["question"] = prompt
        r = client.post("/api/ai-6/chat", headers=auth(users[0]), json=req)
        assert r.status_code == 200, r.text
        assert r.json()["save_status"] == "SAVED"
        outputs.append(r.json())

    old_ids = {law_sources.SOURCE_ID, law_sources.FOLLOWUP_SOURCE_ID}
    assert old_ids.issubset(set(captured[2]["ids"]))
    assert old_ids.issubset(set(captured[3]["ids"]))
    assert captured[4]["ids"] == ["WEB-UNRELATED-RETENTION"]
    assert captured[2]["history_size"] >= 1
    assert outputs[4]["sources"][0]["url"] == unrelated["url"]
    assert law_sources.JDIH_PDF not in str(outputs[4])
    assert "excerpt" not in outputs[3]["sources"][0]


def test_saved_public_followup_uses_the_same_audit_and_scope_gates(
        fixture, monkeypatch):
    """Live chat path: search-free follow-ups must not evade verification.

    The preceding publicly READ evidence is reused only for a matched
    owner-authorized Bawaslu topic, not for an independent or fresh query.
    """
    client, _db_engine, users = fixture
    cid = str(uuid.uuid4())
    first = ("How does Bawaslu use technology to detect and prevent "
             "election violations in Indonesia?")
    followup = ("What are the limitations of these technologies and "
                "how can Bawaslu improve them?")
    unrelated = "Explain customer retention strategies in English."
    fresh = "What are the latest election monitoring developments today?"
    observed = []
    research_calls = []

    def research(query, *args, **kwargs):
        research_calls.append(query)
        return {
            "status": "READ_SOURCES_AVAILABLE",
            "sources": [{
                "id": "WEB-FIXTURE-1",
                "type": "PUBLIC_OFFICIAL", "read_status": "READ",
                "title": "Bawaslu technology supervision",
                "url": "https://www.bawaslu.go.id/technology-supervision",
                "excerpt": ("Bawaslu reports use of public reporting and "
                            "digital supervision to identify election issues."),
            }],
        }

    def synthesize(cfg, sources, status, scope, key, model, base, *,
                   history=()):
        ids = [row["id"] for row in sources]
        observed.append({
            "question": cfg["question"],
            "ids": ids,
            "audit": cfg["source_support_audit_required"],
            "scope": cfg["ai6_ai5_scope_review"],
            "history_size": len(history),
        })
        return {
            "title": "Synthetic verified-routing fixture",
            "body": ("The official source describes digital supervision. "
                     "[[WEB-FIXTURE-1]]" if ids else
                     "This unrelated topic has no inherited evidence."),
            "draft": "",
            "table": {"title": "", "columns": [], "rows": []},
            "open_questions": [],
            "source_ids": ids,
        }, "COMPLETE"

    monkeypatch.setattr(chat, "needs_tools",
                        lambda cfg, *args: cfg["question"] == first)
    monkeypatch.setattr(chat.research, "collect_public", research)
    monkeypatch.setattr(chat.reasoning, "synthesize", synthesize)
    results = []
    for prompt in (first, followup, unrelated, fresh):
        req = question(cid=cid)
        req["question"] = prompt
        response = client.post("/api/ai-6/chat",
                               headers=auth(users[0]), json=req)
        assert response.status_code == 200, response.text
        results.append(response.json())

    assert len(research_calls) == 1
    assert observed[0]["ids"] == ["WEB-FIXTURE-1"]
    assert observed[1]["ids"] == ["WEB-FIXTURE-1"]
    assert observed[1]["history_size"] >= 1
    assert observed[1]["audit"] is True
    assert observed[1]["scope"] is True
    assert results[1]["research_status"] == "PRIOR_READ_SNAPSHOT"
    assert observed[2]["ids"] == []
    assert observed[2]["audit"] is False
    assert observed[2]["scope"] is False
    assert results[2]["sources"] == []
    assert results[3]["synthesis_status"] == "CURRENT_EVIDENCE_UNAVAILABLE"
    assert results[3]["sources"] == []
    assert len(observed) == 3
