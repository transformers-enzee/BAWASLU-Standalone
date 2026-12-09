import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';
import {Clock,Info,Network,Flag} from 'lucide-react';
import IntelligenceVisual,{ActionSteps} from './IntelligenceVisual';
export function reportingBounds(period,from,to){
 if(period==='all')return {};
 if(period==='custom')return from&&to&&from<=to?{date_from:from,date_to:to}:null;
 const days={'7d':7,'30d':30,'90d':90}[period];
 if(!days)return null;
 const end=new Date(),start=new Date(end);start.setUTCDate(start.getUTCDate()-days+1);
 return {date_from:start.toISOString().slice(0,10),date_to:end.toISOString().slice(0,10)};
}
export function useLiveSummary(access,params,reload){
 const key=params&&access?.id?JSON.stringify([access.id,access.geographic_scope,access.province,access.regency_city,params,reload]):null;
 const [response,setResponse]=useState(null);
 useEffect(()=>{if(!key)return;const c=new AbortController();base44.inboxHumanReview.commandCentreSummary(params,c.signal).then(data=>{if(!c.signal.aborted)setResponse({key,data:data?.complete===true?data:null,error:data?.complete!==true?data?.reason||'INCOMPLETE':null})}).catch(()=>{if(!c.signal.aborted)setResponse({key,error:'READ_FAILED'})});return()=>c.abort()},[key]);
 return !key?{state:'idle'}:response?.key!==key?{state:'loading'}:response.error?{state:'error',reason:response.error}:{state:'ready',data:response.data};
}
export function summaryStatus(response,T){
 return response.state==='loading'?T('Loading authorized intelligence…','Memuat intelijen yang diizinkan…'):response.state==='idle'?T('Select a valid period and authorized scope.','Pilih periode dan cakupan akses yang valid.'):response.state==='error'?T('Intelligence unavailable. Refresh or use the existing data audit.','Intelijen tidak tersedia. Segarkan atau gunakan audit data yang tersedia.'):T('Intelligence loaded','Intelijen dimuat');
}
export function groupTitle(g,language){
 if(g.basis==='NO_SAVED_LABEL')return language==='id'?'Catatan tanpa label tersimpan':'Records without a saved label';
 return g.basis==='OFFICER_CORRECTION_BASIS'?g.label.toLowerCase().split('_').map(x=>x.charAt(0).toUpperCase()+x.slice(1)).join(' '):g.label;
}
const btn='rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50';
export function LivePriorityCard({group:g,rank,language,onEvidence,onAction}){
 const T=(en,id)=>language==='id'?id:en,verify=g.type==='verify';
 const visual={kind:'comparison',source_ref:g.id,caption:T('Saved record composition','Komposisi catatan tersimpan'),unit:T('records','catatan'),entries:[{label:T('AI monitoring','Pemantauan AI'),value:g.direct},{label:T('Officer reviewed','Review officer'),value:g.reviewed}]};
 return <article id={'cc-priority-'+rank} data-testid="cc-live-priority" className="rounded-xl border border-slate-200 bg-white p-4 md:p-5 shadow-sm min-w-0 flex flex-col gap-4 scroll-mt-6">
 <div className="flex justify-between gap-2 text-xs"><span className="font-semibold text-[#801b24]">{T('Evidence group','Kelompok bukti')} {rank}</span><span className="text-slate-600">{verify?T('Verify first','Verifikasi dahulu'):T('Monitor','Pantau')}</span></div>
 <h3 className="text-lg font-semibold leading-snug break-words">{groupTitle(g,language)}</h3>
 <p className="text-sm text-slate-600">{g.total} {verify?T('completed officer-reviewed potential-violation records, grouped by correction basis.','catatan potensi pelanggaran dengan review officer lengkap, dikelompokkan menurut correction basis.'):T('eligible records sharing a saved label (not necessarily the same event).','catatan yang memenuhi syarat dengan label tersimpan yang sama (belum tentu kejadian yang sama).')}</p>
 <div className="rounded-lg bg-[#f6f8f7] p-3 space-y-2"><h4 className="text-sm font-semibold flex gap-2"><Network size={16} className="text-[#236e64]"/>{T('Evidence composition','Komposisi bukti')}</h4><IntelligenceVisual visual={visual} language={language}/></div>
 <div className="flex gap-2 items-start"><Info size={16} className="shrink-0 mt-0.5 text-slate-500"/><div><h4 className="text-sm font-semibold">{T('Why it matters','Mengapa penting')}</h4><p className="text-sm text-slate-600">{verify?T('Officer classification provides a starting point for evidence verification, not a legal conclusion.','Klasifikasi officer menjadi dasar awal pemeriksaan bukti, bukan kesimpulan hukum.'):T('Saved labels provide a starting point for monitoring; volume alone does not establish risk.','Label tersimpan menjadi dasar awal pemantauan; volume saja tidak menentukan risiko.')}</p></div></div>
 <div className="flex gap-2 items-start"><Clock size={16} className="shrink-0 mt-0.5 text-slate-500"/><div><h4 className="text-sm font-semibold">{T('What to anticipate','Yang perlu diantisipasi')}</h4><p className="text-sm text-slate-500">{T('Not assessed yet.','Belum dianalisis.')}</p></div></div>
 <div className="border-t pt-3 space-y-3"><h4 className="font-semibold text-[#236e64]">{T('Recommended actions','Rekomendasi tindakan')}</h4><ActionSteps language={language} steps={verify?[T('Inspect original sources and officer classification.','Periksa sumber asli dan klasifikasi officer.'),T('Check whether further verification is justified.','Periksa apakah verifikasi lanjutan diperlukan.')]:[T('Review source context and continue monitoring if relevant.','Tinjau konteks sumber dan lanjutkan pemantauan jika relevan.')]}/><p className="text-xs text-slate-500">{T('Suggested unit / timeframe: not assigned.','Usulan unit / waktu: belum ditentukan.')}</p><div className="flex gap-2 items-start rounded-lg bg-[#f1f6f3] p-3"><Flag size={15} className="text-[#236e64] shrink-0"/><p className="text-sm">{T('Expected output: documented evidence review.','Hasil yang diharapkan: tinjauan bukti terdokumentasi.')}</p></div></div>
 <div className="mt-auto space-y-2"><details className="border-t pt-2"><summary className="text-sm font-medium cursor-pointer">{T('Prepared materials','Bahan kerja')}</summary><p className="text-sm mt-2">{T('Source records available through View Evidence.','Catatan sumber tersedia melalui Lihat Bukti.')}</p></details><details className="border-t pt-2"><summary className="text-sm font-medium cursor-pointer">{T('Basis and limitations','Dasar dan keterbatasan')}</summary><p className="text-sm mt-2">{T('Groups may overlap. Source mentions do not establish incident jurisdiction. No correlation, prediction or urgency assessment has been performed.','Kelompok dapat tumpang tindih. Penyebutan sumber bukan yurisdiksi kejadian. Korelasi, prediksi dan urgensi belum dianalisis.')}</p></details><div className="grid gap-2">{verify&&<button className="rounded-md bg-[#801b24] text-white px-3 py-2 text-sm font-semibold" onClick={onAction}>{T('Review for action','Tinjau untuk tindakan')}</button>}<button className={btn} onClick={onEvidence}>{T('View evidence','Lihat bukti')}</button></div></div>
 </article>
}
const sourceLink=url=>{try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
export function LiveEvidenceList({response,offset,setOffset,language}){
 const T=(en,id)=>language==='id'?id:en,e=response.data?.evidence;
 if(!e)return <p role="status" className="text-sm text-slate-600">{summaryStatus(response,T)}</p>;
 return <div data-testid="cc-live-evidence" className="space-y-3"><p className="text-sm font-medium">{e.total} {T('matching records','catatan cocok')}</p>{e.items.map(r=><article key={r.campaign_id+':'+r.result_id} className="border rounded-lg p-3 space-y-2"><p className="text-xs font-semibold text-[#236e64]">{r.reviewed?T('Officer reviewed','Review officer'):T('AI-assessed monitoring','Pemantauan AI')}</p><p className="text-sm font-medium">{r.campaign_name} · {r.platform}</p><p className="text-xs text-slate-500">{r.published_at||T('Publication date unavailable','Tanggal publikasi tidak tersedia')} · {r.campaign_id}:{r.result_id}</p>{r.violation_assessment&&<p className="text-xs">{r.violation_assessment.replaceAll('_',' ')} {r.correction_basis?'· '+r.correction_basis.replaceAll('_',' '):''}</p>}<p className="text-sm break-words">{r.excerpt}</p>{r.province&&<p className="text-xs">{T('Officer jurisdiction:','Yurisdiksi officer:')} {r.province}</p>}{r.mentions?.length>0&&<p className="text-xs">{T('Source mentions:','Penyebutan sumber:')} {r.mentions.join(', ')}</p>}{sourceLink(r.source_url)&&<a href={sourceLink(r.source_url)} target="_blank" rel="noopener noreferrer" className="text-sm font-medium text-[#236e64] underline">{T('Open original source','Buka sumber asli')}</a>}</article>)}<div className="flex justify-between gap-2"><button className={btn+' disabled:opacity-50'} disabled={offset===0} onClick={()=>setOffset(v=>Math.max(0,v-10))}>{T('Previous','Sebelumnya')}</button><button className={btn+' disabled:opacity-50'} disabled={!e.has_more} onClick={()=>setOffset(v=>v+10)}>{T('Next','Berikutnya')}</button></div></div>
}
