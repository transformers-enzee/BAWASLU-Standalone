"""Isolated draft registry snapshot store. No live assessment or API integration.
Caller supplies a SQLAlchemy connection and explicitly provisions the review table.
No personal data, approved or active state, automatic migration or network access.
"""
import hashlib
import json
from datetime import date
from pathlib import Path
from sqlalchemy import MetaData, Table, Column, String, Text, CheckConstraint, select, insert
from .assessment_reference_review_20261207 import load_review_catalog

SNAPSHOT_VERSION = "20261207-draft.3"
STATUS = "DRAFT_NOT_APPROVED"

def snapshot_table(schema=None):
    return Table("dev1_reference_review_snapshots", MetaData(), 
        Column("version", String(64), primary_key=True),
        Column("status", String(32), nullable=False),
        Column("digest", String(64), nullable=False),
        Column("payload", Text, nullable=False),
        CheckConstraint("status = 'DRAFT_NOT_APPROVED'", name="ck_dev1_reference_draft_only"),
        schema=schema)

def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)

def digest_text(payload):
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

def load_historical_schedules():
    data = json.loads(Path(__file__).with_name("assessment_election_schedules_draft_20261207.json").read_text(encoding="utf-8"))
    if data.get("active") is not False:
        raise ValueError("Historical draft only")
    seen = set()
    for row in data["records"]:
        key = (row["election_id"],row["id"])
        if key in seen or row["election_id"] not in ("PEMILU-2024","PILKADA-2024"):
            raise ValueError("Invalid schedule identity")
        seen.add(key)
        if date.fromisoformat(row["start_date"]) > date.fromisoformat(row["end_date"]):
            raise ValueError("Invalid schedule range")
        if row["status"] != "DRAFT_HISTORICAL_REFERENCE" or not row["source_url"].startswith("https://jdih.kpu.go.id/"):
            raise ValueError("Unapproved source contract")
    return data

def geographic_inventory():
    data = json.loads(Path(__file__).with_name("regions.json").read_text(encoding="utf-8"))
    provinces = [str(x["code"]) for x in data["provinces"]]
    cities = [str(x["code"]) for x in data["regencies"]]
    parents = set(provinces)
    if len(parents) != len(provinces) or len(set(cities)) != len(cities):
        raise ValueError("Duplicate administrative code")
    if any(str(x["province_code"]) not in parents for x in data["regencies"]):
        raise ValueError("Invalid administrative hierarchy")
    return {"province_count":len(provinces),"regency_city_count":len(cities),
            "source":"backend/app/regions.json","source_digest":digest_text(canonical_json(data)),
            "status":"EXISTING_DATASET_SOURCE_APPROVAL_PENDING"}

def build_review_snapshot():
    # Reuse previous catalog unchanged. Geography is an inventory pointer, not a new canonical dataset.
    return {"version":SNAPSHOT_VERSION,"status":STATUS,"active":False,
            "catalog":load_review_catalog(),"historical_schedules":load_historical_schedules(),
            "geographic_inventory":geographic_inventory()}

def _checked(payload):
    value=json.loads(payload)
    if value.get("status") != STATUS or value.get("active") is not False or not isinstance(value.get("version"),str):
        raise ValueError("Only inactive draft snapshots accepted")
    return value

def save_review_snapshot(connection, table):
    # Only the bundled content is accepted. No arbitrary caller-provided records.
    obj=build_review_snapshot()
    payload=canonical_json(obj)
    digest=digest_text(payload)
    version=obj["version"]
    existing=connection.execute(select(table).where(table.c.version==version)).mappings().one_or_none()
    if existing is not None:
        if existing["digest"] != digest or existing["payload"] != payload or existing["status"] != STATUS:
            raise ValueError("Immutable version conflict")
        return digest
    connection.execute(insert(table).values(version=version,status=STATUS,digest=digest,payload=payload))
    return digest

def read_review_snapshot(connection, table, version):
    row=connection.execute(select(table).where(table.c.version==version)).mappings().one_or_none()
    if row is None:
        return None
    if row["status"]!=STATUS or digest_text(row["payload"])!=row["digest"]:
        raise ValueError("Snapshot integrity failure")
    obj=_checked(row["payload"])
    if obj["version"]!=version:
        raise ValueError("Version mismatch")
    return obj
