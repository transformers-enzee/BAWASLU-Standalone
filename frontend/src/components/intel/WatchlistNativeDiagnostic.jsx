import {useState} from 'react';
import {registry} from '@/components/intel/useIntel';
export default function WatchlistNativeDiagnostic({candidateId,accountId,holdRunId}){
 const [receipt,setReceipt]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function act(execute){
  if(execute&&!window.confirm('Run one native Instagram diagnostic? The provider may bill one credit. No posts will be saved and collection remains on hold.'))return;
  setBusy(true);setError('');
  try{setReceipt(await registry(execute?'watchlistNativeDiagnosticRun':'watchlistNativeDiagnosticPreview',
      {account_id:accountId,hold_run_id:holdRunId,confirmed:execute},candidateId))}
  catch(e){setError(e?.response?.data?.detail||e.message||'Diagnostic unavailable; check its receipt before attempting again.');setReceipt(null)}
  finally{setBusy(false)}
 }
 return <section className="rounded border p-2 text-xs space-y-1">
  <p className="font-semibold">Native provider diagnostic</p><p>Administrator only. Separate diagnostic; no evidence saved or checkpoint changed.</p>
  <button type="button" className="intel-ghost" disabled={busy} onClick={()=>act(false)}>Check diagnostic readiness / receipt</button>
  {error&&<p role="alert">{error}</p>}
  {receipt?.state==='READY'&&<button type="button" className="intel-ghost" disabled={busy} onClick={()=>act(true)}>Run one-credit native diagnostic</button>}
  {receipt&&receipt.state!=='READY'&&<p>Diagnostic: {receipt.state.replaceAll('_',' ')} · {receipt.credit_reserved_or_recorded} {receipt.provider_charge_confirmed?'recorded credits':'reserved credits'} · collection remains on hold</p>}
  {receipt?.summary&&<div><p>Returned items: {receipt.summary.returned_items} · Matching author identities: {receipt.summary.author_identity_matches}</p><p>{receipt.summary.assessment.replaceAll('_',' ')}</p>{Object.entries(receipt.summary.reasons||{}).map(([k,v])=><p key={k}>{k}: {v}</p>)}</div>}
  {receipt?.state==='OUTCOME_UNCERTAIN'&&<p>Do not retry; reconcile the existing diagnostic receipt.</p>}
 </section>
}
