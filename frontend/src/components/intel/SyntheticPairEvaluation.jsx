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
 return <div className="space-y-2 text-sm" data-testid="synthetic-pair-evaluation">
  <p>{t('Six fixed fictional document excerpts. Two independent prompts, same model. No captured posts or production decisions.','Enam kutipan dokumen fiktif. Dua prompt independen, model sama. Tanpa unggahan tersimpan atau keputusan produksi.')}</p>
  <label className="block">{t('Fixture split','Kelompok contoh')}<select className="intel-input ml-2" value={split} disabled={busy} onChange={e=>{setSplit(e.target.value);setData(null);setError('')}}><option value="validation">{t('Validation','Validasi')}</option><option value="refine">{t('Refinement','Penyempurnaan')}</option></select></label>
  <button type="button" className="intel-ghost" disabled={busy} onClick={()=>call('preview')}>{t('Preview two-layer request (free)','Pratinjau permintaan dua lapis (gratis)')}</button>
  {error&&<p role="alert">{error}</p>}{busy&&<p role="status">{t('Checking…','Memeriksa…')}</p>}
  {data&&<div className="rounded border p-3 space-y-2">
    <p>{data.case_count} {t('fictional cases · 2 planned requests','contoh fiktif · 2 permintaan direncanakan')}</p>
    <p>{t('Output token cap','Batas token keluaran')}: {data.output_token_ceiling}</p>
    <p>{t('Pairs remaining today / total','Sisa pasangan hari ini / total')}: {data.budget.pairs_remaining_today} / {data.budget.pairs_remaining_total}</p>
    <p>{t('Receipt','Tanda terima')}: {receipt?.status}</p>
    <p>{t('New provider requests in this response','Permintaan penyedia baru dalam respons ini')}: {data.actual_provider_requests}</p>
    {!data.execution_enabled&&<p>{t('Paid fixture execution disabled.','Eksekusi contoh berbayar dinonaktifkan.')}</p>}
    {data.run_available&&<button type="button" className="intel-button" disabled={busy} onClick={()=>{if(window.confirm(t('Run exactly two paid requests on six fictional documents?','Jalankan tepat dua permintaan berbayar pada enam dokumen fiktif?')))call('run')}}>{t('Run two-layer model QA (2 requests)','Jalankan QA model dua lapis (2 permintaan)')}</button>}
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
