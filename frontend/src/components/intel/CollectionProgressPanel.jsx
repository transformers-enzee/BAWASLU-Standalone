import {useEffect,useState} from 'react';
import CollectionProgressView from './CollectionProgressView';

const names={
 QUEUED:'Preparing collection',SUBMITTING:'Submitting collection',
 PROVIDER_RUNNING:'Searching social media platforms…',EXPORTING:'Saving matching posts…',
 COMPLETE:'Collection completed',INCOMPLETE:'Collection incomplete — review required',
 FAILED:'Collection interrupted',
};
const phaseNumber={QUEUED:0,SUBMITTING:0,PROVIDER_RUNNING:1,EXPORTING:2,COMPLETE:3,INCOMPLETE:2,FAILED:0};
const nonnegative=value=>Number.isSafeInteger(value)&&value>=0?value:null;
const format=value=>value===null?'Unavailable':value.toLocaleString();

/** Durable backend checkpoints only. No estimates of provider or export work. */
export default function CollectionProgressPanel({run,statusUnavailable=false}){
 const progress=run?.collection_progress||{};
 const provider=progress.provider_progress||{};
 const sourceMode=progress.source_mode||'NEW_COLLECTION';
 const reused=sourceMode==='LOCAL_REUSE'||sourceMode==='PROVIDER_CACHED';
 const partial=run?.status==='PARTIAL';
 const deliveryComplete=progress.delivered_export_complete===true;
 const [clock,setClock]=useState(()=>Date.now());
 useEffect(()=>{
  if(!['QUEUED','RUNNING'].includes(run?.status))return;
  setClock(Date.now());
  const timer=setInterval(()=>setClock(Date.now()),1000);
  return ()=>clearInterval(timer);
 },[run?.status]);
 const phase=run?.status==='FAILED'?'FAILED':names[progress.phase]?progress.phase:
  (run?.status==='COMPLETED'?'COMPLETE':run?.status==='PARTIAL'?'INCOMPLETE':
   run?.status==='QUEUED'?'QUEUED':'PROVIDER_RUNNING');
 const terminal=['COMPLETE','INCOMPLETE','FAILED'].includes(phase);
 const attention=phase==='INCOMPLETE'||phase==='FAILED';
 const exported=nonnegative(progress.exported_rows);
 const expected=nonnegative(progress.expected_rows);
 const exportPercent=phase==='COMPLETE'&&progress.verified_percentage_scope==='COMPLETED'?100:
  phase==='EXPORTING'&&progress.verified_percentage_scope==='EXPORTED_PROVIDER_ROWS'&&
  Number.isFinite(progress.export_percent)&&progress.export_percent>=0&&progress.export_percent<100
   ?progress.export_percent:null;
 const searchesDone=nonnegative(provider.searches_completed);
 const searchesPlanned=nonnegative(provider.searches_planned);
 const providerPercent=searchesDone!==null&&searchesPlanned>0&&searchesDone<=searchesPlanned
  ?Math.round(searchesDone*100/searchesPlanned):null;
 const providerRows=nonnegative(provider.rows_found);
 const isProviderStage=phase==='PROVIDER_RUNNING';
 const percent=isProviderStage?(reused?null:providerPercent):exportPercent;
 const percentLabel=isProviderStage&&!reused?'Provider searches completed':'Retrieved results processed';
 const stageTitle=phase==='COMPLETE'&&reused?'Previously collected results saved':
  phase==='COMPLETE'&&partial?'Available results saved':
  isProviderStage&&reused?'Processing previously collected results…':names[phase];
 const lastUpdate=typeof progress.updated_at==='string'&&Number.isFinite(Date.parse(progress.updated_at))
  ?Date.parse(progress.updated_at):null;
 const secondsSinceUpdate=lastUpdate===null?null:Math.max(0,Math.floor((clock-lastUpdate)/1000));
 const saved=nonnegative(run?.posts_saved);
 return <section className="space-y-3" aria-label="Social Listening collection progress"
  data-testid="social-listening-collection-progress" data-progress-phase={phase}>
  <CollectionProgressView title={stageTitle} step={phaseNumber[phase]} terminal={terminal}
   attention={attention} percent={percent} percentLabel={percentLabel}
   unknownLabel={isProviderStage?'Waiting for search checkpoints':phase==='EXPORTING'?'Waiting for verified import total':'Preparing collection'}
   steps={reused?['Locate saved data','Process cached data','Save posts']:undefined}
   progressDetail={isProviderStage&&!reused&&providerPercent!==null&&<span className="font-semibold tabular-nums" data-testid="collection-provider-operations">
    {format(searchesDone)} / {format(searchesPlanned)} provider searches completed
   </span>}
   summary={isProviderStage&&providerRows!==null&&<div className="rounded-lg bg-slate-50 px-3 py-2" data-testid="collection-provider-rows">
    <strong className="block text-xl tabular-nums text-[#19324a]">{format(providerRows)}</strong>
    <span className="text-xs text-slate-600">{reused?'Results in previous collection':'Matching results found so far (not yet saved)'}</span>
   </div>}
   metrics={[
    {label:'Results processed',value:format(exported)+(exported!==null&&expected>0?' / '+format(expected):''),testId:'collection-exported-rows'},
    {label:'Posts saved',value:format(saved),testId:'collection-posts-saved'},
   ]}>
   {reused&&<p data-testid="collection-reuse-status" className="text-xs text-slate-600">
    {sourceMode==='LOCAL_REUSE'?'Previously saved evidence reused':'Previously collected provider results reused'}.
    {run?.credits_used===0?' No additional SocialCrawl credits.':''}
   </p>}
   {partial&&<p role="status" data-testid="collection-partial-status" className={'text-xs '+(deliveryComplete?'text-slate-600':'text-amber-800')}>
    {deliveryComplete?(progress.partial_reason==='CREDIT_LIMIT'?'Available results saved within the configured collection limit. More results may remain.':'Available results saved from a partial search. More results may remain.'):
     'Collection is incomplete. Review or recover the existing run before collecting again.'}
   </p>}
   {!terminal&&secondsSinceUpdate!==null&&<p data-testid="collection-progress-context" className="text-xs text-slate-500">Last updated {secondsSinceUpdate}s ago</p>}
   {terminal&&!attention&&!partial&&<p data-testid="collection-progress-context" className="text-xs text-slate-500">Available results saved successfully.</p>}
   {statusUnavailable&&<p role="alert" className="text-xs text-amber-900">The latest status is unavailable. Showing the last confirmed progress.</p>}
  </CollectionProgressView>
 </section>;
}
