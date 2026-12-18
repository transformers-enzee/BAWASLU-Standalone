import {useEffect,useId,useRef,useState} from 'react';
import {ChevronDown,Search,Check} from 'lucide-react';
import {filterOptions,selectedOptionLabel} from './officerDecisionReferences.mjs';

// Regional-only combobox: keep Human Review reference controls untouched.
export default function RegionalProvinceCombobox({value,options,onChange,label,placeholder,disabled=false,language='en',testId,large=false}){
 const [open,setOpen]=useState(false),[query,setQuery]=useState(''),[dirty,setDirty]=useState(false),[active,setActive]=useState(-1);
 const root=useRef(null),input=useRef(null),id=useId();
 const T=(en,indo)=>language==='id'?indo:en;
 const selectedText=value?selectedOptionLabel(options,value,''):'';
 const rows=filterOptions(options,dirty?query:'');
 const visible=[{value:'',label:T('Clear selection','Hapus pilihan')},...rows];
 const close=()=>{setOpen(false);setDirty(false);setQuery('');setActive(-1)};
 const begin=()=>{if(disabled||open)return;setQuery(selectedText);setDirty(false);setActive(-1);setOpen(true)};
 const choose=v=>{if(v===''||options.some(o=>o.value===v)){onChange(v);close();input.current?.blur()}};
 useEffect(()=>{if(!open)return;const outside=e=>{if(!root.current?.contains(e.target))close()};document.addEventListener('pointerdown',outside);return()=>document.removeEventListener('pointerdown',outside)},[open]);
 useEffect(()=>{if(disabled)close()},[disabled]);
 useEffect(()=>{if(open&&active>=0)document.getElementById(id+'-'+active)?.scrollIntoView({block:'nearest'})},[open,active,id]);
 const keyDown=e=>{
  if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();close();return}
  if(e.key==='Tab'){close();return}
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(!open){begin();setActive(e.key==='ArrowDown'?0:visible.length-1)}else setActive(i=>e.key==='ArrowDown'?Math.min(visible.length-1,i+1):Math.max(0,i<0?visible.length-1:i-1));return}
  if(e.key==='Enter'&&open&&active>=0&&visible[active]){e.preventDefault();choose(visible[active].value)}
 };
 return <div ref={root} className="relative mt-1" data-i18n-exempt="true" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))close()}}>
  <div className="relative">
   <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"/>
   <input ref={input} type="text" data-testid={testId} role="combobox" aria-label={label} aria-autocomplete="list" aria-haspopup="listbox" aria-expanded={open&&!disabled} aria-controls={id} aria-activedescendant={open&&active>=0?id+'-'+active:undefined} autoComplete="off" disabled={disabled} value={open?query:selectedText} placeholder={open?T('Search province…','Cari provinsi…'):placeholder} className={'intel-input w-full !pl-9 !pr-9 disabled:opacity-60 '+(large?'min-h-[46px] !text-base font-medium':'min-h-[42px] text-sm')} onFocus={e=>{begin();e.target.select()}} onClick={e=>{if(!open){begin();e.target.select()}}} onChange={e=>{setOpen(true);setQuery(e.target.value);setDirty(true);setActive(0)}} onKeyDown={keyDown}/>
   <button type="button" tabIndex={-1} aria-label={open?T('Close province options','Tutup pilihan provinsi'):T('Open province options','Buka pilihan provinsi')} disabled={disabled} onMouseDown={e=>e.preventDefault()} onClick={()=>{if(open)close();else{begin();input.current?.focus();input.current?.select()}}} className="absolute right-1 top-1/2 -translate-y-1/2 p-2 text-slate-500"><ChevronDown size={15} className={open?'rotate-180':''}/></button>
  </div>
  {open&&!disabled&&<div id={id} role="listbox" aria-label={label} data-testid="cc-province-floating-options" className="absolute left-0 right-0 top-full z-50 mt-1 max-h-60 overflow-y-auto overscroll-contain rounded-md border border-slate-200 bg-white p-1 shadow-lg">
    {visible.map((o,i)=><div key={o.value||'clear'} id={id+'-'+i} role="option" aria-selected={String(value||'')===String(o.value)} onMouseDown={e=>e.preventDefault()} onClick={()=>choose(o.value)} onMouseEnter={()=>setActive(i)} className={'flex items-center justify-between gap-2 rounded px-3 cursor-pointer '+(large?'py-2.5 text-base font-medium ':'py-2 text-sm ')+(i===active?'bg-[#edf5f1] text-[#236e64]':'text-slate-700 hover:bg-slate-50')+(o.value?'':large?' text-sm text-slate-500':' text-xs text-slate-500')}><span className="break-words">{o.label}</span>{o.value&&value===o.value&&<Check size={15} className="shrink-0 text-[#236e64]"/>}</div>)}
    {!rows.length&&<p className="px-3 py-2 text-xs text-slate-500">{T('No matching provinces','Tidak ada provinsi yang cocok')}</p>}
  </div>}
 </div>
}
