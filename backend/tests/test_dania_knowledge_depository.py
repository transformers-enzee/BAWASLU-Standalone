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
from app.dania.knowledge import ingestion,api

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

def test_independent_startup_and_default_disabled(monkeypatch):
    from app.main import app
    assert not any("dania_knowledge_" in name for name in Base.metadata.tables)
    monkeypatch.delenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED",raising=False)
    monkeypatch.setenv("BAWASLU_DANIA_ENABLED","true")
    client=TestClient(app)
    assert client.get("/api/dania-knowledge/documents").status_code==404
    assert "dania_knowledge_enabled" not in client.get("/api/public-settings").json()["public_settings"]
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_ENABLED","true")
    assert client.get("/api/dania-knowledge/documents").status_code==401
    assert client.get("/api/public-settings").json()["public_settings"]["dania_knowledge_enabled"] is True
    client.close()

@pytest.fixture
def pg(monkeypatch):
    url=os.getenv("DANIA_KNOWLEDGE_QA_DATABASE_URL")
    if not url:pytest.skip("PostgreSQL migration verification runs in dedicated CI step")
    target=make_url(url)
    assert target.host=="127.0.0.1" and target.database=="dania_ci" and target.username=="postgres"
    from app.main import app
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
    with Session(eng) as db:
        for name,role,scope,province,permissions in [
          ("national","National Administrator","Nationwide","",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True,"human_validation":True}),
          ("west","Provincial Analyst","Province","Jawa Barat",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True}),
          ("east","Provincial Administrator","Province","Jawa Timur",{"view_intelligence":True,"upload_evidence":True,"add_intelligence":True,"human_validation":True}),
          ("viewer","Viewer","Nationwide","",{"view_intelligence":True})]:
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
    client=TestClient(app)
    try:yield eng,client
    finally:
        client.close();app.dependency_overrides.pop(get_db,None);eng.dispose()

def test_real_migration_upload_search_download_scope_and_rls(pg):
    eng,client=pg
    def auth(who):return {"Authorization":"Bearer synthetic-"+who}
    base="/api/dania-knowledge"
    fields={"title":"Synthetic West regulation","issuer":"Synthetic office","version_label":"v1","document_type":"REGULATION"}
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
    assert client.get(base+"/documents?q=uniquekeyword",headers=auth("west")).json()["documents"][0]["version_id"]==vid
    assert client.get(base+"/documents",headers=auth("east")).json()["documents"]==[]
    assert client.get(base+"/documents",headers=auth("viewer")).json()["documents"]==[]
    assert client.get(base+"/documents",headers=auth("national")).json()["documents"][0]["version_id"]==vid
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("east")).status_code==404
    result=client.get(base+"/versions/"+vid+"/download",headers=auth("west"))
    assert result.status_code==200 and result.content.startswith(b"%PDF-")
    assert result.headers["cache-control"]=="private, no-store"
    with eng.connect() as conn:
        raw=conn.execute(text("SELECT content_bytes FROM public.dania_knowledge_versions WHERE id=:id"),{"id":vid}).scalar()
        assert raw==result.content
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_audit_events")).scalar()==1
        assert conn.execute(text("SELECT authority_rank FROM public.dania_knowledge_versions WHERE id=:id"),{"id":vid}).scalar() is None
    dup=client.post(base+"/upload",headers=auth("west"),data=fields,files={"file":("test.pdf",result.content,"application/pdf")})
    assert dup.status_code==409
    assert client.post(base+"/chat",headers=auth("west"),json={"question":"test"}).status_code==404
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
    assert client.get(base+"/documents",headers=auth("west")).status_code==403
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("west")).status_code==403
