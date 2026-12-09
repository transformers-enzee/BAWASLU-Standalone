import {useState} from 'react';
import {registry} from '@/components/intel/useIntel';

export default function WatchlistReferenceReadiness({person,developerTools=false}){
 const [data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function check(){
  setBusy(true);setError('');setData(null);
  try{
   const result=await registry('watchlistReferenceReadiness',{},String(person.id));
   if(result.watchlist_id!==String(person.id)||result.contract!=='BAWASLU_DEV1_REFERENCE_READINESS_V1')throw new Error('Reference response does not match this candidate');
   setData(result);
  }catch(e){setError(e?.response?.data?.detail||e.message||'Reference check unavailable')}
  finally{setBusy(false)}
 }
 const status={INVALID_REGISTERED_PROFILE:'Invalid registered profile',REFERENCE_CONFIGURATION_INVALID:'Reference configuration invalid',MATCHING_REVIEWED_REFERENCE:'Matching administrator-reviewed reference',REFERENCE_INPUT_CHANGED:'Account details changed — review again',OFFICIAL_REFERENCE_REQUIRED:'Official reference required'};
 return <section className="rounded border p-3 space-y-2 text-sm" aria-label="Official reference readiness">
  <h4 className="font-semibold">Official account and election references</h4>
  <p className="text-xs text-slate-600">A matching profile is not proof of official ownership or personal authorship. Reference checks do not start collection.</p>
  <button type="button" className="intel-ghost" disabled={busy} onClick={check}>{busy?'Checking references…':'Check reviewed references (free)'}</button>
  {error&&<p role="alert">{error}</p>}
  {data&&<div className="space-y-2">
   {data.account_reference_configuration==='INVALID_CONFIGURATION'&&<p>Account reference configuration requires administrator review.</p>}
   {data.accounts.map(a=><article key={a.account_id} className="rounded border p-2">
    <p><strong data-i18n-exempt>{a.platform} · {a.handle||'Invalid profile'}</strong></p><p>{status[a.state]||'Reference review required'}</p>
    {a.reviewed_reference&&<p data-i18n-exempt>{a.reviewed_reference.reference_id} · {a.reviewed_reference.reviewed_on}</p>}
    {developerTools&&<details><summary>Account reference fingerprint</summary><code className="break-all" data-i18n-exempt>{a.account_fingerprint}</code></details>}
   </article>)}
   <h5 className="font-medium">Election participation references</h5>
   {data.election_reference_configuration==='INVALID_CONFIGURATION'&&<p>Election reference configuration requires administrator review.</p>}
   {data.reviewed_participations.length===0&&<p>No matching reviewed election participation record.</p>}
   {data.reviewed_participations.map((x,i)=><p key={i} data-i18n-exempt>{x.election_year} · {x.position} · {x.constituency} · {x.reference_id}</p>)}
   <p className="text-xs">Configured records only. No independent verification performed; no automatic collection or publication authorization.</p>
  </div>}
 </section>
}
