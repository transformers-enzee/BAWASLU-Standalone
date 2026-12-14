"""Source-grounded, read-only candidate resolution. No model calls or registry writes."""
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

CONTRACT='BAWASLU_CANDIDATE_IDENTITY_V1'
HONORIFICS={'pak','bapak','ibu','bu','h','hj','dr','prof','ir'}
GENERIC={'calon','kandidat','candidate','paslon','capres','cawapres','caleg','presiden',
         'wakil presiden','bupati','gubernur','wali kota','pemilu','pilkada','bawaslu','kpu','warga',
         'seorang calon','calon tersebut','the candidate','a candidate'}
ROLES={'MENTIONED','ACTIVITY_PARTICIPANT','ALLEGED_ACTOR','ASSOCIATED_CANDIDATE',
       'SUBJECT_OF_ALLEGATION','ALLEGATION_SOURCE','SUBJECT_OF_CRITICISM'}
INDIRECT=re.compile(r'\b(?:paslon|calon|kandidat|capres|cawapres|caleg|candidate)\b',re.I)
BALLOT=re.compile(r'\b(?:paslon|calon(?:\s+pasangan)?|candidate)\s+(?:nomor(?:\s+urut)?|number|no\.?)\s*0*(\d+)\b',re.I)

def literal_name(value):
    """Normalize spelling/punctuation without removing honorifics."""
    if not isinstance(value,str):return ''
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',value).casefold()))

def normalize_name(value):
    words=literal_name(value).split()
    while words and words[0] in HONORIFICS:words.pop(0)
    return ' '.join(words)

def valid_alias(value):
    key=normalize_name(value)
    return bool(len(key)>=3 and key not in GENERIC and any(c.isalpha() for c in key)
                and not BALLOT.search(key))

def clean_references(raw,text):
    refs=[];rejected=0
    if not isinstance(raw,list):return refs,1
    for item in raw[:30]:
        if not isinstance(item,dict):
            rejected+=1;continue
        mention=item.get('mention');quote=item.get('quote');role=item.get('relationship')
        if (not isinstance(mention,str) or not mention.strip() or not isinstance(quote,str)
                or quote not in text or mention not in quote or not isinstance(role,str) or role not in ROLES):
            rejected+=1;continue
        refs.append({'mention':mention,'quote':quote,'relationship':role})
    return refs,rejected+max(0,len(raw)-30)

def platform(value):
    key=str(value or '').strip().casefold()
    return 'x' if key in ('twitter','twitter-ai-search') else key

def handle(value):
    return str(value or '').strip().lstrip('@').casefold()

class CandidateResolver:
    """Caller supplies an authorized snapshot of existing canonical IDs.

    Structured participations require verified source records; account matches
    require actual stored evidence linkage. Never create or merge an identity.
    """
    def __init__(self,rows=(),*,require_literal_alias=False):
        self.rows={};self.aliases=defaultdict(set);self.literal_aliases=defaultdict(set)
        self.require_literal_alias=require_literal_alias
        for row in rows:
            cid=row.get('id');name=row.get('name')
            if not isinstance(cid,str) or not cid or not valid_alias(name):continue
            if cid in self.rows and self.rows[cid]!=row:raise ValueError('Conflicting canonical ID')
            self.rows[cid]=row
            for alias in [name,*row.get('aliases',[])]:
                if valid_alias(alias):
                    self.aliases[normalize_name(alias)].add(cid)
                    self.literal_aliases[literal_name(alias)].add(cid)

    def duplicate_proposals(self):
        groups=defaultdict(set)
        for alias,ids in self.aliases.items():
            if len(ids)>1:groups[tuple(sorted(ids))].add(alias)
        return [{'candidate_ids':list(ids),'shared_aliases':sorted(aliases),
                 'action':'REVIEW_ONLY_NO_AUTOMATIC_MERGE'}
                for ids,aliases in sorted(groups.items())]

    def _fuzzy(self,key):
        if len(key)<6 or len(key.split())<2:return []
        scores=defaultdict(float)
        for alias,ids in self.aliases.items():
            if len(alias.split())<2:continue
            score=SequenceMatcher(None,key,alias).ratio()
            if score>=0.88:
                for cid in ids:scores[cid]=max(scores[cid],score)
        return [cid for cid,_ in sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:5]]

    def _ballot(self,mention,context):
        match=BALLOT.search(mention)
        if not match or not isinstance(context,dict) or context.get('verified') is not True:return set()
        keys=('election_year','election_type','position','constituency')
        if any(not context.get(k) for k in keys):return set()
        ids=set()
        for cid,row in self.rows.items():
            for p in row.get('participations',[]):
                if p.get('verified') is True and all(
                    str(p.get(k,'')).casefold()==str(context[k]).casefold() for k in keys):
                    try:
                        if int(p.get('ballot_number'))==int(match.group(1)):ids.add(cid)
                    except (TypeError,ValueError):pass
        return ids

    def _match(self,mention,context):
        key=normalize_name(mention);ballot=BALLOT.search(mention)
        ids=self._ballot(mention,context) if ballot else self.aliases.get(key,set())
        if len(ids)==1:
            cid=next(iter(ids))
            if self.require_literal_alias and not ballot and cid not in self.literal_aliases.get(literal_name(mention),set()):
                return 'INFERRED',None,[cid],'NORMALIZED_ALIAS_CONTEXT_REQUIRED'
            return 'MATCHED',cid,[],('VERIFIED_CONTEST_BALLOT' if ballot else 'REGISTRY_ALIAS')
        if len(ids)>1:return 'AMBIGUOUS',None,sorted(ids),'MULTIPLE_REGISTRY_MATCHES'
        if ballot or key in GENERIC or INDIRECT.search(mention):
            return 'UNIDENTIFIED',None,[],'INSUFFICIENT_CONTEXT'
        fuzzy=self._fuzzy(key)
        if fuzzy:return 'INFERRED',None,fuzzy,'FUZZY_PROPOSAL_ONLY'
        return 'UNREGISTERED',None,[],'NO_REGISTRY_MATCH'

    def _text_mentions(self,text):
        # Keep original text offsets while matching normalized whole tokens.
        tokens=[]
        for m in re.finditer(r'[^\W_]+',text):
            for token in re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',m.group()).casefold()):
                tokens.append((token,m.start(),m.end()))
        spans=[]
        search_aliases=set(self.aliases)
        if self.require_literal_alias:search_aliases.update(self.literal_aliases)
        for alias in search_aliases:
            words=alias.split()
            for i in range(len(tokens)-len(words)+1):
                if [x[0] for x in tokens[i:i+len(words)]]==words:
                    spans.append((tokens[i][1],tokens[i+len(words)-1][2]))
        selected=[]
        for s,e in sorted(spans,key=lambda x:(-(x[1]-x[0]),x[0])):
            if not any(s<b and e>a for a,b in selected):selected.append((s,e))
        return [text[s:e] for s,e in sorted(selected)]

    def _channel(self,channel):
        if not isinstance(channel,dict) or channel.get('evidence_link_verified') is not True:return set()
        p=platform(channel.get('platform'));h=handle(channel.get('handle'))
        if not p or not h or not channel.get('account_id'):return set()
        return {cid for cid,row in self.rows.items() for c in row.get('channels',[])
                if c.get('registered') is True and platform(c.get('platform'))==p
                and handle(c.get('handle'))==h and str(c.get('account_id'))==str(channel['account_id'])}

    def resolve(self,text,primary=(),verifier=None,*,election_context=None,channel=None,
                potential_violation=False,rejected=0,not_applicable=False):
        matches={};role_sets=[set(),set()]
        def add(mention,quote,role,source,forced=None):
            status,cid,options,method=forced or self._match(mention,election_context)
            key=cid or (status,normalize_name(mention))
            entry=matches.setdefault(key,{'candidate_id':cid,
                'canonical_name':self.rows[cid]['name'] if cid else None,
                'identity_status':status,'possible_candidate_ids':options,'references':[],'relationships':[]})
            ref={'mention':mention,'quote':quote,'method':method,'source':source}
            if ref not in entry['references']:entry['references'].append(ref)
            if role=='MENTIONED' and source=='TEXT':
                entry['relationships'].append({'type':role,'status':'SOURCE_TEXT_MATCH'})
            if role=='REGISTERED_CHANNEL':
                entry['relationships'].append({'type':role,'status':'ACCOUNT_LINK_ONLY_NOT_PERSONAL_AUTHORSHIP'})
            if source in ('PRIMARY','VERIFIER'):role_sets[0 if source=='PRIMARY' else 1].add((key,role))
        for mention in self._text_mentions(text):add(mention,mention,'MENTIONED','TEXT')
        for m in BALLOT.finditer(text):add(m.group(),m.group(),'MENTIONED','TEXT')
        for source,refs in [('PRIMARY',primary),('VERIFIER',verifier or ())]:
            validated,n=clean_references(list(refs),text);rejected+=n
            for ref in validated:add(ref['mention'],ref['quote'],ref['relationship'],source)
        channels=self._channel(channel)
        if len(channels)==1:
            cid=next(iter(channels))
            add(channel['handle'],None,'REGISTERED_CHANNEL','CHANNEL',
                ('MATCHED',cid,[],'REGISTERED_ACCOUNT_EVIDENCE_LINK'))
        differences=role_sets[0]^role_sets[1] if verifier is not None else set()
        for key,role in sorted(role_sets[0]|role_sets[1],key=lambda x:(str(x[0]),x[1])):
            status=('AI_DISAGREEMENT' if (key,role) in differences else
                    'AI_AGREEMENT_UNVERIFIED' if verifier is not None else 'PRIMARY_ONLY_UNVERIFIED')
            matches[key]['relationships'].append({'type':role,'status':status})
        result=list(matches.values())
        for row in result:
            row['relationships']=[dict(x) for x in sorted({tuple(sorted(r.items())) for r in row['relationships']})]
        statuses={r['identity_status'] for r in result}
        if not result:
            status='UNIDENTIFIED' if INDIRECT.search(text) else ('NOT_APPLICABLE' if not_applicable else 'NO_CANDIDATE')
        elif len(statuses)>1:status='MIXED'
        else:status=next(iter(statuses))
        unresolved=bool(statuses-{'MATCHED'}) or status=='UNIDENTIFIED' or len(channels)>1
        review=bool(potential_violation and (unresolved or differences or rejected or
                    (verifier is None and any(role!='MENTIONED' for _,role in role_sets[0]))))
        return {'contract':CONTRACT,'status':status,'candidates':result,
                'canonical_candidate_ids':sorted({r['candidate_id'] for r in result if r['candidate_id']}),
                'candidate_absence_is_valid':True,'attribution_disagreement':bool(differences),
                'rejected_reference_count':rejected,'requires_identity_review':review,
                'identity_legally_verified':False,'publication_authorized':False}
