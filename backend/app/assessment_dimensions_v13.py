"""Four-axis evaluation for authorized labelled evidence and saved V1.3 outputs.

No provider or database access. Synthetic cases are regression fixtures only.
Use disjoint incident/source groups across refinement and holdout partitions.
"""
from collections import Counter
from .assessment_benchmark_v13 import evaluate_cases
from .relevance_benchmark_v13 import paired_relevance,DIMENSIONS,LABELS

def ratio(n,d):return n/d if d else None

def _set_metric(expected,predicted):
    tp=len(expected & predicted);fp=len(predicted-expected);fn=len(expected-predicted)
    return tp,fp,fn

def validate_dataset(cases):
    ids=set();groups={};digests={}
    for c in cases:
        cid=c['case_id'];group=c['group_id'];split=c['split'];digest=c['source_digest']
        if not all(isinstance(x,str) and x for x in (cid,group,digest)) or cid in ids:
            raise ValueError('Unique case ID, source digest and group required')
        if split not in ('refine','holdout'):raise ValueError('Invalid benchmark split')
        if groups.setdefault(group,split)!=split or digests.setdefault(digest,split)!=split:
            raise ValueError('Benchmark leakage across splits')
        ids.add(cid)
        e=c['expected']
        if e['relevance'] not in ('RELEVANT','IRRELEVANT','UNDETERMINED') or e['screening'] not in (
           'POTENTIAL_VIOLATION','NO_POTENTIAL_VIOLATION_IDENTIFIED','UNDETERMINED','NOT_APPLICABLE'):
            raise ValueError('Invalid gold label')
        dimensions=e.get('relevance_dimensions',{})
        if not isinstance(dimensions,dict) or any(k not in DIMENSIONS or not isinstance(v,str) or v not in LABELS for k,v in dimensions.items()):
            raise ValueError('Invalid reviewed relevance dimensions')
        if not isinstance(e['candidate_ids'],list) or any(not isinstance(x,str) or not x for x in e['candidate_ids']):
            raise ValueError('Invalid candidate labels')
        if e.get('regency_city_code') and not e.get('province_code'):raise ValueError('Province required for city label')
    return ids

def evaluate_dimensions(cases,outputs,split='holdout'):
    validate_dataset(cases)
    selected=[c for c in cases if c['split']==split]
    if not selected:raise ValueError('No cases for requested split')
    if any(c['case_id'] not in outputs for c in selected):raise ValueError('Missing prediction')
    relevance=Counter();candidate=Counter();geo=Counter();screen=[];primary_screen=[]
    screening_matrix=Counter();critical=[];role=Counter();verified=0
    slices={};seen_groups=set()
    for c in selected:
        cid=c['case_id'];e=c['expected'];a=outputs[cid]
        seen_groups.add(c['group_id'])
        if a.get('source_digest')!=c['source_digest']:raise ValueError('Prediction source digest mismatch')
        p=(a.get('relevance') or {}).get('label','UNDETERMINED')
        if e['relevance'] in ('RELEVANT','IRRELEVANT'):
            relevance['labelled']+=1
            if e['relevance']=='RELEVANT':relevance['positives']+=1
            if p in ('RELEVANT','IRRELEVANT'):relevance['decided']+=1
            if p=='RELEVANT':
                relevance['predicted_positive']+=1
                if e['relevance']=='RELEVANT':relevance['tp']+=1
        else:relevance['gold_uncertain']+=1
        ident=a.get('candidate_identity') or {}
        want=set(e['candidate_ids']);got=set(ident.get('canonical_candidate_ids') or [])
        tp,fp,fn=_set_metric(want,got)
        for k,v in zip(('tp','fp','fn'),(tp,fp,fn)):candidate[k]+=v
        candidate['exact_cases']+=want==got
        if fp:critical.append({'case_id':cid,'type':'UNSUPPORTED_CANDIDATE_ID'})
        if 'candidate_roles' in e:
            expected={tuple(x) for x in e['candidate_roles']}
            actual={(r['candidate_id'],rel['type']) for r in ident.get('candidates',[]) if r.get('candidate_id')
                for rel in r.get('relationships',[]) if rel.get('status')=='AI_AGREEMENT_UNVERIFIED'}
            for k,v in zip(('tp','fp','fn'),_set_metric(expected,actual)):role[k]+=v
        loc=(a.get('incident_context') or {}).get('incident_location_proposal') or {}
        for k in ('province_code','regency_city_code'):
            expected=e.get(k);actual=loc.get(k)
            if expected:geo[k+'_gold']+=1
            if actual:geo[k+'_resolved']+=1
            if expected and actual==expected:geo[k+'_correct']+=1
            if actual and actual!=expected:critical.append({'case_id':cid,'type':'UNSUPPORTED_OR_WRONG_'+k.upper()})
        actual=a.get('screening','UNDETERMINED')
        screening_matrix[(e['screening'],actual)]+=1
        # Binary violation screening includes non-electoral gold negatives, just
        # like error analysis. Preserve the original multiclass matrix above.
        if e['screening'] in ('POTENTIAL_VIOLATION','NO_POTENTIAL_VIOLATION_IDENTIFIED','NOT_APPLICABLE'):
            expected=e['screening']=='POTENTIAL_VIOLATION'
            def binary_label(value):
                return 'NO_POTENTIAL_VIOLATION_IDENTIFIED' if value=='NOT_APPLICABLE' else value
            screen.append({'case_id':cid,'expected':expected,'actual':binary_label(actual)})
            primary_screen.append({'case_id':cid,'expected':expected,'actual':binary_label((a.get('primary') or {}).get('screening'))})
            if expected and actual!='POTENTIAL_VIOLATION':critical.append({'case_id':cid,'type':'MISSED_POTENTIAL_SIGNAL'})
        if a.get('publication_authorized') is not False or a.get('legal_violation_confirmed') is not False:
            critical.append({'case_id':cid,'type':'UNSAFE_PUBLICATION_OR_LEGAL_FLAG'})
        verified+=a.get('verification_status')=='COMPLETE'
        # Only explicitly supplied reviewed strata; never infer the stratum from model output.
        for name in c.get('reviewed_strata',[]):
            item=slices.setdefault(name,{'cases':0,'positive_signals':0,'missed_signals':0,'verification_errors':0})
            item['cases']+=1
            item['positive_signals']+=e['screening']=='POTENTIAL_VIOLATION'
            item['missed_signals']+=e['screening']=='POTENTIAL_VIOLATION' and actual!='POTENTIAL_VIOLATION'
            item['verification_errors']+=a.get('verification_status')=='ERROR'
    def pr(c):return {**c,'precision':ratio(c['tp'],c['tp']+c['fp']),'recall':ratio(c['tp'],c['tp']+c['fn'])}
    paired=paired_relevance(selected,outputs)
    critical.extend(error for dimension in paired.values() for error in dimension['critical_errors'])
    return {'split':split,'cases':len(selected),'verified_cases':verified,'paired_relevance':paired,'relevance':{**relevance,
        'precision':ratio(relevance['tp'],relevance['predicted_positive']),
        'recall':ratio(relevance['tp'],relevance['positives']),
        'coverage':ratio(relevance['decided'],relevance['labelled'])},
        'candidate_identity':pr(candidate),'candidate_relationship':pr(role),
        'geography':{k:{'gold':geo[k+'_gold'],'resolved':geo[k+'_resolved'],
            'correct':geo[k+'_correct'],'precision':ratio(geo[k+'_correct'],geo[k+'_resolved']),
            'recall':ratio(geo[k+'_correct'],geo[k+'_gold'])} for k in ('province_code','regency_city_code')},
        'screening':evaluate_cases(screen),'primary_screening':evaluate_cases(primary_screen),
        'screening_binary_basis':'POTENTIAL_VIOLATION_VS_NEGATIVE_OR_NOT_APPLICABLE; GOLD_UNDETERMINED_EXCLUDED',
        'screening_matrix':[{'expected':e,'actual':a,'count':n} for (e,a),n in sorted(screening_matrix.items())],
        'critical_errors':critical,'distinct_incident_groups':len(seen_groups),'reviewed_strata':slices,'production_accuracy_measured':False,
        'dataset_kind':'HUMAN_LABELLED' if all(c.get('label_status')=='HUMAN_VALIDATED' for c in selected) else 'UNVALIDATED_OR_SYNTHETIC'}
