"""Read-only coarse geographic signals from authorized, already-saved Candidate Listening evidence.

Every inferred location is source-reported context, not proof of a person's
physical presence. No live location, raw coordinates, crawler, LLM, or writes.
"""
import ipaddress
import re
from datetime import date, timedelta
from types import SimpleNamespace
from urllib.parse import urlsplit

from sqlalchemy import and_, func, or_

from .access import allowed
from .geography import INDONESIAN_PROVINCE_ALIASES, province_name_for
from .models import SocialListeningResult, SourceAccount
from .watchlist_auto import identity
from .watchlist_coverage_v13 import scope_key
from .watchlist_independent import names_for, scoped_source
from .watchlist_independent_contract import alias_matches, relation, source_key
from .candidate_public_appearances import _public_url

# Never present very recent evidence as a location report.
MIN_AGE_DAYS = 2
LOOKBACK_DAYS = 365
MAX_POSTS_PER_CANDIDATE = 350

# Explicit geography names only. Avoid inferring presence from a language, URL,
# the author's profile, registered jurisdiction, or electoral geography.
_PROVINCE_ALIASES = []
for _code, _names in INDONESIAN_PROVINCE_ALIASES.items():
    for _name in _names:
        _PROVINCE_ALIASES.append((_name, province_name_for(_code)))
_PROVINCE_ALIASES.sort(key=lambda item: len(item[0]), reverse=True)
_CITY_TO_PROVINCE = {
    'Bandung': 'Jawa Barat', 'Surabaya': 'Jawa Timur', 'Denpasar': 'Bali',
    'Semarang': 'Jawa Tengah', 'Medan': 'Sumatera Utara',
    'Makassar': 'Sulawesi Selatan', 'Jayapura': 'Papua',
}
_FOREIGN = {
    'Kuala Lumpur': ('Malaysia', 'Kuala Lumpur'),
    'Malaysia': ('Malaysia', ''),
    'Singapura': ('Singapore', ''), 'Singapore': ('Singapore', ''),
    'Bangkok': ('Thailand', 'Bangkok'), 'Thailand': ('Thailand', ''),
    'Australia': ('Australia', ''), 'Jepang': ('Japan', ''), 'Japan': ('Japan', ''),
    'Timor Leste': ('Timor-Leste', ''), 'Timor-Leste': ('Timor-Leste', ''),
}
_LOCATIONS = [
    (name, 'Indonesia', province, '') for name, province in _PROVINCE_ALIASES
] + [
    (name, 'Indonesia', province, '') for name, province in _CITY_TO_PROVINCE.items()
] + [
    (name, country, '', city) for name, (country, city) in _FOREIGN.items()
]
_LOCATIONS.sort(key=lambda item: len(item[0]), reverse=True)
_PATTERN = [(re.compile(r'(?<!\w)'+re.escape(name)+r'(?!\w)', re.I),country,province,city)
            for name,country,province,city in _LOCATIONS]
_SPLIT = re.compile(r'(?<=[.!?])\s+|\n+')
_ACTIVITY = re.compile(
    r'\b(?:menghadiri|hadir\s+di|berkunjung|kunjungan\s+kerja|meninjau|'
    r'mengunjungi|menyambangi|mendatangi|berpidato|bertemu\s+dengan|'
    r'bertolak\s+ke|attended|visited|visiting|appeared\s+at|spoke\s+at)\b', re.I)
_FIRST_PERSON = re.compile(r'\b(?:saya|kami|aku|i\s+attended|we\s+visited)\b', re.I)
_UNCERTAIN = re.compile(
    r'\b(?:tidak\s+hadir|batal|belum\s+hadir|tidak\s+jadi|akan\s+(?:hadir|berkunjung|menghadiri)|'
    r'rencana\s+(?:kunjungan|kehadiran)|dijadwalkan|kabarnya|dikabarkan|rumor|'
    r'will\s+visit|scheduled\s+to|did\s+not\s+attend)\b', re.I)


def _locations(text):
    matched = []
    covered = []
    for pattern,country,province,city in _PATTERN:
        for found in pattern.finditer(text):
            if any(found.start()<end and found.end()>start for start,end in covered):
                continue
            covered.append((found.start(),found.end()))
            key = (country,province,city)
            if key not in matched:
                matched.append(key)
    return matched


def _source_url(value):
    try:
        return _public_url(value)
    except (ValueError,TypeError,AttributeError):
        return None


def _post_date(value, today):
    try:
        day = date.fromisoformat(str(value or '')[:10])
    except (ValueError,TypeError):
        return None
    if not today-timedelta(days=LOOKBACK_DAYS)<=day<=today-timedelta(days=MIN_AGE_DAYS):
        return None
    return day


def classify_saved_post(text, names, role, published_at, url, today=None):
    """Return a source-backed *report* or a topic mention; never assert presence.

    Publication date is explicitly labeled as such and is NOT event date.
    """
    today=today or date.today()
    published=_post_date(published_at,today)
    link=_source_url(url)
    if not published or not link or not isinstance(text,str) or not text.strip():
        return None
    text=text[:5000]
    if role not in ('OWN_POST','THIRD_PARTY_MENTION'):
        return None
    if role=='THIRD_PARTY_MENTION' and not alias_matches(text,names):
        return None
    topic=None
    for fragment in _SPLIT.split(text):
        if not fragment.strip():
            continue
        locations=_locations(fragment)
        if len(locations)!=1:  # multiple jurisdictions in a sentence are ambiguous
            continue
        country,province,city=locations[0]
        place=province if country=='Indonesia' else ', '.join(filter(None,(city,country)))
        report={
            'location':place,'country':country,'province':province,'city':city,
            'source_url':link,'source_title':'Saved Candidate Listening post',
            'evidence_excerpt':' '.join(fragment.split())[:260],
            'source_published_at':published.isoformat(),
            'event_date':None,'historical_only':True,
            'verification':'SOURCE_REPORTED_NOT_VERIFIED',
            'source_relation':role,'paid_provider_called':False,
        }
        if topic is None:
            topic={**report,'kind':'GEOGRAPHIC_MENTION',
                   'status':'CONTEXT_ONLY',
                   'basis':'Geographic place mentioned in a saved candidate-related post; not candidate presence'}
        # A dated retrospective post plus explicit candidate activity in the
        # same sentence can be reported, but is never officer-verified.
        actor=(bool(alias_matches(fragment,names)) or
               role=='OWN_POST' and bool(_FIRST_PERSON.search(fragment)))
        if actor and _ACTIVITY.search(fragment) and not _UNCERTAIN.search(fragment):
            return {**report,'kind':'REPORTED_PUBLIC_ACTIVITY',
                    'status':'REPORTED',
                    'basis':'Source sentence reports candidate-linked public activity; attendance not independently verified'}
    return topic


def discover_candidate_geography(db, profile, candidate, today=None):
    """Source-scoped, bounded read from existing saved posts. No provider calls."""
    names=names_for(candidate)
    if not names:
        return None
    accounts={}
    for account in db.query(SourceAccount).filter_by(watchlist_id=candidate.id).all():
        if allowed(profile,account) and scope_key(account)==scope_key(candidate):
            account_identity=identity(account)
            if all(account_identity):
                accounts[account_identity]=account
    conditions=[]
    for value in names:
        from .candidate_identity_v13 import normalize_name
        normalized=normalize_name(value).split()
        if not normalized:
            continue
        token=max(normalized,key=len)
        escaped=token.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        conditions.append(SocialListeningResult.text_content.ilike('%'+escaped+'%',escape='\\'))
    for platform_key,account_handle in accounts:
        platforms=['x','twitter','twitter-ai-search'] if platform_key=='x' else [platform_key]
        conditions.append(and_(
            func.lower(SocialListeningResult.platform).in_(platforms),
            func.lower(func.trim(SocialListeningResult.observed_handle)).in_([account_handle,'@'+account_handle])))
    if not conditions:
        return None
    today=today or date.today()
    cutoff=(today-timedelta(days=LOOKBACK_DAYS)).isoformat()
    latest=(today-timedelta(days=MIN_AGE_DAYS)).isoformat()
    columns=('id','run_id','platform','content_type','observed_handle','text_content',
             'canonical_url','provider_result_id','provider','published_at')
    query=(db.query(*(getattr(SocialListeningResult,x) for x in columns))
           .filter(or_(*conditions),
                   SocialListeningResult.published_at>=cutoff,
                   SocialListeningResult.published_at<latest+'T24',
                   SocialListeningResult.canonical_url.like('https://%'))
           .order_by(SocialListeningResult.published_at.desc(),SocialListeningResult.id.desc())
           .limit(MAX_POSTS_PER_CANDIDATE))
    scope_cache={}
    seen=set()
    latest_context=None
    for values in query.all():
        row=SimpleNamespace(**dict(zip(columns,values)))
        role=relation(row,accounts,names)
        if not role:
            continue
        if row.run_id not in scope_cache:
            scope_cache[row.run_id]=scoped_source(db,profile,candidate,row)
        if not scope_cache[row.run_id]:
            continue
        key=(source_key(row),role)
        if key in seen:
            continue
        seen.add(key)
        found=classify_saved_post(row.text_content,names,role,row.published_at,row.canonical_url,today)
        if not found:
            continue
        found['source_result_id']=str(row.id)
        if found['kind']=='REPORTED_PUBLIC_ACTIVITY':
            return found  # Latest report of public activity wins.
        if latest_context is None:
            latest_context=found
    return latest_context


def discover_candidate_geography_batch(db, profile, candidates, verified):
    """Explicitly separate report proposals from officer-verified records."""
    results={}
    for candidate in candidates:
        key=str(candidate.id)
        results[key]=None if verified.get(key) else discover_candidate_geography(db,profile,candidate)
    return results
