"""Officer-approved alias matching to already persisted Watchlist Candidate IDs.

No model requests; names alone are not identity verification.
"""
import json
import re
from .models import WatchlistItem
from .access import allowed
from .candidate_identity_v13 import normalize_name, literal_name, valid_alias, CandidateResolver, platform, handle

BLOCKED_ALIASES={'pemilu','pilkada','caleg','calon','presiden','bawaslu','kpu','warga'}
MAX_ALIASES=30

def normalized(value):
    return normalize_name(value)

def validate_aliases(value,canonical=''):
    if not isinstance(value,list) or len(value)>MAX_ALIASES:
        raise ValueError('Candidate aliases must be a list of at most 30 names')
    result=[]
    names=set()
    for item in value:
        if not isinstance(item,str):
            raise ValueError('Every candidate alias must be text')
        name=' '.join(item.split())
        key=normalized(name)
        if len(name)<3 or len(name)>120 or key in BLOCKED_ALIASES or not valid_alias(name):
            raise ValueError('A candidate alias is too short, generic or invalid')
        # Keep explicitly approved honorific variants distinct within one candidate;
        # collision checks between different candidates still use normalized identity keys.
        literal=literal_name(name)
        if literal in names or literal==literal_name(canonical):continue
        names.add(literal)
        result.append(name)
    return result

def aliases_for(row):
    try:
        parsed=json.loads(row.candidate_aliases_json or '[]')
    except (TypeError,ValueError):
        return []
    return parsed if isinstance(parsed,list) else []

def lock_candidate_alias_writes(db):
    if db.bind.dialect.name=='postgresql':
        from sqlalchemy import text
        db.execute(text('SELECT pg_advisory_xact_lock(8700876)'))

def ensure_aliases_available(db, candidate_id, canonical_name, aliases):
    """Fail closed on collisions, including existing canonical registry names."""
    from .processing_hints import normalize_candidate_signals
    # Serialize PostgreSQL identity checks through the existing write transaction.
    lock_candidate_alias_writes(db)
    # Known aliases and abbreviated names must resolve to a single existing
    # canonical identity before any new candidate is persisted.
    def identity_keys(names):
        keys={normalized(n) for n in names if normalized(n)}
        for name in names:
            canonical=normalize_candidate_signals([normalized(name)])
            if canonical: keys.add(normalized(canonical[0]))
        return keys
    requested=identity_keys([canonical_name,*aliases])
    for row in db.query(WatchlistItem).all():
        if row.id==candidate_id or row.type.casefold()!='candidate':
            continue
        existing=identity_keys([row.name,*aliases_for(row)])
        if requested & existing:
            raise ValueError('Candidate name or alias conflicts with another tracked candidate')

def candidate_index(db,p):
    """Index only authorized Watchlist candidate records, no leaked identities."""
    index={}
    for item in db.query(WatchlistItem).filter(WatchlistItem.type=='Candidate').all():
        if item.status=='Inactive' or not allowed(p,item):
            continue
        from .processing_hints import CANDIDATE_ALIASES,normalize_candidate_signals
        names=[item.name,*aliases_for(item)]
        canonical=normalize_candidate_signals([item.name])
        if canonical and canonical[0] in CANDIDATE_ALIASES:
            names.extend(CANDIDATE_ALIASES[canonical[0]])
        for n in names:
            key=normalized(n)
            if key:
                index.setdefault(key,set()).add((item.id,item.name,item.status))
    return index

def resolve_signals(signals,index):
    from .processing_hints import normalize_candidate_signals
    resolved=[]
    seen=set()
    for raw in signals if isinstance(signals,list) else []:
        name=raw if isinstance(raw,str) else (
            raw.get('name') or raw.get('value') or '' if isinstance(raw,dict) else '')
        name=' '.join(str(name).split())
        key=normalized(name)
        if not key or key in seen:continue
        seen.add(key)
        found=index.get(key,set())
        # Known aliases are hints, not automatic identity confirmation.
        if not found:
            canonical=normalize_candidate_signals([name])
            if canonical:
                found=index.get(normalized(canonical[0]),set())
        if len(found)==1:
            record_id,canonical_name,status=next(iter(found))
            resolved.append({'source_name':name,'canonical_name':canonical_name,
                'canonical_candidate_id':'candidate:'+str(record_id),
                'identity_status':'TRACKED_CANDIDATE_MATCH_REQUIRES_VERIFICATION',
                'watchlist_status':status})
        elif len(found)>1:
            resolved.append({'source_name':name,'canonical_candidate_id':None,
                'identity_status':'AMBIGUOUS_CANDIDATE_ALIAS'})
        else:
            resolved.append({'source_name':name,'canonical_candidate_id':None,
                'identity_status':'UNMATCHED_CANDIDATE_NAME'})
    return resolved

def explicit_candidate_mentions(text,index):
    """Only exact full registered names from source text, no inferred identities."""
    import re
    body=str(text or '').casefold()
    found=[]
    for alias,identities in index.items():
        if len(alias)<5 or len(identities)!=1:
            continue
        if re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',body):
            found.append(alias)
    return sorted(set(found),key=lambda x:(-len(x),x))


def resolve_post_candidate_mentions(signals,text,index):
    """Same canonical IDs for Inbox and shared assessment views; no duplicates."""
    names=signals if isinstance(signals,list) else []
    matches=resolve_signals([*names,*explicit_candidate_mentions(text,index)],index)
    unique=[]
    keys=set()
    for match in matches:
        key=match.get('canonical_candidate_id') or (
            'unmatched:'+str(match.get('source_name') or '').casefold())
        if key in keys:continue
        keys.add(key)
        unique.append(match)
    return unique


def attach_candidate_ids(db,p,rows):
    idx=candidate_index(db,p)
    match_count=0
    unmatched_count=0
    ambiguous_count=0
    for row in rows:
        raw_signals=row.get('candidate_signals') or []
        explicit=explicit_candidate_mentions(row.get('text_content'),idx)
        matches=resolve_post_candidate_mentions(raw_signals,row.get('text_content'),idx)
        row['candidate_text_match_method']='SAVED_SIGNALS_AND_EXPLICIT_FULL_NAME'
        row['candidate_text_mentions_unverified']=explicit
        row['candidate_identity_matches']=matches
        row['canonical_candidate_ids']=[m['canonical_candidate_id'] for m in matches
            if m.get('canonical_candidate_id')]
        # An absent, generic, unknown or ambiguous identity is a valid
        # no-candidate classification, not a processing failure.
        row['candidate_classification']='MATCHED' if row['canonical_candidate_ids'] else 'NO_CANDIDATE'
        row['candidate_classification_requires_manual_qa']=False
        match_count+=sum(bool(x.get('canonical_candidate_id')) for x in matches)
        unmatched_count+=sum(x['identity_status']=='UNMATCHED_CANDIDATE_NAME' for x in matches)
        ambiguous_count+=sum(x['identity_status']=='AMBIGUOUS_CANDIDATE_ALIAS' for x in matches)
    return {'no_candidate_posts':sum(
                row['candidate_classification']=='NO_CANDIDATE' for row in rows),
            'candidate_absence_is_valid':True,
            'requires_candidate_manual_qa':False,
            'matched_mentions':match_count,'unmatched_mentions':unmatched_count,
            'ambiguous_mentions':ambiguous_count,
            'registry_candidates_in_scope':len({t[0] for v in idx.values() for t in v}),
            'identity_is_legally_verified':False,
            'paid_provider_called':False}


def resolver_for_pilot(db,campaign,item):
    """Snapshot authorized existing candidates in the campaign's exact scope."""
    from .access import profile, has
    from .models import User, SourceAccount, WatchlistAccountEvidence
    from .watchlist_auto import identity
    from .candidate_references_v13 import configured_participations, participations_for
    from .processing_hints import CANDIDATE_ALIASES, normalize_candidate_signals
    creator=str(campaign.created_by or '')
    user=db.get(User,int(creator)) if creator.isdigit() else None
    if not user:return CandidateResolver(),None
    actor=profile(db,user)
    if not has(actor,'view_intelligence') or not allowed(actor,campaign):
        return CandidateResolver(),None
    def geo(record):
        return (normalized(getattr(record,'province','')),normalized(getattr(record,'regency_city','')))
    rows=[];account_matches=[];official=configured_participations()
    for w in db.query(WatchlistItem).filter(WatchlistItem.type=='Candidate').all():
        if w.status=='Inactive' or geo(w)!=geo(campaign) or not allowed(actor,w):continue
        aliases=list(aliases_for(w))
        canonical=normalize_candidate_signals([normalized(w.name)])
        if canonical:aliases.extend(CANDIDATE_ALIASES.get(canonical[0],()))
        channels=[]
        for a in db.query(SourceAccount).filter(SourceAccount.watchlist_id==w.id).all():
            if not allowed(actor,a) or geo(a)!=geo(campaign):continue
            pkey,h=identity(a)
            if not h:continue
            channels.append({'account_id':str(a.id),'platform':pkey,'handle':h,'registered':True})
            if (pkey==platform(item.platform) and h==handle(item.observed_handle)
                and not any(k in str(item.content_type or '').casefold() for k in ('comment','reply'))
                and db.get(WatchlistAccountEvidence,{'account_id':a.id,'result_id':item.id})):
                account_matches.append({'account_id':str(a.id),'platform':a.platform,
                    'handle':h,'evidence_link_verified':True})
        cid='candidate:'+str(w.id)
        rows.append({'id':cid,'name':w.name,'aliases':aliases,'channels':channels,
                     'participations':participations_for(official,cid,w.name)})
    return CandidateResolver(rows),account_matches[0] if len(account_matches)==1 else None
