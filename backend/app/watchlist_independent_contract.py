"""Independent watchlist scope, alias and read-dedup contracts; no network."""
import hashlib
import json
from .candidate_identity_v13 import normalize_name, valid_alias, _source_spans, platform, handle

CONTRACT='BAWASLU_INDEPENDENT_WATCHLIST_V1'

def approved_names(name,aliases):
    out={}
    for value in [name,*aliases]:
        if valid_alias(value):
            out.setdefault(normalize_name(value),value.strip())
    return list(out.values())

def name_match(text,names):
    return any(next(_source_spans(str(text or ''),normalize_name(name)),None) is not None
               for name in names if valid_alias(name))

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
