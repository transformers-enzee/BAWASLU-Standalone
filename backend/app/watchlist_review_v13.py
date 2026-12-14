"""Gated Watchlist policy drafts and evidence-backed alias decisions.

Requires separately provisioned, approved storage; never creates tables or calls
providers. A policy draft is not a spend authorization or an active schedule.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from sqlalchemy import inspect, text
from .access import has, allowed
from .candidate_identity_v13 import literal_name, normalize_name, valid_alias
from .candidate_registry import aliases_for, validate_aliases, ensure_aliases_available, lock_candidate_alias_writes
from .watchlist_independent import authorized_candidate, names_for
from .watchlist_coverage_v13 import scope_key
from .candidate_alias_review_v13 import clean_alias_proposals
from .models import AuditEvent, WatchlistItem

POLICY='dev1_watchlist_policy_revisions'
REVIEW='dev1_watchlist_alias_decisions'
ASSESSMENT='dev1_v13_assessment_runs'

def ready(db,flag,tables):
    if os.getenv(flag,'false').lower()!='true':return False
    inspector=inspect(db.connection())
    return all(inspector.has_table(table) for table in tables)

def stamp():return datetime.now(timezone.utc).isoformat()

def scope(w):return json.dumps(scope_key(w),ensure_ascii=False,separators=(',',':'))

def policy_latest(db,w):
    return db.execute(text('SELECT * FROM dev1_watchlist_policy_revisions WHERE watchlist_id=:id ORDER BY revision DESC LIMIT 1'),{'id':w.id}).mappings().first()

def policy_payload(w,data):
    if not isinstance(data,dict):raise ValueError('Invalid policy')
    own=data.get('own_interval_minutes');enabled=data.get('enabled')
    if type(enabled) is not bool:raise ValueError('Explicit monitoring preference required')
    if own is not None and (type(own) is not int or not 15<=own<=1440):raise ValueError('Account interval must be 15–1440 minutes or manual only')
    if data.get('related_interval_minutes') is not None or data.get('aliases'):
        raise ValueError('Related posts use saved evidence only; paid related scheduling is disabled')
    if enabled and own is None:raise ValueError('Select an account monitoring interval')
    return {'enabled':enabled,'own_interval_minutes':own}

def policy_view(db,actor,id,data=None,save=False):
    w=authorized_candidate(db,actor,id,manage=save)
    available=ready(db,'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED',[POLICY])
    if not available:
        if save:raise ValueError('Persistent policy storage is not enabled or provisioned')
        return {'available':False,'automatic_dispatch':False,'spending_authorized':False}
    if save:
        # Serialize with the existing candidate alias writes before reading scope/aliases.
        lock_candidate_alias_writes(db)
        db.refresh(w)
        if not allowed(actor,w) or w.type!='Candidate':raise PermissionError('Candidate unavailable')
    row=policy_latest(db,w)
    if row and row['scope_snapshot']!=scope(w):
        if save:raise ValueError('Candidate scope changed; reconcile existing policy first')
        return {'available':False,'reason':'SCOPE_RECONCILIATION_REQUIRED','automatic_dispatch':False,'spending_authorized':False}
    revision=row['revision'] if row else 0
    if save:
        if not isinstance(data,dict) or type(data.get('expected_revision')) is not int or data['expected_revision']!=revision:raise ValueError('Monitoring policy changed; reload before saving')
        payload=policy_payload(w,data)
        # Unique revision prevents overwriting an existing concurrent write even
        # on an engine without PostgreSQL advisory locks.
        inserted=db.execute(text("""INSERT INTO dev1_watchlist_policy_revisions
            (watchlist_id,revision,scope_snapshot,actor_id,policy_json,created_at)
            VALUES (:id,:revision,:scope,:actor,:payload,:created)
            ON CONFLICT (watchlist_id,revision) DO NOTHING"""),
            {'id':w.id,'revision':revision+1,'scope':scope(w),'actor':str(actor['id']),
             'payload':json.dumps(payload,ensure_ascii=False),'created':stamp()}).rowcount
        if inserted!=1:raise ValueError('Monitoring policy changed; reload before saving')
        db.commit()
        revision+=1
    else:
        old=json.loads(row['policy_json']) if row else {}
        own=old.get('own_interval_minutes')
        # Historical policy drafts are preserved, never activate a related schedule.
        payload={'enabled':old.get('enabled') is True and own is not None,'own_interval_minutes':own}
    return {'available':True,'revision':revision,'policy':payload,'state':'DRAFT_ONLY',
            'automatic_dispatch':False,'spending_authorized':False,'related_source':'AUTHORIZED_SAVED_EVIDENCE_ONLY'}

def account_schedule_preview(db,actor,id,data=None):
    """Prepare exact policy/account approval for an administrator; no dispatch."""
    w=authorized_candidate(db,actor,id,manage=True)
    from .models import User,SourceAccount,WatchlistAccountSync
    from .access import profile
    from .watchlist_auto import identity,readiness,approved_worker_configured,collection_receipt
    from .watchlist_coverage_v13 import blocked_collection_reason
    result={'available':False,'state':'POLICY_UNAVAILABLE','approval_request':None,
            'paid_provider_called':False,'automatic_dispatch':False,'spending_authorized':False,
            'shared_writer_compatibility_verified':False,'official_account_authenticity_verified':False}
    if not ready(db,'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED',[POLICY]):return result
    row=policy_latest(db,w)
    if not row or row['scope_snapshot']!=scope(w) or w.status!='Active':
        return {**result,'state':'CURRENT_ACTIVE_POLICY_REQUIRED'}
    policy=json.loads(row['policy_json'])
    principal=db.get(User,int(row['actor_id'])) if str(row['actor_id']).isdigit() else None
    owner=profile(db,principal) if principal else None
    result.update(available=True,revision=row['revision'],policy=policy,
                  state='DRAFT_ONLY',accounts=[],worker_configured=approved_worker_configured(),
                  manual_collection_available=readiness()['manual_fetch_available'])
    # Both the requester and the saved policy principal must retain access.
    if not owner or not has(owner,'manage_watchlist') or not has(owner,'view_intelligence') or not allowed(owner,w):
        return {**result,'state':'POLICY_PRINCIPAL_REVIEW_REQUIRED'}
    from .watchlist_reference_readiness_v13 import fingerprint
    bindings={};fingerprints={}
    for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).all():
        if not allowed(actor,a) or not allowed(owner,a) or scope_key(a)!=scope_key(w):continue
        platform,handle=identity(a)
        sync=db.get(WatchlistAccountSync,a.id)
        sync_state=sync.state if sync else 'PENDING'
        reason=blocked_collection_reason(sync_state)
        if not handle:reason='Registered account identity is invalid'
        elif sync_state in ('UNSUPPORTED','NEEDS_HANDLE','RUNNING'):
            reason='Account is unsupported, requires identity review, or has a collection in progress'
        if not reason:
            bindings[str(a.id)]=platform+':'+handle
            fingerprints[str(a.id)]=fingerprint(w,a)
        receipt=collection_receipt(db,a,w)
        recurring_receipt=receipt if receipt and receipt.get('dispatch_mode')=='APPROVED_RECURRING' and receipt.get('policy_revision')==row['revision'] and receipt.get('policy_actor_id')==str(row['actor_id']) and receipt.get('account_fingerprint')==fingerprint(w,a) else None
        result['accounts'].append({'account_id':str(a.id),'platform':platform,'handle':handle,
            'eligible_for_approval':not bool(reason),'blocking_reason':reason,
            'collection_state':sync_state,'last_checked_at':sync.last_checked_at.isoformat() if sync and sync.last_checked_at else None,
            'next_check_at':sync.next_check_at.isoformat() if sync and sync.next_check_at else None,
            'current_policy_recurring_receipt':recurring_receipt,'official_account_verified':False})
    selected=(data or {}).get('account_ids',[]) if isinstance(data,dict) else []
    if not isinstance(selected,list) or any(not isinstance(x,str) or x not in bindings for x in selected) or len(set(selected))!=len(selected):
        raise ValueError('Select distinct authorized registered accounts')
    if policy.get('enabled') is not True or type(policy.get('own_interval_minutes')) is not int or not 15<=policy['own_interval_minutes']<=1440:
        return {**result,'state':'RECURRING_PREFERENCE_REQUIRED'}
    if not selected:return {**result,'state':'SELECT_ACCOUNTS'}
    exact={str(w.id):{'revision':row['revision'],'accounts':{key:bindings[key] for key in selected},
                    'account_fingerprints':{key:fingerprints[key] for key in selected}}}
    # A copied request is not permission. Existing worker and exact environment
    # gates, live permission checks and credit claims still apply.
    return {**result,'state':'ADMINISTRATOR_REVIEW_REQUIRED','approval_request':exact,
            'estimated_max_credits_per_check_per_account':readiness()['estimated_max_credits_per_check']}

def approved_account_policy(db,w,account=None):
    """Explicit administrator approval of one saved revision and account set.
    Never turn a draft or newly added account into spend authorization.
    The caller must also enforce existing worker readiness and credit claims.
    None means persistent activation mode is not configured (legacy policy).
    """
    raw=os.getenv('BAWASLU_DEV1_WATCHLIST_APPROVED_POLICIES')
    if raw is None:return None
    blocked={'interval':None,'source':'PERSISTED_POLICY_BLOCKED','account_ids':[]}
    if not w or w.type!='Candidate' or w.status!='Active':return blocked
    try:
        approvals=json.loads(raw)
        if not isinstance(approvals,dict):return blocked
        entry=approvals.get(str(w.id))
        if not isinstance(entry,dict) or set(entry)!={'revision','accounts','account_fingerprints'}:return blocked
        revision=entry['revision'];accounts=entry['accounts'];fingerprints=entry['account_fingerprints']
        if type(revision) is not int or revision<1 or not isinstance(accounts,dict) or not accounts:return blocked
        if any(not isinstance(k,str) or not k.isascii() or not k.isdigit() or int(k)<1
               or not isinstance(v,str) or not v for k,v in accounts.items()):return blocked
        if not isinstance(fingerprints,dict) or set(fingerprints)!=set(accounts) or any(not isinstance(v,str) or len(v)!=64 or any(c not in '0123456789abcdef' for c in v) for v in fingerprints.values()):return blocked
        if not ready(db,'BAWASLU_DEV1_WATCHLIST_POLICY_ENABLED',[POLICY]):return blocked
        row=policy_latest(db,w)
        if not row or row['revision']!=revision or row['scope_snapshot']!=scope(w):return blocked
        payload=json.loads(row['policy_json'])
        interval=payload.get('own_interval_minutes')
        if payload.get('enabled') is not True or type(interval) is not int or not 15<=interval<=1440:return blocked
        from .models import User,SourceAccount
        from .access import profile
        from .watchlist_auto import identity
        user=db.get(User,int(row['actor_id'])) if str(row['actor_id']).isdigit() else None
        if not user:return blocked
        actor=profile(db,user)
        if not has(actor,'manage_watchlist') or not has(actor,'view_intelligence') or not allowed(actor,w):return blocked
        from .watchlist_reference_readiness_v13 import fingerprint
        def approved(a):
            platform,handle=identity(a)
            return (a.watchlist_id==w.id and scope_key(a)==scope_key(w) and allowed(actor,a)
                    and bool(handle) and accounts.get(str(a.id))==platform+':'+handle
                    and fingerprints.get(str(a.id))==fingerprint(w,a))
        eligible=[str(a.id) for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).all() if approved(a)]
        if not eligible or (account is not None and str(account.id) not in eligible):return blocked
        return {'interval':interval,'source':'APPROVED_PERSISTED_POLICY','account_ids':sorted(eligible),
                'revision':revision,'actor_id':str(row['actor_id'])}
    except (ValueError,TypeError,KeyError,AttributeError):return blocked

def assessment_scope(w,actor):return f"watchlist:{w.id}:actor:{actor['id']}"

def latest_assessments(db,w,actor,run_id=None):
    params={'scope':assessment_scope(w,actor)}
    filt=''
    if run_id is not None:
        params['run']=run_id
        filt=' AND a.run_id=:run'
    return db.execute(text("""SELECT a.* FROM dev1_v13_assessment_runs a
        WHERE a.scope_id=:scope AND a.state='COMPLETE' AND NOT EXISTS
        (SELECT 1 FROM dev1_v13_assessment_runs b WHERE b.scope_id=a.scope_id
        AND b.source_id=a.source_id AND b.revision>a.revision)"""+filt+
        ' ORDER BY a.created_at DESC,a.run_id DESC LIMIT 50'),params).mappings().all()

def proposals(db,actor,w,row):
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .assessment_lifecycle_v13 import input_key,canonical_json
    from .intelligence_assessment_v13 import PROMPT_VERSION
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    if not model:return []
    try:
        saved=json.loads(row['result_json']);assessment=saved['shadow']['assessment'];handoff=saved['handoff']
        evidence,resolver,channel=load_independent_watchlist_evidence(db,actor,w.id,row['source_id'])
        current_key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
        if row['input_key']!=current_key or handoff['status']!='ADVISORY_ONLY' or handoff['publication_authorized'] is not False:return []
    except (KeyError,TypeError,ValueError,PermissionError,AttributeError):return []
    digest=hashlib.sha256(evidence.text.encode()).hexdigest()
    if not isinstance(assessment,dict):return []
    if (assessment.get('source_id')!=evidence.source_id or assessment.get('source_digest')!=digest
        or assessment.get('publication_authorized') is not False or assessment.get('legal_violation_confirmed') is not False
        or assessment.get('model')!=model or assessment.get('prompt_version')!=PROMPT_VERSION
        or assessment.get('verification_status')=='ERROR' or assessment.get('output_quality')!='FORMAT_VALID'
        or any(isinstance(assessment.get(stage),dict) and assessment[stage].get('malformed') is True for stage in ('primary','verifier'))):return []
    cid='candidate:'+str(w.id)
    existing={literal_name(x) for x in names_for(w)}
    out={}
    items=assessment.get('alias_review_proposals',[])
    if not isinstance(items,list):return []
    for item in items[:10]:
        if not isinstance(item,dict) or item.get('candidate_id')!=cid or item.get('source_id')!=evidence.source_id or item.get('source_digest')!=digest:continue
        if item.get('status')!='PENDING_OFFICER_REVIEW' or item.get('automatic_registration') is not False:continue
        alias=item.get('alias')
        if not isinstance(alias,str) or not valid_alias(alias):continue
        key=literal_name(alias)
        if key in existing:continue
        traces=[]
        raw_traces=item.get('evidence',[])
        if not isinstance(raw_traces,list):continue
        for trace in raw_traces[:10]:
            if not isinstance(trace,dict) or trace.get('assessor') not in ('PRIMARY','VERIFIER'):continue
            quote=trace.get('quote')
            if clean_alias_proposals([{'canonical_name':w.name,'alias':alias,'quote':quote}],evidence.text):
                traces.append({'assessor':trace['assessor'],'quote':quote})
        if not traces:continue
        if resolver.aliases.get(normalize_name(alias),set())-{cid}:continue
        decision=db.execute(text('SELECT decision FROM dev1_watchlist_alias_decisions WHERE run_id=:run AND alias_key=:key'),{'run':row['run_id'],'key':key}).scalar()
        if decision:continue
        entry=out.setdefault(key,{'run_id':row['run_id'],'source_id':evidence.source_id,'alias':alias,'alias_key':key,
                    'evidence':[],'assessor_agreement':False})
        for trace in traces:
            if trace not in entry['evidence']:entry['evidence'].append(trace)
        entry['assessor_agreement']=len({x['assessor'] for x in entry['evidence']})==2
    for entry in out.values():
        entry['evidence'].sort(key=lambda x:(x['assessor'],x['quote']))
        entry['review_token']=hashlib.sha256(canonical_json([row['run_id'],row['revision'],current_key,entry]).encode()).hexdigest()
    return list(out.values())

def alias_review(db,actor,id,data=None,decide=False):
    w=authorized_candidate(db,actor,id,manage=True)
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment review permission required')
    write_enabled=ready(db,'BAWASLU_DEV1_ALIAS_REVIEW_ENABLED',[ASSESSMENT,REVIEW])
    read_enabled=write_enabled or ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT,REVIEW])
    if decide and not write_enabled:raise ValueError('Alias decision writes await coordinated activation')
    if not read_enabled:return {'available':False,'items':[],'automatic_registration':False,'decision_writes_enabled':False}
    if not decide:
        items=[item for row in latest_assessments(db,w,actor) for item in proposals(db,actor,w,row)]
        return {'available':True,'items':items,'automatic_registration':False,'decision_writes_enabled':write_enabled,'recent_run_limit':50}
    if not isinstance(data,dict) or data.get('decision') not in ('APPROVE','REJECT') or data.get('confirmed') is not True:
        raise ValueError('Explicit approval or rejection required')
    lock_candidate_alias_writes(db)
    db.refresh(w)
    if not allowed(actor,w) or w.type!='Candidate' or w.status!='Active':raise PermissionError('Candidate unavailable')
    run_id=data.get('run_id');key=data.get('alias_key')
    if not isinstance(run_id,str) or not isinstance(key,str):raise ValueError('Select a current proposal')
    rows=latest_assessments(db,w,actor,run_id)
    available=[item for row in rows for item in proposals(db,actor,w,row)
               if item['alias_key']==key and item['review_token']==data.get('review_token')]
    if len(available)!=1:raise ValueError('Proposal changed, already reviewed or unavailable; reload')
    item=available[0]
    if data['decision']=='APPROVE':
        aliases=validate_aliases([*aliases_for(w),item['alias']],w.name)
        ensure_aliases_available(db,w.id,w.name,aliases)
    n=db.execute(text("""INSERT INTO dev1_watchlist_alias_decisions
        (run_id,alias_key,watchlist_id,actor_id,decision,source_id,evidence_json,created_at)
        VALUES (:run,:key,:id,:actor,:decision,:source,:evidence,:created)
        ON CONFLICT (run_id,alias_key) DO NOTHING"""),{'run':run_id,'key':key,'id':w.id,
        'actor':str(actor['id']),'decision':data['decision'],'source':item['source_id'],
        'evidence':json.dumps(item['evidence'],ensure_ascii=False),'created':stamp()}).rowcount
    if n!=1:raise ValueError('Proposal already reviewed')
    if data['decision']=='APPROVE':
        w.candidate_aliases_json=json.dumps(aliases,ensure_ascii=False)
        w.updated_at=datetime.utcnow()
    db.add(AuditEvent(subject_type='WatchlistItem',subject_id=str(w.id),action='ALIAS_PROPOSAL_'+data['decision'],
         actor_id=str(actor['id']),actor_name=actor.get('name',''),changes_json=json.dumps(
         {'run_id':run_id,'source_id':item['source_id'],'alias':item['alias'],'decision':data['decision']},ensure_ascii=False),occurred_at=stamp()))
    db.commit()
    return {'decision':data['decision'],'alias':item['alias'],'automatic_registration':False,'publication_authorized':False}
