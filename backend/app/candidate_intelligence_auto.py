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
from .candidate_intelligence_settings import is_enabled, settings, runtime_available
from .candidate_intelligence_brief import (
    AUTO_ACTOR, PERIODS, VERSION, BATCH_SIZE, MAX_POSTS, _post_data, _make_brief,
    digest, evidence_fingerprint,
)

LOG = logging.getLogger(__name__)
ATTEMPT = 'CANDIDATE_INTELLIGENCE_AUTO_ATTEMPT'
SUCCESS = 'CANDIDATE_INTELLIGENCE_AUTO_SUCCESS'
ADVISORY_KEY = 846120261216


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
    if not runtime_available():
        return {'status': 'disabled', 'paid_provider_called': False}
    now = datetime.now(timezone.utc)
    today = now.replace(tzinfo=None)
    db = SessionLocal()
    try:
        conf = settings(db)
        if not is_enabled(db, conf):
            return {'status': 'disabled', 'paid_provider_called': False}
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


# The scheduled worker now produces a SINGLE cross-candidate landscape report.
# Keep run_once above as a regression-tested legacy entrypoint; startup invokes
# only run_landscape_once to avoid duplicate paid per-candidate generation.
LANDSCAPE_ATTEMPT = 'CANDIDATE_LANDSCAPE_AUTO_ATTEMPT'
LANDSCAPE_LOCK = 846120261217


def run_landscape_once():
    from .candidate_intelligence_landscape import (
        AUTO_ACTOR as LANDSCAPE_ACTOR, VERSION as LANDSCAPE_VERSION,
        BATCH_SIZE as LANDSCAPE_BATCH, _scope, _sources, _fingerprint,
        _make_landscape, _valid_row
    )
    from .models import CandidateIntelligenceLandscapeBrief
    if not runtime_available():
        return {'status':'disabled','paid_provider_called':False}
    db=SessionLocal()
    try:
        config=settings(db)
        if not is_enabled(db,config):
            return {'status':'disabled','paid_provider_called':False}
        if db.bind.dialect.name=='postgresql':
            acquired=db.execute(text('SELECT pg_try_advisory_xact_lock(:key)'),
                                {'key':LANDSCAPE_LOCK}).scalar()
            if not acquired:
                db.rollback()
                return {'status':'already_running','paid_provider_called':False}
        now=datetime.now(timezone.utc)
        profile=system_profile()
        selected=sorted(config['ids']) if config['ids'] else None
        candidates,scope,key=_scope(db,profile,{
            'period_days':config['period_days'],'jurisdiction':'all','tier':'all'
        },candidate_ids=selected)
        if not candidates:
            db.rollback()
            return {'status':'empty','paid_provider_called':False}
        row=db.query(CandidateIntelligenceLandscapeBrief).filter_by(
            actor_id=LANDSCAPE_ACTOR,scope_key=key).one_or_none()
        previous={}
        if row and row.result_json:
            try:previous=json.loads(row.result_json)
            except (ValueError,TypeError):previous={}
        if not isinstance(previous,dict):previous={}
        attempted=previous.get('_auto_attempted_at')
        if previous.get('_auto_in_progress') and attempted:
            try:
                if now-datetime.fromisoformat(attempted)<timedelta(
                        minutes=config['retry_minutes']):
                    db.rollback()
                    return {'status':'cooldown','paid_provider_called':False}
            except (ValueError,TypeError):
                pass
        if row and row.source_fingerprint and row.updated_at and (
                now.replace(tzinfo=None)-row.updated_at <
                timedelta(minutes=config['min_minutes'])):
            db.rollback()
            return {'status':'cooldown','paid_provider_called':False}
        try:
            posts,totals=_sources(db,profile,candidates,scope['period_days'])
        except (PermissionError,ValueError):
            LOG.exception('Candidate landscape source scope is not ready')
            db.rollback()
            return {'status':'source_unavailable','paid_provider_called':False}
        if not posts:
            db.rollback()
            return {'status':'empty','paid_provider_called':False}
        fingerprint=_fingerprint(scope,posts)
        if row and row.source_fingerprint==fingerprint and _valid_row(row):
            db.rollback()
            return {'status':'unchanged','paid_provider_called':False}
        cache={}
        if previous.get('version')==LANDSCAPE_VERSION:
            cache={item['fingerprint'] for item in previous.get('_chunk_cache',[])
                   if isinstance(item,dict) and item.get('fingerprint')}
        chunks=[posts[i:i+LANDSCAPE_BATCH] for i in range(0,len(posts),LANDSCAPE_BATCH)]
        needed=1+sum(digest([LANDSCAPE_VERSION,batch]) not in cache
                     for batch in chunks)
        used=0
        cutoff=(now-timedelta(hours=24)).isoformat()
        for (raw,) in db.query(AuditEvent.changes_json).filter(
                AuditEvent.action==LANDSCAPE_ATTEMPT,
                AuditEvent.occurred_at>=cutoff).all():
            try:used+=max(0,int(json.loads(raw).get('calls_reserved',0)))
            except (ValueError,TypeError,AttributeError):pass
        if needed+used>config['max_calls']:
            db.rollback()
            return {'status':'budget_paused','paid_provider_called':False}
        if row is None:
            row=CandidateIntelligenceLandscapeBrief(
                actor_id=LANDSCAPE_ACTOR,scope_key=key,
                scope_json=json.dumps(scope,ensure_ascii=False))
            db.add(row)
        previous['_auto_attempted_at']=now.isoformat()
        previous['_auto_in_progress']=True
        row.result_json=json.dumps(previous,ensure_ascii=False)
        db.add(AuditEvent(
            subject_type='CandidateIntelligenceLandscapeBrief',
            subject_id=key,action=LANDSCAPE_ATTEMPT,
            actor_id=LANDSCAPE_ACTOR,actor_name='Candidate Intelligence worker',
            changes_json=json.dumps({'calls_reserved':needed,'source_count':len(posts)},
                                    separators=(',',':')),
            occurred_at=now.isoformat(),
        ))
        # Lock and budget reservation committed before the first chargeable call.
        db.commit()
        try:
            report,model=_make_landscape(posts,candidates,scope,previous)
        except Exception:
            LOG.exception('Candidate Intelligence landscape generation failed')
            return {'status':'generation_failed','paid_provider_called':True}
        report['_auto_attempted_at']=now.isoformat()
        report['_auto_in_progress']=False
        report['_candidate_source_totals']=totals
        row.result_json=json.dumps(report,ensure_ascii=False)
        row.model=model
        row.source_fingerprint=fingerprint
        row.updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return {'status':'generated','source_count':len(posts),
                'priorities':len(report['priorities']),'paid_provider_called':True}
    finally:
        db.close()
