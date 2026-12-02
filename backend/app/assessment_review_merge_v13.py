"""Reconcile independently reviewed, authorized local benchmark worksheets.

No network, provider, database or automatic labelling. Reviewer references are
operator assertions, not authenticated identities. Never commit review inputs.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from .assessment_benchmark_gate_v13 import STRATA
from .assessment_dimensions_v13 import validate_dataset
from .candidate_identity_v13 import ROLES

KEYS=('case_id','group_id','split','source_digest')
LABEL_KEYS={'relevance','candidate_ids','candidate_roles','province_code','regency_city_code','screening'}

def identity(row):
    if not isinstance(row,dict) or any(not isinstance(row.get(k),str) or not row[k].strip() for k in KEYS):
        raise ValueError('Complete case identity required')
    if row['split'] not in ('refine','holdout') or not re.fullmatch(r'[0-9a-f]{64}',row['source_digest']):
        raise ValueError('Invalid partition or source digest')
    return {k:row[k] for k in KEYS}

def reviewer_ref(packet):
    if not isinstance(packet,dict) or not isinstance(packet.get('reviewer_reference'),str) or not packet['reviewer_reference'].strip():
        raise ValueError('Reviewer reference required')
    return packet['reviewer_reference'].strip()

def reviewed_labels(row):
    if row.get('label_status')!='HUMAN_VALIDATED':
        raise ValueError('Only completed human reviews may be submitted')
    expected=row.get('expected')
    if not isinstance(expected,dict) or set(expected)!=LABEL_KEYS:
        raise ValueError('Complete four-axis and candidate-role labels required')
    if expected['relevance'] not in ('RELEVANT','IRRELEVANT','UNDETERMINED') or expected['screening'] not in ('POTENTIAL_VIOLATION','NO_POTENTIAL_VIOLATION_IDENTIFIED','UNDETERMINED','NOT_APPLICABLE'):
        raise ValueError('Invalid review label')
    ids=expected['candidate_ids']
    if not isinstance(ids,list) or any(not isinstance(x,str) or not x.strip() for x in ids) or len(set(ids))!=len(ids):
        raise ValueError('Distinct candidate IDs required')
    roles=expected['candidate_roles']
    if not isinstance(roles,list) or any(not isinstance(x,list) or len(x)!=2 or not all(isinstance(y,str) for y in x) or x[0] not in ids or x[1] not in ROLES for x in roles):
        raise ValueError('Candidate roles must reference labelled candidates and supported roles')
    if len({tuple(x) for x in roles})!=len(roles):raise ValueError('Duplicate candidate roles')
    for k in ('province_code','regency_city_code'):
        if expected[k] is not None and (not isinstance(expected[k],str) or not expected[k].strip()):
            raise ValueError('Geographic labels must be codes or null')
    if expected['regency_city_code'] and not expected['province_code']:raise ValueError('Province required for city')
    strata=row.get('reviewed_strata')
    if not isinstance(strata,list) or not strata or any(not isinstance(x,str) or x not in STRATA for x in strata) or len(set(strata))!=len(strata):
        raise ValueError('Distinct reviewed strata required')
    return {**expected,'candidate_ids':sorted(ids),'candidate_roles':sorted(roles)},sorted(strata)

def submitted(packet,base):
    if not isinstance(packet.get('cases'),list):raise ValueError('Reviewer case list required')
    result={}
    for row in packet['cases']:
        key=identity(row);cid=key['case_id']
        if cid in result or base.get(cid)!=key:raise ValueError('Duplicate, unknown or changed review case')
        result[cid]=reviewed_labels(row)
    return result

def reconcile_reviews(worksheet,review_a,review_b,adjudication=None):
    if not isinstance(worksheet,list) or not worksheet:raise ValueError('Prepared worksheet required')
    base={};groups={};digests=set()
    for row in worksheet:
        key=identity(row);cid=key['case_id']
        if cid in base or key['source_digest'] in digests or groups.setdefault(key['group_id'],key['split'])!=key['split']:
            raise ValueError('Duplicate cases/excerpts or cross-partition incident group')
        base[cid]=key;digests.add(key['source_digest'])
    a,b=reviewer_ref(review_a),reviewer_ref(review_b)
    if a.casefold()==b.casefold():raise ValueError('Two distinct reviewers required')
    first,second=submitted(review_a,base),submitted(review_b,base)
    third={};c=None
    if adjudication is not None:
        c=reviewer_ref(adjudication)
        if c.casefold() in {a.casefold(),b.casefold()}:raise ValueError('Independent adjudicator required')
        third=submitted(adjudication,base)
    disputes={cid for cid in base if cid in first and cid in second and first[cid]!=second[cid]}
    if set(third)-disputes:raise ValueError('Adjudication allowed only for completed disputed cases')
    final=[];pending=[];counts=Counter();coverage={s:Counter() for s in ('refine','holdout')}
    for cid,key in base.items():
        if cid not in first or cid not in second:
            state='AWAITING_BOTH_REVIEWS' if cid not in first and cid not in second else 'AWAITING_SECOND_REVIEW'
        elif cid in disputes and cid not in third:state='AWAITING_ADJUDICATION'
        else:
            state='ADJUDICATED' if cid in disputes else 'AGREED'
            expected,strata=third[cid] if state=='ADJUDICATED' else first[cid]
            gold={**key,'expected':expected,'reviewed_strata':strata,'label_status':'HUMAN_VALIDATED',
                  'reviewer_references':[a,b],'label_agreement':state}
            if state=='ADJUDICATED':gold['adjudicator_reference']=c
            final.append(gold);coverage[key['split']].update(strata)
        counts[state]+=1
        if state.startswith('AWAITING'):pending.append({'case_id':cid,'state':state})
    partition_counts=Counter(x['split'] for x in base.values())
    ready=not pending and all(partition_counts[s]>0 for s in ('refine','holdout'))
    if ready:validate_dataset(final)
    return {'contract':'BAWASLU_BENCHMARK_REVIEW_RECONCILIATION_V1',
            'report':{'total_cases':len(base),'validated_cases':len(final),'status_counts':dict(counts),
                      'partition_counts':dict(partition_counts),'distinct_incident_groups':len(groups),
                      'initial_target_cases':300,'initial_target_met':len(final)>=300,
                      'validated_strata_by_partition':{s:dict(v) for s,v in coverage.items()},
                      'missing_reviewed_strata_by_partition':{s:sorted(STRATA-set(v)) for s,v in coverage.items()},
                      'pending':pending,'labels_ready_for_freeze_validation':ready,
                      'reviewer_identity_verified':False,'production_accuracy_measured':False,
                      'milestone_accepted':False,'provider_called':False},
            'gold_cases':final if ready else None}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('worksheet','review_a','review_b','output'):p.add_argument(k,type=Path)
    p.add_argument('--adjudication',type=Path)
    a=p.parse_args()
    def load(path):return json.loads(path.read_text(encoding='utf-8'))
    result=reconcile_reviews(load(a.worksheet),load(a.review_a),load(a.review_b),load(a.adjudication) if a.adjudication else None)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:result['report'][k] for k in ('total_cases','validated_cases','status_counts','labels_ready_for_freeze_validation')}))

if __name__=='__main__':main()
