"""Read-only current Project relevance inspection; no admission or paid work.
Only the authorized creator's exact-current advisory receipts are eligible.
No receipt or stale/held assessment can become a conclusive negative.
"""
import os,json
from collections import Counter
from sqlalchemy import text,bindparam
from .access import allowed,has
from .assessment_lifecycle_v13 import AssessmentStore
from .project_assessment_v13 import MODEL_ENV,project_scope,current_project_status

LABELS=('RELEVANT','IRRELEVANT','UNDETERMINED','UNASSESSED')

def inspection_label(state,assessment=None,dimension=None):
    if state=='NOT_ASSESSED':return 'UNASSESSED'
    if state!='COMPATIBLE_SAVED_ASSESSMENT' or not isinstance(assessment,dict):return 'UNDETERMINED'
    relevance=(assessment.get('relevance_dimensions') or {}).get(dimension) or {} if dimension else assessment.get('relevance') or {}
    label=relevance.get('label')
    # A prior or unsupported negative is never a conclusive exclusion.
    if label=='IRRELEVANT' and not ((relevance.get('primary') or {}).get('label')=='IRRELEVANT' and
            (relevance.get('verifier') or {}).get('label')=='IRRELEVANT'):
        return 'UNDETERMINED'
    return label if label in LABELS[:3] else 'UNDETERMINED'

class ProjectRelevanceInspection:
    def __init__(self,db,actor,project,selected):
        from .watchlist_review_v13 import ready,ASSESSMENT
        self.db,self.actor,self.project=db,actor,project
        self.model=os.getenv(MODEL_ENV,'').strip()
        self.selected=selected
        if selected not in ('ALL',*LABELS):raise ValueError('Invalid central relevance filter')
        self.available=bool(self.model and allowed(actor,project) and str(project.created_by)==str(actor.get('id')) and
            has(actor,'view_intelligence') and has(actor,'review_ai_suggestions') and
            db.get_bind().dialect.name=='postgresql' and ready(db,'BAWASLU_DEV1_PROJECT_ASSESSMENT_READ_ENABLED',[ASSESSMENT]))
        if selected!='ALL' and not self.available:raise PermissionError('Current AI relevance inspection unavailable')
        self.counts=Counter({k:0 for k in LABELS});self.labels={}
    def inspect_batch(self,result_ids):
        if not self.available or not result_ids:return
        ids=list(dict.fromkeys(str(x) for x in result_ids))
        scope=project_scope(self.project.id,self.actor['id'])
        # Batch-read receipt existence; only sources with receipts require exact
        # current input validation. No cross-actor or cross-Project lookup.
        query=text('SELECT DISTINCT source_id FROM dev1_v13_assessment_runs WHERE scope_id=:scope AND source_id IN :ids').bindparams(bindparam('ids',expanding=True))
        present=set(self.db.execute(query,{'scope':scope,'ids':ids}).scalars())
        store=AssessmentStore(self.db.get_bind())
        for sid in ids:
            if sid not in present:
                self.labels[sid]={'label':'UNASSESSED','state':'NOT_ASSESSED','dimensions':{'electoral':'UNASSESSED','bawaslu':'UNASSESSED'}}
                continue
            try:
                status=current_project_status(self.db,self.actor,store,campaign_id=self.project.id,result_id=sid,model=self.model)
                state=status['state'];a=None
                if status.get('reuse_available'):
                    row=store.latest(scope,sid)
                    if row and row['run_id']==status['previous_run_id'] and row['input_key']==status['input_key'] and row['state']=='COMPLETE':
                        a=json.loads(row['result_json'])['shadow']['assessment']
                    else:state='RECONCILIATION_REQUIRED'
                self.labels[sid]={'label':inspection_label(state,a),'state':state,'dimensions':{name:inspection_label(state,a,name) for name in ('electoral','bawaslu')}}
            except (PermissionError,ValueError,KeyError,TypeError,AttributeError):
                self.labels[sid]={'label':'UNDETERMINED','state':'INSPECTION_REQUIRED','dimensions':{'electoral':'UNDETERMINED','bawaslu':'UNDETERMINED'}}
    def match(self,result_id):
        if not self.available:return True
        label=self.labels[str(result_id)]['label']
        self.counts[label]+=1
        return self.selected=='ALL' or self.selected==label
    def payload(self):
        return {'available':self.available,'counts':dict(self.counts) if self.available else None,
                'scope':'OTHER_ACTIVE_SEARCH_FILTERS_BEFORE_CENTRAL_RELEVANCE','basis':'CURRENT_SAME_ACTOR_AI_ADVISORY',
                'officer_override_applied':False,'paid_provider_called':False,'publication_authorized':False}
