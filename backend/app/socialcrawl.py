import hashlib, json, os, uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
import httpx
from sqlalchemy.orm import Session
from .models import SocialListeningRule, SocialListeningRun, SocialListeningResult, SocialListeningProviderUsage, IntelligenceItem, IssueCategory, WatchlistItem, User
from .access import has, audit, allowed, can_manage_social_listening
from .domain import source_identity, create_intelligence
from .geography import normalize_assignment, province_code_for, regency_code_for

def utc_now_naive():
    # Existing database timestamps use naive UTC; preserve storage and comparison semantics.
    return datetime.now(timezone.utc).replace(tzinfo=None)

SOCIALCRAWL_BASE_URL=os.getenv('SOCIALCRAWL_BASE_URL','https://www.socialcrawl.dev').rstrip('/')
SOCIALCRAWL_API_KEY=os.getenv('SOCIALCRAWL_API_KEY','')
SOCIAL_PLATFORMS=['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','reddit','linkedin']
AVAILABLE_PLATFORMS=SOCIAL_PLATFORMS+['online_news']
# Seven always-on campaign discovery sources; direct Social Listening searches
# use the same default, while still permitting explicit legacy search filters.
DEFAULT_CAMPAIGN_PLATFORMS=['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news']
DEFAULT_PLATFORMS=list(DEFAULT_CAMPAIGN_PLATFORMS)
SUPPORTED_EVERYWHERE_SOURCES=set([x for x in SOCIAL_PLATFORMS if x!='facebook'] + ['hackernews','polymarket','github','pinterest','perplexity','tavily','rumble','tiktok-hashtag','instagram-hashtag','youtube-hashtag'])
SEARCH_EVERYWHERE_ESTIMATED_CREDITS=20
GOOGLE_NEWS_ESTIMATED_CREDITS=1
NATIVE_PLATFORM_CREDIT_CAP={'tiktok':1,'instagram':1,'youtube':1,'facebook':1,'reddit':1,'threads':1,'linkedin':5,'twitter-ai-search':1}

ALLOWED_FILTERS={
 'query','exact_phrase','include_terms','exclude_terms','hashtags','accounts','watchlist_ids','issue_category','topics','locations',
 'province','regency_city','date_from','date_to','lookback_days','language','platforms','content_types','minimum_relevance',
 'minimum_engagement','minimum_followers','verified_only','include_sources','exclude_sources','include_comments','sort','limit'
}

def _json(v): return json.dumps(v,ensure_ascii=False)
def _now(): return datetime.now(timezone.utc).isoformat()

def _normalize_filters(filters):
    raw=filters or {}
    f={k:v for k,v in raw.items() if k in ALLOWED_FILTERS and v not in (None,'',[],{})}
    if 'platforms' in raw:
        selected=raw.get('platforms')
        if not isinstance(selected,(list,tuple)): raise ValueError('Platforms must be a list')
        f['platforms']=list(dict.fromkeys(str(x).strip() for x in selected if str(x).strip()))
        if not f['platforms']: raise ValueError('Select at least one platform or Online News')
    else:
        f['platforms']=DEFAULT_PLATFORMS
    invalid=[x for x in f['platforms'] if x not in AVAILABLE_PLATFORMS+['search_everywhere']]
    if 'search_everywhere' in f['platforms'] and f['platforms']!=['search_everywhere']:
        raise ValueError('Search Everywhere cannot be combined with individual platform selections')
    if invalid: raise ValueError('Unsupported Social Listening platform: '+', '.join(invalid))
    if 'limit' not in f: f['limit']=50
    f['limit']=max(1,min(int(f['limit']),200))
    if f.get('lookback_days') not in (None,''):
        days=int(f['lookback_days'])
        if days < 1 or days > 365: raise ValueError('Lookback days must be between 1 and 365')
        f['lookback_days']=days
    if (f.get('date_from') or f.get('date_to')) and f.get('lookback_days'):
        raise ValueError('Choose either lookback days or an explicit date range, not both')
    if f.get('date_from') and f.get('date_to') and str(f['date_from'])>str(f['date_to']):
        raise ValueError('Date from cannot be after date to')
    if f.get('minimum_relevance') not in (None,''):
        relevance=float(f['minimum_relevance'])
        if relevance < 0 or relevance > 1: raise ValueError('Minimum relevance must be between 0 and 1')
        f['minimum_relevance']=relevance
    for key,label in (('minimum_engagement','Minimum engagement'),('minimum_followers','Minimum followers')):
        if f.get(key) not in (None,''):
            value=float(f[key])
            if value < 0: raise ValueError(label+' cannot be negative')
            f[key]=value
    return f


def _result_in_scope(db:Session,p,row):
    if p.get('geographic_scope')=='Nationwide':
        return True
    run=db.get(SocialListeningRun,row.run_id)
    if not run:
        return False
    try:
        query=json.loads(run.query_json or '{}')
    except Exception:
        return False
    assigned=normalize_assignment({'province':p.get('province'),'province_code':p.get('province_code'),'regency_city':p.get('regency_city'),'regency_city_code':p.get('regency_city_code')})
    original=normalize_assignment({'province':query.get('province'),'regency_city':query.get('regency_city')})
    # Regional users may only see results collected by a search explicitly scoped
    # to their authorized area. Nationwide/unscoped runs are not silently
    # reinterpreted as regional runs.
    if not query.get('province'):
        return False
    assigned_p=assigned.get('province_code') or province_code_for(assigned.get('province'))
    original_p=original.get('province_code') or province_code_for(query.get('province'))
    if assigned_p and original_p:
        if original_p!=assigned_p:return False
    elif not (str(assigned.get('province') or '').strip() and str(assigned.get('province') or '').strip().casefold()==str(original.get('province') or '').strip().casefold()):return False
    if p.get('geographic_scope')=='Regency/City':
        if not query.get('regency_city'):
            return False
        assigned_r=assigned.get('regency_city_code') or regency_code_for(assigned.get('regency_city'),assigned_p)
        original_r=original.get('regency_city_code') or regency_code_for(query.get('regency_city'),original_p)
        if assigned_r and original_r:
            if assigned_r!=original_r:return False
        elif not (str(assigned.get('regency_city') or '').strip() and str(assigned.get('regency_city') or '').strip().casefold()==str(original.get('regency_city') or '').strip().casefold()):return False
    return True

def _scope_filters(p,filters):
    f=_normalize_filters(filters)
    scope=str(p.get('geographic_scope') or '')
    if scope=='Nationwide':
        return f
    assigned=normalize_assignment({'province':p.get('province'),'province_code':p.get('province_code'),'regency_city':p.get('regency_city'),'regency_city_code':p.get('regency_city_code')})
    if not (assigned.get('province_code') or assigned.get('province')):
        raise PermissionError('No authorized geographic scope is assigned')
    requested=normalize_assignment({'province':f.get('province'),'regency_city':f.get('regency_city')})
    if f.get('province'):
        req_code=requested.get('province_code') or province_code_for(f.get('province'))
        if req_code and assigned.get('province_code') and req_code!=assigned.get('province_code'):
            raise PermissionError('Social Listening search is outside your authorized province')
        if not req_code and str(f.get('province')).strip().lower()!=str(assigned.get('province') or '').strip().lower():
            raise PermissionError('Social Listening search is outside your authorized province')
    f['province']=assigned.get('province') or p.get('province')
    if scope=='Regency/City':
        if not (assigned.get('regency_city_code') or assigned.get('regency_city')):
            raise PermissionError('No authorized Regency / City scope is assigned')
        if f.get('regency_city'):
            req_reg=requested.get('regency_city_code') or regency_code_for(f.get('regency_city'),assigned.get('province_code'))
            if req_reg and assigned.get('regency_city_code') and req_reg!=assigned.get('regency_city_code'):
                raise PermissionError('Social Listening search is outside your authorized Regency / City')
            if not req_reg and str(f.get('regency_city')).strip().lower()!=str(assigned.get('regency_city') or '').strip().lower():
                raise PermissionError('Social Listening search is outside your authorized Regency / City')
        f['regency_city']=assigned.get('regency_city') or p.get('regency_city')
    elif f.get('regency_city'):
        req_reg=requested.get('regency_city_code') or regency_code_for(f.get('regency_city'),assigned.get('province_code'))
        if req_reg:
            reg_area=normalize_assignment({'regency_city_code':req_reg})
            if reg_area.get('province_code') and assigned.get('province_code') and reg_area.get('province_code')!=assigned.get('province_code'):
                raise PermissionError('Social Listening search is outside your authorized province')
    return f

def estimate_search_cost(filters):
    f=_normalize_filters(filters)
    selected=f.get('platforms') or DEFAULT_PLATFORMS
    if selected==['search_everywhere']:
        return {'estimated_credits':SEARCH_EVERYWHERE_ESTIMATED_CREDITS,
                'components':[{'endpoint':'/v1/search/everywhere','credits':SEARCH_EVERYWHERE_ESTIMATED_CREDITS,
                'label':'Search Everywhere: one cross-platform query'}],
                'result_limit':f.get('limit',50),'result_limit_affects_cost':False,'filters':f}
    social_sources=[x for x in selected if x!='online_news']
    wants_news='online_news' in selected
    components=[]
    total=0
    if social_sources:
        native_cost=sum(NATIVE_PLATFORM_CREDIT_CAP[x] for x in social_sources)
        total+=native_cost
        components.append({'endpoint':'/v1/search/multi','credits':native_cost,'label':'Native social search: '+', '.join(social_sources)})
    if wants_news:
        total+=GOOGLE_NEWS_ESTIMATED_CREDITS
        components.append({'endpoint':'/v1/google_news/search','credits':GOOGLE_NEWS_ESTIMATED_CREDITS,'label':'Online News'})
    return {'estimated_credits':total,'components':components,'result_limit':f.get('limit',50),'result_limit_affects_cost':False,'filters':f}

def _filter_fingerprint(filters):
    return hashlib.sha256(json.dumps(_normalize_filters(filters),sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def search_preflight(db:Session,p,filters):
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    scoped=_scope_filters(p,filters)
    estimate=estimate_search_cost(scoped)
    fingerprint=_filter_fingerprint(estimate['filters'])
    cutoff=utc_now_naive()-timedelta(minutes=10)
    recent_q=db.query(SocialListeningRun).filter(SocialListeningRun.provider=='SOCIALCRAWL',SocialListeningRun.status=='COMPLETED',SocialListeningRun.executed_at>=cutoff)
    if p.get('role')!='National Administrator':
        recent_q=recent_q.filter(SocialListeningRun.executed_by==p['id'])
    recent=recent_q.order_by(SocialListeningRun.executed_at.desc()).limit(50).all()
    duplicate=None
    for run in recent:
        try:
            if _filter_fingerprint(json.loads(run.query_json or '{}'))==fingerprint:
                age=max(0,int((utc_now_naive()-run.executed_at).total_seconds()))
                duplicate={'run_id':str(run.id),'executed_at':run.executed_at.isoformat(),'seconds_ago':age,'credits_used':run.credits_used,'result_count':run.result_count,'cached':run.cached}
                break
        except Exception:
            continue
    return {**estimate,'duplicate_recent':duplicate,'confirmation_required':estimate['estimated_credits']>0}

def usage_summary(db:Session,p):
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    q=db.query(SocialListeningProviderUsage)
    visibility_scope='all' if p.get('role')=='National Administrator' else 'self'
    if visibility_scope=='self':
        q=q.filter(SocialListeningProviderUsage.user_id==p['id'])
    rows=q.order_by(SocialListeningProviderUsage.created_at.desc()).limit(100).all()
    cutoff=utc_now_naive()-timedelta(hours=24)
    recent=[x for x in rows if x.created_at>=cutoff]
    user_ids={str(x.user_id) for x in rows if x.user_id}
    names={}
    for uid in user_ids:
        try:
            user=db.get(User,int(uid))
            if user: names[uid]=user.full_name or user.email
        except Exception:
            pass
    items=[{'id':str(x.id),'provider':x.provider,'endpoint':x.endpoint,'request_id':x.provider_request_id,'credits_used':x.credits_used,'credits_remaining':x.credits_remaining,'cached':x.cached,'result_count':x.result_count,'user_id':x.user_id,'user_name':names.get(str(x.user_id),str(x.user_id or 'Unknown user')),'created_at':x.created_at.isoformat()} for x in rows]
    return {'usage':items,'visibility_scope':visibility_scope,'summary':{'last_24h_credits':sum(x.credits_used for x in recent),'last_24h_calls':len(recent),'listed_credits':sum(x.credits_used for x in rows),'listed_calls':len(rows)}}

def _provider_source_name(name):
    n=str(name or '').strip().lower()
    if n in ('twitter','x','x/twitter'): return 'twitter-ai-search'
    if n=='facebook':
        raise ValueError('Facebook is not supported by SocialCrawl Universal Search Everywhere. Use a supported source or a dedicated Facebook endpoint.')
    if n not in SUPPORTED_EVERYWHERE_SOURCES:
        raise ValueError(f'Unsupported SocialCrawl source for Universal Search: {name}')
    return n

def _query_text(f):
    parts=[]
    if f.get('query'): parts.append(str(f['query']))
    if f.get('exact_phrase'): parts.append('"'+str(f['exact_phrase'])+'"')
    for x in f.get('include_terms',[]): parts.append(str(x))
    for x in f.get('exclude_terms',[]): parts.append('-'+str(x))
    for x in f.get('hashtags',[]): parts.append('#'+str(x).lstrip('#'))
    query=' '.join(parts).strip()
    if not query: raise ValueError('A SocialCrawl search query is required')
    return query

def _provider_params(filters):
    f=_normalize_filters(filters)
    params={'query':_query_text(f)}
    social_sources=[x for x in f.get('platforms',[]) if x not in ('online_news','search_everywhere')]
    if social_sources:
        params['sources']=','.join(_provider_source_name(x) for x in social_sources)
    if f.get('exclude_sources'):
        if params.get('sources'):
            raise ValueError('SocialCrawl sources and exclude cannot be used together')
        params['exclude']=','.join(_provider_source_name(x) for x in f['exclude_sources'])
    if f.get('date_from') or f.get('date_to'):
        if f.get('lookback_days'):
            raise ValueError('Choose either lookback days or an explicit date range, not both')
        if f.get('date_from'): params['from_date']=f['date_from']
        if f.get('date_to'): params['to_date']=f['date_to']
    elif f.get('lookback_days'):
        params['lookback_days']=f['lookback_days']
    if f.get('minimum_relevance') not in (None,''):
        params['relevance']='filter'
        params['relevance_threshold']=f['minimum_relevance']
    return params

def _multi_provider_params(filters):
    f=_normalize_filters(filters)
    selected=[x for x in f['platforms'] if x!='online_news']
    if not selected: raise ValueError('Select at least one social platform')
    params={'query':_query_text(f),'platforms':','.join('twitter' if x in ('twitter-ai-search','x') else x for x in selected)}
    if f.get('date_from'): params['since']=f['date_from']
    if f.get('minimum_relevance') not in (None,''):
        params['relevance']='filter'
        params['relevance_threshold']=f['minimum_relevance']
    return params

def _news_params(filters):
    f=_normalize_filters(filters)
    params={'keyword':_query_text(f),'depth':min(max(int(f.get('limit') or 50),10),100)}
    if f.get('language'): params['language_code']=f['language']
    if f.get('date_from'): params['from']=f['date_from']
    if f.get('date_to'): params['to']=f['date_to']
    if not f.get('date_from') and not f.get('date_to') and f.get('lookback_days'):
        days=int(f['lookback_days'])
        params['time_range']='day' if days<=1 else 'week' if days<=7 else 'month' if days<=31 else 'year'
    return params

def _extract_items(envelope):
    if isinstance(envelope,list):
        return envelope
    if not isinstance(envelope,dict):
        return []
    containers=[envelope]
    data=envelope.get('data')
    if isinstance(data,list):
        return data
    if isinstance(data,dict):
        containers.append(data)
    seen=set()
    while containers:
        container=containers.pop(0)
        if not isinstance(container,dict) or id(container) in seen:
            continue
        seen.add(id(container))
        for key in ('items','articles','results','news','posts','candidates'):
            value=container.get(key)
            if isinstance(value,list):
                return value
            if isinstance(value,dict):
                containers.append(value)
        for key in ('data','payload','response'):
            value=container.get(key)
            if isinstance(value,list):
                return value
            if isinstance(value,dict):
                containers.append(value)
    return []

def _value(item,*paths,default=''):
    for p in paths:
        cur=item
        ok=True
        for part in p.split('.'):
            if isinstance(cur,dict) and part in cur:
                cur=cur[part]
            elif isinstance(cur,list) and part.isdigit():
                idx=int(part)
                if 0 <= idx < len(cur): cur=cur[idx]
                else: ok=False; break
            else:
                ok=False; break
        if ok and cur not in (None,''): return cur
    return default

def _matches_local_filters(r, filters):
    f=_normalize_filters(filters)
    txt=(r.get('text_content') or '').lower()
    from .collection_date_scope import publication_in_window
    if not publication_in_window(r.get('published_at'),f.get('date_from',''),f.get('date_to','')):return False
    if f.get('language') and (r.get('language') or '').lower()!=str(f['language']).lower(): return False
    if f.get('accounts'):
        h=(r.get('observed_handle') or '').lower(); a=(r.get('author_name') or '').lower()
        wanted=[str(x).lower() for x in f['accounts']]
        if not any(x in h or x in a for x in wanted): return False
    if f.get('locations') and not any(str(x).lower() in txt for x in f['locations']): return False
    if f.get('topics') and not any(str(x).lower() in txt for x in f['topics']): return False
    if f.get('issue_category') and str(f['issue_category']).lower() not in txt: return False
    if f.get('content_types') and (r.get('content_type') or '').lower() not in [str(x).lower() for x in f['content_types']]: return False
    if f.get('minimum_relevance') not in (None,''):
        try:
            if float(r.get('relevance_score') or 0) < float(f['minimum_relevance']): return False
        except Exception: pass
    if f.get('minimum_engagement') not in (None,''):
        try:
            if float((r.get('engagement') or {}).get('engagement_rate') or 0) < float(f['minimum_engagement']): return False
        except Exception: pass
    return True

def _news_article_payload(item):
    if not isinstance(item,dict):
        return {}
    for key in ('article','news_article','newsArticle','result','item'):
        value=item.get(key)
        if isinstance(value,dict):
            return value
    return item

def _news_language(article, title, snippet, text, url):
    """Use provider-declared language first; otherwise conservative text detection."""
    from .source_retrieval import _language_detection
    from urllib.parse import urlparse
    declared=str(_value(article,'computed.language','post.computed.language','source_items.0.metadata.language','source_items.0.language','language','metadata.language',default='') or '').strip()
    normalized=declared.lower().replace('_','-').split('-')[0]
    if normalized=='in': normalized='id'
    if normalized in ('id','en','ms'):
        return normalized
    host=(urlparse(url).hostname or '').lower()
    # The English edition of Tempo is a publisher-provided language signal.
    publisher_language='en' if host=='en.tempo.co' else ''
    detection=_language_detection(' '.join([title,snippet,text]),publisher_language)
    if detection['confidence'] in ('HIGH','MEDIUM'):
        return detection['code']
    return publisher_language or ''

def recover_existing_news_languages(db):
    """Fill missing Online News language from stored evidence only; never touch raw evidence."""
    rows=db.query(SocialListeningResult).filter(SocialListeningResult.platform=='online_news',SocialListeningResult.language.in_(['', 'unknown', 'Unknown'])).all()
    changed=0
    for row in rows:
        try:
            raw=json.loads(row.raw_payload_json or '{}')
            article=_news_article_payload(raw)
            title=str(_value(article,'title','headline',default='') or '')
            snippet=str(_value(article,'snippet','summary','description',default='') or '')
            language=_news_language(article,title,snippet,row.text_content or '',row.canonical_url or '')
            if language:
                row.language=language
                changed+=1
        except (TypeError,ValueError):
            continue
    if changed:
        db.commit()
    return changed

def sync_promoted_news_languages(db):
    """Backfill only unknown language on linked promoted intelligence records."""
    rows=db.query(SocialListeningResult).filter(
        SocialListeningResult.platform=='online_news',
        SocialListeningResult.promoted_intelligence_id.isnot(None)
    ).all()
    changed=0
    labels={'en':'English','id':'Bahasa Indonesia','ms':'Bahasa Melayu'}
    for row in rows:
        language=(row.language or '').strip().lower()
        if language not in labels:
            continue
        item=db.get(IntelligenceItem,row.promoted_intelligence_id)
        if not item or item.source_type!='SOCIAL_LISTENING':
            continue
        if (item.original_language or '').strip().lower() not in ('','unknown','undetermined'):
            continue
        if (item.original_language_code or '').strip().lower() not in ('','unknown','undetermined'):
            continue
        # Only fill blank/unknown fields, preserving reviewed source context.
        item.original_language=labels[language]
        item.original_language_code=language
        changed+=1
    if changed:
        db.commit()
    return changed

def _map_result(db,item,default_platform=''):
    # SocialCrawl's normalized search rows are post-shaped:
    # post.content.text, post.author, post.engagement, post.published_at,
    # plus a sibling computed block. Keep legacy fallbacks for provider variations.
    article=_news_article_payload(item) if default_platform=='online_news' else item
    url=str(_value(article,'post.url','url','link','canonical_url','permalink',default=''))
    author_value=_value(article,'post.author.display_name','post.author.username','source_items.0.author','author.display_name','author.name','author.username','username','owner.name','source.name','source.title','publisher.name','publisher.title','source','publisher','domain',default='')
    if isinstance(author_value,dict):
        author_value=author_value.get('name') or author_value.get('title') or author_value.get('domain') or ''
    author=str(author_value or '')
    handle=str(_value(article,'post.author.username','source_items.0.author','author.username','author.handle','handle','username','owner.username',default=''))
    title=str(_value(article,'title','headline','post.title',default=''))
    snippet=str(_value(article,'snippet','summary','description','content_snippet','excerpt',default=''))
    # Prefer actual article body when supplied; Google News often returns only
    # title/snippet. Never invent missing full-text content.
    if default_platform=='online_news':
        raw_text=_value(article,'full_text','fullText','article_text','articleText','body.text','body','content.text','content','text',default='')
    else:
        raw_text=_value(article,'post.content.text','content.text','text','content','caption','description','body',default='')
    text=str(raw_text).strip() if isinstance(raw_text,(str,int,float)) else ''
    if not text:
        text=' — '.join(x for x in [title,snippet] if x)
    if default_platform=='online_news' and not text:
        text=title

    platform=str(_value(article,'platform','network',default=default_platform or ''))
    rid=str(_value(article,'post.id','id','article_id','articleId','post_id','video_id','shortcode',default=''))
    language=str(_value(article,'computed.language','post.computed.language','source_items.0.metadata.language','source_items.0.language','language','metadata.language',default=''))
    if platform=='online_news':
        language=_news_language(article,title,snippet,text,url)
    relevance=_value(article,'computed.relevance.p','computed.relevance.score','relevance_score','relevance.score','score',default='')
    published=_value(article,'post.published_at','source_items.0.published_at','source_items.0.date','published_at','published','publish_date','published_date','post.datetime','datetime','created_at','timestamp','date',default='')
    identity,observed=source_identity(db,{'source_url':url})
    if handle and not observed: observed=handle
    engagement={
      'views':_value(item,'post.engagement.views','source_items.0.engagement.views','engagement.views','metrics.views','views','view_count',default=None),
      'likes':_value(item,'post.engagement.likes','source_items.0.engagement.likes','engagement.likes','metrics.likes','likes','like_count',default=None),
      'comments':_value(item,'post.engagement.comments','source_items.0.engagement.comments','engagement.comments','metrics.comments','comments','comment_count',default=None),
      'shares':_value(item,'post.engagement.shares','source_items.0.engagement.shares','engagement.shares','metrics.shares','shares','share_count',default=None),
      'saves':_value(item,'post.engagement.saves','source_items.0.engagement.saves','engagement.saves','metrics.saves','saves',default=None),
      'engagement_rate':_value(item,'computed.engagement_rate','post.computed.engagement_rate','source_items.0.engagement.engagement_rate','engagement.engagement_rate','engagement_rate',default=None),
      'estimated_reach':_value(item,'computed.estimated_reach','post.computed.estimated_reach','source_items.0.engagement.estimated_reach','estimated_reach',default=None),
    }
    fp=hashlib.sha256((platform+'|'+rid+'|'+url+'|'+text[:2000]).encode()).hexdigest()
    from .author_recovery import clean_name, source_candidate
    kind=str(_value(item,'post.content.type','content_type','type','record_type',default=''))
    explicit, handle_from_source, provenance=source_candidate(
        platform,kind,item,identity,observed or handle,url)
    # Parent post/page names are never assigned to a comment. Existing provider
    # names from ambiguous metadata must pass through source-role extraction.
    if explicit:
        author=explicit
    elif 'comment' in kind.lower() or 'reply' in kind.lower() or not clean_name(author):
        author=''
    if explicit:
        identity={**identity,'author_attribution':{'method':provenance,
            'status':'SOURCE_OBSERVED_NOT_IDENTITY_VERIFIED',
            'subject':'comment' if 'comment' in kind.lower() else 'post',
            'paid_provider_called':False}}
    # source_identity may fall back to the hostname for a publisher/domain
    # label. A domain is not a post-author handle; use source-role evidence.
    # In particular an Instagram /p/ permalink does not expose its author.
    return {'provider_result_id':rid,'platform':platform,'content_type':kind,
      'canonical_url':url,'author_name':author,'observed_handle':handle_from_source or '',
      'published_at':str(published or ''),'text_content':text,'language':language,
      'relevance_score':str(relevance) if relevance not in (None,'') else '',
      'engagement':engagement,'geography':{},'source_identity':identity,
      'watchlist_matches':[],'content_fingerprint':fp,'raw':item}

def filter_options(db:Session,p):
    regions=json.loads(Path(__file__).with_name('regions.json').read_text(encoding='utf-8'))
    provinces=regions.get('provinces',[])
    regencies=regions.get('regencies',[])
    if p.get('geographic_scope')!='Nationwide':
        pcode=p.get('province_code') or province_code_for(p.get('province'))
        provinces=[x for x in provinces if str(x.get('code'))==str(pcode)]
        regencies=[x for x in regencies if str(x.get('province_code'))==str(pcode)]
        if p.get('geographic_scope')=='Regency/City':
            rcode=p.get('regency_city_code') or regency_code_for(p.get('regency_city'),pcode)
            regencies=[x for x in regencies if str(x.get('code'))==str(rcode)]
    categories=db.query(IssueCategory).filter(IssueCategory.active.is_(True)).order_by(IssueCategory.sort_order,IssueCategory.name).all()
    watchlists=[x for x in db.query(WatchlistItem).filter(WatchlistItem.status=='Active').order_by(WatchlistItem.name).all() if allowed(p,x)]
    return {
      'issue_categories':[{'id':str(x.id),'name':x.name} for x in categories],
      'provinces':provinces,
      'regencies':regencies,
      'watchlists':[{'id':str(x.id),'name':x.name,'type':x.type,'province':x.province,'regency_city':x.regency_city} for x in watchlists],
      'platforms':AVAILABLE_PLATFORMS,
      'content_types':['post','video','short','reel','comment','reply'],
      'languages':[{'value':'id','label':'Bahasa Indonesia'},{'value':'en','label':'English'}],
      'sort_options':[{'value':'relevance','label':'Relevance'},{'value':'newest','label':'Newest'},{'value':'engagement','label':'Engagement'}]
    }

def capabilities():
    return {'provider':'SOCIALCRAWL','configured':bool(SOCIALCRAWL_API_KEY),'base_url':SOCIALCRAWL_BASE_URL,'endpoint':'/v1/search/multi','auth':'x-api-key',
      'platforms':AVAILABLE_PLATFORMS,'default_platforms':DEFAULT_PLATFORMS,'filters':sorted(ALLOWED_FILTERS),'credit_estimates':{'search_everywhere':SEARCH_EVERYWHERE_ESTIMATED_CREDITS,'native_platforms':NATIVE_PLATFORM_CREDIT_CAP,'google_news':GOOGLE_NEWS_ESTIMATED_CREDITS}}

def provider_status():
    if not SOCIALCRAWL_API_KEY:
        return {'provider':'SOCIALCRAWL','configured':False,'connected':False,'balance':None,'message':'SOCIALCRAWL_API_KEY is not configured in Render'}
    headers={'x-api-key':SOCIALCRAWL_API_KEY,'Accept':'application/json'}
    try:
        with httpx.Client(timeout=20) as client:
            res=client.get(SOCIALCRAWL_BASE_URL+'/v1/credits/balance',headers=headers)
        try: env=res.json()
        except Exception: env={}
        if res.status_code>=400 or env.get('success') is False:
            detail=env.get('error') or env.get('message') or res.text or f'HTTP {res.status_code}'
            if isinstance(detail,dict): detail=detail.get('message') or detail.get('type') or json.dumps(detail)
            return {'provider':'SOCIALCRAWL','configured':True,'connected':False,'balance':None,'message':str(detail)}
        data=env.get('data') or {}
        return {'provider':'SOCIALCRAWL','configured':True,'connected':True,'balance':data.get('balance',env.get('credits_remaining')),'request_id':env.get('request_id'),'credits_used':env.get('credits_used',0),'message':'Connected'}
    except Exception as e:
        return {'provider':'SOCIALCRAWL','configured':True,'connected':False,'balance':None,'message':str(e)}

def ensure_result_id_sequence_ready(db):
    """Repair sequence drift using the same PostgreSQL DB as the live app.

    Lock result inserts while inspecting max(id), and release before calling
    the paid provider. Existing results are never modified or deleted.
    """
    if db.bind.dialect.name!='postgresql':
        return
    from sqlalchemy import text
    db.execute(text('LOCK TABLE social_listening_results IN SHARE ROW EXCLUSIVE MODE'))
    row=db.execute(text("""
        SELECT COALESCE((SELECT MAX(id) FROM social_listening_results),0) AS max_id,
               last_value AS sequence_id, is_called
        FROM social_listening_results_id_seq
    """)).one()
    next_id=row.sequence_id + (1 if row.is_called else 0)
    if next_id <= row.max_id:
        db.execute(text("SELECT setval('social_listening_results_id_seq', :max_id, true)"), {'max_id':row.max_id})
        verified=db.execute(text("SELECT last_value, is_called FROM social_listening_results_id_seq")).one()
        if verified.last_value < row.max_id or not verified.is_called:
            raise ValueError('Social Listening database ID sequence repair verification failed')
    db.commit()

def execute_search(db:Session,p,filters,rule_id=None,provider_client=None,confirmed_cost=False,legacy_batch_id=None,watchlist_context=None):
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    f=_scope_filters(p,filters)
    everywhere=f.get('platforms')==['search_everywhere']
    if everywhere and (not str(f.get('query') or '').strip() or len(str(f['query']))>512):
        raise ValueError('Search Everywhere query must be 1–512 characters')
    estimate=estimate_search_cost(f)
    if provider_client is None and estimate['estimated_credits']>0 and confirmed_cost:
        ensure_result_id_sequence_ready(db)
    if provider_client is None and estimate['estimated_credits']>0 and not confirmed_cost:
        raise ValueError(f"COST_CONFIRMATION_REQUIRED: estimated maximum {estimate['estimated_credits']} SocialCrawl credits")
    from . import prism_collection_budget as collection_budget
    requested=collection_budget.legacy_requested(f)
    collection_budget.lock(db)
    collection_budget.assert_capacity(db,requested)
    receipt={'reserved_posts':requested,'observed_rows':0,'ledger_mapped':0,'submission_uncertain':False}
    stored_filters={**f,'province':f.get('province',''),'regency_city':f.get('regency_city',''),'legacy_collection':receipt}
    if watchlist_context is not None:
        stored_filters['independent_watchlist']={**watchlist_context,'source_ids':[]}
    if legacy_batch_id is not None:
        from .legacy_collection_guard import checkpoint
        parent,parent_meta=checkpoint(db,legacy_batch_id,persist=False)
        stored_filters['legacy_batch_id']=parent.id
    run=SocialListeningRun(rule_id=rule_id,query_json=_json(stored_filters),executed_by=p['id'],status='RUNNING'); db.add(run);db.flush()
    if legacy_batch_id is not None:
        from .models import CampaignRun
        db.add(CampaignRun(campaign_id=int(parent_meta['campaign_id']),social_listening_run_id=run.id,triggered_by='MANUAL'))
    db.commit(); db.refresh(run)
    selected=f.get('platforms') or DEFAULT_PLATFORMS
    wants_news='online_news' in selected
    social_sources=[x for x in selected if x!='online_news' and x!='search_everywhere']
    endpoint='/v1/search/multi + /v1/google_news/search' if social_sources and wants_news else '/v1/google_news/search' if wants_news else '/v1/search/multi'
    if everywhere: endpoint='/v1/search/everywhere'
    ledger_id=None
    def before_submission():
        if legacy_batch_id is not None:checkpoint(db,legacy_batch_id,persist=False,submitting=True)
        receipt['submission_uncertain']=True
        run.query_json=_json(stored_filters);db.commit()
    def record_receipt(env):
        # Persist known provider consumption before mapping or a second endpoint.
        nonlocal ledger_id
        receipt['observed_rows']+=len(_extract_items(env))
        receipt['submission_uncertain']=False
        run.query_json=_json(stored_filters)
        run.credits_used=int(run.credits_used or 0)+int(env.get('credits_used') or 0)
        request=str(env.get('request_id') or '')
        run.provider_request_id=','.join(x for x in [run.provider_request_id,request] if x)[:255]
        if env.get('credits_remaining') is not None:run.credits_remaining=int(env['credits_remaining'])
        ledger=db.get(SocialListeningProviderUsage,ledger_id) if ledger_id is not None else None
        if ledger is None:
            ledger=SocialListeningProviderUsage(provider='SOCIALCRAWL',endpoint=endpoint,user_id=p['id'],result_count=0)
            db.add(ledger)
        ledger.provider_request_id=run.provider_request_id;ledger.credits_used=run.credits_used
        ledger.credits_remaining=run.credits_remaining
        db.flush();ledger_id=ledger.id;db.commit()
    try:
        if provider_client:
            before_submission();envelope=provider_client(f);record_receipt(envelope)
        else:
            if not SOCIALCRAWL_API_KEY: raise ValueError('SOCIALCRAWL_API_KEY is not configured in Render')
            headers={'x-api-key':SOCIALCRAWL_API_KEY,'Accept':'application/json'}
            envelopes=[]
            def call_provider(path,params):
                before_submission()
                with httpx.Client(timeout=75) as client:
                    res=client.get(SOCIALCRAWL_BASE_URL+path,params=params,headers=headers)
                    try: env=res.json()
                    except Exception: env={}
                    if res.status_code >= 400:
                        detail=(env.get('error') or env.get('message') or res.text or f'HTTP {res.status_code}')
                        if isinstance(detail,dict): detail=detail.get('message') or detail.get('type') or json.dumps(detail)
                        raise ValueError(f'SocialCrawl request failed ({res.status_code}): {detail}')
                    if env.get('success') is False:
                        detail=env.get('error') or env.get('message') or 'SocialCrawl returned success=false'
                        if isinstance(detail,dict): detail=detail.get('message') or detail.get('type') or json.dumps(detail)
                        raise ValueError(f'SocialCrawl request failed: {detail}')
                    record_receipt(env)
                    return env
            if everywhere:
                envelopes.append(call_provider('/v1/search/everywhere',_provider_params(f)))
            if social_sources:
                sf=dict(f); sf['platforms']=social_sources
                envelopes.append(call_provider('/v1/search/multi',_multi_provider_params(sf)))
            if wants_news:
                news_env=call_provider('/v1/google_news/search',_news_params(f))
                news_items=_extract_items(news_env)
                for item in news_items:
                    if isinstance(item,dict): item['platform']='online_news'
                news_env=dict(news_env)
                data_block=news_env.get('data')
                if not isinstance(data_block,dict):
                    data_block={}
                data_block['items']=news_items
                news_env['data']=data_block
                envelopes.append(news_env)
            if not envelopes: raise ValueError('Select at least one platform or Online News')
            envelope={
              'success':True,
              'request_id':','.join(str(x.get('request_id') or '') for x in envelopes if x.get('request_id')),
              'credits_used':sum(int(x.get('credits_used') or 0) for x in envelopes),
              'credits_remaining':next((int(x.get('credits_remaining')) for x in reversed(envelopes) if x.get('credits_remaining') is not None),0),
              'cached':all(bool(x.get('cached')) for x in envelopes),
              'data':{'items':[item for x in envelopes for item in _extract_items(x)]}
            }
        items=_extract_items(envelope)
        if legacy_batch_id is not None:checkpoint(db,legacy_batch_id,persist=False)
        collection_budget.lock(db)
        collection_budget.assert_storage(db,len(items),exclude_run_id=run.id)
        mapped=[]
        sample=items[0] if items else {}
        sample_keys=sorted(list(sample.keys()))[:20] if isinstance(sample,dict) else []
        nested_keys={}
        if isinstance(sample,dict):
            for key,value in sample.items():
                if isinstance(value,dict):
                    nested_keys[str(key)]=sorted(list(value.keys()))[:20]
        diagnostics={'provider_items':len(items),'mapped_items':0,'filtered_items':0,'duplicate_items':0,'empty_items':0,'sample_item_keys':sample_keys,'sample_nested_keys':nested_keys}
        default_platform='online_news' if wants_news and not social_sources else ''
        seen_result_ids=set()
        from sqlalchemy import or_
        from .collection_identity_v13 import source_keys,index_rows,pick,ambiguous,explicit_scope,scoped_rows,matches_for
        current_scope=explicit_scope(stored_filters)
        scope_cache={}
        new_rows=0
        reused_rows=0
        for raw in items:
            if everywhere and isinstance(raw,dict):
                origins=raw.get('source_items')
                origin=origins[0] if isinstance(origins,list) and origins and isinstance(origins[0],dict) else {}
                if origin:
                    raw={**raw,'platform':origin.get('platform') or origin.get('source') or raw.get('platform') or 'unknown',
                         'url':origin.get('url') or origin.get('canonical_url') or raw.get('url'),
                         'published_at':origin.get('date') or origin.get('published_at') or raw.get('published_at')}
            m=_map_result(db,raw,default_platform=default_platform)
            if not (m.get('text_content') or m.get('canonical_url') or m.get('author_name')):
                diagnostics['empty_items']+=1
                continue
            diagnostics['mapped_items']+=1
            if not _matches_local_filters(m,f):
                diagnostics['filtered_items']+=1
                continue
            keys=source_keys('SOCIALCRAWL',m['platform'],m['content_type'],m['provider_result_id'],m['canonical_url'])
            exact_filters=[]
            if m['provider_result_id']:exact_filters.append(SocialListeningResult.provider_result_id==m['provider_result_id'])
            if m['canonical_url']:exact_filters.append(SocialListeningResult.canonical_url==m['canonical_url'])
            matches=db.query(SocialListeningResult).filter(or_(*exact_filters)).all() if exact_filters else []
            compatible=scoped_rows(db,matches,run.id,current_scope,scope_cache)
            compatible_ids={x.id for x in compatible}
            identity_index=index_rows(compatible)
            outside_index=index_rows([x for x in matches if x.id not in compatible_ids])
            if ambiguous(identity_index,keys,m):
                diagnostics['identity_conflict_occurrences']=diagnostics.get('identity_conflict_occurrences',0)+1
            # Fingerprints are useful diagnostics, not proof of source identity.
            # Preserve a separate source record when no exact unambiguous key exists.
            existing=pick(identity_index,keys,m)
            if existing and not _result_in_scope(db,p,existing):existing=None
            if not existing and matches_for(outside_index,keys):
                diagnostics['scope_incompatible_reused_rows']=diagnostics.get('scope_incompatible_reused_rows',0)+1
            if existing:
                diagnostics['duplicate_items']+=1
                if existing.id in seen_result_ids:continue
                seen_result_ids.add(existing.id)
                reused_rows+=1
                mapped.append(serialize_result(existing))
                continue
            row=SocialListeningResult(run_id=run.id,provider_result_id=m['provider_result_id'],platform=m['platform'],content_type=m['content_type'],canonical_url=m['canonical_url'],author_name=m['author_name'],observed_handle=m['observed_handle'],published_at=m['published_at'],text_content=m['text_content'],language=m['language'],relevance_score=m['relevance_score'],engagement_json=_json(m['engagement']),geography_json=_json(m['geography']),source_identity_json=_json(m['source_identity']),watchlist_matches_json='[]',review_state='DISCOVERED',raw_payload_json=_json(m['raw']),content_fingerprint=m['content_fingerprint']); db.add(row); db.flush(); seen_result_ids.add(row.id); mapped.append(serialize_result(row)); new_rows+=1
            if len(mapped)<=12 and os.getenv('MEDIA_THUMBNAIL_CACHE_ENABLED','true').lower()=='true':
                from .campaigns import _existing_thumbnail
                from .thumbnail_cache import cache_thumbnail
                cache_thumbnail(db,row,_existing_thumbnail(row))
        diagnostics['new_rows']=new_rows
        diagnostics['reused_rows']=reused_rows
        diagnostics['linked_candidates']=len(mapped)
        diagnostics['provider_page_only']=True
        run.provider_request_id=str(envelope.get('request_id') or ''); run.credits_used=int(envelope.get('credits_used') or 0); run.credits_remaining=int(envelope.get('credits_remaining') or 0); run.cached=bool(envelope.get('cached')); run.result_count=len(mapped); run.status='COMPLETED'
        receipt['ledger_mapped']=len(mapped)
        if watchlist_context is not None:
            from .watchlist_independent_contract import collection_association,name_match
            ids=[r['id'] for r in mapped if name_match(r.get('text_content'),[watchlist_context['alias']])]
            stored_filters['independent_watchlist']={**watchlist_context,**collection_association(watchlist_context['watchlist_id'],ids)}
        run.query_json=_json(stored_filters)
        ledger=db.get(SocialListeningProviderUsage,ledger_id) if ledger_id is not None else None
        if ledger is None:
            ledger=SocialListeningProviderUsage(provider='SOCIALCRAWL',endpoint=endpoint,user_id=p['id']);db.add(ledger)
        ledger.provider_request_id=run.provider_request_id;ledger.credits_used=run.credits_used
        ledger.credits_remaining=run.credits_remaining;ledger.cached=run.cached;ledger.result_count=len(mapped)
        db.commit()
        audit(db,p,'SocialListeningRun',run.id,'SOCIAL_LISTENING_SEARCH_EXECUTED',{'filters':{'new':f},'results':{'new':new_rows,'reused':reused_rows},'diagnostics':{'new':diagnostics}})
        return {'run':serialize_run(run),'results':mapped,'provider':capabilities(),'diagnostics':diagnostics}
    except Exception as e:
        # A failed INSERT invalidates the SQLAlchemy transaction. Roll it back before
        # persisting the failure so the original database error is not masked.
        db.rollback()
        try:
            failed_run=db.get(SocialListeningRun,run.id)
            if failed_run is not None:
                failed_run.status='FAILED'
                failed_run.error_text=str(e)[:2000]
                db.commit()
        except Exception:
            # Do not let failure logging conceal the original provider/storage error.
            db.rollback()
        if isinstance(e,(ValueError,PermissionError)): raise
        raise ValueError(f'SocialCrawl search failed: {e}')

def serialize_rule(x): return {'id':str(x.id),'name':x.name,'description':x.description,'provider':x.provider,'enabled':x.enabled,'filters':json.loads(x.filters_json or '{}'),'created_by':x.created_by,'created_at':x.created_at.isoformat(),'updated_at':x.updated_at.isoformat()}

def _rule_view(db:Session,p,rule):
    data=serialize_rule(rule)
    creator=None
    try:
        creator=db.get(User,int(rule.created_by)) if str(rule.created_by or '').isdigit() else None
    except Exception:
        creator=None
    filters=data.get('filters') or {}
    province=str(filters.get('province') or '').strip()
    regency=str(filters.get('regency_city') or '').strip()
    scope='Nationwide' if not province else (province + (' / '+regency if regency else ''))
    data.update({
      'creator_name':(creator.full_name or creator.email) if creator else str(rule.created_by or 'Unknown user'),
      'is_owner':str(rule.created_by or '')==str(p.get('id') or ''),
      'can_manage':_can_manage_rule(p,rule),
      'scope_label':scope,
    })
    return data

def _can_manage_rule(p,rule):
    return can_manage_social_listening(p) and bool(rule) and (str(rule.created_by or '')==str(p.get('id') or '') or p.get('role')=='National Administrator')

def _visible_rules(db:Session,p):
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    q=db.query(SocialListeningRule).order_by(SocialListeningRule.updated_at.desc())
    if p.get('role')=='National Administrator':
        return q.all()
    return q.filter(SocialListeningRule.created_by==str(p.get('id') or '')).all()

def serialize_run(x): return {'id':str(x.id),'rule_id':str(x.rule_id) if x.rule_id else None,'provider':x.provider,'query':json.loads(x.query_json or '{}'),'provider_request_id':x.provider_request_id,'credits_used':x.credits_used,'credits_remaining':x.credits_remaining,'cached':x.cached,'result_count':x.result_count,'status':x.status,'error_text':x.error_text,'executed_by':x.executed_by,'executed_at':x.executed_at.isoformat()}
def serialize_result(x):
    from .import_quality import social_quality
    from .source_ids import canonical_source_id
    quality=social_quality({
        'id':x.id,'canonical_url':x.canonical_url,'platform':x.platform,
        'published_at':x.published_at,'text_content':x.text_content,
        'observed_handle':x.observed_handle,'author_name':x.author_name
    })
    record={'id':str(x.id),'canonical_source_id':'social:'+str(x.id),'run_id':str(x.run_id),'provider':x.provider,'provider_result_id':x.provider_result_id,'platform':x.platform,'content_type':x.content_type,'canonical_url':x.canonical_url,'author_name':x.author_name,'observed_handle':x.observed_handle,'published_at':x.published_at,'text_content':x.text_content,'language':x.language,'relevance_score':x.relevance_score,'engagement':json.loads(x.engagement_json or '{}'),'geography':json.loads(x.geography_json or '{}'),'source_identity':json.loads(x.source_identity_json or '{}'),'watchlist_matches':json.loads(x.watchlist_matches_json or '[]'),'review_state':x.review_state,'review_notes':x.review_notes,'promoted_intelligence_id':str(x.promoted_intelligence_id) if x.promoted_intelligence_id else None,'collected_at':x.collected_at.isoformat()}
    record['canonical_source_id']=canonical_source_id('social',x.id)
    record['provenance_quality']={
        'missing_fields':list(quality.missing_fields),
        'requires_manual_review':quality.requires_manual_review,
        'provider_id_available':bool(str(x.provider_result_id or '').strip()),
        'publication_time_verified':bool(str(x.published_at or '').strip())
    }
    return record

def social_listening_action(db,p,action,data,id=None,provider_client=None):
    # Fail closed before routing any collection, inspection or mutation action.
    if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
    if action in {'preflight','search','saveRule','deleteRule','runRule'} and not can_manage_social_listening(p):
        raise PermissionError('Manage Social Listening permission required')
    if action in {'campaignDiscoverPreview','campaignDiscoverStart','campaignDiscoverReuse','campaignDiscoverRecover','campaignDiscoverQuarantine','campaignDiscoverStatus','campaignDiscoverLastRunDiagnostics','campaignCandidateSuggestions'}:
        from .prism_discover import action as prism_action
        return prism_action(db,p,action,data,id)
    if action in {'listCampaigns','createCampaign','updateCampaign','deleteCampaign','getCampaign','campaignSchedulePreview','campaignHistory','campaignCostPreview','campaignKeywordPreview','campaignSearchEvidenceAudit','campaignEvidence','campaignCapturedPosts','campaignPublicNoticeEvaluation','campaignEvidenceById','campaignDateTopPosts','campaignDashboard','campaignInsightStatus','campaignInsightGenerate','campaignClassificationSummary','campaignRunReadiness','campaignManualPreflight','campaignManualRun','campaignLegacyCollectionStatus','campaignLegacyCollectionQuarantine','campaignSentimentClassify','campaignSentimentBatchPreview','campaignTopicRefresh','campaignThumbnailRecovery','campaignAuthorRecoveryPreview','campaignAuthorRecoveryApply','campaignMediaCapabilityPreview','campaignIntelligenceInbox','campaignClassificationBatchPreview','campaignSingleAssessmentPreview','campaignSingleAssessmentStart','campaignSingleReanalysisPreview','campaignSingleReanalysisStart','campaignAssessmentBacklogPreview','campaignAssessmentBacklogStart','campaignAssessmentAudit','campaignAssessmentCorrection','campaignOfficerClassificationCorrection','campaignFlagReview','campaignAssessmentJobReconcile','campaignAssessmentInterruptedPreview','campaignAssessmentInterruptedQuarantine','campaignAssessmentCompletionAudit','campaignAssessmentOperationsOverview','campaignCentralAssessmentReadiness','campaignCentralAssessmentStart','campaignAssessmentSupersededPreview','campaignAssessmentSupersededApply','campaignAIWorkerReadiness','campaignAssessmentPilotPreview','campaignAssessmentPilotStart','campaignAssessmentAllStart','campaignAssessmentAllStatus','campaignAssessmentAllResume','campaignFindingGroupsPreview','campaignFindingGroupsSave','campaignFindingGroupsList','campaignFindingGroupsReview','campaignFindingGroupsReadiness','campaignFindingGroupSources','campaignUsageDiagnostics','campaignQAHistorySummary','campaignAcceptanceSnapshot','campaignSummaryReadiness','campaignJurisdictionPreview','campaignJurisdictionReview'}:
        from .campaigns import campaign_action
        return campaign_action(db,p,action,data,id)
    if action=='capabilities': return capabilities()
    if action=='providerStatus': return provider_status()
    if action=='filterOptions': return filter_options(db,p)
    if action=='preflight': return search_preflight(db,p,data.get('filters') or data)
    if action=='search': return execute_search(db,p,data.get('filters') or data,provider_client=provider_client,confirmed_cost=bool(data.get('confirm_cost')))
    if action=='rules': return {'rules':[_rule_view(db,p,x) for x in _visible_rules(db,p)]}
    if action=='saveRule':
        if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
        rid=str(id or data.get('id') or '')
        rule=db.get(SocialListeningRule,int(rid)) if rid.isdigit() else None
        if rule and not _can_manage_rule(p,rule): raise PermissionError('Only the saved search owner or an administrator can modify this rule')
        if not rule: rule=SocialListeningRule(name=str(data.get('name') or 'Untitled monitoring rule'),created_by=p['id']); db.add(rule)
        previous_name=rule.name
        rule.name=str(data.get('name') or rule.name).strip() or 'Untitled monitoring rule'
        rule.description=str(data.get('description') or '').strip()
        rule.enabled=bool(data.get('enabled',True))
        rule.filters_json=_json(_scope_filters(p,data.get('filters') or {}))
        rule.updated_at=utc_now_naive()
        db.commit(); db.refresh(rule)
        audit(db,p,'SocialListeningRule',rule.id,'SOCIAL_LISTENING_RULE_SAVED',{'name':{'old':previous_name,'new':rule.name},'enabled':{'new':rule.enabled}})
        return {'rule':_rule_view(db,p,rule)}
    if action=='deleteRule':
        if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
        rule=db.get(SocialListeningRule,int(id)) if str(id or '').isdigit() else None
        if not rule: raise ValueError('Saved search not found')
        if not _can_manage_rule(p,rule): raise PermissionError('Only the saved search owner or an administrator can delete this rule')
        rule_id=rule.id; rule_name=rule.name
        db.query(SocialListeningRun).filter(SocialListeningRun.rule_id==rule.id).update({SocialListeningRun.rule_id:None},synchronize_session=False)
        db.delete(rule); db.commit()
        audit(db,p,'SocialListeningRule',rule_id,'SOCIAL_LISTENING_RULE_DELETED',{'name':{'old':rule_name}})
        return {'deleted':True,'id':str(rule_id)}
    if action=='runRule':
        rule=db.get(SocialListeningRule,int(id)) if str(id or '').isdigit() else None
        if not rule or not rule.enabled: raise ValueError('Monitoring rule unavailable')
        if not _can_manage_rule(p,rule): raise PermissionError('Only the saved search owner or an administrator can run this rule')
        return execute_search(db,p,json.loads(rule.filters_json or '{}'),rule_id=rule.id,provider_client=provider_client,confirmed_cost=bool(data.get('confirm_cost')))
    if action=='queue':
        if not has(p,'view_intelligence'): raise PermissionError('Not permitted')
        all_rows=db.query(SocialListeningResult).order_by(SocialListeningResult.collected_at.desc()).limit(500).all()
        all_rows=[x for x in all_rows if _result_in_scope(db,p,x)]
        counts={'ALL':len(all_rows)}
        for key in ('DISCOVERED','RELEVANT','MONITOR','NOT_RELEVANT','PROMOTED'):
            counts[key]=sum(1 for x in all_rows if x.review_state==key)
        state=str(data.get('state') or '')
        if state and state not in counts: raise ValueError('Invalid social review queue state')
        rows=[x for x in all_rows if not state or x.review_state==state]
        return {'results':[serialize_result(x) for x in rows],'counts':counts}
    if action=='usage':
        return usage_summary(db,p)
    row=db.get(SocialListeningResult,int(id)) if str(id or '').isdigit() else None
    if not row: raise ValueError('Social listening result not found')
    if not _result_in_scope(db,p,row): raise PermissionError('Social listening result is outside your authorized geographic scope')
    if action=='review':
        if not has(p,'human_validation'): raise PermissionError('Reviewer permission required')
        if row.promoted_intelligence_id or row.review_state=='PROMOTED':
            raise ValueError('Promoted Social Listening results are locked from further review changes')
        decision=str(data.get('decision') or '')
        notes=str(data.get('notes') or '').strip()
        if decision not in ('RELEVANT','MONITOR','NOT_RELEVANT'): raise ValueError('Invalid decision')
        if decision=='NOT_RELEVANT' and len(notes)<5: raise ValueError('Review notes are required when marking a result Not Relevant')
        row.review_state=decision; row.review_notes=notes; db.commit(); audit(db,p,'SocialListeningResult',row.id,'SOCIAL_LISTENING_RESULT_REVIEWED',{'review_state':{'new':decision},'review_notes':{'new':notes or None}}); return {'result':serialize_result(row)}
    if action=='promote':
        if not has(p,'add_intelligence'): raise PermissionError('Not permitted')
        if row.promoted_intelligence_id: return {'intelligence_id':str(row.promoted_intelligence_id),'already_promoted':True}
        if row.review_state not in ('RELEVANT','MONITOR'):
            raise ValueError('Human review is required before adding this result to Intelligence')
        from .source_ids import canonical_source_id
        item=create_intelligence(db,p,{'source_id':canonical_source_id('social',row.id),'title':(row.text_content[:160] or 'Social listening result'),'original_content':row.text_content,'source_type':'SOCIAL_LISTENING','ingestion_method':'SOCIALCRAWL','observed_publisher_handle':row.observed_handle,'provider_source_metadata':{'provider':'SOCIALCRAWL','run_id':row.run_id,'provider_result_id':row.provider_result_id},'source_identity':json.loads(row.source_identity_json or '{}'),'source_url':row.canonical_url,'source_name':row.author_name,'platform':row.platform,'author':row.author_name,'publication_datetime':row.published_at,'publication_time_precision':('SECOND' if row.published_at and len(row.published_at.strip())>=19 else 'DATE' if row.published_at and len(row.published_at.strip())>=10 else 'UNKNOWN'),'original_language':row.language,'original_language_code':('id' if row.language.strip().lower() in ('indonesian','bahasa indonesia','id') else 'en' if row.language.strip().lower() in ('english','en') else ''),'collection_datetime':_now(),'evidence_state':'UNVERIFIED','review_status':'Pending Review'})
        row.promoted_intelligence_id=item.id; row.review_state='PROMOTED'; db.commit(); audit(db,p,'SocialListeningResult',row.id,'SOCIAL_LISTENING_RESULT_PROMOTED',{'intelligence_id':{'new':item.intelligence_id}}); return {'intelligence_id':str(item.id),'intelligence_code':item.intelligence_id}
    raise ValueError('Unknown social listening action')
