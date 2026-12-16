import {useEffect,useRef,useState} from 'react';
import {ShieldCheck,FileText,RefreshCw,Download,Check,Eye} from 'lucide-react';
import '../components/dania/knowledge.css';
import DocumentAccessManager from '../components/dania/DocumentAccessManager.jsx';
import EffectiveDocumentAccess from '../components/dania/EffectiveDocumentAccess.jsx';
import DocumentAccessHistory from '../components/dania/DocumentAccessHistory.jsx';

import {categories,categoryLabel} from '../components/dania/documentCategories.js';
const BASE='/api/dania-knowledge/reviewer';
async function request(path,token,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',credentials:'omit',headers:{...(token?{Authorization:'Bearer '+token}:{}),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));const err=Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');err.status=response.status;throw err;}
 return response;
}
export default function DANIAReviewer({onClose}={}){
 const [token,setToken]=useState(''),[reviewer,setReviewer]=useState(null);
 const [docs,setDocs]=useState([]),[preview,setPreview]=useState(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[offset,setOffset]=useState(0),[more,setMore]=useState(false);
 const [search,setSearch]=useState(''),[searched,setSearched]=useState(''),[tracking,setTracking]=useState(true),[selfReady,setSelfReady]=useState(false);
 const session=useRef(''),alive=useRef(true),originalRef=useRef(''),statusRef=useRef('ALL');
 const [statusFilter,setStatusFilter]=useState('ALL');
 const [opened,setOpened]=useState(null),[customCategories,setCustomCategories]=useState([]);
 const loadSeq=useRef(0);const spaceRef=useRef('RELEVANT');const [space,setSpace]=useState('RELEVANT'),[screenReady,setScreenReady]=useState(false),[screenReview,setScreenReview]=useState({});
 function editScreen(d,key,value){setScreenReview(old=>({...old,[d.version_id]:{...old[d.version_id],[key]:value}}))}
 function reviewValue(d){const v=screenReview[d.version_id]||{};const suggested=d.screening_assessment?.category;const category=v.category??(categories[suggested]?suggested:!d.screening_status&&categories[d.document_type]?d.document_type:'');return {category,reason:v.reason||'',...(category==='OTHER'?{category_label:v.category_label||''}:{}),...(d.manual_review_required?{original_verified:v.original_verified===true}:{})}}
 function analysisComplete(d){return d.ai_analysis_complete===true||(d.ai_analysis_complete===undefined&&['RELEVANT','UNCERTAIN','IRRELEVANT'].includes(d.screening_status)&&!!d.screening_assessment?.summary)}
 function assessmentAvailable(d){return d.ai_assessment_available===true||(d.ai_assessment_available===undefined&&(analysisComplete(d)||!!d.screening_assessment?.summary))}
 function categoryDisplay(d){
  if(d.approval_status!=='PENDING APPROVAL')return d.category_label||(d.document_type&&d.document_type!=='OTHER'?categoryLabel(d.document_type):'Other document');
  const v=reviewValue(d);
  if(v.category==='OTHER')return v.category_label||'Reviewer-selected new category';
  if(v.category)return categoryLabel(v.category);
  if(d.review_space==='IRRELEVANT')return 'No matching existing category';
  if(assessmentAvailable(d))return 'Needs reviewer classification';
  return ['QUEUED','RUNNING'].includes(d.screening_status)?'Analyzing document…':'Needs reviewer classification';
 }
 function relevanceReady(d){
  if(!d.screening_status)return d.ai_analysis_complete!==false;
  const v=reviewValue(d);const valid=!!categories[v.category]||(v.category==='OTHER'&&v.category_label.trim().length>=2&&v.category_label.trim().length<=80);
  if(d.manual_review_required)return valid&&v.original_verified===true&&v.reason.trim().length>=10;
  if(!analysisComplete(d))return false;
  return valid&&(d.screening_status==='RELEVANT'&&v.category===d.screening_assessment?.category&&v.category!=='OTHER'||v.reason.trim().length>=10);
 }
 const [original,setOriginal]=useState(null);
 const [assignmentReady,setAssignmentReady]=useState(false),[assignmentTarget,setAssignmentTarget]=useState(null),[rejectTarget,setRejectTarget]=useState(null),[rejectReason,setRejectReason]=useState('');
 function notifyChange(){try{localStorage.setItem('dania-knowledge-review-changed',String(Date.now()))}catch{}}
 const [effectiveTarget,setEffectiveTarget]=useState(null),[historyTarget,setHistoryTarget]=useState(null);
 function accessChanged(version,active){notifyChange();const counts={};for(const a of active||[])counts[a.audience_kind]=(counts[a.audience_kind]||0)+1;setDocs(old=>old.map(d=>d.version_id===version?{...d,saved_access_counts:counts}:d));}
 function resetPanels(){setHistoryTarget(null);setEffectiveTarget(null);setAssignmentTarget(null);setRejectTarget(null);setRejectReason('');}
 function releaseOriginal(){if(originalRef.current)URL.revokeObjectURL(originalRef.current);originalRef.current='';setOriginal(null)}
 const clear=()=>{loadSeq.current++;resetPanels();setAssignmentReady(false);releaseOriginal();session.current='';setToken('');setReviewer(null);setDocs([]);setScreenReview({});setCustomCategories([]);setOpened(null);setScreenReady(false);setPreview(null);setOffset(0);setMore(false);setSearch('');setSearched('');setNotice('')};
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;session.current='';if(originalRef.current)URL.revokeObjectURL(originalRef.current);originalRef.current=''}},[]);
 useEffect(()=>{
  let generation=0;
  async function authorize(){
   const current=++generation;
   const t=window.localStorage.getItem('bawaslu_access_token')||'';
   if(session.current&&session.current!==t)clear();
   if(!t){clear();setError('An active DANIA session is required.');return}
   setBusy(true);setError('');
   try{
    const data=await (await request('/access',t)).json();
    if(!alive.current||current!==generation||localStorage.getItem('bawaslu_access_token')!==t)return;
    if(data.authorized!==true)throw Error('Authorized Reviewer access required');
    session.current=t;await load(t,0,'');
    if(alive.current&&current===generation&&session.current===t){setReviewer(data.reviewer);setToken(t)}
   }catch(err){if(alive.current&&current===generation){clear();setError(err.message)}}
   finally{if(alive.current&&current===generation)setBusy(false)}
  }
  const changed=event=>{if(event.key==='bawaslu_access_token'||event.key===null){clear();authorize()}};
  authorize();window.addEventListener('storage',changed);
  return()=>{generation++;window.removeEventListener('storage',changed)};
 },[]);
 function fail(err,t){if(!alive.current||session.current!==t)return;if(err.status===401||err.status===403){clear()}setError(err.message)}
 async function load(t=token,start=0,q=searched,silent=false){
  const ticket=++loadSeq.current;const data=await (await request('/documents?offset='+start+'&q='+encodeURIComponent(q)+'&status='+encodeURIComponent(statusRef.current)+'&space='+encodeURIComponent(spaceRef.current),t)).json();
  if(!alive.current||session.current!==t||ticket!==loadSeq.current)return;
  if(!silent){resetPanels();releaseOriginal();setPreview(null);setOpened(null);}setCustomCategories(data.custom_categories||[]);setScreenReady(data.screening_ready===true);setAssignmentReady(data.assignment_schema_ready===true);setDocs((data.documents||[]).filter(d=>{
   const rejected=d.review_status==='REJECTED'||d.approval_status==='REJECTED';
   if(spaceRef.current==='REJECTED')return rejected;
   if(rejected)return false;
   if(typeof data.screening_ready!=='boolean')return true;
   const approved=d.approval_status==='APPROVED'||(d.review_status==='APPROVED'&&d.approval_status!=='PENDING APPROVAL');
   const pending=d.approval_status==='PENDING APPROVAL'||d.review_status==='PENDING_REVIEW';
   if(d.review_space)return d.review_space===spaceRef.current;
   const relevant=approved;
   return spaceRef.current==='RELEVANT'?relevant:spaceRef.current==='PENDING'&&!relevant&&(pending||(!d.version_id&&d.approval_status==='NOT ELIGIBLE'));
  }));setOffset(start);setMore(data.has_more===true);setSearched(q);setTracking(data.intake_tracking_ready!==false);setSelfReady(data.self_approval_ready===true);
 }
 useEffect(()=>{if(!token||!screenReady||busy||(opened&&Object.keys(screenReview[opened]||{}).length)||assignmentTarget||effectiveTarget||historyTarget||rejectTarget||search!==searched)return;const timer=setInterval(()=>{if(session.current===token)load(token,offset,searched,true).catch(err=>fail(err,token))},12000);return()=>clearInterval(timer)},[token,screenReady,busy,opened,screenReview,preview,original,assignmentTarget,effectiveTarget,historyTarget,rejectTarget,search,searched,offset,space,statusFilter]);
 function close(){clear();if(onClose)onClose();else window.location.assign('/dania-ai?panel=knowledge')}
 async function perform(fn){
  if(busy||!session.current)return;const t=session.current;setBusy(true);setError('');setNotice('');
  try{await fn(t)}catch(err){fail(err,t)}finally{if(alive.current&&session.current===t)setBusy(false);else if(alive.current)setBusy(false)}
 }
 const route=(d,action)=>'/documents/'+encodeURIComponent(d.version_id)+'/'+action;
 async function view(d){await perform(async t=>{const data=await(await request(route(d,'preview'),t)).json();if(session.current===t)setPreview({...data,version_id:d.version_id})})}
 async function download(d){await perform(async t=>{const response=await request(route(d,'download'),t);const blob=await response.blob();if(session.current!==t)return;const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=d.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)})}
 async function originalPreview(d){await perform(async t=>{const response=await request(route(d,'download'),t);const blob=await response.blob();if(session.current!==t||!alive.current)return;if(blob.type!=='application/pdf')throw Error('Original PDF preview unavailable');releaseOriginal();const url=URL.createObjectURL(blob);originalRef.current=url;setOriginal({version_id:d.version_id,url})})}
 async function approve(d){await perform(async t=>{const data=await(await request(route(d,'approve'),t,{method:'POST',...(d.screening_status?{headers:{'Content-Type':'application/json'},body:JSON.stringify(reviewValue(d))}:{})})).json();if(session.current!==t)return;try{localStorage.setItem("dania-knowledge-review-changed",String(Date.now()))}catch{}setNotice(data.ai_processing_allowed?'Approved · AI processing allowed for the original uploader.':'Approved · AI processing not allowed');await load(t,offset)})}
 async function retryScreening(d){await perform(async t=>{const data=await(await request(route(d,'retry-screening'),t,{method:'POST'})).json();if(session.current!==t)return;setNotice('AI screening queued for retry. Your reviewer selections are preserved.');await load(t,offset,searched,true)})}
 async function reject(e,d){e.preventDefault();await perform(async t=>{
   const data=await(await request(route(d,'reject'),t,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({reason:rejectReason.trim()})})).json();
   if(!alive.current||session.current!==t)return;
   setDocs(old=>old.filter(x=>x.version_id!==d.version_id));notifyChange();setNotice('Rejected · removed from active document lists.');await load(t,offset);
 })}
 return <main data-i18n-exempt="true" className="dania-knowledge dania-reviewer max-w-5xl mx-auto px-4 py-6 space-y-4">
  <header className="dk-header"><div className="flex items-center gap-3"><ShieldCheck size={30}/><div><h1>Reviewer Management</h1><p>BAWASLU Knowledge Depository · Authorized reviewers only</p></div></div>
   <div className="flex items-center justify-between gap-2 flex-wrap"><p>{token?reviewer?.name+' · '+reviewer?.scope:'Existing DANIA session · reviewer authorization required'}</p><button className="dk-button" type="button" onClick={close}>Back to Knowledge Depository</button></div>
  </header>
  {error&&<p role="alert" className="dk-error">{error}</p>}
  {notice&&<p role="status" className="dk-success">{notice}</p>}
  {!token?<p className="dk-note" role="status">{busy?'Checking reviewer authority…':'Reviewer access unavailable. Use an authorized DANIA account.'}</p>:<section className="dk-card space-y-3" aria-label="All uploaded documents">
   <div className="dk-review-queue-heading"><div><h2>Document review</h2><p className="dk-muted">Inspect the original, confirm the category and approve or reject documents.</p></div><button className="dk-button" disabled={busy} onClick={()=>perform(t=>load(t,offset))}><RefreshCw size={15}/> Refresh</button></div>
   {!assignmentReady&&<p className="dk-note">Document distribution requires the DANIA assignment database update. Existing private review remains available.</p>}
   {!screenReady&&<p className="dk-note">If the screening database update is not installed, new approvals remain paused. Approved documents remain accessible under Relevant Documents.</p>}
   {!tracking&&<p className="dk-note">Existing documents are available. Durable processing and failed-upload tracking require the DANIA intake database update.</p>}
   <div className="dk-library-tabs" aria-label="AI screening spaces">{[['RELEVANT','Relevant Documents'],['PENDING','Pending Review'],['REJECTED','Rejected Documents'],['IRRELEVANT','Irrelevant']].map(([id,label])=><button type="button" key={id} className="dk-button" disabled={busy} aria-pressed={space===id} onClick={()=>{spaceRef.current=id;setSpace(id);statusRef.current='ALL';setStatusFilter('ALL');perform(t=>load(t,0,search.trim()))}}>{label}</button>)}</div>
   <form className="flex gap-2" onSubmit={event=>{event.preventDefault();perform(t=>load(t,0,search.trim()))}}><input className="flex-1" aria-label="Search reviewer documents" placeholder="Search document name, ID or category" value={search} onChange={event=>setSearch(event.target.value)}/><select aria-label="Review status" value={statusFilter} disabled={busy} onChange={e=>{statusRef.current=e.target.value;setStatusFilter(e.target.value);perform(t=>load(t,0,search.trim()))}}><option value="ALL">All Statuses</option><option value="PENDING">Pending Review</option>{space==='RELEVANT'&&<option value="APPROVED">Approved</option>}</select><button className="dk-button" disabled={busy} type="submit">Search</button></form>
   <p className="dk-muted" role="status">{docs.length} document{docs.length===1?'':'s'} on this page{offset?` · Starting at ${offset+1}`:''}{searched?` · Search: ${searched}`:''}</p>
   {space==='IRRELEVANT'&&<p className="dk-muted">BAWASLU-related documents without a matching Knowledge Depository category. Review and classify them; they are not automatically rejected.</p>}
   {!docs.length&&<p className="dk-muted">{space==='PENDING'?'No documents awaiting review.':'No matching uploaded documents.'}</p>}
   {docs.map(d=><article className="dk-document dk-review-document" key={d.version_id||d.id}>
    <div className="dk-review-identity"><span className="dk-review-file-icon"><FileText size={22}/></span><div className="min-w-0"><h3>{d.title}</h3><p className="dk-muted">{d.filename} · Uploaded {String(d.uploaded_at||d.created_at||'').slice(0,10)}</p></div></div>
    <div className="dk-review-summary">
    <div className="dk-review-fact"><span>Processing and approval</span><p className="dk-status" data-approval={d.approval_status||"PENDING APPROVAL"} data-processing={d.processing_status||"PROCESSED"}>{d.processing_status||"PROCESSED"} · {d.approval_status||"PENDING APPROVAL"}</p>{d.approval_status==='PENDING APPROVAL'&&d.ai_analysis_complete===false&&<span>{d.manual_review_required&&d.can_approve?'Manual verification available':d.screening_status==='ERROR'||d.screening_status==='INCOMPLETE'?'Review required':'Automatic analysis in progress'}</span>}</div>
    <div className="dk-review-fact"><span>Owner</span><strong>{d.own_upload?'You':'Account '+(d.owner_user_id??'unknown')}</strong></div>

    <div className="dk-review-fact"><span>Category</span><p>{categoryDisplay(d)}</p>{d.approval_status==='PENDING APPROVAL'&&d.screening_assessment?.assessment_source==='LOCAL_EXCERPTS'&&<span>Provisional content-based suggestion</span>}{d.approval_status==='PENDING APPROVAL'&&screenReview[d.version_id]?.category&&<span>Reviewer selection — not yet approved</span>}</div></div>
    {screenReady&&<button type="button" className="dk-button dk-open-review" aria-expanded={opened===(d.version_id||d.id)} onClick={()=>{resetPanels();releaseOriginal();setPreview(null);setOpened(opened===(d.version_id||d.id)?null:(d.version_id||d.id))}}>{opened===(d.version_id||d.id)?'Close details':d.approval_status==='PENDING APPROVAL'?'Review document':'View details'}</button>}
    {(!screenReady||opened===(d.version_id||d.id))&&<>
    <div className="dk-review-notes space-y-1">{d.reviewed_at&&<p className="dk-muted">Reviewed: {d.reviewed_at} · Reviewer ID: {d.reviewed_by}</p>}{d.own_upload&&d.approval_status!=="APPROVED"&&<p className="dk-muted">{selfReady?"Your upload — authorized reviewer approval is permitted and audited.":"Your upload — reviewer self-approval database update required."}</p>}{d.failure_reason&&<p className="dk-muted">{d.failure_reason}</p>}{!d.version_id&&<p className="dk-muted">Original retained in private intake quarantine; preview, permission management and version history are unavailable until a document version is created.</p>}{d.classification==='RESTRICTED'&&<p className="dk-muted">Restricted — not eligible for AI approval.</p>}{d.approval_blocker&&<p className="dk-note">{d.approval_blocker}</p>}{d.review_guidance&&<p className="dk-muted">{d.review_guidance}</p>}</div>
    {screenReady&&d.version_id&&d.classification!=='RESTRICTED'&&<section className="dk-assignment-row dk-review-content space-y-2" aria-label="Document Summary">
      <div className="flex flex-wrap justify-between gap-2"><h3>Document Summary</h3><span className="dk-muted">{analysisComplete(d)?'Generated by DANIA · AI Analysis Completed':d.screening_assessment?.assessment_source==='LOCAL_EXCERPTS'?(['QUEUED','RUNNING'].includes(d.screening_status)?'Extracted content preview · AI confirmation pending':'Extracted content preview · Not an AI assessment'):assessmentAvailable(d)?'Generated by DANIA · Preliminary analysis':'Awaiting reliable evidence'}</span></div>
      {d.approval_status!=='PENDING APPROVAL'&&assessmentAvailable(d)&&<p className="dk-muted">Reference assessment only; recorded reviewer category and decision remain unchanged.</p>}
      {d.screening_assessment?.summary_provisional&&<p className="dk-muted">{d.screening_assessment?.partial_extraction?'Based on '+d.readable_pages+' of '+d.pages+' pages. Unreadable pages were not assessed; inspect the original.':d.screening_assessment?.assessment_source==='LOCAL_EXCERPTS'?'Based on extracted text; AI classification has not been verified.':'Independent agreement was not established; reviewer verification is required.'}</p>}
      {assessmentAvailable(d)&&<p className="dk-muted">{d.screening_assessment?.assessment_source==='LOCAL_EXCERPTS'?'Content-based category suggestion: ':'AI-detected category: '}{categories[d.screening_assessment?.category]?categoryLabel(d.screening_assessment.category):d.review_space==='IRRELEVANT'?'No matching existing category':'No confident existing category'}</p>}
      {d.screening_assessment?.summary?<div className="space-y-2"><strong>Overview</strong><p className="dk-muted whitespace-pre-wrap break-words">{d.screening_assessment.summary}</p>
      {!!d.screening_assessment?.indicators?.length&&<div><strong>Key points</strong><ul className="list-disc pl-5 dk-muted">{d.screening_assessment.indicators.map((x,i)=><li key={i}>{x}</li>)}</ul></div>}
      {d.screening_assessment?.review_relevance&&<div><strong>Relevance to BAWASLU</strong><p className="dk-muted whitespace-pre-wrap">{d.screening_assessment.review_relevance}</p></div>}
      {d.document_nature&&d.document_nature!=='OFFICIAL_CLAIM_UNVERIFIED'&&<p className="dk-muted">Document nature: {d.document_nature.replaceAll('_',' ').toLowerCase()}. Verify authenticity against the original.</p>}
      {d.document_nature==='OFFICIAL_CLAIM_UNVERIFIED'&&<p className="dk-muted">Reviewer attention: the document claims official status, but its authenticity has not been verified.</p>}
      {!!d.screening_assessment?.evidence?.length&&<details className="dk-review-details"><summary>Document excerpts and references</summary>{d.screening_assessment.evidence.map((e,i)=><p key={i} className="dk-muted break-words">{e.locator}: “{e.quote}”</p>)}</details>}
      </div>:<p className="dk-muted">No grounded summary is available yet. Inspect the original document for verification.</p>}
      {d.screening_assessment?.reason&&d.approval_status==='PENDING APPROVAL'&&(!analysisComplete(d)||d.screening_status!=='RELEVANT')&&<p className="dk-muted">{d.screening_assessment.reason}</p>}
      {d.approval_status==='PENDING APPROVAL'&&(assessmentAvailable(d)||d.manual_review_required)&&<div className="dk-fields dk-review-fields"><label>Document category<select aria-label="Document category" value={reviewValue(d).category==='OTHER'&&customCategories.includes(reviewValue(d).category_label)?'custom:'+reviewValue(d).category_label:reviewValue(d).category} onChange={e=>{const val=e.target.value;setScreenReview(old=>({...old,[d.version_id]:{...old[d.version_id],category:val.startsWith('custom:')?'OTHER':val,category_label:val.startsWith('custom:')?val.slice(7):''}}))}}><option value="">Select category</option>{Object.entries(categories).map(([id,label])=><option key={id} value={id}>{label}</option>)}{customCategories.map(label=><option key={label} value={'custom:'+label}>{label}</option>)}<option value="OTHER">Add new category…</option></select></label>
      {reviewValue(d).category==='OTHER'&&<label>New category name<input aria-label="New category name" maxLength={80} value={reviewValue(d).category_label||''} onChange={e=>editScreen(d,'category_label',e.target.value)}/></label>}
      <label>Reviewer remarks<textarea aria-label="Reviewer remarks" maxLength={1000} value={reviewValue(d).reason} onChange={e=>editScreen(d,'reason',e.target.value)}/></label>
      {d.manual_review_required&&<label className="dk-note sm:col-span-2"><input type="checkbox" checked={reviewValue(d).original_verified===true} onChange={e=>editScreen(d,'original_verified',e.target.checked)}/> I inspected the original document, confirmed its BAWASLU relevance and verified the selected category.</label>}
      {!relevanceReady(d)&&<p className="dk-muted">Confirm the category and record verification remarks where required (at least 10 characters).</p>}</div>}
      {d.approval_status==='PENDING APPROVAL'&&<p className="dk-muted">Inspect the original document before recording a decision.</p>}
    </section>}
    <details className="dk-review-details"><summary>Document details</summary><dl><div><dt>Document ID</dt><dd>{d.id}</dd></div><div><dt>Issuer</dt><dd>{d.issuer||"Unspecified"}</dd></div><div><dt>Reference</dt><dd>{d.document_number||"—"}</dd></div></dl></details>
    {d.approval_status==='APPROVED'&&assignmentReady&&d.saved_access_counts&&<div className="dk-assignment-row mt-2"><strong>{d.saved_access_counts.ALL_USERS?'Organization-wide':Object.values(d.saved_access_counts).some(n=>n>0)?'Controlled access':'Private — original uploader only'}</strong><p className="dk-muted">{d.saved_access_counts.USER||0} specific users · {d.saved_access_counts.DEPARTMENT||0} departments · {d.saved_access_counts.REGION||0} regions</p><p className="dk-muted">Saved assignments, not effective account counts. Current eligibility is evaluated separately.</p></div>}
    {d.rejection_reason&&<div className="dk-assignment-row"><strong>Rejection reason</strong><p className="dk-muted">{d.rejection_reason}</p></div>}
    <div className="dk-review-actions"><div className="dk-review-action-group"><span>Original Document</span><div><button className="dk-button" disabled={busy||!d.version_id} onClick={()=>view(d)}><Eye size={15}/> View document</button><button className="dk-button" disabled={busy||!d.version_id} onClick={()=>download(d)}><Download size={15}/> Original file</button>{d.file_format==='PDF'&&<button className="dk-button" disabled={busy||!d.version_id} onClick={()=>originalPreview(d)}><Eye size={15}/> Preview original PDF</button>}</div></div><div className="dk-review-action-group"><span>Reviewer Decision</span><div>{d.version_id&&(d.can_approve===true||d.review_status==='PENDING_REVIEW'||d.approval_status==='PENDING APPROVAL')&&<button className="dk-button dk-primary" disabled={busy||d.can_approve!==true||(d.own_upload&&!selfReady)||!relevanceReady(d)} title={d.approval_blocker||'Approve for institutional use; does not share the document'} onClick={()=>approve(d)}><Check size={15}/> Approve</button>}{d.version_id&&(d.review_status==='PENDING_REVIEW'||d.approval_status==='PENDING APPROVAL')&&<button type="button" className="dk-button" disabled={busy} onClick={()=>{setHistoryTarget(null);setAssignmentTarget(null);setEffectiveTarget(null);setRejectTarget(d.version_id);setRejectReason('')}}>Reject</button>}{d.review_status!=='PENDING_REVIEW'&&d.approval_status!=='PENDING APPROVAL'&&d.can_approve!==true&&<span className="dk-muted">No pending decision</span>}</div></div><div className="dk-review-action-group"><span>Access and audit</span><div>{(!screenReady||d.approval_status==='APPROVED')&&<button type="button" className="dk-button dk-primary" disabled={busy||!d.version_id||d.approval_status!=='APPROVED'} onClick={()=>{setHistoryTarget(null);setRejectTarget(null);setEffectiveTarget(null);setAssignmentTarget(d.version_id)}}>Manage access</button>}{d.version_id&&assignmentReady&&(!screenReady||d.approval_status==='APPROVED')&&<button type="button" className="dk-button" disabled={busy||d.approval_status!=='APPROVED'} onClick={()=>{setHistoryTarget(null);setRejectTarget(null);setAssignmentTarget(null);setEffectiveTarget(d.version_id)}}>Who Can Access</button>}<button type="button" className="dk-button" disabled={busy||!d.version_id} onClick={()=>{setRejectTarget(null);setAssignmentTarget(null);setEffectiveTarget(null);setHistoryTarget(d.version_id)}}>Access History</button></div></div></div>
    {d.version_id&&rejectTarget===d.version_id&&<form className="dk-access-panel w-full space-y-3" onSubmit={event=>reject(event,d)}><h3>Reject document</h3><label className="dk-stack">Rejection reason<textarea required maxLength={1000} value={rejectReason} onChange={event=>setRejectReason(event.target.value)}/></label><p className="dk-muted">This document moves to Rejected Documents and remains unavailable for AI retrieval. The rejection record is retained for audit.</p><div className="flex flex-wrap gap-2"><button type="submit" className="dk-button dk-primary" disabled={busy||!rejectReason.trim()}>Confirm rejection</button><button type="button" className="dk-button" disabled={busy} onClick={()=>setRejectTarget(null)}>Cancel rejection</button></div></form>}
    {d.version_id&&assignmentTarget===d.version_id&&(assignmentReady?<DocumentAccessManager key={d.version_id+token} document={d} token={token} request={request} onClose={()=>setAssignmentTarget(null)} onUnauthorized={err=>fail(err,token)} onChanged={active=>accessChanged(d.version_id,active)}/>:<section className="dk-access-panel w-full space-y-3" aria-label="Document access unavailable"><div className="flex justify-between gap-2 items-start"><div><h3>Document Access Manager</h3><p className="dk-muted">{d.title}</p></div><button type="button" className="dk-button" onClick={()=>setAssignmentTarget(null)}>Close access manager</button></div><p role="status" className="dk-note">Permission management is unavailable until the DANIA assignment database update is installed. The department database update is also required for department-based distribution.</p><p className="dk-muted">Current access remains protected by the backend. No permissions can be saved or changed from this panel. Reviewer approval and valid access permissions are required for distribution.</p><button type="button" className="dk-button" disabled={busy} onClick={()=>perform(t=>load(t,offset))}>Check database readiness</button></section>)}
    {d.version_id&&effectiveTarget===d.version_id&&<EffectiveDocumentAccess key={d.version_id+token} document={d} token={token} request={request} onClose={()=>setEffectiveTarget(null)} onUnauthorized={err=>fail(err,token)}/>}
    {d.version_id&&historyTarget===d.version_id&&<DocumentAccessHistory key={d.version_id+token} document={d} token={token} request={request} onClose={()=>setHistoryTarget(null)} onUnauthorized={err=>fail(err,token)}/>}
    {original?.version_id===d.version_id&&<div className="w-full border-t pt-3 space-y-2"><div className="flex justify-between items-center"><h3>Original PDF preview</h3><button className="dk-button" onClick={releaseOriginal}>Close original preview</button></div><a href={original.url} target="_blank" rel="noopener noreferrer" className="dk-button">Open original PDF in browser</a><iframe title="Original PDF preview" src={original.url} sandbox="" referrerPolicy="no-referrer" className="w-full h-[440px] border rounded-md"/><p className="dk-muted">If the embedded viewer is unavailable, open the original PDF in the browser using the link above.</p></div>}
    {preview?.version_id===d.version_id&&<div className="w-full border-t pt-3 space-y-2"><div className="flex justify-between items-center gap-2"><h3>Extracted document text</h3><button className="dk-button" onClick={()=>setPreview(null)}>Close preview</button></div><p className="dk-muted">Check the original file for formatting, images or content not represented in extraction.</p><div className="max-h-[420px] overflow-auto space-y-3">{!preview.passages.length&&<p className="dk-muted">No indexed passages are available. Use Original File or Preview Original PDF.</p>}{preview.passages.map((p,i)=><div key={i}><p className="dk-muted font-semibold">{p.locator_kind==='PDF_PAGE'?'Page '+p.page:p.section_label||'Passage '+(i+1)}</p><p className="whitespace-pre-wrap break-words">{p.text_content}</p></div>)}</div>{preview.truncated&&<p className="dk-muted">Preview limited; consult original file.</p>}</div>}
    </>}
   </article>)}
   {(offset>0||more)&&<div className="flex gap-2"><button className="dk-button" disabled={busy||offset===0} onClick={()=>perform(t=>load(t,Math.max(0,offset-50)))}>Previous</button><button className="dk-button" disabled={busy||!more} onClick={()=>perform(t=>load(t,offset+50))}>Next</button></div>}
  </section>}
 </main>
}
