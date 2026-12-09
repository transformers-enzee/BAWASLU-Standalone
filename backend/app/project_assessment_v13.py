"""Explicit project-context V1.3 assessment adapter.

Internal only, no automatic worker, API route, legacy classifier replacement,
migration or publication. The operator must coordinate shared writers and approve
the exact immutable input before any external request.
"""
import hashlib
import json
import os
from sqlalchemy.orm import Session
from .access import allowed,has,profile
from .models import User,MonitoringCampaign,CampaignEvidence,SocialListeningResult,SocialListeningRun,WatchlistItem
from .candidate_identity_v13 import CandidateResolver
from .candidate_registry import resolver_for_pilot
from .watchlist_independent import names_for
from .intelligence_assessment_v13 import Evidence,PROMPT_VERSION
from .assessment_lifecycle_v13 import AssessmentStore,canonical_json,input_key
from .assessment_v13_pilot import run_shadow

MODEL_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_MODEL'
EXECUTION_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_EXECUTION_ENABLED'
APPROVAL_ENV='BAWASLU_DEV1_PROJECT_ASSESSMENT_APPROVAL'

def identifier(value):
    if isinstance(value,bool) or not isinstance(value,(str,int)) or not str(value).isascii() or not str(value).isdigit() or not 1<=int(value)<=2147483647:
        raise ValueError('Positive project/source/principal ID required')
    return int(value)

def snapshot_digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()

def json_value(raw,kind):
    value=json.loads(raw or ('[]' if kind is list else '{}'))
    if not isinstance(value,kind):raise ValueError('Invalid saved project configuration')
    return value

def load_project_evidence(db,actor,campaign_id,result_id):
    """Exact current project objective and saved capture; creator context only."""
    from .socialcrawl import _result_in_scope
    from .project_boolean import decode_project_query
    from .prism_discover import search_snapshot
    cid,sid=identifier(campaign_id),identifier(result_id)
    if not has(actor,'view_intelligence') or not has(actor,'review_ai_suggestions'):
        raise PermissionError('Project assessment permission required')
    project=db.get(MonitoringCampaign,cid)
    if not project or project.status in ('DELETED','ARCHIVED') or not allowed(actor,project) or str(project.created_by)!=str(actor['id']):
        raise PermissionError('Project creator context required')
    link=db.query(CampaignEvidence).filter_by(campaign_id=cid,result_id=sid).one_or_none()
    item=db.get(SocialListeningResult,sid) if link else None
    if not item or not _result_in_scope(db,actor,item):raise PermissionError('Linked source unavailable')
    # A nationwide actor does not broaden a regional project's source context.
    region={'geographic_scope':'Regency/City' if project.regency_city else 'Province' if project.province else 'Nationwide',
            'province':project.province,'regency_city':project.regency_city,'status':'Active'}
    if not _result_in_scope(db,region,item):raise PermissionError('Source outside project scope')
    if not isinstance(item.text_content,str) or not item.text_content.strip():raise ValueError('Source text unavailable')
    # Fail closed for malformed legacy search JSON, rather than an empty search.
    raw=json.loads(project.primary_keywords_json or '[]')
    if not isinstance(raw,(list,dict)) or isinstance(raw,list) and (not raw or any(not isinstance(x,str) or not x.strip() for x in raw)):
        raise ValueError('Valid project search configuration required')
    query=decode_project_query(project.primary_keywords_json)
    if not query['retrieval_terms']:raise ValueError('Valid project monitoring terms required')
    secondary=json_value(project.secondary_keywords_json,list);excluded=json_value(project.excluded_keywords_json,list)
    if any(not isinstance(x,str) for x in secondary+excluded):raise ValueError('Invalid project terms')
    run=db.get(SocialListeningRun,item.run_id)
    if run is None:raise PermissionError('Original collection unavailable')
    original=json_value(run.query_json,dict)
    # Bind all capture content and current project config, not just the prompt's
    # bounded excerpt. This invalidates reuse after a source/registry/query edit.
    snapshot={k:getattr(item,k,None) for k in ('id','run_id','provider','provider_result_id','platform',
              'content_type','canonical_url','observed_handle','author_name','published_at','text_content')}
    context={'kind':'PROJECT','name':project.name,'objective':project.description or '',
             'main_keywords':query['retrieval_terms'],'boolean_query':query['boolean_query'],
             'secondary_keywords':secondary,'excluded_keywords':excluded,
             'capture_snapshot_digest':snapshot_digest(snapshot),
             'capture_text_truncated':len(item.text_content)>5000,
             'project_configuration_digest':snapshot_digest(search_snapshot(project)),
             'project_evidence_link_digest':snapshot_digest({'id':link.id,'match_method':link.match_method,
                                                           'matched_fields_json':link.matched_fields_json}),
             'original_collection_scope':{k:original.get(k) for k in ('province','regency_city')},
             'actor_scope':{k:actor.get(k) for k in ('geographic_scope','province','regency_city')}}
    # Bind the explicitly registered Candidate Monitoring Project, never infer
    # the target from arbitrary keywords or mentions.
    from .candidate_projects_v13 import association
    binding=association(db,cid)
    if binding and not binding.get('retired_at'):
        target=db.get(WatchlistItem,binding['watchlist_id'])
        if not target or not allowed(actor,target):raise PermissionError('Linked candidate context unavailable')
        context.update(tracked_candidate_id='candidate:'+str(target.id),aliases=names_for(target),candidate_project_revision=binding['revision'])
    legacy_resolver,channel=resolver_for_pilot(db,project,item)
    # Reuse the authorized creator-scoped registry, but do not accept legacy
    # hard-coded aliases as independently approved canonical names.
    rows=[]
    for cid_str,row in sorted(legacy_resolver.rows.items()):
        w=db.get(WatchlistItem,int(cid_str.split(':')[1]))
        if w:rows.append({**row,'aliases':names_for(w)})
    resolver=CandidateResolver(rows,require_literal_alias=True)
    if channel and len(resolver._channel(channel))!=1:channel=None
    provenance='BOTH' if channel else 'BOOLEAN_SEARCH' if query['search_mode']=='BOOLEAN' else 'KEYWORD_SEARCH'
    return Evidence(str(sid),item.text_content[:5000],provenance,monitoring_context=context),resolver,channel

def project_scope(campaign_id,actor_id):
    return f'project-v13:{identifier(campaign_id)}:actor:{identifier(actor_id)}'

def current_project_status(db,actor,store,*,campaign_id,result_id,model):
    """Readiness for the exact saved link; never use Watchlist scope as a substitute."""
    if not isinstance(model,str) or not model.strip():raise ValueError('Configured model required')
    e,r,ch=load_project_evidence(db,actor,campaign_id,result_id)
    scope=project_scope(campaign_id,actor['id'])
    key=input_key(e,model,PROMPT_VERSION,r.rows,ch)
    row=store.latest(scope,e.source_id)
    base={'state':'NOT_ASSESSED','reuse_available':False,'next_revision':1,
          'previous_run_id':None,'input_key':key,'provenance':e.provenance,
          'publication_authorized':False,'dispatch_authorized':False,'paid_provider_called':False}
    if not row:return base
    base.update(next_revision=None,previous_run_id=row['run_id'])
    if row['state']!='COMPLETE':return {**base,'state':'RECONCILIATION_REQUIRED'}
    if row['input_key']!=key:return {**base,'state':'INPUT_CHANGED','next_revision':row['revision']+1}
    try:
        saved=json.loads(row['result_json']);a=saved['shadow']['assessment'];handoff=saved['handoff']
        valid=(a['source_id']==e.source_id and a['source_digest']==hashlib.sha256(e.text.encode()).hexdigest()
               and a['model']==model and a['prompt_version']==PROMPT_VERSION and a['publication_authorized'] is False
               and a['legal_violation_confirmed'] is False and handoff['publication_authorized'] is False
               and a.get('verification_status')!='ERROR' and handoff['status']=='ADVISORY_ONLY')
    except (ValueError,TypeError,KeyError,AttributeError):valid=False
    if not valid:return {**base,'state':'RECONCILIATION_REQUIRED'}
    if a.get('output_quality')!='FORMAT_VALID':return {**base,'state':'QUALITY_REVIEW_REQUIRED'}
    return {**base,'state':'COMPATIBLE_SAVED_ASSESSMENT','reuse_available':True,'revision':row['revision']}

def run_approved_project_assessment(source_engine,store,*,actor_id,campaign_id,result_id,
                                    revision,expected_input_key,confirmed,send,previous_run_id=None,require_pending_job=False,manual_authorizer=None):
    """Explicit exact-grant pilot; maximum one primary and one verifier request.

    No automatic retries, no legacy assessment mutation or publication. A
    changed source, scope, registry or objective requires fresh authorization.
    """
    aid,cid,sid=map(identifier,(actor_id,campaign_id,result_id))
    if confirmed is not True or not callable(send):raise PermissionError('Explicit assessment confirmation required')
    if not isinstance(store,AssessmentStore) or any(e.dialect.name!='postgresql' for e in (source_engine,store.engine)):
        raise PermissionError('Approved PostgreSQL storage required')
    model=os.getenv(MODEL_ENV,'').strip()
    expected={'actor_id':str(aid),'campaign_id':str(cid),'result_id':str(sid),'model':model,
              'revision':revision,'input_key':expected_input_key,'previous_run_id':previous_run_id}
    def approved():
        if not model or os.getenv(MODEL_ENV,'').strip()!=model or type(revision) is not int or revision<1:return False
        if manual_authorizer is not None:return bool(manual_authorizer(expected))
        if os.getenv(EXECUTION_ENV,'').lower()!='true':return False
        try:grant=json.loads(os.getenv(APPROVAL_ENV,''))
        except (ValueError,TypeError):return False
        return project_grant_approved(grant,expected)
    if not approved():raise PermissionError('Exact administrator-approved project assessment required')
    from .project_assessment_routing_v13 import require_project_transition
    from .models import AIAssessmentJob
    from .activation_assessment import remaining_budget
    from .auto_relevance import reserve_automatic_ai_request
    def transition_ready(db):
        require_project_transition(cid)
        # Do not consume a new provider request while an existing legacy
        # relevance claim is active. Failed outcomes still need owner review.
        if db.query(AIAssessmentJob.id).filter_by(campaign_id=cid,state='PROCESSING').first():
            raise PermissionError('Legacy assessment still processing')
    def fresh():
        with Session(source_engine) as db:
            transition_ready(db)
            user=db.get(User,aid)
            if not user:raise PermissionError('Assessment principal unavailable')
            actor=profile(db,user)
            if require_pending_job:
                from .assessment_job_reconcile import pending_campaign_job_links
                if not pending_campaign_job_links(db,cid,limit=1,result_ids=[sid]):
                    raise PermissionError('Selected queue evidence no longer eligible')
            e,r,ch=load_project_evidence(db,actor,cid,sid)
            key=input_key(e,model,PROMPT_VERSION,r.rows,ch)
            if key!=expected_input_key:raise ValueError('Project assessment inputs changed; obtain a new approval')
            return e,r,ch,key
    e,r,ch,key=fresh();scope=project_scope(cid,aid)
    existing=store.get(scope,e.source_id,revision)
    if not existing:
        with Session(source_engine) as db:
            transition_ready(db)
            # Only the trusted, reauthorized manual dispatch closure may opt
            # out of the legacy Project quota. Legacy/limited routes keep it.
            from .manual_assessment_batch_v13 import UNLIMITED_LIMITS
            if manual_authorizer is None or manual_authorizer(expected)!=UNLIMITED_LIMITS:
                budget=remaining_budget(db,cid)
                if budget['available']<2 or budget['per_run']<2:
                    raise PermissionError('Project pilot requires capacity for two assessment requests')
    row,claimed=store.claim(scope,e.source_id,revision,key,previous_run_id)
    if not claimed:
        with Session(source_engine) as db:
            status=current_project_status(db,profile(db,db.get(User,aid)),store,campaign_id=cid,result_id=sid,model=model)
        return {'run_id':row['run_id'],'state':row['state'],'revision':row['revision'],'attempted_requests':0,
                'reused':status['reuse_available'] and status['previous_run_id']==row['run_id'],
                'replayed':False,'publication_authorized':False}
    stage_count=0
    def reserve():
        nonlocal stage_count
        if stage_count>=2 or not approved():return False
        fresh()
        stage=('PRIMARY','VERIFIER')[stage_count]
        caps=manual_authorizer(expected) if manual_authorizer is not None else None
        if manual_authorizer is not None and not caps:return False
        if not store.reserve_stage(scope,e.source_id,revision,row['run_id'],key,stage,**({'manual_limits':caps} if caps else {})):return False
        with Session(source_engine) as db:
            transition_ready(db)
            from .manual_assessment_batch_v13 import UNLIMITED_LIMITS
            if caps!=UNLIMITED_LIMITS and not reserve_automatic_ai_request(db,cid):return False
        stage_count+=1
        return True
    def tracked_send(model_name,messages):
        stage=('PRIMARY','VERIFIER')[stage_count-1];raw=None
        try:
            raw=send(model_name,messages);choice=raw['choices'][0]
            if choice.get('finish_reason') not in (None,'stop') or not isinstance(json.loads(choice['message']['content']),dict):
                raise ValueError('Invalid or incomplete assessment response')
        except Exception:
            store.record_stage_outcome(scope,e.source_id,revision,row['run_id'],key,stage,'RESPONSE_ERROR',raw.get('usage') if isinstance(raw,dict) else None)
            raise
        if not store.record_stage_outcome(scope,e.source_id,revision,row['run_id'],key,stage,'RESPONSE_RECEIVED',raw.get('usage')):
            raise RuntimeError('Assessment response receipt unavailable')
        return raw
    shadow=run_shadow(e,model=model,reserve=reserve,send=tracked_send,request_capacity=2,candidate_resolver=r,channel=ch,force_verification=manual_authorizer is not None)
    shadow['source_text_scope']='PROJECT_SAVED_CAPTURE_EXCERPT'
    done=store.finish(scope,e.source_id,revision,row['run_id'],shadow)
    return {'run_id':done['run_id'],'state':done['state'],'revision':done['revision'],
            'attempted_requests':shadow['attempted_requests'],'reused':False,'replayed':False,
            'publication_authorized':False}


def configured_project_grant(configured,campaign_id):
    """One legacy exact grant/list or at most two explicitly scoped batches.

    Each map entry must be a nonempty bounded list for its own canonical
    Project ID. Never combine groups or infer an approval for another Project.
    The selected batch is still checked against freshly recomputed exact grants.
    """
    if not isinstance(configured,dict) or 'campaign_id' in configured:
        return configured
    if not 1<=len(configured)<=2:return None
    for key,group in configured.items():
        try:
            if not isinstance(key,str) or str(identifier(key))!=key:return None
        except (ValueError,TypeError):return None
        if not isinstance(group,list) or not 1<=len(group)<=20:return None
        if any(not isinstance(g,dict) or g.get('campaign_id')!=key for g in group):return None
        if not all(_same_project_grant_approved(group,g) for g in group):return None
    return configured.get(str(campaign_id))


def project_grant_approved(grant,expected):
    """One exact grant or one exact batch selected by its own Project."""
    if not isinstance(expected,dict) or 'campaign_id' not in expected:return False
    return _same_project_grant_approved(configured_project_grant(grant,expected['campaign_id']),expected)


def _same_project_grant_approved(grant,expected):
    """Validate all fields in one bounded, distinct same-project batch."""
    grants=[grant] if isinstance(grant,dict) else grant
    if not isinstance(grants,list) or not 1<=len(grants)<=20:return False
    keys={'actor_id','campaign_id','result_id','model','revision','input_key','previous_run_id'}
    seen=set()
    for g in grants:
        if not isinstance(g,dict) or set(g)!=keys or type(g['revision']) is not int or g['revision']<1:return False
        if any(not isinstance(g[k],str) or not g[k] for k in ('actor_id','campaign_id','result_id','model','input_key')):return False
        try:
            if any(str(identifier(g[k]))!=g[k] for k in ('actor_id','campaign_id','result_id')):return False
        except ValueError:return False
        if len(g['input_key'])!=64 or any(c not in '0123456789abcdef' for c in g['input_key']):return False
        if g['previous_run_id'] is not None and not isinstance(g['previous_run_id'],str):return False
        if any(g[k]!=expected[k] for k in ('actor_id','campaign_id','model')) or g['result_id'] in seen:return False
        seen.add(g['result_id'])
    return sum(g==expected for g in grants)==1
