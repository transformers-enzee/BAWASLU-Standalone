// Browser-coordinated exact selection. The server remains the paid authorization boundary.
// Closing the workbench stops submitting subsequent chunks; existing server receipts remain.
export const INTERNAL_CHUNK_SIZE=20;
export function chunks(ids){
 if(!Array.isArray(ids)||new Set(ids).size!==ids.length||ids.some(x=>typeof x!=='string'||! /^[1-9][0-9]{0,9}$/.test(x)||Number(x)>2147483647))throw Error('Invalid saved capture selection');
 return Array.from({length:Math.ceil(ids.length/INTERNAL_CHUNK_SIZE)},(_,i)=>ids.slice(i*INTERNAL_CHUNK_SIZE,(i+1)*INTERNAL_CHUNK_SIZE));
}
export function validatePreview(r,ids){
 if(r?.available!==true||r.state!=='MANUAL_BATCH_PREVIEW'||JSON.stringify(r.selected_result_ids)!==JSON.stringify(ids)||!Array.isArray(r.items)||r.items.length!==ids.length||JSON.stringify(r.items.map(x=>String(x.result_id)))!==JSON.stringify(ids)||!Array.isArray(r.approval_request)||r.maximum_new_requests!==2*r.approval_request.length)throw Error('Assessment preview does not match selection. Inspect again.');
 const expected=r.items.filter(x=>['NOT_ASSESSED','INPUT_CHANGED'].includes(x.state)).map(x=>String(x.result_id));
 if(JSON.stringify(r.approval_request.map(x=>String(x.result_id)))!==JSON.stringify(expected))throw Error('Assessment approval does not match eligible saved captures.');
 return r;
}
export async function buildPlan(ids,preview,{onlyUnassessed=false,active=()=>true,onProgress=()=>{}}={}){
 const plan=[],counts={};let inspected=0,skippedCurrent=0,skippedHeld=0,selected=[];
 for(const group of chunks(ids)){
  if(!active())throw Error('Selection inspection stopped.');
  let r=validatePreview(await preview(group),group);
  if(onlyUnassessed){
   const fresh=r.items.filter(x=>['NOT_ASSESSED','INPUT_CHANGED'].includes(x.state)).map(x=>String(x.result_id));
   skippedCurrent+=r.items.filter(x=>x.reuse_available).length;
   skippedHeld+=group.length-fresh.length-r.items.filter(x=>x.reuse_available).length;
   if(fresh.length&&fresh.length!==group.length){
    if(!active())throw Error('Selection inspection stopped.');
    r=validatePreview(await preview(fresh),fresh);
   }
   if(!fresh.length){inspected+=group.length;onProgress(inspected,ids.length);continue}
  }
  for(const [k,v] of Object.entries(r.counts||{}))counts[k]=(counts[k]||0)+v;
  selected.push(...r.selected_result_ids);
  plan.push(r);inspected+=group.length;onProgress(inspected,ids.length);
 }
 const runnable=plan.filter(r=>r.maximum_new_requests>0);
 const blockers=plan.filter(r=>r.items.some(x=>!x.reuse_available)&&!r.dispatch_authorized).flatMap(r=>r.blockers?.length?r.blockers:[r.reason||'Assessment not authorized']);
 return {state:'MANUAL_BULK_PREVIEW',available:true,selected_result_ids:selected,counts,
  maximum_new_requests:plan.reduce((n,r)=>n+r.maximum_new_requests,0),dispatch_authorized:runnable.length>0&&!blockers.length,
  unlimited_development_requests:plan.length>0&&plan.every(r=>r.unlimited_development_requests===true),
  remaining_requests:plan.find(r=>r.remaining_requests!=null)?.remaining_requests??null,
  reason:[...new Set(blockers)].join(' ')||(!runnable.length?'No new eligible requests. Current assessments are reused; held receipts are not retried.':''),
  skippedCurrent,skippedHeld,plan};
}
export async function runPlan(plan,{start,status,active=()=>true,onProgress=()=>{},sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms)),maxChecks=300}){
 let completed=0,submitted=0;
 const total=plan.reduce((n,r)=>n+r.selected_result_ids.length,0);
 for(const r of plan){
  if(!active())return {completed,submitted,total,stopped:true};
  if(r.maximum_new_requests===0){if(r.items.every(x=>x.reuse_available)){completed+=r.items.length;onProgress({completed,submitted,total,items:r.items});continue}throw Error('Unresolved selection. Inspect before dispatch.')}
  if(!r.dispatch_authorized)throw Error(r.reason||'Assessment not authorized.');
  const response=await start(r);
  if(!['DISPATCH_ACCEPTED','QUEUED'].includes(response?.state))throw Error('Dispatch not confirmed. Inspect saved receipts before trying again.');
  submitted+=r.approval_request.length;
  let finished=false;
  for(let check=0;check<maxChecks;check++){
   if(!active())return {completed,submitted,total,stopped:true};
   const live=await status(r.selected_result_ids);
   if(live?.state!=='MANUAL_BATCH_STATUS'||JSON.stringify(live.selected_result_ids)!==JSON.stringify(r.selected_result_ids)||!Array.isArray(live.items)||JSON.stringify(live.items.map(x=>String(x.result_id)))!==JSON.stringify(r.selected_result_ids))throw Error('Saved status unavailable or selection changed. No further batches sent.');
   const ready=live.items.filter(x=>x.reuse_available).length;
   onProgress({completed:completed+ready,submitted,total,items:live.items});
   if(live.items.some(x=>x.receipt_state==='HELD'||x.state==='QUALITY_REVIEW_REQUIRED'))throw Error('Assessment held or requires quality review. No further batches sent.');
   if(ready===r.selected_result_ids.length){completed+=ready;finished=true;break}
   await sleep(10000);
  }
  if(!finished)throw Error('Assessment outcome is not confirmed. No further batches sent. Inspect saved receipts; do not retry an uncertain request.');
 }
 return {completed,submitted,total,stopped:false};
}
