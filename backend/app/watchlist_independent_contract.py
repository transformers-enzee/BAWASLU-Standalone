"""Independent watchlist scope, alias and read-dedup contracts; no network."""
import hashlib
import json
import re
import unicodedata
from .candidate_identity_v13 import normalize_name, literal_name, valid_alias, platform, handle

CONTRACT='BAWASLU_INDEPENDENT_WATCHLIST_V1'

def approved_names(name,aliases):
    out={}
    for value in [name,*aliases]:
        if valid_alias(value):
            out.setdefault(literal_name(value),value.strip())
    return list(out.values())

def alias_matches(text,names):
    """Read-time discovery trace; source offsets and approved phrases, not identity proof."""
    if not isinstance(text,str):return []
    tokens=[]
    for match in re.finditer(r'[^\W_]+',text):
        for token in literal_name(match.group()).split():
            tokens.append((token,match.start(),match.end()))
    words=[t[0] for t in tokens]
    out=[]
    for name in names:
        if not valid_alias(name):continue
        literal=literal_name(name).split()
        normalized=normalize_name(name).split()
        for method,pattern in [('EXACT_REGISTERED_ALIAS',literal),('NORMALIZED_ALIAS',normalized)]:
            if method=='NORMALIZED_ALIAS' and literal==normalized:continue
            for j in range(len(words)-len(pattern)+1):
                if words[j:j+len(pattern)]!=pattern:continue
                start,end=tokens[j][1],tokens[j+len(pattern)-1][2]
                # Do not double-report the normalized suffix of a literal phrase.
                if method=='NORMALIZED_ALIAS' and any(
                    x['registered_alias']==name and x['match_method']=='EXACT_REGISTERED_ALIAS'
                    and x['start']<=start and x['end']>=end for x in out):continue
                out.append({'registered_alias':name,'observed_reference':text[start:end],
                            'match_method':method,'start':start,'end':end})
                # At most one source example per alias and method is enough for discovery.
                break
    return out

def name_match(text,names):
    # Keep inexpensive whole-token retrieval and defer source-span tracing to
    # the displayed page. Normalized discovery remains deliberately broad.
    normalized=' '+literal_name(str(text or ''))+' '
    return any(' '+normalize_name(name)+' ' in normalized for name in names if valid_alias(name))

def relation(row,accounts,names):
    kind=str(getattr(row,'content_type','') or '').casefold()
    observed=handle(getattr(row,'observed_handle',''))
    p=platform(getattr(row,'platform',''))
    if observed and not any(k in kind for k in ('comment','reply')) and (p,observed) in accounts:
        return 'OWN_POST'
    if name_match(getattr(row,'text_content',''),names):
        return 'THIRD_PARTY_MENTION'
    return None

def source_key(row):
    """Read-only dedup; preserve stored records, never merge solely on text."""
    p=platform(getattr(row,'platform',''))
    kind=str(getattr(row,'content_type','') or '').casefold()
    rid=str(getattr(row,'provider_result_id','') or '').strip()
    url=str(getattr(row,'canonical_url','') or '').strip()
    # Comments may share a parent permalink: use only their actual provider ID.
    if any(k in kind for k in ('comment','reply')):
        return (p,'comment',str(getattr(row,'provider','')),rid) if rid else ('row',str(row.id))
    if url:return (p,'url',url)
    if rid:return (p,'id',str(getattr(row,'provider','')),rid)
    return ('row',str(row.id))

def preview_key(candidate_id,filters):
    data=json.dumps({'candidate_id':str(candidate_id),'filters':filters},sort_keys=True,ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()

def collection_association(candidate_id,source_ids):
    return {'contract':CONTRACT,'watchlist_id':str(candidate_id),
            'source_ids':list(dict.fromkeys(str(x) for x in source_ids)),
            'publication_authorized':False,'assessment_reuse':'AUTHORIZED_SAVED_PROJECTIONS_ONLY'}


def capture_snapshot(row):
    """Compact comparison only: missing metadata is not evidence of identity."""
    return {'text_digest':hashlib.sha256(str(row.text_content or '').encode()).hexdigest(),
            'handle':handle(getattr(row,'observed_handle','')),
            'published_at':str(getattr(row,'published_at','') or '').strip(),
            'provider':str(getattr(row,'provider','') or '').upper(),
            'provider_id':str(getattr(row,'provider_result_id','') or '').strip()}

def capture_conflicts(a,b):
    reasons=set()
    if a['text_digest']!=b['text_digest']:reasons.add('CONTENT_VARIANT')
    if a['handle'] and b['handle'] and a['handle']!=b['handle']:reasons.add('AUTHOR_CONFLICT')
    if a['published_at'] and b['published_at'] and a['published_at']!=b['published_at']:reasons.add('PUBLICATION_DATE_VARIANT')
    if a['provider']==b['provider'] and a['provider_id'] and b['provider_id'] and a['provider_id']!=b['provider_id']:
        reasons.add('PROVIDER_ID_CONFLICT')
    return reasons
