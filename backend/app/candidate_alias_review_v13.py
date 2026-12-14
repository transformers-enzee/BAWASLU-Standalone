"""Evidence-grounded alias proposals from existing assessment responses.
No provider calls, automatic registration, publication, or database writes.
"""
from collections.abc import Mapping
from .candidate_identity_v13 import literal_name, normalize_name, valid_alias

# Require an explicit naming relationship in the source. Co-occurrence,
# model speculation, titles and ballot numbers are not alias evidence.
CUES=('alias','dikenal sebagai','dikenal dengan nama','dijuluki','biasa dipanggil',
      'nama panggilannya','also known as','known as','nicknamed')

def clean_alias_proposals(raw,text):
    if not isinstance(raw,list):return []
    out=[]
    for entry in raw[:10]:
        if not isinstance(entry,Mapping):continue
        name=entry.get('canonical_name');alias=entry.get('alias');quote=entry.get('quote')
        if not all(isinstance(x,str) for x in (name,alias,quote)):continue
        if len(name)>255 or not 3<=len(alias)<=120 or not 8<=len(quote)<=1000 or quote not in text:continue
        if not valid_alias(name) or not valid_alias(alias):continue
        n=literal_name(name);k=literal_name(alias);q=' '+literal_name(quote)+' '
        if not n or not k or n==k:continue
        if not any(' '+n+' '+cue+' '+k+' ' in q for cue in CUES):continue
        item={'canonical_name':name,'alias':alias,'quote':quote}
        if item not in out:out.append(item)
    return out

def review_alias_proposals(primary,verifier,*,scope,resolver,source_id,source_digest,error=False):
    if error or not scope or scope.get('kind')!='WATCHLIST':return []
    canonical=literal_name(scope.get('name'))
    target=[(cid,row) for cid,row in resolver.rows.items() if literal_name(row.get('name'))==canonical]
    if len(target)!=1:return []
    cid,row=target[0]
    existing={literal_name(x) for x in [row['name'],*row.get('aliases',[])]}
    proposals={}
    for assessor,items in [('PRIMARY',primary),('VERIFIER',verifier or [])]:
        for item in items:
            alias=item['alias'];key=literal_name(alias)
            if literal_name(item['canonical_name'])!=canonical or key in existing:continue
            # Even an explicit source claim cannot override another registry identity.
            if resolver.aliases.get(normalize_name(alias),set())-{cid}:continue
            proposal=proposals.setdefault(key,{'candidate_id':cid,'alias':alias,
                'source_id':source_id,'source_digest':source_digest,'evidence':[],
                'status':'PENDING_OFFICER_REVIEW','automatic_registration':False,
                'publication_authorized':False})
            trace={'assessor':assessor,'quote':item['quote']}
            if trace not in proposal['evidence']:proposal['evidence'].append(trace)
    for item in proposals.values():
        item['assessor_agreement']=len({x['assessor'] for x in item['evidence']})==2
    return list(proposals.values())
