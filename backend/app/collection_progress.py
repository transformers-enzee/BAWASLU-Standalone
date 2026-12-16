"""Pure, read-only collection progress derived from durable worker checkpoints.

A provider search has no trustworthy total, so it must never display a
fabricated percentage. Percentages refer only to already-paid export delivery
where the provider has supplied an exact retained-row count.
"""
from datetime import datetime, timezone


PHASES = {'QUEUED','SUBMITTING','PROVIDER_RUNNING','EXPORTING','COMPLETE','INCOMPLETE','FAILED'}


def _nonnegative(value):
    return value if type(value) is int and value >= 0 else None


def provider_progress(status):
    """Sanitize only documented read-only SocialCrawl run progress.

    These counts measure upstream searches, NOT the local post export or
    progress of the overall collection. Never guess missing denominators.
    """
    if not isinstance(status, dict):
        return {}
    upstream = status.get('progress')
    upstream = upstream if isinstance(upstream, dict) else {}
    groups = upstream.get('by_group')
    groups = groups if isinstance(groups, dict) else {}
    group_totals = []
    for value in groups.values():
        if not isinstance(value, dict):
            continue
        done = _nonnegative(value.get('legs_done'))
        planned = _nonnegative(value.get('legs_planned'))
        if done is not None and planned is not None and done <= planned:
            group_totals.append((done, planned))
    completed = _nonnegative(upstream.get('legs_finished'))
    planned = _nonnegative(upstream.get('legs_planned'))
    if group_totals and len(group_totals) == len(groups):
        completed = sum(pair[0] for pair in group_totals)
        planned = sum(pair[1] for pair in group_totals)
    if planned is None or planned <= 0 or completed is None or completed > planned:
        completed = None
        planned = None
    rows = _nonnegative(upstream.get('rows_kept'))
    steps = upstream.get('stage')
    steps = steps if isinstance(steps, dict) else {}
    # Use provider-labelled stages only as status text, not percentages.
    stage = ('DELIVERING' if steps.get('V') in ('running','done') else
             'JUDGING' if steps.get('S') == 'done' and
                           steps.get('J') in ('running','done') else
             'SEARCHING')
    result = {'searches_completed':completed,'searches_planned':planned,
              'rows_found':rows,'stage':stage}
    return result if any(v is not None for v in (completed, planned, rows)) or steps else {}


def collection_outcome(run, meta):
    """Authoritative, display-only origin and delivery facts for this run.

    run.cached is the database fact; a provider-cache hit is NOT a new
    upstream search. A partial provider search and a complete downloaded export
    are independent facts. Do not import previous provider charges as new spend.
    """
    cached = bool(getattr(run, 'cached', False))
    source = ('LOCAL_REUSE' if cached and meta.get('local_reuse') is True else
              'PROVIDER_CACHED' if cached else 'NEW_COLLECTION')
    stop = meta.get('provider_stop_reason')
    partial = (run.status == 'PARTIAL')
    reason = ('CREDIT_LIMIT' if partial and stop == 'max_credits' else
              'PROVIDER_UNAVAILABLE' if partial and stop == 'service_unavailable'
              else 'INCOMPLETE' if partial else None)
    delivered = (meta.get('full_export_complete') is True and
                 meta.get('export_incomplete') is not True and
                 not meta.get('full_export_cursor'))
    return {'source_mode': source, 'partial_reason': reason,
            'delivered_export_complete': delivered}


def collection_progress(run, meta):
    meta = meta if isinstance(meta, dict) else {}
    state = meta.get('collection_progress')
    state = state if isinstance(state, dict) else {}
    phase = str(state.get('phase') or '').upper()
    if phase not in PHASES:
        phase = 'QUEUED' if run.status == 'QUEUED' else (
            'PROVIDER_RUNNING' if run.status == 'RUNNING' else
            'COMPLETE' if run.status in ('COMPLETED', 'PARTIAL') else 'FAILED')
    if run.status == 'QUEUED':
        phase = 'QUEUED'
    elif run.status in ('COMPLETED','PARTIAL'):
        # "PARTIAL" may mean all delivered rows were processed after a
        # credit-limited search, OR an interrupted export. Only the former may
        # display a complete export meter. Legacy COMPLETED remains compatible.
        incomplete = (meta.get('export_incomplete') is True or
                      bool(meta.get('full_export_cursor')) or
                      meta.get('full_export_complete') is False or
                      (run.status == 'PARTIAL' and meta.get('full_export_complete') is not True))
        phase = 'INCOMPLETE' if incomplete else 'COMPLETE'
    elif run.status == 'FAILED':
        phase = 'FAILED'
    exported = _nonnegative(state.get('exported_rows'))
    expected = _nonnegative(state.get('expected_rows'))
    pages = _nonnegative(state.get('pages_committed'))
    if pages is None:
        pages = len(meta.get('full_export_cursor_history') or [])
    if exported is None:
        exported = _nonnegative((meta.get('collection_diagnostics') or {}).get('raw_provider_items'))
    if expected is None and meta.get('provider_diagnostics_current') is not False:
        expected = _nonnegative((meta.get('provider_diagnostics') or {}).get('kept'))
    # Export percentage is an export metric, NEVER a fake entire-crawl percent.
    percent = None
    if phase == 'EXPORTING' and expected and exported is not None and exported <= expected:
        percent = min(99, round(exported * 100 / expected))
    elif phase == 'COMPLETE':
        percent = 100
    status_time = state.get('updated_at') or meta.get('worker_heartbeat_at')
    provider_live = meta.get('provider_live_progress')
    provider_live = provider_live if isinstance(provider_live, dict) else {}
    return {
        'phase': phase,
        **collection_outcome(run, meta),
        'provider_state': str(state.get('provider_state') or '')[:50],
        'exported_rows': exported,
        'expected_rows': expected,
        'pages_committed': pages,
        'export_percent': percent,
        'updated_at': status_time,
        'verified_percentage_scope': 'EXPORTED_PROVIDER_ROWS' if percent is not None and phase == 'EXPORTING'
                                     else 'COMPLETED' if phase == 'COMPLETE' else 'UNKNOWN',
        'provider_progress': {
            'searches_completed':_nonnegative(provider_live.get('searches_completed')),
            'searches_planned':_nonnegative(provider_live.get('searches_planned')),
            'rows_found':_nonnegative(provider_live.get('rows_found')),
            'stage':provider_live.get('stage') if provider_live.get('stage') in
                    ('SEARCHING','JUDGING','DELIVERING') else None,
        },
        'paid_provider_called': False,
    }


def update_collection_progress(meta, phase, *, exported_rows=None,
                               expected_rows=None, pages_committed=None,
                               provider_state=None):
    previous = meta.get('collection_progress')
    previous = previous if isinstance(previous,dict) else {}
    result = dict(previous)
    result['phase'] = phase
    result['updated_at'] = datetime.now(timezone.utc).isoformat()
    for key, value in (
        ('exported_rows',exported_rows),('expected_rows',expected_rows),
        ('pages_committed',pages_committed),('provider_state',provider_state)):
        if value is not None:
            result[key] = value
    meta['collection_progress'] = result
    return result
