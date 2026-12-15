"""On-demand monitoring insights: no silent AI usage, strict project/scope isolation."""
import json
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db import Base
from app.models import MonitoringCampaign, MonitoringInsightBrief
from app.monitoring_insights import (
    _compact_input, _generate, _samples, _safe_link, _snapshot, campaign_insight_action
)

DASHBOARD = {
    'campaign_id': '1',
    'evidence_count': 2,
    'applied_dashboard_scope': {
        'date_from': '', 'date_to': '', 'keyword': '', 'platforms': [],
        'sentiments': [], 'classifications': [], 'province': '', 'publisher': '',
        'engagement_min': None, 'engagement_max': None,
    },
    'statistics': {
        'messages': 2, 'engagement': 18, 'views': 200,
        'metrics_available': {'engagement': 1, 'views': 1},
    },
    'platforms': {'youtube': 2},
    'daily_trend': [
        {'date': '2026-12-01', 'count': 1},
        {'date': '2026-12-02', 'count': 1},
    ],
    'sentiment': {'Positive': 1, 'Pending assessment': 1},
    'topics_and_themes': {
        'categories': [
            {'name': 'Public service information', 'count': 2, 'sample_posts': [
                {'id': '12', 'platform': 'youtube', 'date': '2026-12-01',
                 'text': 'A public meeting was held.', 'url': 'https://example.org/post/12'},
                {'id': '13', 'platform': 'youtube', 'date': '2026-12-02',
                 'text': 'An information update was posted.', 'url': 'javascript:alert(1)'},
            ]}
        ]
    },
    'recent_posts': [],
    'insight_raw_samples': [
        {'id': '12','platform': 'youtube','date': '2026-12-01',
         'text_content': 'A public meeting was held.',
         'canonical_url': 'https://example.org/post/12'},
        {'id': '13','platform': 'youtube','date': '2026-12-02',
         'text_content': 'An information update was posted.',
         'canonical_url': 'javascript:alert(1)'},
    ],
}
BRIEF = {
    'version': 'MONITORING_INSIGHTS_V2',
    'executive_insight': 'An information update appeared later in the sample.',
    'what_changed': 'One saved post on each date.',
    'findings': [],
    'limitations': ['Small sample.'],
    'suggested_examinations': ['Read the original public posts.'],
    'sample_size': 2,
    'total_posts': 2,
    'source_coverage_note': 'Bounded sample only.',
}
ANALYST = {
    'id': '123', 'status': 'Active', 'role': 'National Administrator',
    'geographic_scope': 'Nationwide', 'permissions': {
        'view_intelligence': True, 'add_intelligence': True
    }
}


def test_samples_only_include_saved_source_ids_and_safe_links():
    samples = _samples(DASHBOARD)
    assert {s['id'] for s in samples} == {'12', '13'}
    assert samples[1]['url'] == ''
    assert _safe_link('javascript:alert(1)') == ''
    assert _safe_link('https://example.org/post/12') == 'https://example.org/post/12'


def test_insight_input_contains_raw_posts_not_processed_assessment_labels():
    scope, _, _, sources = _snapshot(DASHBOARD)
    payload = _compact_input(DASHBOARD, scope, sources)
    assert payload['sample_posts'][0]['text'] == 'A public meeting was held.'
    assert payload['daily_posts'] == DASHBOARD['daily_trend']
    assert payload['platform_counts'] == DASHBOARD['platforms']
    assert 'sentiment_counts' not in payload
    assert 'theme_counts' not in payload
    assert 'sentiment_classified_count' not in payload
    assert 'sample_method' in payload


def test_generation_keeps_two_complete_sentences_without_truncating(monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'mock-api-key')
    scope, _, _, sources = _snapshot(DASHBOARD)
    generated = {
        'executive_insight': 'The first notable change is documented. An extra sentence is deliberately excluded.',
        'what_changed': '',
        'findings': [
            {'title': 'First pattern', 'explanation': 'Post volume increased in the later days. Do not show extra text.',
             'evidence_ids': ['12'], 'confidence': 'MEDIUM'},
            {'title': 'Second pattern', 'explanation': 'Two raw excerpts describe public information updates.',
             'evidence_ids': ['13'], 'confidence': 'HIGH'},
            {'title': 'Unwanted third pattern', 'explanation': 'Never shown.',
             'evidence_ids': [], 'confidence': 'LOW'},
        ],
        'limitations': [], 'suggested_examinations': [],
    }
    with patch('app.monitoring_insights.httpx.Client') as client, patch(
        'app.monitoring_insights._response_output_text',
        return_value=json.dumps(generated)
    ):
        client.return_value.__enter__.return_value.post.return_value.json.return_value = {}
        brief, model = _generate(DASHBOARD, scope, sources)
        request = client.return_value.__enter__.return_value.post.call_args.kwargs['json']
        assert request['store'] is False
        assert 'EXACTLY 2 non-overlapping' in request['input'][0]['content']
        assert len(brief['findings']) == 2
        assert brief['executive_insight'] == 'The first notable change is documented.'
        assert brief['findings'][0]['explanation'] == 'Post volume increased in the later days.'
        assert brief['findings'][0]['sources'][0]['id'] == '12'
        assert brief['findings'][1]['explanation'] == 'Two raw excerpts describe public information updates.'
        assert '…' not in brief['executive_insight']


def test_snapshot_key_changes_when_filters_or_content_change():
    scope, key, fingerprint, _ = _snapshot(DASHBOARD)
    assert scope['platforms'] == []
    filtered = json.loads(json.dumps(DASHBOARD))
    filtered['applied_dashboard_scope']['platforms'] = ['youtube']
    assert _snapshot(filtered)[1] != key
    changed = json.loads(json.dumps(DASHBOARD))
    changed['insight_raw_samples'][0]['text_content'] = 'Updated text'
    assert _snapshot(changed)[2] != fingerprint


def test_raw_source_sample_ignores_saved_ai_category_samples():
    changed = json.loads(json.dumps(DASHBOARD))
    changed['topics_and_themes']['categories'][0]['sample_posts'][0]['text'] = 'Not a raw sample'
    assert [row['text'] for row in _samples(changed)] == [
        'A public meeting was held.', 'An information update was posted.'
    ]


def test_manual_generation_is_persisted_and_never_triggered_by_status(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path / 'insights.sqlite'))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        campaign = MonitoringCampaign(name='QA project', status='DRAFT', created_by='123')
        db.add(campaign)
        db.commit()
        with patch('app.campaigns.campaign_action', return_value=DASHBOARD), patch(
            'app.monitoring_insights._generate', return_value=(BRIEF, 'mock-model')
        ) as provider:
            current = campaign_insight_action(db, ANALYST, 'campaignInsightStatus', campaign.id, {})
            assert current['status'] == 'missing'
            provider.assert_not_called()
            with pytest.raises(ValueError, match='confirmation'):
                campaign_insight_action(db, ANALYST, 'campaignInsightGenerate', campaign.id, {})
            provider.assert_not_called()

            generated = campaign_insight_action(
                db, ANALYST, 'campaignInsightGenerate', campaign.id, {'confirm_ai_cost': True})
            assert generated['status'] == 'ready'
            assert generated['paid_provider_called'] is True
            assert provider.call_count == 1
            assert db.query(MonitoringInsightBrief).count() == 1

            # A second click on the same dataset is free unless force=True.
            cached = campaign_insight_action(
                db, ANALYST, 'campaignInsightGenerate', campaign.id, {'confirm_ai_cost': True})
            assert cached['cached'] is True and cached['paid_provider_called'] is False
            assert provider.call_count == 1
            again = campaign_insight_action(db, ANALYST, 'campaignInsightStatus', campaign.id, {})
            assert again['brief']['executive_insight'] == BRIEF['executive_insight']
            assert provider.call_count == 1

            forced = campaign_insight_action(
                db, ANALYST, 'campaignInsightGenerate', campaign.id,
                {'confirm_ai_cost': True, 'force': True})
            assert forced['paid_provider_called'] is True and provider.call_count == 2
            assert db.query(MonitoringInsightBrief).count() == 1

            viewer = {**ANALYST, 'id': 'viewer',
                      'permissions': {'view_intelligence': True}}
            with pytest.raises(PermissionError, match='analyst'):
                campaign_insight_action(db, viewer, 'campaignInsightGenerate',
                                        campaign.id, {'confirm_ai_cost': True})
            assert provider.call_count == 2

            modified = json.loads(json.dumps(DASHBOARD))
            modified['statistics']['messages'] = 3
        with patch('app.campaigns.campaign_action', return_value=modified):
            stale = campaign_insight_action(db, ANALYST, 'campaignInsightStatus', campaign.id, {})
        assert stale['status'] == 'stale' and 'brief' not in stale
