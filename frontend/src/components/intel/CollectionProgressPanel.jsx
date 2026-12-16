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
 const phase=run?.status==='FAILED'?'FAILED':names[progress.phase]?progress.phase:
  (run?.status==='COMPLETED'?'COMPLETE':run?.status==='QUEUED'?'QUEUED':'PROVIDER_RUNNING');
 const phaseIndex=phaseNumber[phase]??0;
 const exported=Number.isSafeInteger(progress.exported_rows)&&progress.exported_rows>=0?progress.exported_rows:null;
 const expected=Number.isSafeInteger(progress.expected_rows)&&progress.expected_rows>=0?progress.expected_rows:null;
 const pages=Number.isSafeInteger(progress.pages_committed)&&progress.pages_committed>=0?progress.pages_committed:0;
 const percent=phase==='COMPLETE'&&progress.verified_percentage_scope==='COMPLETED'?100:
  phase==='EXPORTING'&&progress.verified_percentage_scope==='EXPORTED_PROVIDER_ROWS'&&
  Number.isFinite(progress.export_percent)&&progress.export_percent>=0&&progress.export_percent<100
   ?progress.export_percent:null;
 const updatingAt=typeof progress.updated_at==='string'&&Number.isFinite(Date.parse(progress.updated_at))
  ?new Date(progress.updated_at).toLocaleTimeString():null;
 const saved=Number.isSafeInteger(run?.posts_saved)&&run.posts_saved>=0?run.posts_saved:null;
 return <section className="space-y-3" aria-label="Social Listening collection progress"
  data-testid="social-listening-collection-progress" data-progress-phase={phase}>
  <div className="flex items-center gap-2 text-sm font-semibold text-[#19324a]">
   {phase==='COMPLETE'?<CheckCircle2 size={17} className="text-emerald-700"/>:
    phase==='FAILED'?<AlertTriangle size={17} className="text-amber-700"/>:
    <LoaderCircle size={17} className="animate-spin text-[#a02b39]"/>}
   <span>{names[phase]}</span>
  </div>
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
   <div role="progressbar" aria-label="Retrieved posts imported" aria-valuemin={0} aria-valuemax={100}
    aria-valuenow={percent} className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
    <div className="h-full rounded-full bg-emerald-600 transition-all duration-500"
      style={{width:percent+'%'}}/>
   </div>:
   <div role="progressbar" aria-label="Collection stage in progress"
    aria-valuetext={phase==='PROVIDER_RUNNING'?'Retrieving posts; total unknown':
      phase==='EXPORTING'?'Importing posts; provider total unavailable':
      names[phase]+'; no reliable percentage'}
    className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
    <div className="bawaslu-indeterminate-progress h-full w-1/3 rounded-full bg-[#a63843]"/>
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
    ?'SocialCrawl has not reported a final result count. The retrieval percentage is unavailable until the provider settles.'
    :phase==='EXPORTING'
     ?(percent!==null?'The percentage describes export delivery only, not total search completion.':
       'Saved page and row counts update as export pages are committed; total delivery size is not yet verified.')
     :phase==='COMPLETE'?'All provider export pages have been committed; accepted posts may be fewer than processed provider rows.'
      :'Check the run status before collecting again.'}
   {updatingAt?' Last confirmed update: '+updatingAt+'.':''}
   {Number.isFinite(run?.credits_used)?' Credits recorded: '+run.credits_used+'.':''}
  </p>
  {statusUnavailable&&<p role="alert" className="text-xs text-amber-900">
   The latest status poll failed. These are the last confirmed checkpoint values; collection might still be running.
  </p>}
 </section>;
}
