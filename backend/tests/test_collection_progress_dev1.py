"""Regression: provider status and durable export checkpoints are not fabricated progress."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.collection_progress import collection_progress, update_collection_progress
from app.raw_insight_sampling import RawInsightSampler


def run(status='RUNNING'):
    return SimpleNamespace(id=31, provider='SOCIALCRAWL_PRISM',
        status=status, result_count=12, credits_used=4, error_text='')


def test_queued_and_running_have_no_fake_percentage():
    queued=collection_progress(run('QUEUED'),{})
    assert queued['phase']=='QUEUED'
    assert queued['export_percent'] is None
    assert queued['verified_percentage_scope']=='UNKNOWN'
    ongoing=collection_progress(run(),{'collection_progress':{'phase':'PROVIDER_RUNNING',
        'provider_state':'running','updated_at':'2026-12-15T00:00:00Z'}})
    assert ongoing['phase']=='PROVIDER_RUNNING'
    assert ongoing['export_percent'] is None
    assert ongoing['exported_rows'] is None
    assert ongoing['paid_provider_called'] is False


def test_export_has_verified_rows_not_fake_crawl_percent():
    meta={}
    update_collection_progress(meta,'EXPORTING',exported_rows=70,
        expected_rows=200,pages_committed=2,provider_state='completed')
    result=collection_progress(run(),meta)
    assert result['exported_rows']==70
    assert result['expected_rows']==200
    assert result['pages_committed']==2
    assert result['export_percent']==35
    assert result['verified_percentage_scope']=='EXPORTED_PROVIDER_ROWS'
    update_collection_progress(meta,'EXPORTING',exported_rows=200,
        expected_rows=200,pages_committed=5)
    assert collection_progress(run(),meta)['export_percent']==99
    assert collection_progress(run('COMPLETED'),meta)['export_percent']==100
    uncertain=collection_progress(run(),{'collection_progress':{'phase':'EXPORTING',
        'exported_rows':70,'pages_committed':2}})
    assert uncertain['export_percent'] is None
    assert uncertain['exported_rows']==70


def test_active_collection_with_early_assessment_ids_remains_collecting():
    from app.activation_assessment import status
    meta={'assessment_result_ids':[12,13], 'worker_heartbeat_at':datetime.now(timezone.utc).isoformat(),
        'collection_progress':{'phase':'EXPORTING','exported_rows':120,'expected_rows':300,
                                'pages_committed':2}}
    active=run()
    active.query_json=json.dumps(meta)
    with patch('app.activation_assessment._run',return_value=(SimpleNamespace(id=3),active)), \
         patch('app.prism_discover.heartbeat_stale',return_value=False), \
         patch('app.activation_assessment.remaining_budget',return_value={}):
        response=status(None,{'id':'analyst'},3,31)
    assert response['stage']=='COLLECTING'
    assert response['posts_saved']==12
    assert response['collection_progress']['export_percent']==40
    assert response['completed']==0
    assert response['progress_percent']==0


def test_raw_samples_span_quiet_peak_and_multiple_platforms():
    sampler=RawInsightSampler()
    cases=[
        ('11','youtube','2026-11-01','Low volume public information.',3),
        ('12','youtube','2026-11-20','New public information message.',15),
        ('13','x','2026-11-20','A user commented on the information.',100),
        ('14','facebook','2026-12-01','An official account posted an update.',8),
        ('15','x','2026-12-01','A second personal reaction appeared.',60),
        ('16','tiktok','2026-12-10','A new social discussion appeared.',80),
    ]
    for rid,platform,day,text,engagement in cases:
        sampler.observe(result_id=rid,platform=platform,day=day,text=text,
                        url='https://example.org/'+rid,engagement=engagement)
    chosen=sampler.choose({'2026-11-01':1,'2026-11-20':30,
                           '2026-12-01':4,'2026-12-10':55})
    assert {r['date'] for r in chosen} >= {'2026-11-01','2026-12-10','2026-11-20'}
    assert {r['platform'] for r in chosen} >= {'youtube','x','facebook','tiktok'}
    assert len(chosen)==len({r['id'] for r in chosen})
    assert all('text_content' in r for r in chosen)
