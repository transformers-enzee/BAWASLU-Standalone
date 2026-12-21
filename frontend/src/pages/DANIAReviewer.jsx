import {useEffect,useRef,useState} from 'react';
import {ShieldCheck,Check,Search,X} from 'lucide-react';
import '../components/dania/knowledge.css';
import DocumentAccessManager from '../components/dania/DocumentAccessManager.jsx';
import DocumentAccessHistory from '../components/dania/DocumentAccessHistory.jsx';
import {categories,categoryLabel,categoryTranslation,bilingualCategory,legacyCategories,existingCategory} from '../components/dania/documentCategories.js';

const BASE='/api/dania-knowledge/reviewer';
const QUEUES=[['PENDING','Pending Review'],['RELEVANT','Approved'],['REJECTED','Rejected']];
const key=d=>d.version_id||d.id;
const owner=d=>d.own_upload?'You':d.owner_name||'Account '+(d.owner_user_id??'unknown');
const status=d=>d.approval_status==='APPROVED'?'APPROVED':d.approval_status==='REJECTED'||d.review_status==='REJECTED'?'REJECTED':d.approval_status==='PENDING APPROVAL'||d.review_status==='PENDING_REVIEW'?'PENDING':d.approval_status==='NOT ELIGIBLE'?'PENDING':d.review_status==='APPROVED'&&!d.approval_status?'APPROVED':'UNKNOWN';
const statusLabel=d=>({PENDING:'Pending approval',APPROVED:'Approved',REJECTED:'Rejected'})[status(d)];
const fileType=d=>d.file_format||d.filename?.split('.').pop()?.toUpperCase()||'FILE';
const filename=d=>d.filename||d.title||'Untitled document';
const title=d=>d.title||filename(d);
const route=(d,action)=>'/documents/'+encodeURIComponent(d.version_id)+'/'+action;
const dateLabel=value=>{if(!value)return '';const d=new Date(value);return Number.isNaN(d.getTime())?String(value):d.toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})};
const shortSummary=text=>String(text||'').trim().length>650?String(text).slice(0,650).replace(/\s+\S*$/,'')+'…':String(text||'').trim();
function accessSummary(d,ready){
 if(status(d)!=='APPROVED'||!ready)return 'Private · Owner only (authorized reviewer can review)';
 const c=d.saved_access_counts||{};
 if(c.ALL_USERS)return 'Organization-wide · Owner retains access';
 const parts=[['USER','specific user'],['DEPARTMENT','department'],['REGION','region']].flatMap(([k,label])=>c[k]?[c[k]+' '+label+(c[k]===1?'':'s')]:[]);
 return parts.length?parts.join(' · ')+' · Owner retains access':'Private · Owner only (authorized reviewer can review)';
}
async function request(path,token,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',credentials:'omit',headers:{...(token?{Authorization:'Bearer '+token}:{}),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));const err=Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');err.status=response.status;throw err;}
 return response;
}
function Modal({title,subtitle,children,footer,onClose,wide=false,busy=false}){
 const ref=useRef(null),closeRef=useRef(onClose);closeRef.current=onClose;
 useEffect(()=>{const el=ref.current;if(!el)return;const focused=document.activeElement;el.showModal();return()=>{if(el.open)el.close();if(focused?.isConnected)focused.focus({preventScroll:true})}},[]);
 return <dialog ref={ref} className={'dk-review-modal'+(wide?' dk-review-modal-wide':'')} aria-label={title} onCancel={e=>{e.preventDefault();if(!busy)closeRef.current?.()}}>
  <header className="dk-review-modal-header"><div><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div>{onClose&&<button type="button" className="dk-review-close" aria-label={'Close '+title.toLowerCase()} disabled={busy} onClick={onClose}><X size={17}/></button>}</header>
  <div className="dk-review-modal-body">{children}</div>{footer&&<footer className="dk-review-modal-footer">{footer}</footer>}
 </dialog>
}
function PdfPreview({doc,token,onClose,onUnauthorized}){
 const [original,setOriginal]=useState(null),[image,setImage]=useState(null),[page,setPage]=useState(1),[zoom,setZoom]=useState(100),[text,setText]=useState(null),[error,setError]=useState(''),[fileError,setFileError]=useState(''),[loading,setLoading]=useState(true);
 const pdf=fileType(doc)==='PDF',pages=Math.max(1,Number(doc.pages)||1),frame=useRef(null);
 useEffect(()=>{
  const controller=new AbortController();let url='',active=true;
  request(route(doc,'download'),token,{signal:controller.signal}).then(r=>r.blob()).then(blob=>{if(!active)return;url=URL.createObjectURL(blob);setOriginal(url)}).catch(err=>{if(!active)return;if(err.status===401||err.status===403)onUnauthorized(err);else setFileError(err.message)});
  return()=>{active=false;controller.abort();if(url)URL.revokeObjectURL(url)}
 },[doc.version_id,token]);
 useEffect(()=>{
  const controller=new AbortController();let url='',active=true;setLoading(true);setImage(null);setText(null);setError('');
  const req=pdf?request(route(doc,'preview-page')+'?page='+page,token,{signal:controller.signal}).then(r=>{if(!r.headers.get('content-type')?.startsWith('image/png'))throw Error('Original page preview unavailable');return r.blob()}).then(blob=>{if(active){url=URL.createObjectURL(blob);setImage(url)}}):request(route(doc,'preview'),token,{signal:controller.signal}).then(r=>r.json()).then(data=>{if(active)setText(data)});
  req.catch(err=>{if(!active)return;if(err.status===401||err.status===403)onUnauthorized(err);else setError(err.message)}).finally(()=>{if(active)setLoading(false)});
  if(frame.current)frame.current.scrollTop=0;
  return()=>{active=false;controller.abort();if(url)URL.revokeObjectURL(url)}
 },[doc.version_id,token,pdf,page]);
 return <Modal title="Original Document" subtitle={filename(doc)} wide onClose={onClose} footer={<button className="dk-button" onClick={onClose}>Close preview</button>}>
  <section className="dk-review-preview" aria-label="Original Document Preview">
   <div className="dk-review-panel-head"><h3>Original Document Preview</h3><span className="dk-review-pill">{pdf?'PDF · '+pages+' page'+(pages===1?'':'s'):fileType(doc)+' · Text preview'}</span></div>
   <div className="dk-review-preview-toolbar"><div className="dk-review-button-group"><button className="dk-button" aria-label="Previous page" disabled={!pdf||page===1} onClick={()=>setPage(p=>p-1)}>‹</button><strong>{pdf?page+' / '+pages:'Text preview'}</strong><button className="dk-button" aria-label="Next page" disabled={!pdf||page>=pages} onClick={()=>setPage(p=>p+1)}>›</button></div><div className="dk-review-button-group"><button className="dk-button" aria-label="Zoom out" disabled={zoom<=75} onClick={()=>setZoom(z=>z-25)}>−</button><button className="dk-review-zoom" aria-label="Fit to width" onClick={()=>setZoom(100)}>{zoom}%</button><button className="dk-button" aria-label="Zoom in" disabled={zoom>=175} onClick={()=>setZoom(z=>z+25)}>+</button></div></div>
   <div ref={frame} className="dk-review-preview-frame" tabIndex={0} aria-label="Scrollable document preview">
    {loading&&<p role="status" className="dk-muted">Loading document preview…</p>}
    {error&&<p role="alert" className="dk-error">{error}. Open or download the original file to review its contents.</p>}
    {image&&<img alt={'Original PDF page '+page} src={image} style={{width:zoom+'%',maxWidth:'none'}}/>}
    {text&&<div className="dk-review-text-page" style={{width:zoom+'%',fontSize:14*zoom/100}}><p className="dk-muted">Extracted text preview · Download the original to inspect its full formatting.</p>{(text.passages||[]).map((p,i)=><div key={i}><strong>{p.section_label||(p.locator_kind==='PDF_PAGE'?'Page '+p.page:'Passage '+(i+1))}</strong><p>{p.text_content}</p></div>)}{text.truncated&&<p className="dk-muted">Preview limited; consult the original file.</p>}</div>}
   </div>
   <div className="dk-review-preview-foot"><span className="dk-muted">{pdf?'Actual original PDF':fileType(doc)+' · Extracted preview'}</span><div className="dk-review-button-group">{original&&pdf&&<a className="dk-button" href={original} target="_blank" rel="noopener noreferrer">Open original</a>}{original?<a className="dk-button" href={original} download={filename(doc)}>Download</a>:<button className="dk-button" disabled>Download</button>}</div></div>
   {fileError&&<p role="alert" className="dk-error">Original file: {fileError}</p>}
  </section>
 </Modal>
}

export default function DANIAReviewer({onClose}={}){
 const [token,setToken]=useState(''),[reviewer,setReviewer]=useState(null),[docs,setDocs]=useState([]),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 const [offset,setOffset]=useState(0),[more,setMore]=useState(false),[counts,setCounts]=useState({}),[search,setSearch]=useState(''),[searched,setSearched]=useState('');
 const [space,setSpace]=useState('PENDING'),[opened,setOpened]=useState(null),[screenReady,setScreenReady]=useState(false),[selfReady,setSelfReady]=useState(false),[assignmentReady,setAssignmentReady]=useState(false);
 const [screenReview,setScreenReview]=useState({}),[modal,setModal]=useState(null),[rejectReason,setRejectReason]=useState('');
 const session=useRef(''),alive=useRef(true),spaceRef=useRef('PENDING'),loadSeq=useRef(0),working=useRef(false),queueRef=useRef(null),lastAutoSearch=useRef(null);
 const selected=docs.find(d=>key(d)===opened),modalDoc=modal&&docs.find(d=>key(d)===modal.id);
 function notifyChange(){try{localStorage.setItem('dania-knowledge-review-changed',String(Date.now()))}catch{}}
 function edit(d,key,value){setScreenReview(old=>({...old,[d.version_id]:{...old[d.version_id],[key]:value}}))}
 function reviewValue(d){
  const value=screenReview[d.version_id]||{},suggested=d.screening_assessment?.category;
  return {category:value.category??(existingCategory(suggested)?suggested:existingCategory(d.document_type)?d.document_type:''),reason:value.reason||''}
 }
 function analysisComplete(d){return d.ai_analysis_complete===true||(d.ai_analysis_complete===undefined&&['RELEVANT','UNCERTAIN','IRRELEVANT'].includes(d.screening_status)&&!!d.screening_assessment?.summary)}
 function canApprove(d){return d.version_id&&d.can_approve===true&&(!d.own_upload||selfReady)&&(!screenReady||analysisComplete(d))&&(!d.screening_status||existingCategory(reviewValue(d).category))}
 function categoryDisplay(d){const code=status(d)==='PENDING'?reviewValue(d).category:d.document_type;return {label:status(d)!=='PENDING'&&d.category_label?d.category_label:code?categoryLabel(code):'Awaiting AI classification',translation:categoryTranslation(code)}}
 function clear(){loadSeq.current++;session.current='';working.current=false;setToken('');setReviewer(null);setDocs([]);setCounts({});setOpened(null);setScreenReview({});setModal(null);setRejectReason('');setOffset(0);setMore(false);setSearch('');setSearched('');setNotice('');setBusy(false);setScreenReady(false);setAssignmentReady(false);setSelfReady(false);spaceRef.current='PENDING';setSpace('PENDING')}
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;session.current='';loadSeq.current++}},[]);
 function fail(err,t){if(!alive.current||session.current!==t)return;if(err.status===401||err.status===403)clear();setError(err.message)}
 async function load(t,start=0,q='',{silent=false,append=false,selectId=null}={}){
  const queue=spaceRef.current,ticket=++loadSeq.current;
  const data=await(await request('/documents?'+new URLSearchParams({offset:String(start),q,status:'ALL',space:queue}),t)).json();
  if(!alive.current||session.current!==t||ticket!==loadSeq.current||spaceRef.current!==queue)return;
  const list=(data.documents||[]).filter(d=>queue==='REJECTED'?status(d)==='REJECTED':queue==='RELEVANT'?status(d)==='APPROVED':status(d)==='PENDING'&&(!data.screening_ready||analysisComplete(d)));
  if(!silent&&!append)setModal(null);
  setScreenReady(data.screening_ready===undefined?null:data.screening_ready===true);setAssignmentReady(data.assignment_schema_ready===true);setSelfReady(data.self_approval_ready===true);
  setDocs(old=>append?[...new Map([...old,...list].map(d=>[key(d),d])).values()]:list);
  if(!append)setOpened(old=>list.some(d=>key(d)===(selectId||old))?(selectId||old):list[0]?key(list[0]):null);
  setOffset(start);setMore(data.has_more===true);setSearched(q);lastAutoSearch.current=null;
  setCounts(old=>({...old,...(data.queue_counts||{}),[queue]:data.queue_counts?.[queue]??(data.has_more?String(start+list.length)+'+':start+list.length)}));
  if(!silent&&!append&&queueRef.current)queueRef.current.scrollTop=0;
 }
 useEffect(()=>{
  let generation=0;
  async function authorize(){
   const g=++generation,t=localStorage.getItem('bawaslu_access_token')||'';
   if(session.current&&session.current!==t)clear();
   if(!t){clear();setError('An active DANIA session is required.');return}
   setBusy(true);setError('');
   try{const data=await(await request('/access',t)).json();if(!alive.current||g!==generation||localStorage.getItem('bawaslu_access_token')!==t)return;if(data.authorized!==true)throw Error('Authorized Reviewer access required');session.current=t;await load(t);if(alive.current&&g===generation&&session.current===t){setReviewer(data.reviewer);setToken(t)}}
   catch(err){if(alive.current&&g===generation){clear();setError(err.message)}}finally{if(alive.current&&g===generation)setBusy(false)}
  }
  const changed=e=>{if(e.key==='bawaslu_access_token'||e.key===null){clear();authorize()}};
  authorize();window.addEventListener('storage',changed);return()=>{generation++;window.removeEventListener('storage',changed)}
 },[]);
 async function perform(fn){
  if(working.current||!session.current)return;const t=session.current;working.current=true;setBusy(true);setError('');setNotice('');
  try{await fn(t)}catch(err){lastAutoSearch.current=null;fail(err,t)}finally{if(session.current===t)working.current=false;if(alive.current&&session.current===t)setBusy(false)}
 }
 useEffect(()=>{if(!token||busy||modal||offset>0||search.trim()!==searched)return;const timer=setInterval(()=>{if(session.current===token&&!working.current)load(token,0,searched,{silent:true}).catch(err=>fail(err,token))},12000);return()=>clearInterval(timer)},[token,busy,modal,offset,space,search,searched]);
 useEffect(()=>{if(!token||busy||modal||search.trim()===searched||lastAutoSearch.current===search.trim())return;const q=search.trim(),timer=setTimeout(()=>{lastAutoSearch.current=q;perform(t=>load(t,0,q))},300);return()=>clearTimeout(timer)},[token,busy,modal,search,searched]);
 function switchQueue(next){if(busy)return;spaceRef.current=next;setSpace(next);setModal(null);setOpened(null);setDocs([]);perform(t=>load(t,0,search.trim()))}
 function close(){clear();if(onClose)onClose();else window.location.assign('/dania-ai?panel=knowledge')}
 function openModal(type,d){setRejectReason('');setModal({type,id:key(d)})}
 function closeModal(){setModal(null);setRejectReason('')}
 function accessChanged(version,active){notifyChange();const c={};for(const a of active||[])c[a.audience_kind]=(c[a.audience_kind]||0)+1;setDocs(old=>old.map(d=>d.version_id===version?{...d,saved_access_counts:c}:d))}
 async function decide(d,approve){
  if(approve&&!canApprove(d))return;
  await perform(async t=>{
   const data=await(await request(route(d,approve?'approve':'reject'),t,{method:'POST',headers:{'Content-Type':'application/json'},body:approve&&!d.screening_status?undefined:JSON.stringify(approve?reviewValue(d):{reason:rejectReason.trim()})})).json();
   if(!alive.current||session.current!==t)return;
   notifyChange();closeModal();setSearch('');const next=approve?'RELEVANT':'REJECTED';spaceRef.current=next;setSpace(next);
   await load(t,0,'',{selectId:key(d)});
   setNotice(approve?(data.ai_processing_allowed?'Document approved. Manage Access is now available.':'Document approved. AI use remains unavailable.'): 'Document rejected. Manage Access remains locked.');
  })
 }
 const currentLabel=QUEUES.find(([id])=>id===space)[1];
 const categoryBox=(label,translation)=><div className="dk-review-category-box"><strong>{label}</strong>{translation&&<small lang="id">{translation}</small>}</div>;
 function reviewDetails(d){
  const pending=status(d)==='PENDING',approved=status(d)==='APPROVED',assessment=d.screening_assessment||{},detected=assessment.category,final=categoryDisplay(d),v=reviewValue(d);
  const summary=shortSummary(assessment.summary||d.document_summary),relevance=shortSummary(assessment.review_relevance);
  const metadata=[owner(d),dateLabel(d.uploaded_at||d.created_at),d.pages?d.pages+' '+(d.file_format==='XLSX'?'worksheet'+(d.pages===1?'':'s'):'page'+(d.pages===1?'':'s')):'',fileType(d)].filter(Boolean).join(' · ');
  const canSet=!!d.version_id&&(!screenReady||analysisComplete(d));
  return <article className="dk-review-document" key={key(d)}>
    <div className="dk-review-identity"><span className="dk-review-file-icon" data-format={fileType(d)}>{fileType(d)}</span><div className="min-w-0"><div className="dk-review-meta"><span className="dk-review-pill" data-state={status(d)}>{statusLabel(d)}</span><span className="dk-review-pill dk-review-id" title={d.id}>{d.id}</span></div><h3>{title(d)}</h3>{filename(d)!==title(d)&&<p className="dk-muted break-words">{filename(d)}</p>}<p className="dk-muted">{metadata}</p>{d.owner_unit&&<p className="dk-muted">{d.owner_unit}</p>}</div></div>
    <div className="dk-review-decision"><div className="dk-review-decision-status"><i data-state={status(d)}/><div><strong>{pending?'Reviewer decision':statusLabel(d)}</strong><p>{pending?'Reviewer approval is required.':approved?'Available in Knowledge Depository':'Not available in Knowledge Depository'}</p></div></div><div className="dk-review-button-group"><button type="button" className="dk-button" disabled={busy||!d.version_id} onClick={()=>openModal('preview',d)}>View original {fileType(d)}</button>{pending&&<><button type="button" className="dk-button dk-review-danger" disabled={busy||!d.version_id} onClick={()=>openModal('reject',d)}>Reject</button><button type="button" className="dk-button dk-primary" disabled={busy||!canApprove(d)} title={d.approval_blocker||''} onClick={()=>openModal('approve',d)}><Check size={14}/> Approve</button></>}</div></div>
    {d.approval_blocker&&pending&&<p className="dk-note">{d.approval_blocker}</p>}
    {pending&&!d.version_id&&<p className="dk-note">Original retained in private intake; document review actions are unavailable until processing completes.</p>}
    {status(d)==='REJECTED'&&<div className="dk-note dk-review-rejection"><div><strong>Rejection reason</strong><p>{d.rejection_reason||'No reason provided.'}</p></div></div>}
    <div className="dk-review-content-grid">
     <section className="dk-review-panel" aria-label="Document Summary"><div className="dk-review-panel-head"><h3>Document Summary</h3>{summary&&<span className="dk-muted">AI generated</span>}</div><div className="dk-review-panel-body"><p>{summary||'No document summary is available.'}</p>{relevance&&<p className="dk-review-relevance"><strong>BAWASLU relevance: </strong>{relevance}</p>}{d.document_nature==='OFFICIAL_CLAIM_UNVERIFIED'&&<p className="dk-review-relevance"><strong>What to verify: </strong>Official status has not been verified; inspect the original document.</p>}</div></section>
     <section className="dk-review-panel" aria-label="Document Category"><div className="dk-review-panel-head"><h3>Document Category</h3></div><div className="dk-review-panel-body">
      <span className="dk-review-category-label dk-review-ai-label">AI-Detected Category</span>{categoryBox(detected?categoryLabel(detected):'Not recorded',categoryTranslation(detected))}
      {pending&&canSet?<><label className="dk-review-category-label" htmlFor="dania-review-category">Reviewer Category</label><select id="dania-review-category" aria-label="Document category" value={v.category} disabled={busy} onChange={e=>edit(d,'category',e.target.value)}><option value="">Select category</option>{Object.keys(categories).map(id=><option key={id} value={id}>{bilingualCategory(id)}</option>)}{legacyCategories[v.category]&&<option value={v.category}>{categoryLabel(v.category)} (existing category)</option>}</select>{v.category&&<p className="dk-category-translation">{bilingualCategory(v.category)}</p>}<p className="dk-muted">Confirm the AI category or select a different one.</p><details className="dk-review-remarks"><summary>Reviewer remarks (optional)</summary><textarea aria-label="Reviewer remarks" maxLength={1000} disabled={busy} value={v.reason} onChange={e=>edit(d,'reason',e.target.value)}/></details></>:<><span className="dk-review-category-label">{approved?'Final reviewer category':'Last selected category'}</span>{categoryBox(final.label,final.translation)}</>}
     </div></section>
    </div>
    <div className="dk-review-access-strip"><div><strong>Access permissions </strong><span className="dk-review-pill" data-state={approved?'APPROVED':'PENDING'}>{approved?'Available':'Locked'}</span><p className="dk-muted">{accessSummary(d,assignmentReady)}</p></div><div className="dk-review-button-group"><button type="button" className="dk-button" disabled={busy||!approved||!d.version_id} onClick={()=>openModal('access',d)}>Manage Access</button><button type="button" className="dk-button" disabled={busy||!d.version_id} onClick={()=>openModal('history',d)}>Access History</button></div></div>
   </article>
 }
 return <main data-i18n-exempt="true" className="dania-knowledge dania-reviewer dk-review-v3">
  <header className="dk-review-heading"><div><p className="dk-review-breadcrumb">Knowledge Depository › <strong>Reviewer Management</strong></p><h1>Reviewer Management</h1><p className="dk-muted">Review the document, confirm its category and decide.</p></div><div className="dk-review-button-group"><span className="dk-muted"><ShieldCheck size={15}/>{reviewer?.name}</span><button className="dk-button" type="button" onClick={close}>Back to Knowledge Depository</button></div></header>
  {error&&<p role="alert" className="dk-error">{error}</p>}{notice&&<p role="status" className="dk-success">{notice}</p>}
  {!token?<p className="dk-note" role="status">{busy?'Checking reviewer authority…':'Reviewer access unavailable. Use an authorized DANIA account.'}</p>:<section className="dk-review-shell" aria-label="All uploaded documents">
    {screenReady===false&&<p className="dk-note">If the screening database update is not installed, new approvals remain paused. Approved documents remain accessible under Approved.</p>}
    <nav className="dk-review-tabs" aria-label="Document review queues">{QUEUES.map(([id,label])=><button type="button" key={id} aria-label={label} disabled={busy} aria-pressed={space===id} onClick={()=>switchQueue(id)}>{label}{counts[id]!==undefined&&<span className="dk-review-tab-count" aria-label={counts[id]+' documents'}>{counts[id]}</span>}</button>)}</nav>
    <div className="dk-review-workspace">
     <aside className="dk-review-queue" aria-label="Document queue"><div className="dk-queue-title"><h3>{currentLabel}</h3><p className="dk-muted">{counts[space]??docs.length} document{(counts[space]??docs.length)===1?'':'s'}</p></div>
      <form className="dk-queue-search" onSubmit={e=>{e.preventDefault();perform(t=>load(t,0,search.trim()))}}><div className="dk-search"><Search size={15}/><input type="search" aria-label="Search reviewer documents" placeholder="Search documents…" maxLength={200} value={search} onChange={e=>setSearch(e.target.value)}/>{search&&<button type="button" className="dk-clear-search" aria-label="Clear document search" onClick={()=>{setSearch('');perform(t=>load(t,0,''))}}><X size={15}/></button>}</div></form>
      <div ref={queueRef} className="dk-queue-files dk-review-scroll-list" role="region" aria-label={currentLabel+' documents'} tabIndex={0}>
       {!docs.length&&<p className="dk-muted">{searched?'No matching documents.':space==='PENDING'?'No AI-completed documents awaiting review.':'No documents in this queue.'}</p>}
       {docs.map(d=>{const c=categoryDisplay(d);return <button key={key(d)} className="dk-queue-file" type="button" aria-pressed={opened===key(d)} title={filename(d)} onClick={()=>{closeModal();setOpened(key(d))}}><span className="dk-queue-file-top"><span className="dk-queue-file-icon" data-format={fileType(d)}>{fileType(d)}</span><span className="dk-muted dk-queue-id" title={d.id}>{d.id}</span></span><strong>{filename(d)}</strong><span className="dk-muted">{owner(d)}</span><span className="dk-queue-category">{c.label}{c.translation&&<small lang="id">{c.translation}</small>}</span><span className="dk-review-pill" data-state={status(d)}>{statusLabel(d)}</span></button>})}
       {more&&<button type="button" className="dk-button dk-review-more" disabled={busy} onClick={()=>perform(t=>load(t,offset+50,searched,{append:true}))}>Load more documents</button>}
      </div>
      <div className="dk-review-rules"><strong>Review rules</strong><p>All classified documents require reviewer approval.</p><p>Confirm the category and approve or reject each document.</p><p>Access permissions are assigned after approval.</p></div>
     </aside>
     <div className="dk-review-pane">{selected?reviewDetails(selected):<div className="dk-review-empty"><h3>{searched?'No matching documents':'No documents in this queue'}</h3><p className="dk-muted">Select another queue or refine your search.</p></div>}</div>
    </div>
   </section>}
  {modalDoc&&modal.type==='preview'&&<PdfPreview doc={modalDoc} token={token} onClose={closeModal} onUnauthorized={err=>fail(err,token)}/>}
  {modalDoc&&modal.type==='approve'&&<Modal title="Confirm approval" subtitle="Finalize the reviewer decision." busy={busy} onClose={closeModal} footer={<><button className="dk-button" disabled={busy} onClick={closeModal}>Cancel</button><button className="dk-button dk-primary" disabled={busy||!canApprove(modalDoc)} onClick={()=>decide(modalDoc,true)}>Confirm Approval</button></>}><div className="dk-review-confirm"><strong>Approve this document?</strong><p>Approval adds the document to the confirmed Knowledge Depository category. The document remains private until permissions are explicitly assigned.</p></div><div className="dk-review-history-grid"><div><span>Document</span><strong>{filename(modalDoc)}</strong></div><div><span>Final category</span><strong>{bilingualCategory(reviewValue(modalDoc).category)}</strong></div><div><span>Owner</span><strong>{owner(modalDoc)}</strong></div></div>{error&&<p role="alert" className="dk-error">{error}</p>}</Modal>}
  {modalDoc&&modal.type==='reject'&&<Modal title="Reject document" subtitle="Confirm that the document should not be added to KD." busy={busy} onClose={closeModal} footer={<><button className="dk-button" disabled={busy} onClick={closeModal}>Cancel</button><button className="dk-button dk-review-danger" disabled={busy} onClick={()=>decide(modalDoc,false)}>Confirm Rejection</button></>}><div className="dk-note"><div><strong>Rejection does not grant access.</strong><p>The reviewer’s decision and any provided reason will be kept in the audit history.</p></div></div><label className="dk-stack dk-review-reject-label">Reason for rejection (optional)<textarea aria-label="Rejection reason" maxLength={1000} value={rejectReason} onChange={e=>setRejectReason(e.target.value)}/></label>{error&&<p role="alert" className="dk-error">{error}</p>}</Modal>}
  {modalDoc&&modal.type==='history'&&<Modal title="Access & Review History" subtitle={filename(modalDoc)} onClose={closeModal} footer={<button className="dk-button" onClick={closeModal}>Close</button>}><DocumentAccessHistory document={modalDoc} token={token} request={request} currentAccess={accessSummary(modalDoc,assignmentReady)} originalCategory={modalDoc.screening_assessment?.category?bilingualCategory(modalDoc.screening_assessment.category):'Not recorded'} finalCategory={status(modalDoc)==='APPROVED'?(modalDoc.category_label||bilingualCategory(modalDoc.document_type)):'Not yet approved'} onUnauthorized={err=>fail(err,token)}/></Modal>}
  {modalDoc&&modal.type==='access'&&<Modal title="Manage Access" subtitle={filename(modalDoc)} wide={false} onClose={assignmentReady?null:closeModal}>{assignmentReady?<DocumentAccessManager compact key={modalDoc.version_id+token} document={modalDoc} token={token} request={request} onClose={closeModal} onUnauthorized={err=>fail(err,token)} onChanged={active=>accessChanged(modalDoc.version_id,active)}/>:<section aria-label="Document access unavailable"><p className="dk-note">Permission management is unavailable until the DANIA assignment database update is installed. Existing access remains protected.</p><button className="dk-button" onClick={closeModal}>Close</button></section>}</Modal>}
 </main>
}
