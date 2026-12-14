/** Display-only adapter for the documented V1.1 projection. Never an authorization or legal decision. */
export function assessmentReviewView(record){
  const p=record?.assessment_v11;
  const unavailable=availability=>({availability,categories:[],classification:null,screening:null,signals:[],reasons:[],projectionReviewRequired:null,version:null});
  if(p==null)return unavailable('missing');
  if(typeof p!=='object'||Array.isArray(p)||p.contract!=='BAWASLU_INTELLIGENCE_V1_1')return unavailable('unsupported');
  const categories=['ELECTORAL_OPERATIONS','BAWASLU_REPUTATION'];
  const classifications=['CLASSIFIED','UNDETERMINED','EXCLUDED'];
  const screenings=['POTENTIAL_VIOLATION','NO_POTENTIAL_VIOLATION_IDENTIFIED','UNDETERMINED','NOT_APPLICABLE'];
  const reasons=['POTENTIAL_VIOLATION_REVIEW_REQUIRED','UNSUPPORTED_SAVED_SIGNAL','SIGNAL_RELEVANCE_CONFLICT','CATEGORY_UNDETERMINED','SCREENING_DATA_UNAVAILABLE'];
  if(!Array.isArray(p.categories)||!p.categories.every(x=>categories.includes(x))||
     !classifications.includes(p.classification_status)||!screenings.includes(p.violation_screening)||
     !Array.isArray(p.review_reasons)||!p.review_reasons.every(x=>reasons.includes(x))||
     !Array.isArray(p.potential_violation_signals)||
     typeof p.requires_human_review!=='boolean'||p.requires_human_review!==(p.review_reasons.length>0)||
     p.legal_violation_confirmed!==false||p.publication_authorized!==false||
     !(p.assessment_version===null||(Number.isSafeInteger(p.assessment_version)&&p.assessment_version>=0)))return unavailable('invalid');
  if(record.assessment_version!=null&&record.assessment_version!==p.assessment_version)return unavailable('invalid');
  const signals=p.potential_violation_signals;
  if(!signals.every(x=>x&&Number.isSafeInteger(x.category_id)&&x.category_id>0&&
     ['POTENTIAL_VIOLATION','REPORTED_INCIDENT'].includes(x.signal_type)&&
     ['CURRENT','HISTORICAL','UNKNOWN'].includes(x.time_context)))return unavailable('invalid');
  const potential=p.violation_screening==='POTENTIAL_VIOLATION';
  const operations=p.categories.includes('ELECTORAL_OPERATIONS');
  if((p.classification_status==='CLASSIFIED')!==(p.categories.length>0)||
     potential!==(signals.length>0)||
     (potential&&(!operations||!p.review_reasons.includes('POTENTIAL_VIOLATION_REVIEW_REQUIRED')))||
     (p.violation_screening==='NO_POTENTIAL_VIOLATION_IDENTIFIED'&&!operations)||
     (p.violation_screening==='NOT_APPLICABLE'&&(operations||!p.categories.includes('BAWASLU_REPUTATION'))))return unavailable('invalid');
  return {availability:'available',categories:[...new Set(p.categories)],classification:p.classification_status,
    screening:p.violation_screening,signals:signals.map(({category_id,category_name,signal_type,time_context})=>({category_id,category_name:typeof category_name==='string'&&category_name.trim()?category_name.trim():null,signal_type,time_context})),
    reasons:[...new Set(p.review_reasons)],projectionReviewRequired:p.requires_human_review,version:p.assessment_version};
}
