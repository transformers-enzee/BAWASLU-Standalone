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
from app.dania.knowledge import ingestion,api,storage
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
        conn.connection.driver_connection.execute(migration.with_name('202612030002_dania_knowledge_storage.sql').read_text(),prepare=False)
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
    monkeypatch.setenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_ENABLED","true")
    store=FakeStorage()
    monkeypatch.setattr(storage,"store_for",lambda db:store)
    client=TestClient(app)
    try:yield eng,client,store
    finally:
        client.close();app.dependency_overrides.pop(get_db,None);eng.dispose()

def test_real_migration_upload_search_download_scope_and_rls(pg):
    eng,client,store=pg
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
    for name,raw in sample_files():
        created=client.post(base+"/upload",headers=auth("west"),data=fields,files={"file":(name,raw,"application/octet-stream")})
        assert created.status_code==201,created.text
        data=created.json();assert data["storage_backend"]=="PRIVATE_BUCKET" and not data["ai_processing_allowed"]
        v=data["version_id"]
        assert client.get(base+"/versions/"+v+"/download",headers=auth("east")).status_code==404
        assert client.get(base+"/versions/"+v+"/download",headers=auth("west")).content==raw
        assert client.get(base+"/documents?q=referencekey",headers=auth("west")).status_code==200
    store.fail=True
    fail=client.post(base+"/upload",headers=auth("west"),data=fields,files={"file":("failure.csv",b"new,unique","text/csv")})
    assert fail.status_code==503
    with eng.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM public.dania_knowledge_versions")).scalar()==4
    assert client.post(base+"/chat",headers=auth("west"),json={"question":"test"}).status_code==404
    with eng.begin() as conn:
        conn.execute(text("UPDATE public.access_grants SET status='Inactive' WHERE user_id=(SELECT id FROM public.users WHERE email='west@example.invalid')"))
    assert client.get(base+"/documents",headers=auth("west")).status_code==403
    assert client.get(base+"/versions/"+vid+"/download",headers=auth("west")).status_code==403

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
