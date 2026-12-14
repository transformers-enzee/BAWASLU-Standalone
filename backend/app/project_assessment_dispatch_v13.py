"""Explicit approved project queue dispatch from the authenticated application.

No default activation, recurring scheduler, client-supplied provider, or
authoritative assessment writes. Durable individual run claims fence repeats.
"""
import json
import logging
import os
from sqlalchemy.orm import Session
from .project_assessment_v13 import identifier,MODEL_ENV,EXECUTION_ENV,APPROVAL_ENV,project_grant_approved,configured_project_grant
from .project_assessment_routing_v13 import require_project_transition
HTTP_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_HTTP_START_ENABLED'
READ_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED'

def batch_start_allowed(actor,cid,grants,max_requests):
    from .access import has
    if os.getenv(HTTP_ENV,'').lower()!='true' or os.getenv(READ_ENV,'').lower()!='true' or os.getenv(EXECUTION_ENV,'').lower()!='true':return False
    model=os.getenv(MODEL_ENV,'').strip()
    if not model or not os.getenv('OPENAI_API_KEY','').strip():return False
    if not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions'):return False
    if not isinstance(grants,list) or not 1<=len(grants)<=20 or type(max_requests) is not int or max_requests!=2*len(grants):return False
    try:
        require_project_transition(cid)
        configured=json.loads(os.getenv(APPROVAL_ENV,''))
        if configured_project_grant(configured,cid)!=grants:return False
        return all(isinstance(g,dict) and g.get('actor_id')==str(actor['id']) and
                   g.get('campaign_id')==str(cid) and g.get('model')==model and
                   project_grant_approved(grants,g) for g in grants)
    except (ValueError,TypeError,PermissionError,KeyError):return False

def start_action(db,actor,campaign_id,data):
    if isinstance(data,dict) and data.get('manual_batch') is True:
        from .manual_assessment_batch_v13 import start
        return start(db,actor,'project',campaign_id,data)
    from .project_assessment_queue_v13 import project_queue_action
    cid=identifier(campaign_id)
    if not isinstance(data,dict) or data.get('confirmed') is not True:
        raise PermissionError('Explicit paid confirmation required')
    # Recompute exact selected page; do not trust arbitrary client grant lists.
    current=project_queue_action(db,actor,cid,{'after_link_id':data.get('after_link_id',0),
        'limit':data.get('limit',20),'result_ids':data.get('result_ids')})
    grants=data.get('approval_request');budget=data.get('max_requests')
    if current.get('available') is not True or current.get('approval_request')!=grants or current.get('maximum_new_requests')!=budget or not batch_start_allowed(actor,cid,grants,budget):
        raise PermissionError('Current exact approved batch and explicit confirmation required')
    from .activation_assessment import remaining_budget
    from .models import AIAssessmentJob
    if db.query(AIAssessmentJob.id).filter_by(campaign_id=cid,state='PROCESSING').first():raise PermissionError('Legacy assessment still processing')
    remaining=remaining_budget(db,cid)
    if budget>min(remaining['available'],remaining['per_run']):raise PermissionError('Insufficient approved request capacity')
    return {'state':'DISPATCH_ACCEPTED','campaign_id':str(cid),'selected_count':len(grants),
            'maximum_new_requests':budget,'paid_provider_called':False,'publication_authorized':False,
            'dispatch_context':{'actor_id':str(actor['id']),'campaign_id':str(cid),'grants':grants,'max_requests':budget}}

def dispatch(engine,context):
    """Reauthorize the saved principal and exact grants; never retry on error."""
    if context.get('manual_batch') is True:
        from .manual_assessment_batch_v13 import dispatch as manual_dispatch
        return manual_dispatch(engine,context)
    from .models import User
    from .access import profile
    from .assessment_lifecycle_v13 import AssessmentStore
    from .assessment_provider_v13 import configured_sender
    from .project_assessment_queue_v13 import run_approved_queue_selection
    try:
        aid,cid=identifier(context['actor_id']),identifier(context['campaign_id'])
        with Session(engine) as db:
            user=db.get(User,aid)
            if not user or not batch_start_allowed(profile(db,user),cid,context['grants'],context['max_requests']):return
        return run_approved_queue_selection(engine,AssessmentStore(engine),actor_id=aid,campaign_id=cid,
            grants=context['grants'],max_requests=context['max_requests'],confirmed=True,send=configured_sender(MODEL_ENV))
    except Exception:
        logging.getLogger(__name__).warning('Central project assessment dispatch stopped; inspect durable readiness before retry')
