import {LoaderCircle,CheckCircle2,AlertTriangle} from 'lucide-react';

/** Shared officer-facing presentation. All counts and phases come from callers' verified checkpoints. */
export default function CollectionProgressView({title,steps=['Request','Collect','Save posts'],step=0,terminal=false,attention=false,percent=null,percentLabel='Collection progress',unknownLabel='Waiting for confirmed progress',progressDetail,summary,metrics=[],children}){
 return <div className="space-y-3" data-testid="collection-progress-view">
  <div role="status" className="flex items-center gap-2 text-sm font-semibold text-[#19324a]">
   {attention?<AlertTriangle size={17} className="text-amber-700"/>:terminal?<CheckCircle2 size={17} className="text-emerald-700"/>:<LoaderCircle size={17} className="animate-spin text-[#a02b39]"/>}
   <span>{title}</span>
  </div>
  <div className="grid grid-cols-3 gap-2" data-testid="collection-stage-steps">
   {steps.map((label,index)=><div key={label} className={'rounded-lg border p-2.5 text-xs '+
    (index<step?'border-emerald-200 bg-emerald-50 text-emerald-800':index===step?
     'border-[#a63843] bg-[#fdf4f4] text-[#86202a]':'border-slate-200 bg-slate-50 text-slate-500')}>
    <span className="block font-semibold">{label}</span>
    <span className="mt-1 block">{index<step?'Done':index===step?(attention?'Needs review':'In progress'):'Pending'}</span>
   </div>)}
  </div>
  {percent!==null?<div className="space-y-1">
   <div className="flex items-center justify-between gap-2 text-xs text-slate-600">
    <span>{progressDetail||percentLabel}</span><strong className="tabular-nums text-[#19324a]">{percent}%</strong>
   </div>
   <div role="progressbar" aria-label={percentLabel} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent} className="h-2.5 w-full overflow-hidden rounded-full bg-slate-200">
    <div className="h-full rounded-full bg-emerald-600 transition-all duration-500" style={{width:percent+'%'}}/>
   </div>
  </div>:terminal?<p role="status" data-testid="collection-terminal-no-meter" className="text-xs text-slate-600">No verified completion percentage is available.</p>:
   <div role="progressbar" aria-label="Collection stage in progress" aria-valuetext={unknownLabel} className="flex h-2.5 w-full items-center justify-center rounded-full bg-slate-100">
    <span className="flex items-center gap-2" aria-hidden="true">
     {[0,1,2].map(n=><span key={n} className="h-1 w-1 animate-pulse rounded-full bg-[#a63843]"/>)}
    </span>
   </div>}
  {summary}
  {terminal&&metrics.length>0&&<div className="grid grid-cols-2 gap-2 text-xs" data-testid="collection-final-metrics">
   {metrics.map(({label,value,testId})=><div key={label} className="rounded-lg border border-slate-200 bg-white px-3 py-2">
    <span className="block text-slate-500">{label}</span>
    <strong data-testid={testId} className="mt-0.5 block text-base tabular-nums text-[#19324a]">{value}</strong>
   </div>)}
  </div>}
  {children}
 </div>;
}
