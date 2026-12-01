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

def index_rows(rows):
    index={}
    for row in sorted(rows,key=lambda r:r.id):
        for key in row_keys(row):
            index.setdefault(key,row)
    return index

def pick(index,keys):
    """Conflicting exact identities are not safe to merge automatically."""
    matches={index[k].id:index[k] for k in keys if k in index}
    if len(matches)==1:return next(iter(matches.values()))
    return None
