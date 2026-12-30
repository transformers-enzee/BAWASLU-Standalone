"""Rapid Response: scoped, real evidence monitoring independent of Case Management.

No seed data, provider calls, automated takedowns, or Human Review mutations.
Observation bins use the existing collection timestamps, canonical source identity,
saved sentiment (including officer corrections), and recorded engagement.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import PurePath
from typing import Literal
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, inspect, select, tuple_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, mapped_column, Session

from .access import allowed, has, profile
from .auth import current_user
from .db import Base, get_db
from .models import (AuditEvent, CampaignEvidence, CampaignRun, EvidenceAssessment,
                     MonitoringCampaign, SocialListeningResult, SocialListeningRun, User)
from .case_desk import PriorityOrigin, _priority_sources, priority_catalog, is_coordinator
from .dashboard_filters_v18 import reported_engagement
from .inbox_publication_gate import is_routing_qa
from .officer_sentiment import latest_corrections
from .processing_hints import narrative_anchors, normalize_candidate_signals
from .socialcrawl import _result_in_scope

router = APIRouter(prefix="/api/casework/rapid", tags=["rapid-response"])
H = 3600000
STEP = 2 * H
WIB = timezone(timedelta(hours=7))
KINDS = {
    "Information verification": ("Information verified", "Verification inconclusive", "No further action required"),
    "Public clarification": ("Clarification issued", "Clarification prepared — not yet issued", "No further action required"),
    "Platform report / takedown request": ("Request submitted — confirmation pending", "Content removal confirmed",
        "Content remains available", "Request rejected", "No further action required"),
    "Coordination / referral": ("Responsible unit contacted — response pending", "Responsible unit responded", "No further action required"),
    "Monitoring only": ("Monitoring continued", "No further action required"),
    "Refer for Full Investigation": ("Referral recorded — investigation required",),
}
ROLES = {"National Administrator", "Provincial Administrator", "National Analyst", "Provincial Analyst",
         "Regency/City Officer", "Regency/City Analyst"}
MAX_SCAN = 12000
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
TABLES = ("rapid_response_issues", "rapid_response_events", "rapid_response_reads")
# The production-style DEV2 image intentionally disables startup schema writes.
# Use isolated, non-numeric audit subject IDs in the existing private audit store
# in that mode. Never run DDL during an API request or disable startup protection.
AUDIT_STORE = "RapidResponseMonitoringStore"
AUDIT_READ = "RapidResponseMonitoringReceipt"


class RapidIssue(Base):
    __tablename__ = TABLES[0]
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    source_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # Cached values are not required: the scoped board reconstructs observations from real sources.
    spans_json: Mapped[str] = mapped_column(Text, nullable=False)


class RapidEvent(Base):
    __tablename__ = TABLES[1]
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    issue_id: Mapped[int] = mapped_column(ForeignKey("rapid_response_issues.id"), index=True, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(255), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    response_type: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    outcome: Mapped[str] = mapped_column(String(140), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reference: Mapped[str] = mapped_column(String(350), default="", nullable=False)
    pending: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    attachment_name: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    attachment_b64: Mapped[str] = mapped_column(Text, default="", nullable=False)


class RapidRead(Base):
    __tablename__ = TABLES[2]
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    alert_id: Mapped[str] = mapped_column(String(120), nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "alert_id", name="uq_rapid_alert_user"),)


def protect_rapid_tables(engine):
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
            conn.execute(text(f"REVOKE ALL ON {table} FROM PUBLIC"))
            for role in ("anon", "authenticated"):
                if conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname=:role"), {"role": role}).scalar():
                    conn.execute(text(f"REVOKE ALL ON {table} FROM {role}"))


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ms(value):
    if value is None:
        return None
    return int(value.replace(tzinfo=timezone.utc).timestamp() * 1000) if value.tzinfo is None else int(value.timestamp() * 1000)


def dt(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).replace(tzinfo=None)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def parse(value, default):
    try:
        result = json.loads(value or "")
        return result if isinstance(result, type(default)) else default
    except (TypeError, ValueError):
        return default


def require(p, write=False):
    if p.get("read_only_demo") or not has(p, "view_intelligence") or (write and not can_write(p)):
        raise HTTPException(403, "Rapid Response is not available in your authorization scope.")


def audit_storage(db):
    # Select once per request. A protected startup is not an authorization
    # restriction. Prefer existing dedicated storage if already provisioned;
    # otherwise use the existing audit store without any schema writes.
    # Once audit-backed records exist, preserve that storage across later
    # startup configuration changes instead of silently hiding saved monitors.
    key="rapid_response_audit_storage"
    if key not in db.info:
        exists = db.query(AuditEvent.id).filter_by(subject_type=AUDIT_STORE,action="CREATE").first() is not None
        db.info[key] = exists or not all(inspect(db.connection()).has_table(name) for name in TABLES)
    return db.info[key]

def can_write(p):
    return p.get("role") in ROLES and has(p, "view_intelligence") and has(p, "add_intelligence")


def issue_ref(issue):
    return f"RR-{issue.created_at.replace(tzinfo=timezone.utc).astimezone(WIB).year}-{issue.id:03d}"


def _audit_rows(db, action=None):
    q = db.query(AuditEvent).filter_by(subject_type=AUDIT_STORE)
    return q.filter_by(action=action) if action else q


def _audit_issue(db, root):
    meta = parse(root.changes_json, {})
    # Only our tagged, versioned records can be interpreted as monitoring.
    if meta.get("schema") != 1:
        raise HTTPException(503, "Monitoring storage needs review.")
    issue = SimpleNamespace(id=root.id, source_key=meta["source_key"],
        source_json=meta["source_json"], created_by=int(root.actor_id),
        created_at=dt(meta["created_at"]), spans_json=meta["spans_json"],
        archived=False, closed_at=None, closed_reason="", version=1, audit_store=True)
    state = _audit_rows(db,"STATE").filter_by(subject_id=issue_ref(issue)).order_by(AuditEvent.id.desc()).first()
    if state:
        values = parse(state.changes_json,{})
        issue.version = values["version"]
        issue.archived = values["archived"]
        issue.closed_at = dt(values["closed_at"]) if values.get("closed_at") is not None else None
        issue.closed_reason = values["closed_reason"]
        issue.spans_json = values["spans_json"]
    return issue


def _stored_issues(db):
    if audit_storage(db):
        return [_audit_issue(db,r) for r in _audit_rows(db,"CREATE").order_by(AuditEvent.id.desc()).all()]
    return db.query(RapidIssue).order_by(RapidIssue.id.desc()).all()


def _create_issue(db, p, user, source_key, meta, now):
    spans = dump([[ms(now)-168*H,None]])
    if audit_storage(db):
        # Unique external_id and source-row locks make repeated starts idempotent
        # without creating or modifying any tables, indices, or schema.
        row = AuditEvent(subject_type=AUDIT_STORE,subject_id="RR-SOURCE-"+source_key,
            action="CREATE",external_id="rapid-monitor:"+source_key,actor_id=str(user.id),
            actor_name=p.get("name",""),occurred_at=now.replace(tzinfo=timezone.utc).isoformat(),
            changes_json=dump({"schema":1,"source_key":source_key,"source_json":dump(meta),
                               "created_at":ms(now),"spans_json":spans}))
        db.add(row);db.flush()
        return _audit_issue(db,row)
    issue = RapidIssue(source_key=source_key,source_json=dump(meta),created_by=user.id,
                       created_at=now,spans_json=spans,archived=False,version=1)
    db.add(issue);db.flush()
    return issue


def _save_issue(db,p,user,issue):
    if not getattr(issue,"audit_store",False):
        return
    # Append only, protected by the locked creation record and unique version.
    ref=issue_ref(issue)
    db.add(AuditEvent(subject_type=AUDIT_STORE,subject_id=ref,action="STATE",
        external_id=f"rapid-state:{ref}:{issue.version}",actor_id=str(user.id),
        actor_name=p.get("name",""),occurred_at=utcnow().replace(tzinfo=timezone.utc).isoformat(),
        changes_json=dump({"version":issue.version,"archived":issue.archived,
            "closed_at":ms(issue.closed_at),"closed_reason":issue.closed_reason,
            "spans_json":issue.spans_json})))


def _audit_event(row, include_document=False):
    v=parse(row.changes_json,{})
    return SimpleNamespace(id=row.id,kind=v["kind"],response_type=v.get("response_type",""),
        outcome=v.get("outcome",""),notes=v.get("notes",""),reference=v.get("reference",""),
        actor_name=row.actor_name,at=dt(v["at"]),pending=bool(v.get("pending",False)),
        attachment_name=v.get("attachment_name",""),
        attachment_b64=v.get("attachment_b64","") if include_document else "")


def _issue_events(db,issue):
    if getattr(issue,"audit_store",False):
        return [_audit_event(r) for r in _audit_rows(db,"EVENT").filter_by(subject_id=issue_ref(issue)).order_by(AuditEvent.id).all()]
    return db.query(RapidEvent).filter_by(issue_id=issue.id).order_by(RapidEvent.id).all()


def _read_ids(db,user):
    if audit_storage(db):
        return [parse(r.changes_json,{}).get("alert_id","") for r in
                db.query(AuditEvent).filter_by(subject_type=AUDIT_READ,action="READ",subject_id=f"RR-USER-{user.id}",actor_id=str(user.id)).all()]
    return [r.alert_id for r in db.query(RapidRead).filter_by(user_id=user.id).all()]


def key_for_origin(origin):
    return hashlib.sha256(dump(origin.model_dump(mode="json")).encode()).hexdigest()


def source_pair(db, p, cid, rid):
    campaign = db.get(MonitoringCampaign, cid)
    source = db.get(SocialListeningResult, rid)
    if not campaign or not source or not allowed(p, campaign) or not _result_in_scope(db, p, source):
        return None
    if is_routing_qa(campaign, source) or not db.query(CampaignEvidence.id).filter_by(campaign_id=cid, result_id=rid).first():
        return None
    return campaign, source


def anchor_pairs(meta):
    return [(int(c), int(r)) for c, r in meta.get("pairs", [])]


def authorized_issue(db, p, issue):
    meta = parse(issue.source_json, {})
    pairs = anchor_pairs(meta)
    # Every cited anchor must remain visible. Never disclose partial title/context
    # of a national issue to a region that cannot see all its source evidence.
    return bool(pairs and all(source_pair(db, p, c, r) for c, r in pairs))


def visible_issues(db, p):
    require(p)
    return [issue for issue in _stored_issues(db) if authorized_issue(db,p,issue)]


def get_issue(db, p, ref, lock=False):
    if not re.fullmatch(r"RR-\d{4}-\d{3,}", ref):
        raise HTTPException(404, "Monitoring issue not found")
    id_ = int(ref.rsplit("-", 1)[-1])
    if audit_storage(db):
        q = _audit_rows(db,"CREATE").filter_by(id=id_)
        root = (q.with_for_update() if lock else q).one_or_none()
        issue = _audit_issue(db,root) if root else None
    else:
        q = db.query(RapidIssue).filter_by(id=id_)
        issue = (q.with_for_update() if lock else q).one_or_none()
    if not issue or issue_ref(issue) != ref or not authorized_issue(db, p, issue):
        raise HTTPException(404, "Monitoring issue not found")
    return issue


def location_label(sources):
    locations = sorted({s.get("verified_province") for s in sources if s.get("verified_province")})
    return " · ".join(locations) if locations and all(s.get("verified_province") for s in sources) else "Location not established"


def en(value):
    return value.get("en", "") if isinstance(value, dict) else str(value or "")


def evidence_view(db, p, cid, rid, review_required):
    pair = source_pair(db, p, cid, rid)
    if not pair:
        return None
    _, post = pair
    return {"id": f"{cid}:{rid}", "title": " ".join((post.text_content or "Source record").split())[:170],
            "text": (post.text_content or "")[:1500], "url": post.canonical_url or "",
            "review": "Verification needed" if review_required else "Source captured"}


def fingerprint(post):
    # Multiple campaign links to the same source post are one mention.
    from urllib.parse import urlsplit
    raw = str(post.canonical_url or "").strip()
    if raw:
        try:
            url = urlsplit(raw)
            if url.hostname and url.scheme in ("http", "https"):
                return (post.platform.casefold(), "url", url.hostname.casefold(), url.path.rstrip("/"), url.query)
        except ValueError:
            pass
    if post.provider_result_id:
        return (post.platform.casefold(), "provider", post.provider, post.provider_result_id)
    return ("record", post.id)


def signatures(post, assessment):
    # Only existing explicit saved relevance + recurring narrative cues, plus
    # saved topics and candidate identity. Never label a record as related using
    # a broad campaign name alone. Matches are provisional discussion matches.
    anchors = set(narrative_anchors(post.text_content))
    topics = {str(t).strip().casefold() for t in parse(assessment.topic_labels_json, []) if isinstance(t, str)} if assessment else set()
    topics -= {"electoral operations", "bawaslu reputation"}
    candidates = {x.casefold() for x in normalize_candidate_signals(parse(assessment.candidate_signals_json, []))} if assessment else set()
    return anchors, topics, candidates


def latest_assessments(db, pairs):
    if not pairs:
        return {}
    result = {}
    # PostgreSQL and SQLite have finite parameter counts; bound queries per chunk.
    keys = list(pairs)
    for i in range(0, len(keys), 300):
        for a in db.query(EvidenceAssessment).filter(
            tuple_(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id).in_(keys[i:i+300])
        ).order_by(EvidenceAssessment.assessment_version.desc(), EvidenceAssessment.id.desc()).all():
            result.setdefault((a.campaign_id, a.result_id), a)
    return result


def scoped_rows(db, p, campaign_ids, earliest, latest):
    # Bounds fail closed instead of treating an incomplete scan as zero activity.
    rows = db.query(CampaignEvidence.campaign_id, SocialListeningResult).join(
        SocialListeningResult, SocialListeningResult.id == CampaignEvidence.result_id
    ).filter(CampaignEvidence.campaign_id.in_(campaign_ids),
             SocialListeningResult.collected_at >= earliest, SocialListeningResult.collected_at < latest
    ).order_by(SocialListeningResult.collected_at, SocialListeningResult.id).limit(MAX_SCAN + 1).all()
    if len(rows) > MAX_SCAN:
        raise HTTPException(503, "Monitoring source scan is too large; no incomplete counts are shown.")
    campaigns = {c.id: c for c in db.query(MonitoringCampaign).filter(MonitoringCampaign.id.in_(campaign_ids))}
    return [(cid, post) for cid, post in rows if cid in campaigns and allowed(p, campaigns[cid])
            and _result_in_scope(db, p, post) and not is_routing_qa(campaigns[cid], post)]


def related(post, assessment, anchor_rules, domain):
    if not assessment or str(assessment.relevance_label).upper() not in ("RELEVANT", "HIGHLY_RELEVANT"):
        return False
    anchors, topics, candidates = signatures(post, assessment)
    for a, t, c in anchor_rules:
        # A narrow recurring cue and a saved specific topic must overlap.
        # Candidate monitoring additionally requires common named candidate.
        if a & anchors and t & topics and (domain != "candidate" or bool(c & candidates)):
            return True
    return False


def within_spans(t, spans):
    return any(start <= t and (end is None or t < end) for start, end in spans)


def observation_series(db, p, issue, meta, now, events):
    pairs = anchor_pairs(meta)
    cids = sorted({c for c, _ in pairs})
    # Keep before/after comparison possible for an older response as well as the
    # visible seven-day chart. No data outside the actual monitoring spans.
    response_times = [ms(ev.at) for ev in events if ev.kind == "response"]
    earliest = min([now - 168*H] + [t - STEP for t in response_times])
    spans = parse(issue.spans_json, [])
    if not cids or not spans:
        return []
    earliest = max(earliest - STEP, spans[0][0])
    seeds = [(cid, db.get(SocialListeningResult, rid)) for cid, rid in pairs]
    seeds = [(cid, post) for cid, post in seeds if post is not None]
    seed_assessments = latest_assessments(db, set(pairs))
    rules = defaultdict(list)
    exact = defaultdict(set)
    for cid, post in seeds:
        exact[cid].add(fingerprint(post))
        if post.text_content:
            exact[cid].add(("text", hashlib.sha256(" ".join(post.text_content.casefold().split()).encode()).hexdigest()))
        rules[cid].append(signatures(post, seed_assessments.get((cid, post.id))))
    rows = scoped_rows(db, p, cids, dt(earliest), dt(now))
    origin_scope = meta.get("scope")
    if origin_scope:
        rows = [(cid, post) for cid, post in rows if _result_in_scope(db, origin_scope, post)]
    assessments = latest_assessments(db, {(cid, post.id) for cid, post in rows})
    matched = []
    for cid, post in rows:
        t = ms(post.collected_at)
        if t is None or not within_spans(t, spans):
            continue
        duplicate_text = ("text", hashlib.sha256(" ".join((post.text_content or "").casefold().split()).encode()).hexdigest())
        if ((cid, post.id) in pairs or fingerprint(post) in exact[cid] or duplicate_text in exact[cid]
                or related(post, assessments.get((cid, post.id)), rules[cid], meta.get("domain"))):
            matched.append((cid, post, t))
    corrections = {}
    keys = [(cid, post.id) for cid, post, _ in matched]
    for i in range(0, len(keys), 300):
        corrections.update(latest_corrections(db, keys[i:i+300]))
    # Deduplicate actual source identity across campaigns and re-collections in
    # this scan: keep the earliest observed collection, not repeated engagement.
    seen = set()
    bins = {}
    for cid, post, t in matched:
        ident = fingerprint(post)
        if ident in seen:
            continue
        seen.add(ident)
        end = (t // STEP + 1) * STEP
        if end > now:
            continue
        bucket = bins.setdefault(end, {"t": end, "m": 0, "g": None, "g_count": 0,
                                      "sentiment": {"positive": 0, "neutral": 0, "negative": 0}})
        bucket["m"] += 1
        g = reported_engagement(post.engagement_json)
        if g is not None:
            bucket["g"] = (bucket["g"] or 0) + g
            bucket["g_count"] += 1
        a = assessments.get((cid, post.id))
        correction = corrections.get((cid, post.id))
        label = str(correction.sentiment if correction else a.sentiment if a else "").casefold()
        if label in bucket["sentiment"]:
            bucket["sentiment"][label] += 1
    # A zero is only recorded after actual completed collection in all anchored
    # campaigns, and only if the entire window was within an observation span.
    # Regional query runs with an incompatible scope never establish zero.
    successful = defaultdict(set)
    runs = db.query(CampaignRun, SocialListeningRun).join(
        SocialListeningRun, SocialListeningRun.id == CampaignRun.social_listening_run_id
    ).filter(CampaignRun.campaign_id.in_(cids), CampaignRun.created_at >= dt(earliest),
             CampaignRun.created_at < dt(now), SocialListeningRun.status == "COMPLETED").all()
    for link, run in runs:
        t = ms(link.created_at)
        if t is None:
            continue
        # _result_in_scope requires only a run_id; avoid pretending a nationwide
        # provider collection was scoped to a province.
        run_scope = type("RunScope", (), {"run_id": run.id})()
        if not _result_in_scope(db, p, run_scope) or (origin_scope and not _result_in_scope(db, origin_scope, run_scope)):
            continue
        if not run.cached and within_spans(t, spans):
            successful[(t // STEP + 1) * STEP].add(link.campaign_id)
    for t, campaigns in successful.items():
        if t <= now and campaigns == set(cids) and any(start <= t-STEP and (end is None or t <= end) for start, end in spans):
            bins.setdefault(t, {"t": t, "m": 0, "g": 0, "g_count": 0,
                                "sentiment": {"positive": 0, "neutral": 0, "negative": 0}})
    return [bins[k] for k in sorted(bins)]


def trend(series):
    a = series[-6:]
    if len(a) < 6 or any(y["t"]-x["t"] != STEP for x, y in zip(a, a[1:])):
        return "new"
    prev = sum(x["m"] for x in a[:3])
    recent = sum(x["m"] for x in a[3:])
    change = 100*(recent-prev)/prev if prev else None
    if recent-prev >= 6 and (change is None or change >= 25):
        return "rise"
    if prev-recent >= 6 and change is not None and change <= -25:
        return "cool"
    return "steady"


def alert_rows(issue, series):
    ref = issue_ref(issue)
    detected = ms(issue.created_at)
    alerts = [{"id": f"{ref}-new", "at": detected, "message": "New signal detected"}]
    prev = "new"
    for i, row in enumerate(series):
        label = trend(series[:i+1])
        if row["t"] >= detected and label != prev and label in ("rise", "cool"):
            alerts.append({"id": f"{ref}-{label}-{row['t']}", "at": row["t"],
                           "message": "Rising activity detected" if label=="rise" else "Activity decreasing"})
        prev = label
    return alerts


def event_view(ev):
    return {"id": ev.id, "kind": ev.kind, "type": ev.response_type, "outcome": ev.outcome, "notes": ev.notes,
            "ref": ev.reference, "actor": ev.actor_name, "at": ms(ev.at), "pending": ev.pending,
            "attachment": ev.attachment_name}


def serialize_issue(db, p, issue, now):
    meta = parse(issue.source_json, {})
    events = _issue_events(db,issue)
    metrics_error = ""
    try:
        series = observation_series(db, p, issue, meta, now, events)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        series=[];metrics_error=str(exc.detail)
    ref = issue_ref(issue)
    source = {k: meta[k] for k in ("domain", "location", "topic", "title", "summary", "recommendation", "related") if k in meta}
    source["key"] = issue.source_key
    source["evidence"] = [v for c, r in anchor_pairs(meta)
                          if (v := evidence_view(db, p, c, r, meta.get("review_required", {}).get(f"{c}:{r}", True)))]
    return {"id": ref, "sourceKey": issue.source_key, "source": source, "detectedAt": ms(issue.created_at),
            "archived": issue.archived, "closedAt": ms(issue.closed_at), "closedReason": issue.closed_reason,
            "records": [event_view(ev) for ev in events if ev.kind in ("response", "outcome")],
            "history": [{"label": "Monitoring ended" if ev.kind == "end" else "Monitoring resumed",
                         "actor": ev.actor_name, "at": ms(ev.at), "note": ev.notes}
                        for ev in events if ev.kind in ("end", "resume")],
            "series": series, "metrics_error":metrics_error, "alerts": alert_rows(issue, series), "version": issue.version}


def scope_label(p):
    return p.get("regency_city") or p.get("province") or p.get("geographic_scope") or "Authorized scope"


@router.get("/count")
def count(user: User=Depends(current_user), db: Session=Depends(get_db)):
    p = profile(db, user)
    return {"active": sum(not r.archived for r in visible_issues(db, p))}


@router.get("/board")
def board(user: User=Depends(current_user), db: Session=Depends(get_db)):
    p = profile(db, user)
    now = ms(utcnow()) // STEP * STEP
    items = [serialize_issue(db, p, r, now) for r in visible_issues(db, p)]
    reads = _read_ids(db,user)
    return {"items": items, "now": now, "reads": reads, "scope": scope_label(p),
            "coordinator": is_coordinator(p), "can_write": can_write(p), "actor": p.get("name")}


@router.get("/catalog/{domain}")
def catalog(domain: Literal["electoral", "reputation", "candidate"], user: User=Depends(current_user), db: Session=Depends(get_db)):
    p = profile(db, user); require(p, True)
    rows = priority_catalog(db, p, domain)["priorities"]
    existing=visible_issues(db,p)
    result = []
    for row in rows:
        if row.get("scope_blocked") or not row.get("sources"):
            continue
        origin = PriorityOrigin.model_validate(row["origin"])
        existing_ref=None
        row_keys={str(r.get("key")) for r in row.get("sources",[])}
        for issue in existing:
            m=parse(issue.source_json,{})
            if m.get("title")!=en(row["title"]) or m.get("domain")!=("bawaslu" if domain=="reputation" else domain):
                continue
            ids={str(r) if domain=="candidate" else f"{c}:{r}" for c,r in anchor_pairs(m)}
            if row_keys & ids:
                existing_ref=issue_ref(issue);break
        result.append({"key": key_for_origin(origin), "origin": origin.model_dump(), "existing_id":existing_ref,
                       "title": en(row["title"]), "topic": "Priority Action",
                       "domain": "bawaslu" if domain == "reputation" else domain,
                       "location": " · ".join(row["locations"]) if row.get("locations") else "Location not established"})
    return {"sources": result}


class StartBody(BaseModel):
    origin: PriorityOrigin


def _event(db, p, user, issue, kind, **fields):
    if getattr(issue,"audit_store",False):
        now=utcnow()
        row=AuditEvent(subject_type=AUDIT_STORE,subject_id=issue_ref(issue),action="EVENT",
            actor_id=str(user.id),actor_name=p.get("name",""),
            occurred_at=now.replace(tzinfo=timezone.utc).isoformat(),
            changes_json=dump({"version":issue.version,"kind":kind,"at":ms(now),**fields}))
        db.add(row)
        return row
    row = RapidEvent(issue_id=issue.id, actor_id=user.id, actor_name=p.get("name", ""), at=utcnow(), kind=kind, **fields)
    db.add(row)
    db.add(AuditEvent(subject_type="RapidResponseIssue", subject_id=issue_ref(issue), action="RAPID_" + kind.upper(),
                      actor_id=str(user.id), actor_name=p.get("name", ""),
                      changes_json=dump({"version": issue.version, "kind": kind,
                                         "outcome": fields.get("outcome", ""), "notes": fields.get("notes", "")}),
                      occurred_at=utcnow().replace(tzinfo=timezone.utc).isoformat()))
    return row


@router.post("/issues")
def start(body: StartBody, user: User=Depends(current_user), db: Session=Depends(get_db)):
    p = profile(db, user); require(p, True)
    sources, ref, card = _priority_sources(db, p, body.origin, [], list_eligible=True)
    pairs = sorted({(int(s["campaign_id"]), int(s["source_id"])) for s in sources
                    if source_pair(db, p, int(s["campaign_id"]), int(s["source_id"]))})
    if not pairs:
        raise HTTPException(422, "No authorized evidence is available for this priority action.")
    # Source row lock serializes identical or revised priority requests sharing evidence.
    db.query(SocialListeningResult.id).filter(SocialListeningResult.id.in_([r for c,r in pairs])).order_by(SocialListeningResult.id).with_for_update().all()
    title = ref["title_en"]
    domain = "bawaslu" if body.origin.domain == "reputation" else body.origin.domain
    source_key = hashlib.sha256(dump([domain, title, pairs]).encode()).hexdigest()
    for issue in _stored_issues(db):
        meta = parse(issue.source_json, {})
        if issue.source_key == source_key or (meta.get("domain") == domain and meta.get("title") == title and set(anchor_pairs(meta)) & set(pairs)):
            if not authorized_issue(db, p, issue):
                raise HTTPException(409, "An existing monitoring issue covers this priority.")
            return {"id": issue_ref(issue), "existing": True}
    now = utcnow()
    meta = {"domain": domain, "title": title, "topic": "Priority Action",
            "scope": {k:p.get(k) for k in ("geographic_scope","province","province_code","regency_city","regency_city_code")},
            "summary": en(card.get("intelligence")) or en(card.get("why")) or "",
            "recommendation": "\n".join(en(a) for a in card.get("actions", []) if en(a)),
            "location": location_label(sources), "pairs": pairs, "related": body.origin.model_dump(),
            "review_required": {f'{s["campaign_id"]}:{s["source_id"]}': bool(s.get("review_required")) for s in sources}}
    # Initial historical observation window is real saved evidence only.
    try:
        issue = _create_issue(db,p,user,source_key,meta,now)
        _event(db,p,user,issue,"start")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Monitoring already exists; refresh the issue list.")
    return {"id": issue_ref(issue), "existing": False}


class ActionBody(BaseModel):
    action: Literal["response", "outcome", "end", "resume"]
    version: int = Field(ge=1)
    response_type: str = Field(default="", max_length=80)
    outcome: str = Field(default="", max_length=140)
    notes: str = Field(default="", max_length=1600)
    reference: str = Field(default="", max_length=350)
    close: bool = False
    attachment_name: str = Field(default="", max_length=180)
    attachment_b64: str = Field(default="", max_length=(MAX_DOCUMENT_BYTES * 4 // 3 + 8))


def validated_document(body):
    name = re.sub(r'[^\w.() -]', "_", PurePath(body.attachment_name.replace("\\", "/")).name)[:180]
    if not body.attachment_b64:
        if name:
            raise HTTPException(422, "Supporting document is missing.")
        return "", ""
    try:
        raw = base64.b64decode(body.attachment_b64, validate=True)
    except (ValueError, binascii.Error):
        raise HTTPException(422, "Invalid supporting document.")
    suffix = name.rsplit(".",1)[-1].casefold()
    if not raw or len(raw)>MAX_DOCUMENT_BYTES or suffix not in {"pdf","doc","docx","txt","png","jpg","jpeg"}:
        raise HTTPException(422, "Choose an allowed document up to 2 MB.")
    return name, body.attachment_b64


def waiting(outcome):
    return bool(re.search("pending|not yet issued", outcome, re.I))


def archive(db,p,user,issue,notes):
    now = utcnow()
    spans = parse(issue.spans_json, [])
    spans[-1][1] = ms(now)
    issue.spans_json = dump(spans); issue.archived=True; issue.closed_at=now; issue.closed_reason=notes
    _event(db,p,user,issue,"end",notes=notes)


@router.post("/issues/{ref}/action")
def act(ref: str, body: ActionBody, user: User=Depends(current_user), db: Session=Depends(get_db)):
    p=profile(db,user); require(p,True)
    issue=get_issue(db,p,ref,lock=True)
    if issue.version!=body.version:
        raise HTTPException(409,"Monitoring changed. Refresh the issue and retry.")
    if getattr(issue,"audit_store",False):
        last=next((e for e in reversed(_issue_events(db,issue)) if e.kind in ("response","outcome")),None)
    else:
        last=db.query(RapidEvent).filter(RapidEvent.issue_id==issue.id,RapidEvent.kind.in_(("response","outcome"))).order_by(RapidEvent.id.desc()).first()
    if (body.action=="resume") != issue.archived:
        raise HTTPException(409,"This action is unavailable for the current monitoring state.")
    notes=body.notes.strip()
    if body.action!="resume" and not notes:
        raise HTTPException(422,"Enter brief notes or findings.")
    issue.version += 1
    if body.action=="resume":
        spans=parse(issue.spans_json,[]);spans.append([ms(utcnow()),None])
        issue.spans_json=dump(spans);issue.archived=False;issue.closed_at=None;issue.closed_reason=""
        _event(db,p,user,issue,"resume",notes="Observation restarted; data gaps during the ended period are retained.")
    elif body.action=="end":
        if last and last.pending:
            raise HTTPException(422,"Record the outstanding external outcome before ending monitoring.")
        archive(db,p,user,issue,notes)
    else:
        if body.action=="outcome" and not (last and last.pending):
            raise HTTPException(409,"There is no pending external outcome to update.")
        if body.action=="response" and last and last.pending:
            raise HTTPException(409,"Update the outstanding external outcome before recording another response.")
        type_=last.response_type if body.action=="outcome" else body.response_type
        if type_ not in KINDS or body.outcome not in KINDS[type_]:
            raise HTTPException(422,"Choose a valid response and outcome.")
        ref_text=body.reference.strip()
        if body.outcome=="Content removal confirmed" and not ref_text:
            raise HTTPException(422,"Enter the confirmation reference before recording a removal as confirmed.")
        pending=waiting(body.outcome)
        if body.close and pending:
            raise HTTPException(422,"An outstanding external outcome cannot be archived.")
        name,data=validated_document(body)
        _event(db,p,user,issue,body.action,response_type=type_,outcome=body.outcome,notes=notes,
               reference=ref_text,pending=pending,attachment_name=name,attachment_b64=data)
        if body.close:
            archive(db,p,user,issue,notes)
    _save_issue(db,p,user,issue)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Monitoring changed. Refresh the issue and retry.")
    return {"id":issue_ref(issue),"version":issue.version}


@router.get("/issues/{ref}/documents/{event_id}")
def download(ref: str, event_id: int, user: User=Depends(current_user), db: Session=Depends(get_db)):
    p=profile(db,user);require(p);issue=get_issue(db,p,ref)
    if getattr(issue,"audit_store",False):
        row=_audit_rows(db,"EVENT").filter_by(subject_id=ref,id=event_id).one_or_none()
        ev=_audit_event(row,include_document=True) if row else None
    else:
        ev=db.query(RapidEvent).filter_by(issue_id=issue.id,id=event_id).one_or_none()
    if not ev or not ev.attachment_b64:
        raise HTTPException(404,"Document not found")
    name=re.sub(r"[^A-Za-z0-9.() _-]", "_", ev.attachment_name)
    return Response(base64.b64decode(ev.attachment_b64), media_type="application/octet-stream",
                    headers={"Content-Disposition":f'attachment; filename="{name}"',"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})


class ReadBody(BaseModel):
    ids: list[str] = Field(max_length=300)


@router.post("/notifications/read")
def mark_read(body: ReadBody, user: User=Depends(current_user), db: Session=Depends(get_db)):
    p=profile(db,user);require(p)
    allowed_refs={issue_ref(i) for i in visible_issues(db,p)}
    valid={a for a in body.ids if len(a)<=120 and any(a.startswith(ref+"-") for ref in allowed_refs)}
    existing=set(_read_ids(db,user))
    for a in valid-existing:
        if audit_storage(db):
            key=hashlib.sha256(f"{user.id}:{a}".encode()).hexdigest()
            db.add(AuditEvent(subject_type=AUDIT_READ,subject_id=f"RR-USER-{user.id}",action="READ",
                external_id="rapid-read:"+key,actor_id=str(user.id),actor_name=p.get("name",""),
                changes_json=dump({"alert_id":a}),occurred_at=utcnow().replace(tzinfo=timezone.utc).isoformat()))
        else:
            db.add(RapidRead(user_id=user.id,alert_id=a))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return {"ok":True}
