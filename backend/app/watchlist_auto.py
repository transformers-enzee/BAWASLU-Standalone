"""Budget-capped public-account post collection for Watchlist.

Opt-in only: disabled unless an administrator configures both the feature flag
and a positive 24-hour credit budget. Each run requests only the first feed
page. No live claim of instantaneous delivery is made.
"""
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timedelta
from urllib.parse import urlparse
import httpx
from sqlalchemy import and_, func, or_, text
from .db import SessionLocal
from .watchlist_coverage_v13 import page_coverage, checkpoint, same_collection_scope, recurring_bindings, interval_for_candidate, scope_key, coverage_record, blocked_collection_reason, continuation_plan
from .models import (SourceAccount, WatchlistItem, WatchlistAccountSync,
                     WatchlistAccountEvidence, SocialListeningResult,
                     SocialListeningRun, SocialListeningProviderUsage)

LOG=logging.getLogger(__name__)
PROVIDER_BASE='https://www.socialcrawl.dev'
SUPPORTED={'instagram','tiktok','youtube','facebook','x','threads','reddit'}
# LinkedIn profiles are 5 credits before post pages. Deliberately excluded
# from the two-credit first-page collector.
RESERVED_CREDITS=2
PROFILE_HOSTS={
    'instagram':('instagram.com',), 'tiktok':('tiktok.com',),
    'youtube':('youtube.com',), 'facebook':('facebook.com','fb.com','fb.me'),
    'x':('x.com','twitter.com'), 'threads':('threads.net','threads.com'),
    'reddit':('reddit.com',),
}

def _integer_env(name,default=0):
    try:return max(0,int(os.getenv(name,str(default))))
    except (ValueError,TypeError):return 0

def auto_enabled():
    from .project_assessment_routing_v13 import manual_assessment_mode
    return not manual_assessment_mode() and os.getenv('BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED','false').lower()=='true'

def daily_budget():
    return _integer_env('BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET')

def unresolved_native_diagnostic_credits(db,now):
    """Keep expired-window uncertain diagnostic reservations in both budget paths."""
    return sum(max(1,int(row.credits_used or 0)) for row in db.query(SocialListeningRun).filter(
        SocialListeningRun.executed_by=='watchlist-native-diagnostic',
        SocialListeningRun.status.in_(['RUNNING','OUTCOME_UNCERTAIN']),
        SocialListeningRun.executed_at<now-timedelta(hours=24)).all())

def interval_minutes():
    return max(15,min(1440,_integer_env('BAWASLU_WATCHLIST_SYNC_INTERVAL_MINUTES',60)))

def candidate_interval(candidate_id):
    try:return interval_for_candidate(os.getenv('BAWASLU_WATCHLIST_CANDIDATE_INTERVALS'),candidate_id,interval_minutes())
    except ValueError:return None

def effective_policy(db,watch,account=None):
    from .watchlist_review_v13 import approved_account_policy
    approved=approved_account_policy(db,watch,account)
    if approved is not None:return approved
    return {'interval':candidate_interval(watch.id),
            'source':'ADMINISTRATOR_PER_PERSON' if os.getenv('BAWASLU_WATCHLIST_CANDIDATE_INTERVALS') else 'ADMINISTRATOR_GLOBAL',
            'account_ids':None}

def approved_worker_configured():
    # Separate from legacy global worker; never infer approval from an enabled flag.
    if os.getenv('BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED','false').lower()!='true':return False
    if os.getenv('BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED','false').lower()!='true':return False
    if not auto_enabled() or daily_budget()<RESERVED_CREDITS or not os.getenv('SOCIALCRAWL_API_KEY'):return False
    # Candidate Listening Project bindings are not part of this account-only pilot.
    if os.getenv('BAWASLU_WATCHLIST_RECURRING_CAMPAIGNS','').strip():return False
    try:approvals=json.loads(os.getenv('BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES',''))
    except (ValueError,TypeError):return False
    return isinstance(approvals,dict) and bool(approvals) and all(
        isinstance(entry,dict) and set(entry)=={'revision','accounts','account_fingerprints'}
        and isinstance(entry['accounts'],dict) and bool(entry['accounts'])
        and isinstance(entry['account_fingerprints'],dict) and set(entry['accounts'])==set(entry['account_fingerprints'])
        for entry in approvals.values())

def recurring_policy(db,watch,account=None,approved_only=False):
    if approved_only:
        blocked={'interval':None,'source':'PERSISTED_POLICY_BLOCKED','account_ids':[]}
        if not approved_worker_configured():return blocked
        from .watchlist_review_v13 import approved_account_policy
        policy=approved_account_policy(db,watch,account)
        return policy if policy and policy.get('source')=='APPROVED_PERSISTED_POLICY' else blocked
    return effective_policy(db,watch,account)

def readiness():
    return {'enabled':auto_enabled() and daily_budget()>=RESERVED_CREDITS and bool(os.getenv('SOCIALCRAWL_API_KEY')),
            'feature_enabled':auto_enabled(),
            'manual_fetch_available':daily_budget()>=RESERVED_CREDITS and bool(os.getenv('SOCIALCRAWL_API_KEY')),
            'daily_credit_limit':daily_budget(),'estimated_max_credits_per_check':RESERVED_CREDITS,
            'interval_minutes':interval_minutes(),
            'provider_configured':bool(os.getenv('SOCIALCRAWL_API_KEY')),
            'note':'New posts are checked periodically while the worker is running. This is not real-time push delivery.'}

def identity(account):
    """Validate the registered URL and supplied handle together; no network.
    A handle cannot turn a post permalink or a different profile into an account.
    """
    platform=str(account.platform or '').strip().casefold()
    if platform in ('twitter','twitter-ai-search'):platform='x'
    if platform not in SUPPORTED:return platform,''
    try:
        parsed=urlparse(account.url or '')
        host=(parsed.hostname or '').lower()
        if parsed.scheme not in ('http','https') or parsed.username or parsed.password or not any(
                host==domain or host.endswith('.'+domain) for domain in PROFILE_HOSTS[platform]):
            return platform,''
        path=parsed.path.strip('/').split('/')
    except (TypeError,ValueError):return platform,''
    forbidden={'p','reel','reels','video','watch','status','posts','groups','profile.php',
               'story.php','share','search','explore','stories','home','i','intent','channel','shorts','login'}
    url_handle=''
    if platform=='youtube':
        if len(path)==1 and path[0].startswith('@'):url_handle=path[0][1:]
    elif platform=='reddit':
        if len(path)==2 and path[0].lower() in ('user','u'):url_handle=path[1]
    elif len(path)==1 and path[0].lstrip('@').casefold() not in forbidden:
        if platform not in ('tiktok','threads') or path[0].startswith('@'):
            url_handle=path[0].lstrip('@')
    if not url_handle or len(url_handle)>255 or not re.fullmatch(r'[\w.\-]+',url_handle):
        return platform,''
    supplied=str(account.handle or '').strip().lstrip('@')
    if supplied and supplied.casefold()!=url_handle.casefold():return platform,''
    return platform,url_handle.casefold()

def ensure_sync_row(db,account_id):
    """Idempotent insert; never reset a concurrent claim, receipt or checkpoint."""
    if db.get(WatchlistAccountSync,account_id) is not None:return
    dialect=db.get_bind().dialect.name
    if dialect=='postgresql':
        from sqlalchemy.dialects.postgresql import insert
    elif dialect=='sqlite':
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise RuntimeError('Unsupported watchlist synchronization database')
    db.execute(insert(WatchlistAccountSync).values(account_id=account_id,state='PENDING',
        next_check_at=datetime.utcnow()).on_conflict_do_nothing(index_elements=['account_id']))


def ensure_rows(db,approved_only=False):
    query=db.query(SourceAccount)
    if approved_only:
        if not approved_worker_configured():return
        # Restrict bootstrapping to explicitly selected account IDs; actual
        # policy, actor, scope and account identity are still validated below.
        approvals=json.loads(os.getenv('BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES','{}'))
        ids=set()
        for entry in approvals.values():
            if not isinstance(entry,dict) or not isinstance(entry.get('accounts'),dict):continue
            for key in entry['accounts']:
                if isinstance(key,str) and key.isascii() and key.isdigit() and len(key)<=10 and 1<=int(key)<=2147483647:
                    ids.add(int(key))
        if not ids:return
        query=query.filter(SourceAccount.id.in_(sorted(ids)))
    for account in query.yield_per(100):
        if approved_only:
            watch=db.get(WatchlistItem,account.watchlist_id)
            policy=recurring_policy(db,watch,account,approved_only=True)
            if policy['interval'] is None:continue
        ensure_sync_row(db,account.id)
    db.commit()

def provider_attribution_hold(db,account,state,campaign_id=None):
    """Hold repeated fully conflicting feeds; never consume the saved cursor.
    Derive from immutable receipts so already-affected accounts need no migration.
    Only consecutive exact-scope, settled runs count; missing evidence is not proof.
    """
    if not state or state.state!='RECOVERY_REQUIRED':return None
    p,h=identity(account)
    if not h:return None
    rows=db.query(SocialListeningRun).filter(
        SocialListeningRun.executed_by=='watchlist-auto',
        SocialListeningRun.query_json.contains('"account_id": '+str(account.id)+',')
    ).order_by(SocialListeningRun.id.desc()).limit(2).all()
    if len(rows)!=2:return None
    for run in rows:
        if run.status!='PARTIAL' or run.credits_used is None or run.result_count!=0:return None
        try:q=json.loads(run.query_json or '{}')
        except (TypeError,ValueError):return None
        if not isinstance(q,dict):return None
        if (str(q.get('account_id'))!=str(account.id) or str(q.get('watchlist_id'))!=str(account.watchlist_id)
            or q.get('platform')!=p or q.get('handle')!=h or q.get('campaign_id')!=campaign_id
            or q.get('province')!=(account.province or '') or q.get('regency_city')!=(account.regency_city or '')):return None
        progress=q.get('watchlist_collection_progress')
        if not isinstance(progress,dict) or progress.get('provider_outcome_uncertain') or progress.get('attribution_gap') is not True:return None
        if progress.get('previous_checkpoint','')!=(state.last_post_id or ''):return None
        count=progress.get('returned_items')
        reasons=progress.get('attribution_reasons')
        if type(count) is not int or count<=0 or progress.get('skipped_attribution')!=count or not isinstance(reasons,dict):return None
        conflicts=[reasons.get(k,0) for k in ('AUTHOR_HANDLE_CONFLICT','AUTHOR_ID_CONFLICT','AUTHOR_ID_FIELDS_CONFLICT')]
        if any(type(n) is not int or n<0 for n in conflicts) or sum(conflicts)!=count:return None
    return {'code':'REPEATED_PROVIDER_AUTHOR_CONFLICT','run_id':str(rows[0].id),
            'reason':'Two consecutive collections returned only conflicting authors. Provider investigation is required before another paid collection.'}

def facebook_author_id_replay_required(query,checkpoint_id):
    """A settled first-page rejection entirely explained by the repaired
    Facebook author-ID mapping. Re-read the missed page, never skip its cursor.
    Unknown outcomes, mixed rejections and other endpoints remain untouched.
    """
    if not isinstance(query,dict) or query.get('platform')!='facebook' or query.get('continuation_of') is not None:
        return False
    p=query.get('watchlist_collection_progress')
    if not isinstance(p,dict):return False
    n=p.get('returned_items');pid=p.get('verified_profile_id')
    return (p.get('endpoint')=='/v1/facebook/profile/posts'
            and p.get('provider_outcome_uncertain') is not True
            and p.get('requires_recovery') is True and p.get('attribution_gap') is True
            and p.get('coverage_status') in ('PARTIAL','UNKNOWN')
            and p.get('previous_checkpoint','')==(checkpoint_id or '')
            and isinstance(pid,str) and pid.isascii() and pid.isdigit() and pid!='0'
            and type(n) is int and n>0 and p.get('skipped_attribution')==n
            and p.get('attribution_reasons')=={'AUTHOR_IDENTITY_MISSING':n}
            and isinstance(p.get('author_field_diagnostics'),dict)
            and p['author_field_diagnostics'].get('POST_EXT_AUTHOR_ID:MATCH')==n
            and all(p['author_field_diagnostics'].get(f+':ABSENT')==n
                    for f in ('AUTHOR_ID','AUTHOR_USERNAME','AUTHOR_HANDLE','POST_USERNAME','POST_HANDLE')))

def continuation_for(db,account,state,campaign_id=None):
    if not state or state.state!='RECOVERY_REQUIRED' or provider_attribution_hold(db,account,state,campaign_id):return None
    p,h=identity(account)
    if not h:return None
    run=db.query(SocialListeningRun).filter(
        SocialListeningRun.executed_by=='watchlist-auto',
        SocialListeningRun.query_json.contains('"account_id": '+str(account.id)+',')
    ).order_by(SocialListeningRun.id.desc()).first()
    if not run or run.status!='PARTIAL':return None
    try:query=json.loads(run.query_json or '{}')
    except (TypeError,ValueError):return None
    if not isinstance(query,dict) or str(query.get('watchlist_id'))!=str(account.watchlist_id):return None
    if (run.result_count==0 and campaign_id is None and facebook_author_id_replay_required(query,state.last_post_id)
            and query.get('handle')==h and query.get('campaign_id') is None
            and query.get('province')==(account.province or '') and query.get('regency_city')==(account.regency_city or '')):
        return None
    plan=continuation_plan(query,account.id,p,h,account.province,account.regency_city,
                           state.last_post_id,campaign_id,profile_url=account.url)
    return {**plan,'run_id':run.id} if plan else None

def restart_for(db,account,state,campaign_id=None):
    """Explicit fresh check after a settled terminal attribution gap.
    Keep the previous receipt and checkpoint; never restart uncertain spend.
    """
    if not state or state.state!='RECOVERY_REQUIRED' or campaign_id is not None or provider_attribution_hold(db,account,state,campaign_id):return None
    p,h=identity(account)
    if not h or continuation_for(db,account,state,campaign_id):return None
    run=db.query(SocialListeningRun).filter(
        SocialListeningRun.executed_by=='watchlist-auto',
        SocialListeningRun.query_json.contains('"account_id": '+str(account.id)+',')
    ).order_by(SocialListeningRun.id.desc()).first()
    if not run or run.status!='PARTIAL' or run.credits_used is None:return None
    try:query=json.loads(run.query_json or '{}')
    except (TypeError,ValueError):return None
    if not isinstance(query,dict):return None
    if (str(query.get('account_id'))!=str(account.id) or str(query.get('watchlist_id'))!=str(account.watchlist_id)
        or query.get('platform')!=p or query.get('handle')!=h or query.get('campaign_id') is not None
        or query.get('province')!=(account.province or '') or query.get('regency_city')!=(account.regency_city or '')):return None
    progress=query.get('watchlist_collection_progress')
    if not isinstance(progress,dict):return None
    if run.result_count==0 and facebook_author_id_replay_required(query,state.last_post_id):
        return {'run_id':run.id,'mode':'RESTART_TERMINAL_GAP'}
    if (progress.get('provider_outcome_uncertain') or progress.get('requires_recovery') is not True
        or progress.get('coverage_status')!='UNKNOWN' or progress.get('next_cursor')
        or progress.get('stopped_at') not in ('known_id','end','since')
        or progress.get('previous_checkpoint','')!=(state.last_post_id or '')
        or progress.get('attribution_gap') is not True):return None
    return {'run_id':run.id,'mode':'RESTART_TERMINAL_GAP'}

def recovery_plan_for(db,account,state,campaign_id=None):
    plan=continuation_for(db,account,state,campaign_id)
    return {**plan,'mode':'CONTINUE'} if plan else restart_for(db,account,state,campaign_id)

def collection_receipt(db,account,watch):
    """Latest scoped receipt, with no raw provider payload or cursor exposed."""
    platform,handle=identity(account)
    if not watch or not handle or scope_key(account)!=scope_key(watch):return None
    run=db.query(SocialListeningRun).filter(
        SocialListeningRun.executed_by=='watchlist-auto',
        SocialListeningRun.query_json.contains('"account_id": '+str(account.id)+',')
    ).order_by(SocialListeningRun.id.desc()).first()
    if not run:return None
    try:query=json.loads(run.query_json or '{}')
    except (TypeError,ValueError):return None
    if not isinstance(query,dict) or str(query.get('account_id'))!=str(account.id) or str(query.get('watchlist_id'))!=str(watch.id):return None
    if query.get('platform')!=platform or str(query.get('handle') or '').casefold()!=handle:return None
    from types import SimpleNamespace
    if not all(isinstance(query.get(k),str) for k in ('province','regency_city')):return None
    if scope_key(SimpleNamespace(province=query['province'],regency_city=query['regency_city']))!=scope_key(watch):return None
    progress=query.get('watchlist_collection_progress') or {}
    if not isinstance(progress,dict):progress={}
    return {'run_id':str(run.id),'status':run.status,'credits_used':run.credits_used,
            'new_posts':run.result_count,'coverage_status':progress.get('coverage_status'),
            'attribution_gap':progress.get('attribution_gap') is True,
            'attribution_reasons':progress.get('attribution_reasons') if isinstance(progress.get('attribution_reasons'),dict) else {},
            'returned_items':progress.get('returned_items'),'skipped_attribution':progress.get('skipped_attribution'),
            'author_field_diagnostics':progress.get('author_field_diagnostics') if isinstance(progress.get('author_field_diagnostics'),dict) else {},
            'provider_outcome_uncertain':progress.get('provider_outcome_uncertain') is True,
            'dispatch_mode':query.get('dispatch_mode') or ('MANUAL' if query.get('manual') is True else 'LEGACY_OR_UNRECORDED'),
            'policy_revision':query.get('approved_policy_revision'),
            'policy_actor_id':query.get('approved_policy_actor_id'),
            'account_fingerprint':query.get('approved_account_fingerprint')}

def status_for(db,watchlist_id,actor=None):
    accounts=db.query(SourceAccount).filter(SourceAccount.watchlist_id==watchlist_id).all()
    if actor is not None:
        from .access import allowed
        accounts=[a for a in accounts if allowed(actor,a)]
    rows={a.account_id:a for a in db.query(WatchlistAccountSync).filter(
        WatchlistAccountSync.account_id.in_([x.id for x in accounts])).all()} if accounts else {}
    watch=db.get(WatchlistItem,watchlist_id)
    policy=effective_policy(db,watch) if watch else {'interval':None,'source':'UNAVAILABLE','account_ids':[]}
    interval=policy['interval']
    authorized_ids=policy['account_ids']
    # In persisted policy mode the legacy global readiness flag does not mean
    # the separate approved worker is actually configured.
    configured_worker=approved_worker_configured() if os.getenv('BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES') is not None else readiness()['enabled']
    from .project_assessment_routing_v13 import manual_assessment_mode
    from .access import has
    return {**readiness(),'manual_assessment_mode':bool(actor and manual_assessment_mode() and has(actor,'administration') and has(actor,'review_ai_suggestions')),'candidate_interval_minutes':interval,'worker_configuration_ready':bool(configured_worker),
        'candidate_recurring_enabled':bool(configured_worker and interval is not None and watch and watch.status=='Active' and any(authorized_ids is None or str(a.id) in authorized_ids for a in accounts)),
        'schedule_source':policy['source'],
        'accounts':[{
        'account_id':str(a.id),'platform':a.platform,'handle':a.handle,
        'latest_collection':collection_receipt(db,a,watch),
        'provider_attribution_hold':provider_attribution_hold(db,a,rows.get(a.id)),
        'recurring_authorized':bool(interval is not None and (authorized_ids is None or str(a.id) in authorized_ids)),
        'official_account_verified':False,
        'continuation_run_id':str(plan['run_id']) if (plan:=continuation_for(db,a,rows.get(a.id))) else None,
        'continuation_estimated_credits':1 if plan else None,
        'restart_run_id':str(restart['run_id']) if (restart:=restart_for(db,a,rows.get(a.id))) else None,
        'restart_estimated_credits':2 if restart else None,
        'identity_status':'REGISTERED_PROFILE_URL_MATCH' if all(identity(a)) else 'PROFILE_URL_HANDLE_MISMATCH_OR_UNSUPPORTED',
        'state':rows[a.id].state if a.id in rows else 'PENDING',
        'last_checked_at':rows[a.id].last_checked_at.isoformat() if a.id in rows and rows[a.id].last_checked_at else None,
        'next_check_at':rows[a.id].next_check_at.isoformat() if a.id in rows and rows[a.id].next_check_at else None,
        'last_error':rows[a.id].last_error if a.id in rows else '',
        'last_new_posts':rows[a.id].last_new_posts if a.id in rows else 0,
        'total_posts':rows[a.id].total_posts if a.id in rows else 0
    } for a in accounts]}

def mark_pending(db,account_id,commit=True):
    row=db.get(WatchlistAccountSync,account_id)
    if not row:
        row=WatchlistAccountSync(account_id=account_id)
        db.add(row)
    if row.state=='RUNNING' or blocked_collection_reason(row.state):return
    row.state='PENDING'
    row.next_check_at=datetime.utcnow()
    row.last_error=''
    if commit:db.commit()

def manual_dispatch_snapshot(actor,watch,account,campaign_id=None):
    """Server-generated identity/authorization snapshot for the queued UI request."""
    platform,handle=identity(account)
    return {'actor_id':str(actor['id']),'watchlist_id':str(watch.id),
            'account_id':str(account.id),'platform':platform,'handle':handle,
            'profile_url':account.url,'scope':list(scope_key(watch)),
            'campaign_id':str(campaign_id) if campaign_id is not None else None}

def manual_dispatch_allowed(db,context,watch,account,campaign_id=None):
    from .models import User,MonitoringCampaign
    from .access import profile,allowed,has
    if not isinstance(context,dict) or not watch or not account:return False
    actor_id=str(context.get('actor_id') or '')
    user=db.get(User,int(actor_id)) if actor_id.isdigit() else None
    if not user:return False
    actor=profile(db,user)
    if not has(actor,'view_intelligence') or not has(actor,'manage_watchlist') or not allowed(actor,watch) or not allowed(actor,account):return False
    if account.watchlist_id!=watch.id or watch.status!='Active' or scope_key(account)!=scope_key(watch) or not all(identity(account)):return False
    if campaign_id is not None:
        from .candidate_project_compat_v13 import linked_project_exists
        if linked_project_exists(db,campaign_id):return False
        campaign=db.get(MonitoringCampaign,int(campaign_id))
        if not campaign or not allowed(actor,campaign) or not same_collection_scope(account,watch,campaign):return False
    return context==manual_dispatch_snapshot(actor,watch,account,campaign_id)

def account_dispatch_snapshot(db,watch,account,*,manual=False,approved_only=False):
    """Identity and exact recurring authorization used by a pending request."""
    if not watch or not account or watch.status!='Active' or account.watchlist_id!=watch.id:
        return None
    platform,handle=identity(account)
    if not handle or scope_key(account)!=scope_key(watch):return None
    policy=None if manual else recurring_policy(db,watch,account,approved_only=approved_only)
    if not manual and policy['interval'] is None:return None
    return {'watchlist_id':str(watch.id),'account_id':str(account.id),'platform':platform,
            'handle':handle,'url':account.url,'scope':list(scope_key(watch)),
            'policy':policy}


def _claim(db,account_id,manual=False,recovery_run_id=None,campaign_id=None,dispatch_context=None,approved_only=False):
    now=datetime.utcnow()
    ready=readiness()
    if not (ready['manual_fetch_available'] if manual else ready['enabled']):return False
    if db.bind.dialect.name=='postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(8700875)'))
    from .candidate_project_compat_v13 import linked_project_exists
    if campaign_id is not None and linked_project_exists(db,campaign_id):
        db.rollback();return False
    row=db.query(WatchlistAccountSync).filter(
        WatchlistAccountSync.account_id==account_id).with_for_update().first()
    account=db.get(SourceAccount,account_id)
    watch=db.get(WatchlistItem,account.watchlist_id) if account else None
    if not row or not account or not watch or watch.status!='Active':db.rollback();return False
    if dispatch_context is not None and (not manual or not manual_dispatch_allowed(db,dispatch_context,watch,account,campaign_id)):
        db.rollback();return False
    interval=recurring_policy(db,watch,account,approved_only=approved_only)['interval']
    if approved_only and (manual or campaign_id is not None or interval is None):db.rollback();return False
    if row.state=='RUNNING':
        if row.started_at and row.started_at>now-timedelta(minutes=10):
            db.rollback();return False
        # A worker crash may follow an accepted billable request. Do not replay.
        row.state='OUTCOME_UNCERTAIN';row.started_at=None;row.next_check_at=None
        row.last_error=blocked_collection_reason(row.state);db.commit();return False
    if not manual and interval is None:db.rollback();return False
    if not manual and row.last_checked_at and row.last_checked_at+timedelta(minutes=interval)>now:
        db.rollback();return False
    if recovery_run_id is not None:
        plan=recovery_plan_for(db,account,row,campaign_id)
        if not manual or not plan or str(plan['run_id'])!=str(recovery_run_id):db.rollback();return False
        if plan['mode']=='RESTART_TERMINAL_GAP' and (dispatch_context is None or row.last_checked_at and row.last_checked_at>now-timedelta(minutes=15)):
            db.rollback();return False
    elif blocked_collection_reason(row.state):db.rollback();return False
    if row.state in ('UNSUPPORTED','NEEDS_HANDLE'):
        db.rollback();return False
    if row.next_check_at and row.next_check_at>now and not manual:
        db.rollback();return False
    if manual and recovery_run_id is None and row.last_checked_at and row.last_checked_at>now-timedelta(minutes=15):
        db.rollback();return False
    platform,handle=identity(account)
    if platform not in SUPPORTED or not handle:
        row.state='NEEDS_HANDLE' if platform in SUPPORTED else 'UNSUPPORTED'
        row.last_error='Enter a supported public account handle or profile URL.'
        db.commit();return False
    used=db.query(func.sum(SocialListeningProviderUsage.credits_used)).filter(
        SocialListeningProviderUsage.created_at>=now-timedelta(hours=24)).scalar() or 0
    # Count unresolved submissions conservatively until independently reconciled.
    # A recorded charge may overlap this reservation; never release unknown spend
    # just because the 24-hour reporting window elapsed.
    reserved=db.query(func.count(WatchlistAccountSync.account_id)).filter(
        WatchlistAccountSync.state.in_(['RUNNING','OUTCOME_UNCERTAIN'])).scalar() or 0
    if int(used)+int(reserved)*RESERVED_CREDITS+unresolved_native_diagnostic_credits(db,now)+RESERVED_CREDITS>daily_budget():
        row.state='RECOVERY_REQUIRED' if recovery_run_id is not None else 'BUDGET_PAUSED'
        row.next_check_at=None if recovery_run_id is not None else now+timedelta(hours=1)
        row.last_error='24-hour SocialCrawl budget reached. Automatic collection paused.'
        db.commit();return False
    row.state='RUNNING';row.started_at=now;row.last_error=''
    db.commit();return True

def sync_account(account_id,client=None,campaign_id=None,manual=False,recovery_run_id=None,dispatch_context=None,approved_only=False):
    """Run one idempotent, capped first-page sync; injected client permits offline tests."""
    db=SessionLocal()
    try:
        # Read plan before atomic claim; claim rechecks the exact run under lock.
        recovery=None;restart=None
        if recovery_run_id is not None:
            account=db.get(SourceAccount,account_id)
            plan=recovery_plan_for(db,account,db.get(WatchlistAccountSync,account_id),campaign_id) if account else None
            if not plan or str(plan['run_id'])!=str(recovery_run_id):return {'status':'SKIPPED'}
            if plan['mode']=='CONTINUE':recovery=plan
            else:restart=plan
        if not _claim(db,account_id,manual=manual,recovery_run_id=recovery_run_id,campaign_id=campaign_id,dispatch_context=dispatch_context,approved_only=approved_only):return {'status':'SKIPPED'}
        account=db.get(SourceAccount,account_id)
        watch=db.get(WatchlistItem,account.watchlist_id)
        platform,handle=identity(account)
        now=datetime.utcnow()
        from .models import MonitoringCampaign
        campaign=db.get(MonitoringCampaign,int(campaign_id)) if campaign_id is not None else None
        from .watchlist_coverage_v13 import scope_key
        if scope_key(account)!=scope_key(watch) or (campaign_id is not None and not same_collection_scope(account,watch,campaign)):
            state=db.get(WatchlistAccountSync,account_id)
            state.state='ERROR';state.started_at=None;state.next_check_at=now+timedelta(minutes=30)
            state.last_error='Candidate account, profile or project scope does not match.'
            db.commit();return {'status':'BLOCKED','reason':'Collection scope mismatch','credits_used':0}
        if dispatch_context is not None and not manual_dispatch_allowed(db,dispatch_context,watch,account,campaign_id):
            state=db.get(WatchlistAccountSync,account_id)
            state.state='ERROR';state.started_at=None;state.next_check_at=None
            state.last_error='Queued account authorization or registered identity changed before dispatch'
            db.commit();return {'status':'BLOCKED','reason':'Authorization or account identity changed','credits_used':0}
        snapshot=account_dispatch_snapshot(db,watch,account,manual=manual,approved_only=approved_only)
        if snapshot is None:
            state=db.get(WatchlistAccountSync,account_id)
            state.state='ERROR';state.started_at=None;state.next_check_at=None
            state.last_error='Account identity or collection authorization changed before dispatch'
            db.commit();return {'status':'BLOCKED','reason':state.last_error,'credits_used':0}
        query={'watchlist_id':watch.id,'account_id':account.id,'platform':platform,
               'handle':handle,'province':account.province or '','regency_city':account.regency_city or '',
               'campaign_id':campaign_id,'manual':bool(manual),'continuation_of':recovery_run_id if recovery else None,
               'restart_of':recovery_run_id if restart else None,
               'authorized_actor_id':dispatch_context['actor_id'] if dispatch_context else None,
               'dispatch_mode':'MANUAL' if manual else 'APPROVED_RECURRING' if approved_only else 'LEGACY_RECURRING'}
        if approved_only:
            from .watchlist_reference_readiness_v13 import fingerprint
            policy=snapshot['policy']
            query.update(approved_policy_revision=policy['revision'],approved_policy_actor_id=policy['actor_id'],
                         approved_account_fingerprint=fingerprint(watch,account))
        run=SocialListeningRun(query_json=json.dumps(query),executed_by='watchlist-auto',
                               status='RUNNING')
        db.add(run);db.commit();db.refresh(run)
        credits=0;provider_attempted=False;response_received=False;request_key=None;request_payload=None
        try:
            api_key=os.getenv('SOCIALCRAWL_API_KEY','')
            if not api_key and client is None:raise RuntimeError('SocialCrawl API key is not configured')
            last_known=(db.get(WatchlistAccountSync,account_id).last_post_id or '').strip()
            item_request={'platform':platform,'handle':handle}
            if last_known:item_request['stop_at_id']=last_known
            payload={'include':'posts','items':[item_request]}
            # Idempotency for the same reserved worker attempt; retries never
            # repeat a billable request within the provider's 24-hour window.
            request_key='watchlist-'+str(account_id)+'-run-'+str(run.id)
            # Durable request identity, without credentials, before dispatch.
            request_payload=recovery['params'] if recovery else payload
            run.query_json=json.dumps({**query,'request_key':request_key,'request_payload':request_payload})
            db.commit()
            # Recheck current account policy after committing the durable claim.
            # A changed or revoked policy must not trigger a billable submission.
            db.expire_all()
            account=db.get(SourceAccount,account_id)
            watch=db.get(WatchlistItem,account.watchlist_id) if account else None
            if account_dispatch_snapshot(db,watch,account,manual=manual,approved_only=approved_only)!=snapshot:
                raise PermissionError('Registered account or collection authorization changed before submission')
            if dispatch_context is not None and not manual_dispatch_allowed(db,dispatch_context,watch,account,campaign_id):
                raise PermissionError('Manual account authorization changed before submission')
            if campaign_id is not None:
                campaign=db.get(MonitoringCampaign,int(campaign_id))
                if not same_collection_scope(account,watch,campaign):
                    raise PermissionError('Campaign scope changed before submission')
            # Account fetches are independent of candidate-linked keyword plans.
            # Recheck after durable claim and before any external submission.
            from .candidate_project_compat_v13 import reject_linked_project
            reject_linked_project(db,campaign_id)
            provider_attempted=True
            if recovery:
                if client:raw_env=client(recovery['params'])
                else:
                    with httpx.Client(timeout=65) as http:
                        response=http.get(PROVIDER_BASE+recovery['endpoint'],params=recovery['params'],headers={'x-api-key':api_key,'Accept':'application/json','Idempotency-Key':request_key})
                    response.raise_for_status();raw_env=response.json()
                # Capture reported spend before validating the returned envelope.
                if isinstance(raw_env,dict):credits=max(0,int(raw_env.get('credits_used') or 0))
                # Adapt the documented single-list envelope into the same persistence path.
                if not isinstance(raw_env,dict) or raw_env.get('success') is not True or raw_env.get('endpoint')!=recovery['endpoint']:
                    raise ValueError('Invalid continuation response')
                native=raw_env.get('data') or {}
                env={**raw_env,'data':{'results':[{'status':'ok','data':{},'posts':{'status':'ok','endpoint':recovery['endpoint'],'items':native.get('items'),'pagination':raw_env.get('pagination')}}]}}
            elif client:
                env=client(payload)
            else:
                with httpx.Client(timeout=65) as http:
                    response=http.post(PROVIDER_BASE+'/v1/prism/profiles',
                        headers={'x-api-key':api_key,'Accept':'application/json',
                                 'Idempotency-Key':request_key},
                        json=payload)
                response.raise_for_status()
                env=response.json()
            response_received=True
            if not isinstance(env,dict):raise ValueError('Invalid SocialCrawl response envelope')
            credits=max(0,int(env.get('credits_used') or 0))
            if env.get('success') is False:raise ValueError('SocialCrawl returned an unsuccessful result')
            rows=((env.get('data') or {}).get('results') or [])
            first=rows[0] if rows else {}
            if first.get('status')!='ok':
                message=(first.get('error') or {}).get('message') or first.get('status') or 'No public profile found'
                if credits:LOG.warning('Watchlist provider charged %s credits despite row status %s',credits,first.get('status'))
                raise ValueError(str(message)[:255])
            post_block=first.get('posts')
            if not isinstance(post_block,dict) or post_block.get('status') not in ('ok','empty','partial'):
                status=post_block.get('status') if isinstance(post_block,dict) else 'missing'
                raise ValueError('Account profile found, but the posts endpoint returned '+str(status))
            items=post_block.get('items')
            if not isinstance(items,list):raise ValueError('Invalid or missing account feed items')
            coverage=page_coverage(post_block)
            if post_block.get('status')=='partial' and coverage=='COMPLETE':coverage='UNKNOWN'
            from .socialcrawl import _map_result
            from .models import CampaignEvidence
            from .watchlist_author_v13 import profile_identity,post_attribution,token,author_observations
            from collections import Counter
            profile_author=(first.get('data') or {}).get('author') or {}
            profile_id=profile_identity(profile_author,handle)
            profile_handle=token(profile_author.get('username') or profile_author.get('handle')) if isinstance(profile_author,dict) else ''
            if recovery:
                # Carry only a previously verified exact-profile ID, never a
                # target handle or a display name as proof of post authorship.
                profile_id=recovery.get('verified_profile_id') or ''
            reasons=Counter();author_fields=Counter()
            def reject(reason):
                reasons[reason]+=1
            new_count=0;linked=0;last_post=recovery['newest_observed'] if recovery else '';skipped_attribution=0;identity_conflicts=0
            from .collection_identity_v13 import source_keys,index_rows,pick,ambiguous,explicit_scope,scoped_rows,platform_key
            current_scope=explicit_scope(query);scope_cache={}
            from . import prism_collection_budget as collection_budget
            collection_budget.lock(db)
            # Process every item returned by the already-paid feed page; never
            # discard rows just because the provider changed its page size.
            for raw in items:
                if not isinstance(raw,dict):
                    skipped_attribution+=1;reject('MALFORMED_ITEM');continue
                # A provider account page is not authority to relabel a post
                # explicitly belonging to another platform.
                post_data=raw.get('post') if isinstance(raw.get('post'),dict) else raw
                if any(platform_key(value)!=platform_key(platform)
                       for value in (raw.get('platform'),post_data.get('platform'))
                       if value is not None and value!=''):
                    skipped_attribution+=1;reject('SOURCE_PLATFORM_CONFLICT');continue
                normalized={'platform':platform,**raw}
                mapped=_map_result(db,normalized,default_platform=platform)
                mapped['platform']=platform
                if any(kind in str(mapped['content_type'] or '').casefold() for kind in ('comment','reply')):
                    skipped_attribution+=1;reject('NON_POST_CONTENT')
                    continue
                # An Instagram post permalink is not a profile identifier.
                # Resolve source authorship from the provider's POST AUTHOR
                # before any URL-derived or display-name heuristics.
                accepted,reason=post_attribution(post_data,handle,profile_id,not recovery and profile_handle==handle,
                    platform=platform,endpoint=post_block.get('endpoint'))
                if not accepted:
                    for field,outcome in author_observations(post_data,handle,profile_id).items():
                        author_fields[field+':'+outcome]+=1
                    skipped_attribution+=1;reject(reason);continue
                mapped['source_identity']={**mapped['source_identity'],'account_attribution_method':reason}
                mapped['observed_handle']='@'+handle
                mapped['author_name']=mapped['author_name'] or profile_handle or handle
                url=mapped['canonical_url']
                if not url and not mapped['provider_result_id']:
                    skipped_attribution+=1;reject('SOURCE_IDENTITY_MISSING');continue
                # Reuse stored evidence instead of rewriting other collection sources.
                from .watchlist_independent import candidate_scope
                from .socialcrawl import _result_in_scope
                def reusable(existing):
                    if not existing or str(existing.observed_handle or '').strip().lstrip('@').casefold()!=handle:
                        return False
                    if any(k in str(existing.content_type or '').casefold() for k in ('comment','reply')):return False
                    return _result_in_scope(db,candidate_scope(watch),existing)
                conditions=[]
                if url:conditions.append(SocialListeningResult.canonical_url==url)
                if mapped['provider_result_id']:
                    conditions.append(and_(SocialListeningResult.provider.in_(['SOCIALCRAWL','SOCIALCRAWL_PRISM']),SocialListeningResult.provider_result_id==mapped['provider_result_id']))
                # Cross-provider IDs alone are not equivalent. A unique exact
                # post permalink may bridge endpoints; scope and handle must
                # still independently match before any account link is added.
                keys=source_keys('SOCIALCRAWL',platform,mapped['content_type'],mapped['provider_result_id'],url)
                candidates=db.query(SocialListeningResult).filter(or_(*conditions)).all()
                identity_index=index_rows(scoped_rows(db,candidates,run.id,current_scope,scope_cache))
                if ambiguous(identity_index,keys,mapped):identity_conflicts+=1
                row=pick(identity_index,keys,mapped)
                if row is not None and not reusable(row):row=None
                if not row:
                    digest=hashlib.sha256((platform+'|'+(url or mapped['provider_result_id'])).encode()).hexdigest()
                    row=SocialListeningResult(run_id=run.id,provider='SOCIALCRAWL',
                        provider_result_id=mapped['provider_result_id'],platform=platform,
                        content_type=mapped['content_type'],canonical_url=url,
                        author_name=mapped['author_name'],observed_handle='@'+handle,
                        published_at=mapped['published_at'],text_content=mapped['text_content'],
                        language=mapped['language'],relevance_score=mapped['relevance_score'],
                        engagement_json=json.dumps(mapped['engagement']),geography_json='{}',
                        source_identity_json=json.dumps(mapped['source_identity']),
                        watchlist_matches_json=json.dumps([str(watch.id)]),
                        review_state='DISCOVERED',raw_payload_json=json.dumps(raw),
                        content_fingerprint=digest)
                    db.add(row);db.flush();new_count+=1
                if not db.get(WatchlistAccountEvidence,{'account_id':account.id,'result_id':row.id}):
                    db.add(WatchlistAccountEvidence(account_id=account.id,result_id=row.id));linked+=1
                if campaign_id is not None and not db.query(CampaignEvidence.id).filter(
                    CampaignEvidence.campaign_id==campaign_id,
                    CampaignEvidence.result_id==row.id).first():
                    db.add(CampaignEvidence(campaign_id=campaign_id,
                        result_id=row.id,match_method='WATCHLIST_ACCOUNT'))
                    db.flush()
                # stop_at_id is a provider post ID, never a permalink.
                flags=post_data.get('flags') or {}
                if not last_post and mapped['provider_result_id'] and not (isinstance(flags,dict) and flags.get('pinned') is True):
                    last_post=mapped['provider_result_id']
            # Persist recovery metadata alongside the original scoped run.
            # A fresh empty response cannot resolve the previous attribution gap.
            attribution_gap=bool(skipped_attribution or (recovery and recovery.get('attribution_gap')) or (restart and coverage=='COMPLETE' and not last_post))
            if attribution_gap and coverage=='COMPLETE':coverage='UNKNOWN'
            progress=coverage_record(post_block,last_known,last_post)
            progress.update(coverage_status=coverage,requires_recovery=coverage!='COMPLETE',attribution_gap=attribution_gap,identity_conflict_occurrences=identity_conflicts,returned_items=len(items),skipped_attribution=skipped_attribution,attribution_reasons=dict(reasons),author_field_diagnostics=dict(author_fields),verified_profile_id=profile_id,seen_cursors=recovery['seen_cursors'] if recovery else [])
            run.query_json=json.dumps({**query,'request_key':request_key,'request_payload':request_payload,'watchlist_collection_progress':progress})
            run.status='COMPLETED' if coverage=='COMPLETE' else 'PARTIAL';run.credits_used=credits
            run.credits_remaining=int(env.get('credits_remaining') or 0)
            run.provider_request_id=str(env.get('request_id') or '')
            run.result_count=linked
            if skipped_attribution:
                LOG.warning('Skipped %s returned posts with unverified authorship for account %s',
                            skipped_attribution,account_id)
            db.add(SocialListeningProviderUsage(provider='SOCIALCRAWL',
                endpoint=recovery['endpoint'] if recovery else '/v1/prism/profiles?include=posts',
                provider_request_id=run.provider_request_id,credits_used=credits,
                credits_remaining=run.credits_remaining,cached=False,
                result_count=linked,user_id='watchlist-auto'))
            state=db.get(WatchlistAccountSync,account_id)
            state.state='WAITING' if coverage=='COMPLETE' else 'RECOVERY_REQUIRED';state.last_checked_at=now
            interval=effective_policy(db,watch,account)['interval']
            state.next_check_at=(now+timedelta(minutes=interval or interval_minutes())) if coverage=='COMPLETE' else None
            state.started_at=None
            state.last_error=('Feed coverage '+coverage.lower()+'; checkpoint retained, further collection needed.'
                if coverage!='COMPLETE' else 'No new posts linked; existing matches may already be saved.'
                if not linked and not new_count else '')
            state.last_credits=credits
            state.last_new_posts=linked;state.total_posts=(state.total_posts or 0)+linked
            state.last_post_id=checkpoint(last_known,last_post,coverage)
            db.commit()
            return {'status':'COMPLETED' if coverage=='COMPLETE' else 'PARTIAL','new_posts':linked,'credits_used':credits,'coverage_status':coverage,
                    'checkpoint_advanced':state.last_post_id!=last_known}
        except Exception as exc:
            db.rollback()
            row=db.get(WatchlistAccountSync,account_id)
            if row:
                fatal='unsupported' in str(exc).lower()
                # A received but invalid response, mapping failure or failed commit
                # may already have consumed credits. Hold instead of retrying.
                uncertain=provider_attempted
                row.state='OUTCOME_UNCERTAIN' if uncertain else 'RECOVERY_REQUIRED' if recovery or restart else ('UNSUPPORTED' if fatal else 'ERROR')
                row.started_at=None
                row.last_checked_at=now
                row.next_check_at=None if fatal or uncertain or recovery or restart else now+timedelta(minutes=30)
                row.last_error=str(exc)[:350]
            db.add(SocialListeningProviderUsage(provider='SOCIALCRAWL',
                endpoint=recovery['endpoint'] if recovery else '/v1/prism/profiles?include=posts',credits_used=credits,
                result_count=0,user_id='watchlist-auto'))
            failed=db.get(SocialListeningRun,run.id)
            if failed:
                failed.status='FAILED';failed.error_text=str(exc)[:350];failed.credits_used=credits
                failed.query_json=json.dumps({**query,'request_key':request_key if provider_attempted else None,'request_payload':request_payload if provider_attempted else None,'watchlist_collection_progress':{'coverage_status':'UNKNOWN','provider_outcome_uncertain':bool(provider_attempted),'response_received':response_received,'requires_recovery':bool(recovery or restart or provider_attempted)}})
            db.commit()
            LOG.exception('Watchlist account sync failed for account id %s',account_id)
            return {'status':'ERROR','error':str(exc)[:350]}
    finally:db.close()


def initial_collection_once(account_id,campaign_id):
    """Run one budget-capped initial fetch only for a never-synced registered account.

    Deployment restarts cannot re-fetch accounts that have an attempted sync.
    This is distinct from opt-in recurring monitoring.
    """
    from .project_assessment_routing_v13 import manual_assessment_mode
    if manual_assessment_mode():return {'status':'BLOCKED','reason':'Manual collection mode'}
    if not (str(account_id).isdigit() and str(campaign_id).isdigit()):
        return {'status':'INVALID_CONFIGURATION'}
    if not readiness()['manual_fetch_available']:
        return {'status':'BLOCKED','reason':'Provider key or credit budget unavailable'}
    db=SessionLocal()
    try:
        from .models import MonitoringCampaign
        account=db.get(SourceAccount,int(account_id))
        campaign=db.get(MonitoringCampaign,int(campaign_id))
        watch=db.get(WatchlistItem,account.watchlist_id) if account else None
        state=db.get(WatchlistAccountSync,int(account_id))
        if not account or not campaign or not watch or watch.status!='Active':
            return {'status':'SKIPPED','reason':'Account, candidate or campaign unavailable'}
        from .candidate_project_compat_v13 import linked_project_exists
        if linked_project_exists(db,campaign_id):return {'status':'BLOCKED','reason':'Candidate Listening and account collection are independent'}
        if state is None:
            ensure_sync_row(db,account.id);db.commit()
            state=db.get(WatchlistAccountSync,account.id)
        if state.state!='PENDING' or state.last_checked_at or state.started_at:
            return {'status':'SKIPPED','reason':'Already checked or in progress'}
        existing=db.query(WatchlistAccountEvidence.result_id).filter(
            WatchlistAccountEvidence.account_id==account.id).first()
        if existing:return {'status':'SKIPPED','reason':'Own-account evidence already exists'}
    finally:
        db.close()
    return sync_account(int(account_id),campaign_id=int(campaign_id),manual=True)

def run_due_cycle(approved_only=False):
    from .project_assessment_routing_v13 import manual_assessment_mode
    if manual_assessment_mode():return
    if approved_only and not approved_worker_configured():return
    try:bindings=recurring_bindings(os.getenv('BAWASLU_WATCHLIST_RECURRING_CAMPAIGNS',''))
    except ValueError:
        LOG.error('Invalid recurring candidate project bindings; collection cycle skipped');return
    db=SessionLocal()
    try:
        ensure_rows(db,approved_only=approved_only)
        now=datetime.utcnow()
        due=[]
        rows=(db.query(WatchlistAccountSync.account_id,WatchlistItem.id,WatchlistAccountSync.last_checked_at,WatchlistAccountSync.state)
            .join(SourceAccount,SourceAccount.id==WatchlistAccountSync.account_id)
            .join(WatchlistItem,WatchlistItem.id==SourceAccount.watchlist_id).filter(
            WatchlistItem.status=='Active',
            or_(and_(WatchlistAccountSync.state.in_(['PENDING','WAITING','ERROR','BUDGET_PAUSED']),
                     or_(WatchlistAccountSync.next_check_at.is_(None),WatchlistAccountSync.next_check_at<=now)),
                and_(WatchlistAccountSync.state=='RUNNING',
                     or_(WatchlistAccountSync.started_at.is_(None),
                         WatchlistAccountSync.started_at<=now-timedelta(minutes=10))))).order_by(
            WatchlistAccountSync.next_check_at,WatchlistAccountSync.account_id).yield_per(100))
        # Reuse policy decisions per candidate within this cycle; claim checks again.
        policies={}
        for account_id,candidate_id,checked,state in rows:
            if approved_only:
                account=db.get(SourceAccount,account_id)
                if recurring_policy(db,db.get(WatchlistItem,candidate_id),account,approved_only=True)['interval'] is None:continue
            if state=='RUNNING':due.append(account_id)
            else:
                if candidate_id not in policies:
                    policies[candidate_id]=recurring_policy(db,db.get(WatchlistItem,candidate_id),approved_only=approved_only)
                policy=policies[candidate_id];interval=policy['interval']
                if interval is None or (policy['account_ids'] is not None and str(account_id) not in policy['account_ids']):continue
                if checked is None or checked+timedelta(minutes=interval)<=now:due.append(account_id)
            if len(due)>=50:break
    finally:db.close()
    for account_id in due:
        try:
            if approved_only:sync_account(account_id,approved_only=True)
            elif account_id in bindings:sync_account(account_id,campaign_id=bindings[account_id])
            else:sync_account(account_id)
        except Exception:LOG.exception('Uncaught watchlist sync failure')
