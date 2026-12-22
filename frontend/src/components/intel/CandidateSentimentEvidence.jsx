import {useEffect,useMemo,useState} from 'react';
import {ExternalLink,X} from 'lucide-react';
import {registry} from './useIntel';
import {candidateSentimentEvidenceScope,candidateSentimentLeaders} from './candidateSentimentAggregate.mjs';
import {SENTIMENT_KEYS,SENTIMENT_COLORS} from './candidateIntelligenceTimeline.mjs';

const PAGE_SIZE=50;
const chunk=(a,n)=>Array.from({length:Math.ceil(a.length/n)},(_,i)=>a.slice(i*n,(i+1)*n));
const translations={
 en:{title:'Daily Intelligence',support:'Supporting Posts',candidates:'Top 3 Candidates',sentiment:'Sentiment',all:'All',posts:'posts',mentions:'Mentions',engagement:'Engagement',filter:'Filter supporting posts',viewAll:'View all posts',showLess:'Show top 3',more:'Load more posts',source:'Open original post',noSource:'Original link unavailable',empty:'No accessible saved posts match this date.',loading:'Loading saved posts…',partial:'Some saved posts are unavailable.',close:'Close daily intelligence',unknown:'Engagement unavailable',overlap:'A post can mention several candidates; candidate totals may overlap.',sortPosts:'Sorted by engagement',sortLatest:'Latest saved posts first',clear:'All candidates',noCandidates:'No candidates have saved posts on this date.',positive:'Positive',negative:'Negative',neutral:'Neutral'},
 id:{title:'Intelijen Harian',support:'Unggahan Pendukung',candidates:'3 Kandidat Teratas',sentiment:'Sentimen',all:'Semua',posts:'unggahan',mentions:'Penyebutan',engagement:'Interaksi',filter:'Saring unggahan pendukung',viewAll:'Lihat semua unggahan',showLess:'Tampilkan 3 teratas',more:'Muat unggahan lainnya',source:'Buka unggahan asli',noSource:'Tautan asli tidak tersedia',empty:'Tidak ada unggahan tersimpan yang dapat diakses pada tanggal ini.',loading:'Memuat unggahan tersimpan…',partial:'Sebagian unggahan tidak dapat diakses.',close:'Tutup intelijen harian',unknown:'Interaksi tidak tersedia',overlap:'Satu unggahan dapat menyebut beberapa kandidat; jumlah per kandidat dapat tumpang tindih.',sortPosts:'Diurutkan berdasarkan interaksi',sortLatest:'Unggahan terbaru terlebih dahulu',clear:'Semua kandidat',noCandidates:'Tidak ada kandidat dengan unggahan pada tanggal ini.',positive:'Positif',negative:'Negatif',neutral:'Netral'}
};
const byMetric=(metric,a,b)=>metric==='mentions'?
 String(b.published_at||'').localeCompare(String(a.published_at||''))||(Number(b.engagement_total)||0)-(Number(a.engagement_total)||0):
 (Number(b.engagement_total)||0)-(Number(a.engagement_total)||0)||String(b.published_at||'').localeCompare(String(a.published_at||''));
function mergePosts(previous,incoming,lookup,metric){
 const map=new Map(previous.map(p=>[String(p.source_group_id),{...p,candidates:[...p.candidates]}]));
 for(const {post,name,id} of incoming){
  const key=String(post.source_group_id||'');
  if(lookup&&!lookup.has(key))continue;
  if(!key)continue;
  const old=map.get(key);
  if(old){if(!old.candidateIds.includes(id)){old.candidateIds.push(id);old.candidates.push(name)};continue}
  map.set(key,{...post,tone:lookup?.get(key)||null,candidates:[name],candidateIds:[id]});
 }
 return [...map.values()].sort((a,b)=>byMetric(metric,a,b)||String(a.source_group_id).localeCompare(String(b.source_group_id)));
}
export default function CandidateSentimentEvidence({selection,candidates=[],metricCandidates=[],language,formatDate,formatNumber,onClose,containerRef}){
 const copy=translations[language==='id'?'id':'en'];
 const metric=selection.metric||'sentiment',sentimentMode=metric==='sentiment';
 const [filter,setFilter]=useState(selection.sentiment||'all');
 const [candidateId,setCandidateId]=useState('all');
 const [rows,setRows]=useState([]),[more,setMore]=useState([]),[busy,setBusy]=useState(true),[failure,setFailure]=useState(false);
 const [all,setAll]=useState(false),[limit,setLimit]=useState(20);
 const signature=JSON.stringify(candidates.map(c=>({id:c.id,sources:c.sources})));
 const scoped=useMemo(()=>candidateSentimentEvidenceScope(candidates,selection.date,filter),[signature,selection.date,filter]);
 const counts=useMemo(()=>Object.fromEntries(['all',...SENTIMENT_KEYS].map(tone=>
  [tone,candidateSentimentEvidenceScope(candidates,selection.date,tone).total])),[signature,selection.date]);
 const candidatesForDay=metricCandidates.filter(c=>c.daily?.some(x=>x.date===selection.date&&Number(x.mentions)>0));
 const ranking=sentimentMode?
  (filter==='all'?scoped.candidates.map(c=>({id:String(c.id),name:c.name,count:c.keys.length}))
    .sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)).slice(0,3):
   candidateSentimentLeaders(candidates,selection.date,filter,3)):
  candidatesForDay.map(c=>{
   const item=c.daily.find(x=>x.date===selection.date);
   return {id:String(c.id),name:c.name,count:Number(item?.[metric])||0};
  }).filter(c=>c.count>0).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)).slice(0,3);
 const lookup=useMemo(()=>{
  if(!sentimentMode)return null;
  const keys=new Set(scoped.candidates.flatMap(c=>c.keys)),result=new Map();
  for(const c of candidates)for(const src of c.sources||[]){
   if(keys.has(src.source_key)&&!result.has(src.source_key))result.set(src.source_key,src.tone);
  }
  return result;
 },[sentimentMode,scoped,signature]);
 const entries=sentimentMode?scoped.candidates.flatMap(c=>chunk(c.keys,2000).map(keys=>({id:String(c.id),name:c.name,keys,page:1}))):
  candidatesForDay.map(c=>({id:String(c.id),name:c.name,keys:null,page:1}));
 const request=async batchEntries=>{
  const found=[],next=[],failed=[];
  for(const five of chunk(batchEntries,5)){
   const results=await Promise.allSettled(five.map(e=>registry('independentWatchlistFeed',{
    relation:'ALL',sort:metric==='mentions'?'latest':'engagement',page:e.page,page_size:PAGE_SIZE,
    ...(sentimentMode?{evidence_source_keys:e.keys}:{evidence_published_on:selection.date})
   },e.id)));
   for(let i=0;i<five.length;i++){
    const e=five[i],res=results[i];
    if(res.status!=='fulfilled'||!Array.isArray(res.value?.posts)){failed.push(e);continue}
    for(const post of res.value.posts){
     if((!lookup||lookup.has(post.source_group_id))&&String(post.published_at||'').slice(0,10)===selection.date)
      found.push({post,name:e.name,id:e.id});
    }
    if(e.page*PAGE_SIZE<Number(res.value.total||0))next.push({...e,page:e.page+1});
   }
  }
  return {found,next,failed};
 };
 useEffect(()=>{
  let active=true;setRows([]);setMore([]);setBusy(true);setFailure(false);setAll(false);setLimit(20);setCandidateId('all');
  if(!entries.length){setBusy(false);return()=>{active=false}}
  request(entries).then(result=>{if(!active)return;setRows(mergePosts([],result.found,lookup,metric));
   setMore(result.next);setFailure(result.failed.length>0);setBusy(false);
  }).catch(()=>{if(active){setBusy(false);setFailure(true)}});
  return()=>{active=false};
 },[selection.date,metric,filter,signature,JSON.stringify(metricCandidates.map(c=>({id:c.id,daily:c.daily?.find(d=>d.date===selection.date)})))]);
 const loadMore=async()=>{
  if(busy||!more.length)return;setBusy(true);
  try{const result=await request(more);setRows(prev=>mergePosts(prev,result.found,lookup,metric));
   setMore(result.next);setFailure(old=>old||result.failed.length>0);setLimit(n=>n+50);
  }catch{setFailure(true)}finally{setBusy(false)}
 };
 const visible=rows.filter(p=>candidateId==='all'||p.candidateIds.includes(candidateId));
 const displayed=(all?visible.slice(0,limit):visible.slice(0,3));
 // Capture the viewport-aware placement once for this clicked selection.
 // Using stable coordinates relative to the chart prevents the overlay from
 // jumping when scrolling triggers other component renders.
 const [layout]=useState(()=>{
  const vw=typeof window!=='undefined'?window.innerWidth:1200,vh=typeof window!=='undefined'?window.innerHeight:800;
  const parent=containerRef?.current?.getBoundingClientRect();
  const anchor=selection.anchor||{x:(parent?.left||0)+(parent?.width||600)/2,y:(parent?.top||0)+140};
  const width=Math.min(440,Math.max(0,vw-24)),height=Math.min(490,Math.max(0,vh-24));
  const x=anchor.x+width+12<=vw-12?anchor.x+12:anchor.x-width-12;
  const left=Math.max(12,Math.min(vw-width-12,x))-(parent?.left||0);
  const top=Math.max(12,Math.min(vh-height-12,anchor.y-35))-(parent?.top||0);
  return {position:'absolute',left,top,width,maxHeight:height};
 });
 return <section role="dialog" aria-modal="false" aria-label={copy.title} data-testid="candidate-sentiment-evidence"
  style={layout} className="z-[100] flex flex-col overflow-hidden rounded-xl border border-[#e4e0e2] bg-white text-left shadow-[0_18px_48px_rgba(30,40,55,.24)]">
  <header className="flex shrink-0 items-start justify-between gap-2 border-b border-slate-100 px-4 py-3">
   <div><h3 className="text-sm font-bold text-slate-900">{copy.title}</h3>
    <p className="text-[11px] text-slate-500">{formatDate(selection.date)} · {copy[metric]} · {copy.support}</p></div>
   <button type="button" aria-label={copy.close} onClick={onClose} className="rounded-md p-1 text-slate-500 hover:bg-slate-100"><X size={16}/></button>
  </header>
  {sentimentMode&&<div className="flex shrink-0 flex-wrap gap-1.5 border-b border-slate-100 px-4 py-2.5" aria-label={copy.filter}>
   {['all',...SENTIMENT_KEYS].map(tone=><button type="button" key={tone} aria-pressed={tone===filter}
    className={'rounded-md border px-2 py-1 text-[11px] font-semibold '+(tone===filter?'border-[#365c9d] bg-[#eef3fa] text-[#365c9d]':'border-slate-200 text-slate-600')}
    onClick={()=>setFilter(tone)}>{tone==='all'?copy.all:copy[tone]} ({formatNumber(counts[tone])})</button>)}
  </div>}
  <div className="shrink-0 border-b border-slate-100 px-4 py-3" data-testid="candidate-top-three">
   <div className="mb-2 flex items-center justify-between"><strong className="text-xs text-slate-800">{copy.candidates}</strong>
    {candidateId!=='all'&&<button type="button" className="text-[11px] font-semibold text-[#801b24]" onClick={()=>setCandidateId('all')}>{copy.clear}</button>}</div>
   {ranking.length?<div className="space-y-1.5">{ranking.map((c,i)=><button type="button" key={c.id}
     aria-pressed={candidateId===c.id} data-testid="candidate-rank"
     onClick={()=>setCandidateId(old=>old===c.id?'all':c.id)}
     className={'flex w-full items-center gap-2 rounded-md px-2 py-1 text-left text-xs hover:bg-slate-50 '+(candidateId===c.id?'bg-[#eef3fa] ring-1 ring-[#365c9d]':'')}>
     <span className="w-4 shrink-0 text-[11px] font-bold text-slate-400">{i+1}</span>
     <span className="min-w-0 flex-1 truncate font-semibold text-slate-700">{c.name}</span>
     <span className="tabular-nums text-slate-600">{formatNumber(c.count)} {metric==='engagement'?copy.engagement:copy.posts}</span>
    </button>)}</div>:<p className="text-xs text-slate-500">{copy.noCandidates}</p>}
   {ranking.length>1&&<p className="mt-2 text-[10px] text-slate-500">{copy.overlap}</p>}
  </div>
  <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-4 pt-3 pb-2">
   <div className="mb-2 flex shrink-0 items-center justify-between gap-2">
    <strong className="text-xs text-slate-800">{copy.support}</strong>
    <span className="text-[10px] text-slate-500">{metric==='mentions'?copy.sortLatest:copy.sortPosts}</span>
   </div>
   <div className="min-h-0 flex-1 overflow-y-auto pr-1" data-testid="candidate-supporting-post-scroll">
    {busy&&!rows.length?<p role="status" className="py-6 text-center text-xs text-slate-500">{copy.loading}</p>:
     displayed.length?<div className="space-y-2" data-testid="candidate-sentiment-source-list">
      {displayed.map(post=><article key={post.source_group_id} data-testid="candidate-sentiment-source" className="rounded-lg border border-slate-200 bg-[#fcfcfd] p-3">
       <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
        {sentimentMode&&<span style={{color:SENTIMENT_COLORS[post.tone]||'#64748b'}} className="font-semibold">{copy[post.tone]||'—'}</span>}
        <span className="text-slate-500">{post.platform||'—'} · {post.engagement_total==null?copy.unknown:copy.engagement+': '+formatNumber(post.engagement_total)}</span>
       </div>
       <p className="line-clamp-3 whitespace-pre-wrap break-words text-xs leading-relaxed text-slate-800">{post.text||'—'}</p>
       <p className="mt-2 break-words text-[11px] text-slate-500">{post.candidates.join(' · ')}{post.author_name?' · '+post.author_name:''}</p>
       {post.url?<a href={post.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-[#801b24] hover:underline">{copy.source}<ExternalLink size={12}/></a>:<p className="mt-1 text-[11px] text-slate-400">{copy.noSource}</p>}
      </article>)}</div>:<p className="py-6 text-center text-xs text-slate-500">{copy.empty}</p>}
    {failure&&<p role="status" className="mt-2 text-[11px] text-amber-700">{copy.partial}</p>}
    {visible.length>3&&<button type="button" className="mt-3 text-xs font-semibold text-[#801b24] underline" onClick={()=>{setAll(v=>!v);setLimit(20)}}>{all?copy.showLess:copy.viewAll} ({formatNumber(sentimentMode?scoped.total:visible.length)})</button>}
    {all&&visible.length>limit&&<button type="button" className="mt-3 ml-3 text-xs font-semibold text-[#365c9d] underline" onClick={()=>setLimit(n=>n+20)}>{copy.more}</button>}
    {all&&more.length>0&&visible.length<=limit&&<button type="button" disabled={busy} onClick={loadMore} className="mt-3 ml-3 text-xs font-semibold text-[#365c9d] underline disabled:opacity-50">{busy?copy.loading:copy.more}</button>}
   </div>
  </div>
 </section>;
}
