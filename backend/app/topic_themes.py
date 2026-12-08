"""V10 categorical themes, based exclusively on saved AI annotations."""
import json
from .models import EvidenceAssessment
CATEGORIES=('Public Information','Voter Registration','Electoral Operations','Campaign Rules','Public Concern','BAWASLU Reputation')
UNCATEGORIZED='Not categorized'
PENDING='Awaiting AI assessment'
def _list(value):
    try: parsed=value if isinstance(value,list) else json.loads(value or '[]')
    except (ValueError,TypeError): return []
    return parsed if isinstance(parsed,list) else []
def category_for_assessment(relevance,topics,concerns):
    if str(relevance or '').upper() not in ('RELEVANT','HIGHLY_RELEVANT','UNCERTAIN'):return UNCATEGORIZED
    # Explicit, source-quoted public concerns take priority in the primary
    # Social Listening theme; underlying operations/reputation labels remain saved.
    if any(isinstance(c,dict) and c.get('evidence_quote') for c in _list(concerns)):
        return 'Public Concern'
    # Future assessment outputs have one primary topic, old records may have more.
    for topic in _list(topics):
        if isinstance(topic,str) and topic in CATEGORIES:return topic
    if any(isinstance(c,dict) and c.get('evidence_quote') for c in _list(concerns)):return 'Public Concern'
    return UNCATEGORIZED
def latest_saved_category_views(db,campaign_id):
    """Read one authoritative latest saved assessment per post. Never infer a
    classification from keywords, sentiment or alleged violations."""
    rows=(db.query(EvidenceAssessment.result_id,EvidenceAssessment.relevance_label,EvidenceAssessment.model_version,
                   EvidenceAssessment.topic_labels_json,EvidenceAssessment.public_concern_signals_json)
          .filter(EvidenceAssessment.campaign_id==int(campaign_id))
          .order_by(__import__('sqlalchemy').case(
              (EvidenceAssessment.model_version.in_(['PRISM_PENDING_OPENAI','PRISM_OPENAI_TOPIC_CLASSIFIER']),1),
              else_=0).asc(),EvidenceAssessment.assessment_version.desc(),EvidenceAssessment.id.desc()).yield_per(1000))
    result={}
    classifications={}
    for source_id,relevance,model,topics,concerns in rows:
        if source_id in result:continue
        preliminary=str(model or '').upper() in ('PRISM_PENDING_OPENAI','PRISM_OPENAI_TOPIC_CLASSIFIER')
        assessed=str(relevance or '').upper() in ('RELEVANT','HIGHLY_RELEVANT','IRRELEVANT','UNCERTAIN')
        result[source_id] = (PENDING if preliminary or not assessed
                             else category_for_assessment(relevance,topics,concerns))
        # Only explicitly saved subject labels establish one of the UI's
        # three categories. Other saved topics cannot be mapped by assumption.
        topic_set={t for t in _list(topics) if isinstance(t,str)}
        if not preliminary and str(relevance or '').upper() in ('RELEVANT','HIGHLY_RELEVANT'):
            electoral='Electoral Operations' in topic_set
            bawaslu='BAWASLU Reputation' in topic_set
            if electoral and bawaslu:classifications[source_id]='BOTH'
            elif electoral:classifications[source_id]='ELECTORAL'
            elif bawaslu:classifications[source_id]='BAWASLU'
    return result,classifications

def latest_saved_categories(db,campaign_id):
    # Legacy callers still receive exactly the existing category dictionary.
    return latest_saved_category_views(db,campaign_id)[0]
