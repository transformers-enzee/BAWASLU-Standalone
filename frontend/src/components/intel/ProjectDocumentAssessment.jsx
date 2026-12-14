import {useState} from 'react';
import {base44} from '@/api/base44Client';
import {registry} from './useIntel';
import PublicNoticeEvaluation from './PublicNoticeEvaluation';
import SyntheticPairEvaluation from './SyntheticPairEvaluation';
import MockIssueRegression from './MockIssueRegression';
import InstitutionalPublicServiceReference from './InstitutionalPublicServiceReference';
const button='intel-ghost text-xs';
export default function ProjectDocumentAssessment({campaignId,isEnglish}){
 const [open,setOpen]=useState(false),[mode,setMode]=useState('actual'),[busy,setBusy]=useState(false),[error,setError]=useState(''),[data,setData]=useState(null),[catalog,setCatalog]=useState(null),[selected,setSelected]=useState('');
 const t=(en,id)=>isEnglish?en:id;
 async function runDemo(which){
  setBusy(true);setError('');setData(null);
  try{const r=await registry('dev1PublicDocumentDemo',{mode:which,split:'validation'});if(r.actual_provider_requests!==0||r.status!=='SYNTHETIC_REGRESSION_ONLY')throw Error('Invalid regression response');setData(r)}
  catch{setError(t('Free QA unavailable. Administration access required.','QA gratis tidak tersedia. Diperlukan akses administrasi.'))}finally{setBusy(false)}
 }
 async function load(){
  setBusy(true);setError('');setCatalog(null);setSelected('');
  try{const r=(await base44.functions.invoke('socialListening',{action:'campaignPublicNoticeEvaluation',id:campaignId,data:{mode:'catalog'}})).data;
   if(String(r?.campaign_id)!==String(campaignId)||!Array.isArray(r.documents)||r.actual_provider_requests!==0)throw Error('Invalid catalogue response');setCatalog(r);
  }catch{setError(t('Approved document catalogue unavailable. National administrator access required.','Katalog dokumen tidak tersedia. Diperlukan akses administrator nasional.'))}finally{setBusy(false)}
 }
 const post=catalog?.documents.find(d=>String(d.id)===selected);
 return <section className="mb-4 rounded-lg border border-[#dce5ed] p-3 space-y-3" data-testid="project-document-assessment">
  <div className="flex items-center justify-between gap-2"><div><h2 className="font-semibold text-sm">{t('AI Assessment','Penilaian AI')}</h2><p className="text-xs text-slate-500">{t('Reviewed institutional information from captured posts','Informasi kelembagaan ditinjau dari unggahan tersimpan')}</p></div><button type="button" className="intel-button text-xs" aria-expanded={open} onClick={()=>{if(open){setOpen(false);setMode('actual');setError('');setData(null)}else{setOpen(true);setMode('actual');load()}}}>{open?t('Close assessment','Tutup penilaian'):t('AI Assessment','Penilaian AI')}</button></div>
  {open&&<div className="border-t pt-3 space-y-3">
   <div className="flex flex-wrap items-center justify-between gap-2">
    <h3 className="text-sm font-semibold">{mode==='actual'?t('Approved documents','Dokumen disetujui'):t('Developer QA','QA pengembang')}</h3>
    <button type="button" className="text-xs underline text-slate-600" disabled={busy} onClick={()=>{setError('');setData(null);if(mode==='actual')setMode('quick');else{setMode('actual');load()}}}>{mode==='actual'?t('Developer QA tools','Alat QA pengembang'):t('Back to approved documents','Kembali ke dokumen disetujui')}</button>
   </div>
   {mode!=='actual'&&<div className="space-y-2" data-testid="document-evaluation-modes">
    <div role="group" aria-label={t('Prepared software checks','Pemeriksaan perangkat lunak disiapkan')} className="space-y-1">
     <p className="text-xs font-semibold">{t('Prepared software checks — no model calls','Pemeriksaan perangkat lunak disiapkan — tanpa permintaan model')}</p>
     <div className="flex flex-wrap gap-2">{[['quick',t('Quick QA (free)','QA cepat (gratis)')],['regression',t('Regression QA (free)','QA regresi (gratis)')]].map(([v,label])=><button type="button" key={v} disabled={busy} aria-pressed={mode===v} className={mode===v?'intel-button text-xs':button} onClick={()=>{setMode(v);setError('');setData(null)}}>{label}</button>)}</div>
    </div>
    <div role="group" aria-label={t('Fictional model evaluation','Evaluasi model fiktif')} className="space-y-1">
     <p className="text-xs font-semibold">{t('Fictional model evaluation — paid execution requires confirmation','Evaluasi model fiktif — eksekusi berbayar memerlukan konfirmasi')}</p>
     <button type="button" disabled={busy} aria-pressed={mode==='pair'} className={mode==='pair'?'intel-button text-xs':button} onClick={()=>{setMode('pair');setError('');setData(null)}}>{t('Two-layer model QA','QA model dua lapis')}</button>
    </div>
   </div>}
   {mode==='quick'&&<div className="space-y-2"><p className="text-sm">{t('Six fictional reference examples. Tests the scoring pipeline without paid requests.','Enam contoh referensi fiktif. Menguji alur penilaian tanpa permintaan berbayar.')}</p><button type="button" className="intel-button text-xs" disabled={busy} onClick={()=>runDemo('reference')}>{t('Run Quick QA','Jalankan QA cepat')}</button></div>}
   {mode==='regression'&&<div className="space-y-2"><p className="text-sm">{t('Compare prepared correct and incorrect answers. Not actual model accuracy.','Bandingkan jawaban benar dan salah yang disiapkan. Bukan akurasi model aktual.')}</p><button type="button" className="intel-button text-xs" disabled={busy} onClick={()=>runDemo('compare_prepared')}>{t('Run Regression QA','Jalankan QA regresi')}</button></div>}
   {mode==='regression'&&<MockIssueRegression isEnglish={isEnglish}/>}
   {mode==='pair'&&<SyntheticPairEvaluation isEnglish={isEnglish}/>}
   {mode==='actual'&&<div className="space-y-2"><p className="text-sm">{t('Evaluate independently reviewed institutional notices already captured in this project.','Evaluasi pengumuman kelembagaan yang ditinjau independen dan telah tersimpan dalam proyek ini.')}</p>
    <button type="button" className={button} disabled={busy} onClick={load}>{t('Refresh approved documents','Muat ulang dokumen disetujui')}</button>
    {catalog?.status==='APPROVAL_CONFIGURATION_INVALID'&&<p role="alert">{t('Approval configuration invalid.','Konfigurasi persetujuan tidak valid.')}</p>}
    {catalog&&catalog.status!=='APPROVAL_CONFIGURATION_INVALID'&&<p className="text-sm font-medium">{catalog.documents.length} {t('approved documents','dokumen disetujui')}</p>}
    {catalog&&catalog.status!=='APPROVAL_CONFIGURATION_INVALID'&&!catalog.documents.length&&<><p>{t('No approved documents in this project. No AI request made.','Tidak ada dokumen yang disetujui dalam proyek ini. Tidak ada permintaan AI.')}</p><div className="rounded border p-2 text-xs space-y-1" data-testid="approved-notice-review-next-steps"><strong>{t('Before the first document evaluation','Sebelum evaluasi dokumen pertama')}</strong><p>{t('Independent review and exact source approval are required before evaluating a captured notice. Establish reference answers for a verbatim excerpt without personal data, then refresh.','Tinjauan independen dan persetujuan sumber yang tepat diperlukan sebelum evaluasi. Tetapkan jawaban referensi untuk kutipan persis tanpa data pribadi, lalu muat ulang.')}</p><p>{t('No general post scanning, automatic approval or execution.','Tanpa pemindaian unggahan umum, persetujuan atau eksekusi otomatis.')}</p> </div></>}
    {catalog?.documents.length>0&&<label className="block text-sm">{t('Choose one approved document','Pilih satu dokumen disetujui')}<select className="intel-input block w-full" value={selected} onChange={e=>setSelected(e.target.value)}><option value="">{t('Choose…','Pilih…')}</option>{catalog.documents.map(d=><option key={d.id} value={d.id}>#{d.id} · {d.official_document_url}</option>)}</select></label>}
    {post&&<PublicNoticeEvaluation key={post.id} post={post} campaignId={campaignId} isEnglish={isEnglish}/>}
    <InstitutionalPublicServiceReference isEnglish={isEnglish}/>
   </div>}
   {busy&&<p role="status">{t('Checking…','Memeriksa…')}</p>}{error&&<p role="alert">{error}</p>}
   {data?.result&&<div className="rounded bg-slate-50 p-3 text-sm"><strong>{data.result.summary.correct}/{data.result.summary.count} {t('prepared answers correct','jawaban disiapkan benar')}</strong><p>{t('Actual provider requests: 0. Not measured model accuracy.','Permintaan penyedia aktual: 0. Bukan akurasi model terukur.')}</p></div>}
   {data?.comparison&&<div className="rounded bg-slate-50 p-3 text-sm"><strong>{data.comparison.left.correct}/{data.comparison.left.count} → {data.comparison.right.correct}/{data.comparison.right.count} {t('prepared answers correct','jawaban disiapkan benar')}</strong><p>{t('Actual provider requests: 0. Not measured model accuracy.','Permintaan penyedia aktual: 0. Bukan akurasi model terukur.')}</p></div>}
  </div>}
 </section>
}
