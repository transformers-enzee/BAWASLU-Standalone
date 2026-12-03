"""Administrator-only, one-shot diagnostic for held Instagram feeds.

The original collection is never resumed, no source is saved and no checkpoint
is advanced. Reserve one credit before IO, keep uncertain reservations visible,
and record a separate receipt in existing run/usage tables. No schema change.
"""
import json
import os
from datetime import datetime,timedelta
import httpx
from sqlalchemy import func,text
from .access import has,allowed
from .models import SourceAccount,WatchlistAccountSync,SocialListeningRun,SocialListeningProviderUsage
from .watchlist_independent import authorized_candidate
from .watchlist_coverage_v13 import scope_key
from .watchlist_auto import identity,provider_attribution_hold,daily_budget,RESERVED_CREDITS,unresolved_native_diagnostic_credits
from .watchlist_instagram_probe import ENDPOINT,BASE,summarize
from .watchlist_reference_readiness_v13 import fingerprint

EXECUTOR='watchlist-native-diagnostic'

def _receipt(run):
    meta=json.loads(run.query_json)
    return {'state':run.status,'diagnostic_run_id':str(run.id),'hold_run_id':meta['hold_run_id'],
            'summary':meta.get('native_diagnostic_summary'),
            'credit_reserved_or_recorded':run.credits_used,
            'provider_charge_confirmed':meta.get('provider_charge_confirmed') is True,
            'collection_hold_retained':True,'evidence_saved':False,'checkpoint_advanced':False}

def _context(db,actor,watchlist_id,data):
    if (actor.get('role')!='National Administrator' or actor.get('geographic_scope')!='Nationwide'
        or not has(actor,'administration') or not has(actor,'manage_watchlist')):
        raise PermissionError('National administrator diagnostic required')
    w=authorized_candidate(db,actor,watchlist_id,manage=True)
    raw=str(data.get('account_id') or '') if isinstance(data,dict) else ''
    if not raw.isascii() or not raw.isdigit() or not 1<=int(raw)<=2147483647:raise ValueError('Select a registered account')
    a=db.get(SourceAccount,int(raw))
    if not a or a.watchlist_id!=w.id or not allowed(actor,a) or scope_key(a)!=scope_key(w) or w.status!='Active':
        raise PermissionError('Registered account unavailable')
    p,h=identity(a)
    if p!='instagram' or not h:raise ValueError('Valid registered Instagram profile required')
    s=db.get(WatchlistAccountSync,a.id)
    hold=provider_attribution_hold(db,a,s)
    if not hold or str(data.get('hold_run_id'))!=hold['run_id']:
        raise ValueError('Current provider attribution hold required')
    run=db.get(SocialListeningRun,int(hold['run_id']))
    q=json.loads(run.query_json);profile_id=q['watchlist_collection_progress'].get('verified_profile_id')
    if not isinstance(profile_id,str) or not profile_id.isascii() or not profile_id.isdigit():
        raise ValueError('A previously matched numeric provider profile ID is required')
    meta={'account_id':a.id,'watchlist_id':w.id,'platform':p,'handle':h,
          'province':a.province or '','regency_city':a.regency_city or '',
          'hold_run_id':hold['run_id'],'account_fingerprint':fingerprint(w,a),
          'diagnostic_endpoint':ENDPOINT,'authorized_actor_id':str(actor['id'])}
    return a,meta,profile_id

def _existing(db,meta):
    rows=db.query(SocialListeningRun).filter_by(executed_by=EXECUTOR).filter(
        SocialListeningRun.query_json.contains('"account_id": '+str(meta['account_id'])+',')
    ).order_by(SocialListeningRun.id.desc()).all()
    for r in rows:
        try:q=json.loads(r.query_json)
        except (ValueError,TypeError):continue
        if isinstance(q,dict) and q.get('hold_run_id')==meta['hold_run_id'] and q.get('account_id')==meta['account_id']:
            return r
    return None

def action(db,actor,watchlist_id,data,*,execute=False,client=None):
    a,meta,profile_id=_context(db,actor,watchlist_id,data)
    if not execute:
        prior=_existing(db,meta)
        return _receipt(prior) if prior else {'state':'READY','hold_run_id':meta['hold_run_id'],
              'estimated_max_credits':1,'paid_provider_called':False,'collection_hold_retained':True}
    if data.get('confirmed') is not True:raise ValueError('Explicit one-credit diagnostic confirmation required')
    if db.get_bind().dialect.name=='postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(8700875)'))
    # Serialize with account collectors and recheck the exact held receipt.
    db.expire_all()
    a,meta,profile_id=_context(db,actor,watchlist_id,data)
    prior=_existing(db,meta)
    if prior:return _receipt(prior)
    key=os.getenv('SOCIALCRAWL_API_KEY','')
    if not key:raise ValueError('SocialCrawl provider is not configured')
    now=datetime.utcnow()
    used=db.query(func.sum(SocialListeningProviderUsage.credits_used)).filter(
        SocialListeningProviderUsage.created_at>=now-timedelta(hours=24)).scalar() or 0
    reserved=db.query(func.count(WatchlistAccountSync.account_id)).filter(
        WatchlistAccountSync.state.in_(['RUNNING','OUTCOME_UNCERTAIN'])).scalar() or 0
    # Unresolved diagnostic reservations beyond the ordinary reporting window
    # remain budgeted. They are not interpreted as confirmed provider charges.
    old_unknown=unresolved_native_diagnostic_credits(db,now)
    if int(used)+int(reserved)*RESERVED_CREDITS+int(old_unknown)+1>daily_budget():
        raise ValueError('Diagnostic credit budget unavailable')
    run=SocialListeningRun(query_json=json.dumps(meta),executed_by=EXECUTOR,
        status='RUNNING',credits_used=1,result_count=0)
    usage=SocialListeningProviderUsage(endpoint=ENDPOINT,credits_used=1,result_count=0,user_id=EXECUTOR)
    db.add_all([run,usage]);db.flush();run_id=run.id;usage_id=usage.id
    db.commit()
    # Commit the claim before external IO. A crash or timeout must not replay.
    charge=None;provider_request_id=''
    try:
        db.expire_all()
        _,fresh,fresh_profile=_context(db,actor,watchlist_id,data)
        if fresh!=meta or fresh_profile!=profile_id:
            raise ValueError('Held account identity changed before diagnostic')
        params={'handle':meta['handle'],'max_pages':1,'max_credits':1}
        if client is not None:env=client(params)
        else:
            with httpx.Client(timeout=65,follow_redirects=False) as http:
                response=http.get(BASE+ENDPOINT,params=params,
                    headers={'x-api-key':key,'Accept':'application/json','Idempotency-Key':'watchlist-native-'+str(run_id)})
                response.raise_for_status();env=response.json()
        if isinstance(env,dict) and type(env.get('credits_used')) is int and env['credits_used']>=0:
            charge=env['credits_used']
        if isinstance(env,dict) and isinstance(env.get('request_id'),str):
            provider_request_id=env['request_id'][:255]
        result=summarize(env,meta['handle'],profile_id)
        if charge is None:raise ValueError('Provider credit receipt unavailable')
        # Expose bounded aggregate fields only, not raw identifiers or cursors.
        summary={k:result[k] for k in ('returned_items','author_identity_matches','reasons','rejected_author_fields','cursor_present')}
        summary['has_more']=result['has_more'] if type(result['has_more']) is bool else None
        summary['credits_used']=charge
        summary['assessment']='NATIVE_MATCHES_PRESENT' if summary['author_identity_matches'] else 'NO_NATIVE_AUTHOR_MATCH'
        meta.update(native_diagnostic_summary=summary,provider_charge_confirmed=True)
        status='COMPLETED'
    except Exception:
        # Never release an uncertain reservation or automatically retry.
        meta.update(provider_charge_confirmed=charge is not None)
        status='OUTCOME_UNCERTAIN'
    db.rollback()
    run=db.get(SocialListeningRun,run_id);usage=db.get(SocialListeningProviderUsage,usage_id)
    run.status=status;run.query_json=json.dumps(meta)
    run.provider_request_id=provider_request_id;usage.provider_request_id=provider_request_id
    if charge is not None:run.credits_used=charge;usage.credits_used=charge
    db.commit()
    return _receipt(run)
