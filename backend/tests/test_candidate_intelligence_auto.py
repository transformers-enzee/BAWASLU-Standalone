"""Offline tests for database-backed Candidate Intelligence auto settings."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import (
    AuditEvent, CandidateIntelligenceBrief, CandidateIntelligenceAutoSettings,
    WatchlistItem,
)
from app import candidate_intelligence_auto as worker
from app import candidate_intelligence_brief as brief
from app import candidate_intelligence_settings as cfg


def make_session():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        WatchlistItem.__table__, CandidateIntelligenceBrief.__table__,
        CandidateIntelligenceAutoSettings.__table__, AuditEvent.__table__])
    return engine, sessionmaker(bind=engine, expire_on_commit=False)


def national_admin():
    return {'id': '1', 'name': 'QA Administrator', 'role': 'National Administrator',
            'status': 'Active', 'geographic_scope': 'Nationwide',
            'permissions': {'administration': True, 'manage_users': True,
                            'view_intelligence': True}}


def configuration(enabled=True, calls=8, ids=None):
    return {'enabled': enabled, 'max_calls_24h': calls,
            'period_days': 30, 'min_refresh_minutes': 15,
            'candidate_ids': ids or [], 'confirm_paid_api': enabled}


def source(i, engagement=5):
    return {'id': str(i), 'date': datetime.now(timezone.utc).date().isoformat(),
            'text': f'Public discussion {i}', 'url': f'https://example.org/{i}',
            'relation': 'THIRD_PARTY_MENTION', 'platform': 'facebook',
            'engagement_total': engagement}


def test_database_defaults_disabled_and_admin_save_requires_explicit_paid_confirmation(monkeypatch):
    engine, factory = make_session()
    db = factory()
    try:
        monkeypatch.setenv('OPENAI_API_KEY', 'fake-offline-qa-secret')
        monkeypatch.delenv('BAWASLU_STARTUP_READ_ONLY', raising=False)
        # None of the feature-specific env vars are consulted.
        monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_ENABLED', 'true')
        monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', '999')
        assert cfg.settings(db)['enabled'] is False
        assert cfg.settings(db)['max_calls'] == 0
        assert not cfg.is_enabled(db)
        assert cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsGet', {})['settings']['enabled'] is False
        with pytest.raises(PermissionError):
            cfg.action(db, {**national_admin(), 'role': 'National Analyst'},
                       'candidateIntelligenceAutoSettingsSave', configuration())
        with pytest.raises(ValueError, match='confirmation'):
            cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                       {**configuration(), 'confirm_paid_api': False})
        with pytest.raises(ValueError, match='whole number'):
            cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                       {**configuration(), 'max_calls_24h': 1.5})
        result = cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                            configuration())
        assert result['settings']['active'] is True
        assert cfg.is_enabled(db)
        assert db.query(AuditEvent).filter(
            AuditEvent.action == 'CANDIDATE_INTELLIGENCE_AUTO_SETTINGS_UPDATED').count() == 1
        cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                   configuration(enabled=False, calls=8))
        assert not cfg.is_enabled(db)
        monkeypatch.setenv('BAWASLU_STARTUP_READ_ONLY', 'true')
        with pytest.raises(ValueError, match='read-only'):
            cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                       configuration())
    finally:
        db.close()
        engine.dispose()


def test_changed_evidence_and_cached_chunk_budget():
    posts = [source(i) for i in range(1, 72)]
    first = brief.evidence_fingerprint(11, 30, posts)
    altered = [{**posts[0], 'engagement_total': 500}] + posts[1:]
    assert first == brief.evidence_fingerprint(11, 30, altered)
    assert first != brief.evidence_fingerprint(11, 30, posts + [source(72)])
    assert worker.planned_calls(posts, {'candidate_name': 'Candidate Name'}) == 4
    key = brief.digest([brief.VERSION, 'Candidate Name', posts[:brief.BATCH_SIZE]])
    old = {'version': brief.VERSION, 'candidate_name': 'Candidate Name',
           '_chunk_cache': [{'fingerprint': key, 'observations': []}]}
    assert worker.planned_calls(posts, old) == 3


def test_auto_snapshot_secure_and_paid_calls_only_after_changed_saved_posts(monkeypatch):
    engine, factory = make_session()
    db = factory()
    try:
        candidate = WatchlistItem(id=11, name='Registered Candidate',
                                  type='Candidate', status='Active', province='')
        db.add(candidate)
        db.commit()
        monkeypatch.setenv('OPENAI_API_KEY', 'fake-offline-qa-secret')
        monkeypatch.delenv('BAWASLU_STARTUP_READ_ONLY', raising=False)
        cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave', configuration())
        monkeypatch.setattr(worker, 'SessionLocal', factory)
        posts = [source(1), source(2)]
        monkeypatch.setattr(worker, '_post_data', lambda *_: (list(posts), len(posts)))
        calls = []

        def fake_model(captured, name, days, previous=None):
            calls.append([p['id'] for p in captured])
            return ({
                'version': brief.VERSION, 'candidate_name': name,
                'briefing_en': 'Saved posts discuss a public event.',
                'briefing_id': 'Unggahan tersimpan membahas acara publik.',
                'briefing_sources': [{'id': '1', 'url': 'https://example.org/1'}],
                'priorities': [], '_chunk_cache': [],
                'analyzed_saved_posts': len(captured),
            }, 'fake-qa-model')

        monkeypatch.setattr(worker, '_make_brief', fake_model)
        assert worker.run_once()['status'] == 'generated'
        assert calls == [['1', '2']]
        row = db.query(CandidateIntelligenceBrief).one()
        assert row.actor_id == brief.AUTO_ACTOR
        assert db.query(AuditEvent).filter(AuditEvent.action == worker.ATTEMPT).count() == 1
        monkeypatch.setattr(brief, 'authorized_candidate', lambda *_: candidate)
        status = brief.candidate_intelligence_action(
            db, {**national_admin(), 'permissions': {'view_intelligence': True}},
            'candidateIntelligenceBriefStatus', '11', {'period_days': 30})
        assert status['status'] == 'ready' and status['generation_mode'] == 'AUTO'
        assert status['brief']['briefing_id'].startswith('Unggahan tersimpan')
        assert '_chunk_cache' not in status['brief']
        assert status['paid_provider_called'] is False
        regional = {**national_admin(), 'geographic_scope': 'Province', 'province': 'Jawa Barat'}
        assert brief.candidate_intelligence_action(
            db, regional, 'candidateIntelligenceBriefStatus', '11',
            {'period_days': 30})['status'] == 'missing'
        old = datetime.now(timezone.utc) - timedelta(minutes=20)
        row.updated_at = old.replace(tzinfo=None)
        previous = json.loads(row.result_json)
        previous['_auto_attempted_at'] = old.isoformat()
        row.result_json = json.dumps(previous)
        db.commit()
        assert worker.run_once()['status'] == 'unchanged'
        assert len(calls) == 1
        posts.append(source(3))
        previous['_auto_in_progress'] = True
        previous['_auto_attempted_at'] = datetime.now(timezone.utc).isoformat()
        row.result_json = json.dumps(previous)
        db.commit()
        assert worker.run_once()['status'] == 'unchanged'
        previous['_auto_in_progress'] = False
        previous['_auto_attempted_at'] = old.isoformat()
        row.result_json = json.dumps(previous)
        db.commit()
        assert worker.run_once()['status'] == 'generated'
        assert calls == [['1', '2'], ['1', '2', '3']]
        assert db.query(AuditEvent).filter(AuditEvent.action == worker.ATTEMPT).count() == 2
        # Admin can halt refreshes immediately without redeploying or changing env.
        cfg.action(db, national_admin(), 'candidateIntelligenceAutoSettingsSave',
                   configuration(enabled=False))
        assert worker.run_once()['status'] == 'disabled'
    finally:
        db.close()
        engine.dispose()
