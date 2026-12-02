"""Conservative shared collection identity, without historical merges.

Exact public post URLs can bridge SocialCrawl endpoints. Provider IDs are
qualified by endpoint/provider, platform and record kind. A comment's URL
can be its parent post, so never use that URL as a comment identity.
No content-only or fuzzy matches; no row overwrite or authorization grant.
"""
def platform_key(value):
    p=str(value or '').strip().casefold()
    return {'online_news':'news','twitter-ai-search':'twitter','x':'twitter'}.get(p,p)

def record_kind(value):
    value=str(value or '').strip().casefold()
    return 'comment' if 'comment' in value or 'reply' in value else 'post'

def source_keys(provider,platform,kind,rid,url):
    p=platform_key(platform);k=record_kind(kind)
    rid=str(rid or '').strip();url=str(url or '').strip()
    if not p:return []
    keys=[]
    if rid:keys.append(('id',str(provider or '').upper(),p,k,rid))
    if k=='post' and url.startswith(('http://','https://')):
        keys.append(('url',p,url))
    return keys

def row_keys(row):
    return source_keys(row.provider,row.platform,row.content_type,row.provider_result_id,row.canonical_url)

def remember(index,keys,row):
    """Retain every candidate for a key instead of silently choosing the first."""
    for key in keys:
        index.setdefault(key,{})[row.id]=row

def index_rows(rows):
    index={}
    for row in rows:
        remember(index,row_keys(row),row)
    return index

def matches_for(index,keys):
    matches={}
    for key in keys:
        matches.update(index.get(key,{}))
    return matches

def contradictory_keys(left,right):
    """Same-provider IDs or explicit post URLs must not contradict each other."""
    a={k[:-1]:k[-1] for k in left};b={k[:-1]:k[-1] for k in right}
    return any(a[k]!=b[k] for k in a.keys() & b.keys())

def pick(index,keys):
    """Conflicting exact identities are not safe to merge automatically."""
    matches=matches_for(index,keys)
    if len(matches)==1:
        row=next(iter(matches.values()))
        if not contradictory_keys(keys,row_keys(row)):return row
    return None

def ambiguous(index,keys):
    matches=matches_for(index,keys)
    return len(matches)>1 or (len(matches)==1 and contradictory_keys(keys,row_keys(next(iter(matches.values())))))
