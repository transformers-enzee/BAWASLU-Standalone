import {assessmentReviewView} from '../src/components/intel/assessmentReviewView.mjs';
import {readFileSync} from 'node:fs';

async function regression(view){
  const base={contract:'BAWASLU_INTELLIGENCE_V1_1',categories:['ELECTORAL_OPERATIONS'],classification_status:'CLASSIFIED',violation_screening:'NO_POTENTIAL_VIOLATION_IDENTIFIED',potential_violation_signals:[],requires_human_review:false,review_reasons:[],legal_violation_confirmed:false,publication_authorized:false,assessment_version:3};
  const signal={category_id:7,signal_type:'POTENTIAL_VIOLATION',time_context:'CURRENT'};
  const potential={...base,violation_screening:'POTENTIAL_VIOLATION',potential_violation_signals:[signal],requires_human_review:true,review_reasons:['POTENTIAL_VIOLATION_REVIEW_REQUIRED']};
  let n=0;const check=(ok,label)=>{if(!ok)throw Error(label);n++};
  const read=(p,extra={})=>view({assessment_v11:p,...extra});
  check(read(base).screening===base.violation_screening,'Ordinary operation');
  check(read({...base,categories:['ELECTORAL_OPERATIONS','BAWASLU_REPUTATION']}).categories.length===2,'Dual category');
  check(read({...base,categories:['BAWASLU_REPUTATION'],violation_screening:'NOT_APPLICABLE'}).screening==='NOT_APPLICABLE','Reputation only');
  check(read(potential).signals[0].category_id===7,'Potential signal');
  check(read({...potential,potential_violation_signals:[{...signal,category_name:'Money Politics'}]}).signals[0].category_name==='Money Politics','Readable violation category name');
  check(read({...potential,potential_violation_signals:[{...signal,signal_type:'REPORTED_INCIDENT',time_context:'HISTORICAL'}]}).signals[0].time_context==='HISTORICAL','Reported historical signal');
  check(read(potential,{information_review_status:'OFFICER_VERIFIED',requires_human_attention:false}).projectionReviewRequired===true,'Projection reasons separate from current review');
  check(read({...base,categories:[],classification_status:'UNDETERMINED',violation_screening:'UNDETERMINED',assessment_version:null}).availability==='available','Unassessed remains undetermined');
  check(read({...base,categories:[],classification_status:'EXCLUDED',violation_screening:'UNDETERMINED'}).classification==='EXCLUDED','Excluded remains distinct');
  check(read(null).availability==='missing','Legacy missing');
  check(read({...base,contract:'BAWASLU_INTELLIGENCE_V1_3'}).availability==='unsupported','Unknown version');
  for(const bad of [{categories:'ELECTORAL_OPERATIONS'},{categories:['unknown']},{classification_status:'CLASSIFIED',categories:[]},{publication_authorized:true},{legal_violation_confirmed:true},{requires_human_review:true},{review_reasons:['unknown']},{violation_screening:'POTENTIAL_VIOLATION'},{potential_violation_signals:[signal]},{assessment_version:'3'},{violation_screening:'NOT_APPLICABLE'}]){
    const x=read({...base,...bad});check(x.availability==='invalid'&&x.screening===null,'Malformed projection '+JSON.stringify(bad));
  }
  check(read({...potential,potential_violation_signals:[{...signal,category_id:-1}]}).availability==='invalid','Invalid signal ID');
  check(read({...potential,potential_violation_signals:[{...signal,time_context:'invented'}]}).availability==='invalid','Invalid time context');
  check(read(base,{assessment_version:4}).availability==='invalid','Version mismatch');
  check(read({...potential,potential_violation_signals:[{...signal,private_extra:'not exposed'}]}).signals[0].private_extra===undefined,'Only contract fields exposed');
  const frozen=Object.freeze({...potential,categories:Object.freeze([...potential.categories]),potential_violation_signals:Object.freeze([Object.freeze({...signal})]),review_reasons:Object.freeze([...potential.review_reasons])});
  check(read(frozen).availability==='available'&&frozen.potential_violation_signals[0].category_id===7,'Input not mutated');
  return n;
}

function wiringChecks(source,ui){
 const checks=[
  source.includes("import AssessmentReviewProjection from './AssessmentReviewProjection';"),
  !source.includes('<AssessmentReviewProjection record={item} language={language} compact/>') && source.includes('queueRelevance(item.relevance)') && source.includes('queueDate(item.published_at)'),
  source.includes('<AssessmentReviewProjection record={detail} language={language}/>'),
  !source.includes("item.requires_human_attention?"),
  source.includes("expected_source_digest:detail.source_integrity_digest"),
  source.includes("detail.can_review_information"),
  source.includes("Content Type")&&source.includes("Incident Date")&&source.includes("Location Basis")&&source.includes("Observed Handle"),
  source.includes("sourceMetadataLabels[key]"),
  source.includes("Independent Gate 2 approval is always required. No Command Centre publication."),
  source.includes("await readScopedReview("),
  !/base44|fetch\(|onClick|onChange/.test(ui),
  ui.includes("record?.requires_human_attention===true"),
  ui.includes("No legal finding or publication authorization"),
  ui.includes("Category name unavailable")&&ui.includes("Time context"),
  ui.includes("Bukan temuan hukum")||ui.includes("bukan temuan hukum")
 ];if(!checks.every(Boolean))throw Error('Failed wiring checks: '+checks.map((v,i)=>v?'':i+1).filter(Boolean));return checks.length;
}

const passed=await regression(assessmentReviewView);
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const wired=wiringChecks(read('../src/components/intel/InboxHumanReview.jsx'),read('../src/components/intel/AssessmentReviewProjection.jsx'));
console.log('PASS DEV2 assessment projection: '+passed+' behavior checks, '+wired+' wiring checks');
