import {useEffect,useRef,useState} from 'react';
import {useOutletContext} from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import {BookOpen,Check,ChevronDown,Globe2,History,Loader2,MessageSquare,Plus,Search,Send,ShieldCheck,Sparkles,Trash2,Pencil,Copy,ExternalLink} from 'lucide-react';
import '../components/dania/workspace.css';
import {citationCatalog,citationName} from '../lib/daniaCitations.js';

/* DANIA visual vocabulary; AI-6 has distinct API, chat state and persistence. */
const API='/api/ai-6';
const LEADERS=['National Administrator','National Leadership','Provincial Administrator'];
function makeId(){
 if(window.crypto?.randomUUID)return window.crypto.randomUUID();
 const bytes=new Uint8Array(16);window.crypto.getRandomValues(bytes);
 bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
 const h=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
 return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join('-');
}
async function request(path,options={}){
 const response=await fetch(API+path,{cache:'no-store',...options,headers:{
  Authorization:'Bearer '+(window.localStorage.getItem('bawaslu_access_token')||''),
  ...(options.headers||{})
 }});
 const data=await response.json().catch(()=>({}));
 if(!response.ok){
  const error=new Error(typeof data.detail==='string'?data.detail:'AI-6 request failed ('+response.status+')');
  error.status=response.status;
  throw error;
 }
 return data;
}
function safeUrl(raw){
 try{const u=new URL(raw);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null;}catch{return null}
}
// Only cite verified source records; model-authored URLs never create links.
function sourceUrl(source){
 for(const raw of [source?.resolved_url,source?.url]){
  const url=safeUrl(raw);
  if(url)return url;
 }
 return null;
}
function sourceTip(source){
 const url=sourceUrl(source);
 let domain='';
 try{domain=url?new URL(url).hostname.replace(/^www\./,''):'';}catch{}
 return [source?.title,domain,source?.published_at].filter(Boolean).join(' · ')||'Verified public source';
}
function SourceChip({source}){
 const label=source.label+' · '+citationName(source);
 const href=sourceUrl(source);
 if(!href)return <span data-testid="ai6-source-unavailable" className="dania-inline-citation cursor-not-allowed" title="Source link unavailable">{label} · Link unavailable</span>;
 return <a data-testid="ai6-inline-citation" data-citation-id={source.label} className="dania-inline-citation"
  href={href} target="_blank" rel="noopener noreferrer" title={sourceTip(source)}>
  {label} <ExternalLink size={10} className="inline-block align-middle" aria-hidden="true"/>
 </a>;
}
function Markdown({value,sources}){
 const catalog=citationCatalog(sources||[]);
 const {byId,byUrl}=catalog;
 // Retain the evidence ID in a controlled local marker. The renderer below
 // resolves it into a direct original-site link; it does NOT navigate in-page.
 const formatted=String(value||'').replace(/\[\[([A-Z0-9:_-]{3,80})\]\]/g,(_,id)=>
  byId.has(id)?'['+id+'](#ai6-source-'+id+')':'[unverified citation]');
 const resolve=href=>{
  if(typeof href!=='string')return null;
  for(const prefix of ['#ai6-source-','#ai5-source-','#dania-source-']){
   if(href.startsWith(prefix))return byId.get(href.slice(prefix.length))||null;
  }
  return byUrl.get(href)||null;
 };
 return <ReactMarkdown skipHtml components={{
  a:({href,children})=>{
   const entry=resolve(href);
   return entry?<SourceChip source={entry}/>:<span>{children}</span>;
  },img:()=>null
 }}>{formatted}</ReactMarkdown>;
}
function Answer({result}){
 const a=result?.answer||{},sources=result?.sources||[];
 const [copyState,setCopyState]=useState('');
 async function copyAnswer(){
  try{
   if(!navigator.clipboard?.writeText)throw Error('Clipboard unavailable');
   await navigator.clipboard.writeText([a.title,a.body,a.draft].filter(Boolean).join('\n\n'));
   setCopyState('Copied');
  }catch{setCopyState('Copy unavailable')}
 }
 return <article className="dania-response space-y-3 rounded-xl border border-slate-200 bg-white p-4 md:p-5" data-testid="ai6-answer">
  <div className="flex flex-wrap items-center justify-between gap-2">
   <p className="flex items-center gap-2 text-sm font-semibold text-[#173950]"><Sparkles size={16}/> AI-6 · {result.mode==='BAWASLU_ACTION'?'BAWASLU Action':'General Research'}</p>
   <button type="button" data-testid="ai6-copy-answer" onClick={copyAnswer} className="inline-flex items-center gap-1 rounded-lg border px-3 py-1.5 text-xs text-[#173950] hover:bg-slate-50"><Copy size={13}/>{copyState||'Copy answer'}</button>
  </div>
  {a.title&&<h3 className="text-lg font-semibold text-[#173950]">{a.title}</h3>}
  <div className="dania-rich-answer" data-testid="ai6-answer-body"><Markdown value={a.body} sources={sources}/></div>
  {!!a.draft&&<section className="rounded-lg bg-slate-50 p-3"><strong>Draft for human review</strong><div className="dania-rich-answer"><Markdown value={a.draft} sources={sources}/></div></section>}
  {!!a.table?.columns?.length&&<div className="overflow-x-auto" role="region" aria-label="Answer table" tabIndex={0}><table className="w-full border-collapse text-sm"><thead><tr>{a.table.columns.map((c,i)=><th className="border p-2 text-left" key={i}>{c}</th>)}</tr></thead><tbody>{(a.table.rows||[]).map((row,i)=><tr key={i}>{row.map((c,j)=><td key={j} className="border p-2"><Markdown value={c} sources={sources}/></td>)}</tr>)}</tbody></table></div>}
  {!!a.open_questions?.length&&<details className="rounded-lg border p-3"><summary>Unresolved questions</summary>{a.open_questions.map((q,i)=><div key={i}><Markdown value={q} sources={sources}/></div>)}</details>}
  <details data-testid="ai6-research-trail" className="rounded-lg border p-3">
   <summary className="cursor-pointer text-sm font-semibold">Sources · {sources.length} public pages</summary>
   {!sources.length&&<p className="mt-2 text-sm">No readable public sources were retrieved.</p>}
   {citationCatalog(sources).rows.map(s=><section id={'ai6-source-'+s.id} key={s.id} data-testid="ai6-source-row" className="mt-2 border-t pt-2 text-sm">
    <span className="text-xs font-semibold text-slate-500">{s.label} · {citationName(s)}</span>
    <div className="font-medium">{s.title||s.id}</div>
    <p className="text-xs text-slate-500">{s.published_at||'Publication date unavailable'}</p>
    {sourceUrl(s)?<a href={sourceUrl(s)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-blue-800 underline" title={sourceTip(s)}>Open source <ExternalLink size={12} aria-hidden="true"/></a>:<span className="text-xs text-amber-700">Source link unavailable</span>}
   </section>)}
  </details>
  <p className="text-xs text-slate-500">Research: {result.research_status||'unknown'} · Answer: {result.synthesis_status||'unknown'}. Human review required for official conclusions.</p>
 </article>;
}
export default function AI6Assistant({workspace='OPERATIONAL'}){
 const {access}=useOutletContext()||{};
 const allowed=workspace!=='MANAGEMENT'||LEADERS.includes(access?.role);
 const [cid,setCid]=useState(makeId),[messages,setMessages]=useState([]),[saved,setSaved]=useState([]),[savedId,setSavedId]=useState(null);
 const [question,setQuestion]=useState(''),[mode,setMode]=useState('GENERAL_RESEARCH'),[busy,setBusy]=useState(false);
 const [historyOpen,setHistoryOpen]=useState(true),[search,setSearch]=useState(''),[loading,setLoading]=useState(true);
 const [error,setError]=useState(''),[historyError,setHistoryError]=useState(''),[saveStatus,setSaveStatus]=useState('Ready');
 const [readiness,setReadiness]=useState(null);
 const [sessionExpired,setSessionExpired]=useState(false);
 const pending=useRef(null);
 function authRequired(e){
  if(e?.status!==401)return false;
  setSessionExpired(true);
  setReadiness({status:'AUTH_REQUIRED',detail:'Sign in again to continue.'});
  return true;
 }
 const filtered=saved.filter(x=>String(x.title||'').toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
 async function reload(){
  try{const r=await request('/saved');setSaved(r.saved_chats||[]);setHistoryError('');}
  catch(e){setHistoryError(authRequired(e)?'Sign in again to load your chat history.':'Could not load AI-6 chat history: '+e.message)}
 }
 useEffect(()=>{
  let active=true;
  request('/readiness').then(r=>{if(active)setReadiness(r)})
   .catch(e=>{if(active){if(!authRequired(e))setReadiness({status:'UNAVAILABLE',detail:e.message})}});
  request('/saved').then(r=>{if(active)setSaved(r.saved_chats||[]);})
   .catch(e=>{if(active)setHistoryError(authRequired(e)?'Sign in again to load your chat history.':'Could not load AI-6 chat history: '+e.message)})
   .finally(()=>{if(active)setLoading(false)});
  return ()=>{active=false};
 },[]);
 const leave=()=>!['Could not save','History full'].includes(saveStatus)||window.confirm('This chat may contain unsaved answers. Leave anyway?');
 function clear(){
  if(busy||!leave())return;
  setCid(makeId());setMessages([]);setSavedId(null);setQuestion('');setError('');setSaveStatus('Ready');pending.current=null;
 }
 async function open(item){
  if(busy||!leave())return;
  try{
   const row=await request('/saved/'+encodeURIComponent(item.id));
   setCid(row.conversation_id);setMessages(row.messages||[]);setSavedId(row.id);setQuestion('');
   setSaveStatus('Saved');setError('');pending.current=null;
  }catch(e){if(!authRequired(e))setError('Could not open chat: '+e.message)}
 }
 async function rename(item){
  if(busy)return;
  const title=window.prompt('Rename AI-6 chat',item.title);
  if(title===null)return;
  if(!title.trim()){setError('A non-empty title is required.');return;}
  try{await request('/saved/'+encodeURIComponent(item.id),{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:title.trim()})});await reload();}
  catch(e){if(!authRequired(e))setError('Could not rename chat: '+e.message)}
 }
 async function remove(item){
  if(busy||!window.confirm('Delete AI-6 chat "'+item.title+'"?'))return;
  try{
   await request('/saved/'+encodeURIComponent(item.id),{method:'DELETE'});
   if(savedId===item.id){setCid(makeId());setMessages([]);setSavedId(null);setQuestion('');setSaveStatus('Ready');pending.current=null;}
   await reload();
  }catch(e){if(!authRequired(e))setError('Could not delete chat: '+e.message)}
 }
 async function send(e){
  e.preventDefault();
  if(busy||!allowed||readiness?.status!=='READY'||!question.trim())return;
  const text=question.trim();
  if(!pending.current||pending.current.question!==text||pending.current.cid!==cid)pending.current={id:makeId(),question:text,cid};
  setBusy(true);setError('');setSaveStatus('Saving…');
  try{
   const r=await request('/chat',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({conversationId:cid,requestId:pending.current.id,question:text,mode,
     actionMode:workspace==='MANAGEMENT'?'MANAGEMENT':'OPERATIONAL',sourceMode:'WEB_ONLY'})});
   if(!r.answer){
    const reason={
     CURRENT_EVIDENCE_UNAVAILABLE:'No readable current sources were found. Try a broader question or verify the source directly.',
     MODEL_TIMEOUT:'The answer model timed out. Please retry your question.',
     MODEL_NOT_CONFIGURED:'The AI model is not configured. Ask the administrator to check the server credentials.',
     MODEL_NETWORK_ERROR:'The answer service is temporarily unreachable. Retry after checking connectivity.',
     MODEL_LANGUAGE_MISMATCH:'AI-6 could not produce a reliable answer in the requested language. Please retry.'
    };
    setError(reason[r.synthesis_status]||'AI-6 could not complete this answer ('+(r.synthesis_status||'unavailable')+'). Your question is preserved for retry.');
    setSaveStatus('Ready');return;
   }
   setMessages(old=>[...old,{role:'user',text},{role:'assistant',data:r}]);
   setQuestion('');pending.current=null;
   if(r.save_status==='SAVED'&&r.saved_chat_id){setSavedId(r.saved_chat_id);setSaveStatus('Saved');await reload();}
   else if(r.save_status==='HISTORY_FULL'){
    // Server returned the completed answer; this is a persistence warning,
    // not a failed question. Unsaved turns cannot be used as follow-up
    // context by the server. Never misrepresent them as auto-saved.
    setSaveStatus('History full');setError('');
   }else{setSaveStatus('Could not save');setError(r.save_error||'This answer was not saved; copy before leaving.');}
  }catch(ex){
   if(authRequired(ex)){
    // The request was rejected before the AI ran. Keep the draft and
    // idempotency request ID so the user can safely retry after sign-in.
    setSaveStatus('Ready');
    setError('');
   }else{
    setSaveStatus('Could not save');
    setError('Request failed: '+ex.message+'. Retry the same question.');
   }
  }
  finally{setBusy(false)}
 }
 async function recheckSession(){
  try{
   const r=await request('/readiness');
   setReadiness(r);
   setSessionExpired(false);
   setError('');
   await reload();
  }catch(e){
   if(!authRequired(e)){
    setSessionExpired(false);
    setReadiness({status:'UNAVAILABLE',detail:e.message});
   }
  }
 }
 if(!allowed)return <div role="alert">Management AI-6 requires an authorized leadership role.</div>;
 return <main data-testid="ai6-page" data-i18n-exempt="true" className="dania-workspace mx-auto max-w-[1440px]">
  <header className="dania-workspace-header rounded-xl bg-[#173950] p-4 text-white">
   <div><h1 className="flex items-center gap-2 text-xl font-bold"><Sparkles size={21}/> AI-6 Assistant</h1>
   </div>
   <div className="flex flex-wrap items-center gap-2">
    <button type="button" data-testid="ai6-history-toggle" aria-expanded={historyOpen} onClick={()=>setHistoryOpen(x=>!x)} className="inline-flex items-center gap-2 rounded-lg border border-white/40 px-3 py-2 text-xs"><History size={15}/> History <ChevronDown size={13}/></button>
    <button type="button" data-testid="ai6-new-chat" disabled={busy} onClick={clear} className="inline-flex items-center gap-2 rounded-lg bg-white px-3 py-2 text-xs font-semibold text-[#173950]"><Plus size={15}/> New chat</button>
    <span data-testid="ai6-save-indicator" className="inline-flex items-center gap-1 text-xs"><Check size={14}/>{saveStatus==='Saved'?'Saved automatically':saveStatus==='Saving…'?'Saving…':saveStatus==='History full'?'History full · unsaved':saveStatus==='Could not save'?'Not saved':'Auto-save on'}</span>
   </div>
  </header>
  {sessionExpired&&<div data-testid="ai6-signin-required" role="alert" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
   <p>Your sign-in session has expired or is invalid. Your question is still in the editor. Sign in again in a new tab, return here, and check your session before pressing Send.</p>
   <div className="mt-2 flex flex-wrap items-center gap-3">
    <a data-testid="ai6-sign-in-again" href={'/login?returnTo='+encodeURIComponent(window.location.pathname+window.location.search)}
       target="_blank" rel="noopener noreferrer" className="rounded-lg bg-[#173950] px-3 py-2 text-xs font-semibold text-white">Sign in again</a>
    <button data-testid="ai6-recheck-session" type="button" onClick={recheckSession} className="rounded-lg border border-amber-400 px-3 py-2 text-xs font-semibold">Check session</button>
   </div>
  </div>}
  {readiness&&readiness.status!=='READY'&&!sessionExpired&&<div data-testid="ai6-readiness" role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
   {readiness.status==='MODEL_NOT_CONFIGURED'?'AI-6 is not ready: the model credentials are not configured.': 'AI-6 is not ready: '+(readiness.detail||'Please verify the private chat database.')}
  </div>}
  {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
  {saveStatus==='History full'&&<p data-testid="ai6-history-full-warning" role="status" className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">Your question was answered, but this conversation could not be saved because AI-6 history is full. You can continue asking independent QA questions. Unsaved messages are not retained as follow-up context; for context-aware follow-ups, use an existing saved chat with room or delete an old chat. Copy any unsaved answers before leaving.</p>}
  <div data-testid="ai6-layout" className={'dania-workspace-grid '+(historyOpen?'dania-history-open':'')}>
   <aside className="dania-history-panel rounded-xl border bg-white p-3" hidden={!historyOpen} data-testid="ai6-history-panel">
    <div className="flex items-center gap-2 text-[#173950]"><History size={18}/><h2 className="font-semibold">Your conversations</h2></div>
    <p className="text-xs text-slate-500">AI-6 chats save automatically, separate from AI-5 and DANIA.</p>
    <label className="flex items-center gap-2 rounded-lg border p-2"><Search size={15}/><input aria-label="Search AI-6 history" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search conversations" className="w-full min-w-0 bg-transparent text-sm"/></label>
    {loading&&<p role="status" className="text-sm">Loading chat history…</p>}
    {historyError&&<p role="alert" className="text-xs text-red-700">{historyError}</p>}
    {!loading&&!historyError&&!filtered.length&&<p className="text-xs text-slate-500">No conversations match your search.</p>}
    <nav aria-label="AI-6 saved chats" className="space-y-2">
     {filtered.map(item=><div key={item.id} data-testid="ai6-saved-item" className={'dania-history-card rounded-lg border '+(savedId===item.id?'border-rose-300 bg-rose-50':'border-slate-200')}>
      <button type="button" disabled={busy} onClick={()=>open(item)} className="dania-history-open-button"><MessageSquare size={15}/><span className="dania-history-title">{item.title}</span></button>
      <div className="dania-history-meta"><time dateTime={item.updated_at}>{item.updated_at?new Date(item.updated_at).toLocaleDateString():'Saved'}</time>
       <div className="dania-history-actions"><button type="button" disabled={busy} aria-label={'Rename '+item.title} onClick={()=>rename(item)}><Pencil size={13}/></button>
        <button type="button" disabled={busy} aria-label={'Delete '+item.title} onClick={()=>remove(item)}><Trash2 size={13}/></button></div>
      </div>
     </div>)}
    </nav>
   </aside>
   <section className="dania-conversation-panel min-w-0">
    <div className="rounded-xl border bg-white p-3 text-sm">
     <div className="flex items-center gap-2"><label htmlFor="ai6-mode" className="font-medium">Conversation mode</label>
      <select id="ai6-mode" value={mode} disabled={busy} onChange={e=>setMode(e.target.value)} className="rounded-lg border p-2"><option value="GENERAL_RESEARCH">General Research</option><option value="BAWASLU_ACTION">BAWASLU Action</option></select>
      <span className="ml-auto inline-flex items-center gap-1 text-xs text-slate-500"><Globe2 size={14}/> Public WWW only</span></div>
     <p className="mt-2 text-xs text-slate-500">Knowledge Depository and internal SmartRadar retrieval are not connected to AI-6 yet.</p>
    </div>
    <div className="dania-thread space-y-4" data-testid="ai6-thread" aria-live="polite">
     {!messages.length&&<div className="mx-auto max-w-xl py-8 text-center"><Sparkles size={30} className="mx-auto text-[#173950]"/><h2 className="mt-3 text-2xl font-semibold text-[#173950]">How can I help you today?</h2>
      <p className="mt-2 text-sm text-slate-500">Ask a question about public information or draft material for human review.</p>
      <div className="mt-5 grid gap-2 sm:grid-cols-2">{['Explain impartial election observation.','How can a public claim be verified?'].map(value=><button key={value} type="button" onClick={()=>setQuestion(value)} className="rounded-lg border bg-white p-3 text-left text-sm hover:bg-slate-50">{value}</button>)}</div>
     </div>}
     {messages.map((m,i)=>m.role==='user'?<div key={i} data-testid="ai6-user-message" className="ml-auto max-w-[90%] rounded-xl bg-[#e8edf4] p-3 text-sm">{m.text}</div>:<Answer key={m.data?.turn_id||i} result={m.data||{}}/>)}
     {busy&&<p role="status" className="flex items-center gap-2 text-sm"><Loader2 className="animate-spin" size={16}/> Researching and preparing answer…</p>}
    </div>
    <section className="dania-composer sticky bottom-2 rounded-xl border bg-white p-3 shadow-md">
     {!!messages.length&&<p data-testid="ai6-chat-save-banner" role="status" className="mb-2 flex items-center gap-1 text-xs text-slate-600"><ShieldCheck size={14}/>{saveStatus==='Saved'?'Conversation saved automatically':saveStatus==='History full'?'Answer displayed · not saved · follow-up context unavailable':saveStatus==='Could not save'?'Warning: this answer is not fully saved':'Your AI-6 history is private'}</p>}
     <form onSubmit={send} className="space-y-2"><label htmlFor="ai6-question" className="text-xs font-semibold">Ask AI-6</label>
      <textarea id="ai6-question" aria-label="Ask AI-6" maxLength={3200} rows={3} value={question} disabled={busy} onChange={e=>{setQuestion(e.target.value);if(pending.current?.question!==e.target.value.trim())pending.current=null}}
       onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent?.isComposing){e.preventDefault();e.currentTarget.form?.requestSubmit()}}}
       placeholder="Ask anything about public information…" className="w-full rounded-lg border p-3 text-sm"/>
      <div className="flex items-center justify-between"><span className="inline-flex items-center gap-1 text-xs text-slate-500"><BookOpen size={14}/> Public evidence only · Shift+Enter for a new line</span>
       <button type="submit" data-testid="ai6-send" disabled={busy||readiness?.status!=='READY'||!question.trim()} className="intel-button inline-flex items-center gap-2"><Send size={15}/> Send</button></div>
     </form>
    </section>
   </section>
  </div>
 </main>;
}
