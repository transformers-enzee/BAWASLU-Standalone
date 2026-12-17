import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';
import {Clock,Info,Network,Flag} from 'lucide-react';
import IntelligenceVisual,{ActionSteps} from './IntelligenceVisual';
import {groupGuidance,groupVisual,priorityGroupLabel,prioritySourceSubjects} from '@/lib/commandCentrePriority.mjs';
import {liveSummaryScopeKey,liveSummaryRequestKey,liveSummaryState} from '@/lib/liveSummaryState.mjs';
export function reportingBounds(period,from,to){
 if(period==='all')return {};
 if(period==='custom')return from&&to&&from<=to?{date_from:from,date_to:to}:null;
 const days={'7d':7,'30d':30,'90d':90}[period];
 if(!days)return null;
 const end=new Date(),start=new Date(end);start.setUTCDate(start.getUTCDate()-days+1);
 return {date_from:start.toISOString().slice(0,10),date_to:end.toISOString().slice(0,10)};
}
export function useLiveSummary(access,params,reload,{retainOnRefresh=false}={}){
 const scopeKey=liveSummaryScopeKey(access,params),key=liveSummaryRequestKey(scopeKey,reload);
 const [response,setResponse]=useState(null);
 useEffect(()=>{
  // Never retain data across an authorization or filter boundary, including
  // logout/idle. Clearing here also prevents returning to a former selection
  // from exposing its previous response before the fresh read settles.
  setResponse(previous=>previous?.scopeKey===scopeKey?previous:null);
  if(!key)return;
  const c=new AbortController();
  const read=()=>base44.inboxHumanReview.commandCentreSummary(params,c.signal).then(data=>{if(!c.signal.aborted)setResponse({scopeKey,key,reload,loadedAt:Date.now(),data:data?.complete===true?data:null,error:data?.complete!==true?data?.reason||'INCOMPLETE':null})}).catch(error=>{if(!c.signal.aborted)setResponse({scopeKey,key,reload,loadedAt:Date.now(),error:error?.status===503&&(params?.electoral_compact||params?.bawaslu_workspace)?'BUSY':'READ_FAILED'})});
  // Coalesce rapid filter changes and React's setup/cleanup replay before
  // issuing an expensive electoral scan. Other workspaces retain their timing.
  const timer=(params?.electoral_compact||params?.bawaslu_workspace)?setTimeout(read,150):null;
  if(timer===null)read();
  return()=>{if(timer!==null)clearTimeout(timer);c.abort()};
 },[key]);
 return liveSummaryState(scopeKey,key,response,retainOnRefresh);
}
export function summaryStatus(response,T){
 return response.state==='loading'?T('Loading authorized intelligence…','Memuat intelijen yang diizinkan…'):response.state==='idle'?T('Select a valid period and authorized scope.','Pilih periode dan cakupan akses yang valid.'):response.state==='error'?(response.reason==='BUSY'?T('Intelligence is busy. Refresh shortly.','Intelijen sedang sibuk. Segarkan sesaat lagi.'):T('Intelligence unavailable. Refresh or use the existing data audit.','Intelijen tidak tersedia. Segarkan atau gunakan audit data yang tersedia.')):T('Intelligence loaded','Intelijen dimuat');
}
export function groupTitle(g,language){return priorityGroupLabel(g,language)}
const btn='rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50';
export function LivePriorityCard({group:g,rank,language,operations=true,onEvidence,onAction}){
 const T=(en,id)=>language==='id'?id:en,verify=g.type==='verify';
 const guidance=groupGuidance(g,language,operations),visual=groupVisual(g,language),sample=g.sample_annotation;
 const fmt=n=>Number(n||0).toLocaleString(language==='id'?'id-ID':'en-US');
 const title=guidance.title||groupTitle(g,language);
 const subjects=prioritySourceSubjects(g,language,operations);
 return <article id={'cc-priority-'+rank} data-testid="cc-live-priority" className="rounded-xl border border-slate-200 bg-white p-4 md:p-5 shadow-sm min-w-0 flex flex-col gap-4 scroll-mt-6">
 <div className="flex flex-wrap justify-between gap-2 items-center text-xs"><span className={'rounded-md px-2 py-1 font-medium '+(verify?'bg-[#f8f0e1] text-[#926c27]':'bg-[#eaf2ee] text-[#236e64]')}>{verify?T('Officer-classified · verification','Klasifikasi officer · verifikasi'):T('Monitoring · initial evidence','Pemantauan · bukti awal')}</span><span className="text-slate-500">{fmt(g.total)} {T('records','catatan')}</span></div>
 <div className="space-y-2"><h3 className="text-lg font-semibold leading-snug break-words text-slate-900">{title}</h3>{title!==groupTitle(g,language)&&<p className="text-xs text-slate-500">{T('Saved topic','Topik tersimpan')}: {groupTitle(g,language)}</p>}<p className="text-xs text-slate-600">{fmt(g.direct)} {T('AI monitoring','pemantauan AI')} · {fmt(g.reviewed)} {T('Officer reviewed','review officer')}</p></div>
 <div className="rounded-lg bg-[#f0f6f3] border border-[#e2ece7] p-3 space-y-2" data-testid="cc-priority-discovery"><h4 className="text-sm font-semibold flex gap-2 text-[#236e64]"><Network size={17} className="shrink-0"/>{T('What the evidence shows','Yang ditunjukkan bukti')}</h4>{sample?<><p className="text-sm font-medium leading-relaxed break-words">{sample.description}</p><p className="text-xs text-slate-500">{T('One saved AI annotation · unverified, not a group-level finding','Satu anotasi AI tersimpan · belum diverifikasi, bukan temuan seluruh kelompok')}{sample.publication_date?' · '+sample.publication_date:''}</p><details className="text-xs"><summary className="cursor-pointer text-[#236e64]">{T('View original quote','Lihat kutipan asli')}</summary><p className="mt-2 break-words whitespace-pre-wrap text-slate-600">“{sample.quote}”</p></details></>:<p className="text-sm text-slate-600">{verify?T('Officer decisions identify a potential violation category. The underlying issue still requires source examination.','Keputusan officer mengidentifikasi kategori potensi pelanggaran. Substansi tetap perlu diperiksa dari sumber.'):T('Records share a saved topic or concern label. No source-level analytical annotation is available for this group in the current overview.','Catatan memiliki label topik atau perhatian yang sama. Belum ada anotasi analitis tingkat sumber untuk kelompok ini pada ringkasan saat ini.')}</p>}</div>
 {subjects.length>0&&<div data-testid="cc-priority-source-subjects" className="rounded-lg border border-slate-200 px-3 py-2 space-y-1"><p className="text-xs font-semibold text-[#236e64]">{T('Recognized source subjects','Topik sumber yang dikenali')}</p><p className="text-sm text-slate-700">{subjects.map(x=>x.label).join(' · ')}</p><p className="text-xs text-slate-500">{T('Phrase matches, not verified events.','Kecocokan frasa, bukan kejadian terverifikasi.')}</p></div>}
 {visual&&<div className="rounded-lg bg-[#f6f8f7] p-3"><IntelligenceVisual visual={visual} language={language} hideReference/></div>}
 <div className="flex gap-2 items-start"><Info size={16} className="shrink-0 mt-0.5 text-[#236e64]"/><div><h4 className="text-sm font-semibold">{T('Why it matters','Mengapa penting')}</h4><p className="text-sm text-slate-600 leading-relaxed">{guidance.why}</p></div></div>
 <div className="flex gap-2 items-start"><Clock size={16} className="shrink-0 mt-0.5 text-slate-500"/><div><h4 className="text-sm font-semibold">{T('What remains unknown','Yang masih belum diketahui')}</h4><p className="text-sm text-slate-600">{T('Event timing, relationships and developments need verification; no forecast or urgency rating is available.','Waktu kejadian, hubungan dan perkembangan perlu diverifikasi; belum ada prediksi atau tingkat urgensi.')}</p></div></div>
 <div className="border-t pt-3 space-y-3"><h4 className="font-semibold text-[#236e64]">{T('Recommended actions','Rekomendasi tindakan')}</h4><p className="text-xs text-slate-500">{T('Suggested review checklist, not a confirmed assignment.','Usulan checklist pemeriksaan, bukan penugasan terkonfirmasi.')}</p><ActionSteps language={language} steps={guidance.steps}/><div className="flex gap-2 items-start rounded-lg bg-[#f1f6f3] p-3"><Flag size={16} className="text-[#236e64] shrink-0 mt-0.5"/><div><p className="text-xs font-semibold text-[#236e64]">{T('Expected outcome','Hasil yang diharapkan')}</p><p className="text-sm text-slate-700">{guidance.outcome}</p></div></div></div>
 <div className="mt-auto space-y-2"><details className="border-t pt-2"><summary className="text-sm font-medium cursor-pointer">{T('Prepared materials','Bahan kerja')}</summary><p className="text-sm mt-2">{T('Original source records and review classifications are available through View evidence. The checklist above is preparation guidance, not a generated work package.','Catatan sumber dan klasifikasi review tersedia melalui Lihat bukti. Checklist di atas adalah panduan persiapan, bukan paket kerja yang dihasilkan.')}</p></details><details className="border-t pt-2"><summary className="text-sm font-medium cursor-pointer">{T('Basis and limitations','Dasar dan keterbatasan')}</summary><p className="text-sm mt-2">{T('Groups may overlap. Record counts do not establish independent incidents, source mentions do not establish jurisdiction. No semantic correlation, prediction or urgency assessment has been performed.','Kelompok dapat tumpang tindih. Jumlah catatan bukan jumlah kejadian independen, penyebutan sumber bukan yurisdiksi. Korelasi semantik, prediksi dan urgensi belum dianalisis.')}</p>{sample&&<p className="text-xs text-slate-500 mt-2">{T('Example campaign/source reference','Referensi contoh kampanye/sumber')}: {sample.case_key}</p>}</details><div className="grid gap-2">{verify&&<button className="rounded-md bg-[#801b24] text-white px-3 py-2 text-sm font-semibold" onClick={onAction}>{T('Review for action','Tinjau untuk tindakan')}</button>}<button className={btn} onClick={onEvidence}>{T('View evidence','Lihat bukti')}</button></div></div>
 </article>
}
const sourceLink=url=>{try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
export function LiveEvidenceList({response,offset,setOffset,language}){
 const T=(en,id)=>language==='id'?id:en,e=response.data?.evidence;
 if(!e)return <p role="status" className="text-sm text-slate-600">{summaryStatus(response,T)}</p>;
 return <div data-testid="cc-live-evidence" className="space-y-3"><p className="text-sm font-medium">{e.total} {T('matching records','catatan cocok')}</p>{e.items.map(r=><article key={r.campaign_id+':'+r.result_id} className="border rounded-lg p-3 space-y-2"><p className="text-xs font-semibold text-[#236e64]">{r.reviewed?T('Officer reviewed','Review officer'):T('AI-assessed monitoring','Pemantauan AI')}</p><p className="text-sm font-medium">{r.campaign_name} · {r.platform}</p><p className="text-xs text-slate-500">{r.published_at||T('Publication date unavailable','Tanggal publikasi tidak tersedia')} · {r.campaign_id}:{r.result_id}</p>{r.violation_assessment&&<p className="text-xs">{r.violation_assessment.replaceAll('_',' ')} {r.correction_basis?'· '+r.correction_basis.replaceAll('_',' '):''}</p>}<p className="text-sm break-words">{r.excerpt}</p>{r.province&&<p className="text-xs">{T('Officer jurisdiction:','Yurisdiksi officer:')} {r.province}</p>}{r.mentions?.length>0&&<p className="text-xs">{T('Source mentions:','Penyebutan sumber:')} {r.mentions.join(', ')}</p>}{sourceLink(r.source_url)&&<a href={sourceLink(r.source_url)} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-[#236e64] underline">{T('Open original source','Buka sumber asli')}</a>}</article>)}<div className="flex justify-between gap-2"><button className={btn+' disabled:opacity-50'} disabled={offset===0} onClick={()=>setOffset(v=>Math.max(0,v-10))}>{T('Previous','Sebelumnya')}</button><button className={btn+' disabled:opacity-50'} disabled={!e.has_more} onClick={()=>setOffset(v=>v+10)}>{T('Next','Berikutnya')}</button></div></div>
}
