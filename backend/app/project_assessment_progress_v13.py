"""Read-only project coverage and interrupted assessment diagnostics.

Scan bounded evidence-link pages under an authorized creator principal.
Never reopen a claim, refund a reservation, or infer that no request was billed.
"""
import json
from collections import Counter
from datetime import datetime,timezone,timedelta
from sqlalchemy import func
from .access import has,allowed
from .models import MonitoringCampaign,CampaignEvidence
from .project_assessment_v13 import identifier,project_scope,current_project_status

def receipt_diagnostic(row,*,at=None):
    """Project only receipt state, never raw output or provider payload."""
    if not row or row.get('state') not in ('CLAIMED','HELD'):
        raise ValueError('Held or claimed run required')
    at=at or datetime.now(timezone.utc)
    try:
        created=datetime.fromisoformat(row['created_at'])
        stale=created.tzinfo is not None and at-created>timedelta(minutes=10)
    except (TypeError,ValueError,KeyError):
        stale=None
    try:
        raw=json.loads(row['result_json']) if row.get('result_json') else {}
        if not isinstance(raw,dict):raise ValueError('Invalid receipt')
        stages=raw.get('reserved_stages',[])
        if not isinstance(stages,list) or any(not isinstance(x,dict) for x in stages):raise ValueError('Invalid receipt')
        names=[x.get('stage') for x in stages]
        if names not in ([],['PRIMARY'],['PRIMARY','VERIFIER']):raise ValueError('Invalid stages')
        outcomes=[x.get('outcome') for x in stages]
        if any(x not in ('UNCONFIRMED','RESPONSE_RECEIVED','RESPONSE_ERROR') for x in outcomes):raise ValueError('Invalid outcome')
        if len(stages)==2 and outcomes[0]!='RESPONSE_RECEIVED':raise ValueError('Invalid stage order')
        if not stages:reason='NO_DURABLE_STAGE_RECEIPT'
        elif 'UNCONFIRMED' in outcomes:reason='PROVIDER_OUTCOME_UNCONFIRMED'
        elif 'RESPONSE_ERROR' in outcomes:reason='PROVIDER_RESPONSE_ERROR'
        else:reason='RESPONSE_RECEIPTS_WITHOUT_USABLE_ASSESSMENT'
        receipts=[{'stage':x['stage'],'outcome':x['outcome']} for x in stages]
    except (ValueError,TypeError,KeyError):
        reason='RECEIPT_REVIEW_REQUIRED';receipts=[]
    return {'run_id':row['run_id'],'revision':row['revision'],'state':row['state'],
            'diagnostic':reason,'claim_age_exceeds_ten_minutes':stale,
            'stage_receipts':receipts,'billing_outcome_verified':False,
            'worker_inactive_verified':False,'automatic_retry':False,'refund_authorized':False,
            'requires_operator_reconciliation':True,'publication_authorized':False}

def project_progress_page(db,actor,store,*,campaign_id,model,after_link_id=0,through_link_id=None,page_size=50):
    """Cursor-based inventory, not a transactionally frozen project snapshot.

    Count only authorized exact linked sources. Inaccessible/invalid evidence
    is not exposed or assumed negative. An upper link boundary prevents new
    links from extending a scan, but updates/deletions may change later pages.
    """
    cid=identifier(campaign_id)
    if type(page_size) is not int or not 1<=page_size<=100:raise ValueError('Choose 1–100 links per page')
    if type(after_link_id) is not int or after_link_id<0:raise ValueError('Invalid link cursor')
    if not isinstance(model,str) or not model.strip():raise ValueError('Configured model required')
    project=db.get(MonitoringCampaign,cid)
    if not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions') or not project or project.status in ('DELETED','ARCHIVED') or not allowed(actor,project) or str(project.created_by)!=str(actor['id']):
        raise PermissionError('Project creator context required')
    if through_link_id is None:
        if after_link_id:raise ValueError('Continue using original scan boundary')
        through_link_id=db.query(func.max(CampaignEvidence.id)).filter_by(campaign_id=cid).scalar() or 0
    if type(through_link_id) is not int or through_link_id<after_link_id:raise ValueError('Invalid scan boundary')
    links=db.query(CampaignEvidence).filter(CampaignEvidence.campaign_id==cid,
        CampaignEvidence.id>after_link_id,CampaignEvidence.id<=through_link_id).order_by(CampaignEvidence.id).limit(page_size+1).all()
    more=len(links)>page_size;links=links[:page_size]
    items=[];counts=Counter();excluded=0;invalid=0
    scope=project_scope(cid,actor['id'])
    for link in links:
        try:status=current_project_status(db,actor,store,campaign_id=cid,result_id=link.result_id,model=model)
        except PermissionError:
            excluded+=1;continue
        except ValueError:
            invalid+=1;continue
        item={'result_id':str(link.result_id),'state':status['state'],'reuse_available':status['reuse_available']}
        if status['state']=='RECONCILIATION_REQUIRED':
            row=store.latest(scope,str(link.result_id))
            if row and row['run_id']==status['previous_run_id'] and row['state'] in ('CLAIMED','HELD'):
                item['reconciliation']=receipt_diagnostic(row)
        items.append(item);counts[item['state']]+=1
    return {'contract':'BAWASLU_DEV1_PROJECT_PROGRESS_PAGE_V1','campaign_id':str(cid),
            'through_link_id':through_link_id,'next_after_link_id':links[-1].id if more else None,
            'scan_page_finished':not more,'authorized_sources_checked':len(items),
            'excluded_link_count':excluded,'invalid_input_count':invalid,
            'counts':dict(counts),'items':items,'complete_project_coverage':False,
            'snapshot_consistency':'NOT_TRANSACTIONALLY_FROZEN',
            'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}
