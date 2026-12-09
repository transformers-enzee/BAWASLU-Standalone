"""Read-only, administrator-reviewed official candidate reference contract.

No network access, database mutation, automatic identity creation or legal finding.
An operator must independently verify the official document and exact contest.
A URL or model-generated election context is not itself verification.
"""
import json
import os
from urllib.parse import urlparse
from .candidate_identity_v13 import normalize_name

CONTEST_KEYS=('election_year','election_type','position','constituency')

def load_participations(raw):
    if not raw:return {}
    try:rows=json.loads(raw)
    except (TypeError,ValueError):raise ValueError('Invalid official candidate reference JSON') from None
    if not isinstance(rows,list):raise ValueError('Official candidate references must be a list')
    output={};candidate_contests={};contest_numbers={}
    for row in rows:
        if not isinstance(row,dict) or row.get('verified') is not True:
            raise ValueError('Only explicitly reviewed official reference rows are permitted')
        cid=row.get('candidate_id');name=row.get('canonical_name')
        if not isinstance(cid,str) or not cid.startswith('candidate:') or not cid[10:].isascii() or not cid[10:].isdigit() or int(cid[10:])<1:
            raise ValueError('Invalid canonical candidate ID')
        if not isinstance(name,str) or not normalize_name(name):
            raise ValueError('Canonical name required')
        year=row.get('election_year');number=row.get('ballot_number')
        if type(year) is not int or not 1900<=year<=2100 or type(number) is not int or not 1<=number<=999:
            raise ValueError('Invalid election year or ballot number')
        for key in CONTEST_KEYS[1:]:
            if not isinstance(row.get(key),str) or not row[key].strip():raise ValueError('Exact contest context required')
        source=row.get('source_url')
        if not isinstance(source,str) or not source:raise ValueError('Official document source required')
        try:url=urlparse(source);host=(url.hostname or '').lower()
        except ValueError:raise ValueError('Invalid official document URL') from None
        if url.scheme!='https' or url.username or url.password or not url.path.strip('/') or not any(host==x or host.endswith('.'+x) for x in ('kpu.go.id','bawaslu.go.id')):
            raise ValueError('Official KPU or BAWASLU document URL required')
        if not isinstance(row.get('reference_id'),str) or not row['reference_id'].strip():
            raise ValueError('Official document reference ID required')
        record={key:row[key] for key in (*CONTEST_KEYS,'ballot_number','source_url','reference_id','verified')}
        contest=(year,*(normalize_name(row[k]) for k in CONTEST_KEYS[1:]))
        identity=(normalize_name(name),number)
        if candidate_contests.setdefault((cid,contest),identity)!=identity:
            raise ValueError('Conflicting candidate participation references for one contest')
        if contest_numbers.setdefault((contest,number),cid)!=cid:
            raise ValueError('Conflicting candidate IDs for the same position and ballot number')
        entry={'canonical_name':normalize_name(name),'participation':record}
        existing=output.setdefault(cid,[])
        if entry not in existing:existing.append(entry)
    return output

def configured_participations():
    try:return load_participations(os.getenv('BAWASLU_REVIEWED_CANDIDATE_REFERENCES'))
    except ValueError:return {}

def participations_for(index,candidate_id,name):
    """Only an authorized existing registry row may receive reference metadata."""
    return [x['participation'] for x in index.get(str(candidate_id),[])
            if x['canonical_name']==normalize_name(name)]
