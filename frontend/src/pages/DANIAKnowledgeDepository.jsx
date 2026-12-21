import {useEffect,useState,useRef} from 'react';
import {createPortal} from 'react-dom';
import {BookOpen,Upload,Search,Download,ShieldCheck,FileText,RefreshCw,Eye} from 'lucide-react';
import '../components/dania/knowledge.css';
import DANIAReviewer from './DANIAReviewer.jsx';
import {categories,categoryLabel,categoryTranslation,bilingualCategory,legacyCategories} from '../components/dania/documentCategories.js';

const BASE='/api/dania-knowledge';
const token=()=>window.localStorage.getItem('bawaslu_access_token')||'';
async function request(path,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',headers:{Authorization:'Bearer '+token(),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));throw Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');}
 return response;
}
const initial={title:'',issuer:'',document_number:'',document_type:'',version_label:'',effective_date:'',classification:'INTERNAL',previous_version_id:''};
const accessLabels={OWNER:'Original owner',USER:'Individual assignment',REGION:'Regional assignment',DEPARTMENT:'Department assignment',ALL_USERS:'All authorized users'};
export default function DANIAKnowledgeDepository({active=true,onAskDania}){
 const [docs,setDocs]=useState([]),[permissions,setPermissions]=useState(null),[query,setQuery]=useState(''),[searched,setSearched]=useState(''),[offset,setOffset]=useState(0);
 const [loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[hasMore,setHasMore]=useState(false);
 const [form,setForm]=useState(initial),[file,setFile]=useState(null);
 const [showUpload,setShowUpload]=useState(false),[reviewTarget,setReviewTarget]=useState(null);
 const [audit,setAudit]=useState(null);
 const [libraryView,setLibraryView]=useState('all'),[reviewAuthorized,setReviewAuthorized]=useState(false),[manage,setManage]=useState(false);
 const viewRef=useRef('all'),categoryRef=useRef(''),statusRef=useRef('ALL');
 const [statusFilter,setStatusFilter]=useState('ALL'),[previewTarget,setPreviewTarget]=useState(null);
 const previewURL=useRef('');
 const [categoryFilter,setCategoryFilter]=useState('');
 const pendingPopup=useRef(new Set());const [categoryPopup,setCategoryPopup]=useState(null);
 const [reviewForm,setReviewForm]=useState({note:''});
 const seq=useRef(0),fileInput=useRef(null),alive=useRef(true),lastSearch=useRef({q:'',offset:0}),isActive=useRef(active);
 isActive.current=active;
 async function load(q='',start=0,view=viewRef.current,silent=false){
  const ticket=++seq.current,captured=token();if(!silent){setLoading(true);setError('');}
  try{
   const data=await (await request('/documents?'+new URLSearchParams({q,offset:String(start),view,category:categoryRef.current,status:statusRef.current}))).json();
   if(!alive.current||!isActive.current||ticket!==seq.current||captured!==token())return;
   if(!Array.isArray(data.documents))throw Error('Invalid document list');
   setDocs(data.documents.filter(d=>d.review_status!=='REJECTED'&&(statusRef.current==='ALL'||(statusRef.current==='PENDING'?d.review_status==='PENDING_REVIEW':d.review_status==='APPROVED'))));
   const completed=data.documents.find(d=>d.is_owner===true&&pendingPopup.current.has(d.version_id)&&d.ai_analysis_complete===true);
   if(completed){pendingPopup.current.delete(completed.version_id);setCategoryPopup(completed);setNotice('AI analysis completed. Document ready for reviewer confirmation.');}
   setPermissions(data);setHasMore(data.has_more===true);setSearched(q);setOffset(start);lastSearch.current={q,offset:start};
  }catch(e){if(alive.current&&ticket===seq.current){setError(e.message);setDocs([]);setPermissions(null);setHasMore(false);setReviewTarget(null);setAudit(null);}}
  finally{if(alive.current&&ticket===seq.current)setLoading(false);}
 }
 function closePreview(){if(previewURL.current)URL.revokeObjectURL(previewURL.current);previewURL.current='';setPreviewTarget(null)}
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;seq.current++;if(previewURL.current)URL.revokeObjectURL(previewURL.current);previewURL.current=''}},[]);
 // Revalidate current access each time the officer opens the embedded panel.
 useEffect(()=>{if(active)load(lastSearch.current.q,lastSearch.current.offset);else{seq.current++;setLoading(true);setPermissions(null);setDocs([]);setHasMore(false);setReviewTarget(null);setAudit(null);closePreview();setManage(false);}},[active]);
 useEffect(()=>{
  if(!active){setReviewAuthorized(false);return}
  let current=true;let generation=0;
  async function check(){
   const captured=token(),g=++generation;
   if(!captured){setReviewAuthorized(false);setManage(false);return}
   try{const result=await(await request('/reviewer/access')).json();if(current&&g===generation&&captured===token())setReviewAuthorized(result.authorized===true)}
   catch{if(current&&g===generation){setReviewAuthorized(false);setManage(false)}}
  }
  const changed=event=>{if(event.key==='bawaslu_access_token'||event.key===null){setReviewAuthorized(false);setManage(false);setDocs([]);setAudit(null);closePreview();pendingPopup.current.clear();setCategoryPopup(null);check();load('',0)}};
  check();window.addEventListener('focus',check);window.addEventListener('storage',changed);
  return()=>{current=false;generation++;window.removeEventListener('focus',check);window.removeEventListener('storage',changed)};
 },[active]);
 function changeView(view){viewRef.current=view;setLibraryView(view);setAudit(null);closePreview();load(query.trim(),0,view)}
 function changeStatus(status){statusRef.current=status;setStatusFilter(status);closePreview();load(query.trim(),0)}
 function clearFilters(){setQuery('');setCategoryFilter('');categoryRef.current='';viewRef.current='all';setLibraryView('all');statusRef.current='ALL';setStatusFilter('ALL');closePreview();load('',0,'all')}
 function closeManagement(){setManage(false);load(searched,offset)}
 // Refresh the authoritative owner-scoped records after a separate reviewer tab commits approval.
 useEffect(()=>{if(!active)return;const refresh=()=>{if(alive.current&&isActive.current&&!document.hidden)load(lastSearch.current.q,lastSearch.current.offset)};const changed=event=>{if(event.key==="dania-knowledge-review-changed")refresh()};window.addEventListener("focus",refresh);window.addEventListener("storage",changed);document.addEventListener("visibilitychange",refresh);return()=>{window.removeEventListener("focus",refresh);window.removeEventListener("storage",changed);document.removeEventListener("visibilitychange",refresh)}},[active]);
 useEffect(()=>{if(!active||manage||busy||loading||showUpload||audit||reviewTarget||previewTarget||permissions?.screening_ready!==true)return;const timer=setInterval(()=>load(lastSearch.current.q,lastSearch.current.offset,viewRef.current,true),12000);return()=>clearInterval(timer)},[active,manage,busy,loading,showUpload,audit,reviewTarget,previewTarget,permissions?.screening_ready]);
 function field(name,value){setForm(f=>({...f,[name]:value}));}
 function startRevision(doc){setForm({...initial,title:doc.title,issuer:doc.issuer,document_number:doc.document_number||'',document_type:doc.document_type,classification:doc.classification||'INTERNAL',previous_version_id:doc.version_id});setFile(null);if(fileInput.current)fileInput.current.value='';setShowUpload(true);}
 async function showAudit(doc){
  if(busy)return;setBusy(true);setError('');setAudit(null);
  try{const data=await (await request('/versions/'+encodeURIComponent(doc.version_id)+'/audit')).json();if(alive.current&&isActive.current)setAudit({title:doc.title,version:doc.version_label,events:data.events||[]})}
  catch(e){if(alive.current&&isActive.current)setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 async function approve(doc){
  if(busy||loading||!doc.can_review||doc.review_status!=='PENDING_REVIEW')return;
  setBusy(true);setError('');setNotice('');
  try{
   const data=await (await request('/versions/'+encodeURIComponent(doc.version_id)+'/approve',{method:'POST'})).json();
   if(!alive.current||!isActive.current)return;
   setNotice(data.ai_processing_allowed?'Approved · AI processing allowed':'Approved · AI processing not allowed under classification rules');setAudit(null);await load(searched,offset);
  }catch(e){if(alive.current&&isActive.current)setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 function startReview(doc){setReviewTarget(doc);setReviewForm({note:''});}
 async function review(e){
  e.preventDefault();if(!reviewTarget||busy)return;setBusy(true);setError('');setNotice('');
  try{
   const data=await (await request('/versions/'+encodeURIComponent(reviewTarget.version_id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decision:'WITHDRAW',note:reviewForm.note})})).json();
   if(!alive.current)return;setNotice('Review recorded: '+data.review_status);setReviewTarget(null);setAudit(null);if(isActive.current)await load(searched,offset);
  }catch(e){if(alive.current)setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 async function upload(e){
  e.preventDefault();if(busy||!file||!permissions?.can_upload||permissions?.screening_ready===false)return;
  setBusy(true);setError('');setNotice('');
  try{
   const payload=new FormData();payload.append('file',file);
   for(const [k,v] of Object.entries(form))if(k!=='document_type')payload.append(k,v);
   const result=await (await request('/upload',{method:'POST',body:payload})).json();
   if(!alive.current)return;
   if(result.version_id)pendingPopup.current.add(result.version_id);
   setNotice('Document uploaded. DANIA will prepare the category and summary before submitting it for review.');
   setForm(initial);setFile(null);if(fileInput.current)fileInput.current.value='';setShowUpload(false);setQuery('');setCategoryFilter('');categoryRef.current='';viewRef.current='all';setLibraryView('all');statusRef.current='PENDING';setStatusFilter('PENDING');lastSearch.current={q:'',offset:0};if(isActive.current)await load('',0,'all');
  }catch(e){if(alive.current)setError(e.message);}
  finally{if(alive.current)setBusy(false);}
 }
 async function download(doc){
  if(busy)return;setBusy(true);setError('');
  try{
   const res=await request('/versions/'+encodeURIComponent(doc.version_id)+'/download');
   const url=URL.createObjectURL(await res.blob());const a=document.createElement('a');a.href=url;a.download=doc.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){if(alive.current)setError(e.message);}finally{if(alive.current)setBusy(false);}
 }
 async function preview(doc){
  if(busy||loading)return;closePreview();setBusy(true);setError('');const captured=token();
  try{
   let url='';
   if((doc.file_format||'PDF')==='PDF'){
    const res=await request('/versions/'+encodeURIComponent(doc.version_id)+'/download');
    const blob=await res.blob();if(!alive.current||!isActive.current||captured!==token())return;
    if(blob.type!=='application/pdf')throw Error('PDF preview unavailable. Use Original file to download.');
    url=URL.createObjectURL(blob);previewURL.current=url;
   }
   if(alive.current&&isActive.current&&captured===token())setPreviewTarget({doc,url});
  }catch(e){if(alive.current&&isActive.current&&captured===token())setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 function docCategory(doc){return doc.category_label||(doc.document_type&&doc.document_type!=='OTHER'?categoryLabel(doc.document_type):doc.ai_analysis_complete?'Other document':'Awaiting classification')}
 const reviewerHeader=active&&reviewAuthorized?document.getElementById('dania-reviewer-header-slot'):null;
 const reviewerEntry=active&&reviewAuthorized?<button type="button" aria-label="Reviewer Management" title="Reviewer Management" className={reviewerHeader?'intel-ghost !text-[#802536] shrink-0':'dk-button'} onClick={()=>{closePreview();setManage(true)}}><ShieldCheck size={16}/><span className={reviewerHeader?'hidden sm:inline whitespace-nowrap':'whitespace-nowrap'}>Reviewer Management</span></button>:null;
 if(manage&&active&&reviewAuthorized)return <DANIAReviewer onClose={closeManagement}/>;
 return <section aria-label="BAWASLU Knowledge Depository" data-i18n-exempt="true" className="dania-knowledge max-w-6xl mx-auto space-y-4">
  {reviewerHeader&&reviewerEntry&&createPortal(reviewerEntry,reviewerHeader)}
  <header className="dk-header"><div className="flex items-start gap-3"><BookOpen size={28} className="shrink-0"/><div><h1>BAWASLU Knowledge Depository</h1><p>Institutional documents · Built into DANIA AI</p></div></div>
   <div className="flex flex-wrap gap-2 items-center">
    {!reviewerHeader&&reviewerEntry}
    {permissions?.can_upload&&<button type="button" className="dk-button dk-primary" disabled={busy||loading} onClick={()=>{setForm(initial);setFile(null);if(fileInput.current)fileInput.current.value="";setShowUpload(v=>!v)}} aria-expanded={showUpload}><Upload size={17}/> Upload document</button>}
   </div>
  </header>
  <div className="dk-note"><ShieldCheck size={19} className="shrink-0"/><div><strong>Secure document intake</strong><p>Choose a file. DANIA analyses its content and determines the category automatically. Reviewer approval is required before Ask DANIA becomes available, including for your own uploads.</p></div></div>
  {!permissions?.reviewer_workflow&&permissions?.private_mode&&!permissions?.qa_auto_requested&&!permissions?.system_auto_approval&&permissions?.system_auto_reason&&<p className="dk-note">{permissions.system_auto_reason}</p>}
  {permissions?.qa_auto_requested&&!permissions?.qa_auto_approval&&permissions?.qa_auto_reason&&<p className="dk-note">{permissions.qa_auto_reason}</p>}
  {permissions?.storage_enabled===false&&<p className="dk-note">Private file storage is not enabled. New uploads are paused; existing database-backed documents remain available within your permissions.</p>}
  {permissions?.screening_ready===false&&<p className="dk-note">The DANIA screening database update is required. Authorized users can open the upload form, but submission and approval are paused until the update is installed. Refresh after the database update.</p>}
  {error&&<p role="alert" className="dk-error">{error}</p>}
  {notice&&<p role="status" className="dk-success">{notice}</p>}
  {categoryPopup&&<section role="dialog" aria-label="Document category detected" className="dk-card dk-category-popup space-y-2"><h2>Document analysed</h2><p>{categoryPopup.title}</p><div className="dk-category-display"><span>Detected category</span><p>{docCategory(categoryPopup)}</p><p className="dk-category-translation" lang="id">{categoryTranslation(categoryPopup.document_type)}</p></div>{categoryPopup.document_summary&&<div><strong>Document Summary</strong><p className="whitespace-pre-wrap break-words">{categoryPopup.document_summary}</p></div>}{categoryPopup.document_nature&&<p className="dk-muted">Document nature: {categoryPopup.document_nature.replaceAll('_',' ').toLowerCase()}</p>}<p className="dk-muted">Pending review. Ask DANIA and sharing require reviewer approval.</p><div className="flex flex-wrap gap-2">{categoryPopup.review_status==='APPROVED'&&categoryPopup.can_ask_dania&&onAskDania&&<button type="button" className="dk-button dk-primary" onClick={()=>{if(onAskDania(categoryPopup))setCategoryPopup(null)}}>Ask DANIA</button>}<button type="button" className="dk-button" onClick={()=>setCategoryPopup(null)}>Done</button></div></section>}
  {previewTarget&&<section role="dialog" aria-label="Document preview" className="dk-card space-y-3"><div className="flex justify-between gap-2 items-start"><div><h2>{previewTarget.doc.title}</h2><p className="dk-muted">{previewTarget.doc.filename} · {docCategory(previewTarget.doc)}</p></div><button type="button" className="dk-button" onClick={closePreview}>Close preview</button></div>{previewTarget.url?<><iframe title="Original PDF preview" src={previewTarget.url} sandbox="" referrerPolicy="no-referrer" className="w-full h-[440px] border rounded-md"/><a className="dk-button" href={previewTarget.url} target="_blank" rel="noopener noreferrer">Open original PDF in browser</a></>:<p className="dk-muted">Download the original file to review its full contents.</p>}<button type="button" className="dk-button" disabled={busy} onClick={()=>download(previewTarget.doc)}>Original file</button></section>}
  {audit&&<section aria-label="Document audit history" className="dk-card space-y-2"><div className="flex justify-between gap-2"><h2>Audit history: {audit.title} · {audit.version}</h2><button type="button" className="dk-button" onClick={()=>setAudit(null)}>Close audit</button></div>{audit.events.map((e,i)=><p key={i} className="dk-muted">{e.created_at} · {e.action} {e.actor_user_id!=null?' · Reviewer/account ID '+e.actor_user_id:''} {e.note?' · '+e.note:''}</p>)}</section>}
  {reviewTarget&&<form className="dk-card space-y-3" onSubmit={review} aria-label="Withdraw document version"><h2>Withdraw {reviewTarget.title} · {reviewTarget.version_label}</h2><label className="dk-fields">Withdrawal reason<input required maxLength={1000} value={reviewForm.note} onChange={e=>setReviewForm({note:e.target.value})}/></label><div className="flex gap-2"><button type="submit" disabled={busy} className="dk-button dk-primary">Withdraw version</button><button type="button" className="dk-button" onClick={()=>setReviewTarget(null)} disabled={busy}>Cancel</button></div></form>}
  {showUpload&&<form hidden={loading||!permissions?.can_upload} className="dk-card space-y-3" onSubmit={upload}>
   <div><h2>{form.previous_version_id?'Upload revised version':'Upload institutional document'}</h2><p className="dk-muted">Assigned scope: {permissions?.upload_scope||'Verifying access'}. PDF, DOCX, XLSX and UTF-8 CSV, up to 5 MB. PDF: 80 pages; tables: 5,000 rows / 50,000 cells. AI screening follows authorized processing policy. Word body text and tables only; Excel visible sheets only. Formula expressions are indexed, not calculated.</p></div>
   <div className="dk-fields"><label className="sm:col-span-2">Choose File<input ref={fileInput} required type="file" accept=".pdf,.docx,.xlsx,.csv" onChange={e=>setFile(e.target.files?.[0]||null)}/></label><p className="dk-note sm:col-span-2">AI document screening and category assignment run automatically after upload.</p></div>
   <details open={form.previous_version_id?true:undefined}><summary className="cursor-pointer font-semibold">Additional document details (optional)</summary><div className="dk-fields mt-2">
    <label>Document title (optional)<input maxLength={240} value={form.title} onChange={e=>field('title',e.target.value)}/></label>
    <label>Issuing authority (optional)<input maxLength={220} value={form.issuer} onChange={e=>field('issuer',e.target.value)}/></label>
    <label>Document number (optional)<input maxLength={120} value={form.document_number} onChange={e=>field('document_number',e.target.value)}/></label>
    <label>Classification<select value={form.classification} disabled={!!form.previous_version_id} onChange={e=>field('classification',e.target.value)}><option value="INTERNAL">Internal</option><option value="PUBLIC_REFERENCE">Public reference</option><option value="RESTRICTED">Restricted — no AI</option></select></label>
    <label>Recorded version (optional)<input maxLength={120} value={form.version_label} onChange={e=>field('version_label',e.target.value)} placeholder="e.g. 2026 revision"/></label>
    <label>Effective date (unverified, optional)<input type="date" value={form.effective_date} onChange={e=>field('effective_date',e.target.value)}/></label>
   </div></details>
   
   <div className="flex flex-wrap gap-2"><button className="dk-button dk-primary" disabled={busy||!file||permissions?.screening_ready===false} type="submit">{busy?'Saving…':'Upload'}</button><button className="dk-button" type="button" disabled={busy} onClick={()=>setShowUpload(false)}>Cancel</button></div>
  </form>}
  <section className="dk-card space-y-3" aria-label="Knowledge documents">
   <div className="flex flex-wrap gap-2 items-center justify-between"><div><h2>Institutional documents</h2><p className="dk-muted">Upload, find and use approved institutional documents. Only documents you can access are shown.</p></div><button type="button" className="dk-button" disabled={busy||loading} onClick={()=>load(searched,offset)}><RefreshCw size={15}/> Refresh</button></div>
   <div className="dk-library-tabs" aria-label="Document status">{[['ALL','All Documents'],['APPROVED','Approved'],['PENDING','Pending Review']].map(([id,label])=><button key={id} type="button" className="dk-button" aria-pressed={statusFilter===id} onClick={()=>changeStatus(id)}>{label}</button>)}</div>
   <form className="dk-library-filters" onSubmit={e=>{e.preventDefault();load(query.trim(),0)}}><label className="dk-filter-field"><span>Search documents</span><span className="dk-search"><Search size={16}/><input aria-label="Search documents" placeholder="Search name, ID or owner…" maxLength={200} value={query} onChange={e=>setQuery(e.target.value)}/></span></label><label className="dk-filter-field"><span>Document Categories</span><select aria-label="Document category filter" value={categoryFilter} onChange={e=>{categoryRef.current=e.target.value;setCategoryFilter(e.target.value);load(query.trim(),0)}}><option value="">All Categories</option>{Object.keys(categories).map(v=><option key={v} value={v}>{bilingualCategory(v)}</option>)}<optgroup label="Existing categories">{Object.entries(legacyCategories).map(([v,label])=><option key={v} value={v}>{label}</option>)}</optgroup></select></label><label className="dk-filter-field"><span>Owned By</span><select aria-label="Owned By" value={libraryView} onChange={e=>changeView(e.target.value)}><option value="all">All authorized documents</option><option value="mine">Owned by me</option><option value="assigned">Shared with me</option></select></label><div className="dk-filter-buttons"><button type="submit" className="dk-button" disabled={loading||busy}>Search</button><button type="button" className="dk-button" disabled={loading||busy} onClick={clearFilters}>Clear filters</button></div></form>
   {loading?<p role="status" className="dk-muted">Loading documents…</p>:!permissions?<p className="dk-muted">Document list could not be loaded. Use Refresh to retry.</p>:docs.length===0?<p className="dk-muted">No accessible matching documents.</p>:<div className="dk-list dk-library-table"><div className="dk-library-tablehead" aria-hidden="true">{['Document','Category','Owned By','Uploaded','Status','Actions'].map(label=><span key={label}>{label}</span>)}</div>{docs.map(doc=><article key={doc.version_id} className="dk-document dk-library-row">
    <div className="dk-file-cell"><div className="dk-library-file"><FileText size={21} className="shrink-0 text-[#801b24] mt-1"/><div className="min-w-0"><h3>{doc.title}</h3><p className="dk-muted dk-file-id">{doc.id} · {doc.file_format||'PDF'}</p></div></div>
      <details data-testid="dk-document-details" className="dk-muted"><summary className="cursor-pointer font-semibold text-[#802536] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#bc641e]">Document details</summary><div className="mt-2 space-y-1 break-words">
       {Array.isArray(doc.access_paths)&&doc.access_paths.length>0&&<p className="dk-muted">Access via: {doc.access_paths.map(p=>accessLabels[p]).filter(Boolean).join(' · ')}</p>}<p className="dk-muted">Document Name: {doc.filename}</p><p className="dk-muted">Uploaded Date: {String(doc.uploaded_at||doc.created_at||"").slice(0,10)||"—"}</p><p className="dk-muted break-all">Document ID: {doc.id}{doc.document_number?' · Reference: '+doc.document_number:''}</p><p className="dk-muted">{doc.issuer} · {doc.scope}{doc.province_code?' / '+doc.province_code:''}{doc.regency_city_code?' / '+doc.regency_city_code:''}</p>
     <p className="dk-muted">Version {doc.version_label} · {doc.file_format||'PDF'} · {(doc.file_format||'PDF')==='PDF'?doc.readable_pages+'/'+doc.pages+' readable pages':'Section / row references'} · {doc.indexed_chunks} indexed passages</p>
     <p className="dk-muted">{['LEGACY_DATABASE','DATABASE'].includes(doc.storage_backend)?'Private DANIA database':doc.storage_backend==='PRIVATE_BUCKET'?'Private Storage':''}</p>
     {doc.classification&&<p className="dk-muted">Classification: {doc.classification} </p>}
     {!permissions?.reviewer_workflow&&['AUTO_QA','SYSTEM_AUTO'].includes(doc.approval_method)&&<p className="dk-muted">Automatically approved · {doc.processed_at} · {doc.validation_results?.policy}</p>}
     {!permissions?.reviewer_workflow&&['AUTO_QA','SYSTEM_AUTO'].includes(doc.approval_method)&&<details className="dk-muted"><summary>Validation results</summary>{Object.entries(doc.validation_results||{}).map(([key,value])=><p key={key}>{key}: {String(value)}</p>)}</details>}
     {doc.reviewed_at&&<p className="dk-muted">Reviewed: {doc.reviewed_at} · Reviewer account ID: {doc.reviewed_by}</p>}
      </div></details>
     {(doc.file_format||'PDF')==='PDF'&&doc.readable_pages<doc.pages&&<p className="dk-muted">Some pages have no extractable text. Full extraction is required for approval.</p>}</div>
    <div className="dk-category-display" aria-label="Document category"><p>{docCategory(doc)}</p><p className="dk-category-translation" lang="id">{categoryTranslation(doc.document_type)}</p></div>
    <div className="dk-owner-cell"><p className="dk-muted">Owned By: {doc.is_owner?"You":doc.owner_name||"Account "+(doc.owner_user_id??"unknown")}</p><p className="dk-access">{doc.is_owner===false?'Assigned to you':doc.is_owner===true?'Owned by you':'Authorized document'}</p></div>
    <div className="dk-date-cell dk-muted">{String(doc.uploaded_at||doc.created_at||'').slice(0,10)||'—'}</div>
    <div className="dk-status-cell"><p className="dk-status" data-approval={doc.review_status}>{doc.review_status==='PENDING_REVIEW'&&doc.ai_analysis_complete===false?'DOCUMENT PREPARATION':doc.review_status.replaceAll('_',' ')} · {doc.review_status==='APPROVED'&&doc.ai_processing_allowed?'AI processing allowed':'AI processing not allowed'}</p>{doc.screening_status&&doc.review_status==='PENDING_REVIEW'&&<p className="dk-muted">{doc.ai_analysis_complete?'Awaiting reviewer confirmation':'Preparing category and summary'}</p>}</div>
    <div className="dk-library-actions"><div className="flex flex-wrap gap-2 items-center">
    {onAskDania&&<button type="button" className="dk-button dk-primary" disabled={busy||loading||doc.can_ask_dania!==true||doc.review_status!=='APPROVED'} aria-label={'Ask DANIA about '+doc.title} onClick={()=>{if(!onAskDania(doc))setNotice('Document handoff was not completed. Finish any active chat request or keep your existing draft.')}}>Ask DANIA</button>}
    <button type="button" className="dk-button" disabled={busy||loading} aria-label={'View '+doc.title} onClick={()=>preview(doc)}><Eye size={15}/> View</button>
    <button type="button" className="dk-button" disabled={busy||loading} aria-label={'Download '+doc.title} onClick={()=>download(doc)}><Download size={15}/> Original file</button>
    {!permissions?.private_mode&&!permissions?.qa_auto_approval&&doc.can_review&&doc.review_status==='PENDING_REVIEW'&&<button type="button" className="dk-button dk-primary" disabled={busy||loading} onClick={()=>approve(doc)}>Approve</button>}
    {!permissions?.private_mode&&!permissions?.qa_auto_approval&&doc.can_review&&['APPROVED','SUPERSEDED'].includes(doc.review_status)&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>startReview(doc)}>Withdraw version</button>}
    {(doc.is_owner!==false&&(permissions?.private_mode||permissions?.qa_auto_approval||doc.can_review||doc.can_revise))&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>showAudit(doc)}>Audit history</button>}
    {!permissions?.private_mode&&!permissions?.qa_auto_approval&&doc.can_revise&&permissions?.can_upload&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>startRevision(doc)}>Upload revision</button>}
    </div>

    </div>
   </article>)}</div>}
   {!loading&&permissions&&<p className="dk-muted" role="status">{docs.length} document{docs.length===1?'':'s'}{hasMore?' on this page':''}. Only authorized documents are displayed.</p>}
   {(offset>0||hasMore)&&<div className="flex gap-2 items-center"><button type="button" disabled={loading||offset===0} className="dk-button" onClick={()=>load(searched,Math.max(0,offset-50))}>Previous</button><span className="dk-muted">Page {Math.floor(offset/50)+1}</span><button type="button" disabled={loading||!hasMore} className="dk-button" onClick={()=>load(searched,offset+50)}>Next</button></div>}
  </section>
 </section>
}
