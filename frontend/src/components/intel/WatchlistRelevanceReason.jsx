import {useState} from 'react';
import {registry} from '@/components/intel/useIntel';
export default function WatchlistRelevanceReason({candidateId,post,language}){
 const [reason,setReason]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const en=language!=='id',t=(a,b)=>en?a:b;
 const names={RELEVANT:t('Relevant','Relevan'),IRRELEVANT:t('Irrelevant','Tidak relevan'),UNDETERMINED:t('Undetermined','Belum pasti'),UNASSESSED:t('Unassessed','Belum dinilai')};
 const current=post.central_relevance;
 async function load(){
  setBusy(true);setError('');
  try{
   const r=await registry('watchlistRelevanceReason',{result_id:String(post.id),relation:post.relation},candidateId);
   if(!r.available||String(r.result_id)!==String(post.id)||String(r.watchlist_id)!==String(candidateId)||r.relation!==post.relation)throw Error(t('Current assessment unavailable. Refresh saved posts.','Penilaian terkini tidak tersedia. Muat ulang unggahan.'));
   setReason(r.relevance_dimensions||{});
  }catch(e){setError(e?.response?.data?.detail||e.message)}finally{setBusy(false)}
 }
 if(!current)return null;
 return <div className="space-y-1 text-xs" data-i18n-exempt>
  <span className="rounded bg-slate-100 px-2 py-1">{t('AI candidate relevance','Relevansi kandidat AI')}: {names[current.label]||current.label}</span>
  {current.state==='COMPATIBLE_SAVED_ASSESSMENT'&&<details onToggle={e=>{if(e.currentTarget.open&&!reason&&!busy&&!error)load()}}><summary className="cursor-pointer text-[#087564]">{t('View AI reasoning','Lihat alasan AI')}</summary>
   {busy&&<p>{t('Loading saved assessment…','Memuat penilaian…')}</p>}
   {error&&<p role="alert">{error} <button className="underline" type="button" onClick={load}>{t('Retry read','Coba lagi')}</button></p>}
   {reason&&<div className="space-y-2 rounded border p-2">{['candidate','electoral','bawaslu'].map(k=>{const v=reason[k];return v&&v.label!=='NOT_APPLICABLE'?<div key={k}><strong>{k==='bawaslu'?'BAWASLU':k==='candidate'?t('Candidate','Kandidat'):t('Electoral','Pemilu')}: {names[v.label]||v.label}</strong><p>1 · {names[v.primary?.label]||v.primary?.label}: {v.primary?.reason}</p>{v.primary?.quote&&<p className="text-slate-600">{v.primary.quote}</p>}<p>2 · {names[v.verifier?.label]||v.verifier?.label||'—'}: {v.verifier?.reason}</p>{v.verifier?.quote&&<p className="text-slate-600">{v.verifier.quote}</p>}</div>:null})}<p className="text-slate-500">{t('Advisory only. Account linkage is not personal authorship; no evidence is removed.','Temuan bersifat saran. Tautan akun bukan bukti kepengarangan pribadi; bukti tetap tersedia.')}</p></div>}
  </details>}
 </div>
}
