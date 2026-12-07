import {useState} from 'react';
import {registry} from './useIntel';
export default function SyntheticPairEvaluation({isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 const [split,setSplit]=useState('validation'),[data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function call(mode){
  setBusy(true);setError('');
  try{const r=await registry('dev1PublicDocumentPairEvaluation',{mode,split,...(mode==='run'?{confirmed:true,pair_digest:data.pair_digest}:{})});if(r?.split!==split||r?.planned_requests!==2)throw Error('Unexpected plan');setData(r)}
  catch{setData(null);setError(mode==='run'?t('Run unavailable or uncertain. Check the receipt before any further action.','Evaluasi tidak tersedia atau belum pasti. Periksa tanda terima sebelum tindakan berikutnya.'):t('Model QA preview unavailable.','Pratinjau QA model tidak tersedia.'))}finally{setBusy(false)}
 }
 const receipt=data?.receipt, result=receipt?.status==='COMPLETED'?receipt.result:null,comparison=result?.comparison;
 const diagnostics=data?.diagnostics||data?.prepared_diagnostics;
 return <div className="space-y-2 text-sm" data-testid="synthetic-pair-evaluation">
  <p>{t('Fixed fictional document excerpts. Two independent prompts, same model. No captured posts or production decisions.','Kutipan dokumen fiktif tetap. Dua prompt independen, model sama. Tanpa unggahan tersimpan atau keputusan produksi.')}</p>
  <label className="block">{t('Fixture split','Kelompok contoh')}<select className="intel-input ml-2" value={split} disabled={busy} onChange={e=>{setSplit(e.target.value);setData(null);setError('')}}><option value="validation">{t('Validation','Validasi')}</option><option value="refine">{t('Refinement','Penyempurnaan')}</option><option value="challenge">{t('Advanced challenge (12 cases)','Tantangan lanjutan (12 contoh)')}</option></select></label>
  <button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('preview')}>{t('Preview two-layer request (free)','Pratinjau permintaan dua lapis (gratis)')}</button>
  <button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('diagnostics')}>{t('Preview error diagnostics (free)','Pratinjau diagnostik kesalahan (gratis)')}</button>
  {error&&<p role="alert">{error}</p>}{busy&&<p role="status">{t('Checking…','Memeriksa…')}</p>}
  {data&&<div className="rounded border p-3 space-y-2">
    <p>{data.case_count} {t('fictional cases · 2 planned requests','contoh fiktif · 2 permintaan direncanakan')}</p>
    <p>{t('Output token cap','Batas token keluaran')}: {data.output_token_ceiling}</p>
    <p>{t('Pairs remaining today / total','Sisa pasangan hari ini / total')}: {data.budget.pairs_remaining_today} / {data.budget.pairs_remaining_total}</p>
    <p>{t('Receipt','Tanda terima')}: {receipt?.status}</p>
    <p>{t('New provider requests in this response','Permintaan penyedia baru dalam respons ini')}: {data.actual_provider_requests}</p>
    {!data.execution_enabled&&<p>{t('Paid fixture execution disabled.','Eksekusi contoh berbayar dinonaktifkan.')}</p>}
    {split==='challenge'&&<p className="text-xs">{t('Advanced challenge: four examples per field; six facts and six abstentions. Separate execution approval required. Baseline receipts are unchanged.','Tantangan lanjutan: empat contoh per bidang; enam fakta dan enam abstensi. Persetujuan eksekusi terpisah diperlukan. Tanda terima dasar tidak berubah.')}</p>}
    {data.run_available&&<button type="button" className="intel-button" disabled={busy} onClick={()=>{if(window.confirm(t('Run exactly two paid requests on the selected fictional documents?','Jalankan tepat dua permintaan berbayar pada dokumen fiktif terpilih?')))call('run')}}>{t('Run two-layer model QA (2 requests)','Jalankan QA model dua lapis (2 permintaan)')}</button>}
    {diagnostics&&<section className="rounded border p-3 space-y-2" data-testid="pair-error-diagnostics">
      <h3 className="font-semibold">{diagnostics.basis==='PREPARED_EXAMPLES'?t('Prepared error diagnostics — not model output','Diagnostik kesalahan disiapkan — bukan keluaran model'):t('Saved model fixture diagnostics','Diagnostik contoh model tersimpan')}</h3>
      <p>{diagnostics.outcomes.BOTH_CORRECT}/{diagnostics.case_count} {t('both correct','keduanya benar')} · {diagnostics.outcomes.BOTH_INCORRECT} {t('both incorrect','keduanya salah')} · {diagnostics.shared_wrong_value_count} {t('shared wrong values','nilai salah bersama')}</p>
      <div className="grid gap-2 sm:grid-cols-3">{Object.entries(diagnostics.by_field).map(([field,v])=><div key={field} className="rounded bg-slate-50 p-2"><strong>{field.replaceAll('_',' ')}</strong><p>Layer 1: {v.layer1_correct}/{v.count}</p><p>Layer 2: {v.layer2_correct}/{v.count}</p></div>)}</div>
      {Object.entries(diagnostics.errors).map(([error,v])=><div key={error} className="border-t pt-1"><p>{error.replaceAll('_',' ')} · L1: {v.layer1} · L2: {v.layer2}</p><p className="text-xs">{v.review_guidance}</p></div>)}
      <p className="text-xs">{t('New diagnostic requests: 0. Agreement does not establish correctness.','Permintaan diagnostik baru: 0. Kesepakatan tidak membuktikan kebenaran.')}</p>
    </section>}
    {diagnostics?.followup&&<details className="rounded border p-2" data-testid="fictional-reference-followup"><summary className="cursor-pointer font-medium">{t('Conditional factual follow-up (free)','Pemeriksaan fakta lanjutan (gratis)')}</summary><p className="text-sm mt-2">{diagnostics.followup.review_required}/{diagnostics.followup.case_count} {t('cases need follow-up review','contoh memerlukan tinjauan lanjutan')}</p><p className="text-xs">{t('Review count is not an error count. A valid abstention can still need contextual review. No revised answers generated.','Jumlah tinjauan bukan jumlah kesalahan. Abstensi yang valid masih dapat memerlukan tinjauan konteks. Belum ada jawaban revisi.')}</p><p className="text-xs">{t('Deterministic checks only. Original answers retained; no legal applicability or event-location confirmation. No new model requests.','Pemeriksaan deterministik saja. Jawaban asli dipertahankan; tanpa penetapan hukum atau konfirmasi lokasi kegiatan. Tanpa permintaan model baru.')}</p>{diagnostics.followup.cases.map(c=><div key={c.id} className="border-t py-1 text-xs"><strong>{c.id} · {c.field}</strong>{['layer1','layer2'].map((k,i)=><p key={k}>L{i+1}: {c[k].status.replaceAll('_',' ')} — {c[k].reason.replaceAll('_',' ')}</p>)}{c.source_candidates?.length>0&&<div className="mt-1"><strong>{t('Literal source clues — not confirmed answers','Petunjuk sumber literal — bukan jawaban terkonfirmasi')}</strong>{c.source_candidates.map((r,i)=><p key={i}>{r.value} · “{r.quote}”{r.reference?.record?' · '+r.reference.record.name+' ('+r.reference.record.code+')':r.reference?.document?' · '+r.reference.document.id:''}</p>)}</div>}</div>)}</details>}
    {data.reference_context&&<details className="rounded border p-2"><summary className="cursor-pointer font-medium">{t('Draft document reference context','Konteks referensi dokumen draf')}</summary><p className="text-xs mt-1">{data.reference_context.version} · {t('Post-scoring metadata only, not supplied to AI. Legal applicability not established.','Metadata setelah penilaian saja, tidak diberikan kepada AI. Keberlakuan hukum belum ditetapkan.')}</p>{data.reference_context.document_examples.map(r=><p key={r.id} className="text-xs">{r.id}: {r.document?<a className="underline" target="_blank" rel="noreferrer" href={r.document.source_url}>{r.document.id} — {isEnglish?r.document.name_en:r.document.name_id}</a>:r.status}</p>)}{data.reference_context.geographic_examples?.map(r=><p key={r.id} className="text-xs">{r.id}: {r.reference?r.reference.name+' · '+r.reference.code+' · '+r.reference.province_name:r.status} · {t('Draft geographic metadata','Metadata geografis draf')}</p>)}</details>}
    {comparison&&<div className="space-y-2">
     <p className="font-semibold">Layer 1: {comparison.layer1_score.correct}/{comparison.layer1_score.count} · Layer 2: {comparison.layer2_score.correct}/{comparison.layer2_score.count}</p>
     <p>{comparison.value_disagreements} {t('value disagreements','perbedaan nilai')} · {comparison.review_required} {t('cases for QA review','contoh untuk tinjauan QA')}</p>
     <p className="text-xs">{t('Fixed visible fictional examples; not real-world accuracy.','Contoh fiktif tetap; bukan akurasi dunia nyata.')}</p>
     <p>{t('Reported input/output tokens','Token masukan/keluaran dilaporkan')}: {result.token_usage.map((u,i)=>(i+1)+': '+(u.input_tokens??'—')+'/'+(u.output_tokens??'—')).join(' · ')}</p>
     {comparison.cases.map(c=><div key={c.id} className="border-t pt-2"><strong>{c.id} · {c.field}</strong><p>{c.text}</p><p>{t('Reference','Referensi')}: {c.reference??'—'}</p><div className="grid gap-2 sm:grid-cols-2">{['layer1','layer2'].map((k,i)=><div key={k} className="rounded bg-slate-50 p-2"><strong>Layer {i+1}: {c[k].status}</strong><p>{c[k].value??'—'}</p><p className="text-xs">{c[k].quote??'—'}</p></div>)}</div></div>)}
    </div>}
  </div>}
 </div>
}
