import {useEffect, useRef, useState} from 'react';
import {base44} from '@/api/base44Client';
import CollectionProgressPanel from '@/components/intel/CollectionProgressPanel';

const FINISHED=['COMPLETED','FAILED','NEEDS_ATTENTION','NO_NEW_POSTS'];
const since=value=>{if(!value)return 'No successful AI activity recorded';const d=new Date(value);if(Number.isNaN(d.getTime()))return 'Unknown';const m=Math.max(0,Math.round((Date.now()-d.getTime())/60000));return m<1?'Less than a minute ago':m+' minute(s) ago'};
const labels={COLLECTING:'Collecting SocialCrawl posts',ASSESSING:'AI assessment in progress',
 COMPLETED:'Assessment complete',AWAITING_MANUAL_ASSESSMENT:'Collection saved — awaiting manual assessment',NEEDS_ATTENTION:'Paused — action required',
 FAILED:'Run failed',NO_NEW_POSTS:'No new posts captured'};
export default function AssessmentProgressDialog({title,run,onRefresh,onResume,onClose,loading=false,previewLoading=false,error='',showCost=false,onConfirm=null,onReuse=null,preview=null,booleanExpression='',creditCap=20,retrievalStrategy='BALANCED',onCollectionOptions=null,showDeveloperTools=false,candidateCollectionMode=false}){
 const [qaCap,setQaCap]=useState('');
 const [qaDepth,setQaDepth]=useState(1);
 const [budgetAck,setBudgetAck]=useState(false);
 const [candidateCapInput,setCandidateCapInput]=useState('');
 const candidateBudgetControl=Boolean(candidateCollectionMode&&onCollectionOptions&&!showDeveloperTools);
 useEffect(()=>{
  if(!candidateBudgetControl||!preview)return;
  // Offer the administrator's existing cap when one is configured. Without a
  // default, require the officer to enter an explicit bound before activation.
  setCandidateCapInput(previous=>previous!==''?previous:
   (Number.isSafeInteger(preview.development_credit_cap)?String(preview.development_credit_cap):
    Number.isSafeInteger(preview.configured_default_credit_cap)?String(preview.configured_default_credit_cap):''));
 },[candidateBudgetControl,preview?.signature]);
 const qaCapRef=useRef(null),qaDepthRef=useRef(null);
 const qaConfigured=Boolean(preview?.development_credit_options&&onCollectionOptions);
 const qaEnabled=qaConfigured&&showDeveloperTools;
 const selectedCandidateCap=candidateCapInput.trim()===''?null:Number(candidateCapInput);
 const candidateCapCeiling=Number.isSafeInteger(preview?.configured_default_credit_cap)?preview.configured_default_credit_cap:null;
 const candidateCapValid=Number.isSafeInteger(selectedCandidateCap)&&selectedCandidateCap>0&&
  (candidateCapCeiling===null||selectedCandidateCap<=candidateCapCeiling);
 const candidateCapConfirmed=Boolean(candidateBudgetControl&&candidateCapValid&&preview?.signature&&
  preview.development_budget_mode==='CAPPED'&&preview.development_credit_cap===selectedCandidateCap&&
  preview.credit_cap===selectedCandidateCap&&!preview.paid_collection_blocked&&!preview.preview_error);
 function applyCandidateCap(){
  if(!candidateCapValid||loading||previewLoading)return;
  onCollectionOptions({development_budget_mode:'CAPPED',development_credit_cap:selectedCandidateCap,
   search_pages:preview?.search_pages||1});
 }
 const administratorPlan=qaConfigured&&!showDeveloperTools&&preview?.administrator_default_applied===true&&preview?.development_budget_mode==='CAPPED'&&Number.isSafeInteger(preview?.development_credit_cap)&&preview.development_credit_cap>0&&preview.credit_cap===preview.development_credit_cap&&[1,2,3,5,10].includes(preview.search_pages)&&!!preview.signature&&!preview.paid_collection_blocked;
 const operatorBudgetPlan=qaConfigured&&!showDeveloperTools&&preview?.operator_budget_override_reviewed===true&&preview?.development_budget_mode==='CAPPED'&&Number.isSafeInteger(preview?.development_credit_cap)&&preview.development_credit_cap>0&&preview.credit_cap===preview.development_credit_cap&&!!preview.signature&&!preview.paid_collection_blocked;
 const qaBlocked=qaConfigured&&!showDeveloperTools&&!administratorPlan&&!operatorBudgetPlan;
 const budgetMinimum=Number.isSafeInteger(preview?.provider_minimum_credits)?preview.provider_minimum_credits:null;
 const canReviewHigherBudget=Boolean(qaConfigured&&!showDeveloperTools&&preview?.operator_budget_override_available&&budgetMinimum&&preview?.paid_collection_blocked&&budgetMinimum>(preview?.development_credit_cap||0));
 function reviewSuggestedMinimum(){
  if(!canReviewHigherBudget||previewLoading||loading)return;
  setBudgetAck(false);
  onCollectionOptions({development_budget_mode:'CAPPED',development_credit_cap:budgetMinimum,search_pages:preview.search_pages||1,budget_override_ack:true});
 }
 const capValue=qaCap.trim()===''?null:Number(qaCap);
 const capValid=capValue===null||(Number.isSafeInteger(capValue)&&capValue>0);
 const qaDirty=qaEnabled&&(!preview.signature||preview.paid_collection_blocked||preview.development_budget_mode!==(capValue===null?'FULL':'CAPPED')||capValue!==(preview.development_credit_cap??null)||(capValue!==null&&(qaDepth!==preview.search_pages||preview.credit_cap!==capValue)));
 function readQaOptions(){
  const raw=(qaCapRef.current?.value??qaCap).trim();
  const cap=raw===''?null:Number(raw);
  const depth=Number(qaDepthRef.current?.value??qaDepth);
  if(cap!==null&&(!Number.isSafeInteger(cap)||cap<1||![1,2,3,5,10].includes(depth)))return null;
  return cap===null?{development_budget_mode:'FULL'}:{development_budget_mode:'CAPPED',development_credit_cap:cap,search_pages:depth};
 }
 function applyQaOptions(){
  const options=readQaOptions();
  if(!options)return;
  setQaCap(options.development_credit_cap==null?'':String(options.development_credit_cap));
  setQaDepth(options.search_pages??1);
  onCollectionOptions(options);
 }
 function confirmActivation(){
  if(candidateBudgetControl){
   if(!candidateCapConfirmed)return;
   onConfirm({development_budget_mode:'CAPPED',development_credit_cap:selectedCandidateCap,
    search_pages:preview.search_pages});
   return;
  }
  if(qaBlocked)return;
  if(administratorPlan){onConfirm({development_budget_mode:'CAPPED',development_credit_cap:preview.development_credit_cap,search_pages:preview.search_pages});return;}
 if(operatorBudgetPlan){if(!budgetAck)return;onConfirm({development_budget_mode:'CAPPED',development_credit_cap:preview.development_credit_cap,search_pages:preview.search_pages,budget_override_ack:true});return;}
  if(qaEnabled){
   const options=readQaOptions();
   if(!options||options.development_budget_mode!==preview.development_budget_mode||(options.development_credit_cap??null)!==(preview.development_credit_cap??null)||(options.development_credit_cap!=null&&(options.search_pages!==preview.search_pages||options.development_credit_cap!==preview.credit_cap)))return;
   onConfirm(options);
  }else onConfirm();
 }
 const stage=run?.stage||(run?.status==='QUEUED'||run?.status==='RUNNING'?'COLLECTING':'ASSESSING');
 const count=Number(run?.total||0),done=Number(run?.completed||0);
 // Collection percentage is unknown until results are saved.
 const collecting=(['QUEUED','RUNNING'].includes(run?.status)||run?.status==='FAILED'||stage==='COLLECTION_COMPLETE')&&stage!=='ASSESSING';
 const verifiedPercent=count>0?Math.max(0,Math.min(100,Math.round(done/count*100))):null;
 const statusUnavailable=Boolean(error&&run);
 const collectionTerminal=collecting&&['COMPLETED','PARTIAL','FAILED'].includes(run?.status);
 return <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/65 p-4" onMouseDown={e=>{if(e.target===e.currentTarget)onClose?.()}}>
  <section className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl" role="dialog" aria-modal="true" aria-label={candidateCollectionMode?'Candidate Listening collection confirmation and progress':'Activation and AI assessment progress'}>
   <header className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
    <div><h2 className="text-lg font-bold text-[#19324a]">{title||'Project activation'}</h2>
     <p className="mt-1 text-xs text-slate-500">{run?.run_id?'Run #'+run.run_id:candidateCollectionMode?'Review collection and maximum credits':'Confirm activation'}</p></div>
    <button type="button" className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm" onClick={onClose} aria-label="Close progress popup">✕ Close</button>
   </header>
   <div className="space-y-5 overflow-y-auto p-5">
    {!run&&<div className="space-y-3">
     <p className="text-sm text-slate-700">{candidateCollectionMode?'Collect public mentions using the candidate’s approved names and aliases?':'Collect and save the latest matching posts?'}</p>
     {candidateCollectionMode&&Array.isArray(preview?.keywords_used)&&preview.keywords_used.length>0&&<p className="text-xs text-slate-600">Search terms: <strong>{preview.keywords_used[0]}</strong>{preview.keywords_used.length>1?' + '+(preview.keywords_used.length-1)+' approved alternatives':''} · {preview.platforms?.length||0} platforms</p>}
     <p className="text-xs text-slate-500">This starts a one-time collection; scheduled monitoring is currently disabled.</p>
     {showDeveloperTools&&preview?.production_collection&&<p className="text-xs text-slate-600">Collection screens all available stored provider results. No fixed accepted-post ceiling. No paid request starts until you activate.</p>}
     {preview?.production_collection&&!qaEnabled&&!candidateBudgetControl&&preview.credit_cap!=null&&<p className="text-xs text-slate-600">Maximum estimated collection allowance: {Number(preview.credit_cap).toLocaleString()} credits. Actual charge may be lower.</p>}
     {candidateBudgetControl&&!run&&<div className="space-y-2 rounded-lg border border-[#eadada] bg-[#fbf7f7] p-3 text-sm" data-testid="candidate-listening-credit-review">
      <strong className="block">Collection spending limit</strong>
      <label className="block text-xs font-semibold text-slate-700">Maximum collection credits
       <input type="number" min="1" step="1" max={candidateCapCeiling||undefined}
        className="intel-input mt-1 w-full" aria-label="Candidate Listening credit limit"
        value={candidateCapInput} disabled={loading||previewLoading}
        onChange={e=>setCandidateCapInput(e.target.value)}/>
      </label>
      {candidateCapCeiling!==null&&<p className="text-xs text-slate-600">Administrator limit: {candidateCapCeiling} credits per collection. You may choose a lower cap.</p>}
      <p className="text-xs text-slate-600">A free provider preview validates this limit before any paid request. The collection may stop early; unused credits are not spent. No AI assessment is started.</p>
      {!candidateCapValid&&<p role="alert" className="text-xs text-amber-800">Enter a positive whole-number limit{candidateCapCeiling!==null?' no greater than '+candidateCapCeiling:''}.</p>}
      {candidateCapConfirmed?<p role="status" className="text-xs font-semibold text-emerald-800">Credit limit reviewed and confirmed: {selectedCandidateCap} credits.</p>:
       <button type="button" className="intel-ghost" disabled={!candidateCapValid||loading||previewLoading}
        data-testid="review-candidate-credit-limit" onClick={applyCandidateCap}>
        {previewLoading?'Reviewing…':'Review this credit limit (free)'}
       </button>}
     </div>}
     {showDeveloperTools&&preview?.provider_group_sizes&&<p className="text-xs text-slate-600">Provider plan: {preview.provider_keyword_count} retrieval terms · groups of {preview.provider_group_sizes.join(' + ')}{!qaEnabled&&` · ${preview.search_pages} pages per platform and term`}.</p>}
     {qaBlocked&&!candidateBudgetControl&&!canReviewHigherBudget&&<p role="alert" className="rounded border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">The current approved collection budget cannot run this search. A National Administrator must review the provider minimum or reduce monitoring coverage. No paid collection has started.</p>}
     {budgetMinimum&&preview?.paid_collection_blocked&&<div className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-2 text-xs text-amber-950" data-testid="provider-minimum-budget"><strong>Provider minimum budget: {budgetMinimum.toLocaleString()} credits</strong><p>The currently approved cap is {preview.development_credit_cap?.toLocaleString()??'not confirmed'} credits. This search needs at least {budgetMinimum.toLocaleString()} credits, even at the selected depth.{preview.provider_suggested_full_credits?(' The estimated full-run cap is '+preview.provider_suggested_full_credits.toLocaleString()+' credits.'):''}</p><p>A minimum budget may stop the run early. AI assessment costs are separate.</p>{canReviewHigherBudget&&<button type="button" className="intel-ghost" disabled={previewLoading||loading} onClick={reviewSuggestedMinimum}>Review {budgetMinimum.toLocaleString()}-credit plan (free)</button>}{!canReviewHigherBudget&&<p>Only a National Administrator can approve a cap above the configured default.</p>}</div>}
     {operatorBudgetPlan&&<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2 text-xs" data-testid="approved-higher-budget"><strong>Provider preview confirmed revised budget</strong><p>Maximum SocialCrawl spend: {preview.credit_cap.toLocaleString()} credits. The run may stop early; unused allowance is not charged. No collection has started.</p><label className="flex items-start gap-2"><input type="checkbox" checked={budgetAck} onChange={event=>setBudgetAck(event.target.checked)}/><span>I approve this revised budget for one collection. I understand that selecting Activate starts the paid run.</span></label></div>}
     {qaEnabled&&<div className="rounded-lg border border-amber-300 bg-amber-50 p-3 space-y-2 text-xs" data-testid="development-credit-options"><strong>Development QA only (optional)</strong>{preview.development_budget_mode==null&&preview.credit_cap!=null&&<p>Full-depth estimate (not selected): {Number(preview.credit_cap).toLocaleString()} credits.</p>}<p>Enter a cap for a bounded QA run, or leave blank and explicitly preview the full plan. A capped test may return fewer posts. Provider minimum budget checks still apply. AI assessment charges are separate.</p><label className="block">SocialCrawl credit cap<input ref={qaCapRef} aria-label="Development SocialCrawl credit cap" type="number" min="1" step="1" className="intel-input mt-1 w-full" placeholder="e.g. 100" value={qaCap} disabled={loading||previewLoading} onChange={e=>setQaCap(e.target.value)}/></label>{capValue!==null&&<label className="block">QA pages per platform and term<select ref={qaDepthRef} aria-label="Development search depth" className="intel-input mt-1 w-full" value={qaDepth} disabled={loading||previewLoading} onChange={e=>setQaDepth(Number(e.target.value))}>{[1,2,3,5,10].map(n=><option key={n} value={n}>{n}</option>)}</select></label>}<button type="button" className="intel-ghost" disabled={loading||previewLoading||!capValid} onClick={applyQaOptions}>{previewLoading?'Checking provider…':'Apply and preview (free)'}</button>{previewLoading?<p role="status">Validating the selected allowance with SocialCrawl. No paid request.</p>:error?<p role="alert" className="font-semibold text-red-800">Preview rejected: {error}</p>:qaDirty?<p role="status" className="font-semibold text-amber-900">Not confirmed — apply your budget before activating.</p>:<p role="status" className="font-semibold text-emerald-800">Preview confirmed: {Number(preview.credit_cap).toLocaleString()} credits · {preview.search_pages} page(s).</p>}</div>}
     {preview?.collection_budget&&<p className="text-xs text-slate-500">Monthly collection allowance remaining: {preview.collection_budget.monthly_remaining==null?'No configured quota':Number(preview.collection_budget.monthly_remaining).toLocaleString()} · Source storage available: {preview.collection_budget.storage_remaining==null?'No configured quota':Number(preview.collection_budget.storage_remaining).toLocaleString()}. Provider collection counts can exceed the local candidate limit.</p>}
     {booleanExpression&&<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm"><p className="text-xs text-slate-500">Boolean expression</p><p className="mt-1 break-words font-mono">{booleanExpression}</p></div>}
     {preview?.prior_collection_ack_required&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">Previous collection may be recoverable or its charge is uncertain. Review the project dashboard before requesting another paid collection.</p>}
     {!qaBlocked&&preview?.reuse_offer&&onReuse&&<div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs"><strong>Identical recent saved collection available</strong><p className="mt-1">{preview.reuse_offer.posts} matching posts. Reuse without a new SocialCrawl or AI charge. New collection remains a separate option if quota allows.</p><button type="button" className="intel-ghost mt-2" disabled={loading||previewLoading} onClick={onReuse}>Reuse saved collection</button></div>}
     {previewLoading&&<p role="status" className="text-xs text-slate-500">Checking project readiness…</p>}
     <div className="flex flex-wrap gap-2">
      <button type="button" className="rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold" disabled={loading} onClick={onClose}>Cancel</button>
      {onConfirm&&!candidateCollectionMode&&<button type="button" className="rounded-lg bg-[#a52a2f] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50" disabled={loading||previewLoading||!preview||preview?.paid_collection_blocked||qaBlocked||qaDirty||!capValid||(operatorBudgetPlan&&!budgetAck)||(qaEnabled&&Boolean(error))} onClick={confirmActivation}>Activate</button>}
      {onConfirm&&candidateCollectionMode&&<button type="button" className="rounded-lg bg-[#a52a2f] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50" disabled={loading||previewLoading||!preview||preview?.paid_collection_blocked||!candidateCapConfirmed} onClick={confirmActivation}>Confirm collection</button>}
     </div>
     {loading&&<p role="status" className="text-xs text-slate-500">Submitting activation request…</p>}
    </div>}
    {run&&<>
     {collecting&&<CollectionProgressPanel run={run} statusUnavailable={statusUnavailable}/>}
     {!collecting&&<>
     <div className="grid grid-cols-3 gap-2">
      {[
       ['1 · Collect',run.status==='FAILED'?'Failed':run.total?'Complete':'In progress'],
       ['2 · Save',run.total?'Complete':run.stage==='NO_NEW_POSTS'?'No posts':'Pending'],
       ['3 · AI assess',count?done+' / '+count:'Pending']
      ].map(([name,value])=><div key={name} className="rounded-lg border border-slate-200 bg-slate-50 p-3"><p className="text-[11px] font-semibold text-slate-500">{name}</p><p className="mt-1 text-sm font-bold text-[#19324a]">{value}</p></div>)}
     </div>
     <div role="status" aria-live="polite" className="space-y-2">
      <p className="flex items-center justify-between gap-3 text-sm font-semibold"><span>{labels[stage]||stage}</span></p>
      {!collecting&&verifiedPercent!==null&&!statusUnavailable?<div className="h-3 overflow-hidden rounded-full bg-slate-200" role="progressbar" aria-label="Full AI assessments completed" aria-valuemin={0} aria-valuemax={count} aria-valuenow={done}><div className="h-full rounded-full bg-emerald-500 transition-all duration-300" style={{width:verifiedPercent+'%'}}/></div>:
        <div className="h-3 w-full overflow-hidden rounded-full bg-slate-200" role="progressbar" aria-label={statusUnavailable?'Latest progress unavailable':collecting?'Collection progress unknown':'Assessment totals pending'} aria-valuetext={statusUnavailable?'Status unavailable':collecting?'Waiting for SocialCrawl':'Waiting for saved totals'}><div className="h-full w-1/3 animate-pulse rounded-full bg-emerald-500"/></div>}
       {collecting&&<p className="text-xs text-slate-500">SocialCrawl does not supply an exact collection percentage. This animation means waiting, not 15% completion. Counts update after provider results are saved.</p>}
       {statusUnavailable&&<p role="alert" className="text-xs text-amber-800">Current progress cannot be verified. Collection may still be running.</p>}
     </div>
     {run.collection_diagnostics&&<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs" data-testid="prism-collected-versus-matched">
       <strong>Collection outcome</strong>
       <p className="mt-1">{run.collection_diagnostics.unique_candidates??run.collection_diagnostics.newly_saved_source_rows??'Unknown'} {run.collection_diagnostics.counts_basis==='legacy_new_source_rows_only'?'newly saved source rows':run.collection_diagnostics.unique_candidates_exact===true?'unique provider candidates':'screened candidate occurrences'} → {run.collection_diagnostics.accepted_boolean_matches??run.posts_saved??0} accepted → {run.collection_diagnostics.new_evidence_links??'Unknown'} new project links</p>
       <p className="mt-1">SocialCrawl credits spent: {run.credits_used??0}</p>
      </div>}
      <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
      {[
       ['Saved posts',run.posts_saved||0],
       ['Full AI assessed',run.completed||0],
       ['Queued',run.queued||0],
       ['Processing',run.processing||0],
       ['Needs review',run.failed||0],
       ['Unable to queue',run.blocked||0],
       ...(run.stalled?[['Stalled worker',run.stalled]]:[])
      ].map(([key,value])=><div key={key} className="rounded-lg border border-slate-200 p-3"><strong className="block text-lg text-[#19324a]">{value}</strong>{key}</div>)}
     </div>
     <div className="rounded-lg border border-[#dce5ed] bg-[#f7fafb] px-4 py-3 text-xs text-[#29445d]" aria-label="Live assessment diagnostics">
       <p><strong>Actual throughput:</strong> {Number(run.completed_per_minute||0).toFixed(2)} completed posts/min (last 10 minutes)</p>
       <p className="mt-1"><strong>Last successful assessment:</strong> {since(run.last_activity_at)}</p>
       <p className="mt-1"><strong>Estimated completion:</strong> {run.eta_seconds!=null&&stage==='ASSESSING'?Math.ceil(run.eta_seconds/60)+' min':'Paused or insufficient live activity — no reliable estimate'}</p>
       <p className="mt-1"><strong>Worker status:</strong> {run.stalled?'Stalled — review required':run.processing?'Processing':run.queued&&stage==='NEEDS_ATTENTION'?'Paused — saved queue retained':run.queued?'Queued / awaiting worker':'Idle'}</p>
     </div>
     {showDeveloperTools&&run.budget&&<div className="text-xs text-slate-600 space-y-1"><p>Remaining controlled AI request allowance: {run.budget.available||0}. The actual charge depends on provider token usage.</p><p>Daily remaining: {run.budget.daily_remaining??'Unknown'} · Lifetime remaining: {run.budget.lifetime_remaining??'Unknown'} · {run.assessment_continuous_mode?'Requests per processing batch: ':'Requests per test run: '}{run.budget.per_run??'Unknown'}</p>{!!run.budget.blockers?.length&&<p role="alert" className="text-amber-900">AI execution blocked: {run.budget.blockers.map(x=>x.toLowerCase().replaceAll('_',' ')).join(' · ')}</p>}</div>}
     </>}
     {run.error&&<p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-800">{run.error}</p>}
     {run.status_reason&&!(collecting&&run.status_reason==='Collection saved. AI assessment is intentionally manual during development.')&&<p role="status" className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">{run.status_reason}</p>}
     {!collecting&&stage==='NEEDS_ATTENTION'&&<p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">Assessment is paused or requires review, not actively advancing. Failed and ambiguous paid requests are never retried automatically. Only never-sent queued work can resume, with your confirmation.</p>}
     <div className="flex flex-wrap gap-2">
      {(!collecting||statusUnavailable||collectionTerminal||showDeveloperTools)&&<button type="button" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold" disabled={loading} onClick={onRefresh}>Refresh status</button>}
      {collectionTerminal&&<button type="button" className="rounded-lg bg-[#a52a2f] px-4 py-2 text-sm font-semibold text-white" onClick={onClose}>Done</button>}
      {!collecting&&!!run.queued&&!run.processing&&run.resume_available!==false&&onResume&&<button type="button" className="rounded-lg bg-[#a52a2f] px-3 py-2 text-sm font-semibold text-white disabled:opacity-50" disabled={loading} onClick={onResume}>Resume queued assessments</button>}
     </div>
     {stage==='COMPLETED'&&<p className="text-xs text-emerald-800">All eligible sources in this run have been fully assessed. Review relevant findings in Intelligence Inbox; not all captured posts become Inbox cases.</p>}
    </>}
    {error&&(!qaEnabled||run)&&<p role="alert" className="text-sm text-red-700">{run?'Status request failed:':'Collection preview failed:'} {error}. {run?'Collection may still be running; use Refresh status to retry.':'No paid collection was started by the preview.'}</p>}
    {loading&&<p role="status" className="text-xs text-slate-600">Checking saved progress…</p>}
   </div>
  </section>
 </div>;
}