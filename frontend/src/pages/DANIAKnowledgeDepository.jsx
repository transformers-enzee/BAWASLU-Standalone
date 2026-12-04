import {useEffect,useState,useRef} from 'react';
import {BookOpen,Upload,Search,Download,ShieldCheck,Sparkles,FileText,RefreshCw} from 'lucide-react';
import '../components/dania/knowledge.css';
import DANIAUnifiedResearch from '../components/dania/DANIAUnifiedResearch.jsx';

const BASE='/api/dania-knowledge';
const token=()=>window.localStorage.getItem('bawaslu_access_token')||'';
async function request(path,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',headers:{Authorization:'Bearer '+token(),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));throw Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');}
 return response;
}
const initial={title:'',issuer:'',document_number:'',document_type:'OTHER',version_label:'',effective_date:'',classification:'INTERNAL',previous_version_id:''};
const labels={REGULATION:'Regulation',SOP:'SOP',GUIDANCE:'Guidance',REPORT:'Report',REPORT_TEMPLATE:'Report template',OTHER:'Other'};
export default function DANIAKnowledgeDepository({active=true}){
 const [docs,setDocs]=useState([]),[permissions,setPermissions]=useState(null),[query,setQuery]=useState(''),[searched,setSearched]=useState(''),[offset,setOffset]=useState(0);
 const [loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[hasMore,setHasMore]=useState(false);
 const [form,setForm]=useState(initial),[file,setFile]=useState(null);
 const [showUpload,setShowUpload]=useState(false),[assistantOpen,setAssistantOpen]=useState(false),[selected,setSelected]=useState([]),[reviewTarget,setReviewTarget]=useState(null);
 const [audit,setAudit]=useState(null);
 const [reviewForm,setReviewForm]=useState({decision:'APPROVE',note:'',rank:'',consent:false,effective_date:'',expires_on:''});
 const seq=useRef(0),fileInput=useRef(null),alive=useRef(true),lastSearch=useRef({q:'',offset:0}),isActive=useRef(active);
 isActive.current=active;
 async function load(q='',start=0){
  const ticket=++seq.current;setLoading(true);setError('');
  try{
   const data=await (await request('/documents?'+new URLSearchParams({q,offset:String(start)}))).json();
   if(!alive.current||!isActive.current||ticket!==seq.current)return;
   if(!Array.isArray(data.documents))throw Error('Invalid document list');
   setDocs(data.documents);setPermissions(data);setHasMore(data.has_more===true);setSearched(q);setOffset(start);lastSearch.current={q,offset:start};
  }catch(e){if(alive.current&&ticket===seq.current){setError(e.message);setDocs([]);setPermissions(null);setHasMore(false);setSelected([]);setAssistantOpen(false);setReviewTarget(null);setAudit(null);}}
  finally{if(alive.current&&ticket===seq.current)setLoading(false);}
 }
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;seq.current++}},[]);
 // Revalidate current access each time the officer opens the embedded panel.
 useEffect(()=>{if(active)load(lastSearch.current.q,lastSearch.current.offset);else{seq.current++;setLoading(true);setPermissions(null);setDocs([]);setHasMore(false);setSelected([]);setAssistantOpen(false);setReviewTarget(null);setAudit(null);}},[active]);
 function field(name,value){setForm(f=>({...f,[name]:value}));}
 function selectVersion(doc){setSelected(old=>old.some(v=>v.version_id===doc.version_id)?old.filter(v=>v.version_id!==doc.version_id):old.length<5?[...old,doc]:old);}
 function startRevision(doc){setForm({...initial,title:doc.title,issuer:doc.issuer,document_number:doc.document_number||'',document_type:doc.document_type,classification:doc.classification||'INTERNAL',previous_version_id:doc.version_id});setFile(null);if(fileInput.current)fileInput.current.value='';setShowUpload(true);}
 async function showAudit(doc){
  if(busy)return;setBusy(true);setError('');setAudit(null);
  try{const data=await (await request('/versions/'+encodeURIComponent(doc.version_id)+'/audit')).json();if(alive.current&&isActive.current)setAudit({title:doc.title,version:doc.version_label,events:data.events||[]})}
  catch(e){if(alive.current&&isActive.current)setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 function startReview(doc){setReviewTarget(doc);setReviewForm({decision:doc.review_status==='PENDING_REVIEW'?'APPROVE':'WITHDRAW',note:'',rank:'',consent:false,effective_date:doc.effective_date||'',expires_on:doc.expires_on||''});}
 async function review(e){
  e.preventDefault();if(!reviewTarget||busy)return;setBusy(true);setError('');setNotice('');
  try{
   const data=await (await request('/versions/'+encodeURIComponent(reviewTarget.version_id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decision:reviewForm.decision,note:reviewForm.note,authority_rank:Number(reviewForm.rank),ai_processing_allowed:reviewForm.consent,effective_date:reviewForm.effective_date,expires_on:reviewForm.expires_on})})).json();
   if(!alive.current)return;setNotice('Review recorded: '+data.review_status);setReviewTarget(null);setSelected([]);setAssistantOpen(false);setAudit(null);if(isActive.current)await load(searched,offset);
  }catch(e){if(alive.current)setError(e.message)}finally{if(alive.current)setBusy(false)}
 }
 async function upload(e){
  e.preventDefault();if(busy||!file||!permissions?.can_upload)return;
  setBusy(true);setError('');setNotice('');
  try{
   const payload=new FormData();payload.append('file',file);
   for(const [k,v] of Object.entries(form))payload.append(k,v);
   const result=await (await request('/upload',{method:'POST',body:payload})).json();
   if(!alive.current)return;
   setNotice('Uploaded and indexed '+result.indexed_chunks+' passages. Pending review; not available to AI.');
   setForm(initial);setFile(null);if(fileInput.current)fileInput.current.value='';setShowUpload(false);setQuery('');lastSearch.current={q:'',offset:0};if(isActive.current)await load('',0);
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
 return <section aria-label="BAWASLU Knowledge Depository" data-i18n-exempt="true" className="dania-knowledge max-w-6xl mx-auto space-y-4">
  <header className="dk-header"><div className="flex items-start gap-3"><BookOpen size={28} className="shrink-0"/><div><h1>BAWASLU Knowledge Depository</h1><p>Institutional documents · Built into DANIA AI</p></div></div>
   <div className="flex flex-wrap gap-2 items-center">
    <button type="button" disabled={!permissions?.assistant_ready||loading} aria-expanded={assistantOpen} onClick={()=>setAssistantOpen(v=>!v)} className="dk-button dk-assistant"><Sparkles size={17}/> BAWASLU Knowledge Assistant {!permissions?.assistant_ready&&<span className="dk-small">Requires administrator activation</span>}</button>
    {permissions?.can_upload&&<button type="button" className="dk-button dk-primary" disabled={busy||loading} onClick={()=>{setForm(initial);setFile(null);if(fileInput.current)fileInput.current.value="";setShowUpload(v=>!v)}} aria-expanded={showUpload}><Upload size={17}/> Upload document</button>}
   </div>
  </header>
  <div className="dk-note"><ShieldCheck size={19} className="shrink-0"/><div><strong>D3.2 — Secure document intake</strong><p>Original files are kept in the authorized private DANIA backend and indexed in the database. New uploads remain pending review and cannot be used by any AI assistant. An independent authorized reviewer must approve applicable versions and explicitly permit AI processing. Restricted files are never processed by AI.</p></div></div>
  {permissions?.storage_enabled===false&&<p className="dk-note">Private file storage is not enabled. New uploads are paused; existing database-backed documents remain available within your permissions.</p>}
  {error&&<p role="alert" className="dk-error">{error}</p>}
  {notice&&<p role="status" className="dk-success">{notice}</p>}
  {assistantOpen&&permissions?.assistant_ready&&<DANIAUnifiedResearch key={selected.map(v=>v.version_id).join(',')} active={active} defaultMode="DOCUMENTS_ONLY" selectedVersions={selected} onClose={()=>setAssistantOpen(false)}/>}
  {audit&&<section aria-label="Document audit history" className="dk-card space-y-2"><div className="flex justify-between gap-2"><h2>Audit history: {audit.title} · {audit.version}</h2><button type="button" className="dk-button" onClick={()=>setAudit(null)}>Close audit</button></div>{audit.events.map((e,i)=><p key={i} className="dk-muted">{e.created_at} · {e.action} {e.note?' · '+e.note:''}</p>)}</section>}
  {reviewTarget&&<form className="dk-card space-y-3" onSubmit={review} aria-label="Document review"><h2>Review {reviewTarget.title} · {reviewTarget.version_label}</h2><p className="dk-muted">Review the original document and verify authority, applicable date, classification and processing permission before approval.</p><div className="dk-fields"><label>Review decision<select value={reviewForm.decision} onChange={e=>setReviewForm(f=>({...f,decision:e.target.value,consent:false}))}>{reviewTarget.review_status==='PENDING_REVIEW'?<><option value="APPROVE">Approve</option><option value="REJECT">Reject</option></>:<option value="WITHDRAW">Withdraw</option>}</select></label>{reviewForm.decision==='APPROVE'&&<><label>Reviewer-assigned authority priority (1 highest)<select required value={reviewForm.rank} onChange={e=>setReviewForm(f=>({...f,rank:e.target.value}))}><option value="">Choose verified priority</option>{[1,2,3,4,5,6,7].map(n=><option key={n} value={n}>{n}</option>)}</select></label><label>Verified effective date<input type="date" required={reviewTarget.document_type==='REGULATION'} value={reviewForm.effective_date} onChange={e=>setReviewForm(f=>({...f,effective_date:e.target.value}))}/></label><label>Expiry date (optional)<input type="date" value={reviewForm.expires_on} onChange={e=>setReviewForm(f=>({...f,expires_on:e.target.value}))}/></label><label className="sm:col-span-2"><span><input type="checkbox" disabled={reviewTarget.classification==='RESTRICTED'} checked={reviewForm.consent} onChange={e=>setReviewForm(f=>({...f,consent:e.target.checked}))}/> Explicitly authorize this version for configured AI model processing (not public search)</span></label></>}<label className="sm:col-span-2">Review reason<input required maxLength={1000} value={reviewForm.note} onChange={e=>setReviewForm(f=>({...f,note:e.target.value}))}/></label></div><div className="flex gap-2"><button type="submit" disabled={busy} className="dk-button dk-primary">Record review decision</button><button type="button" className="dk-button" onClick={()=>setReviewTarget(null)} disabled={busy}>Cancel review</button></div></form>}
  {showUpload&&<form hidden={loading||!permissions?.can_upload} className="dk-card space-y-3" onSubmit={upload}>
   <div><h2>{form.previous_version_id?'Upload revised version':'Upload institutional document'}</h2><p className="dk-muted">Assigned scope: {permissions?.upload_scope||'Verifying access'}. PDF, DOCX, XLSX and UTF-8 CSV, up to 5 MB. PDF: 80 pages; tables: 5,000 rows / 50,000 cells. No OCR or external AI calls. Word body text and tables only; Excel visible sheets only. Formula expressions are indexed, not calculated.</p></div>
   <div className="dk-fields">
    <label>Document title (optional)<input maxLength={240} value={form.title} onChange={e=>field('title',e.target.value)}/></label>
    <label>Issuing authority (optional)<input maxLength={220} value={form.issuer} onChange={e=>field('issuer',e.target.value)}/></label>
    <label>Document type<select value={form.document_type} onChange={e=>field('document_type',e.target.value)}>{Object.entries(labels).map(([v,label])=><option key={v} value={v}>{label}</option>)}</select></label>
    <label>Document number (optional)<input maxLength={120} value={form.document_number} onChange={e=>field('document_number',e.target.value)}/></label>
    <label>Classification<select value={form.classification} disabled={!!form.previous_version_id} onChange={e=>field('classification',e.target.value)}><option value="INTERNAL">Internal</option><option value="PUBLIC_REFERENCE">Public reference</option><option value="RESTRICTED">Restricted — no AI</option></select></label>
    <label>Recorded version (optional)<input maxLength={120} value={form.version_label} onChange={e=>field('version_label',e.target.value)} placeholder="e.g. 2026 revision"/></label>
    <label>Effective date (unverified, optional)<input type="date" value={form.effective_date} onChange={e=>field('effective_date',e.target.value)}/></label>
    <label className="sm:col-span-2">Document file<input ref={fileInput} required type="file" accept=".pdf,.docx,.xlsx,.csv" onChange={e=>setFile(e.target.files?.[0]||null)}/></label>
   </div>
   <div className="flex flex-wrap gap-2"><button className="dk-button dk-primary" disabled={busy||!file} type="submit">{busy?'Saving…':'Upload & index document'}</button><button className="dk-button" type="button" disabled={busy} onClick={()=>setShowUpload(false)}>Cancel</button></div>
  </form>}
  <section className="dk-card space-y-3" aria-label="Knowledge documents">
   <div className="flex flex-wrap gap-2 items-center justify-between"><div><h2>Institutional documents</h2><p className="dk-muted">Your private uploads and documents within your assigned review authority. Approval does not share documents.</p></div><button type="button" className="dk-button" disabled={busy||loading} onClick={()=>load(searched,offset)}><RefreshCw size={15}/> Refresh</button></div>
   <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();load(query,0)}}><label className="dk-search"><Search size={16}/><input aria-label="Search documents" placeholder="Search title, issuer, number or indexed text" maxLength={200} value={query} onChange={e=>setQuery(e.target.value)}/></label><button type="submit" className="dk-button" disabled={loading||busy}>Search</button></form>
   {selected.length>0&&<div className="dk-note"><div><strong>{selected.length} selected version(s)</strong><p>Select BAWASLU Knowledge Assistant to summarize or compare these versions.</p><button type="button" className="dk-button" onClick={()=>{setSelected([]);setAssistantOpen(false)}}>Clear document selection</button></div></div>}
   {loading?<p role="status" className="dk-muted">Loading documents…</p>:docs.length===0?<p className="dk-muted">No accessible matching documents.</p>:<div className="dk-list">{docs.map(doc=><article key={doc.version_id} className="dk-document">
    <FileText size={21} className="shrink-0 text-[#801b24] mt-1"/>
    <div className="min-w-0 flex-1 space-y-1"><h3>{doc.title}</h3><p className="dk-muted">Filename: {doc.filename}</p><p className="dk-muted">{labels[doc.document_type]||doc.document_type} · {doc.issuer} · {doc.scope}{doc.province_code?' / '+doc.province_code:''}{doc.regency_city_code?' / '+doc.regency_city_code:''}</p>
     <p className="dk-muted">Version {doc.version_label} · {doc.file_format||'PDF'} · {(doc.file_format||'PDF')==='PDF'?doc.readable_pages+'/'+doc.pages+' readable pages':'Section / row references'} · {doc.indexed_chunks} indexed passages</p>
     <p className="dk-muted">{['LEGACY_DATABASE','DATABASE'].includes(doc.storage_backend)?'Private DANIA database':doc.storage_backend==='PRIVATE_BUCKET'?'Private Storage':''}</p>
     {doc.classification&&<p className="dk-muted">Classification: {doc.classification} {doc.authority_rank?' · Reviewer priority '+doc.authority_rank:''}</p>}
     {doc.review_note&&<p className="dk-muted">Review: {doc.review_note}</p>}
     <p className="dk-status">{doc.review_status.replaceAll('_',' ')} · AI processing {doc.ai_processing_allowed?'allowed':'not allowed'}</p>
     {(doc.file_format||'PDF')==='PDF'&&doc.readable_pages<doc.pages&&<p className="dk-muted">Some pages have no extractable text; coverage is incomplete.</p>}</div>
    <div className="flex flex-wrap gap-2 items-center">
    <button type="button" className="dk-button" disabled={busy||loading} aria-label={'Download '+doc.title} onClick={()=>download(doc)}><Download size={15}/> Original file</button>
    {doc.ai_processing_allowed&&['APPROVED','SUPERSEDED'].includes(doc.review_status)&&<label className="dk-muted flex gap-1 items-center"><input type="checkbox" checked={selected.some(v=>v.version_id===doc.version_id)} disabled={busy||loading||selected.length>=5&&!selected.some(v=>v.version_id===doc.version_id)} onChange={()=>selectVersion(doc)}/> Select for AI</label>}
    {doc.can_review&&['PENDING_REVIEW','APPROVED','SUPERSEDED'].includes(doc.review_status)&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>startReview(doc)}>{doc.review_status==='PENDING_REVIEW'?'Review document':'Withdraw version'}</button>}
    {(doc.can_review||doc.can_revise)&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>showAudit(doc)}>Audit history</button>}
    {doc.can_revise&&permissions?.can_upload&&<button type="button" className="dk-button" disabled={busy||loading} onClick={()=>startRevision(doc)}>Upload revision</button>}
    </div>
   </article>)}</div>}
   {(offset>0||hasMore)&&<div className="flex gap-2 items-center"><button type="button" disabled={loading||offset===0} className="dk-button" onClick={()=>load(searched,Math.max(0,offset-50))}>Previous</button><span className="dk-muted">Page {Math.floor(offset/50)+1}</span><button type="button" disabled={loading||!hasMore} className="dk-button" onClick={()=>load(searched,offset+50)}>Next</button></div>}
  </section>
 </section>
}
