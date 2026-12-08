"""Bounded read-only Command Centre: saved relevant assessments plus Officer Decisions.

Direct monitoring reuses the legacy Inbox assessment population, never bypasses
review-required signals, and never labels AI-only records as reviewed cases.
No QA simulations, writes, or paid provider calls.
A cap breach returns unavailable totals instead of misleading partial counts.
"""
from collections import Counter
from datetime import date, datetime, timezone
from sqlalchemy import String, cast, func, literal, tuple_, and_, or_
from sqlalchemy.orm import load_only, aliased
from fastapi import HTTPException
from .access import allowed
from .models import AuditEvent, CampaignEvidence, MonitoringCampaign, SocialListeningResult, EvidenceAssessment, EvidenceReview
from .officer_sentiment import OfficerSentimentCorrection
from .socialcrawl import _result_in_scope
from .inbox_gate_integrity import GATE1_AUDIT_SUBJECT, INFORMATION_SOURCE_FIELDS, review_projection
from .intelligence_assessment_v11 import project_assessment, PRELIMINARY_MODELS
from .inbox_gate1_attention_v1882 import attention_reasons
from .inbox_radar import _normalized_platform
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


def direct_intelligence(campaign, source, assessment, *, decision_exists=False,
                        review_state=None, legacy_flag=None):
    """Reuse saved relevance and topic routing; do not bypass human review.

    Any unified decision (including stale or pending) takes precedence over
    AI-only monitoring. Legacy flags requiring examination also block direct
    routing. Existing V1.1 screening remains the conservative compatibility gate
    until the coordinated two-layer assessment contract is activated.
    """
    if decision_exists or assessment is None or is_routing_qa(campaign, source):
        return None
    if legacy_flag in ("FLAG_CONFIRMED", "FURTHER_INVESTIGATION"):
        return None
    projection = project_assessment(assessment, source.text_content)
    if (projection["relevance"] not in ("RELEVANT", "HIGHLY_RELEVANT")
            or projection["requires_human_review"]
            or projection["violation_screening"] not in
               ("NO_POTENTIAL_VIOLATION_IDENTIFIED", "NOT_APPLICABLE")):
        return None
    state = review_state or {}
    if state.get("information_review_status") in ("HELD", "REVALIDATION_REQUIRED", "EXCLUDED"):
        return None
    if attention_reasons({"action": "CHECK_RELEVANT_EVIDENCE",
                          "relevance": projection["relevance"],
                          "relevance_confidence": assessment.relevance_confidence},
                         state, source, assessment, campaign.id):
        return None
    topics = _structured(assessment.topic_labels_json, list)
    concerns = _structured(assessment.public_concern_signals_json, list)
    # Same non-violation perspectives as the previous Smart Radar feed:
    # explicit institutional topics and public concerns inform Reputation;
    # electoral topics and ordinary election discussion inform Operations.
    reputation = "BAWASLU Reputation" in topics or bool(concerns)
    operations = ("Electoral Operations" in topics or
                  ("BAWASLU Reputation" not in topics and not concerns))
    return {"operations": operations, "reputation": reputation}


def latest_information_events(db, keys):
    if not keys:
        return {}
    latest = (db.query(func.max(AuditEvent.id).label("event_id"))
        .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                AuditEvent.action == "GATE1_INFORMATION_DECISION",
                AuditEvent.subject_id.in_(keys))
        .group_by(AuditEvent.subject_id).subquery())
    return {e.subject_id:e for e in db.query(AuditEvent).options(load_only(
        AuditEvent.id, AuditEvent.subject_id, AuditEvent.changes_json
    )).join(latest, AuditEvent.id == latest.c.event_id).all()}


def latest_legacy_flags(db, pairs):
    """Same latest source-level flag precedence as campaignIntelligenceInbox."""
    if not pairs:
        return {}
    ranked = (db.query(EvidenceReview.id.label("review_id"),
        EvidenceAssessment.campaign_id.label("campaign_id"),
        EvidenceAssessment.result_id.label("result_id"),
        func.row_number().over(
            partition_by=(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id),
            order_by=(EvidenceReview.created_at.desc(), EvidenceReview.id.desc())
        ).label("position"))
        .join(EvidenceAssessment, EvidenceReview.assessment_id == EvidenceAssessment.id)
        .filter(tuple_(EvidenceAssessment.campaign_id, EvidenceAssessment.result_id).in_(pairs),
                EvidenceReview.decision.in_(("FLAG_CONFIRMED", "FLAG_DISMISSED", "FURTHER_INVESTIGATION")))
        .subquery())
    rows = (db.query(ranked.c.campaign_id, ranked.c.result_id, EvidenceReview.decision)
        .join(EvidenceReview, EvidenceReview.id == ranked.c.review_id)
        .filter(ranked.c.position == 1).all())
    return {(r.campaign_id, r.result_id): r.decision for r in rows}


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
    columns = [model.id, model.campaign_id, model.result_id, model.sentiment]
    if assessment:
        columns += [model.assessment_version, model.model_version, model.relevance_label,
                    model.relevance_confidence, model.topic_labels_json,
                    model.potential_issue_signals_json, model.public_concern_signals_json]
    rows = db.query(model).options(load_only(*columns)).join(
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
    # The previous dashboard uses latest saved relevant assessments, not a
    # mandatory Officer Decision. Include BOTH populations at pair level.
    # LEFT JOIN preserves unreviewed saved assessments; any existing decision
    # takes precedence even when a later AI assessment becomes irrelevant.
    pairs = []
    if campaigns:
        key = cast(CampaignEvidence.campaign_id, String) + literal(":") + cast(CampaignEvidence.result_id, String)
        latest = aliased(EvidenceAssessment)
        newest_id = (db.query(latest.id)
            .filter(latest.campaign_id == CampaignEvidence.campaign_id,
                    latest.result_id == CampaignEvidence.result_id)
            .order_by(latest.assessment_version.desc(), latest.id.desc())
            .limit(1).correlate(CampaignEvidence).scalar_subquery())
        pairs = (db.query(CampaignEvidence.campaign_id, CampaignEvidence.result_id,
                         func.max(AuditEvent.id).label("decision_id"))
                 .outerjoin(AuditEvent, and_(AuditEvent.subject_id == key,
                         AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                         AuditEvent.action == DECISION_ACTION))
                 .outerjoin(EvidenceAssessment, EvidenceAssessment.id == newest_id)
                 .filter(CampaignEvidence.campaign_id.in_(list(campaigns)),
                         CampaignEvidence.match_method != "WATCHLIST_ACCOUNT",
                         or_(AuditEvent.id.isnot(None), and_(
                             func.upper(EvidenceAssessment.relevance_label).in_(("RELEVANT", "HIGHLY_RELEVANT")),
                             or_(EvidenceAssessment.model_version.is_(None),
                                 ~func.upper(EvidenceAssessment.model_version).in_(PRELIMINARY_MODELS)))))
                 .group_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .order_by(CampaignEvidence.campaign_id, CampaignEvidence.result_id)
                 .limit(MAX_REVIEWED_PAIRS+1).all())
    if len(pairs) > MAX_REVIEWED_PAIRS:
        return unavailable_summary("INTELLIGENCE_PAIR_SCAN_LIMIT")
    operations = reputation = 0
    direct_operations = direct_reputation = 0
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
        )).filter(AuditEvent.id.in_([p.decision_id for p,_,_ in scoped if p.decision_id is not None])).all()}
        needs_fields = []
        eligible_pairs = []
        direct_pairs = [(p.campaign_id, s.id) for p,s,_ in scoped if p.decision_id is None]
        for pair,source,day in scoped:
            if pair.decision_id is None:
                continue
            route = latest_snapshot_eligibility(campaigns[pair.campaign_id],source,events.get(pair.decision_id))
            if route["operational_eligibility"]["reputation"]:
                eligible_pairs.append((pair.campaign_id,source.id))
                if route["reason"] == "OPERATIONAL_INFORMATION_INCOMPLETE":
                    needs_fields.append(f"{pair.campaign_id}:{source.id}")
        assessment_pairs = eligible_pairs + direct_pairs
        assessments = latest_pair_rows(db, EvidenceAssessment, assessment_pairs, assessment=True)
        corrections = latest_pair_rows(db, OfficerSentimentCorrection, assessment_pairs)
        info = latest_information_events(db, [f"{c}:{r}" for c,r in direct_pairs])
        legacy_flags = latest_legacy_flags(db, direct_pairs)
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
            key = (pair.campaign_id, source.id)
            if pair.decision_id is None:
                assessment = assessments.get(key)
                correction = corrections.get(key)
                state = review_projection(info.get(f"{key[0]}:{key[1]}"), assessment, correction, source)
                direct = direct_intelligence(campaigns[pair.campaign_id], source, assessment,
                                             review_state=state, legacy_flag=legacy_flags.get(key))
                if direct is None:
                    continue
                if direct["operations"]:
                    direct_operations += 1
                    if day:
                        operation_days[day.isoformat()] += 1
                if direct["reputation"]:
                    direct_reputation += 1
                    sentiments[reputation_sentiment(assessment, correction)["label"]] += 1
                    platforms[_normalized_platform(source.platform)] += 1
                    if day:
                        reputation_days[day.isoformat()] += 1
                continue
            item = classify_pair(campaigns[pair.campaign_id],source,events.get(pair.decision_id),
                                 fields.get(f"{pair.campaign_id}:{source.id}"))
            if item is None:
                continue
            reputation += 1
            key = (pair.campaign_id,source.id)
            sentiments[reputation_sentiment(assessments.get(key),corrections.get(key))["label"]] += 1
            platforms[_normalized_platform(source.platform)] += 1
            if day:
                reputation_days[day.isoformat()] += 1
            if item["operations"]:
                operations += 1
                provinces[item["province"].strip()] += 1
                if day:
                    operation_days[day.isoformat()] += 1
    return {"complete": True, "counting_unit": "CAMPAIGN_SOURCE_PAIR",
            "publication_date_basis": "SOURCE_PUBLISHED_AT_UTC",
            "operations": {"eligible_cases": operations + direct_operations,
                           "reviewed_cases": operations, "direct_records": direct_operations,
                           "daily": dict(sorted(operation_days.items())),
                           "provinces": dict(provinces)},
            "reputation": {"eligible_cases": reputation + direct_reputation,
                           "reviewed_cases": reputation, "direct_records": direct_reputation,
                           "daily": dict(sorted(reputation_days.items())),
                           "platforms": dict(platforms), "sentiments": dict(sentiments)},
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "date_from": date_from, "date_to": date_to, "paid_provider_called": False}
