"""Freeze a reviewed benchmark before any provider dispatch.
Local data only. Reviewer references are assertions from the authorized operator,
not cryptographic identity verification. Do not commit actual manifests or labels.
"""
import hashlib
import json
import re
from collections import Counter
from .assessment_dimensions_v13 import validate_dataset
from .assessment_run_v13 import run_benchmark
from .intelligence_assessment_v13 import PROMPT_VERSION

STRATA={'KEYWORD','BOOLEAN','ACCOUNT_POST','THIRD_PARTY_MENTION','MULTIPLE_CANDIDATES',
        'AMBIGUOUS_IDENTITY','NO_CANDIDATE','LOCATION_AMBIGUOUS','DENIAL_OR_SATIRE',
        'POTENTIAL_VIOLATION','ORDINARY_ACTIVITY','REPUTATION','IRRELEVANT','COPIED_REPORT'}

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def freeze_benchmark(cases,sources,*,model):
    if not isinstance(model,str) or not model.strip():raise ValueError('Model required')
    validate_dataset(cases)
    if not isinstance(sources,dict) or set(sources)!={c['case_id'] for c in cases}:
        raise ValueError('Exact corpus and label case set required')
    groups={};counts=Counter();strata=Counter();source_ids=set()
    for c in cases:
        sid=c['case_id'];s=sources[sid]
        reviewers=c.get('reviewer_references')
        if c.get('label_status')!='HUMAN_VALIDATED' or not isinstance(reviewers,list) or len(reviewers)!=2 or any(not isinstance(x,str) or not x.strip() for x in reviewers) or len({x.strip().casefold() for x in reviewers})!=2:
            raise ValueError('Two distinct reviewer references required for every case')
        if c.get('label_agreement') not in ('AGREED','ADJUDICATED'):
            raise ValueError('Unresolved labels cannot enter the frozen benchmark')
        if c['label_agreement']=='ADJUDICATED':
            adjudicator=c.get('adjudicator_reference')
            if not isinstance(adjudicator,str) or not adjudicator.strip() or adjudicator.strip().casefold() in {x.strip().casefold() for x in reviewers}:
                raise ValueError('Independent adjudicator reference required')
        labels=c.get('reviewed_strata')
        if not isinstance(labels,list) or not labels or any(not isinstance(x,str) or x not in STRATA for x in labels) or len(set(labels))!=len(labels):
            raise ValueError('Reviewed benchmark strata required')
        if not isinstance(s,dict) or not isinstance(s.get('source_id'),str) or not s['source_id'].strip() or s['source_id'] in source_ids:
            raise ValueError('Distinct underlying source IDs required')
        source_ids.add(s['source_id'])
        if not re.fullmatch(r'[0-9a-f]{64}',c['source_digest']) or not isinstance(s.get('text'),str) or hashlib.sha256(s['text'].encode()).hexdigest()!=c['source_digest']:
            raise ValueError('Frozen evidence digest mismatch')
        # Reject repeated excerpts even within a split. Group-level partition
        # validation already rejects incident leakage across splits.
        if c['source_digest'] in groups:raise ValueError('Duplicate excerpt in benchmark')
        groups[c['source_digest']]=c['group_id']
        counts[c['split']]+=1
        for label in labels:strata[(c['split'],label)]+=1
    if not counts['refine'] or not counts['holdout']:
        raise ValueError('Both refinement and holdout partitions are required')
    return {'contract':'BAWASLU_BENCHMARK_FREEZE_V1','model':model,'prompt_version':PROMPT_VERSION,
            'labels_digest':digest(sorted(cases,key=lambda c:c['case_id'])),
            'sources_digest':digest(sources),'counts':dict(counts),
            'strata':[{'split':split,'stratum':label,'cases':n} for (split,label),n in sorted(strata.items())],
            'independent_reviewer_identity_verified':False,'production_accuracy_measured':False}

def run_frozen_benchmark(manifest,cases,sources,*,model,send,max_requests,split='holdout'):
    if manifest!=freeze_benchmark(cases,sources,model=model):
        raise ValueError('Frozen benchmark inputs or model changed')
    result=run_benchmark(cases,sources,model=model,send=send,max_requests=max_requests,split=split,sample_percent=100)
    result['report']['manifest_digest']=digest(manifest)
    result['report']['reviewer_references_supplied']=True
    result['report']['milestone_accepted']=False
    result['report']['acceptance_note']='Human-labelled corpus results require scope, coverage and authorized acceptance review.'
    return result
