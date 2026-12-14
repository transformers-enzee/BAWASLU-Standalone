import {useState} from 'react';
import {registry} from '@/components/intel/useIntel';

const errorText=e=>e?.response?.data?.detail||e.message||'Request failed';
const safeUrl=value=>{try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
const labels={COMPATIBLE_SAVED_ASSESSMENT:'Compatible saved assessment',INPUT_CHANGED:'Inputs changed',RECONCILIATION_REQUIRED:'Reconciliation required',QUALITY_REVIEW_REQUIRED:'Quality review required',NOT_ASSESSED:'No saved assessment'};

export default function CandidateAssessmentInventory({candidateId,developerTools=false}){
 const [inventory,setInventory]=useState(null),[selected,setSelected]=useState([]),[result,setResult]=useState(null),[approvals,setApprovals]=useState({}),[busy,setBusy]=useState(false),[error,setError]=useState('');
 async function load(){
  setBusy(true);setError('');setSelected([]);setResult(null);setApprovals({});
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
  setBusy(true);setError('');
  try{const data=await registry('watchlistAssessmentPilotPreview',{result_id:id},candidateId);
   setApprovals(old=>({...old,[id]:data}))
  }catch(e){setError(errorText(e))}finally{setBusy(false)}
 }
 async function run(id,approval){
  if(!window.confirm('Run this exact approved saved-capture assessment? Up to two AI requests may be billed.'))return;
  setBusy(true);setError('');setResult(null);setSelected([]);
  try{const r=await registry('watchlistAssessmentPilotStart',{result_id:id,approval_request:approval.approval_request,confirmed:true},candidateId);
   setApprovals(old=>({...old,[id]:r}))
  }catch(e){setError(errorText(e))}finally{setBusy(false)}
 }
 const items=inventory?.items||[];
 const pendingGrants=Object.values(approvals).filter(a=>a.approval_request&&!a.dispatch_authorized&&a.state==='INPUT_CHANGED').map(a=>a.approval_request);
 const previewLimit=Object.keys(approvals).length>=2;
 return <section className="intel-card p-4 space-y-3" aria-label="Saved candidate assessment inventory">
  <h3 className="font-semibold">Saved candidate assessments</h3>
  <p className="text-xs text-slate-600">Review up to 20 recently assessed sources across both account and related-post feeds. This is not complete candidate coverage. Loading and comparing saved results are free.</p>
  <button type="button" className="intel-ghost" disabled={busy} onClick={load}>{inventory?'Refresh saved assessment inventory':'Load saved assessments'}</button>
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  {inventory?.available===false&&<p>Assessment storage unavailable.</p>}
  {inventory?.available===true&&items.length===0&&<p>No accessible saved assessment history.</p>}
  {inventory?.available===true&&items.length>0&&<p className="text-xs" data-i18n-exempt>{inventory.linked_source_count??0} assessed-history sources linked to {inventory.project_link_count??0} authorized Project evidence associations; {inventory.advisory_reuse_source_count??0} sources have current candidate advisory assessments available for reuse.</p>}
  {items.map(x=><div key={x.result_id} className="rounded border p-2 space-y-1 text-sm">
   <label className="flex items-center gap-2"><input type="checkbox" disabled={busy||!x.reuse_available} checked={selected.includes(x.result_id)} onChange={()=>toggle(x.result_id)}/> Capture #{x.result_id} · {x.platform} · {x.published_at||'Publication date unknown'}</label>
   <p>{labels[x.state]||x.state}{developerTools&&' · '+(x.assessment_profile?.replaceAll('_',' ')||'')}</p>
   {safeUrl(x.source_url)&&<a href={safeUrl(x.source_url)} target="_blank" rel="noreferrer" className="underline">Original source</a>}
   {x.summary&&<p className="text-xs">Revision {x.revision} · {x.summary.screening?.replaceAll('_',' ')} · Verifier: {x.summary.verification_status?.replaceAll('_',' ')} · {x.summary.output_quality?.replaceAll('_',' ')} · {x.summary.review_required?'Review requested':'No mandatory review'} · Advisory only</p>}
   {x.project_link_count>0&&<details className="text-xs"><summary>{x.project_link_count} saved Project association(s)</summary>
    {(x.project_links||[]).map(link=><p key={link.evidence_link_id} data-i18n-exempt>{link.project_name} · Project #{link.project_id} · Evidence #{link.evidence_link_id}</p>)}
    {x.additional_project_links_omitted>0&&<p>{x.additional_project_links_omitted} additional associations not shown.</p>}
    <p>{x.candidate_advisory_reuse_available?'Current candidate advisory assessment available for these exact source links.':'No compatible candidate advisory assessment for these links.'} Project relevance, sentiment and human decisions remain separate. No Project assessment is copied.</p>
   </details>}
   {developerTools&&x.state==='INPUT_CHANGED'&&<button type="button" className="intel-ghost ml-2" disabled={busy||(!approvals[x.result_id]&&previewLimit)||approvals[x.result_id]?.state==='QUEUED'} onClick={()=>preview(x.result_id)}>Preview reassessment approval</button>}
   {developerTools&&approvals[x.result_id]&&<div className="space-y-1">
    <p role="status">{approvals[x.result_id].state}</p>
    {approvals[x.result_id].approval_request&&!approvals[x.result_id].dispatch_authorized&&<><p>Exact administrator approval required.</p><textarea readOnly rows={4} className="intel-input w-full" value={JSON.stringify(approvals[x.result_id].approval_request)}/><button type="button" className="intel-ghost" onClick={()=>navigator.clipboard.writeText(JSON.stringify(approvals[x.result_id].approval_request))}>Copy approval request</button></>}
    {approvals[x.result_id].dispatch_authorized&&approvals[x.result_id].state!=='QUEUED'&&<button type="button" className="intel-button" disabled={busy} onClick={()=>run(x.result_id,approvals[x.result_id])}>Run approved assessment (up to 2 AI requests)</button>}
    {approvals[x.result_id].state==='QUEUED'&&<p>Submitted. Refresh the inventory to check the outcome; do not resubmit.</p>}
   </div>}
  </div>)}
  {developerTools&&pendingGrants.length===2&&<div className="rounded border p-2 space-y-1"><p>Two exact approval requests ready. One administrator configuration can authorize both; each execution still requires individual confirmation.</p><textarea readOnly rows={6} className="intel-input w-full" value={JSON.stringify(pendingGrants)}/><button type="button" className="intel-ghost" onClick={()=>navigator.clipboard.writeText(JSON.stringify(pendingGrants))}>Copy both approval requests</button></div>}
  {items.length>0&&<button type="button" className="intel-ghost" disabled={busy||selected.length<2} onClick={compare}>Compare selected saved assessments ({selected.length})</button>}
  {result?.available===false&&<p role="status">Selected assessments are no longer current. Refresh inventory.</p>}
  {result?.available===true&&<div className="rounded border p-3 space-y-2 text-sm">
   <strong>{result.source_count} assessed captures · {result.links.length} pairwise proposals</strong>
   <p>Advisory only. No automatic merge, confirmed incident, or new AI request.</p>
   <p>{result.pair_count} assessed source pair(s) compared.</p>
   {result.links.length===0&&<p>No supported incident or duplicate-content proposals for this selection.</p>}
   {Object.entries(result.non_link_reasons||{}).length>0&&<details><summary>Why other pairs did not qualify</summary>{Object.entries(result.non_link_reasons).map(([reason,count])=><p key={reason}>{({TWO_CURRENT_VERIFIED_POTENTIAL_VIOLATIONS_REQUIRED:'Both sources must be independently assessed potential violations',LOCATION_DISAGREEMENT:'Location disagreement',MATCHING_REGENCY_CITY_REQUIRED:'Matching Kabupaten/Kota required',MATCHING_EXPLICIT_INCIDENT_DATE_REQUIRED:'Matching explicit incident date required',MATCHING_PROPOSED_VIOLATION_TYPE_REQUIRED:'Matching proposed violation type required',MATCHING_SPECIFIC_EVENT_ANCHOR_REQUIRED:'Matching specific event reference required'})[reason]||reason}: {count} pair(s)</p>)}</details>}
   {result.links.map((x,i)=><div key={i}><p>{x.reasons?.includes('SAME_CAPTURED_SOURCE_IDENTITY')?'Same saved public source — capture variants':x.status.replaceAll('_',' ')} · captures {x.source_ids.join(', ')}</p><p>{(x.reasons||[]).map(v=>v.replaceAll('_',' ')).join(' · ')}</p></div>)}
   <p>{result.activity_observations.length} agreed activity group(s) · {result.activity_timeline?.entries?.length||0} reported timeline observation(s)</p>
  </div>}
 </section>
}
