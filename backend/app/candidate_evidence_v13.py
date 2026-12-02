"""Explicit candidate-only evidence adapter. Read-only; no queue, provider or writes."""

def load_candidate_only_evidence(db,actor,campaign_id,result_id):
    from .access import allowed,has
    from .models import MonitoringCampaign,CampaignEvidence,SocialListeningResult
    from .socialcrawl import _result_in_scope
    from .candidate_registry import resolver_for_pilot
    from .intelligence_assessment_v13 import Evidence
    if not has(actor,'view_intelligence'):raise PermissionError('Not permitted')
    campaign=db.get(MonitoringCampaign,int(campaign_id))
    if not campaign or not allowed(actor,campaign):raise PermissionError('Campaign unavailable')
    link=db.query(CampaignEvidence).filter_by(campaign_id=campaign.id,
         result_id=int(result_id),match_method='WATCHLIST_ACCOUNT').one_or_none()
    item=db.get(SocialListeningResult,int(result_id)) if link else None
    if not item or not _result_in_scope(db,actor,item):raise PermissionError('Evidence unavailable')
    # Existing resolver snapshots are scoped to the active campaign creator.
    # Do not pass another principal's snapshot through this adapter.
    if str(actor.get('id'))!=str(campaign.created_by):raise PermissionError('Campaign creator required')
    resolver,channel=resolver_for_pilot(db,campaign,item)
    if not channel or len(resolver._channel(channel))!=1:raise ValueError('Unresolved candidate account evidence')
    if not (item.text_content or '').strip():raise ValueError('Source text unavailable')
    return Evidence(str(item.id),item.text_content[:5000],'CANDIDATE_TRACKING'),resolver,channel

def load_independent_watchlist_evidence(db,actor,watchlist_id,result_id):
    """Read authorized evidence; no campaign dependency, provider or DB writes.

    A matching public handle is not a verified account/evidence association.
    Only an existing stored link can supply the channel hint to the assessor.
    """
    from .access import allowed,has
    from .models import WatchlistItem,SourceAccount,SocialListeningResult,WatchlistAccountEvidence,SocialListeningRun
    from .candidate_identity_v13 import CandidateResolver
    from .watchlist_independent import authorized_candidate,scoped_source,names_for,saved_candidate_leads
    from .watchlist_independent_contract import relation
    from .watchlist_auto import identity
    from .watchlist_coverage_v13 import scope_key
    from .intelligence_assessment_v13 import Evidence
    if not has(actor,'review_ai_suggestions'):raise PermissionError('Assessment permission required')
    watch=authorized_candidate(db,actor,watchlist_id)
    if watch.status!='Active':raise ValueError('Activate candidate tracking first')
    item=db.get(SocialListeningResult,int(result_id)) if str(result_id or '').isdigit() else None
    if not item or not scoped_source(db,actor,watch,item):raise PermissionError('Evidence unavailable')
    from .candidate_references_v13 import configured_participations, participations_for
    official=configured_participations()
    rows=[];selected_accounts={};links=[]
    for w in db.query(WatchlistItem).filter_by(type='Candidate').order_by(WatchlistItem.id).all():
        if w.status=='Inactive' or not allowed(actor,w) or scope_key(w)!=scope_key(watch):continue
        channels=[]
        for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).order_by(SourceAccount.id).all():
            if not allowed(actor,a) or scope_key(a)!=scope_key(w):continue
            key=identity(a)
            if not all(key):continue
            channels.append({'account_id':str(a.id),'platform':key[0],'handle':key[1],'registered':True})
            if w.id==watch.id:selected_accounts[key]=a
            if db.get(WatchlistAccountEvidence,{'account_id':a.id,'result_id':item.id}):
                if relation(item,{key:a},[])=='OWN_POST':
                    links.append({'account_id':str(a.id),'platform':key[0],'handle':key[1],'evidence_link_verified':True})
        cid='candidate:'+str(w.id)
        rows.append({'id':cid,'name':w.name,'aliases':names_for(w),'channels':channels,
                     'participations':participations_for(official,cid,w.name)})
    role=relation(item,selected_accounts,names_for(watch))
    if not role and item.id in saved_candidate_leads(db,actor,watch,names_for(watch),item.id):role='THIRD_PARTY_MENTION'
    if not role:raise PermissionError('Evidence is not associated with this profile')
    if not (item.text_content or '').strip():raise ValueError('Source text unavailable')
    resolver=CandidateResolver(rows,require_literal_alias=True)
    channel=links[0] if len(links)==1 and len(resolver._channel(links[0]))==1 else None
    import json
    original=db.get(SocialListeningRun,item.run_id)
    try:metadata=json.loads(original.query_json or '{}') if original else {}
    except (ValueError,TypeError):metadata={}
    if not isinstance(metadata,dict):metadata={}
    # Missing metadata is not an implicit nationwide grant. Include the original
    # recorded scope (or explicit unknown marker) in assessment compatibility.
    original_scope={k:metadata[k] if isinstance(metadata.get(k),str) else None for k in ('province','regency_city')}
    # Compatibility is exact to the stored capture, not only its first 5000
    # characters. Keep the digest internal to the input contract; the prompt
    # still receives only the bounded excerpt.
    import hashlib
    from .assessment_lifecycle_v13 import canonical_json
    snapshot={'source_id':str(item.id),'run_id':str(item.run_id),
              'provider':item.provider,'provider_result_id':item.provider_result_id,
              'platform':item.platform,'content_type':item.content_type,
              'canonical_url':item.canonical_url,'observed_handle':item.observed_handle,
              'published_at':item.published_at,'text_content':item.text_content}
    capture_digest=hashlib.sha256(canonical_json(snapshot).encode()).hexdigest()
    scope={'kind':'WATCHLIST','name':watch.name,'aliases':names_for(watch),
           'capture_snapshot_digest':capture_digest,'capture_text_truncated':len(item.text_content)>5000,
           'capture_relation':role,'tracked_candidate_id':'candidate:'+str(watch.id),
           'candidate_scope':list(scope_key(watch)),'original_collection_scope':original_scope,
           'objective':'Determine whether the source actually refers to the tracked individual. A normalized nickname alone is a discovery hint; distinguish other people, unrelated uses and insufficient context. Do not presume identity or involvement.'}
    return Evidence(str(item.id),item.text_content[:5000],'CANDIDATE_TRACKING',monitoring_context=scope),resolver,channel
