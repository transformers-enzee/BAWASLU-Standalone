"""Bridge explicit V1.3 batches to persisted ordinary assessment jobs.

Read-only selection and explicit dispatch only. The legacy queue is not
marked complete: downstream authoritative decisions are not yet adopted.
No automatic scheduler, publication, legacy fallback or new schema.
"""
from sqlalchemy.orm import Session
from sqlalchemy import text
from .access import has,allowed,profile
from .models import User,MonitoringCampaign,AIAssessmentJob
from .assessment_job_reconcile import pending_campaign_job_links
from .project_assessment_batch_v13 import project_coverage,run_approved_project_batch,selected_ids
from .project_assessment_v13 import identifier
from .project_assessment_routing_v13 import legacy_relevance_held

def pending_project_preview(db,actor,store,*,campaign_id,model,limit=20,after_link_id=0,result_ids=None):
    cid=identifier(campaign_id)
    if type(limit) is not int or not 1<=limit<=20:raise ValueError('Choose 1–20 queued sources')
    c=db.get(MonitoringCampaign,cid)
    if not c or c.status in ('DELETED','ARCHIVED') or not allowed(actor,c) or str(c.created_by)!=str(actor['id']) or not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions'):
        raise PermissionError('Project creator context required')
    if type(after_link_id) is not int or after_link_id<0:raise ValueError('Invalid queue cursor')
    if result_ids is not None:
        # Allow a deliberate representative saved-source selection rather than
        # forcing a pilot to consume unrelated earlier queued posts.
        ids=selected_ids(result_ids)
        if after_link_id or len(ids)>limit:raise ValueError('Exact source selection cannot use pagination or exceed the batch limit')
        links=pending_campaign_job_links(db,cid,limit=len(ids),result_ids=[int(x) for x in ids])
        if {str(x.result_id) for x in links}!=set(ids):raise ValueError('Selected saved sources are not all eligible pending Project evidence')
        more=False
    else:
        links=pending_campaign_job_links(db,cid,limit=limit+1,after_link_id=after_link_id)
        more=len(links)>limit;links=links[:limit]
        ids=[str(x.result_id) for x in links]
    coverage=project_coverage(db,actor,store,campaign_id=cid,result_ids=ids,model=model) if ids else {'items':[],'counts':{}}
    grants=[]
    for item in coverage['items']:
        if item['state'] in ('NOT_ASSESSED','INPUT_CHANGED'):
            grants.append({'actor_id':str(actor['id']),'campaign_id':str(cid),'result_id':item['result_id'],
                           'model':model,'revision':item['next_revision'],'input_key':item['input_key'],
                           'previous_run_id':item['previous_run_id']})
    return {'contract':'BAWASLU_DEV1_PROJECT_QUEUE_PREVIEW_V1','campaign_id':str(cid),
            'selected_count':len(ids),'items':coverage['items'],'counts':coverage['counts'],
            'next_after_link_id':links[-1].id if more else None,'selection_only':True,
            'selection_mode':'EXACT_SAVED_SOURCES' if result_ids is not None else 'PENDING_QUEUE_PAGE',
            'selected_result_ids':ids,'compatible_saved_count':sum(x['reuse_available'] is True for x in coverage['items']),
            'reconciliation_required_count':sum(x['state'] in ('RECONCILIATION_REQUIRED','QUALITY_REVIEW_REQUIRED') for x in coverage['items']),
            'approval_request':grants,'maximum_new_requests':2*len(grants),
            'legacy_relevance_held':legacy_relevance_held(cid),'queue_complete':False,
            'dispatch_authorized':False,'paid_provider_called':False,'publication_authorized':False}

def run_approved_queue_selection(source_engine,store,*,actor_id,campaign_id,grants,max_requests,confirmed,send):
    """Validate exact persisted pending jobs, then invoke the existing grant runner.

    Pending rows stay pending during transition. Repeating a current complete
    grant consumes zero requests. Older writers must be coordinated separately.
    """
    cid,aid=identifier(campaign_id),identifier(actor_id)
    if confirmed is not True:raise PermissionError('Explicit queue confirmation required')
    if not isinstance(grants,list) or any(not isinstance(g,dict) for g in grants):
        raise ValueError('Exact approved queue selection required')
    ids=selected_ids([g.get('result_id') for g in grants])
    with Session(source_engine) as db:
        user=db.get(User,aid)
        if not user:raise PermissionError('Assessment principal unavailable')
        actor=profile(db,user)
        c=db.get(MonitoringCampaign,cid)
        if not c or not allowed(actor,c) or str(c.created_by)!=str(aid) or not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions'):
            raise PermissionError('Project creator context required')
        pending={str(x.result_id) for x in pending_campaign_job_links(db,cid,limit=len(ids),result_ids=[int(x) for x in ids])}
        if pending!=set(ids):raise ValueError('Selected legacy queue changed or contains ineligible evidence')
    outcome=run_approved_project_batch(source_engine,store,actor_id=aid,campaign_id=cid,grants=grants,
                                       max_requests=max_requests,confirmed=True,send=send,require_pending_job=True)
    return {**outcome,'queue_selection_validated':True,'legacy_queue_modified':False,
            'authoritative_classification_written':False,'automatic_worker_activated':False}


def project_monitoring_counts(db,cid,scope):
    """Entire Project receipt counts, not a current compatibility or accuracy certification.
    A single aggregate query never invokes a model, creates a job or changes evidence.
    Legacy job state and central receipt state are separate; do not sum them.
    """
    row=db.execute(text("""
        WITH sources AS (
          SELECT DISTINCT result_id FROM campaign_evidence
          WHERE campaign_id=:cid AND match_method!='WATCHLIST_ACCOUNT'
        ), latest AS (
          SELECT source_id,state,ROW_NUMBER() OVER(PARTITION BY source_id ORDER BY revision DESC) AS rn
          FROM dev1_v13_assessment_runs WHERE scope_id=:scope
        )
        SELECT COUNT(*) AS total,
          COALESCE(SUM(CASE WHEN j.state='PENDING' THEN 1 ELSE 0 END),0) AS queued,
          COALESCE(SUM(CASE WHEN j.state='PROCESSING' THEN 1 ELSE 0 END),0) AS legacy_processing,
          COALESCE(SUM(CASE WHEN j.id IS NULL AND l.source_id IS NULL THEN 1 ELSE 0 END),0) AS no_queue_or_receipt,
          COALESCE(SUM(CASE WHEN l.state='COMPLETE' THEN 1 ELSE 0 END),0) AS saved_central_receipts,
          COALESCE(SUM(CASE WHEN l.source_id IS NOT NULL AND l.state!='COMPLETE' THEN 1 ELSE 0 END),0) AS central_review_required
        FROM sources s
        LEFT JOIN ai_assessment_jobs j ON j.campaign_id=:cid AND j.result_id=s.result_id
        LEFT JOIN latest l ON l.source_id=CAST(s.result_id AS TEXT) AND l.rn=1
    """),{'cid':cid,'scope':scope}).mappings().one()
    return {key:int(value or 0) for key,value in row.items()}

def sample_catalog(db,actor,project,after=0):
    from .models import CampaignEvidence,SocialListeningResult
    from .socialcrawl import _result_in_scope
    from .project_assessment_routing_v13 import manual_assessment_mode,require_project_transition
    if type(after) is not int or after<0:raise ValueError('Invalid sample cursor')
    region={'geographic_scope':'Regency/City' if project.regency_city else 'Province' if project.province else 'Nationwide',
            'province':project.province,'regency_city':project.regency_city,'status':'Active'}
    rows=(db.query(CampaignEvidence,SocialListeningResult,AIAssessmentJob)
        .join(SocialListeningResult,CampaignEvidence.result_id==SocialListeningResult.id)
        .outerjoin(AIAssessmentJob,(AIAssessmentJob.campaign_id==CampaignEvidence.campaign_id)&(AIAssessmentJob.result_id==CampaignEvidence.result_id))
        .filter(CampaignEvidence.campaign_id==project.id,CampaignEvidence.match_method!='WATCHLIST_ACCOUNT',
                CampaignEvidence.id>after).order_by(CampaignEvidence.id).limit(101).all())
    items=[]
    for link,source,job in rows[:100]:
        if not (source.text_content or '').strip() or not _result_in_scope(db,actor,source) or not _result_in_scope(db,region,source):continue
        items.append({'result_id':str(source.id),'platform':source.platform,'published_at':source.published_at,
                      'excerpt':source.text_content[:500],'queue_state':job.state if job else 'NOT_ENROLLED'})
    can_enroll=False
    if manual_assessment_mode() and has(actor,'administration'):
        try:require_project_transition(project.id);can_enroll=True
        except (PermissionError,ValueError):pass
    return {'available':True,'campaign_id':str(project.id),'items':items,'next_after_link_id':rows[99][0].id if len(rows)>100 else None,
            'can_enroll_selected':can_enroll,'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}

def enroll_selected_project_sources(db,actor,project,data):
    """Manual-only reconciliation. No paid calls; never mutate an uncoordinated scope."""
    from .project_assessment_routing_v13 import manual_assessment_mode,require_project_transition
    from .project_assessment_v13 import load_project_evidence
    from .assessment_job_reconcile import enqueue_scoped_jobs
    from .models import CampaignEvidence
    if not manual_assessment_mode() or not has(actor,'administration') or data.get('confirmed') is not True:
        raise PermissionError('Manual development mode, administrator and explicit enrollment confirmation required')
    require_project_transition(project.id)
    ids=selected_ids(data.get('result_ids'))
    if db.query(AIAssessmentJob.id).filter_by(campaign_id=project.id,state='PROCESSING').first():
        raise PermissionError('Legacy assessment still processing; reconcile before enrollment')
    # Validate every selection before the first write. Never add account-only
    # evidence to the Project queue, or create jobs for unauthorized sources.
    for sid in ids:
        link=db.query(CampaignEvidence).filter_by(campaign_id=project.id,result_id=int(sid)).one_or_none()
        if not link or link.match_method=='WATCHLIST_ACCOUNT':raise PermissionError('Ordinary Project evidence required')
        load_project_evidence(db,actor,project.id,sid)
    created=enqueue_scoped_jobs(db,project.id,[int(sid) for sid in ids])
    return {'available':True,'campaign_id':str(project.id),'created_pending_jobs':created,'selected_count':len(ids),
            'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}

def project_queue_action(db,actor,campaign_id,data):
    """Free authenticated project readiness; never execute an approved request."""
    if isinstance(data,dict) and data.get('manual_batch') is True:
        from .manual_assessment_batch_v13 import preview
        return preview(db,actor,'project',campaign_id,data)
    import os
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .assessment_lifecycle_v13 import AssessmentStore
    from .project_assessment_v13 import MODEL_ENV
    from .project_assessment_routing_v13 import manual_assessment_mode
    cid=identifier(campaign_id)
    c=db.get(MonitoringCampaign,cid)
    if not c or c.status in ('DELETED','ARCHIVED') or not allowed(actor,c) or str(c.created_by)!=str(actor['id']) or not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions'):
        raise PermissionError('Project creator context required')
    if not isinstance(data,dict):raise ValueError('Invalid queue preview')
    model=os.getenv(MODEL_ENV,'').strip()
    if db.get_bind().dialect.name!='postgresql' or not model or not ready(db,'BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        return {'available':False,'campaign_id':str(cid),'state':'PROJECT_ASSESSMENT_READ_UNAVAILABLE','paid_provider_called':False,'dispatch_authorized':False}
    if data.get('sample_catalog') is True:
        return sample_catalog(db,actor,c,data.get('after_link_id',0))
    if data.get('enroll_selected') is True:
        return enroll_selected_project_sources(db,actor,c,data)
    if data.get('saved_advisory') is True:
        from .project_assessment_batch_v13 import current_project_advisory
        return {**current_project_advisory(db,actor,AssessmentStore(db.get_bind()),campaign_id=cid,result_ids=data.get('result_ids'),model=model),'available':True}
    if data.get('monitoring_summary') is True:
        from .project_assessment_v13 import project_scope
        return {'available':True,'campaign_id':str(cid),'monitoring_counts':project_monitoring_counts(db,cid,project_scope(cid,actor['id'])),
                'legacy_relevance_held':legacy_relevance_held(cid),'current_compatibility_verified':False,'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}
    result=pending_project_preview(db,actor,AssessmentStore(db.get_bind()),campaign_id=cid,model=model,
                                    limit=data.get('limit',20),after_link_id=data.get('after_link_id',0),
                                    result_ids=data.get('result_ids'))
    from .project_assessment_dispatch_v13 import batch_start_allowed
    return {**result,'available':True,'model':model,
            'manual_assessment_mode':manual_assessment_mode() and has(actor,'administration'),
            'approved_batch_start_available':batch_start_allowed(actor,cid,result['approval_request'],result['maximum_new_requests'])}
