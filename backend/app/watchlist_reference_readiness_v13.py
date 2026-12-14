"""Read-only official-reference review readiness, not independent authentication.

Administrator-reviewed reference manifests must originate from an authorized
review process. No network lookup, writes, collection approval or inferred
personal authorship. Exact saved account identity changes invalidate matches.
"""
import hashlib
import json
import os
from datetime import date
from urllib.parse import urlsplit
from .access import allowed
from .models import SourceAccount
from .watchlist_independent import authorized_candidate
from .watchlist_coverage_v13 import scope_key
from .watchlist_auto import identity
from .candidate_references_v13 import load_participations,participations_for
from .assessment_lifecycle_v13 import canonical_json

ACCOUNT_REFERENCES='BAWASLU_DEV1_REVIEWED_ACCOUNT_REFERENCES'

def fingerprint(w,a):
    platform,handle=identity(a)
    return hashlib.sha256(canonical_json({'watchlist_id':str(w.id),'candidate_name':w.name,
        'account_id':str(a.id),'platform':platform,'handle':handle,'url':a.url,
        'candidate_scope':scope_key(w),'account_scope':scope_key(a)}).encode()).hexdigest()

def official_document_url(value):
    if not isinstance(value,str):return False
    try:
        u=urlsplit(value);host=u.hostname or ''
        return (u.scheme=='https' and not u.username and not u.password and bool(u.path.strip('/'))
                and not u.fragment and any(host==x or host.endswith('.'+x) for x in ('kpu.go.id','bawaslu.go.id')))
    except ValueError:return False

def account_references(raw):
    if not raw:return {}
    records=json.loads(raw)
    if not isinstance(records,list):raise ValueError('Account reference manifest must be a list')
    out={}
    for row in records:
        keys={'account_id','account_fingerprint','reference_url','reference_id','reviewed_on','reviewed'}
        if not isinstance(row,dict) or set(row)!=keys or row['reviewed'] is not True:
            raise ValueError('Explicit reviewed account reference required')
        aid=row['account_id'];digest=row['account_fingerprint']
        if not isinstance(aid,str) or not aid.isascii() or not aid.isdigit() or not 1<=int(aid)<=2147483647 or str(int(aid))!=aid or aid in out:
            raise ValueError('Distinct canonical account ID required')
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Exact account fingerprint required')
        if not official_document_url(row['reference_url']) or not isinstance(row['reference_id'],str) or not row['reference_id'].strip():
            raise ValueError('Official account reference document required')
        if not isinstance(row['reviewed_on'],str) or date.fromisoformat(row['reviewed_on']).isoformat()!=row['reviewed_on'] or date.fromisoformat(row['reviewed_on'])>date.today():
            raise ValueError('Valid review date required')
        out[aid]=row
    return out

def reference_readiness(db,actor,watchlist_id):
    w=authorized_candidate(db,actor,watchlist_id)
    try:
        accounts=account_references(os.getenv(ACCOUNT_REFERENCES));account_config='VALID' if accounts else 'NO_REVIEWED_REFERENCES'
    except (ValueError,TypeError,KeyError):accounts={};account_config='INVALID_CONFIGURATION'
    try:
        official=load_participations(os.getenv('BAWASLU_REVIEWED_CANDIDATE_REFERENCES'))
        election_config='VALID' if official else 'NO_REVIEWED_REFERENCES'
    except (ValueError,TypeError,KeyError):official={};election_config='INVALID_CONFIGURATION'
    results=[]
    for a in db.query(SourceAccount).filter_by(watchlist_id=w.id).order_by(SourceAccount.id).all():
        if not allowed(actor,a) or scope_key(a)!=scope_key(w):continue
        platform,handle=identity(a);key=fingerprint(w,a);review=accounts.get(str(a.id))
        if not handle:state='INVALID_REGISTERED_PROFILE'
        elif account_config=='INVALID_CONFIGURATION':state='REFERENCE_CONFIGURATION_INVALID'
        elif review and review['account_fingerprint']==key:state='MATCHING_REVIEWED_REFERENCE'
        elif review:state='REFERENCE_INPUT_CHANGED'
        else:state='OFFICIAL_REFERENCE_REQUIRED'
        results.append({'account_id':str(a.id),'platform':platform,'handle':handle,
            'account_fingerprint':key,'state':state,
            'reviewed_reference':{k:review[k] for k in ('reference_url','reference_id','reviewed_on')} if state=='MATCHING_REVIEWED_REFERENCE' else None,
            'official_ownership_independently_verified':False,'personal_authorship_verified':False})
    participations=participations_for(official,'candidate:'+str(w.id),w.name)
    return {'contract':'BAWASLU_DEV1_REFERENCE_READINESS_V1','watchlist_id':str(w.id),
        'account_reference_configuration':account_config,'election_reference_configuration':election_config,
        'accounts':results,'reviewed_participations':participations,
        'election_state':'MATCHING_REVIEWED_REFERENCES' if participations else 'OFFICIAL_REFERENCE_REQUIRED',
        'independent_verification_performed':False,'paid_provider_called':False,'spending_authorized':False,
        'automatic_dispatch':False,'publication_authorized':False}
