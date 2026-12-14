import {useEffect,useState} from 'react';

const provinces=['Aceh','Sumatera Utara','Sumatera Barat','Riau','Kepulauan Riau','Jambi','Bengkulu','Sumatera Selatan','Kepulauan Bangka Belitung','Lampung','Banten','DKI Jakarta','Jawa Barat','Jawa Tengah','DI Yogyakarta','Jawa Timur','Bali','Nusa Tenggara Barat','Nusa Tenggara Timur','Kalimantan Barat','Kalimantan Tengah','Kalimantan Selatan','Kalimantan Timur','Kalimantan Utara','Sulawesi Utara','Gorontalo','Sulawesi Tengah','Sulawesi Barat','Sulawesi Selatan','Sulawesi Tenggara','Maluku','Maluku Utara','Papua','Papua Barat','Papua Selatan','Papua Tengah','Papua Pegunungan','Papua Barat Daya'];
const channels=[['tiktok','TikTok'],['instagram','Instagram'],['youtube','YouTube'],['facebook','Facebook'],['x','X'],['threads','Threads'],['online_news','Online news'],['reddit','Reddit'],['linkedin','LinkedIn']];
const tones=[['negative','Negative'],['neutral','Neutral'],['positive','Positive'],['unclassified','Unclassified'],['pending','Pending assessment']];
const subjects=[['electoral','Electoral Operations'],['bawaslu','BAWASLU Reputation'],['both','Both'],['not_relevant','Not Relevant'],['unassessed','Unassessed'],['unresolved','Unresolved'],['needs_review','Needs reassessment']];
export const emptyDashboardFilters=()=>({date_from:'',date_to:'',keyword:'',platforms:[],sentiments:[],classifications:[],province:'',publisher:'',engagement_min:null,engagement_max:null});
const toggled=(items,key)=>items.includes(key)?items.filter(x=>x!==key):[...items,key];
const dateInWib=days=>{
 const values=new Intl.DateTimeFormat('en-GB',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:'Asia/Jakarta'}).formatToParts(new Date());
 const part=k=>values.find(p=>p.type===k).value;
 const today=new Date(Date.UTC(Number(part('year')),Number(part('month'))-1,Number(part('day'))));
 const from=new Date(today);from.setUTCDate(from.getUTCDate()-days+1);
 return [from.toISOString().slice(0,10),today.toISOString().slice(0,10)];
};
export default function ProjectDashboardFilters({active,onApply,onDraftChange,busy=false}){
 const [draft,setDraft]=useState(active),[period,setPeriod]=useState('all'),[advanced,setAdvanced]=useState(false),[needsApply,setNeedsApply]=useState(false);
 useEffect(()=>{setDraft(active);setPeriod(active.date_from||active.date_to?'custom':'all');setNeedsApply(false)},[active]);
 const set=(name,value)=>{
  const next={...draft,[name]:value};
  setDraft(next);setNeedsApply(true);onDraftChange?.(next);
 };
 useEffect(()=>{
  if(!needsApply||JSON.stringify(draft)===JSON.stringify(active))return;
  const timer=setTimeout(()=>{setNeedsApply(false);onApply(draft)},650);
  return ()=>clearTimeout(timer);
 },[draft,needsApply]);

 const pickRange=value=>{setPeriod(value);if(value==='custom')return;
  const [from,to]=value==='all'?['','']:dateInWib(Number(value));
  const next={...draft,date_from:from,date_to:to};
  setDraft(next);setNeedsApply(true);onDraftChange?.(next);
 };
 const chips=[
  ...(draft.date_from||draft.date_to?[draft.date_from+' – '+(draft.date_to||'latest')]:[]),
  ...(draft.platforms||[]).map(p=>channels.find(x=>x[0]===p)?.[1]||p),
  ...(draft.sentiments||[]).map(x=>tones.find(t=>t[0]===x)?.[1]||x),
  ...(draft.classifications||[]).map(x=>subjects.find(t=>t[0]===x)?.[1]||x),
  ...(draft.province?[draft.province]:[]),
  ...(draft.keyword?['Text: '+draft.keyword]:[]),
  ...(draft.publisher?['Publisher: '+draft.publisher]:[]),
  ...(draft.engagement_min!=null?['Engagement ≥ '+draft.engagement_min]:[]),
  ...(draft.engagement_max!=null?['Engagement ≤ '+draft.engagement_max]:[])
 ];
 return <section className="v18-dashboard-filterbar" aria-label="Dashboard-wide saved evidence filters">
  <div className="v18-dashboard-filter-head"><div><strong>Explore captured evidence</strong><p>Filters update the full monitoring overview automatically. Saved evidence only.</p></div><button type="button" className="v18-dashboard-clear" disabled={busy} onClick={()=>{const empty=emptyDashboardFilters();setDraft(empty);setNeedsApply(false);setPeriod('all');onDraftChange?.(empty);onApply(empty)}}>Reset all</button></div>
  <div className="v18-dashboard-filter-main">
   <label>Published<select value={period} onChange={e=>pickRange(e.target.value)}><option value="all">All dates</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="custom">Custom dates</option></select></label>
   <label className="v18-dashboard-keyword">Search captured text<input type="search" maxLength={120} placeholder="Keyword or phrase…" value={draft.keyword||''} onChange={e=>set('keyword',e.target.value)} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();onApply(draft)}}}/></label>
   <button type="button" className="v18-dashboard-more" aria-expanded={advanced} onClick={()=>setAdvanced(v=>!v)}>Filters {(draft.platforms.length+draft.sentiments.length+draft.classifications.length+Number(Boolean(draft.province))+Number(Boolean(draft.publisher))+Number(draft.engagement_min!=null)+Number(draft.engagement_max!=null))||''} <span aria-hidden="true">{advanced?'⌃':'⌄'}</span></button>
   <button type="button" className="v18-dashboard-apply" disabled={busy} onClick={()=>{setNeedsApply(false);onApply(draft)}}>{busy?'Applying…':needsApply?'Apply now':'Refresh results'}</button>
  </div>
  {period==='custom'&&<div className="v18-dashboard-filter-dates"><label>From<input type="date" value={draft.date_from||''} onChange={e=>set('date_from',e.target.value)}/></label><label>To<input type="date" value={draft.date_to||''} onChange={e=>set('date_to',e.target.value)}/></label></div>}
  {advanced&&<div className="v18-dashboard-filter-expanded">
   <fieldset><legend>Platforms</legend><div className="v18-dashboard-choice-grid">{channels.map(([key,label])=><label key={key}><input type="checkbox" checked={draft.platforms.includes(key)} onChange={()=>set('platforms',toggled(draft.platforms,key))}/>{label}</label>)}</div></fieldset>
   <fieldset><legend>Sentiment</legend><div className="v18-dashboard-choice-grid">{tones.map(([key,label])=><label key={key}><input type="checkbox" checked={draft.sentiments.includes(key)} onChange={()=>set('sentiments',toggled(draft.sentiments,key))}/>{label}</label>)}</div></fieldset>
   <fieldset><legend>Classification</legend><div className="v18-dashboard-choice-grid">{subjects.map(([key,label])=><label key={key}><input type="checkbox" checked={draft.classifications.includes(key)} onChange={()=>set('classifications',toggled(draft.classifications,key))}/>{label}</label>)}</div></fieldset>
   <div className="v18-dashboard-filter-extras">
    <label>Province or mentioned location<select value={draft.province||''} onChange={e=>set('province',e.target.value)}><option value="">All provinces</option>{provinces.map(x=><option key={x} value={x}>{x}</option>)}<option value="Unknown">Unknown / no recorded mention</option></select></label>
    <label>Publisher or handle<input type="search" maxLength={120} placeholder="Search publisher…" value={draft.publisher||''} onChange={e=>set('publisher',e.target.value)}/></label>
    <label>Min. total interactions<input type="number" min="0" placeholder="Any" value={draft.engagement_min??''} onChange={e=>set('engagement_min',e.target.value===''?null:Number(e.target.value))}/></label>
    <label>Max. total interactions<input type="number" min="0" placeholder="Any" value={draft.engagement_max??''} onChange={e=>set('engagement_max',e.target.value===''?null:Number(e.target.value))}/></label>
   </div>
   <p className="v18-dashboard-disclaimer">Locations mean recorded source metadata or explicit post mentions, not verified incident jurisdiction. Classifications require current saved two-layer assessments. Engagement excludes posts without reported metrics when a minimum or maximum is applied.</p>
  </div>}
  {needsApply&&<p className="v18-dashboard-filter-pending" role="status">Updating the dashboard with your latest filter choices…</p>}
  {chips.length>0&&<div className="v18-dashboard-active-filters" aria-label="Selected dashboard filters">{chips.map((x,i)=><span key={x+'-'+i}>{x}</span>)}</div>}
 </section>;
}
