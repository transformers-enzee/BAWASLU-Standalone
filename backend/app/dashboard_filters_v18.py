"""Officer dashboard filters over authorized saved evidence; never invoke a provider or AI."""
import json
import re

VALID_SENTIMENTS={'positive','neutral','negative','unclassified','pending'}
VALID_CLASSIFICATIONS={'electoral','bawaslu','both','not_relevant','unresolved','unassessed','needs_review'}
PROVINCES=('Aceh','Sumatera Utara','Sumatera Barat','Riau','Kepulauan Riau','Jambi','Bengkulu',
 'Sumatera Selatan','Kepulauan Bangka Belitung','Lampung','Banten','DKI Jakarta',
 'Jawa Barat','Jawa Tengah','DI Yogyakarta','Jawa Timur','Bali','Nusa Tenggara Barat',
 'Nusa Tenggara Timur','Kalimantan Barat','Kalimantan Tengah','Kalimantan Selatan',
 'Kalimantan Timur','Kalimantan Utara','Sulawesi Utara','Gorontalo','Sulawesi Tengah',
 'Sulawesi Barat','Sulawesi Selatan','Sulawesi Tenggara','Maluku','Maluku Utara',
 'Papua','Papua Barat','Papua Selatan','Papua Tengah','Papua Pegunungan','Papua Barat Daya')
ALIASES={'Jakarta':'DKI Jakarta','Yogyakarta':'DI Yogyakarta','Jogja':'DI Yogyakarta',
 'Jabar':'Jawa Barat','Jateng':'Jawa Tengah','Jatim':'Jawa Timur',
 'Sumut':'Sumatera Utara','Sumbar':'Sumatera Barat','Sulsel':'Sulawesi Selatan',
 'Sulut':'Sulawesi Utara'}
PROVINCE_LOOKUP={p.casefold():p for p in PROVINCES}
PROVINCE_LOOKUP.update({a.casefold():v for a,v in ALIASES.items()})
PROVINCE_PATTERN=re.compile(
 r'(?<![A-Za-z0-9_])(?:'+'|'.join(re.escape(p) for p in
 sorted((*PROVINCES,*ALIASES),key=len,reverse=True))+r')(?![A-Za-z0-9_])',re.I)

def normalized_platform(value):
    token=str(value or '').strip().casefold()
    return 'x' if token in ('x','twitter','twitter-ai-search') else token

def source_provinces(text,geography):
    if isinstance(geography,str):
        try: geography=json.loads(geography or '{}')
        except (ValueError,TypeError): geography={}
    names={PROVINCE_LOOKUP[part.casefold()] for part in PROVINCE_PATTERN.findall(text or '')}
    if isinstance(geography,dict):
        for key in ('verified_province','source_province'):
            raw=geography.get(key)
            if isinstance(raw,str) and raw.strip():
                names.add(PROVINCE_LOOKUP.get(raw.strip().casefold(),raw.strip()))
    return names

def _group(data,key,allowed=None,cap=30):
    raw=data.get(key,[])
    if raw is None:raw=[]
    if not isinstance(raw,list) or len(raw)>cap:
        raise ValueError('Invalid dashboard filter: '+key)
    values=[]
    for item in raw:
        if not isinstance(item,str) or len(item)>120:raise ValueError('Invalid dashboard filter: '+key)
        value=item.strip().casefold()
        if not value:continue
        if allowed is not None and value not in allowed:raise ValueError('Invalid dashboard filter: '+key)
        if value not in values:values.append(value)
    return tuple(values)

def parse_filters(data):
    data=data or {}
    if not isinstance(data,dict):raise ValueError('Invalid dashboard filters')
    publisher=data.get('publisher') or ''
    if not isinstance(publisher,str) or len(publisher)>120:raise ValueError('Invalid publisher filter')
    province=data.get('province') or ''
    if not isinstance(province,str) or len(province)>100:raise ValueError('Invalid province filter')
    if province and province!='Unknown' and province.casefold() not in PROVINCE_LOOKUP:
        raise ValueError('Invalid province filter')
    low=data.get('engagement_min')
    high=data.get('engagement_max')
    for name,value in (('engagement_min',low),('engagement_max',high)):
        if value is not None and (type(value) is not int or not 0<=value<10**15):
            raise ValueError('Invalid '+name)
    if low is not None and high is not None and low>high:
        raise ValueError('Minimum engagement cannot exceed maximum')
    return {
      'platforms':tuple(dict.fromkeys(normalized_platform(x) for x in _group(data,'platforms'))),
      'sentiments':_group(data,'sentiments',VALID_SENTIMENTS),
      'classifications':_group(data,'classifications',VALID_CLASSIFICATIONS),
      'province':PROVINCE_LOOKUP.get(province.casefold(),province) if province!='Unknown' else 'Unknown',
      'publisher':publisher.strip().casefold(),
      'engagement_min':low,'engagement_max':high
    }

def has_filters(filters):
    return any(value is not None and value not in ('',(),[]) for value in filters.values())

def sentiment_key(value):
    text=str(value or '').strip().casefold()
    if text in ('positive','neutral','negative','unclassified'):return text
    return 'pending'

def reported_engagement(raw):
    if isinstance(raw,str):
        try:raw=json.loads(raw or '{}')
        except (TypeError,ValueError):raw={}
    if not isinstance(raw,dict):return None
    def number(*keys):
        for key in keys:
            value=raw.get(key)
            if isinstance(value,(float,int)) and not isinstance(value,bool) and 0<=value<10**15:
                return int(value)
        return None
    direct=number('engagement_total')
    if direct is not None:return direct
    fields=[number('likes','like_count'),number('comments','comment_count'),number('shares','share_count')]
    return sum(v or 0 for v in fields) if any(v is not None for v in fields) else None

def matches_source(filters,*,platform,author,handle,text,geography,sentiment,engagement):
    if filters['platforms'] and normalized_platform(platform) not in filters['platforms']:return False
    if filters['publisher'] and filters['publisher'] not in (str(author or '')+' '+str(handle or '')).casefold():return False
    if filters['sentiments'] and sentiment_key(sentiment) not in filters['sentiments']:return False
    province=filters['province']
    if province:
        names=source_provinces(text,geography)
        if province=='Unknown':
            if names:return False
        elif province not in names:return False
    if filters['engagement_min'] is not None or filters['engagement_max'] is not None:
        value=reported_engagement(engagement)
        if value is None:return False
        if filters['engagement_min'] is not None and value<filters['engagement_min']:return False
        if filters['engagement_max'] is not None and value>filters['engagement_max']:return False
    return True
