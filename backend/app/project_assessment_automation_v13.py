"""Controlled one-shot assessment automation, not a production scheduler.

Only existing deployment-approved exact Project grants may be processed. This
operator can be invoked by an independently authorized development scheduler
later; it does not create approvals, retry, publish or activate legacy cutover.
"""
import argparse
import json
import os
from .project_assessment_v13 import APPROVAL_ENV,MODEL_ENV,EXECUTION_ENV,configured_project_grant,project_grant_approved
from .project_assessment_routing_v13 import require_project_transition

AUTOMATION_ENV='BAWASLU_DEV1_CONTROLLED_ASSESSMENT_AUTOMATION_ENABLED'

def approved_plan(configured,model,max_requests):
    if not model or type(max_requests) is not int or max_requests<1:
        raise ValueError('Explicit model and positive request allowance required')
    if isinstance(configured,dict) and 'campaign_id' not in configured:
        groups=list(configured.values())
    else:
        groups=[configured if isinstance(configured,list) else [configured]]
    if not 1<=len(groups)<=2:raise ValueError('Select one or two exact approved batches')
    plan=[];seen=set()
    for group in groups:
        if not isinstance(group,list) or not 1<=len(group)<=20 or any(not isinstance(g,dict) for g in group):
            raise ValueError('Exact approved batch required')
        first=group[0];cid=first.get('campaign_id');aid=first.get('actor_id')
        if cid in seen or configured_project_grant(configured,cid)!=group:
            raise PermissionError('Invalid or duplicate Project approval')
        if not all(g.get('actor_id')==aid and g.get('campaign_id')==cid and g.get('model')==model and project_grant_approved(configured,g) for g in group):
            raise PermissionError('Mixed or incompatible approved batch')
        seen.add(cid);plan.append({'actor_id':aid,'campaign_id':cid,'grants':group,'max_requests':2*len(group)})
    if sum(x['max_requests'] for x in plan)>max_requests:
        raise PermissionError('Combined worst-case request allowance exceeded')
    return plan

def preview(*,max_requests):
    """Inspect configured exact grants and transition holds without any provider or DB access."""
    plan=approved_plan(json.loads(os.getenv(APPROVAL_ENV,'')),os.getenv(MODEL_ENV,'').strip(),max_requests)
    for batch in plan:require_project_transition(batch['campaign_id'])
    return {'configured_batches':len(plan),'selected_sources':sum(len(b['grants']) for b in plan),
            'maximum_new_requests':sum(b['max_requests'] for b in plan),
            'automation_enabled':os.getenv(AUTOMATION_ENV)=='true' and os.getenv(EXECUTION_ENV)=='true',
            'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}

def execute(engine,*,max_requests,confirmed,send=None):
    from .assessment_lifecycle_v13 import AssessmentStore
    from .assessment_provider_v13 import configured_sender
    from .project_assessment_queue_v13 import run_approved_queue_selection
    if confirmed is not True or os.getenv(AUTOMATION_ENV)!='true' or os.getenv(EXECUTION_ENV)!='true':
        raise PermissionError('Controlled automation disabled or unconfirmed')
    raw=os.getenv(APPROVAL_ENV,'');model=os.getenv(MODEL_ENV,'').strip()
    plan=approved_plan(json.loads(raw),model,max_requests)
    for batch in plan:require_project_transition(batch['campaign_id'])
    sender=send if send is not None else configured_sender(MODEL_ENV)
    store=AssessmentStore(engine);outcomes=[];attempted=0
    for batch in plan:
        if os.getenv(AUTOMATION_ENV)!='true' or os.getenv(EXECUTION_ENV)!='true' or os.getenv(APPROVAL_ENV,'')!=raw or os.getenv(MODEL_ENV,'').strip()!=model:
            break
        # Runner revalidates principal, exact revisions, pending links, legacy
        # holds, per-project allowance and reserves each provider attempt durably.
        result=run_approved_queue_selection(engine,store,**batch,confirmed=True,send=sender)
        outcomes.append(result);attempted+=result['attempted_requests']
        if result['exit_reason']!='SELECTION_PROCESSED' or result['processed_count']!=len(batch['grants']):
            break
    return {'planned_batches':len(plan),'processed_batches':len(outcomes),'attempted_requests':attempted,
            'outcomes':outcomes,'automatic_retry':False,'publication_authorized':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--max-requests',required=True,type=int)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--confirm-paid',action='store_true')
    mode.add_argument('--preview',action='store_true')
    args=p.parse_args()
    try:
        if args.preview:result=preview(max_requests=args.max_requests)
        else:
            from .db import engine
            result=execute(engine,max_requests=args.max_requests,confirmed=True)
        print(json.dumps(result,ensure_ascii=False))
    except (PermissionError,ValueError,TypeError) as exc:p.exit(2,'Execution stopped; inspect durable receipts. '+type(exc).__name__+'\n')

if __name__=='__main__':main()
