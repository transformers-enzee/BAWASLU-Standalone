"""Source-grounded geographic and activity proposals. No database or provider IO."""
import re
import unicodedata
from datetime import date
from .geography import PROVINCES, REGENCIES, INDONESIAN_PROVINCE_ALIASES, PROVINCE_BY_CODE
from .candidate_identity_v13 import normalize_name

CONTRACT='BAWASLU_INCIDENT_CONTEXT_V1'
LOCATION_ROLES={'INCIDENT','ACTIVITY','PUBLISHER','ORGANIZATION','MENTION_ONLY'}
ACTIVITY_TYPES={'CAMPAIGN_EVENT','COMMUNITY_ENGAGEMENT','PUBLIC_APPEARANCE',
                'PUBLIC_STATEMENT','OFFICIAL_DUTY','MEETING','OTHER'}
MONTHS={v:i for i,v in enumerate(('januari','februari','maret','april','mei','juni',
    'juli','agustus','september','oktober','november','desember'),1)}

def norm(value):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',str(value or '')).casefold()))

def contains(text,value):
    key=norm(value)
    return bool(key and re.search(r'(?<!\w)'+re.escape(key)+r'(?!\w)',norm(text)))

def exact(text,value):
    return isinstance(value,str) and bool(value.strip()) and value in text

def parse_date(value):
    if not isinstance(value,str):return None
    try:return date.fromisoformat(value.strip()).isoformat() if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value.strip()) else None
    except ValueError:return None

def source_date(value,quote):
    """An explicit date only. No publication-date fallback, relative dates or guesses."""
    if not exact(quote,value):return None
    parsed=parse_date(value)
    if parsed:return parsed
    m=re.fullmatch(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})',value.strip())
    if not m or m[2].casefold() not in MONTHS:return None
    try:return date(int(m[3]),MONTHS[m[2].casefold()],int(m[1])).isoformat()
    except ValueError:return None

def _exact_location_candidates(mention,province,quote):
    """Exact locality aliases; never choose between Kabupaten and Kota by default."""
    key=norm(mention); pkey=norm(province)
    province_ids={str(p['code']) for p in PROVINCES
                  if pkey and pkey in {norm(p.get('name')),*(norm(a) for a in INDONESIAN_PROVINCE_ALIASES.get(str(p['code']),()))}}
    # Province constraint needs independent evidence in the same quote.
    if pkey and (not contains(quote,province) or len(province_ids)!=1):return []
    rows=[]
    for r in REGENCIES:
        name=norm(r.get('name'))
        aliases={name}
        if name.startswith('kabupaten '):aliases.update({name[10:],'kab '+name[10:]})
        elif name.startswith('kota '):aliases.add(name[5:])
        if key in aliases and (not province_ids or str(r.get('province_code')) in province_ids):
            pc=str(r['province_code'])
            rows.append({'province_code':pc,'province':PROVINCE_BY_CODE.get(pc,{}).get('name',''),
                         'regency_city_code':str(r['code']),'regency_city':r['name']})
    if rows:return sorted(rows,key=lambda r:r['regency_city_code'])
    for p in PROVINCES:
        pc=str(p['code'])
        if key in {norm(p.get('name')),*(norm(a) for a in INDONESIAN_PROVINCE_ALIASES.get(pc,()))} and (not province_ids or pc in province_ids):
            rows.append({'province_code':pc,'province':p['name'],'regency_city_code':None,'regency_city':None})
    return rows

def location_candidates(mention,province,quote):
    """Resolve literal compound locations without inventing a venue-to-city map.

    A trailing comma-separated administrative name may resolve a province or
    Kabupaten/Kota. Only use literal source spans; preserve the full reported
    venue string in clean_context. Never guess administrative level from a
    venue, district or village name, or from the rest of a long article.
    """
    direct=_exact_location_candidates(mention,province,quote)
    if direct:return direct
    if not exact(quote,mention) or ',' not in mention:return []
    parts=[x.strip() for x in mention.split(',') if x.strip()]
    if len(parts)<2:return []
    # Start at the rightmost explicitly reported locality. If it is not in
    # the directory, do not scan unrelated earlier segments for a match.
    last=_exact_location_candidates(parts[-1],province,quote)
    if not last:return []
    if len(parts)<3:return last
    prior=_exact_location_candidates(parts[-2],province,quote)
    if not prior:return last
    # Only combine an explicit province suffix with a city/regency suffix
    # belonging to that province. Conflicts stay unresolved.
    last_provinces={x['province_code'] for x in last if x['regency_city_code'] is None}
    if len(last_provinces)==1 and all(x['regency_city_code'] is None for x in last):
        compatible=[x for x in prior if x['province_code'] in last_provinces]
        return compatible
    # Multiple administrative names without an unambiguous hierarchy are
    # not grounds for choosing one.
    return last if prior==last else []

def clean_context(raw,text):
    """Accept only literal source spans; all semantic classifications remain advisory."""
    out={'locations':[],'activities':[],'event_anchor':None,'incident_date':None,'rejected':0}
    for name in ('locations','activities'):
        entries=raw.get(name,[])
        if not isinstance(entries,list):
            out['rejected']+=1;continue
        out['rejected']+=max(0,len(entries)-20)
        for entry in entries[:20]:
            if not isinstance(entry,dict):
                out['rejected']+=1;continue
            quote=entry.get('quote');mention=entry.get('mention')
            role=entry.get('role' if name=='locations' else 'activity_type')
            allowed=LOCATION_ROLES if name=='locations' else ACTIVITY_TYPES
            if not exact(text,quote) or not exact(quote,mention) or not isinstance(role,str) or role not in allowed:
                out['rejected']+=1;continue
            if name=='locations':
                province=entry.get('province') or ''
                if not isinstance(province,str) or (province and not exact(quote,province)):
                    out['rejected']+=1;continue
                out[name].append({'mention':mention,'quote':quote,'role':role,'province':province,
                                  'options':location_candidates(mention,province,quote)})
            else:
                detail=entry.get('activity_quote')
                if not exact(quote,detail) or len(norm(detail))<8:
                    out['rejected']+=1;continue
                out[name].append({'mention':mention,'quote':quote,'activity_type':role,'activity_quote':detail})
    for key in ('event_anchor','incident_date'):
        item=raw.get(key)
        if item is None:continue
        if not isinstance(item,dict) or not exact(text,item.get('quote')) or not exact(item['quote'],item.get('value')):
            out['rejected']+=1;continue
        value=item['value']
        if key=='incident_date':
            parsed=source_date(value,item['quote'])
            if not parsed:
                out['rejected']+=1;continue
            value=parsed
        elif len(norm(value))<12:
            out['rejected']+=1;continue
        out[key]={'value':value,'quote':item['quote']}
    return out

def resolve_context(primary,verifier,identity):
    """Do not promote disputed roles, places or dates. No jurisdiction assignment."""
    p=primary;v=verifier
    locations={}
    for label,data in [('PRIMARY',p),('VERIFIER',v)]:
        if data is None:continue
        for loc in data['locations']:
            options=loc['options']
            # Equivalent administrative IDs can agree even when assessors quote different aliases.
            keys=tuple((x['province_code'],x['regency_city_code']) for x in options)
            key=(None if len(keys)==1 else norm(loc['mention']),loc['role'],keys)
            entry=locations.setdefault(key,{**loc,'assessors':[],'source_quotes':[]})
            if label not in entry['assessors']:entry['assessors'].append(label)
            ref={'assessor':label,'mention':loc['mention'],'quote':loc['quote']}
            if ref not in entry['source_quotes']:entry['source_quotes'].append(ref)
    locs=list(locations.values())
    for loc in locs:
        loc['status']='AI_AGREEMENT_UNVERIFIED' if len(loc['assessors'])==2 else 'SINGLE_ASSESSOR_UNVERIFIED'
        loc['resolution']='MATCHED' if len(loc['options'])==1 else 'AMBIGUOUS' if loc['options'] else 'UNRESOLVED'
    incidents=[l for l in locs if l['role']=='INCIDENT']
    # A publisher location (or any non-incident role) cannot supply incident jurisdiction.
    matched={ (l['options'][0]['province_code'],l['options'][0]['regency_city_code'])
              for l in incidents if l['resolution']=='MATCHED' and l['status']=='AI_AGREEMENT_UNVERIFIED'}
    conflicting=any(l['status']!='AI_AGREEMENT_UNVERIFIED' or l['resolution']!='MATCHED' for l in incidents)
    # An agreed province plus an agreed city within it is compatible, not two competing incidents.
    specific={k for k in matched if k[1] is not None}
    province_only={k[0] for k in matched if k[1] is None}
    compatible=(len(specific)==1 and province_only<={next(iter(specific))[0]}) or (not specific and len(matched)==1)
    chosen=next(iter(specific or matched)) if compatible else None
    incident=next((l['options'][0] for l in incidents if len(l['options'])==1 and
        (l['options'][0]['province_code'],l['options'][0]['regency_city_code'])==chosen),None) if chosen and not conflicting else None
    # Preserve disagreement even if the same place appears with a different role.
    if incident and any(l['role']!='INCIDENT' and l['status']!='AI_AGREEMENT_UNVERIFIED'
                        and any((x['province_code'],x['regency_city_code']) in matched for x in l['options']) for l in locs):
        incident=None;conflicting=True
    def agreed(key):
        a=p[key];b=v[key] if v else None
        return a if a and b and norm(a['value'])==norm(b['value']) else None
    activities={}
    for label,data in [('PRIMARY',p),('VERIFIER',v)]:
        if data is None:continue
        for a in data['activities']:
            ids={c['candidate_id'] for c in identity['candidates'] if c['candidate_id']
                 and any(normalize_name(r['mention'])==normalize_name(a['mention']) for r in c['references']
                         if r.get('source')!='CHANNEL')
                 and any(r['type']=='ACTIVITY_PARTICIPANT' and r['status']=='AI_AGREEMENT_UNVERIFIED' for r in c['relationships'])}
            cid=next(iter(ids)) if len(ids)==1 else None
            key=(cid or normalize_name(a['mention']),a['activity_type'],norm(a['activity_quote']))
            row=activities.setdefault(key,{**a,'candidate_id':cid,'assessors':[]})
            if label not in row['assessors']:row['assessors'].append(label)
    for a in activities.values():
        a['status']='AI_AGREEMENT_UNVERIFIED' if len(a['assessors'])==2 and a['candidate_id'] else 'UNRESOLVED_OR_DISPUTED'
        a['verified']=False
    return {'contract':CONTRACT,'locations':locs,'incident_location_proposal':incident,
            'incident_date_proposal':agreed('incident_date'),'event_anchor_proposal':agreed('event_anchor'),
            'activities':list(activities.values()),'location_status':'PROPOSED' if incident else 'UNRESOLVED' if incidents else 'NO_INCIDENT_LOCATION',
            'requires_location_review':bool(incidents),'location_disagreement':conflicting or bool(matched and not compatible),
            'rejected_count':p['rejected']+(v['rejected'] if v else 0),
            'jurisdiction_verified':False,'publication_authorized':False}
