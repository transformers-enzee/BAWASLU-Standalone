import {useEffect,useRef,useState} from 'react';
import {Target,Radar,Search,Compass,Network,LoaderCircle} from 'lucide-react';
import {base44} from '@/api/base44Client';
import {briefingPresentation} from '@/lib/commandCentreExecutive.mjs';
export default function ExecutiveSituationBriefing({current,status,operations,language,historical,params,onGenerated}){
 const T=(en,id)=>language==='id'?id:en,lang=language==='id'?'id':'en';
 const [run,setRun]=useState({key:'',state:'idle',error:''});
 const attempted=useRef(new Set()),latest=useRef(null);
 const semantic=current?.semantic, draft=semantic?.results?.[lang];
 const fallback=briefingPresentation(current,operations,language);
 const p=draft?{...draft,focusText:null,matched:fallback?.matched}:fallback;
 const key=semantic?.selection_key||'';
 const cooldown=!!semantic?.cooldowns?.[lang];
 const shouldGenerate=!!(key&&params&&semantic?.available&&semantic?.can_generate&&!draft&&!cooldown);
 latest.current={params,onGenerated,language:lang,view:operations?'operations':'reputation'};
 // Wait for a settled authorized selection. The server independently rechecks
 // ACL, fingerprint, cache, single-flight, opt-in and budget on every POST.
 useEffect(()=>{
  if(!shouldGenerate||attempted.current.has(key))return;
  let active=true;
  const controller=new AbortController();
  const timer=setTimeout(async()=>{
   if(!active||attempted.current.has(key))return;
   attempted.current.add(key);
   setRun({key,state:'loading',error:''});
   const input=latest.current;
   try{
    await base44.inboxHumanReview.generateCommandCentreBriefing({...input.params,view:input.view,language:input.language},controller.signal);
    if(active){setRun({key,state:'complete',error:''});latest.current.onGenerated?.()}
   }catch(e){if(active)setRun({key,state:'error',error:e?.message||'Semantic analysis unavailable'})}
  },800);
  return()=>{active=false;clearTimeout(timer);controller.abort()};
 },[key,shouldGenerate]);
 const pending=shouldGenerate&&(run.key!==key||run.state==='idle'||run.state==='loading');
 const error=run.key===key&&run.state==='error'?run.error:'';
 const fmt=n=>Number(n).toLocaleString(language==='id'?'id-ID':'en-US');
 return <article data-testid="cc-executive-briefing" className="rounded-xl border border-slate-200 bg-white p-5 md:p-6 shadow-sm space-y-5">
 <div className="flex flex-wrap justify-between gap-2 text-xs font-medium"><span className="tracking-wide text-[#236e64]">{operations?T('EXECUTIVE SUPERVISION BRIEFING','BRIEFING PENGAWASAN PIMPINAN'):T('INSTITUTIONAL BRIEFING','BRIEFING INSTITUSI')}</span><span className="text-slate-500">{draft?T('AI analytical draft','Draf analisis AI'):T('Initial evidence synthesis','Sintesis bukti awal')}{historical?' · '+T('Historical','Historis'):''}</span></div>
 {pending&&<div role="status" className="flex items-center gap-2 text-sm text-[#236e64]"><LoaderCircle size={16} className="animate-spin shrink-0"/>{T('Analyzing intelligence…','Menganalisis intelijen…')}</div>}
 {!draft&&!pending&&current?.eligible_cases>0&&<p role="status" className="text-xs text-slate-500">{!semantic?.enabled?T('Preliminary screening · semantic analysis not enabled.','Screening awal · analisis semantik belum diaktifkan.'):!semantic.can_generate?T('Preliminary screening · semantic analysis requires authorized administrator access.','Screening awal · analisis semantik memerlukan akses administrator berwenang.'):!semantic.available?T('Preliminary screening · selection exceeds the semantic analysis limit.','Screening awal · pilihan melebihi batas analisis semantik.'):cooldown?T('Preliminary screening · semantic analysis temporarily unavailable.','Screening awal · analisis semantik sementara tidak tersedia.'):error?T('Preliminary screening · semantic analysis could not be completed.','Screening awal · analisis semantik tidak dapat diselesaikan.'):T('Preliminary screening · semantic analysis not available for this selection.','Screening awal · analisis semantik belum tersedia untuk pilihan ini.')}</p>}
 {error&&<p role="alert" className="text-xs text-[#801b24]">{error}</p>}
 {pending&&!draft?<div className="space-y-3 py-3" aria-busy="true"><div className="h-6 w-3/4 animate-pulse rounded bg-slate-100"/><div className="h-4 w-full animate-pulse rounded bg-slate-100"/><div className="h-4 w-2/3 animate-pulse rounded bg-slate-100"/></div>:!p?<p role="status" className="text-sm text-slate-600">{current?T('Executive synthesis unavailable for this response.','Sintesis eksekutif belum tersedia untuk respons ini.'):status}</p>:<>
 <div className="space-y-2"><h3 className="text-2xl font-semibold tracking-tight leading-snug text-slate-900">{p.headline}</h3><p className="text-sm leading-relaxed text-slate-600">{p.summary}</p></div>
 {current.eligible_cases>0&&<>
 {draft&&<div className="space-y-3 border-t border-slate-100 pt-4"><h4 className="flex items-center gap-2 text-sm font-semibold"><Network size={17} className="text-[#236e64]"/>{T('Key intelligence observations','Observasi intelijen utama')}</h4>{draft.observations.map((o,i)=><div key={i} className="border-l-2 border-[#cfe2da] pl-3 space-y-1"><p className="text-sm font-medium">{o.title}</p><p className="text-sm text-slate-600">{o.finding}</p><p className="text-xs text-slate-500">{o.context} · {o.evidence.length} {T('cited records','catatan dirujuk')}</p></div>)}</div>}
 <div className="grid md:grid-cols-2 gap-5 border-t border-slate-100 pt-4">
  <div className="flex gap-3 items-start"><span className="rounded-lg bg-[#edf5f1] p-2.5 text-[#236e64] shrink-0"><Target size={20}/></span><div className="space-y-1 min-w-0"><h4 className="text-sm font-semibold">{operations?T('Supervision focus','Fokus pengawasan'):T('Institutional focus','Fokus institusi')}</h4><p className="text-sm font-medium text-slate-800">{p.focus||T('Specific focus not established','Fokus spesifik belum ditetapkan')}</p>{!draft&&<p className="text-sm text-slate-600">{p.focusText||T('Inspect original evidence first.','Tinjau bukti asli terlebih dahulu.')}</p>}</div></div>
  <div className="flex gap-3 items-start"><span className="rounded-lg bg-[#f6f3ed] p-2.5 text-[#927345] shrink-0"><Radar size={20}/></span><div className="space-y-1 min-w-0"><h4 className="text-sm font-semibold">{operations?T('Early warning & prevention','Peringatan dini dan pencegahan'):T('Potential improvement','Potensi perbaikan')}</h4><p className="text-sm text-slate-600">{p.prevention||T('No specific prevention or improvement opportunity established.','Belum ada peluang pencegahan atau perbaikan spesifik yang ditetapkan.')}</p><p className="text-xs text-slate-500">{T('Conditional guidance · not a risk forecast','Arahan bersyarat · bukan prediksi risiko')}</p></div></div>
 </div>
 <div className="rounded-lg bg-[#f6f8f8] p-4 space-y-2"><h4 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Search size={16}/>{operations?T('What BAWASLU still needs to know','Yang masih perlu diketahui BAWASLU'):T('What remains unclear','Yang masih belum jelas')}</h4><ul className="list-disc pl-5 space-y-1 text-sm text-slate-600">{p.gaps.map(g=><li key={g}>{g}</li>)}</ul></div>
 <div className="flex gap-3 items-start rounded-lg bg-[#edf5f1] p-4"><Compass size={20} className="text-[#236e64] shrink-0 mt-0.5"/><div className="space-y-1"><h4 className="text-sm font-semibold text-[#236e64]">{T('Leadership direction','Arahan pimpinan')}</h4><p className="text-sm text-slate-700">{p.direction}</p></div></div>
 </>}
 <div className="border-t border-slate-100 pt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-500"><span>{fmt(current.eligible_cases)} {T('eligible records','catatan memenuhi syarat')}</span><span>{fmt(current.direct_records)} {T('AI monitoring','pemantauan AI')}</span><span>{fmt(current.reviewed_cases)} {T('officer reviewed','review officer')}</span>{draft?<span>{fmt(draft.records)} {T('records supplied','catatan disertakan')}</span>:<span>{fmt(p.matched)} {T('theme-matched','cocok dengan tema')}</span>}</div>
 <p className="text-xs leading-relaxed text-slate-500">{draft?T('AI draft based on bounded excerpts and officer classifications. '+draft.truncated_records+' excerpts truncated; '+draft.no_text_records+' without source text. Exact quotes validated, but interpretation requires review. No official schedule, risk forecast or legal conclusion.','Draf AI berdasarkan kutipan terbatas dan klasifikasi officer. '+draft.truncated_records+' kutipan dipotong; '+draft.no_text_records+' tanpa teks sumber. Kutipan divalidasi, tetapi interpretasi perlu ditinjau. Bukan jadwal resmi, prediksi risiko atau kesimpulan hukum.'):T('Initial synthesis uses original-source phrase matches and effective officer classifications. Themes may overlap. Publication dates are not event dates. No official schedule, corroboration, risk ranking or prediction is inferred.', 'Sintesis awal menggunakan kecocokan frasa sumber asli dan klasifikasi efektif officer. Tema dapat tumpang tindih. Tanggal publikasi bukan tanggal kejadian. Tidak menyimpulkan jadwal resmi, penguatan bukti, peringkat risiko atau prediksi.')}</p>
 </>}
 </article>
}
