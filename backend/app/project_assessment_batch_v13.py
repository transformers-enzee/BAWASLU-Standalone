"""Internal explicit batch assessment and read-only project coverage.

No automatic scheduler or endpoint. Durable individual run receipts are the
source of progress; local batch summaries do not imply complete project coverage.
"""
import json
import os
from collections import Counter
from sqlalchemy.orm import Session
from .models import User,AIAssessmentJob
from .access import profile
from .assessment_lifecycle_v13 import AssessmentStore
from .project_assessment_v13 import (
    identifier,project_scope,current_project_status,project_grant_approved,
    run_approved_project_assessment,MODEL_ENV,EXECUTION_ENV,APPROVAL_ENV,configured_project_grant)
from .project_assessment_routing_v13 import require_project_transition

def selected_ids(values):
    if not isinstance(values,list) or not 1<=len(values)<=20:raise ValueError('Select 1–20 saved captures for the pilot')
    ids=[str(identifier(v)) for v in values]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate selected source')
    return ids

def project_coverage(db,actor,store,*,campaign_id,result_ids,model):
    ids=selected_ids(result_ids)
    items=[{'result_id':sid,**current_project_status(db,actor,store,campaign_id=campaign_id,result_id=sid,model=model)}
           for sid in ids]
    count=sum(x['reuse_available'] is True for x in items)
    return {'contract':'BAWASLU_DEV1_PROJECT_ASSESSMENT_COVERAGE_V1',
            'campaign_id':str(identifier(campaign_id)),'items':items,
            'counts':dict(Counter(x['state'] for x in items)),
            'selected_count':len(items),'compatible_count':count,'unresolved_count':len(items)-count,
            'complete_project_coverage':False,'paid_provider_called':False,
            'dispatch_authorized':False,'publication_authorized':False}

def current_project_advisory(db,actor,store,*,campaign_id,result_ids,model):
    """Exact same-actor saved project assessment projection for Dev2/3."""
    coverage=project_coverage(db,actor,store,campaign_id=campaign_id,result_ids=result_ids,model=model)
    scope=project_scope(campaign_id,actor['id']);items=[]
    fields=('source_id','source_digest','provenance','model','prompt_version','verification_status',
            'categories','screening','fields','relevance','relevance_dimensions','candidate_identity','incident_context',
            'differences','review_reasons','requires_human_review','sentiment','issue_classification',
            'structured_geographic_scope','output_quality')
    for status in coverage['items']:
        item={'result_id':status['result_id'],'state':status['state'],'available':False}
        if status['reuse_available']:
            row=store.latest(scope,status['result_id'])
            if row and row['state']=='COMPLETE' and row['run_id']==status['previous_run_id'] and row['revision']==status['revision'] and row['input_key']==status['input_key']:
                saved=json.loads(row['result_json']);a=saved['shadow']['assessment']
                item.update(state='ADVISORY_ONLY',available=True,run_id=row['run_id'],revision=row['revision'],
                            assessment={k:a.get(k) for k in fields},handoff=saved['handoff'])
            else:item['state']='RECONCILIATION_REQUIRED'
        items.append({**item,'publication_authorized':False,'legal_violation_confirmed':False,
                      'eligible_for_reviewed_statistics':False,'automatic_dispatch':False})
    return {'contract':'BAWASLU_DEV1_PROJECT_ADVISORY_BATCH_V1','campaign_id':coverage['campaign_id'],
            'items':items,'counts':dict(Counter(x['state'] for x in items)),
            'all_current':all(x['available'] for x in items),'publication_authorized':False,
            'eligible_for_reviewed_statistics':False,'automatic_dispatch':False,'paid_provider_called':False}

def run_approved_project_batch(source_engine,store,*,actor_id,campaign_id,grants,max_requests,confirmed,send,require_pending_job=False):
    """Preflight the complete approved list before dispatch; stop on uncertainty.

    At most two attempts per new source. A repeat uses the durable exact
    completed revision. No new grants are inferred, no legacy queue updates.
    """
    from .activation_assessment import remaining_budget
    aid,cid=identifier(actor_id),identifier(campaign_id)
    if confirmed is not True or not callable(send):raise PermissionError('Explicit batch confirmation required')
    if not isinstance(store,AssessmentStore) or any(e.dialect.name!='postgresql' for e in (source_engine,store.engine)):
        raise PermissionError('Approved PostgreSQL storage required')
    if type(max_requests) is not int or max_requests<0:raise ValueError('Explicit nonnegative batch request budget required')
    if not isinstance(grants,list) or not 1<=len(grants)<=20 or any(not isinstance(g,dict) for g in grants):
        raise ValueError('Exact project grant list required')
    model=os.getenv(MODEL_ENV,'').strip()
    def check_config():
        require_project_transition(cid)
        try:configured=json.loads(os.getenv(APPROVAL_ENV,''))
        except (TypeError,ValueError):raise PermissionError('Exact batch approval required') from None
        if os.getenv(EXECUTION_ENV,'').lower()!='true' or not model or os.getenv(MODEL_ENV,'').strip()!=model or configured_project_grant(configured,cid)!=grants:
            raise PermissionError('Exact batch approval required')
        for g in grants:
            if g.get('actor_id')!=str(aid) or g.get('campaign_id')!=str(cid) or g.get('model')!=model or not project_grant_approved(grants,g):
                raise PermissionError('Invalid project batch grant')
    check_config()
    ids=selected_ids([g['result_id'] for g in grants])
    scope=project_scope(cid,aid)
    with Session(source_engine) as db:
        user=db.get(User,aid)
        if not user:raise PermissionError('Assessment principal unavailable')
        if db.query(AIAssessmentJob.id).filter_by(campaign_id=cid,state='PROCESSING').first():
            raise PermissionError('Legacy assessment still processing')
        coverage=project_coverage(db,profile(db,user),store,campaign_id=cid,result_ids=ids,model=model)
        pending=0
        for g,status in zip(grants,coverage['items']):
            if status['input_key']!=g['input_key']:raise ValueError('Batch source inputs changed')
            if status['reuse_available']:
                row=store.latest(scope,g['result_id'])
                if not row or row['run_id']!=status['previous_run_id'] or row['revision']!=g['revision'] or row['previous_run_id']!=g['previous_run_id']:
                    raise ValueError('Batch saved revision changed')
            elif status['state'] in ('NOT_ASSESSED','INPUT_CHANGED') and status['next_revision']==g['revision'] and status['previous_run_id']==g['previous_run_id']:
                pending+=1
            else:raise ValueError('Batch contains held, stale or unapproved revision')
        budget=remaining_budget(db,cid)
        if 2*pending>min(max_requests,budget['available'],budget['per_run']):
            raise PermissionError('Batch capacity must cover two requests per new assessment')
    items=[];attempted=0;exit_reason='SELECTION_PROCESSED'
    for g in grants:
        check_config()
        # The single-source adapter rechecks grant, fresh source, claim and
        # shared quotas immediately before each actual stage.
        try:
            result=run_approved_project_assessment(source_engine,store,actor_id=aid,campaign_id=cid,
                result_id=g['result_id'],revision=g['revision'],expected_input_key=g['input_key'],
                previous_run_id=g['previous_run_id'],confirmed=True,send=send,require_pending_job=require_pending_job)
        except (PermissionError,ValueError):
            exit_reason='INPUT_OR_AUTHORIZATION_CHANGED'
            break
        attempted+=result['attempted_requests']
        with Session(source_engine) as db:
            status=current_project_status(db,profile(db,db.get(User,aid)),store,campaign_id=cid,
                result_id=g['result_id'],model=model)
        items.append({'result_id':g['result_id'],**result,'readiness_state':status['state']})
        if result['state']!='COMPLETE' or not status['reuse_available']:
            exit_reason='RECONCILIATION_OR_QUALITY_REVIEW_REQUIRED'
            break
    return {'contract':'BAWASLU_DEV1_PROJECT_APPROVED_BATCH_V1','selected_count':len(grants),
            'processed_count':len(items),'unprocessed_result_ids':ids[len(items):],
            'items':items,'attempted_requests':attempted,'exit_reason':exit_reason,
            'complete_project_coverage':False,'publication_authorized':False,
            'automatic_retry':False,'legacy_fallback':False}
