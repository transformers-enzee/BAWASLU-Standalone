import {ChevronRight,ClipboardList} from 'lucide-react';
import {priorityBriefing} from '@/lib/commandCentrePriority.mjs';

// Executive summary of the exact visible Priority Intelligence cards.
// This component deliberately never initiates separate semantic generation.
export default function ExecutiveSituationBriefing({current,status,operations,language,historical,groups=[],analysisContent=null,actionsOnly=false}){
 const T=(en,id)=>language==='id'?id:en;
 const brief=priorityBriefing(groups,language,operations);
 if(actionsOnly&&(!current||!brief.actions.length))return null;
 return <article data-testid="cc-executive-briefing" className="rounded-lg bg-white min-w-0">
  <div className={actionsOnly?'grid gap-4 items-start':'grid xl:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)] gap-4 items-start'}>
   {!actionsOnly&&(analysisContent||<div className="border-l-4 border-l-[#801b24] rounded-l-md px-4 py-3 md:px-5 space-y-3 min-w-0">
    <div className="space-y-1"><h3 className="text-lg md:text-xl font-semibold leading-snug text-[#801b24]">{operations?T('Supervision intelligence summary','Ringkasan intelijen pengawasan'):T('Institutional intelligence summary','Ringkasan intelijen institusi')}</h3><p className="text-sm text-slate-500">{T('From Priority Intelligence','Dari Intelijen Prioritas')}{historical?' · '+T('Historical','Historis'):''}</p></div>
    <p className="text-base leading-[1.85] text-slate-800 break-words" data-testid="cc-priority-derived-summary">{!current?status:brief.summary||T('No classified priority intelligence is available for this selection.','Tidak ada intelijen prioritas terklasifikasi pada pilihan ini.')}</p>
    {current&&brief.actions.length>0&&<p className="text-xs leading-relaxed text-slate-500 border-t border-slate-100 pt-3">{brief.hasSourceSubjects?T('Based on recognized source phrases and saved intelligence. Subjects may overlap; they are not verified incidents or legal findings.','Berdasarkan frasa sumber yang dikenali dan intelijen tersimpan. Topik dapat tumpang tindih; bukan kejadian terverifikasi atau temuan hukum.'):T('Based on saved intelligence; specific source circumstances still require review. Not a legal finding.','Berdasarkan intelijen tersimpan; kondisi spesifik sumber masih perlu diperiksa. Bukan temuan hukum.')}</p>}
   </div>)}
   {current&&brief.actions.length>0&&<aside data-testid="cc-briefing-action-list" className="rounded-lg border border-[#dce7e2] bg-[#f5f9f7] p-4 md:p-5 space-y-3">
    <h4 className="flex items-center gap-2 text-lg font-semibold text-[#236e64]"><ClipboardList size={19} className="shrink-0"/>{T('What needs attention','Yang perlu diperhatikan')}</h4>
    <div className="divide-y divide-slate-200">{brief.actions.map((item,i)=><a key={item.id} href={'#cc-priority-'+(i+1)} className="group flex items-center gap-3 py-3 first:pt-1 last:pb-1 text-left hover:text-[#236e64] focus-visible:ring-2 rounded" data-testid="cc-briefing-priority-link"><span className="min-w-0 flex-1 space-y-1.5"><span className="flex flex-wrap items-center gap-x-2 gap-y-1"><span className={'inline-flex rounded-md px-2 py-1 text-xs font-semibold '+(item.tone==='verify'?'bg-[#f8f0e1] text-[#926c27]':'bg-[#e4edf3] text-[#42698b]')}>{item.label}</span><span className="text-sm font-semibold text-slate-800">{item.title}</span></span><span className="block text-sm leading-relaxed text-slate-600">{item.text}</span></span><ChevronRight size={17} className="shrink-0 text-slate-400 group-hover:text-[#236e64]"/></a>)}</div>
    <p className="text-xs leading-relaxed text-slate-500">{T('Suggested review, not assigned work.','Usulan pemeriksaan, bukan penugasan.')}</p>
   </aside>}
  </div>
 </article>
}
