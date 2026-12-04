import {useEffect,useRef,useState} from 'react';
import {ShieldCheck,FileText,RefreshCw,Download,Check,LogOut,Eye} from 'lucide-react';
import '../components/dania/knowledge.css';

const BASE='/api/dania-knowledge/reviewer';
async function request(path,token,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',credentials:'omit',headers:{...(token?{Authorization:'Bearer '+token}:{}),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));const err=Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');err.status=response.status;throw err;}
 return response;
}
export default function DANIAReviewer(){
 const [email,setEmail]=useState(''),[password,setPassword]=useState(''),[token,setToken]=useState(''),[reviewer,setReviewer]=useState(null);
 const [docs,setDocs]=useState([]),[preview,setPreview]=useState(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[offset,setOffset]=useState(0),[more,setMore]=useState(false);
 const [search,setSearch]=useState(''),[searched,setSearched]=useState(''),[tracking,setTracking]=useState(true),[selfReady,setSelfReady]=useState(false);
 const session=useRef(''),alive=useRef(true),originalRef=useRef('');
 const [original,setOriginal]=useState(null);
 function releaseOriginal(){if(originalRef.current)URL.revokeObjectURL(originalRef.current);originalRef.current='';setOriginal(null)}
 const clear=()=>{releaseOriginal();session.current='';setToken('');setReviewer(null);setDocs([]);setPreview(null);setOffset(0);setMore(false);setSearch('');setSearched('');setPassword('');setNotice('')};
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;session.current='';if(originalRef.current)URL.revokeObjectURL(originalRef.current);originalRef.current=''}},[]);
 useEffect(()=>{if(!token)return;const timer=setTimeout(()=>{if(session.current===token){clear();setError('Reviewer session expired. Log in again.')}},3600000);return()=>clearTimeout(timer)},[token]);
 function fail(err,t){if(!alive.current||session.current!==t)return;if(err.status===401||err.status===403){clear()}setError(err.message)}
 async function load(t=token,start=0,q=searched){
  const data=await (await request('/documents?offset='+start+'&q='+encodeURIComponent(q),t)).json();
  if(!alive.current||session.current!==t)return;
  releaseOriginal();setDocs(data.documents||[]);setOffset(start);setMore(data.has_more===true);setPreview(null);setSearched(q);setTracking(data.intake_tracking_ready!==false);setSelfReady(data.self_approval_ready===true);
 }
 async function login(e){
  e.preventDefault();if(busy)return;setBusy(true);setError('');setNotice('');
  try{
   const data=await (await request('/login','',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password})})).json();
   if(!alive.current)return;
   const t=data.access_token;session.current=t;setPassword('');
   // Do not display the dashboard until the server confirms access.
   try{await load(t,0)}catch(err){await request('/logout',t,{method:'POST'}).catch(()=>{});clear();throw err}
   if(alive.current&&session.current===t){setReviewer(data.reviewer);setToken(t)}
  }catch(err){if(alive.current){setPassword('');setError(err.message)}}finally{if(alive.current)setBusy(false)}
 }
 async function logout(){
  const t=session.current;clear();setError('');setBusy(false);
  try{if(t)await request('/logout',t,{method:'POST'})}catch(err){if(alive.current&&session.current==='')setError('Reviewer view closed. Server session revocation could not be confirmed; it expires automatically.')}
 }
 async function perform(fn){
  if(busy||!session.current)return;const t=session.current;setBusy(true);setError('');setNotice('');
  try{await fn(t)}catch(err){fail(err,t)}finally{if(alive.current&&session.current===t)setBusy(false);else if(alive.current)setBusy(false)}
 }
 const route=(d,action)=>'/documents/'+encodeURIComponent(d.version_id)+'/'+action;
 async function view(d){await perform(async t=>{const data=await(await request(route(d,'preview'),t)).json();if(session.current===t)setPreview({...data,version_id:d.version_id})})}
 async function download(d){await perform(async t=>{const response=await request(route(d,'download'),t);const blob=await response.blob();if(session.current!==t)return;const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download=d.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)})}
 async function originalPreview(d){await perform(async t=>{const response=await request(route(d,'download'),t);const blob=await response.blob();if(session.current!==t||!alive.current)return;if(blob.type!=='application/pdf')throw Error('Original PDF preview unavailable');releaseOriginal();const url=URL.createObjectURL(blob);originalRef.current=url;setOriginal({version_id:d.version_id,url})})}
 async function approve(d){await perform(async t=>{const data=await(await request(route(d,'approve'),t,{method:'POST'})).json();if(session.current!==t)return;try{localStorage.setItem("dania-knowledge-review-changed",String(Date.now()))}catch{}setNotice(data.ai_processing_allowed?'Approved · AI processing allowed for the original uploader.':'Approved · AI processing not allowed');await load(t,offset)})}
 return <main data-i18n-exempt="true" className="dania-knowledge max-w-5xl mx-auto px-4 py-6 space-y-4">
  <header className="dk-header"><div className="flex items-center gap-3"><ShieldCheck size={30}/><div><h1>{token?'BAWASLU Reviewer Dashboard':'Reviewer Login'}</h1><p>BAWASLU Knowledge Depository · Authorized reviewers only</p></div></div>
   {token&&<div className="flex items-center justify-between gap-2 flex-wrap"><p>{reviewer?.name} · {reviewer?.scope}</p><button className="dk-button" type="button" onClick={logout}><LogOut size={16}/> Reviewer logout</button></div>}
  </header>
  {error&&<p role="alert" className="dk-error">{error}</p>}
  {notice&&<p role="status" className="dk-success">{notice}</p>}
  {!token?<form className="dk-card max-w-md mx-auto space-y-4" onSubmit={login}>
   <h2>Sign in with your authorized reviewer account</h2>
   <p className="dk-muted">Your normal DANIA session is separate and will not be changed.</p>
   <div className="flex flex-col gap-2"><label htmlFor="reviewer-email">Email address</label><input id="reviewer-email" type="email" autoComplete="username" required maxLength={255} value={email} onChange={e=>setEmail(e.target.value)}/></div>
   <div className="flex flex-col gap-2"><label htmlFor="reviewer-password">Password</label><input id="reviewer-password" type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)}/></div>
   <button className="dk-button dk-primary w-full" type="submit" disabled={busy}>{busy?'Signing in…':'Reviewer Login'}</button>
  </form>:<section className="dk-card space-y-3" aria-label="All uploaded documents">
   <div className="flex justify-between gap-2 items-center"><div><h2>All uploaded documents</h2><p className="dk-muted">Centralized national review queue. Approval does not share the document.</p></div><button className="dk-button" disabled={busy} onClick={()=>perform(t=>load(t,offset))}><RefreshCw size={15}/> Refresh</button></div>
   {!tracking&&<p className="dk-note">Existing documents are available. Durable processing and failed-upload tracking require the DANIA intake database update.</p>}
   <form className="flex gap-2" onSubmit={event=>{event.preventDefault();perform(t=>load(t,0,search.trim()))}}><input className="flex-1" aria-label="Search reviewer documents" placeholder="Search filename, document ID, classification or status" value={search} onChange={event=>setSearch(event.target.value)}/><button className="dk-button" disabled={busy} type="submit">Search</button></form>
   {!docs.length&&<p className="dk-muted">No matching uploaded documents.</p>}
   {docs.map(d=><article className="dk-document" key={d.version_id||d.id}><FileText size={22} className="shrink-0"/><div className="min-w-0 flex-1 space-y-1"><h3>{d.title}</h3><p className="dk-muted">{d.filename} · Uploaded {String(d.uploaded_at||d.created_at||'').slice(0,10)}</p><p className="dk-muted">{d.classification} · {d.scope}{d.province_code?' / '+d.province_code:''} · {d.indexed_chunks} indexed passages</p><p className="dk-muted">Document ID: {d.id} · Type: {d.document_type||"Other"}</p><p className="dk-muted">Issuer: {d.issuer||"Unspecified"} · Reference: {d.document_number||"—"}</p><p className="dk-status">{d.processing_status||"PROCESSED"} · {d.approval_status||"PENDING APPROVAL"}</p>{d.reviewed_at&&<p className="dk-muted">Reviewed: {d.reviewed_at} · Reviewer ID: {d.reviewed_by}</p>}{d.own_upload&&d.approval_status!=="APPROVED"&&<p className="dk-muted">{selfReady?"Your upload — authorized reviewer approval is permitted and audited.":"Your upload — reviewer self-approval database update required."}</p>}{d.failure_reason&&<p className="dk-muted">{d.failure_reason}</p>}{!d.version_id&&<p className="dk-muted">Original retained in private intake quarantine; preview unavailable until validated.</p>}{d.classification==='RESTRICTED'&&<p className="dk-muted">Restricted — not eligible for AI approval.</p>}{d.file_format==='PDF'&&d.readable_pages<d.pages&&<p className="dk-muted">Incomplete PDF extraction — approval blocked.</p>}</div>
    <div className="flex gap-2 flex-wrap"><button className="dk-button" disabled={busy||!d.version_id} onClick={()=>view(d)}><Eye size={15}/> View document</button><button className="dk-button" disabled={busy||!d.version_id} onClick={()=>download(d)}><Download size={15}/> Original file</button>{d.file_format==='PDF'&&d.processing_status!=='PROCESSING FAILED'&&<button className="dk-button" disabled={busy||!d.version_id} onClick={()=>originalPreview(d)}><Eye size={15}/> Preview original PDF</button>}{d.can_approve===true&&<button className="dk-button dk-primary" disabled={busy||(d.own_upload&&!selfReady)} onClick={()=>approve(d)}><Check size={15}/> Approve</button>}</div>
    {original?.version_id===d.version_id&&<div className="w-full border-t pt-3 space-y-2"><div className="flex justify-between items-center"><h3>Original PDF preview</h3><button className="dk-button" onClick={releaseOriginal}>Close original preview</button></div><a href={original.url} target="_blank" rel="noopener noreferrer" className="dk-button">Open original PDF in browser</a><iframe title="Original PDF preview" src={original.url} sandbox="" referrerPolicy="no-referrer" className="w-full h-[440px] border rounded-md"/><p className="dk-muted">If the embedded viewer is unavailable, open the original PDF in the browser using the link above.</p></div>}
    {preview?.version_id===d.version_id&&<div className="w-full border-t pt-3 space-y-2"><div className="flex justify-between items-center gap-2"><h3>Extracted document text</h3><button className="dk-button" onClick={()=>setPreview(null)}>Close preview</button></div><p className="dk-muted">Check the original file for formatting, images or content not represented in extraction.</p><div className="max-h-[420px] overflow-auto space-y-3">{preview.passages.map((p,i)=><div key={i}><p className="dk-muted font-semibold">{p.locator_kind==='PDF_PAGE'?'Page '+p.page:p.section_label||'Passage '+(i+1)}</p><p className="whitespace-pre-wrap break-words">{p.text_content}</p></div>)}</div>{preview.truncated&&<p className="dk-muted">Preview limited; consult original file.</p>}</div>}
   </article>)}
   {(offset>0||more)&&<div className="flex gap-2"><button className="dk-button" disabled={busy||offset===0} onClick={()=>perform(t=>load(t,Math.max(0,offset-50)))}>Previous</button><button className="dk-button" disabled={busy||!more} onClick={()=>perform(t=>load(t,offset+50))}>Next</button></div>}
  </section>}
 </main>
}
