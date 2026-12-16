"""Read already-paid result pages, committing only verified cursors."""
import json
import os
from datetime import datetime,timezone
from urllib.parse import urlencode,urlsplit,urlunsplit,parse_qsl
import hashlib
import httpx

from .collection_progress import update_collection_progress

def export_url(value,cursor=None):
    """Accept a run URL or JSONL URL, preserving existing query filters."""
    u=urlsplit(str(value))
    path=u.path.rstrip('/')
    if not path.endswith('/results.jsonl'):path+='/results.jsonl'
    params=[(k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if k!='cursor']
    if cursor is not None:params.append(('cursor',cursor))
    return urlunsplit((u.scheme,u.netloc,path,urlencode(params),''))

def parse_export_page(body):
    """The final nonblank line is exactly one continuation/completion marker."""
    items=[];next_cursor=None;complete=False;terminal=False
    for line in body.split('\n'):
        if not line.strip():continue
        if terminal:raise ValueError('Provider export contains data after terminal marker')
        obj=json.loads(line)
        if not isinstance(obj,dict):raise ValueError('Invalid provider export row')
        if 'complete' in obj or 'next_cursor' in obj:
            if 'id' in obj or 'platform' in obj or ('complete' in obj and 'next_cursor' in obj):
                raise ValueError('Conflicting provider export marker')
            terminal=True
            if 'complete' in obj:
                if obj['complete'] is not True:raise ValueError('Invalid provider completion marker')
                complete=True
            else:
                next_cursor=obj['next_cursor']
                if not isinstance(next_cursor,str) or not next_cursor.strip():
                    raise ValueError('Invalid provider continuation cursor')
        else:
            if not obj.get('id') or not obj.get('platform'):
                raise ValueError('Provider export row missing source identity')
            items.append(obj)
    if not terminal:raise ValueError('Provider export did not return a completion marker or cursor')
    return items,next_cursor,complete

def cursor_key(cursor):
    return hashlib.sha256(json.dumps(cursor,ensure_ascii=False).encode()).hexdigest()

def read_export_page(url,cursor,safe_url):
    key=os.getenv('SOCIALCRAWL_API_KEY','').strip()
    if not key:raise ValueError('SOCIALCRAWL_API_KEY is not configured')
    with httpx.Client(timeout=65,follow_redirects=False) as client:
        response=client.get(safe_url(export_url(url,cursor)),headers={'x-api-key':key})
    response.raise_for_status()
    return parse_export_page(response.text)

def ingest_full_export(db,c,run,meta,data,nxt,status,checkpoint,store,safe_url):
    # A cursor belongs to a specific retained-result snapshot. If the provider
    # explicitly reports a changed version, restart the already-paid GET export.
    # Cumulative screened IDs and evidence links are retained to prevent replay.
    version=status.get('version')
    old_version=meta.get('full_export_provider_version')
    if version is not None and old_version is not None and version!=old_version:
        from .prism_continuation_v13 import reset_export
        run,meta=checkpoint(status,status.get('run_id'),persist=False)
        stop=meta.get('provider_stop_reason')
        reset_export(meta)
        update_collection_progress(meta,'EXPORTING',exported_rows=0,pages_committed=0)
        meta['provider_stop_reason']=stop
        meta['full_export_provider_version']=version
        run.query_json=json.dumps(meta,ensure_ascii=False)
        db.commit()
    cursor=meta.get('full_export_cursor')
    seen=set(meta.get('full_export_cursor_history') or [])
    def persist(items,next_cursor,complete):
        nonlocal run,meta
        if any(not isinstance(item,dict) or not item.get('id') or not item.get('platform') for item in items):
            raise ValueError('Provider export row missing source identity')
        if complete and next_cursor is not None:raise ValueError('Conflicting provider export marker')
        if not complete and not next_cursor:raise ValueError('Provider export did not return a continuation cursor')
        # One JSONL page can contain hundreds of posts. Save verifiable
        # sub-page checkpoints so officers see real imported/saved counts,
        # rather than 0/252 until the entire page finishes processing.
        # The upstream page cursor is NOT advanced until the complete page
        # and its terminal marker are validated and committed.
        page_digest=hashlib.sha256(json.dumps(
            [items,next_cursor,complete],sort_keys=True,ensure_ascii=False,
            separators=(',',':')).encode('utf-8')).hexdigest()
        page_key=cursor_key(cursor)
        in_flight=meta.get('full_export_inflight')
        if in_flight is not None:
            if (not isinstance(in_flight,dict) or
                in_flight.get('cursor_key')!=page_key or
                in_flight.get('digest')!=page_digest or
                type(in_flight.get('processed')) is not int or
                not 0<=in_flight['processed']<=len(items) or
                type(in_flight.get('base_exported')) is not int):
                raise ValueError('Saved partial export page changed; recovery review required')
            processed=in_flight['processed']
            base_exported=in_flight['base_exported']
        else:
            processed=0
            base_exported=int((meta.get('collection_progress') or {}).get('exported_rows') or 0)
        kept=(meta.get('provider_diagnostics') or {}).get('kept') if meta.get('provider_diagnostics_current') is not False else None
        # A false provider completion marker must reject the entire page
        # BEFORE the first intermediate commit, preserving the old safety
        # contract: never persist incomplete retained data as final evidence.
        # base_exported is the already committed row count before this page,
        # whereas len(items) covers the *entire* validated page, including any
        # previously committed in-flight chunks after a worker interruption.
        # This check rejects false terminal markers before saving any more
        # evidence. The provider is not called again and credits are unchanged.
        cumulative_verified=base_exported+len(items)
        if complete and type(kept) is int and kept>cumulative_verified:
            raise ValueError('Provider reports additional retained rows; export completeness cannot be verified')
        for offset in range(processed,len(items),50):
            run,meta=checkpoint(status,status.get('run_id'),persist=False)
            end=min(offset+50,len(items))
            run.result_count=store(db,run,c,items[offset:end],full_assessment=True,commit=False)
            db.flush()
            meta=json.loads(run.query_json or '{}')
            meta['full_export_inflight']={
                'cursor_key':page_key,'digest':page_digest,
                'base_exported':base_exported,'processed':end}
            update_collection_progress(
                meta,'EXPORTING',exported_rows=base_exported+end,
                expected_rows=kept if type(kept) is int and kept>=0 else None,
                pages_committed=max(0,len(seen)-1),
                provider_state=str(status.get('status') or 'completed'))
            run.query_json=json.dumps(meta,ensure_ascii=False)
            # Each committed count corresponds to *saved* evidence, not
            # an optimistic client timer or a download byte estimate.
            db.commit()
        run,meta=checkpoint(status,status.get('run_id'),persist=False)
        meta=json.loads(run.query_json or '{}')
        diag=meta.get('collection_diagnostics') or {}
        kept=(meta.get('provider_diagnostics') or {}).get('kept') if meta.get('provider_diagnostics_current') is not False else None
        scanned=int(diag.get('raw_provider_items') or 0)
        if complete and type(kept) is int and kept>max(scanned,cumulative_verified):
            raise ValueError('Provider reports additional retained rows; export completeness cannot be verified')
        requested=(meta.get('body') or {}).get('limit')
        meta['provider_limit_reached']=bool(type(requested) is int and requested>0 and
            (scanned>=requested or (type(kept) is int and kept>=requested)))
        if version is not None:meta['full_export_provider_version']=version
        # The committed sub-page chunks already advanced this counter.
        # Never count the same page twice after a crash/recovery replay.
        cumulative_rows=base_exported+len(items)
        meta.pop('full_export_inflight',None)
        update_collection_progress(
            meta,'COMPLETE' if complete else 'EXPORTING',
            exported_rows=cumulative_rows,
            expected_rows=kept if type(kept) is int and kept>=0 else None,
            # A completed inline delivery is one real page, even when the
            # provider omits the separate results_url / cursor protocol.
            pages_committed=len(seen) if nxt.get('results_url') else int(complete),
            provider_state=str(status.get('status') or 'completed'))
        meta['full_export_cursor_history']=sorted(seen)
        meta['full_export_cursor']=next_cursor
        meta['full_export_complete']=complete
        meta['export_incomplete']=not complete
        meta['submission_uncertain']=False
        meta['watermark']=None
        if complete:
            # Repair only the run's own previously accepted ordinary project links.
            # This is database-only and shares the final export transaction.
            from .prism_discover import reconcile_collection_jobs
            db.flush()
            reconcile_collection_jobs(db,c.id,meta.get('assessment_result_ids') or [])
            run.status='COMPLETED' if status.get('status')=='completed' else 'PARTIAL'
            last=meta.get('last_continuation') or {}
            if last.get('outcome')=='ACKNOWLEDGED_EXPORT_PENDING':
                last['outcome']='EXPORT_SAVED' if run.status=='COMPLETED' else 'PARTIAL_EXPORT_SAVED'
                last['spent_after']=meta.get('provider_spent_total')
            if run.status=='COMPLETED':
                if meta.get('development_credit_cap') is None and not meta.get('provider_limit_reached') and meta.get('provider_stop_reason') not in ('max_credits','service_unavailable'):
                    meta['watermark']=nxt.get('watermark')
                    c.last_success_at=datetime.now(timezone.utc).replace(tzinfo=None)
        run.query_json=json.dumps(meta,ensure_ascii=False)
        db.commit()
    if meta.get('full_export_complete'):
        persist([],None,True);return
    results_url=nxt.get('results_url')
    if not results_url:
        items=list(data.get('items') or [])
        kept=(meta.get('provider_diagnostics') or {}).get('kept') if meta.get('provider_diagnostics_current') is not False else None
        if cursor is not None or (data.get('pagination') or {}).get('next_cursor') or type(kept) is not int or kept!=len(items):
            raise ValueError('Provider export completeness cannot be verified; recover stored run')
        persist(items,None,True);return
    url=export_url(results_url)
    while True:
        key=cursor_key(cursor)
        if key in seen:raise ValueError('Provider export cursor repeated; recover after review')
        items,next_cursor,complete=read_export_page(url,cursor,safe_url)
        if next_cursor is not None and (cursor_key(next_cursor)==key or cursor_key(next_cursor) in seen):
            raise ValueError('Provider export cursor repeated; recover after review')
        seen.add(key)
        persist(items,next_cursor,complete)
        if complete:return
        cursor=next_cursor
