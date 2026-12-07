"""Bounded read-only Command Centre population derived from the latest Officer Decision.

No legacy AI alert population, QA simulations, writes, or paid provider calls.
A cap breach returns unavailable totals instead of misleading partial counts.
"""
from collections import Counter
from datetime import date, datetime, timezone
from sqlalchemy import String, cast, func, literal, tuple_
from sqlalchemy.orm import load_only
from fastapi import HTTPException
from .access import allowed
from .models import AuditEvent, CampaignEvidence, MonitoringCampaign, SocialListeningResult, EvidenceAssessment
from .officer_sentiment import OfficerSentimentCorrection
from .socialcrawl import _result_in_scope
from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, INFORMATION_SOURCE_FIELDS
from .inbox_publication_gate import (
    OPERATIONAL_ACTION, is_routing_qa, latest_snapshot_eligibility,
    operational_fields_from_event, operational_completeness, _structured, reputation_sentiment,
)

MAX_CAMPAIGNS = 1000
MAX_REVIEWED_PAIRS = 2000
BATCH = 100
DECISION_ACTION = "GATE1_UNIFIED_OFFICER_DECISION"


def publication_day(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return (dt.astimezone(timezone.utc) if dt.tzinfo else dt).date()
    except (ValueError, TypeError):
        return None


def date_bounds(date_from, date_to):
    try:
        start = date.fromisoformat(date_from) if date_from else None
        end = date.fromisoformat(date_to) if date_to else None
    except ValueError:
        raise HTTPException(422, "Invalid publication date range")
    if start and end and start > end:
        raise HTTPException(422, "Invalid publication date range")
    return start, end


def classify_pair(campaign, source, decision, field_event=None):
    if is_routing_qa(campaign, source):
        return None
    route = latest_snapshot_eligibility(campaign, source, decision)
    if not route["operational_eligibility"]["reputation"]:
        return None
    fields = {}
    if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
        fields = operational_fields_from_event(field_event, source)["fields"]
        route = latest_snapshot_eligibility(
            campaign, source, decision,
            operational_complete=operational_completeness(fields)["complete"])
    jurisdiction = _structured(fields.get("incident_jurisdiction", {}).get("effective"), dict)
    return {"case_key": route["case_key"], "operations": route["operational_eligibility"]["electoral_operations"],
            "province": jurisdiction.get("province") if route["operational_eligibility"]["electoral_operations"] else None}


def unavailable_summary(reason):
    return {"complete": False, "reason": reason, "operations": None, "reputation": None,
            "counting_unit": "CAMPAIGN_SOURCE_PAIR", "paid_provider_called": False}


def latest_pair_rows(db, model, pairs, assessment=False):
    if not pairs:
        return {}
    ordering = (model.assessment_version.desc(), model.id.desc()) if assessment else (model.id.desc(),)
    ranked = (db.query(model.id.label("row_id"), func.row_number().over(
        partition_by=(model.campaign_id, model.result_id), order_by=ordering).label("position"))
        .filter(tuple_(model.campaign_id, model.result_id).in_(pairs)).subquery())
    rows = db.query(model).options(load_only(model.id, model.campaign_id, model.result_id, model.sentiment)).join(
        ranked, model.id == ranked.c.row_id).filter(ranked.c.position == 1).all()
    return {(row.campaign_id, row.result_id): row for row in rows}


def reviewed_summary(db, officer, date_from=None, date_to=None):
    start, end = date_bounds(date_from, date_to)
    candidates = db.query(MonitoringCampaign).options(load_only(
        MonitoringCampaign.id, MonitoringCampaign.name, MonitoringCampaign.status,
        MonitoringCampaign.province, MonitoringCampaign.regency_city,
    )).filter(MonitoringCampaign.status != "DELETED").order_by(MonitoringCampaign.id).limit(MAX_CAMPAIGNS+1).all()
    if len(candidates) > MAX_CAMPAIGNS:
        return unavailable_summary("CAMPAIGN_SCAN_LIMIT")
    campaigns = {c.id:c for c in candidates if c.id != 9 and allowed(officer,c)}
    # Select only pairs with a unified officer decision; group before selecting
    # the latest id so earlier eligible decisions cannot override a revision.
    pairs = []
    if campaigns:
        key = cast(CampaignEvidence.campaign_id, String) + literal(":") + cast(CampaignEvidence.result_id, String)
        pairs = (db.query(CampaignEvidence.campaign_id, CampaignEvidence.result_id,
                         func.max(AuditEvent.id).label("decision_id"))
                 .join(AuditEvent, AuditEvent.subject_id == key)
                 .filter(CampaignEvidence.campaign_id.in_(list(campaigns)),
                         CampaignEvidence.match_method != "WATCHLIST_ACCOUNT",
                         AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                         AuditEvent.action == DECISION_ACTION)
                 .group_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .order_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .limit(MAX_REVIEWED_PAIRS+1).all())
    if len(pairs) > MAX_REVIEWED_PAIRS:
        return unavailable_summary("REVIEWED_PAIR_SCAN_LIMIT")
    operations = reputation = 0
    provinces, operation_days, reputation_days, platforms = Counter(), Counter(), Counter(), Counter()
    sentiments = Counter({k:0 for k in ('POSITIVE','NEUTRAL','NEGATIVE','UNCLASSIFIED')})
    run_scope = {}
    for offset in range(0,len(pairs),BATCH):
        batch = pairs[offset:offset+BATCH]
        sources = {s.id:s for s in db.query(SocialListeningResult).options(load_only(
            *[getattr(SocialListeningResult, name) for name in INFORMATION_SOURCE_FIELDS]
        )).filter(SocialListeningResult.id.in_({p.result_id for p in batch})).all()}
        scoped = []
        for pair in batch:
            source = sources.get(pair.result_id)
            if source is None or is_routing_qa(campaigns[pair.campaign_id],source):
                continue
            if source.run_id not in run_scope:
                run_scope[source.run_id] = _result_in_scope(db,officer,source)
            if not run_scope[source.run_id]:
                continue
            day = publication_day(source.published_at)
            if (start or end) and (day is None or (start and day < start) or (end and day > end)):
                continue
            scoped.append((pair,source,day))
        if not scoped:
            continue
        events = {e.id:e for e in db.query(AuditEvent).options(load_only(
            AuditEvent.id, AuditEvent.changes_json
        )).filter(AuditEvent.id.in_([p.decision_id for p,_,_ in scoped])).all()}
        needs_fields = []
        eligible_pairs = []
        for pair,source,day in scoped:
            route = latest_snapshot_eligibility(campaigns[pair.campaign_id],source,events.get(pair.decision_id))
            if route["operational_eligibility"]["reputation"]:
                eligible_pairs.append((pair.campaign_id,source.id))
                if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
                    needs_fields.append(f"{pair.campaign_id}:{source.id}")
        assessments = latest_pair_rows(db, EvidenceAssessment, eligible_pairs, assessment=True)
        corrections = latest_pair_rows(db, OfficerSentimentCorrection, eligible_pairs)
        fields = {}
        if needs_fields:
            latest = (db.query(func.max(AuditEvent.id).label("event_id"))
                .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                        AuditEvent.action == OPERATIONAL_ACTION,
                        AuditEvent.subject_id.in_(needs_fields))
                .group_by(AuditEvent.subject_id).subquery())
            fields = {e.subject_id:e for e in db.query(AuditEvent).options(load_only(
                AuditEvent.id, AuditEvent.subject_id, AuditEvent.changes_json
            )).join(latest,AuditEvent.id == latest.c.event_id).all()}
        for pair,source,day in scoped:
            item = classify_pair(campaigns[pair.campaign_id],source,events.get(pair.decision_id),
                                 fields.get(f"{pair.campaign_id}:{source.id}"))
            if item is None:
                continue
            reputation += 1
            key = (pair.campaign_id,source.id)
            sentiments[reputation_sentiment(assessments.get(key),corrections.get(key))["label"]] += 1
            platforms[source.platform or "Unclassified"] += 1
            if day:
                reputation_days[day.isoformat()] += 1
            if item["operations"]:
                operations += 1
                provinces[item["province"].strip()] += 1
                if day:
                    operation_days[day.isoformat()] += 1
    return {"complete": True, "counting_unit": "CAMPAIGN_SOURCE_PAIR",
            "publication_date_basis": "SOURCE_PUBLISHED_AT_UTC",
            "operations": {"eligible_cases": operations,
                           "daily": dict(sorted(operation_days.items())),
                           "provinces": dict(provinces)},
            "reputation": {"eligible_cases": reputation,
                           "daily": dict(sorted(reputation_days.items())),
                           "platforms": dict(platforms), "sentiments": dict(sentiments)},
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "date_from": date_from, "date_to": date_to, "paid_provider_called": False}
