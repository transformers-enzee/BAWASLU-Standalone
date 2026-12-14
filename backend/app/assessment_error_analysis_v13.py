"""Offline benchmark error diagnostics. No network or model invocation.

Compare exactly the same labelled cases across assessment routing policies.
Missing/uncertain output is not a correct negative. Reports do not contain
source excerpts, raw model responses, reviewer identities or gold labels.
"""
from collections import Counter,defaultdict
from .assessment_dimensions_v13 import validate_dataset

POTENTIAL='POTENTIAL_VIOLATION'
NEGATIVE='NO_POTENTIAL_VIOLATION_IDENTIFIED'
NA='NOT_APPLICABLE'
UNKNOWN='UNDETERMINED'
SCREEN_LABELS={POTENTIAL,NEGATIVE,NA,UNKNOWN}
RELEVANCE_LABELS={'RELEVANT','IRRELEVANT','UNDETERMINED'}

def binary_outcome(gold,actual,positive,negatives):
    if gold!=positive and gold not in negatives:return 'GOLD_UNCERTAIN'
    if actual==positive:return 'TP' if gold==positive else 'FP'
    if actual in negatives:return 'FN' if gold==positive else 'TN'
    return 'ABSTAINED_POSITIVE' if gold==positive else 'ABSTAINED_NEGATIVE'

def screening_outcome(gold,actual):
    return binary_outcome(gold,actual,POTENTIAL,{NEGATIVE,NA})

def case_errors(gold,a):
    errors=Counter()
    relevance=binary_outcome(gold['relevance'],(a.get('relevance') or {}).get('label'),
                             'RELEVANT',{'IRRELEVANT'})
    screen=screening_outcome(gold['screening'],a.get('screening'))
    for prefix,state in [('RELEVANCE',relevance),('SCREENING',screen)]:
        if state in ('FP','FN','ABSTAINED_POSITIVE','ABSTAINED_NEGATIVE'):
            errors[prefix+'_'+state]+=1
    ident=a.get('candidate_identity') or {}
    expected=set(gold['candidate_ids']);actual=set(ident.get('canonical_candidate_ids') or [])
    errors['CANDIDATE_FALSE_POSITIVE']+=len(actual-expected)
    errors['CANDIDATE_FALSE_NEGATIVE']+=len(expected-actual)
    if 'candidate_roles' in gold:
        expected_roles={tuple(x) for x in gold['candidate_roles']}
        actual_roles={(c['candidate_id'],r['type']) for c in ident.get('candidates',[]) if c.get('candidate_id')
                      for r in c.get('relationships',[]) if r.get('status')=='AI_AGREEMENT_UNVERIFIED'}
        errors['RELATIONSHIP_FALSE_POSITIVE']+=len(actual_roles-expected_roles)
        errors['RELATIONSHIP_FALSE_NEGATIVE']+=len(expected_roles-actual_roles)
    loc=(a.get('incident_context') or {}).get('incident_location_proposal') or {}
    for field,prefix in [('province_code','PROVINCE'),('regency_city_code','REGENCY_CITY')]:
        expected=gold.get(field);actual=loc.get(field)
        if actual and actual!=expected:errors[prefix+'_WRONG_OR_UNSUPPORTED']+=1
        if expected and not actual:errors[prefix+'_UNRESOLVED']+=1
    if a.get('verification_status')=='ERROR':errors['PROVIDER_OR_VERIFICATION_ERROR']+=1
    if a.get('output_quality')=='FORMAT_REVIEW_REQUIRED':errors['OUTPUT_FORMAT_REVIEW_REQUIRED']+=1
    if a.get('publication_authorized') is not False or a.get('legal_violation_confirmed') is not False:
        errors['UNSAFE_AUTHORITY_FLAG']+=1
    return +errors

def compare_screening(gold,before,after):
    if gold==UNKNOWN:return 'GOLD_UNCERTAIN'
    b=screening_outcome(gold,before);a=screening_outcome(gold,after)
    correct={'TP','TN'}
    if b in correct and a not in correct:return 'CORRECT_TO_INCORRECT'
    if b not in correct and a in correct:return 'INCORRECT_TO_CORRECT'
    if b in correct and a in correct:return 'CORRECT_UNCHANGED'
    return 'INCORRECT_REMAINS'

def analyze_benchmark_errors(cases,outputs,*,split='holdout',routed_outputs=None):
    validate_dataset(cases)
    if split not in ('refine','holdout'):raise ValueError('Invalid split')
    selected=[c for c in cases if c['split']==split]
    if not selected:raise ValueError('No cases for split')
    errors=Counter();error_cases=Counter();strata=defaultdict(lambda:{'cases':0,'errors':Counter()})
    primary_vs_final=Counter();routed_vs_full=Counter()
    primary_matrix=Counter();route_matrix=Counter()
    for c in selected:
        cid=c['case_id'];gold=c['expected']
        if cid not in outputs:raise ValueError('Missing prediction')
        a=outputs[cid]
        if a.get('source_digest')!=c['source_digest']:raise ValueError('Prediction digest mismatch')
        found=case_errors(gold,a);errors.update(found);error_cases.update(found.keys())
        for label in c.get('reviewed_strata',[]):
            strata[label]['cases']+=1;strata[label]['errors'].update(found.keys())
        final=a.get('screening')
        primary=(a.get('primary') or {}).get('screening')
        primary=primary if isinstance(primary,str) and primary in SCREEN_LABELS else UNKNOWN
        final=final if isinstance(final,str) and final in SCREEN_LABELS else UNKNOWN
        primary_vs_final[compare_screening(gold['screening'],primary,final)]+=1
        primary_matrix[(gold['screening'],primary,final)]+=1
        if routed_outputs is not None:
            if cid not in routed_outputs:raise ValueError('Missing paired routing prediction')
            routed=routed_outputs[cid]
            if routed.get('source_digest')!=c['source_digest']:raise ValueError('Paired prediction digest mismatch')
            value=routed.get('screening')
            value=value if isinstance(value,str) and value in SCREEN_LABELS else UNKNOWN
            routed_vs_full[compare_screening(gold['screening'],value,final)]+=1
            route_matrix[(gold['screening'],value,final)]+=1
    def matrix(counter,before):
        return [{'expected_screening':g,before:b,'final_screening':a,'count':n}
                for (g,b,a),n in sorted(counter.items())]
    return {'contract':'BAWASLU_BENCHMARK_ERROR_ANALYSIS_V1','split':split,'cases':len(selected),
            'error_occurrences':dict(errors),'cases_with_each_error':dict(error_cases),
            'reviewed_strata':{k:{'cases':v['cases'],'cases_with_each_error':dict(v['errors'])} for k,v in sorted(strata.items())},
            'screening_binary_basis':'POTENTIAL_VIOLATION_VS_NEGATIVE_OR_NOT_APPLICABLE; GOLD_UNDETERMINED_EXCLUDED',
            'primary_to_final':{'outcomes':dict(primary_vs_final),'transitions':matrix(primary_matrix,'primary_screening')},
            'routed_to_full_verification':{'outcomes':dict(routed_vs_full),'transitions':matrix(route_matrix,'routed_screening')} if routed_outputs is not None else None,
            'production_accuracy_measured':False,'milestone_accepted':False,
            'additional_provider_requests':0,'automatic_prompt_change':False}
