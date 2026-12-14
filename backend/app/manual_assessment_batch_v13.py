"""Explicit opt-in development batch dispatch; no automatic publication or retry.

Preview is read-only. Start reconstructs the entire exact selection server-side.
Per-stage reservations are durable; a deployment may explicitly opt out of aggregate development ceilings.
The existing single-capture assessment adapters remain the only provider callers.
"""
import os
import json
from datetime import datetime,timezone
from sqlalchemy import text
from sqlalchemy.orm import Session
from .access import has,profile
from .project_assessment_routing_v13 import manual_assessment_mode,require_project_transition
from .project_assessment_v13 import identifier,MODEL_ENV

ENABLE='BAWASLU_DEV1_MANUAL_BATCH_ENABLED'
DAILY='BAWASLU_DEV1_MANUAL_BATCH_DAILY_REQUESTS'
LIFETIME='BAWASLU_DEV1_MANUAL_BATCH_LIFETIME_REQUESTS'
UNLIMITED='BAWASLU_DEV1_MANUAL_BATCH_UNLIMITED'
UNLIMITED_LIMITS=(None,None)
WATCH_MODEL='BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL'
LOCK_ID=1241780163

def limits(env=None):
    env=os.environ if env is None else env
    if not manual_assessment_mode(env) or env.get(ENABLE)!='true':return None
    # Only an explicit deployment opt-in removes aggregate request ceilings.
    # Missing or malformed numeric limits never silently imply unlimited usage.
    if env.get(UNLIMITED)=='true':return UNLIMITED_LIMITS
    try:d=int(env.get(DAILY,'')); l=int(env.get(LIFETIME,''))
    except (ValueError,TypeError):return None
    return (d,l) if 1<=d<=1000 and d<=l<=10000 else None

def administrator(actor):
    return actor.get('role')=='National Administrator' and actor.get('geographic_scope')=='Nationwide' and all(has(actor,k) for k in ('administration','review_ai_suggestions','view_intelligence'))

def receipt_counts(conn):
    # Only marked manual reservations count against this independent ceiling.
    # Includes uncertain attempts, never refunds a reservation.
    today=datetime.now(timezone.utc).date().isoformat()
    row=conn.execute(text("""
      SELECT COUNT(*) AS lifetime,
             COUNT(*) FILTER (WHERE left(stage->>'reserved_at',10)=:today) AS daily
      FROM dev1_v13_assessment_runs r
      CROSS JOIN LATERAL jsonb_array_elements(
        CASE WHEN jsonb_typeof(CAST(r.result_json AS jsonb)->'reserved_stages')='array'
             THEN CAST(r.result_json AS jsonb)->'reserved_stages' ELSE '[]'::jsonb END
      ) AS entries(stage)
      WHERE stage->>'manual_development'='true'
    """),{'today':today}).mappings().one()
    return int(row['daily']),int(row['lifetime'])

def available_requests(conn,caps):
    if caps==UNLIMITED_LIMITS:return None
    daily,lifetime=receipt_counts(conn)
    return max(0,min(caps[0]-daily,caps[1]-lifetime))

def receipt_progress(row,expected_key):
    """Read-only display of an exact-current receipt, never a claim or retry."""
    if not row or row.get('input_key')!=expected_key:return {'receipt_state':None,'reserved_requests':0,'received_responses':0}
    try:
        stages=json.loads(row.get('result_json') or '{}').get('reserved_stages',[])
        if not isinstance(stages,list):raise ValueError('Invalid receipt')
        stages=[s for s in stages if isinstance(s,dict) and s.get('stage') in ('PRIMARY','VERIFIER')]
    except (ValueError,TypeError,AttributeError):stages=[]
    return {'receipt_state':row.get('state'),'reserved_requests':len(stages),
            'received_responses':sum(s.get('outcome')=='RESPONSE_RECEIVED' for s in stages)}

def preview(db,actor,kind,scope,data):
    from .models import CampaignEvidence,AIAssessmentJob
    from .assessment_lifecycle_v13 import AssessmentStore,input_key
    from .intelligence_assessment_v13 import PROMPT_VERSION
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .project_assessment_batch_v13 import selected_ids
    from .project_assessment_v13 import current_project_status,project_scope
    from .project_assessment_batch_v13 import current_project_advisory
    from .candidate_assessment_runner_v13 import prepare_independent_watchlist_assessment,current_watchlist_handoff
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    if kind not in ('project','watchlist') or not administrator(actor) or not manual_assessment_mode():
        raise PermissionError('National administrator manual development mode required')
    sid=identifier(scope);ids=selected_ids(data.get('result_ids'))
    relation=data.get('relation') if kind=='watchlist' else None
    if kind=='watchlist' and relation not in ('OWN_POST','THIRD_PARTY_MENTION'):
        raise ValueError('Select the candidate post source')
    model=os.getenv(MODEL_ENV if kind=='project' else WATCH_MODEL,'').strip()
    flag='BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED' if kind=='project' else 'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED'
    if db.get_bind().dialect.name!='postgresql' or not model or not ready(db,flag,[ASSESSMENT]):
        return {'available':False,'dispatch_authorized':False,'state':'ASSESSMENT_STORAGE_UNAVAILABLE','reason':'Configured assessment model and approved PostgreSQL storage required.'}
    store=AssessmentStore(db.get_bind());items=[];grants=[];counts={}
    receipt_scope=project_scope(sid,actor['id']) if kind=='project' else f"watchlist:{sid}:actor:{actor['id']}"
    for source in ids:
        if kind=='project':
            link=db.query(CampaignEvidence).filter_by(campaign_id=sid,result_id=int(source)).one_or_none()
            if not link or link.match_method=='WATCHLIST_ACCOUNT':raise PermissionError('Ordinary Project evidence required')
            status=current_project_status(db,actor,store,campaign_id=sid,result_id=source,model=model)
            key=status['input_key']
        else:
            e,resolver,channel=load_independent_watchlist_evidence(db,actor,sid,source)
            if e.monitoring_context.get('capture_relation')!=relation:raise PermissionError('Selected post source changed')
            status=prepare_independent_watchlist_assessment(db,actor,store,watchlist_id=sid,result_id=source,model=model)
            key=input_key(e,model,PROMPT_VERSION,resolver.rows,channel)
        state=status['state'];counts[state]=counts.get(state,0)+1
        item={'result_id':source,'state':state,'reuse_available':status.get('reuse_available') is True,
              **receipt_progress(store.latest(receipt_scope,source),key)}
        if data.get('status_only') is True and item['reuse_available']:
            projection=(current_project_advisory(db,actor,store,campaign_id=sid,result_ids=[source],model=model)['items'][0]
                        if kind=='project' else current_watchlist_handoff(db,actor,store,watchlist_id=sid,result_id=source,model=model))
            if projection.get('available') is True:
                assessment=projection['assessment']
                item['assessment_summary']={k:assessment.get(k) for k in ('relevance','relevance_dimensions','sentiment','categories','screening','verification_status','requires_human_review','candidate_identity','structured_geographic_scope')}
                item['advisory_only']=True
        items.append(item)
        if state in ('NOT_ASSESSED','INPUT_CHANGED'):
            grants.append({'actor_id':str(actor['id']), 'campaign_id' if kind=='project' else 'watchlist_id':str(sid),
                'result_id':source,'model':model,'revision':status['next_revision'],'input_key':key,'previous_run_id':status['previous_run_id']})
    if data.get('status_only') is True:
        return {'available':True,'state':'MANUAL_BATCH_STATUS','scope_id':str(sid),'relation':relation,
                'selected_result_ids':ids,'items':items,'counts':counts,
                'dispatch_authorized':False,'publication_authorized':False,'paid_provider_called':False}
    maximum=2*len(grants);caps=limits();remaining=None;blockers=[]
    unlimited=caps==UNLIMITED_LIMITS
    if not caps:blockers.append('Manual AI assessment is not enabled or its deployment allowance is not configured.')
    if not os.getenv('OPENAI_API_KEY','').strip():blockers.append('AI provider is not configured.')
    if caps and not unlimited:
        remaining=available_requests(db.connection(),caps)
        if maximum>remaining:blockers.append('Insufficient remaining development AI requests. Select fewer posts.')
    if kind=='project':
        try:require_project_transition(sid)
        except (PermissionError,ValueError):blockers.append('Coordinated Project hold required before paid assessment.')
        else:
            if db.query(AIAssessmentJob.id).filter_by(campaign_id=sid,state='PROCESSING').first():blockers.append('Legacy assessment still processing.')
            if not unlimited:
                from .activation_assessment import remaining_budget
                budget=remaining_budget(db,sid)
                if maximum>min(budget['available'],budget['per_run']):blockers.append('Project request allowance insufficient. Select fewer posts or configure the Project limit.')
    if any(x['state'] not in ('NOT_ASSESSED','INPUT_CHANGED','COMPATIBLE_SAVED_ASSESSMENT') for x in items):
        blockers.append('Selection contains an unresolved or quality-review assessment. Inspect those posts separately.')
    if maximum==0 and all(x['reuse_available'] for x in items):blockers.append('All selected assessments are already current; no new requests needed.')
    reason=' '.join(blockers)
    return {'available':True,'state':'MANUAL_BATCH_PREVIEW','scope_id':str(sid),'relation':relation,'selected_result_ids':ids,
            'items':items,'counts':counts,'approval_request':grants,'maximum_new_requests':maximum,'remaining_requests':remaining,
            'dispatch_authorized':bool(maximum and not blockers),'reason':reason,'blockers':blockers,'unlimited_development_requests':unlimited,'publication_authorized':False,'paid_provider_called':False}

def start(db,actor,kind,scope,data):
    if data.get('confirmed') is not True or data.get('status_only') is True:raise PermissionError('Explicit paid confirmation required')
    current=preview(db,actor,kind,scope,data)
    if not current.get('dispatch_authorized') or current.get('approval_request')!=data.get('approval_request') or current.get('maximum_new_requests')!=data.get('max_requests'):
        raise PermissionError(current.get('reason') or 'Selection changed; inspect again before confirming')
    return {'state':'DISPATCH_ACCEPTED' if kind=='project' else 'QUEUED','paid_provider_called':False,
            'publication_authorized':False,'dispatch_context':{'manual_batch':True,'kind':kind,'actor_id':str(actor['id']),
                'scope_id':str(identifier(scope)),'relation':current['relation'],'result_ids':current['selected_result_ids'],
                'grants':current['approval_request'],'max_requests':current['maximum_new_requests']}}

def dispatch(engine,context):
    import logging
    from .models import User
    from .assessment_lifecycle_v13 import AssessmentStore
    from .assessment_provider_v13 import configured_sender
    from .project_assessment_v13 import run_approved_project_assessment,current_project_status
    from .candidate_assessment_runner_v13 import run_approved_watchlist_assessment,prepare_independent_watchlist_assessment
    kind=context['kind'];sid=identifier(context['scope_id']);aid=identifier(context['actor_id'])
    try:
        with Session(engine) as db:
            user=db.get(User,aid)
            if not user:return
            current=preview(db,profile(db,user),kind,sid,{'result_ids':context['result_ids'],'relation':context['relation']})
            if not current.get('dispatch_authorized') or current['approval_request']!=context['grants'] or current['maximum_new_requests']!=context['max_requests']:return
        store=AssessmentStore(engine);model_env=MODEL_ENV if kind=='project' else WATCH_MODEL
        send=configured_sender(model_env);attempted=0
        def authorize(expected):
            # Trusted closure contains only grants reconstructed by the server.
            caps=limits()
            if not caps or expected not in context['grants'] or os.getenv(model_env,'').strip()!=expected['model']:return None
            with Session(engine) as db:
                user=db.get(User,aid)
                if not user or not administrator(profile(db,user)):return None
                if kind=='project':require_project_transition(sid)
            return caps
        for g in context['grants']:
            if attempted+2>context['max_requests'] or not authorize(g):break
            args=dict(actor_id=aid,result_id=g['result_id'],revision=g['revision'],expected_input_key=g['input_key'],
                      previous_run_id=g['previous_run_id'],confirmed=True,send=send,manual_authorizer=authorize)
            if kind=='project':result=run_approved_project_assessment(engine,store,campaign_id=sid,**args)
            else:result=run_approved_watchlist_assessment(engine,store,watchlist_id=sid,**args)
            attempted+=result['attempted_requests']
            if result['state']!='COMPLETE':break
            with Session(engine) as db:
                user=db.get(User,aid)
                if not user:break
                actor=profile(db,user)
                status=(current_project_status(db,actor,store,campaign_id=sid,result_id=g['result_id'],model=g['model']) if kind=='project'
                        else prepare_independent_watchlist_assessment(db,actor,store,watchlist_id=sid,result_id=g['result_id'],model=g['model']))
                if not status.get('reuse_available'):break
    except Exception:
        logging.getLogger(__name__).warning('Manual assessment batch stopped; inspect durable status before retrying')
