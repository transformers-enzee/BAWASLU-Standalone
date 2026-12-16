from datetime import datetime, timezone
import pytest

from app import candidate_intelligence_brief as brief


def _source(source_id, text='Public policy discussion', engagement=12):
    return {
        'id': str(source_id), 'date': datetime.now(timezone.utc).date().isoformat(),
        'platform': 'facebook', 'relation': 'THIRD_PARTY_MENTION',
        'text': text, 'url': f'https://example.org/post/{source_id}',
        'engagement_total': engagement,
    }


def test_generation_uses_all_saved_sources_and_validates_references(monkeypatch):
    source = [_source('1'), _source('2', 'A separate public report', 23)]
    seen = []
    def summarize_chunk(posts, name):
        seen.extend(p['id'] for p in posts)
        return ([{'en': 'Posts discuss a public event.', 'id': 'Unggahan membahas acara publik.',
                  'evidence_ids': [post['id'] for post in posts]}], 'test-model')
    def synthesize(observations, name, count, days, total_engagement):
        assert name == 'Registered Candidate'
        assert count == 2
        assert total_engagement == 35
        return ({
            'briefing_en': 'Saved posts describe an event.',
            'briefing_id': 'Unggahan tersimpan menjelaskan suatu acara.',
            'briefing_evidence_ids': ['1', '2', 'invented'],
            'priorities': [{
                'title_en': 'Verify event date', 'title_id': 'Verifikasi tanggal acara',
                'explanation_en': 'Saved posts mention dates.',
                'explanation_id': 'Unggahan menyebut tanggal.',
                'verification_en': 'Check the official event calendar.',
                'verification_id': 'Periksa kalender acara resmi.',
                'evidence_ids': ['2', 'invented'],
            }],
            'limitations_en': 'This is a saved collection, not a survey.',
            'limitations_id': 'Ini adalah kumpulan unggahan, bukan survei.',
        }, 'test-model')
    monkeypatch.setattr(brief, '_chunk', summarize_chunk)
    monkeypatch.setattr(brief, '_synthesize', synthesize)
    result, model = brief._make_brief(source, 'Registered Candidate', 30)
    assert set(seen) == {'1', '2'}
    assert result['analyzed_saved_posts'] == 2
    assert [r['id'] for r in result['briefing_sources']] == ['1', '2']
    assert [r['id'] for r in result['priorities'][0]['sources']] == ['2']
    assert result['legal_assessment_performed'] is False
    assert model == 'test-model'


def test_empty_source_rejected_without_fabricated_fallback():
    with pytest.raises(ValueError, match='No saved candidate text'):
        brief._make_brief([], 'Registered Candidate', 7)


def test_generator_filters_to_selected_period_and_deduplicates(monkeypatch):
    today = datetime.now(timezone.utc).date().isoformat()
    older = '2022-01-01'
    observed = []
    def feed(db, principal, candidate_id, payload):
        observed.append(payload)
        assert payload['published_after'] <= today
        return {'total': 3, 'posts': [
            {'id': 1, 'canonical_source_id': 'social:1', 'source_group_id': 'same-public-source', 'published_at': today,
             'platform': 'facebook', 'text': 'A public message', 'url': 'https://example.org/1',
             'relation': 'THIRD_PARTY_MENTION', 'engagement_total': 10},
            {'id': 3, 'canonical_source_id': 'social:3', 'source_group_id': 'same-public-source', 'published_at': today,
             'platform': 'facebook', 'text': 'A public message', 'url': 'https://example.org/1',
             'relation': 'OWN_POST', 'engagement_total': 10},
            {'id': 2, 'canonical_source_id': 'social:2', 'published_at': older,
             'platform': 'x', 'text': 'Old post', 'url': 'https://example.org/2',
             'relation': 'THIRD_PARTY_MENTION', 'engagement_total': 20},
        ]}
    monkeypatch.setattr(brief, 'profile_feed', feed)
    posts, total = brief._post_data(None, {'id': 'qa'}, '1', 30)
    assert total == 3
    assert [post['id'] for post in posts] == ['1']
    assert len(observed) == 1


def test_missing_brief_storage_status_is_explicit_and_never_charges(monkeypatch):
    """Shared read-only staging skips bootstrap DDL; no HTTP 500 loop."""
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.db import Base
    from app.models import WatchlistItem
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine, tables=[WatchlistItem.__table__])
    monkeypatch.setattr(brief, 'authorized_candidate', lambda *_: SimpleNamespace(id=123))
    monkeypatch.setattr(brief, 'has', lambda *_: True)
    calls = []
    monkeypatch.setattr(brief, '_make_brief', lambda *_: calls.append('charged'))
    try:
        with Session(engine) as db:
            status = brief.candidate_intelligence_action(
                db, {'id': 'qa'}, 'candidateIntelligenceBriefStatus', '123',
                {'period_days': 30})
            assert status == {
                'status': 'storage_unavailable',
                'reason': 'CANDIDATE_BRIEF_SCHEMA_MISSING',
                'paid_provider_called': False,
            }
            with pytest.raises(ValueError, match='schema migration'):
                brief.candidate_intelligence_action(
                    db, {'id': 'qa'}, 'candidateIntelligenceBriefGenerate', '123',
                    {'period_days': 30, 'confirm_ai_cost': True})
            assert not calls
    finally:
        engine.dispose()
