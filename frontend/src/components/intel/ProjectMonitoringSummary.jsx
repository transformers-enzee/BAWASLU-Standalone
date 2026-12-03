import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';
export default function ProjectMonitoringSummary({campaignId,evidenceCount,collection,legacyBatch}){
 const [status,setStatus]=useState(null);
 useEffect(()=>{let active=true,timer;async function load(){try{const r=await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:campaignId,data:{monitoring_summary:true}});if(active)setStatus(String(r.data?.campaign_id)===String(campaignId)?r.data:{available:false})}catch{if(active)setStatus({available:false})}finally{if(active)timer=setTimeout(load,30000)}}load();return()=>{active=false;clearTimeout(timer)}},[campaignId]);
 const counts=status?.monitoring_counts;
 const attention=Boolean(legacyBatch?.uncertain||collection?.submission_uncertain||collection?.continuation_uncertain||collection?.recovery_available||collection?.worker_stale||collection?.identity_conflict_occurrences>0);
 const limited=Boolean(collection?.development_credit_cap!=null||collection?.provider_limit_reached||collection?.candidate_limit_reached||['LEGACY_COVERAGE_UNVERIFIED','PROVIDER_LIMIT_POSSIBLE','EXPORT_INCOMPLETE','PROVIDER_PARTIAL'].includes(collection?.delivery_coverage));
 const collectionLabel=attention?'Needs attention':({COMPLETED:'Collection completed',RUNNING:'Collecting',QUEUED:'Queued',PARTIAL:'Partial collection',FAILED:'Collection failed'})[collection?.status]||'No recent collection';
 return <section className="rounded-xl border bg-white p-3 space-y-2" aria-label="Monitoring status" data-testid="project-monitoring-summary">
  <div className="flex flex-wrap items-center justify-between gap-2"><strong>Monitoring status</strong><span className={attention?'text-sm text-amber-800':'text-sm text-slate-600'}>{collectionLabel}</span></div>
  <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm"><span><strong>{evidenceCount??'—'}</strong> saved posts</span>{counts&&<><span><strong>{counts.saved_central_receipts}</strong> saved AI assessment receipts</span><span><strong>{counts.queued}</strong> pending queue entries</span>{counts.legacy_processing>0&&<span>{counts.legacy_processing} processing (legacy)</span>}</>}</div>
  {!status&&<p className="text-xs text-slate-500">Checking assessment status…</p>}{status&&!counts&&<p className="text-xs text-slate-500">Central assessment status unavailable.</p>}
  {counts&&<p className="text-xs text-slate-600">{counts.no_queue_or_receipt>0?counts.no_queue_or_receipt+' posts have no queue entry or central assessment receipt. ':''}{counts.central_review_required>0?counts.central_review_required+' saved runs require administrator review. ':''}Saved receipts do not establish current assessment compatibility or operational publication.</p>}
  {attention&&<p role="alert" className="text-xs text-amber-800">Collection requires administrator attention. Saved posts remain accessible; do not repeat a paid collection until resolved.</p>}
  {limited&&<p className="text-xs text-slate-500">Collection coverage is limited or not fully verified.</p>}
 </section>
}
