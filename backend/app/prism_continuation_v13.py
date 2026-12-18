"""Plan authorized continuation of the original Prism run; no provider calls."""
from urllib.parse import urlsplit
import hashlib,json,re

def continuation_plan(provider_id,data,additional_credits,pages=10):
    if type(pages) is not int or not 1<=pages<=10:raise ValueError('Additional pages must be 1–10')
    if not re.fullmatch(r'run_[A-Za-z0-9_-]+',str(provider_id or '')):
        raise ValueError('Known provider run required')
    status=data.get('run') or {};nxt=data.get('next') or {}
    if status.get('run_id')!=provider_id:raise ValueError('Provider run identity mismatch')
    state=status.get('status')
    if state=='completed':
        kind='more';url=nxt.get('more_url');body={'pages':pages}
        if (data.get('more') or {}).get('nothing_more'):raise ValueError('Provider reports no further pages')
    elif state in ('paused','partial','failed','cancelled'):
        kind='resume';url=nxt.get('resume_url')
        offered=nxt.get('resume_body')
        if not isinstance(offered,dict) or set(offered)-{'max_credits','retry_failed'}:raise ValueError('Provider did not offer a supported resume plan')
        body=dict(offered)
    else:raise ValueError('Wait for the current provider run to settle')
    u=urlsplit(str(url or ''))
    if u.scheme!='https' or u.hostname not in ('socialcrawl.dev','www.socialcrawl.dev') or u.username or u.password or u.port not in (None,443) or u.query or u.fragment or u.path!='/v1/prism/discover/runs/'+provider_id+'/'+kind:
        raise ValueError('Provider did not offer a trusted continuation URL')
    spent=(status.get('credits') or {}).get('spent')
    if type(spent) is not int or spent<0:raise ValueError('Provider spend unavailable')
    if type(additional_credits) is not int or additional_credits<1:raise ValueError('Authorize a positive additional credit allowance')
    minimum=body.get('max_credits',0)
    if type(minimum) is not int or minimum<0:raise ValueError('Invalid provider suggested allowance')
    total=spent+additional_credits
    if total<minimum:raise ValueError('Provider recommends total cap '+str(minimum)+'; authorize at least '+str(minimum-spent)+' additional credits')
    body['max_credits']=total
    return {'kind':kind,'url':url,'body':body,'spent':spent,'additional_credits':additional_credits,'provider_id':provider_id,'version':status.get('version'),'status':state}

def signature(plan,actor_id,local_run_id,revision):
    return hashlib.sha256(json.dumps([plan,str(actor_id),local_run_id,revision],sort_keys=True).encode()).hexdigest()

def reset_export(meta):
    meta.update(full_collection=True,full_export_complete=False,export_incomplete=True,
                full_export_cursor=None,full_export_cursor_history=[],watermark=None,provider_stop_reason=None)
    meta.pop('full_export_provider_version',None)
    # A new provider snapshot invalidates any partially saved page digest and
    # the previous snapshot's exported-row denominator. Keep existing evidence
    # but restart the *progress meter* from verified zero.
    meta.pop('full_export_inflight',None)
    meta.pop('collection_progress',None)
    diag=meta.get('collection_diagnostics') or {}
    for k in ('raw_provider_items','considered_items','candidate_occurrences','duplicate_candidate_occurrences'):diag[k]=0
    meta['collection_diagnostics']=diag
    return meta


def queue_continuation(meta,plan,previous_status):
    """Keep the last verified export intact until the paid operation is acknowledged."""
    meta['continuation_plan']=plan
    meta['continuation_previous_status']=previous_status
    return meta

def begin_continuation(meta,plan):
    """Persist this fence before the provider POST; never automatically replay it."""
    if meta.get('continuation_plan')!=plan or meta.get('continuation_uncertain'):
        raise ValueError('Continuation dispatch is no longer eligible')
    meta.pop('continuation_plan',None)
    meta['continuation_uncertain']=True
    meta['pending_continuation']=plan
    return meta

def confirm_continuation(meta,plan,data):
    if not meta.get('continuation_uncertain') or meta.get('pending_continuation')!=plan:
        raise ValueError('Continuation dispatch fence missing')
    observed=data.get('run') or {}
    require_run_identity(plan['provider_id'],observed)
    no_more=plan['kind']=='more' and bool((data.get('more') or {}).get('nothing_more'))
    unchanged=(type(plan.get('version')) is int and observed.get('version')==plan['version'] and status_observation(observed)['spent']==plan['spent'] and observed.get('status')==plan['status'])
    if not (no_more and unchanged and meta.get('full_export_complete')):reset_export(meta)
    # The old summary remains a usage-accounting floor, not evidence that
    # the newly extended result set has been delivered.
    if not (no_more and unchanged and meta.get('full_export_complete')):meta['provider_diagnostics_current']=False
    meta['continuation_uncertain']=False
    meta.pop('pending_continuation',None)
    meta.pop('continuation_previous_status',None)
    meta['provider_exhausted']=no_more
    meta.pop('continuation_status_observation',None)
    meta.pop('continuation_budget_suggestion',None)
    meta['last_continuation']={'kind':plan['kind'],'approved_total_credits':plan['body']['max_credits'],
        'spent_before':plan['spent'],'pages':plan['body'].get('pages'),
        'outcome':'NO_MORE_RESULTS' if no_more and unchanged and meta.get('full_export_complete') else 'ACKNOWLEDGED_EXPORT_PENDING'}
    return meta

def abandon_unsubmitted(meta):
    """A changed preview or failed pre-dispatch GET is not a new paid run."""
    if not meta.get('continuation_plan') or meta.get('continuation_uncertain'):
        return None
    meta.pop('continuation_plan',None)
    return meta.pop('continuation_previous_status',None)

def require_run_identity(expected,status):
    if status.get('run_id')!=expected:
        raise ValueError('Provider status did not confirm the original run identity')

def status_observation(status):
    spent=(status.get('credits') or {}).get('spent')
    version=status.get('version')
    state=status.get('status')
    return {'spent':spent if type(spent) is int and spent>=0 else None,
            'version':version if type(version) is int else None,
            'status':state if state in ('completed','paused','partial','failed','cancelled','running','queued') else 'unknown'}


def free_budget_refusal(http_status,error):
    details=error.get('details') or {}
    if not isinstance(details,dict):details={}
    return http_status==400 and ('max_credits_below_estimate' in
        (error.get('type'),error.get('code'),details.get('reason'),details.get('code')))


def reject_continuation(meta,plan,status):
    require_run_identity(plan['provider_id'],status)
    observation=status_observation(status)
    meta['continuation_status_observation']=observation
    # An explicit free refusal plus unchanged version, spend and state can
    # restore eligibility; otherwise keep the durable fence and old evidence.
    if (type(plan.get('version')) is not int or observation['version']!=plan['version']
        or observation['spent']!=plan['spent'] or observation['status']!=plan['status']):
        return None
    previous=meta.pop('continuation_previous_status',None)
    meta['continuation_uncertain']=False
    meta['last_continuation']={'kind':plan['kind'],'approved_total_credits':plan['body']['max_credits'],'spent_before':plan['spent'],'pages':plan['body'].get('pages'),'outcome':'REJECTED_NO_EXTRA_SPEND'}
    meta.pop('pending_continuation',None)
    return previous

def continuation_budget_suggestion(error,plan):
    details=error.get('details') or {}
    if not isinstance(details,dict):return None
    suggested=details.get('suggested_max_credits')
    if type(suggested) is not int or suggested<=plan['spent']:return None
    return {'total':suggested,'additional':suggested-plan['spent'],'pages':plan['body'].get('pages')}
