"""Offline diagnostics of authorized, current Gate 1 feedback projections.

Consumes the existing Developer 2 feedback read contract, not raw audit events
or a browser-supplied authority assertion. No database/network/model IO.
Previous effective values may be human corrections, not original AI outputs.
These selected corrections cannot measure population accuracy or create gold labels.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

VALUES={'relevance':{'RELEVANT','HIGHLY_RELEVANT','IRRELEVANT','UNCERTAIN','UNASSESSED'},
        'sentiment':{'POSITIVE','NEGATIVE','NEUTRAL','UNKNOWN','UNCLASSIFIED'}}
DISPOSITIONS={'ACCEPT_OFFLINE_EVALUATION','REJECT_OFFLINE_EVALUATION','NEEDS_RECHECK','UNREVIEWED'}

def positive_id(value):
    if isinstance(value,bool) or not isinstance(value,(int,str)) or not str(value).isascii() or not str(value).isdigit() or not 1<=int(value)<=2**63-1:
        raise ValueError('Positive audit/source identifier required')
    return str(int(value))

def feedback_diagnostics(pages):
    """Summarize an explicit offline batch of server-produced feedback pages.

    Treat conflicting snapshots as invalid rather than guessing which is
    current. No claims about source integrity beyond supplied snapshots;
    refresh authorization and source revisions before any later evaluation.
    """
    if not isinstance(pages,list) or not pages:raise ValueError('Authorized feedback pages required')
    snapshots={};duplicates=0;counts=Counter();transitions=Counter();sources=set();conflicts=defaultdict(set)
    for page in pages:
        if not isinstance(page,dict) or page.get('training_enabled') is not False or page.get('automatic_publication') is not False or not isinstance(page.get('items'),list):
            raise ValueError('Read-only Gate 1 feedback page required')
        for row in page['items']:
            if not isinstance(row,dict):raise ValueError('Invalid feedback row')
            event=positive_id(row.get('correction_event_id'))
            campaign=positive_id(row.get('campaign_id'));source=positive_id(row.get('result_id'))
            if any(row.get(k) is not False for k in ('training_approved','training_triggered','model_promotion_approved')):
                raise ValueError('Unexpected feedback authority flags')
            for k in ('correction_current','offline_evaluation_candidate'):
                if type(row.get(k)) is not bool:raise ValueError('Explicit current/eligibility flags required')
            disposition=row.get('triage_decision')
            if not isinstance(disposition,str) or disposition not in DISPOSITIONS:raise ValueError('Unknown feedback disposition')
            revision=row.get('triage_revision')
            if type(revision) is not int or revision<0:raise ValueError('Invalid feedback revision')
            if disposition!='UNREVIEWED' and not revision:raise ValueError('Disposition requires audit revision')
            eligible=row['correction_current'] and row['information_review_status']=='OFFICER_VERIFIED' and disposition=='ACCEPT_OFFLINE_EVALUATION'
            if row['offline_evaluation_candidate']!=eligible:raise ValueError('Inconsistent evaluation eligibility')
            field=row.get('field')
            if not isinstance(field,str):raise ValueError('Feedback field required')
            # Retain only comparison fields and state; never reviewer names,
            # free text reasons, original source content or enrichments.
            snapshot={'event':event,'campaign':campaign,'source':source,'field':field,
                      'old':row.get('previous_effective_value') if field in VALUES else None,
                      'new':row.get('officer_value') if field in VALUES else None,
                      'eligible':eligible,'current':row['correction_current'],
                      'review_status':row['information_review_status'],'disposition':disposition,'revision':revision}
            if event in snapshots:
                if snapshots[event]!=snapshot:raise ValueError('Conflicting correction snapshots; refresh export')
                duplicates+=1;continue
            snapshots[event]=snapshot
    for row in snapshots.values():
        if row['eligible']:
            conflicts[(row['campaign'],row['source'],row['field'])].add(row['event'])
    for row in snapshots.values():
        if not row['current']:counts['SUPERSEDED_OR_STALE']+=1;continue
        if not row['eligible']:counts['NOT_ACCEPTED_FOR_OFFLINE_EVALUATION']+=1;continue
        key=(row['campaign'],row['source'],row['field'])
        if len(conflicts[key])>1:counts['CONFLICTING_CURRENT_CORRECTIONS']+=1;continue
        field=row['field'];old=row['old'];new=row['new']
        if field not in VALUES:counts['STRUCTURED_FIELD_REVIEW_REQUIRED']+=1;continue
        if not isinstance(old,str) or not isinstance(new,str) or old not in VALUES[field] or new not in VALUES[field] or old==new:
            counts['UNSUPPORTED_OR_UNCHANGED_TRANSITION']+=1;continue
        if new in ('UNASSESSED','UNKNOWN','UNCLASSIFIED'):
            counts['UNSUPPORTED_OR_UNCHANGED_TRANSITION']+=1;continue
        counts['ELIGIBLE_FIELD_TRANSITION']+=1
        transitions[(field,old,new)]+=1;sources.add(row['source'])
    return {'contract':'BAWASLU_DEV1_GATE1_FEEDBACK_DIAGNOSTICS_V1',
            'input_pages':len(pages),'distinct_correction_events':len(snapshots),
            'duplicate_rows_ignored':duplicates,'status_counts':dict(counts),
            'distinct_sources_with_eligible_transitions':len(sources),
            'transitions':[{'field':f,'previous_effective_value':a,'officer_value':b,'count':n}
                           for (f,a,b),n in sorted(transitions.items(),key=lambda kv:(-kv[1],kv[0]))],
            'scope':'SUPPLIED_FEEDBACK_PAGES_ONLY','original_ai_baseline_established':False,
            'current_live_snapshot_verified':False,'population_accuracy_measured':False,
            'production_accuracy_measured':False,'gold_labels_created':False,
            'training_approved':False,'training_triggered':False,'model_promotion_approved':False,
            'publication_authorized':False,'database_modified':False,'paid_provider_called':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pages',type=Path,nargs='+')
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    result=feedback_diagnostics([json.loads(p.read_text(encoding='utf-8')) for p in args.pages])
    with args.output.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps({'distinct_correction_events':result['distinct_correction_events'],'status_counts':result['status_counts']}))

if __name__=='__main__':main()
