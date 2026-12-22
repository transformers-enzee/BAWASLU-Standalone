import {CalendarDays,Info} from 'lucide-react';
import {Popover,PopoverTrigger,PopoverContent} from '@/components/ui/popover';
import {ELECTORAL_CYCLE_CONTEXT as cycle} from '@/lib/electoralPhase.mjs';

export default function ElectoralPhasePanel({language}){
 const T=(en,id)=>language==='id'?id:en;
 return <section data-testid="electoral-current-phase" aria-label={T('Current electoral phase','Fase pemilu saat ini')} className="min-w-0 rounded-[10px] border-2 border-[#b9c4ce] bg-white px-4 py-3 flex items-center gap-3">
  <span className="shrink-0 rounded-lg bg-[#f9e8e9] p-2.5 text-[#801b24]"><CalendarDays size={21} aria-hidden="true"/></span>
  <div className="min-w-0 flex-1">
   <div className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
    {T('Current electoral phase','Fase pemilu saat ini')}
    <Popover>
     <PopoverTrigger asChild><button type="button" aria-label={T('Electoral phase information','Informasi fase pemilu')} className="rounded p-0.5 text-slate-500 hover:bg-slate-100 focus-visible:ring-2 focus-visible:ring-[#801b24]"><Info size={14}/></button></PopoverTrigger>
     <PopoverContent align="end" sideOffset={8} className="w-72 max-w-[calc(100vw-24px)] border-[1.5px] border-[#c1cbd4] bg-white text-sm">
      <p className="font-semibold">{T('Electoral calendar','Kalender pemilu')}</p>
      <p className="mt-2 text-slate-600">{T('The official electoral calendar is not connected. The current and next phases will be shown when confirmed dates are available.','Kalender pemilu resmi belum terhubung. Fase saat ini dan berikutnya akan ditampilkan ketika tanggal terkonfirmasi tersedia.')}</p>
     </PopoverContent>
    </Popover>
   </div>
   <p className="mt-0.5 break-words text-base font-bold text-[#202a36]">{cycle.current?T(...cycle.current):T('Not configured','Belum dikonfigurasi')}</p>
   <p className="mt-1 text-xs leading-snug text-slate-500">{T('Official dates unavailable','Tanggal resmi belum tersedia')} <span aria-hidden="true">·</span> {T('Next: Not announced','Berikutnya: Belum diumumkan')}</p>
  </div>
 </section>;
}
