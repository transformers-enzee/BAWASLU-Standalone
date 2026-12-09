import {useEffect,useRef,useState} from 'react';
import {Target,Radar,Search,Compass,Network,Sparkles} from 'lucide-react';
import {base44} from '@/api/base44Client';
import {briefingPresentation} from '@/lib/commandCentreExecutive.mjs';
export default function ExecutiveSituationBriefing({current,status,operations,language,historical,params,onGenerated}){
 const T=(en,id)=>language==='id'?id:en,lang=language==='id'?'id':'en';
 const [busy,setBusy]=useState(false),[error,setError]=useState('');
 const controller=useRef(null);
 useEffect(()=>()=>controller.current?.abort(),[]);
 const semantic=current?.semantic, draft=semantic?.results?.[lang];
 const fallback=briefingPresentation(current,operations,language);
 const p=draft?{...draft,focusText:null,matched:fallback?.matched}:fallback;
 const generate=async()=>{
  if(busy||!semantic?.available||!semantic?.can_generate||!params)return;
  const c=new AbortController();controller.current=c;setBusy(true);setError('');
  try{await base44.inboxHumanReview.generateCommandCentreBriefing({...params,view:operations?'operations':'reputation',language:lang},c.signal);if(!c.signal.aborted)onGenerated?.()}
  catch(e){if(!c.signal.aborted)setError(e?.message||T('Generation failed','Pembuatan briefing gagal'))}
  finally{if(!c.signal.aborted)setBusy(false)}
 };
 const fmt=n=>Number(n).toLocaleString(language==='id'?'id-ID':'en-US');
 return <article data-testid="cc-executive-briefing" className="rounded-xl border border-slate-200 bg-white p-5 md:p-6 shadow-sm space-y-5">
 <div className="flex flex-wrap justify-between gap-2 text-xs font-medium"><span className="tracking-wide text-[#236e64]">{operations?T('EXECUTIVE SUPERVISION BRIEFING','BRIEFING PENGAWASAN PIMPINAN'):T('INSTITUTIONAL BRIEFING','BRIEFING INSTITUSI')}</span><span className="text-slate-500">{draft?T('AI analytical draft','Draf analisis AI'):T('Initial evidence synthesis','Sintesis bukti awal')}{historical?' · '+T('Historical','Historis'):''}</span></div>
 {semantic?.can_generate&&current?.eligible_cases>0&&<div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2">
  <div className="min-w-0"><p className="text-xs font-medium text-slate-700">{draft?T('Semantic briefing available','Briefing semantik tersedia'):T('Semantic briefing pilot','Pilot briefing semantik')}</p><p className="text-xs text-slate-500">{!semantic.enabled?T('Disabled or not configured by administrator.','Belum diaktifkan atau dikonfigurasi administrator.'):!semantic.available?T('Narrow the selection to at most '+semantic.max_records+' records.','Persempit pilihan hingga maksimal '+semantic.max_records+' catatan.'):draft?T('Cached for the unchanged selection.','Tersimpan sementara untuk pilihan yang tidak berubah.'):T('One paid AI request on explicit generation; source excerpts only.','Satu permintaan AI berbayar saat dibuat secara eksplisit; hanya kutipan sumber.')}</p></div>
  {semantic.available&&!draft&&<button type="button" disabled={busy} onClick={generate} className="inline-flex items-center gap-2 rounded-md bg-[#236e64] px-3 py-2 text-sm font-medium text-white disabled:opacity-50"><Sparkles size={15}/>{busy?T('Generating…','Membuat…'):T('Generate AI briefing','Buat briefing AI')}</button>}
 </div>}
 {error&&<p role="alert" className="text-sm text-[#801b24]">{error}</p>}
 {!p?<p role="status" className="text-sm text-slate-600">{current?T('Executive synthesis unavailable for this response.','Sintesis eksekutif belum tersedia untuk respons ini.'):status}</p>:<>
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
