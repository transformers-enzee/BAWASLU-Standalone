import {ChevronRight} from 'lucide-react';
import {priorityBriefing} from '@/lib/commandCentrePriority.mjs';

// Executive summary of the exact visible Priority Intelligence cards.
// This component deliberately never initiates separate semantic generation.
export default function ExecutiveSituationBriefing({current,status,operations,language,historical,groups=[]}){
 const T=(en,id)=>language==='id'?id:en;
 const brief=priorityBriefing(groups,language,operations);
 return <article data-testid="cc-executive-briefing" className="rounded-xl border border-slate-200 border-l-4 border-l-[#801b24] bg-white shadow-sm overflow-hidden">
  <div className="grid lg:grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)]">
   <div className="px-4 py-4 md:px-5 md:py-4 space-y-2 min-w-0">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><h3 className="text-[11px] font-bold tracking-[.1em] uppercase text-[#801b24]">{operations?T('Supervision intelligence summary','Ringkasan intelijen pengawasan'):T('Institutional intelligence summary','Ringkasan intelijen institusi')}</h3><span className="text-xs text-slate-500">{T('From Priority Intelligence','Dari Intelijen Prioritas')}{historical?' · '+T('Historical','Historis'):''}</span></div>
    <p className="text-sm leading-relaxed text-slate-800 break-words" data-testid="cc-priority-derived-summary">{!current?status:brief.summary||T('No classified priority intelligence is available for this selection.','Tidak ada intelijen prioritas terklasifikasi pada pilihan ini.')}</p>
    {current&&brief.actions.length>0&&<p className="text-xs text-slate-500">{T('Initial overview of saved intelligence; not a new analytical or legal finding.','Ringkasan awal intelijen tersimpan; bukan temuan analitis atau hukum baru.')}</p>}
   </div>
   {current&&brief.actions.length>0&&<aside data-testid="cc-briefing-action-list" className="border-t lg:border-t-0 lg:border-l border-slate-200 bg-[#f8f9fa] px-4 py-4 space-y-2">
    <h4 className="text-[11px] font-bold uppercase tracking-[.12em] text-slate-600">{T('What needs attention','Yang perlu diperhatikan')}</h4>
    {brief.actions.map((item,i)=><a key={item.id} href={'#cc-priority-'+(i+1)} className="group flex items-start gap-2 py-1 text-left hover:text-[#236e64] focus-visible:ring-2 rounded" data-testid="cc-briefing-priority-link"><span className={'shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium '+(item.tone==='verify'?'bg-[#f8f0e1] text-[#926c27]':'bg-[#e7efeb] text-[#236e64]')}>{item.label}</span><span className="min-w-0 flex-1 text-xs leading-relaxed text-slate-700"><span className="font-medium">{item.title}: </span>{item.text}</span><ChevronRight size={13} className="shrink-0 mt-0.5 text-slate-400"/></a>)}
    <p className="text-[11px] text-slate-500">{T('Suggested review, not assigned work.','Usulan pemeriksaan, bukan penugasan.')}</p>
   </aside>}
  </div>
 </article>
}
