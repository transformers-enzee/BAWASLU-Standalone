import {useEffect,useRef,useState} from 'react';
import {ExternalLink,RefreshCw,Sparkles} from 'lucide-react';
import {base44} from '@/api/base44Client';
import {compactInsightText} from '@/lib/compactInsightText.mjs';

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
 const findings=Array.isArray(brief?.findings)?brief.findings.slice(0,3):[];
 return <section className="rounded-xl border border-[#d8e0e8] bg-[#fbfcfd] p-4 space-y-3"
  aria-label="AI Monitoring Insights" data-testid="monitoring-ai-insights" data-brief-status={result?.status||'unknown'}>
  <div className="flex flex-wrap items-center justify-between gap-3">
   <div className="flex items-center gap-2.5">
    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-[#f5e9ea] text-[#861e2a]"><Sparkles size={18} aria-hidden="true"/></span>
    <div><h3 className="font-bold text-[#1d2e45]">AI Monitoring Insights</h3>
     <p className="text-xs text-slate-500">Key signals from raw collected posts · on demand</p></div>
   </div>
   <div className="flex flex-wrap items-center gap-2">
    {canGenerate&&<button type="button" disabled={checking||generating||empty}
     onClick={()=>generate(Boolean(brief))}
     className="inline-flex items-center gap-2 rounded-lg bg-[#8c1f2b] px-3.5 py-2 text-sm font-semibold text-white hover:bg-[#721823] disabled:cursor-not-allowed disabled:opacity-50">
     {generating?<RefreshCw size={15} className="animate-spin" aria-hidden="true"/>:<Sparkles size={15} aria-hidden="true"/>}
     {generating?'Generating…':brief?'Regenerate':'Generate AI Insights'}
    </button>}
    {brief&&<button type="button" className="rounded-lg border border-[#d9e0e7] bg-white px-3 py-2 text-sm font-medium text-[#324358] hover:bg-slate-50"
     onClick={()=>setExpanded(value=>!value)} aria-expanded={expanded}>
     {expanded?'Hide insights':'View insights'}
    </button>}
   </div>
  </div>
  {checking&&<p role="status" className="text-xs text-slate-500">Checking saved insights…</p>}
  {result?.status==='stale'&&<p role="status" className="rounded-lg bg-amber-50 p-2.5 text-xs text-amber-900">
    Saved insights are outdated. Regenerate manually to use current collected data.
   </p>}
  {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-sm text-red-800">{error}</p>}
  {empty&&<p className="text-xs text-slate-500">No raw posts match these filters.</p>}
  {!canGenerate&&<p className="text-xs text-slate-500">An authorized project analyst can generate insights.</p>}
  {brief&&expanded&&<article className="space-y-3 rounded-lg border border-[#e3e7ec] bg-white p-3.5" data-testid="monitoring-insight-brief">
   <div className="flex flex-wrap items-center justify-between gap-2">
    <h4 className="text-sm font-semibold text-[#253146]">Monitoring highlights</h4>
    <span className="text-[11px] text-slate-500">Saved {displayDate(result.generated_at)}</span>
   </div>
   <p className="text-sm font-medium leading-relaxed text-slate-800" data-testid="monitoring-insight-takeaway">
    {compactInsightText(brief.executive_insight,32,220)}
   </p>
   {!!findings.length&&<ul className="space-y-2" data-testid="monitoring-insight-findings">
    {findings.map((finding,index)=><li key={index} className="text-sm leading-relaxed text-slate-700">
     <span className="font-semibold text-slate-800">{compactInsightText(finding.title,7,65)}:</span>{' '}
     {compactInsightText(finding.explanation,28,195)}
     {!!finding.sources?.length&&<span className="ml-2 inline-flex flex-wrap gap-2 align-baseline">
      {finding.sources.slice(0,2).map(source=>{
       const href=safeHttpUrl(source.url);
       return href?<a key={source.id} href={href} target="_blank" rel="noopener noreferrer"
        className="inline-flex items-center gap-1 text-xs text-[#8c1f2b] underline hover:text-[#68151f]">
        Source #{source.id}<ExternalLink size={11} aria-hidden="true"/></a>
        :<button key={source.id} type="button" onClick={onOpenPosts}
         className="text-xs text-[#8c1f2b] underline">Saved post #{source.id}</button>;
      })}
     </span>}
    </li>)}
   </ul>}
   <p className="border-t border-slate-100 pt-2 text-[11px] leading-relaxed text-slate-500">
    Based on a limited sample of raw collected posts and provider metrics. Patterns are not verified findings or a measure of public opinion.
   </p>
  </article>}
  {!brief&&!checking&&!error&&!empty&&<p className="text-xs text-slate-500">
   Generate a concise interpretation of the selected monitoring scope. A paid AI request occurs only after confirmation.
  </p>}
 </section>;
}
