import {useState} from 'react';
import {registry} from '@/components/intel/useIntel';

const errorText=e=>e?.response?.data?.detail||e.message||'Request failed';
const safeUrl=value=>{try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
const labels={COMPATIBLE_SAVED_ASSESSMENT:'Compatible saved assessment',INPUT_CHANGED:'Inputs changed',RECONCILIATION_REQUIRED:'Reconciliation required',QUALITY_REVIEW_REQUIRED:'Quality review required',NOT_ASSESSED:'No saved assessment'};

export default function CandidateAssessmentInventory({candidateId}){
 const [inventory,setInventory]=useState(null),[selected,setSelected]=useState([]),[result,setResult]=useState(null),[approval,setApproval]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function load(){
  setBusy(true);setError('');setSelected([]);setResult(null);setApproval(null);
  try{setInventory(await registry('watchlistAssessmentInventory',{},candidateId))}
  catch(e){setInventory(null);setError(errorText(e))}finally{setBusy(false)}
 }
 function toggle(id){setResult(null);setSelected(xs=>xs.includes(id)?xs.filter(x=>x!==id):[...xs,id])}
 async function compare(){
  setBusy(true);setResult(null);setError('');
  try{const r=await registry('watchlistCorrelationPreview',{result_ids:selected},candidateId);
   if(r.available===true&&r.source_count!==selected.length)throw new Error('Selected source count changed; refresh inventory.');
   setResult(r)
  }catch(e){setError(errorText(e))}finally{setBusy(false)}
 }
 async function preview(id){
  setBusy(true);setApproval(null);setError('');
  try{setApproval({id,data:await registry('watchlistAssessmentPilotPreview',{result_id:id},candidateId)})}
  catch(e){setError(errorText(e))}finally{setBusy(false)}
 }
 async function run(){
  if(!window.confirm('Run this exact approved saved-capture assessment? Up to two AI requests may be billed.'))return;
  setBusy(true);setError('');setResult(null);setSelected([]);
  try{const r=await registry('watchlistAssessmentPilotStart',{result_id:approval.id,approval_request:approval.data.approval_request,confirmed:true},candidateId);
   setApproval({id:approval.id,data:r})
  }catch(e){setError(errorText(e))}finally{setBusy(false)}
 }
 const items=inventory?.items||[];
 return <section className="intel-card p-4 space-y-3" aria-label="Saved candidate assessment inventory">
  <h3 className="font-semibold">Saved candidate assessments</h3>
  <p className="text-xs text-slate-600">Review up to 20 recently assessed sources across both account and related-post feeds. This is not complete candidate coverage. Loading and comparing saved results are free.</p>
  <button type="button" className="intel-ghost" disabled={busy} onClick={load}>{inventory?'Refresh saved assessment inventory':'Load saved assessments'}</button>
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  {inventory?.available===false&&<p>Assessment storage unavailable.</p>}
  {inventory?.available===true&&items.length===0&&<p>No accessible saved assessment history.</p>}
  {items.map(x=><div key={x.result_id} className="rounded border p-2 space-y-1 text-sm">
   <label className="flex items-center gap-2"><input type="checkbox" disabled={busy||!x.reuse_available} checked={selected.includes(x.result_id)} onChange={()=>toggle(x.result_id)}/> Capture #{x.result_id} · {x.platform} · {x.published_at||'Publication date unknown'}</label>
   <p>{labels[x.state]||x.state} · {x.assessment_profile?.replaceAll('_',' ')}</p>
   {safeUrl(x.source_url)&&<a href={safeUrl(x.source_url)} target="_blank" rel="noreferrer" className="underline">Original source</a>}
   {x.state==='INPUT_CHANGED'&&<button type="button" className="intel-ghost ml-2" disabled={busy} onClick={()=>preview(x.result_id)}>Preview reassessment approval</button>}
   {approval?.id===x.result_id&&<div className="space-y-1">
    <p role="status">{approval.data.state}</p>
    {approval.data.approval_request&&!approval.data.dispatch_authorized&&<><p>Exact administrator approval required.</p><textarea readOnly rows={4} className="intel-input w-full" value={JSON.stringify(approval.data.approval_request)}/><button type="button" className="intel-ghost" onClick={()=>navigator.clipboard.writeText(JSON.stringify(approval.data.approval_request))}>Copy approval request</button></>}
    {approval.data.dispatch_authorized&&<button type="button" className="intel-button" disabled={busy} onClick={run}>Run approved assessment (up to 2 AI requests)</button>}
    {approval.data.state==='QUEUED'&&<p>Submitted. Refresh the inventory to check the outcome; do not resubmit.</p>}
   </div>}
  </div>)}
  {items.length>0&&<button type="button" className="intel-ghost" disabled={busy||selected.length<2} onClick={compare}>Compare selected saved assessments ({selected.length})</button>}
  {result?.available===false&&<p role="status">Selected assessments are no longer current. Refresh inventory.</p>}
  {result?.available===true&&<div className="rounded border p-3 space-y-2 text-sm">
   <strong>{result.source_count} assessed captures · {result.links.length} pairwise proposals</strong>
   <p>Advisory only. No automatic merge, confirmed incident, or new AI request.</p>
   {result.links.length===0&&<p>No supported incident or duplicate-content proposals for this selection.</p>}
   {result.links.map((x,i)=><div key={i}><p>{x.status.replaceAll('_',' ')} · captures {x.source_ids.join(', ')}</p><p>{(x.reasons||[]).map(v=>v.replaceAll('_',' ')).join(' · ')}</p></div>)}
   <p>{result.activity_observations.length} agreed activity group(s) · {result.activity_timeline?.entries?.length||0} reported timeline observation(s)</p>
  </div>}
 </section>
}
