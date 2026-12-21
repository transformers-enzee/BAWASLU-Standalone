import {monitoringCampaignSummary} from '@/lib/monitoringCampaignSummary';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useOutletContext, useSearchParams } from 'react-router-dom';
import * as DropdownMenu from '@radix-ui/react-dropdown-menu';
import * as Dialog from '@radix-ui/react-dialog';
import MonitoringTabs from './MonitoringTabs';
import BannerArtwork, {useBannerAssets} from './BannerArtwork';
import './officer-v18.css';
import MonitoringGuide from './MonitoringGuide';
import BooleanQueryGuide from './BooleanQueryGuide';
import {topicSuggestion} from '@/lib/projectSearchGuide.mjs';
import {Trash2,  ExternalLink, ImageOff, Smile, Meh, Frown, CircleHelp } from 'lucide-react';
import ConversationPlatformTrend from './ConversationPlatformTrend';
import { base44 } from '@/api/base44Client';
import KeywordTags from '@/components/intel/KeywordTags';
import {compileBooleanProjectSearch} from '@/lib/booleanPostSearch.mjs';
import ProvinceHeatmap from '@/components/intel/ProvinceHeatmap';
import AssessmentPilotPreview from '@/components/intel/AssessmentPilotPreview';
import CapturedPostList from '@/components/intel/CapturedPostList';
import AssessmentProgressDialog from '@/components/intel/AssessmentProgressDialog';
import PostDetailsDrawer from '@/components/intel/PostDetailsDrawer';
import SingleAssessmentFeedback from '@/components/intel/SingleAssessmentFeedback';
import ManualBatchAssessment from '@/components/intel/ManualBatchAssessment';
import CollectionProgressPanel from '@/components/intel/CollectionProgressPanel';
import AssessmentOperationsPanel from '@/components/intel/AssessmentOperationsPanel';
import ProjectAssessmentReadiness from '@/components/intel/ProjectAssessmentReadiness';
import ProjectClassificationSummary from '@/components/intel/ProjectClassificationSummary';
import ProjectDashboardFilters,{emptyDashboardFilters} from '@/components/intel/ProjectDashboardFilters';
import ProjectMonitoringSummary from '@/components/intel/ProjectMonitoringSummary';
import MonitoringInsightCard from '@/components/intel/MonitoringInsightCard';
import {useDev1Tools,Dev1ToolsToggle} from '@/components/intel/Dev1Tools';
import DemoSocialListeningStats from '@/demo/DemoSocialListeningStats.jsx';

const campaignPlatforms=['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news'];
const initial={name:'',description:'',search_mode:'KEYWORDS',boolean_query:'',primary_keywords:[],secondary_keywords:[],excluded_keywords:[],platforms:[...campaignPlatforms],language:'',date_from:'',date_to:'',interval_minutes:120};
const split=v=>String(v||'').split(',').map(s=>s.trim()).filter(Boolean);
const presentDate=v=>v?new Date(v).toLocaleString('en-GB'):'Not scheduled';
const projectCreationDate=value=>{
 if(!value)return 'Unavailable';
 const when=new Date(value);
 return Number.isNaN(when.getTime())?'Unavailable':new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(when);
};
const displayStatus=s=>({PAUSED:'Paused',DRAFT:'Draft',ACTIVE:'Active',INACTIVE:'Inactive',RUNNING:'Active'}[String(s||'').toUpperCase()]||String(s||'Unknown'));
const projectSearchSummary=c=>c?.search_mode==='BOOLEAN'?String(c.boolean_query||''):(c?.primary_keywords||[]).join(', ');
const platformLabel=value=>({youtube:'YouTube',instagram:'Instagram',tiktok:'TikTok',facebook:'Facebook',threads:'Threads',x:'X',twitter:'X','twitter-ai-search':'X',online_news:'Online news',reddit:'Reddit',linkedin:'LinkedIn'}[String(value||'').toLowerCase()]||String(value||'Unknown'));
function SentimentBar({values,onSelect}){
 const categories=[{name:'Negative',color:'#dc4545'},{name:'Neutral',color:'#eab308'},{name:'Positive',color:'#16a34a'}];
 const counts=categories.map(x=>({...x,count:Number(values?.[x.name]??values?.[x.name.toUpperCase()]??values?.[x.name.toLowerCase()]??0)}));
 const total=counts.reduce((sum,x)=>sum+x.count,0);
 const unclassified=Number(values?.Unclassified??values?.UNCLASSIFIED??0);
 const pending=Number(values?.['Pending assessment']??0);
 return <div className="pt-2 space-y-2" aria-label="Sentiment overview"><div className="flex items-center justify-between gap-2"><h6 className="text-xs font-semibold">Sentiment overview</h6><span className="text-[11px] text-slate-500">{total.toLocaleString()} classified · {unclassified.toLocaleString()} unclassified · {pending.toLocaleString()} pending</span></div><div className="flex h-3 overflow-hidden rounded-full bg-slate-200" role="img" aria-label={total?counts.map(x=>x.name+': '+x.count).join(', '):'No sentiment data available'}>{counts.filter(x=>x.count>0).map(x=><button type="button" key={x.name} className="v18-sentiment-segment" onClick={()=>onSelect?.(x.name.toLowerCase())} aria-label={'Filter dashboard by '+x.name+' sentiment'} style={{width:(x.count/total*100)+'%',backgroundColor:x.color}} title={'Filter '+x.name+': '+x.count}/>)}</div><div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-slate-600">{counts.map(x=><button type="button" key={x.name} className="v18-chart-filter-label" onClick={()=>onSelect?.(x.name.toLowerCase())}><span className="h-2 w-2 rounded-sm" style={{backgroundColor:x.color}}/>{x.name} {x.count.toLocaleString()}{total?' ('+(x.count/total*100).toFixed(1)+'%)':''}</button>)}</div></div>;
}
const normalizedDashboardPlatform=v=>['twitter','twitter-ai-search','x'].includes(String(v||'').toLowerCase())?'x':String(v||'').toLowerCase();
const canonicalScope=filters=>({
 date_from:filters?.date_from||'',date_to:filters?.date_to||'',
 keyword:String(filters?.keyword||'').trim().toLowerCase(),
 platforms:[...(filters?.platforms||[])].map(normalizedDashboardPlatform).sort(),
 sentiments:[...(filters?.sentiments||[])].map(v=>String(v).toLowerCase()).sort(),
 classifications:[...(filters?.classifications||[])].map(v=>String(v).toLowerCase()).sort(),
 province:filters?.province||'',publisher:String(filters?.publisher||'').trim().toLowerCase(),
 engagement_min:filters?.engagement_min??null,engagement_max:filters?.engagement_max??null
});
function dashboardIsConsistent(data,requested=null){
 const total=Number(data?.statistics?.messages);
 const counts=Object.values(data?.platforms||{});
 const tones=Object.values(data?.sentiment||{});
 if(!Number.isSafeInteger(total)||total<0||
   !counts.every(x=>Number.isSafeInteger(Number(x))&&Number(x)>=0)||
   counts.reduce((n,x)=>n+Number(x),0)!==total||
   !tones.every(x=>Number.isSafeInteger(Number(x))&&Number(x)>=0)||
   tones.reduce((n,x)=>n+Number(x),0)!==total)return false;
 if(requested!==null){
  if(!data.applied_dashboard_scope||JSON.stringify(canonicalScope(data.applied_dashboard_scope))!==JSON.stringify(canonicalScope(requested)))return false;
  const choices=canonicalScope(requested).platforms;
  if(choices.length&&Object.keys(data.platforms||{}).some(p=>!choices.includes(normalizedDashboardPlatform(p))))return false;
 }
 const platformKeys=new Set(Object.keys(data.platforms||{}));
 const daily=data.daily_platform_trend||[];
 if(!Array.isArray(daily))return false;
 for(const day of daily){
  for(const [key,value] of Object.entries(day||{})){
   if(key==='date')continue;
   const recognized=[...platformKeys].some(platform=>['posts','engagement','views'].some(metric=>key===platform+'__'+metric));
   if(!recognized||!Number.isFinite(Number(value))||Number(value)<0)return false;
  }
 }
 return true;
}
function ChannelDonut({values,onSelect}){
 // Provider records may contain both "twitter" and "x". Aggregate by canonical
 // display platform before building the donut so one source is not split in two.
 const grouped=new Map();
 for(const [raw,countValue] of Object.entries(values||{})){
  const count=Number(countValue)||0;
  if(count<=0)continue;
  const name=platformLabel(raw);
  grouped.set(name,(grouped.get(name)||0)+count);
 }
 const entries=[...grouped.entries()].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 const total=entries.reduce((n,[,v])=>n+v,0);
 const palette=['#285f82','#bc9b62','#ba6565','#815ca7','#d2735c','#6d84a1','#69865f','#b95b83'];
 let offset=0;
 const segments=entries.map(([name,count],i)=>{const start=offset;offset+=count/total*100;return {name,count,percent:count/total*100,color:palette[i%palette.length],start,end:offset}});
 const gradient=total?'conic-gradient('+segments.map(s=>s.color+' '+s.start+'% '+s.end+'%').join(', ')+')':'conic-gradient(#e2e8f0 0% 100%)';
 return <div className="flex flex-col sm:flex-row items-center gap-5"><div aria-label="Channel distribution donut" role="img" className="relative w-40 h-40 shrink-0 rounded-full" style={{background:gradient}}><div className="absolute inset-8 rounded-full bg-white flex flex-col items-center justify-center"><strong className="text-xl">{total}</strong><span className="text-xs text-slate-500">captured</span></div></div><ul className="text-xs flex-1 space-y-2 w-full">{segments.map(s=><li key={s.name} className="flex items-center gap-2"><span className="w-2.5 h-2.5 rounded" style={{background:s.color}}/><button type="button" className="flex-1 break-words text-left underline-offset-2 hover:underline" onClick={()=>onSelect?.(s.name==='X'?'x':Object.keys(values||{}).find(raw=>platformLabel(raw)===s.name)||s.name)} aria-label={'Filter dashboard to '+s.name}>{platformLabel(s.name)}</button><strong>{s.count} ({s.percent.toFixed(1)}%)</strong></li>)}{!total&&<li>No channel evidence yet</li>}</ul></div>
}

function SentimentMarker({value,details}){
 const key=String(value||'Unclassified').toLowerCase();
 const config=key==='positive'?{Icon:Smile,cls:'text-green-700',label:'Positive'}:key==='neutral'?{Icon:Meh,cls:'text-amber-600',label:'Neutral'}:key==='negative'?{Icon:Frown,cls:'text-red-700',label:'Negative'}:{Icon:CircleHelp,cls:'text-slate-400',label:'Unclassified'};
 const Icon=config.Icon;
 return <span className={config.cls+' flex shrink-0 flex-col items-center gap-1'} title={'Sentiment: '+config.label+(details?.confidence?' · Confidence: '+details.confidence:'')+(details?.explanation?' · '+details.explanation:'')+(details?.model?' · Model: '+details.model:'')}><Icon size={24}/><span className="text-[10px]">{config.label}</span></span>;
}
function SourceThumbnail({url,platform}){
 const [failed,setFailed]=useState(false);
 return <div className="h-16 w-16 shrink-0 overflow-hidden rounded-lg bg-slate-100 flex items-center justify-center">
  {url&&!failed?<img src={url} alt="" loading="lazy" referrerPolicy="no-referrer" className="h-full w-full object-cover" onError={()=>setFailed(true)}/>:<div className="flex flex-col items-center gap-1 text-slate-400" aria-label="Thumbnail unavailable"><ImageOff size={18}/><span className="text-[9px] capitalize">{platform||'Source'}</span></div>}
 </div>;
}
const EMPTY_DASHBOARD_SCOPE=Object.freeze(emptyDashboardFilters());
const sameDashboardScope=(a,b)=>JSON.stringify(canonicalScope(a))===JSON.stringify(canonicalScope(b));
export default function CampaignPanel({campaignId=null,candidateCollection=null,onCandidateCollected}){
 const navigate=useNavigate();
 const [creationParams,setCreationParams]=useSearchParams();
 const context=useOutletContext()||{};
 const {assets:bannerAssets,onSaved:onBannerSaved,onRemoved:onBannerRemoved}=useBannerAssets();
 const canEditProjectBanner=c=>context.access?.status==='Active'&&(
  context.access?.role==='National Administrator'&&context.access?.permissions?.administration===true
  ||String(context.access?.id||'')===String(c.created_by||'')&&context.access?.permissions?.add_intelligence===true
 );
 const tools=useDev1Tools(),developerTools=tools.enabled;
 const [campaigns,setCampaigns]=useState([]);
 const [trackedCount,setTrackedCount]=useState(null);
 const [loading,setLoading]=useState(true),[saving,setSaving]=useState(false);
 const [creating,setCreating]=useState(false),[editing,setEditing]=useState(null);
 const [wizardStep,setWizardStep]=useState(0);
 const [form,setForm]=useState({...initial}),[selected,setSelected]=useState(null);
 const [query,setQuery]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [expandedCampaignKeywords,setExpandedCampaignKeywords]=useState({});
 const [removingCampaign,setRemovingCampaign]=useState(null),[removeTyped,setRemoveTyped]=useState(''),[removeError,setRemoveError]=useState('');
 const [exportingCampaign,setExportingCampaign]=useState(null);
 async function downloadProjectCsv(c){
  if(exportingCampaign!==null)return;
  setExportingCampaign(String(c.id));setError('');setNotice('');
  try{
   // Existing authenticated endpoint streams all captured source posts.
   await base44.externalImport.downloadCampaign(c.id);
   setNotice('CSV export downloaded for '+c.name+'. All captured project posts are included.');
  }catch(error){
   setError('CSV export failed for '+c.name+': '+(error?.response?.data?.detail||error?.response?.data?.error||error?.message||'Unknown error'));
  }finally{setExportingCampaign(null)}
 }

 const [discoverCampaign,setDiscoverCampaign]=useState(null),[discoverPreview,setDiscoverPreview]=useState(null);
 const [collectionDialogOpen,setCollectionDialogOpen]=useState(false);
 // A stable, synchronous terminal receipt prevents late provider status polls
 // from replacing saved counts before React finishes committing state updates.
 const finalCollectionRef=useRef(null);

 const [discoverRun,setDiscoverRun]=useState(null),[discoverBusy,setDiscoverBusy]=useState(false),[discoverPreviewBusy,setDiscoverPreviewBusy]=useState(false),[discoverError,setDiscoverError]=useState('');
 // An immutable final receipt is displayed independently of in-flight poll
 // state, so provider origin, post counts and credits cannot be mixed.
 const [settledDiscoverRun,setSettledDiscoverRun]=useState(null);
 const shownDiscoverRun=settledDiscoverRun?.run_id!=null&&
  String(settledDiscoverRun.run_id)===String(discoverRun?.run_id)
   ?settledDiscoverRun:discoverRun;
 const activationRestoreOnce=useRef(false);
 // Persisted run IDs are accessible via explicit campaign activation, but a
 // page visit must NEVER reopen the progress modal automatically.
 const [activationSaved,setActivationSaved]=useState(null);
 const [allRun,setAllRun]=useState(null),[allOpen,setAllOpen]=useState(false),[allBusy,setAllBusy]=useState(false),[allError,setAllError]=useState('');
 const [allCampaign,setAllCampaign]=useState(null);
 async function launchAssessAll(importOnly=false){
  if(!selected||allBusy)return;
  const scopeLabel=importOnly?'the 434 imported ZocialEye posts':'the next eligible batch of remaining unassessed posts (up to 500 queued, subject to the AI per-run cap)';
  if(!window.confirm('Assess '+scopeLabel+' for '+selected.name+'? Only unassessed eligible posts are billed; each GPT request may incur charges. Processing respects daily and lifetime request limits. Failed/ambiguous calls are not automatically retried. SocialCrawl credits: 0.'))return;
  setAllBusy(true);setAllError('');
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentAllStart',id:selected.id,data:{confirm_ai_cost:true,...(importOnly?{source_batch_prefix:'offline-xlsx-20261119-batch-'}:{})}});
   if(r.data.no_unassessed){setNotice('All linked posts have already been assessed.');return}
   setAllCampaign(selected);setAllOpen(true);setAllRun({...r.data,stage:'ASSESSING',status:'QUEUED',total:r.data.total||0,completed:0,queued:r.data.queued||0});
  }catch(e){setAllError(e.response?.data?.detail||e.message||'Unable to start full AI assessment')}
  finally{setAllBusy(false)}
 }
 async function refreshAll(silent=false){
  if(!allCampaign||!allRun?.run_id)return;
  if(!silent)setAllBusy(true);
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentAllStatus',id:allCampaign.id,data:{run_id:allRun.run_id}});
   setAllRun(r.data);
  }catch(e){setAllError(e.response?.data?.detail||e.message||'Assessment status unavailable')}
  finally{if(!silent)setAllBusy(false)}
 }
 async function resumeAssessment(run,campaign){
  if(!run?.run_id||!campaign)return;
  if(!window.confirm('Resume only saved queued requests? GPT token charges apply. Failed or ambiguous requests will not be retried.'))return;
  const discovery=String(campaign.id)===String(discoverCampaign?.id);
  if(discovery){setDiscoverBusy(true);setDiscoverError('')}
  else {setAllBusy(true);setAllError('')}
  try{
   await base44.functions.invoke('socialListening',{action:'campaignAssessmentAllResume',id:campaign.id,data:{run_id:run.run_id,confirm_ai_cost:true}});
   if(String(campaign.id)===String(allCampaign?.id))setAllRun(prev=>({...prev,stage:'ASSESSING'}));
   else if(String(campaign.id)===String(discoverCampaign?.id))setDiscoverRun(prev=>({...prev,stage:'ASSESSING'}));
  }catch(e){
   const message=e.response?.data?.detail||e.message||'Could not resume queued work';
   if(discovery)setDiscoverError(message);else setAllError(message);
  }finally{if(discovery)setDiscoverBusy(false);else setAllBusy(false)}
 }
 useEffect(()=>{
  if(!allRun?.run_id||!allCampaign?.id||!['QUEUED','RUNNING','ASSESSING'].includes(allRun.stage||allRun.status))return;
  const timer=setInterval(()=>refreshAll(true),4500);
  return ()=>clearInterval(timer);
 },[allRun?.run_id,allRun?.stage,allCampaign?.id]);
 useEffect(()=>{
  if(activationRestoreOnce.current||campaignId||!campaigns.length)return;
  activationRestoreOnce.current=true;
  if(!activationSaved?.run_id)return;
  const match=campaigns.find(c=>String(c.id)===String(activationSaved.campaign_id));
  // Intentionally do not reopen a modal after refresh or navigation.
  // Running jobs remain in Supabase and are not cancelled.
 },[campaignId,campaigns,activationSaved?.run_id]);
 useEffect(()=>{
  // A candidate officer can leave the tab and return without losing the
  // ability to monitor an already-submitted run. Status is read-only.
  const projectId=candidateCollection?.project?.id;
  if(!projectId)return;
  let saved;
  try{saved=JSON.parse(window.localStorage.getItem('bawaslu-active-discover-run')||'null')}catch{return}
  if(!saved||!saved.run_id||String(saved.campaign_id)!==String(projectId))return;
  setDiscoverCampaign(candidateCollection.project);
  setDiscoverRun(previous=>previous?.run_id===saved.run_id?previous:{run_id:saved.run_id,status:'QUEUED',stage:'COLLECTING'});
  setCollectionDialogOpen(false);
 },[candidateCollection?.project?.id]);
 useEffect(()=>{
  // Restore the same read-only collection indicator on a Social Listening
  // project page after navigation or refresh. Do not start a new crawl.
  if(!campaignId||candidateCollection||!selected?.id||String(selected.id)!==String(campaignId))return;
  let saved;
  try{saved=JSON.parse(window.localStorage.getItem('bawaslu-active-discover-run')||'null')}catch{return}
  if(!saved?.run_id||String(saved.campaign_id)!==String(selected.id))return;
  setDiscoverCampaign(current=>String(current?.id)===String(selected.id)?current:selected);
  setDiscoverRun(current=>String(current?.run_id)===String(saved.run_id)?current:
    {run_id:saved.run_id,status:'QUEUED',stage:'COLLECTING'});
  setCollectionDialogOpen(false);
 },[campaignId,selected?.id,!!candidateCollection]);
 // A finished SocialCrawl run has saved its results. OpenAI assessment may still
 // run in the background; do not keep the collection popup open for that phase.
 const collectionFinished=run=>['COMPLETED','PARTIAL'].includes(run?.status)&&run?.stage!=='COLLECTING';
 function closeCompletedCollection(run){
  const key=String(run?.run_id||'');
  if(key&&finalCollectionRef.current?.id===key)return;
  const finalRun={...run,stage:'COLLECTION_COMPLETE'};
  if(key)finalCollectionRef.current={id:key,run:finalRun};
  setSettledDiscoverRun(finalRun);
  window.localStorage.removeItem('bawaslu-active-discover-run');
  setActivationSaved(null);
  // Keep the final checkpoint visible until the officer dismisses it.
  // Clearing state immediately hid the 100% result and accepted post totals.
  setDiscoverPreview(null);
  setDiscoverRun(finalRun);setDiscoverError('');
  const outcome=run.collection_progress||{};
  const origin=outcome.source_mode==='LOCAL_REUSE'?'Saved project evidence reused. ':
    outcome.source_mode==='PROVIDER_CACHED'?'Previously collected results reused. ':'Collection finished. ';
  const limitation=run.status==='PARTIAL'?
    (outcome.delivered_export_complete?
      (outcome.partial_reason==='CREDIT_LIMIT'?' Available results saved within the configured collection limit.':' Available results saved from a partial search.'):' Collection incomplete; review required.'):'';
  setNotice(origin+(run.posts_saved??0)+' posts saved.'+limitation);
  // Parent watchlist refresh remounts the candidate panel. Do not destroy
  // the final result before the officer can review credits and saved posts.
  if(!candidateCollection)refresh();
 }
 function handleDiscoverStatus(result){
  if(result?.run_id!=null&&finalCollectionRef.current?.id===String(result.run_id))
   return; // The terminal receipt is authoritative for the already-finished run.
  if(collectionFinished(result)){closeCompletedCollection(result);return}
  setDiscoverRun(previous=>{
   // Read-only status polls and manual refresh can finish out of order.
   // A stale RUNNING/QUEUED response must never overwrite verified terminal
   // counts, cached source attribution, or partial-credit-limit provenance.
   if(previous?.run_id!=null&&String(previous.run_id)===String(result?.run_id)&&
      (previous.stage==='COLLECTION_COMPLETE'||previous.status==='FAILED'||
       (['COMPLETED','PARTIAL'].includes(previous.status)&&previous.stage!=='COLLECTING')))
     return previous;
   return result;
  });
  setDiscoverError('');
 }
 useEffect(()=>{
  if(!discoverRun?.run_id||!discoverCampaign?.id||
   !['COLLECTING','ASSESSING','NEEDS_ATTENTION','NO_NEW_POSTS'].includes(discoverRun.stage||'COLLECTING'))return;
  let active=true;
  let timer,quietPolls=0,lastCheckpoint='';
  const poll=async()=>{
   try{
    const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverStatus',id:discoverCampaign.id,data:{run_id:discoverRun.run_id}});
    if(!active)return;
    const updated=r.data||{};
    const marker=JSON.stringify([updated.status,updated.stage,updated.posts_saved,
      updated.credits_used,updated.collection_progress?.phase,
      updated.collection_progress?.exported_rows,
      updated.collection_progress?.pages_committed,
      updated.collection_progress?.updated_at]);
    quietPolls=marker===lastCheckpoint?quietPolls+1:0;
    lastCheckpoint=marker;
    handleDiscoverStatus(updated);
    if(collectionFinished(updated)||updated.status==='FAILED')return;
   }catch(e){if(active)setDiscoverError(e.response?.data?.detail||e.message||'Progress refresh unavailable')}
   // Fast while actual checkpoints advance; back off while the provider
   // has no new data. Polling is read-only and never spends provider credits.
   if(active)timer=setTimeout(poll,quietPolls>=3?4000:1800);
  };
  poll();
  return ()=>{active=false;clearTimeout(timer)};
 },[discoverRun?.run_id,discoverRun?.stage,discoverCampaign?.id]);

 async function checkDiscover(c,options=null){
   finalCollectionRef.current=null;
   setSettledDiscoverRun(null);
   setCollectionDialogOpen(true);
   setDiscoverCampaign(c);if(options===null)setDiscoverPreview(null);setDiscoverRun(null);setDiscoverError('');setDiscoverPreviewBusy(true);
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverPreview',id:c.id,data:{production_collection:true,...(options||{})}});
     if(r.data.active_run_id){
       const existing={run_id:r.data.active_run_id,campaign_id:c.id};
       window.localStorage.setItem('bawaslu-active-discover-run',JSON.stringify(existing));setActivationSaved(existing);
       setDiscoverRun({run_id:r.data.active_run_id,status:'RUNNING',stage:'COLLECTING'});return
     }
     if(options&&!r.data.preview_error&&(!r.data.signature||r.data.development_budget_mode!==options.development_budget_mode||(r.data.development_credit_cap??null)!==(options.development_credit_cap??null)||(options.development_credit_cap!=null&&(r.data.credit_cap!==options.development_credit_cap||r.data.search_pages!==options.search_pages))))throw new Error('Provider preview did not confirm the requested budget. No paid collection started.');
     setDiscoverPreview(r.data);if(r.data.preview_error)setDiscoverError(r.data.preview_error)}
   catch(e){setDiscoverError(e.response?.data?.detail||e.message||'Project readiness check failed')}
   finally{setDiscoverPreviewBusy(false)}
 }
 async function reuseDiscover(){
   if(!discoverCampaign||!discoverPreview?.reuse_offer||discoverBusy)return;
   setDiscoverBusy(true);setDiscoverError('');
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverReuse',id:discoverCampaign.id,
      data:{signature:discoverPreview.signature,production_collection:!!discoverPreview.production_collection,retrieval_strategy:discoverPreview.retrieval_strategy,platform_mode:discoverPreview.platform_mode,source_run_id:discoverPreview.reuse_offer.source_run_id,...(discoverPreview.production_collection?{search_pages:discoverPreview.search_pages,development_budget_mode:discoverPreview.development_budget_mode??undefined,development_credit_cap:discoverPreview.development_credit_cap??undefined}:{max_credits:discoverPreview.credit_cap})}});
      setNotice('Reused '+r.data.posts+' saved posts ('+r.data.new_links+' new links). No new crawl or AI charges. Assessment status will update as evidence is enrolled.');
      setDiscoverCampaign(null);setDiscoverPreview(null);setDiscoverRun(null);if(candidateCollection)onCandidateCollected?.();else refresh();
   }catch(e){setDiscoverError(e.response?.data?.detail||e.message||'Saved collection reuse unavailable')}
   finally{setDiscoverBusy(false)}
 }
 async function launchDiscover(options=null){
   if(!discoverCampaign||!discoverPreview||discoverBusy||discoverPreviewBusy||discoverError)return;
   finalCollectionRef.current=null;
   setSettledDiscoverRun(null);
   if(discoverPreview.development_credit_options&&(!options||options.development_budget_mode!==discoverPreview.development_budget_mode||(options.development_credit_cap??null)!==(discoverPreview.development_credit_cap??null)||(options.development_credit_cap!=null&&(options.search_pages!==discoverPreview.search_pages||options.development_credit_cap!==discoverPreview.credit_cap)))){setDiscoverError('Apply and confirm the development budget first. No paid collection started.');return;}
   if(options?.development_budget_mode==='FULL'&&!window.confirm('Start the full-depth collection with an allowance of '+discoverPreview.credit_cap+' SocialCrawl credits?'))return;
   if(discoverPreview.prior_collection_ack_required&&!window.confirm('A previous collection can be recovered or its charge is uncertain. Check the project dashboard first. Starting a new collection can incur additional charges. Continue?'))return;
   setDiscoverBusy(true);setDiscoverError('');
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverStart',id:discoverCampaign.id,
      data:{confirm_cost:true,signature:discoverPreview.signature,production_collection:true,confirmed_credit_estimate:discoverPreview.credit_cap,acknowledge_prior_collection:!!discoverPreview.prior_collection_ack_required,...(options||{}),...(discoverPreview.development_credit_cap!=null?{development_credit_cap:discoverPreview.development_credit_cap,search_pages:discoverPreview.search_pages}:{})}});setDiscoverRun({...r.data,stage:'COLLECTING'});
      const saved={run_id:r.data.run_id,campaign_id:discoverCampaign.id};
      window.localStorage.setItem('bawaslu-active-discover-run',JSON.stringify(saved));
      setActivationSaved(saved)}
   catch(e){setDiscoverError(e.response?.data?.detail||e.message||'Unable to start Discover')}
   finally{setDiscoverBusy(false)}
 }
 async function refreshDiscover(){
   if(!discoverCampaign||!discoverRun)return;
   setDiscoverBusy(true);
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverStatus',
     id:discoverCampaign.id,data:{run_id:discoverRun.run_id}});handleDiscoverStatus(r.data);}
   catch(e){setDiscoverError(e.response?.data?.detail||e.message||'Status unavailable')}
   finally{setDiscoverBusy(false)}
 }

 const generalCampaigns=campaigns.filter(c=>!c.candidate_project);
 const displayCampaigns=generalCampaigns;
 const summaryStats=monitoringCampaignSummary(displayCampaigns,trackedCount);
 const [sampleText,setSampleText]=useState(''),[keywordPreview,setKeywordPreview]=useState(null),[previewBusy,setPreviewBusy]=useState(false),[previewError,setPreviewError]=useState('');
 const keywordPreviewRequest=useRef(0);
 function resetKeywordPreview(){keywordPreviewRequest.current+=1;setSampleText('');setKeywordPreview(null);setPreviewError('');setPreviewBusy(false)}
 async function checkKeywordPreview(){if(!selected||!sampleText.trim())return;const request=++keywordPreviewRequest.current;setPreviewBusy(true);setPreviewError('');setKeywordPreview(null);try{const response=await base44.functions.invoke('socialListening',{action:'campaignKeywordPreview',id:selected.id,data:{text:sampleText}});if(request===keywordPreviewRequest.current)setKeywordPreview(response.data.screening)}catch(e){if(request===keywordPreviewRequest.current)setPreviewError(e.response?.data?.detail||e.response?.data?.error||e.message)}finally{if(request===keywordPreviewRequest.current)setPreviewBusy(false)}}
 const [campaignSection,setCampaignSection]=useState('overview');
 const [keywordsExpanded,setKeywordsExpanded]=useState(false);
 const [statusFilter,setStatusFilter]=useState('all');
 const [directoryView,setDirectoryView]=useState('grid');
 const [trendMetric,setTrendMetric]=useState('posts');
 const [chartDay,setChartDay]=useState(null);
 const [evidence,setEvidence]=useState([]),[evidenceLoading,setEvidenceLoading]=useState(false),[evidenceError,setEvidenceError]=useState('');
 const [capturedSentimentFilter,setCapturedSentimentFilter]=useState('ALL'),[capturedSentimentSort,setCapturedSentimentSort]=useState('HOTTEST');
 const [capturedSourceFilter,setCapturedSourceFilter]=useState('ALL'),[capturedTextFilter,setCapturedTextFilter]=useState('');
 const [thumbnailRecoveryBusy,setThumbnailRecoveryBusy]=useState(false),[thumbnailRecoveryMessage,setThumbnailRecoveryMessage]=useState('');
 const [authorRecoveryBusy,setAuthorRecoveryBusy]=useState(false),[authorRecoveryPreview,setAuthorRecoveryPreview]=useState(null),[authorRecoveryNotice,setAuthorRecoveryNotice]=useState('');
 const [authorRefreshKey,setAuthorRefreshKey]=useState(0);
 const [mediaPreviewBusy,setMediaPreviewBusy]=useState(false),[mediaPreview,setMediaPreview]=useState(null),[mediaPreviewError,setMediaPreviewError]=useState('');
 const [topAccountsMetric,setTopAccountsMetric]=useState('engagement');
 // The response and its verified scope must change together.
 const [dashboardSnapshot,setDashboardSnapshot]=useState(null),[dashboardError,setDashboardError]=useState('');
 const dashboard=dashboardSnapshot?.data||null;
 const dashboardFilters=dashboardSnapshot?.filters||EMPTY_DASHBOARD_SCOPE;
 const [desiredDashboardFilters,setDesiredDashboardFilters]=useState(EMPTY_DASHBOARD_SCOPE);
 const desiredDashboardScopeRef=useRef(EMPTY_DASHBOARD_SCOPE);
 const dashboardScopeReady=!!dashboardSnapshot&&sameDashboardScope(dashboardFilters,desiredDashboardFilters)&&String(dashboardSnapshot.projectId)===String(selected?.id);
 const dashboardRequestId=useRef(0);
 const [analyticsBusy,setAnalyticsBusy]=useState(false);
 function publishDashboard(data,filters,projectId){
  const responseValid=String(data?.campaign_id)===String(projectId)&&dashboardIsConsistent(data,filters);
  const targetMatches=sameDashboardScope(filters,desiredDashboardScopeRef.current);
  if(!responseValid||!targetMatches)return false;
  setDashboardSnapshot({data,filters:{...filters},projectId:String(projectId)});
  setDesiredDashboardFilters({...filters});
  return true;
 }
 function updateDashboardDraft(filters){
  desiredDashboardScopeRef.current={...filters};
  setDesiredDashboardFilters({...filters});
  dashboardRequestId.current+=1;
 }
 const [latestPrismCollection,setLatestPrismCollection]=useState(null);
 const [legacyBatch,setLegacyBatch]=useState(null),[legacyBusy,setLegacyBusy]=useState(false),[legacyError,setLegacyError]=useState('');
 const [aggregateAudit,setAggregateAudit]=useState(null);
 async function inspectWholeProject(){
  if(!selected||searchAuditBusy)return;setSearchAuditBusy(true);setSearchAuditError('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignSearchEvidenceAudit',id:selected.id,data:{aggregate:true,date_from:analyticsFrom,date_to:analyticsTo}});setAggregateAudit(r.data)}
  catch(e){setSearchAuditError(e.response?.data?.detail||e.message||'Reconciliation unavailable')}finally{setSearchAuditBusy(false)}
 }
 async function legacyStatus(quarantine=false){
  if(!selected||legacyBusy)return;
  if(quarantine&&!window.confirm('Quarantine the stale legacy batch? The original provider charge may remain uncertain. No new crawl will be started.'))return;
  setLegacyBusy(true);setLegacyError('');
  try{const r=await base44.functions.invoke('socialListening',{action:quarantine?'campaignLegacyCollectionQuarantine':'campaignLegacyCollectionStatus',id:selected.id,data:quarantine?{run_id:legacyBatch.run_id,confirm_uncertain:true}:{}});setLegacyBatch(r.data.legacy_batch||null)}
  catch(e){setLegacyError(e.response?.data?.detail||e.message||'Legacy collection status unavailable')}finally{setLegacyBusy(false)}
 }
 const [searchAudit,setSearchAudit]=useState(null),[searchAuditBusy,setSearchAuditBusy]=useState(false),[searchAuditError,setSearchAuditError]=useState('');
 async function inspectSearchEvidence(next=false){
  if(!selected||searchAuditBusy)return;
  setSearchAuditBusy(true);setSearchAuditError('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignSearchEvidenceAudit',id:selected.id,data:{page_size:100,...(next?{cursor:searchAudit.next_cursor,query_revision:searchAudit.query_revision}:{})}});
   setSearchAudit(r.data);
  }catch(e){setSearchAuditError(e.response?.data?.detail||e.message||'Unable to inspect saved evidence');}
  finally{setSearchAuditBusy(false)}
 }
 const [recoveryBusy,setRecoveryBusy]=useState(false),[recoveryMessage,setRecoveryMessage]=useState('');
 async function quarantineCollection(){
  if(!selected||!latestPrismCollection||recoveryBusy)return;
  if(!window.confirm('The original provider request or charge is unknown. Quarantine this stale run without submitting another crawl?'))return;
  setRecoveryBusy(true);setRecoveryMessage('');
  try{await base44.functions.invoke('socialListening',{action:'campaignDiscoverQuarantine',id:selected.id,data:{run_id:latestPrismCollection.run_id,confirm_uncertain:true}});
   const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverLastRunDiagnostics',id:selected.id,data:{}});setLatestPrismCollection(r.data.last_run);setRecoveryMessage('Stale run quarantined. No new crawl started.');
  }catch(e){setRecoveryMessage(e.response?.data?.detail||e.message||'Quarantine failed')}finally{setRecoveryBusy(false)}
 }
 async function openSavedAssessment(){
  if(!selected||!latestPrismCollection||recoveryBusy)return;
  setRecoveryBusy(true);setRecoveryMessage('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentAllStatus',id:selected.id,data:{run_id:latestPrismCollection.run_id}});setAllCampaign(selected);setAllRun(r.data);setAllError('');setAllOpen(true)}
  catch(e){setRecoveryMessage(e.response?.data?.detail||e.message||'Assessment status unavailable')}finally{setRecoveryBusy(false)}
 }
 async function continueCollection(){
  if(!selected||!latestPrismCollection||recoveryBusy)return;
  const suggested=latestPrismCollection.continuation_budget_suggestion;
  const amount=window.prompt('Additional credits you authorize for this existing provider run (not a guaranteed cost or post count):',suggested?.additional!=null?String(suggested.additional):'');
  if(amount===null)return;
  const credits=Number(amount);
  if(!Number.isSafeInteger(credits)||credits<1){setRecoveryMessage('Enter a positive whole-number credit allowance.');return;}
  const rawPages=window.prompt('Additional pages per search (1–10). Applies to completed runs only:',latestPrismCollection.development_credit_cap!=null?'1':'10');
  if(rawPages===null)return;
  const pages=Number(rawPages);
  if(!Number.isSafeInteger(pages)||pages<1||pages>10){setRecoveryMessage('Enter 1–10 additional pages.');return;}
  setRecoveryBusy(true);setRecoveryMessage('');
  try{
   const data={run_id:latestPrismCollection.run_id,additional_credits:credits,continuation_pages:pages};
   const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverRecover',id:selected.id,data:{...data,continuation:'preview'}});
   const plan=r.data.plan;
   if(!window.confirm('Continue the existing provider run? Already spent: '+plan.spent+' credits. Additional authorized allowance: '+credits+'. Total provider cap: '+plan.body.max_credits+'. '+(plan.kind==='more'?'Additional pages: '+plan.body.pages+'. ':'Resume retained plan. ')+'Actual spend may be lower.'))return;
   await base44.functions.invoke('socialListening',{action:'campaignDiscoverRecover',id:selected.id,data:{...data,continuation:'start',signature:r.data.signature,confirm_cost:true}});
   setRecoveryMessage('Continuation requested on the original run. Refresh collection status to retrieve progress.');
   const next=await base44.functions.invoke('socialListening',{action:'campaignDiscoverLastRunDiagnostics',id:selected.id,data:{}});setLatestPrismCollection(next.data.last_run);
  }catch(e){setRecoveryMessage(e.response?.data?.detail||e.message||'Continuation unavailable');}
  finally{setRecoveryBusy(false)}
 }
 async function recoverCollection(start){
  if(!selected||!latestPrismCollection||recoveryBusy)return;
  setRecoveryBusy(true);setRecoveryMessage('');
  try{
   if(start)await base44.functions.invoke('socialListening',{action:'campaignDiscoverRecover',id:selected.id,data:{run_id:latestPrismCollection.run_id}});
   const r=await base44.functions.invoke('socialListening',{action:'campaignDiscoverLastRunDiagnostics',id:selected.id,data:{}});
   const next=r.data.last_run;setLatestPrismCollection(next);
   if(start)setRecoveryMessage('Recovery requested. No new crawl or automatic AI assessment will be started. Refresh collection status to check progress.');
   else if(next&&['COMPLETED','PARTIAL'].includes(next.status)){await viewEvidence(selected);setRecoveryMessage('Collection results refreshed.');}
  }catch(e){setRecoveryMessage(e.response?.data?.detail||e.message||'Collection recovery unavailable');}
  finally{setRecoveryBusy(false)}
 }
 const [singlePreview,setSinglePreview]=useState(null),[singleBusy,setSingleBusy]=useState(false),[singleNotice,setSingleNotice]=useState('');
 const [singleResult,setSingleResult]=useState(null);
 // Temporary manual mode: officers tick saved posts, confirm once, follow results.
 const [selectionPreview,setSelectionPreview]=useState(null),[selectionResults,setSelectionResults]=useState(null),[selectionNotice,setSelectionNotice]=useState('');
 const [postLookup,setPostLookup]=useState(''),[lookupBusy,setLookupBusy]=useState(false),[lookupError,setLookupError]=useState(''),[lookupPost,setLookupPost]=useState(null);
 async function findPostById(){
  if(!selected||lookupBusy)return;
  setLookupBusy(true);setLookupError('');setLookupPost(null);setSinglePreview(null);
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignEvidenceById',id:selected.id,data:{result_id:postLookup.trim()}});
   if(r.data.found)setLookupPost(r.data.post);else setLookupError('Post not found in this project or unavailable to your account.');
  }catch(e){setLookupError(e.response?.data?.detail||e.message||'Post lookup failed')}
  finally{setLookupBusy(false)}
 }

 
 const [humanVerifiedFile,setHumanVerifiedFile]=useState(null);
 const [humanVerifiedPreview,setHumanVerifiedPreview]=useState(null);
 const [humanVerifiedResult,setHumanVerifiedResult]=useState(null);
 const [humanVerifiedBusy,setHumanVerifiedBusy]=useState(false);
 const [humanVerifiedError,setHumanVerifiedError]=useState('');
 async function humanVerifiedRequest(stage){
  if(!selected?.id||!humanVerifiedFile||humanVerifiedBusy)return;
  if(stage==='start'&&!window.confirm('Import all reviewed records into Social Listening for '+selected.name+'? Only the Relevant records will enter Intelligence Inbox. Existing evidence is preserved; no AI credits are used.'))return;
  setHumanVerifiedBusy(true);setHumanVerifiedError('');
  try{
   const form=new FormData();form.append('file',humanVerifiedFile);
   const token=localStorage.getItem('bawaslu_access_token')||'';
   const response=await fetch('/api/social-listening/human-verified/'+stage+'?campaign_id='+encodeURIComponent(selected.id),{
     method:'POST',headers:{Authorization:'Bearer '+token},body:form,cache:'no-store'});
   const payload=await response.json().catch(()=>({}));
   if(!response.ok)throw Error(payload.detail||payload.error||'Workbook '+stage+' failed');
   if(stage==='preview'){setHumanVerifiedPreview(payload);setHumanVerifiedResult(null);}
   else {setHumanVerifiedResult(payload);await viewEvidence(selected);}
  }catch(err){setHumanVerifiedError(err.message||'Unable to import human-reviewed workbook');}
  finally{setHumanVerifiedBusy(false)}
 }

 const [externalRun,setExternalRun]=useState(null),[externalImportBusy,setExternalImportBusy]=useState(false),[externalImportError,setExternalImportError]=useState('');
 async function startExternalImport(){
  if(!selected||!externalFile||externalImportBusy||!externalPreview?.validation)return;
  if(!window.confirm('Import this ZocialEye file into '+selected.name+'? This adds provider records and links them to this project. No SocialCrawl credits are used.'))return;
  setExternalImportBusy(true);setExternalImportError('');
  try{setExternalRun(await base44.externalImport.start(selected.id,externalFile))}
  catch(e){setExternalImportError(e.response?.data?.error||e.message)}
  finally{setExternalImportBusy(false)}
 }
 async function refreshExternalImport(){
  if(!externalRun)return;
  try{setExternalRun(await base44.externalImport.status(externalRun.run_id))}
  catch(e){setExternalImportError(e.message)}
 }
 useEffect(()=>{
  if(!externalRun?.run_id||!['QUEUED','RUNNING'].includes(externalRun.status))return;
  const interval=setInterval(async()=>{
   try{const status=await base44.externalImport.status(externalRun.run_id);setExternalRun(status);
    if(status.status==='COMPLETED'&&selected&&!analyticsBusy){
     const projectId=selected.id,requestedScope={...dashboardFilters};
     const requestId=++dashboardRequestId.current;
     const response=await Promise.all([
      base44.functions.invoke('socialListening',{action:'campaignEvidence',id:projectId,data:{keyword:requestedScope.keyword}}),
      base44.functions.invoke('socialListening',{action:'campaignDashboard',id:projectId,data:requestedScope})
     ]);
     if(requestId!==dashboardRequestId.current)return;
     if(String(response[1].data?.campaign_id)!==String(projectId)||
        !dashboardIsConsistent(response[1].data,requestedScope)){
       setDashboardError('Saved-import refresh did not match the active dashboard filters; previous verified totals are preserved.');
       return;
     }
     setEvidence(response[0].data.evidence||[]);
     publishDashboard(response[1].data,requestedScope,projectId);
    }}
   catch(e){setExternalImportError(e.message||'Import status unavailable')}
  },5000);
  return()=>clearInterval(interval);
 },[externalRun?.run_id,externalRun?.status,selected?.id,dashboardFilters,analyticsBusy]);
 const [externalFile,setExternalFile]=useState(null),[externalPreview,setExternalPreview]=useState(null),[externalBusy,setExternalBusy]=useState(false),[externalError,setExternalError]=useState('');
 async function previewExternalFile(){
  if(!selected||!externalFile||externalBusy)return;
  setExternalBusy(true);setExternalError('');setExternalPreview(null);
  try{const data=await base44.externalImport.preview(selected.id,externalFile);setExternalPreview(data)}
  catch(e){setExternalError(e.response?.data?.error||e.message||'Import preview failed')}
  finally{setExternalBusy(false)}
 }
 const [aiBusy,setAiBusy]=useState(false),[aiError,setAiError]=useState(''),[batchPreview,setBatchPreview]=useState(null),[batchNotice,setBatchNotice]=useState('');
 const [sentimentBatchSize,setSentimentBatchSize]=useState(10);
 const [everywhereQuery,setEverywhereQuery]=useState('');
 const [metricRepairBusy,setMetricRepairBusy]=useState(false),[metricRepairNotice,setMetricRepairNotice]=useState(''),[metricRepairError,setMetricRepairError]=useState('');
 const [manualPreview,setManualPreview]=useState(null),[manualBusy,setManualBusy]=useState(false),[manualDuplicate,setManualDuplicate]=useState(false),[manualNotice,setManualNotice]=useState('');
 const [analyticsFrom,setAnalyticsFrom]=useState(''),[analyticsTo,setAnalyticsTo]=useState(''),[analyticsKeyword,setAnalyticsKeyword]=useState(''),[appliedKeyword,setAppliedKeyword]=useState('');
 // The graph uses the exact same server-filtered corpus and publication dates.
 // No independent 30-day cut-off and no invented zero-value dates.
 const trendChartData=dashboard?.daily_platform_trend||[];
 const visibleCapturedPosts=evidence.filter(item=>{
  const day=String(item.published_at||'').slice(0,10);
  const dateOk=!(analyticsFrom||analyticsTo)||(day&&(!analyticsFrom||day>=analyticsFrom)&&(!analyticsTo||day<=analyticsTo));
  const channel=String(item.platform||'').toLowerCase().replace(/[\s_-]/g,'');
  const news=channel.includes('news')||channel==='online';
  const sourceOk=capturedSourceFilter==='ALL'||(capturedSourceFilter==='NEWS'?news:!news);
  const search=capturedTextFilter.trim().toLocaleLowerCase();
  const textOk=!search||[item.text_content,item.author_name,item.id].some(value=>String(value||'').toLocaleLowerCase().includes(search));
  const label=String(item.sentiment||'UNCLASSIFIED').toUpperCase();
  return dateOk&&sourceOk&&textOk&&(capturedSentimentFilter==='ALL'||(capturedSentimentFilter==='UNCLASSIFIED'?!['POSITIVE','NEUTRAL','NEGATIVE'].includes(label):label===capturedSentimentFilter));
 }).sort((a,b)=>capturedSentimentSort==='CLASSIFIED_FIRST'?(Number(['POSITIVE','NEUTRAL','NEGATIVE'].includes(String(b.sentiment||'').toUpperCase()))-Number(['POSITIVE','NEUTRAL','NEGATIVE'].includes(String(a.sentiment||'').toUpperCase()))):0);
 async function viewEvidence(c){
  const requestId=++dashboardRequestId.current;
  setCampaignSection((window.__BAWASLU_DEMO_REPLICA__?['watchlist','posts']:['posts']).includes(new URLSearchParams(window.location.search).get('tab'))?new URLSearchParams(window.location.search).get('tab'):'overview');
  setCapturedSentimentFilter('ALL');setCapturedSentimentSort('HOTTEST');setCapturedSourceFilter('ALL');setCapturedTextFilter('');resetKeywordPreview();setManualPreview(null);setManualDuplicate(false);setManualNotice('');setSelected(c);setExternalFile(null);setExternalPreview(null);setHumanVerifiedFile(null);setHumanVerifiedPreview(null);setHumanVerifiedResult(null);setHumanVerifiedError('');setExternalRun(null);setExternalImportError('');setExternalError('');setPostLookup('');setLookupPost(null);setLookupError('');setEvidence([]);setChartDay(null);setDashboardSnapshot(null);desiredDashboardScopeRef.current=EMPTY_DASHBOARD_SCOPE;setDesiredDashboardFilters(EMPTY_DASHBOARD_SCOPE);setDashboardError('');setLatestPrismCollection(null);setLegacyBatch(null);setLegacyError('');setAggregateAudit(null);setSearchAudit(null);setSearchAuditError('');setRecoveryMessage('');setAnalyticsFrom('');setAnalyticsTo('');setAnalyticsKeyword('');setAppliedKeyword('');setEvidenceError('');setEvidenceLoading(true);
  try{
   const results=await Promise.allSettled([
    base44.functions.invoke('socialListening',{action:'campaignEvidence',id:c.id,data:{}}),
    base44.functions.invoke('socialListening',{action:'campaignDashboard',id:c.id,data:{}}),
    base44.functions.invoke('socialListening',{action:'campaignDiscoverLastRunDiagnostics',id:c.id,data:{}})
   ]);
   if(results[0].status==='fulfilled')setEvidence(results[0].value.data.evidence||[]);
   else setEvidenceError(results[0].reason?.response?.data?.detail||results[0].reason?.message||'Unable to load evidence');
   if(requestId!==dashboardRequestId.current)return;
   if(results[1].status==='fulfilled'&&publishDashboard(results[1].value.data,EMPTY_DASHBOARD_SCOPE,c.id)){}
   else setDashboardError(results[1].status==='fulfilled'?'Dashboard totals and channel counts disagree. No inconsistent statistics were displayed.':results[1].reason?.response?.data?.detail||results[1].reason?.message||'Dashboard request failed');
   if(results[2].status==='fulfilled'){setLatestPrismCollection(results[2].value.data.last_run||null);setLegacyBatch(results[2].value.data.legacy_batch||null)}
  }finally{setEvidenceLoading(false)}
 }
 function exportEvidenceCsv(){
  if(!selected||!evidence.length)return;
  const fields=['id','platform','content_type','published_at','author_name','text_content','canonical_url','review_state','sentiment','engagement_total','views','likes','comments','shares'];
  const escape=v=>'"'+String(v??'').replace(/^[=+@-]/,'\t$&').replace(/"/g,'""')+'"';
  const content=[fields.join(','),...evidence.map(x=>fields.map(k=>escape(x[k])).join(','))].join('\r\n');
  const blob=new Blob(['\uFEFF'+content],{type:'text/csv;charset=utf-8'});
  const url=URL.createObjectURL(blob);const link=document.createElement('a');
  link.href=url;link.download='bawaslu-project-'+selected.id+'-evidence.csv';link.click();
  URL.revokeObjectURL(url);
 }
 async function openChartDate(day){
  if(!selected||!day)return;
  setChartDay({date:day,loading:true,posts:[],error:'',truncated:false,total:0});
  try{
   const response=await base44.functions.invoke('socialListening',{action:'campaignDateTopPosts',id:selected.id,data:{date:day,keyword:appliedKeyword}});
   setChartDay({date:day,loading:false,posts:response.data.evidence||[],total:response.data.total||0,
                truncated:Boolean(response.data.truncated),error:''});
  }catch(e){setChartDay({date:day,loading:false,posts:[],error:e.response?.data?.detail||e.message||'Could not load posts',total:0,truncated:false})}
 }
 async function previewSingle(item,reanalysis=false){
  if(!selected||singleBusy)return;
  setSingleBusy(true);setSingleNotice('');setSinglePreview(null);setSingleResult(null);
  try{const r=await base44.functions.invoke('socialListening',{action:reanalysis?'campaignSingleReanalysisPreview':'campaignSingleAssessmentPreview',id:selected.id,data:{result_id:item.id}});setSinglePreview(r.data)}
  catch(e){setSingleNotice(e.response?.data?.detail||e.message||'Preview unavailable')}
  finally{setSingleBusy(false)}
 }
 // Collected Posts rows cannot tell from the feed whether a post already has a saved
 // relevance assessment, so fall back to the versioned reanalysis preview when the
 // backend reports one. Both paths still need the officer's explicit cost confirmation.
 async function previewSingleAuto(item){
  if(!selected||singleBusy)return;
  setSingleBusy(true);setSingleNotice('');setSinglePreview(null);setSingleResult(null);
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignSingleAssessmentPreview',id:selected.id,data:{result_id:item.id}});setSinglePreview(r.data)}
  catch(e){
   const detail=e.response?.data?.detail||e.message||'';
   if(/already assessed/i.test(detail)){
    try{const r=await base44.functions.invoke('socialListening',{action:'campaignSingleReanalysisPreview',id:selected.id,data:{result_id:item.id}});setSinglePreview(r.data)}
    catch(err){setSingleNotice(err.response?.data?.detail||err.message||'Preview unavailable')}
   }else setSingleNotice(detail||'Preview unavailable');
  }finally{setSingleBusy(false)}
 }
 // One post's paid run: queue it, then read back the saved assessment. Shared by
 // the single-post confirmation and the manual multi-post selection.
 async function runOneAssessment(item){
  const resultId=String(item.result_id);
  let baselineVersion=null;
  try{
   const before=await base44.functions.invoke('socialListening',{action:'campaignEvidenceById',id:selected.id,data:{result_id:resultId}});
   baselineVersion=before.data?.post?.assessment?.assessment_version??null;
  }catch(e){baselineVersion=null}
  try{
   await base44.functions.invoke('socialListening',{action:item.reanalysis?'campaignSingleReanalysisStart':'campaignSingleAssessmentStart',id:selected.id,data:{result_id:resultId,confirm_ai_cost:true}});
  }catch(e){return {result_id:resultId,state:'FAILED',message:e.response?.data?.detail||e.message||'Start failed'}}
  // Temporary preview aid: show the saved assessment here instead of sending
  // the officer to the Intelligence Inbox. Read-only polling. A first analysis
  // also runs the framework screening stage, which took ~2 minutes end to end,
  // so the window covers the main assessment plus two screening attempts.
  const deadline=Date.now()+300000;
  while(Date.now()<deadline){
   await new Promise(r=>setTimeout(r,2500));
   let post=null;
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignEvidenceById',id:selected.id,data:{result_id:resultId}});post=r.data?.post||null}
   catch(e){continue}
   const saved=post?.assessment;
   if(saved?.job_state==='FAILED')return {result_id:resultId,state:'FAILED',message:saved.job_error||'Assessment failed'};
   if(post?.assessment_status==='ASSESSED'&&saved?.relevance_label&&saved.assessment_version!==baselineVersion)return {result_id:resultId,state:'DONE',assessment:{...saved,result_id:resultId}};
  }
  return {result_id:resultId,state:'STILL_PROCESSING',message:'Still processing. Check the post again shortly.'};
 }
 async function startSingle(){
  if(!selected||!singlePreview||singleBusy)return;
  if(!window.confirm('Confirm '+(singlePreview.estimated_ai_requests||1)+' billable AI request(s) for post #'+singlePreview.result_id+'? SocialCrawl credits: 0.'))return;
  const preview=singlePreview;
  setSingleBusy(true);setSingleNotice('');setSingleResult(null);setSinglePreview(null);
  setSingleNotice('Assessment running for post #'+preview.result_id+'…');
  const outcome=await runOneAssessment(preview);
  if(outcome.state==='DONE'){setSingleResult(outcome.assessment);setAuthorRefreshKey(v=>v+1);setSingleNotice('')}
  else if(outcome.state==='FAILED')setSingleNotice('Assessment failed for post #'+outcome.result_id+(outcome.message?': '+outcome.message:'.'));
  else setSingleNotice(outcome.message);
  setSingleBusy(false);
 }
 // Manual multi-post selection: preview every chosen post (no AI call), then run
 // them one after another so a small test batch never fires all at once.
 async function previewSelectedPosts(posts){
  if(!selected||singleBusy||!posts?.length)return;
  setSingleBusy(true);setSingleNotice('');setSingleResult(null);setSinglePreview(null);setSelectionResults(null);setSelectionPreview(null);
  try{
   const items=[];
   for(const post of posts){
    try{
     const r=await base44.functions.invoke('socialListening',{action:'campaignSingleAssessmentPreview',id:selected.id,data:{result_id:post.id}});
     items.push({...r.data,error:''});
    }catch(e){
     const detail=e.response?.data?.detail||e.message||'';
     if(/already assessed/i.test(detail)){
      try{const r=await base44.functions.invoke('socialListening',{action:'campaignSingleReanalysisPreview',id:selected.id,data:{result_id:post.id}});items.push({...r.data,error:''})}
      catch(err){items.push({result_id:String(post.id),error:err.response?.data?.detail||err.message||'Preview unavailable'})}
     }else items.push({result_id:String(post.id),error:detail||'Preview unavailable'});
    }
   }
   setSelectionPreview(items);
  }finally{setSingleBusy(false)}
 }
 async function startSelectedPosts(){
  if(!selected||!selectionPreview||singleBusy)return;
  const items=selectionPreview.filter(item=>!item.error);
  if(!items.length)return;
  const requests=items.reduce((n,item)=>n+Number(item.estimated_ai_requests||1),0);
  if(!window.confirm('Confirm '+requests+' billable AI request(s) for '+items.length+' selected post'+(items.length===1?'':'s')+'? SocialCrawl credits: 0.'))return;
  setSelectionPreview(null);setSingleBusy(true);setSelectionNotice('');
  setSelectionResults(items.map(item=>({result_id:String(item.result_id),state:'RUNNING'})));
  for(const item of items){
   const outcome=await runOneAssessment(item);
   setSelectionResults(rows=>rows.map(row=>String(row.result_id)===String(item.result_id)?{...row,state:outcome.state,assessment:outcome.assessment,message:outcome.message}:row));
  }
  setSelectionNotice('Assessment finished for the selected posts. Review each saved result below.');
  setAuthorRefreshKey(v=>v+1);
  setSingleBusy(false);
 }
 async function previewMediaCapability(){
  if(!selected||mediaPreviewBusy)return;
  setMediaPreviewBusy(true);setMediaPreview(null);setMediaPreviewError('');
  try{
   const response=await base44.functions.invoke('socialListening',{action:'campaignMediaCapabilityPreview',id:selected.id,data:{}});
   setMediaPreview(response.data);
  }catch(e){setMediaPreviewError(e.response?.data?.detail||e.message||'Preview unavailable')}
  finally{setMediaPreviewBusy(false)}
 }
 async function recoverAuthors(apply=false){
  if(!selected||authorRecoveryBusy)return;
  if(apply&&!authorRecoveryPreview)return;
  setAuthorRecoveryBusy(true);setAuthorRecoveryNotice('');
  try{
   const r=await base44.functions.invoke('socialListening',{
    action:apply?'campaignAuthorRecoveryApply':'campaignAuthorRecoveryPreview',
    id:selected.id,data:apply?{confirm_saved_metadata_only:true}:{}
   });
   const report=r.data||{};
   setAuthorRecoveryPreview(report);
   setAuthorRecoveryNotice(apply
    ?'Recovered '+report.recovered+' saved author labels; '+report.unresolved+' remain unavailable. No provider credits used.'
    :'From '+report.scanned+' stored posts: '+report.already_named+' already named, '+report.recoverable+' safely recoverable, '+report.unresolved+' unavailable in saved metadata.');
   if(apply){
    const latest=await base44.functions.invoke('socialListening',{action:'campaignEvidence',id:selected.id,data:{}});
    setEvidence(latest.data.evidence||[]);
    setAuthorRefreshKey(k=>k+1);
   }
  }catch(e){setAuthorRecoveryNotice(e.response?.data?.detail||e.message||'Could not check saved authors')}
  finally{setAuthorRecoveryBusy(false)}
 }
 async function recoverThumbnails(){
  if(!selected||thumbnailRecoveryBusy)return;
  setThumbnailRecoveryBusy(true);setThumbnailRecoveryMessage('');
  try{
   const response=await base44.functions.invoke('socialListening',{action:'campaignThumbnailRecovery',id:selected.id,data:{}});
   const result=response.data;
   setThumbnailRecoveryMessage(result.recovered+' images saved; '+result.unavailable+' unavailable; '+result.already_saved+' already stored. Reasons: '+(Object.entries(result.failure_reasons||{}).map(([name,count])=>name.replaceAll('_',' ')+': '+count).join(', ')||'none')+'.'+(' Metadata: '+(result.source_metadata?.with_thumbnail_field||0)+' records with stored thumbnail field, '+(result.source_metadata?.without_thumbnail_field||0)+' without. Platforms: '+Object.entries(result.source_metadata?.platforms_checked||{}).map(([k,v])=>k+' '+v).join(', ')+'. Shapes: '+Object.entries(result.source_metadata?.payload_shapes||{}).map(([k,v])=>k+' ('+v+')').join(', ')+'. Post fields: '+(Object.keys(result.source_metadata?.post_fields||{}).join(', ')||'none')+'. Media fields: '+(Object.keys(result.source_metadata?.post_media_fields||{}).join(', ')||'none')+'.' )+(result.remaining?' Additional records not checked.':''));
   const latest=await base44.functions.invoke('socialListening',{action:'campaignEvidence',id:selected.id,data:{}});
   setEvidence(latest.data.evidence||[]);
  }catch(e){setThumbnailRecoveryMessage(e.response?.data?.detail||e.message||'Recovery unavailable')}
  finally{setThumbnailRecoveryBusy(false)}
 }
 async function previewManualCrawl(){
  if(!selected)return;setManualBusy(true);setManualPreview(null);setManualNotice('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignManualPreflight',id:selected.id,data:{everywhere_query:everywhereQuery}});setManualPreview(r.data);setManualDuplicate(false)}
  catch(e){setManualNotice(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{setManualBusy(false)}
 }
 async function executeManualCrawl(){
  if(!selected||!manualPreview?.can_run)return;
  if(manualPreview.prior_collection_ack_required&&!window.confirm('The previous collection may have an uncertain charge. Review its status before requesting another paid crawl. Continue?'))return;
  setManualBusy(true);setManualNotice('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignManualRun',id:selected.id,data:{confirm_cost:true,confirmed_credits:manualPreview.estimated_credits,acknowledge_duplicate:manualDuplicate,acknowledge_prior_collection:!!manualPreview.prior_collection_ack_required,everywhere_query:manualPreview.query,confirmed_query:manualPreview.query}});
   setManualPreview(null);setManualNotice('Completed: '+r.data.result_count+' new results, '+r.data.linked_evidence+' linked project evidence. Actual credits: '+r.data.credits_used+'.');
   await refresh();await viewEvidence(selected);
  }catch(e){setManualNotice(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{setManualBusy(false)}
 }
 async function refreshSentimentViews(){
  if(!selected)return;
  const projectId=String(selected.id),scope={...dashboardFilters};
  const requestId=++dashboardRequestId.current;
  const [d,e]=await Promise.all([
    base44.functions.invoke('socialListening',{action:'campaignDashboard',id:projectId,data:scope}),
    base44.functions.invoke('socialListening',{action:'campaignEvidence',id:projectId,data:{keyword:scope.keyword}})
  ]);
  if(requestId!==dashboardRequestId.current)return;
  if(String(d.data?.campaign_id)===projectId&&dashboardIsConsistent(d.data,scope)){
   publishDashboard(d.data,scope,projectId);setEvidence(e.data.evidence||[]);
  }else setDashboardError('Saved sentiment refresh did not match the active project filters. Previously verified statistics are preserved.');
 }
 async function checkBatch(){
  if(!selected)return;
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignSentimentBatchPreview',id:selected.id,data:{sample_limit:sentimentBatchSize}});setBatchPreview(r.data);setAiError('')}
  catch(e){setAiError(e.response?.data?.detail||e.message)}
 }
 async function runBatch(){
  if(!selected||aiBusy||!batchPreview?.estimated_ai_calls)return;
  if(!window.confirm('Process '+batchPreview.estimated_ai_calls+' posts? OpenAI API charges may apply; exact monetary cost is unknown.'))return;
  setAiBusy(true);setAiError('');let completed=0;
  for(const result_id of batchPreview.selected_ids){
   try{const r=await base44.functions.invoke('socialListening',{action:'campaignSentimentClassify',id:selected.id,data:{result_id,confirm_ai_cost:true,retry_unclassified:true}});completed++;
      setEvidence(old=>old.map(x=>x.id===result_id?{...x,sentiment:r.data.sentiment,sentiment_details:{confidence:r.data.confidence,explanation:r.data.explanation,model:r.data.model}}:x))}
   catch(e){setAiError('Batch stopped: '+(e.response?.data?.detail||e.message));break}
  }
  setBatchNotice(completed+' post(s) processed. The project chart reflects saved labels.');
  setBatchPreview(null);
  if(completed){try{await refreshSentimentViews()}catch(e){setAiError('Analysis was saved but refresh failed: '+(e.response?.data?.detail||e.message))}}
  setAiBusy(false);
 }
 async function analyzeAllCampaignSentiment(){
  if(!selected||aiBusy)return;
  let preview;
  try{
    preview=(await base44.functions.invoke('socialListening',{
      action:'campaignSentimentBatchPreview',id:selected.id,
      data:{sample_limit:20,all_remaining:true,retry_unclassified:true}})).data;
  }catch(e){setAiError('Unable to inspect project: '+(e.response?.data?.detail||e.message));return}
  const ids=preview.selected_ids||[];
  if(!ids.length){setBatchNotice('No eligible posts with source text in this project.');return}
  if(!window.confirm('Analyze '+ids.length+' project posts with missing or Unclassified sentiment using OpenAI? Estimated '+ids.length+' billable API requests. '+(preview.missing_text||0)+' posts without text cannot be assessed. Every result is saved as a new assessment version. Continue?'))return;
  setAiBusy(true);setAiError('');
  let processed=0,classified=0,uncertain=0,failed=0;
  for(const result_id of ids){
    try{
      const response=await base44.functions.invoke('socialListening',{
        action:'campaignSentimentClassify',id:selected.id,
        data:{result_id,confirm_ai_cost:true}});
      processed++;
      if(String(response.data.sentiment).toUpperCase()==='UNCLASSIFIED')uncertain++;else classified++;
      setBatchNotice('OpenAI all-post analysis: '+processed+' / '+ids.length+' processed; '+classified+' classified, '+uncertain+' uncertain.');
    }catch(e){
      failed++;
      setAiError('Analysis stopped at '+processed+' / '+ids.length+' posts: '+(e.response?.data?.detail||e.message)+'. Previously processed assessments were saved.');
      break;
    }
  }
  setBatchPreview(null);
  setBatchNotice('All-post AI analysis: '+processed+'/'+ids.length+' attempted; '+classified+' assigned Positive/Neutral/Negative, '+uncertain+' uncertain, '+failed+' failed. Existing assessments remain in history.');
  try{await refreshSentimentViews()}catch(e){setAiError('Analysis saved, refresh failed: '+(e.response?.data?.detail||e.message))}
  setAiBusy(false);
 }
 async function classifyNextPost(){
  if(!selected||aiBusy)return;
  const item=evidence.find(x=>(!x.sentiment||x.sentiment==='Unclassified')&&!x.sentiment_details?.status);
  if(!item){setAiError('No unclassified post available in the loaded evidence.');return}
  if(!window.confirm('Analyze one post with AI? OpenAI API usage may incur a charge.'))return;
  setAiBusy(true);setAiError('');
  try{
   const res=await base44.functions.invoke('socialListening',{action:'campaignSentimentClassify',id:selected.id,data:{result_id:item.id,confirm_ai_cost:true}});
   setEvidence(old=>old.map(x=>x.id===item.id?{...x,sentiment:res.data.sentiment,
     sentiment_details:{confidence:res.data.confidence,explanation:res.data.explanation,
       model:res.data.model,status:res.data.sentiment==='Unclassified'?'ASSESSED_UNCLASSIFIED':'CLASSIFIED'}}:x));
   await refreshSentimentViews();
  }catch(e){setAiError(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{setAiBusy(false)}
 }
 async function applyProjectFilters(next){
  if(!selected)return;
  const params={...emptyDashboardFilters(),...next,keyword:String(next.keyword||'').trim(),publisher:String(next.publisher||'').trim()};
  desiredDashboardScopeRef.current={...params};
  setDesiredDashboardFilters({...params});
  if(params.date_from&&params.date_to&&params.date_from>params.date_to){setDashboardError('Start date must not be after end date.');return}
  const requestId=++dashboardRequestId.current;
  setAnalyticsBusy(true);setDashboardError('');
  try{
   const response=await base44.functions.invoke('socialListening',{action:'campaignDashboard',id:selected.id,data:params});
   if(requestId!==dashboardRequestId.current)return;
   if(String(response.data?.campaign_id)!==String(selected.id))throw Error('Filtered dashboard did not match the current project.');
   if(!dashboardIsConsistent(response.data,params))throw Error('Filtered dashboard response was inconsistent with the requested scope. No unverified figures were displayed.');
   if(!publishDashboard(response.data,params,selected.id))throw Error('Dashboard response did not match the selected scope.');setAppliedKeyword(params.keyword);
   setAnalyticsFrom(params.date_from);setAnalyticsTo(params.date_to);setAnalyticsKeyword(params.keyword);
   setChartDay(null);
  }catch(e){if(requestId===dashboardRequestId.current){
   setDashboardError('The selected filters were not applied. Showing the previous confirmed dataset. '+(e.response?.data?.detail||e.response?.data?.error||e.message||'Request failed.'));
   // The old snapshot remains retained but hidden; never pretend it matches the selected filters.
  }}
  finally{if(requestId===dashboardRequestId.current)setAnalyticsBusy(false)}
 }
 async function applyAnalyticsDates(){
  return applyProjectFilters({...dashboardFilters,date_from:analyticsFrom,date_to:analyticsTo,keyword:analyticsKeyword});
 }
 const [creditEstimate,setCreditEstimate]=useState(null),[estimating,setEstimating]=useState(false),[estimateError,setEstimateError]=useState('');
 const previewRequestId=useRef(0);
 const clearEstimate=()=>{previewRequestId.current+=1;setCreditEstimate(null);setEstimateError('');setEstimating(false)};
 async function checkCredits(){
  const requestId=++previewRequestId.current;
  setEstimating(true);setEstimateError('');setCreditEstimate(null);
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignCostPreview',data:{
     ...form,primary_keywords:form.primary_keywords,
     secondary_keywords:form.secondary_keywords,excluded_keywords:form.excluded_keywords
   }});
   if(requestId===previewRequestId.current)setCreditEstimate(r.data);
  }catch(e){if(requestId===previewRequestId.current)setEstimateError(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{if(requestId===previewRequestId.current)setEstimating(false)}
 }

 const set=(key,value)=>{clearEstimate();setForm(x=>({...x,[key]:value}))};
 const booleanFormError=form.search_mode==='BOOLEAN'&&form.boolean_query.trim()
   ?(()=>{try{compileBooleanProjectSearch(form.boolean_query);return ''}catch(error){return error.message}})()
   :'';

 async function refresh(){
  try{
   const r=await base44.functions.invoke('socialListening',{action:'listCampaigns',data:{}});
   setCampaigns(r.data.campaigns||[]);setError('');
  }catch(e){setError(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{setLoading(false)}
 }
 useEffect(()=>{if(campaignId||candidateCollection)return;let active=true;base44.functions.invoke('registry',{action:'list',data:{}}).then(r=>{if(active)setTrackedCount((r.data.items||[]).filter(x=>String(x.type||'').toLowerCase()==='candidate'&&x.status==='Active').length)}).catch(()=>{if(active)setTrackedCount(null)});return ()=>{active=false}},[campaignId,!!candidateCollection]);
 useEffect(()=>{if(candidateCollection)return;if(!campaignId){refresh();return}let active=true;setLoading(true);base44.functions.invoke('socialListening',{action:'getCampaign',id:campaignId,data:{}}).then(r=>{if(active)viewEvidence(r.data.campaign)}).catch(e=>{if(active)setError(e.response?.data?.detail||e.response?.data?.error||e.message)}).finally(()=>{if(active)setLoading(false)});return ()=>{active=false}},[campaignId,!!candidateCollection]);
 function newCampaign(mode='KEYWORDS'){setWizardStep(0);resetKeywordPreview();clearEstimate();setForm({...initial,search_mode:mode==='BOOLEAN'?'BOOLEAN':'KEYWORDS',platforms:[...campaignPlatforms]});setEditing(null);setCreating(true);setSelected(null);setError('');setNotice('')}
 // Open the existing setup wizard from the global Add Monitoring menu.
 useEffect(()=>{
  if(campaignId||candidateCollection||creationParams.get('create')!=='1')return;
  newCampaign();
  setCreationParams(previous=>{const next=new URLSearchParams(previous);next.delete('create');return next},{replace:true});
 },[campaignId,candidateCollection,creationParams.get('create'),setCreationParams]);
 function editCampaign(c){
  setWizardStep(0);resetKeywordPreview();clearEstimate();setForm({name:c.name,description:c.description||'',
   search_mode:c.search_mode||'KEYWORDS',boolean_query:c.boolean_query||'',
   primary_keywords:[...(c.primary_keywords||[])],
   secondary_keywords:[...(c.secondary_keywords||[])],
   excluded_keywords:[...(c.excluded_keywords||[])],
   platforms:[...(c.platforms||campaignPlatforms)],language:c.language||'',date_from:c.date_from||'',date_to:c.date_to||'',
   interval_minutes:c.interval_minutes||120});
  setEditing(c);setCreating(true);setSelected(null);setError('');setNotice('');
 }
 async function save(e){
  e.preventDefault();
  if(!form.name.trim()){setWizardStep(0);setError('Project name is required.');return;}
  if(form.search_mode==='BOOLEAN'?(!form.boolean_query.trim()||Boolean(booleanFormError)):!form.primary_keywords.length){
   setWizardStep(1);setError('Complete the search terms and check Boolean syntax before saving.');return;
  }
  if(form.date_from&&form.date_to&&form.date_from>form.date_to){
   setWizardStep(1);setError('Start date must not be later than end date.');return;
  }
  if(!form.platforms.length){setWizardStep(1);setError('Monitoring source coverage is missing.');return;}
  setSaving(true);setError('');setNotice('');
  // Preserve existing hidden settings; only send explicitly changed fields.
  const fields=['name','description','search_mode','boolean_query','primary_keywords','secondary_keywords','excluded_keywords','language','date_from','date_to'];
  const editableFields=editing?.candidate_project?fields.filter(key=>!['description','search_mode','boolean_query','primary_keywords','secondary_keywords','excluded_keywords'].includes(key)):fields;
  const data=editing
   ? Object.fromEntries(editableFields.filter(key=>JSON.stringify(form[key])!==JSON.stringify(editing[key]??(Array.isArray(form[key])?[]:''))).map(key=>[key,form[key]]))
   : {...form};
  try{
   if(editing&&!Object.keys(data).length){
    setNotice('No project changes to save.');if(campaignId&&editing){setSelected(editing);setCampaignSection('settings')}setCreating(false);setEditing(null);return;
   }
   const action=editing?'updateCampaign':'createCampaign';
   const saved=await base44.functions.invoke('socialListening',{action,id:editing?.id,data});
   await refresh();
   setNotice('Project saved. No paid collection has started.');
   if(editing&&campaignId&&String(editing.id)===String(campaignId)){
    // Keep the in-place Project Settings view open instead of blanking a detail route.
    setSelected(saved.data?.campaign||editing);
    setCampaignSection('settings');
   }else setSelected(null);
   setCreating(false);setEditing(null);
   if(!editing&&saved.data?.campaign?.id)await checkDiscover(saved.data.campaign);
  }catch(e){setError(e.response?.data?.detail||e.response?.data?.error||e.message||'Project save failed')}
  finally{setSaving(false)}
 }
 function openRemoveCampaign(c){setRemovingCampaign(c);setRemoveTyped('');setRemoveError('')}
 async function removeCampaign(){
  const c=removingCampaign;
  if(!c||saving)return;
  if(removeTyped!==c.name){setRemoveError('Type the exact project name to confirm.');return}
  setSaving(true);setRemoveError('');setError('');setNotice('');
  try{
   await base44.functions.invoke('socialListening',{action:'deleteCampaign',id:c.id,data:{confirm_name:removeTyped}});
   await refresh();
   setRemovingCampaign(null);setRemoveTyped('');setRemoveError('');
   setNotice('Project removed. Shared source records and assessment history were preserved.');
  }catch(e){setRemoveError(e.response?.data?.detail||e.response?.data?.error||e.message||'Project removal failed')}
  finally{setSaving(false)}
 }
 async function pause(c){
  if(c.status==='PAUSED')return;
  setSaving(true);setError('');
  try{
   await base44.functions.invoke('socialListening',{action:'updateCampaign',id:c.id,data:{status:'PAUSED'}});
   await refresh();setNotice('Project paused');
   if(campaignId&&String(c.id)===String(campaignId))setSelected(prev=>prev&&String(prev.id)===String(c.id)?{...prev,status:'PAUSED'}:prev);
  }catch(e){setError(e.response?.data?.detail||e.response?.data?.error||e.message)}
  finally{setSaving(false)}
 }
 async function resumeProject(c){
  if(c.status!=='PAUSED'||saving)return;
  setSaving(true);setError('');
  try{await base44.functions.invoke('socialListening',{action:'updateCampaign',id:c.id,data:{status:'DRAFT'}});await refresh();setNotice('Project resumed for manual collection. No crawl started.');
   if(campaignId&&String(c.id)===String(campaignId))setSelected(prev=>prev&&String(prev.id)===String(c.id)?{...prev,status:'DRAFT'}:prev);}
  catch(e){setError(e.response?.data?.detail||e.response?.data?.error||e.message)}finally{setSaving(false)}
 }
 const visible=displayCampaigns.filter(x=>(statusFilter==='all'||(statusFilter==='ACTIVE'?x.status!=='DRAFT'&&x.status!=='PAUSED':x.status===statusFilter))&&(x.name+' '+x.description+' '+(x.primary_keywords||[]).join(' ')+' '+(x.boolean_query||'')).toLowerCase().includes(query.toLowerCase()));
 const collectionDialog=discoverCampaign&&collectionDialogOpen&&<AssessmentProgressDialog
  title={(candidateCollection?'Collect Latest Mentions · ':'Activate · ')+discoverCampaign.name}
  preview={discoverPreview} run={shownDiscoverRun} error={discoverError} loading={discoverBusy} previewLoading={discoverPreviewBusy}

  onConfirm={launchDiscover} onReuse={reuseDiscover} onRefresh={()=>refreshDiscover()}
  showDeveloperTools={developerTools}
  candidateCollectionMode={Boolean(candidateCollection)}
  onCollectionOptions={options=>checkDiscover(discoverCampaign,options)}
  onResume={()=>resumeAssessment(discoverRun,discoverCampaign)}
  onClose={()=>{
    if(discoverRun?.run_id&&discoverRun?.status!=='FAILED'&&!collectionFinished(discoverRun)){
     // Both workspaces minimize the same progress popup; read-only polling
     // continues in-page with no additional SocialCrawl credits.
     setCollectionDialogOpen(false);
     return;
    }
    const terminal=collectionFinished(shownDiscoverRun)||shownDiscoverRun?.status==='FAILED';
    if(terminal){
     window.localStorage.removeItem('bawaslu-active-discover-run');setActivationSaved(null);
    }
    finalCollectionRef.current=null;
    setSettledDiscoverRun(null);
    setDiscoverCampaign(null);setDiscoverPreview(null);setDiscoverRun(null);setDiscoverError('');
    setCollectionDialogOpen(false);
    // Refresh saved candidate posts after dismissal; the callback remounts
    // the panel, and must not hide the confirmed final checkpoint early.
    if(terminal&&candidateCollection)onCandidateCollected?.();
  }}
  booleanExpression={discoverCampaign.search_mode==='BOOLEAN'?discoverCampaign.boolean_query:''}
 />;
 if(candidateCollection)return <div className="space-y-3" aria-label="Candidate collection controls">
  {notice&&<p role="status" className="text-sm text-green-700">{notice}</p>}
  <div className="flex flex-wrap items-center gap-3">
   <button type="button" className="intel-button" data-testid="collect-latest-candidate-mentions"
    disabled={discoverBusy||discoverPreviewBusy||candidateCollection.state!=='READY'||(discoverRun&&['QUEUED','RUNNING'].includes(discoverRun.status))}
    onClick={()=>checkDiscover(candidateCollection.project)}>Collect Latest Mentions</button>
   <span className="text-xs text-slate-600">Review the credit limit before collecting. No automatic AI assessment.</span>
  </div>
  {discoverRun?.run_id&&!collectionDialogOpen&&<div className="space-y-3 rounded-xl border border-[#e2ced0] bg-white p-4" data-testid="candidate-listening-inline-progress">
   <div className="flex items-center justify-between gap-3"><strong className="text-sm text-[#19324a]">Candidate Listening collection progress</strong><button type="button" className="intel-ghost" onClick={()=>setCollectionDialogOpen(true)}>View live progress</button></div>
   <CollectionProgressPanel run={shownDiscoverRun} statusUnavailable={Boolean(discoverError)}/>
   {discoverError&&<p role="alert" className="text-xs text-amber-800">{discoverError}</p>}
  </div>}
  {collectionDialog}
 </div>;
 return <section className="v10-campaign v18-app space-y-5" aria-label="Monitoring projects">
  {campaignId&&<style>{`.v10-campaign .intel-card {border-radius:13px}`}</style>}

  {!campaignId&&<header className="flex flex-wrap items-start justify-between gap-4">
    <div><p className="text-[11px] font-extrabold uppercase tracking-[.13em] text-[#6d8994]">Monitoring &amp; Collection</p>
    <h1 className="mt-1 text-[27px] font-bold tracking-tight text-[#152c47]">Social Listening</h1>
    <p className="mt-1 text-sm text-[#60768c]">Monitor topics and public conversations.</p></div>
    {!campaignId&&<button type="button" className="rounded-xl border border-[#a52a2f] bg-[#a52a2f] px-5 py-3 text-sm font-semibold text-white hover:bg-[#801b24]" onClick={newCampaign}>＋ Create project</button>}
  </header>}
  {!campaignId&&<MonitoringTabs active={selected?.candidate_project?'watchlist':'projects'}/>}
  {developerTools&&<Dev1ToolsToggle tools={tools}/>}
  {!campaignId&&!creating&&!window.__BAWASLU_DEMO_REPLICA__&&<details className="v18-help"><summary>New to monitoring? View setup guidance</summary><MonitoringGuide onCreateProject={()=>newCampaign()}/></details>}
  {!creating&&error&&<p role="alert" className="intel-card p-3 text-red-700">{error}</p>}
  {notice&&<p role="status" className="intel-card p-3 text-green-700">{notice}</p>}
  {creating&&<section className="v18-wizard-shell" aria-label="Project setup wizard">
   <div className="v18-wizard-heading">
    <div><span className="v18-detail-kicker">PROJECT SETUP</span><h2>{editing?'Edit monitoring project':'Create a monitoring project'}</h2>
     <p>Follow the three steps to set up monitoring. Saving never starts a paid search.</p></div>
    <button type="button" aria-label="Close project editor" className="intel-ghost" disabled={saving} onClick={()=>setCreating(false)}>Close ×</button>
   </div>
   <form noValidate className="v18-wizard-layout" onSubmit={e=>{if(wizardStep!==2){e.preventDefault();setError('Please complete the wizard and review before saving.');return}save(e)}} aria-label="Project editor">
    <aside className="v18-wizard-steps" aria-label="Project setup steps">
     {['Monitoring objective','Search and scope','Review and save'].map((label,i)=><div key={label} className={'v18-wizard-step '+(wizardStep===i?'is-active':wizardStep>i?'is-done':'')}>
      <span>{wizardStep>i?'✓':i+1}</span><div><strong>{label}</strong><small>{wizardStep===i?'Current step':wizardStep>i?'Completed':'Upcoming'}</small></div>
     </div>)}
    </aside>
    <div className="v18-wizard-panel">
     {wizardStep===0&&<div className="v18-wizard-fields" data-testid="project-wizard-objective">
      <h3>What would you like to monitor?</h3><p className="v18-subtle">Give the project a clear name and choose how posts should be searched.</p>
      <label className="block text-sm font-medium">Project name *<input className="intel-input mt-2 w-full" placeholder="e.g. Election information monitoring" value={form.name} maxLength={255} required onChange={e=>set('name',e.target.value)}/></label>
      <label className="block text-sm font-medium">Description <textarea rows={3} className="intel-input mt-2 w-full" value={form.description} readOnly={!!editing?.candidate_project} onChange={e=>set('description',e.target.value)} placeholder="What should this project monitor?"/></label>
      <div className="v18-search-choice" data-testid="project-creation-search-modes">
       <h4>Search method</h4>
       <div className="grid gap-3 sm:grid-cols-2" role="group" aria-label="Project search type">
        <button type="button" aria-pressed={form.search_mode==='KEYWORDS'} aria-label="Simple Search (Keywords)" disabled={!!editing?.candidate_project} onClick={()=>set('search_mode','KEYWORDS')} className={'v18-choice '+(form.search_mode==='KEYWORDS'?'is-active':'')}><strong>Simple Search (Keywords)</strong><span>Use keywords and exclusions to find matching posts.</span></button>
        <button type="button" aria-pressed={form.search_mode==='BOOLEAN'} aria-label="Advanced Search (Boolean)" disabled={!!editing?.candidate_project} onClick={()=>set('search_mode','BOOLEAN')} className={'v18-choice '+(form.search_mode==='BOOLEAN'?'is-active':'')}><strong>Advanced Search (Boolean)</strong><span>Combine search terms with AND, OR and NOT.</span></button>
       </div>
      </div>
      <p className="v18-subtle">Existing Project permissions, historical evidence and saved collection settings are retained when editing.</p>
     </div>}
     {wizardStep===1&&<div className="v18-wizard-fields" data-testid="project-wizard-search">
      <div className="flex items-start justify-between gap-3 flex-wrap"><div><h3>Search terms and collection scope</h3><p className="v18-subtle">Define the search. No provider call will run until explicitly confirmed.</p></div>
       {!editing?.candidate_project&&<button type="button" className="intel-ghost text-xs" onClick={()=>set('search_mode',form.search_mode==='BOOLEAN'?'KEYWORDS':'BOOLEAN')}>{form.search_mode==='BOOLEAN'?'Switch to Standard Search':'Switch to Boolean Search'}</button>}
      </div>
      {form.search_mode==='BOOLEAN'?<div className="space-y-3">
       <BooleanQueryGuide onApply={value=>set('boolean_query',value)} currentExpression={form.boolean_query}/>
       <label className="block text-sm font-medium">Boolean expression *<textarea data-testid="project-boolean-expression" rows={4} className="intel-input mt-1 w-full font-mono text-sm" maxLength={512} value={form.boolean_query} onChange={e=>set('boolean_query',e.target.value)} placeholder={'"pemilu" AND ("informasi" OR "pengawasan")'}/></label>
       <p className="v18-subtle">AND, OR, NOT, quoted phrases and parentheses are supported. Provider coverage may vary.</p>
       {booleanFormError&&<p role="alert" className="text-xs text-red-700">{booleanFormError}</p>}
      </div>:<div className="space-y-3">
       <p className="v18-subtle">Primary terms define matching posts; secondary terms broaden context; excluded terms filter unwanted content.</p>
       {editing?.candidate_project?<div className="rounded border p-3 text-sm"><strong>Keywords owned by Watchlist</strong><p>{form.primary_keywords.join(', ')}</p><p className="v18-subtle">Update nicknames on the candidate profile and synchronize its linked project.</p></div>:<KeywordTags label="Main keywords" maxTags={120} required items={form.primary_keywords} onChange={tags=>set('primary_keywords',tags)} />}
       {!editing?.candidate_project&&<KeywordTags label="Secondary keywords" items={form.secondary_keywords} onChange={tags=>set('secondary_keywords',tags)} />}
       {!editing?.candidate_project&&<KeywordTags label="Excluded keywords" items={form.excluded_keywords} onChange={tags=>set('excluded_keywords',tags)}/>}
       {!editing?.candidate_project&&topicSuggestion(form.name,form.primary_keywords)&&<button type="button" className="intel-ghost text-xs" disabled={form.primary_keywords.length>=120} onClick={()=>set('primary_keywords',[...form.primary_keywords,topicSuggestion(form.name,form.primary_keywords)])}>Add project name as keyword: {form.name.trim()}</button>}
      </div>}
      <div className="v18-wizard-coverage" data-testid="automatic-platform-coverage"><strong>Platform coverage</strong><p>Automatic supported sources. Existing project coverage is preserved; there is no per-platform selector in this setup.</p></div>
      <label className="block text-sm font-medium">Start date (optional)<input className="intel-input mt-2" type="date" value={form.date_from} onChange={e=>set('date_from',e.target.value)}/></label>
      {editing&&form.search_mode==='KEYWORDS'&&(form.primary_keywords.length>120||form.secondary_keywords.length>30||form.excluded_keywords.length>30)&&<p className="text-xs text-amber-800">Legacy imported keywords are preserved when unchanged; editing term lists applies current limits.</p>}
     </div>}
     {wizardStep===2&&<div className="v18-wizard-fields" data-testid="project-wizard-review">
      <h3>Review your monitoring project</h3><p className="v18-subtle">Verify the saved configuration. Saving is free; collection requires an additional cost review.</p>
      <dl className="v18-wizard-review">
       {[['Project name',form.name||'Untitled'],['Description',form.description||'Not specified'],['Search method',form.search_mode==='BOOLEAN'?'Advanced Search (Boolean)':'Simple Search (Keywords)'],['Search terms',form.search_mode==='BOOLEAN'?form.boolean_query:form.primary_keywords.join(', ')],['Secondary terms',form.secondary_keywords.join(', ')||'None'],['Excluded terms',form.excluded_keywords.join(', ')||'None'],['Platform coverage','Automatic supported sources'],['Start date',form.date_from||'Not specified']].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value||'Not specified'}</dd></div>)}
      </dl><div className="v18-wizard-note"><strong>Collection is under your control</strong><p>Saving does not incur a provider charge. The existing collection-cost preview and confirmation remain mandatory.</p></div>
     </div>}
     {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
     <div className="v18-wizard-actions">
      <button type="button" className="intel-ghost" disabled={saving} onClick={()=>wizardStep===0?setCreating(false):(setWizardStep(n=>Math.max(0,n-1)),setError(''))}>{wizardStep===0?'Cancel':'Back'}</button>
      <span className="v18-subtle">Step {wizardStep+1} of 3</span>
      {wizardStep<2?<button key={'project-next-'+wizardStep} type="button" className="intel-button" onClick={()=>{
       if(wizardStep===0&&!form.name.trim()){setError('Project name is required.');return}
       if(wizardStep===1&&(form.search_mode==='BOOLEAN'?(!form.boolean_query.trim()||Boolean(booleanFormError)):!form.primary_keywords.length)){setError('Please provide valid search terms before continuing.');return}
       setError('');setWizardStep(n=>Math.min(2,n+1))
      }}>Continue →</button>:<button key="project-save" type="submit" data-testid="project-wizard-save" className="intel-button" disabled={saving}>{saving?'Saving…':editing?'Save changes':'Save project & review collection'}</button>}
     </div>
    </div>
   </form>
  </section>}
  {!campaignId&&!creating&&<section className="v18-directory" aria-label="Project directory">
    <div className="v18-intro">
     <div className="v18-intro-copy"><h2>Your monitoring workspace</h2>
      <p>Open a project to explore public conversations, collected evidence and trends. Existing search settings and saved posts are preserved.</p>
      <div className="v18-intro-facts">
       {[[summaryStats.campaigns,'Monitoring projects'],[summaryStats.posts,'Project-linked source posts'],[summaryStats.platforms??'—','Configured source platforms']].map(([value,label])=><span key={label} data-campaign-summary={label}>
        <strong data-i18n-exempt="true" aria-live="polite">{loading?'—':typeof value==='number'?value.toLocaleString():value}</strong>{label}
       </span>)}
      </div>
     </div>
    </div>
    {window.__BAWASLU_DEMO_REPLICA__?<DemoSocialListeningStats/>:null}
    <div className="v18-entry-head"><div><h2>Monitoring projects</h2><p>{visible.length} {visible.length===1?'project':'projects'} available</p></div></div>
    <div className="v18-entry-toolbar">
     <label className="v18-search-label"><span aria-hidden="true">⌕</span><input type="search" aria-label="Search projects" placeholder="Search projects" value={query} onChange={e=>setQuery(e.target.value)}/></label>
     <select aria-label="Project status" value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}>
      <option value="all">All statuses</option><option value="ACTIVE">Active</option><option value="DRAFT">Draft</option><option value="PAUSED">Paused</option>
     </select>
     <div className="v18-view-toggle" role="group" aria-label="Project display mode">
      <button type="button" aria-pressed={directoryView==='grid'} onClick={()=>setDirectoryView('grid')}>Grid</button>
      <button type="button" aria-pressed={directoryView==='list'} onClick={()=>setDirectoryView('list')}>List</button>
     </div>
    </div>
    {loading?<p className="v18-empty">Loading projects…</p>:<div className={'v18-project-shelf '+(directoryView==='list'?'v18-project-shelf-list':'')}>
     {visible.map(c=><article key={c.id} className="v18-project-card">
      <div className="v18-project-cover">
       <div className="v18-project-cover-words v18-cover-art" aria-label="Project graphic; not collected evidence">
        <span>{c.search_mode==='BOOLEAN'?'Boolean Search':'Standard Search'}</span><strong>{c.name}</strong>
        <i className="v18-cover-ring v18-cover-ring-one" aria-hidden="true"/><i className="v18-cover-ring v18-cover-ring-two" aria-hidden="true"/>
       </div>
        <BannerArtwork kind="project" id={c.id} label={c.name} asset={bannerAssets['project:'+c.id]} canEdit={canEditProjectBanner(c)} onSaved={onBannerSaved} onRemoved={onBannerRemoved}/>
       <span className={'v18-status '+(c.status==='PAUSED'?'v18-status-muted':'v18-status-ready')}>{displayStatus(c.status)}</span>
      </div>
      <div className="v18-project-content">
       <h3>{c.name}</h3>{c.candidate_project&&<span className="v18-subtle">Candidate Monitoring Project</span>}
       <p className="v18-project-description">{c.description||'Topic monitoring project'}</p>
        <p className="v18-project-created" title={c.created_at||''}>Created {projectCreationDate(c.created_at)}</p>
       <span className="v18-field-title">{c.search_mode==='BOOLEAN'?'Boolean Search':'Standard Search'}</span>
       <div className="v18-project-keywords" title={projectSearchSummary(c)}>{projectSearchSummary(c)||'No saved terms'}
       {projectSearchSummary(c).length>95&&<button type="button" aria-expanded={Boolean(expandedCampaignKeywords[c.id])} onClick={()=>setExpandedCampaignKeywords(p=>({...p,[c.id]:!p[c.id]}))}>{expandedCampaignKeywords[c.id]?'Less':'More'}</button>}</div>
       {expandedCampaignKeywords[c.id]&&<p className="v18-full-query">{projectSearchSummary(c)}</p>}
       <div className="v18-project-facts"><div><strong>{Number(c.evidence_count||0).toLocaleString()}</strong><span>Captured posts</span></div><div><strong>{Number(c.run_count||0).toLocaleString()}</strong><span>Collection runs</span></div></div>
      </div>
      <div className="v18-project-footer">
       <button type="button" className="v18-open-button" onClick={()=>navigate('/social-listening/campaigns/'+c.id+(developerTools?'?dev1_qa=1':''))}>Open dashboard <span aria-hidden="true">→</span></button>
       <div className="v18-project-utilities">
        <button type="button" disabled={discoverBusy||discoverPreviewBusy||c.status!=='DRAFT'||(!!c.candidate_project&&c.candidate_project.state!=='READY')} onClick={()=>{
         if(activationSaved&&String(activationSaved.campaign_id)===String(c.id)){
          setCollectionDialogOpen(true);setDiscoverCampaign(c);setDiscoverPreview(null);setDiscoverRun({run_id:activationSaved.run_id,status:'RUNNING',stage:'COLLECTING'});setDiscoverError('');
         }else checkDiscover(c)
        }}>Start Monitoring</button>
        <button type="button" onClick={()=>editCampaign(c)}>Edit</button>
        <DropdownMenu.Root>
         <DropdownMenu.Trigger asChild><button type="button" className="v18-card-more-trigger" aria-label={'More actions for '+c.name} title="More actions"><span aria-hidden="true">⋯</span></button></DropdownMenu.Trigger>
         <DropdownMenu.Portal><DropdownMenu.Content side="bottom" align="end" sideOffset={6} collisionPadding={12} className="v18-card-more-popup">
          <DropdownMenu.Item asChild><button type="button" data-testid={'project-csv-export-'+c.id} onClick={()=>downloadProjectCsv(c)} disabled={exportingCampaign!==null} aria-label={'Export all captured posts to CSV for '+c.name}>{exportingCampaign===String(c.id)?'Preparing CSV…':'Export captured posts (CSV)'}</button></DropdownMenu.Item>
          {c.candidate_project?.watchlist_id&&<DropdownMenu.Item asChild><Link to={'/watchlist?person='+encodeURIComponent(c.candidate_project.watchlist_id)}>Watchlist profile</Link></DropdownMenu.Item>}
          {c.status==='DRAFT'&&<DropdownMenu.Item asChild><button type="button" disabled={saving} onClick={()=>pause(c)}>Pause monitoring</button></DropdownMenu.Item>}
          {c.status==='PAUSED'&&<DropdownMenu.Item asChild><button type="button" disabled={saving} onClick={()=>resumeProject(c)}>Resume project</button></DropdownMenu.Item>}
          <DropdownMenu.Separator className="v18-card-more-separator"/>
          <DropdownMenu.Item asChild><button type="button" className="v18-card-more-danger" disabled={saving} aria-label={'Remove project '+c.name} onClick={()=>openRemoveCampaign(c)}>Remove project</button></DropdownMenu.Item>
         </DropdownMenu.Content></DropdownMenu.Portal>
        </DropdownMenu.Root>
       </div>
      </div>
     </article>)}
     {!visible.length&&<div className="v18-empty">{displayCampaigns.length?'No projects match your search or status.':'No projects yet. Create a project to start monitoring.'}</div>}
    </div>}
    {<Dialog.Root open={Boolean(removingCampaign)} onOpenChange={open=>{if(!open&&!saving){setRemovingCampaign(null);setRemoveTyped('');setRemoveError('')}}}>
      <Dialog.Portal>
       <Dialog.Overlay className="v18-project-remove-overlay"/>
       <Dialog.Content className="v18-project-remove-dialog" aria-describedby="v18-project-remove-description">
        <header className="v18-project-remove-heading"><div><span className="v18-settings-kicker">Project management</span><Dialog.Title>Remove project</Dialog.Title>
         <Dialog.Description id="v18-project-remove-description">This hides the project from monitoring. Collected posts and audit history will be preserved.</Dialog.Description></div>
         <Dialog.Close asChild><button type="button" aria-label="Close remove project dialog" disabled={saving}>×</button></Dialog.Close></header>
        <form className="v18-project-remove-body" onSubmit={event=>{event.preventDefault();removeCampaign()}}>
         <p>Type the exact project name below to confirm:</p>
         <div className="v18-project-remove-name">{removingCampaign?.name||''}</div>
         <label><span>Project name</span><input aria-label="Confirm project name" autoComplete="off" value={removeTyped} onChange={event=>{setRemoveTyped(event.target.value);setRemoveError('')}} placeholder="Enter exact project name" disabled={saving}/></label>
         {removeError&&<p role="alert" className="v18-project-remove-error">{removeError}</p>}
         <div className="v18-project-remove-actions"><Dialog.Close asChild><button type="button" className="v18-project-remove-cancel" disabled={saving}>Cancel</button></Dialog.Close><button type="submit" className="v18-project-remove-submit" disabled={saving||!removingCampaign||removeTyped!==removingCampaign.name}>{saving?'Removing…':'Remove project'}</button></div>
        </form>
       </Dialog.Content>
      </Dialog.Portal>
     </Dialog.Root>}
   </section>}
  {campaignId&&selected&&!creating&&<div className="v10-detail v18-project-detail space-y-4">
   <nav className="v18-project-crumb" aria-label="Project breadcrumb">
    <button type="button" onClick={()=>navigate(selected.candidate_project?(selected.candidate_project.watchlist_id?"/watchlist?person="+encodeURIComponent(selected.candidate_project.watchlist_id):"/watchlist"):"/social-listening?tab=campaigns")}>← {selected.candidate_project?'Watchlist':'Projects'}</button>
    <span aria-hidden="true">›</span><span>{selected.name}</span>
   </nav>
   <div className="v18-project-heading">
    <div className="v18-project-heading-copy"><div className="v18-project-labels"><span className="v18-status-inline">{displayStatus(selected.status)}</span><span className="v18-search-mode-label">{selected.search_mode==='BOOLEAN'?'Boolean Search':'Standard Search'}</span></div>
     <h2>{selected.name}</h2><p>{selected.description||'Public conversations and saved evidence for this monitoring project.'}</p>
    </div>
   </div>
   <h3 className="v18-screen-reader-heading">{selected.name} — <span>Project Overview</span></h3>
   {discoverRun?.run_id&&String(discoverCampaign?.id)===String(selected.id)&&!collectionDialogOpen&&
    <section className="space-y-3 rounded-xl border border-[#e2ced0] bg-white p-4"
     aria-label="Social Listening live collection progress" data-testid="social-listening-inline-progress">
     <div className="flex flex-wrap items-center justify-between gap-2">
      <strong className="text-sm text-[#19324a]">Social Listening collection progress</strong>
      <button type="button" className="intel-ghost" onClick={()=>setCollectionDialogOpen(true)}>View live progress</button>
     </div>
     <CollectionProgressPanel run={shownDiscoverRun} statusUnavailable={Boolean(discoverError)}/>
     {discoverError&&<p role="alert" className="text-xs text-amber-800">{discoverError}</p>}
    </section>}

   <section className="v18-project-keyword-panel v18-keyword-collapsible" aria-label="Project search keywords">
    <div className="v18-keyword-heading">
     <div><strong>{selected.search_mode==='BOOLEAN'?'Boolean search expression':'Monitoring keywords'}</strong><span>{selected.search_mode==='BOOLEAN'?'Approved search expression':(selected.primary_keywords||[]).length+' main keywords'}</span></div>
     <button type="button" onClick={()=>setCampaignSection('settings')}>Project settings →</button>
    </div>
    {selected.search_mode==='BOOLEAN'?<>
     <p className={'v18-boolean-query '+(!keywordsExpanded?'v18-keyword-brief':'')}>{selected.boolean_query||'No expression saved'}</p>
     {String(selected.boolean_query||'').length>180&&<button type="button" className="v18-keyword-toggle" aria-expanded={keywordsExpanded} onClick={()=>setKeywordsExpanded(v=>!v)}>{keywordsExpanded?'Show less':'Show full expression'} <span aria-hidden="true">{keywordsExpanded?'⌃':'⌄'}</span></button>}
    </>:<>
     <div className="v18-keyword-chips">{(selected.primary_keywords||[]).slice(0,keywordsExpanded?undefined:12).map((term,i)=><span key={'main-'+i}>{term}</span>)}{!selected.primary_keywords?.length&&<p>No main keywords saved.</p>}</div>
     {keywordsExpanded&&<>
      {!!selected.secondary_keywords?.length&&<div className="v18-keyword-additional"><strong>Subkeywords</strong><div className="v18-keyword-chips">{selected.secondary_keywords.map((term,i)=><span key={'secondary-'+i}>{term}</span>)}</div></div>}
      {!!selected.excluded_keywords?.length&&<div className="v18-keyword-additional"><strong>Excluded terms</strong><div className="v18-keyword-chips">{selected.excluded_keywords.map((term,i)=><span key={'excluded-'+i}>{term}</span>)}</div></div>}
     </>}
     {((selected.primary_keywords||[]).length>12||!!selected.secondary_keywords?.length||!!selected.excluded_keywords?.length)&&<button type="button" className="v18-keyword-toggle" aria-expanded={keywordsExpanded} onClick={()=>setKeywordsExpanded(v=>!v)}>{keywordsExpanded?'Show fewer keywords':('Show all keywords'+((selected.primary_keywords||[]).length>12?' · '+((selected.primary_keywords||[]).length-12)+' more':''))} <span aria-hidden="true">{keywordsExpanded?'⌃':'⌄'}</span></button>}
    </>}
   </section>
   <details className="v18-secondary-details" aria-label="Monitoring and assessment status">
    <summary>Monitoring and assessment status</summary>
    <div className="mt-3 space-y-3">
     {!developerTools&&<ProjectMonitoringSummary key={selected.id} campaignId={selected.id} evidenceCount={selected.evidence_count} collection={latestPrismCollection} legacyBatch={legacyBatch}/>}
     <ProjectAssessmentReadiness key={'central-'+selected.id} campaignId={selected.id} developerTools={developerTools}/>
    </div>
   </details>
   {developerTools&&<>
   <p className="text-xs text-slate-600">Saved evidence includes historical collections and authorized imports; it may predate the current search configuration. Monitoring jurisdiction is not verified incident location.</p>
   {dashboard?.current_search_consistency&&<p className="text-xs text-slate-600">Current saved-text match: {dashboard.current_search_consistency.matching.toLocaleString()} of {dashboard.current_search_consistency.total.toLocaleString()} posts in the dashboard scope. {dashboard.current_search_consistency.not_matching.toLocaleString()} do not match the current rules and remain preserved.</p>}
   <p className="text-sm"><span>Collection runs:</span> {selected.run_count} · <span>Evidence records:</span> {selected.evidence_count}</p>
   {latestPrismCollection&&<section className="rounded-lg border border-amber-200 bg-amber-50/50 p-4 text-sm space-y-2" aria-label="Latest SocialCrawl collection outcome" data-testid="prism-latest-collection-outcome">
    <strong>Latest SocialCrawl collection · Run #{latestPrismCollection.run_id} · {latestPrismCollection.status}</strong>
    <div className="flex flex-wrap gap-4 text-xs">
     <span><strong>{latestPrismCollection.provider_candidate_rows??latestPrismCollection.newly_saved_source_rows??'Unknown'}</strong> {latestPrismCollection.counts_basis==='legacy_new_source_rows_only'?'new source rows saved':latestPrismCollection.unique_candidates_exact===true?'unique provider candidates':'screened candidate occurrences'}</span>
     <span><strong>{latestPrismCollection.matched}</strong> accepted into project</span>
     {latestPrismCollection.provider_returned_rows!=null&&<span><strong>{latestPrismCollection.provider_returned_rows}</strong> rows downloaded in current export</span>}
     <span><strong>{latestPrismCollection.credits_used}</strong> SocialCrawl credits charged</span>
    </div>
    {latestPrismCollection.development_credit_cap!=null&&<p className="text-xs text-amber-900">Development QA run — initial SocialCrawl allowance: {latestPrismCollection.development_credit_cap} credits. Coverage is not a production baseline.</p>}
    {latestPrismCollection.search_pages!=null&&<p className="text-xs">Search depth: up to {latestPrismCollection.search_pages} pages per platform and search term. {latestPrismCollection.provider_stop_reason?`Provider stopped: ${latestPrismCollection.provider_stop_reason}.`:''}</p>}
    {latestPrismCollection.duplicate_candidate_occurrences>0&&<p className="text-xs">Repeated source occurrences: {latestPrismCollection.duplicate_candidate_occurrences}; excluded from unique counts for newly tracked exports.</p>}
    {developerTools&&latestPrismCollection.provider_diagnostics&&<details className="text-xs"><summary>Collection diagnostics</summary><p>Provider collected {latestPrismCollection.provider_diagnostics.collected??'Unknown'}; retained {latestPrismCollection.provider_diagnostics.kept??'Unknown'} before delivery.</p></details>}
    {latestPrismCollection.provider_candidate_rows!=null&&<p className="text-xs">Filtered by search rules: {latestPrismCollection.excluded_by_search??latestPrismCollection.excluded_by_boolean??0}. Provider candidates are not guaranteed to cover all relevant posts.</p>}
    {latestPrismCollection.excluded_by_publication_date>0&&<p className="text-xs text-amber-900">{latestPrismCollection.excluded_by_publication_date} candidates lacked a verified publication date within the requested range.</p>}
    {latestPrismCollection.new_evidence_links!=null&&<p className="text-xs">New project links: {latestPrismCollection.new_evidence_links} · Previously linked matches: {latestPrismCollection.already_linked_matches??0}</p>}
    {latestPrismCollection.matched_over_target>0&&<p className="text-xs">Additional matches beyond this run’s accepted-post target: {latestPrismCollection.matched_over_target}.</p>}
    {latestPrismCollection.worker_stale&&!latestPrismCollection.recovery_available&&<button type="button" className="intel-ghost text-xs" disabled={recoveryBusy} onClick={quarantineCollection}>Quarantine stale collection</button>}
    {latestPrismCollection.submission_uncertain&&<p className="text-xs text-amber-900">Original provider submission or charge is uncertain. Review before starting another collection.</p>}
    {latestPrismCollection.shared_provider_run&&<p className="text-xs">Provider run reused. Credits shown are attributed to this local run; the upstream total may include earlier usage.</p>}
    {(latestPrismCollection.scope_reuse_blocked_occurrences??latestPrismCollection.scope_incompatible_reused_rows)>0&&<p className="text-xs text-amber-900" data-testid="scope-reuse-diagnostic">{latestPrismCollection.scope_reuse_blocked_occurrences??latestPrismCollection.scope_incompatible_reused_rows} source reuse conflicts: original collection scope differs or is unknown. Historical records are preserved; inspect collection counts for newly captured evidence.</p>}
    {latestPrismCollection.identity_conflict_occurrences>0&&<p className="text-xs text-amber-900" data-testid="source-identity-conflicts">{latestPrismCollection.identity_conflict_occurrences} source identity conflicts detected. Separate evidence records were preserved for reconciliation; this collection is not eligible for automatic saved-plan reuse.</p>}
    {latestPrismCollection.continuation_available&&<button type="button" className="intel-ghost text-xs" disabled={recoveryBusy} onClick={continueCollection}>Continue available collection</button>}
    {latestPrismCollection.provider_exhausted&&<p className="text-xs">Provider reports no additional pages for this run.</p>}
    {latestPrismCollection.continuation_budget_suggestion&&<p className="text-xs text-amber-900">Provider suggested cumulative allowance: {latestPrismCollection.continuation_budget_suggestion.total} credits; suggested additional allowance: {latestPrismCollection.continuation_budget_suggestion.additional} credits. Review before authorizing.</p>}
    {latestPrismCollection.last_continuation&&<p className="text-xs">Last continuation: {({NO_MORE_RESULTS:'Provider confirmed no more results; prior export preserved',ACKNOWLEDGED_EXPORT_PENDING:'Acknowledged; export verification pending',EXPORT_SAVED:'Additional export saved',PARTIAL_EXPORT_SAVED:'Partial additional export saved',REJECTED_NO_EXTRA_SPEND:'Rejected; original spend unchanged'})[latestPrismCollection.last_continuation.outcome]||'Acknowledged historically; exact outcome not recorded'}. Approved cumulative cap: {latestPrismCollection.last_continuation.approved_total_credits} credits.</p>}
    {latestPrismCollection.continuation_uncertain&&<p role="alert" className="text-xs text-amber-900">Continuation outcome uncertain. Check the original provider status and reconcile charges before requesting more results.</p>}
    {latestPrismCollection.recovery_available&&<button type="button" className="intel-ghost text-xs" disabled={recoveryBusy} onClick={()=>recoverCollection(true)}>{latestPrismCollection.candidate_limit_reached||latestPrismCollection.matched_over_target?'Retrieve remaining paid results':latestPrismCollection.continuation_uncertain?'Check original provider status':'Recover existing collection'}</button>}
    {(latestPrismCollection.saved_assessment_available||['COMPLETED','PARTIAL'].includes(latestPrismCollection.status))&&<button type="button" className="intel-ghost text-xs" disabled={recoveryBusy} onClick={openSavedAssessment}>View saved assessment progress</button>}
    {latestPrismCollection.continuation_status_observation&&<p className="text-xs">Original provider status: {latestPrismCollection.continuation_status_observation.status} · Observed cumulative spend: {latestPrismCollection.continuation_status_observation.spent??'Unknown'} credits. Observation is not proof of continuation acceptance.</p>}
    {latestPrismCollection.upstream_candidates_not_screened>0&&<p className="text-xs text-amber-900">{latestPrismCollection.upstream_candidates_not_screened} upstream kept candidates were not screened. Coverage is incomplete; avoid automatically repeating a paid crawl.</p>}
    <button type="button" className="intel-ghost text-xs" disabled={recoveryBusy} onClick={()=>recoverCollection(false)}>Refresh collection status</button>
    {latestPrismCollection.error&&<p className="text-xs text-red-800">{latestPrismCollection.error}</p>}
    {recoveryMessage&&<p role="status" className="text-xs text-slate-600">{recoveryMessage}</p>}
    {latestPrismCollection.delivery_coverage&&<p className="text-xs text-slate-600" data-testid="collection-delivery-coverage">Delivery status: {({IN_PROGRESS:'Collecting or downloading provider results',SUBMISSION_UNCERTAIN:'Provider submission uncertain',PROVIDER_PARTIAL:'Provider run partial — delivered results saved; more collection may require confirmation',PROVIDER_LIMIT_POSSIBLE:'Export downloaded; provider coverage may be limited',DELIVERED_EXPORT_COMPLETE:'All delivered rows downloaded and screened; this does not guarantee all relevant public posts were found',EXPORT_INCOMPLETE:'Export incomplete — recover the existing collection',FAILED:'Collection failed',LEGACY_COVERAGE_UNVERIFIED:'Historical delivery completeness not verified'})[latestPrismCollection.delivery_coverage]||'Unknown'}. {latestPrismCollection.export_pages_committed>0?`${latestPrismCollection.export_pages_committed} export pages saved.`:''}</p>}
    {latestPrismCollection.provider_limit_reached&&<p className="text-xs text-amber-900">All delivered results were screened, but the provider retrieval limit may have been reached. Coverage is not confirmed exhaustive.</p>}
    {latestPrismCollection.candidate_limit_reached&&<p className="text-xs text-amber-900">Candidate limit reached; this is not exhaustive coverage.</p>}
    {latestPrismCollection.zero_yield_paid_run&&<p className="text-xs text-amber-900">No posts matched this collection. Review the monitoring expression or date range before trying again.</p>}
    {latestPrismCollection.counts_basis==='legacy_new_source_rows_only'&&<p className="text-xs text-slate-600">Historical diagnostic: saved source rows are known, but the provider's full returned-item count was not retained.</p>}
   </section>}
   {legacyBatch&&<section className="rounded-lg border border-slate-200 bg-white p-4 text-sm space-y-2"><strong>Legacy collection batch #{legacyBatch.run_id} · {legacyBatch.status}</strong><p className="text-xs">{legacyBatch.completed_searches} of {legacyBatch.planned_searches} searches linked. Actual provider charges are recorded on individual runs.</p>{legacyBatch.uncertain&&<p className="text-xs text-amber-800">Previous provider submission may be uncertain.</p>}{legacyBatch.error&&<p className="text-xs text-red-800">{legacyBatch.error}</p>}<button type="button" className="intel-ghost text-xs" disabled={legacyBusy} onClick={()=>legacyStatus()}>Refresh legacy status</button>{legacyBatch.stale&&<button type="button" className="intel-ghost text-xs" disabled={legacyBusy} onClick={()=>legacyStatus(true)}>Quarantine stale legacy batch</button>}{legacyError&&<p role="alert" className="text-xs text-red-800">{legacyError}</p>}</section>}
   {developerTools&&<details className="rounded-lg border border-slate-200 bg-white p-4 text-sm" data-testid="project-search-evidence-audit">
    <summary className="cursor-pointer font-semibold">Search evidence consistency</summary>
    <p className="mt-2 text-xs text-slate-600">Compare stored post text against the current search rules. This does not remove evidence, change human assessments or start a crawl.</p>
    <div className="mt-2 flex gap-2"><button type="button" className="intel-ghost text-xs" disabled={searchAuditBusy} onClick={()=>inspectSearchEvidence()}>Check saved evidence</button>
     <button type="button" className="intel-ghost text-xs" disabled={searchAuditBusy} onClick={inspectWholeProject}>Reconcile project totals</button>
     {searchAudit?.has_more&&<button type="button" className="intel-ghost text-xs" disabled={searchAuditBusy} onClick={()=>inspectSearchEvidence(true)}>Next audit page</button>}</div>
    {searchAuditBusy&&<p role="status" className="text-xs">Checking saved text…</p>}
    {searchAuditError&&<p role="alert" className="text-xs text-red-700">{searchAuditError}</p>}
    {aggregateAudit&&<div className="mt-3 space-y-1 text-xs"><p>Authorized project totals ({aggregateAudit.date_from||'earliest'} to {aggregateAudit.date_to||'latest'}): {aggregateAudit.counts.captured.toLocaleString()} captured · {aggregateAudit.counts.matching_current_search.toLocaleString()} current query matches · {aggregateAudit.counts.assessed_relevance.toLocaleString()} assessed · {aggregateAudit.counts.inbox_eligible.toLocaleString()} eligible Inbox links · {aggregateAudit.counts.pending_relevance.toLocaleString()} pending relevance.</p><p>{aggregateAudit.count_integrity?'Count checks reconcile.':'Count checks require review.'} Project links are not the same as distinct sources across all campaigns. No evidence was changed.</p></div>}
    {searchAudit&&<div className="mt-3 space-y-2">
     <p className="text-xs">This page: {searchAudit.page_visible} visible posts · {searchAudit.page_counts.matching} match · {searchAudit.page_counts.not_matching} do not match · {searchAudit.page_counts.imports} imports · {searchAudit.page_counts.historical_revision} older revisions · {searchAudit.page_counts.unknown_revision} unknown revisions.</p>
     <div className="max-h-60 overflow-auto"><table className="w-full text-left text-xs"><thead><tr><th>Post</th><th>Current text</th><th>Provenance</th><th>Revision</th></tr></thead><tbody>{searchAudit.rows.map(row=><tr key={row.evidence_id}><td>#{row.result_id}</td><td>{row.matches_current_text?'Match':'No match'}</td><td>{row.provenance==='AUTHORIZED_IMPORT'?'Authorized import':row.match_method}</td><td>{row.revision_status}</td></tr>)}</tbody></table></div>
     <p className="text-xs text-slate-500">Page counts only; historical evidence remains included in existing project views.</p>
    </div>}
   </details>}
   {developerTools&&<AssessmentOperationsPanel key={selected.id} campaignId={selected.id} />}

   
   </>}
   <nav className="v18-project-tabs v18-project-tabs-spaced flex flex-wrap gap-5 mt-3" aria-label="Selected project sections">{[['overview','Overview'],['posts','Collected Posts'],['settings','Project Settings'],...(window.__BAWASLU_DEMO_REPLICA__?[['watchlist','Candidate Tracking']]:[])].map(([id,label])=><button type="button" key={id} className={'v18-project-tab '+(campaignSection===id?'is-active':'')} onClick={()=>setCampaignSection(id)}>{label}</button>)}</nav>
    {campaignSection==='settings'&&<section className="v18-project-settings v18-project-settings-prototype" aria-label="Project settings" data-testid="project-settings-panel">
     <div className="v18-settings-simple-heading">
      <h3>Project configuration</h3>
      <p>Manage collection separately from evidence and assessment.</p>
     </div>
     <dl className="v18-settings-simple-list">
      <div><dt>Project name</dt><dd>{selected.name}</dd></div>
      {selected.description&&<div><dt>Description</dt><dd>{selected.description}</dd></div>}
      <div><dt>Search method</dt><dd>{selected.search_mode==='BOOLEAN'?'Boolean Search':'Standard Search'}</dd></div>
      {selected.search_mode==='BOOLEAN'?<div><dt>Search terms</dt><dd className="v18-settings-long">{selected.boolean_query||'Not specified'}</dd></div>:<>
       <div><dt>Main keywords</dt><dd className="v18-settings-long">{(selected.primary_keywords||[]).join(', ')||'None'}</dd></div>
       {!!selected.secondary_keywords?.length&&<div><dt>Subkeywords</dt><dd className="v18-settings-long">{selected.secondary_keywords.join(', ')}</dd></div>}
       {!!selected.excluded_keywords?.length&&<div><dt>Excluded terms</dt><dd className="v18-settings-long">{selected.excluded_keywords.join(', ')}</dd></div>}
      </>}
      {selected.candidate_project?.watchlist_id&&<div><dt>Candidate profile</dt><dd><Link to={'/watchlist?person='+encodeURIComponent(selected.candidate_project.watchlist_id)} className="font-semibold text-[#a52a2f] underline">Open Watchlist profile</Link></dd></div>}
      <div><dt>Platform coverage</dt><dd>Automatic supported sources</dd></div>
      <div><dt>Monitoring status</dt><dd>{displayStatus(selected.status)}</dd></div>
      <div><dt>Collection mode</dt><dd>Manual · cost confirmation required</dd></div>
      <div><dt>Assessment mode</dt><dd>Operator-initiated during development</dd></div>
      {(selected.date_from||selected.date_to)&&<div><dt>Collection timeframe</dt><dd>{selected.date_from||'Any start'} — {selected.date_to||'Present'}</dd></div>}
     </dl>
     <div className="v18-settings-simple-actions">
      <button type="button" className="intel-ghost" onClick={()=>editCampaign(selected)}>Edit project</button>
      {selected.status==='PAUSED'?<button type="button" className="intel-ghost" disabled={saving} onClick={()=>resumeProject(selected)}>Resume monitoring</button>:
      <button type="button" className="intel-ghost" disabled={saving} onClick={()=>pause(selected)}>Pause monitoring</button>}
     </div>
     <p className="v18-settings-simple-note">Changes do not start new collection or AI assessment. Previously saved evidence is retained.</p>
     <details className="rounded-lg border border-teal-200 bg-teal-50/40 p-3 text-xs" aria-label="Human-verified relevance import">
    <summary className="cursor-pointer font-semibold text-teal-900">Admin · Import human-reviewed source posts (Social Listening → Inbox)</summary>
    <p className="mt-2 text-slate-600">All spreadsheet records enter the selected project's Captured Posts. Only rows marked Relevant appear in Intelligence Inbox. Human labels are preserved, no AI or crawl credits are spent, and repeat imports do not duplicate sample IDs.</p>
    <input type="file" accept=".xlsx" aria-label="Human-verified Excel workbook" className="mt-3 block" onChange={e=>{setHumanVerifiedFile(e.target.files?.[0]||null);setHumanVerifiedPreview(null);setHumanVerifiedResult(null);setHumanVerifiedError('')}}/>
    <div className="mt-3 flex gap-2 flex-wrap">
      <button type="button" className="intel-ghost text-xs" disabled={!humanVerifiedFile||humanVerifiedBusy} onClick={()=>humanVerifiedRequest('preview')}>{humanVerifiedBusy?'Checking…':'Preview human labels'}</button>
      <button type="button" className="intel-button text-xs" disabled={!humanVerifiedFile||!humanVerifiedPreview||humanVerifiedBusy} onClick={()=>humanVerifiedRequest('start')}>Confirm and import to project</button>
    </div>
    {humanVerifiedPreview&&<p className="mt-2 text-teal-900">Preview: <strong>{humanVerifiedPreview.total} total</strong> · {humanVerifiedPreview.relevant} Relevant → Inbox · {humanVerifiedPreview.irrelevant} Irrelevant → Social Listening only. Source URL count: {humanVerifiedPreview.unique_direct_urls}. No records written yet.</p>}
    {humanVerifiedResult&&<p className="mt-2 font-semibold text-teal-900" role="status">Imported: {humanVerifiedResult.inserted} new sources, {humanVerifiedResult.already_present} already present; {humanVerifiedResult.saved_human_assessments} human assessments saved. {humanVerifiedResult.relevant} Relevant / {humanVerifiedResult.irrelevant} Irrelevant.</p>}
    {humanVerifiedError&&<p role="alert" className="mt-2 text-red-700">{humanVerifiedError}</p>}
   </details>
    </section>}
    {campaignSection==='posts'&&<CapturedPostList key={selected.id} campaignId={selected.id} initialSearchMode={selected.search_mode==='BOOLEAN'?'boolean':'standard'} showModeTabs={true} refreshKey={authorRefreshKey} onAnalyzePost={previewSingleAuto} onAssessSelected={previewSelectedPosts}
      onSentimentCorrected={()=>refreshSentimentViews().catch(e=>
       setDashboardError(e.response?.data?.detail||e.message||'Sentiment was saved but dashboard refresh failed'))}/>}
    {campaignSection==='posts'&&<PostDetailsDrawer open={Boolean(singlePreview||singleNotice||singleResult||selectionPreview||selectionResults)} onClose={()=>{setSinglePreview(null);setSingleNotice('');setSingleResult(null);setSelectionPreview(null);setSelectionResults(null);setSelectionNotice('')}} title={singlePreview?'AI assessment · Post #'+singlePreview.result_id:selectionPreview||selectionResults?'AI assessment · selected posts':'AI assessment'} subtitle={selectionPreview||selectionResults?'Confirm the selection, then review each saved result':'Confirm one post, then review the saved result'}><SingleAssessmentFeedback preview={singlePreview} busy={singleBusy} onConfirm={startSingle} onCancel={()=>setSinglePreview(null)} notice={singleNotice} result={singleResult}/><ManualBatchAssessment preview={selectionPreview} results={selectionResults} busy={singleBusy} onConfirm={startSelectedPosts} onCancel={()=>{setSelectionPreview(null);setSelectionResults(null);setSelectionNotice('')}} notice={selectionNotice}/></PostDetailsDrawer>}
   {new URLSearchParams(window.location.search).get('tab')==='watchlist'&&!window.__BAWASLU_DEMO_REPLICA__&&<p className="text-sm">Candidate tracking has moved to the independent <Link to="/watchlist" className="font-semibold underline">Watchlist workspace</Link>.</p>}
   {window.__BAWASLU_DEMO_REPLICA__&&campaignSection==='watchlist'&&<iframe title="Candidate Watchlist within selected project" scrolling="no" onLoad={event=>{
    const frame=event.currentTarget;
    frame.__watchlistResizeObserver?.disconnect();
    const doc=frame.contentDocument;
    const shell=doc?.querySelector('.shell');
    if(!shell)return;
    const resize=()=>{
      if(!frame.isConnected)return;
      const height=Math.max(700,Math.ceil(shell.getBoundingClientRect().bottom+(doc.defaultView?.scrollY||0)+24));
      if(frame.style.height!==height+'px')frame.style.height=height+'px';
    };
    const observer=new ResizeObserver(resize);
    observer.observe(shell);
    frame.__watchlistResizeObserver=observer;
    resize();
   }} src={(window.__BAWASLU_DEMO_REPLICA__?"/demo/watchlist.html?campaign_id=":"/ui-freeze/watchlist-v2_2.html?campaign_id=")+encodeURIComponent(selected.id)+"&v=134.1"} className="block w-full border-0 bg-[#edf2f4]" style={{height:700,minHeight:700}}/>}
   <div className={campaignSection==='overview'?'contents':'hidden'} data-campaign-body={campaignSection}>

   {dashboardError&&<p role="alert" className="text-sm text-red-700">{dashboardError}</p>}
   {evidenceLoading&&!dashboard&&<p role="status" className="intel-card p-4 text-sm text-slate-600">Loading monitoring dashboard… Large campaigns can take longer to calculate.</p>}
   {!evidenceLoading&&!dashboard&&<div className="intel-card p-4 flex flex-wrap items-center gap-3" role="status"><span className="text-sm text-amber-800">Dashboard analytics could not load. Project data is still available.</span><button type="button" className="intel-button text-xs" onClick={async()=>{const projectId=String(selected.id),scope={...dashboardFilters},requestId=++dashboardRequestId.current;setDashboardError('');setEvidenceLoading(true);try{const response=await base44.functions.invoke('socialListening',{action:'campaignDashboard',id:projectId,data:scope});if(requestId!==dashboardRequestId.current)return;if(String(response.data?.campaign_id)!==projectId||!dashboardIsConsistent(response.data,scope))throw Error('Dashboard response does not match the selected filter scope.');publishDashboard(response.data,scope,projectId)}catch(e){if(requestId===dashboardRequestId.current)setDashboardError(e.response?.data?.detail||e.message||'Dashboard request failed')}finally{if(requestId===dashboardRequestId.current)setEvidenceLoading(false)}}}>Retry dashboard</button></div>}

   {campaignSection==='overview'&&dashboard&&<section aria-label="Project monitoring dashboard" data-active-campaign-tab={campaignSection} aria-busy={analyticsBusy||!dashboardScopeReady} data-scope-ready={dashboardScopeReady?'true':'false'} className="v18-analytics rounded-[13px] border border-[#dce5ed] bg-white p-5 space-y-4">
    <header className="v18-project-overview-title"><h4>Monitoring overview</h4><p>Explore the captured conversation through saved evidence and existing sentiment and relevance assessments.</p></header>
    {(analyticsBusy||!dashboardScopeReady)&&<p className="v18-dashboard-sync-note" role="status">{analyticsBusy?'Calculating the selected dataset…':'The selected filters are awaiting confirmation. Use Refresh results to retry.'} Statistics and charts are hidden until the response matches.</p>}
    <ProjectDashboardFilters active={dashboardFilters} busy={analyticsBusy} onDraftChange={updateDashboardDraft} onApply={applyProjectFilters}/>
    {/* Recreate result DOM on dataset switch; preserve the interactive filter form. */}
    {dashboardScopeReady&&!analyticsBusy&&<div key={JSON.stringify(canonicalScope(dashboardFilters))} className="space-y-4" data-testid="dashboard-results" data-filter-platforms={dashboardFilters.platforms.join(',')} data-filtered-post-count={dashboard.statistics?.messages}>
    {String(selected?.id)==='1'&&<div className="flex flex-wrap items-center gap-3 rounded-lg border border-teal-200 bg-teal-50 p-3"><button type="button" className="intel-button" disabled={allBusy} onClick={()=>launchAssessAll(true)}>{allBusy?'Preparing…':'Assess imported ZocialEye posts with AI'}</button><span className="text-xs text-slate-600">434 imported records · reviewable AI classifications · token charges may apply · daily budget limits enforced</span></div>}
    {allError&&<p role="alert" className="text-sm text-red-700">{allError}</p>}
{appliedKeyword&&<p className="text-xs font-medium text-teal-700">Showing results containing: “{appliedKeyword}”</p>}
    {!window.__BAWASLU_DEMO_REPLICA__&&<MonitoringInsightCard campaignId={selected.id} scope={dashboardFilters} dashboard={dashboard}
      canGenerate={context.access?.status==='Active'&&context.access?.permissions?.add_intelligence===true}
      onOpenPosts={()=>setCampaignSection('posts')}/>}

    <section className="v18-overview-banner" aria-label="Project activity and evidence">
      <div><h3>Project activity and evidence</h3><p>Browse saved public posts and review their conversation activity.</p></div>
      <button type="button" className="v18-overview-open" onClick={()=>setCampaignSection('posts')}>View collected posts →</button>
    </section>
    <div className="v18-metric-strip" aria-label="Social Listening statistics">
      {[['Collected posts',dashboard.statistics?.messages],['Engagements',dashboard.statistics?.engagement],['Accounts',dashboard.statistics?.accounts],['Views',dashboard.statistics?.views]].map(([label,value])=><div className="v18-metric" key={label}>
       <span>{label}</span><strong>{Number(value||0).toLocaleString()}</strong><small>Saved provider data</small>
      </div>)}
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <section className="rounded-lg border p-4 space-y-2 v18-sentiment-card" aria-label="Sentiment distribution">
       <h5 className="font-semibold">Sentiment distribution</h5><p className="text-xs text-slate-600">Saved post sentiments are model assessments, not verified facts.</p>
       <SentimentBar values={dashboard.sentiment} onSelect={value=>applyProjectFilters({...dashboardFilters,sentiments:[value]})}/>
      </section>
      <section className="rounded-lg border p-4 space-y-2" aria-label="Channel distribution"><h5 className="font-semibold">Channel distribution</h5><p className="text-xs text-slate-600">See which sources contribute the most collected posts.</p><ChannelDonut values={dashboard.platforms} onSelect={value=>applyProjectFilters({...dashboardFilters,platforms:[value]})}/></section>
      <section className="min-w-0 rounded-lg border p-4 space-y-3 lg:col-span-2" aria-label="Project trend by platform">
<div className="flex flex-wrap items-center justify-between gap-2"><h5 className="font-semibold">Conversation activity by platform</h5><span className="text-xs text-slate-500">Same published-date scope as the dashboard filters</span></div>
<div className="flex gap-2" role="group" aria-label="Trend metric">{['posts','engagement','views'].map(k=><button key={k} type="button" aria-pressed={trendMetric===k} className={trendMetric===k?'intel-button':'intel-ghost'} onClick={()=>setTrendMetric(k)}>{k==='posts'?'Posts':k==='engagement'?'Engagement':'Views'}</button>)}</div>
{trendChartData.length?<ConversationPlatformTrend
 data={trendChartData} platforms={dashboard.platforms||{}} metric={trendMetric}
 labelPlatform={platformLabel}
 onDateSelect={day=>applyProjectFilters({...dashboardFilters,date_from:day,date_to:day})}
 />:<p className="text-xs text-slate-500">No dated posts match the current dashboard filters.</p>}
<p className="text-xs text-slate-500">Click a dated point to filter the full dashboard. The timeline shows only dates with saved posts; engagement and views use stored provider metrics.</p>
</section>
    {campaignSection==='overview'&&dashboard&&<ProjectClassificationSummary
    campaignId={selected.id} expectedTotal={Number(dashboard.statistics?.messages??dashboard.evidence_count??0)}
    dateFrom={dashboard.date_from||''} dateTo={dashboard.date_to||''}
    keyword={appliedKeyword} filters={dashboardFilters} onSelect={value=>applyProjectFilters({...dashboardFilters,classifications:[value]})} refreshToken={dashboard}
   />}
 <section className="v18-word-cloud-card rounded-xl border border-[#e9e5e2] bg-white p-5 space-y-3" aria-label="Project word cloud">
 <div className="flex items-center justify-between gap-3"><h5 className="font-semibold">Word cloud</h5><span className="text-xs text-slate-500" title="Larger words occur more often in captured evidence. Common Indonesian, Malay and English filler words are removed.">Term frequency · stored posts</span></div>
 {dashboard.word_cloud?.length?<div className="v18-word-cloud-terms flex flex-wrap items-center content-center justify-center gap-x-3 gap-y-3 px-2 py-4" aria-label="Word cloud terms">{dashboard.word_cloud.slice(0,24).map((term,index)=>{const max=Math.max(...dashboard.word_cloud.map(x=>x.count),1);const ratio=term.count/max;return <button type="button" key={term.word} onClick={()=>applyProjectFilters({...dashboardFilters,keyword:term.word})} aria-label={'Filter dashboard to posts containing '+term.word} title={term.word+': '+term.count+' matching saved posts · click to filter'} className="v18-word-cloud-term" style={{fontSize:(12+Math.round(ratio*16))+'px',color:term.secondary?'#a56d1f':['#0c5963','#237e86','#326b88','#426c78'][index%4],fontWeight:term.secondary?750:600}}>{term.word}</button>})}</div>:<p className="v18-word-cloud-empty">No saved project keywords match the selected evidence.</p>}
 <p className="text-xs text-slate-500">Click any word to filter the dashboard by that saved term. Sizes reflect term frequency in a bounded sample of up to 1,000 matching posts. Gold marks secondary keywords.</p>
 </section>

{chartDay&&<div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 p-3" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget)setChartDay(null)}}>
 <div className="w-full max-w-xl max-h-[85vh] overflow-hidden rounded-xl bg-white shadow-xl flex flex-col" role="dialog" aria-modal="true" aria-label={'Top posts for '+chartDay.date}>
  <div className="flex items-center justify-between gap-3 border-b p-4">
   <div><h5 className="font-semibold">Top posts · {chartDay.date}</h5><p className="text-xs text-slate-500">{chartDay.total} stored posts on this date</p></div>
   <button type="button" className="intel-ghost text-sm" aria-label="Close date posts" onClick={()=>setChartDay(null)}>Close ×</button>
  </div>
  <p className="px-4 py-2 border-b text-xs text-slate-500">Ranked automatically using engagement and views.</p>
  <div className="overflow-y-auto p-4 space-y-3">
   {chartDay.loading?<p className="text-sm">Loading saved posts…</p>:chartDay.error?<p role="alert" className="text-sm text-red-700">{chartDay.error}</p>:chartDay.posts.length?chartDay.posts.map((post,index)=><div key={post.id} className="rounded-lg border p-3 space-y-2 text-sm">
    <div className="flex justify-between gap-3"><strong className="capitalize">{index+1}. {platformLabel(post.platform)} · {post.author_name||'Author unknown'}</strong><span className="text-xs text-slate-500">Post #{post.id}</span></div>
    <p className="whitespace-pre-wrap break-words text-slate-700">{post.text_content||'No post text available'}</p>
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
     <span>Engagements: {post.engagement_total==null?'Unavailable':Number(post.engagement_total).toLocaleString()}</span>
     <span>Views: {post.views==null?'Unavailable':Number(post.views).toLocaleString()}</span>
     {post.likes!=null&&<span>Likes: {Number(post.likes).toLocaleString()}</span>}
     {post.comments!=null&&<span>Comments: {Number(post.comments).toLocaleString()}</span>}
     {post.shares!=null&&<span>Shares: {Number(post.shares).toLocaleString()}</span>}
    </div>
    {/^https:\/\//i.test(post.canonical_url||'')&&<a className="inline-flex items-center gap-1 text-xs text-[#285f82] underline" href={post.canonical_url} target="_blank" rel="noopener noreferrer">Open original source <ExternalLink size={12}/></a>}
   </div>):<p className="text-sm text-slate-500">No saved posts found for this date.</p>}
   {chartDay.truncated&&<p className="text-xs text-amber-700">Results are limited to the latest 5,000 project records.</p>}
  </div>
 </div>
</div>}

      <section hidden className="hidden" aria-label="Captured posts">
 <div className="flex items-center justify-between gap-2"><h5 className="font-semibold">Captured posts & sources</h5><button type="button" onClick={classifyNextPost} disabled={aiBusy||!evidence.some(x=>x.sentiment==="Unclassified"&&!x.sentiment_details?.status)} className="intel-ghost text-xs">{aiBusy?"Analyzing…":"AI classify 1 post"}</button></div><button type="button" className="intel-ghost text-xs" disabled={mediaPreviewBusy} onClick={previewMediaCapability}>{mediaPreviewBusy?'Checking media options…':'Check Instagram media options (free)'}</button>
 {mediaPreviewError&&<p className="text-xs text-red-600" role="alert">{mediaPreviewError}</p>}
 {mediaPreview&&<div className="rounded-md border bg-slate-50 p-3 text-xs space-y-1" aria-label="Instagram media capability preview">
  <p className="font-semibold">Instagram media enrichment · preview only</p>
  <p>{mediaPreview.counts?.instagram_missing||0} posts missing thumbnails; {mediaPreview.counts?.instagram_with_url||0} posts with a stored image URL; {mediaPreview.counts?.already_cached||0} cached images.</p>
  <p>{mediaPreview.counts?.post_url_available||0} eligible Instagram post URLs. Estimated post-detail requests: {mediaPreview.potential_calls||0}; estimated maximum at 1 credit each: {mediaPreview.potential_credit_estimate||0} credits.</p>
  <p className="text-amber-800">Image-field availability has not been validated. Paid enrichment is disabled. No SocialCrawl credits are used by this preview.</p>
 </div>}
 <div className="flex flex-wrap items-center gap-2">
  <button type="button" className="intel-ghost text-xs" disabled={authorRecoveryBusy} onClick={()=>recoverAuthors(false)}>{authorRecoveryBusy?'Checking authors…':'Preview author recovery (free)'}</button>
  {authorRecoveryPreview?.recoverable>0&&<button type="button" className="intel-button text-xs" disabled={authorRecoveryBusy} onClick={()=>recoverAuthors(true)}>Recover {authorRecoveryPreview.recoverable} saved author labels</button>}
  <button type="button" className="intel-ghost text-xs" disabled={thumbnailRecoveryBusy} onClick={recoverThumbnails}>{thumbnailRecoveryBusy?'Checking images…':'Recover stored thumbnails (free)'}</button>
 </div>
 {authorRecoveryNotice&&<p role="status" className="text-xs text-slate-600">{authorRecoveryNotice}</p>}
 <p className="text-xs text-slate-500">Author recovery checks the captured post or comment's own metadata and supported post permalinks. It never guesses an identity or looks up a parent post's commenter. Paid SocialCrawl lookups remain disabled.</p>
 {thumbnailRecoveryMessage&&<p className="text-xs text-slate-600" role="status">{thumbnailRecoveryMessage}</p>}
 <div className="flex flex-wrap items-end gap-2"><label className="text-xs">Sentiment batch size<select aria-label="Sentiment batch size" className="intel-input mt-1" value={sentimentBatchSize} disabled={aiBusy} onChange={e=>{setSentimentBatchSize(Number(e.target.value));setBatchPreview(null)}}>{[1,5,10,20].map(n=><option key={n} value={n}>{n} posts</option>)}</select></label><button type="button" className="intel-ghost text-xs" disabled={aiBusy} onClick={checkBatch}>Preview sentiment AI (free)</button></div>
 {batchPreview&&<div className="rounded-md bg-slate-50 p-3 text-xs space-y-2"><p>{batchPreview.estimated_ai_calls} potentially billable OpenAI requests for existing posts (up to {batchPreview.sample_limit}; no new crawl). Token costs are unknown. No processing starts until you confirm.</p><button type="button" disabled={aiBusy||!batchPreview.estimated_ai_calls} className="intel-button" onClick={runBatch}>Confirm sentiment analysis</button></div>}
 <button type="button" className="intel-button text-xs" disabled={aiBusy||!selected} onClick={analyzeAllCampaignSentiment}>{aiBusy?'Analyzing…':'Temporary: Analyze all Unclassified posts with OpenAI'}</button>
 <p className="text-xs text-slate-500">Explicit confirmation required. Only missing/Unclassified posts are sent to OpenAI; existing classified labels remain unchanged. Ambiguous or missing-text records are reported, not silently assigned Neutral.</p>
 {batchNotice&&<p role="status" className="text-xs">{batchNotice}</p>}
 {aiError&&<p role="alert" className="text-xs text-red-700">{aiError}</p>}
 <button type="button" className="intel-ghost text-xs" disabled={!evidence.length} onClick={exportEvidenceCsv}>Export top posts to CSV (up to 200)</button> <button type="button" className="intel-ghost text-xs" onClick={async()=>{try{await base44.externalImport.downloadCampaign(selected.id)}catch(e){setEvidenceError(e.message)}}}>Export all campaign records (CSV)</button>
 <button type="button" className="intel-ghost text-xs" disabled={metricRepairBusy} onClick={async()=>{setMetricRepairBusy(true);setMetricRepairError('');setMetricRepairNotice('');try{const response=await base44.externalImport.repairMetrics(selected.id);setMetricRepairNotice('Metrics restored for '+response.repaired+' records. Refreshing the active filtered dashboard.');
 const projectId=String(selected.id),scope={...dashboardFilters},requestId=++dashboardRequestId.current;
 const [ev,d]=await Promise.all([
  base44.functions.invoke('socialListening',{action:'campaignEvidence',id:projectId,data:{keyword:scope.keyword}}),
  base44.functions.invoke('socialListening',{action:'campaignDashboard',id:projectId,data:scope})
 ]);
 if(requestId!==dashboardRequestId.current)return;
 if(String(d.data?.campaign_id)!==projectId||!dashboardIsConsistent(d.data,scope)){
  setMetricRepairError('Metrics were restored, but the dashboard response did not match the active filters. Previous statistics were preserved.');
  return;
 }
 setEvidence(ev.data.evidence||[]);publishDashboard(d.data,scope,projectId);setMetricRepairNotice('Metrics restored for '+response.repaired+' records. Filtered dashboard refreshed.')}catch(e){setMetricRepairError(e.response?.data?.error||e.message||'Metric repair failed')}finally{setMetricRepairBusy(false)}}}>{metricRepairBusy?'Restoring metrics…':'Admin: restore imported metrics'}</button>
 {metricRepairNotice&&<p role="status" className="text-xs text-teal-700">{metricRepairNotice}</p>}
 {metricRepairError&&<p role="alert" className="text-xs text-red-700">{metricRepairError}</p>}
 <div className="rounded-lg border border-slate-200 p-3 space-y-2" aria-label="Find project post by ID">
  <label htmlFor="campaign-post-lookup" className="block text-xs font-semibold">Find any project post by Post ID</label>
  <form onSubmit={e=>{e.preventDefault();findPostById()}} className="flex gap-2">
   <input id="campaign-post-lookup" className="intel-input min-w-0 flex-1" inputMode="numeric" pattern="[0-9]+" placeholder="e.g. 649" value={postLookup} onChange={e=>setPostLookup(e.target.value)}/>
   <button type="submit" className="intel-button text-xs" disabled={lookupBusy||!/^\d+$/.test(postLookup.trim())}>{lookupBusy?'Finding…':'Find post'}</button>
  </form>
  {lookupError&&<p role="alert" className="text-xs text-amber-700">{lookupError}</p>}
  {lookupPost&&<div className="rounded-lg bg-slate-50 border p-3 text-xs space-y-2">
   <div className="flex flex-wrap items-center gap-2"><strong>Post #{lookupPost.id} · {platformLabel(lookupPost.platform)}</strong><span className="text-slate-600">{lookupPost.assessment_status==='ASSESSED'?'Previously assessed':'Unassessed'}</span></div>
   <p className="whitespace-pre-wrap break-words max-h-44 overflow-y-auto">{lookupPost.text_content||'No source text available'}</p>
   {/^https:\/\//i.test(lookupPost.canonical_url||'')&&<a href={lookupPost.canonical_url} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">Open original source ↗</a>}
   <div className="flex flex-wrap gap-2"><button type="button" className="intel-ghost text-xs" disabled={singleBusy||lookupPost.assessment_status==='ASSESSED'} onClick={()=>previewSingle(lookupPost,false)}>Analyze with AI</button><button type="button" className="intel-ghost text-xs" disabled={singleBusy||lookupPost.assessment_status!=='ASSESSED'} onClick={()=>previewSingle(lookupPost,true)}>Reanalyze with AI</button></div>
  </div>}
 </div>
 <details className="rounded-lg border border-slate-200 p-3 text-xs space-y-3" aria-label="External provider import preview">
  <summary className="font-semibold cursor-pointer">Admin · External provider Excel/CSV import</summary>
  <p className="mt-2 text-slate-600">Upload an export from ZocialEye for this project. Preview only: no crawl, AI processing, or database import occurs.</p>
  <input type="file" aria-label="ZocialEye Excel or CSV file" accept=".xlsx,.csv" onChange={e=>{setExternalFile(e.target.files?.[0]||null);setExternalPreview(null);setExternalError('')}}/>
  <button type="button" className="intel-ghost text-xs" disabled={!externalFile||externalBusy} onClick={previewExternalFile}>{externalBusy?'Inspecting workbook…':'Preview columns and counts'}</button>
  {externalError&&<p role="alert" className="text-red-700">{externalError}</p>}
  {externalPreview&&<div className="border rounded-lg bg-slate-50 p-3 space-y-2">
    <strong>Preview only · {externalPreview.records_inserted} records imported · {externalPreview.socialcrawl_credits} SocialCrawl credits</strong>
    <p>Recommended sheet: {externalPreview.recommended_sheet||'N/A'} · Available source rows: {externalPreview.estimated_rows_in_recommended_sheet?.toLocaleString()||0}</p>
    <p className="text-amber-800">{externalPreview.warning}</p>
    <div className="max-h-52 overflow-y-auto space-y-1">{(externalPreview.sheets||[]).map(sheet=><p key={sheet.name}>{sheet.name}: {sheet.data_rows.toLocaleString()} rows · {sheet.columns.length} columns</p>)}</div>
    <p>Mapped fields: {Object.entries(externalPreview.mapped_fields||{}).map(([target,source])=>target+' ← '+source).join(' · ')||'None identified'}</p>
    <p>Sample source rows checked: {externalPreview.sampled_rows||0} · Missing URL: {externalPreview.sample_missing_url||0} · Missing content: {externalPreview.sample_missing_text||0}</p>
    {externalPreview.validation&&<div className="border-t pt-2 space-y-1">
     <strong>Full-file validation · {externalPreview.validation.total_rows?.toLocaleString()||0} records scanned</strong>
     <p>Missing content: {externalPreview.validation.missing_content||0} · Missing URLs: {externalPreview.validation.missing_url||0} · Invalid URLs: {externalPreview.validation.invalid_url||0} · Missing dates: {externalPreview.validation.missing_date||0}</p>
     <p className="font-semibold">Eligible records: {externalPreview.validation.eligible_rows||0} · Ineligible: {externalPreview.validation.ineligible_rows||0} · Unknown platforms: {externalPreview.validation.unknown_platform||0}</p>
     <p>Repeated provider IDs: {externalPreview.validation.duplicate_provider_ids||0} · Repeated URLs: {externalPreview.validation.repeated_urls||0} · URL matches in current database: {externalPreview.validation.url_matches_existing_database||0}</p>
     <p>Comments identified: {externalPreview.validation.comment||0} · Posts/unknown: {externalPreview.validation.post_or_unknown||0} · Comments without parent post URL: {externalPreview.validation.comment_missing_parent_url||0}</p>
     <p>Platforms: {Object.entries(externalPreview.platform_distribution||{}).map(([name,count])=>platformLabel(name)+' '+count.toLocaleString()).join(' · ')}</p>
     <p className="text-amber-800">{externalPreview.duplicate_note}</p>
    </div>}
    <p className="text-slate-600">Provider IDs identify unique source records. Repeated URLs are not automatically discarded. Empty-content records will be skipped.</p>
    <button type="button" className="intel-ghost text-xs" disabled={externalImportBusy||!externalFile} onClick={startExternalImport}>{externalImportBusy?'Starting import…':'Confirm & start admin import'}</button>
    {externalImportError&&<p role="alert" className="text-red-700">{externalImportError}</p>}
    {externalRun&&<section aria-label="Live import progress" role="status" className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
     {(()=>{const p=externalRun.progress||{};const total=Number(p.total_rows||externalPreview?.total_source_rows||externalPreview?.validation?.total_rows||0);const done=Number(p.processed||0);const remaining=total?Math.max(0,total-done):null;const percent=total?Math.min(100,done/total*100):0;const stalled=externalRun.stalled===true;const fmt=n=>Number(n||0).toLocaleString();return <>
      <div className="flex flex-wrap items-center justify-between gap-2"><h5 className="font-semibold">Import #{externalRun.run_id}</h5><span className={'rounded-full px-2 py-1 text-xs font-semibold '+(stalled?'bg-amber-100 text-amber-900':externalRun.status==='COMPLETED'?'bg-green-100 text-green-800':'bg-blue-50 text-blue-800')}>{stalled?'No progress for 3+ minutes':externalRun.status==='RUNNING'?'Importing records…':externalRun.status}</span></div>
      <div className="flex items-end justify-between gap-2"><span className="text-sm font-medium">{fmt(done)} {total?'of '+fmt(total):'records'} processed</span><strong className="tabular-nums text-lg">{total?percent.toFixed(1)+'%':'In progress'}</strong></div>
      <div className="h-3 overflow-hidden rounded-full bg-slate-200" role="progressbar" aria-label="Records processed" aria-valuemin={0} aria-valuenow={done} aria-valuemax={total||undefined}><div className="h-full rounded-full bg-teal-600 transition-all" style={{width:percent+'%'}}/></div>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-sm">{[['Remaining',remaining===null?'Calculating…':fmt(remaining)],['Inserted',fmt(p.inserted)],['Linked',fmt(p.linked)],['Skipped',fmt(p.skipped)],['Already present',fmt(p.already_present)]].map(([label,value])=><div key={label} className="min-w-0 rounded-lg border p-2"><p className="text-xs text-slate-500">{label}</p><strong className="break-words tabular-nums">{value}</strong></div>)}</div>
      {stalled&&<p role="alert" className="text-sm text-amber-800">Progress has not changed for over three minutes. The import may be interrupted. Do not start another import until the worker is checked.</p>}
      {externalRun.status==='RUNNING'&&!stalled&&<p className="text-xs text-slate-500">Updates automatically every 5 seconds. You do not need to refresh the page.</p>}
      {externalRun.error&&<p className="text-sm text-red-700">{externalRun.error}</p>}
      {externalRun.status==='INTERRUPTED'&&<p className="text-sm text-amber-800">The job is interrupted. After confirming it is no longer running, re-upload the same file to resume without duplicate provider IDs.</p>}
      <button type="button" className="intel-ghost text-xs" onClick={refreshExternalImport}>Refresh import progress</button>
     </>})()}
    </section>}
  </div>}
 </details>
 </section>
 <section className="space-y-2" aria-label="Captured posts and AI assessment">
 <h5 className="font-semibold">Captured posts and AI assessment</h5>
 <div className="flex flex-wrap gap-2 items-end"><label className="text-xs font-semibold">Source type<select aria-label="Filter captured posts by source type" className="intel-input mt-1 block" value={capturedSourceFilter} onChange={e=>setCapturedSourceFilter(e.target.value)}><option value="ALL">All sources</option><option value="SOCIAL">Social media</option><option value="NEWS">Online News</option></select></label><label className="text-xs font-semibold">Find captured text<input aria-label="Find captured text" type="search" className="intel-input mt-1 block" value={capturedTextFilter} placeholder="Text, author or ID" onChange={e=>setCapturedTextFilter(e.target.value)}/></label><label className="text-xs font-semibold">Sentiment filter<select aria-label="Filter captured posts by sentiment" className="intel-input mt-1 block" value={capturedSentimentFilter} onChange={e=>setCapturedSentimentFilter(e.target.value)}>{[['ALL','All sentiments'],['POSITIVE','Positive'],['NEUTRAL','Neutral'],['NEGATIVE','Negative'],['UNCLASSIFIED','Unclassified']].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><label className="text-xs font-semibold">Sort posts<select aria-label="Sort captured posts" className="intel-input mt-1 block" value={capturedSentimentSort} onChange={e=>setCapturedSentimentSort(e.target.value)}><option value="HOTTEST">Hottest first</option><option value="CLASSIFIED_FIRST">Classified first</option></select></label><span className="text-xs text-slate-500">{visibleCapturedPosts.length} matching / {evidence.length} loaded</span></div>
 <p className="text-xs text-slate-500">Source, search and sentiment filters use only saved posts. No provider or AI calls.</p>
 {evidenceError&&<p role="alert" className="text-xs text-red-700">{evidenceError}</p>}
 {evidenceLoading?<p className="text-xs">Loading evidence…</p>:evidence.length?<div className="max-h-96 overflow-y-auto space-y-2">
 {visibleCapturedPosts.slice(0,40).map(item=>{
 const valid=/^https:\/\//i.test(item.canonical_url||'');
 return <div key={item.id} className="space-y-1"><a href={valid?item.canonical_url:undefined} target={valid?'_blank':undefined} rel="noopener noreferrer" aria-label={valid?'Open original '+item.platform+' post':'Source URL unavailable'} className={'flex items-center gap-2 rounded-xl border border-slate-200 p-2.5 text-xs transition-colors '+(valid?'hover:border-blue-300 hover:bg-blue-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-500':'cursor-default')}>
  <SourceThumbnail url={item.thumbnail_url} platform={item.platform}/>
  <div className="min-w-0 flex-1 space-y-1"><div className="flex items-center gap-2"><strong className="capitalize">{platformLabel(item.platform)} · {item.content_type||'Post'}</strong><span className="text-slate-500">{item.published_at?String(item.published_at).slice(0,10):'Undated'}</span></div><p className="line-clamp-3 text-slate-700 whitespace-pre-wrap break-words">{item.text_content||'No source text'}</p></div>
  <SentimentMarker value={item.sentiment} details={item.sentiment_details}/>
 </a><button type="button" className="intel-ghost text-xs" disabled={singleBusy} onClick={()=>previewSingle(item,false)}>Analyze with AI · Post #{item.id}</button><button type="button" className="intel-ghost text-xs" disabled={singleBusy} onClick={()=>previewSingle(item,true)}>Reanalyze with AI · Post #{item.id}</button></div>})}{!visibleCapturedPosts.length&&<p className="text-xs p-3 text-slate-500">No loaded posts match the selected source, search, date or sentiment filters.</p>}</div>:<p className="text-xs text-slate-500">No captured evidence yet</p>}
 {<SingleAssessmentFeedback preview={singlePreview} busy={singleBusy} onConfirm={startSingle} onCancel={()=>setSinglePreview(null)} notice={singleNotice} result={singleResult}/>}
 <p className="text-xs text-slate-500">Up to 40 matching posts displayed from the loaded 200 hottest stored posts (up to 5,000 scanned). Filters do not search outside the loaded set.</p>
 </section>
 <section hidden className="hidden" aria-label="Project demographics">
 <h5 className="font-semibold">Demographics & data coverage</h5>
 <p className="text-xs text-slate-600">Availability of supported metadata in selected project evidence, not a demographic profile of viewers or voters.</p>
 <div className="grid grid-cols-2 gap-2 text-sm">
 {[['Country metadata','country_available'],['Language metadata','language_available']].map(([label,key])=><div key={key} className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">{label}</p><strong>{dashboard.demographics_coverage?.[key]||0} / {dashboard.demographics_coverage?.records||0}</strong><p className="text-xs text-slate-500">records</p></div>)}
 </div>
 {Object.keys(dashboard.geographies||{}).length>0&&<div className="space-y-1 text-xs"><p className="font-semibold">Recorded country signals</p>{Object.entries(dashboard.geographies).map(([key,count])=><p key={key}>{key}: {count}</p>)}</div>}
 {Object.keys(dashboard.source_languages||{}).length>0&&<div className="space-y-1 text-xs"><p className="font-semibold">Recorded content languages</p>{Object.entries(dashboard.source_languages).map(([key,count])=><p key={key}>{key}: {count}</p>)}</div>}
 <p className="text-xs text-slate-500">Age and gender: unavailable. Not inferred from names, photos, profiles, or post text.</p>
 </section>
    </div>
<ProvinceHeatmap distribution={dashboard.province_connected_distribution||[]} totalPosts={dashboard.statistics?.messages||0} onSelectProvince={value=>applyProjectFilters({...dashboardFilters,province:value})}/>
 {campaignSection==='overview'&&dashboard&&<section className="v18-recent-section" aria-label="Recent collected posts">
  <div className="v18-section-head"><div><h4>Recent collected posts</h4><p>Saved source evidence, not fictional sample posts.</p></div><button type="button" onClick={()=>setCampaignSection('posts')}>View all posts <span aria-hidden="true">→</span></button></div>
  <div className="v18-evidence-grid">
   {(dashboard.recent_posts||[]).map(item=><article key={item.id} className="v18-evidence-tile">
    <div className="v18-source-preview"><SourceThumbnail url={item.thumbnail_url} platform={item.platform}/></div>
    <div className="v18-evidence-info"><span>{platformLabel(item.platform)} · {item.published_at?String(item.published_at).slice(0,10):'Date unavailable'}</span>
     <p>{item.text_content||'No source text available'}</p>
     {/^https:\/\//i.test(item.canonical_url||'')?<a href={item.canonical_url} target="_blank" rel="noopener noreferrer">Open original source ↗</a>:<span className="v18-subtle">Source URL unavailable</span>}
    </div></article>)}
   {!dashboard.recent_posts?.length&&<p className="v18-empty">No saved posts match the selected dashboard filters.</p>}
  </div>
 </section>}
 <section className="rounded-lg border p-4 space-y-3" aria-label="Top social accounts">
  <div className="flex flex-wrap items-center justify-between gap-2"><h5 className="font-semibold">Top accounts</h5><div className="flex gap-1" role="group" aria-label="Rank accounts"><button type="button" className={topAccountsMetric==='engagement'?'intel-button text-xs':'intel-ghost text-xs'} onClick={()=>setTopAccountsMetric('engagement')}>Post engagement</button><button type="button" className={topAccountsMetric==='followers'?'intel-button text-xs':'intel-ghost text-xs'} onClick={()=>setTopAccountsMetric('followers')}>Account followers</button></div></div>
  {(()=>{const accounts=topAccountsMetric==='engagement'?dashboard.top_accounts_engagement:dashboard.top_accounts_followers;const key=topAccountsMetric==='engagement'?'engagement':'followers';const badges={facebook:'f',instagram:'◎',tiktok:'♪',youtube:'▶',x:'X',threads:'@'};return accounts?.length?<div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-7 gap-2" aria-label="Top accounts, scroll horizontally">{accounts.slice(0,7).map((item,i)=><div key={item.platform+'-'+item.account} className="min-w-0 flex flex-col items-center text-center gap-1.5 py-3"><div className="relative"><div className="w-16 h-16 lg:w-20 lg:h-20 rounded-full border-2 border-slate-200 bg-slate-100 flex items-center justify-center overflow-hidden text-2xl font-semibold text-slate-600" aria-label={'Profile placeholder for '+item.account}>{String(item.account||'?').replace(/^@/,'').slice(0,2).toUpperCase()}</div><span className="absolute -top-1 -right-1 h-7 w-7 rounded-full bg-teal-600 border-2 border-white text-white text-sm font-bold flex items-center justify-center" title={platformLabel(item.platform)}>{badges[String(item.platform).toLowerCase()]||'•'}</span></div><button type="button" onClick={()=>applyProjectFilters({...dashboardFilters,publisher:item.account})} aria-label={'Filter dashboard by publisher '+item.account} className="text-sm text-slate-500 w-full truncate hover:underline" title={'Filter publisher: '+item.account}>{item.account}</button><strong className="text-teal-600 tabular-nums">{Number(item[key]||0).toLocaleString()}</strong><span className="text-xs text-slate-400">{topAccountsMetric==='engagement'?'engagements':'followers'}</span></div>)}</div>:<p className="text-sm text-slate-500">{topAccountsMetric==='followers'?'Follower counts are not available for the selected accounts.':'No account engagement available for this selection.'}</p>})()}
  <p className="text-xs text-slate-500">Engagement ranks accounts by summed reported engagement on captured posts, not by account popularity. Followers reflect reported account-level counts when supplied.</p>
 </section>
    </div>}
   </section>}
   {allOpen&&allCampaign&&<AssessmentProgressDialog
     title={'Assess all · '+allCampaign.name} run={allRun} loading={allBusy} error={allError}
     onRefresh={()=>refreshAll()} onResume={()=>resumeAssessment(allRun,allCampaign)}
     onClose={()=>setAllOpen(false)}
    />}
   {evidenceError&&<p role="alert" className="text-red-700 text-sm">{evidenceError}</p>}
  </div>
  </div>}
  {collectionDialog}
 </section>
}
