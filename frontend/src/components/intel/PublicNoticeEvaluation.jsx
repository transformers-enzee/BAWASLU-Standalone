import {useState} from 'react';
import {base44} from '@/api/base44Client';
const HOSTS=new Set(['kpu.go.id','www.kpu.go.id','jdih.kpu.go.id','bawaslu.go.id','www.bawaslu.go.id','jdih.bawaslu.go.id']);
function eligible(value){try{const u=new URL(value);return u.protocol==='https:'&&HOSTS.has(u.host)&&!u.username&&!u.password&&!u.hash&&u.pathname!=='/'}catch{return false}}
export default function PublicNoticeEvaluation({post,campaignId,isEnglish}){
 const [open,setOpen]=useState(false),[data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 if(!eligible(post.canonical_url))return null;
 const t=(en,id)=>isEnglish?en:id;
 async function request(mode){
  setBusy(true);setError('');
  if(mode==='preview')setData(null);
  try{
   const r=(await base44.functions.invoke('socialListening',{action:'campaignPublicNoticeEvaluation',id:campaignId,data:{mode,result_id:String(post.id),...(mode==='run'?{confirmed:true,request_digest:data.request_digest}:{})}})).data;
   if(String(r?.result_id)!==String(post.id)||String(r?.campaign_id)!==String(campaignId))throw Error('Document response mismatch');
   setData(r);
  }catch(e){setData(null);setError(mode==='run'?t('Request unavailable or uncertain. Do not repeat without checking the receipt.','Permintaan tidak tersedia atau belum pasti. Jangan ulangi sebelum memeriksa tanda terima.'):t('Document readiness unavailable.','Kesiapan dokumen tidak tersedia.'))}finally{setBusy(false)}
 }
 return <div className="mt-2 text-xs" data-testid="public-notice-assessment">
  <button type="button" className="intel-ghost" aria-expanded={open} onClick={()=>{setOpen(v=>!v);if(!open&&!data&&!busy)request('preview')}}>{t('AI Assessment — official notice','Penilaian AI — pengumuman resmi')}</button>
  {open&&<div className="mt-2 border rounded-lg p-3 space-y-2">
   <p>{t('Manual public institutional fact evaluation only. No automatic publication or changes to existing assessments.','Evaluasi fakta kelembagaan publik secara manual. Tanpa publikasi otomatis atau perubahan penilaian yang ada.')}</p>
   {busy&&<p role="status">{t('Checking…','Memeriksa…')}</p>}
   {error&&<p role="alert">{error}</p>}
   {data&&!data.source_approved&&<p>{t('Exact source approval required before any model request.','Persetujuan sumber yang tepat diperlukan sebelum permintaan model.')}</p>}
   {data?.source_approved&&<><p className="whitespace-pre-wrap">{data.approved_excerpt}</p><p>{t('Actual AI requests:','Permintaan AI aktual:')} {data.actual_provider_requests}</p></>}
   {data?.source_approved&&!data.run_available&&!data.results&&<p>{t('Paid evaluation is disabled or not configured.','Evaluasi berbayar dinonaktifkan atau belum dikonfigurasi.')}</p>}
   {data?.run_available&&<button type="button" className="intel-button" disabled={busy} onClick={()=>{if(window.confirm(t('Run one paid AI request on this approved excerpt?','Jalankan satu permintaan AI berbayar pada kutipan yang disetujui?')))request('run')}}>{t('Run AI Assessment (1 request)','Jalankan penilaian AI (1 permintaan)')}</button>}
   {data?.results&&<div className="space-y-2">{data.results.map(r=><div key={r.field} className="border-t pt-2"><strong>{r.field.replaceAll('_',' ')}</strong><p>{r.value??'—'} · {r.status}</p>{r.quote&&<p>{r.quote}</p>}<p>{t('Reviewer reference:','Referensi peninjau:')} {r.reference_value??'—'}</p></div>)}<p>{t('Results are displayed for this session only; not a production assessment.','Hasil hanya ditampilkan untuk sesi ini; bukan penilaian produksi.')}</p></div>}
  </div>}
 </div>
}
