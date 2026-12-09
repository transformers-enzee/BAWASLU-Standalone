import {useEffect,useRef,useState} from 'react';
import {buildPlan,runPlan} from '@/lib/manualAssessmentBulk.mjs';
import {base44} from '@/api/base44Client';
import {registry} from '@/components/intel/useIntel';

const msg=e=>e?.response?.data?.detail||e.message||'Request failed';
export default function Dev1SavedAssessmentWorkbench({fixedKind=null,fixedScope=null,fixedRelation=null,onSubmitted=null}){
 const compact=Boolean(fixedKind&&fixedScope);
 const [kind,setKind]=useState(fixedKind||'project'),[projects,setProjects]=useState([]),[people,setPeople]=useState([]),[scope,setScope]=useState(fixedScope?String(fixedScope):''),[raw,setRaw]=useState(''),[result,setResult]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [catalog,setCatalog]=useState(null),[catalogError,setCatalogError]=useState(''),[relation,setRelation]=useState(fixedRelation||'OWN_POST'),[page,setPage]=useState(1),[cursor,setCursor]=useState(0),[saved,setSaved]=useState(null),[enrolled,setEnrolled]=useState('');
 const [submitted,setSubmitted]=useState(null),[progress,setProgress]=useState(null),[pollError,setPollError]=useState(''),[refreshProgress,setRefreshProgress]=useState(0);
 const mounted=useRef(true),[bulkProgress,setBulkProgress]=useState(null);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[]);
 const ids=raw.trim().split(/[\s,]+/).filter(Boolean),validIds=ids.length>0&&(compact||ids.length<=(kind==='project'?20:1))&&ids.every(x=>/^[1-9][0-9]{0,9}$/.test(x)&&Number(x)<=2147483647)&&new Set(ids).size===ids.length;
 useEffect(()=>{if(compact)return;let active=true;Promise.allSettled([base44.functions.invoke('socialListening',{action:'listCampaigns',data:{}}),registry('list',{})]).then(([p,w])=>{if(!active)return;if(p.status==='fulfilled')setProjects(p.value.data.campaigns||[]);if(w.status==='fulfilled')setPeople((w.value.items||[]).filter(x=>x.type==='Candidate'));});return()=>{active=false}},[]);
 function reset(){setBulkProgress(null);setSubmitted(null);setProgress(null);setPollError('');setResult(null);setSaved(null);setError('');setNotice('');setEnrolled('')}
 useEffect(()=>{let active=true;setCatalog(null);setCatalogError('');if(!scope)return;const request=kind==='project'?base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:{sample_catalog:true,after_link_id:cursor}}).then(r=>r.data):registry('independentWatchlistFeed',{page,page_size:20,relation,related_lookback_days:null},scope);request.then(r=>{if(!active)return;if(kind==='project'){if(String(r.campaign_id)!==scope||r.available!==true)throw Error('Project sample catalog unavailable');setCatalog(r)}else{if(String(r.watchlist_id)!==scope||Number(r.page)!==page||r.relation!==relation||!Array.isArray(r.posts)||r.posts.some(x=>x.relation!==relation))throw Error('Candidate sample response did not match');setCatalog({items:r.posts.map(x=>({result_id:String(x.id),platform:x.platform,published_at:x.published_at,excerpt:(x.text||'').slice(0,500),queue_state:'SAVED_EVIDENCE'})),next_page:page*20<r.total})}}).catch(e=>{if(active)setCatalogError(msg(e))});return()=>{active=false}},[kind,scope,relation,page,cursor]);
 useEffect(()=>{
  if(!compact||!submitted||submitted.bulk)return;
  let active=true,timer,checks=0;
  async function poll(){
   try{
    const data={manual_batch:true,status_only:true,result_ids:submitted.ids,relation};
    const r=kind==='project'?(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data})).data:await registry('watchlistAssessmentPilotPreview',data,scope);
    if(!active)return;
    if(r.state!=='MANUAL_BATCH_STATUS'||String(r.scope_id)!==scope||JSON.stringify(r.selected_result_ids)!==JSON.stringify(submitted.ids))throw Error('Saved status unavailable or selection changed');
    setProgress(r);setPollError('');
    if(r.items.every(x=>x.reuse_available)||r.items.some(x=>x.receipt_state==='HELD'||x.state==='QUALITY_REVIEW_REQUIRED'))return;
   }catch(e){if(active)setPollError(msg(e))}
   if(active&&++checks<60)timer=setTimeout(poll,5000);
  }
  poll();return()=>{active=false;clearTimeout(timer)};
 },[compact,submitted,refreshProgress,kind,scope,relation]);
 function chooseCapture(value){const id=String(value);reset();setRaw(!compact&&kind==='watchlist'?id:ids.includes(id)?ids.filter(x=>x!==id).join(', '):(compact||ids.length<20)?[...ids,id].join(', '):raw)}
 async function enroll(){if(kind!=='project'||!catalog?.can_enroll_selected||!validIds||busy||!window.confirm('Enroll these exact saved posts into the held development queue? No paid requests.'))return;setBusy(true);reset();try{const r=(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:{enroll_selected:true,result_ids:ids,confirmed:true}})).data;setEnrolled(r.created_pending_jobs+' new pending entries created. Inspect the selected sample next.')}catch(e){setError(msg(e))}finally{setBusy(false)}}
 async function inspectSaved(){if(kind!=='project'||!validIds||ids.length>20||busy)return;setBusy(true);reset();try{setSaved((await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:{saved_advisory:true,result_ids:ids}})).data)}catch(e){setError(msg(e))}finally{setBusy(false)}}
 async function manualCall(action,group,extra={}){
  const data={manual_batch:true,result_ids:group,relation,...extra};
  return kind==='project'?(await base44.functions.invoke('socialListening',{action:action==='start'?'campaignCentralAssessmentStart':'campaignCentralAssessmentReadiness',id:scope,data})).data:await registry(action==='start'?'watchlistAssessmentPilotStart':'watchlistAssessmentPilotPreview',data,scope);
 }
 async function inspectAll(){
  if(!compact||busy||!scope)return;setBusy(true);reset();
  try{
   const found=new Set();let next=0,pg=1,more=true;
   while(more&&mounted.current){
    if(kind==='project'){
     const r=(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:{sample_catalog:true,after_link_id:next}})).data;
     if(!r?.available||String(r.campaign_id)!==scope||!Array.isArray(r.items))throw Error('Project catalog unavailable');
     r.items.forEach(x=>found.add(String(x.result_id)));const previous=next;next=r.next_after_link_id;more=next!=null;if(more&&(!Number.isInteger(next)||next<=previous))throw Error('Project catalog cursor did not advance');
    }else{
     const r=await registry('independentWatchlistFeed',{page:pg,page_size:50,relation,related_lookback_days:null},scope);
     if(String(r.watchlist_id)!==scope||Number(r.page)!==pg||r.relation!==relation||!Array.isArray(r.posts)||r.posts.some(x=>x.relation!==relation))throw Error('Candidate catalog unavailable or changed');
     r.posts.filter(x=>String(x.text||'').trim()).forEach(x=>found.add(String(x.id)));more=pg*50<r.total;if(more&&!r.posts.length)throw Error('Candidate catalog did not advance');pg++;
    }
    setNotice('Reading saved evidence: '+found.size+' unique captures found. No AI requests.');
   }
   if(!mounted.current)return;
   const plan=await buildPlan([...found],group=>manualCall('preview',group),{onlyUnassessed:true,active:()=>mounted.current,onProgress:(n,total)=>setNotice('Inspecting '+n+' / '+total+' saved captures (free).')});
   if(!mounted.current)return;
   setRaw(plan.selected_result_ids.join(', '));setResult(plan);setNotice('Skipped '+plan.skippedCurrent+' current assessments and '+plan.skippedHeld+' held or unresolved captures.');
  }catch(e){if(mounted.current)setError(msg(e))}finally{if(mounted.current)setBusy(false)}
 }
 async function inspect(){
  if(!scope||!validIds||busy)return;setBusy(true);reset();
  try{if(compact){const r=await buildPlan(ids,group=>manualCall('preview',group),{active:()=>mounted.current,onProgress:(n,total)=>setNotice('Inspecting '+n+' / '+total+' saved captures (free).')});if(mounted.current){setResult(r);setNotice('');}return}const batch={manual_batch:true,result_ids:ids,relation};const r=kind==='project'?(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:scope,data:compact?batch:{result_ids:ids,limit:ids.length}})).data:await registry('watchlistAssessmentPilotPreview',compact?batch:{result_id:ids[0]},scope);setResult(r)}
  catch(e){setError(msg(e))}finally{setBusy(false)}
 }
 const allowed=compact?result?.dispatch_authorized===true:kind==='project'?result?.approved_batch_start_available===true:result?.dispatch_authorized===true;
 const maximum=compact||kind==='project'?result?.maximum_new_requests:result?.max_requests;
 async function run(){
  if(!allowed||busy||!validIds||!window.confirm('Run this exact approved sample? Up to '+maximum+' AI requests. No automatic publication.'))return;
  setBusy(true);setError('');setNotice('');
  try{if(compact){const plan=result.plan;if(!Array.isArray(plan))throw Error('Inspect selected evidence again.');setSubmitted({ids:[...ids],bulk:true});setResult(null);setNotice('Assessment running. Keep this dialog open; completed results are saved.');const outcome=await runPlan(plan,{active:()=>mounted.current,start:r=>manualCall('start',r.selected_result_ids,{approval_request:r.approval_request,max_requests:r.maximum_new_requests,confirmed:true}),status:group=>manualCall('preview',group,{status_only:true}),onProgress:v=>{if(mounted.current){setBulkProgress(v);setProgress({items:v.items})}}});if(mounted.current)setNotice(outcome.completed+' of '+outcome.total+' selected captures have current saved results.');return}const batch={manual_batch:true,result_ids:ids,relation,approval_request:result.approval_request,max_requests:maximum,confirmed:true};const r=kind==='project'?(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentStart',id:scope,data:compact?batch:{result_ids:ids,limit:ids.length,approval_request:result.approval_request,max_requests:maximum,confirmed:true}})).data:await registry('watchlistAssessmentPilotStart',compact?batch:{result_id:ids[0],approval_request:result.approval_request,confirmed:true},scope);if(!['DISPATCH_ACCEPTED','QUEUED'].includes(r.state))throw Error('Dispatch not confirmed. Inspect saved status before another request.');setNotice(compact?'Assessment submitted. Saved receipts update below; do not repeat an uncertain request.':'Assessment submitted. Inspect this same sample again to read saved results. Do not repeat an uncertain request.');if(compact)setSubmitted({ids:[...ids]});setResult(null);onSubmitted?.()}
  catch(e){if(mounted.current){setError(msg(e));setResult(null)}}finally{if(mounted.current){setBusy(false);if(compact)onSubmitted?.()}}
 }
 return <section className="rounded-xl border bg-white p-4 space-y-3" aria-label="Saved evidence assessment workbench" data-testid="dev1-saved-assessment-workbench" data-i18n-exempt="true">
  <h2 className="font-semibold">Real saved evidence — controlled assessment</h2><p className="text-sm text-slate-600">Select existing evidence. Preview is free. Only the exact approved sample can run; no automatic reprocessing or publication.</p>
  {!compact&&<><label className="block text-sm">Assessment context<select className="intel-input w-full" disabled={busy} value={kind} onChange={e=>{setKind(e.target.value);setScope('');setRaw('');setPage(1);setCursor(0);setCatalog(null);reset()}}><option value="project">Social Listening / Candidate Listening Project</option><option value="watchlist">Candidate own or related post</option></select></label>
  <label className="block text-sm">{kind==='project'?'Project':'Candidate'}<select className="intel-input w-full" value={scope} disabled={busy} onChange={e=>{setScope(e.target.value);setRaw('');setPage(1);setCursor(0);setCatalog(null);reset()}}><option value="">Choose…</option>{(kind==='project'?projects:people).map(x=><option key={x.id} value={String(x.id)}>{x.name}</option>)}</select></label></>}
  {scope&&<div className="space-y-2 rounded border p-3" aria-label="Browse saved evidence">
   {kind==='watchlist'&&!fixedRelation&&<label className="block text-sm">Post source<select className="intel-input w-full" value={relation} disabled={busy} onChange={e=>{setRelation(e.target.value);setPage(1);setRaw('');setCatalog(null);reset()}}><option value="OWN_POST">Posts from their accounts</option><option value="THIRD_PARTY_MENTION">Posts about them</option></select></label>}
   {catalogError&&<p role="alert" className="text-sm text-red-700">{catalogError}</p>}{!catalog&&!catalogError&&<p role="status" className="text-sm">Loading saved evidence…</p>}
   {catalog&&<>{compact&&<div className="flex flex-wrap gap-2" aria-label="Select pending batch">{[5,10,20].map(n=><button key={n} type="button" className="intel-ghost" disabled={busy||!catalog.items.length} onClick={()=>{reset();setRaw(catalog.items.slice(0,n).map(x=>String(x.result_id)).join(', '))}}>Select up to {n} posts</button>)}<button type="button" className="intel-ghost" disabled={busy} onClick={inspectAll}>Assess all unassessed posts</button><button type="button" className="intel-ghost" disabled={busy||!ids.length} onClick={()=>{reset();setRaw('')}}>Clear selection</button></div>}<p className="text-xs text-slate-600">Choose {compact?'any number of saved captures across pages':kind==='project'?'up to 20 saved captures':'one saved capture'}. Assess all scans all saved dates in this Project or candidate feed. A selection is not a paid approval or a validated benchmark.</p><div className="max-h-96 overflow-auto space-y-2">{catalog.items.map(x=><label key={x.result_id} className="flex gap-2 border rounded p-2 text-sm"><input type={compact||kind==='project'?'checkbox':'radio'} name="saved-capture" checked={ids.includes(String(x.result_id))} disabled={busy||(!compact&&kind==='project'&&ids.length>=20&&!ids.includes(String(x.result_id)))} onChange={()=>chooseCapture(x.result_id)}/><span><strong>#{x.result_id} · {x.platform||'Unknown source'}</strong><span className="block text-xs text-slate-500">{x.published_at||'Date unknown'} · {x.queue_state.replaceAll('_',' ')}</span><span className="block break-words">{x.excerpt}</span></span></label>)}</div>{!catalog.items.length&&<p>No accessible captures on this page.</p>}<div className="flex gap-2">{kind==='project'?<><button type="button" className="intel-ghost" disabled={busy||cursor===0} onClick={()=>setCursor(0)}>First page</button><button type="button" className="intel-ghost" disabled={busy||catalog.next_after_link_id==null} onClick={()=>setCursor(catalog.next_after_link_id)}>Next page</button></>:<><button type="button" className="intel-ghost" disabled={busy||page===1} onClick={()=>setPage(x=>x-1)}>Previous page</button><button type="button" className="intel-ghost" disabled={busy||!catalog.next_page} onClick={()=>setPage(x=>x+1)}>Next page</button></>}</div></>}
  </div>}
  {!compact&&<label className="block text-sm">Saved capture IDs ({kind==='project'?'1–20, comma or space separated':'one capture'})<input className="intel-input w-full" value={raw} disabled={busy} onChange={e=>{setRaw(e.target.value);reset()}}/></label>}
  {compact&&<p role="status" data-i18n-exempt="true" className="text-sm">{String(ids.length)+' selected · at most '+String(ids.length*2)+' AI requests before reuse checks'}</p>}
  <button type="button" className="intel-ghost" disabled={busy||!scope||!validIds} onClick={inspect}>Inspect selected evidence (free)</button>
  <div className="flex flex-wrap gap-2">{!compact&&kind==='project'&&catalog?.can_enroll_selected&&<button type="button" className="intel-ghost" disabled={busy||!validIds} onClick={enroll}>Enroll selected posts (free)</button>}{kind==='project'&&<button type="button" className="intel-ghost" disabled={busy||!scope||!validIds||ids.length>20} onClick={inspectSaved}>View saved advisory results (free)</button>}</div>
  {enrolled&&<p role="status" className="text-sm">{enrolled}</p>}
  {saved&&<details open><summary>Saved advisory results — not published</summary><pre className="max-h-96 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(saved.items||[],null,2)}</pre></details>}
  {!compact&&validIds&&scope&&<details><summary>Reusable sample selection (not benchmark labels)</summary><textarea readOnly rows={4} className="intel-input w-full" value={JSON.stringify({context:kind,scope_id:scope,result_ids:ids,...(kind==='watchlist'?{relation}:{}),labels_validated:false},null,2)}/></details>}
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm">{notice}</p>}
  {compact&&submitted&&<div className="rounded border p-3 space-y-2 text-sm" aria-label="Saved assessment progress">
   <strong>Assessment progress — saved receipts</strong>
   {progress?<><p>{bulkProgress?bulkProgress.completed:progress.items.filter(x=>x.reuse_available).length} of {submitted.ids.length} selected posts have current saved results.</p>
    <p>{progress.items.reduce((n,x)=>n+(x.reserved_requests||0),0)} recorded request reservations in the displayed group; not a provider invoice.</p>
    {progress.items.map(x=><div key={x.result_id} className="border-t pt-2"><p>#{x.result_id} · {x.reuse_available?'Current result saved':x.receipt_state==='CLAIMED'?'Claimed — processing or awaiting reconciliation':x.receipt_state==='HELD'?'Held — review required':x.state.replaceAll('_',' ')}</p>
     {x.assessment_summary&&<details><summary>View AI findings (advisory)</summary><p>Relevance: {x.assessment_summary.relevance?.label||'Undetermined'} · Sentiment: {x.assessment_summary.sentiment?.label||'Undetermined'}</p><p>Classification: {(x.assessment_summary.categories||[]).join(', ')||'None'} · Screening: {x.assessment_summary.screening||'Undetermined'}</p><p>Verification: {x.assessment_summary.verification_status||'Unknown'}</p>{x.assessment_summary.relevance_dimensions&&<div className="space-y-1">{['project','candidate','electoral','bawaslu'].map(d=>{const v=x.assessment_summary.relevance_dimensions[d];return v&&v.label!=='NOT_APPLICABLE'?<details key={d}><summary>{d==='bawaslu'?'BAWASLU':d[0].toUpperCase()+d.slice(1)} relevance: {v.label.replaceAll('_',' ')}</summary><p>Layer 1: {v.primary?.label} — {v.primary?.reason}</p>{v.primary?.quote&&<p>Source: {v.primary.quote}</p>}<p>Layer 2: {v.verifier?.label||'Not verified'} — {v.verifier?.reason}</p>{v.verifier?.quote&&<p>Source: {v.verifier.quote}</p>}</details>:null})}</div>}<pre className="max-h-56 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(x.assessment_summary,null,2)}</pre></details>}
    </div>)}</>:<p>Checking saved assessment receipts…</p>}
   {pollError&&<p role="alert">{pollError}</p>}
   {!submitted.bulk&&<button type="button" className="intel-ghost" onClick={()=>setRefreshProgress(x=>x+1)}>Refresh assessment progress (free)</button>}{submitted.bulk&&<p>Keep this dialog open to submit subsequent groups. Closing stops further submissions; already submitted server requests may finish. Reopen and inspect unassessed posts to continue.</p>}
   <p className="text-xs text-slate-600">Status checks do not start AI requests. A missing receipt is not proof of failure. No automatic retries or publication.</p>
  </div>}
  {result&&<div className="rounded border p-3 space-y-2 text-sm">
   <p>{result.available===false?'Assessment storage unavailable':result.state||'Sample inspected'}</p>
   {compact&&result.plan&&<p>{result.plan.length} internal processing group(s). One confirmation; no automatic retries.</p>}{result.counts&&Object.entries(result.counts).map(([key,value])=><p key={key}>{key.replaceAll('_',' ')}: {value}</p>)}
   {result.saved?.available&&<div className="space-y-1"><strong>Saved advisory assessment</strong><pre className="max-h-72 overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(result.saved.assessment,null,2)}</pre></div>}
   {maximum!=null&&<p>Maximum new requests: {maximum}</p>}
   {!compact&&result.approval_request&&(!Array.isArray(result.approval_request)||result.approval_request.length>0)&&!allowed&&<details><summary>Exact approval details (administrator)</summary><textarea className="intel-input w-full" rows={5} readOnly value={JSON.stringify(result.approval_request,null,2)}/></details>}
   <button type="button" className="intel-button" disabled={!allowed||busy} onClick={run}>{compact?'Confirm & Run Assessment':'Run approved sample'}</button>
   {compact&&result.unlimited_development_requests===true&&<p>Development request allowance: No daily or lifetime limit. No user-facing selection cap. Provider charges still apply.</p>}{compact&&result.remaining_requests!=null&&<p>Remaining development requests: {result.remaining_requests}</p>}{compact&&result.reason&&<p role="status">{result.reason}</p>}{!allowed&&!compact&&<p className="text-xs text-slate-600">{maximum===0||result.saved?.available?'No new AI requests required for compatible saved evidence.':'No paid execution authorized for this selection. Exact administrator approval and coordinated scope are required.'} Saved evidence and previous decisions remain unchanged.</p>}
  </div>}
 </section>
}
