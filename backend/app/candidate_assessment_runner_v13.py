"""Explicit candidate-only pilot integration; never invoked by scheduler or API."""
from .assessment_v13_pilot import pilot_selected,run_shadow
from .candidate_evidence_v13 import load_candidate_only_evidence
from .intelligence_assessment_v13 import PROMPT_VERSION
from .assessment_lifecycle_v13 import input_key

def run_authorized_candidate_pilot(db,actor,store,env,*,campaign_id,result_id,revision,
                                   model,send,previous_run_id=None):
    """Require existing authorized source, exact pilot target, and separate store.

    No live caller is registered. The store must be independently verified and
    provisioned; environment flags alone are not proof of database isolation.
    The existing campaign quota reservation is invoked per provider attempt.
    """
    if not pilot_selected(env,campaign_id,result_id,result_id,False,None):
        raise PermissionError('Explicit isolated pilot scope required')
    if actor.get('permissions',{}).get('review_ai_suggestions') is not True:
        raise PermissionError('Assessment permission required')
    evidence,resolver,channel=load_candidate_only_evidence(db,actor,campaign_id,result_id)
    # Only exact campaign creator context is accepted by the loader.
    scope=f"campaign:{int(campaign_id)}:actor:{actor['id']}"
    key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
    row,claimed=store.claim(scope,evidence.source_id,revision,key,previous_run_id)
    if not claimed:
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],
                'attempted_requests':0,'reused':row['state']=='COMPLETE','replayed':False}
    from .auto_relevance import reserve_automatic_ai_request
    # The read-only source snapshot must not leave a pending transaction open
    # across the provider call. Quota reservation maintains its own commits.
    shadow=run_shadow(evidence,model=model,
        reserve=lambda:reserve_automatic_ai_request(db,int(campaign_id)),
        send=send,request_capacity=2,candidate_resolver=resolver,channel=channel)
    shadow['source_text_scope']='CANDIDATE_CHANNEL_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False}


def run_independent_watchlist_fixture(db,actor,store,*,watchlist_id,result_id,revision,
                                      model,send,previous_run_id=None):
    """Offline D1.2 integration contract; not a production dispatch route.

    Both source and assessment stores must be distinct in-memory SQLite engines.
    The injected fixture responder is used by offline tests only. Production
    execution requires independently approved storage and quota reservation.
    """
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .assessment_lifecycle_v13 import AssessmentStore
    source_engine=db.get_bind()
    if not isinstance(store,AssessmentStore):
        raise PermissionError('Explicit isolated fixture assessment store required')
    engines=(source_engine,store.engine)
    if source_engine is store.engine or any(
        engine.dialect.name!='sqlite' or engine.url.database!=':memory:' for engine in engines):
        raise PermissionError('Distinct in-memory fixture databases required')
    if not callable(send) or not model:raise ValueError('Fixture model and responder required')
    evidence,resolver,channel=load_independent_watchlist_evidence(db,actor,watchlist_id,result_id)
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
    row,claimed=store.claim(scope,evidence.source_id,revision,key,previous_run_id)
    if not claimed:
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],
                'attempted_requests':0,'reused':row['state']=='COMPLETE',
                'replayed':False,'publication_authorized':False}
    # The offline fixture has a maximum of two injected responses: one primary
    # and one independent verifier. Never call the legacy campaign quota/queue.
    shadow=run_shadow(evidence,model=model,reserve=lambda:True,
        send=send,request_capacity=2,candidate_resolver=resolver,channel=channel,force_verification=manual_authorizer is not None)
    shadow['source_text_scope']='INDEPENDENT_WATCHLIST_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False,
            'publication_authorized':False}


def prepare_independent_watchlist_assessment(db,actor,store,*,watchlist_id,result_id,model):
    """Read-only exact-input readiness; no claim, quota reservation or dispatch.

    Same actor, candidate, evidence, source scope, registry, model and prompt
    are required. A pending/held latest row must be reconciled, not replayed.
    Returns no raw source, private resolver, model response or other actor data.
    """
    import hashlib,json
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    if not isinstance(model,str) or not model.strip():
        raise ValueError('Configured assessment model required')
    evidence,resolver,channel=load_independent_watchlist_evidence(db,actor,watchlist_id,result_id)
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
    row=store.latest(scope,evidence.source_id)
    result={'state':'NOT_ASSESSED','reuse_available':False,'next_revision':1,
            'previous_run_id':None,'paid_provider_called':False,
            'publication_authorized':False,'dispatch_authorized':False,
            'capture_text_truncated':bool(evidence.monitoring_context.get('capture_text_truncated'))}
    from .intelligence_assessment_v13 import source_assessment_profile
    from .relevance_v13 import normalize_scope
    result['assessment_profile']=source_assessment_profile(normalize_scope(evidence.monitoring_context),resolver,channel)
    if not row:return result
    result.update(next_revision=None,previous_run_id=row['run_id'])
    if row['state']!='COMPLETE':
        return {**result,'state':'RECONCILIATION_REQUIRED'}
    if row['input_key']!=key:
        return {**result,'state':'INPUT_CHANGED','next_revision':row['revision']+1}
    try:
        saved=json.loads(row['result_json'])
        assessment=saved['shadow']['assessment']
        handoff=saved['handoff']
        valid=(assessment['source_id']==evidence.source_id and
               assessment['source_digest']==hashlib.sha256(evidence.text.encode()).hexdigest() and
               assessment['model']==model and assessment['prompt_version']==PROMPT_VERSION and
               assessment['publication_authorized'] is False and
               handoff['publication_authorized'] is False and
               assessment.get('verification_status')!='ERROR' and handoff.get('status')=='ADVISORY_ONLY')
    except (TypeError,ValueError,KeyError,AttributeError):valid=False
    if not valid:return {**result,'state':'RECONCILIATION_REQUIRED'}
    if assessment.get('output_quality')=='FORMAT_REVIEW_REQUIRED':
        return {**result,'state':'QUALITY_REVIEW_REQUIRED','format_diagnostics':assessment.get('format_diagnostics',{})}
    return {**result,'state':'COMPATIBLE_SAVED_ASSESSMENT','reuse_available':True,'revision':row['revision']}


def independent_assessment_status(db,actor,watchlist_id,data):
    """Gated read-only API; model is controlled by deployment configuration."""
    import os
    from .access import has
    from .watchlist_independent import authorized_candidate
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .assessment_lifecycle_v13 import AssessmentStore
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    authorized_candidate(db,actor,watchlist_id)
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    if not model or not ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        return {'available':False,'state':'COORDINATED_ACTIVATION_REQUIRED',
                'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}
    if not isinstance(data,dict) or not str(data.get('result_id') or '').isdigit():
        raise ValueError('Select saved candidate evidence')
    result=prepare_independent_watchlist_assessment(db,actor,AssessmentStore(db.get_bind()),
        watchlist_id=watchlist_id,result_id=data['result_id'],model=model)
    return {'available':True,**result}


def independent_assessment_batch_status(db,actor,watchlist_id,data):
    """Explicitly selected saved captures, read-only; no claim or provider dispatch."""
    import os
    from .access import has
    from .watchlist_independent import authorized_candidate
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .assessment_lifecycle_v13 import AssessmentStore
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    authorized_candidate(db,actor,watchlist_id)
    ids=data.get('result_ids') if isinstance(data,dict) else None
    if not isinstance(ids,list) or not 1<=len(ids)<=20:
        raise ValueError('Select 1–20 saved captures')
    normalized=[]
    for value in ids:
        if isinstance(value,bool) or not isinstance(value,(int,str)) or not str(value).isascii() or not str(value).isdigit() or not 1<=int(value)<=2147483647:
            raise ValueError('Invalid saved capture ID')
        key=str(int(value))
        if key in normalized:raise ValueError('Duplicate selected capture')
        normalized.append(key)
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    if not model or not ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        return {'available':False,'state':'COORDINATED_ACTIVATION_REQUIRED','items':[],
                'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}
    store=AssessmentStore(db.get_bind())
    items=[]
    for source in normalized:
        # Fail closed for the entire selection if any source is unauthorized;
        # no cross-actor or cross-candidate readiness information is returned.
        status=prepare_independent_watchlist_assessment(db,actor,store,
            watchlist_id=watchlist_id,result_id=source,model=model)
        items.append({'result_id':source,**status})
    counts={}
    for item in items:counts[item['state']]=counts.get(item['state'],0)+1
    current_ids=[x['result_id'] for x in items if x['state']=='COMPATIBLE_SAVED_ASSESSMENT' and x['reuse_available'] is True]
    return {'available':True,'state':'READ_ONLY_PREVIEW','items':items,'counts':counts,
            'coverage':{'basis':'EXPLICIT_SELECTED_CAPTURES_ONLY','selected_count':len(items),
                        'compatible_count':len(current_ids),'unresolved_count':len(items)-len(current_ids),
                        'compatible_result_ids':current_ids,'complete_candidate_coverage':False},
            'paid_provider_called':False,'dispatch_authorized':False,'publication_authorized':False}


def authorized_project_links(db,actor,watch,source_ids):
    """Exact saved associations, not project assessment equivalence.
    Caller must already have authorized every source in source_ids.
    """
    from .access import allowed
    from .models import MonitoringCampaign,CampaignEvidence
    from .watchlist_independent import candidate_scope
    result={str(s):[] for s in source_ids}
    if not result:return result
    scope=candidate_scope(watch)|{'status':'Active'}
    rows=db.query(CampaignEvidence,MonitoringCampaign).join(
        MonitoringCampaign,MonitoringCampaign.id==CampaignEvidence.campaign_id
    ).filter(CampaignEvidence.result_id.in_([int(s) for s in result])).order_by(
        CampaignEvidence.result_id,CampaignEvidence.campaign_id,CampaignEvidence.id).all()
    for link,project in rows:
        if project.status in ('DELETED','ARCHIVED') or not allowed(actor,project) or not allowed(scope,project):continue
        result[str(link.result_id)].append({'project_id':str(project.id),'project_name':project.name,
            'evidence_link_id':str(link.id),'match_method':link.match_method})
    return result

def candidate_assessment_inventory(db,actor,watchlist_id):
    """Recent saved assessment inventory across both feeds, no paid calls.
    Current source authorization and exact input compatibility are rechecked;
    inaccessible historical sources are not disclosed.
    """
    import os
    from .access import has
    from .watchlist_independent import authorized_candidate
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .assessment_lifecycle_v13 import AssessmentStore
    from .models import SocialListeningResult
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    watch=authorized_candidate(db,actor,watchlist_id)
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    base={'contract':'BAWASLU_DEV1_ASSESSMENT_INVENTORY_V1','paid_provider_called':False,
          'publication_authorized':False,'complete_candidate_coverage':False,'maximum_recent_sources':20}
    if not model or not ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        return {**base,'available':False,'items':[]}
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    store=AssessmentStore(db.get_bind())
    items=[]
    for source in store.recent_source_ids(scope):
        try:
            status=prepare_independent_watchlist_assessment(db,actor,store,
                watchlist_id=watchlist_id,result_id=source,model=model)
        except (PermissionError,ValueError):
            continue
        capture=db.get(SocialListeningResult,int(source))
        if capture is None:continue
        summary=None
        if status['reuse_available']:
            # Use the existing exact-current projection gate, including its
            # latest-revision check; never show historical output as current.
            projection=current_watchlist_handoff(db,actor,store,watchlist_id=watchlist_id,result_id=source,model=model)
            if projection.get('available') is not True:
                status={**status,'state':projection['state'],'reuse_available':False,'revision':None}
            else:
                assessment=projection['assessment'];handoff=projection['handoff']
                summary={'screening':assessment.get('screening'),
                    'verification_status':assessment.get('verification_status'),
                    'output_quality':assessment.get('output_quality'),
                    'review_required':handoff.get('review_required'),
                    'publication_authorized':False}
                status={**status,'revision':projection['revision']}
        items.append({'result_id':str(source),'state':status['state'],
            'reuse_available':status['reuse_available'],'assessment_profile':status['assessment_profile'],
            'platform':capture.platform,'published_at':capture.published_at,
            'source_url':capture.canonical_url,'revision':status.get('revision'),'summary':summary})
    by_source=authorized_project_links(db,actor,watch,[item['result_id'] for item in items])
    for item in items:
        links=by_source[item['result_id']]
        item['project_links']=links[:20]
        item['project_link_count']=len(links)
        item['additional_project_links_omitted']=max(0,len(links)-20)
        item['candidate_advisory_reuse_available']=bool(item['reuse_available'] and links)
        item['project_relevance_reused']=False
        item['project_sentiment_reused']=False
        item['project_human_decision_reused']=False
    return {**base,'available':True,'items':items,
            'linked_source_count':sum(bool(x['project_link_count']) for x in items),
            'project_link_count':sum(x['project_link_count'] for x in items),
            'advisory_reuse_source_count':sum(x['candidate_advisory_reuse_available'] for x in items)}

def exact_assessment_approved(grant,expected):
    """One existing exact grant, or a maximum of two explicit pilot grants."""
    if isinstance(grant,dict):return grant==expected
    if not isinstance(grant,list) or not 1<=len(grant)<=2 or any(not isinstance(x,dict) for x in grant):return False
    return sum(x==expected for x in grant)==1


def run_approved_watchlist_assessment(source_engine,store,*,actor_id,watchlist_id,result_id,
                                      revision,expected_input_key,confirmed,send,previous_run_id=None,manual_authorizer=None):
    """Internal exact-approval execution path; no public route or scheduler.
    Approved PostgreSQL storage must be provisioned separately. The caller
    supplies a trusted server-side sender, never a browser-controlled endpoint.
    One explicit approval covers one immutable assessment and up to two calls.
    """
    import json,os
    from sqlalchemy.orm import Session
    from .models import User
    from .access import profile
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .assessment_lifecycle_v13 import AssessmentStore
    if confirmed is not True or not callable(send):raise PermissionError('Explicit assessment confirmation required')
    if not isinstance(store,AssessmentStore) or any(e.dialect.name!='postgresql' for e in (source_engine,store.engine)):
        raise PermissionError('Approved PostgreSQL storage required')
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    expected={'actor_id':str(actor_id),'watchlist_id':str(watchlist_id),'result_id':str(result_id),'model':model,'revision':revision,'input_key':expected_input_key,'previous_run_id':previous_run_id}
    def approved():
        if not model or os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()!=model or type(revision) is not int or revision<1:return False
        if manual_authorizer is not None:return bool(manual_authorizer(expected))
        if os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED','').lower()!='true':return False
        if os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()!=model:return False
        try:grant=json.loads(os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_APPROVAL',''))
        except (ValueError,TypeError):return False
        return type(revision) is int and revision>0 and exact_assessment_approved(grant,{
            'actor_id':str(actor_id),'watchlist_id':str(watchlist_id),'result_id':str(result_id),
            'model':model,'revision':revision,'input_key':expected_input_key,'previous_run_id':previous_run_id})
    if not approved():raise PermissionError('Exact administrator-approved assessment required')
    def fresh():
        with Session(source_engine) as db:
            user=db.get(User,int(actor_id))
            if not user:raise PermissionError('Assessment principal unavailable')
            actor=profile(db,user)
            evidence,resolver,channel=load_independent_watchlist_evidence(db,actor,watchlist_id,result_id)
            key=input_key(evidence,model,PROMPT_VERSION,resolver.rows,channel)
            if key!=expected_input_key:raise ValueError('Assessment inputs changed; obtain a new approval')
            return evidence,resolver,channel,key
    evidence,resolver,channel,key=fresh()
    scope=f"watchlist:{int(watchlist_id)}:actor:{int(actor_id)}"
    row,claimed=store.claim(scope,evidence.source_id,revision,key,previous_run_id)
    if not claimed:
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],
                'attempted_requests':0,'reused':row['state']=='COMPLETE','replayed':False,
                'publication_authorized':False}
    stage_count=0
    def reserve():
        nonlocal stage_count
        if not approved() or stage_count>=2:return False
        # Fresh DB session rechecks authorization, registry and source before
        # each paid attempt. No transaction held during network execution.
        fresh()
        stage=('PRIMARY','VERIFIER')[stage_count]
        caps=manual_authorizer(expected) if manual_authorizer is not None else None
        if manual_authorizer is not None and not caps:return False
        if not store.reserve_stage(scope,evidence.source_id,revision,row['run_id'],key,stage,**({'manual_limits':caps} if caps else {})):return False
        stage_count+=1
        return True
    def tracked_send(model_name,messages):
        stage=('PRIMARY','VERIFIER')[stage_count-1]
        raw=None
        try:
            raw=send(model_name,messages)
            choice=raw['choices'][0]
            if choice.get('finish_reason') not in (None,'stop'):raise ValueError('Incomplete provider response')
            if not isinstance(json.loads(choice['message']['content']),dict):raise ValueError('Invalid assessment object')
        except Exception:
            store.record_stage_outcome(scope,evidence.source_id,revision,row['run_id'],key,stage,
                'RESPONSE_ERROR',raw.get('usage') if isinstance(raw,dict) else None)
            raise
        if not store.record_stage_outcome(scope,evidence.source_id,revision,row['run_id'],key,stage,
            'RESPONSE_RECEIVED',raw.get('usage')):
            raise RuntimeError('Assessment response receipt unavailable')
        return raw
    shadow=run_shadow(evidence,model=model,reserve=reserve,send=tracked_send,request_capacity=2,
                      candidate_resolver=resolver,channel=channel)
    shadow['source_text_scope']='INDEPENDENT_WATCHLIST_EXCERPT'
    done=store.finish(scope,evidence.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False,
            'publication_authorized':False}


def execute_configured_watchlist_assessment(source_engine,store,*,actor_id,watchlist_id,result_id,
                                             revision,expected_input_key,confirmed,previous_run_id=None):
    """Trusted internal adapter; not a browser route or automatic worker."""
    from .assessment_provider_v13 import configured_sender
    return run_approved_watchlist_assessment(source_engine,store,actor_id=actor_id,
        watchlist_id=watchlist_id,result_id=result_id,revision=revision,
        expected_input_key=expected_input_key,confirmed=confirmed,previous_run_id=previous_run_id,
        send=configured_sender())


def current_watchlist_handoff(db,actor,store,*,watchlist_id,result_id,model):
    """Internal same-actor projection for the Developer 2 contract.
    Does not grant access to another officer's assessment or publish statistics.
    """
    import json
    status=prepare_independent_watchlist_assessment(db,actor,store,
        watchlist_id=watchlist_id,result_id=result_id,model=model)
    if not status['reuse_available']:
        return {'state':status['state'],'available':False,'publication_authorized':False}
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    row=store.latest(scope,str(int(result_id)))
    if not row or row['run_id']!=status['previous_run_id'] or row['revision']!=status['revision'] or row['state']!='COMPLETE':
        return {'state':'RECONCILIATION_REQUIRED','available':False,'publication_authorized':False}
    saved=json.loads(row['result_json'])
    a=saved['shadow']['assessment'];handoff=saved['handoff']
    fields=('source_id','source_digest','provenance','model','prompt_version','verification_status',
            'categories','screening','fields','relevance','relevance_dimensions','candidate_identity','incident_context',
            'differences','review_reasons','requires_human_review','verification_selection','assessment_profile','sentiment','issue_classification','structured_geographic_scope','output_quality')
    return {'contract':'BAWASLU_DEV1_ADVISORY_PROJECTION_V1','state':'ADVISORY_ONLY','available':True,
            'run_id':row['run_id'],'revision':row['revision'],'watchlist_id':str(int(watchlist_id)),
            'assessment':{k:a.get(k) for k in fields},'handoff':handoff,
            'publication_authorized':False,'eligible_for_reviewed_statistics':False,
            'legal_violation_confirmed':False,'automatic_dispatch':False}


def current_watchlist_handoff_batch(db,actor,store,*,watchlist_id,result_ids,model):
    """Internal Dev2/Dev3 adapter: current same-actor saved projections only.

    Call under the consumer's authenticated server principal. Validate the
    entire requested selection before returning any result; never return stale,
    unassessed or held results as a valid assessment. No paid calls, queueing,
    cross-actor escalation, human decision writes or publication.
    """
    from .access import has
    from .watchlist_independent import authorized_candidate
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    authorized_candidate(db,actor,watchlist_id)
    if not isinstance(result_ids,list) or not 1<=len(result_ids)<=20:
        raise ValueError('Select 1–20 saved captures')
    ids=[]
    for value in result_ids:
        if isinstance(value,bool) or not isinstance(value,(int,str)) or not str(value).isascii() or not str(value).isdigit() or not 1<=int(value)<=2147483647:
            raise ValueError('Invalid source ID')
        source=str(int(value))
        if source in ids:raise ValueError('Duplicate source')
        ids.append(source)
    items=[];counts={}
    for source in ids:
        row=current_watchlist_handoff(db,actor,store,watchlist_id=watchlist_id,result_id=source,model=model)
        item={'result_id':source,**row}
        items.append(item)
        counts[item['state']]=counts.get(item['state'],0)+1
    return {'contract':'BAWASLU_DEV1_ADVISORY_BATCH_V1','items':items,'counts':counts,
            'all_current':all(x['available'] for x in items),'paid_provider_called':False,
            'publication_authorized':False,'eligible_for_reviewed_statistics':False,
            'automatic_dispatch':False}

def current_watchlist_correlation(db,actor,store,*,watchlist_id,result_ids,model):
    """Internal same-actor current-evidence correlation; no stored edge mutation."""
    from .incident_correlation_v13 import preview_current_links,activity_publication_timeline
    from .models import SocialListeningResult
    from .watchlist_independent import authorized_candidate
    from .access import has
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    authorized_candidate(db,actor,watchlist_id)
    if not isinstance(result_ids,list) or not 1<=len(result_ids)<=20:
        raise ValueError('Select 1–20 assessed captures')
    ids=[]
    for value in result_ids:
        if isinstance(value,bool) or not isinstance(value,(int,str)) or not str(value).isascii() or not str(value).isdigit() or not 1<=int(value)<=2147483647:
            raise ValueError('Invalid source ID')
        source=str(int(value))
        if source in ids:raise ValueError('Duplicate source')
        ids.append(source)
    scope=f"watchlist:{int(watchlist_id)}:actor:{actor['id']}"
    projections=[];unavailable=[]
    for source in ids:
        result=current_watchlist_handoff(db,actor,store,watchlist_id=watchlist_id,result_id=source,model=model)
        if result.get('available') is not True:
            unavailable.append({'source_id':source,'state':result['state']})
        else:
            capture=db.get(SocialListeningResult,int(source))
            from .collection_identity_v13 import row_keys
            if capture is None:
                unavailable.append({'source_id':source,'state':'RECONCILIATION_REQUIRED'})
                continue
            projections.append({**result,'scope_id':scope,'published_at':capture.published_at,
                                'capture_identity_keys':row_keys(capture)})
    # No partial preview if any source is stale or unavailable.
    if unavailable:return {'available':False,'state':'ASSESSMENTS_NOT_CURRENT','unavailable':unavailable,
                          'publication_authorized':False,'paid_provider_called':False}
    return {'available':True,**preview_current_links(projections),
            'activity_timeline':activity_publication_timeline(projections,candidate_id='candidate:'+str(int(watchlist_id)))}


def independent_correlation_preview(db,actor,watchlist_id,data):
    """Explicit read-only browser request using the same assessment read gate."""
    import os
    from .access import has
    from .watchlist_independent import authorized_candidate
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .assessment_lifecycle_v13 import AssessmentStore
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    authorized_candidate(db,actor,watchlist_id)
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    if not model or not ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        return {'available':False,'state':'COORDINATED_ACTIVATION_REQUIRED',
                'publication_authorized':False,'paid_provider_called':False}
    return current_watchlist_correlation(db,actor,AssessmentStore(db.get_bind()),watchlist_id=watchlist_id,
        result_ids=data.get('result_ids') if isinstance(data,dict) else None,model=model)


def assessment_pilot_action(db,actor,watchlist_id,data,*,start=False):
    """Authenticated pilot: exact server-derived immutable grant, not client-defined approval."""
    if isinstance(data,dict) and data.get('manual_batch') is True:
        from .manual_assessment_batch_v13 import preview,start as start_batch
        return (start_batch if start else preview)(db,actor,'watchlist',watchlist_id,data)
    import os,json
    from .access import has
    from .watchlist_review_v13 import ready,ASSESSMENT
    from .candidate_evidence_v13 import load_independent_watchlist_evidence
    from .assessment_lifecycle_v13 import AssessmentStore
    if actor.get('role')!='National Administrator' or actor.get('geographic_scope')!='Nationwide' or not has(actor,'administration') or not has(actor,'review_ai_suggestions'):
        raise PermissionError('National administrator assessment pilot required')
    if not isinstance(data,dict) or not str(data.get('result_id','')).isascii() or not str(data.get('result_id','')).isdigit() or not 1<=int(data['result_id'])<=2147483647:
        raise ValueError('Select one saved capture')
    if db.get_bind().dialect.name!='postgresql' or not ready(db,'BAWASLU_DEV1_WATCHLIST_ASSESSMENT_READ_ENABLED',[ASSESSMENT]):
        raise ValueError('Approved PostgreSQL assessment storage required')
    model=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_MODEL','').strip()
    if not model:raise ValueError('Configured assessment model required')
    source=str(int(data['result_id']))
    store=AssessmentStore(db.get_bind())
    status=prepare_independent_watchlist_assessment(db,actor,store,watchlist_id=watchlist_id,result_id=source,model=model)
    out={'state':status['state'],'assessment_profile':status['assessment_profile'],'model':model,
         'max_requests':2,'publication_authorized':False,'paid_provider_called':False,'dispatch_authorized':False}
    if status.get('format_diagnostics'):out['format_diagnostics']=status['format_diagnostics']
    if status['reuse_available']:
        if start:return out
        out['saved']=current_watchlist_handoff(db,actor,store,watchlist_id=watchlist_id,result_id=source,model=model)
        return out
    if status['state'] not in ('NOT_ASSESSED','INPUT_CHANGED'):return out
    e,resolver,channel=load_independent_watchlist_evidence(db,actor,watchlist_id,source)
    approval={'actor_id':str(actor['id']),'watchlist_id':str(int(watchlist_id)),'result_id':source,
              'model':model,'revision':status['next_revision'],'input_key':input_key(e,model,PROMPT_VERSION,resolver.rows,channel),
              'previous_run_id':status['previous_run_id']}
    try:configured=json.loads(os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_APPROVAL',''))
    except (ValueError,TypeError):configured=None
    allowed=os.getenv('BAWASLU_DEV1_WATCHLIST_ASSESSMENT_EXECUTION_ENABLED','').lower()=='true' and bool(os.getenv('OPENAI_API_KEY','').strip()) and exact_assessment_approved(configured,approval)
    if not start:return {**out,'approval_request':approval,'dispatch_authorized':allowed}
    if data.get('confirmed') is not True or data.get('approval_request')!=approval or not allowed:
        raise PermissionError('Exact current administrator approval and explicit confirmation required')
    return {**out,'state':'QUEUED','dispatch_context':approval}


def dispatch_assessment_pilot(engine,approval):
    """HTTP background task; rechecks current identity and exact grant before paid work."""
    if approval.get('manual_batch') is True:
        from .manual_assessment_batch_v13 import dispatch
        return dispatch(engine,approval)
    from sqlalchemy.orm import Session
    from .models import User
    from .access import profile
    from .assessment_lifecycle_v13 import AssessmentStore
    import logging
    try:
        with Session(engine) as db:
            user=db.get(User,int(approval['actor_id']))
            if not user:return
            result=assessment_pilot_action(db,profile(db,user),approval['watchlist_id'],
                {'result_id':approval['result_id'],'confirmed':True,'approval_request':approval},start=True)
            if result.get('state')!='QUEUED':return
        execute_configured_watchlist_assessment(engine,AssessmentStore(engine),
            actor_id=int(approval['actor_id']),watchlist_id=int(approval['watchlist_id']),result_id=int(approval['result_id']),
            revision=approval['revision'],expected_input_key=approval['input_key'],
            previous_run_id=approval['previous_run_id'],confirmed=True)
    except Exception:
        # Never retry an uncertain paid outcome; inspect durable claim/receipts.
        logging.getLogger(__name__).warning('Watchlist assessment pilot did not complete; inspect durable readiness before any retry')


def current_project_candidate_evidence(db,actor,store,*,watchlist_id,project_ids,result_ids,model):
    """One same-actor candidate assessment, multiple authorized exact-source links.

    A candidate-context assessment is reusable as advisory candidate evidence,
    never as a replacement for project-specific relevance, sentiment or human
    decisions. All requested projects and sources must be authorized first.
    No cross-capture matching, writes, provider dispatch or new access grants.
    """
    from .access import allowed,has
    from .models import MonitoringCampaign,CampaignEvidence,SocialListeningResult
    from .watchlist_independent import authorized_candidate,candidate_scope
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    watch=authorized_candidate(db,actor,watchlist_id)
    def normalize(values):
        if not isinstance(values,list) or not 1<=len(values)<=20:raise ValueError('Select 1–20 IDs')
        ids=[]
        for v in values:
            if isinstance(v,bool) or not isinstance(v,(str,int)) or not str(v).isascii() or not str(v).isdigit() or not 1<=int(v)<=2147483647:
                raise ValueError('Invalid selected ID')
            n=int(v)
            if n in ids:raise ValueError('Duplicate selected ID')
            ids.append(n)
        return ids
    projects=normalize(project_ids);sources=normalize(result_ids)
    for pid in projects:
        project=db.get(MonitoringCampaign,pid)
        if not project or project.status in ('DELETED','ARCHIVED') or not allowed(actor,project) or not allowed(candidate_scope(watch)|{'status':'Active'},project):
            raise PermissionError('Project unavailable')
    links=db.query(CampaignEvidence).filter(CampaignEvidence.campaign_id.in_(projects),
            CampaignEvidence.result_id.in_(sources)).order_by(CampaignEvidence.campaign_id,CampaignEvidence.result_id).all()
    by_source={s:[] for s in sources}
    for link in links:
        by_source[link.result_id].append({'project_id':str(link.campaign_id),
                'evidence_link_id':str(link.id),'match_method':link.match_method})
    if any(not v for v in by_source.values()):raise PermissionError('Exact project evidence link required')
    batch=current_watchlist_handoff_batch(db,actor,store,watchlist_id=watchlist_id,
            result_ids=sources,model=model)
    items=[]
    for item in batch['items']:
        sid=int(item['result_id'])
        source=db.get(SocialListeningResult,sid)
        items.append({**item,'project_links':by_source[sid],
            'published_at':source.published_at if source else None,
            'publication_date_is_activity_date':False,
            'project_relevance_reused':False,'project_sentiment_reused':False,
            'project_human_decision_reused':False})
    return {'contract':'BAWASLU_DEV1_PROJECT_CANDIDATE_EVIDENCE_V1','items':items,
            'distinct_source_count':len(items),'project_link_count':len(links),
            'compatible_candidate_assessment_count':sum(x['available'] for x in items),
            'all_current':batch['all_current'],'counts':batch['counts'],
            'candidate_context_only':True,'automatic_merge':False,
            'paid_provider_called':False,'publication_authorized':False,
            'eligible_for_reviewed_statistics':False,'automatic_dispatch':False}
