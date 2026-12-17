"""D3.2 extraction, real PostgreSQL migration, authentication and isolation."""
import io
import json
import os
from pathlib import Path
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from reportlab.pdfgen import canvas
from pypdf import PdfWriter
from app.db import Base,get_db
from app.models import User,AccessGrant,SessionToken
from app.dania.persistence import DANIASavedChat
from app.dania.knowledge import ingestion,api,storage,governance,orchestrator,internal,qa_approval,private_processing
import hashlib
import httpx
from docx import Document
from openpyxl import Workbook

def pdf():
    b=io.BytesIO();c=canvas.Canvas(b)
    c.drawString(50,700,"Synthetic regulation prevention uniquekeyword");c.showPage()
    c.drawString(50,700,"Synthetic procedure corrective measures");c.save()
    return b.getvalue()

def test_extraction_retains_actual_page_numbers():
    result=ingestion.extract_pdf("test.pdf",pdf())
    assert result["pages"]==result["readable_pages"]==2
    assert [c["page"] for c in result["chunks"]]==[1,2]
    assert all(c["section_label"]=="" for c in result["chunks"])
    assert "uniquekeyword" in result["chunks"][0]["text_content"]

@pytest.mark.parametrize("name,data",[("test.exe",b"%PDF-fake"),("test.pdf",b"not pdf"),("test.pdf",b"%PDF-invalid")])
def test_invalid_file_rejected(name,data):
    with pytest.raises(HTTPException) as error:ingestion.extract_pdf(name,data)
    assert error.value.status_code==422

def test_scanned_blank_pdf_rejected():
    writer=PdfWriter();writer.add_blank_page(width=612,height=792)
    b=io.BytesIO();writer.write(b)
    with pytest.raises(HTTPException,match="No selectable text"):ingestion.extract_pdf("blank.pdf",b.getvalue())

def test_independent_startup_and_default_disabled(monkeypatch, isolated_dania_app):
    app=isolated_dania_app
    assert not any("dania_knowledge_" in name for name in Base.metadata.tables)
    monkeypatch.delenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED",raising=False)
    monkeypatch.setenv("BAWASLU_DANIA_ENABLED","true")
    # Authentication resolves get_db before rejecting an anonymous request.
    # Supply an empty in-memory database, never the configured shared database.
    from sqlalchemy.pool import StaticPool
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    def anonymous_test_db():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db]=anonymous_test_db
    client=TestClient(app)
    try:
        assert client.get("/api/dania-knowledge/documents").status_code==404
        assert "dania_knowledge_enabled" not in client.get("/api/public-settings").json()["public_settings"]
        monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED","true")
        assert client.get("/api/dania-knowledge/documents").status_code==401
        assert client.get("/api/public-settings").json()["public_settings"]["dania_knowledge_enabled"] is True
    finally:
        client.close()
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()

@pytest.fixture
def pg(monkeypatch, isolated_dania_app):
    url=os.getenv("DANIA_KNOWLEDGE_QA_DATABASE_URL")
    if not url:pytest.skip("PostgreSQL migration verification runs in dedicated CI step")
    target=make_url(url)
    assert target.host=="127.0.0.1" and target.database=="dania_ci" and target.username=="postgres"
    app=isolated_dania_app
    eng=create_engine(url)
    Base.metadata.create_all(eng,tables=[User.__table__,AccessGrant.__table__,SessionToken.__table__,DANIASavedChat.__table__])
    with eng.begin() as conn:
        for role in ("anon","authenticated","service_role"):
            conn.execute(text("CREATE ROLE "+role+" NOLOGIN"))
            conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO "+role))
    migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612030001_dania_knowledge_depository.sql"
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(migration.read_text(),prepare=False)
        conn.commit()
        conn.connection.driver_connection.execute(migration.with_name('202612030002_dania_knowledge_storage.sql').read_text(),prepare=False)
        conn.commit()
        conn.connection.driver_connection.execute(migration.with_name('202612030003_dania_knowledge_governance.sql').read_text(),prepare=False)
        conn.commit()
        conn.connection.driver_connection.execute(migration.with_name('202612030004_dania_knowledge_database_originals.sql').read_text(),prepare=False)
        conn.commit()
        conn.connection.driver_connection.execute(migration.with_name('202612100001_dania_manual_categories.sql').read_text(),prepare=False)
        conn.commit()
    with Session(eng) as db:
        for name,role,scope,province,permissions in [
          ("national","National Administrator","Nationwide","",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True,"human_validation":True}),
          ("west","Provincial Analyst","Province","Jawa Barat",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True}),
          ("east","Provincial Administrator","Province","Jawa Timur",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True,"human_validation":True}),
          ("viewer","Viewer","Nationwide","",{"view_intelligence":True}),
          ("westreview","Provincial Administrator","Province","Jawa Barat",{"view_intelligence":True,"human_validation":True}),
          ("westreader","Viewer","Province","Jawa Barat",{"view_intelligence":True})]:
            user=User(email=name+"@example.invalid",full_name=name,password_hash="unused")
            db.add(user);db.flush()
            db.add(SessionToken(token="synthetic-"+name,user_id=user.id))
            db.add(AccessGrant(user_id=user.id,access_role=role,geographic_scope=scope,province=province,status="Active",permissions_json=json.dumps(permissions)))
        db.commit()
    def override():
        with Session(eng) as db:yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setenv("BAWASLU_DANIA_ENABLED","true")
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED","true")
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_ENABLED","true")
    store=FakeStorage()
    monkeypatch.setattr(storage,"store_for",lambda db:store)
    client=TestClient(app)
    try:yield eng,client,store
    finally:
        client.close();app.dependency_overrides.pop(get_db,None);eng.dispose()

def test_real_migration_upload_search_download_scope_and_rls(pg,monkeypatch):
    eng,client,store=pg
    from app.dania.knowledge import screening
    # Preserve and exercise the pre-198.6 migration contracts before installing the new schema.
    monkeypatch.setattr(screening,'required',lambda:False)
    # Exercise historical migration/reviewer compatibility explicitly in CI only.
    # The actual 191.8 runtime always returns True from private_mode().
    runtime_private_mode=api.private_mode
    monkeypatch.setattr(api,'private_mode',lambda:False)
    def auth(who):return {"Authorization":"Bearer synthetic-"+who}
    base="/api/dania-knowledge"
    fields={"title":"Synthetic West regulation","issuer":"Synthetic office","version_label":"v1","document_type":"REGULATION","document_number":"KD-QA-014"}
    def upload(who):return client.post(base+"/upload",headers=auth(who),data=fields,files={"file":("test.pdf",pdf(),"application/pdf")})
    with eng.connect() as conn:
        for table in api.TABLES:
            assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass(:n)"),{"n":"public."+table}).scalar() is True
            for role in ("anon","authenticated","service_role"):
                for privilege in ("SELECT","INSERT","UPDATE","DELETE"):
                    assert not conn.execute(text("SELECT has_table_privilege(:r,:t,:p)"),{"r":role,"t":"public."+table,"p":privilege}).scalar()
        assert conn.execute(text("SELECT to_regclass('public.ix_dania_k_chunks_fts') IS NOT NULL")).scalar()
    assert upload("viewer").status_code==403
    created=upload("west")
    assert created.status_code==201,created.text
    record=created.json();vid=record["version_id"]
    assert record["review_status"]=="PENDING_REVIEW" and not record["ai_processing_allowed"]
    legacy_list=client.get(base+"/documents",headers=auth("west")).json()
    assert legacy_list["approval_schema_ready"] is False and legacy_list["can_upload"] is True and legacy_list["qa_auto_approval"] is False
    assert client.get(base+"/documents?q=uniquekeyword",headers=auth("west")).json()["documents"][0]["version_id"]==vid
    assert client.get(base+"/documents",headers=auth("east")).json()["documents"]==[]
    assert client.get(base+"/documents",headers=auth("viewer")).json()["documents"]==[]
    assert client.get(base+"/documents",headers=auth("national")).json()["documents"][0]["version_id"]==vid
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("east")).status_code==404
    result=client.get(base+"/versions/"+vid+"/download",headers=auth("west"))
    assert result.status_code==200 and result.content.startswith(b"%PDF-")
    assert result.headers["cache-control"]=="private, no-store"
    with eng.connect() as conn:
        row=conn.execute(text("SELECT content_bytes,storage_path,file_size_bytes,file_format FROM public.dania_knowledge_versions WHERE id=:id"),{"id":vid}).mappings().one()
        assert row["content_bytes"] is None and row["file_format"]=="PDF"
        assert store.objects[row["storage_path"]]==result.content and row["file_size_bytes"]==len(result.content)
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_audit_events")).scalar()==1
        assert conn.execute(text("SELECT authority_rank FROM public.dania_knowledge_versions WHERE id=:id"),{"id":vid}).scalar() is None
    dup=client.post(base+"/upload",headers=auth("west"),data=fields,files={"file":("test.pdf",result.content,"application/pdf")})
    assert dup.status_code==409
    # Legacy PDF compatibility without removing or moving bytes.
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_versions SET storage_path=NULL,content_bytes=:raw WHERE id=:id"),{"raw":result.content,"id":vid})
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("west")).content==result.content
    versions=[vid]
    for name,raw in sample_files():
        created=client.post(base+"/upload",headers=auth("west"),data={**fields,"title":"Synthetic sample "+name,"document_number":""},files={"file":(name,raw,"application/octet-stream")})
        assert created.status_code==201,created.text
        data=created.json();assert data["storage_backend"]=="PRIVATE_BUCKET" and not data["ai_processing_allowed"]
        v=data["version_id"];versions.append(v)
        assert client.get(base+"/versions/"+v+"/download",headers=auth("east")).status_code==404
        assert client.get(base+"/versions/"+v+"/download",headers=auth("west")).content==raw
        assert client.get(base+"/documents?q=referencekey",headers=auth("west")).status_code==200
    store.fail=True
    fail=client.post(base+"/upload",headers=auth("west"),data=fields,files={"file":("failure.csv",b"new,unique","text/csv")})
    assert fail.status_code==503
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_versions")).scalar()==4
    assert client.post(base+"/chat",headers=auth("west"),json={"question":"test"}).status_code==404
    monkeypatch.setenv("BAWASLU_DANIA_UNIFIED_ENABLED","true")
    monkeypatch.setenv("DANIA_KNOWLEDGE_MODEL_PROCESSING_ALLOWED","true")
    monkeypatch.setenv("DANIA_INTERNAL_MODEL_PROCESSING_ALLOWED","true")
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-not-real")
    model_calls=[];web_calls=[];internal_calls=[]
    def synthetic_model(system,packet,schema,name,credentials):
        model_calls.append((name,packet))
        if name=="dania_private_context_decision":
            assert packet["previous_findings"]
            return {"decision":"CONTINUE" if packet["question"]=="How would officers apply these criteria in practice?" else "NEW_TOPIC"}
        if name=="dania_private_followups":
            assert packet["findings"] and all(f["id"].startswith("F") for f in packet["findings"])
            return {"suggestions":[{"question":"What does this requirement mean in practice?","finding_id":"F1"}]}
        if name=="dania_unified_review":return {"supported":True,"reason":"Synthetic fixture"}
        if name=="dania_knowledge_query_expansion":return {"terms":["uniquekeyword"] if packet["question"]=="Equivalent phrasing fixture" else []}
        sources=packet["sources"];findings=[]
        for group in dict.fromkeys(s["group"] for s in sources):
            src=next(s for s in sources if s["group"]==group)
            findings.append({"group":group,"text":src["excerpt"],"evidence":[{"id":src["id"],"quote":src["excerpt"][:100]}]})
        if len(findings)>1:
            findings.append({"group":"COMPARISON","text":"The supplied synthetic records are different source groups.","evidence":[f["evidence"][0] for f in findings]})
        return {"findings":findings,"limitations":[]}
    monkeypatch.setattr(orchestrator,"_call",synthetic_model)
    def fake_web(q,*args):
        web_calls.append(q)
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"title":"Public fixture","url":"https://example.invalid/public","read_status":"READ","excerpt":"Public synthetic research reference."}]}
    monkeypatch.setattr(orchestrator.web,"research",fake_web)
    monkeypatch.setattr(orchestrator.web,"focused_research",fake_web)
    monkeypatch.setattr(orchestrator,"_PUBLIC_CACHE",{})
    monkeypatch.setattr(orchestrator,"supplementary_evidence",lambda q,k,m,b,d:orchestrator.public_evidence(q,k,m,b,d,focused=True))
    monkeypatch.setattr(orchestrator.web,"safe_url",lambda url:url.startswith("https://example.invalid/"))
    def fake_internal(grant,q,token):
        internal_calls.append((grant["email"],q,token))
        return [{"group":"INTERNAL","module":"ACTION_DESK","record_id":"7","title":"Synthetic case","excerpt":"The authorized synthetic case is open.","date":"2026-12-01","locator":"Action Desk · record 7","status":"OPEN","url":""}],{"ACTION_DESK":{"status":"AVAILABLE","selected":1,"sampled":1}}
    monkeypatch.setattr(internal,"collect",fake_internal)
    monkeypatch.setattr(internal,"verify",lambda *args:None)
    def ask(who,question,mode="DOCUMENTS_ONLY",**kwargs):
        return client.post(base+"/ask",headers=auth(who),json={"question":question,"source_mode":mode,**kwargs})
    def approve(who,v):
        return client.post(base+"/versions/"+v+"/approve",headers=auth(who))
    def review(who,v,decision="APPROVE",consent=True,**kwargs):
        return client.post(base+"/versions/"+v+"/review",headers=auth(who),json={"decision":decision,"note":"Synthetic reviewer verified original and applicability","authority_rank":2,"ai_processing_allowed":consent,"effective_date":"2026-01-01",**kwargs})
    assert ask("west","uniquekeyword").json()["status"]=="NO_EVIDENCE"
    assert ask("west","Summarize approved documents",mode="AUTO").json()["status"]=="NO_EVIDENCE"
    assert not model_calls
    routed=client.post("/api/dania-ai/chat",headers=auth("west"),json={"question":"Summarize approved documents","sourceMode":"WEB_ONLY"})
    assert routed.status_code==200 and routed.json()["private_knowledge"]["status"]=="NO_EVIDENCE"
    assert not model_calls and not web_calls
    pending=client.post("/api/dania-ai/chat",headers=auth("west"),json={"question":"Summarize document ID "+record["id"],"sourceMode":"WEB_ONLY"})
    assert pending.status_code==200 and pending.json()["private_knowledge"]["sources"]==[]
    assert not model_calls and not web_calls
    assert ask("west","summarize",version_ids=[vid]).status_code==403
    partial=ask("west","Compare pending institutional documents with public practices",mode="WEB_DOCUMENTS",
        public_query="General public monitoring practices",public_query_confirmed=True)
    assert partial.status_code==200,partial.text
    assert partial.json()["status"]=="PARTIAL"
    assert partial.json()["source_status"]["DOCUMENTS"]=="NO_ELIGIBLE_PASSAGES"
    assert {f["group"] for f in partial.json()["findings"]}=={"WEB"}
    assert web_calls==["General public monitoring practices"]
    scoped=[payload for name,payload in model_calls if name=="dania_unified_answer"][-1]
    assert scoped["question"]=="General public monitoring practices" and scoped["available_groups"]==["WEB"]
    assert "Compare pending institutional documents" in scoped["original_question"]
    assert any("no comparison" in warning for warning in partial.json()["limitations"])
    web_calls.clear();model_calls.clear()
    assert approve("west",vid).status_code==403
    assert approve("viewer",vid).status_code==403
    assert approve("east",vid).status_code==404
    assert approve("westreview",vid).status_code==422  # Regulation still requires a valid effective date.
    assert review("west",vid).status_code==403
    assert review("east",vid).status_code==404
    assert review("viewer",vid).status_code==403
    assert review("westreview",vid).status_code==200
    assert review("westreview",vid).status_code==409
    assert client.get(base+"/versions/"+vid+"/audit",headers=auth("westreview")).status_code==200
    assert client.get(base+"/versions/"+vid+"/audit",headers=auth("east")).status_code==404
    assert client.get(base+"/versions/"+vid+"/audit",headers=auth("westreader")).status_code==404
    for v in versions[1:]:
        assert review("westreview",v).status_code==200
    assert client.get(base+"/documents",headers=auth("westreader")).json()["documents"]==[]
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("westreader")).status_code==404
    assert ask("westreader","uniquekeyword").json()["status"]=="NO_EVIDENCE"
    assert ask("westreader","summarize",version_ids=[vid]).status_code==403
    assert ask("westreview","summarize",version_ids=[vid]).status_code==403
    assert client.get(base+"/documents",headers=auth("east")).json()["documents"]==[]
    chat_cid="aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
    def normal_chat(who,q,**extra):
        return client.post("/api/dania-ai/chat",headers=auth(who),json={"question":q,"sourceMode":"WEB_ONLY","conversationId":chat_cid,**extra})
    direct=normal_chat("west","Summarize test.pdf using only the document.")
    assert direct.status_code==200,direct.text
    assert direct.json()["save_status"]=="SAVED",direct.text
    saved_id=direct.json()["saved_chat_id"]
    history=client.get("/api/dania-ai/saved",headers=auth("west")).json()["saved_chats"]
    assert history[0]["id"]==saved_id and history[0]["source_types"]==["PDF"]
    assert history[0]["document_names"]==["test.pdf"]
    assert client.get("/api/dania-ai/saved/"+saved_id,headers=auth("east")).status_code==404
    from app.dania import state as history_state
    with Session(eng) as session:
        owner=session.query(User).filter_by(email="west@example.invalid").one()
        history_state.remove_conversation(owner,"aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa",api.grant(session,owner))
    restored=client.get("/api/dania-ai/saved/"+saved_id,headers=auth("west"))
    assert restored.status_code==200 and restored.json()["messages"][1]["data"]["private_knowledge"]["context_available"]
    assert restored.headers["cache-control"]=="private, no-store"
    assert client.get("/api/dania-ai/saved",headers=auth("west")).headers["cache-control"]=="private, no-store"
    assert "excerpt" not in restored.json()["messages"][1]["data"]["private_knowledge"]["sources"][0]
    assert direct.json()["private_knowledge"]["sources"][0]["version_id"]==vid
    assert direct.json()["private_knowledge"]["sources"][0]["filename"]=="test.pdf"
    first_turn=direct.json()["turn_id"]
    assert direct.json()["private_knowledge"]["context_available"] is True
    assert direct.json()["private_knowledge"]["follow_up_suggestions"]==["What does this requirement mean in practice?"]
    continued=normal_chat("west","Can you explain the second requirement?")
    assert continued.status_code==200,continued.text
    assert continued.json()["private_knowledge"]["context_continued"] is True
    assert {s["version_id"] for s in continued.json()["private_knowledge"]["sources"]}=={vid}
    assert "Previous discussion (reference only, not evidence)" in [p for name,p in model_calls if name=="dania_unified_answer"][-1]["question"]
    selected_context=normal_chat("west","Please expand the practical implications",referenceTurnId=first_turn,privateContextTurnId=first_turn)
    assert selected_context.status_code==200 and selected_context.json()["private_knowledge"]["context_continued"]
    foreign=normal_chat("east","Can you explain the second requirement?",privateContextTurnId=first_turn)
    assert foreign.status_code==200 and not foreign.json()["private_knowledge"]["sources"]
    assert not foreign.json()["private_knowledge"].get("follow_up_suggestions")
    expired=normal_chat("west","Can you explain the second requirement?",privateContextTurnId=first_turn,conversationId="bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb")
    assert expired.status_code==200 and not expired.json()["private_knowledge"]["sources"]
    assert not web_calls
    for reference in ("Synthetic West regulation",record["id"],vid,"KD-QA-014"):
        selected=normal_chat("west",'Summarize document titled "'+reference+'" using only the document.' if reference=="Synthetic West regulation" else "Summarize "+reference+" using only the document.")
        assert selected.status_code==200,selected.text
        assert {s["version_id"] for s in selected.json()["private_knowledge"]["sources"]}=={vid}
    denied=normal_chat("westreader","Summarize test.pdf")
    assert denied.status_code==200 and denied.json()["private_knowledge"]["sources"]==[]
    assert normal_chat("west","Summarize absent.pdf").json()["private_knowledge"]["sources"]==[]
    for reference in (record["id"],"KD-QA-014",'document titled "Synthetic West regulation"'):
        refused=normal_chat("westreader","Summarize "+reference)
        assert refused.status_code==200 and refused.json()["private_knowledge"]["sources"]==[]
    assert not web_calls
    def missing_model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":return {"findings":[],"limitations":["The requested payroll figure was not found in the retrieved document passages."]}
        return synthetic_model(system,packet,schema,name,credentials)
    monkeypatch.setattr(orchestrator,"_call",missing_model)
    missing=normal_chat("west","What is the payroll figure in test.pdf?").json()["private_knowledge"]
    assert missing["status"]=="NO_EVIDENCE" and not missing["findings"]
    assert not missing.get("follow_up_suggestions")
    assert any("not found" in warning for warning in missing["limitations"])
    assert not web_calls
    # Whole-answer audit rejection must not discard independently verified
    # document findings. No public call, invented citation, or foreign evidence.
    recovery_calls=[]
    def document_recovery_model(system,packet,schema,name,credentials):
        recovery_calls.append(name)
        if name=="dania_unified_review":return {"supported":False,"reason":"Synthetic whole-answer rejection"}
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="DOCUMENTS"
            passage=packet["passages"][0]
            return {"findings":[{"text":passage["text"],"passage_ids":[passage["id"]]},
                {"text":"Unsupported synthetic extra claim","passage_ids":[passage["id"]]}]}
        if name=="dania_mixed_section_review":
            return {"reviews":[{"id":"F1","supported":True},{"id":"F2","supported":False}],"complete":False}
        return synthetic_model(system,packet,schema,name,credentials)
    monkeypatch.setattr(orchestrator,"_call",document_recovery_model)
    recovered=normal_chat("west","Explain the requirements in test.pdf using only the document.").json()["private_knowledge"]
    assert recovered["status"]=="PARTIAL" and len(recovered["findings"])==1
    assert recovered["findings"][0]["group"]=="DOCUMENTS"
    assert all(f["text"]!="Unsupported synthetic extra claim" for f in recovered["findings"])
    assert recovery_calls==["dania_unified_answer","dania_unified_review","dania_mixed_section_answer","dania_mixed_section_review","dania_private_followups"]
    assert not web_calls
    monkeypatch.setattr(orchestrator,"_call",synthetic_model)
    mixed=normal_chat("west","Compare test.pdf with international practices")
    assert mixed.status_code==200 and mixed.json()["private_knowledge"]["selected_sources"]==["DOCUMENTS"]
    assert not web_calls
    fallback=normal_chat("westreader","Summarize test.pdf",publicQuery="General election monitoring practices",publicQueryConfirmed=True)
    assert fallback.status_code==200,fallback.text
    assert fallback.json()["private_knowledge"]["sources"]==[] and not web_calls
    assert normal_chat("west","Summarize test.pdf using only the document.",publicQuery="General election monitoring practices",publicQueryConfirmed=True).json()["private_knowledge"]["selected_sources"]==["DOCUMENTS"]
    assert not web_calls
    combined_chat=normal_chat("west","Compare test.pdf with international practices",publicQuery="General election monitoring practices",publicQueryConfirmed=True)
    assert combined_chat.status_code==200,combined_chat.text
    assert {s["group"] for s in combined_chat.json()["private_knowledge"]["sources"]}=={"DOCUMENTS"}
    assert not web_calls
    assert client.get("/api/dania-ai/saved",headers=auth("west")).json()["saved_chats"][0]["id"]==saved_id
    # Ordinary questions use the existing public chat engine without retrieving
    # any Knowledge Depository chunks or injecting its metadata into context.
    from app.dania import engine as normal_engine
    original_retrieve=governance.retrieve
    original_web=orchestrator.web.research
    def unexpected_retrieve(*args,**kwargs):pytest.fail("Default public research attempted private retrieval")
    with monkeypatch.context() as m:
        m.setattr(governance,"retrieve",unexpected_retrieve)
        m.setattr(orchestrator.web,"research",lambda q,*args:(web_calls.append(q) or {"status":"READ_SOURCES_AVAILABLE","sources":[],"attempts":[],"as_of":None}))
        m.setattr(normal_engine,"generate",lambda cfg,history,sources,*args:({"body":"Public-only fixture answer","title":"Public research"},"COMPLETE"))
        ordinary=normal_chat("west","What is climate change?")
        assert ordinary.status_code==200,ordinary.text
        assert "private_knowledge" not in ordinary.json()
        assert web_calls[-1]=="What is climate change?"
        assert "Synthetic West regulation" not in ordinary.text and record["id"] not in ordinary.text
    web_calls.clear();model_calls.clear()
    reply=ask("west","uniquekeyword")
    assert reply.status_code==200,reply.text
    data=reply.json()
    assert data["status"]=="COMPLETE" and data["selected_sources"]==["DOCUMENTS"]
    assert data["findings"][0]["evidence"][0]["id"].startswith("D")
    assert data["sources"][0]["version_id"]==vid and data["sources"][0]["locator"]=="Page 1"
    expanded=ask("west","Equivalent phrasing fixture").json()
    assert expanded["status"]=="COMPLETE" and expanded["sources"][0]["version_id"]==vid
    assert any("semantic-assisted" in warning for warning in expanded["limitations"])
    assert any(name=="dania_knowledge_query_expansion" for name,_ in model_calls)
    assert not web_calls and not internal_calls
    overview=ask("west","Summarize approved documents",mode="AUTO").json()
    assert overview["status"]=="COMPLETE" and overview["selected_sources"]==["DOCUMENTS"]
    assert {s["version_id"] for s in overview["sources"]}==set(versions)
    assert any("bounded, version-balanced sample" in warning for warning in overview["limitations"])
    assert ask("east","Ringkas semua dokumen yang disetujui",mode="AUTO").json()["status"]=="NO_EVIDENCE"
    assert ask("west","unmatchabletopicxyz").json()["status"]=="NO_EVIDENCE"
    assert not web_calls and not internal_calls
    assert ask("east","summarize",version_ids=[vid]).status_code==403
    result=ask("west","Compare the selected institutional documents",version_ids=versions)
    assert result.status_code==200,result.text
    assert result.json()["status"]=="COMPLETE"
    assert {s["version_id"] for s in result.json()["sources"]}==set(versions)
    assert any("Body paragraph" in s["locator"] for s in result.json()["sources"])
    assert any("Violations!" in s["locator"] for s in result.json()["sources"])
    assert any("CSV record" in s["locator"] for s in result.json()["sources"])
    assert not web_calls
    assert ask("west","What is the capital of France?",mode="AUTO").json()["selected_sources"]==["WEB"]
    assert web_calls==["What is the capital of France?"]
    assert ask("west","Summarize approved documents",mode="AUTO",version_ids=[vid]).json()["selected_sources"]==["DOCUMENTS"]
    assert ask("west","Compare confidential case and documents with public sources",mode="ALL",version_ids=[vid]).status_code==422
    combined=ask("west","Compare approved documents with Action Desk",mode="ALL",version_ids=[vid],
        public_query="Election oversight general principles",public_query_confirmed=True,internal_token="synthetic-upstream-token")
    assert combined.status_code==200,combined.text
    assert combined.json()["status"]=="COMPLETE"
    assert combined.json()["selected_sources"]==["WEB","DOCUMENTS","INTERNAL"]
    assert set(f["group"] for f in combined.json()["findings"])=={"WEB","DOCUMENTS","INTERNAL","COMPARISON"}
    assert web_calls[-1]=="Election oversight general principles"
    assert internal_calls[-1][0]=="west@example.invalid"
    assert "synthetic-upstream-token" not in json.dumps(model_calls)
    assert "synthetic-upstream-token" not in combined.text
    # Unknown/fabricated citations fail closed even if the model claims success.
    monkeypatch.setattr(orchestrator,"_call",lambda *args:{"findings":[{"group":"DOCUMENTS","text":"fabricated","evidence":[{"id":"invented","quote":"fabricated evidence"}]}],"limitations":[]})
    bad=ask("west","uniquekeyword")
    assert bad.json()["status"]=="EVIDENCE_ONLY" and not bad.json()["findings"]
    monkeypatch.setattr(orchestrator,"_call",synthetic_model)
    # New revision inherits the document family, requires independent approval,
    # then replaces the current version atomically.
    store.fail=False
    revised=client.post(base+"/upload",headers=auth("west"),data={**fields,"version_label":"v2","previous_version_id":vid},
       files={"file":("new.csv",b"uniquekeyword,revised procedure","text/csv")})
    assert revised.status_code==201,revised.text
    newvid=revised.json()["version_id"];assert revised.json()["id"]==record["id"]
    assert review("westreview",newvid).status_code==200
    assert ask("west","summarize",version_ids=[vid]).status_code==403
    restricted_history=client.get("/api/dania-ai/saved",headers=auth("west")).json()["saved_chats"]
    blocked=next(r for r in restricted_history if r["id"]==saved_id)
    assert blocked["access_blocked"] and blocked["title"]=="Restricted conversation" and not blocked["document_names"]
    assert client.get("/api/dania-ai/saved/"+saved_id,headers=auth("west")).status_code==403
    assert client.patch("/api/dania-ai/saved/"+saved_id,headers=auth("west"),json={"title":"Cannot rename"}).status_code==403
    chat_cid="cccccccc-cccc-4ccc-accc-cccccccccccc"
    hist=ask("west","Compare both versions",version_ids=[vid,newvid],historical=True)
    assert hist.status_code==200,hist.text
    assert {s["status"] for s in hist.json()["sources"]}=={"APPROVED","SUPERSEDED"}
    assert review("westreview",newvid,"WITHDRAW").status_code==200
    assert ask("west","summarize",version_ids=[newvid],historical=True).status_code==403
    restricted=client.post(base+"/upload",headers=auth("west"),data={**fields,"classification":"RESTRICTED"},
       files={"file":("restricted.csv",b"private,restrictedkey","text/csv")})
    assert restricted.status_code==201,restricted.text
    restricted_id=restricted.json()["version_id"]
    assert review("westreview",restricted_id).status_code==422
    restricted_approval=approve("westreview",restricted_id)
    assert restricted_approval.status_code==422  # Original regulation date remains required.
    assert review("westreview",restricted_id,consent=False).status_code==200
    restricted_other=client.post(base+"/upload",headers=auth("west"),data={"classification":"RESTRICTED"},files={"file":("restricted-other.csv",b"test,privateonlyqa","text/csv")})
    assert restricted_other.status_code==201,restricted_other.text
    restricted_auto=approve("westreview",restricted_other.json()["version_id"])
    assert restricted_auto.status_code==200 and restricted_auto.json()["ai_processing_allowed"] is False
    assert ask("west","privateonlyqa",version_ids=[restricted_other.json()["version_id"]]).status_code==403
    assert ask("west","restrictedkey",version_ids=[restricted_id]).status_code==403
    assert client.get(base+"/versions/"+restricted_id+"/download",headers=auth("west")).status_code==200
    assert client.get(base+"/versions/"+restricted_id+"/download",headers=auth("westreader")).status_code==404
    assert ask("westreader","restrictedkey",version_ids=[restricted_id]).status_code==403
    # Explicitly approved without AI consent remains unavailable to retrieval.
    noconsent=client.post(base+"/upload",headers=auth("west"),data=fields,
       files={"file":("no-consent.csv",b"no consent,unprocessedkey","text/csv")})
    assert noconsent.status_code==201,noconsent.text
    assert review("westreview",noconsent.json()["version_id"],consent=False).status_code==200
    assert ask("west","summarize",version_ids=[noconsent.json()["version_id"]]).status_code==403
    overview=ask("west","Ringkas semua dokumen yang disetujui",mode="AUTO").json()
    assert overview["status"]=="COMPLETE"
    assert {s["version_id"] for s in overview["sources"]}==set(versions[1:])
    # INT-006: exact original multipart question, approved synthetic one-page PDF.
    web_calls.clear();model_calls.clear()
    int006="Based on 'BAWASLU ONLINE MONITORING POLICY.pdf', explain the risk classification for High, Medium and Low. Then explain what artificial intelligence can do to help monitor online misinformation.\n\nClearly separate information obtained from the document and general knowledge. Provide citations for each source."
    public006="explain what artificial intelligence can do to help monitor online misinformation."
    risk_lines=["High: Content that may seriously affect election integrity.","Medium: Misleading information that requires verification.","Low: Minor issues with limited impact."]
    b=io.BytesIO();p=canvas.Canvas(b)
    for i,line in enumerate(risk_lines):p.drawString(50,700-i*22,line)
    p.save()
    uploaded=client.post(base+"/upload",headers=auth("west"),files={"file":("BAWASLU ONLINE MONITORING POLICY.pdf",b.getvalue(),"application/pdf")})
    assert uploaded.status_code==201,uploaded.text
    policy_version=uploaded.json()["version_id"]
    from app.dania.knowledge import chat as private_chat
    assert private_chat.split_mixed_question(int006)=={"DOCUMENTS":int006.split(" Then ")[0],"WEB":public006}
    # The existing fixture deliberately includes classification.xlsx. It is a
    # topic word in this question, not a second selected document.
    assert private_chat.mixed_document_selector(int006.split(" Then ")[0])=="BAWASLU ONLINE MONITORING POLICY.pdf"
    assert normal_chat("west",int006).json()["private_knowledge"]["sources"]==[]
    assert not web_calls
    policy_approval=approve("westreview",policy_version)
    assert policy_approval.status_code==200 and policy_approval.json()["ai_processing_allowed"],policy_approval.text
    policy_only=normal_chat("west","Summarize BAWASLU ONLINE MONITORING POLICY.pdf using only the document.")
    assert policy_only.status_code==200 and policy_only.json()["private_knowledge"]["findings"],policy_only.text
    assert {s["version_id"] for s in policy_only.json()["private_knowledge"]["sources"]}=={policy_version}
    # A real, approved classification.xlsx exists. Topical questions about
    # classification must use WWW without even looking up private metadata.
    def unexpected_lookup(*args,**kwargs):pytest.fail("General question inspected the private document directory")
    with monkeypatch.context() as m:
        m.setattr(private_chat,"matches",unexpected_lookup)
        m.setattr(governance,"retrieve",unexpected_retrieve)
        m.setattr(orchestrator.web,"research",lambda q,*args:(web_calls.append(q) or {"status":"READ_SOURCES_AVAILABLE","sources":[],"attempts":[],"as_of":None}))
        m.setattr(normal_engine,"generate",lambda cfg,history,sources,*args:({"body":"Public-only fixture answer","title":"Public research"},"COMPLETE"))
        for q in ("Summarize classification","Explain classification in detail","What are the requirements in classification?","Analyze the concept of classification","Explain \"classification\""):
            ordinary=normal_chat("west",q)
            assert ordinary.status_code==200,ordinary.text
            assert "private_knowledge" not in ordinary.json() and web_calls[-1]==q
    web_calls.clear();model_calls.clear()
    exact_policy=normal_chat("west","Based on BAWASLU ONLINE MONITORING POLICY.pdf, explain the risk classification using only the document.")
    assert exact_policy.status_code==200,exact_policy.text
    assert {s["version_id"] for s in exact_policy.json()["private_knowledge"]["sources"]}=={policy_version}
    assert not web_calls
    semantic_q="How would officers apply these criteria in practice?"
    semantic=normal_chat("west",semantic_q,privateContextTurnId=exact_policy.json()["turn_id"])
    assert semantic.status_code==200,semantic.text
    semantic_data=semantic.json()["private_knowledge"]
    assert semantic_data["context_resolution"]=="SEMANTIC" and semantic_data["context_continued"]
    assert {s["version_id"] for s in semantic_data["sources"]}=={policy_version}
    assert [p for n,p in model_calls if n=="dania_private_context_decision"][-1]["question"]==semantic_q
    assert not web_calls
    with monkeypatch.context() as m:
        m.setattr(orchestrator,"_call",lambda system,packet,schema,name,credentials:
            {"decision":"UNCERTAIN"} if name=="dania_private_context_decision" else synthetic_model(system,packet,schema,name,credentials))
        unclear=normal_chat("west","How does this requirement apply?")
        assert unclear.status_code==200 and not unclear.json()["private_knowledge"]["sources"]
        assert not web_calls
    with monkeypatch.context() as m:
        m.setattr(orchestrator.web,"research",lambda q,*args:(web_calls.append(q) or {"status":"READ_SOURCES_AVAILABLE","sources":[],"attempts":[],"as_of":None}))
        m.setattr(normal_engine,"generate",lambda cfg,history,sources,*args:({"body":"Public-only fixture answer","title":"Public research"},"COMPLETE"))
        unrelated="What is the difference between machine learning and deep learning?"
        ordinary=normal_chat("west",unrelated)
        assert ordinary.status_code==200,ordinary.text
        assert "private_knowledge" not in ordinary.json() and web_calls==[unrelated]
        with monkeypatch.context() as web_only:
            web_only.setattr(private_chat,"matches",unexpected_lookup)
            web_only.setattr(governance,"retrieve",unexpected_retrieve)
            response=normal_chat("west","Based on BAWASLU ONLINE MONITORING POLICY.pdf, explain risk classifications using WWW only.")
            assert response.status_code==200,response.text
            assert "private_knowledge" not in response.json()
            assert web_calls[-1]=="General risk assessment and risk classification principles for monitoring and human review"
    web_calls.clear()
    named_policy=normal_chat("west",'Explain document titled "BAWASLU ONLINE MONITORING POLICY" using only the document.')
    assert named_policy.status_code==200,named_policy.text
    assert {s["version_id"] for s in named_policy.json()["private_knowledge"]["sources"]}=={policy_version}
    assert not web_calls
    # Default PDF extraction includes actual supplementary public findings.
    with monkeypatch.context() as m:
        from app.dania.knowledge import chat as routing
        def rules_web(query,*args):
            assert query==routing.PUBLIC_RULES_TOPIC
            assert ".pdf" not in query
            return {"status":"READ_SOURCES_AVAILABLE","sources":[{"title":"Public fixture","url":"https://example.invalid/rules","read_status":"READ","excerpt":"Public guidance supports independent election observation."}]}
        def rules_model(system,packet,schema,name,credentials):
            if name=="dania_mixed_section_answer" and packet["source_group"]=="WEB":
                p=packet["passages"][0]
                return {"findings":[{"text":p["text"],"passage_ids":[p["id"]]}]}
            if name=="dania_mixed_section_review":
                return {"reviews":[{"id":c["id"],"supported":True} for c in packet["candidates"]],"complete":True}
            if name=="dania_source_relationships":return {"comparisons":[]}
            return synthetic_model(system,packet,schema,name,credentials)
        m.setattr(orchestrator.web,"focused_research",rules_web)
        m.setattr(orchestrator,"_call",rules_model)
        data=normal_chat("west","Based on BAWASLU ONLINE MONITORING POLICY.pdf, give me 3 rules that provide in the document.").json()["private_knowledge"]
        assert data["automatic_enrichment"]
        assert {f["group"] for f in data["findings"]}=={"DOCUMENTS","WEB"}
        assert {e["id"][0] for f in data["findings"] for e in f["evidence"]}=={"D","W"}
        def integrated_model(system,packet,schema,name,credentials):
            if name=="dania_combined_dania_unified_answer":
                doc=next(s for s in packet["sources"] if s["group"]=="DOCUMENTS")
                public=next(s for s in packet["sources"] if s["group"]=="WEB")
                return {"findings":[{"group":"COMPARISON","text":doc["excerpt"]+" "+public["excerpt"],"evidence":[{"id":doc["id"],"quote":doc["excerpt"][:100]},{"id":public["id"],"quote":public["excerpt"][:100]}]}],"limitations":[]}
            if name=="dania_combined_dania_unified_review":return {"supported":True,"reason":"Synthetic fixture"}
            return rules_model(system,packet,schema,name,credentials)
        m.setattr(orchestrator,"_call",integrated_model)
        answer=normal_chat("west","Based on BAWASLU ONLINE MONITORING POLICY.pdf, give me 3 rules that provide in the document.").json()["private_knowledge"]
        assert answer["context_available"]
        assert any(f["group"]=="COMPARISON" for f in answer["findings"])
        assert answer["follow_up_suggestions"]

    # Automatic public context uses a fixed query and runs only after a
    # supported document answer. The public model receives no private packet.
    auto_q="Based on BAWASLU ONLINE MONITORING POLICY.pdf, explain the risk classification."
    auto_public="General risk assessment and risk classification principles for monitoring and human review"
    auto_events=[]
    def auto_web(q,*args):
        assert q==auto_public
        auto_events.append("WEB")
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"title":"Synthetic public context","url":"https://example.invalid/risk","read_status":"READ","excerpt":"General risk classification can support prioritization."}]}
    def auto_model(system,packet,schema,name,credentials):
        if name=="dania_source_relationships":
            assert {s["group"] for s in packet["sources"]}=={"DOCUMENTS","WEB"}
            return {"comparisons":[]}
        if name=="dania_mixed_section_answer":
            assert packet["question"]==auto_public and packet["source_group"]=="WEB"
            assert all(p["source_id"].startswith("W") for p in packet["passages"])
            return {"findings":[{"text":packet["passages"][0]["text"],"passage_ids":[packet["passages"][0]["id"]]}]}
        if name=="dania_mixed_section_review":
            assert packet["question"]==auto_public and all(s["group"]=="WEB" for s in packet["sources"])
            return {"reviews":[{"id":f["id"],"supported":True} for f in packet["candidates"]],"complete":True}
        if name=="dania_unified_review":auto_events.append("DOCUMENT_REVIEW")
        return synthetic_model(system,packet,schema,name,credentials)
    with monkeypatch.context() as m:
        m.setattr(orchestrator.web,"research",auto_web)
        m.setattr(orchestrator.web,"focused_research",auto_web)
        m.setattr(orchestrator,"_call",auto_model)
        denied_auto=normal_chat("east",auto_q).json()["private_knowledge"]
        assert not denied_auto["sources"] and not auto_events
        auto_response=normal_chat("west",auto_q).json()
        auto=auto_response["private_knowledge"]
        assert auto["automatic_enrichment"] and auto["status"]=="COMPLETE"
        assert auto["source_comparison"]["status"]=="NO_COMPARISON_IDENTIFIED"
        assert [f["group"] for f in auto["findings"]]==["DOCUMENTS","WEB"]
        assert auto["selected_sources"]==["DOCUMENTS","WEB"] and sorted(auto_events)==["DOCUMENT_REVIEW","WEB"]
        auto_events.clear()
        follow_q="Explain risk classification in more detail."
        follow=normal_chat("west",follow_q,referenceTurnId=auto_response["turn_id"],privateContextTurnId=auto_response["turn_id"]).json()
        assert follow["private_knowledge"]["context_continued"] and follow["private_knowledge"]["automatic_enrichment"]
        assert {s["version_id"] for s in follow["private_knowledge"]["sources"] if s["group"]=="DOCUMENTS"}=={policy_version}
        assert sorted(auto_events)==["DOCUMENT_REVIEW","WEB"]
        auto_events.clear()
        implicit=normal_chat("west",follow_q,privateContextTurnId=follow["turn_id"]).json()
        assert implicit["private_knowledge"]["context_continued"] and implicit["private_knowledge"]["automatic_enrichment"]
        assert {s["version_id"] for s in implicit["private_knowledge"]["sources"] if s["group"]=="DOCUMENTS"}=={policy_version}
        assert sorted(auto_events)==["DOCUMENT_REVIEW","WEB"]
        auto_events.clear()
        for question in ("Tell me more.","Give me practical examples."):
            implicit=normal_chat("west",question,privateContextTurnId=implicit["turn_id"]).json()
            data=implicit["private_knowledge"]
            assert data["context_continued"] and data["automatic_enrichment"]
            assert [f["group"] for f in data["findings"]]==["DOCUMENTS","WEB"]
            assert {s["version_id"] for s in data["sources"] if s["group"]=="DOCUMENTS"}=={policy_version}
            assert all(e["id"].startswith("D" if f["group"]=="DOCUMENTS" else "W") for f in data["findings"] for e in f["evidence"])
            assert sorted(auto_events)==["DOCUMENT_REVIEW","WEB"]
            auto_events.clear()
        only=normal_chat("west",auto_q+" Use only the document.").json()
        assert only["private_knowledge"]["selected_sources"]==["DOCUMENTS"]
        next_only=normal_chat("west",follow_q,referenceTurnId=only["turn_id"],privateContextTurnId=only["turn_id"]).json()
        assert next_only["private_knowledge"]["context_continued"] and next_only["private_knowledge"]["selected_sources"]==["DOCUMENTS"]
        third_only=normal_chat("west",follow_q,referenceTurnId=next_only["turn_id"],privateContextTurnId=next_only["turn_id"]).json()
        assert third_only["private_knowledge"]["context_continued"] and third_only["private_knowledge"]["selected_sources"]==["DOCUMENTS"]
        assert "WEB" not in auto_events
        auto_events.clear()
        def empty_doc(system,packet,schema,name,credentials):
            if name=="dania_unified_answer":return {"findings":[],"limitations":["No supported answer."]}
            return auto_model(system,packet,schema,name,credentials)
        m.setattr(orchestrator,"_call",empty_doc)
        no_doc=normal_chat("west",auto_q).json()["private_knowledge"]
        assert no_doc["document_gap"] and no_doc["status"]=="PARTIAL"
        assert {f["group"] for f in no_doc["findings"]}=={"WEB"}
        assert "WEB" in auto_events and any("not found" in w for w in no_doc["limitations"])
        with monkeypatch.context() as zero:
            real_retrieve=governance.retrieve
            def empty_passages(db,args,question,version_ids=None,historical=False,limit=16,**kw):
                if kw.get("verify_only"):return real_retrieve(db,args,question,version_ids,historical,limit,**kw)
                return []
            zero.setattr(governance,"retrieve",empty_passages)
            gap=normal_chat("west",auto_q).json()["private_knowledge"]
            assert gap["document_gap"] and gap["source_status"]["DOCUMENTS"]=="NO_ELIGIBLE_PASSAGES"
            assert [f["group"] for f in gap["findings"]]==["WEB"]
            assert all(e["id"].startswith("W") for f in gap["findings"] for e in f["evidence"])
        # A broad overview must recover a verified-empty first answer.
        # The safe public query may be retrieved concurrently, but no private
        # content or file name is passed to the public provider.
        from threading import Event
        web_started=Event()
        broad_q="Based on BAWASLU ONLINE MONITORING POLICY.pdf, explain the main things I need to know about risk classification and daily work."
        def broad_web(query,*args):
            assert query==auto_public
            web_started.set()
            return auto_web(query,*args)
        def broad_model(system,packet,schema,name,credentials):
            if name=="dania_unified_answer":
                assert web_started.wait(3), "Public retrieval must overlap document generation"
                return {"findings":[],"limitations":["Initial generation returned no findings."]}
            if name=="dania_mixed_section_answer" and packet["source_group"]=="DOCUMENTS":
                passages=packet["passages"]
                return {"findings":[{"text":p["text"],"passage_ids":[p["id"]]} for p in passages[:3]]}
            if name=="dania_mixed_section_review" and packet["source_group"]=="DOCUMENTS":
                return {"reviews":[{"id":c["id"],"supported":True} for c in packet["candidates"]],"complete":True}
            return auto_model(system,packet,schema,name,credentials)
        m.setattr(orchestrator.web,"research",broad_web)
        m.setattr(orchestrator.web,"focused_research",broad_web)
        m.setattr(orchestrator,"_call",broad_model)
        recovered_overview=normal_chat("west",broad_q).json()["private_knowledge"]
        assert not recovered_overview["document_gap"]
        assert {f["group"] for f in recovered_overview["findings"]}=={"DOCUMENTS","WEB"}
        assert any(e["id"].startswith("D") for f in recovered_overview["findings"] for e in f["evidence"])
        m.setattr(orchestrator,"_call",auto_model)
        m.setattr(orchestrator.web,"research",lambda *a:{"status":"UNAVAILABLE","sources":[]})
        m.setattr(orchestrator.web,"focused_research",lambda *a:{"status":"UNAVAILABLE","sources":[]})
        fallback=normal_chat("west",auto_q).json()["private_knowledge"]
        assert fallback["status"]=="PARTIAL" and {f["group"] for f in fallback["findings"]}=={"DOCUMENTS"}
    # Natural follow-ups use the same approved PDF and safe public topic, including after a verified document gap.
    voting_filename="SYNTHETIC VOTING VULNERABILITIES QA.pdf"
    vulnerability_lines=["Synthetic vulnerability 1: Missing checklist.","Synthetic vulnerability 2: Incomplete records.",
        "Synthetic vulnerability 3: Unclear reporting.","Synthetic vulnerability 4: Delayed escalation.",
        "Synthetic vulnerability 5: Inconsistent documentation.","Synthetic vulnerability 6: Unverified summaries."]
    voting_file=io.BytesIO();voting_pdf=canvas.Canvas(voting_file)
    for index,line in enumerate(vulnerability_lines):voting_pdf.drawString(50,700-index*22,line)
    voting_pdf.save()
    voting_upload=client.post(base+"/upload",headers=auth("west"),files={"file":(voting_filename,voting_file.getvalue(),"application/pdf")})
    assert voting_upload.status_code==201,voting_upload.text
    voting_version=voting_upload.json()["version_id"]
    assert approve("westreview",voting_version).json()["ai_processing_allowed"]
    voting_q="Based on "+voting_filename+", what are the six potential vulnerabilities during voting and vote counting?"
    voting_topic=private_chat.VOTING_TOPIC_EN
    voting_events=[]
    def voting_web(q,*args):
        assert q in (voting_topic,voting_topic+" practical prevention measures for election supervisors",voting_topic+" practical examples for election observers")
        voting_events.append(("WEB",q))
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"title":"Synthetic public election guidance","url":"https://example.invalid/voting","read_status":"READ","excerpt":"Observers can record and report irregularities using authorized channels."}]}
    gap_question="What actions should be taken?"
    def voting_model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            assert all(x["version_id"]==voting_version for x in packet["sources"])
            if "Previous discussion" in packet["question"]:assert "six potential vulnerabilities" in packet["question"]
            if packet["question"].startswith(gap_question):return {"findings":[],"limitations":["The requested actions were not found in the retrieved passages."]}
            if packet["question"]==voting_q:
                src=packet["sources"][0]
                assert all(line in src["excerpt"] for line in vulnerability_lines)
                return {"findings":[{"group":"DOCUMENTS","text":line,"evidence":[{"id":src["id"],"quote":line}]} for line in vulnerability_lines],"limitations":[]}
        if name=="dania_unified_review":voting_events.append(("DOCUMENT_REVIEW",None))
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="WEB" and packet["question"].startswith(voting_topic)
            return {"findings":[{"text":packet["passages"][0]["text"],"passage_ids":[packet["passages"][0]["id"]]}]}
        if name=="dania_mixed_section_review":return {"reviews":[{"id":c["id"],"supported":True} for c in packet["candidates"]],"complete":True}
        if name=="dania_source_relationships":return {"comparisons":[]}
        return synthetic_model(system,packet,schema,name,credentials)
    with monkeypatch.context() as m:
        m.setattr(orchestrator.web,"research",voting_web)
        m.setattr(orchestrator.web,"focused_research",voting_web)
        m.setattr(orchestrator,"_call",voting_model)
        first=normal_chat("west",voting_q).json()
        assert first["private_knowledge"]["automatic_enrichment"]
        assert [f["text"] for f in first["private_knowledge"]["findings"] if f["group"]=="DOCUMENTS"]==vulnerability_lines
        assert sorted(e[0] for e in voting_events)==["DOCUMENT_REVIEW","WEB"]
        previous=first
        for question in ("How can Election Supervisors prevent these vulnerabilities?","Why?","Can you explain further?",gap_question,"Give me practical examples."):
            voting_events.clear()
            # No filename, referenceTurnId or client privateContextTurnId.
            previous=normal_chat("west",question).json()
            data=previous["private_knowledge"]
            assert data["context_continued"] and data["context_available"] and data["automatic_enrichment"]
            assert {x["version_id"] for x in data["sources"] if x["group"]=="DOCUMENTS"}=={voting_version}
            assert sorted(e[0] for e in voting_events)==["DOCUMENT_REVIEW","WEB"]
            assert [x["group"] for x in data["findings"]]==(["WEB"] if question==gap_question else ["DOCUMENTS","WEB"])
            assert bool(data.get("document_gap"))==(question==gap_question)
            assert all(e["id"].startswith("D" if x["group"]=="DOCUMENTS" else "W") for x in data["findings"] for e in x["evidence"])
        assert next(value for group,value in voting_events if group=="WEB").endswith("practical examples for election observers")
    # Keep the later shared integration fixture unaffected by the new test PDF.
    assert review("westreview",voting_version,"WITHDRAW").status_code==200
    web_calls.clear();model_calls.clear()
    public_lines=["AI can classify content and detect potentially misleading information.","AI can detect emerging trends and prioritize content for review.","Human verification remains necessary before further action."]
    def mixed_web(q,*args):
        web_calls.append(q)
        assert q==public006
        assert reviewed and reviewed[-1]=="DOCUMENTS", "PDF section must be verified before web research"
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"title":"Synthetic public AI monitoring research","url":"https://example.invalid/public-ai","read_status":"READ","excerpt":" ".join(public_lines)}]}
    reject_group=None;reviewed=[]
    def mixed_model(system,packet,schema,name,credentials):
        if name=="dania_source_relationships":
            return {"comparisons":[]}
        if name=="dania_mixed_section_answer":
            group=packet["source_group"];assert all(x["source_id"].startswith("D" if group=="DOCUMENTS" else "W") for x in packet["passages"])
            lines=risk_lines if group=="DOCUMENTS" else public_lines
            assert all(line in packet["passages"][0]["text"] for line in lines)
            pid=packet["passages"][0]["id"]
            return {"findings":[{"text":line,"passage_ids":[pid]} for line in lines]}
        if name=="dania_mixed_section_review":
            group=packet["source_group"];reviewed.append(group)
            assert {s["group"] for s in packet["sources"]}=={group}
            assert all(all(e["id"].startswith("D" if group=="DOCUMENTS" else "W") for e in c["finding"]["evidence"]) for c in packet["candidates"])
            return {"reviews":[{"id":c["id"],"supported":group!=reject_group} for c in packet["candidates"]],"complete":group!=reject_group}
        return synthetic_model(system,packet,schema,name,credentials)
    with monkeypatch.context() as m:
        m.setattr(orchestrator.web,"research",mixed_web)
        m.setattr(orchestrator,"_call",mixed_model)
        denied=normal_chat("east",int006)
        assert denied.status_code==200 and not denied.json()["private_knowledge"]["sources"] and not web_calls
        resp=normal_chat("west",int006,conversationId="dddddddd-dddd-4ddd-addd-dddddddddddd")
        assert resp.status_code==200,resp.text
        assert resp.json()["answer_mode"]=="MIXED_SOURCES" and resp.json()["save_status"]=="SAVED",resp.text
        mixed_id=resp.json()["saved_chat_id"]
        mixed_history=next(x for x in client.get("/api/dania-ai/saved",headers=auth("west")).json()["saved_chats"] if x["id"]==mixed_id)
        assert mixed_history["source_types"]==["PDF","WWW"]
        assert client.get("/api/dania-ai/saved/"+mixed_id,headers=auth("west")).status_code==200
        combined=resp.json()["private_knowledge"]
        assert combined["status"]=="COMPLETE" and combined["mixed_sections"]
        assert combined["source_comparison"]["status"]=="NO_COMPARISON_IDENTIFIED"
        assert combined["selected_sources"]==["DOCUMENTS","WEB"]
        assert {s["id"] for s in combined["sources"]}=={"D1","W1"}
        assert next(s for s in combined["sources"] if s["id"]=="D1")["version_id"]==policy_version
        assert [f["text"] for f in combined["findings"]]==risk_lines+public_lines
        assert reviewed==["DOCUMENTS","WEB"] and web_calls==[public006]
        # A dependent private clause must never be sent to public search.
        private_suffix=int006.replace("what artificial intelligence can do to help monitor online misinformation","what this document says about online misinformation")
        refused=normal_chat("west",private_suffix).json()["private_knowledge"]
        assert refused["selected_sources"]==["DOCUMENTS"] and web_calls==[public006]
        # A genuinely named second document must not be silently discarded.
        multiple=int006.replace("High, Medium and Low.","High, Medium and Low, and compare classification.xlsx.")
        denied_multi=normal_chat("west",multiple).json()["private_knowledge"]
        assert not denied_multi["sources"] and web_calls==[public006]
        reject_group="WEB"
        partial=normal_chat("west",int006).json()["private_knowledge"]
        assert partial["status"]=="PARTIAL" and {f["group"] for f in partial["findings"]}=={"DOCUMENTS"}
        reject_group="DOCUMENTS"
        partial=normal_chat("west",int006).json()["private_knowledge"]
        assert partial["status"]=="PARTIAL" and {f["group"] for f in partial["findings"]}=={"WEB"}
        reject_group=None
        m.setattr(orchestrator.web,"research",lambda *a:{"status":"UNAVAILABLE","sources":[]})
        m.setattr(orchestrator.web,"focused_research",lambda *a:{"status":"UNAVAILABLE","sources":[]})
        partial=normal_chat("west",int006).json()["private_knowledge"]
        assert partial["status"]=="PARTIAL" and {f["group"] for f in partial["findings"]}=={"DOCUMENTS"}
    web_calls.clear();model_calls.clear()
    # Optional suggestion generation cannot bypass release-time authorization.
    # The original test.pdf was superseded earlier in this scenario. Use the
    # approved policy's exact version and first establish a positive control.
    suggestion_question="Summarize document version ID "+policy_version
    preflight=normal_chat("west",suggestion_question)
    assert preflight.status_code==200,preflight.text
    preflight_data=preflight.json()["private_knowledge"]
    assert {s["version_id"] for s in preflight_data["sources"]}=={policy_version}
    assert preflight_data["findings"] and preflight_data["follow_up_suggestions"]
    suggestion_revocations=[]
    def revoke_on_suggestion(system,packet,schema,name,credentials):
        if name=="dania_private_followups":
            assert packet["findings"]
            with eng.begin() as conn:
                changed=conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid') AND status='Active'"))
                assert changed.rowcount==1
            suggestion_revocations.append(name)
        return synthetic_model(system,packet,schema,name,credentials)
    monkeypatch.setattr(orchestrator,"_call",revoke_on_suggestion)
    try:
        denied_suggestions=normal_chat("west",suggestion_question)
        assert suggestion_revocations==["dania_private_followups"]
        assert denied_suggestions.status_code==403,denied_suggestions.text
        assert "follow_up_suggestions" not in denied_suggestions.text
        assert "private_knowledge" not in denied_suggestions.text
        assert risk_lines[0] not in denied_suggestions.text
    finally:
        with eng.begin() as conn:
            conn.execute(text("UPDATE public.access_grants SET status='Active' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
    # Revocation is checked after model reasoning, not only before retrieval.
    def revoke_on_model(system,packet,schema,name,credentials):
        if name=="dania_unified_review":
            with eng.begin() as conn:
                conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
        return synthetic_model(system,packet,schema,name,credentials)
    monkeypatch.setattr(orchestrator,"_call",revoke_on_model)
    assert ask("west","referencekey",version_ids=[versions[1]]).status_code==403
    assert ask("west","referencekey").status_code==403
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
    assert client.get(base+"/documents",headers=auth("west")).status_code==403
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("west")).status_code==403

    # The explicit database mode keeps originals, index and audit in the same
    # independent database without a bucket or a service role credential.
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_MODE","DATABASE")
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_ENABLED","false")
    monkeypatch.setenv("DANIA_KNOWLEDGE_SUPABASE_URL","https://"+("a"*20)+".supabase.co")
    monkeypatch.setattr(storage,"project_ref",lambda url:"a"*20)
    monkeypatch.setattr(orchestrator,"_call",synthetic_model)
    before_objects=dict(store.objects)
    raw=b"Region,procedure\nEast,databasemodekeyword"
    db_upload=client.post(base+"/upload",headers=auth("east"),data={},files={"file":("database.csv",raw,"text/csv")})
    assert db_upload.status_code==201,db_upload.text
    dbvid=db_upload.json()["version_id"]
    assert db_upload.json()["storage_backend"]=="DATABASE"
    assert store.objects==before_objects
    listing=client.get(base+"/documents",headers=auth("east")).json()
    assert listing["storage_backend"]=="DATABASE" and listing["can_upload"]
    uploaded=next(d for d in listing["documents"] if d["version_id"]==dbvid)
    assert uploaded["title"]=="database.csv" and uploaded["version_label"]=="v1" and uploaded["document_type"]=="OTHER"
    assert client.get(base+"/versions/"+dbvid+"/download",headers=auth("east")).content==raw
    assert client.get(base+"/versions/"+dbvid+"/download",headers=auth("viewer")).status_code==404
    with eng.connect() as conn:
        original=conn.execute(text("SELECT storage_path,content_bytes,file_format FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":dbvid}).mappings().one()
        assert original["storage_path"] is None and bytes(original["content_bytes"])==raw and original["file_format"]=="CSV"
    assert approve("east",dbvid).status_code==403
    assert approve("viewer",dbvid).status_code==403
    approved=approve("national",dbvid)
    assert approved.status_code==200,approved.text
    outcome=approved.json()
    assert outcome["review_status"]=="APPROVED" and outcome["ai_processing_allowed"] is True
    assert outcome["reviewed_by"] and outcome["reviewed_at"]
    assert approve("national",dbvid).status_code==409
    with eng.connect() as conn:
        row=conn.execute(text("SELECT d.uploaded_by AS owner,v.uploaded_by,v.reviewed_by,v.reviewed_at,v.authority_rank FROM public.dania_knowledge_documents d JOIN public.dania_knowledge_versions v ON v.document_id=d.id WHERE v.id=:id"),{"id":dbvid}).mappings().one()
        assert row["owner"]==row["uploaded_by"] and row["owner"]!=row["reviewed_by"] and row["reviewed_at"] and row["authority_rank"]==7
    events=client.get(base+"/versions/"+dbvid+"/audit",headers=auth("east")).json()["events"]
    assert any(ev["action"]=="APPROVE" and ev["actor_user_id"]==outcome["reviewed_by"] and ev["created_at"] for ev in events)
    assert client.get(base+"/documents",headers=auth("viewer")).json()["documents"]==[]
    assert ask("viewer","summarize",version_ids=[dbvid]).status_code==403
    assert ask("east","databasemodekeyword").json()["status"]=="COMPLETE"
    monkeypatch.setenv("DANIA_KNOWLEDGE_SUPABASE_URL","https://"+("b"*20)+".supabase.co")
    assert client.get(base+"/documents",headers=auth("east")).status_code==503
    # Actual runtime: normal accounts (including administrators) see only
    # their own files unless explicitly assigned. Reviewer operations use the
    # same normal officer session and distinct backend privileges.
    monkeypatch.setattr(api,"private_mode",runtime_private_mode)
    monkeypatch.setenv("DANIA_KNOWLEDGE_SUPABASE_URL","https://"+("a"*20)+".supabase.co")
    monkeypatch.setenv("DANIA_QA_AUTO_APPROVAL_ENABLED","true")
    monkeypatch.setenv("DANIA_PRIVATE_AUTO_APPROVAL_POLICY","OLD-AUTO-POLICY")
    import hashlib as legacy_hashlib
    import hmac as legacy_hmac
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Active' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
        legacy_user=conn.execute(text("SELECT id,password_hash FROM public.users WHERE email='national@example.invalid'")).mappings().one()
        legacy_nonce="x"*54
        legacy_key="dania-reviewer:"+legacy_hmac.new(legacy_user["password_hash"].encode(),("dania-reviewer-v1:"+legacy_nonce).encode(),legacy_hashlib.sha256).hexdigest()
        conn.execute(text("INSERT INTO public.session_tokens(token,user_id,created_at) VALUES (:token,:uid,now())"),{"token":legacy_key,"uid":legacy_user["id"]})
    legacy={"Authorization":"Bearer dania-reviewer."+str(legacy_user["id"])+"."+legacy_nonce}
    legacy_stored={"Authorization":"Bearer "+legacy_key}
    for retired in ("login","logout"):
        assert client.post(base+"/reviewer/"+retired,headers=auth("national"),json={"email":"national@example.invalid","password":"Synthetic"}).status_code==404
    for old_token in (legacy,legacy_stored):
        assert client.get(base+"/reviewer/access",headers=old_token).status_code==401
        assert client.get(base+"/reviewer/documents",headers=old_token).status_code==401
        assert client.get(base+"/reviewer/assignment-audiences",headers=old_token).status_code==401
    # The same active officer session must still satisfy reviewer authorization.
    assert client.get(base+"/reviewer/access").status_code==401
    for ordinary in ("west","westreader","viewer","westreview","east"):
        assert client.get(base+"/reviewer/access",headers=auth(ordinary)).status_code==403
        assert client.get(base+"/reviewer/documents",headers=auth(ordinary)).status_code==403
    assert client.get(base+"/reviewer/access",headers=auth("national")).json()["authorized"] is True
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET geographic_scope='Nationwide' WHERE user_id=(SELECT id FROM public.users WHERE email='westreview@example.invalid')"))
    reviewer=auth("westreview"); national=auth("national")
    assert client.get(base+"/reviewer/access",headers=auth("westreview")).json()["authorized"] is True
    assert client.get(base+"/reviewer/documents",headers=auth("westreview")).status_code==200
    assert client.get(base+"/documents",headers=reviewer).status_code==200
    assert client.get(base+"/documents",headers=reviewer).json()["documents"]==[]
    assert not client.get(base+"/documents",headers=auth("national")).json()["documents"]
    missing_category=client.post(base+"/upload",headers=auth("west"),files={"file":("missing-category.pdf",pdf(),"application/pdf")})
    assert missing_category.status_code==422 and "category" in missing_category.text
    def pending(who,name,**fields):
        out=client.post(base+"/upload",headers=auth(who),data={"document_type":"GUIDANCE",**fields},files={"file":(name,pdf(),"application/pdf")})
        assert out.status_code==201,out.text
        d=out.json()
        assert d["review_status"]=="PENDING_REVIEW" and not d["ai_processing_allowed"]
        return d
    westdoc=pending("west","reviewer-west.pdf",title="Reviewer QA west",document_number="KD-REVIEW-WEST")
    eastdoc=pending("east","reviewer-east.pdf")
    ownreview=pending("national","lampiran 1.pdf",document_type="LEGAL",title="Synthetic reviewer own document",document_number="KD-OWN-1921")
    restricted=pending("west","restricted-reviewer.pdf",classification="RESTRICTED")
    def queue(headers):
        response=client.get(base+"/reviewer/documents",headers=headers)
        assert response.status_code==200,response.text
        return {d["version_id"] for d in response.json()["documents"]}
    def action(headers,doc,verb="preview",method="GET"):
        return client.request(method,base+"/reviewer/documents/"+doc["version_id"]+"/"+verb,headers=headers)
    assert {westdoc["version_id"],eastdoc["version_id"],ownreview["version_id"],restricted["version_id"]}<=queue(reviewer)
    assert {westdoc["version_id"],eastdoc["version_id"],ownreview["version_id"],restricted["version_id"]}<=queue(national)
    assert action(national,ownreview,"preview").status_code==200
    assert action(auth("national"),ownreview,"preview").status_code==200
    assert action(auth("national"),westdoc,"download").status_code==200
    assert action(auth("westreader"),westdoc,"preview").status_code==403
    assert action(auth("westreader"),westdoc,"download").status_code==403
    assert action(auth("westreader"),westdoc,"approve","POST").status_code==403
    for old_token in (legacy,legacy_stored):
        assert action(old_token,westdoc,"preview").status_code==401
        assert action(old_token,westdoc,"download").status_code==401
        assert action(old_token,westdoc,"approve","POST").status_code==401
        assert client.post(base+"/reviewer/documents/"+westdoc["version_id"]+"/assignments",headers=old_token,json={"audience_kind":"ALL_USERS","confirm_all":True,"reason":"Synthetic denied"}).status_code==401
    assert action(national,ownreview,"approve","POST").status_code==503
    assert approve("national",ownreview["version_id"]).status_code==403
    own_pending=normal_chat("national","can u summarise document lampiran 1 for me ?").json()["private_knowledge"]
    assert not own_pending["sources"] and not own_pending["findings"]
    draft_list=client.get(base+"/documents",headers=national,params={"q":"lampiran 1.pdf"})
    assert draft_list.status_code==200,draft_list.text
    draft_rows=draft_list.json()["documents"]
    assert len(draft_rows)==1 and draft_rows[0]["version_id"]==ownreview["version_id"]
    owner_draft_list=draft_rows[0]
    assert not owner_draft_list["can_ask_privately"] and not owner_draft_list["can_ask_dania"] and not owner_draft_list["ai_processing_allowed"]
    assert owner_draft_list["document_type"]=="LEGAL" and owner_draft_list["uploaded_at"]
    assert not normal_chat("west","Summarize lampiran 1.pdf").json()["private_knowledge"]["sources"]
    assert ask("national","summarize",version_ids=[ownreview["version_id"]]).status_code==403
    own_original=client.get(base+"/versions/"+ownreview["version_id"]+"/download",headers=auth("national")).content
    with eng.connect() as conn:
        before_chunks=conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid ORDER BY id"),{"vid":ownreview["version_id"]}).all()
        amendment=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612040004_dania_authorized_reviewer_self_approval.sql"
        conn.connection.driver_connection.execute(amendment.read_text(),prepare=False)
        conn.commit()
    own_queue=client.get(base+"/reviewer/documents",headers=national,params={"q":ownreview["id"]}).json()
    assert own_queue["self_approval_ready"] and own_queue["documents"][0]["can_approve"]
    own_result=action(national,ownreview,"approve","POST")
    assert own_result.status_code==200,own_result.text
    own_status=own_result.json();assert own_status["review_status"]=="APPROVED" and own_status["ai_processing_allowed"]
    owner_list=client.get(base+"/documents",headers=auth("national"),params={"q":"lampiran 1.pdf"}).json()["documents"]
    assert len(owner_list)==1 and owner_list[0]["id"]==ownreview["id"] and owner_list[0]["version_id"]==ownreview["version_id"] and owner_list[0]["ai_processing_allowed"]
    assert client.get(base+"/versions/"+ownreview["version_id"]+"/download",headers=auth("national")).content==own_original
    with eng.connect() as conn:
        row=conn.execute(text("SELECT uploaded_by,reviewed_by,reviewed_at,review_note FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":ownreview["version_id"]}).mappings().one()
        assert row["uploaded_by"]==row["reviewed_by"]==own_status["reviewed_by"] and row["reviewed_at"] and row["review_note"]==governance.SELF_REVIEW_NOTE
        assert conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid ORDER BY id"),{"vid":ownreview["version_id"]}).all()==before_chunks
    audit_own=client.get(base+"/versions/"+ownreview["version_id"]+"/audit",headers=auth("national")).json()["events"]
    assert any(ev["action"]=="APPROVE" and ev["note"]==governance.SELF_REVIEW_NOTE and ev["actor_user_id"]==own_status["reviewed_by"] for ev in audit_own)
    previous_web_count=len(web_calls)
    for reference in ("lampiran 1.pdf","Lampiran 1","LAMPIRAN  1","Synthetic reviewer own document","KD-OWN-1921",ownreview["id"]):
        source='document titled "'+reference+'"' if reference=="Synthetic reviewer own document" else reference
        own_answer=normal_chat("national","According to "+source+", explain the procedure using only the document.").json()["private_knowledge"]
        assert own_answer["selected_sources"]==["DOCUMENTS"] and own_answer["findings"]
        assert {s["version_id"] for s in own_answer["sources"]}=={ownreview["version_id"]}
    for q in ("Summarize Lampiran 1","What does Lampiran 1 say about election monitoring?","can u summarise document lampiran 1 for me ?","What are the requirements in Lampiran 1?"):
        result=normal_chat("national",q+" Use only the document.")
        assert result.status_code==200,result.text
        assert result.json()["answer_mode"]=="DOCUMENT_BASED"
        assert {s["version_id"] for s in result.json()["private_knowledge"]["sources"]}=={ownreview["version_id"]}
    for q in ("What are the requirements in document X?","Summarize Lampiran 10","Summarize Lampiran 1 and absent.pdf"):
        result=normal_chat("national",q)
        assert result.status_code==200,result.text
        assert not result.json()["private_knowledge"]["sources"]
    assert not normal_chat("west","Summarize Lampiran 1").json()["private_knowledge"]["sources"]
    assert len(web_calls)==previous_web_count
    assert not normal_chat("west","Summarize lampiran 1.pdf").json()["private_knowledge"]["sources"]
    assert not normal_chat("west","Summarize "+ownreview["id"]).json()["private_knowledge"]["sources"]
    assert client.get(base+"/reviewer/documents",headers=national,params={"q":ownreview["id"]}).json()["documents"][0]["approval_status"]=="APPROVED"
    # General question must not invoke private retrieval after approval.
    with monkeypatch.context() as m:
        m.setattr(governance,"retrieve",unexpected_retrieve)
        m.setattr(orchestrator.web,"research",lambda q,*args:(web_calls.append(q) or {"status":"READ_SOURCES_AVAILABLE","sources":[],"attempts":[],"as_of":None}))
        m.setattr(normal_engine,"generate",lambda cfg,history,sources,*args:({"body":"Public-only fixture answer","title":"Public research"},"COMPLETE"))
        for q in ("What is climate change?","What is election monitoring?","Explain artificial intelligence","What is the latest development in AI?"):
            ordinary=normal_chat("national",q)
            assert ordinary.status_code==200,ordinary.text
            assert "private_knowledge" not in ordinary.json() and web_calls[-1]==q
    assert action(reviewer,eastdoc,"download").status_code==200
    assert client.get(base+"/reviewer/documents",headers=reviewer,params={"q":westdoc["id"]}).json()["documents"][0]["version_id"]==westdoc["version_id"]
    assert approve("westreview",westdoc["version_id"]).status_code==403
    assert client.get(base+"/versions/"+westdoc["version_id"]+"/download",headers=auth("westreview")).status_code==404
    assert client.get(base+"/documents",headers=auth("westreview")).json()["documents"]==[]
    before=normal_chat("west","Summarize reviewer-west.pdf").json()["private_knowledge"]
    assert not before["sources"] and not before["findings"]
    assert not normal_chat("east","Summarize reviewer-west.pdf").json()["private_knowledge"]["sources"]
    assert not normal_chat("westreview","Summarize reviewer-west.pdf").json()["private_knowledge"]["sources"]
    assert not normal_chat("west","Summarize restricted-reviewer.pdf").json()["private_knowledge"]["sources"]
    preview=action(reviewer,westdoc)
    assert preview.status_code==200 and "uniquekeyword" in preview.text
    assert preview.headers["cache-control"]=="private, no-store"
    original=action(reviewer,westdoc,"download")
    assert original.status_code==200 and original.content.startswith(b"%PDF-")
    assert action(reviewer,restricted,"approve","POST").status_code==422
    result=action(reviewer,westdoc,"approve","POST")
    assert result.status_code==200,result.text
    approved=result.json();assert approved["ai_processing_allowed"] and approved["reviewed_by"] and approved["reviewed_at"]
    assert westdoc["version_id"] in queue(reviewer)
    assert client.get(base+"/reviewer/documents",headers=reviewer,params={"q":westdoc["id"]}).json()["documents"][0]["approval_status"]=="APPROVED"
    assert action(reviewer,westdoc,"approve","POST").status_code==409
    for reference in ("reviewer-west.pdf","Reviewer QA west","KD-REVIEW-WEST",westdoc["id"]):
        query='Summarize document titled "'+reference+'"' if reference=="Reviewer QA west" else "Summarize "+reference
        result=normal_chat("west",query+" Use only the document.")
        assert result.status_code==200,result.text
        assert {s["version_id"] for s in result.json()["private_knowledge"]["sources"]}=={westdoc["version_id"]}
        denied=normal_chat("east","Summarize "+reference if reference!="Reviewer QA west" else 'Summarize document titled "Reviewer QA west"')
        assert denied.status_code==200 and not denied.json()["private_knowledge"]["sources"]
    assert ask("westreview","summarize",version_ids=[westdoc["version_id"]]).status_code==403
    assert ask("east","summarize",version_ids=[westdoc["version_id"]]).status_code==403
    events=client.get(base+"/versions/"+westdoc["version_id"]+"/audit",headers=auth("west")).json()["events"]
    assert any(ev["action"]=="APPROVE" and ev["actor_user_id"]==approved["reviewed_by"] for ev in events)
    assert client.post(base+"/reviewer/logout",headers=reviewer).status_code==404
    assert client.get(base+"/reviewer/documents",headers=reviewer).status_code==200
    assert client.get(base+"/documents",headers=reviewer).status_code==200
    # Removing the reviewer privilege does not terminate normal officer access.
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET geographic_scope='Provincial' WHERE user_id=(SELECT id FROM public.users WHERE email='westreview@example.invalid')"))
    assert client.get(base+"/reviewer/documents",headers=reviewer).status_code==403
    assert client.get(base+"/documents",headers=reviewer).status_code==200
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET geographic_scope='Nationwide' WHERE user_id=(SELECT id FROM public.users WHERE email='westreview@example.invalid')"))
    assert client.get(base+"/reviewer/documents",headers=reviewer).status_code==200
    # Revoking reviewer permission affects a currently logged-in reviewer.
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='national@example.invalid')"))
    assert client.get(base+"/reviewer/documents",headers=national).status_code==403
    assert client.get(base+"/reviewer/access",headers=auth("national")).status_code==403
    assert client.get(base+"/reviewer/documents",headers=auth("national")).status_code==403
    # Additive intake tracking is independently compatible with the legacy schema.
    migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612040003_dania_central_review_intake.sql"
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(migration.read_text(),prepare=False)
        conn.commit()
        assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('public.dania_knowledge_intake')")).scalar()
        assert not conn.execute(text("SELECT has_table_privilege('authenticated','public.dania_knowledge_intake','SELECT')")).scalar()
    reviewer=auth("westreview")
    broken=client.post(base+"/upload",headers=auth("west"),data={"document_type":"GUIDANCE"},files={"file":("failed-central.pdf",b"%PDF-invalid","application/pdf")})
    assert broken.status_code==422
    failed=client.get(base+"/reviewer/documents",headers=reviewer,params={"q":"failed-central.pdf"}).json()["documents"]
    assert len(failed)==1 and failed[0]["processing_status"]=="PROCESSING FAILED" and not failed[0]["can_approve"] and failed[0]["version_id"] is None
    assert action(reviewer,{"version_id":failed[0]["id"]},"approve","POST").status_code==404
    # A real partly readable upload stays private and cannot be approved.
    buffer=io.BytesIO();canvas_partial=canvas.Canvas(buffer)
    canvas_partial.drawString(50,700,"Synthetic partial document evidence");canvas_partial.showPage()
    canvas_partial.showPage();canvas_partial.save()
    upload_partial=client.post(base+"/upload",headers=auth("west"),data={"document_type":"GUIDANCE"},files={"file":("partial-owner.pdf",buffer.getvalue(),"application/pdf")})
    assert upload_partial.status_code==201,upload_partial.text
    partial_doc=upload_partial.json()
    assert partial_doc["readable_pages"]==1 and partial_doc["pages"]==2
    assert not partial_doc["ai_processing_allowed"]
    count_before=len(web_calls)
    partial_answer=normal_chat("west","Explain risk assessment in partial-owner.pdf").json()["private_knowledge"]
    assert not partial_answer["sources"] and not partial_answer["findings"]
    assert len(web_calls)==count_before
    assert action(reviewer,partial_doc,"approve","POST").status_code==422
    assert not normal_chat("east","Summarize partial-owner.pdf").json()["private_knowledge"]["sources"]
    retry_url=base+"/reviewer/documents/"+partial_doc["version_id"]+"/retry-processing"
    assert client.post(retry_url,headers=auth("west")).status_code==403
    assert client.post(retry_url,headers=auth("east")).status_code==403
    partial_queue=client.get(base+"/reviewer/documents",headers=reviewer,params={"q":"partial-owner.pdf"}).json()["documents"][0]
    assert partial_queue["can_retry_processing"] and not partial_queue["can_approve"]
    with eng.connect() as conn:
        prior_chunks=conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid"),{"vid":partial_doc["version_id"]}).all()
    recovered=client.post(retry_url,headers=reviewer)
    assert recovered.status_code==200,recovered.text
    assert recovered.json()["blank_pages"]==[2] and recovered.json()["added_passages"]==0
    new_queue=client.get(base+"/reviewer/documents",headers=reviewer,params={"q":"partial-owner.pdf"}).json()["documents"][0]
    assert new_queue["can_approve"] and not new_queue["can_retry_processing"] and new_queue["review_status"]=="PENDING_REVIEW"
    with eng.connect() as conn:
        assert conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid"),{"vid":partial_doc["version_id"]}).all()==prior_chunks
    assert client.post(retry_url,headers=reviewer).status_code==409
    assert action(reviewer,partial_doc,"approve","POST").status_code==200
    assert not normal_chat("east","Summarize partial-owner.pdf").json()["private_knowledge"]["sources"]
    linked=pending("west","linked-central.pdf",classification="PUBLIC")
    results=client.get(base+"/reviewer/documents",headers=reviewer,params={"q":"linked-central.pdf"}).json()["documents"]
    assert len(results)==1 and results[0]["classification"]=="PUBLIC_REFERENCE" and results[0]["version_id"]==linked["version_id"]
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_chunks WHERE version_id=:vid AND embedding IS NOT NULL"),{"vid":linked["version_id"]}).scalar()==2
        assert conn.execute(text("SELECT status FROM public.dania_knowledge_intake WHERE version_id=:vid"),{"vid":linked["version_id"]}).scalar()=="LINKED"
    # Optional 191.8 schema still works; stale auto flags do not authorize uploads.
    migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612040002_dania_private_system_processing.sql"
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(migration.read_text(),prepare=False)
        conn.commit()
        # Reapply the explicit self-review amendment after SYSTEM_AUTO provenance is installed.
        self_review=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612040004_dania_authorized_reviewer_self_approval.sql"
        conn.connection.driver_connection.execute(self_review.read_text(),prepare=False)
        conn.commit()
    extra=pending("west","after-migration-review.pdf")
    assert client.get(base+"/documents",headers=auth("west")).json()["approval_schema_ready"]
    reviewer=auth("westreview")
    assert action(reviewer,extra,"approve","POST").status_code==200
    with eng.connect() as conn:
        row=conn.execute(text("SELECT approval_method,reviewed_by FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":extra["version_id"]}).mappings().one()
        assert row["approval_method"]=="HUMAN" and row["reviewed_by"]
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_chunks WHERE version_id=:vid AND embedding IS NOT NULL"),{"vid":extra["version_id"]}).scalar()==2

    # V2.1 access policy foundation: migrate only the disposable CI database.
    # Simulate future reviewer-created assignments at the storage boundary.
    assignment_migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612070001_dania_document_assignments.sql"
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(assignment_migration.read_text(),prepare=False)
        conn.commit()
        assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('public.dania_knowledge_assignments')")).scalar()
        for role in ("anon","authenticated","service_role"):
            for privilege in ("SELECT","INSERT","UPDATE","DELETE"):
                assert not conn.execute(text("SELECT has_table_privilege(:role,'public.dania_knowledge_assignments',:privilege)"),{"role":role,"privilege":privilege}).scalar()
    from uuid import uuid4
    vid=westdoc["version_id"]
    with eng.connect() as conn:
        actor=conn.execute(text("SELECT id FROM public.users WHERE email='westreview@example.invalid'")).scalar_one()
        recipient=conn.execute(text("SELECT id FROM public.users WHERE email='east@example.invalid'")).scalar_one()
    def assigned(kind,user_id=None,pc="",rc="",version=vid):
        aid=str(uuid4())
        with eng.begin() as conn:
            conn.execute(text("""INSERT INTO public.dania_knowledge_assignments
              (id,version_id,audience_kind,recipient_user_id,region_province_code,region_regency_code,granted_by,grant_reason)
              VALUES (:id,:vid,:kind,:recipient,:pc,:rc,:actor,'Synthetic CI grant')"""),
              {"id":aid,"vid":version,"kind":kind,"recipient":user_id,"pc":pc,"rc":rc,"actor":actor})
        return aid
    def revoke(aid):
        with eng.begin() as conn:
            conn.execute(text("""UPDATE public.dania_knowledge_assignments
              SET revoked_at=now(),revoked_by=:actor,revoke_reason='Synthetic CI revocation' WHERE id=:id"""),{"id":aid,"actor":actor})
    def visible_to(who,version=vid):
        result=client.get(base+"/documents",headers=auth(who))
        assert result.status_code==200,result.text
        return version in {r["version_id"] for r in result.json()["documents"]}
    def downloadable(who,version=vid):
        return client.get(base+"/versions/"+version+"/download",headers=auth(who)).status_code
    assert visible_to("west") and not visible_to("east") and not visible_to("westreader")
    individual=assigned("USER",recipient)
    assert visible_to("east") and downloadable("east")==200
    assert not visible_to("westreader") and downloadable("westreader")==404
    result=normal_chat("east","Summarize reviewer-west.pdf")
    assert result.status_code==200,result.text
    assert {s["version_id"] for s in result.json()["private_knowledge"]["sources"]}=={vid}
    revoke(individual)
    assert not visible_to("east") and downloadable("east")==404
    assert ask("east","summarize",version_ids=[vid]).status_code==403
    assert not normal_chat("east","Summarize reviewer-west.pdf").json()["private_knowledge"]["sources"]
    regional=assigned("REGION",pc="32")
    assert visible_to("westreader") and not visible_to("east")
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET province='Jawa Timur' WHERE user_id=(SELECT id FROM public.users WHERE email='westreader@example.invalid')"))
    assert not visible_to("westreader") and downloadable("westreader")==404
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET province='Jawa Barat' WHERE user_id=(SELECT id FROM public.users WHERE email='westreader@example.invalid')"))
    nationwide=assigned("ALL_USERS")
    assert all(visible_to(who) for who in ("west","east","westreader","viewer"))
    revoke(nationwide)
    assert visible_to("westreader") and not visible_to("east") and not visible_to("viewer")
    revoke(regional)
    assert visible_to("west") and not visible_to("westreader")
    # Even a stored assignment must not grant an unapproved/restricted version.
    pending_grant=assigned("ALL_USERS",version=linked["version_id"])
    assert not visible_to("viewer",linked["version_id"]) and downloadable("viewer",linked["version_id"])==404
    revoke(pending_grant)
    restricted_grant=assigned("ALL_USERS",version=restricted["version_id"])
    assert not visible_to("viewer",restricted["version_id"])
    revoke(restricted_grant)

    # V2.1 Stage 02: exercise real reviewer APIs, not direct grant writes.
    reviewer_auth=auth("westreview")
    assignment_url=base+"/reviewer/documents/"+vid+"/assignments"
    payload={"audience_kind":"USER","recipient_user_id":recipient,"reason":"Synthetic assignment API QA"}
    assert client.get(base+"/reviewer/assignment-audiences",headers=auth("westreader")).status_code==403
    directory=client.get(base+"/reviewer/assignment-audiences",headers=reviewer_auth,params={"q":"east@example.invalid"})
    assert directory.status_code==200,directory.text
    assert directory.json()["users"][0]["id"]==recipient
    assert directory.json()["department_ready"] is False
    for term in ("EAST","east@EXAMPLE.INVALID",str(recipient),"Account ID "+str(recipient)):
        found=client.get(base+"/reviewer/assignment-audiences",headers=reviewer_auth,params={"q":term})
        assert found.status_code==200,found.text
        assert recipient in {u["id"] for u in found.json()["users"]}
    assert client.get(base+"/reviewer/assignment-audiences",headers=reviewer_auth,params={"q":"not-registered@example.invalid"}).json()["users"]==[]
    assert client.get(assignment_url,headers=auth("west")).status_code==403
    assert client.post(assignment_url,headers=auth("west"),json=payload).status_code==403
    assert client.post(assignment_url,headers=reviewer_auth,json={**payload,"reason":""}).status_code==422
    assert client.post(assignment_url,headers=reviewer_auth,json={**payload,"recipient_user_id":99999999}).status_code==422
    assert client.post(assignment_url,headers=reviewer_auth,json={"audience_kind":"REGION","region_province_code":"invalid","reason":"Synthetic"}).status_code==422
    assert client.post(assignment_url,headers=reviewer_auth,json={"audience_kind":"ALL_USERS","reason":"Synthetic"}).status_code==422
    assert client.post(assignment_url,headers=reviewer_auth,json={"audience_kind":"DEPARTMENT","reason":"Synthetic"}).status_code==422
    for denied_version in (linked["version_id"],restricted["version_id"]):
        assert client.post(base+"/reviewer/documents/"+denied_version+"/assignments",headers=reviewer_auth,json=payload).status_code==409
    assert not visible_to("east")
    preview_url=assignment_url+"/preview"
    def preview_assignment(body):
        response=client.post(preview_url,headers=reviewer_auth,json=body)
        assert response.status_code==200,response.text
        assert response.headers["cache-control"]=="private, no-store"
        return response.json()
    assert client.post(preview_url,headers=auth("west"),json=payload).status_code==403
    assert client.post(preview_url,headers=reviewer_auth,json={**payload,"recipient_user_id":99999999}).status_code==422
    assert client.post(preview_url,headers=reviewer_auth,json={"audience_kind":"ALL_USERS","reason":"Synthetic"}).status_code==422
    for denied_version in (linked["version_id"],restricted["version_id"]):
        assert client.post(base+"/reviewer/documents/"+denied_version+"/assignments/preview",headers=reviewer_auth,json=payload).status_code==409
    pre=preview_assignment(payload)
    assert pre["audience_count"]==1 and pre["current_access_count"]==1 and pre["new_access_count"]==1
    assert pre["already_authorized_count"]==0 and pre["resulting_access_count"]==2
    assert pre["recipients"][0]["user_id"]==recipient and pre["snapshot_only"]
    assert not visible_to("east")
    combined={"reason":"Synthetic combined QA","audiences":[{"audience_kind":"USER","recipient_user_id":recipient},{"audience_kind":"REGION","region_province_code":"32"}]}
    batch_url=assignment_url+"/batch"
    assert client.post(batch_url,headers=auth("west"),json=combined).status_code==403
    assert client.post(batch_url+"/preview",headers=auth("west"),json=combined).status_code==403
    batch_preview=client.post(batch_url+"/preview",headers=reviewer_auth,json=combined)
    assert batch_preview.status_code==200,batch_preview.text
    assert batch_preview.json()["new_access_count"]>=2
    assert not visible_to("east") and not visible_to("westreader")
    invalid={**combined,"audiences":[combined["audiences"][0],{"audience_kind":"USER","recipient_user_id":99999999}]}
    assert client.post(batch_url,headers=reviewer_auth,json=invalid).status_code==422
    assert not visible_to("east")
    batch=client.post(batch_url,headers=reviewer_auth,json=combined)
    assert batch.status_code==201,batch.text
    assert len(batch.json()["assignments"])==2
    assert visible_to("east") and visible_to("westreader") and visible_to("west")
    # First audience is new; second conflicts. Whole transaction rolls back.
    duplicate={**combined,"audiences":[{"audience_kind":"ALL_USERS","confirm_all":True},combined["audiences"][0]]}
    assert client.post(batch_url,headers=reviewer_auth,json=duplicate).status_code==422
    rollback_batch={**combined,"audiences":[{"audience_kind":"REGION","region_province_code":"35"},combined["audiences"][0]]}
    before_batch=client.get(assignment_url,headers=reviewer_auth).json()["assignments"]
    assert client.post(batch_url,headers=reviewer_auth,json=rollback_batch).status_code==409
    assert client.get(assignment_url,headers=reviewer_auth).json()["assignments"]==before_batch
    for record in batch.json()["assignments"]:
        assert client.post(assignment_url+"/"+record["id"]+"/revoke",headers=reviewer_auth,json={"reason":"Synthetic batch cleanup"}).status_code==200
    assert not visible_to("east") and not visible_to("westreader") and visible_to("west")
    # Two individually selected registered accounts, no geographic access path.
    with Session(eng) as db:
        second=db.query(User).filter_by(email="westreader@example.invalid").one().id
    direct_users={"reason":"Specific users QA","audiences":[{"audience_kind":"USER","recipient_user_id":recipient},{"audience_kind":"USER","recipient_user_id":second}]}
    direct_preview=client.post(batch_url+"/preview",headers=reviewer_auth,json=direct_users)
    assert direct_preview.status_code==200 and direct_preview.json()["new_access_count"]==2
    direct_batch=client.post(batch_url,headers=reviewer_auth,json=direct_users)
    assert direct_batch.status_code==201,direct_batch.text
    assert visible_to("east") and visible_to("westreader") and visible_to("west") and not visible_to("viewer")
    assert downloadable("east")==200 and downloadable("westreader")==200 and downloadable("viewer")==404
    for record in direct_batch.json()["assignments"]:
        assert client.post(assignment_url+"/"+record["id"]+"/revoke",headers=reviewer_auth,json={"reason":"Specific users QA cleanup"}).status_code==200
    assert not visible_to("east") and not visible_to("westreader") and visible_to("west")
    # Full hybrid policy replacement preserves the owner, supports private,
    # rejects stale edits and leaves the existing policy intact on failure.
    policy_url=assignment_url+"/policy"
    assert client.get(policy_url,headers=auth("west")).status_code==403
    initial=client.get(policy_url,headers=reviewer_auth).json()
    assert initial["active"]==[]
    desired={**combined,"expected_revision":initial["revision"]}
    assert client.post(policy_url,headers=auth("west"),json=desired).status_code==403
    assert client.post(policy_url+"/preview",headers=auth("west"),json=desired).status_code==403
    proposed=client.post(policy_url+"/preview",headers=reviewer_auth,json=desired)
    assert proposed.status_code==200,proposed.text
    assert proposed.json()["new_access_count"]>=2 and proposed.json()["removed_access_count"]==0
    assert proposed.json()["additions_count"]==2
    assert not visible_to("east")
    saved=client.post(policy_url,headers=reviewer_auth,json=desired)
    assert saved.status_code==200,saved.text
    saved=saved.json()
    assert len(saved["active"])==2 and saved["revision"]!=initial["revision"]
    assert visible_to("east") and visible_to("westreader") and visible_to("west")
    effective_url=assignment_url+"/effective"
    assert client.get(effective_url,headers=auth("west")).status_code==403
    snapshot=client.get(effective_url,headers=reviewer_auth)
    assert snapshot.status_code==200,snapshot.text
    snapshot=snapshot.json()
    accounts={r["user_id"]:r for r in snapshot["accounts"]}
    assert accounts[recipient]["access_paths"]==["USER"] and accounts[recipient]["ai_eligible"]
    assert snapshot["total"]==proposed.json()["resulting_access_count"]
    assert any("OWNER" in r["access_paths"] for r in accounts.values())
    assert client.get(effective_url,headers=reviewer_auth,params={"q":str(recipient)}).json()["matching"]>=1
    queue=client.get(base+"/reviewer/documents",headers=reviewer_auth).json()["documents"]
    assert next(d for d in queue if d["version_id"]==vid)["saved_access_counts"]=={"USER":1,"REGION":1}
    assert client.post(policy_url,headers=reviewer_auth,json={**desired,"audiences":[]}).status_code==409
    invalid_policy={**invalid,"expected_revision":saved["revision"]}
    assert client.post(policy_url,headers=reviewer_auth,json=invalid_policy).status_code==422
    assert client.get(policy_url,headers=reviewer_auth).json()["revision"]==saved["revision"]
    # Retain the direct user, remove the regional access path.
    narrowed={**desired,"expected_revision":saved["revision"],"audiences":[combined["audiences"][0]]}
    narrower_preview=client.post(policy_url+"/preview",headers=reviewer_auth,json=narrowed)
    assert narrower_preview.status_code==200,narrower_preview.text
    assert narrower_preview.json()["removed_access_count"]>=1 and narrower_preview.json()["new_access_count"]==0
    narrower=client.post(policy_url,headers=reviewer_auth,json=narrowed)
    assert narrower.status_code==200,narrower.text
    assert narrower.json()["removals_count"]==1 and narrower.json()["additions_count"]==0
    assert visible_to("east") and not visible_to("westreader") and visible_to("west")
    private_policy={**narrowed,"expected_revision":narrower.json()["revision"],"audiences":[]}
    private_preview=client.post(policy_url+"/preview",headers=reviewer_auth,json=private_policy)
    assert private_preview.status_code==200,private_preview.text
    assert private_preview.json()["resulting_access_count"]==1 and private_preview.json()["removed_access_count"]==1
    private_saved=client.post(policy_url,headers=reviewer_auth,json=private_policy)
    assert private_saved.status_code==200,private_saved.text
    assert private_saved.json()["active"]==[]
    assert visible_to("west") and not visible_to("east") and downloadable("east")==404
    assert ask("east","summarize",version_ids=[vid]).status_code==403
    assert client.post(policy_url,headers=reviewer_auth,json=private_policy).status_code==409
    history_url=base+"/reviewer/documents/"+vid+"/access-history"
    assert client.get(history_url,headers=auth("west")).status_code==403
    assert client.get(history_url,headers=auth("east")).status_code==403
    response=client.get(history_url,headers=reviewer_auth)
    assert response.status_code==200,response.text
    assert response.headers["cache-control"]=="private, no-store"
    timeline=response.json()
    assert timeline["assignment_history_ready"] and timeline["names_are_current"]
    assert {"UPLOAD","REVIEW","GRANTED","REVOKED","POLICY"}.issubset({r["event_type"] for r in timeline["events"]})
    assert len({r["event_id"] for r in timeline["events"]})==len(timeline["events"])
    assert len([r for r in timeline["events"] if r["event_type"]=="POLICY"])==3
    revoked=client.get(history_url,headers=reviewer_auth,params={"event_type":"REVOKED","q":"Synthetic combined QA"}).json()["events"]
    assert len(revoked)==2 and all(r["actor_id"]==actor and r["actor_name"] and r["reason"]=="Synthetic combined QA" for r in revoked)
    assert any(r["recipient_user_id"]==recipient and r["recipient_name"] for r in revoked)
    assert client.get(history_url,headers=reviewer_auth,params={"event_type":"INVALID"}).status_code==422
    assert client.get(history_url,headers=reviewer_auth,params={"offset":50}).json()["events"]==[]
    created=client.post(assignment_url,headers=reviewer_auth,json=payload)
    assert created.status_code==201,created.text
    aid=created.json()["id"]
    assert visible_to("east") and downloadable("east")==200 and not visible_to("westreader")
    def access_metadata(who,version=vid):
        return next((r for r in client.get(base+"/documents",headers=auth(who)).json()["documents"] if r["version_id"]==version),None)
    overlap=preview_assignment(payload)
    assert overlap["audience_count"]==1 and overlap["already_authorized_count"]==1 and overlap["new_access_count"]==0
    assert overlap["current_access_count"]==2 and overlap["resulting_access_count"]==2
    assert access_metadata("east")["access_paths"]==["USER"]
    assert access_metadata("west")["access_paths"]==["OWNER"]
    assert access_metadata("east")["can_ask_dania"] is True
    assert access_metadata("westreader") is None
    assert client.post(assignment_url,headers=reviewer_auth,json=payload).status_code==409
    assert client.get(assignment_url,headers=reviewer_auth).status_code==200
    assert client.post(assignment_url+"/"+aid+"/revoke",headers=auth("east"),json={"reason":"Synthetic"}).status_code==403
    assert client.post(assignment_url+"/"+aid+"/revoke",headers=reviewer_auth,json={"reason":"Synthetic revoke"}).status_code==200
    assert not visible_to("east") and downloadable("east")==404 and ask("east","summarize",version_ids=[vid]).status_code==403
    history=client.get(assignment_url,headers=reviewer_auth).json()["assignments"]
    assert any(r["id"]==aid and r["revoked_by"]==actor and r["revoke_reason"]=="Synthetic revoke" for r in history)
    region_payload={"audience_kind":"REGION","region_province_code":"32","reason":"Synthetic province"}
    regional_preview=preview_assignment(region_payload)
    assert regional_preview["new_access_count"]>=1
    assert recipient not in {r["user_id"] for r in regional_preview["recipients"]}
    regional_api=client.post(assignment_url,headers=reviewer_auth,json=region_payload)
    assert regional_api.status_code==201,regional_api.text
    assert visible_to("westreader") and not visible_to("east")
    assert access_metadata("westreader")["access_paths"]==["REGION"]
    all_payload={"audience_kind":"ALL_USERS","confirm_all":True,"reason":"Synthetic national"}
    nationwide_preview=preview_assignment(all_payload)
    assert nationwide_preview["already_authorized_count"]==regional_preview["resulting_access_count"]
    assert nationwide_preview["resulting_access_count"]==nationwide_preview["audience_count"]
    assert nationwide_preview["new_access_count"]>=1
    all_api=client.post(assignment_url,headers=reviewer_auth,json=all_payload)
    assert all_api.status_code==201,all_api.text
    assert visible_to("east") and visible_to("viewer")
    assert access_metadata("westreader")["access_paths"]==["REGION","ALL_USERS"]
    assert access_metadata("east")["access_paths"]==["ALL_USERS"]
    effective=client.get(effective_url,headers=reviewer_auth).json()
    assert any(r["access_paths"]==["REGION","ALL_USERS"] for r in effective["accounts"])
    assert effective["total"]==nationwide_preview["resulting_access_count"]
    for grant_record in (all_api,regional_api):
        assert client.post(assignment_url+"/"+grant_record.json()["id"]+"/revoke",headers=reviewer_auth,json={"reason":"Synthetic revoke"}).status_code==200
    assert visible_to("west") and not visible_to("east") and not visible_to("westreader") and not visible_to("viewer")
    with eng.connect() as conn:
        actions=conn.execute(text("SELECT action FROM public.dania_knowledge_audit_events WHERE version_id=:vid AND note=:aid"),{"vid":vid,"aid":aid}).scalars().all()
        assert set(actions)=={"ACCESS_GRANTED","ACCESS_REVOKED"}
    reject_url=base+"/reviewer/documents/"+linked["version_id"]+"/reject"
    assert client.post(reject_url,headers=auth("west"),json={"reason":"Synthetic rejection"}).status_code==403
    assert client.post(reject_url,headers=reviewer_auth,json={"reason":""}).status_code==422
    rejected=client.post(reject_url,headers=reviewer_auth,json={"reason":"Synthetic rejection"})
    assert rejected.status_code==200,rejected.text
    assert rejected.json()["review_status"]=="REJECTED" and not rejected.json()["ai_processing_allowed"]
    assert visible_to("west",linked["version_id"]) and not visible_to("viewer",linked["version_id"])
    assert access_metadata("west",linked["version_id"])["can_ask_dania"] is False
    assert client.post(reject_url,headers=reviewer_auth,json={"reason":"Synthetic"}).status_code==409
    assert client.post(base+"/reviewer/documents/"+vid+"/reject",headers=reviewer_auth,json={"reason":"Synthetic"}).status_code==409

    # DANIA-only department attributes: no shared user/auth schema changes.
    dept_migration=assignment_migration.with_name("202612070002_dania_departments.sql")
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(dept_migration.read_text(),prepare=False)
        conn.commit()
        for table in ("dania_knowledge_departments","dania_knowledge_department_memberships"):
            assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass(:tbl)"),{"tbl":"public."+table}).scalar()
            for role in ("anon","authenticated","service_role"):
                assert not conn.execute(text("SELECT has_table_privilege(:r,:tbl,'SELECT,INSERT,UPDATE,DELETE')"),{"r":role,"tbl":"public."+table}).scalar()
    departments=base+"/reviewer/departments"
    department_payload={"code":"SYNTH-LEGAL","name":"Synthetic Legal Department","reason":"Synthetic verified directory"}
    assert client.post(departments,headers=reviewer_auth,json=department_payload).status_code==403
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Active',permissions_json=:p WHERE user_id=(SELECT id FROM public.users WHERE email='national@example.invalid')"),
          {"p":json.dumps({"view_intelligence":True,"human_validation":True,"manage_users":True,"administration":True})})
    admin=auth("national")
    admin_queue=client.get(base+"/reviewer/documents",headers=admin)
    assert admin_queue.status_code==200 and admin_queue.json()["can_manage_departments"] is True
    assert admin_queue.json()["department_schema_ready"] is True
    reviewer_queue=client.get(base+"/reviewer/documents",headers=reviewer_auth)
    assert reviewer_queue.status_code==200 and reviewer_queue.json()["can_manage_departments"] is False
    assert client.get(departments,headers=admin).json()["can_manage"] is True
    assert client.get(departments,headers=reviewer_auth).json()["can_manage"] is False
    created=client.post(departments,headers=admin,json=department_payload)
    assert created.status_code==201,created.text
    did=created.json()["id"]
    assert client.post(departments,headers=admin,json=department_payload).status_code==409
    membership_url=departments+"/"+did+"/memberships"
    assert client.post(membership_url,headers=reviewer_auth,json={"user_id":recipient,"reason":"Synthetic"}).status_code==403
    assert client.post(membership_url,headers=auth("east"),json={"user_id":recipient,"reason":"Synthetic"}).status_code==403
    assert client.post(membership_url,headers=admin,json={"user_id":99999999,"reason":"Synthetic"}).status_code==422
    member=client.post(membership_url,headers=admin,json={"user_id":recipient,"reason":"Synthetic verified membership"})
    assert member.status_code==201,member.text
    mid=member.json()["id"]
    assert not visible_to("east")  # membership alone is not a document grant
    directory=client.get(base+"/reviewer/assignment-audiences",headers=reviewer_auth).json()
    assert directory["department_ready"] and any(d["id"]==did for d in directory["departments"])
    department_payload={"audience_kind":"DEPARTMENT","department_id":did,"reason":"Synthetic department assignment"}
    dp=preview_assignment(department_payload)
    assert dp["audience_count"]==1 and dp["new_access_count"]==1 and dp["recipients"][0]["user_id"]==recipient
    department_grant=client.post(assignment_url,headers=reviewer_auth,json=department_payload)
    assert department_grant.status_code==201,department_grant.text
    daid=department_grant.json()["id"]
    assert visible_to("east") and downloadable("east")==200 and not visible_to("viewer")
    assert access_metadata("east")["access_paths"]==["DEPARTMENT"]
    assert next(r for r in client.get(effective_url,headers=reviewer_auth).json()["accounts"] if r["user_id"]==recipient)["access_paths"]==["DEPARTMENT"]
    exact=normal_chat("east","Based on document version ID "+vid+", summarize the requirements.")
    assert exact.status_code==200,exact.text
    assert {s["version_id"] for s in exact.json()["private_knowledge"]["sources"]}=={vid}
    assert exact.json()["save_status"]=="SAVED",exact.text
    assigned_history=exact.json()["saved_chat_id"]
    assert client.get("/api/dania-ai/saved/"+assigned_history,headers=auth("east")).status_code==200
    def library_ids(who,view):
        response=client.get(base+"/documents",headers=auth(who),params={"view":view})
        assert response.status_code==200,response.text
        return {d["version_id"] for d in response.json()["documents"]}
    assert vid in library_ids("east","assigned") and vid not in library_ids("east","mine")
    assert vid in library_ids("west","mine") and vid not in library_ids("west","assigned")
    assert vid not in library_ids("viewer","assigned")
    assert client.get(base+"/documents",headers=auth("east"),params={"view":"invalid"}).status_code==422
    assert ask("east","summarize",version_ids=[vid]).status_code==200
    assert client.post(membership_url+"/"+mid+"/revoke",headers=admin,json={"reason":"Synthetic transfer"}).status_code==200
    assert not visible_to("east") and downloadable("east")==404 and ask("east","summarize",version_ids=[vid]).status_code==403
    assert access_metadata("east") is None
    assert client.get("/api/dania-ai/saved/"+assigned_history,headers=auth("east")).status_code==403
    blocked_history=next(x for x in client.get("/api/dania-ai/saved",headers=auth("east")).json()["saved_chats"] if x["id"]==assigned_history)
    assert blocked_history["access_blocked"] and blocked_history["document_names"]==[]
    before_semantic=len([1 for n,p in model_calls if n=="dania_private_context_decision"])
    revoked_semantic=normal_chat("east","How would officers apply these criteria in practice?",privateContextTurnId=exact.json()["turn_id"])
    assert revoked_semantic.status_code==200 and not revoked_semantic.json()["private_knowledge"]["sources"]
    assert len([1 for n,p in model_calls if n=="dania_private_context_decision"])==before_semantic
    revoked_followup=normal_chat("east","Can you explain the second requirement?",privateContextTurnId=exact.json()["turn_id"])
    assert revoked_followup.status_code==200 and not revoked_followup.json()["private_knowledge"]["sources"]
    assert preview_assignment(department_payload)["audience_count"]==0
    assert recipient not in {r["user_id"] for r in client.get(effective_url,headers=reviewer_auth).json()["accounts"]}
    assert not normal_chat("east","Based on document version ID "+vid+", summarize the requirements.").json()["private_knowledge"]["sources"]
    assert not normal_chat("east","Summarize reviewer-west.pdf").json()["private_knowledge"]["sources"]
    hist=client.get(membership_url,headers=admin).json()["memberships"]
    assert hist[0]["revoked_at"] and hist[0]["revoke_reason"]=="Synthetic transfer"
    assert client.post(membership_url,headers=admin,json={"user_id":recipient,"reason":"Synthetic reassignment"}).status_code==201
    assert visible_to("east")
    assert client.post(assignment_url+"/"+daid+"/revoke",headers=reviewer_auth,json={"reason":"Synthetic department grant revoked"}).status_code==200
    assert not visible_to("east") and visible_to("west")
    # Old audience types remain functional after the additive migration.
    individual_again=client.post(assignment_url,headers=reviewer_auth,json=payload)
    assert individual_again.status_code==201,individual_again.text
    assert client.post(assignment_url+"/"+individual_again.json()["id"]+"/revoke",headers=reviewer_auth,json={"reason":"Synthetic cleanup"}).status_code==200


    # 198.6: apply the additive screening migration only after historical compatibility coverage.
    monkeypatch.setattr(screening,'required',lambda:True)
    monkeypatch.setattr(screening,'run_pending',lambda bind:None)
    missing=client.get(base+"/documents",headers=auth("west")).json()
    assert missing["can_upload"] and missing["screening_ready"] is False
    assert client.post(base+"/upload",headers=auth("west"),files={"file":("not-ready.csv",b"topic,content","text/csv")}).status_code==503
    for space in ("RELEVANT","PENDING"):
        response=client.get(base+"/reviewer/documents",headers=reviewer_auth,params={"space":space})
        assert response.status_code==200,response.text
        for item in response.json()["documents"]:
            if space=="RELEVANT":assert item["approval_status"]=="APPROVED"
            else:assert item["approval_status"] in ("PENDING APPROVAL","NOT ELIGIBLE")
    monkeypatch.setenv("DANIA_KNOWLEDGE_MODEL_PROCESSING_ALLOWED","true")
    monkeypatch.setenv("BAWASLU_DANIA_UNIFIED_ENABLED","true")
    monkeypatch.setattr(storage,"verify_database_target",lambda db:None)
    migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612140001_dania_screening.sql"
    with eng.connect() as conn:
        before=conn.execute(text("SELECT v.id,d.document_type,v.review_status,v.ai_processing_allowed FROM public.dania_knowledge_versions v JOIN public.dania_knowledge_documents d ON d.id=v.document_id WHERE v.review_status='APPROVED' AND v.reviewed_by IS NOT NULL ORDER BY v.id")).all()
        conn.rollback()
        conn.connection.driver_connection.execute(migration.read_text(),prepare=False)
        zero_migration=migration.with_name("202612160001_dania_unreadable_pdf_intake.sql")
        conn.connection.driver_connection.execute(zero_migration.read_text(),prepare=False)
        conn.commit()
        assert conn.execute(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass('public.dania_knowledge_screening')")).scalar()
        assert conn.execute(text("SELECT v.id,d.document_type,v.review_status,v.ai_processing_allowed FROM public.dania_knowledge_versions v JOIN public.dania_knowledge_documents d ON d.id=v.document_id WHERE v.review_status='APPROVED' AND v.reviewed_by IS NOT NULL ORDER BY v.id")).all()==before
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_screening s JOIN public.dania_knowledge_versions v ON v.id=s.version_id WHERE v.review_status='APPROVED' AND v.reviewed_by IS NOT NULL")).scalar()==0
        conn.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=now()+interval '1 day'"))
        conn.commit()
    def new_upload(filename,body):
        result=client.post(base+"/upload",headers=auth("west"),files={"file":(filename,body,"text/csv")})
        assert result.status_code==201,result.text
        assert result.json()["screening_status"]=="QUEUED"
        return result.json()
    relevant=new_upload("screening-qa-relevant.csv",b"topic,content\nregulation,BAWASLU supervisors verify electoral campaign compliance under their assigned oversight authority.")
    irrelevant=new_upload("screening-qa-irrelevant.csv",b"topic,content\ncommercial,Private company sells furniture and offers seasonal retail discounts.")
    uncertain=new_upload("screening-qa-uncertain.csv",b"topic,content\nresearch,General election observation methods without an institutional assignment.")
    unmatched=new_upload("screening-qa-unmatched.csv",b"topic,content\narchive,BAWASLU institutional photographic exhibition and cultural collection catalogue.")
    def fake_screen(system,payload,schema,name,credentials):
        passage=payload["passages"][0]
        if "oversight authority" in " ".join(p["text"] for p in payload["passages"]):outcome,category="RELEVANT","LEGAL"
        elif "retail discounts" in " ".join(p["text"] for p in payload["passages"]):outcome,category="IRRELEVANT","UNKNOWN"
        elif "photographic exhibition" in " ".join(p["text"] for p in payload["passages"]):outcome,category="UNMATCHED","OTHER"
        else:outcome,category="UNCERTAIN","GUIDANCE"
        passage=max(payload["passages"],key=lambda p:len(p["text"]))
        return {"outcome":outcome,"category":category,"confidence":"HIGH","summary":"Synthetic assessment","reason":"Synthetic relevance test","indicators":["Synthetic indicator"],"evidence":[{"id":passage["id"],"quote":passage["text"][:100]}]}
    assert client.post(base+"/reviewer/documents/"+relevant["version_id"]+"/approve",headers=reviewer_auth).status_code==409
    for _ in range(4):screening._run(eng,("synthetic","test","https://example.invalid"),fake_screen)
    def screened_queue(space,q):
        response=client.get(base+"/reviewer/documents",headers=reviewer_auth,params={"space":space,"q":q})
        assert response.status_code==200,response.text
        return response.json()["documents"]
    matched=screened_queue("RELEVANT","screening-qa-relevant")[0]
    assert matched["screening_status"]=="RELEVANT" and matched["approval_status"]=="PENDING APPROVAL"
    assert matched["can_approve"] and matched["ai_analysis_complete"]
    assert not screened_queue("PENDING","screening-qa-relevant")
    no_match=screened_queue("IRRELEVANT","screening-qa-unmatched")[0]
    assert no_match["screening_assessment"]["outcome"]=="UNMATCHED" and no_match["can_approve"]
    assert no_match["approval_status"]=="PENDING APPROVAL" and no_match["ai_analysis_complete"]
    assert not screened_queue("PENDING","screening-qa-unmatched")
    assert not screened_queue("IRRELEVANT","screening-qa-irrelevant")
    assert not screened_queue("RELEVANT","screening-qa-unmatched")
    unmatched_url=base+"/reviewer/documents/"+unmatched["version_id"]+"/approve"
    assert client.post(unmatched_url,headers=reviewer_auth).status_code==422
    assert client.post(unmatched_url,headers=reviewer_auth,json={"category":"OTHER","category_label":"Institutional Archive","reason":"Reviewed BAWASLU exhibition catalogue and verified relevance."}).status_code==200
    assert not screened_queue("IRRELEVANT","screening-qa-unmatched")
    assert screened_queue("RELEVANT","screening-qa-unmatched")[0]["category_label"]=="Institutional Archive"
    assert screened_queue("PENDING","screening-qa-uncertain")[0]["screening_status"]=="UNCERTAIN"
    assert screened_queue("PENDING","screening-qa-irrelevant")[0]["screening_status"]=="IRRELEVANT"
    assert client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-irrelevant"}).json()["documents"][0]["review_status"]=="PENDING_REVIEW"
    assert client.post(base+"/reviewer/documents/"+irrelevant["version_id"]+"/approve",headers=reviewer_auth).status_code==422
    assert client.post(base+"/reviewer/documents/"+uncertain["version_id"]+"/approve",headers=reviewer_auth).status_code==422
    # The AI category is advisory. Pending analysis is restricted to its uploader.
    draft=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-relevant"}).json()["documents"][0]
    assert draft["review_status"]=="PENDING_REVIEW" and draft["can_ask_privately"] and not draft["ai_processing_allowed"]
    approved_screen=client.post(base+"/reviewer/documents/"+relevant["version_id"]+"/approve",headers=reviewer_auth)
    assert approved_screen.status_code==200,approved_screen.text
    assert screened_queue("PENDING","screening-qa-relevant")==[]
    assert client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-relevant"}).json()["documents"][0]["document_type"]=="LEGAL"
    accepted_doc=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-relevant"}).json()["documents"][0]
    assert accepted_doc["review_status"]=="APPROVED" and accepted_doc["ai_processing_allowed"] and accepted_doc["can_ask_dania"]
    error_doc=new_upload("screening-qa-error.csv",b"topic,content\nservice,BAWASLU supervision document requiring classification.")
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET status='ERROR',assessment=CAST(:assessment AS jsonb) WHERE version_id=:vid"),
                     {"vid":error_doc["version_id"],"assessment":json.dumps({"reason":"Synthetic AI service failure"})})
    assert screened_queue("PENDING","screening-qa-error")[0]["screening_status"]=="ERROR"
    assert screened_queue("PENDING","screening-qa-error")[0]["can_approve"]
    assert screened_queue("PENDING","screening-qa-error")[0]["manual_review_required"]
    error_url=base+"/reviewer/documents/"+error_doc["version_id"]+"/approve"
    assert client.post(error_url,headers=reviewer_auth,json={"category":"OTHER","category_label":"Election Reference Materials","reason":"Inspected original and verified institutional relevance.","manual_override":True}).status_code==409
    # Automatic recovery retries eligible historic errors without a reviewer action.
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET updated_at=now()-interval '20 minutes',next_attempt_at=now()-interval '1 minute' WHERE version_id=:vid"),{"vid":error_doc["version_id"]})
    assert screening._run(eng,("synthetic","test","https://example.invalid"),fake_screen)
    recovered=screened_queue("PENDING","screening-qa-error")[0]
    assert recovered["ai_analysis_complete"] and recovered["screening_assessment"]["summary"]
    manual_error=client.post(error_url,headers=reviewer_auth,json={"category":"OTHER","category_label":"Election Reference Materials","reason":"Inspected original and verified institutional relevance."})
    assert manual_error.status_code==200,manual_error.text
    assert screened_queue("PENDING","screening-qa-error")==[]
    assert screened_queue("RELEVANT","screening-qa-error")[0]["category_label"]=="Election Reference Materials"
    # Dev3: a legacy expired screening job has usable extracted evidence immediately.
    stuck=new_upload("screening-qa-stuck.csv",b"topic,content\nlegal,Legal & Regulations. Peraturan Bawaslu Nomor 7 governs electoral oversight.")
    stuck_vid=stuck["version_id"]
    preview=screened_queue("PENDING","screening-qa-stuck")[0]
    assert preview["document_type"]=="LEGAL" and preview["ai_assessment_available"]
    assert preview["screening_assessment"]["assessment_source"]=="LOCAL_EXCERPTS" and not preview["ai_analysis_complete"]
    assert "Peraturan Bawaslu Nomor 7" in preview["screening_assessment"]["summary"]
    assert not preview["can_approve"]
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET status='RUNNING',attempts=3,claim_token='expired-legacy',lease_until=now()-interval '1 minute',assessment='{}'::jsonb WHERE version_id=:vid"),{"vid":stuck_vid})
    legacy=screened_queue("PENDING","screening-qa-stuck")[0]
    assert legacy["screening_assessment"]["assessment_source"]=="LOCAL_EXCERPTS" and legacy["document_type"]=="LEGAL"
    owner_preview=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-stuck"}).json()["documents"][0]
    assert owner_preview["document_type"]=="LEGAL" and owner_preview["assessment_source"]=="LOCAL_EXCERPTS"
    for attempt in range(1,4):
        with eng.begin() as conn:
            conn.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=now()-interval '1 minute' WHERE version_id=:vid"),{"vid":stuck_vid})
        assert screening._run(eng,("synthetic","test","https://example.invalid"),lambda *args:None)
        with eng.begin() as conn:
            retry=conn.execute(text("SELECT status,attempts,assessment FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":stuck_vid}).mappings().one()
        assert retry["attempts"]==attempt and retry["assessment"]["screening_retry_version"]==screening.SCREENING_RETRY_VERSION
        assert retry["status"]==("ERROR" if attempt==3 else "QUEUED")
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET updated_at=now()-interval '20 minutes',next_attempt_at=now()-interval '1 minute' WHERE version_id=:vid"),{"vid":stuck_vid})
    screening._run(eng,("synthetic","test","https://example.invalid"),lambda *args:None)
    terminal=screened_queue("PENDING","screening-qa-stuck")[0]
    assert terminal["screening_status"]=="ERROR" and terminal["screening_assessment"]["category"]=="LEGAL"
    assert terminal["manual_review_required"] and terminal["can_approve"] and not terminal["ai_analysis_complete"]
    stuck_url=base+"/reviewer/documents/"+stuck_vid+"/approve"
    assert client.post(stuck_url,headers=reviewer_auth,json={"category":"LEGAL","reason":"Verified the uploaded original regulation."}).status_code==409
    result=client.post(stuck_url,headers=reviewer_auth,json={"category":"LEGAL","original_verified":True,"reason":"Verified the uploaded original regulation."})
    assert result.status_code==200,result.text
    assert screened_queue("RELEVANT","screening-qa-stuck")[0]["document_type"]=="LEGAL"
    manual_doc=new_upload("screening-qa-manual.csv",b"topic,content\nmanual,BAWASLU electoral oversight procedures verified by a human reviewer.")
    manual_vid=manual_doc["version_id"]
    manual_url=base+"/reviewer/documents/"+manual_vid+"/approve"
    assert len(screened_queue("PENDING","screening-qa-manual"))==1
    assert not screened_queue("PENDING","screening-qa-manual")[0]["can_approve"]
    assert client.post(manual_url,headers=reviewer_auth,json={"category":"SOP","manual_override":True,"reason":"Inspected original and confirmed relevance."}).status_code==409
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET status='RUNNING',claim_token='stale-test-claim',lease_until=now()+interval '10 minutes' WHERE version_id=:vid"),{"vid":manual_vid})
    running_manual=screened_queue("PENDING","screening-qa-manual")[0]
    assert running_manual["screening_status"]=="RUNNING" and not running_manual["can_approve"]
    assert not running_manual["ai_analysis_complete"]
    assert client.post(manual_url,headers=reviewer_auth,json={"category":"SOP","manual_override":True,"reason":"Inspected original and confirmed relevance."}).status_code==409
    reject_screen=client.post(base+"/reviewer/documents/"+uncertain["version_id"]+"/reject",headers=reviewer_auth,json={"reason":"Synthetic screening rejection"})
    assert reject_screen.status_code==200,reject_screen.text
    assert screened_queue("ALL","screening-qa-uncertain")==[]
    assert screened_queue("REJECTED","screening-qa-uncertain")[0]["review_status"]=="REJECTED"
    assert client.get(base+"/documents",headers=auth("west"),params={"q":"screening-qa-uncertain"}).json()["documents"]==[]
    dup=client.post(base+"/upload",headers=auth("west"),files={"file":("renamed.csv",b"topic,content\nregulation,BAWASLU supervisors verify electoral campaign compliance under their assigned oversight authority.","text/csv")})
    assert dup.status_code==409,dup.text

    # Dev3 regression: an existing mixed PDF with a missing image-only page
    # must appear in Pending Review immediately, then recover in the worker
    # without reupload/reviewer intervention. No approval or sharing bypass.
    from app.dania.knowledge import visual
    from PIL import Image,ImageDraw,ImageFont
    from reportlab.lib.utils import ImageReader
    image=Image.new("RGB",(1400,500),"white")
    draw=ImageDraw.Draw(image);font=ImageFont.truetype("DejaVuSans.ttf",48)
    draw.text((45,70),"BAWASLU synthetic report reference SIM-BWS-047",fill="black",font=font)
    draw.text((45,210),"Deadline 20 November 2026",fill="black",font=font)
    b=io.BytesIO();c=canvas.Canvas(b)
    c.drawString(50,700,"Synthetic BAWASLU election monitoring report");c.showPage()
    c.drawImage(ImageReader(image),25,450,width=540,height=193);c.showPage();c.save()
    raw=b.getvalue()
    with monkeypatch.context() as patch:
        patch.setattr(visual,"ocr_page",lambda *a:"")
        patch.setattr(ingestion,"recovery_tools_ready",lambda:False)
        upload_response=client.post(base+"/upload",headers=auth("west"),files={"file":("screening-multimodal-recovery.pdf",raw,"application/pdf")})
    assert upload_response.status_code==201,upload_response.text
    lost=upload_response.json();lost_vid=lost["version_id"]
    assert lost["readable_pages"]==1 and lost["pages"]==2
    pending=screened_queue("PENDING","screening-multimodal-recovery")[0]
    assert pending["version_id"]==lost_vid and pending["screening_status"]=="QUEUED"
    assert not pending["can_approve"] and not pending["ai_analysis_complete"]
    assert not screened_queue("RELEVANT","screening-multimodal-recovery")
    assert client.post(base+"/reviewer/documents/"+lost_vid+"/approve",headers=reviewer_auth).status_code==422
    with eng.begin() as conn:
        originals=conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid"),{"vid":lost_vid}).all()
        conn.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=now()+interval '1 day'"))
        conn.execute(text("UPDATE public.dania_knowledge_screening SET status='INCOMPLETE',attempts=3,next_attempt_at=now()+interval '1 day' WHERE version_id=:vid"),{"vid":lost_vid})
    assert screened_queue("PENDING","screening-multimodal-recovery")[0]["screening_status"]=="INCOMPLETE"
    assert screened_queue("PENDING","screening-multimodal-recovery")[0]["manual_review_required"]
    # First retry genuinely fails OCR. Available text must nevertheless produce a
    # grounded preliminary category and summary, not a fabricated final decision.
    def preliminary_screen(system,payload,schema,name,credentials):
        evidence=payload["passages"][0]
        return {"outcome":"RELEVANT","category":"REPORT","confidence":"HIGH","summary":"Synthetic BAWASLU monitoring report","reason":"Election monitoring report","indicators":["Monitoring report"],"evidence":[{"id":evidence["id"],"quote":evidence["text"][:100]}]}
    with monkeypatch.context() as patch:
        patch.setattr(ingestion,"recovery_tools_ready",lambda:True)
        patch.setattr(ingestion,"_recover_page",lambda *a:("",""))
        assert screening._run(eng,("synthetic","test","https://example.invalid"),preliminary_screen)
    preliminary=screened_queue("PENDING","screening-multimodal-recovery")[0]
    assert preliminary["screening_status"]=="INCOMPLETE" and preliminary["ai_assessment_available"]
    assert preliminary["manual_review_required"] and preliminary["can_approve"]
    assert not preliminary["ai_analysis_complete"] and preliminary["document_type"]=="REPORT"
    assert preliminary["screening_assessment"]["page_coverage"]=={"readable":1,"total":2}
    assert preliminary["screening_assessment"]["summary"]=="Synthetic BAWASLU monitoring report"
    assert client.post(base+"/reviewer/documents/"+lost_vid+"/approve",headers=reviewer_auth,json={"category":"REPORT","reason":"Synthetic verified original."}).status_code==422
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=now()-interval '1 minute' WHERE version_id=:vid"),{"vid":lost_vid})
    # Dedicated PostgreSQL CI installs the actual local recovery tools.
    # Model transport is always offline and checks the recovered content.
    monkeypatch.setattr(visual,"observations",lambda *a,**k:([],False))
    def report_screen(system,payload,schema,name,credentials):
        passages=payload["passages"]
        evidence=next(p for p in passages if "SIM-BWS-047" in p["text"])
        return {"outcome":"RELEVANT","category":"REPORT","confidence":"HIGH","summary":"Synthetic BAWASLU monitoring report","reason":"Synthetic electoral monitoring report","document_nature":"SIMULATION","indicators":[],"evidence":[{"id":evidence["id"],"quote":evidence["text"][:100]}]}
    if not ingestion.recovery_tools_ready():
        monkeypatch.setattr(ingestion,"recovery_tools_ready",lambda:True)
        monkeypatch.setattr(ingestion,"_recover_page",lambda *a:("BAWASLU synthetic report reference SIM-BWS-047 Deadline 20 November 2026","OCR text - verify original"))
    assert screening._run(eng,("synthetic","test","https://example.invalid"),report_screen)
    ready_report=screened_queue("RELEVANT","screening-multimodal-recovery")[0]
    assert ready_report["screening_status"]=="RELEVANT" and ready_report["ai_analysis_complete"]
    assert ready_report["document_type"]=="REPORT" and ready_report["readable_pages"]==2
    assert ready_report["can_approve"]
    assert ready_report["screening_assessment"]["automatic_pdf_recovery"]["ocr_pages"]==[2]
    with eng.begin() as conn:
        current=conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid AND page=1"),{"vid":lost_vid}).all()
        assert current==originals
        assert conn.execute(text("SELECT review_status,ai_processing_allowed FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":lost_vid}).one()==("PENDING_REVIEW",False)
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_chunks WHERE version_id=:vid AND page=2"),{"vid":lost_vid}).scalar()>0
    owner_doc=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-multimodal-recovery"}).json()["documents"][0]
    assert owner_doc["version_id"]==lost_vid and owner_doc["document_type"]=="REPORT" and owner_doc["ai_analysis_complete"]
    assert client.get(base+"/documents",headers=auth("east"),params={"q":"screening-multimodal-recovery"}).json()["documents"]==[]
    assert client.get(base+"/versions/"+lost_vid+"/download",headers=auth("west")).content==raw
    assert client.post(base+"/reviewer/documents/"+lost_vid+"/approve",headers=reviewer_auth).status_code==200
    assert not screened_queue("PENDING","screening-multimodal-recovery")
    assert screened_queue("RELEVANT","screening-multimodal-recovery")[0]["document_type"]=="REPORT"

    # A different partial PDF can be approved only with a verified original,
    # a deliberately selected category and a justification. Its indexed evidence
    # is available to the owner, but not automatically shared.
    partial=io.BytesIO();doc=canvas.Canvas(partial)
    doc.drawString(50,700,"Another synthetic BAWASLU activity report for human validation.");doc.showPage()
    doc.drawImage(ImageReader(image),25,450,width=540,height=193);doc.showPage();doc.save()
    partial_raw=partial.getvalue()
    with monkeypatch.context() as patch:
        patch.setattr(visual,"ocr_page",lambda *a:"")
        patch.setattr(ingestion,"recovery_tools_ready",lambda:True)
        patch.setattr(ingestion,"_recover_page",lambda *a:("",""))
        response=client.post(base+"/upload",headers=auth("west"),files={"file":("screening-manual-partial.pdf",partial_raw,"application/pdf")})
        assert response.status_code==201,response.text
        pv=response.json()["version_id"]
        assert screening._run(eng,("synthetic","test","https://example.invalid"),preliminary_screen)
    pdoc=screened_queue("PENDING","screening-manual-partial")[0]
    assert pdoc["manual_review_required"] and pdoc["ai_assessment_available"]
    purl=base+"/reviewer/documents/"+pv
    assert client.post(purl+"/approve",headers=reviewer_auth,json={"category":"REPORT","reason":"Reviewer inspected original pages."}).status_code==422
    assert client.get(purl+"/download",headers=reviewer_auth).content==partial_raw
    pa=client.post(purl+"/approve",headers=reviewer_auth,json={"category":"SOP","original_verified":True,"reason":"Reviewer verified all original pages and corrected category."})
    assert pa.status_code==200,pa.text
    owner_partial=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-manual-partial"}).json()["documents"][0]
    assert owner_partial["document_type"]=="SOP" and owner_partial["review_status"]=="APPROVED" and owner_partial["can_ask_dania"]
    assert not owner_partial["ai_analysis_complete"] and owner_partial["readable_pages"]==1
    assert downloadable("east",pv)==404

    # Post-approval OCR must resume even after historical attempts were exhausted.
    # Preserve the human decision, category, original bytes and existing passage IDs.
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.dania_knowledge_screening SET attempts=3,next_attempt_at=now()+interval '1 day' WHERE version_id=:vid"),{"vid":pv})
        before=conn.execute(text("SELECT review_status,reviewed_by,reviewed_at,ai_processing_allowed,content_sha256 FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":pv}).one()
        human=conn.execute(text("SELECT human_decision FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":pv}).scalar()
        first_passages=conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid AND page=1"),{"vid":pv}).all()
    assert screening._run(eng,("synthetic","test","https://example.invalid"),report_screen)
    recovered=screened_queue("RELEVANT","screening-manual-partial")[0]
    assert recovered["processing_status"]=="PROCESSED" and recovered["approval_status"]=="APPROVED"
    assert recovered["readable_pages"]==recovered["pages"]==2 and recovered["ai_analysis_complete"]
    assert recovered["document_type"]=="SOP" # human category, not model's REPORT
    assert recovered["screening_assessment"]["automatic_pdf_recovery"]["ocr_pages"]==[2]
    with eng.connect() as conn:
        assert conn.execute(text("SELECT review_status,reviewed_by,reviewed_at,ai_processing_allowed,content_sha256 FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":pv}).one()==before
        assert conn.execute(text("SELECT human_decision FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":pv}).scalar()==human
        assert conn.execute(text("SELECT id,text_content FROM public.dania_knowledge_chunks WHERE version_id=:vid AND page=1"),{"vid":pv}).all()==first_passages
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_chunks WHERE version_id=:vid AND page=2 AND text_content LIKE '%SIM-BWS-047%'"),{"vid":pv}).scalar()>0
    assert downloadable("east",pv)==404 and client.get(purl+"/download",headers=reviewer_auth).content==partial_raw

    # Valid scan-only originals are retained as real versions even when OCR produces
    # zero text. No AI category is invented; authorized manual decision is audited.
    zero=io.BytesIO();scan=canvas.Canvas(zero)
    scan.drawImage(ImageReader(image),25,450,width=540,height=193);scan.showPage();scan.save()
    original_zero=zero.getvalue()
    with monkeypatch.context() as patch:
        patch.setattr(visual,"ocr_page",lambda *a:"")
        patch.setattr(ingestion,"recovery_tools_ready",lambda:True)
        patch.setattr(ingestion,"_recover_page",lambda *a:("",""))
        upload_zero=client.post(base+"/upload",headers=auth("west"),files={"file":("screening-scan-only.pdf",original_zero,"application/pdf")})
        assert upload_zero.status_code==201,upload_zero.text
        zv=upload_zero.json()["version_id"]
        assert upload_zero.json()["readable_pages"]==upload_zero.json()["indexed_chunks"]==0
        assert screening._run(eng,("synthetic","test","https://example.invalid"),lambda *a:pytest.fail("No text must not be sent to the model"))
    zero_doc=screened_queue("PENDING","screening-scan-only")[0]
    assert zero_doc["can_approve"] and zero_doc["manual_review_required"] and not zero_doc["ai_assessment_available"]
    zurl=base+"/reviewer/documents/"+zv
    assert client.get(zurl+"/download",headers=reviewer_auth).content==original_zero
    assert client.get(zurl+"/preview",headers=reviewer_auth).json()["passages"]==[]
    assert client.post(zurl+"/approve",headers=reviewer_auth,json={"category":"REPORT","reason":"Original inspected and category verified."}).status_code==422
    assert client.post(zurl+"/approve",headers=reviewer_auth,json={"category":"REPORT","original_verified":True,"reason":"short"}).status_code==422
    za=client.post(zurl+"/approve",headers=reviewer_auth,json={"category":"REPORT","original_verified":True,"reason":"Original inspected and category verified."})
    assert za.status_code==200,za.text
    assert za.json()["review_status"]=="APPROVED" and not za.json()["ai_processing_allowed"]
    assert screened_queue("RELEVANT","screening-scan-only")[0]["document_type"]=="REPORT"
    assert downloadable("east",zv)==404
    grant=client.post(zurl+"/assignments",headers=reviewer_auth,json={"audience_kind":"USER","recipient_user_id":recipient,"reason":"Verified original-only distribution"})
    assert grant.status_code==201,grant.text
    assert downloadable("east",zv)==200 and visible_to("east",zv)
    assert ask("east","Summarize the original",version_ids=[zv]).status_code==403
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_audit_events WHERE version_id=:vid AND action='MANUAL_ORIGINAL_VERIFIED'"),{"vid":zv}).scalar()==1
    revoke(grant.json()["id"])
    assert downloadable("east",zv)==404
    # Recover original-only approvals locally without external AI consent or
    # changing their approval/distribution state.
    assert screening._run(eng,("synthetic","test","https://example.invalid"),lambda *a:pytest.fail("Original-only approval must not send text to a model"))
    recovered_zero=screened_queue("RELEVANT","screening-scan-only")[0]
    assert recovered_zero["readable_pages"]==recovered_zero["pages"]==1
    with eng.connect() as conn:
        assert conn.execute(text("SELECT review_status,ai_processing_allowed FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":zv}).one()==("APPROVED",False)
    assert downloadable("east",zv)==404
    assert recovered_zero["screening_assessment"]["assessment_source"]=="LOCAL_EXCERPTS"
    assert not recovered_zero["ai_analysis_complete"]

    # Dev3 rollout covers every existing review-visible version, even if its
    # screening row never existed. The same immediate preview applies to uploads.
    historical=new_upload("screening-all-versions-legacy.csv",b"topic,content\nreference,Legal & Regulations. Peraturan Bawaslu Nomor 42 governs election oversight.")
    hv=historical["version_id"]
    with eng.begin() as conn:
        conn.execute(text("DELETE FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":hv})
        conn.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=now()+interval '1 day'"))
    missing=screened_queue("PENDING","screening-all-versions-legacy")[0]
    assert missing["screening_status"]=="QUEUED" and missing["document_type"]=="LEGAL"
    assert missing["screening_assessment"]["assessment_source"]=="LOCAL_EXCERPTS"
    assert missing["ai_assessment_available"] and not missing["can_approve"] and not missing["ai_analysis_complete"]
    owner_missing=client.get(base+"/documents",headers=auth("west"),params={"q":"screening-all-versions-legacy"}).json()["documents"][0]
    assert owner_missing["document_type"]=="LEGAL" and owner_missing["document_summary"]
    assert not client.get(base+"/documents",headers=auth("east"),params={"q":"screening-all-versions-legacy"}).json()["documents"]
    assert screening._run(eng,("synthetic","test","https://example.invalid"),fake_screen)
    recovered=screened_queue("PENDING","screening-all-versions-legacy")[0]
    assert recovered["ai_analysis_complete"] and recovered["screening_assessment"]["assessment_source"]=="AI"
    hurl=base+"/reviewer/documents/"+hv+"/approve"
    approval=client.post(hurl,headers=reviewer_auth,json={"category":"SOP","reason":"Verified the original and confirmed its operational procedure category."})
    assert approval.status_code==200,approval.text
    # Simulate a human-reviewed document predating the screening migration.
    # Summary backfill may not rewrite its final category, approval, or consent.
    with eng.begin() as conn:
        before=conn.execute(text("SELECT d.document_type,v.review_status,v.reviewed_by,v.ai_processing_allowed,v.reviewed_at FROM public.dania_knowledge_versions v JOIN public.dania_knowledge_documents d ON d.id=v.document_id WHERE v.id=:vid"),{"vid":hv}).one()
        assert before[0]=="SOP" and before[1]=="APPROVED" and before[3] is True
        audit_count=conn.execute(text("SELECT count(*) FROM public.dania_knowledge_audit_events WHERE version_id=:vid"),{"vid":hv}).scalar()
        conn.execute(text("DELETE FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":hv})
    history=screened_queue("RELEVANT","screening-all-versions-legacy")[0]
    assert history["approval_status"]=="APPROVED" and history["document_type"]=="SOP"
    assert history["screening_assessment"]["category"]=="LEGAL" and history["ai_assessment_available"] and not history["can_approve"]
    with Session(bind=eng) as session:
        screening.backfill_missing(session,approved=True)
        session.execute(text("UPDATE public.dania_knowledge_screening SET next_attempt_at=CASE WHEN version_id=:vid THEN now()-interval '1 minute' ELSE now()+interval '1 day' END"),{"vid":hv})
        session.commit()
    assert screening._run(eng,("synthetic","test","https://example.invalid"),fake_screen)
    history=screened_queue("RELEVANT","screening-all-versions-legacy")[0]
    assert history["ai_analysis_complete"] and history["document_type"]=="SOP" and history["screening_assessment"]["category"]=="GUIDANCE"
    with eng.begin() as conn:
        assert conn.execute(text("SELECT d.document_type,v.review_status,v.reviewed_by,v.ai_processing_allowed,v.reviewed_at FROM public.dania_knowledge_versions v JOIN public.dania_knowledge_documents d ON d.id=v.document_id WHERE v.id=:vid"),{"vid":hv}).one()==before
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_audit_events WHERE version_id=:vid"),{"vid":hv}).scalar()==audit_count
        conn.execute(text("DELETE FROM public.dania_knowledge_screening WHERE version_id=:vid"),{"vid":uncertain["version_id"]})
    archived=screened_queue("REJECTED","screening-qa-uncertain")[0]
    assert archived["screening_assessment"]["assessment_source"]=="LOCAL_EXCERPTS" and not archived["can_approve"]
    with Session(bind=eng) as session:
        screening.backfill_missing(session)
        screening.backfill_missing(session,approved=True)
        assert not session.execute(text("SELECT EXISTS(SELECT 1 FROM public.dania_knowledge_screening WHERE version_id=:vid)"),{"vid":uncertain["version_id"]}).scalar()
        assert session.execute(text("SELECT review_status FROM public.dania_knowledge_versions WHERE id=:vid"),{"vid":uncertain["version_id"]}).scalar()=="REJECTED"
        session.commit()
    # Dev3 deletion acceptance: exercise actual PostgreSQL constraints with
    # existing synthetic owner documents, not a live institutional database.
    migration=Path(__file__).resolve().parents[2]/"database/dania_migrations/202612170001_dania_document_deletion.sql"
    with eng.connect() as conn:
        conn.connection.driver_connection.execute(migration.read_text(),prepare=False)
        conn.commit()
    monkeypatch.setattr(storage,"store_for",lambda db:store)
    monkeypatch.setattr(store,"remove",lambda paths:[store.objects.pop(path,None) for path in paths],raising=False)
    managed=client.get(base+"/documents/manageable",headers=auth("west"))
    assert managed.status_code==200,managed.text
    west_ids=[d["id"] for d in managed.json()["documents"]]
    assert len(west_ids)>=3
    selected=west_ids[:3]
    # Confirmation, authentication and mixed-owner selections are fail closed.
    assert client.post(base+"/documents/delete",headers=auth("west"),json={"document_ids":[selected[0]],"confirm":False}).status_code==422
    assert client.post(base+"/documents/delete",headers=auth("east"),json={"document_ids":[selected[0]],"confirm":True}).status_code==403
    assert client.post(base+"/documents/delete",json={"document_ids":[selected[0]],"confirm":True}).status_code==401
    with eng.connect() as conn:
        vids=conn.execute(text("SELECT id FROM public.dania_knowledge_versions WHERE document_id=ANY(CAST(:ids AS varchar[]))"),{"ids":selected}).scalars().all()
        before_count=conn.execute(text("SELECT count(*) FROM public.dania_knowledge_documents")).scalar()
    first=client.post(base+"/documents/delete",headers=auth("west"),json={"document_ids":selected[:1],"confirm":True})
    assert first.status_code==200,first.text
    assert first.json()["deleted_count"]==1
    rest=client.post(base+"/documents/delete",headers=auth("west"),json={"document_ids":selected[1:],"confirm":True})
    assert rest.status_code==200,rest.text
    assert rest.json()["deleted_count"]==2
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_documents")).scalar()==before_count-3
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_versions WHERE id=ANY(CAST(:ids AS varchar[]))"),{"ids":vids}).scalar()==0
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_chunks WHERE version_id=ANY(CAST(:ids AS varchar[]))"),{"ids":vids}).scalar()==0
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_deletion_events WHERE document_id=ANY(CAST(:ids AS varchar[])) AND storage_cleaned_at IS NOT NULL"),{"ids":selected}).scalar()==3
    for vid in vids:
        assert client.get(base+"/versions/"+vid+"/download",headers=auth("west")).status_code==404
    events=client.get(base+"/documents/deletion-history",headers=auth("west")).json()["events"]
    assert set(selected).issubset({d["document_id"] for d in events})
    assert not set(selected).intersection({d["id"] for d in client.get(base+"/documents/manageable",headers=auth("west")).json()["documents"]})


def test_screening_retains_provisional_summary_if_verifier_fails():
    from app.dania.knowledge import screening
    content="Synthetic institutional electoral supervision procedure."
    chunks=[{"page":1,"locator_kind":"PDF_PAGE","section_label":"","text_content":content}]
    def call(system,payload,schema,name,credentials):
        if "Independent verifier:" in system:return None
        return {"outcome":"RELEVANT","category":"SOP","confidence":"HIGH","summary":"Synthetic procedure summary","reason":"Synthetic institutional connection","document_nature":"TRAINING","indicators":[],"evidence":[{"id":"P1","quote":content}]}
    published=[]
    status,assessment=screening.assess(chunks,call,("synthetic","test","https://example.invalid"),on_preview=published.append)
    assert published[0]["summary"]=="Synthetic procedure summary" and published[0]["evidence"][0]["quote"]==content
    assert status=="UNCERTAIN" and assessment["summary_provisional"] is True
    assert assessment["summary"]=="Synthetic procedure summary"
    assert assessment["verification"] is None and assessment["evidence"][0]["quote"]==content
    with pytest.raises(ValueError,match="Both independent screening passes failed"):
        screening.assess(chunks,lambda *args:None,("synthetic","test","https://example.invalid"))

def test_screening_local_preview_is_grounded_and_never_a_completed_ai_result():
    from app.dania.knowledge import screening
    passage="Legal & Regulations. Peraturan Bawaslu Nomor 7 governs electoral oversight."
    def chunk(value,section=""):
        return {"page":4,"locator_kind":"PDF_PAGE","section_label":section,"text_content":value}
    preview=screening.local_preview([chunk(passage)],1,3)
    assert preview["category"]=="LEGAL" and preview["assessment_source"]=="LOCAL_EXCERPTS"
    assert preview["evidence"][0]["quote"] in passage and preview["evidence"][0]["locator"]=="Page 4"
    assert preview["partial_extraction"] and screening.available(preview) and not screening.complete("UNCERTAIN",preview)
    assert screening.local_preview([chunk("Unclassified institutional reference material.")])["category"]=="OTHER"
    assert not screening.local_preview([])
    assert not screening.local_preview([chunk("Legal and regulations.", "AI visual observation")])

def test_private_local_embeddings_are_deterministic_and_nonzero():
    v=private_processing.embedding("verification period 37 hours")
    assert len(v)==128 and any(v) and v==private_processing.embedding("verification period 37 hours")
    assert v!=private_processing.embedding("different agricultural subject")

class FakeStorage:
    def __init__(self):self.objects={};self.fail=False
    def put(self,path,raw,fmt):
        if self.fail:raise HTTPException(503,"Synthetic storage failure")
        assert path not in self.objects
        self.objects[path]=raw
    def get(self,path,size,digest):
        raw=self.objects[path]
        assert len(raw)==size and hashlib.sha256(raw).hexdigest()==digest
        return raw

def sample_files():
    b=io.BytesIO();doc=Document();doc.add_heading("Guidance",level=1);doc.add_paragraph("referencekey officer guidance");doc.save(b)
    yield "guidance.docx",b.getvalue()
    b=io.BytesIO();book=Workbook();book.active.title="Violations";book.active.append(["Type","referencekey"]);book.active.append(["Value","=1+2"]);book.save(b);book.close()
    yield "classification.xlsx",b.getvalue()
    yield "jurisdiction.csv",b"Region,referencekey\nWest,Guidance\n"

@pytest.mark.parametrize("name,raw",list(sample_files()))
def test_multiformat_source_coordinates(name,raw):
    out=ingestion.extract_document(name,raw)
    fmt=name.split(".")[-1].upper()
    assert out["file_format"]==fmt and out["chunks"]
    assert any("referencekey" in c["text_content"] for c in out["chunks"])
    kinds={"DOCX":"WORD_SECTION","XLSX":"SHEET_RANGE","CSV":"CSV_ROW"}
    assert all(c["locator_kind"]==kinds[fmt] and c["section_label"] for c in out["chunks"])
    if fmt=="DOCX":assert any("Guidance | Body paragraph 2" in c["section_label"] for c in out["chunks"])
    if fmt=="XLSX":
        assert out["chunks"][0]["section_label"]=="Violations!A1:B1"
        assert any("[formula, not evaluated]" in c["text_content"] for c in out["chunks"])
    if fmt=="CSV":assert out["chunks"][1]["section_label"]=="CSV record 2, columns 1–2"

def test_reject_unsafe_or_nontext_formats():
    for name,raw in [("bad.docx",b"fake"),("bad.xlsx",b"fake"),("bad.csv",b"\x00"),("macro.xlsm",b"fake")]:
        with pytest.raises(HTTPException) as err:ingestion.extract_document(name,raw)
        assert err.value.status_code==422

def test_storage_private_bucket_integrity_and_no_overwrite():
    payload=b"synthetic,reference";objects={};calls=[]
    path="versions/"+("a"*36)+"/"+("b"*36)+".csv"
    def handle(req):
        calls.append((req.method,req.url.path))
        assert req.headers["authorization"]=="Bearer synthetic"
        if "/bucket/" in req.url.path:return httpx.Response(200,json={"public":False})
        if req.method=="POST":
            assert req.headers["x-upsert"]=="false"
            objects[path]=req.content
            return httpx.Response(200,json={"Key":path})
        assert "/object/authenticated/" in req.url.path
        return httpx.Response(200,content=objects[path])
    store=storage.Storage("https://example.invalid","synthetic",httpx.MockTransport(handle))
    store.put(path,payload,"CSV")
    assert store.get(path,len(payload),hashlib.sha256(payload).hexdigest())==payload
    objects[path]=b"corrupted,reference"
    with pytest.raises(HTTPException,match="integrity"):store.get(path,len(payload),hashlib.sha256(payload).hexdigest())
    public=storage.Storage("https://example.invalid","synthetic",httpx.MockTransport(lambda req:httpx.Response(200,json={"public":True})))
    with pytest.raises(HTTPException,match="private"):public.put(path,payload,"CSV")

def test_storage_project_binding():
    ref="a"*20
    assert storage.project_ref(make_url("postgresql://postgres:x@db."+ref+".supabase.co/postgres"))==ref
    assert storage.project_ref(make_url("postgresql://postgres."+ref+":x@aws-0-region.pooler.supabase.com/postgres"))==ref
    with pytest.raises(HTTPException):storage.project_ref(make_url("postgresql://postgres:x@localhost/postgres"))

def test_sparse_xlsx_rejected_before_indexing():
    b=io.BytesIO();book=Workbook();book.active["A5001"]="out of range";book.save(b);book.close()
    with pytest.raises(HTTPException) as err:ingestion.extract_document("sparse.xlsx",b.getvalue())
    assert err.value.status_code==422

def test_auto_source_routing_and_explicit_combinations():
    assert orchestrator.select_sources("What is climate change?","AUTO",[])==("WEB",)
    assert orchestrator.select_sources("What is social listening?","AUTO",[])==("WEB",)
    assert orchestrator.select_sources("Explain Perbawaslu 1","AUTO",[])==("WEB",)
    assert orchestrator.select_sources("Summarize approved documents","AUTO",[])==("DOCUMENTS",)
    assert orchestrator.select_sources("Ringkas semua dokumen yang disetujui","AUTO",[])==("DOCUMENTS",)
    assert not governance.is_library_overview("Summarize approved documents about an unknown topic")
    assert orchestrator.select_sources("What is in Action Desk?","AUTO",[])==("INTERNAL",)
    assert orchestrator.select_sources("Compare approved documents and Action Desk with public web","AUTO",[])==("WEB","DOCUMENTS","INTERNAL")
    assert orchestrator.select_sources("question","WEB_DOCUMENTS",[])==("WEB","DOCUMENTS")
    with pytest.raises(HTTPException):orchestrator.select_sources("question","WEB_ONLY",["id"])

def test_citation_quote_group_validation():
    source={"id":"D1","group":"DOCUMENTS","excerpt":"This is the authorized exact evidence."}
    good={"findings":[{"group":"DOCUMENTS","text":"The evidence is authorized.","evidence":[{"id":"D1","quote":"authorized exact evidence"}]}],"limitations":[]}
    assert orchestrator.validate_answer(good,[source])
    wrong=json.loads(json.dumps(good));wrong["findings"][0]["evidence"][0]["quote"]="invented quotation"
    assert orchestrator.validate_answer(wrong,[source]) is None
    wrong=json.loads(json.dumps(good));wrong["findings"][0]["group"]="WEB"
    assert orchestrator.validate_answer(wrong,[source]) is None
    wrong=json.loads(json.dumps(good));wrong["findings"][0]["group"]="COMPARISON"
    assert orchestrator.validate_answer(wrong,[source]) is None

def test_internal_read_only_adapter_all_modules_and_scope(monkeypatch):
    monkeypatch.setenv("DANIA_INTERNAL_MODEL_PROCESSING_ALLOWED","true")
    monkeypatch.setenv("DANIA_INTERNAL_API_ORIGIN","https://bawaslu.example.invalid")
    local={"id":"1","email":"officer@example.invalid","status":"Active","geographic_scope":"Province","province_code":"32","regency_city_code":"","permissions":{"view_intelligence":True}}
    remote={**local,"id":"9"}
    calls=[]
    def handle(req):
        calls.append((req.method,req.url.path,json.loads(req.content) if req.content else {}))
        assert req.headers["authorization"]=="Bearer synthetic-session"
        path=req.url.path;body=calls[-1][2];action=body.get("action")
        if path=="/api/auth/me":return httpx.Response(200,json={"id":"9","email":local["email"]})
        if path=="/api/functions/getMyEffectiveAccess":return httpx.Response(200,json={"access":remote})
        if action=="campaignIntelligenceInbox":return httpx.Response(200,json={"findings":[{"id":11,"platform":"News","text_content":"Candidate A report"}]})
        if action=="watchlistSummary":return httpx.Response(200,json={"items":[{"id":"3","name":"Candidate A","priority":"High","status":"Active"}]})
        if action=="watchlistCapturedFeed":return httpx.Response(200,json={"posts":[{"id":"5","relation":"THIRD_PARTY_MENTION","text":"Candidate A mentioned","match_method":"candidate_text_mention_unverified"}]})
        if action=="list":return httpx.Response(200,json={"items":[{"intelligence_id":"INT-123","review_status":"Validated as Relevant Intelligence","title":"Reviewed item","original_content":"Candidate A documented review","verification_status":"UNVERIFIED"},{"intelligence_id":"INT-456","review_status":"Pending Review","title":"Unreviewed","original_content":"Excluded"}]})
        if path=="/api/functions/commandCenter":return httpx.Response(200,json={"period":{"date_from":"2026-11-26","date_to":"2026-12-02"},"indicators":{"relevant_mentions":7},"scope":{"label":"West"},"coverage":{}})
        if path=="/api/casework/cases":return httpx.Response(200,json={"cases":[{"id":7,"title":"Candidate A case","status":"OPEN","target_department":"QA"}]})
        raise AssertionError("Unexpected endpoint")
    transport=httpx.MockTransport(handle)
    rows,statuses=internal.collect(local,"Candidate A", "synthetic-session",requested=list(internal.MODULES),transport=transport)
    assert set(statuses)==set(internal.MODULES) and all(x["status"]=="AVAILABLE" for x in statuses.values())
    assert set(r["module"] for r in rows)==set(internal.MODULES)
    assert any("THIRD_PARTY_MENTION" in r["title"] for r in rows)
    assert not any(r["record_id"]=="INT-456" for r in rows)
    assert all(method in ("GET","POST") for method,_,_ in calls)
    assert {x[2].get("action") for x in calls}=={None,"campaignIntelligenceInbox","watchlistSummary","watchlistCapturedFeed","list"}
    assert all("synthetic-session" not in json.dumps(x) for x in rows)
    internal.verify(local,"synthetic-session",transport=transport)
    remote["province_code"]="35"
    before=len(calls)
    with pytest.raises(HTTPException) as err:internal.collect(local,"Candidate A","synthetic-session",transport=transport)
    assert err.value.status_code==403 and len(calls)==before+2


def test_public_model_configuration_parity_without_private_fallback(monkeypatch):
    monkeypatch.delenv("OPENAI_DANIA_MODEL",raising=False)
    monkeypatch.setenv("OPENAI_AI5_MODEL","public-existing")
    monkeypatch.setenv("OPENAI_MODEL","private-existing")
    assert orchestrator._credentials(public_only=True)[1]=="public-existing"
    assert orchestrator._credentials()[1]=="private-existing"
    monkeypatch.setenv("OPENAI_DANIA_MODEL","dania-explicit")
    assert orchestrator._credentials(public_only=True)[1]=="dania-explicit"
    assert orchestrator._credentials()[1]=="dania-explicit"


def test_public_evidence_bounded_rescue_and_read_diagnostics(monkeypatch):
    attempts=[]
    failed={"url":"https://example.invalid/blocked","read_status":"INACCESSIBLE","reason":"HTTP 403","excerpt":""}
    monkeypatch.setattr(orchestrator.web,"research",lambda *a:{"status":"NO_READABLE_PAGES","sources":[failed]})
    monkeypatch.setattr(orchestrator.web,"safe_url",lambda url:True)
    def rescue(question,missing,key,model,base,as_of,known):
        attempts.append((question,missing,known))
        return {"sources":[{"url":"https://example.invalid/read","read_status":"READ","excerpt":"actual source text"}]}
    monkeypatch.setattr(orchestrator.web,"fill_answer_gaps",rescue)
    out=orchestrator.public_evidence("Public question","k","m","b","2026-12-03")
    assert out["status"]=="READ_SOURCES_AVAILABLE" and len(out["sources"])==1
    assert len(attempts)==1 and attempts[0][2]=={failed["url"]}
    monkeypatch.setattr(orchestrator.web,"fill_answer_gaps",lambda *a:{"sources":[]})
    out=orchestrator.public_evidence("Public question","k","m","b","2026-12-03")
    assert not out["sources"] and out["status"]=="NO_READABLE_PAGES"
    assert any("HTTP 403 (1)" in x for x in out["warnings"])


def test_synthesis_repair_requires_independent_review_again():
    source={"id":"W1","group":"WEB","excerpt":"A directly supported statement."}
    packet={"question":"Explain","sources":[source]}
    good={"findings":[{"group":"WEB","text":"A directly supported statement.","evidence":[{"id":"W1","quote":"directly supported statement"}]}],"limitations":[]}
    calls=[]
    def model(system,payload,schema,name,credentials):
        calls.append(name)
        if name=="dania_unified_review":return {"supported":calls.count(name)==2,"reason":"fixture"}
        if calls.count(name)==2:assert "repair_instruction" in payload
        return good
    result,failure,repaired=orchestrator.synthesize(packet,[source],model,("k","m","b"))
    assert result and not failure and repaired
    assert calls==["dania_unified_answer","dania_unified_review"]*2
    def reject(system,payload,schema,name,credentials):
        return good if name=="dania_unified_answer" else {"supported":False,"reason":"fixture"}
    result,failure,repaired=orchestrator.synthesize(packet,[source],reject,("k","m","b"))
    assert result is None and failure=="independent support review" and not repaired
    result,failure,repaired=orchestrator.synthesize(packet,[source],lambda *a:None,("k","m","b"))
    assert result is None and failure=="answer model availability"


def test_public_evidence_refines_incomplete_dimensions(monkeypatch):
    calls=[]
    readable={"url":"https://example.invalid/initial","read_status":"READ","excerpt":"Initial public evidence"}
    monkeypatch.setattr(orchestrator.web,"research",lambda *a:{"status":"READ_SOURCES_AVAILABLE","sources":[readable],"coverage":[{"name":"definition","status":"MISSING"},{"name":"effects","status":"COVERED"}]})
    monkeypatch.setattr(orchestrator.web,"safe_url",lambda url:True)
    def rescue(question,missing,key,model,base,as_of,known):
        calls.append((question,missing,known))
        return {"sources":[{"url":"https://example.invalid/followup","read_status":"READ","excerpt":"Additional public definition"}]}
    monkeypatch.setattr(orchestrator.web,"fill_answer_gaps",rescue)
    out=orchestrator.public_evidence("Public question","k","m","b","2026-12-03")
    assert calls==[("Public question",["definition"],{readable["url"]})]
    assert out["sources"][0]["url"]=="https://example.invalid/followup"
    assert len(out["sources"])==2 and out["status"]=="READ_SOURCES_AVAILABLE"


def test_public_passage_recovery_keeps_only_independently_supported_findings():
    source={"id":"W1","group":"WEB","title":"Fixture","excerpt":"Human influence has warmed the atmosphere. This is the exact public passage."}
    packet={"question":"Explain warming in English","sources":[source]}
    calls=[]
    def model(system,payload,schema,name,credentials):
        calls.append(name)
        if name=="dania_public_passage_answer":
            pid=payload["passages"][0]["id"]
            return {"findings":[{"text":"Human influence has warmed the atmosphere.","passage_ids":[pid]},
                {"text":"Unsupported conclusion.","passage_ids":[pid]},
                {"text":"Invented reference.","passage_ids":["W999-P1"]}]}
        assert name=="dania_public_passage_review"
        assert [c["id"] for c in payload["candidates"]]==["F1","F2"]
        return {"reviews":[{"id":"F1","supported":True},{"id":"F2","supported":False}],"complete":False}
    out,complete=orchestrator.public_passage_recovery(packet,[source],model,("k","m","b"))
    assert out and not complete and len(out["findings"])==1
    assert out["findings"][0]["evidence"][0]["quote"]==source["excerpt"]
    assert calls==["dania_public_passage_answer","dania_public_passage_review"]


def test_public_passage_recovery_fails_closed_for_missing_review_and_private_sources():
    source={"id":"W1","group":"WEB","excerpt":"An exact public statement for the question."}
    packet={"question":"Explain","sources":[source]}
    def model(system,payload,schema,name,credentials):
        if name=="dania_public_passage_answer":
            return {"findings":[{"text":"A statement.","passage_ids":[payload["passages"][0]["id"]]}]}
        return {"reviews":[],"complete":True}
    assert orchestrator.public_passage_recovery(packet,[source],model,("k","m","b"))==(None,False)
    assert orchestrator.public_passage_recovery(packet,[{**source,"group":"DOCUMENTS"}],model,("k","m","b"))==(None,False)


def test_public_passage_recovery_complete_only_after_independent_coverage_review():
    source={"id":"W1","group":"WEB","excerpt":"Human influence has warmed the atmosphere."}
    packet={"question":"What warmed the atmosphere?","sources":[source]}
    def model(system,payload,schema,name,credentials):
        if name=="dania_public_passage_answer":
            return {"findings":[{"text":source["excerpt"],"passage_ids":[payload["passages"][0]["id"]]}]}
        return {"reviews":[{"id":"F1","supported":True}],"complete":True}
    out,complete=orchestrator.public_passage_recovery(packet,[source],model,("k","m","b"))
    assert out and complete


def test_int006_mixed_section_rejects_wrong_group_and_unsupported_claims():
    source={"id":"D1","group":"DOCUMENTS","excerpt":"High risk requires further verification."}
    calls=[]
    def model(system,payload,schema,name,credentials):
        calls.append(name)
        if name=="dania_mixed_section_answer":
            pid=payload["passages"][0]["id"]
            return {"findings":[{"text":"High risk requires further verification.","passage_ids":[pid]},
                {"text":"Unsupported extra claim.","passage_ids":[pid]},
                {"text":"Foreign citation.","passage_ids":["W1-P1"]}]}
        assert [c["id"] for c in payload["candidates"]]==["F1","F2"]
        return {"reviews":[{"id":"F1","supported":True},{"id":"F2","supported":False}],"complete":False}
    findings,complete=orchestrator.mixed_section("Explain risk","DOCUMENTS",[source],model,("k","m","b"))
    assert not complete and len(findings)==1 and findings[0]["evidence"][0]["id"]=="D1"
    assert calls==["dania_mixed_section_answer","dania_mixed_section_review"]
    def missing_review(system,payload,schema,name,credentials):
        if name=="dania_mixed_section_answer":return {"findings":[{"text":"A claim.","passage_ids":[payload["passages"][0]["id"]]}]}
        return {"reviews":[],"complete":True}
    assert orchestrator.mixed_section("Explain risk","DOCUMENTS",[source],missing_review,("k","m","b"))==(None,False)

def test_int006_explicit_split_without_private_context_in_public_query():
    from app.dania.knowledge import chat
    q="Based on 'BAWASLU ONLINE MONITORING POLICY.pdf', explain the risk classification for High, Medium and Low. Then explain what artificial intelligence can do to help monitor online misinformation.\n\nClearly separate information obtained from the document and general knowledge. Provide citations for each source."
    public="explain what artificial intelligence can do to help monitor online misinformation."
    assert chat.split_mixed_question(q)=={"DOCUMENTS":q.split(" Then ")[0],"WEB":public}
    assert chat.split_mixed_question(q.replace(public,"explain what this document says.")) is None
    assert chat.split_mixed_question("Compare test.pdf with international practices") is None
    assert chat.split_mixed_question("Explain artificial intelligence") is None
    assert chat.split_mixed_question(q.replace(public,"explain policy.pdf.")) is None

def test_int006_quoted_filename_scope_ignores_incidental_topic_stem_only():
    from app.dania.knowledge import chat
    question="Based on 'Policy.pdf', explain the risk classification for High, Medium and Low."
    assert chat.mixed_document_selector(question)=="Policy.pdf"
    for task in ("compare classification.xlsx.","explain classification according to Guidance.","explain classification in the document X.","explain 'Guidance' too."):
        multiple="Based on 'Policy.pdf', "+task
        assert chat.mixed_document_selector(multiple)==multiple
    assert chat.mixed_document_selector("Summarize Lampiran 1")=="Summarize Lampiran 1"


def test_v21_public_enrichment_accepts_explicit_www_without_private_query():
    from app.dania.knowledge import chat
    q="Based on 'Policy.pdf', explain the requirements. Then use WWW to explain general misinformation monitoring methods."
    assert chat.split_mixed_question(q)=={"DOCUMENTS":q.split(" Then ")[0],"WEB":"explain general misinformation monitoring methods."}
    q2="Based on 'Policy.pdf', explain the requirements. Also explain general misinformation monitoring methods. Clearly separate information from the document and WWW."
    assert chat.split_mixed_question(q2)=={"DOCUMENTS":q2.split(" Also ")[0],"WEB":"explain general misinformation monitoring methods."}
    for unsafe in ("explain what this document requires.","explain our internal procedures.","explain private.pdf.","explain the above requirements.","explain BAWASLU internal records."):
        assert chat.split_mixed_question(q.replace("explain general misinformation monitoring methods.",unsafe)) is None
    assert chat.split_mixed_question("Explain Policy.pdf. Then explain misinformation.") is None
    assert chat.split_mixed_question("Explain general misinformation monitoring methods.") is None


def test_v21_general_questions_bypass_private_schema_and_metadata(monkeypatch):
    from app.dania.knowledge import chat
    def forbidden(*args,**kwargs):pytest.fail("General question touched the private library")
    monkeypatch.setattr(chat.api,"knowledge_enabled",forbidden)
    monkeypatch.setattr(chat.api,"ensure_schema",forbidden)
    monkeypatch.setattr(chat,"matches",forbidden)
    for question in ("Summarize classification","Analyze election monitoring","Explain \"risk classification\"",
                     "What are the requirements in public policy?","According to international practice, how does verification work?"):
        assert chat.maybe_answer(None,None,None,{"question":question},{}) is None

def test_v21_only_locally_named_aliases_are_document_selectors():
    from app.dania.knowledge import chat
    for q,alias,expected in (('Explain document titled "Risk classification"',"Risk classification",True),
          ("Summarize Lampiran 1","Lampiran 1",True),
          ("Explain policy.pdf and the risk classification","classification",False),
          ("Explain document titled Policy and discuss classification","classification",False),
          ("Summarize classification","classification",False)):
        assert chat.explicitly_named_span(q,(q.index(alias),q.index(alias)+len(alias))) is expected


def test_v21_automatic_enrichment_uses_fixed_public_topics_only():
    from app.dania.knowledge import chat
    row={"filename":"Confidential_Project_2026.pdf","title":"Confidential_Project_2026"}
    plain={"filename":"Policy.pdf","title":"Policy"}
    q="Based on Policy.pdf, explain risk classification"
    expected="General risk assessment and risk classification principles for monitoring and human review"
    assert chat.automatic_public_query(q,[plain])==expected
    assert chat.automatic_public_query("Berdasarkan Policy.pdf, jelaskan klasifikasi risiko",[plain]).startswith("Prinsip umum")
    assert chat.automatic_public_query("Explain Risk Classification.pdf",[{"filename":"Risk Classification.pdf"}]) is None
    assert chat.automatic_public_query("Explain the requirements in Policy.pdf",[plain]) is None
    for question in (q+" using only the document",q+" without web",q+". Then explain what this document says.",q+" and confidential information",q+" with case number 123456",q+" and use WWW",q+" and compare international practices"):
        assert chat.automatic_public_query(question,[plain]) is None
    # An arbitrary string in the user's question never becomes a public query.
    assert chat.automatic_public_query("Explain risk classification in Confidential_Project_2026.pdf",[row])==expected


def test_v21_verified_source_relationships_are_bounded_and_independently_reviewed():
    from app.dania.knowledge import orchestrator as o
    doc="Synthetic rule requires review within 24 hours."
    public="Synthetic public rule requires review within 48 hours."
    result={"mixed_sections":True,"status":"COMPLETE","findings":[
        {"group":"DOCUMENTS","text":doc,"evidence":[{"id":"D1","quote":doc}]},
        {"group":"WEB","text":public,"evidence":[{"id":"W1","quote":public}]}],
        "sources":[{"id":"D1","group":"DOCUMENTS","excerpt":doc,"locator":"Page 2"},
                   {"id":"W1","group":"WEB","excerpt":public,"url":"https://example.invalid/rule"}]}
    proposed={"document_finding":"DF1","web_finding":"WF2","relation":"CONFLICT",
        "explanation":"The document specifies 24 hours, while the public source specifies 48 hours. Confirm applicability before acting."}
    calls=[]
    def model(system,packet,schema,name,credentials):
        calls.append(name)
        assert credentials==("key","private-model","base")
        if name=="dania_source_relationships":return {"comparisons":[proposed]}
        assert packet["candidates"][0]["finding"]["evidence"]==[result["findings"][0]["evidence"][0],result["findings"][1]["evidence"][0]]
        return {"reviews":[{"id":"C1","supported":True}],"complete":True}
    def compare(fn,res=result):
        return o.compare_verified_sources(res,"Explain the synthetic review rule",fn,("key","private-model","base"))
    out=compare(model)
    assert calls==["dania_source_relationships","dania_source_relationship_review"]
    assert out["findings"]==result["findings"] and out["status"]=="COMPLETE"
    assert out["source_comparison"]["status"]=="VERIFIED"
    assert out["source_comparison"]["comparisons"][0]["relation"]=="CONFLICT"
    assert {x["id"] for x in out["source_comparison"]["comparisons"][0]["evidence"]}=={"D1","W1"}
    for bad in (dict(proposed,web_finding="DF1"),dict(proposed,web_finding="W999"),dict(proposed,relation="SUPERSEDED")):
        denied=compare(lambda *a:{"comparisons":[bad]})
        assert denied["source_comparison"]=={"status":"NOT_VERIFIED","comparisons":[]}
    rejected=compare(lambda *a:{"comparisons":[proposed]} if a[3]=="dania_source_relationships" else {"reviews":[{"id":"C1","supported":False}],"complete":False})
    assert rejected["source_comparison"]["status"]=="NOT_VERIFIED" and rejected["findings"]==result["findings"]
    empty=compare(lambda *a:{"comparisons":[]})
    assert empty["source_comparison"]["status"]=="NO_COMPARISON_IDENTIFIED"
    assert compare(lambda *a:None)["source_comparison"]["status"]=="NOT_VERIFIED"
    def forbidden(*a):pytest.fail("Comparison invoked without both verified source groups")
    assert compare(forbidden,dict(result,findings=result["findings"][:1]))["source_comparison"]["status"]=="INSUFFICIENT_EVIDENCE"


def test_v21_private_context_recognizes_clear_backward_references():
    from app.dania.knowledge.chat import related_followup
    for q in ("Can you explain the second requirement?","Explain the first one further.","Please explain that further.","Jelaskan poin kedua","Jelaskan lebih lanjut","Tell me more"):
        assert related_followup(q),q
    for q in ("Explain risk classification","What is artificial intelligence?","Explain the election monitoring process","How do elections work?","Summarize classification","Explain this year's election"):
        assert not related_followup(q),q


def test_v21_private_followup_suggestions_are_bounded_and_document_scoped():
    from app.dania.knowledge.chat import private_followups
    result={"status":"COMPLETE","findings":[{"group":"DOCUMENTS","text":"Verified synthetic rule."},{"group":"WEB","text":"Public fixture not for private suggestions."}]}
    creds=("synthetic","private-model","https://example.invalid")
    def model(system,packet,schema,name,credentials):
        assert name=="dania_private_followups" and credentials==creds
        assert packet["findings"]==[{"id":"F1","text":"Verified synthetic rule."}]
        return {"suggestions":[
            {"question":"How does this rule apply?","finding_id":"F1"},
            {"question":"How does this rule apply?","finding_id":"F1"},
            {"question":"What evidence supports this rule?","finding_id":"F9"},
            {"question":"Summarize unrelated.pdf?","finding_id":"F1"},
            {"question":"Can you search online for more?","finding_id":"F1"},
            {"question":"What are the limitations of this rule?","finding_id":"F1"},
            {"question":"Explain this rule?","finding_id":"F1"}]}
    assert private_followups("Explain this rule?",result,model,creds)==["How does this rule apply?","What are the limitations of this rule?"]
    assert private_followups("Explain this rule?",result,lambda *a:None,creds)==[]
    def forbidden(*a):pytest.fail("Suggestions generated without verified document findings")
    assert private_followups("Question?",dict(result,findings=result["findings"][1:]),forbidden,creds)==[]
    assert private_followups("Question?",dict(result,status="NO_EVIDENCE"),forbidden,creds)==[]


def test_v21_semantic_candidates_and_decisions_are_bounded():
    from app.dania.knowledge.chat import semantic_candidate,semantic_decision
    for q in ("How would officers apply these criteria in practice?","What makes Medium different from High?","Bagaimana kriteria tersebut diterapkan?"):
        assert semantic_candidate(q),q
    for q in ("Explain risk classification","What is artificial intelligence?","Summarize classification","Explain policy.pdf","In general, what is the difference between AI and ML?"):
        assert not semantic_candidate(q),q
    prior={"question":"Synthetic previous question","findings":["Synthetic supported finding"]}
    creds=("synthetic","private-model","https://example.invalid")
    def model(system,packet,schema,name,credentials):
        assert name=="dania_private_context_decision" and credentials==creds
        assert packet=={"question":"Question?","previous_question":prior["question"],"previous_findings":prior["findings"]}
        return {"decision":"CONTINUE"}
    assert semantic_decision("Question?",prior,model,creds)=="CONTINUE"
    for bad in (None,{},{"decision":"INVALID"},{"decision":["CONTINUE"]}):
        assert semantic_decision("Question?",prior,lambda *a:bad,creds)=="UNCERTAIN"
    assert semantic_decision("Question?",prior,model,("","private-model",""))=="UNCERTAIN"


def test_v21_expanded_enrichment_and_followup_privacy():
    from app.dania.knowledge.chat import AUTO_TOPICS,automatic_public_query
    rows=[{"filename":"Policy.pdf","title":"Policy"}]
    assert len(AUTO_TOPICS)==21
    assert len({topic for _,topic,_ in AUTO_TOPICS})==21
    assert automatic_public_query("Explain election supervision reports in Policy.pdf",rows).startswith("Indonesian public election supervision report intake")
    assert automatic_public_query("Explain election logistics in Policy.pdf",rows).startswith("Public election logistics oversight")
    cases={
        "Explain data protection in Policy.pdf":"General data protection",
        "How does access control work in Policy.pdf?":"General role based",
        "Describe document management in Policy.pdf":"General document and records",
        "Explain audit trails in Policy.pdf":"General audit trail",
        "Bagaimana kualitas data diatur dalam Policy.pdf?":"Prinsip umum kualitas",
        "Explain statistical sampling in Policy.pdf":"General statistical sampling",
        "Explain information security in Policy.pdf":"General information security",
    }
    # Singular/plural variants are explicitly bounded in the catalogue.
    for q,prefix in cases.items():
        assert (automatic_public_query(q,rows) or "").startswith(prefix),q
    prior={"question":"Explain risk classification in Policy.pdf","findings":["Synthetic private secret data protection"]}
    assert automatic_public_query("Explain access control in more detail.",rows,prior=prior).startswith("General role based")
    assert automatic_public_query("Tell me more.",rows,prior=prior) is None
    assert automatic_public_query("What does Policy.pdf say about election monitoring?",rows) is None
    assert automatic_public_query("Explain election monitoring in Policy.pdf.",rows).startswith("General nonpartisan election monitoring")
    assert automatic_public_query("Explain access control.",rows,prior=dict(prior,web_enrichment_blocked=True)) is None
    assert automatic_public_query("Explain access control.",rows,prior=dict(prior,question="Use only the document.")) is None
    assert automatic_public_query("Explain access control and risk classification.",rows).startswith("General role based")
    assert automatic_public_query("Explain confidential audit records.",rows) is None
    assert automatic_public_query("Explain data protection in Policy.pdf. Then explain this document's details.",rows) is None

def test_dania_pdf_recovery_ocr_scanned_page(monkeypatch):
    if not ingestion.recovery_tools_ready():
        pytest.skip("Local OCR executables unavailable outside DANIA CI")
    from PIL import Image,ImageDraw,ImageFont
    from reportlab.lib.utils import ImageReader
    img=Image.new("RGB",(1200,400),"white")
    draw=ImageDraw.Draw(img)
    font=ImageFont.truetype("DejaVuSans.ttf",48)
    draw.text((40,80),"Synthetic election monitoring",fill="black",font=font)
    draw.text((40,180),"Evidence review procedure",fill="black",font=font)
    b=io.BytesIO();c=canvas.Canvas(b)
    c.drawString(50,700,"Synthetic first page");c.showPage()
    c.drawImage(ImageReader(img),40,450,width=530,height=177);c.showPage();c.save()
    # V1 uploads now OCR graphics automatically; exercise legacy recovery
    # using the original partial-index state with upload OCR unavailable.
    from app.dania.knowledge import visual
    with monkeypatch.context() as patch:
        patch.setattr(visual,"ocr_page",lambda *a:"")
        patch.setattr(ingestion,"recovery_tools_ready",lambda:False)
        original=ingestion.extract_pdf("scan.pdf",b.getvalue())
    assert original["readable_pages"]==1
    recovered=ingestion.recover_pdf("scan.pdf",b.getvalue(),{1},2,original["extracted_chars"])
    assert recovered["ocr_pages"]==[2]
    assert recovered["chunks"] and all(x["page"]==2 for x in recovered["chunks"])
    assert "monitoring" in " ".join(x["text_content"] for x in recovered["chunks"]).lower()


def test_pdf_first_public_topic_continuation_and_title_resolution():
    from app.dania.knowledge import chat
    rows=[{"filename":"BAWASLU ONLINE MONITORING POLICY.pdf","title":"BAWASLU ONLINE MONITORING POLICY"}]
    q="Based on BAWASLU ONLINE MONITORING POLICY, explain risk classification."
    assert chat.explicit_reference(q)
    title=rows[0]["title"];span=(q.index(title),q.index(title)+len(title))
    assert chat.explicitly_named_span(q,span)
    public=chat.pdf_public_query(q,rows)
    assert public=="General risk assessment and risk classification principles for monitoring and human review"
    prior={"question":q,"web_topic":public,"findings":["Private excerpt must not reach public research"]}
    for follow in ("Tell me more.","Give me practical examples.","What about High risk?"):
        assert chat.related_followup(follow)
        assert chat.pdf_public_query(follow,rows,prior)==public
    assert chat.topic_followup("Explain risk classification in more detail.",prior)
    assert not chat.topic_followup("Explain data privacy in more detail.",prior)
    assert chat.pdf_public_query("Give me practical examples.",rows,dict(prior,web_enrichment_blocked=True)) is None
    assert chat.pdf_public_query("Tell me more.",rows,dict(prior,web_topic="private title or arbitrary query")) is None
    assert chat.pdf_public_query("Explain confidential audit records.",rows,prior) is None


def test_natural_document_followups_and_safe_voting_intent():
    from app.dania.knowledge import chat
    topic=chat.VOTING_TOPIC_EN
    rows=[{"filename":"Policy.pdf","title":"Policy"}]
    initial="Based on Policy.pdf, what are the six potential vulnerabilities during voting and vote counting?"
    assert chat.pdf_public_query(initial,rows)==topic
    prior={"question":initial,"web_topic":topic,"findings":["Private example never sent to public search"]}
    for q in ("Why?","Can you explain further?","What actions should be taken?","How can Election Supervisors prevent these vulnerabilities?","Based on the PDF, what are the six potential vulnerabilities during voting and vote counting?"):
        assert chat.related_followup(q),q
        assert chat.pdf_public_query(q,rows,prior)==topic,q
    assert chat.public_research_request(topic,"What actions should be taken?").endswith("practical prevention measures for election supervisors")
    assert chat.public_research_request(topic,"Give me practical examples.").endswith("practical examples for election observers")
    assert chat.pdf_public_query("Why?",rows,dict(prior,web_enrichment_blocked=True)) is None
    assert chat.pdf_public_query("Why?",rows,dict(prior,web_topic="secret")) is None
    assert not chat.related_followup("What is climate change?")


def test_dania_officer_logistics_followup_public_topic():
    from app.dania.knowledge import chat
    rows=[{"filename":"PERATURAN BAWASLU 2.pdf","title":"PERATURAN BAWASLU 2"}]
    q="Based on PERATURAN BAWASLU 2.pdf, what are the main things I need to know, and how can BAWASLU officers apply them effectively in their daily work?"
    topic=chat.pdf_public_query(q,rows)
    assert topic==chat.GENERAL_OFFICER_TOPIC
    assert "PERATURAN" not in topic and ".pdf" not in topic
    follow="as an officer, what should i do then?"
    assert chat.related_followup(follow)
    prior={"question":q,"web_topic":topic,"findings":["Private evidence must not be sent to web"]}
    assert chat.pdf_public_query(follow,rows,prior)==topic
    assert chat.pdf_public_query(follow,rows,dict(prior,web_enrichment_blocked=True)) is None
    assert chat.pdf_public_query("Based on PERATURAN BAWASLU 2.pdf, only explain what officers should do.",rows) is None


def test_1958_grounded_recovery_keeps_supported_findings_for_both_sources():
    for group,prefix,excerpt in (("DOCUMENTS","D","Officers must check the quantity and quality of ballot materials."),("WEB","W","Inventory checklists help identify discrepancies before distribution.")):
        sources=[{"id":prefix+"1","group":group,"excerpt":excerpt}]
        def model(system,packet,schema,name,credentials):
            if name=="dania_grounded_recovery_answer":
                pid=packet["passages"][0]["id"]
                return {"findings":[{"text":excerpt,"passage_ids":[pid]},{"text":"Invented deadline.","passage_ids":[pid]},{"text":"Foreign citation.","passage_ids":["X1-P1"]}]}
            assert name=="dania_grounded_recovery_review"
            return {"supported":packet["finding"]["text"]==excerpt,"reason":"Synthetic fixture"}
        recovered=orchestrator.grounded_recovery("What should an officer do?",group,sources,model,("k","m","b"))
        assert len(recovered)==1 and recovered[0]["text"]==excerpt
        assert recovered[0]["evidence"]==[{"id":prefix+"1","quote":excerpt}]
        assert not orchestrator.grounded_recovery("Unrelated question",group,sources,lambda *a:None,("k","m","b"))


def test_1959_contextual_logistics_research():
    from app.dania.knowledge import chat
    q="How can artificial intelligence help me perform these responsibilities more efficiently?"
    prior={"question":"What should an officer do?", "web_topic":chat.GENERAL_OFFICER_TOPIC}
    rows=[{"filename":"Policy.pdf"}]
    assert chat.related_followup(q)
    assert chat.pdf_public_query(q,rows,prior)==chat.AI_LOGISTICS_TOPIC
    assert chat.pdf_public_query(q,rows,dict(prior,web_enrichment_blocked=True)) is None
    assert chat.pdf_public_query("Explain confidential information using AI for these responsibilities",rows,prior) is None


def test_1959_language_recovery_and_relevance():
    source={"id":"D1","group":"DOCUMENTS","excerpt":"Petugas harus memeriksa jumlah dan kualitas surat suara."}
    original={"group":"DOCUMENTS","text":"Petugas harus memeriksa jumlah dan kualitas surat suara sesuai dengan ketentuan.","evidence":[{"id":"D1","quote":source["excerpt"]}]}
    translated="Officers must check the quantity and quality of ballot papers."
    def model(system,packet,schema,name,credentials):
        if name=="dania_response_translation":return {"text":translated}
        assert name=="dania_response_translation_review"
        return {"supported":True,"reason":"Synthetic fixture"}
    assert orchestrator.response_language("What should I do?\nPrevious discussion: bagaimana saya harus bekerja")== "English"
    assert orchestrator.response_language("Bagaimana saya harus melakukan tugas tersebut?")== "Indonesian"
    out=orchestrator.normalize_finding_language("What should I do?",[original],[source],model,("k","m","b"))
    assert out[0]["text"]==translated and out[0]["evidence"]==original["evidence"]
    web={"id":"W1","group":"WEB","excerpt":"OCR helps inventory reconciliation."}
    useful={"group":"WEB","text":web["excerpt"],"evidence":[{"id":"W1","quote":web["excerpt"]}]}
    other=dict(useful,text="Generic unrelated AI background.")
    def relevance(system,packet,schema,name,credentials):
        assert name=="dania_contextual_web_relevance"
        return {"reviews":[{"id":"F1","supported":True},{"id":"F2","supported":False}],"complete":True}
    assert orchestrator.filter_contextual_web_findings("How can AI improve logistics?",[original,useful,other],[source,web],relevance,("k","m","b"))==[original,useful]


def test_1960_parallel_recovery_latency_and_order():
    from threading import Barrier
    from time import perf_counter,sleep
    # Deterministic overlap proof: all four independent checks must start.
    gate=Barrier(4,timeout=3)
    def task(i):
        gate.wait()
        sleep(0.04)
        return i
    assert orchestrator.parallel_ordered(task,range(4))==[0,1,2,3]
    # Simulated provider latency, not a production response-time claim.
    def delayed(i):
        sleep(0.08)
        return i
    start=perf_counter()
    expected=[delayed(i) for i in range(4)]
    serial=perf_counter()-start
    start=perf_counter()
    actual=orchestrator.parallel_ordered(delayed,range(4))
    concurrent=perf_counter()-start
    assert actual==expected
    assert concurrent<serial*0.8


def test_1960_public_coverage_checks_overlap(monkeypatch):
    from threading import Barrier
    from app.dania import web
    gate=Barrier(2,timeout=3)
    def coverage(dimensions,pages,key,model,base):
        gate.wait()
        return [{"status":"COVERED","name":d["name"]} for d in dimensions]
    monkeypatch.setattr(web,"evaluate_coverage",coverage)
    ordinary,comparative=web._coverage_pair([{"name":"ordinary"}],{"name":"comparative"},[],"k","m","b")
    assert ordinary==[{"status":"COVERED","name":"ordinary"}]
    assert comparative=={"status":"COVERED","name":"comparative"}


def test_1962_public_supplement_cache_is_bounded_and_copies(monkeypatch):
    monkeypatch.setattr(orchestrator,"_PUBLIC_CACHE",{})
    calls=[]
    def provider(q,k,m,b,d,focused=False):
        calls.append((q,focused))
        return {"sources":[{"group":"WEB","excerpt":"Public example."}],"status":"READ_SOURCES_AVAILABLE","warnings":[]}
    monkeypatch.setattr(orchestrator,"public_evidence",provider)
    args=("Public election logistics guidance","k","m","b","2026-12-08")
    first=orchestrator.supplementary_evidence(*args)
    first["sources"][0]["excerpt"]="mutated"
    second=orchestrator.supplementary_evidence(*args)
    assert second["sources"][0]["excerpt"]=="Public example."
    assert len(calls)==1 and calls[0][1] is True
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","off")
    assert not orchestrator.supplementary_evidence(*args)["sources"]


def test_1963_default_pdf_enrichment():
    from app.dania.knowledge import chat
    rows=[{"filename":"PERATURAN BAWASLU.pdf"}]
    q="Based on PERATURAN BAWASLU.pdf, give me 3 rules that provide in the document"
    assert chat.pdf_public_query(q,rows)==chat.PUBLIC_RULES_TOPIC
    assert chat.pdf_public_query("Summarize Policy.pdf",[{"filename":"Policy.pdf"}])==chat.PUBLIC_PDF_TOPIC
    assert chat.pdf_public_query(q+" only",rows) is None
    assert chat.pdf_public_query("Explain confidential details in PERATURAN BAWASLU.pdf",rows) is None
    assert chat.pdf_public_query("Compare PERATURAN BAWASLU.pdf with international practices",rows) is None
    assert chat.pdf_public_query("Why?",rows,{"question":q,"web_topic":chat.PUBLIC_RULES_TOPIC})==chat.PUBLIC_RULES_TOPIC


def test_1964_substantive_public_evidence_and_clean_presentation():
    listing={"url":"https://example.invalid/peraturan/123","excerpt":"Regulation Number 1 of 2024 concerning supervision of voting and vote counting."}
    assert not orchestrator.substantive_public_source(listing)
    assert orchestrator.substantive_public_source(dict(listing,excerpt="Article 4. Officers must record the opening time and report deviations."))
    assert orchestrator.substantive_public_source({"url":"https://example.invalid/guide.pdf","excerpt":"Record opening times."})
    text="Officers should document findings.\n\nEvidence (W1): raw excerpt\nSource: publisher, URL: https://example.invalid/guide.pdf\nLocator: Read public page"
    assert orchestrator.clean_finding_text(text)=="Officers should document findings."
    assert orchestrator.wrong_language("Pengawasan pemungutan dan penghitungan suara dilakukan melalui beberapa cara, termasuk pencegahan pelanggaran.", "English")
    assert orchestrator.has_document_evidence({"group":"COMPARISON","evidence":[{"id":"D1"},{"id":"W1"}]})
    assert not orchestrator.has_document_evidence({"group":"WEB","evidence":[{"id":"W1"}]})

def test_1969_screenshot_risk_plural_routes_to_specific_public_topic():
    from app.dania.knowledge import chat
    filename="BAWASLU_Penilaian_Risiko_dan_Triage_Laporan.pdf"
    q="Based on "+filename+", explain the differences between low, medium, and high risk classifications in the reporting assessment process."
    assert chat.pdf_public_query(q,[{"filename":filename}])=="General risk assessment and risk classification principles for monitoring and human review"
    assert chat.pdf_public_query(q+" Use only the document.",[{"filename":filename}]) is None
    assert chat.explicit_public_override(q+" WWW only.")=="General risk assessment and risk classification principles for monitoring and human review"
    assert chat.explicit_public_override("What is the capital of France? WWW only.") is None


def test_1969_public_worker_keeps_search_and_verification_separate(monkeypatch):
    from threading import Event
    from time import perf_counter,sleep
    seen=[]
    def public(query,*credentials):
        seen.append(("search",query))
        sleep(.06)
        return {"status":"READ_SOURCES_AVAILABLE","sources":[{"group":"WEB","excerpt":"Review risk by impact and likelihood."}],"warnings":[]}
    def checked(query,group,rows,call,creds):
        assert group=="WEB" and all(r["id"].startswith("W") for r in rows)
        seen.append(("verified",query))
        return [{"group":"WEB","text":"Review risk by impact and likelihood.","evidence":[{"id":"W1"}]}],True
    monkeypatch.setattr(orchestrator,"supplementary_evidence",public)
    monkeypatch.setattr(orchestrator,"mixed_section",checked)
    topic="General risk assessment and risk classification principles for monitoring and human review"
    start=perf_counter()
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as pool:
        future=pool.submit(orchestrator.supplementary_findings,topic,None,("key","model","base"))
        sleep(.06)
        status,rows,findings,covered,warnings=future.result()
    elapsed=perf_counter()-start
    assert status=="READ_SOURCES_AVAILABLE" and covered and findings[0]["evidence"][0]["id"]=="W1"
    assert seen==[("search",topic),("verified",topic)]
    print("Synthetic overlapped public worker duration_ms=%.1f"%(elapsed*1000))

def test_specific_users_directory_search_pages_only_eligible_registered_accounts():
    eng=create_engine("sqlite://")
    Base.metadata.create_all(eng,tables=[User.__table__,AccessGrant.__table__])
    with Session(eng) as db:
        ids=[]
        for index in range(112):
            u=User(email=f"officer{index}@example.invalid",full_name=f"Test Officer {index}",password_hash="unused")
            db.add(u);db.flush()
            if index==110:continue # Registered without grant
            if index<55:permissions={"view_intelligence":False};status="Active"
            elif index==109:permissions={"view_intelligence":True};status="Inactive"
            elif index==111:permissions={"view_intelligence":"true"};status="Active"
            else:permissions={"view_intelligence":True};status="Active";ids.append(u.id)
            db.add(AccessGrant(user_id=u.id,access_role="Viewer",geographic_scope="Nationwide",status=status,permissions_json=json.dumps(permissions)))
        db.commit()
        first,more=api.eligible_assignment_users(db,"",0)
        second,remaining=api.eligible_assignment_users(db,"",50)
        assert len(first)==50 and more and not remaining
        assert [r["id"] for r in first+second]==ids
        target=ids[-1]
        for q in ("Test Officer 108","OFFICER108@EXAMPLE.INVALID",str(target),"Account ID "+str(target)):
            result,more=api.eligible_assignment_users(db,q,0)
            assert [r["id"] for r in result]==[target] and not more
        for q in ("officer109@example.invalid","officer110@example.invalid","officer111@example.invalid","unknown@example.invalid","%"):
            assert api.eligible_assignment_users(db,q,0)==([],False)
    eng.dispose()

@pytest.mark.parametrize("question,language",[
 ("Based on PERATURAN BAWASLU 2.pdf, what is the main purpose of supervising election logistics during regional elections?","English"),
 ("Berdasarkan PERATURAN BAWASLU 2.pdf, apa tujuan utama pengawasan logistik pemilihan?","Indonesian"),
 ("Berdasarkan PERATURAN BAWASLU 2.pdf, apakah tujuan utama pengawasan logistik pilihan raya?","Malay"),
])
def test_1977_logistics_routes_and_verified_presentation(question,language):
    from app.dania.knowledge import chat
    rows=[{"filename":"PERATURAN BAWASLU 2.pdf"}]
    assert orchestrator.response_language(question)==language
    query=chat.pdf_public_query(question,rows)
    assert query in chat.LOGISTICS_TOPICS and "PERATURAN BAWASLU 2.pdf" not in query
    assert chat.pdf_public_query(question+" PDF-only",rows) is None or chat.PDF_ONLY_REQUEST.search(question+" PDF-only")
    texts={
        "English":"Supervision ensures ballot materials are available and distributed correctly.",
        "Indonesian":"Pengawasan memastikan surat suara tersedia dan didistribusikan dengan tepat.",
        "Malay":"Pengawasan memastikan kertas undi tersedia dan diedarkan dengan tepat."
    }
    doc={"id":"D1","group":"DOCUMENTS","title":"Synthetic document","excerpt":"Pengawasan memastikan surat suara tersedia dan didistribusikan dengan tepat."}
    web={"id":"W1","group":"WEB","title":"Synthetic public evidence","excerpt":"Ballot materials must be available and distributed correctly."}
    document={"group":"DOCUMENTS","text":texts[language],"evidence":[{"id":"D1","quote":doc["excerpt"]}]}
    public={"group":"WEB","text":texts[language],"evidence":[{"id":"W1","quote":web["excerpt"]}]}
    result={"findings":[document,public],"sources":[doc,web]}
    seen=[]
    def model(system,packet,schema,name,credentials):
        seen.append(name)
        if name=="dania_answer_presentation":
            assert packet["language"]==language
            return {"paragraphs":[{"text":texts[language],"finding_ids":["F1","F2"],"source_ids":["D1","W1"],"paragraph":1,"heading":""}]}
        if name=="dania_answer_presentation_review":return {"supported":True}
        raise AssertionError(name)
    presented=orchestrator.present_document_answer(result,question,model,("k","m","b"))
    assert presented["response_language"]==language
    assert not presented["presentation_language_gap"]
    assert {e["id"] for e in presented["presentation_findings"][0]["evidence"]}=={"D1","W1"}
    assert seen==["dania_answer_presentation","dania_answer_presentation_review"]
    pdf_only=orchestrator.present_document_answer({"findings":[document],"sources":[doc]},question,model,("k","m","b"))
    assert {e["id"] for f in pdf_only["presentation_findings"] for e in f["evidence"]}=={"D1"}

@pytest.mark.parametrize("question,language,public_available",[
 ("Based on PERATURAN BAWASLU 2.pdf, what is the main purpose of supervising election logistics during regional elections?","English",True),
 ("Berdasarkan PERATURAN BAWASLU 2.pdf, apa tujuan utama pengawasan logistik pemilihan?","Indonesian",True),
 ("Berdasarkan PERATURAN BAWASLU 2.pdf, apakah tujuan utama pengawasan logistik pilihan raya?","Malay",True),
 ("Based on PERATURAN BAWASLU 2.pdf, what is the main purpose of supervising election logistics during regional elections?","English",False),
])
def test_1977_document_first_search_and_answer_pipeline(monkeypatch,question,language,public_available):
    # Synthetic evidence and provider responses exercise real orchestration,
    # not the actual production document or a live external provider.
    from app.dania.knowledge import chat
    import app.access as access_module
    from types import SimpleNamespace
    vid="11111111-1111-4111-8111-111111111111"
    doc_text="Pengawasan memastikan surat suara tersedia dan didistribusikan dengan tepat."
    public_text="Ballot materials must be available and distributed correctly."
    localized={"English":"Supervision ensures ballot materials are available and distributed correctly.",
               "Indonesian":doc_text,
               "Malay":"Pengawasan memastikan kertas undi tersedia dan diedarkan dengan tepat."}[language]
    doc={"version_id":vid,"document_id":vid,"chunk_id":vid,"title":"Synthetic logistics policy",
         "filename":"PERATURAN BAWASLU 2.pdf","issuer":"Synthetic issuer","document_number":"",
         "version_label":"v1","effective_date":None,"expires_on":None,"locator_kind":"PDF_PAGE",
         "page":1,"review_status":"APPROVED","authority_rank":1,"scope":"NATIONAL",
         "file_format":"PDF","pages":1,"readable_pages":1,"text_content":doc_text}
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide",
           "province_code":"","regency_city_code":""}
    events=[]
    def retrieve(db,params,q,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        events.append("authorization" if verify_only else "PDF")
        return [] if verify_only else [doc]
    query=chat.pdf_public_query(question,[doc])
    assert query in chat.LOGISTICS_TOPICS
    def public_search(q,*args):
        assert q==query and "PDF" in events
        assert "PERATURAN BAWASLU 2.pdf" not in q and doc_text not in q
        events.append("WWW")
        return {"status":"READ_SOURCES_AVAILABLE" if public_available else "UNAVAILABLE",
                "sources":[{"title":"Synthetic public evidence","url":"https://example.org/logistics-guide",
                           "read_status":"READ","excerpt":public_text}] if public_available else []}
    def model(system,packet,schema,name,credentials):
        if name=="dania_unified_answer":
            assert packet["response_language"]==language
            assert {s["group"] for s in packet["sources"]}=={"DOCUMENTS"}
            return {"findings":[{"group":"DOCUMENTS","text":localized,"evidence":[{"id":"D1","quote":doc_text}]}],"limitations":[]}
        if name=="dania_unified_review":return {"supported":True}
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="WEB" and packet["question"]==query
            return {"findings":[{"text":public_text,"passage_ids":[packet["passages"][0]["id"]]}]}
        if name=="dania_mixed_section_review":
            assert all(s["group"]=="WEB" for s in packet["sources"])
            return {"reviews":[{"id":f["id"],"supported":True} for f in packet["candidates"]],"complete":True}
        if name=="dania_combined_dania_unified_answer":
            assert packet["response_language"]==language
            return {"findings":[{"group":"COMPARISON","text":localized,"evidence":[{"id":"D1","quote":doc_text},{"id":"W1","quote":public_text}]}],"limitations":[]}
        if name=="dania_combined_dania_unified_review":return {"supported":True}
        if name=="dania_source_relationships":return {"comparisons":[]}
        if name=="dania_answer_presentation":
            assert packet["language"]==language
            return {"paragraphs":[{"text":localized,"finding_ids":[f["id"] for f in packet["verified_findings"]],
                    "source_ids":["D1","W1"],"paragraph":1,"heading":""}]}
        if name=="dania_answer_presentation_review":return {"supported":True}
        raise AssertionError(name)
    monkeypatch.setattr(governance,"retrieve",retrieve)
    monkeypatch.setattr(access_module,"profile",lambda db,user:grant)
    monkeypatch.setattr(orchestrator,"processing_allowed",lambda:True)
    monkeypatch.setattr(orchestrator,"_credentials",lambda **kw:("k","m","b"))
    monkeypatch.setenv("BAWASLU_ASSISTANT_WEB_SEARCH","true")
    monkeypatch.setattr(orchestrator,"_PUBLIC_CACHE",{})
    monkeypatch.setattr(orchestrator.web,"focused_research",public_search)
    db=SimpleNamespace(rollback=lambda:None,expire_all=lambda:None)
    result=orchestrator.answer(db,SimpleNamespace(id=1),grant,
        {"question":question,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
        {},lambda db:None,call=model,automatic_query=query)
    assert events.count("PDF")==1 and events.count("WWW")==1
    assert events.index("PDF")<events.index("WWW")
    assert result["response_language"]==language
    assert not result["presentation_language_gap"]
    evidence={e["id"] for f in result["presentation_findings"] for e in f["evidence"]}
    assert evidence==({"D1","W1"} if public_available else {"D1"}), (result["source_status"],result["limitations"],result["findings"])
    assert orchestrator.has_document_evidence(result["presentation_findings"][0])


def test_1980_officer_followup_reuses_public_report_topic_without_private_query():
    from app.dania.knowledge import chat
    rows=[{"filename":"PRIVATE_POLICY.pdf","title":"Private synthetic policy"}]
    first="Based on PRIVATE_POLICY.pdf, what information should be included in an election supervision report, and how should officers manage follow-up actions?"
    topic=chat.pdf_public_query(first,rows)
    assert topic.startswith("Indonesian public election supervision report intake")
    prior={"question":first,"web_topic":topic,"findings":["PRIVATE NEVER SEND"]}
    for question in ("as an officer, what should i do then?","What can I do next?","Sebagai pegawai, apakah yang perlu saya lakukan?","Sebagai petugas, apa yang harus saya lakukan?"):
        assert chat.related_followup(question)
        assert chat.pdf_public_query(question,rows,prior)==topic
        public=chat.public_research_request(topic,question)
        assert "practical next steps" in public
        assert "PRIVATE" not in public
        assert chat.pdf_public_query(question,rows,dict(prior,web_enrichment_blocked=True)) is None
    assert not chat.related_followup("What is climate change?")


@pytest.mark.parametrize("document_recovered",[True,False])
def test_1980_verified_empty_officer_followup_recovers_document_or_public(monkeypatch,document_recovered):
    import app.access as access_module
    from types import SimpleNamespace
    vid="11111111-1111-4111-8111-111111111111"
    doc_text="Officers record the incident number and verify supporting evidence."
    web_text="Use authorized receiving channels for election reports."
    doc={"version_id":vid,"document_id":vid,"chunk_id":vid,"title":"Synthetic report policy",
         "filename":"private.pdf","issuer":"Synthetic issuer","document_number":"",
         "version_label":"v1","effective_date":None,"expires_on":None,"locator_kind":"PDF_PAGE",
         "page":1,"review_status":"APPROVED","authority_rank":1,"scope":"NATIONAL",
         "file_format":"PDF","pages":1,"readable_pages":1,"text_content":doc_text}
    web_row={"id":"W1","group":"WEB","excerpt":web_text,"title":"Public reporting guidance","url":"https://example.org/report"}
    grant={"status":"Active","permissions":{"view_intelligence":True},"geographic_scope":"Nationwide","province_code":"","regency_city_code":""}
    q="As an officer, what should I do then?\nPrevious discussion (reference only, not evidence): election supervision reports"
    topic="Indonesian public election supervision report guidance"
    calls=[]
    def retrieve(db,params,question,ids,historical,limit=24,verify_only=False):
        assert ids==[vid]
        return [] if verify_only else [doc]
    def public(query,call,credentials):
        assert query==topic and "Previous discussion" not in query
        return "READ_SOURCES_AVAILABLE",[web_row],None,False,[]
    def model(system,packet,schema,name,credentials):
        calls.append(name)
        if name=="dania_unified_answer":return {"findings":[],"limitations":["No supported answer."]}
        if name=="dania_unified_review":return {"supported":True}
        if name=="dania_mixed_section_answer":
            assert packet["source_group"]=="DOCUMENTS"
            return {"findings":[{"text":doc_text,"passage_ids":[packet["passages"][0]["id"]]}]} if document_recovered else {"findings":[]}
        if name=="dania_mixed_section_review":
            return {"reviews":[{"id":x["id"],"supported":True} for x in packet["candidates"]],"complete":True}
        if name=="dania_grounded_recovery_answer":
            if packet["passages"][0]["source_id"]=="W1":
                assert packet["question"]==q
                return {"findings":[{"text":web_text,"passage_ids":[packet["passages"][0]["id"]]}]}
            return {"findings":[]}
        if name=="dania_grounded_recovery_review":return {"supported":True}
        return None
    monkeypatch.setattr(governance,"retrieve",retrieve)
    monkeypatch.setattr(access_module,"profile",lambda db,user:grant)
    monkeypatch.setattr(orchestrator,"processing_allowed",lambda:True)
    monkeypatch.setattr(orchestrator,"_credentials",lambda **kw:("k","m","b"))
    monkeypatch.setattr(orchestrator,"supplementary_findings",public)
    db=SimpleNamespace(rollback=lambda:None,expire_all=lambda:None)
    result=orchestrator.answer(db,SimpleNamespace(id=1),grant,
        {"question":q,"source_mode":"DOCUMENTS_ONLY","version_ids":[vid],"explicit_document_request":True},
        {},lambda db:None,call=model,automatic_query=topic,contextual_followup=True,practical_followup=True)
    assert result["findings"] and result["automatic_enrichment"]
    assert {f["group"] for f in result["findings"]}==({"DOCUMENTS","WEB"} if document_recovered else {"WEB"})
    assert any(e["id"]=="W1" for f in result["presentation_findings"] for e in f["evidence"])
    assert "dania_mixed_section_answer" in calls and "dania_grounded_recovery_answer" in calls


# Dev3 Multimodal Document Understanding V1.0
def _visual_pdf():
    b=io.BytesIO();c=canvas.Canvas(b)
    c.drawString(50,710,"Synthetic native text")
    for n,h in enumerate((55,80,110)):
        c.rect(50+n*60,450,45,h,fill=1)
    c.showPage()
    c.drawString(50,710,"Plain selectable text")
    c.save()
    return b.getvalue()

def test_visual_ocr_indexes_mixed_page_and_preserves_native_text(monkeypatch):
    from app.dania.knowledge import visual
    calls=[]
    def read(path,page,folder,deadline):
        calls.append(page)
        return "Synthetic chart 2024 55 2025 80 2026 110"
    monkeypatch.setattr(visual,"ocr_page",read)
    result=ingestion.extract_document("chart.pdf",_visual_pdf())
    assert calls==[1]
    assert result["readable_pages"]==2
    assert [c["page"] for c in result["chunks"]]==[1,1,2]
    assert result["chunks"][0]["text_content"]=="Synthetic native text"
    assert result["chunks"][1]["section_label"]==visual.OCR_LABEL
    assert result["chunks"][1]["locator_kind"]=="PDF_PAGE"

def test_pdf_visual_vision_uses_pixels_and_page_scope(monkeypatch):
    from app.dania.knowledge import visual,chat
    rendered=[];payload=[]
    def render(path,page,folder,deadline):
        rendered.append(page)
        return b"mock-png"
    monkeypatch.setattr(visual,"render",render)
    class Client:
        def __init__(self,**kwargs):assert kwargs["follow_redirects"] is False
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def post(self,url,**kwargs):
            payload.append(kwargs["json"])
            return httpx.Response(200,request=httpx.Request("POST",url),
                json={"output":[{"type":"message","content":[{"type":"output_text","text":json.dumps({"observation":"Three bars increase; unlabeled values are estimates."})}]}]})
    monkeypatch.setattr(visual.httpx,"Client",Client)
    rows,incomplete=visual.observations(_visual_pdf(),"Explain the graph on page 1",("offline","vision-model","https://example.test/v1"))
    assert rows==[(1,"Three bars increase; unlabeled values are estimates.")] and not incomplete
    assert rendered==[1] and payload[0]["store"] is False
    assert payload[0]["input"][1]["content"][1]["image_url"].startswith("data:image/png;base64,")
    assert chat.pdf_public_query("Explain the graph in Policy.pdf",[{"filename":"Policy.pdf","title":"Policy"}]) is None

def test_visual_failure_is_bounded_and_never_fabricates_evidence(monkeypatch):
    from app.dania.knowledge import visual
    monkeypatch.setattr(visual,"render",lambda *a:None)
    assert visual.observations(_visual_pdf(),"graph",("offline","vision","https://example.test"))==([],True)
    assert visual.vision_observation(b"png","chart",("","vision","https://example.test"))==""

def test_visual_locator_marks_derived_not_original_quote():
    from app.dania.knowledge import visual
    source=orchestrator.doc_source({"title":"Synthetic","issuer":"QA","document_number":"", "document_id":"d",
        "version_id":"v","chunk_id":"c","version_label":"v1","effective_date":None,"expires_on":None,
        "locator_kind":"PDF_PAGE","page":7,"section_label":visual.VISION_LABEL,"review_status":"APPROVED",
        "authority_rank":1,"scope":"NATIONAL","text_content":"Blue bars are higher."})
    assert source["locator"].startswith("Page 7") and visual.VISION_LABEL in source["locator"]
    assert source["excerpt"].startswith(visual.VISION_LABEL)

def test_original_visual_file_hash_checked():
    from app.dania.knowledge import visual
    raw=_visual_pdf()
    row={"storage_path":None,"content_bytes":raw,"file_size_bytes":len(raw),"content_sha256":hashlib.sha256(raw).hexdigest()}
    assert visual.original_bytes(None,row)==raw
    with pytest.raises(ValueError):visual.original_bytes(None,dict(row,content_sha256="wrong"))

def test_dania_pdf_recovery_retains_successful_pages_despite_other_failures(monkeypatch):
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    b=io.BytesIO();c=canvas.Canvas(b)
    c.drawString(50,700,"BAWASLU native report");c.showPage()
    image=Image.new("RGB",(100,100),"gray")
    for _ in range(2):
        c.drawImage(ImageReader(image),50,500,width=100,height=100);c.showPage()
    c.save()
    monkeypatch.setattr(ingestion,"recovery_tools_ready",lambda:True)
    monkeypatch.setattr(ingestion,"_recover_page",lambda path,n,*args:("Recovered BAWASLU evidence","OCR text - verify original") if n==2 else ("",""))
    recovered=ingestion.recover_pdf("partial.pdf",b.getvalue(),{1},3,21,allow_partial=True)
    assert recovered["failed_pages"]==[3] and recovered["ocr_pages"]==[2]
    assert [x["page"] for x in recovered["chunks"]]==[2]
    assert recovered["extracted_chars"]==21+len("Recovered BAWASLU evidence")
    with pytest.raises(HTTPException,match="Could not recover pages 3"):
        ingestion.recover_pdf("partial.pdf",b.getvalue(),{1},3,21)
