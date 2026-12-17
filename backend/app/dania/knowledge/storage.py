"""Private Supabase Storage adapter. Credentials are server-only; no signed/public URLs."""
import base64
import hashlib
import json
import os
import re
import httpx
from fastapi import HTTPException
from .ingestion import MAX_BYTES

BUCKET="dania-knowledge-documents"
MIME={"PDF":"application/pdf","DOCX":"application/vnd.openxmlformats-officedocument.wordprocessingml.document","XLSX":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet","CSV":"text/csv"}
PATH=re.compile(r"versions/[0-9a-f-]{36}/[0-9a-f-]{36}\.(pdf|docx|xlsx|csv)\Z")
PROJECT=re.compile(r"[a-z0-9]{20}\Z")

def enabled():
    return os.getenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_ENABLED","").strip().lower() in ("true","1")

def configured_backend():
    """Explicit database mode reuses the existing private DANIA bytea column.

    No automatic fallback after a bucket error: an administrator selects the
    storage backend before any upload. Existing bucket mode is unchanged.
    """
    mode=os.getenv("BAWASLU_DANIA_KNOWLEDGE_STORAGE_MODE","").strip().upper()
    if mode=="DATABASE":return "DATABASE"
    if mode not in ("","PRIVATE_BUCKET"):
        raise HTTPException(503,"Invalid Knowledge original-file storage mode")
    return "PRIVATE_BUCKET" if enabled() else None

def verify_database_target(db):
    ref=project_ref(db.bind.url)
    base=os.getenv("DANIA_KNOWLEDGE_SUPABASE_URL","").strip().rstrip("/")
    if base!="https://"+ref+".supabase.co":
        raise HTTPException(503,"Independent DANIA database identity could not be verified")

def project_ref(url):
    host=url.host or ""
    direct=re.fullmatch(r"db\.([a-z0-9]{20})\.supabase\.co",host)
    if direct:return direct.group(1)
    if host.endswith(".pooler.supabase.com"):
        name=url.username or ""
        ref=name.rsplit(".",1)[-1]
        if "." in name and PROJECT.fullmatch(ref):return ref
    raise HTTPException(503,"Cannot verify independent DANIA database project for storage")

def store_for(db):
    ref=project_ref(db.bind.url)
    base=os.getenv("DANIA_KNOWLEDGE_SUPABASE_URL","").strip().rstrip("/")
    key=os.getenv("DANIA_KNOWLEDGE_STORAGE_SERVICE_ROLE_KEY","").strip()
    if base!="https://"+ref+".supabase.co" or not key:
        raise HTTPException(503,"Knowledge Storage project or server credentials not configured")
    # Local configuration guard, NOT authentication: the Storage API verifies JWT signatures.
    try:
        part=key.split(".")[1]
        claims=json.loads(base64.urlsafe_b64decode(part+"="*(-len(part)%4)))
        if claims.get("role")!="service_role" or claims.get("ref")!=ref:raise ValueError()
    except (ValueError,IndexError,TypeError,AttributeError):
        raise HTTPException(503,"Knowledge Storage requires its project's server-only service role key") from None
    return Storage(base,key)

class Storage:
    def __init__(self,base,key,transport=None):
        self.base=base+"/storage/v1"
        self.headers={"apikey":key,"Authorization":"Bearer "+key}
        self.transport=transport
    def client(self):
        return httpx.Client(headers=self.headers,timeout=httpx.Timeout(30,connect=8),follow_redirects=False,trust_env=False,transport=self.transport)
    def private(self,client):
        response=client.get(self.base+"/bucket/"+BUCKET)
        response.raise_for_status()
        if response.json().get("public") is not False:
            raise HTTPException(503,"Knowledge Storage bucket must be private")
    def object_url(self,path,authenticated=False):
        if not PATH.fullmatch(path):raise HTTPException(503,"Invalid knowledge storage reference")
        return self.base+"/object/"+("authenticated/" if authenticated else "")+BUCKET+"/"+path
    def put(self,path,raw,fmt):
        try:
            with self.client() as client:
                self.private(client)
                response=client.post(self.object_url(path),content=raw,headers={"Content-Type":MIME[fmt],"x-upsert":"false","Cache-Control":"max-age=0"})
                response.raise_for_status()
                self._read(client,path,len(raw),hashlib.sha256(raw).hexdigest())
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):
            raise HTTPException(503,"Private file storage or integrity verification failed") from None
    def _read(self,client,path,size,digest):
        if not 1<=size<=MAX_BYTES:raise HTTPException(503,"Invalid stored file size")
        out=bytearray()
        with client.stream("GET",self.object_url(path,True)) as response:
            response.raise_for_status()
            for chunk in response.iter_bytes(chunk_size=65536):
                out.extend(chunk)
                if len(out)>size:raise HTTPException(503,"Stored file integrity check failed")
        if len(out)!=size or hashlib.sha256(out).hexdigest()!=digest:
            raise HTTPException(503,"Stored file integrity check failed")
        return bytes(out)
    def get(self,path,size,digest):
        try:
            with self.client() as client:
                self.private(client)
                return self._read(client,path,size,digest)
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):
            raise HTTPException(503,"Private file unavailable") from None


    def remove(self,paths):
        """Idempotent private-bucket removal using verified server credentials."""
        if not paths or any(not PATH.fullmatch(path) for path in paths):
            raise HTTPException(503,"Invalid knowledge storage reference")
        try:
            with self.client() as client:
                self.private(client)
                response=client.request("DELETE",self.base+"/object/"+BUCKET,json={"prefixes":paths})
                response.raise_for_status()
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):
            raise HTTPException(503,"Private storage cleanup pending") from None
