import {useEffect,useId,useRef,useState} from 'react';
import {ChevronDown,Search,Check} from 'lucide-react';
import {filterOptions,selectedOptionLabel} from './officerDecisionReferences.mjs';

// Fixed option selection, bounded scroll, bilingual search, keyboard-accessible buttons.
export default function OfficerReferenceDropdown({value,options,onChange,label,placeholder,disabled=false,searchable=false,language='en',testId}){
 const [open,setOpen]=useState(false),[q,setQ]=useState('');
 const root=useRef(null),trigger=useRef(null),search=useRef(null),id=useId();
 const T=(en,indo)=>language==='id'?indo:en;
 const selectedText=selectedOptionLabel(options,value,placeholder);
 const rows=filterOptions(options,q);
 useEffect(()=>{if(!open)return;const outside=e=>{if(!root.current?.contains(e.target))setOpen(false)};document.addEventListener('pointerdown',outside);if(searchable)search.current?.focus();return()=>document.removeEventListener('pointerdown',outside)},[open,searchable]);
 useEffect(()=>{setOpen(false);setQ('')},[disabled]);
 const choose=v=>{onChange(v);setOpen(false);setQ('');trigger.current?.focus()};
 return <div ref={root} data-i18n-exempt="true" className="relative mt-1" onKeyDown={e=>{if(e.key==='Escape'&&open){e.stopPropagation();setOpen(false);trigger.current?.focus()}}}>
 <button ref={trigger} type="button" data-testid={testId} aria-label={label+(value?': '+selectedText:'')} value={value||''} title={selectedText} aria-expanded={open&&!disabled} aria-controls={id} disabled={disabled} className="intel-input w-full min-h-[42px] h-auto text-left whitespace-normal flex items-center justify-between gap-2 disabled:opacity-60" onClick={()=>{setQ('');setOpen(x=>!x)}}><span key={value||'empty'} data-testid={testId?testId+'-selected':undefined} className="block flex-1 min-w-0 whitespace-normal break-words text-sm leading-snug">{selectedText}</span><ChevronDown size={15} className="shrink-0"/></button>
 {open&&!disabled&&<div id={id} className="relative z-20 mt-1 rounded-md border border-slate-200 bg-white shadow-lg">
 {searchable&&<div className="flex items-center gap-2 border-b px-2 py-2"><Search size={15} className="text-slate-400"/><input ref={search} aria-label={T('Search options','Cari pilihan')} className="intel-input w-full text-sm" value={q} onChange={e=>setQ(e.target.value)} placeholder={T('Search by name or code…','Cari nama atau kode…')}/></div>}
 <div className="max-h-64 overflow-y-auto overscroll-contain p-1" role="group" aria-label={label}>
 <button type="button" className="block w-full rounded px-3 py-2 text-left text-xs text-slate-500 hover:bg-slate-100" onClick={()=>choose('')}>{T('Clear selection','Hapus pilihan')}</button>
 {rows.map(o=><button type="button" key={o.value} aria-pressed={value===o.value} className="flex w-full items-start gap-2 rounded px-3 py-2 text-left hover:bg-slate-100 focus-visible:ring-2" onClick={()=>choose(o.value)}><span className="flex-1 min-w-0"><span className="block text-sm font-medium break-words">{o.label}</span>{o.sub&&<span className="block text-xs text-slate-500">{o.sub}</span>}</span>{value===o.value&&<Check size={16} className="shrink-0 text-[#236e64]"/>}</button>)}
 {!rows.length&&<p className="px-3 py-2 text-xs text-slate-500">{T('No matching options','Tidak ada pilihan yang cocok')}</p>}</div></div>}
 </div>
}
