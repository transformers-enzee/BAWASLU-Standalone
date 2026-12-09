"""Recompute proposed benchmark target readiness from frozen local inputs.

Targets are engineering proposals, not approved release criteria. No provider,
database, automatic model promotion or deployment. Input prediction provenance
must be established separately by the authorized evaluation operator.
"""
import argparse
import json
import math
from pathlib import Path
from collections import Counter
from .assessment_benchmark_gate_v13 import freeze_benchmark,STRATA,digest
from .assessment_dimensions_v13 import evaluate_dimensions
from .assessment_error_analysis_v13 import analyze_benchmark_errors
from .intelligence_assessment_v13 import PROMPT_VERSION

TARGETS={
    'relevance_recall':0.95,'candidate_precision':0.98,'candidate_recall':0.90,
    'province_precision':0.98,'regency_city_precision':0.95,
    'potential_violation_recall':0.95,'potential_violation_precision':0.85}
INITIAL_CASE_TARGET=300

def wilson_lower(successes,total,z=1.959963984540054):
    """Descriptive binomial lower bound; not cluster-adjusted."""
    if not total:return None
    p=successes/total
    return max(0.0,(p+z*z/(2*total)-z*math.sqrt(p*(1-p)/total+z*z/(4*total*total)))/(1+z*z/total))

def assess_readiness(manifest,cases,sources,predictions):
    if not isinstance(manifest,dict) or manifest!=freeze_benchmark(cases,sources,model=manifest.get('model')):
        raise ValueError('Exact frozen benchmark required')
    selected=[c for c in cases if c['split']=='holdout']
    if not isinstance(predictions,dict) or set(predictions)!={c['case_id'] for c in selected}:
        raise ValueError('Exact holdout prediction set required')
    for c in selected:
        cid=c['case_id'];a=predictions[cid]
        if not isinstance(a,dict) or a.get('source_digest')!=c['source_digest'] or a.get('source_id')!=sources[cid]['source_id'] or a.get('model')!=manifest['model'] or a.get('prompt_version')!=PROMPT_VERSION:
            raise ValueError('Prediction source/model/prompt mismatch')
    report=evaluate_dimensions(cases,predictions,'holdout')
    diagnostics=analyze_benchmark_errors(cases,predictions,split='holdout')
    r=report['relevance'];i=report['candidate_identity'];g=report['geography'];s=report['screening']
    pairs={'relevance_recall':(r.get('tp',0),r.get('positives',0)),
           'candidate_precision':(i.get('tp',0),i.get('tp',0)+i.get('fp',0)),
           'candidate_recall':(i.get('tp',0),i.get('tp',0)+i.get('fn',0)),
           'province_precision':(g['province_code']['correct'],g['province_code']['resolved']),
           'regency_city_precision':(g['regency_city_code']['correct'],g['regency_city_code']['resolved']),
           'potential_violation_recall':(s['tp'],s['tp']+s['fn']+s['abstained_positive']),
           'potential_violation_precision':(s['tp'],s['tp']+s['fp'])}
    checks={}
    for key,(num,den) in pairs.items():
        value=num/den if den else None
        checks[key]={'target':TARGETS[key],'numerator':num,'denominator':den,'observed':value,
                     'descriptive_wilson_lower_95':wilson_lower(num,den),
                     'state':'INSUFFICIENT_SUPPORT' if value is None else 'MEETS_TARGET' if value>=TARGETS[key] else 'BELOW_TARGET'}
    blockers=[]
    if len(cases)<INITIAL_CASE_TARGET:blockers.append('INITIAL_CORPUS_TARGET_NOT_MET')
    missing={split:sorted(STRATA-{x['stratum'] for x in manifest['strata'] if x['split']==split}) for split in ('refine','holdout')}
    if any(missing.values()):blockers.append('MISSING_REVIEWED_STRATA')
    if any(x['state']!='MEETS_TARGET' for x in checks.values()):blockers.append('TARGETS_NOT_MET_OR_UNMEASURED')
    # Existing critical error contract also counts missed potential signals;
    # never relax that contract merely because aggregate recall is above 95%.
    critical=report['critical_errors']
    if critical:blockers.append('CRITICAL_ERRORS_PRESENT')
    errs=diagnostics['cases_with_each_error']
    if errs.get('PROVIDER_OR_VERIFICATION_ERROR') or errs.get('OUTPUT_FORMAT_REVIEW_REQUIRED'):blockers.append('PROVIDER_OR_FORMAT_ERRORS_PRESENT')
    if errs.get('SCREENING_FP'):blockers.append('FALSE_POSITIVE_REVIEW_REQUIRED')
    return {'contract':'BAWASLU_BENCHMARK_TARGET_READINESS_V1',
            'manifest_digest':digest(manifest),'split':'holdout','corpus_cases':len(cases),
            'holdout_cases':len(selected),'distinct_holdout_incident_groups':report['distinct_incident_groups'],
            'initial_corpus_target':INITIAL_CASE_TARGET,'missing_reviewed_strata':missing,
            'target_checks':checks,'critical_error_count':len(critical),
            'critical_error_types':dict(Counter(x['type'] for x in critical)),
            'blockers':blockers,'state':'BLOCKED' if blockers else 'READY_FOR_AUTHORIZED_REVIEW',
            'target_policy':'PROPOSED_ENGINEERING_TARGETS_NOT_APPROVED_RELEASE_CRITERIA',
            'uncertainty_note':'Wilson bounds are descriptive only; incident clusters are not independent binomial trials. Support adequacy and reviewer identity need independent review.',
            'prediction_provider_provenance_verified':False,'reviewer_identity_verified':False,
            'production_accuracy_measured':False,'milestone_accepted':False,
            'model_promotion_approved':False,'deployment_authorized':False,'paid_provider_called':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('manifest','labels','sources','predictions','output'):p.add_argument(k,type=Path)
    args=p.parse_args()
    def load(path):return json.loads(path.read_text(encoding='utf-8'))
    result=assess_readiness(*(load(getattr(args,k)) for k in ('manifest','labels','sources','predictions')))
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,ensure_ascii=False)
    print(json.dumps({'state':result['state'],'blockers':result['blockers']}))

if __name__=='__main__':main()
