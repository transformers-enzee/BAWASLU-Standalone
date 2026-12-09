"""Candidate-linked Projects: existing campaign engine, no provider or automatic DDL."""
import json
import os
import hashlib
from datetime import datetime, timezone
from sqlalchemy import inspect, text
from .access import allowed, has, audit
from .models import MonitoringCampaign, WatchlistItem
from .candidate_registry import lock_candidate_alias_writes
from .watchlist_independent import authorized_candidate, names_for
from .watchlist_coverage_v13 import scope_key
from .project_boolean import decode_project_query

TABLE='dev1_candidate_projects'
FLAG='BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED'

def enabled():
    return os.getenv(FLAG,'false').lower()=='true'

def provisioned(db):
    # Inspect once per request/session, not once per Project card.
    key='dev1_candidate_projects_provisioned'
    if key not in db.info:
        db.info[key]=inspect(db.connection()).has_table(TABLE)
    return db.info[key]

def association(db,cid):
    if not provisioned(db):return None
    return db.execute(text('SELECT * FROM dev1_candidate_projects WHERE campaign_id=:id'),{'id':cid}).mappings().first()

def current_link(db,wid):
    return db.execute(text('SELECT * FROM dev1_candidate_projects WHERE watchlist_id=:id AND retired_at IS NULL'),{'id':wid}).mappings().first()

def terms_for(w):
    terms=names_for(w)
    if not terms or terms[0]!=w.name.strip() or any(len(x)>120 for x in terms):
        raise ValueError('Candidate name and approved aliases must be valid collection terms of at most 120 characters')
    return terms

def context_for(w):
    return ('Public conversations, activities and reporting about '+w.name+
            ' or the approved alternative names of this individual. Distinguish unrelated names and uncertain identity. No electoral-violation prerequisite.')

def compatible_keywords(c,terms):
    try:
        query=decode_project_query(c.primary_keywords_json)
        return (query['search_mode']=='KEYWORDS' and
                {x.casefold() for x in query['retrieval_terms']}=={x.casefold() for x in terms} and
                not json.loads(c.secondary_keywords_json or '[]') and
                not json.loads(c.excluded_keywords_json or '[]'))
    except (TypeError,ValueError):return False

def state(c,w,link):
    if not enabled():return 'DISABLED'
    if link['retired_at'] or not c or c.status=='DELETED':return 'RETIRED'
    if not w or w.type!='Candidate' or scope_key(c)!=scope_key(w):return 'SCOPE_REVIEW_REQUIRED'
    if w.status!='Active':return 'CANDIDATE_INACTIVE'
    try:
        if not compatible_keywords(c,terms_for(w)) or c.description!=context_for(w):
            return 'KEYWORDS_STALE'
    except (ValueError,TypeError):return 'KEYWORDS_STALE'
    try:
        from .prism_discover import MAPPING
        platforms=json.loads(c.platforms_json or '[]')
        if not isinstance(platforms,list) or not platforms or any(not isinstance(x,str) or x not in MAPPING for x in platforms):return 'PLATFORM_REVIEW_REQUIRED'
    except (ValueError,TypeError):return 'PLATFORM_REVIEW_REQUIRED'
    return 'PAUSED' if c.status=='PAUSED' else 'READY' if c.status=='DRAFT' else 'STATE_REVIEW_REQUIRED'

def campaign_projection(db,c,p=None):
    link=association(db,c.id)
    if not link:return None
    w=db.get(WatchlistItem,link['watchlist_id'])
    result={'type':'CANDIDATE_MONITORING','state':state(c,w,link),'revision':link['revision']}
    if w and p is not None and allowed(p,w):
        result.update(watchlist_id=str(w.id),candidate_name=w.name)
    return result

def guard_collection(db,c,p=None,*,legacy=False):
    """Guard existing Project entrypoints. No second paid search path."""
    link=association(db,c.id)
    if not link:return
    db.refresh(c)
    w=db.get(WatchlistItem,link['watchlist_id'])
    if w:db.refresh(w)
    if state(c,w,link)!='READY':
        raise ValueError('Candidate Monitoring Project is paused, inactive, stale or unavailable. Review its linked Watchlist profile.')
    if p is not None:
        from .campaigns import _editable
        if not allowed(p,w) or not allowed(p,c) or not _editable(p,c) or not has(p,'manage_watchlist'):
            raise PermissionError('Candidate monitoring authorization required')
    if legacy:raise ValueError('Use the existing Prism Discover workflow for Candidate Monitoring Projects')

def collection_binding(db,c):
    """Exact association revision for paid dispatch; ordinary projects unchanged."""
    link=association(db,c.id)
    if not link:return None
    return {'watchlist_id':str(link['watchlist_id']),'revision':int(link['revision'])}


def require_collection_binding(db,c,meta):
    binding=collection_binding(db,c)
    if meta.get('candidate_collection_binding')!=binding:
        raise ValueError('Candidate association changed or collection predates revision tracking; review a new collection plan')
    return binding


def guard_worker(db,c,run,meta):
    if not association(db,c.id):
        require_collection_binding(db,c,meta)
        return
    from .models import User
    from .access import profile
    from .prism_discover import search_snapshot,snapshot_signature
    user=db.get(User,int(run.executed_by)) if str(run.executed_by).isdigit() else None
    if not user:raise PermissionError('Collection principal unavailable')
    guard_collection(db,c,profile(db,user))
    require_collection_binding(db,c,meta)
    if meta.get('query_revision')!=snapshot_signature(search_snapshot(c)):
        raise ValueError('Candidate Project configuration changed; review a new collection preview')

def guard_edit(db,c,p,payload):
    link=association(db,c.id)
    if not link:return
    w=db.get(WatchlistItem,link['watchlist_id'])
    if not enabled() or link['retired_at'] or not w or not allowed(p,w) or not has(p,'manage_watchlist') or scope_key(c)!=scope_key(w):
        raise PermissionError('Manage the current linked candidate first')
    locked={'primary_keywords','secondary_keywords','excluded_keywords','search_mode','boolean_query','description','province','regency_city'}
    if locked.intersection(payload):
        raise ValueError('Candidate Project keywords, context and scope are owned by Watchlist. Synchronize from the candidate profile.')
    if 'platforms' in payload:
        from .prism_discover import MAPPING
        if not isinstance(payload['platforms'],list) or not payload['platforms'] or any(not isinstance(x,str) or x not in MAPPING for x in payload['platforms']):
            raise ValueError('Select supported Prism Discover platforms')
    if payload.get('status')=='DRAFT' and w.status!='Active':
        raise ValueError('Activate the candidate before resuming collection')

def record_campaign_edit(db,c,previous_status):
    """Caller holds the campaign lock. Keep generic edits in the same revision domain.

    Run before commit after normalized values are assigned. No collection or
    separate commit: the project and association update together.
    """
    link=association(db,c.id)
    if not link:return
    w=db.get(WatchlistItem,link['watchlist_id'])
    if w:db.refresh(w)
    if previous_status=='PAUSED' and c.status=='DRAFT' and state(c,w,link)!='READY':
        raise ValueError('Synchronize approved keywords and valid coverage before resuming')
    c.next_run_at=None
    db.execute(text('UPDATE dev1_candidate_projects SET revision=revision+1 WHERE campaign_id=:id'),{'id':c.id})


def retire(db,c,p):
    link=association(db,c.id)
    if not link:return
    w=db.get(WatchlistItem,link['watchlist_id'])
    if not enabled() or not w or not allowed(p,w) or not has(p,'manage_watchlist'):
        raise PermissionError('Manage the linked candidate first')
    db.execute(text('UPDATE dev1_candidate_projects SET retired_at=:t, revision=revision+1 WHERE campaign_id=:id AND retired_at IS NULL'),
               {'t':datetime.now(timezone.utc).isoformat(),'id':c.id})

def candidate_platforms(values):
    """Expose one X option; accept the old storage alias for compatibility."""
    from .prism_discover import MAPPING
    if not isinstance(values,list) or any(not isinstance(x,str) or x not in MAPPING for x in values):
        raise ValueError('Choose supported Prism Discover platforms')
    return list(dict.fromkeys('twitter-ai-search' if x=='twitter' else x for x in values))


def project_setup_preview(db,p,id,data):
    """Free, read-only plan inspection; never turns a flag or draft into permission."""
    w=authorized_candidate(db,p,id)
    terms=terms_for(w)
    from .campaigns import _editable
    from .prism_discover import MAPPING
    can_manage=has(p,'manage_watchlist') and has(p,'add_intelligence')
    supplied=data.get('platforms',[]) if isinstance(data,dict) else []
    platforms=candidate_platforms(supplied)
    available=provisioned(db)
    link=current_link(db,w.id) if available else None
    project=db.get(MonitoringCampaign,link['campaign_id']) if link else None
    equivalents=[]
    if available and can_manage and not link:
        for c in db.query(MonitoringCampaign).filter(MonitoringCampaign.status.in_(['DRAFT','PAUSED'])).all():
            if allowed(p,c) and scope_key(c)==scope_key(w) and compatible_keywords(c,terms) and not association(db,c.id):
                equivalents.append({'id':str(c.id),'name':c.name,'can_link':_editable(p,c)})
    fingerprint=hashlib.sha256(json.dumps([str(w.id),w.name,terms,scope_key(w),platforms],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return {'available':True,'preview_only':True,'paid_provider_called':False,'automatic_dispatch':False,
            'association_storage_present':available,'feature_enabled':enabled(),
            'activation_authorized_by_preview':False,'writer_compatibility_verified':False,
            'can_manage':can_manage and w.status=='Active','candidate_active':w.status=='Active',
            'approved_keywords':terms,'query_mode':'KEYWORDS_OR','platforms':platforms,
            'supported_platforms':candidate_platforms(list(MAPPING)),'scope':{'province':w.province or '', 'regency_city':w.regency_city or ''},
            'plan_fingerprint':fingerprint,'equivalent_projects':equivalents,
            'linked_project':{'id':str(project.id),'name':project.name,'revision':link['revision']} if project and allowed(p,project) else None,
            'association_review_required':bool(link and (not project or not allowed(p,project))),
            'collection_engine':'EXISTING_PRISM_DISCOVER'}

def action(db,p,verb,id,data):
    if verb=='candidateProjectSetupPreview':return project_setup_preview(db,p,id,data)
    write=verb!='candidateProjectStatus'
    w=authorized_candidate(db,p,id,manage=write)
    if not enabled() or not provisioned(db):
        if write:raise ValueError('Candidate Project association storage is not enabled or provisioned')
        return {'available':False,'reason':'COORDINATED_ACTIVATION_REQUIRED','paid_provider_called':False}
    from .campaigns import _normalize,_editable
    from .prism_discover import locked_campaign,ensure_no_active_collection,MAPPING
    if write:
        if not has(p,'add_intelligence'):raise PermissionError('Project creation/edit permission required')
        lock_candidate_alias_writes(db)
        db.refresh(w)
        if not allowed(p,w) or w.type!='Candidate' or w.status!='Active':raise PermissionError('Active candidate required')
    terms=terms_for(w)
    can_manage=has(p,'manage_watchlist') and has(p,'add_intelligence')
    link=current_link(db,w.id)
    c=db.get(MonitoringCampaign,link['campaign_id']) if link else None
    # An older service may have soft-deleted a linked project. Preserve the
    # historical association and require explicit coordinated retirement.
    if verb=='candidateProjectStatus':
        equivalents=[]
        if not link and can_manage and w.status=='Active':
            for candidate in db.query(MonitoringCampaign).filter(MonitoringCampaign.status.in_(['DRAFT','PAUSED'])).all():
                if allowed(p,candidate) and scope_key(candidate)==scope_key(w) and compatible_keywords(candidate,terms) and not association(db,candidate.id):
                    equivalents.append({'id':str(candidate.id),'name':candidate.name,'can_link':_editable(p,candidate)})
        if link and (not c or not allowed(p,c)):
            return {'available':True,'state':'ASSOCIATION_REVIEW_REQUIRED','can_manage':False,'paid_provider_called':False}
        # Keep historical malformed configuration inspectable so an officer
        # can repair it without the entire status endpoint failing.
        keywords=[];platforms=[]
        if c:
            try:keywords=decode_project_query(c.primary_keywords_json)['retrieval_terms']
            except (ValueError,TypeError):pass
            try:platforms=candidate_platforms(json.loads(c.platforms_json or '[]'))
            except (ValueError,TypeError):pass
        return {'available':True,'can_manage':can_manage and w.status=='Active' and (not c or _editable(p,c)),
                'state':state(c,w,link) if link else 'NOT_LINKED',
                'project':{'id':str(c.id),'name':c.name,'status':c.status,'revision':link['revision'],
                    'keywords':keywords,
                    'platforms':platforms,'language':c.language or '',
                    'date_from':c.date_from or '', 'date_to':c.date_to or ''} if c else None,
                'supported_platforms':candidate_platforms(list(MAPPING)),
                'approved_keywords':terms,'equivalent_projects':equivalents,'paid_provider_called':False}
    if not isinstance(data,dict):raise ValueError('Invalid candidate Project request')
    if verb in ('pauseCandidateProject','resumeCandidateProject','retireCandidateProject'):
        if not link or not c:raise ValueError('No linked Candidate Project')
        c=locked_campaign(db,c.id)
        link=current_link(db,w.id)
        if not c or not link or link['campaign_id']!=c.id or not allowed(p,c) or not _editable(p,c) or scope_key(c)!=scope_key(w):
            raise PermissionError('Linked Project unavailable')
        if type(data.get('expected_revision')) is not int or data['expected_revision']!=link['revision'] or data.get('confirmed') is not True:
            raise ValueError('Confirm the current association revision; reload if changed')
        ensure_no_active_collection(db,c.id)
        if c.status not in ('DRAFT','PAUSED'):raise ValueError('Review the Project state first')
        previous=c.status
        if verb=='resumeCandidateProject':
            if state(c,w,link)!='PAUSED':raise ValueError('Synchronize approved keywords and valid coverage before resuming')
            c.status='DRAFT'
        elif verb=='pauseCandidateProject':c.status='PAUSED'
        else:
            if data.get('confirm_name')!=c.name:raise ValueError('Enter exact project name to retire')
            c.status='DELETED'
            db.execute(text('UPDATE dev1_candidate_projects SET retired_at=:t WHERE campaign_id=:id AND retired_at IS NULL'),
                       {'t':datetime.now(timezone.utc).isoformat(),'id':c.id})
        c.next_run_at=None
        c.updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
        db.execute(text('UPDATE dev1_candidate_projects SET revision=revision+1 WHERE campaign_id=:id'),{'id':c.id})
        audit(db,p,'MonitoringCampaign',c.id,'CANDIDATE_PROJECT_LIFECYCLE',{'previous_status':previous,'status':c.status,'evidence_preserved':True})
        return action(db,p,'candidateProjectStatus',id,{})
    if verb=='syncCandidateProject':
        if not link or not c:raise ValueError('No linked Candidate Project')
        c=locked_campaign(db,c.id)
        link=current_link(db,w.id)
        if not c or not link or link['campaign_id']!=c.id or not allowed(p,c) or not _editable(p,c) or scope_key(c)!=scope_key(w):raise PermissionError('Linked Project unavailable')
        if c.status not in ('DRAFT','PAUSED'):raise ValueError('Pause or review the Project first')
        if type(data.get('expected_revision')) is not int or data['expected_revision']!=link['revision']:
            raise ValueError('Project association changed; reload before synchronizing')
        ensure_no_active_collection(db,c.id)
        previous=c.primary_keywords_json
        c.primary_keywords_json=json.dumps(terms,ensure_ascii=False)
        c.secondary_keywords_json='[]';c.excluded_keywords_json='[]';c.description=context_for(w)
        c.next_run_at=None
        c.updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
        db.execute(text('UPDATE dev1_candidate_projects SET revision=revision+1 WHERE campaign_id=:id'),{'id':c.id})
        audit(db,p,'MonitoringCampaign',c.id,'CANDIDATE_PROJECT_SYNCED',{'candidate_id':str(w.id),'previous_keywords':previous,'keywords':terms})
        return action(db,p,'candidateProjectStatus',id,{})
    if verb not in ('createCandidateProject','linkCandidateProject'):raise ValueError('Unsupported candidate Project action')
    if link:raise ValueError('Candidate already has a linked monitoring Project')
    if data.get('confirmed') is not True:raise ValueError('Explicit draft creation or linking confirmation required')
    equivalent=action(db,p,'candidateProjectStatus',id,{})['equivalent_projects']
    if verb=='linkCandidateProject':
        cid=data.get('campaign_id')
        if not str(cid or '').isdigit() or not any(x['id']==str(cid) and x['can_link'] for x in equivalent):
            raise ValueError('Choose an authorized equivalent existing Project')
        c=locked_campaign(db,int(cid))
        if not c or not allowed(p,c) or not _editable(p,c) or scope_key(c)!=scope_key(w) or not compatible_keywords(c,terms) or c.status not in ('DRAFT','PAUSED') or association(db,c.id):
            raise ValueError('Equivalent Project changed; reload')
        ensure_no_active_collection(db,c.id)
        if any(x not in MAPPING for x in json.loads(c.platforms_json or '[]')) or not json.loads(c.platforms_json or '[]'):
            raise ValueError('Configure supported Prism Discover platforms first')
        old_context=c.description
        c.description=context_for(w);c.primary_keywords_json=json.dumps(terms,ensure_ascii=False)
        c.updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        if equivalent:raise ValueError('Equivalent Project already exists. Link it or ask an authorized Project owner.')
        config={k:data[k] for k in ('platforms','language','date_from','date_to','interval_minutes') if k in data}
        if 'platforms' in config:config['platforms']=candidate_platforms(config['platforms'])
        # A reviewed UI plan must match the current registry and exact platform
        # selection. Legacy callers without a preview remain compatible.
        if 'plan_fingerprint' in data:
            if not config.get('platforms'):raise ValueError('Select platforms and refresh the setup preview')
            current=project_setup_preview(db,p,id,{'platforms':config['platforms']})
            if data['plan_fingerprint']!=current['plan_fingerprint']:
                raise ValueError('Candidate setup changed; refresh the preview before creating the project')
        values=_normalize(db,p,{**config,'name':('Candidate Monitoring — '+w.name)[:255],
            'description':context_for(w),'search_mode':'KEYWORDS','primary_keywords':terms,
            'province':w.province,'regency_city':w.regency_city})
        if any(x not in MAPPING for x in json.loads(values['platforms_json'])):raise ValueError('Select supported Prism Discover platforms')
        c=MonitoringCampaign(**values,status='DRAFT',created_by=p['id'])
        if scope_key(c)!=scope_key(w):raise PermissionError('Project scope must match candidate scope')
        db.add(c);db.flush();old_context=None
    # Candidate-linked Projects use explicit Prism collection; never inherit
    # the previous ordinary Project's legacy next-run timestamp.
    c.next_run_at=None
    db.execute(text('INSERT INTO dev1_candidate_projects (campaign_id,watchlist_id,revision,created_by,created_at) VALUES (:c,:w,1,:a,:t)'),
               {'c':c.id,'w':w.id,'a':str(p['id']),'t':datetime.now(timezone.utc).isoformat()})
    audit(db,p,'MonitoringCampaign',c.id,'CANDIDATE_PROJECT_LINKED',{'candidate_id':str(w.id),'previous_context':old_context,'keywords':terms,'created':verb=='createCandidateProject'})
    return action(db,p,'candidateProjectStatus',id,{})
