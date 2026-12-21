"""Authenticated, read-only saved Watchlist evidence. Direct account collection lives separately.
No related-post provider requests, automatic reassessment or schema changes.
"""
from types import SimpleNamespace
import json
import hashlib
from datetime import date,datetime,timedelta,timezone
from .watchlist_independent_contract import (CONTRACT,approved_names,alias_matches,relation,source_key,capture_snapshot,capture_conflicts)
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

def saved_candidate_leads(db,p,w,names,result_id=None,result_ids=None):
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
    elif result_ids is not None:query=query.filter(EvidenceAssessment.result_id.in_(result_ids))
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

def count_grouped_sources(rows,accounts,names,leads,source_allowed):
    """Return source-group totals using the same role and dedup rules as profile_feed.
    Does not deserialize engagement/assessment/media or materialize full ORM objects.
    """
    counts={'OWN_POST':0,'THIRD_PARTY_MENTION':0}
    seen=set()
    for row in rows:
        if not source_allowed(row):continue
        role=relation(row,accounts,names)
        if not role and row.id in leads:role='THIRD_PARTY_MENTION'
        if not role:continue
        key=(source_key(row),role)
        if key not in seen:
            seen.add(key)
            counts[role]+=1
    return counts


def directory_counts(db,p,data):
    """One authorized, read-only scan for a bounded set of candidate count totals.
    Preserves the independent feed's alias, account, source-scope and dedup rules.
    """
    from sqlalchemy import func,or_,and_
    from .models import SourceAccount,SocialListeningResult
    from .watchlist_coverage_v13 import scope_key
    from .access import allowed
    from .watchlist_auto import identity
    ids=data.get('candidate_ids') if isinstance(data,dict) else None
    if not isinstance(ids,list) or not 1<=len(ids)<=8 or any(
        not (isinstance(k,(str,int)) and str(k).isdigit()) for k in ids):
        raise ValueError('Request 1-8 candidate IDs')
    keys=list(dict.fromkeys(str(int(k)) for k in ids))
    if len(keys)!=len(ids):raise ValueError('Duplicate candidate identifiers')
    specs=[];conditions=[]
    for key in keys:
        w=authorized_candidate(db,p,key)
        names=names_for(w)
        accounts={}
        for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).all():
            if allowed(p,a) and scope_key(a)==scope_key(w):
                k=identity(a)
                if all(k):accounts[k]=a
        leads=saved_candidate_leads(db,p,w,names)
        spec={'id':key,'candidate':w,'names':names,'accounts':accounts,'leads':leads,
              'seen':set(),'counts':{'OWN_POST':0,'THIRD_PARTY_MENTION':0},
              'run_scopes':{}}
        specs.append(spec)
        for name in names:
            alias=max(normalize_name(name).split(),key=len)
            escaped=alias.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            conditions.append(SocialListeningResult.text_content.ilike('%'+escaped+'%',escape='\\'))
        for (platform_key,account_handle) in accounts:
            names_platform=['x','twitter','twitter-ai-search'] if platform_key=='x' else [platform_key]
            conditions.append(and_(func.lower(SocialListeningResult.platform).in_(names_platform),
                func.lower(func.trim(SocialListeningResult.observed_handle)).in_([account_handle,'@'+account_handle])))
        if leads:conditions.append(SocialListeningResult.id.in_(list(leads)))
    if conditions:
        field_names=('id','run_id','platform','content_type','observed_handle',
                     'text_content','canonical_url','provider_result_id','provider')
        columns=tuple(getattr(SocialListeningResult,n) for n in field_names)
        rows=db.query(*columns).filter(or_(*conditions)).yield_per(400)
        for record in rows:
            row=SimpleNamespace(**dict(zip(field_names,record)))
            for spec in specs:
                role=relation(row,spec['accounts'],spec['names'])
                if not role and row.id in spec['leads']:role='THIRD_PARTY_MENTION'
                if not role:continue
                scope=spec['run_scopes']
                if row.run_id not in scope:
                    scope[row.run_id]=scoped_source(db,p,spec['candidate'],row)
                if not scope[row.run_id]:continue
                key=(source_key(row),role)
                if key in spec['seen']:continue
                spec['seen'].add(key)
                spec['counts'][role]+=1
    return {'contract':CONTRACT,'counts':{
        spec['id']:{'own_posts':spec['counts']['OWN_POST'],
                    'related_posts':spec['counts']['THIRD_PARTY_MENTION']} for spec in specs},
        'counts_only':True,'paid_provider_called':False}

def profile_feed(db,p,id,data):
    from sqlalchemy import func,or_,and_
    from .models import SourceAccount,SocialListeningResult,WatchlistAccountEvidence
    from .watchlist_coverage_v13 import scope_key
    from .access import allowed
    from .watchlist_auto import identity
    from .saved_assessment_views import saved_classifications_for_posts
    from .campaigns import _captured_post_metrics,_existing_thumbnail
    from .thumbnail_cache import stored_thumbnail_uri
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
    sort=str(data.get('sort','engagement')).lower()
    if sort not in ('engagement','latest','oldest'):raise ValueError('Invalid candidate feed sort')
    days=data.get('related_lookback_days')
    if days is not None and (type(days) is not int or not 1<=days<=365):raise ValueError('Choose 1–365 days or all saved dates')
    today=datetime.now(timezone.utc).date()
    cutoff=today-timedelta(days=days-1) if days is not None else None
    # Restrict cited-evidence reads to exact saved result IDs, but preserve
    # original identity, candidate and run-scope authorization checks.
    evidence_ids=data.get('evidence_result_ids')
    if evidence_ids is not None:
        if (not isinstance(evidence_ids,list) or not 1<=len(evidence_ids)<=40 or
                any(type(rid) is not int or rid<1 for rid in evidence_ids)):
            raise ValueError('Select up to 40 valid cited source identifiers')
        evidence_ids=set(evidence_ids)
    # Read-only, exact opaque keys already present in the authorized sentiment scope.
    source_keys=data.get('evidence_source_keys')
    if source_keys is not None:
        if (not isinstance(source_keys,list) or not 1<=len(source_keys)<=2000 or
                any(not isinstance(k,str) or len(k)!=64 or
                    any(ch not in '0123456789abcdef' for ch in k) for k in source_keys)):
            raise ValueError('Choose 1-2000 valid saved source identifiers')
        source_keys=set(source_keys)
    leads=(saved_candidate_leads(db,p,w,names,result_ids=evidence_ids)
           if evidence_ids is not None else saved_candidate_leads(db,p,w,names))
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
    if data.get('counts_only') is True:
        # Fast count-only projection: preserve original source identity,
        # authorization and relation semantics, without loading bulky payloads.
        columns=(SocialListeningResult.id,SocialListeningResult.run_id,
            SocialListeningResult.platform,SocialListeningResult.content_type,
            SocialListeningResult.observed_handle,SocialListeningResult.text_content,
            SocialListeningResult.canonical_url,SocialListeningResult.provider_result_id,
            SocialListeningResult.provider)
        run_scope={}
        def projected_rows():
            if not conditions:return
            query=(db.query(*columns).filter(or_(*conditions)))
            for record in query.yield_per(500):
                yield SimpleNamespace(**dict(zip((
                    'id','run_id','platform','content_type','observed_handle',
                    'text_content','canonical_url','provider_result_id','provider'),record)))
        def allowed_source(row):
            if row.run_id not in run_scope:
                run_scope[row.run_id]=scoped_source(db,p,w,row)
            return run_scope[row.run_id]
        count_only=count_grouped_sources(projected_rows(),accounts,names,leads,allowed_source)
        return {'contract':CONTRACT,'watchlist_id':str(w.id),
                'own_posts':count_only['OWN_POST'],
                'related_posts':count_only['THIRD_PARTY_MENTION'],
                'counts_only':True,'paid_provider_called':False}
    counts={'OWN_POST':0,'THIRD_PARTY_MENTION':0}
    groups={};roles_by_key={}
    # Scope-filtered candidate account links are preferred when choosing an
    # own-post representative. Never transfer a link to a different row.
    account_links=set()
    if accounts:
        link_query=db.query(WatchlistAccountEvidence.account_id,
            WatchlistAccountEvidence.result_id).filter(
                WatchlistAccountEvidence.account_id.in_([a.id for a in accounts.values()]))
        if evidence_ids is not None:
            link_query=link_query.filter(WatchlistAccountEvidence.result_id.in_(evidence_ids))
        account_links={(x.account_id,x.result_id) for x in link_query.yield_per(500)}
    # Each run's original scope is immutable during this read. Memoize decisions
    # within this request only; never share authorization across actors.
    run_scope={}
    if conditions:
        # Defer large raw-provider payloads, engagement JSON and media until
        # the selected page is known. Relation and dedup require only these fields.
        column_names=('id','run_id','platform','content_type','observed_handle',
                      'text_content','canonical_url','provider_result_id','provider','published_at')
        column_refs=tuple(getattr(SocialListeningResult,name) for name in column_names)
        query=db.query(*column_refs).filter(or_(*conditions))
        if evidence_ids is not None:
            query=query.filter(SocialListeningResult.id.in_(evidence_ids))
        query=query.order_by(
            SocialListeningResult.published_at.desc(),SocialListeningResult.id.desc())
        for record in query.yield_per(300):
            row=SimpleNamespace(**dict(zip(column_names,record)))
            if row.run_id not in run_scope:
                run_scope[row.run_id]=scoped_source(db,p,w,row)
            if not run_scope[row.run_id]:continue
            role=relation(row,accounts,names)
            if not role and row.id in leads:role='THIRD_PARTY_MENTION'
            if not role:continue
            key=source_key(row)
            # Keep contradictory own/related roles visible in their respective
            # tabs. Counts represent source groups per relation, not a global merge.
            roles_by_key.setdefault(key,set()).add(role)
            gkey=(key,role)
            snapshot=capture_snapshot(row)
            account=accounts.get((platform(row.platform),handle(row.observed_handle))) if role=='OWN_POST' else None
            linked=bool(account and (account.id,row.id) in account_links)
            eligible=role!='THIRD_PARTY_MENTION' or publication_in_window(row.published_at,cutoff,today)
            group=groups.get(gkey)
            if group is None:
                group={'key':key,'role':role,'count':0,'snapshot':snapshot,'reasons':set(),
                       'variants':[],'representative':None,'linked':False,'filtered_order':None}
                groups[gkey]=group;counts[role]+=1
            else:
                group['reasons'].update(capture_conflicts(group['snapshot'],snapshot))
            group['count']+=1
            # Retain bounded variant identifiers for the visible page only;
            # do not accumulate full source payloads or rewrite source rows.
            if len(group['variants'])<10:group['variants'].append(row.id)
            if not eligible:continue
            if group['representative'] is None:
                group['representative']=row.id;group['linked']=linked
                group['filtered_order']=(str(row.published_at or ''),row.id)
            elif linked and not group['linked']:
                group['representative']=row.id;group['linked']=True
    filtered=[g for g in groups.values() if g['representative'] is not None and (mode=='ALL' or mode==g['role'])]
    # Date-specific, already authorized saved posts for chart evidence inspection.
    # Apply before pagination so chart clicks never enumerate other dates.
    evidence_day=data.get('evidence_published_on')
    if evidence_day is not None:
        if not isinstance(evidence_day,str) or len(evidence_day)!=10:
            raise ValueError('Invalid daily evidence date')
        try:parsed_day=date.fromisoformat(evidence_day)
        except ValueError as exc:raise ValueError('Invalid daily evidence date') from exc
        if parsed_day>today:raise ValueError('Daily evidence date is in the future')
        filtered=[g for g in filtered if str(g['filtered_order'][0] or '')[:10]==evidence_day]
    if source_keys is not None:
        filtered=[g for g in filtered if hashlib.sha256(repr(g['key']).encode('utf-8')).hexdigest() in source_keys]
    central_view=None
    if data.get('include_central_relevance') is True:
        from .watchlist_relevance_inspection_v13 import WatchlistRelevanceInspection
        central_view=WatchlistRelevanceInspection(db,p,w,data.get('central_relevance','ALL'),mode)
        filtered=central_view.inspect_groups(filtered)
    # Sort the full authorized, deduplicated feed BEFORE pagination. Fetch only
    # the small metrics column for representatives rather than provider payloads.
    engagement_by_id={}
    if sort=='engagement':
        representative_ids=[g['representative'] for g in filtered]
        for offset in range(0,len(representative_ids),300):
            chunk=representative_ids[offset:offset+300]
            for row_id,raw in db.query(SocialListeningResult.id,SocialListeningResult.engagement_json).filter(
                    SocialListeningResult.id.in_(chunk)).all():
                engagement_by_id[row_id]=_captured_post_metrics(raw).get('engagement_total') or 0
    # Optional date scope for on-demand Candidate Intelligence briefing. Applied
    # after the same identity checks/dedup as the interactive Watchlist feed.
    published_after=data.get('published_after')
    if published_after is not None:
        if (not isinstance(published_after,str) or len(published_after)!=10):
            raise ValueError('Invalid candidate publication date filter')
        try:
            start_day=date.fromisoformat(published_after)
        except ValueError as exc:
            raise ValueError('Invalid candidate publication date filter') from exc
        if start_day>today:
            raise ValueError('Candidate publication date is in the future')
        filtered=[g for g in filtered if str(g['filtered_order'][0] or '')[:10]>=published_after]
    filtered.sort(key=lambda g:(
        engagement_by_id.get(g['representative'],0) if sort=='engagement' else 0,
        g['filtered_order'][0],g['filtered_order'][1]
    ),reverse=sort!='oldest')

    # Candidate Intelligence uses the SAME authorized, grouped saved source
    # population as Candidate Listening. Summaries never use AI assessment
    # flags or the currently visible page as a proxy for overall coverage.
    intelligence_metrics=None
    if data.get('include_intelligence_metrics') is True:
        representative_ids=list({g['representative'] for g in filtered})
        source_metrics={}
        for offset in range(0,len(representative_ids),300):
            chunk=representative_ids[offset:offset+300]
            for rid,published,engagement_raw in db.query(
                    SocialListeningResult.id,SocialListeningResult.published_at,
                    SocialListeningResult.engagement_json).filter(
                        SocialListeningResult.id.in_(chunk)).all():
                source_metrics[rid]=(published,_captured_post_metrics(engagement_raw).get('engagement_total'))
        from .candidate_intelligence_sentiment import sentiment_for_groups
        from .candidate_intelligence_review import reviewed_status_for_groups
        # One read across the same candidate-scoped, deduplicated source groups.
        # Sentiment is counted only where an authorized stored annotation exists.
        saved_tones=sentiment_for_groups(db,p,filtered)
        officer_violation_status=reviewed_status_for_groups(db,p,filtered)
        daily={}
        sentiment_sources=[]
        seen_keys=set()
        total_engagement=0
        known_engagement_posts=0
        undated_posts=0
        own=related=0
        recent_utc=datetime.now(timezone.utc).date()
        for group in filtered:
            # A contradictory own/related classification is reported to review;
            # it must not inflate the distinct captured-source trend.
            if group['key'] in seen_keys:continue
            seen_keys.add(group['key'])
            if group['role']=='OWN_POST':own+=1
            else:related+=1
            published,metric=source_metrics.get(group['representative'],('',None))
            raw_date=str(published or '')[:10]
            try:published_day=date.fromisoformat(raw_date)
            except (TypeError,ValueError):undated_posts+=1;continue
            if published_day>recent_utc:continue
            day=daily.setdefault(raw_date,{'date':raw_date,'mentions':0,'engagement':0,
                'engagement_available_posts':0,'own_posts':0,'related_posts':0,
                'sentiment_counts':{'positive':0,'neutral':0,'negative':0}})
            day['mentions']+=1
            tone=saved_tones.get(group['key'])
            if tone in ('POSITIVE','NEUTRAL','NEGATIVE'):
                day['sentiment_counts'][tone.lower()]+=1
            if data.get('include_sentiment_sources') is True and 0 <= (recent_utc-published_day).days < 90:
                # Opaque canonical identity, day and existing classification;
                # no post text, URLs, handles or author information.
                sentiment_sources.append({
                    'source_key':hashlib.sha256(repr(group['key']).encode('utf-8')).hexdigest(),
                    'date':raw_date,
                    'tone':tone.lower() if tone in ('POSITIVE','NEUTRAL','NEGATIVE') else None})
            day['own_posts' if group['role']=='OWN_POST' else 'related_posts']+=1
            if metric is not None:
                day['engagement']+=metric
                day['engagement_available_posts']+=1
        intelligence_metrics={
            'contract':'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
            'source':'INDEPENDENT_WATCHLIST_AUTHORIZED_SAVED_EVIDENCE',
            'total_unique_saved_posts':len(seen_keys),
            'own_posts':own,'related_posts':related,
            'undated_posts':undated_posts,
            'daily':sorted(daily.values(),key=lambda x:x['date']),
            'reported_engagement_only':True,
            'violation_status':officer_violation_status,
            'violation_status_basis':'CURRENT_AUTHORIZED_HUMAN_OFFICER_DECISIONS_ONLY',
            'sentiment_basis':'AUTHORIZED_SAVED_ASSESSMENT_OR_OFFICER_CORRECTION',
            'sentiment_denominator':'CLASSIFIED_SAVED_POSTS_ONLY',
            **({'sentiment_sources':sentiment_sources}
               if data.get('include_sentiment_sources') is True else {}),
            'paid_provider_called':False,
        }
    if data.get('metrics_only') is True:
        if data.get('include_intelligence_metrics') is not True:
            raise ValueError('Metrics-only reads require the intelligence metrics contract')
        # Do not load the paginated post's full ORM row, thumbnails or linked
        # assessment payloads when only dashboard metrics are requested.
        return {'contract':CONTRACT,'watchlist_id':str(w.id),
                'intelligence_metrics':intelligence_metrics,
                'paid_provider_called':False,'metrics_only':True}
    total=len(filtered)
    visible=filtered[(page-1)*size:page*size]
    source_ids={g['representative'] for g in visible}
    source_ids.update(rid for g in visible for rid in g['variants'])
    rows_by_id={r.id:r for r in db.query(SocialListeningResult).filter(SocialListeningResult.id.in_(source_ids)).all()} if source_ids else {}
    selected=[(rows_by_id[g['representative']],g['role'],g) for g in visible if g['representative'] in rows_by_id]
    saved=saved_classifications_for_posts(db,p,[row for row,_,_ in selected])
    links=account_links
    posts=[]
    for row,role,group in selected:
        account=accounts.get((platform(row.platform),handle(row.observed_handle))) if role=='OWN_POST' else None
        linked=bool(account and (account.id,row.id) in links)
        matches=alias_matches((row.text_content or '')[:5000],names) if role=='THIRD_PARTY_MENTION' else []
        match_method=('REGISTERED_ACCOUNT_EVIDENCE_LINK' if linked else 'REGISTERED_HANDLE_MATCH') if role=='OWN_POST' else (
            'EXACT_REGISTERED_ALIAS' if any(m['match_method']=='EXACT_REGISTERED_ALIAS' for m in matches) else
            'NORMALIZED_ALIAS' if matches else 'SAVED_AI_CANDIDATE_SIGNAL' if row.id in leads else 'REFERENCE_OUTSIDE_DISPLAY_EXCERPT')
        reasons=set(group['reasons'])
        if len(roles_by_key[group['key']])>1:reasons.add('RELATION_CONFLICT')
        variants=[]
        for rid in group['variants']:
            other=rows_by_id.get(rid)
            if rid==row.id or not other or not scoped_source(db,p,w,other):continue
            variants.append({'id':str(other.id),'text':(other.text_content or '')[:1000],
                             'published_at':other.published_at,'platform':other.platform})
        posts.append({'id':str(row.id),'canonical_source_id':'social:'+str(row.id),
            'source_group_id':hashlib.sha256(repr(group['key']).encode('utf-8')).hexdigest(),
            'source_group':{'record_count':group['count'],'status':'REVIEW_VARIANTS' if reasons else 'SAVED_SOURCE_GROUP',
                            'reasons':sorted(reasons),'other_captures':variants,
                            'additional_captures_omitted':max(0,group['count']-1-len(variants)),
                            'automatic_merge':False,'assessment_reuse_authorized':False},
            'canonical_candidate_id':'candidate:'+str(w.id),'account_evidence_link_verified':linked,
            'relation':role,'text':(row.text_content or '')[:5000],'url':row.canonical_url,
            'platform':row.platform,'author_name':row.author_name,'published_at':row.published_at,
            'content_type':row.content_type,'observed_handle':row.observed_handle,
            'thumbnail_url':stored_thumbnail_uri(db,row) or _existing_thumbnail(row),
            'identity_status':'REGISTERED_HANDLE_MATCH_NOT_PERSONAL_AUTHORSHIP' if role=='OWN_POST' else 'NAME_MATCH_UNVERIFIED',
            'match_method':match_method,'alias_matches':matches,'saved_candidate_leads':leads.get(row.id,[]) if role=='THIRD_PARTY_MENTION' else [],
            'candidate_attribution_status':'ACCOUNT_ASSOCIATION_ONLY' if role=='OWN_POST' else 'CONTEXT_ASSESSMENT_PENDING',
            'candidate_identity_confirmed':False,
            'saved_assessments':saved.get(row.id,[]),**_captured_post_metrics(row.engagement_json),
            **({'central_relevance':central_view.labels.get(str(row.id))} if central_view and central_view.available else {})})
    return {'contract':CONTRACT,'watchlist_id':str(w.id),'posts':posts,'page':page,'page_size':size,
            'relation':mode,'sort':sort,'total':total,'own_posts':counts['OWN_POST'],'related_posts':counts['THIRD_PARTY_MENTION'],
            'approved_names':names,'canonical_candidate_id':'candidate:'+str(w.id),
            **({'central_relevance':central_view.payload()} if central_view else {}),
            'related_lookback_days':days,'source_group_conflicts':sum(bool(g['reasons'] or len(roles_by_key[g['key']])>1) for g in filtered),'related_source':'AUTHORIZED_SAVED_EVIDENCE_ONLY','additional_collection_credits':0,
            **({'intelligence_metrics':intelligence_metrics} if intelligence_metrics is not None else {}),
            'paid_provider_called':False,'publication_authorized':False}

def related_search(db,p,id,data,execute=False):
    # Old browser sessions and direct API calls must not bypass the cost boundary.
    authorized_candidate(db,p,id,manage=True)
    raise ValueError('Independent related-post collection is disabled. Use saved Watchlist evidence or Social Listening Projects.')


def candidate_intelligence_metrics_batch(db, profile, data):
    """One scoped request for all registered candidate metrics.

    Reuses profile_feed's identical authorization, dedup, sentiment and
    officer-review semantics. Only the small dashboard projection is returned.
    The in-memory cache is short lived, scoped to the full authenticated profile,
    and never survives a manual metrics refresh.
    """
    from .access import has, allowed
    from .models import WatchlistItem
    from .candidate_metrics_read_cache import read
    if not has(profile,'view_intelligence'):
        raise PermissionError('No candidate intelligence permission')
    if not isinstance(data,dict):
        raise ValueError('Invalid candidate metrics request')
    ids=data.get('candidate_ids')
    if not isinstance(ids,list) or len(ids)>60 or any(
            type(x) is not int or x<1 for x in ids):
        raise ValueError('Provide up to 60 registered candidate IDs')
    if len(set(ids))!=len(ids):
        raise ValueError('Candidate IDs must be distinct')
    requested=sorted(ids)
    if not requested:
        return {'contract':'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
                'metrics':{},'paid_provider_called':False}
    # Re-authorize on EVERY request, including cache hits; never reuse a cached
    # result after registry access changes without checking the caller's rights.
    selected=db.query(WatchlistItem).filter(
        WatchlistItem.id.in_(requested),
        WatchlistItem.type=='Candidate',
        WatchlistItem.status!='Inactive').all()
    if len(selected)!=len(requested) or any(not allowed(profile,c) for c in selected):
        raise PermissionError('Candidate metrics are not available in this scope')
    def calculate():
        result={}
        for candidate_id in requested:
            view=profile_feed(db,profile,str(candidate_id),{
                'relation':'ALL','sort':'latest','page':1,'page_size':1,
                'include_intelligence_metrics':True,'metrics_only':True,
                'include_sentiment_sources':data.get('include_sentiment_sources') is True})
            metrics=view.get('intelligence_metrics')
            if not metrics or metrics.get('contract')!='BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1':
                raise ValueError('Candidate metrics contract is unavailable')
            result[str(candidate_id)]=metrics
        return {'contract':'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
                'metrics':result,'paid_provider_called':False}
    from datetime import datetime, timezone
    return read(profile,{'candidate_ids':requested,
                'include_sentiment_sources':data.get('include_sentiment_sources') is True,
                'utc_date':datetime.now(timezone.utc).date().isoformat()},
                calculate,force=data.get('force_refresh') is True)
