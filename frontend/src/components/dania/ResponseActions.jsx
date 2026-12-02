import {useState} from 'react';
import {AlignLeft,Minimize2,Languages,Copy,RotateCcw,Loader2} from 'lucide-react';
export default function ResponseActions({item,variants,selected,onSelect,onTransform,disabled,canTransform}){
 const [pending,setPending]=useState(''),[error,setError]=useState(''),[copied,setCopied]=useState(false),[language,setLanguage]=useState('English');
 const [showTranslate,setShowTranslate]=useState(false);
 const run=async(action,lang='')=>{
  if(pending||disabled||!canTransform)return;
  const key=action+(lang?':'+lang:'');setError('');setCopied(false);
  if(variants[key]){onSelect(variants[key]);setShowTranslate(false);return;}
  setPending(action);
  try{await onTransform(action,lang);setShowTranslate(false)}catch(e){setError(e.message||'Action unavailable. Original answer retained.')}finally{setPending('')}
 };
 async function copy(){
  const a=item.answer||{},table=a.table||{};
  const text=selected?.text||[a.body,table.title,...(table.columns?.length?[table.columns.join(' | '),...(table.rows||[]).map(row=>row.join(' | '))]:[]),a.draft,...(a.open_questions||[])].filter(Boolean).join('\n\n');
  try{await navigator.clipboard.writeText(text);setCopied(true);setError('')}catch{setError('Clipboard unavailable. Select and copy the answer manually.')}
 }
 const controls=[['Summarize',AlignLeft,'summarize'],['Simplify',Minimize2,'simplify']];
 return <section data-testid="dania-response-actions" className="rounded-lg border border-slate-200 bg-slate-50 p-2" aria-label="Response actions">
  <div className="flex flex-wrap items-center gap-1.5">
   {controls.map(([name,Icon,key])=><button type="button" key={key} disabled={disabled||!!pending||!canTransform} onClick={()=>run(key)} className="intel-ghost text-xs"><Icon size={14}/>{name}</button>)}
   <button type="button" disabled={disabled||!!pending||!canTransform} aria-expanded={showTranslate} onClick={()=>setShowTranslate(v=>!v)} className="intel-ghost text-xs"><Languages size={14}/> Translate</button>
   <button type="button" onClick={copy} className="intel-ghost text-xs"><Copy size={14}/>{copied?'Copied':'Copy response'}</button>
   {selected&&<button type="button" disabled={!!pending} onClick={()=>{onSelect(null);setCopied(false)}} className="intel-ghost text-xs"><RotateCcw size={14}/> Restore original</button>}
  </div>
  {showTranslate&&<div className="mt-2 flex flex-wrap items-center gap-2"><label className="text-xs">Translate to <select aria-label="Translation language" className="ml-1 rounded border bg-white p-1.5" value={language} onChange={e=>setLanguage(e.target.value)}>{['English','Indonesian','Malay','Mandarin Chinese','Arabic','Japanese','French','Spanish'].map(l=><option key={l}>{l}</option>)}</select></label><button type="button" disabled={disabled||!!pending||!canTransform} onClick={()=>run('translate',language)} className="intel-ghost text-xs">Apply translation</button></div>}
  {Object.keys(variants).length>0&&<div className="mt-2 flex flex-wrap items-center gap-1.5"><span className="text-xs text-slate-600">Saved versions:</span>{Object.values(variants).map(v=><button type="button" key={v.key} aria-pressed={selected?.key===v.key} disabled={!!pending} onClick={()=>{onSelect(v);setCopied(false)}} className="rounded border bg-white px-2 py-1 text-xs">{v.label}</button>)}</div>}
  {!canTransform&&<p className="mt-1 text-xs text-slate-600">Save this chat and select the answer’s original source mode to transform it.</p>}
  {pending&&<p role="status" className="mt-1 flex items-center gap-1 text-xs"><Loader2 size={13} className="animate-spin"/> Creating {pending} version…</p>}
  {error&&<p role="alert" className="mt-1 text-xs text-red-800">{error}</p>}
 </section>;
}
