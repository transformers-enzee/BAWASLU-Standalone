import {useEffect,useRef,useState} from 'react';
import {Sparkles,ShieldCheck,Globe2,BookOpen,Database,Download} from 'lucide-react';
import './unified-research.css';

const modes=[['AUTO','Auto — choose relevant sources'],['WEB_ONLY','Worldwide Web'],['DOCUMENTS_ONLY','BAWASLU Documents'],['INTERNAL_ONLY','BAWASLU Internal Data'],['WEB_DOCUMENTS','Both Sources — Web + Documents'],['WEB_INTERNAL','Web + Internal Data'],['DOCUMENTS_INTERNAL','Documents + Internal Data'],['ALL','All three sources']];
const labels={WEB:'Worldwide Web',DOCUMENTS:'Knowledge Depository',INTERNAL:'BAWASLU Internal Data',COMPARISON:'Cross-source comparison'};
const BASE='/api/dania-knowledge';
async function request(path,options={}){
 const response=await fetch(BASE+path,{...options,cache:'no-store',headers:{Authorization:'Bearer '+(localStorage.getItem('bawaslu_access_token')||''),...options.headers}});
 if(!response.ok){const body=await response.json().catch(()=>({}));throw Error(typeof body.detail==='string'?body.detail:'Request failed ('+response.status+')');}
 return response;
}
export default function DANIAUnifiedResearch({active=true,defaultMode='AUTO',selectedVersions=[],initialQuestion='',onClose}){
 const [mode,setMode]=useState(defaultMode),[question,setQuestion]=useState(initialQuestion),[publicQuery,setPublicQuery]=useState(''),[confirmed,setConfirmed]=useState(false);
 const [internalToken,setInternalToken]=useState(''),[historical,setHistorical]=useState(false),[caps,setCaps]=useState(null);
 const [result,setResult]=useState(null),[asked,setAsked]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const controller=useRef(null),sequence=useRef(0),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;sequence.current++;controller.current?.abort()}},[]);
 useEffect(()=>{
  if(!active){sequence.current++;controller.current?.abort();setResult(null);setAsked('');setQuestion('');setPublicQuery('');setConfirmed(false);setInternalToken('');setHistorical(false);setError('');setBusy(false);setCaps(null);return}
  const abort=new AbortController();request('/capabilities',{signal:abort.signal}).then(r=>r.json()).then(x=>{if(!abort.signal.aborted)setCaps(x)}).catch(e=>{if(!abort.signal.aborted)setError(e.message)});
  return()=>abort.abort();
 },[active]);
 function changeMode(value){sequence.current++;controller.current?.abort();setMode(value);setResult(null);setAsked('');setError('');setBusy(false);setPublicQuery('');setConfirmed(false);setInternalToken('');setHistorical(false)}
 const mayDocs=['AUTO','DOCUMENTS_ONLY','WEB_DOCUMENTS','DOCUMENTS_INTERNAL','ALL'].includes(mode);
 const mayInternal=['INTERNAL_ONLY','WEB_INTERNAL','DOCUMENTS_INTERNAL','ALL'].includes(mode);
 const mayCombined=['WEB_DOCUMENTS','WEB_INTERNAL','ALL'].includes(mode);
 const internalReady=mayInternal&&caps?.internal_processing_allowed===true;
 async function ask(e){
  e.preventDefault();if(busy||!question.trim()||!caps?.unified_enabled)return;
  const ticket=++sequence.current;controller.current?.abort();const abort=new AbortController();controller.current=abort;
  const q=question.trim();setAsked(q);setBusy(true);setError('');setResult(null);
  try{
   const body={question:q,source_mode:mode,version_ids:mayDocs?selectedVersions.map(v=>v.version_id):[],historical:mayDocs&&selectedVersions.length>0&&historical,public_query:mayCombined?publicQuery:'',public_query_confirmed:mayCombined&&confirmed,internal_token:internalReady?internalToken:''};
   const data=await (await request('/ask',{method:'POST',signal:abort.signal,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
   if(mounted.current&&ticket===sequence.current&&!abort.signal.aborted)setResult(data);
  }catch(e){if(mounted.current&&ticket===sequence.current&&!abort.signal.aborted)setError(e.message)}
  finally{if(mounted.current&&ticket===sequence.current)setBusy(false)}
 }
 async function download(source){
  try{
   const response=await request('/versions/'+encodeURIComponent(source.version_id)+'/download');
   const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');
   a.href=url;const match=response.headers.get('content-disposition')?.match(/filename\*=UTF-8''([^;]+)/);
   a.download=match?decodeURIComponent(match[1]):'institutional-document';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }catch(e){if(mounted.current)setError(e.message)}
 }
 return <section data-i18n-exempt="true" className="dania-unified-research" aria-label="Unified Intelligence Orchestrator">
  <header className="dur-heading"><div><h2><Sparkles size={20}/> {defaultMode==='DOCUMENTS_ONLY'?'BAWASLU Knowledge Assistant':'Unified Intelligence Orchestrator'}</h2><p>Choose one source or combine authorized sources. Auto defaults to worldwide research for general questions.</p></div>{onClose&&<button className="dur-button" type="button" onClick={onClose} >{defaultMode==='DOCUMENTS_ONLY'?'Close Knowledge Assistant':'Return to existing chat'}</button>}</header>
  {!caps&&!error&&<p role="status">Checking assistant readiness…</p>}
  {caps&&!caps.unified_enabled&&<p role="status">The administrator has not enabled Unified Intelligence in this environment.</p>}
  {caps?.unified_enabled&&<form onSubmit={ask} className="dur-form" autoComplete="off">
   <label>Answer sources<select value={mode} disabled={busy} onChange={e=>changeMode(e.target.value)}>{modes.map(([v,label])=><option key={v} value={v}>{label}</option>)}</select></label>
   <p className="dur-muted"><ShieldCheck size={15}/> Institutional data never enters public search. Only approved, applicable, AI-authorized passages can support document answers. Answers here are session-only and are cleared when leaving the panel.</p>
   {mayDocs&&selectedVersions.length>0&&<div className="dur-field"><strong>Selected versions ({selectedVersions.length})</strong>{selectedVersions.map(v=><div key={v.version_id}>{v.title} · {v.version_label} · {v.review_status}</div>)}<label className="dur-check"><input type="checkbox" checked={historical} onChange={e=>setHistorical(e.target.checked)} disabled={busy}/> Explicit historical comparison (may include superseded versions)</label></div>}
   {mayDocs&&!caps.document_processing_allowed&&<p className="dur-warning">Institutional model processing is disabled. Select Worldwide Web, or ask the administrator to authorize document processing.</p>}
   {mayCombined&&<div className="dur-field"><label>Separate public-safe search query (required for mixed web/private sources)<input name="dania-public-research-topic" autoComplete="off" value={publicQuery} maxLength={1000} disabled={busy} onChange={e=>{setPublicQuery(e.target.value);setConfirmed(false)}} placeholder="Public topic only — no private records, IDs or excerpts"/></label><label className="dur-check"><input type="checkbox" checked={confirmed} disabled={busy||!publicQuery.trim()} onChange={e=>setConfirmed(e.target.checked)}/> I confirm this separate query contains public information only.</label></div>}
   {mayInternal&&!internalReady&&<p className="dur-warning">Internal processing is not enabled by the administrator.</p>}
   {internalReady&&<div className="dur-field"><label>Authorized upstream officer session (only required for Internal Data)<input name="dania-upstream-session-token" type="password" autoComplete="new-password" maxLength={4096} value={internalToken} disabled={busy} onChange={e=>setInternalToken(e.target.value)} placeholder="Officer's approved BAWASLU session token"/></label><p className="dur-muted">Use your own approved upstream session. The token is not saved or sent to the reasoning model. Internal access must match your DANIA identity and jurisdiction.</p></div>}
   <label>Ask a question<textarea value={question} maxLength={3200} required disabled={busy} onChange={e=>setQuestion(e.target.value)} placeholder="Ask, summarize, explain, analyze or compare information…"/></label>
   <p className="dur-muted">Never enter confidential details in a public-only question. Auto recognizes explicit institutional and internal-source language. If a request requires a separate public query or upstream authorization, select the corresponding explicit source combination.</p>
   <div className="dur-actions"><button className="dur-primary" disabled={busy||!question.trim()} type="submit">{busy?'Retrieving and reasoning…':'Ask DANIA AI across selected sources'}</button>{!busy&&<button type="button" className="dur-button" onClick={()=>{setQuestion('');setAsked('');setResult(null);setError('');setPublicQuery('');setConfirmed(false);setInternalToken('');setHistorical(false)}}>Clear question</button>}{busy&&<button type="button" className="dur-button" onClick={()=>{sequence.current++;controller.current?.abort();setBusy(false)}}>Cancel display</button>}</div>
  </form>}
  {error&&<p className="dur-warning" role="alert">{error}</p>}
  {result&&<article className="dur-result" aria-label="Unified intelligence answer">
   <h3>{asked}</h3><p role="status">{result.status==='COMPLETE'?'Evidence-grounded answer · support check passed':result.status==='PARTIAL'?'Partial evidence-grounded answer · support check passed · some requested content unresolved':result.status.replaceAll('_',' ')+' · no verified synthesis returned'}</p>
   <div className="dur-statuses">{Object.entries(result.source_status||{}).map(([group,status])=><div key={group}><strong>{labels[group]}</strong><span>{String(status).replaceAll('_',' ')}</span></div>)}</div>
   {Object.keys(result.internal_modules||{}).length>0&&<details><summary>Internal retrieval coverage</summary>{Object.entries(result.internal_modules).map(([k,v])=><p key={k}>{k.replaceAll('_',' ')}: {v.status} · {v.selected} selected</p>)}</details>}
   {['WEB','DOCUMENTS','INTERNAL','COMPARISON'].map(group=>{const findings=(result.findings||[]).filter(f=>f.group===group);return findings.length>0&&<section key={group}><h4>{labels[group]}</h4>{findings.map((f,i)=><div className="dur-finding" key={i}><p>{f.text}</p><div className="dur-citations">{[...new Set(f.evidence.map(e=>e.id))].map(id=><a key={id} href={'#dania-unified-source-'+defaultMode+'-'+id}>[{id}]</a>)}</div></div>)}</section>})}
   {(result.limitations||[]).length>0&&<section><h4>Limitations and verification gaps</h4><ul>{result.limitations.map((x,i)=><li key={i}>{x}</li>)}</ul></section>}
   {['WEB','DOCUMENTS','INTERNAL'].map(group=>{const sources=(result.sources||[]).filter(s=>s.group===group);return sources.length>0&&<section key={group} className="dur-sources"><h4>{labels[group]} — references</h4>{sources.map(s=><details id={'dania-unified-source-'+defaultMode+'-'+s.id} key={s.id}><summary>[{s.id}] {s.title} · {s.locator}</summary><p>{[s.publisher,s.document_number,s.version?'Version '+s.version:'',s.date,s.status,s.scope,s.authority_rank?'Reviewer authority priority '+s.authority_rank:''].filter(Boolean).join(' · ')}</p><blockquote>{s.excerpt}</blockquote>{s.group==='WEB'&&/^https?:\/\//i.test(s.url||'')&&<a href={s.url} target="_blank" rel="noopener noreferrer">Open public source</a>}{s.group==='DOCUMENTS'&&<button type="button" className="dur-button" onClick={()=>download(s)}><Download size={15}/> Download original version</button>}</details>)}</section>})}
   <button type="button" className="dur-button" onClick={()=>{setResult(null);setQuestion(asked+'\nFollow-up: ');setAsked('')}}>Ask a follow-up (edit the previous question)</button>
  </article>}
 </section>
}
