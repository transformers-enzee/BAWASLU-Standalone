import {useEffect,useRef,useState} from 'react';
import {Target,Radar,Search,Compass,Network,LoaderCircle} from 'lucide-react';
import {base44} from '@/api/base44Client';
export default function ExecutiveSituationBriefing({current,status,operations,language,historical,params,onGenerated}){
 const T=(en,id)=>language==='id'?id:en,lang=language==='id'?'id':'en';
 const [run,setRun]=useState({key:'',state:'idle',error:''});
 const attempted=useRef(new Set()),latest=useRef(null);
 const semantic=current?.semantic, draft=semantic?.results?.[lang];
 const p=draft||null;
 const saved=current?.saved_briefing;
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
 return <article data-testid="cc-executive-briefing" className="rounded-xl border border-slate-200 bg-white p-5 md:p-6 shadow-sm space-y-5">
 <div className="flex flex-wrap justify-between gap-2 text-xs font-medium"><span className="tracking-wide text-[#236e64]">{operations?T('EXECUTIVE SUPERVISION BRIEFING','BRIEFING PENGAWASAN PIMPINAN'):T('INSTITUTIONAL BRIEFING','BRIEFING INSTITUSI')}</span><span className="text-slate-500">{draft?T('AI analytical draft','Draf analisis AI'):T('Saved assessment overview','Ringkasan penilaian tersimpan')}{historical?' · '+T('Historical','Historis'):''}</span></div>
 {pending&&<div role="status" className="flex items-center gap-2 text-sm text-[#236e64]"><LoaderCircle size={16} className="animate-spin shrink-0"/>{T('Analyzing intelligence…','Menganalisis intelijen…')}</div>}
 {!draft&&!pending&&current?.eligible_cases>0&&<p role="status" className="text-xs text-slate-500">{!semantic?.enabled?T('Preliminary screening · semantic analysis not enabled.','Screening awal · analisis semantik belum diaktifkan.'):!semantic.can_generate?T('Preliminary screening · semantic analysis requires authorized administrator access.','Screening awal · analisis semantik memerlukan akses administrator berwenang.'):!semantic.available?T('Preliminary screening · selection exceeds the semantic analysis limit.','Screening awal · pilihan melebihi batas analisis semantik.'):cooldown?T('Preliminary screening · semantic analysis temporarily unavailable.','Screening awal · analisis semantik sementara tidak tersedia.'):error?T('Preliminary screening · semantic analysis could not be completed.','Screening awal · analisis semantik tidak dapat diselesaikan.'):T('Preliminary screening · semantic analysis not available for this selection.','Screening awal · analisis semantik belum tersedia untuk pilihan ini.')}</p>}
 {error&&<details className="text-xs text-slate-500"><summary className="cursor-pointer">{T('Analysis status details','Rincian status analisis')}</summary><p role="alert" className="mt-1">{error}</p></details>}
 {pending&&!draft?<div className="space-y-3 py-3" aria-busy="true"><div className="h-6 w-3/4 animate-pulse rounded bg-slate-100"/><div className="h-4 w-full animate-pulse rounded bg-slate-100"/><div className="h-4 w-2/3 animate-pulse rounded bg-slate-100"/></div>:!p?<p role="status" className="text-sm text-slate-600">{current?current.eligible_cases?T('Executive analysis is not yet available for this selection.','Analisis eksekutif belum tersedia untuk pilihan ini.'):T('No eligible intelligence in this selection.','Tidak ada intelijen yang memenuhi syarat pada pilihan ini.'):status}</p>:<>
 <div className="space-y-2"><h3 className="text-2xl font-semibold tracking-tight leading-snug text-slate-900">{p.headline}</h3><p className="text-sm leading-relaxed text-slate-600">{p.summary}</p></div>
 {current.eligible_cases>0&&<>
 {draft&&<div className="space-y-3 border-t border-slate-100 pt-4"><h4 className="flex items-center gap-2 text-sm font-semibold"><Network size={17} className="text-[#236e64]"/>{T('What BAWASLU should pay attention to','Yang perlu diperhatikan BAWASLU')}</h4>{draft.observations.map((o,i)=><div key={i} className="border-l-2 border-[#cfe2da] pl-3 space-y-1"><p className="text-sm font-medium">{o.title}</p><p className="text-sm text-slate-600">{o.finding}</p><p className="text-xs text-slate-500">{o.context}</p><details className="text-xs text-slate-600"><summary className="cursor-pointer text-[#236e64]">{T('View supporting evidence','Lihat bukti pendukung')}</summary><div className="space-y-2 mt-2">{o.evidence.map((e,j)=><div key={j} className="border-l border-slate-200 pl-2"><p className="whitespace-pre-wrap break-words">“{e.quote}”</p><p className="text-slate-500">{T('Campaign/source reference','Referensi kampanye/sumber')}: {e.id}</p></div>)}</div></details></div>)}</div>}
 <div className="grid md:grid-cols-2 gap-5 border-t border-slate-100 pt-4">
  <div className="flex gap-3 items-start"><span className="rounded-lg bg-[#edf5f1] p-2.5 text-[#236e64] shrink-0"><Target size={20}/></span><div className="space-y-1 min-w-0"><h4 className="text-sm font-semibold">{operations?T('Supervision focus','Fokus pengawasan'):T('Institutional focus','Fokus institusi')}</h4><p className="text-sm font-medium text-slate-800">{p.focus||T('Specific focus not established','Fokus spesifik belum ditetapkan')}</p>{!draft&&<p className="text-sm text-slate-600">{p.focusText||T('Inspect original evidence first.','Tinjau bukti asli terlebih dahulu.')}</p>}</div></div>
  <div className="flex gap-3 items-start"><span className="rounded-lg bg-[#f6f3ed] p-2.5 text-[#927345] shrink-0"><Radar size={20}/></span><div className="space-y-1 min-w-0"><h4 className="text-sm font-semibold">{operations?T('Early warning & prevention','Peringatan dini dan pencegahan'):T('Potential improvement','Potensi perbaikan')}</h4><p className="text-sm text-slate-600">{p.prevention||T('No specific prevention or improvement opportunity established.','Belum ada peluang pencegahan atau perbaikan spesifik yang ditetapkan.')}</p><p className="text-xs text-slate-500">{T('Conditional guidance · not a risk forecast','Arahan bersyarat · bukan prediksi risiko')}</p></div></div>
 </div>
 <div className="rounded-lg bg-[#f6f8f8] p-4 space-y-2"><h4 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Search size={16}/>{operations?T('What BAWASLU still needs to know','Yang masih perlu diketahui BAWASLU'):T('What remains unclear','Yang masih belum jelas')}</h4><ul className="list-disc pl-5 space-y-1 text-sm text-slate-600">{p.gaps.map(g=><li key={g}>{g}</li>)}</ul></div>
 <div className="flex gap-3 items-start rounded-lg bg-[#edf5f1] p-4"><Compass size={20} className="text-[#236e64] shrink-0 mt-0.5"/><div className="space-y-1"><h4 className="text-sm font-semibold text-[#236e64]">{T('Leadership direction','Arahan pimpinan')}</h4><p className="text-sm text-slate-700">{p.direction}</p></div></div>
 </>}
 <p className="text-xs leading-relaxed text-slate-500">{T('AI analytical draft · source interpretations require verification.','Draf analisis AI · interpretasi sumber perlu diverifikasi.')}</p>
 </>}
 {!draft&&!pending&&current?.eligible_cases>0&&<div className="space-y-3">
  <h4 className="text-sm font-semibold text-slate-800">{T('Issues described in saved assessments','Persoalan dalam penilaian tersimpan')}</h4>
  {saved?.observations?.length?saved.observations.map((o,i)=><div key={i} className="border-l-2 border-[#cfe2da] pl-3 space-y-1"><p className="text-sm text-slate-800 font-medium">{o.description}</p><p className="text-sm text-slate-600">“{o.quote}”</p><p className="text-xs text-slate-500">{T('Saved AI annotation · unverified interpretation','Anotasi AI tersimpan · interpretasi belum diverifikasi')}{o.publication_date?' · '+o.publication_date:''}</p></div>):<p className="text-sm text-slate-600">{T('No reusable source-quoted annotation is available for this selection. A specific supervision conclusion cannot be established from saved labels alone.','Tidak tersedia anotasi dengan kutipan sumber yang dapat digunakan kembali. Kesimpulan pengawasan spesifik tidak dapat ditetapkan hanya dari label tersimpan.')}</p>}
  <p className="text-xs text-slate-500">{T('These are selected examples, not a ranked or comprehensive situation assessment.','Ini adalah contoh terpilih, bukan penilaian situasi lengkap atau peringkat prioritas.')}</p>
 </div>}
 </article>
}
