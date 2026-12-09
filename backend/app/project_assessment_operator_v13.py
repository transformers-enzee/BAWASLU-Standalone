"""Explicit deployment-operator command for an approved project queue batch.

Example: python -m app.project_assessment_operator_v13 --actor-id 1
 --campaign-id 2 --max-requests 4 --confirm-paid
No automatic scheduler. Environment approval must be the exact server-generated
grant list, not an arbitrary user-supplied document. Never print secrets.
"""
import argparse
import json
import os
from .project_assessment_v13 import APPROVAL_ENV,MODEL_ENV

def execute(engine,*,actor_id,campaign_id,max_requests,confirmed):
    from .assessment_lifecycle_v13 import AssessmentStore
    from .assessment_provider_v13 import configured_sender
    from .project_assessment_queue_v13 import run_approved_queue_selection
    if confirmed is not True:raise PermissionError('Explicit paid execution confirmation required')
    try:grants=json.loads(os.getenv(APPROVAL_ENV,''))
    except (ValueError,TypeError):raise ValueError('Exact configured grant list required') from None
    if not isinstance(grants,list) or not grants:raise ValueError('Exact configured grant list required')
    return run_approved_queue_selection(engine,AssessmentStore(engine),actor_id=actor_id,campaign_id=campaign_id,
        grants=grants,max_requests=max_requests,confirmed=True,send=configured_sender(MODEL_ENV))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--actor-id',required=True,type=int)
    parser.add_argument('--campaign-id',required=True,type=int)
    parser.add_argument('--max-requests',required=True,type=int)
    parser.add_argument('--confirm-paid',action='store_true')
    args=parser.parse_args()
    if not args.confirm_paid:parser.error('Explicit --confirm-paid required; no request sent')
    from .db import engine
    try:result=execute(engine,actor_id=args.actor_id,campaign_id=args.campaign_id,max_requests=args.max_requests,confirmed=True)
    except (PermissionError,ValueError) as exc:
        parser.exit(2,'Execution rejected or interrupted; inspect readiness and durable receipts before any retry. '+type(exc).__name__+'\n')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
