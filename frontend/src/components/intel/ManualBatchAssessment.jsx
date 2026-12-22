// Temporary manual mode for AI assessment: an officer picks saved posts in
// Collected Posts, confirms the cost once for the whole selection, then follows
// each post's saved result here. Automatic assessment after collection will
// replace this flow, so it deliberately stays a thin confirmation surface.
import FrameworkScreening from '@/components/intel/FrameworkScreening';

const STATUS={RUNNING:'Assessing…',DONE:'Assessment saved',FAILED:'Assessment failed',STILL_PROCESSING:'Still processing'};

export default function ManualBatchAssessment({preview,busy,onConfirm,onCancel,notice,results}){
 const ready=(preview||[]).filter(item=>!item.error);
 const totalRequests=ready.reduce((n,item)=>n+Number(item.estimated_ai_requests||1),0);
 const blocked=ready.some(item=>item.ai_key_configured===false);
 return <>
  {preview&&<div className="rounded-lg border border-amber-300 p-3 space-y-2 text-xs" role="status" data-testid="manual-batch-preview">
   <strong>{ready.length} selected post{ready.length===1?'':'s'} · AI assessment cost preview</strong>
   <ul className="space-y-1">{preview.map(item=><li key={item.result_id}>Post #{item.result_id} · {item.error?item.error:(item.reanalysis?'versioned reanalysis':'first assessment')+' · '+Number(item.estimated_ai_requests||1)+' AI request'+(Number(item.estimated_ai_requests||1)===1?'':'s')}</li>)}</ul>
   {ready.length>0&&<p>{totalRequests} AI request{totalRequests===1?'':'s'} in total · SocialCrawl credits: 0 · variable token-based provider pricing. Each post keeps its own saved assessment history.</p>}
   <button type="button" className="intel-button" disabled={busy||!ready.length||blocked} onClick={onConfirm}>Confirm paid AI analysis for {ready.length} post{ready.length===1?'':'s'}</button>
   <button type="button" className="intel-ghost ml-2" onClick={onCancel}>Cancel</button>
   {blocked&&<p>AI provider key not configured.</p>}
  </div>}
  {notice&&<p role="status" className="text-xs">{notice}</p>}
  {results&&<div className="space-y-2" data-testid="manual-batch-results">
   {results.map(row=><div key={row.result_id} className={'rounded-lg border p-3 space-y-1 text-xs '+(row.state==='DONE'?'border-teal-300 bg-teal-50':row.state==='FAILED'?'border-amber-300 bg-amber-50':'border-slate-200 bg-slate-50')}>
    <strong>Post #{row.result_id} · {STATUS[row.state]||row.state}</strong>
    {row.state==='DONE'&&row.assessment&&<>
     <p><span className="font-semibold">Relevance:</span> {row.assessment.relevance_label||'—'} · confidence {row.assessment.relevance_confidence||'—'} · model {row.assessment.model_version||'—'}</p>
     {row.assessment.sentiment&&<p><span className="font-semibold">Sentiment:</span> {row.assessment.sentiment}</p>}
     <FrameworkScreening record={row.assessment.framework_phase1}/>
    </>}
    {row.message&&<p>{row.message}</p>}
   </div>)}
  </div>}
 </>;
}
