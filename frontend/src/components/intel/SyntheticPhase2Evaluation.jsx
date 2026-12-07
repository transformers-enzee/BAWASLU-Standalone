import {useState} from 'react';
import {registry} from './useIntel';
import FixtureExecutionReadiness from './FixtureExecutionReadiness';
export default function SyntheticPhase2Evaluation({isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 const [data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function call(mode,variant=data?.variant||'original'){
  setBusy(true);setError('');
  try{const r=await registry('dev1PublicDocumentPhase2Evaluation',{mode,variant,...(mode==='run'?{confirmed:true,execution_digest:data.execution_digest}:{})});if(r?.split!=='challenge'||r.planned_requests>2)throw Error('Unexpected receipt');setData(r)}
  catch{setData(null);setError(t('Phase 2 unavailable or uncertain. Check receipt before further action.','Fase 2 tidak tersedia atau belum pasti. Periksa tanda terima sebelum tindakan berikutnya.'))}finally{setBusy(false)}
 }
 const totals=data?.comparison?.reduce((a,l)=>({before:a.before+l.before.correct,after:a.after+l.after.correct,count:a.count+l.before.count,improved:a.improved+l.improved,regressed:a.regressed+l.regressed,selected:a.selected+l.changes.filter(c=>c.selected).length,applied:a.applied+l.changes.filter(c=>c.revision_applied===true).length}),{before:0,after:0,count:0,improved:0,regressed:0,selected:0,applied:0});
 return <section className="rounded border p-3 space-y-2" data-testid="actual-fictional-phase2">
  <h3 className="font-semibold">{t('Actual Phase 2 — advanced fictional benchmark','Fase 2 aktual — benchmark fiktif lanjutan')}</h3>
  <p className="text-xs">{t('Requires a completed advanced model run. Separate configurable allowance, at most two requests per batch. No captured posts.','Memerlukan evaluasi model lanjutan yang selesai. Kuota terpisah dapat dikonfigurasi, maksimal dua permintaan per batch. Tanpa unggahan tersimpan.')}</p>
  <button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('preview')}>{t('Check Phase 2 execution readiness (free)','Periksa kesiapan eksekusi fase 2 (gratis)')}</button>
  {data?.recovery_allowed&&data.variant==='original'&&<button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('preview','recovery')}>{t('Preview recovery version (free)','Pratinjau versi pemulihan (gratis)')}</button>}
  {data?.variant==='recovery'&&<button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('preview','original')}>{t('View original attempt (free)','Lihat percobaan asli (gratis)')}</button>}
  {busy&&<p role="status">{t('Checking…','Memeriksa…')}</p>}{error&&<p role="alert">{error}</p>}
  {data&&<div className="space-y-2">
    {data.variant==='recovery'&&<div className="rounded border p-2 text-xs"><strong>{t('Recovery evaluation V2 — new prompt version','Evaluasi pemulihan V2 — versi prompt baru')}</strong><p>{t('Original receipt preserved','Tanda terima asli dipertahankan')}: {data.original_receipt_status}</p><p>{t('Previous attempted requests','Percobaan permintaan sebelumnya')}: {data.original_failure_info?.attempted_requests??'—'}</p><p>{t('A new confirmed run consumes a separate batch. No automatic retry.','Eksekusi baru yang dikonfirmasi memakai batch terpisah. Tanpa percobaan ulang otomatis.')}</p></div>}
    {data.status==='ADVANCED_PHASE1_REQUIRED'&&<p>{t('Complete the actual advanced benchmark first.','Selesaikan benchmark lanjutan aktual terlebih dahulu.')}</p>}
    {!data.execution_enabled&&<p>{t('Paid Phase 2 execution disabled.','Eksekusi fase 2 berbayar dinonaktifkan.')}</p>}
    <p>{t('New provider requests','Permintaan penyedia baru')}: {data.actual_provider_requests}</p>
    <FixtureExecutionReadiness blockers={data.execution_blockers} isEnglish={isEnglish}/>
    {data.quota_limits&&<p>{t('Configured lifetime batch limit','Batas batch total')}: {data.quota_limits.total} · {t('Remaining','Sisa')}: {data.batches_remaining}</p>}
    {data.receipt&&<><p>{t('Receipt','Tanda terima')}: {data.receipt.status}</p><p>{data.planned_requests} {t('planned requests','permintaan direncanakan')} · {data.output_token_cap} {t('output token cap','batas token keluaran')}</p><p>{t('Separate batches remaining','Sisa batch terpisah')}: {data.batches_remaining}</p><p>Layer 1: {data.selected_counts.layer1} · Layer 2: {data.selected_counts.layer2} {t('selected cases','contoh terpilih')}</p></>}
    {data.failure_info&&<div className="rounded border p-2 text-xs space-y-1" data-testid="phase2-failure-receipt">
      <strong>{t('Previous execution diagnostics','Diagnostik eksekusi sebelumnya')}</strong>
      <p>{t('Attempted provider requests','Percobaan permintaan penyedia')}: {data.failure_info.attempted_requests??'—'}</p>
      <p>{t('Failure stage','Tahap kegagalan')}: {data.failure_info.stage} {data.failure_info.layer||''}</p>
      <p>{t('Failure reason','Alasan kegagalan')}: {data.failure_info.reason}</p>
      <p>{t('Reported input/output tokens','Token masukan/keluaran dilaporkan')}: {data.failure_info.token_usage.map(u=>u.layer+': '+(u.input_tokens??'—')+'/'+(u.output_tokens??'—')).join(' · ')||'—'}</p>
      <p>{t('Reserved batch retained. No automatic retry. Older receipts may not contain failure details.','Batch yang dicadangkan dipertahankan. Tanpa percobaan ulang otomatis. Tanda terima lama mungkin tidak memuat detail kegagalan.')}</p>
    </div>}
    {data.revision_issues&&Object.entries(data.revision_issues).map(([layer,issues])=>Object.keys(issues).length>0&&<div key={layer} className="border rounded p-2 text-xs"><strong>{layer} — {t('Rejected or missing revisions; original retained','Revisi ditolak atau hilang; jawaban asli dipertahankan')}</strong>{Object.entries(issues).map(([id,reason])=><p key={id}>{id}: {reason}</p>)}</div>)}
    {data.run_available&&<button type="button" className="intel-button" disabled={busy} onClick={()=>{if(window.confirm(t('Run '+data.planned_requests+' paid fictional Phase 2 requests?','Jalankan '+data.planned_requests+' permintaan fase 2 fiktif berbayar?')))call('run')}}>{data.variant==='recovery'?t('Run recovery Phase 2','Jalankan pemulihan fase 2'):t('Run actual Phase 2','Jalankan fase 2 aktual')} ({data.planned_requests})</button>}
    {totals&&<div className="rounded border p-2 space-y-1 text-xs" data-testid="saved-fictional-comparison-summary"><strong>{t('Saved fictional comparison summary','Ringkasan perbandingan fiktif tersimpan')}</strong><p>{t('Combined strict answers','Gabungan jawaban ketat')}: {totals.before}/{totals.count} → {totals.after}/{totals.count}</p><p>{totals.improved} {t('improved','membaik')} · {totals.regressed} {t('regressed','menurun')}</p><p>{t('Accepted revisions / selected cases','Revisi diterima / contoh terpilih')}: {totals.applied}/{totals.selected}</p><p>{t('Saved results only; not new model execution or real-world accuracy.','Hanya hasil tersimpan; bukan eksekusi model baru atau akurasi dunia nyata.')}</p></div>}
    {data.comparison&&<div className="space-y-2"><p className="text-xs">{t('Validated actual revisions on fixed fictional fixtures only. Original results unchanged. Rejected or missing revisions retain original answers.','Revisi aktual pada contoh fiktif tetap saja. Hasil asli tidak berubah.')}</p>{data.comparison.map((l,i)=><div key={l.layer} className="border-t pt-2"><strong>Layer {i+1}: {l.before.correct}/{l.before.count} → {l.after.correct}/{l.after.count}</strong><p>{l.improved} {t('improved','membaik')} · {l.regressed} {t('regressed','menurun')}</p>{l.changes.filter(c=>c.selected).map(c=><div key={c.id} className="text-xs border-t py-1"><strong>{c.id} · {c.revision_applied===false?t('Original retained','Jawaban asli dipertahankan'):c.change}</strong><p>{t('Original','Asli')}: {c.original.value??'—'} · {c.original.quote??'—'}</p><p>{t('Revised','Direvisi')}: {c.revised.value??'—'} · {c.revised.quote??'—'}</p></div>)}</div>)}<p className="text-xs">{t('Reported input/output tokens','Token masukan/keluaran dilaporkan')}: {(data.receipt.result.token_usage||[]).map(u=>u.layer+': '+(u.input_tokens??'—')+'/'+(u.output_tokens??'—')).join(' · ')}</p></div>}
  </div>}
 </section>
}
