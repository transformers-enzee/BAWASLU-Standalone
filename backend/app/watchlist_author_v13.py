"""Provider account evidence attribution; never infer authorship from a name."""
def token(value):
    return str(value).strip().lstrip('@').casefold() if isinstance(value,(str,int)) and not isinstance(value,bool) else ''

def stable_id(value):
    return str(value).strip() if isinstance(value,(str,int)) and not isinstance(value,bool) else ''

def profile_identity(author,handle):
    if not isinstance(author,dict):return ''
    names={token(author.get(k)) for k in ('username','handle')}-{''}
    if names and names!={handle}:raise ValueError('Provider profile identity does not match the registered account handle')
    return stable_id(author.get('id')) if names=={handle} else ''

def author_observations(post,handle,profile_id=''):
    """Bounded field-level evidence; no raw handle, ID, payload or cursor."""
    if not isinstance(post,dict):return {}
    author=post.get('author') if isinstance(post.get('author'),dict) else {}
    ext=post.get('ext') if isinstance(post.get('ext'),dict) else {}
    result={}
    for field,value in (('AUTHOR_USERNAME',author.get('username')),('AUTHOR_HANDLE',author.get('handle')),
                        ('POST_USERNAME',post.get('username')),('POST_HANDLE',post.get('handle'))):
        observed=token(value)
        result[field]='MATCH' if observed==handle else 'DIFFERENT' if observed else 'ABSENT'
    for field,value in (('AUTHOR_ID',author.get('id')),('POST_EXT_AUTHOR_ID',ext.get('author_id'))):
        observed=stable_id(value)
        result[field]='ABSENT' if not observed else 'PROFILE_ID_UNAVAILABLE' if not profile_id else 'MATCH' if observed==profile_id else 'DIFFERENT'
    return result

def post_attribution(post,handle,profile_id='',profile_matched=False):
    if not isinstance(post,dict):return False,'MALFORMED_ITEM'
    author=post.get('author')
    if author is not None and not isinstance(author,dict):return False,'MALFORMED_AUTHOR'
    author=author or {}
    names={token(author.get(k)) for k in ('username','handle')}|{token(post.get(k)) for k in ('username','handle')}
    names.discard('')
    aid=stable_id(author.get('id'))
    ext=post.get('ext') if isinstance(post.get('ext'),dict) else {}
    alternate_id=stable_id(ext.get('author_id'))
    # The optional extension is diagnostic, not sufficient standalone identity
    # proof until the provider confirms its semantics for this endpoint.
    if names and names!={handle}:return False,'AUTHOR_HANDLE_CONFLICT'
    if aid and alternate_id and aid!=alternate_id:return False,'AUTHOR_ID_FIELDS_CONFLICT'
    if profile_id and any(x and x!=profile_id for x in (aid,alternate_id)):return False,'AUTHOR_ID_CONFLICT'
    if names=={handle}:return True,'EXACT_AUTHOR_HANDLE'
    if profile_id and aid==profile_id:return True,'EXACT_PROVIDER_AUTHOR_ID'
    # Preserve existing verified batch-profile fallback only when no explicit
    # competing author identity exists. Native continuation cannot use it.
    if profile_matched and not aid and not alternate_id:return True,'VERIFIED_BATCH_PROFILE'
    return False,'AUTHOR_IDENTITY_MISSING'
