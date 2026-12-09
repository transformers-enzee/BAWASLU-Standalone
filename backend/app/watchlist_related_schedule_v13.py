"""Read-only related-post schedule planning, no provider call or worker.
Existing run history is used for advisory due dates; not a durable dispatch claim.
"""
import json
import os
from datetime import datetime,timedelta
from .candidate_identity_v13 import normalize_name,literal_name

def parse_policies(raw):
    if not raw:return {}
    try:values=json.loads(raw)
    except (TypeError,ValueError):raise ValueError('Invalid related collection policies') from None
    if not isinstance(values,dict):raise ValueError('Related policies must be an object')
    output={}
    for cid,policy in values.items():
        if not isinstance(cid,str) or not cid.isascii() or not cid.isdigit() or int(cid)<1 or str(int(cid))!=cid:
            raise ValueError('Invalid candidate ID')
        if not isinstance(policy,dict) or set(policy)!={'interval_minutes','lookback_days','aliases'}:
            raise ValueError('Explicit interval, lookback and aliases required')
        interval=policy['interval_minutes'];days=policy['lookback_days'];aliases=policy['aliases']
        if type(interval) is not int or not 60<=interval<=10080 or type(days) is not int or not 1<=days<=365:
            raise ValueError('Invalid related monitoring interval or lookback')
        if not isinstance(aliases,list) or not aliases or len(aliases)>30 or any(not isinstance(n,str) or not normalize_name(n) for n in aliases):
            raise ValueError('Explicit registered names required')
        keys=list(dict.fromkeys(literal_name(n) for n in aliases))
        output[int(cid)]={'interval_minutes':interval,'lookback_days':days,'aliases':keys}
    return output

def latest_related_runs(db,watch,actor):
    """Candidate-scoped history, not a search over arbitrary actors' raw records.
    Only return private run metadata to this internal planner; API exposes due status.
    """
    from .models import SocialListeningRun
    latest={}
    q=db.query(SocialListeningRun).filter(
        SocialListeningRun.query_json.contains('independent_watchlist')).order_by(SocialListeningRun.id.desc())
    for run in q.yield_per(100):
        try:meta=json.loads(run.query_json or '{}')
        except (TypeError,ValueError):continue
        if not isinstance(meta,dict):continue
        assoc=meta.get('independent_watchlist')
        if not isinstance(assoc,dict) or str(assoc.get('watchlist_id'))!=str(watch.id):continue
        if (normalize_name(meta.get('province'))!=normalize_name(watch.province)
            or normalize_name(meta.get('regency_city'))!=normalize_name(watch.regency_city)):continue
        alias=literal_name(assoc.get('alias'))
        if alias:latest.setdefault(alias,(run,meta))
    return latest

def run_fence(run,meta):
    receipt=meta.get('legacy_collection') or {}
    if not isinstance(receipt,dict):return 'RECONCILIATION_REQUIRED'
    if run.status=='RUNNING' or receipt.get('submission_uncertain') is True:return 'RECONCILIATION_REQUIRED'
    if run.status!='COMPLETED':return 'REVIEW_FAILED_RUN'
    return None

def schedule_status(db,actor,watch,*,now=None):
    # Compatibility response for old clients; never use the historical plan.
    return {'state':'SAVED_EVIDENCE_ONLY','items':[],'automatic_dispatch':False,
            'paid_provider_called':False,'additional_collection_credits':0}

def related_fence(db,actor,watch,alias):
    history=latest_related_runs(db,watch,actor)
    # A successful exact phrase affects only its own due slot, but an unresolved
    # honorific variant must not become an alternate route around a paid retry fence.
    for key,previous in history.items():
        if normalize_name(key)==normalize_name(alias):
            fence=run_fence(*previous)
            if fence:return fence
    return None
