import json
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import urlparse, urlunparse
from sqlalchemy.orm import Session
from .models import *
from .serializers import *
from .access import *
from .domain import clean

def _category_phrases(db, category_id):
    return [{'id':str(x.id),'phrase':x.phrase,'active':x.active} for x in db.query(IssueCategoryPhrase).filter(IssueCategoryPhrase.category_id==category_id).order_by(IssueCategoryPhrase.id).all()]

def _validated_category_phrases(raw):
    if not isinstance(raw,list): raise ValueError('Category phrases must be a list')
    if len(raw)>40: raise ValueError('Maximum 40 phrases per category')
    phrases={}
    for item in raw:
        phrase=clean(item,160).strip()
        normalized=' '.join(phrase.casefold().split())
        if not normalized: raise ValueError('Empty category phrase is not allowed')
        phrases[normalized]=phrase
    return phrases

def _sync_category_phrases(db,category_id,raw):
    incoming=_validated_category_phrases(raw)
    current={x.normalized_phrase:x for x in db.query(IssueCategoryPhrase).filter(IssueCategoryPhrase.category_id==category_id).all()}
    for norm,phrase in incoming.items():
        if norm in current:
            current[norm].active=True
        else:
            db.add(IssueCategoryPhrase(category_id=category_id,phrase=phrase,normalized_phrase=norm,active=True))
    for norm,row in current.items():
        if norm not in incoming: row.active=False


WATCHLIST_STATUSES={'Active','Under Review','Inactive'}
WATCHLIST_PRIORITIES={'Critical','High','Medium','Low'}

def _norm(value):
    return ' '.join(str(value or '').strip().lower().split())

def _require_watchlist(db,p,id):
    w=db.get(WatchlistItem,int(id)) if str(id or '').isdigit() else None
    if not w or w.status == 'Archived' or not allowed(p,w): raise ValueError('Watchlist item unavailable')
    return w

def _normalize_url(value):
    raw=clean(value,2000)
    try: parsed=urlparse(raw)
    except Exception: parsed=None
    if not parsed or parsed.scheme.lower() not in ('http','https') or not parsed.hostname:
        raise ValueError('Public URL must be a valid http(s) URL')
    host=parsed.hostname.lower()
    port=f':{parsed.port}' if parsed.port else ''
    path=(parsed.path or '').rstrip('/')
    return urlunparse((parsed.scheme.lower(),host+port,path,'',parsed.query,''))

ACCOUNT_PLATFORM_HOSTS={
    'instagram':('instagram.com',),
    'tiktok':('tiktok.com',),
    'youtube':('youtube.com',),
    'facebook':('facebook.com','fb.com','fb.me'),
    'x':('x.com','twitter.com'),
    'twitter':('x.com','twitter.com'),
    'threads':('threads.net','threads.com'),
    'reddit':('reddit.com',),
    'linkedin':('linkedin.com',),
}

def _validate_account_domain(platform,url):
    allowed=ACCOUNT_PLATFORM_HOSTS.get(str(platform or '').strip().casefold())
    if not allowed:return
    hostname=(urlparse(url).hostname or '').lower()
    if not any(hostname==domain or hostname.endswith('.'+domain) for domain in allowed):
        raise ValueError('The public account URL must match the selected '+platform+' platform')

def _normalize_handle(value):
    raw=clean(value,255).replace(' ','')
    if not raw: return ''
    return raw if raw.startswith('@') else '@'+raw

def _duplicate_watchlist(db,data,exclude_id=None):
    name=_norm(data.get('name')); type_=_norm(data.get('type')); province=_norm(data.get('province')); city=_norm(data.get('regency_city'))
    if not name: return None
    for row in db.query(WatchlistItem).all():
        if exclude_id and row.id==exclude_id: continue
        if _norm(row.name)==name and _norm(row.type)==type_ and _norm(row.province)==province and _norm(row.regency_city)==city:
            return row
    return None

def _account_duplicate(db,watchlist_id,url,platform,handle,exclude_id=None):
    for row in db.query(SourceAccount).filter(SourceAccount.watchlist_id==watchlist_id).all():
        if exclude_id and row.id==exclude_id: continue
        if _norm(row.url)==_norm(url): return row
        if handle and _norm(row.platform)==_norm(platform) and _norm(row.handle)==_norm(handle): return row
    return None

def _validate_candidate_profile(db,w,platform,url,handle,exclude_id=None):
    """Do not create conflicting account identities or reassign stored evidence."""
    from types import SimpleNamespace
    from .watchlist_auto import identity,SUPPORTED
    from .models import WatchlistAccountEvidence
    p,h=identity(SimpleNamespace(platform=platform,url=url,handle=handle))
    if w.type!='Candidate' or p not in SUPPORTED:return handle
    if not h:raise ValueError('Enter the public profile URL and matching handle, not a post URL')
    if db.bind.dialect.name=='postgresql':
        from sqlalchemy import text
        db.execute(text('SELECT pg_advisory_xact_lock(8700876)'))
    for account in db.query(SourceAccount).all():
        if account.id==exclude_id:
            if identity(account)!=(p,h) and db.query(WatchlistAccountEvidence.result_id).filter_by(account_id=account.id).first():
                raise ValueError('This profile has saved evidence; register a new profile instead of reassigning it')
            continue
        if identity(account)==(p,h):
            raise ValueError('This public profile is already registered; ask an authorized officer to review the existing identity')
    return '@'+h

def registry_action(db:Session,p,action,data,id=None):
    if p.get('status')!='Active': raise PermissionError('BAWASLU account access is inactive')
    if action=='myAccess': return {'access':p}
    # Protect every Watchlist, source and account listing action at the API boundary.
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    if action=='dev1PublicDocumentPhase2Evaluation':
        from .assessment_public_document_phase2_run_20261207 import action as phase2_action
        return phase2_action(db,p,data or {})
    if action=='dev1PublicDocumentPairEvaluation':
        from .assessment_public_document_pair_20261207 import action as pair_action
        return pair_action(db,p,data or {})
    if action=='dev1PublicDocumentDemo':
        from .assessment_public_document_demo_20261207 import public_document_demo
        return public_document_demo(p,data or {})
    if action=='dev1ReferenceReview':
        from .assessment_reference_readonly_20261207 import reference_review
        return reference_review(p,data or {})
    if action=='watchlistSummary':
        # Lightweight, permission-scoped registry context for Command Centre.
        # Archived monitoring profiles remain stored but never surface in the
        # officer directory or aggregate counters.
        # Priority is officer-assigned monitoring priority, never AI risk.
        items=[x for x in db.query(WatchlistItem).filter(WatchlistItem.type=='Candidate')
               .order_by(WatchlistItem.id).all() if x.status != 'Archived' and allowed(p,x)]
        return {'items':[{'id':str(x.id),'name':x.name,'priority':x.priority,
                          'status':x.status,'type':x.type}
                         for x in items],
                'source':'REGISTERED_WATCHLIST_PROFILES',
                'paid_provider_called':False}
    if action=='list':
        # Candidate-only view prevents unrelated taxonomy/source queries on
        # every account registration; the full legacy response is unchanged.
        candidate_only=(data or {}).get('view')=='candidate_watchlist' if isinstance(data,dict) else False
        query=db.query(WatchlistItem)
        if candidate_only:query=query.filter(WatchlistItem.type=='Candidate')
        items=[x for x in query.order_by(WatchlistItem.created_at.desc()).all()
               if x.status != 'Archived' and allowed(p,x)]
        ids={x.id for x in items}
        accounts=[a for a in db.query(SourceAccount).filter(SourceAccount.watchlist_id.in_(ids)).all() if allowed(p,a)] if ids else []
        if candidate_only:
            return {'items':[watchlist(x) for x in items],
                    'accounts':[source_account(x) for x in accounts]}
        rels=[x for x in db.query(EntityRelationship).all() if x.from_id in ids and x.to_id in ids]
        sources=[x for x in db.query(DataSource).all() if allowed(p,x)]
        cats=db.query(IssueCategory).order_by(IssueCategory.sort_order,IssueCategory.name).all()
        return {'items':[watchlist(x) for x in items],'accounts':[source_account(x) for x in accounts],'relationships':[relationship(x) for x in rels],'sources':[{'id':str(x.id),'name':x.name,'source_type':x.source_type,'description':x.description,'status':x.status,'province':x.province,'regency_city':x.regency_city} for x in sources],'categories':[{'id':str(x.id),'name':x.name,'active':x.active,'sort_order':x.sort_order,'phrases':_category_phrases(db,x.id)} for x in cats]}

    if action in ('candidateIntelligenceAutoSettingsGet','candidateIntelligenceAutoSettingsSave'):
        from .candidate_intelligence_settings import action as candidate_auto_settings_action
        return candidate_auto_settings_action(db,p,action,data or {})

    if action in ('candidateIntelligenceLandscapeStatus','candidateIntelligenceLandscapeGenerate','candidateIntelligenceLandscapeEvidence'):
        from .candidate_intelligence_landscape import action as candidate_landscape_action
        return candidate_landscape_action(db,p,action,data or {})

    if action in ('candidateIntelligenceBriefStatus','candidateIntelligenceBriefGenerate'):
        from .candidate_intelligence_brief import candidate_intelligence_action
        return candidate_intelligence_action(db,p,action,id,data or {})

    if action=='candidateIntelligenceMetricsBatch':
        from .watchlist_independent import candidate_intelligence_metrics_batch
        return candidate_intelligence_metrics_batch(db,p,data or {})

    if action in ('candidateAppearanceBatch','candidateAppearanceRecord','candidateAppearanceWithdraw'):
        from .candidate_public_appearances import candidate_appearance_action
        return candidate_appearance_action(db,p,action,data or {},id)

    if action=='independentWatchlistCounts':
        from .watchlist_independent import directory_counts
        return directory_counts(db,p,data or {})
    if action in ('createIndependentWatchlist','independentWatchlistFeed','previewWatchlistRelatedSearch','runWatchlistRelatedSearch'):
        from .watchlist_independent import create_independent,profile_feed,related_search
        payload=data if isinstance(data,dict) else {}
        if action=='createIndependentWatchlist':return create_independent(db,p,payload)
        if action=='independentWatchlistFeed':return profile_feed(db,p,id,payload)
        return related_search(db,p,id,payload,execute=action=='runWatchlistRelatedSearch')

    if action in ('candidateProjectStatus','candidateProjectSetupPreview','createCandidateProject','linkCandidateProject','syncCandidateProject','pauseCandidateProject','resumeCandidateProject','retireCandidateProject'):
        from .candidate_projects_v13 import action as candidate_project_action
        return candidate_project_action(db,p,action,id,data or {})
    if action in ('watchlistNativeDiagnosticPreview','watchlistNativeDiagnosticRun'):
        from .watchlist_native_diagnostic_v13 import action as native_diagnostic
        return native_diagnostic(db,p,id,data or {},execute=action=='watchlistNativeDiagnosticRun')
    if action=='watchlistReferenceReadiness':
        from .watchlist_reference_readiness_v13 import reference_readiness
        return reference_readiness(db,p,id)
    if action=='watchlistAccountSchedulePreview':
        from .watchlist_review_v13 import account_schedule_preview
        return account_schedule_preview(db,p,id,data)
    if action in ('watchlistPolicyDraft','saveWatchlistPolicyDraft'):
        from .watchlist_review_v13 import policy_view
        return policy_view(db,p,id,data,save=action=='saveWatchlistPolicyDraft')
    if action in ('watchlistAssessmentPilotPreview','watchlistAssessmentPilotStart'):
        from .candidate_assessment_runner_v13 import assessment_pilot_action
        return assessment_pilot_action(db,p,id,data,start=action=='watchlistAssessmentPilotStart')
    if action=='watchlistRelevanceReason':
        from .watchlist_relevance_inspection_v13 import saved_reason
        return saved_reason(db,p,id,data)
    if action=='watchlistAssessmentStatus':
        from .candidate_assessment_runner_v13 import independent_assessment_status
        return independent_assessment_status(db,p,id,data)
    if action=='dev1ActivationReadiness':
        from .dev1_activation_readiness import activation_readiness
        return activation_readiness(db,p)
    if action=='watchlistCorrelationPreview':
        from .candidate_assessment_runner_v13 import independent_correlation_preview
        return independent_correlation_preview(db,p,id,data)
    if action=='watchlistAssessmentInventory':
        from .candidate_assessment_runner_v13 import candidate_assessment_inventory
        return candidate_assessment_inventory(db,p,id)
    if action=='watchlistAssessmentBatchStatus':
        from .candidate_assessment_runner_v13 import independent_assessment_batch_status
        return independent_assessment_batch_status(db,p,id,data)
    if action in ('watchlistAliasReview','decideWatchlistAlias'):
        from .watchlist_review_v13 import alias_review
        return alias_review(db,p,id,data,decide=action=='decideWatchlistAlias')
    if action=='watchlistRelatedSchedule':
        from .watchlist_independent import authorized_candidate
        from .watchlist_related_schedule_v13 import schedule_status
        watch=authorized_candidate(db,p,id)
        return schedule_status(db,p,watch)
    if action=='watchlistSyncStatus':
        from .watchlist_auto import status_for
        watch=_require_watchlist(db,p,id)
        return status_for(db,watch.id,actor=p)

    if action in ('watchlistBulkFetchPreview','watchlistBulkFetchStart'):
        from .watchlist_bulk_collect import bulk_action
        return bulk_action(db,p,action,data,id)

    if action=='requestAccountFetch':
        if not has(p,'manage_watchlist'):raise PermissionError('Not permitted')
        payload=data if isinstance(data,dict) else {}
        w=_require_watchlist(db,p,id)
        account_id=str(payload.get('account_id') or '').strip()
        if not account_id.isdigit():raise ValueError('Select a registered account')
        account=db.get(SourceAccount,int(account_id))
        if not account or account.watchlist_id!=w.id or not allowed(p,account):
            raise ValueError('Account does not belong to this candidate or is unavailable')
        if w.status!='Active':raise ValueError('Activate candidate tracking first')
        campaign_id=str(payload.get('campaign_id') or '').strip()
        if campaign_id:
            from .models import MonitoringCampaign
            campaign=db.get(MonitoringCampaign,int(campaign_id)) if campaign_id.isdigit() else None
            if not campaign or not allowed(p,campaign):
                raise ValueError('Campaign unavailable or inaccessible')
            from .candidate_project_compat_v13 import reject_linked_project
            reject_linked_project(db,campaign_id)
        from .watchlist_auto import readiness,identity,manual_dispatch_snapshot
        from .watchlist_coverage_v13 import scope_key,same_collection_scope
        if scope_key(account)!=scope_key(w) or (campaign_id and not same_collection_scope(account,w,campaign)):
            raise PermissionError('Account, candidate or Project scope mismatch')
        if not all(identity(account)):
            return {'status':'BLOCKED','reason':'Register a supported public profile URL with a matching handle first.','paid_provider_called':False}
        config=readiness()
        if not config['manual_fetch_available']:
            return {'status':'BLOCKED','reason':'Manual fetching requires SOCIALCRAWL_API_KEY and BAWASLU_WATCHLIST_DAILY_CREDIT_BUDGET of at least 2. Automatic collection may remain disabled.',
                    'paid_provider_called':False}
        from .models import WatchlistAccountSync
        sync=db.get(WatchlistAccountSync,account.id)
        from .watchlist_coverage_v13 import blocked_collection_reason
        from .watchlist_auto import provider_attribution_hold
        hold=provider_attribution_hold(db,account,sync,int(campaign_id) if campaign_id else None)
        if hold:
            return {'status':'BLOCKED','account_id':str(account.id),'reason':hold['reason'],'paid_provider_called':False}
        recovery_id=payload.get('recovery_run_id')
        if recovery_id is not None:
            from .watchlist_auto import recovery_plan_for
            plan=recovery_plan_for(db,account,sync,int(campaign_id) if campaign_id else None)
            if payload.get('confirmed') is not True or not plan or str(plan['run_id'])!=str(recovery_id):
                raise ValueError('Confirm the current supported recovery; the saved checkpoint may have changed')
            restart=plan['mode']=='RESTART_TERMINAL_GAP'
            if restart != (payload.get('restart_after_review') is True):
                raise ValueError('Explicit fresh-check approval required for a terminal attribution gap')
            if restart and sync.last_checked_at and sync.last_checked_at>datetime.utcnow()-timedelta(minutes=15):
                return {'status':'COOLDOWN','account_id':str(account.id),'reason':'This account was checked within the last 15 minutes.','paid_provider_called':False}
            return {'status':'QUEUED','account_id':str(account.id),'campaign_id':int(campaign_id) if campaign_id else None,
                    'recovery_run_id':str(plan['run_id']),'max_credits_estimate':2 if restart else 1,'paid_provider_called':False,
                    'dispatch_context':manual_dispatch_snapshot(p,w,account,int(campaign_id) if campaign_id else None)}
        if sync and blocked_collection_reason(sync.state):
            return {'status':'BLOCKED','account_id':str(account.id),'reason':blocked_collection_reason(sync.state),'paid_provider_called':False}
        if sync and sync.state=='RUNNING':
            return {'status':'RUNNING','account_id':str(account.id),'paid_provider_called':False}
        if sync and sync.last_checked_at and sync.last_checked_at>datetime.utcnow()-timedelta(minutes=15):
            return {'status':'COOLDOWN','account_id':str(account.id),
                    'reason':'This account was checked within the last 15 minutes.',
                    'paid_provider_called':False}
        if payload.get('preview') is True and payload.get('confirmed') is not True:
            return {'status':'READY','account_id':str(account.id),'platform':identity(account)[0],
                    'max_credits_estimate':2,'paid_provider_called':False}
        if payload.get('confirmed') is not True:
            raise ValueError('Explicit credit confirmation required for account collection')
        return {'status':'QUEUED','account_id':str(account.id),
                'campaign_id':int(campaign_id) if campaign_id else None,
                'max_credits_estimate':2,'paid_provider_called':False,
                'dispatch_context':manual_dispatch_snapshot(p,w,account,int(campaign_id) if campaign_id else None)}

    if action=='watchlistCapturedFeed':
        # Paginated, read-only evidence matching. Never call a crawl provider here.
        from datetime import date as _date
        from sqlalchemy import and_, or_, func
        from .socialcrawl import _result_in_scope
        from .campaigns import _captured_post_metrics
        w=_require_watchlist(db,p,id)
        accounts=[a for a in db.query(SourceAccount).filter(SourceAccount.watchlist_id==w.id).order_by(SourceAccount.id).all() if allowed(p,a)]
        payload=data if isinstance(data,dict) else {}
        try:
            page=max(1,min(10000,int(payload.get('page') or 1)))
            page_size=max(1,min(50,int(payload.get('page_size') or 20)))
        except (ValueError,TypeError): raise ValueError('Invalid pagination')
        platform_filter=str(payload.get('platform') or '').strip().casefold()
        account_filter=str(payload.get('account_id') or '').strip()
        campaign_id=str(payload.get('campaign_id') or '').strip()
        scoped_campaign=None
        if campaign_id:
            from .models import MonitoringCampaign, CampaignEvidence
            if not campaign_id.isdigit():raise ValueError('Invalid campaign ID')
            scoped_campaign=db.get(MonitoringCampaign,int(campaign_id))
            if not scoped_campaign or not allowed(p,scoped_campaign):
                raise PermissionError('Campaign unavailable or inaccessible')

        search=str(payload.get('search') or '').strip()[:120]
        def valid_day(key):
            value=str(payload.get(key) or '').strip()
            if not value:return ''
            try:return _date.fromisoformat(value).isoformat()
            except ValueError:raise ValueError(key+' must be YYYY-MM-DD')
        from_day=valid_day('date_from');to_day=valid_day('date_to')
        if from_day and to_day and from_day>to_day:raise ValueError('Date from must not exceed date to')
        def platform_key(value):
            value=str(value or '').casefold().strip()
            return 'x' if value=='twitter' else value
        def inferred_handle(account):
            supplied=str(account.handle or '').strip().lstrip('@').casefold()
            if supplied:return supplied
            parsed=urlparse(account.url or '')
            host=(parsed.hostname or '').lower()
            parts=[part for part in parsed.path.strip('/').split('/') if part]
            platform=platform_key(account.platform)
            allowed=ACCOUNT_PLATFORM_HOSTS.get(platform)
            if not allowed or not any(host==h or host.endswith('.'+h) for h in allowed):return ''
            if not parts:return ''
            first=parts[0]
            if platform in ('instagram','x','threads','tiktok'):
                if first.lower() in ('p','reel','reels','video','status','stories','explore','search'):return ''
                if platform=='tiktok' and not first.startswith('@'):return ''
                return first.lstrip('@').casefold()
            if platform=='youtube' and first.startswith('@'):return first[1:].casefold()
            if platform=='facebook' and first.lower() not in ('posts','groups','watch','reel','share','profile.php','story.php'):
                return first.casefold()
            if platform=='reddit' and len(parts)>=2 and first.lower() in ('user','u'):
                return parts[1].casefold()
            if platform=='linkedin' and len(parts)>=2 and first.lower() in ('in','company'):
                return parts[1].casefold()
            return ''
        specs={}
        for account in accounts:
            platform=platform_key(account.platform)
            if platform_filter and platform_filter!=platform:continue
            if account_filter and account_filter!=str(account.id):continue
            handle=inferred_handle(account)
            if platform and handle:
                specs.setdefault((platform,handle),account)
        base={'linked_accounts':len(accounts),'matchable_accounts':len(specs),
              'paid_provider_called':False,
              'status':'Stored own-account posts and unverified third-party mentions. No provider requests on feed reads.'}
        match_conditions=[]
        for (platform,handle),account in specs.items():
            platform_condition=func.lower(SocialListeningResult.platform).in_(
                ['x','twitter'] if platform=='x' else [platform])
            observed=func.lower(func.trim(SocialListeningResult.observed_handle))
            author=func.lower(func.trim(SocialListeningResult.author_name))
            matching=or_(observed.in_([handle,'@'+handle]),
                and_(or_(SocialListeningResult.observed_handle.is_(None),
                         func.trim(SocialListeningResult.observed_handle)==''),
                     author.in_([handle,'@'+handle])))
            match_conditions.append(and_(platform_condition,matching))
        explicit_account_ids=[a.id for a in accounts if (not platform_filter or
            a.platform.casefold()==platform_filter) and
            (not account_filter or str(a.id)==account_filter)]
        from .models import WatchlistAccountEvidence
        # Two independent, evidence-backed sources:
        # 1. Own posts: actual authorship matching a registered candidate handle.
        # 2. Mentions by others: ONLY existing Captured Posts from the selected
        #    Social Listening campaign that mention the candidate or alias.
        # Never use a separate crawl, a global intelligence feed, or a linked
        # WatchlistAccountEvidence row to fabricate an authored post or mention.
        own_conditions=list(match_conditions)
        from .candidate_registry import aliases_for
        from .processing_hints import CANDIDATE_ALIASES, normalize_candidate_signals
        aliases=[w.name,*aliases_for(w)] if w.type=='Candidate' and not account_filter and scoped_campaign else []
        canonical=normalize_candidate_signals([w.name])
        if aliases and canonical:
            aliases.extend(CANDIDATE_ALIASES.get(canonical[0],()))
        aliases=list(dict.fromkeys(a.strip() for a in aliases if isinstance(a,str)
            and len(a.strip())>=5))
        mention_conditions=[]
        for alias in aliases:
            escaped=alias.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            mention_conditions.append(SocialListeningResult.text_content.ilike(
                '%'+escaped+'%',escape='\\'))
        candidates=[]
        if own_conditions:candidates.append(or_(*own_conditions))
        if scoped_campaign and mention_conditions:
            # Account-only collection is not a source of third-party mentions.
            # KEYWORD and PRISM_DISCOVER links originate in Captured Posts.
            captured_ids=db.query(CampaignEvidence.result_id).filter(
                CampaignEvidence.campaign_id==scoped_campaign.id,
                CampaignEvidence.match_method!='WATCHLIST_ACCOUNT')
            candidates.append(and_(SocialListeningResult.id.in_(captured_ids),
                                   or_(*mention_conditions)))
        if not candidates:
            return {**base,'posts':[],'page':page,'page_size':page_size,
                    'total':0,'own_posts':0,'mentions_by_others':0}
        query=db.query(SocialListeningResult).filter(or_(*candidates))
        if scoped_campaign is not None:
            query=query.filter(SocialListeningResult.id.in_(
                db.query(CampaignEvidence.result_id).filter(
                    CampaignEvidence.campaign_id==scoped_campaign.id)))

        if from_day:query=query.filter(func.substr(SocialListeningResult.published_at,1,10)>=from_day)
        if to_day:query=query.filter(func.substr(SocialListeningResult.published_at,1,10)<=to_day)
        if search:
            escaped=search.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
            query=query.filter(SocialListeningResult.text_content.ilike('%'+escaped+'%',escape='\\'))
        query=query.order_by(SocialListeningResult.published_at.desc(),SocialListeningResult.id.desc())
        # Regional users must not learn the existence/count of out-of-scope records.
        def owner_match(item):
            platform=platform_key(item.platform)
            observed=str(item.observed_handle or '').strip().lstrip('@').casefold()
            author=str(item.author_name or '').strip().lstrip('@').casefold()
            return (platform,observed) in specs or (not observed and (platform,author) in specs)
        if p.get('geographic_scope')=='Nationwide':
            total=query.order_by(None).count()
            own_count=query.filter(or_(*own_conditions)).order_by(None).count() if own_conditions else 0
            rows=query.offset((page-1)*page_size).limit(page_size).all()
        else:
            total=0;own_count=0;rows=[];start=(page-1)*page_size
            for item in query.yield_per(200):
                if not _result_in_scope(db,p,item):continue
                if owner_match(item):own_count+=1
                if start<=total<start+page_size:rows.append(item)
                total+=1
        from .saved_assessment_views import saved_classifications_for_posts
        saved_views=saved_classifications_for_posts(db,p,rows)
        def serialize_post(item):
            platform=platform_key(item.platform)
            observed=str(item.observed_handle or '').strip().lstrip('@').casefold()
            author=str(item.author_name or '').strip().lstrip('@').casefold()
            matched=specs.get((platform,observed)) if observed else specs.get((platform,author))
            linked=db.query(SourceAccount).join(WatchlistAccountEvidence,
                WatchlistAccountEvidence.account_id==SourceAccount.id).filter(
                WatchlistAccountEvidence.result_id==item.id,
                SourceAccount.id.in_(explicit_account_ids)).first() if explicit_account_ids else None
            is_own=owner_match(item)
            # Do not present a linked third-party publisher as a candidate's own
            # registered account when the source author does not match the handle.
            if not is_own:matched=None
            metrics=_captured_post_metrics(item.engagement_json)
            return {'id':str(item.id),'platform':item.platform,
                'account':(matched.handle or '@'+inferred_handle(matched)) if matched else '',
                'relation':'OWN_POST' if is_own else 'THIRD_PARTY_MENTION',
                'source_collection':'REGISTERED_CANDIDATE_ACCOUNT' if is_own else 'SOCIAL_LISTENING_CAPTURED',
                'campaign_id':str(scoped_campaign.id) if scoped_campaign else None,
                'text':(item.text_content or '')[:5000],
                'published_at':item.published_at,'url':item.canonical_url,
                'author_name':item.author_name,'content_type':item.content_type,
                'match_method':'registered_account' if is_own and linked else 'observed_handle' if is_own and observed else 'author_name_unverified' if is_own else 'account_link_author_mismatch' if linked else 'candidate_text_mention_unverified',
                'saved_assessments':saved_views.get(item.id,[]),
                **metrics}
        saved_page=[assessment for post in rows for assessment in saved_views.get(post.id,[])[:1]]
        tones=Counter(str(x.get('sentiment') or 'UNKNOWN').upper() for x in saved_page)
        return {**base,'posts':[serialize_post(item) for item in rows],
                'own_posts':own_count,'mentions_by_others':max(0,total-own_count),
                'sentiment_distribution_on_page':{name:int(tones.get(name,0))
                    for name in ('POSITIVE','NEUTRAL','NEGATIVE','UNKNOWN')},
                'potential_violation_posts_on_page':sum(1 for x in saved_page
                    if x.get('potential_issues') and x.get('review_status')!='FLAG_DISMISSED'),
                'page':page,'page_size':page_size,'total':total}

    if action=='createWatchlist':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        name=clean(data.get('name'),255); type_=clean(data.get('type'),100)
        if not name or not type_: raise ValueError('Name and type are required')
        if _duplicate_watchlist(db,data): raise ValueError('A watchlist item with the same name, type and geography already exists')
        from .candidate_registry import validate_aliases, ensure_aliases_available
        if 'candidate_aliases' in data and type_!='Candidate':
            raise ValueError('Only Candidate watchlist records can have identity aliases')
        aliases=validate_aliases(data.get('candidate_aliases',[]),name) if type_=='Candidate' else []
        if type_=='Candidate':ensure_aliases_available(db,None,name,aliases)
        status=clean(data.get('status') or 'Active',64); priority=clean(data.get('priority') or 'Medium',64)
        if status not in WATCHLIST_STATUSES: raise ValueError('Invalid monitoring status')
        if priority not in WATCHLIST_PRIORITIES: raise ValueError('Invalid monitoring priority')
        w=WatchlistItem(name=name,type=type_,description=clean(data.get('description'),5000),province=clean(data.get('province'),128),regency_city=clean(data.get('regency_city'),128),related_election=clean(data.get('related_election'),255),related_entity=clean(data.get('related_entity'),255),related_topics_json=json.dumps(data.get('related_topics') or []),candidate_aliases_json=json.dumps(aliases),priority=priority,status=status,notes=clean(data.get('notes'),5000))
        db.add(w); db.commit(); db.refresh(w)
        audit(db,p,'WatchlistItem',w.id,'CREATED',{'name':{'new':w.name},'status':{'new':w.status}})
        return {'item':watchlist(w)}

    if action=='updateWatchlist':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        from .candidate_registry import lock_candidate_alias_writes
        lock_candidate_alias_writes(db)
        w=_require_watchlist(db,p,id)
        candidate={'name':data.get('name',w.name),'type':data.get('type',w.type),'province':data.get('province',w.province),'regency_city':data.get('regency_city',w.regency_city)}
        if _duplicate_watchlist(db,candidate,w.id): raise ValueError('A watchlist item with the same name, type and geography already exists')
        previous=watchlist(w)
        if 'name' in data:
            w.name=clean(data.get('name'),255)
            if not w.name: raise ValueError('Name is required')
        if 'type' in data:
            w.type=clean(data.get('type'),100)
            if not w.type: raise ValueError('Type is required')
        if 'description' in data: w.description=clean(data.get('description'),5000)
        if 'province' in data: w.province=clean(data.get('province'),128)
        if 'regency_city' in data: w.regency_city=clean(data.get('regency_city'),128)
        if 'related_election' in data: w.related_election=clean(data.get('related_election'),255)
        if 'related_entity' in data: w.related_entity=clean(data.get('related_entity'),255)
        if 'related_topics' in data: w.related_topics_json=json.dumps(data.get('related_topics') or [])
        if 'candidate_aliases' in data or 'name' in data or 'type' in data:
            from .candidate_registry import validate_aliases, ensure_aliases_available, aliases_for
            if w.type=='Candidate':
                aliases=validate_aliases(
                    data.get('candidate_aliases',aliases_for(w)),w.name)
                ensure_aliases_available(db,w.id,w.name,aliases)
                w.candidate_aliases_json=json.dumps(aliases,ensure_ascii=False)
            elif data.get('candidate_aliases'):
                raise ValueError('Candidate aliases require a Candidate watchlist item')
            else:
                w.candidate_aliases_json='[]'
        if 'priority' in data:
            priority=clean(data.get('priority'),64)
            if priority not in WATCHLIST_PRIORITIES: raise ValueError('Invalid monitoring priority')
            w.priority=priority
        if 'status' in data:
            status=clean(data.get('status'),64)
            if status not in WATCHLIST_STATUSES: raise ValueError('Invalid monitoring status')
            w.status=status
        if 'notes' in data: w.notes=clean(data.get('notes'),5000)
        w.updated_at=datetime.utcnow(); db.commit(); db.refresh(w)
        current=watchlist(w)
        audit(db,p,'WatchlistItem',w.id,'UPDATED',{'previous':previous,'new':current})
        return {'item':current}

    if action=='addAccount':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        w=_require_watchlist(db,p,id)
        url=_normalize_url(data.get('url')); platform=clean(data.get('platform') or 'Web',100); handle=_normalize_handle(data.get('handle'))
        _validate_account_domain(platform,url)
        handle=_validate_candidate_profile(db,w,platform,url,handle)
        if _account_duplicate(db,w.id,url,platform,handle): raise ValueError('This public account / URL is already registered for this watchlist item')
        a=SourceAccount(watchlist_id=w.id,platform=platform,url=url,handle=handle,province=w.province,regency_city=w.regency_city)
        # The account, pending sync state and audit event are one transaction.
        # Avoid three sequential Supabase commits and redundant refreshes.
        db.add(a); db.flush()
        from .watchlist_auto import mark_pending
        mark_pending(db,a.id,commit=False)
        audit(db,p,'WatchlistItem',w.id,'SOURCE_ACCOUNT_ADDED',{'account_id':{'new':str(a.id)},'url':{'new':a.url}})
        return {'account':source_account(a)}

    if action=='updateAccount':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        a=db.get(SourceAccount,int(id)) if str(id or '').isdigit() else None
        if not a: raise ValueError('Public account unavailable')
        w=_require_watchlist(db,p,a.watchlist_id)
        if not allowed(p,a):raise PermissionError('Public account unavailable')
        url=_normalize_url(data.get('url',a.url)); platform=clean(data.get('platform',a.platform) or 'Web',100); handle=_normalize_handle(data.get('handle',a.handle))
        _validate_account_domain(platform,url)
        handle=_validate_candidate_profile(db,w,platform,url,handle,a.id)
        if _account_duplicate(db,w.id,url,platform,handle,a.id): raise ValueError('This public account / URL is already registered for this watchlist item')
        previous=source_account(a)
        a.url=url; a.platform=platform; a.handle=handle; a.province=w.province; a.regency_city=w.regency_city
        db.commit(); db.refresh(a)
        from .watchlist_auto import mark_pending
        mark_pending(db,a.id)
        audit(db,p,'WatchlistItem',w.id,'SOURCE_ACCOUNT_UPDATED',{'account_id':str(a.id),'previous':previous,'new':source_account(a)})
        return {'account':source_account(a)}

    if action=='removeAccount':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        a=db.get(SourceAccount,int(id)) if str(id or '').isdigit() else None
        if not a: raise ValueError('Public account unavailable')
        w=_require_watchlist(db,p,a.watchlist_id)
        if not allowed(p,a):raise PermissionError('Public account unavailable')
        previous=source_account(a)
        from .models import WatchlistAccountSync, WatchlistAccountEvidence
        db.query(WatchlistAccountEvidence).filter(
            WatchlistAccountEvidence.account_id==a.id).delete(synchronize_session=False)
        db.query(WatchlistAccountSync).filter(
            WatchlistAccountSync.account_id==a.id).delete(synchronize_session=False)
        db.delete(a); db.commit()
        audit(db,p,'WatchlistItem',w.id,'SOURCE_ACCOUNT_REMOVED',{'account':previous})
        return {'ok':True}

    if action=='addRelationship':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        a=_require_watchlist(db,p,id)
        to=str(data.get('to_id','')); b=db.get(WatchlistItem,int(to)) if to.isdigit() else None
        if not b or not allowed(p,b): raise ValueError('Entity unavailable')
        if a.id==b.id: raise ValueError('A watchlist item cannot be related to itself')
        kind=clean(data.get('relationship_type'),128)
        if not kind: raise ValueError('Relationship type is required')
        for row in db.query(EntityRelationship).filter(EntityRelationship.from_id==a.id,EntityRelationship.to_id==b.id).all():
            if _norm(row.relationship_type)==_norm(kind): raise ValueError('This relationship already exists')
        r=EntityRelationship(from_id=a.id,to_id=b.id,relationship_type=kind,province=a.province)
        db.add(r); db.commit(); db.refresh(r)
        audit(db,p,'WatchlistItem',a.id,'RELATIONSHIP_ADDED',{'relationship_id':{'new':str(r.id)},'to_id':{'new':str(b.id)},'relationship_type':{'new':r.relationship_type}})
        return {'relationship':relationship(r)}

    if action=='removeRelationship':
        if not has(p,'manage_watchlist'): raise PermissionError('Not permitted')
        r=db.get(EntityRelationship,int(id)) if str(id or '').isdigit() else None
        if not r: raise ValueError('Relationship unavailable')
        a=_require_watchlist(db,p,r.from_id); b=_require_watchlist(db,p,r.to_id); previous=relationship(r)
        db.delete(r); db.commit()
        audit(db,p,'WatchlistItem',a.id,'RELATIONSHIP_REMOVED',{'relationship':previous,'to_name':b.name})
        return {'ok':True}

    if action=='addSource':
        if not has(p,'administration'): raise PermissionError('Not permitted')
        name=clean(data.get('name'),255); source_type=clean(data.get('source_type'),100)
        if not name: raise ValueError('Source name is required')
        if not source_type: raise ValueError('Source type is required')
        if source_type not in {'MANUAL_LINK','MANUAL_ENTRY','FILE_UPLOAD','INTERNAL_BAWASLU','OFFICIAL_SOURCE'}: raise ValueError('Invalid source type')
        status=clean(data.get('status') or 'Active',64)
        if status not in {'Active','Inactive'}: raise ValueError('Invalid source status')
        s=DataSource(name=name,source_type=source_type,description=clean(data.get('description'),5000),status=status,province=clean(data.get('province'),128),regency_city=clean(data.get('regency_city'),128))
        db.add(s); db.commit(); db.refresh(s)
        audit(db,p,'DataSource',s.id,'CREATED',{'name':{'new':s.name},'source_type':{'new':s.source_type},'status':{'new':s.status}})
        return {'source':{'id':str(s.id),'name':s.name,'source_type':s.source_type,'description':s.description,'status':s.status,'province':s.province,'regency_city':s.regency_city}}

    if action=='updateSource':
        if not has(p,'administration'): raise PermissionError('Not permitted')
        s=db.get(DataSource,int(id)) if str(id or '').isdigit() else None
        if not s or not allowed(p,s): raise ValueError('Data source unavailable')
        previous={'name':s.name,'source_type':s.source_type,'description':s.description,'status':s.status,'province':s.province,'regency_city':s.regency_city}
        if 'name' in data:
            s.name=clean(data.get('name'),255)
            if not s.name: raise ValueError('Source name is required')
        if 'source_type' in data:
            source_type=clean(data.get('source_type'),100)
            if source_type not in {'MANUAL_LINK','MANUAL_ENTRY','FILE_UPLOAD','INTERNAL_BAWASLU','OFFICIAL_SOURCE'}: raise ValueError('Invalid source type')
            s.source_type=source_type
        if 'description' in data: s.description=clean(data.get('description'),5000)
        if 'status' in data:
            status=clean(data.get('status'),64)
            if status not in {'Active','Inactive'}: raise ValueError('Invalid source status')
            s.status=status
        if 'province' in data: s.province=clean(data.get('province'),128)
        if 'regency_city' in data: s.regency_city=clean(data.get('regency_city'),128)
        db.commit(); db.refresh(s)
        current={'name':s.name,'source_type':s.source_type,'description':s.description,'status':s.status,'province':s.province,'regency_city':s.regency_city}
        audit(db,p,'DataSource',s.id,'UPDATED',{'previous':previous,'new':current})
        return {'source':{'id':str(s.id),'name':s.name,'source_type':s.source_type,'description':s.description,'status':s.status,'province':s.province,'regency_city':s.regency_city}}

    if action=='category':
        if p.get('role')!='National Administrator' or not has(p,'administration'): raise PermissionError('Not permitted')
        c=IssueCategory(name=clean(data.get('name'),255),active=bool(data.get('active',True)),sort_order=int(data.get('sort_order') or 0)); db.add(c); db.flush()
        if 'phrases' in data: _sync_category_phrases(db,c.id,data['phrases'])
        db.commit(); db.refresh(c)
        audit(db,p,'IssueCategory',c.id,'CREATED',{'name':{'new':c.name}})
        return {'category':{'id':str(c.id),'name':c.name,'active':c.active,'sort_order':c.sort_order,'phrases':_category_phrases(db,c.id)}}

    if action=='updateCategory':
        if p.get('role')!='National Administrator' or not has(p,'administration'): raise PermissionError('Not permitted')
        c=db.get(IssueCategory,int(id)) if str(id or '').isdigit() else None
        if not c: raise ValueError('Category not found')
        if 'name' in data: c.name=clean(data['name'],255)
        if 'active' in data: c.active=bool(data['active'])
        if 'sort_order' in data: c.sort_order=int(data['sort_order'] or 0)
        if 'phrases' in data: _sync_category_phrases(db,c.id,data['phrases'])
        db.commit()
        audit(db,p,'IssueCategory',c.id,'UPDATED',{'category':{'new':c.name},'phrases':{'new':_category_phrases(db,c.id)}})
        return {'ok':True}

    if action=='users':
        if not (has(p,'manage_users') and has(p,'administration')): raise PermissionError('Not permitted')
        rows=[]
        for u in db.query(User).order_by(User.created_at.desc()).all():
            up=profile(db,u)
            if p['geographic_scope']!='Nationwide' and not (up['province']==p['province'] and up['role'] not in NATIONAL): continue
            grant=db.query(AccessGrant).filter(AccessGrant.user_id==u.id).one_or_none()
            rows.append({'id':str(u.id),'full_name':u.full_name,'email':u.email,'access_role':up['role'],'province':up['province'],'regency_city':up['regency_city'],'geographic_scope':up['geographic_scope'],'permissions':up['permissions'],'status':up['status'],'updated_date':grant.updated_at.isoformat() if grant and grant.updated_at else '','platform_admin':u.platform_admin})
        return {'users':rows,'administrator_role':p['role'],'administrator_province':p['province'],'roles':ROLE_DEFINITIONS,'permission_labels':PERMISSION_LABELS}

    if action=='accessHistory':
        if not (has(p,'manage_users') and has(p,'administration')): raise PermissionError('Not permitted')
        ev=db.query(AuditEvent).filter(AuditEvent.subject_type=='User',AuditEvent.subject_id==str(id)).order_by(AuditEvent.id.desc()).limit(50).all()
        return {'events':[audit_event(x) for x in ev]}

    if action=='setUser':
        if not (has(p,'manage_users') and has(p,'administration')): raise PermissionError('Not permitted')
        u=db.get(User,int(id)) if str(id or '').isdigit() else None
        if not u: raise ValueError('Not found')
        if str(u.id)==str(p.get('id')): raise PermissionError('Administrators cannot change their own access assignment')
        target_profile=profile(db,u)
        if p.get('role')=='Provincial Administrator' and (target_profile.get('province')!=p.get('province') or target_profile.get('role') in NATIONAL):
            raise PermissionError('Target user is outside the administrator scope')
        role=clean(data.get('access_role'),100)
        if role not in ROLE_DEFINITIONS: raise ValueError('Invalid role')
        if p.get('role')=='Provincial Administrator' and role in NATIONAL: raise PermissionError('Provincial administrators cannot assign national roles')
        scope=data.get('geographic_scope') or ROLE_DEFINITIONS[role]['scope']
        if scope=='Selectable': scope='Province'
        if scope not in ('Nationwide','Province','Regency/City'): raise ValueError('Choose a geographic scope')
        if p.get('role')=='Provincial Administrator' and scope=='Nationwide': raise PermissionError('Provincial administrators cannot assign nationwide access')
        province='' if scope=='Nationwide' else clean(data.get('province'),128); city='' if scope!='Regency/City' else clean(data.get('regency_city'),128)
        if p.get('role')=='Provincial Administrator':
            if province and province!=p.get('province'): raise PermissionError('Access may only be assigned within the administrator province')
            province=p.get('province') or ''
        if scope!='Nationwide' and not province: raise ValueError('Province required')
        if scope=='Regency/City' and not city: raise ValueError('Regency / City required')
        # Omitted permissions use the selected role's defaults. An explicitly
        # empty object means revoke all permissions; never silently re-grant.
        if 'permissions' in data:
            raw_permissions=data['permissions']
            if not isinstance(raw_permissions,dict):
                raise ValueError('Permissions must be an object')
        else:
            raw_permissions=default_permissions(role)
        perms={key:raw_permissions.get(key) is True for key in PERMISSION_LABELS}
        for key,enabled in perms.items():
            if enabled and not p.get('permissions',{}).get(key,False):
                raise PermissionError('Cannot delegate a permission the administrator does not hold')
        status=data.get('status') if data.get('status') in ('Active','Inactive') else 'Active'
        g=db.query(AccessGrant).filter(AccessGrant.user_id==u.id).one_or_none()
        if not g: g=AccessGrant(user_id=u.id); db.add(g)
        previous={'access_role':g.access_role,'geographic_scope':g.geographic_scope,'province':g.province,'regency_city':g.regency_city,'status':g.status}
        g.access_role=role; g.geographic_scope=scope; g.province=province; g.regency_city=city; g.permissions_json=json.dumps(perms); g.status=status; g.updated_at=datetime.utcnow(); db.commit()
        audit(db,p,'User',u.id,'USER_ACCESS_UPDATED',{'assignment':{'previous':previous,'new':{'access_role':role,'geographic_scope':scope,'province':province,'regency_city':city,'permissions':perms,'status':status}}})
        return {'ok':True,'user':{'id':str(u.id),'full_name':u.full_name,'email':u.email,'access_role':role,'province':province,'regency_city':city,'geographic_scope':scope,'permissions':perms,'status':status,'updated_date':g.updated_at.isoformat(),'platform_admin':u.platform_admin}}
    raise ValueError('Unknown action')
