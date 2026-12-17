import {useState} from 'react';
import {CircleAlert,FileSearch,ChevronRight,MapPin,ClipboardList,ChevronDown,X} from 'lucide-react';
import {Popover,PopoverTrigger,PopoverContent} from '@/components/ui/popover';
import {groupTitle} from './CommandCentreLive';
import {topicLabel} from '@/lib/bawasluFeedback.mjs';

const panel='rounded-[10px] border border-[#dfe4e8] bg-white min-w-0';
const electoralPanel='rounded-[10px] border-2 border-[#b9c4ce] bg-white min-w-0';
const secondary='inline-flex items-center justify-center gap-2 rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-slate-50';
const primary='inline-flex items-center justify-center gap-2 rounded-[7px] bg-[#801b24] px-3 py-2 text-sm font-semibold text-white hover:bg-[#a52a2f]';

function ActionsPopover({actions,language,index}){
 const [open,setOpen]=useState(false);
 const T=(en,id)=>language==='id'?id:en;
 const popup='electoral-recommendations-'+index;
 return <div className="relative shrink-0" onMouseEnter={()=>setOpen(true)} onMouseLeave={()=>setOpen(false)} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setOpen(false)}} onKeyDown={e=>{if(e.key==='Escape')setOpen(false)}}>
   <button type="button" aria-label={T('Recommended actions','Rekomendasi tindakan')} aria-expanded={open} aria-controls={popup}
    onFocus={()=>setOpen(true)} onClick={()=>setOpen(true)} className="rounded-full p-1 text-[#b54b25] hover:bg-orange-50 focus-visible:ring-2 focus-visible:ring-orange-500">
    <CircleAlert size={23}/>
   </button>
   {open&&<div id={popup} role="region" aria-label={T('Recommended actions','Rekomendasi tindakan')}
     className="absolute right-0 top-full z-30 w-[min(18rem,75vw)] rounded-lg border border-[#e3d4cf] bg-white p-3 text-sm shadow-lg">
     <h5 className="font-semibold text-[#a52a2f] border-b pb-2">{T('Recommended Actions','Rekomendasi Tindakan')}</h5>
     <ol className="list-decimal pl-5 mt-2 space-y-2 leading-relaxed">{actions.map((a,i)=><li key={i}>{a[language]}</li>)}</ol>
   </div>}
 </div>;
}

function ElectoralActionsPopover({actions,language}){
 const [open,setOpen]=useState(false);
 const T=(en,id)=>language==='id'?id:en;
 const label=T('Recommended Actions','Rekomendasi Tindakan');
 return <Popover open={open} onOpenChange={setOpen}>
   <PopoverTrigger asChild>
    <button type="button" className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-[#eadad7] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#922b28] hover:bg-[#fdf6f4] focus-visible:ring-2 focus-visible:ring-[#a52a2f]">
     <ClipboardList size={15} aria-hidden="true" className="shrink-0"/><span className="text-left">{label}</span><ChevronDown size={14} aria-hidden="true" className={'shrink-0 transition-transform '+(open?'rotate-180':'')}/>
    </button>
   </PopoverTrigger>
   <PopoverContent align="end" sideOffset={8} collisionPadding={12} aria-label={label} className="w-[calc(100vw_-_1.5rem)] max-w-sm max-h-[min(70vh,var(--radix-popover-content-available-height))] overflow-y-auto rounded-xl border-[1.5px] border-[#c1cbd4] bg-white p-0 shadow-lg">
    <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b-[1.5px] border-[#c1cbd4] bg-[#faf5f4] px-4 py-3">
     <h5 className="flex items-center gap-2 text-sm font-semibold text-[#801b24]"><ClipboardList size={17} aria-hidden="true" className="shrink-0"/>{label}</h5>
     <button type="button" onClick={()=>setOpen(false)} aria-label={T('Close recommended actions','Tutup rekomendasi tindakan')} className="shrink-0 rounded-md p-1 text-slate-600 hover:bg-[#f0e3e1] focus-visible:ring-2 focus-visible:ring-[#a52a2f]"><X size={17}/></button>
    </div>
    <ol className="list-none divide-y divide-[#c1cbd4] px-4 py-1">
     {actions.map((a,i)=><li key={i} className="flex items-start gap-3 py-3">
      <span aria-hidden="true" className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#f8eae7] text-xs font-bold text-[#922b28]">{i+1}</span>
      <p className="min-w-0 break-words text-sm leading-relaxed text-slate-700">{a[language]}</p>
     </li>)}
    </ol>
   </PopoverContent>
 </Popover>;
}

function Metadata({card,evidence,language,priority,perspective}){
 const T=(en,id)=>language==='id'?id:en;
 const rows=card.evidence_ids.map(k=>evidence[k]).filter(Boolean);
 if(perspective==='reputation'){
  const offices=[...new Set(rows.flatMap(r=>(r.office_references||[]).map(o=>o.label)))];
  const categories=[...new Set(rows.flatMap(r=>Object.keys(r.institutional_topics||{}).map(k=>topicLabel(k,language))))];
  const reviewed=rows.filter(r=>r.reviewed).length;
  const requiresReview=rows.some(r=>r.source_stage==='AI_REVIEW_REQUIRED'&&!r.reviewed);
  return <div className="mt-1.5 text-xs text-slate-600 space-y-1">
    <p className="flex items-start gap-1.5"><MapPin aria-hidden="true" size={15} className="shrink-0 text-[#a52a2f]"/><span>{offices.length?T('Office references: ','Rujukan kantor: ')+offices.join(' · '):T('Location not established','Lokasi belum ditetapkan')}</span></p>
    <p className={'font-semibold '+(reviewed===rows.length?'text-[#236e64]':'text-amber-800')}>{requiresReview?T('AI signal · Human Review required','Sinyal AI · perlu Tinjauan Petugas'):reviewed===rows.length?T('Officer reviewed','Ditinjau petugas'):reviewed?T('Mixed officer-reviewed and AI-assessed feedback','Gabungan masukan ditinjau petugas dan dinilai AI'):T('AI-assessed public perception','Persepsi publik dinilai AI')}</p>
    {!!categories.length&&<p className="font-medium break-words">{categories.join(' · ')}</p>}
  </div>;
 }
 const places=[...new Set(rows.filter(r=>r.province).map(r=>[r.city,r.province].filter(Boolean).join(', ')))];
 const mentions=[...new Set(rows.flatMap(r=>r.mentions||[]))];
 const aiPriority=rows.some(r=>r.source_stage==='AI_PRIORITY_REVIEW_REQUIRED');
 const categories=[...new Set(rows.flatMap(r=>r.correction_basis?[groupTitle({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:r.correction_basis},language)]:(r.topics||[])))];
 const sourceOnly=!places.length&&!(priority&&!aiPriority)&&mentions.length>0;
 const location=places.length?places.join(' · '):priority&&!aiPriority?T('Incident location undetermined','Lokasi kejadian belum ditentukan'):mentions.length?mentions.join(', '):T('Location not established','Lokasi belum ditetapkan');
 const locationHint=sourceOnly?T('Location mentioned by sources; not a verified jurisdiction.','Lokasi disebut oleh sumber; bukan yurisdiksi terverifikasi.'):undefined;
 return <div className="mt-2 space-y-1.5 text-xs text-slate-600">
  <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
   <p className="flex min-w-0 items-start gap-1.5" title={locationHint}><MapPin aria-hidden="true" size={15} className="mt-px shrink-0 text-[#a52a2f]"/><span className="break-words">{location}{sourceOnly&&<span className="sr-only"> — {locationHint}</span>}</span></p>
   {priority&&aiPriority&&<span title={T('AI-assessed signal. Human Review required before case preparation.','Sinyal dinilai AI. Tinjauan petugas diperlukan sebelum persiapan kasus.')} className="inline-flex shrink-0 items-center rounded-full bg-amber-50 px-2 py-1 font-semibold text-amber-800">{T('AI assessment','Penilaian AI')}</span>}
  </div>
  {!!categories.length&&<p className="font-medium break-words">{categories.slice(0,3).join(' · ')}</p>}
 </div>;
}

function Card({card,index,language,evidence,priority,onEvidence,onRelated,perspective}){
 const T=(en,id)=>language==='id'?id:en;
 const electoral=perspective!=='reputation';
 return <article className={(electoral?electoralPanel:panel)+' flex flex-col gap-3 p-4'+(electoral&&priority?' self-start':'')} data-testid={perspective==='reputation'?'bawaslu-priority-card':priority?'electoral-priority-card':'electoral-fyi-card'}>
  <div className="flex flex-wrap items-center justify-between gap-2">
   <span className={'inline-block rounded-md px-2.5 py-1 text-xs font-bold '+(priority?'bg-[#fbe9df] text-[#a43717]':'bg-[#e5f3ea] text-[#17633b]')}>{priority?T('Priority','Prioritas'):T('For Your Information','Buat Diketahui')}</span>
   {priority&&electoral&&<ElectoralActionsPopover actions={card.actions} language={language}/>}
  </div>
  <div>
   <div className="flex items-start gap-2"><h3 className={priority?'text-lg md:text-xl font-bold leading-snug break-words flex-1 min-w-0':'text-base font-bold leading-snug break-words flex-1 min-w-0'}>{card.title[language]}</h3>
    {priority&&!electoral&&<ActionsPopover actions={card.actions} language={language} index={index}/>}
   </div>
   <Metadata card={card} evidence={evidence} language={language} priority={priority} perspective={perspective}/>
  </div>
  <div className={(electoral?'border-t-[1.5px] border-[#c1cbd4]':'border-t')+' pt-3 space-y-3'}>
   {priority&&<h4 className="font-semibold text-sm">{T('Intelligence','Intelijen')}</h4>}
   <p className="text-sm leading-relaxed break-words text-slate-800">{card.intelligence[language]}</p>
   {priority&&<div className={'space-y-1.5'+(electoral?' rounded-lg border-[1.5px] border-[#c1cbd4] bg-slate-50 p-3':'')}><h4 className="font-semibold text-sm">{T('Why It Matters','Mengapa Penting')}</h4><p className="text-sm leading-relaxed break-words text-slate-700">{card.why[language]}</p></div>}
  </div>
  <div className={'mt-auto gap-2 pt-3 '+(electoral?'border-t-[1.5px] border-[#c1cbd4] ':'border-t ')+(electoral&&priority?'grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]':'flex flex-col')}>
   <button type="button" className={secondary+' min-w-0'} onClick={()=>onEvidence(card)}><FileSearch size={16} className="shrink-0"/><span>{T('View Evidence','Lihat Bukti')}</span><ChevronRight size={15} className="shrink-0"/></button>
   {priority&&<button type="button" onClick={()=>onRelated(card)} className={primary+' min-w-0'}><span>{T('View Related Intelligence','Lihat Intelijen Terkait')}</span><ChevronRight size={15} className="shrink-0"/></button>}
  </div>
 </article>;
}

export default function ElectoralGeneratedPriority({generated,language,onEvidence,onRelated,status,perspective="electoral"}){
 const lang=language==='id'?'id':'en',T=(en,id)=>lang==='id'?id:en;
 if(!generated)return <p role="status" className={(perspective==='reputation'?panel:electoralPanel)+' p-4 text-sm text-slate-600'}>{status}</p>;
 const {output,evidence}=generated;
 const priorities=output.priorities||[],fyi=output.fyi||[];
 if(perspective==='reputation')return priorities.length?<div className="grid gap-3 lg:grid-cols-2" data-testid="bawaslu-generated-grid">{priorities.map((card,i)=><Card key={i} card={card} index={i} language={lang} evidence={evidence} priority onEvidence={onEvidence} onRelated={onRelated} perspective={perspective}/>)}</div>:<p className="text-sm text-slate-600">{T('No supported institutional priority in this selection.','Tidak ada prioritas institusional yang didukung bukti pada pilihan ini.')}</p>;

 // Empty slots report the real absence of supported intelligence; never
 // supply example cards or re-label generic discussion as a violation.
 return <div className="grid gap-3 lg:grid-cols-2" data-testid="electoral-generated-grid">
   {Array.from({length:3},(_,i)=>priorities[i]?<Card key={i} card={priorities[i]} index={i} language={lang} evidence={evidence} priority onEvidence={onEvidence} onRelated={onRelated}/>:<div key={i} className={electoralPanel+' p-4 min-h-[100px] flex items-center justify-center text-center text-sm text-slate-500'}>{T('No further supported priority intelligence.','Tidak ada intelijen prioritas tambahan yang didukung bukti.')}</div>)}
   <div className="grid gap-3 content-start lg:grid-rows-2" data-testid="electoral-fyi-stack">
    {Array.from({length:2},(_,i)=>fyi[i]?<Card key={i} card={fyi[i]} index={i} language={lang} evidence={evidence} onEvidence={onEvidence}/>:<div key={i} className={electoralPanel+' p-4 min-h-[100px] flex items-center justify-center text-center text-sm text-slate-500'}>{T('No further supported information.','Tidak ada informasi tambahan yang didukung bukti.')}</div>)}
   </div>
 </div>;
}
