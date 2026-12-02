"""Authenticated, read-only saved Watchlist evidence. Direct account collection lives separately.
No related-post provider requests, automatic reassessment or schema changes.
"""
from types import SimpleNamespace
import json
from datetime import date,datetime,timedelta,timezone
from .watchlist_independent_contract import (CONTRACT,approved_names,alias_matches,relation,source_key)
from .candidate_identity_v13 import platform,handle,normalize_name,literal_name

def names_for(w):
    from .candidate_registry import aliases_for
    return approved_names(w.name,aliases_for(w))

def candidate_scope(w):
    return {'geographic_scope':'Regency/City' if w.regency_city else 'Province' if w.province else 'Nationwide',
            'province':w.province,'regency_city':w.regency_city}

def scoped_source(db,p,w,row):
    from .socialcrawl import _result_in_scope
    return _result_in_scope(db,p,row) and _result_in_scope(db,candidate_scope(w),row)

def authorized_candidate(db,p,id,manage=False):
    from .access import allowed,has
    from .models import WatchlistItem
    if not has(p,'view_intelligence') or (manage and not has(p,'manage_watchlist')):
        raise PermissionError('Not permitted')
    w=db.get(WatchlistItem,int(id)) if str(id or '').isdigit() else None
    if not w or w.type!='Candidate' or not allowed(p,w):
        raise PermissionError('Candidate unavailable')
    return w

def create_independent(db,p,data):
    from .access import allowed,has
    from .registry import registry_action
    if not has(p,'manage_watchlist'):raise PermissionError('Not permitted')
    payload={k:data[k] for k in ('name','candidate_aliases','description','priority') if k in data}
    payload.update(type='Candidate',status='Active',
                   province=p.get('province','') if p.get('geographic_scope')!='Nationwide' else '',
                   regency_city=p.get('regency_city','') if p.get('geographic_scope')=='Regency/City' else '')
    if not allowed(p,SimpleNamespace(**payload)):raise PermissionError('Candidate scope unavailable')
    return registry_action(db,p,'createWatchlist',payload)

def saved_candidate_leads(db,p,w,names,result_id=None):
    """Existing latest authorized AI name signals are discovery leads only.
    No inference from a project name, raw unapproved metadata or stale assessment.
    Source-run scope is checked by the caller before exposing a record.
    """
    from sqlalchemy import or_
    from sqlalchemy.orm import aliased
    from .models import EvidenceAssessment,CampaignEvidence,MonitoringCampaign
    from .access import allowed
    keys={normalize_name(n) for n in names}
    if not keys:return {}
    newer=aliased(EvidenceAssessment)
    query=db.query(EvidenceAssessment).join(CampaignEvidence,
        (CampaignEvidence.campaign_id==EvidenceAssessment.campaign_id)&
        (CampaignEvidence.result_id==EvidenceAssessment.result_id)).filter(
        CampaignEvidence.match_method!='WATCHLIST_ACCOUNT',
        EvidenceAssessment.relevance_label.in_(['RELEVANT','HIGHLY_RELEVANT']),
        EvidenceAssessment.model_version!='PRISM_PENDING_OPENAI',
        ~db.query(newer.id).filter(newer.campaign_id==EvidenceAssessment.campaign_id,
            newer.result_id==EvidenceAssessment.result_id,
            newer.assessment_version>EvidenceAssessment.assessment_version).exists())
    # Prefilter on the longest literal token; validate the parsed signal below.
    query=query.filter(or_(*(EvidenceAssessment.candidate_signals_json.ilike('%'+max(key.split(),key=len)+'%') for key in keys)))
    if result_id is not None:query=query.filter(EvidenceAssessment.result_id==result_id)
    campaigns={};out={}
    for row in query.yield_per(200):
        if row.campaign_id not in campaigns:
            campaign=db.get(MonitoringCampaign,row.campaign_id)
            campaigns[row.campaign_id]=bool(campaign and allowed(p,campaign) and allowed(candidate_scope(w)|{'status':'Active'},campaign))
        if not campaigns[row.campaign_id]:continue
        try:signals=json.loads(row.candidate_signals_json or '[]')
        except (ValueError,TypeError):continue
        if not isinstance(signals,list):continue
        for raw in signals:
            name=raw if isinstance(raw,str) else (raw.get('name') or raw.get('value') if isinstance(raw,dict) else None)
            if not isinstance(name,str) or normalize_name(name) not in keys:continue
            trace={'campaign_id':str(row.campaign_id),'assessment_version':row.assessment_version,'observed_reference':name}
            items=out.setdefault(row.result_id,[])
            if trace not in items:items.append(trace)
    return out

def publication_in_window(value,cutoff,today):
    if cutoff is None:return True
    try:day=date.fromisoformat(str(value or '')[:10])
    except ValueError:return False
    return cutoff<=day<=today

def profile_feed(db,p,id,data):
    from sqlalchemy import func,or_,and_
    from .models import SourceAccount,SocialListeningResult,WatchlistAccountEvidence
    from .watchlist_coverage_v13 import scope_key
    from .access import allowed
    from .watchlist_auto import identity
    from .saved_assessment_views import saved_classifications_for_posts
    from .campaigns import _captured_post_metrics
    w=authorized_candidate(db,p,id)
    names=names_for(w)
    accounts={}
    for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).all():
        if allowed(p,a) and scope_key(a)==scope_key(w):
            key=identity(a)
            if all(key):accounts[key]=a
    try:
        page=max(1,min(10000,int(data.get('page',1))));size=max(1,min(50,int(data.get('page_size',20))))
    except (TypeError,ValueError):raise ValueError('Invalid pagination')
    mode=data.get('relation','ALL')
    if mode not in ('ALL','OWN_POST','THIRD_PARTY_MENTION'):raise ValueError('Invalid relation')
    days=data.get('related_lookback_days')
    if days is not None and (type(days) is not int or not 1<=days<=365):raise ValueError('Choose 1–365 days or all saved dates')
    today=datetime.now(timezone.utc).date()
    cutoff=today-timedelta(days=days-1) if days is not None else None
    leads=saved_candidate_leads(db,p,w,names)
    conditions=[]
    for alias in names:
        # SQL prefilter on the longest normalized token; exact whole-name
        # predicate below accepts punctuation-separated variants without broadening identity.
        alias=max(normalize_name(alias).split(),key=len)
        escaped=alias.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        conditions.append(SocialListeningResult.text_content.ilike('%'+escaped+'%',escape='\\'))
    for (pkey,h) in accounts:
        names_platform=['x','twitter','twitter-ai-search'] if pkey=='x' else [pkey]
        conditions.append(and_(func.lower(SocialListeningResult.platform).in_(names_platform),
            func.lower(func.trim(SocialListeningResult.observed_handle)).in_([h,'@'+h])))
    if leads:conditions.append(SocialListeningResult.id.in_(list(leads)))
    counts={'OWN_POST':0,'THIRD_PARTY_MENTION':0};seen=set();selected=[];total=0
    # Each run's original scope is immutable during this read. Memoize decisions
    # within this request only; never share authorization across actors.
    run_scope={}
    if conditions:
        query=db.query(SocialListeningResult).filter(or_(*conditions)).order_by(
            SocialListeningResult.published_at.desc(),SocialListeningResult.id.desc())
        for row in query.yield_per(200):
            if row.run_id not in run_scope:
                run_scope[row.run_id]=scoped_source(db,p,w,row)
            if not run_scope[row.run_id]:continue
            role=relation(row,accounts,names)
            if not role and row.id in leads:role='THIRD_PARTY_MENTION'
            if not role:continue
            key=source_key(row)
            if key in seen:continue
            seen.add(key);counts[role]+=1
            if mode!='ALL' and mode!=role:continue
            if role=='THIRD_PARTY_MENTION' and not publication_in_window(row.published_at,cutoff,today):continue
            if (page-1)*size<=total<page*size:selected.append((row,role))
            total+=1
    saved=saved_classifications_for_posts(db,p,[row for row,_ in selected])
    # A handle match alone remains a hint, not a verified account evidence link.
    links=set()
    if accounts and selected:
        links={(x.account_id,x.result_id) for x in db.query(WatchlistAccountEvidence).filter(
            WatchlistAccountEvidence.account_id.in_([a.id for a in accounts.values()]),
            WatchlistAccountEvidence.result_id.in_([row.id for row,_ in selected])).all()}
    posts=[]
    for row,role in selected:
        account=accounts.get((platform(row.platform),handle(row.observed_handle))) if role=='OWN_POST' else None
        linked=bool(account and (account.id,row.id) in links)
        matches=alias_matches((row.text_content or '')[:5000],names) if role=='THIRD_PARTY_MENTION' else []
        match_method=('REGISTERED_ACCOUNT_EVIDENCE_LINK' if linked else 'REGISTERED_HANDLE_MATCH') if role=='OWN_POST' else (
            'EXACT_REGISTERED_ALIAS' if any(m['match_method']=='EXACT_REGISTERED_ALIAS' for m in matches) else
            'NORMALIZED_ALIAS' if matches else 'SAVED_AI_CANDIDATE_SIGNAL' if row.id in leads else 'REFERENCE_OUTSIDE_DISPLAY_EXCERPT')
        posts.append({'id':str(row.id),'canonical_source_id':'social:'+str(row.id),
            'canonical_candidate_id':'candidate:'+str(w.id),'account_evidence_link_verified':linked,
            'relation':role,'text':(row.text_content or '')[:5000],'url':row.canonical_url,
            'platform':row.platform,'author_name':row.author_name,'published_at':row.published_at,
            'identity_status':'REGISTERED_HANDLE_MATCH_NOT_PERSONAL_AUTHORSHIP' if role=='OWN_POST' else 'NAME_MATCH_UNVERIFIED',
            'match_method':match_method,'alias_matches':matches,'saved_candidate_leads':leads.get(row.id,[]) if role=='THIRD_PARTY_MENTION' else [],
            'candidate_attribution_status':'ACCOUNT_ASSOCIATION_ONLY' if role=='OWN_POST' else 'CONTEXT_ASSESSMENT_PENDING',
            'candidate_identity_confirmed':False,
            'saved_assessments':saved.get(row.id,[]),**_captured_post_metrics(row.engagement_json)})
    return {'contract':CONTRACT,'watchlist_id':str(w.id),'posts':posts,'page':page,'page_size':size,
            'relation':mode,'total':total,'own_posts':counts['OWN_POST'],'related_posts':counts['THIRD_PARTY_MENTION'],
            'approved_names':names,'canonical_candidate_id':'candidate:'+str(w.id),
            'related_lookback_days':days,'related_source':'AUTHORIZED_SAVED_EVIDENCE_ONLY','additional_collection_credits':0,
            'paid_provider_called':False,'publication_authorized':False}

def related_search(db,p,id,data,execute=False):
    # Old browser sessions and direct API calls must not bypass the cost boundary.
    authorized_candidate(db,p,id,manage=True)
    raise ValueError('Independent related-post collection is disabled. Use saved Watchlist evidence or Social Listening Projects.')
