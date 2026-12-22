"""Read-only, cursor-paginated officer Gate 1 queue (v185.7).

This is distinct from the deliberately balanced, bounded administrator QA sample.
Every returned source is linked to the authorized campaign and checked against
the officer's geographic source scope. No population totals, mutations or AI calls.
"""
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import defer, load_only

from .governance_information_qa import _latest_per_source, classify_information
from .models import CampaignEvidence, EvidenceAssessment, EvidenceReview, SocialListeningResult, AuditEvent
from .officer_sentiment import OfficerSentimentCorrection
from .socialcrawl import _result_in_scope
from .inbox_gate_real_qa_v1867 import projection,reviewed_state,QA_ID
from .inbox_gate1_attention_v1882 import attention_reasons
from .inbox_publication_gate import (OPERATIONAL_ACTION, operational_fields_from_event,
    operational_completeness, officer_undetermined)
from .intelligence_assessment_v11 import project_assessment
from .inbox_gate_integrity import (
    GATE1_AUDIT_SUBJECT, STATUS_FILTERS, review_projection,
    review_status_matches, saved_relevance_basis, audit_payload, officer_decision_is_current,
)

DEFAULT_PAGE_SIZE = 40
MAX_PAGE_SIZE = 100
FETCH_BATCH = 200
MAX_SCAN_PER_REQUEST = 2000


def queue_batch_size(page_size, scanned):
    """Start small for normal pages; grow only after sparse matches."""
    return min(FETCH_BATCH, max(20, page_size * 2) * (2 ** min(4, scanned // max(20, page_size * 2))), MAX_SCAN_PER_REQUEST - scanned)
CATEGORIES = frozenset({"all", "unassessed", "uncertain", "excluded", "relevant", "other"})
CATEGORY_ACTIONS = {
    "unassessed": frozenset({"VERIFY_UNASSESSED"}),
    "uncertain": frozenset({"REVIEW_UNCERTAIN"}),
    "excluded": frozenset({"SPOT_CHECK_EXCLUDED"}),
    "relevant": frozenset({"CHECK_RELEVANT_EVIDENCE"}),
    "other": frozenset({"REVIEW_UNKNOWN_LABEL"}),
}


def _classified_batch(db, officer, campaign_id, links):
    """Classify a bounded link batch without querying assessments per source."""
    ids = list(dict.fromkeys(link.result_id for link in links))
    if not ids:
        return {}
    sources = {
        item.id: item for item in db.query(SocialListeningResult)
        .options(defer(SocialListeningResult.raw_payload_json))
        .filter(SocialListeningResult.id.in_(ids)).all()
    }
    # Geographic authorization depends on the collection run, not individual
    # posts. Memoize only inside this batch for this authenticated officer.
    run_scope = {}
    scoped = []
    for sid in ids:
        source = sources.get(sid)
        if source is None:
            continue
        if source.run_id not in run_scope:
            run_scope[source.run_id] = _result_in_scope(db, officer, source)
        if run_scope[source.run_id]:
            scoped.append(sid)
    if not scoped:
        return {}
    assessments = _latest_per_source(db, EvidenceAssessment, campaign_id, scoped, "result_id")
    sentiment = _latest_per_source(db, OfficerSentimentCorrection, campaign_id, scoped, "result_id")
    assessment_ids = [row.id for row in assessments.values()]
    reviews = {}
    if assessment_ids:
        ranked = (db.query(
            EvidenceReview.id.label("record_id"),
            func.row_number().over(
                partition_by=EvidenceReview.assessment_id,
                order_by=(EvidenceReview.created_at.desc(), EvidenceReview.id.desc())
            ).label("position"))
            .filter(EvidenceReview.assessment_id.in_(assessment_ids))
            .subquery())
        reviews = {
            row.assessment_id: row for row in
            db.query(EvidenceReview).options(load_only(EvidenceReview.id, EvidenceReview.assessment_id, EvidenceReview.decision)).join(ranked, EvidenceReview.id == ranked.c.record_id)
            .filter(ranked.c.position == 1).all()
        }
    # A single scoped audit query provides latest record-level QA states without
    # per-post round trips. Stale decisions are flagged after any field change.
    names = [f"{campaign_id}:{sid}" for sid in scoped]
    ranked_decisions = (db.query(
        AuditEvent.id.label("event_id"),
        func.row_number().over(
            partition_by=AuditEvent.subject_id,
            order_by=AuditEvent.id.desc()
        ).label("position"))
        .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                AuditEvent.action == "GATE1_INFORMATION_DECISION",
                AuditEvent.subject_id.in_(names))
        .subquery())
    decision_rows = (db.query(AuditEvent)
        .join(ranked_decisions, AuditEvent.id == ranked_decisions.c.event_id)
        .filter(ranked_decisions.c.position == 1).all())
    decision_by_source = {int(row.subject_id.split(":")[-1]): row for row in decision_rows}

    # Current unified officer decisions are separate from legacy information
    # review-state events. Resolve only the latest decision for each source and
    # bind it to the exact assessment + original-source digest it reviewed.
    ranked_officer = (db.query(
        AuditEvent.id.label("event_id"),
        func.row_number().over(
            partition_by=AuditEvent.subject_id,
            order_by=AuditEvent.id.desc()
        ).label("position"))
        .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                AuditEvent.action == "GATE1_UNIFIED_OFFICER_DECISION",
                AuditEvent.subject_id.in_(names))
        .subquery())
    officer_rows = (db.query(AuditEvent)
        .join(ranked_officer, AuditEvent.id == ranked_officer.c.event_id)
        .filter(ranked_officer.c.position == 1).all())
    officer_decisions = {
        int(row.subject_id.split(":")[-1]): (row, audit_payload(row))
        for row in officer_rows
    }

    # Batch-read the same persisted operational field snapshots as Command Centre.
    # A legacy information-review flag cannot establish jurisdiction or parties.
    field_names = [row.subject_id for row, payload in officer_decisions.values()
                   if isinstance(payload.get("decision"), dict)
                   and payload["decision"].get("election_relevance") == "RELEVANT"
                   and payload["decision"].get("violation_assessment") == "POTENTIAL_VIOLATION"]
    field_events = {}
    if field_names and campaign_id != QA_ID:
        latest_fields = (db.query(func.max(AuditEvent.id).label("event_id"))
            .filter(AuditEvent.subject_type == GATE1_AUDIT_SUBJECT,
                    AuditEvent.action == OPERATIONAL_ACTION,
                    AuditEvent.subject_id.in_(field_names))
            .group_by(AuditEvent.subject_id).subquery())
        field_events = {row.subject_id: row for row in db.query(AuditEvent)
                        .join(latest_fields, AuditEvent.id == latest_fields.c.event_id).all()}

    results = {}
    for sid in scoped:
        assessment = assessments.get(sid)
        label = classify_information(
            assessment, sentiment.get(sid),
            reviews.get(assessment.id) if assessment else None
        )
        state = review_projection(decision_by_source.get(sid), assessment,
                                  sentiment.get(sid), sources[sid])
        qa=None
        if campaign_id==QA_ID:
            state=reviewed_state(db,campaign_id,sid,assessment,sentiment.get(sid),sources[sid],state)
            qa=projection(db,campaign_id,sid,assessment,sentiment.get(sid),sources[sid])
            if assessment is not None and not qa["qa_stale"]:
                mapping={
                    "RELEVANT":("relevant","CHECK_RELEVANT_EVIDENCE"),
                    "HIGHLY_RELEVANT":("relevant","CHECK_RELEVANT_EVIDENCE"),
                    "UNCERTAIN":("excluded_or_uncertain","REVIEW_UNCERTAIN"),
                    "IRRELEVANT":("excluded_or_uncertain","SPOT_CHECK_EXCLUDED"),
                }
                effective=qa["effective_relevance"]
                label["category"],label["action"]=mapping.get(effective,(label["category"],label["action"]))
                label["relevance"]=effective
                label["effective_sentiment"]=qa["effective_sentiment"]
                label["sentiment_basis"]=qa["sentiment_basis"]
        officer_event, officer_payload = officer_decisions.get(sid, (None, {}))
        officer_decision = officer_payload.get("decision") if isinstance(officer_payload, dict) else None
        # Match GET /officer-decision: an officer decision is grounded in
        # the original source. A later AI assessment/version alone must not
        # turn a still-valid human decision back into Unreviewed.
        officer_decision_current = officer_decision_is_current(officer_payload, sources[sid]) if officer_event is not None else False
        completeness = operational_completeness({})
        if (officer_decision_current and isinstance(officer_decision, dict)
                and officer_decision.get("election_relevance") == "RELEVANT"
                and officer_decision.get("violation_assessment") == "POTENTIAL_VIOLATION"):
            if campaign_id == QA_ID:
                # Controlled QA remains isolated; use its existing effective-field projection.
                if assessment is not None:
                    from .inbox_human_full_review_v1868 import full_projection
                    projection_fields = full_projection(db, campaign_id, sid, assessment, sources[sid])
                    if not projection_fields.get("history_truncated"):
                        completeness = operational_completeness(projection_fields.get("fields"))
            else:
                snapshot = operational_fields_from_event(field_events.get(f"{campaign_id}:{sid}"), sources[sid])
                completeness = operational_completeness(snapshot["fields"])
        attention = attention_reasons(
            label, state, sources[sid], assessment, campaign_id,
            officer_decision=officer_decision,
            officer_decision_current=officer_decision_current,
        )
        # Source digest is supplied only when opening evidence details;
        # the queue needs only review status, not an integrity token.
        state.pop("source_integrity_digest", None)
        results[sid] = {
            **state,
            "officer_decision": officer_decision,
            "operational_completeness": completeness,
            "officer_decision_current": officer_decision_current,
            "officer_decision_stale": bool(officer_event is not None and not officer_decision_current),
            "relevance_basis": qa["relevance_basis"] if qa is not None else saved_relevance_basis(assessment),
            "campaign_id": str(campaign_id),
            "result_id": str(sid),
            "platform": sources[sid].platform or "",
            "author_name": sources[sid].author_name or "",
            "published_at": sources[sid].published_at or "",
            "text_preview": str(sources[sid].text_content or "")[:260],
            "requires_human_attention": bool(attention),
            "attention_reasons": attention,
            "assessment_v11": project_assessment(assessment, sources[sid].text_content,
                                                  effective_relevance=label["relevance"]),
            **label,
        }
    return results


def _officer_decision_status(entry):
    """Single canonical status mapping used by campaign-wide counts and UI."""
    decision = entry.get("officer_decision") if entry.get("officer_decision_current") else None
    if entry.get("officer_decision") and not entry.get("officer_decision_current"):
        return "pending"
    if not decision:
        return "unreviewed"
    relevance = str(decision.get("election_relevance") or "").upper()
    violation = str(decision.get("violation_assessment") or "").upper()
    if relevance == "NOT_RELEVANT":
        return "completed_not_relevant"
    if officer_undetermined(relevance, violation):
        return "unable_to_determine"
    if relevance == "RELEVANT" and violation == "NON_VIOLATION":
        return "completed_non_violation"
    if relevance == "RELEVANT" and violation == "POTENTIAL_VIOLATION":
        return "completed_violation" if (entry.get("operational_completeness") or {}).get("complete") else "pending"
    return "pending"


def _queue_eligible(entry, category, review_status, focus):
    return (
        entry is not None
        and (category == "all" or entry["action"] in CATEGORY_ACTIONS[category])
        and review_status_matches(entry, review_status)
        and (focus == "all" or entry.get("requires_human_attention", False))
    )


DECISION_FILTERS = frozenset({
    "all", "unreviewed", "completed_non_violation", "completed_violation",
    "completed_not_relevant", "pending", "unable_to_determine",
})


def campaign_decision_status_counts(db, officer, campaign_id, category="all", review_status="all", focus="all"):
    """Count all authorized ordinary campaign evidence, independent of UI pagination."""
    if category not in CATEGORIES:
        raise HTTPException(422, "Unsupported review category")
    if review_status not in STATUS_FILTERS:
        raise HTTPException(422, "Unsupported information QA status")
    counts = Counter()
    # CampaignEvidence can contain more than one link for the same social
    # source. Human Review is a case queue, so population totals must count
    # each authorized result_id once, not every campaign-evidence link.
    seen_result_ids = set()
    position = None
    while True:
        query = db.query(CampaignEvidence).options(load_only(CampaignEvidence.id, CampaignEvidence.result_id)).filter(
            CampaignEvidence.campaign_id == campaign_id,
            CampaignEvidence.match_method != "WATCHLIST_ACCOUNT"
        )
        if position is not None:
            query = query.filter(CampaignEvidence.id < position)
        links = query.order_by(CampaignEvidence.id.desc()).limit(FETCH_BATCH).all()
        if not links:
            break
        position = links[-1].id
        classified = _classified_batch(db, officer, campaign_id, links)
        for link in links:
            result_id = link.result_id
            if result_id in seen_result_ids:
                continue
            seen_result_ids.add(result_id)
            entry = classified.get(result_id)
            if not _queue_eligible(entry, category, review_status, focus):
                continue
            counts[_officer_decision_status(entry)] += 1
            counts["all"] += 1
        if len(links) < FETCH_BATCH:
            break
    return {
        "all": counts.get("all", 0),
        "unreviewed": counts.get("unreviewed", 0),
        "completed_non_violation": counts.get("completed_non_violation", 0),
        "completed_violation": counts.get("completed_violation", 0),
        "completed_not_relevant": counts.get("completed_not_relevant", 0),
        "pending": counts.get("pending", 0),
        "unable_to_determine": counts.get("unable_to_determine", 0),
        "scope": "all_authorized_ordinary_campaign_evidence",
        "is_population_total": True,
    }


def paginated_review_queue(db, officer, campaign_id, page_size=DEFAULT_PAGE_SIZE,
                           cursor=None, category="all", review_status="all", focus="all", decision_status="all"):
    """Keyset pagination through ALL ordinary campaign links, not latest 120.

    Processing is capped per HTTP request for safety; a continuation cursor
    allows a subsequent request to resume without silently dropping entries.
    A page may be empty but continuable when geography or category filters
    eliminate a scanned segment. Counts describe returned page items only.
    """
    if category not in CATEGORIES:
        raise HTTPException(422, "Unsupported review category")
    if review_status not in STATUS_FILTERS:
        raise HTTPException(422, "Unsupported information QA status")
    if focus not in ("all", "attention"):
        raise HTTPException(422, "Unsupported review focus")
    if decision_status not in DECISION_FILTERS:
        raise HTTPException(422, "Unsupported officer decision status")
    if not isinstance(page_size, int) or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise HTTPException(422, "page_size must be between 1 and 100")
    if cursor is not None and (not isinstance(cursor, int) or cursor <= 0):
        raise HTTPException(422, "Invalid review cursor")
    selected = []
    position = cursor
    scanned = 0
    exhausted = False
    while len(selected) < page_size and scanned < MAX_SCAN_PER_REQUEST:
        batch_size = queue_batch_size(page_size, scanned)
        query = db.query(CampaignEvidence).options(load_only(CampaignEvidence.id, CampaignEvidence.result_id)).filter(
            CampaignEvidence.campaign_id == campaign_id,
            CampaignEvidence.match_method != "WATCHLIST_ACCOUNT"
        )
        if position is not None:
            query = query.filter(CampaignEvidence.id < position)
        links = query.order_by(CampaignEvidence.id.desc()).limit(batch_size).all()
        if not links:
            exhausted = True
            break
        labels = _classified_batch(db, officer, campaign_id, links)
        scanned += len(links)
        for link in links:
            position = link.id  # advance only over examined links, never whole batch
            entry = labels.get(link.result_id)
            if not _queue_eligible(entry, category, review_status, focus):
                continue
            status = _officer_decision_status(entry)
            if decision_status != "all" and status != decision_status:
                continue
            selected.append({**entry, "decision_status": status})
            if len(selected) >= page_size:
                break
        if len(selected) >= page_size:
            break
        if len(links) < batch_size:
            exhausted = True
            break

    # Peek only for existence of another campaign link; never claim a full
    # scoped count, or expose an out-of-scope source from this check.
    has_more = False
    if not exhausted and position is not None:
        has_more = db.query(CampaignEvidence.id).filter(
            CampaignEvidence.campaign_id == campaign_id,
            CampaignEvidence.match_method != "WATCHLIST_ACCOUNT",
            CampaignEvidence.id < position,
        ).first() is not None
    counts = Counter(item["category"] for item in selected)
    review_counts = Counter(item.get("information_review_status", "NEEDS_REVIEW") for item in selected)
    return {
        "campaign_id": str(campaign_id),
        "queue_name": "NEEDS_ATTENTION" if focus == "attention" else "ALL_INFORMATION",
        "filter_focus": focus,
        "filter_decision_status": decision_status,
        "attention_is_not_review_status": True,
        "items": selected,
        "page_count": len(selected),
        "page_counts": {key: counts.get(key, 0) for key in
                        ("unassessed", "excluded_or_uncertain", "relevant", "other")},
        "page_review_status_counts": {key: review_counts.get(key, 0) for key in
                                    ("NEEDS_REVIEW", "OFFICER_VERIFIED", "HELD",
                                     "EXCLUDED", "REVALIDATION_REQUIRED")},
        "next_cursor": str(position) if has_more else None,
        "has_more": has_more,
        "scan_limited": bool(has_more and scanned >= MAX_SCAN_PER_REQUEST),
        "filter_category": category,
        "filter_review_status": review_status,
        "page_size": page_size,
        "count_is_page_only": True,
        "not_population_totals": True,
        "watchlist_links_excluded": True,
        "separate_from_standard_inbox": True,
        "no_automatic_publication": True,
        "paid_provider_called": False,
    }


def all_project_decision_status_counts(db, officer, campaign_ids, category="all", review_status="all", focus="all"):
    """Sum independently authorized project/case totals, never page counts."""
    names = ("all", "unreviewed", "completed_non_violation", "completed_violation",
             "completed_not_relevant", "pending", "unable_to_determine")
    counts = Counter()
    for campaign_id in campaign_ids:
        project_counts = campaign_decision_status_counts(
            db, officer, campaign_id, category=category, review_status=review_status, focus=focus
        )
        for name in names:
            counts[name] += int(project_counts.get(name, 0))
    return {**{name:counts[name] for name in names},
            "scope":"all_authorized_project_cases", "is_population_total":True}


def paginated_all_project_review_queue(db, officer, campaign_ids, page_size=DEFAULT_PAGE_SIZE,
                                       cursor=None, category="all", review_status="all",
                                       focus="all", decision_status="all"):
    """Read-only Gate 1 queue across permitted projects; globally cursor-paginated.

    A case remains scoped to its real campaign_id for every subsequent
    source lookup or officer write. The shared CampaignEvidence.id cursor
    prevents repeating earlier projects or silently dropping later pages.
    """
    if category not in CATEGORIES:
        raise HTTPException(422, "Unsupported review category")
    if review_status not in STATUS_FILTERS:
        raise HTTPException(422, "Unsupported information QA status")
    if focus not in ("all", "attention"):
        raise HTTPException(422, "Unsupported review focus")
    if decision_status not in DECISION_FILTERS:
        raise HTTPException(422, "Unsupported officer decision status")
    if not isinstance(page_size, int) or not 1 <= page_size <= MAX_PAGE_SIZE:
        raise HTTPException(422, "page_size must be between 1 and 100")
    if cursor is not None and (not isinstance(cursor, int) or cursor <= 0):
        raise HTTPException(422, "Invalid review cursor")
    selected = []
    position = cursor
    scanned = 0
    exhausted = not campaign_ids
    while not exhausted and len(selected) < page_size and scanned < MAX_SCAN_PER_REQUEST:
        batch_size = queue_batch_size(page_size, scanned)
        query = db.query(CampaignEvidence).options(load_only(
            CampaignEvidence.id, CampaignEvidence.campaign_id, CampaignEvidence.result_id
        )).filter(
            CampaignEvidence.campaign_id.in_(campaign_ids),
            CampaignEvidence.match_method != "WATCHLIST_ACCOUNT"
        )
        if position is not None:
            query = query.filter(CampaignEvidence.id < position)
        links = query.order_by(CampaignEvidence.id.desc()).limit(batch_size).all()
        if not links:
            exhausted = True
            break
        by_project = {}
        for link in links:
            by_project.setdefault(link.campaign_id, []).append(link)
        classified = {
            project_id: _classified_batch(db, officer, project_id, project_links)
            for project_id, project_links in by_project.items()
        }
        scanned += len(links)
        for link in links:
            position = link.id
            entry = classified[link.campaign_id].get(link.result_id)
            if not _queue_eligible(entry, category, review_status, focus):
                continue
            status = _officer_decision_status(entry)
            if decision_status != "all" and status != decision_status:
                continue
            selected.append({**entry, "decision_status":status})
            if len(selected) >= page_size:
                break
        if len(links) < batch_size:
            exhausted = True
    has_more = bool(not exhausted and position is not None and db.query(CampaignEvidence.id).filter(
        CampaignEvidence.campaign_id.in_(campaign_ids),
        CampaignEvidence.match_method != "WATCHLIST_ACCOUNT",
        CampaignEvidence.id < position,
    ).first() is not None)
    counts = Counter(item["category"] for item in selected)
    review_counts = Counter(item.get("information_review_status", "NEEDS_REVIEW") for item in selected)
    return {
        "campaign_id":"all", "queue_name":"ALL_INFORMATION", "filter_focus":focus,
        "filter_decision_status":decision_status, "attention_is_not_review_status":True,
        "items":selected, "page_count":len(selected),
        "page_counts":{name:counts[name] for name in ("unassessed","excluded_or_uncertain","relevant","other")},
        "page_review_status_counts":{name:review_counts[name] for name in
            ("NEEDS_REVIEW","OFFICER_VERIFIED","HELD","EXCLUDED","REVALIDATION_REQUIRED")},
        "next_cursor":str(position) if has_more else None, "has_more":has_more,
        "scan_limited":bool(has_more and scanned >= MAX_SCAN_PER_REQUEST),
        "filter_category":category, "filter_review_status":review_status,
        "page_size":page_size, "count_is_page_only":True, "not_population_totals":True,
        "watchlist_links_excluded":True, "separate_from_standard_inbox":True,
        "no_automatic_publication":True, "paid_provider_called":False,
    }
