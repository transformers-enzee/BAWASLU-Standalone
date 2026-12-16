"""Offline-only contract tests for paid Candidate Intelligence auto-refresh."""
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import AuditEvent, CandidateIntelligenceBrief, WatchlistItem
from app import candidate_intelligence_auto as worker
from app import candidate_intelligence_brief as brief


def test_default_off_and_explicit_daily_budget(monkeypatch):
    monkeypatch.delenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_ENABLED', raising=False)
    monkeypatch.setenv('OPENAI_API_KEY', 'qa-dummy-not-used')
    monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', '6')
    assert not worker.enabled()
    monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_ENABLED', 'true')
    monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', '0')
    assert not worker.enabled()
    monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', '6')
    assert worker.enabled()
    monkeypatch.setenv('BAWASLU_STARTUP_READ_ONLY', 'true')
    assert not worker.enabled()


def source(i, engagement=5):
    return {'id': str(i), 'date': datetime.now(timezone.utc).date().isoformat(),
            'text': f'Public discussion {i}', 'url': f'https://example.org/{i}',
            'relation': 'THIRD_PARTY_MENTION', 'platform': 'facebook',
            'engagement_total': engagement}


def test_new_evidence_only_and_cached_chunk_budget():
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


def test_automated_report_is_scope_protected_and_no_model_runs_on_read(monkeypatch):
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[WatchlistItem.__table__,
                                             CandidateIntelligenceBrief.__table__,
                                             AuditEvent.__table__])
    session = sessionmaker(bind=engine, expire_on_commit=False)
    db = session()
    try:
        candidate = WatchlistItem(id=11, name='Registered Candidate',
                                  type='Candidate', status='Active', province='')
        db.add(candidate)
        db.commit()
        monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_ENABLED', 'true')
        monkeypatch.setenv('OPENAI_API_KEY', 'qa-dummy-not-used')
        monkeypatch.setenv('BAWASLU_CANDIDATE_INTELLIGENCE_AUTO_MAX_CALLS_24H', '8')
        monkeypatch.delenv('BAWASLU_STARTUP_READ_ONLY', raising=False)
        monkeypatch.setattr(worker, 'SessionLocal', session)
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
                'priorities': [], '_chunk_cache': [], 'analyzed_saved_posts': len(captured)
            }, 'fake-qa-model')
        monkeypatch.setattr(worker, '_make_brief', fake_model)
        first = worker.run_once()
        assert first['status'] == 'generated'
        assert calls == [['1', '2']]
        before = db.query(CandidateIntelligenceBrief).one()
        assert before.actor_id == brief.AUTO_ACTOR
        assert db.query(AuditEvent).filter(AuditEvent.action == worker.ATTEMPT).count() == 1
        # Read-only profile status must not call any paid generation function.
        monkeypatch.setattr(brief, 'authorized_candidate', lambda *_: candidate)
        nationwide = worker.system_profile()
        regional = {**nationwide, 'id': 'officer', 'geographic_scope': 'Province',
                    'province': 'Jawa Barat'}
        status = brief.candidate_intelligence_action(
            db, nationwide, 'candidateIntelligenceBriefStatus', '11',
            {'period_days': 30})
        assert status['status'] == 'ready' and status['generation_mode'] == 'AUTO'
        assert status['brief']['briefing_en'].startswith('Saved posts')
        assert status['brief']['briefing_id'].startswith('Unggahan tersimpan')
        assert '_chunk_cache' not in status['brief']
        assert not status['paid_provider_called']
        assert brief.candidate_intelligence_action(
            db, regional, 'candidateIntelligenceBriefStatus', '11',
            {'period_days': 30})['status'] == 'missing'
        # Return to an unchanged older snapshot: no new paid calls.
        old = (datetime.now(timezone.utc) - timedelta(minutes=20))
        before.updated_at = old.replace(tzinfo=None)
        json_data = json.loads(before.result_json)
        json_data['_auto_attempted_at'] = old.isoformat()
        before.result_json = json.dumps(json_data)
        db.commit()
        assert worker.run_once()['status'] == 'unchanged'
        assert len(calls) == 1
        assert db.query(AuditEvent).filter(AuditEvent.action == worker.ATTEMPT).count() == 1
        # A concurrent reservation must suppress duplicate paid requests,
        # but successful snapshots need only the 15-minute coalescing window.
        posts.append(source(3))
        current = json.loads(before.result_json)
        current['_auto_in_progress'] = True
        current['_auto_attempted_at'] = datetime.now(timezone.utc).isoformat()
        before.result_json = json.dumps(current)
        db.commit()
        assert worker.run_once()['status'] == 'unchanged'
        assert len(calls) == 1
        current['_auto_in_progress'] = False
        current['_auto_attempted_at'] = old.isoformat()
        before.result_json = json.dumps(current)
        db.commit()
        result = worker.run_once()
        assert result['status'] == 'generated'
        assert calls == [['1', '2'], ['1', '2', '3']]
        assert db.query(AuditEvent).filter(AuditEvent.action == worker.ATTEMPT).count() == 2
    finally:
        db.close()
        engine.dispose()
