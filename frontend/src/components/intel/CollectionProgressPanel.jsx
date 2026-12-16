import {useEffect,useState} from 'react';
import {LoaderCircle,CheckCircle2,AlertTriangle} from 'lucide-react';

const names={
 QUEUED:'Queued for collection',
 SUBMITTING:'Submitting the approved collection',
 PROVIDER_RUNNING:'SocialCrawl retrieving matching posts',
 EXPORTING:'Importing retrieved posts',
 COMPLETE:'Collection saved',
 FAILED:'Collection interrupted',
};
const phaseNumber={QUEUED:0,SUBMITTING:0,PROVIDER_RUNNING:1,EXPORTING:2,COMPLETE:3,FAILED:0};

/** This panel only displays durable backend checkpoints. No fake percent or ETA. */
export default function CollectionProgressPanel({run,statusUnavailable=false}){
 const progress=run?.collection_progress||{};
 const provider=progress.provider_progress||{};
 const [clock,setClock]=useState(()=>Date.now());
 useEffect(()=>{
  if(!['QUEUED','RUNNING'].includes(run?.status))return;
  const timer=setInterval(()=>setClock(Date.now()),1000);
  return ()=>clearInterval(timer);
 },[run?.status]);
 const phase=run?.status==='FAILED'?'FAILED':names[progress.phase]?progress.phase:
  (run?.status==='COMPLETED'?'COMPLETE':run?.status==='QUEUED'?'QUEUED':'PROVIDER_RUNNING');
 const phaseIndex=phaseNumber[phase]??0;
 const exported=Number.isSafeInteger(progress.exported_rows)&&progress.exported_rows>=0?progress.exported_rows:null;
 const expected=Number.isSafeInteger(progress.expected_rows)&&progress.expected_rows>=0?progress.expected_rows:null;
 const pages=Number.isSafeInteger(progress.pages_committed)&&progress.pages_committed>=0?progress.pages_committed:0;
 const exportPercent=phase==='COMPLETE'&&progress.verified_percentage_scope==='COMPLETED'?100:
  phase==='EXPORTING'&&progress.verified_percentage_scope==='EXPORTED_PROVIDER_ROWS'&&
  Number.isFinite(progress.export_percent)&&progress.export_percent>=0&&progress.export_percent<100
   ?progress.export_percent:null;
 const searchesDone=Number.isSafeInteger(provider.searches_completed)&&provider.searches_completed>=0?provider.searches_completed:null;
 const searchesPlanned=Number.isSafeInteger(provider.searches_planned)&&provider.searches_planned>0?provider.searches_planned:null;
 const providerPercent=searchesDone!==null&&searchesPlanned!==null&&searchesDone<=searchesPlanned
  ?Math.round(searchesDone*100/searchesPlanned):null;
 const providerRows=Number.isSafeInteger(provider.rows_found)&&provider.rows_found>=0?provider.rows_found:null;
 const isProviderStage=phase==='PROVIDER_RUNNING';
 const percent=isProviderStage?providerPercent:exportPercent;
 const percentLabel=isProviderStage?'Provider searches completed':'Retrieved posts imported';
 const lastUpdate=typeof progress.updated_at==='string'&&Number.isFinite(Date.parse(progress.updated_at))
  ?Date.parse(progress.updated_at):null;
 const secondsSinceUpdate=lastUpdate===null?null:Math.max(0,Math.floor((clock-lastUpdate)/1000));
 const updatingAt=lastUpdate===null?null:new Date(lastUpdate).toLocaleTimeString();
 const saved=Number.isSafeInteger(run?.posts_saved)&&run.posts_saved>=0?run.posts_saved:null;
 return <section className="space-y-3" aria-label="Social Listening collection progress"
  data-testid="social-listening-collection-progress" data-progress-phase={phase}>
  <div className="flex items-center gap-2 text-sm font-semibold text-[#19324a]">
   {phase==='COMPLETE'?<CheckCircle2 size={17} className="text-emerald-700"/>:
    phase==='FAILED'?<AlertTriangle size={17} className="text-amber-700"/>:
    <LoaderCircle size={17} className="animate-spin text-[#a02b39]"/>}
   <span>{names[phase]}{run?.status==='PARTIAL'&&phase==='COMPLETE'?' — partial results saved':''}</span>
  </div>
  {isProviderStage&&<p className="text-xs text-slate-600" data-testid="collection-provider-stage">
   {provider.stage==='JUDGING'?'Provider verifying matches':
    provider.stage==='DELIVERING'?'Provider preparing results':'Provider searching public platforms'}
  </p>}
  {isProviderStage&&searchesPlanned!==null&&<p className="text-sm font-semibold tabular-nums text-[#19324a]"
    data-testid="collection-provider-operations">
    {searchesDone.toLocaleString()} / {searchesPlanned.toLocaleString()} provider searches completed
   </p>}
  {isProviderStage&&providerRows!==null&&<p className="text-xs text-slate-600" data-testid="collection-provider-rows">
    {providerRows.toLocaleString()} matching rows found by provider so far (not yet saved).
   </p>}
  <div className="grid grid-cols-3 gap-2" data-testid="collection-stage-steps">
   {[['1','Request'],['2','Retrieve'],['3','Save posts']].map(([number,label],index)=>
    <div key={number} className={'rounded-lg border p-2.5 text-xs '+
     (index<phaseIndex?'border-emerald-200 bg-emerald-50 text-emerald-800':
      index===phaseIndex?'border-[#a63843] bg-[#fdf4f4] text-[#86202a]':
       'border-slate-200 bg-slate-50 text-slate-500')}>
      <span className="block font-semibold">{number} · {label}</span>
      <span className="mt-1 block">{index<phaseIndex?'Done':index===phaseIndex?'In progress':'Pending'}</span>
    </div>)}
  </div>
  {percent!==null?
   <div role="progressbar" aria-label={percentLabel} aria-valuemin={0} aria-valuemax={100}
    aria-valuenow={percent} className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
    <div className="h-full rounded-full bg-emerald-600 transition-all duration-500"
      style={{width:percent+'%'}}/>
   </div>:
   <div role="progressbar" aria-label="Collection stage in progress"
    aria-valuetext={phase==='PROVIDER_RUNNING'?'Provider search counts not yet reported':
      phase==='EXPORTING'?'Importing posts; provider total unavailable':
      names[phase]+'; no reliable percentage'}
    className="flex h-2.5 w-full items-center justify-center rounded-full bg-slate-100">
    <span className="flex items-center gap-2" aria-hidden="true">
     <span className="h-1 w-1 animate-pulse rounded-full bg-[#a63843]"/>
     <span className="h-1 w-1 animate-pulse rounded-full bg-[#a63843]"/>
     <span className="h-1 w-1 animate-pulse rounded-full bg-[#a63843]"/>
    </span>
   </div>}
  <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-3">
   <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
    <span className="block text-slate-500">Provider rows processed</span>
    <strong data-testid="collection-exported-rows" className="mt-0.5 block text-base tabular-nums text-[#19324a]">
     {exported===null?'Pending':exported.toLocaleString()}{expected!==null&&expected>0?' / '+expected.toLocaleString():''}
    </strong>
   </div>
   <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
    <span className="block text-slate-500">Posts accepted and saved</span>
    <strong data-testid="collection-posts-saved" className="mt-0.5 block text-base tabular-nums text-[#19324a]">
     {saved===null?'Pending':saved.toLocaleString()}
    </strong>
   </div>
   <div className="rounded-lg border border-slate-200 bg-white px-3 py-2">
    <span className="block text-slate-500">Export pages completed</span>
    <strong data-testid="collection-committed-pages" className="mt-0.5 block text-base tabular-nums text-[#19324a]">
     {pages.toLocaleString()}
    </strong>
   </div>
  </div>
  <p className="text-xs leading-relaxed text-slate-600" data-testid="collection-progress-context">
   {phase==='PROVIDER_RUNNING'||phase==='QUEUED'||phase==='SUBMITTING'
    ?(isProviderStage&&providerPercent!==null
       ?'The percentage represents only completed provider searches, not finished collection or saved posts.'
       :'Provider searches update only when SocialCrawl reports a verified checkpoint. No overall completion percentage is estimated.')
    :phase==='EXPORTING'
     ?(percent!==null?'The percentage describes export delivery only, not total search completion.':
       'Saved page and row counts update as export pages are committed; total delivery size is not yet verified.')
     :phase==='COMPLETE'?'All provider export pages have been committed; accepted posts may be fewer than processed provider rows.'
      :'Check the run status before collecting again.'}
   {updatingAt?' Last verified update: '+updatingAt+'.':''}
   {secondsSinceUpdate!==null&&['QUEUED','SUBMITTING','PROVIDER_RUNNING'].includes(phase)
     ?' ('+secondsSinceUpdate+'s ago).':''}
   {Number.isFinite(run?.credits_used)?' Credits recorded: '+run.credits_used+'.':''}
  </p>
  {statusUnavailable&&<p role="alert" className="text-xs text-amber-900">
   The latest status poll failed. These are the last confirmed checkpoint values; collection might still be running.
  </p>}
 </section>;
}
