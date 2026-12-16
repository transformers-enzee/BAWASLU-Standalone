"""Opt-in batched auto-refresh for public Candidate Listening intelligence.

Designed for one new saved candidate-source batch, not one paid model call per post.
All visible AI text remains source-grounded, bilingual and non-adjudicative.
No provider crawl, officer-case assignment, violation classification or user action.
A bounded audit reservation is committed before model calls so errors still count
against the configured daily API-call ceiling.
"""
import json
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from .db import SessionLocal
from .models import AuditEvent, CandidateIntelligenceBrief, WatchlistItem
from .candidate_intelligence_brief import (
    AUTO_ACTOR, PERIODS, VERSION, BATCH_SIZE, MAX_POSTS, _post_data, _make_brief,
    digest, evidence_fingerprint,
)

LOG = logging.getLogger(__name__)
ATTEMPT = 'CANDIDATE_INTELLIGENCE_AUTO_ATTEMPT'
SUCCESS = 'CANDIDATE_INTELLIGENCE_AUTO_SUCCESS'
ADVISORY_KEY = 846120261216


def _integer(name, default=0, low=0, high=10000):
    try:
        return max(low, min(high, int(os.getenv(name, str(default)))))
    except (ValueError, TypeError):
        return default


def enabled():
    return (os.getenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_ENABLED', '').lower() == 'true'
            and bool(os.getenv('OPENAI_API_KEY', '').strip())
            and _integer('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H') > 0
            and os.getenv('BAWASLU_STARTUP_READ_ONLY', '').lower() not in ('1', 'true', 'yes'))


def settings():
    days = _integer('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_PERIOD_DAYS', 30, 7, 90)
    if days not in PERIODS:
        days = 30
    raw_ids = os.getenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_CANDIDATE_IDS', '').strip()
    if raw_ids:
        ids = {int(x.strip()) for x in raw_ids.split(',') if x.strip().isdigit()}
    else:
        ids = None
    return {
        'period_days': days,
        'ids': ids,
        'max_calls': _integer('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', 0, 0, 1000),
        'min_minutes': _integer('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MIN_REFRESH_MINUTES', 15, 5, 1440),
        'retry_minutes': _integer('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_RETRY_MINUTES', 60, 15, 1440),
    }


def system_profile():
    # Used by a trusted internal background worker only. The corresponding
    # shared report is readable exclusively by Nationwide officers who also
    # pass the candidate's normal access checks.
    return {
        'id': AUTO_ACTOR, 'status': 'Active', 'geographic_scope': 'Nationwide',
        'permissions': {'view_intelligence': True},
    }


def planned_calls(posts, prior):
    """Upper bound for the batched analyzer + final synthesis."""
    cache = {}
    if isinstance(prior, dict) and prior.get('version') == VERSION:
        cache = {item.get('fingerprint'): item for item in prior.get('_chunk_cache', [])
                 if isinstance(item, dict) and isinstance(item.get('observations'), list)}
    keys = [
        digest([VERSION, prior.get('candidate_name') if prior else '', posts[i:i+BATCH_SIZE]])
        for i in range(0, len(posts), BATCH_SIZE)
    ]
    # A name change forces recomputation; the caller populates candidate_name.
    return 1 + sum(key not in cache for key in keys)


def calls_used_last_24h(db, now):
    cutoff = (now - timedelta(hours=24)).isoformat()
    records = db.query(AuditEvent.changes_json).filter(
        AuditEvent.action == ATTEMPT,
        AuditEvent.occurred_at >= cutoff).all()
    total = 0
    for (raw,) in records:
        try:
            total += max(0, int(json.loads(raw).get('model_calls_reserved', 0)))
        except (ValueError, TypeError, AttributeError):
            continue
    return total


def run_once():
    """At most one paid refresh per scan, triggered by new/modified saved posts.

    Zero provider calls when disabled, unchanged, cooling down, or budget-capped.
    A transaction-scoped advisory lock serializes budget reservation across
    multiple Render instances. Never log or publish the source text.
    """
    if not enabled():
        return {'status': 'disabled', 'paid_provider_called': False}
    conf = settings()
    now = datetime.now(timezone.utc)
    today = now.replace(tzinfo=None)
    db = SessionLocal()
    try:
        budget_blocked = False
        if db.bind.dialect.name == 'postgresql':
            lock = db.execute(text('SELECT pg_try_advisory_xact_lock(:key)'),
                              {'key': ADVISORY_KEY}).scalar()
            if not lock:
                db.rollback()
                return {'status': 'already_running', 'paid_provider_called': False}
        remaining = conf['max_calls'] - calls_used_last_24h(db, now)
        if remaining <= 0:
            db.rollback()
            return {'status': 'budget_paused', 'paid_provider_called': False}
        q = db.query(WatchlistItem).filter(
            WatchlistItem.type == 'Candidate', WatchlistItem.status == 'Active')
        if conf['ids'] is not None:
            q = q.filter(WatchlistItem.id.in_(sorted(conf['ids'])))
        candidates = q.order_by(WatchlistItem.id).all()
        for candidate in candidates:
            row = db.query(CandidateIntelligenceBrief).filter_by(
                candidate_id=candidate.id, actor_id=AUTO_ACTOR,
                period_days=conf['period_days']).one_or_none()
            previous = {}
            if row and row.result_json:
                try:
                    previous = json.loads(row.result_json)
                except (ValueError, TypeError):
                    previous = {}
            if not isinstance(previous, dict):
                previous = {}
            attempt_time = previous.get('_auto_attempted_at')
            # The longer retry lease applies only to in-flight or failed
            # reservations. Successful reports can refresh again after the
            # shorter saved-post coalescing interval.
            if attempt_time and previous.get('_auto_in_progress') is True:
                try:
                    last_attempt = datetime.fromisoformat(attempt_time)
                    if now - last_attempt < timedelta(minutes=conf['retry_minutes']):
                        continue
                except (TypeError, ValueError):
                    pass
            if row and row.source_fingerprint and row.updated_at and (
                    today - row.updated_at < timedelta(minutes=conf['min_minutes'])):
                continue
            try:
                posts, saved_total = _post_data(
                    db, system_profile(), candidate.id, conf['period_days'])
            except (PermissionError, ValueError) as exc:
                LOG.warning('Candidate Intelligence auto skip candidate_id=%s reason=%s',
                            candidate.id, str(exc)[:180])
                continue
            if not posts:
                continue
            fingerprint = evidence_fingerprint(candidate.id, conf['period_days'], posts)
            if row and row.source_fingerprint == fingerprint:
                continue
            if len(posts) > MAX_POSTS:
                continue
            # Each identical stored batch is reused on update; only new or
            # changed batches plus the final rollup spend API credits.
            prior_for_cost = {**previous, 'candidate_name': candidate.name}
            required = planned_calls(posts, prior_for_cost)
            if required > remaining:
                # A high-volume candidate must not starve smaller candidates
                # that can be refreshed within the remaining daily call budget.
                budget_blocked = True
                continue
            if row is None:
                row = CandidateIntelligenceBrief(
                    candidate_id=candidate.id, actor_id=AUTO_ACTOR,
                    period_days=conf['period_days'])
                db.add(row)
            previous['_auto_attempted_at'] = now.isoformat()
            previous['_auto_in_progress'] = True
            row.result_json = json.dumps(previous, ensure_ascii=False)
            db.add(AuditEvent(
                subject_type='CandidateIntelligenceBrief',
                subject_id=str(candidate.id),
                action=ATTEMPT,
                actor_id=AUTO_ACTOR, actor_name='Candidate Intelligence worker',
                changes_json=json.dumps({
                    'period_days': conf['period_days'],
                    'saved_posts': len(posts),
                    'model_calls_reserved': required,
                    'evidence_changed': True,
                }, separators=(',', ':')),
                occurred_at=now.isoformat(),
            ))
            # Reservation becomes durable BEFORE any chargeable call.
            db.commit()
            try:
                brief, model = _make_brief(posts, candidate.name,
                                          conf['period_days'], previous)
            except Exception:
                LOG.exception('Candidate Intelligence paid refresh failed for candidate_id=%s',
                              candidate.id)
                return {'status': 'generation_failed', 'candidate_id': candidate.id,
                        'paid_provider_called': True}
            brief['total_candidate_saved_source_groups'] = saved_total
            brief['generation_mode'] = 'AUTO'
            brief['_auto_attempted_at'] = now.isoformat()
            brief['_auto_in_progress'] = False
            row.result_json = json.dumps(brief, ensure_ascii=False)
            row.source_fingerprint = fingerprint
            row.model = model
            row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.add(AuditEvent(
                subject_type='CandidateIntelligenceBrief',
                subject_id=str(candidate.id),
                action=SUCCESS,
                actor_id=AUTO_ACTOR, actor_name='Candidate Intelligence worker',
                changes_json=json.dumps({
                    'period_days': conf['period_days'],
                    'analyzed_posts': len(posts),
                    'model': model,
                }, separators=(',', ':')),
                occurred_at=datetime.now(timezone.utc).isoformat(),
            ))
            db.commit()
            return {'status': 'generated', 'candidate_id': candidate.id,
                    'analyzed_posts': len(posts), 'paid_provider_called': True}
        db.rollback()
        return {'status': 'budget_paused' if budget_blocked else 'unchanged',
                'paid_provider_called': False}
    finally:
        db.close()
