"""Conservative account feed coverage and recurring project binding helpers."""
import json
from .candidate_identity_v13 import normalize_name

def pagination_meta(posts):
    if not isinstance(posts,dict):return {}
    nested=posts.get('pagination')
    return nested if isinstance(nested,dict) else posts


def page_coverage(posts):
    """Only explicit provider metadata establishes a completed walk."""
    if not isinstance(posts,dict):return 'UNKNOWN'
    meta=pagination_meta(posts)
    if meta.get('has_more') is True or meta.get('next_cursor'):return 'PARTIAL'
    if meta.get('has_more') is False and meta.get('stopped_at') in ('known_id','since','end',None):
        return 'COMPLETE'
    return 'UNKNOWN'

def checkpoint(previous,newest,coverage):
    # Do not cross a gap. A partial or unknown walk needs backfill first.
    return newest if newest and coverage=='COMPLETE' else previous

def scope_key(record):
    return (normalize_name(getattr(record,'province','')),
            normalize_name(getattr(record,'regency_city','')))

def same_collection_scope(account,watch,campaign):
    return (campaign is not None and getattr(campaign,'status',None)!='DELETED'
            and scope_key(account)==scope_key(watch)==scope_key(campaign))

def recurring_bindings(raw):
    """Explicit administrator binding, not inferred from historical search links.

    Mapping is account ID -> campaign ID. Invalid configuration fails closed.
    This parser alone does not authorize collection or alter a campaign.
    """
    if not raw:return {}
    try:values=json.loads(raw)
    except (TypeError,ValueError):raise ValueError('Invalid recurring campaign bindings') from None
    if not isinstance(values,dict):raise ValueError('Recurring bindings must be an object')
    out={}
    for account,campaign in values.items():
        if not isinstance(account,str) or not account.isascii() or not account.isdigit() or int(account)<1:
            raise ValueError('Invalid recurring account ID')
        if type(campaign) is not int or campaign<1:raise ValueError('Invalid recurring campaign ID')
        if int(account) in out:raise ValueError('Duplicate recurring account ID')
        out[int(account)]=campaign
    return out


def candidate_intervals(raw):
    """Explicit administrator per-person intervals; null means manual only.
    An empty object opts every profile out. Unset retains legacy global policy.
    Invalid configuration must never fall back to paid collection.
    """
    if raw is None or raw=='':return None
    try:values=json.loads(raw)
    except (TypeError,ValueError):raise ValueError('Invalid candidate monitoring intervals') from None
    if not isinstance(values,dict):raise ValueError('Candidate intervals must be an object')
    result={}
    for key,value in values.items():
        if not isinstance(key,str) or not key.isascii() or not key.isdigit() or int(key)<1 or str(int(key))!=key:
            raise ValueError('Invalid candidate ID')
        if value is not None and (type(value) is not int or not 15<=value<=1440):
            raise ValueError('Candidate interval must be 15–1440 minutes or null')
        result[int(key)]=value
    return result


def interval_for_candidate(raw,candidate_id,default):
    values=candidate_intervals(raw)
    return default if values is None else values.get(int(candidate_id))


def coverage_record(posts,previous,newest):
    """Retain recovery metadata without exposing opaque provider cursors to UI."""
    status=page_coverage(posts)
    meta=pagination_meta(posts)
    cursor=meta.get('next_cursor')
    return {'coverage_status':status,'previous_checkpoint':previous or '',
            'newest_observed':newest or '',
            'next_cursor':cursor if isinstance(cursor,str) and cursor.strip() else None,
            'stopped_at':meta.get('stopped_at') if isinstance(meta.get('stopped_at'),str) else None,
            'requires_recovery':status!='COMPLETE',
            'endpoint':posts.get('endpoint') if isinstance(posts,dict) else None}


def blocked_collection_reason(state):
    if state=='RECOVERY_REQUIRED':return 'A previous collection is incomplete; reconcile its stored provider checkpoint before further collection.'
    if state=='OUTCOME_UNCERTAIN':return 'A previous provider request has an uncertain outcome; reconcile it before retrying to avoid duplicate charges.'
    return None


# Exact native GET route for the saved provider cursor. Never use enriched variants.
FEED_ENDPOINTS={
    'instagram':'/v1/instagram/profile/posts',
    'tiktok':'/v1/tiktok/profile/videos',
    'youtube':'/v1/youtube/channel/videos',
    'x':'/v1/twitter/user/tweets',
    'threads':'/v1/threads/user/posts',
    'facebook':'/v1/facebook/profile/posts',
    'reddit':'/v1/reddit/profile/posts',
}

def continuation_plan(query,account_id,platform,handle,province,city,checkpoint_id,campaign_id=None,profile_url=None):
    """One documented native page. Never trust client-supplied endpoints or cursors."""
    if not isinstance(query,dict):return None
    if (str(query.get('account_id'))!=str(account_id) or query.get('platform')!=platform
        or query.get('handle')!=handle or query.get('province','')!=(province or '')
        or query.get('regency_city','')!=(city or '') or query.get('campaign_id')!=campaign_id):
        return None
    progress=query.get('watchlist_collection_progress')
    if not isinstance(progress,dict):return None
    cursor=progress.get('next_cursor')
    endpoint=FEED_ENDPOINTS.get(platform)
    if (not endpoint or progress.get('endpoint')!=endpoint
        or progress.get('coverage_status')!='PARTIAL' or not isinstance(cursor,str) or not cursor.strip()
        or progress.get('previous_checkpoint','')!=(checkpoint_id or '')):
        return None
    seen=progress.get('seen_cursors',[])
    if not isinstance(seen,list) or cursor in seen:return None
    if platform=='facebook':
        # Caller supplies the persisted, validated registered account URL.
        if not profile_url:return None
        params={'url':profile_url,'cursor':cursor}
    else:params={'handle':handle,'cursor':cursor}
    # Reddit's profile submissions endpoint accepts cursor pagination but does
    # not document stop_at_id. Preserve the saved checkpoint server-side.
    if checkpoint_id and platform!='reddit':params['stop_at_id']=checkpoint_id
    return {'endpoint':endpoint,'params':params,
            'newest_observed':progress.get('newest_observed') or '',
            'attribution_gap':bool(progress.get('attribution_gap')),
            'verified_profile_id':progress.get('verified_profile_id') if isinstance(progress.get('verified_profile_id'),str) else '',
            'seen_cursors':[*seen,cursor]}
