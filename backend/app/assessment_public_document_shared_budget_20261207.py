"""Proposed shared fixture-evaluation ledger, not provisioned or wired to a provider.

Requires a trusted backend database connection, READ COMMITTED PostgreSQL,
separately approved private schema and a single database for all participating
workers. No network calls, no schema creation, no source or person records.
"""
import re
import uuid
from sqlalchemy import text

DAILY_LIMIT=2
TOTAL_LIMIT=4
LOCK_ID=18382073
SCHEMA="dev1_document_qa"
TABLE=SCHEMA+".attempts"
HEX64=re.compile(r"^[0-9a-f]{64}$")
MODELS=("gpt-4o-mini","gpt-4o-mini-2024-07-18")

def _check(conn):
    if conn.dialect.name!="postgresql" or conn.get_isolation_level()!="READ COMMITTED":
        raise ValueError("PostgreSQL READ COMMITTED transaction required")

def _remaining(conn):
    _check(conn)
    row=conn.execute(text("SELECT count(*) AS total, count(*) FILTER (WHERE utc_day=(clock_timestamp() AT TIME ZONE 'UTC')::date) AS daily FROM "+TABLE)).mappings().one()
    return {"daily_remaining":max(0,DAILY_LIMIT-row["daily"]),
            "total_remaining":max(0,TOTAL_LIMIT-row["total"])}

def reserve(engine, *, request_digest, dataset_digest, model, split):
    """Commit reservation before a future caller is allowed to dispatch."""
    if (not isinstance(request_digest,str) or not HEX64.fullmatch(request_digest)
            or not isinstance(dataset_digest,str) or not HEX64.fullmatch(dataset_digest)
            or model not in MODELS or split not in ("refine","validation")):
        raise ValueError("Invalid bounded fixture request metadata")
    ident=uuid.uuid4().hex
    with engine.begin() as conn:
        _check(conn)
        conn.execute(text("SELECT pg_advisory_xact_lock(:id)"),{"id":LOCK_ID})
        remaining=_remaining(conn)
        if min(remaining.values())<=0:
            raise PermissionError("Shared fixture request allowance exhausted")
        conn.execute(text("INSERT INTO "+TABLE+" (id,utc_day,request_digest,dataset_digest,model,split,status) VALUES (:id,(clock_timestamp() AT TIME ZONE 'UTC')::date,:req,:data,:model,:split,'RESERVED')"),
            {"id":ident,"req":request_digest,"data":dataset_digest,"model":model,"split":split})
    return ident

def finish(engine, ident, *, status, input_tokens=None, output_tokens=None, response_digest=None):
    if not isinstance(ident,str) or not re.fullmatch(r"[0-9a-f]{32}",ident):
        raise ValueError("Invalid reservation ID")
    if status not in ("COMPLETED","FAILED_OR_UNCERTAIN"):
        raise ValueError("Invalid terminal state")
    for value in (input_tokens,output_tokens):
        if value is not None and (type(value) is not int or not 0<=value<=100000000):
            raise ValueError("Invalid reported token usage")
    if response_digest is not None and (not isinstance(response_digest,str) or not HEX64.fullmatch(response_digest)):
        raise ValueError("Invalid response digest")
    if (status=="COMPLETED")!=(response_digest is not None):
        raise ValueError("Only completed receipts require a response digest")
    with engine.begin() as conn:
        _check(conn)
        row=conn.execute(text("UPDATE "+TABLE+" SET status=:status,input_tokens=:i,output_tokens=:o,response_digest=:digest,finished_at=clock_timestamp() WHERE id=:id AND status='RESERVED'"),
            {"id":ident,"status":status,"i":input_tokens,"o":output_tokens,"digest":response_digest})
        if row.rowcount!=1:
            raise ValueError("Missing or already finalized reservation")
