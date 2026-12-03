import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';
import {registry} from '@/components/intel/useIntel';

const msg=e=>e?.response?.data?.detail||e.message||'Request failed';
export default function Dev1SavedAssessmentWorkbench(){
 const [kind,setKind]=useState('project'),[projects,setProjects]=useState([]),[people,setPeople]=useState([]),[scope,setScope]=useState(''),[raw,setRaw]=useState(''),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const ids=raw.trim().split(/[\s,]+/).filter(Boolean),validIds=ids.length>0&&ids.length<=(kind==='project'?20:1)&&ids.every(x=>/^[1-9][0-9]{0,9}$/.test(x)&&Number(x)<=2147483647)&&new Set(ids).size===ids.length;
 useEffect(()=>{let active=true;Promise.allSettled([base44.functions.invoke('socialListening',{action:'listCampaigns',data:{}}),registry('list',{})]).then(([p,w])=>{if(!active)return;if(p.status==='fulfilled')setProjects(p.value.data.campaigns||[]);if(w.status==='fulfilled')setPeople((w.value.items||[]).filter(x=>x.type==='Candidate'));});return()=>{active=false}},[]);
 function reset(){setResult(null);setError('');setNotice('')}
 async function inspect(){
  if(!scope||!validIds||busy)return;setBusy(true);reset();
  try{const r=kind==='project'?(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:{result_ids:ids,limit:ids.length}})).data:await registry('watchlistAssessmentPilotPreview',{result_id:ids[0]},scope);setResult(r)}
  catch(e){setError(msg(e))}finally{setBusy(false)}
 }
 const allowed=kind==='project'?result?.approved_batch_start_available===true:result?.dispatch_authorized===true;
 const maximum=kind==='project'?result?.maximum_new_requests:result?.max_requests;
 async function run(){
  if(!allowed||busy||!validIds||!window.confirm('Run this exact approved sample? Up to '+maximum+' AI requests. No automatic publication.'))return;
  setBusy(true);setError('');setNotice('');
  try{const r=kind==='project'?(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentStart',id:scope,data:{result_ids:ids,limit:ids.length,approval_request:result.approval_request,max_requests:maximum,confirmed:true}})).data:await registry('watchlistAssessmentPilotStart',{result_id:ids[0],approval_request:result.approval_request,confirmed:true},scope);if(!['DISPATCH_ACCEPTED','QUEUED'].includes(r.state))throw Error('Dispatch not confirmed. Inspect saved status before another request.');setNotice('Assessment submitted. Inspect this same sample again to read saved results. Do not repeat an uncertain request.');setResult(null)}
  catch(e){setError(msg(e));setResult(null)}finally{setBusy(false)}
 }
 return <section className="rounded-xl border bg-white p-4 space-y-3" aria-label="Saved evidence assessment workbench" data-testid="dev1-saved-assessment-workbench">
  <h2 className="font-semibold">Real saved evidence — controlled assessment</h2><p className="text-sm text-slate-600">Select existing evidence. Preview is free. Only the exact approved sample can run; no automatic reprocessing or publication.</p>
  <label className="block text-sm">Assessment context<select className="intel-input w-full" disabled={busy} value={kind} onChange={e=>{setKind(e.target.value);setScope('');setRaw('');reset()}}><option value="project">Social Listening / Candidate Listening Project</option><option value="watchlist">Candidate own or related post</option></select></label>
  <label className="block text-sm">{kind==='project'?'Project':'Candidate'}<select className="intel-input w-full" value={scope} disabled={busy} onChange={e=>{setScope(e.target.value);reset()}}><option value="">Choose…</option>{(kind==='project'?projects:people).map(x=><option key={x.id} value={String(x.id)}>{x.name}</option>)}</select></label>
  <label className="block text-sm">Saved capture IDs ({kind==='project'?'1–20, comma or space separated':'one capture'})<input className="intel-input w-full" value={raw} disabled={busy} onChange={e=>{setRaw(e.target.value);reset()}}/></label>
  <button type="button" className="intel-ghost" disabled={busy||!scope||!validIds} onClick={inspect}>Inspect selected evidence (free)</button>
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm">{notice}</p>}
  {result&&<div className="rounded border p-3 space-y-2 text-sm">
   <p>{result.available===false?'Assessment storage unavailable':result.state||'Sample inspected'}</p>
   {result.counts&&Object.entries(result.counts).map(([key,value])=><p key={key}>{key.replaceAll('_',' ')}: {value}</p>)}
   {result.saved?.available&&<div className="space-y-1"><strong>Saved advisory assessment</strong><pre className="max-h-72 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(result.saved.assessment,null,2)}</pre></div>}
   {maximum!=null&&<p>Maximum new requests: {maximum}</p>}
   {result.approval_request&&(!Array.isArray(result.approval_request)||result.approval_request.length>0)&&!allowed&&<details><summary>Exact approval details (administrator)</summary><textarea className="intel-input w-full" rows={5} readOnly value={JSON.stringify(result.approval_request,null,2)}/></details>}
   <button type="button" className="intel-button" disabled={!allowed||busy} onClick={run}>Run approved sample</button>
   {!allowed&&<p className="text-xs text-slate-600">No paid execution authorized for this selection. Saved evidence and previous decisions remain unchanged.</p>}
  </div>}
 </section>
}
