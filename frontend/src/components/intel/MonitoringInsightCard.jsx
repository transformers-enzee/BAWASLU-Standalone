import {useEffect,useRef,useState} from 'react';
import {ExternalLink,RefreshCw,Sparkles} from 'lucide-react';
import {base44} from '@/api/base44Client';

// FastAPI validation errors may be arrays of objects; never render them as React children.
const errorMessage=e=>{
 const raw=e?.response?.data?.detail??e?.response?.data?.error??e?.message;
 if(typeof raw==='string'&&raw.trim())return raw;
 if(Array.isArray(raw)){
  const message=raw.map(value=>typeof value==='string'?value:value?.msg)
   .filter(value=>typeof value==='string'&&value.trim()).slice(0,2).join('; ');
  if(message)return message;
 }
 return 'Unable to load AI insights';
};
const safeHttpUrl=value=>{
 try{
  const url=new URL(value);
  return ['https:','http:'].includes(url.protocol)?url.href:null;
 }catch{return null}
};
const displayDate=value=>{
 if(!value)return '';
 const date=new Date(value);
 return Number.isNaN(date.getTime())?value:date.toLocaleString();
};

/** Manual analysis of the confirmed, filtered dashboard. No AI calls in effects. */
export default function MonitoringInsightCard({campaignId,scope,dashboard,canGenerate,onOpenPosts}){
 const [result,setResult]=useState(null);
 const [checking,setChecking]=useState(true);
 const [generating,setGenerating]=useState(false);
 const [error,setError]=useState('');
 const [expanded,setExpanded]=useState(false);
 const version=useRef(0);
 const requestScope=JSON.stringify([String(campaignId),scope,dashboard?.statistics,
  dashboard?.daily_trend,dashboard?.sentiment,dashboard?.topics_and_themes]);

 useEffect(()=>{
  const current=++version.current;
  setResult(null);setChecking(true);setError('');setExpanded(false);setGenerating(false);
  // This read-only status lookup never makes an AI provider call.
  base44.functions.invoke('socialListening',{action:'campaignInsightStatus',id:String(campaignId),data:scope})
   .then(response=>{
    if(current!==version.current)return;
    const data=response.data||{};
    if(String(data.scope?.date_from||'')!==String(scope?.date_from||'')){
     throw new Error('Saved briefing scope does not match the active dashboard');
    }
    setResult(data);
    if(data.status==='ready')setExpanded(true);
   })
   .catch(e=>{if(current===version.current)setError(errorMessage(e))})
   .finally(()=>{if(current===version.current)setChecking(false)});
  return ()=>{version.current++};
 },[requestScope]);

 async function generate(force=false){
  if(!canGenerate||generating||checking||Number(dashboard?.statistics?.messages||0)===0)return;
  if(!window.confirm(force
    ?'Regenerate this briefing with a new paid AI request? The saved briefing will be replaced.'
    :'Generate a new briefing using a paid AI request? No new posts will be collected.'))return;
  const current=version.current;
  setGenerating(true);setError('');
  try{
   const response=await base44.functions.invoke('socialListening',{
    action:'campaignInsightGenerate',id:String(campaignId),data:{...scope,confirm_ai_cost:true,force}
   });
   if(current!==version.current)return;
   if(response.data?.status!=='ready')throw new Error('The generated briefing was not ready');
   setResult(response.data);setExpanded(true);
  }catch(e){
   if(current===version.current)setError(errorMessage(e));
  }finally{
   if(current===version.current)setGenerating(false);
  }
 }

 const brief=result?.status==='ready'?result.brief:null;
 const empty=Number(dashboard?.statistics?.messages||0)===0;
 return <section className="rounded-xl border border-[#d8e0e8] bg-[#fbfcfd] p-4 md:p-5 space-y-3"
  aria-label="AI Monitoring Insights" data-testid="monitoring-ai-insights" data-brief-status={result?.status||'unknown'}>
  <div className="flex flex-wrap items-center justify-between gap-3">
   <div className="flex items-center gap-2.5">
    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-[#f5e9ea] text-[#861e2a]"><Sparkles size={20} aria-hidden="true"/></span>
    <div><h3 className="font-bold text-[#1d2e45]">AI Monitoring Insights</h3>
     <p className="text-xs text-slate-500">Evidence-grounded analytical briefing · generated only when requested</p></div>
   </div>
   {brief&&<span className="rounded-full bg-[#e8f5ed] px-2.5 py-1 text-[11px] font-semibold text-[#14613f]">Saved briefing</span>}
  </div>
  <p className="text-sm text-slate-600">Explain meaningful shifts, discussion themes and platform patterns—not another list of dashboard totals.</p>
  {checking?<p role="status" className="text-xs text-slate-500">Checking for a saved briefing in this filter scope…</p>:null}
  {result?.status==='stale'&&<p role="status" className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
    Saved insights were generated from older evidence. They will not be shown as current; generate a new briefing manually.
   </p>}
  {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
  <div className="flex flex-wrap items-center gap-2">
   {canGenerate&&<button type="button" disabled={checking||generating||empty}
    onClick={()=>generate(Boolean(brief))}
    className="inline-flex items-center gap-2 rounded-lg bg-[#8c1f2b] px-4 py-2 text-sm font-semibold text-white hover:bg-[#721823] disabled:cursor-not-allowed disabled:opacity-50">
    {generating?<RefreshCw size={16} className="animate-spin" aria-hidden="true"/>:<Sparkles size={16} aria-hidden="true"/>}
    {generating?'Generating insights…':brief?'Regenerate Insights':'Generate AI Insights'}
   </button>}
   {brief&&<button type="button" className="rounded-lg border border-[#d9e0e7] bg-white px-3 py-2 text-sm font-semibold text-[#324358] hover:bg-slate-50"
    onClick={()=>setExpanded(value=>!value)} aria-expanded={expanded}>
    {expanded?'Collapse briefing':'Read saved briefing'}
   </button>}
   {empty&&<span className="text-xs text-slate-500">No saved posts match these filters.</span>}
   {!canGenerate&&<span className="text-xs text-slate-500">An authorized project analyst can generate this briefing.</span>}
  </div>
  <p className="text-[11px] text-slate-500">Generation uses a paid AI request only after confirmation. Filter changes and dashboard loading never call AI.</p>
  {brief&&expanded&&<article className="space-y-4 rounded-xl border border-[#e3e7ec] bg-white p-4" data-testid="monitoring-insight-brief">
   <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
    <h4 className="font-semibold text-[#253146]">Monitoring Intelligence Brief</h4>
    <span className="text-xs text-slate-500">Generated {displayDate(result.generated_at)}</span>
   </div>
   <div className="space-y-1.5">
    <h5 className="text-xs font-bold uppercase tracking-wider text-[#7d2530]">Executive insight</h5>
    <p className="text-sm leading-relaxed text-slate-800">{brief.executive_insight}</p>
   </div>
   {brief.what_changed&&<div className="rounded-lg bg-[#f4f6f8] px-4 py-3">
    <h5 className="text-xs font-bold uppercase tracking-wider text-[#7d2530]">What changed within the selected period?</h5>
    <p className="mt-1.5 text-sm leading-relaxed text-slate-800">{brief.what_changed}</p>
   </div>}
   {!!brief.findings?.length&&<div className="space-y-3">
    <h5 className="text-xs font-bold uppercase tracking-wider text-[#7d2530]">Key findings</h5>
    {brief.findings.map((finding,index)=><div key={index} className="border-l-[3px] border-[#9d3c47] pl-3 space-y-1.5">
      <div className="flex flex-wrap items-center gap-2"><h6 className="text-sm font-semibold text-slate-800">{finding.title}</h6>
       <span className="text-[10px] uppercase text-slate-500">{finding.confidence} evidence support</span></div>
      <p className="text-sm leading-relaxed text-slate-700">{finding.explanation}</p>
      {!!finding.sources?.length&&<div className="flex flex-wrap gap-x-3 gap-y-1">
       {finding.sources.map(source=>{
        const href=safeHttpUrl(source.url);
        return href?<a key={source.id} href={href} target="_blank" rel="noopener noreferrer"
         className="inline-flex items-center gap-1 text-xs font-medium text-[#8c1f2b] underline hover:text-[#68151f]">
         Source #{source.id}<ExternalLink size={12} aria-hidden="true"/></a>
         :<button key={source.id} type="button" onClick={onOpenPosts}
          className="text-xs font-medium text-[#8c1f2b] underline">Saved post #{source.id}</button>;
       })}
      </div>}
    </div>)}
   </div>}
   {!!brief.suggested_examinations?.length&&<div>
    <h5 className="text-xs font-bold uppercase tracking-wider text-[#7d2530]">Areas for manual examination</h5>
    <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-slate-700">
     {brief.suggested_examinations.map((item,index)=><li key={index}>{item}</li>)}
    </ul>
   </div>}
   {!!brief.limitations?.length&&<div className="rounded-lg border border-amber-100 bg-amber-50/80 p-3">
    <h5 className="text-xs font-semibold text-amber-900">Evidence limits</h5>
    <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-amber-900">
     {brief.limitations.map((item,index)=><li key={index}>{item}</li>)}
    </ul>
   </div>}
   <p className="border-t border-slate-100 pt-3 text-xs leading-relaxed text-slate-500">
    {brief.source_coverage_note} Sample excerpts: {brief.sample_size} of {brief.total_posts} filtered posts.
    This descriptive briefing is not a violation assessment or a substitute for officer verification.
   </p>
  </article>}
 </section>;
}
