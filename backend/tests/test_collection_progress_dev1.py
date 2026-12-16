"""Regression: provider status and durable export checkpoints are not fabricated progress."""
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from app.collection_progress import collection_progress, update_collection_progress, provider_progress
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


def test_full_export_commits_truthful_intermediate_progress_without_provider_calls():
    """A single 252-row provider page must not display 0/252 until the end."""
    from app.prism_full_export import ingest_full_export
    saved=[]
    progress={'phase':'EXPORTING','exported_rows':0,'expected_rows':252,'pages_committed':0}
    meta={'full_collection':True,'body':{'limit':500},
          'provider_diagnostics':{'kept':252},'provider_diagnostics_current':True,
          'collection_progress':progress}
    record=SimpleNamespace(status='RUNNING',result_count=0,credits_used=51,
                           query_json=json.dumps(meta),cached=False,error_text='')
    campaign=SimpleNamespace(id=8,last_success_at=None)
    class Database:
        def flush(self):pass
        def commit(self):
            row=json.loads(record.query_json)
            state=row.get('collection_progress') or {}
            if state.get('phase')=='EXPORTING':
                saved.append((state.get('exported_rows'),state.get('pages_committed'),
                              record.result_count))
    db=Database()
    def checkpoint(*args,**kwargs):
        return record,json.loads(record.query_json)
    def store(_db,_run,_campaign,chunk,**kwargs):
        assert 0<len(chunk)<=50
        assert kwargs['full_assessment'] and kwargs['commit'] is False
        return record.result_count+len(chunk)
    posts=[{'id':str(n),'platform':'instagram'} for n in range(252)]
    with patch('app.prism_discover.reconcile_collection_jobs'):
        ingest_full_export(db,campaign,record,meta,{'items':posts},{},
                           {'status':'completed','run_id':'run_fixture'},
                           checkpoint,store,lambda x:x)
    assert [row[0] for row in saved]==[50,100,150,200,250,252]
    assert all(row[1]==0 for row in saved)  # Page not committed prematurely.
    assert [row[2] for row in saved]==[50,100,150,200,250,252]
    state=json.loads(record.query_json)
    assert state['collection_progress']['phase']=='COMPLETE'
    assert state['collection_progress']['exported_rows']==252
    assert state['collection_progress']['pages_committed']==1
    assert state['full_export_complete'] is True
    assert 'full_export_inflight' not in state
    assert record.result_count==252
    assert record.status=='COMPLETED'


def test_export_resumes_exact_partial_page_without_double_counting():
    """Committed sub-page offsets fence replay of the same paid export."""
    from app.prism_full_export import ingest_full_export
    meta={'full_collection':True,'body':{'limit':500},
          'provider_diagnostics':{'kept':125},'provider_diagnostics_current':True,
          'collection_progress':{'phase':'EXPORTING','exported_rows':0}}
    record=SimpleNamespace(status='RUNNING',result_count=0,credits_used=2,
                           query_json=json.dumps(meta),cached=False,error_text='')
    campaign=SimpleNamespace(id=8,last_success_at=None)
    failed=[False]
    class Database:
        def flush(self):pass
        def commit(self):
            progress=json.loads(record.query_json).get('collection_progress') or {}
            if progress.get('exported_rows')==100 and not failed[0]:
                failed[0]=True
                raise RuntimeError('simulated process death after committed batch')
    db=Database()
    def checkpoint(*args,**kwargs):return record,json.loads(record.query_json)
    def store(_db,_run,_c,chunk,**kwargs):return record.result_count+len(chunk)
    posts=[{'id':str(i),'platform':'youtube'} for i in range(125)]
    with patch('app.prism_discover.reconcile_collection_jobs'):
        try:
            ingest_full_export(db,campaign,record,meta,{'items':posts},{},
                               {'status':'completed','run_id':'run_fixture'},
                               checkpoint,store,lambda x:x)
            assert False,'Expected simulated worker stop'
        except RuntimeError as exc:
            assert 'simulated process death' in str(exc)
        partial=json.loads(record.query_json)
        assert partial['full_export_inflight']['processed']==100
        assert partial['collection_progress']['exported_rows']==100
        assert record.result_count==100
        changed=[dict(post) for post in posts]
        changed[0]['id']='different'
        try:
            ingest_full_export(db,campaign,record,partial,{'items':changed},{},
                               {'status':'completed','run_id':'run_fixture'},
                               checkpoint,store,lambda x:x)
            assert False,'Changed provider page must not be silently accepted'
        except ValueError as exc:
            assert 'Saved partial export page changed' in str(exc)
        assert record.result_count==100
        ingest_full_export(db,campaign,record,partial,{'items':posts},{},
                           {'status':'completed','run_id':'run_fixture'},
                           checkpoint,store,lambda x:x)
    final=json.loads(record.query_json)
    assert record.result_count==125
    assert final['collection_progress']['exported_rows']==125
    assert final['collection_progress']['pages_committed']==1
    assert 'full_export_inflight' not in final


def test_real_socialcrawl_search_progress_is_distinct_from_local_export():
    provider={'status':'running','progress':{
        'rows_kept':17,'stage':{'S':'running','J':'pending','V':'pending'},
        'by_group':{'main':{'legs_done':3,'legs_planned':8},
                    'secondary':{'legs_done':2,'legs_planned':4}}}}
    live=provider_progress(provider)
    assert live['searches_completed']==5
    assert live['searches_planned']==12
    assert live['rows_found']==17
    state=collection_progress(run(),{
        'provider_live_progress':live,
        'collection_progress':{'phase':'PROVIDER_RUNNING','updated_at':'2026-12-16T00:00:00Z'}})
    assert state['provider_progress']==live
    assert state['export_percent'] is None
    assert state['verified_percentage_scope']=='UNKNOWN'
    assert state['exported_rows'] is None
    assert state['paid_provider_called'] is False


def test_provider_progress_missing_or_invalid_counts_never_invents_percentage():
    assert provider_progress({'status':'queued'})=={}
    assert provider_progress({'progress':{'rows_kept':'100',
        'by_group':{'main':{'legs_done':9,'legs_planned':2}}}})=={}
    assert provider_progress({'progress':{'legs_finished':4,'legs_planned':10,
        'rows_kept':6,'stage':{'S':'running'}}})=={
        'searches_completed':4,'searches_planned':10,
        'rows_found':6,'stage':'SEARCHING'}


def test_partially_saved_provider_results_keep_true_search_and_export_counts():
    upstream=provider_progress({'progress':{
        'rows_kept':286,'by_group':{'default':{'legs_done':5,'legs_planned':5}},
        'stage':{'S':'done','J':'done','V':'done'}}})
    meta={'provider_live_progress':upstream,'full_export_complete':True}
    update_collection_progress(meta,'COMPLETE',exported_rows=286,expected_rows=286,
        pages_committed=1,provider_state='paused')
    result=collection_progress(run('PARTIAL'),meta)
    assert result['provider_progress']['rows_found']==286
    assert result['exported_rows']==286
    assert result['export_percent']==100
    assert result['pages_committed']==1



def test_provider_cached_partial_has_zero_new_spend_and_preserves_original_credit_stop():
    """Mirror the observed BAWASLU run #72: a 0-credit cached copy of run #71."""
    previous=run('PARTIAL')
    previous.cached=True
    previous.credits_used=0
    meta={'full_export_complete':True,'export_incomplete':False,
          'provider_stop_reason':'max_credits','provider_spent_total':50,
          'provider_live_progress':{'rows_found':286,'stage':'DELIVERING'},
          'collection_progress':{'phase':'COMPLETE','exported_rows':286,
             'expected_rows':286,'pages_committed':1}}
    result=collection_progress(previous,meta)
    assert result['source_mode']=='PROVIDER_CACHED'
    assert result['partial_reason']=='CREDIT_LIMIT'
    assert result['delivered_export_complete'] is True
    assert result['phase']=='COMPLETE'
    assert result['export_percent']==100
    assert result['provider_progress']['rows_found']==286
    assert previous.credits_used==0
    assert meta['provider_spent_total']==50


def test_fresh_partial_credit_limit_and_local_reuse_are_distinct():
    fresh=run('PARTIAL')
    fresh.cached=False
    fresh.credits_used=50
    meta={'full_export_complete':True,'provider_stop_reason':'max_credits',
          'collection_progress':{'phase':'COMPLETE','exported_rows':286,
             'expected_rows':286,'pages_committed':1}}
    outcome=collection_progress(fresh,meta)
    assert outcome['source_mode']=='NEW_COLLECTION'
    assert outcome['partial_reason']=='CREDIT_LIMIT'
    assert outcome['delivered_export_complete'] is True
    local=run('COMPLETED')
    local.cached=True
    local.credits_used=0
    linked=collection_progress(local,{'local_reuse':True,'full_export_complete':True})
    assert linked['source_mode']=='LOCAL_REUSE'
    assert linked['partial_reason'] is None


def test_partial_export_never_displays_100_percent_without_verified_delivery():
    partial=run('PARTIAL')
    partial.cached=False
    meta={'provider_stop_reason':'max_credits','export_incomplete':True,
          'full_export_complete':False,
          'collection_progress':{'phase':'COMPLETE','exported_rows':50,
             'expected_rows':286,'pages_committed':0}}
    state=collection_progress(partial,meta)
    assert state['phase']=='INCOMPLETE'
    assert state['export_percent'] is None
    assert state['verified_percentage_scope']=='UNKNOWN'
    assert state['delivered_export_complete'] is False
    assert state['partial_reason']=='CREDIT_LIMIT'


def test_unknown_partial_reason_not_labeled_credit_limit():
    incomplete=run('PARTIAL')
    incomplete.cached=False
    state=collection_progress(incomplete,{'export_incomplete':True,
        'provider_stop_reason':'unknown_provider_error'})
    assert state['partial_reason']=='INCOMPLETE'
    assert state['phase']=='INCOMPLETE'
