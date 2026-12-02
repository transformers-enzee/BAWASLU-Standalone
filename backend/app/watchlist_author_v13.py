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

def post_attribution(post,handle,profile_id='',profile_matched=False):
    if not isinstance(post,dict):return False,'MALFORMED_ITEM'
    author=post.get('author')
    if author is not None and not isinstance(author,dict):return False,'MALFORMED_AUTHOR'
    author=author or {}
    names={token(author.get(k)) for k in ('username','handle')}|{token(post.get(k)) for k in ('username','handle')}
    names.discard('')
    aid=stable_id(author.get('id'))
    if names and names!={handle}:return False,'AUTHOR_HANDLE_CONFLICT'
    if profile_id and aid and profile_id!=aid:return False,'AUTHOR_ID_CONFLICT'
    if names=={handle}:return True,'EXACT_AUTHOR_HANDLE'
    if profile_id and aid==profile_id:return True,'EXACT_PROVIDER_AUTHOR_ID'
    # Preserve existing verified batch-profile fallback only when no explicit
    # competing author identity exists. Native continuation cannot use it.
    if profile_matched and not aid:return True,'VERIFIED_BATCH_PROFILE'
    return False,'AUTHOR_IDENTITY_MISSING'
