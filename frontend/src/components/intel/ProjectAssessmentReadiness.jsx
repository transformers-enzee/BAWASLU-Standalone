import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';
import ManualAssessmentDialog from '@/components/intel/ManualAssessmentDialog';

export default function ProjectAssessmentReadiness({campaignId,developerTools=false}){
 const [data,setData]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[cursor,setCursor]=useState(0),[manualOpen,setManualOpen]=useState(false);
 async function load(cursor=0){
  setBusy(true);setError('');setData(null);
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:campaignId,data:{after_link_id:cursor}});
   if(r.data?.campaign_id!==String(campaignId))throw new Error('Project readiness response did not match.');
   setData(r.data);setCursor(cursor);
  }catch(e){setError(e?.response?.data?.detail||e.message||'Readiness unavailable')}
  finally{setBusy(false)}
 }
 useEffect(()=>{if(!developerTools)load(0)},[campaignId,developerTools]);
 async function start(){
  if(!developerTools||!data?.approved_batch_start_available||busy||!window.confirm('Start this exact administrator-approved assessment batch? Up to '+data.maximum_new_requests+' paid AI requests. No automatic publication.'))return;
  setBusy(true);setError('');setNotice('');
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentStart',id:campaignId,data:{after_link_id:cursor,approval_request:data.approval_request,max_requests:data.maximum_new_requests,confirmed:true}});
   if(r.data?.state!=='DISPATCH_ACCEPTED'||r.data?.campaign_id!==String(campaignId))throw new Error('Dispatch was not confirmed. Check readiness before retrying.');
   setData(null);setNotice('Dispatch accepted. Check saved queue readiness for progress. Do not retry an uncertain request.');
  }catch(e){setError(e?.response?.data?.detail||e.message||'Dispatch could not be confirmed');setData(null)}
  finally{setBusy(false)}
 }
 if(!developerTools&&data?.manual_assessment_mode!==true){
  if(error)return <p role="alert" className="text-xs text-slate-600">AI assessment readiness unavailable. <button type="button" className="intel-ghost" disabled={busy} onClick={()=>load(0)}>Refresh assessment status</button></p>;
  return null;
 }
 return <details className="rounded border p-3 text-sm" open={!developerTools||undefined}>
  <summary className="font-medium cursor-pointer">{developerTools?'Central assessment readiness':'Central AI assessment status'}</summary>
  <p className="text-xs text-slate-600 mt-2">{developerTools?'Inspect saved pending evidence and existing V1.3 assessments. Readiness check is free; only an explicitly approved and confirmed batch can start AI requests.':'View the status of the centralized assessment engine for saved posts. No AI requests are started by this check.'}</p>
  <button type="button" className="intel-ghost mt-2" disabled={busy} onClick={()=>load(0)}>{busy?'Checking…':(developerTools?'Check central assessment queue':'Refresh assessment status')}</button>
  {!developerTools&&data?.manual_assessment_mode===true&&<div className="mt-2 space-y-2"><button type="button" className="intel-button" aria-expanded={manualOpen} onClick={()=>setManualOpen(x=>!x)}>{manualOpen?'Close AI assessment':'Run AI Assessment'}</button>{manualOpen&&<ManualAssessmentDialog key={String(campaignId)} fixedKind="project" fixedScope={campaignId} onClose={()=>setManualOpen(false)}/>}</div>}
  {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
  {data?.available===false&&<p>Central assessment reading is not enabled for this deployment.</p>}
  {data?.available===true&&<div className="space-y-2 mt-2">
   <p data-i18n-exempt>{data.selected_count} saved posts checked{developerTools?' · maximum '+data.maximum_new_requests+' new AI requests for eligible items.':''}</p>
   {developerTools&&<p>{data.legacy_relevance_held?'Legacy relevance held':'Legacy relevance not held; coordinated transition required'}</p>}
   {Object.entries(data.counts||{}).map(([state,n])=><p key={state} data-i18n-exempt>{({COMPATIBLE_SAVED_ASSESSMENT:'Assessed',NOT_ASSESSED:'Awaiting assessment',INPUT_CHANGED:'Needs updated assessment',CLAIMED:'Processing',RECONCILIATION_REQUIRED:'Needs administrator attention',QUALITY_REVIEW_REQUIRED:'Needs quality review'})[state]||state.replaceAll('_',' ')}: {n}</p>)}
   {developerTools&&data.next_after_link_id!=null&&<button type="button" className="intel-ghost" disabled={busy} onClick={()=>load(data.next_after_link_id)}>Next queued captures</button>}
   {developerTools&&data.approval_request?.length>0&&<details><summary>Exact approval request for administrator review</summary><textarea readOnly className="intel-input w-full" rows={6} value={JSON.stringify(data.approval_request,null,2)}/></details>}
   {developerTools&&data.approved_batch_start_available&&<button type="button" className="intel-button" disabled={busy} onClick={start}>Start approved assessment batch</button>}
   <p className="text-xs">{developerTools?'Selected queue page only, not full project coverage. Approval request does not authorize execution. No automatic publication or legacy queue completion.':'Status covers the selected page, not the entire project. Pending assessments require the configured processing workflow.'}</p>
  </div>}
 </details>
}
