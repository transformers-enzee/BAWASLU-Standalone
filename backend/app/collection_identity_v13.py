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

def unchanged_permalink(keys,row,snapshot):
    """An alternate provider ID can identify the same unchanged public post.

    Require one shared exact permalink, complete matching source snapshot,
    and no competing row. Do not grant scope or change stored source data.
    """
    if not snapshot or not set(k for k in keys if k[0]=='url').intersection(row_keys(row)):
        return False
    def observed(value):
        return str(value or '').strip().lstrip('@').casefold()
    incoming=(snapshot.get('text_content'),observed(snapshot.get('observed_handle')),snapshot.get('published_at'))
    stored=(getattr(row,'text_content',None),observed(getattr(row,'observed_handle',None)),getattr(row,'published_at',None))
    return all(isinstance(v,str) and v.strip() for v in incoming) and incoming==stored

def snapshot_values(snapshot):
    """Compare source content, observed author and reported publication time.

    Missing metadata is not evidence of a changed value. Full matching
    snapshots, however, are required to distinguish multiple saved versions.
    """
    def value(name):
        raw=snapshot.get(name) if isinstance(snapshot,dict) else getattr(snapshot,name,None)
        if not isinstance(raw,str):return ''
        if name=='observed_handle':return raw.strip().lstrip('@').casefold()
        return raw if name=='text_content' else raw.strip()
    return tuple(value(k) for k in ('text_content','observed_handle','published_at'))


def snapshot_conflict(row,snapshot):
    if snapshot is None:return False
    return any(a.strip() and b.strip() and a!=b
               for a,b in zip(snapshot_values(row),snapshot_values(snapshot)))


def pick(index,keys,snapshot=None):
    """Reuse an unchanged capture, never silently discard known new content."""
    matches=matches_for(index,keys)
    if len(matches)==1:
        row=next(iter(matches.values()))
        if snapshot_conflict(row,snapshot):return None
        if not contradictory_keys(keys,row_keys(row)) or unchanged_permalink(keys,row,snapshot):return row
    elif matches and snapshot is not None:
        # Distinguish versions of one defensible identity only. A chain of
        # incompatible IDs/URLs is still unresolved even with matching text.
        common=set(keys).intersection(*(set(row_keys(row)) for row in matches.values()))
        if not common or any(contradictory_keys(keys,row_keys(row)) for row in matches.values()):return None
        values=snapshot_values(snapshot)
        if not all(v.strip() for v in values):return None
        same=[row for row in matches.values() if snapshot_values(row)==values]
        if len(same)==1:return same[0]
    return None

def ambiguous(index,keys,snapshot=None):
    matches=matches_for(index,keys)
    return bool(matches) and pick(index,keys,snapshot) is None


def explicit_scope(metadata):
    """Only explicit original collection provenance is eligible for reuse."""
    if not isinstance(metadata,dict):return None
    if any(not isinstance(metadata.get(k),str) for k in ('province','regency_city')):return None
    from .candidate_identity_v13 import normalize_name
    p,r=(normalize_name(metadata[k]) for k in ('province','regency_city'))
    return None if r and not p else (p,r)


def scoped_rows(db,rows,current_run_id,scope,cache=None):
    """Filter identity candidates before choosing a match, not after.

    Another capture's original scope is not interchangeable with the new
    collection scope. Keep old records intact; preserve a fresh scoped capture
    if no compatible identity exists. Same-run replay remains idempotent.
    """
    import json
    from .models import SocialListeningRun
    cache={} if cache is None else cache
    compatible=[]
    for row in rows:
        if row.run_id==current_run_id:
            compatible.append(row);continue
        if scope is None:continue
        if row.run_id not in cache:
            original=db.get(SocialListeningRun,row.run_id)
            try:cache[row.run_id]=explicit_scope(json.loads(original.query_json or '{}')) if original else None
            except (ValueError,TypeError):cache[row.run_id]=None
        if cache[row.run_id]==scope:compatible.append(row)
    return compatible
