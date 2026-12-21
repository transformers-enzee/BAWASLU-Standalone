import {useEffect,useMemo,useState} from 'react';
import {ExternalLink,X} from 'lucide-react';
import {registry} from './useIntel';
import {candidateSentimentEvidenceScope} from './candidateSentimentAggregate.mjs';
import {SENTIMENT_KEYS,SENTIMENT_COLORS} from './candidateIntelligenceTimeline.mjs';

const PAGE_SIZE=50;
const batches=(items,size)=>Array.from({length:Math.ceil(items.length/size)},(_,i)=>items.slice(i*size,(i+1)*size));
function combinedRows(previous,incoming,lookup){
 const rows=new Map(previous.map(row=>[row.source_group_id,{...row,candidates:[...row.candidates]}]));
 for(const {post,name} of incoming){
  const key=String(post.source_group_id||'');
  if(!lookup.has(key))continue;
  const old=rows.get(key);
  if(old){if(!old.candidates.includes(name))old.candidates.push(name);continue}
  rows.set(key,{...post,candidates:[name],tone:lookup.get(key)});
 }
 return [...rows.values()].sort((a,b)=>
   (Number(b.engagement_total)||0)-(Number(a.engagement_total)||0)||
   String(b.published_at||'').localeCompare(String(a.published_at||''))||
   String(a.source_group_id).localeCompare(String(b.source_group_id)));
}
const labels={
 en:{title:'Supporting posts',subtitle:'Actual classified Candidate Listening posts for this date',all:'All',filter:'Filter supporting posts',engagement:'Engagement',posts:'posts',viewAll:'View all posts',showLess:'Show top 3',more:'Load more posts',source:'Open original post',noSource:'Original link unavailable',missing:'No accessible saved posts match this selection.',loading:'Loading saved posts…',partial:'Some saved posts may no longer be accessible.',close:'Close supporting posts',hint:'Sorted by engagement; shared sources are counted once.',unknown:'Engagement unavailable'},
 id:{title:'Unggahan pendukung',subtitle:'Unggahan Pemantauan Kandidat yang terklasifikasi pada tanggal ini',all:'Semua',filter:'Saring unggahan pendukung',engagement:'Interaksi',posts:'unggahan',viewAll:'Lihat semua unggahan',showLess:'Tampilkan 3 teratas',more:'Muat unggahan lainnya',source:'Buka unggahan asli',noSource:'Tautan asli tidak tersedia',missing:'Tidak ada unggahan tersimpan yang dapat diakses untuk pilihan ini.',loading:'Memuat unggahan tersimpan…',partial:'Sebagian unggahan tersimpan mungkin sudah tidak dapat diakses.',close:'Tutup unggahan pendukung',hint:'Urut berdasarkan interaksi; sumber duplikat dihitung satu kali.',unknown:'Interaksi tidak tersedia'}
};
export default function CandidateSentimentEvidence({selection,candidates,language,formatDate,formatNumber,onClose}){
 const copy=labels[language==='id'?'id':'en'];
 // Anchor close to the selected SVG point or bar, and flip inward at screen
 // edges rather than pinning the evidence panel to the right of the chart.
 const viewportWidth=typeof window==='undefined'?1200:window.innerWidth;
 const viewportHeight=typeof window==='undefined'?800:window.innerHeight;
 const popupWidth=Math.min(490,Math.max(0,viewportWidth-24));
 const popupHeight=Math.min(460,Math.max(0,viewportHeight-24));
 const anchor=selection.anchor||{x:viewportWidth/2,y:viewportHeight/2};
 const nearRight=anchor.x+popupWidth+14<=viewportWidth-12;
 const left=Math.max(12,Math.min(viewportWidth-popupWidth-12,
  nearRight?anchor.x+14:anchor.x-popupWidth-14));
 const top=Math.max(12,Math.min(viewportHeight-popupHeight-12,anchor.y-55));
 const placement={position:'fixed',left,top,width:popupWidth,maxHeight:popupHeight};
 const [filter,setFilter]=useState(selection.sentiment||'all');
 const [rows,setRows]=useState([]),[more,setMore]=useState([]),[busy,setBusy]=useState(true),[failure,setFailure]=useState(false);
 const [all,setAll]=useState(false),[limit,setLimit]=useState(20);
 // This signature is stable across renders even if the page recreates its projection.
 const signature=JSON.stringify(candidates.map(c=>({id:c.id,sources:c.sources})));
 const scoped=useMemo(()=>candidateSentimentEvidenceScope(candidates,selection.date,filter),[signature,selection.date,filter]);
 const counts=useMemo(()=>Object.fromEntries(['all',...SENTIMENT_KEYS].map(tone=>[
  tone,candidateSentimentEvidenceScope(candidates,selection.date,tone).total
 ])),[signature,selection.date]);
 const lookup=useMemo(()=>{
  const accepted=new Set(scoped.candidates.flatMap(c=>c.keys)),result=new Map();
  for(const candidate of candidates)for(const source of candidate.sources||[]){
   if(accepted.has(source.source_key)&&!result.has(source.source_key))result.set(source.source_key,source.tone);
  }
  return result;
 },[signature,scoped]);
 const request=async entries=>{
  const found=[],next=[],failed=[];
  // Bound concurrency; do not load source excerpts for the whole reporting period.
  for(const chunk of batches(entries,5)){
   const responses=await Promise.allSettled(chunk.map(entry=>registry('independentWatchlistFeed',{
    relation:'ALL',sort:'engagement',page:entry.page,page_size:PAGE_SIZE,
    evidence_source_keys:entry.keys
   },entry.id)));
   for(let i=0;i<chunk.length;i++){
    const entry=chunk[i],response=responses[i];
    if(response.status!=='fulfilled'||!Array.isArray(response.value?.posts)){
     failed.push(entry);continue;
    }
    const value=response.value;
    for(const post of value.posts||[]){
     if(lookup.has(post.source_group_id)&&String(post.published_at||'').slice(0,10)===selection.date)
      found.push({post,name:entry.name});
    }
    if((entry.page*PAGE_SIZE)<Number(value.total||0))next.push({...entry,page:entry.page+1});
   }
  }
  return {found,next,failed};
 };
 useEffect(()=>{
  let active=true;setRows([]);setMore([]);setBusy(true);setFailure(false);setAll(false);setLimit(20);
  if(!scoped.candidates.length){setBusy(false);return ()=>{active=false}};
  const entries=scoped.candidates.flatMap(c=>batches(c.keys,2000).map(keys=>({...c,keys,page:1})));
  request(entries).then(({found,next,failed})=>{
   if(!active)return;
   setRows(combinedRows([],found,lookup));setMore(next);setFailure(failed.length>0);
   setBusy(false);
  }).catch(()=>{if(active){setFailure(true);setBusy(false)}});
  return ()=>{active=false};
 },[selection.date,filter,signature]);
 const loadMore=async()=>{
  if(busy||!more.length)return;
  setBusy(true);
  try{
   const result=await request(more);setRows(prev=>combinedRows(prev,result.found,lookup));
   setMore(result.next);setFailure(old=>old||result.failed.length>0);
   setLimit(n=>n+50);
  }catch{setFailure(true)}
  finally{setBusy(false)}
 };
 const displayed=all?rows.slice(0,limit):rows.slice(0,3);
 return <section role="dialog" aria-modal="false" aria-label={copy.title} data-testid="candidate-sentiment-evidence"
  style={placement} className="z-[100] flex flex-col overflow-hidden rounded-xl border border-[#e4e0e2] bg-white text-left shadow-[0_18px_48px_rgba(30,40,55,.24)]">
  <div className="flex shrink-0 items-start justify-between gap-3 border-b border-slate-100 px-4 py-3">
   <div className="min-w-0"><h3 className="text-sm font-bold text-[#26313e]">{copy.title}</h3>
    <p className="mt-0.5 text-[11px] text-slate-500">{formatDate(selection.date)} · {copy.subtitle}</p></div>
   <button type="button" aria-label={copy.close} onClick={onClose} className="rounded-md p-1 text-slate-500 hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-[#365c9d]"><X size={16}/></button>
  </div>
  <div className="min-h-0 overflow-y-auto px-4 py-3">
   <div className="mb-3 flex flex-wrap gap-1.5" aria-label={copy.filter}>
    {['all',...SENTIMENT_KEYS].map(key=><button type="button" key={key} aria-pressed={filter===key}
     className={'rounded-md border px-2 py-1 text-[11px] font-semibold '+(filter===key?'border-[#365c9d] bg-[#eef3fa] text-[#365c9d]':'border-slate-200 text-slate-600 hover:bg-slate-50')}
     onClick={()=>setFilter(key)}>
     {key==='all'?copy.all:(key==='positive'?language==='id'?'Positif':'Positive':key==='neutral'?language==='id'?'Netral':'Neutral':language==='id'?'Negatif':'Negative')} ({formatNumber(counts[key])})
    </button>)}
   </div>
   <p className="mb-2 text-[11px] text-slate-500">{copy.hint}</p>
   {busy&&!rows.length?<p role="status" className="py-5 text-center text-xs text-slate-500">{copy.loading}</p>:
    displayed.length?<div className="space-y-2" data-testid="candidate-sentiment-source-list">
     {displayed.map(post=><article key={post.source_group_id} data-testid="candidate-sentiment-source" className="rounded-lg border border-slate-200 bg-[#fcfcfd] p-3">
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
       <span className="inline-flex items-center gap-1.5 font-semibold" style={{color:SENTIMENT_COLORS[post.tone]}}>
        <i className="h-2 w-2 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[post.tone]}}/>{post.tone==='positive'?(language==='id'?'Positif':'Positive'):post.tone==='negative'?(language==='id'?'Negatif':'Negative'):(language==='id'?'Netral':'Neutral')}
       </span><span className="text-slate-500">{post.platform||'—'} · {post.engagement_total==null?copy.unknown:copy.engagement+': '+formatNumber(post.engagement_total)}</span>
      </div>
      <p className="line-clamp-3 whitespace-pre-wrap break-words text-xs leading-relaxed text-slate-800">{post.text||'—'}</p>
      <p className="mt-2 break-words text-[11px] text-slate-500">{[...new Set(post.candidates)].join(' · ')}{post.author_name?' · '+post.author_name:''}</p>
      {post.url?<a href={post.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-flex items-center gap-1 text-[11px] font-semibold text-[#801b24] hover:underline">{copy.source}<ExternalLink size={12}/></a>:<p className="mt-1 text-[11px] text-slate-400">{copy.noSource}</p>}
     </article>)}
    </div>:<p className="py-5 text-center text-xs text-slate-500">{copy.missing}</p>}
   {failure&&<p role="status" className="mt-2 text-[11px] text-amber-700">{copy.partial}</p>}
   {rows.length>3&&<button type="button" className="mt-3 text-xs font-semibold text-[#801b24] underline" onClick={()=>{setAll(v=>!v);setLimit(20)}}>{all?copy.showLess:copy.viewAll} ({formatNumber(scoped.total)})</button>}
   {all&&rows.length>limit&&<button type="button" className="mt-3 ml-3 text-xs font-semibold text-[#365c9d] underline" onClick={()=>setLimit(n=>n+20)}>{copy.more}</button>}
   {all&&more.length>0&&rows.length<=limit&&<button type="button" disabled={busy} onClick={loadMore} className="mt-3 ml-3 text-xs font-semibold text-[#365c9d] underline disabled:opacity-50">{busy?copy.loading:copy.more}</button>}
  </div>
 </section>;
}
