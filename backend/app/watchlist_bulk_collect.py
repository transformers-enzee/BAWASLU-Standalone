"""One-click, explicitly approved manual collection of registered public accounts.

Provider requests stay independent for author attribution, page checkpoints,
budget accounting, and per-platform outcomes. All operations are scoped to one
authorized candidate. Online news and unsupported services are never fetched.
"""
import hashlib
import json

MAX_ACCOUNTS=25

def _signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,separators=(',',':')).encode()).hexdigest()

def bulk_action(db,actor,action,data,candidate_id):
    from .access import has,allowed
    from .models import SourceAccount,WatchlistAccountSync
    from .registry import registry_action,_require_watchlist
    from .watchlist_auto import SUPPORTED,identity,readiness,recovery_plan_for
    from .watchlist_coverage_v13 import scope_key
    if not has(actor,'manage_watchlist'):
        raise PermissionError('Manage Watchlist permission required')
    watch=_require_watchlist(db,actor,candidate_id)
    if watch.status!='Active':
        raise ValueError('Activate candidate tracking first')
    payload=data if isinstance(data,dict) else {}
    accounts=db.query(SourceAccount).filter(
        SourceAccount.watchlist_id==watch.id).order_by(SourceAccount.id).all()
    if len(accounts)>MAX_ACCOUNTS:
        raise ValueError('A maximum of 25 registered public accounts can be collected in one request')
    eligible=[]
    skipped=[]
    signatures=[]
    recovery_runs={}
    for account in accounts:
        platform,handle=identity(account)
        state=db.get(WatchlistAccountSync,account.id)
        # Include identity and state in the preview token so changes to an
        # account or an in-progress collection invalidate old confirmations.
        signatures.append([str(account.id),account.platform,account.url,account.handle,
                           str(account.province or ''),str(account.regency_city or ''),
                           str(state.state) if state else None,
                           str(state.last_checked_at) if state and state.last_checked_at else None,
                           str(state.started_at) if state and state.started_at else None,
                           str(state.last_post_id) if state else None])
        row={'account_id':str(account.id),'platform':platform,
             'handle':str(account.handle or ''),'max_credits_estimate':2,
             'collection_mode':'FRESH'}
        if not allowed(actor,account):
            skipped.append({**row,'reason':'Account access unavailable'})
            continue
        if platform not in SUPPORTED or not handle:
            skipped.append({**row,'reason':'Unsupported platform or invalid registered profile URL'})
            continue
        # Continue an authenticated saved page rather than silently starting
        # a fresh check. Unknown outcomes and terminal gaps stay excluded.
        if state and state.state=='RECOVERY_REQUIRED' and scope_key(account)==scope_key(watch):
            plan=recovery_plan_for(db,account,state)
            if plan and plan['mode']=='CONTINUE' and readiness()['manual_fetch_available']:
                recovery_runs[str(account.id)]=str(plan['run_id'])
                eligible.append({**row,'max_credits_estimate':1,
                                 'collection_mode':'CONTINUE'})
                continue
            if plan and plan['mode']=='RESTART_TERMINAL_GAP':
                skipped.append({**row,'reason':
                    'Fresh check requires separate approval in Social Media Profiles.'})
                continue
        try:
            result=registry_action(db,actor,'requestAccountFetch',
                {'account_id':str(account.id),'preview':True},str(watch.id))
            if result.get('status')=='READY':
                eligible.append(row)
            else:
                skipped.append({**row,'reason':str(result.get('reason') or
                            'Collection not available: '+str(result.get('status')))[:220]})
        except (ValueError,PermissionError) as exc:
            skipped.append({**row,'reason':str(exc)[:220]})
    ready=readiness()
    fingerprint=_signature({
        'actor_id':str(actor.get('id')),'watchlist_id':str(watch.id),
        'candidate_status':watch.status,'accounts':signatures,
        'eligible':[(a['account_id'],a['collection_mode'],
                     recovery_runs.get(a['account_id']),a['max_credits_estimate'])
                    for a in eligible],
        'provider_configured':ready['provider_configured'],
        'daily_credit_limit':ready['daily_credit_limit'],
    })
    response={
        'status':'READY' if eligible else 'NO_ELIGIBLE_ACCOUNTS',
        'candidate_id':str(watch.id),'eligible':eligible,'skipped':skipped,
        'account_count':len(accounts),'eligible_count':len(eligible),
        'max_credits_estimate':sum(a['max_credits_estimate'] for a in eligible),
        'preview_token':fingerprint,
        'paid_provider_called':False,
        'approval_required':True,
    }
    if action=='watchlistBulkFetchPreview':return response
    if action!='watchlistBulkFetchStart':raise ValueError('Unknown account collection action')
    if payload.get('confirmed') is not True:
        raise ValueError('Explicit confirmation required for bulk account collection')
    if not isinstance(payload.get('preview_token'),str) or payload['preview_token']!=fingerprint:
        raise ValueError('Account availability changed. Review bulk collection and its cost again')
    if not eligible:
        return {**response,'status':'NO_ELIGIBLE_ACCOUNTS','queued':[]}
    # Do not silently start a subset if accounts changed after confirmation.
    queued=[]
    latest_skipped=list(skipped)
    for row in eligible:
        request={'account_id':row['account_id'],'confirmed':True}
        if row['collection_mode']=='CONTINUE':
            request['recovery_run_id']=recovery_runs[row['account_id']]
        try:
            # Revalidate recovery authorization and credit limits per source.
            result=registry_action(db,actor,'requestAccountFetch',request,str(watch.id))
            if result.get('status')=='QUEUED':
                queued.append(result)
            else:
                latest_skipped.append({**row,'reason':str(result.get('reason') or
                                    'Not queued: '+str(result.get('status')))[:220]})
        except (ValueError,PermissionError) as exc:
            latest_skipped.append({**row,'reason':str(exc)[:220]})
    return {
        'status':'QUEUED' if queued else 'NO_ELIGIBLE_ACCOUNTS',
        'candidate_id':str(watch.id),
        'queued_account_ids':[str(a['account_id']) for a in queued],
        'queued_count':len(queued),
        'max_credits_estimate':sum(int(a.get('max_credits_estimate') or 2)
                                     for a in queued),
        'skipped':latest_skipped,
        # These server-generated contexts are stripped by the API handler,
        # never returned to the browser or accepted from the browser.
        'dispatches':queued,
        'paid_provider_called':False,
    }


def run_approved_bulk(dispatches):
    """Sequential background delivery, never aggregate provider responses.

    The existing sync_account implements account-level advisory lock, credit
    reservation, idempotency, author verification, and source deduplication.
    Each account is independently recoverable after partial/provider errors.
    """
    from .watchlist_auto import sync_account
    import logging
    log=logging.getLogger(__name__)
    for request in dispatches:
        try:
            sync_account(int(request['account_id']),None,request.get('campaign_id'),
                         True,request.get('recovery_run_id'),
                         dispatch_context=request['dispatch_context'])
        except Exception:
            log.exception('Bulk account fetch failed for one account; remaining approved accounts continue')
