import {useState,useRef,useEffect,useId} from 'react';
import {Link,useOutletContext} from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import WelcomeScreen from '../components/dania/WelcomeScreen.jsx';
import ResponseActions from '../components/dania/ResponseActions.jsx';
import DaniaCharts,{visibleCharts} from '../components/dania/DaniaCharts.jsx';
import '../components/dania/workspace.css';
import {citationCatalog,compactSelection,citationName,citedIds,sourceKind} from '../lib/daniaCitations.js';
import {verifiedReadingGroups,claimReadingText} from '../lib/daniaAnswerLayout.js';
import {canExpandSavedChats,savedChatsForDisplay,historyLabel,HISTORY_FILTERS} from '../lib/daniaSavedChats.js';
import {ArrowRight,Paperclip,Link2,Trash2,Plus,Download,FileText,Loader2,Sparkles,ShieldCheck,Globe2,RotateCcw,Save,Share2,Bookmark,Mail,MessageCircle,Copy,Check,X,Pencil,MessagesSquare,History,Search,ChevronDown,ChevronUp,BookOpen} from 'lucide-react';

const MODES=[['WEB_ONLY','Web only','Default research; authorised named documents with relevant official web support; no SmartRadar records'],
 ['WEB_SMARTRADAR','Web + SmartRadar','Read public and authorised saved sources'],
 ['SMARTRADAR_ONLY','SmartRadar only','Authorised saved sources; no new public search']];
const makeId=()=>{
 if(window.crypto?.randomUUID)return window.crypto.randomUUID();
 const bytes=window.crypto.getRandomValues(new Uint8Array(16));
 bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
 const h=Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
 return [h.slice(0,8),h.slice(8,12),h.slice(12,16),h.slice(16,20),h.slice(20)].join('-');
};
const headers=()=>({Authorization:'Bearer '+(window.localStorage.getItem('bawaslu_access_token')||'')});
async function request(url,options={}){
 const res=await fetch(url,{cache:'no-store',...options,headers:{...headers(),...(options.headers||{})}});
 const data=await res.json().catch(()=>({}));
 if(!res.ok){const error=Error(typeof data.detail==='string'?data.detail:data.detail?.message||'Request failed ('+res.status+')');error.code=data.detail?.code;throw error;}
 return data;
}
// DANIA-only simple pipe tables, using the existing Markdown parser.
// Convert only complete paragraph blocks with an explicit delimiter row.
// Fenced code, malformed tables and ambiguous pipes remain ordinary Markdown.
function daniaPipeTables(){
 const parser=this;
 const cells=line=>{
  const value=line.trim();
  if(!value.includes('|')||value.includes('\\|')||value.includes('\x60'))return null;
  return value.replace(/^\|/,'').replace(/\|$/,'').split('|').map(x=>x.trim());
 };
 const element=(tag,children,props={})=>({type:'daniaTableElement',data:{hName:tag,hProperties:props},children});
 return (tree,file)=>{
  const source=String(file.value||'');
  function visit(parent){
   if(!Array.isArray(parent.children))return;
   parent.children=parent.children.flatMap(node=>{
    if(node.type!=='paragraph'){visit(node);return node}
    const start=node.position?.start?.offset,end=node.position?.end?.offset;
    if(!Number.isInteger(start)||!Number.isInteger(end))return node;
    const raw=source.slice(start,end);
    const lines=raw.split(/\r?\n/);
    // Repair only clearly enumerated root paragraphs, without changing the
    // stored answer, citation ownership or legal numbering. Never touch code.
    if(parent===tree&&lines.length===1&&!raw.includes('\x60')){
     const markers=[...raw.matchAll(/(?:^|:\s+|;\s+)([1-9]\d?)[.)]\s+(?=\S)/g)];
     if(markers.length>=2&&markers.length<=40&&markers.every((m,i)=>Number(m[1])===Number(markers[0][1])+i)){
      const first=markers[0];
      const intro=raw.slice(0,first.index+(first[0].startsWith(':')?1:0)).trim();
      if(!first.index||first[0].startsWith(':')){
       const items=markers.map((m,i)=>raw.slice(m.index+m[0].length,markers[i+1]?.index??raw.length).trim());
       if(items.every(x=>x.length>0)){
        const parsed=parser.parse((intro?intro+'\n\n':'')+items.map((x,i)=>(Number(first[1])+i)+'. '+x).join('\n')).children;
        const list=parsed[parsed.length-1];
        if(list?.type==='list'&&list.ordered&&list.children.length===items.length)return parsed;
       }
      }
     }
    }
    if(parent===tree&&lines.length>=2&&lines.length<=42){
     const first=lines.findIndex(line=>/^[•●▪]\s+\S/.test(line));
     if(first>=0&&first<=1&&lines.slice(first).length>=2&&lines.slice(first).every(line=>/^[•●▪]\s+\S/.test(line))){
      const parsed=parser.parse((first?lines[0]+'\n\n':'')+lines.slice(first).map(line=>line.replace(/^[•●▪]\s+/,'- ')).join('\n')).children;
      if(parsed[parsed.length-1]?.type==='list')return parsed;
     }
    }
    // CommonMark requires a blank line before an ordered list starting at
    // a number other than 1. Repair only a root paragraph consisting of
    // one introduction line followed by a consecutive, single-line list.
    // Do not rewrite source text, nested content, code or ambiguous numbers.
    if(parent===tree&&lines.length>=3&&lines.length<=21){
     const markers=lines.slice(1).map(line=>/^([1-9]\d?)\. +\S/.exec(line));
     if(markers.every(Boolean)&&Number(markers[0][1])>1&&
        markers.every((m,i)=>Number(m[1])===Number(markers[0][1])+i)){
      const parsed=parser.parse(lines[0]+'\n\n'+lines.slice(1).join('\n')).children;
      if(parsed.length===2&&parsed[0].type==='paragraph'&&parsed[1].type==='list'&&
         parsed[1].ordered&&parsed[1].start===Number(markers[0][1])&&parsed[1].children.length===markers.length)
       return parsed;
     }
    }
    if(lines.length<3||lines.length>121)return node;
    const rows=lines.map(cells);
    if(rows.some(r=>!r)||rows[0].length<2||rows[0].length>10||rows.some(r=>r.length!==rows[0].length))return node;
    if(!rows[1].every(c=>/^:?-{3,}:?$/.test(c)))return node;
    const align=rows[1].map(c=>c.endsWith(':')?(c.startsWith(':')?'center':'right'):'left');
    function inline(value){
     if(!value)return [];
     const parsed=parser.parse(value);
     return parsed.children.length===1&&parsed.children[0].type==='paragraph'?parsed.children[0].children:[{type:'text',value}];
    }
    const row=(values,header)=>element('tr',values.map((value,i)=>element(header?'th':'td',inline(value),{align:align[i],...(header?{scope:'col'}:{})})));
    return element('table',[element('thead',[row(rows[0],true)]),element('tbody',rows.slice(2).map(r=>row(r,false)))]);
   });
  }
  visit(tree);
 };
}
// Group only adjacent, authorised citation tokens in the parsed Markdown.
// Ordinary prose, headings, code, and evidence ownership are unchanged.
function citationRuns(resolve,groups){
 return ()=>tree=>{
  function walk(parent){
   if(!Array.isArray(parent.children))return;
   const nodes=parent.children.flatMap(node=>{
    if(node.type!=='text'){
     if(!['link','linkReference','code','inlineCode'].includes(node.type))walk(node);
     return [node];
    }
    const out=[];let end=0;
    for(const m of node.value.matchAll(/\[\[([A-Z0-9:_-]{3,80})\]\]/g)){
     if(m.index>end)out.push({type:'text',value:node.value.slice(end,m.index)});
     const url='#dania-source-'+m[1];
     if(resolve(url))out.push({type:'link',url,children:[{type:'text',value:m[1]}]});
     end=m.index+m[0].length;
    }
    if(!end)return [node];
    if(end<node.value.length)out.push({type:'text',value:node.value.slice(end)});
    return out;
   });
   const result=[];
   for(let i=0;i<nodes.length;i++){
    const node=nodes[i],first=node.type==='link'&&resolve(node.url);
    if(!first){result.push(node);continue}
    const entries=[first];let last=i;
    while(last+1<nodes.length){
     let next=last+1;
     while(nodes[next]?.type==='text'&&!nodes[next].value.trim())next++;
     const source=nodes[next]?.type==='link'&&resolve(nodes[next].url);
     if(!source)break;
     entries.push(source);last=next;
    }
    const key='#dania-citation-group-'+groups.size;
    groups.set(key,entries);
    result.push({type:'link',url:key,children:[{type:'text',value:first.label}]});
    i=last;
   }
   parent.children=result;
  }
  walk(tree);
 };
}
function CitationCluster({entries,onSources,referencePanelId}){
 const {primary,extra}=compactSelection(entries);
 const [expanded,setExpanded]=useState(false);
 const moreId='dania-more-'+useId().replace(/:/g,'');
 function chip(s){
  const direct=s.originalUrl;
  const target=direct||s.privateTarget||(referencePanelId?'#'+referencePanelId:'#');
  const label=s.label+' · '+citationName(s);
  return <a key={s.id} data-citation-id={s.label} href={target} title={s.title||s.filename||label}
    target={direct?'_blank':undefined} rel={direct?'noopener noreferrer':undefined}
    className="dania-inline-citation" onClick={direct?undefined:e=>{
     if(s.privateTarget){
      const row=document.getElementById(s.privateTarget.slice(1));
      if(row){row.open=true;if(row.parentElement?.tagName==='DETAILS')row.parentElement.open=true;row.scrollIntoView({block:'nearest'});}
     }else{e.preventDefault();onSources?.([s.id]);}
    }}>{label}</a>;
 }
 return <span data-testid="dania-citation-cluster" className="dania-citation-cluster">
  {primary.map(chip)}
  {!!extra.length&&<button type="button" className="dania-inline-citation dania-more-citations" aria-expanded={expanded} aria-controls={moreId}
   title={expanded?'Hide additional sources':'Show '+extra.length+' additional sources'} onClick={()=>setExpanded(v=>!v)}>{expanded?'Less':'+'+extra.length}</button>}
  {!!extra.length&&<span id={moreId} hidden={!expanded}>{expanded&&extra.map(chip)}</span>}
 </span>;
}
function Markdown({value,trail,privateLinks,onSources,referencePanelId}){
 const catalog=citationCatalog(trail?.sources||[]);
 const {byId,byUrl}=catalog;
 const groups=new Map();
 const resolve=href=>privateLinks?.get(href)||byUrl.get(href)||(href?.startsWith('#dania-source-')?byId.get(href.slice('#dania-source-'.length)):null);
 return <div className="dania-rich-answer">
  <ReactMarkdown remarkPlugins={[daniaPipeTables,citationRuns(resolve,groups)]} components={{
   a:({href,children})=>{
    const entries=groups.get(href);
    const source=resolve(href);
    return entries||source?<CitationCluster key={(entries||[source]).map(s=>s.id).join('|')} entries={entries||[source]} onSources={onSources} referencePanelId={referencePanelId}/>:<span>{children}</span>;
   },
   h1:({children})=><h2>{children}</h2>,
   h2:({children})=><h3>{children}</h3>,
   h3:({children})=><h4>{children}</h4>,
   ol:({children,start})=><ol start={start}>{children}</ol>,
   table:({children})=><div className="dania-table-scroll" role="region" aria-label="Answer table" tabIndex={0}><table className="dania-answer-table">{children}</table></div>,
   th:({children,align})=><th scope="col" style={{textAlign:align||'left'}}>{children}</th>,
   td:({children,align})=><td style={{textAlign:align||'left'}}>{children}</td>,
  }}>{String(value||'')}</ReactMarkdown>
 </div>;
}
function useReferencePanel(turnId){
 const panel=useRef(null);
 const id='dania-sources-'+useId().replace(/:/g,'');
 const [selected,setSelected]=useState(null);
 useEffect(()=>setSelected(null),[turnId]);
 function show(ids){
  setSelected(ids);
  if(panel.current){
   panel.current.open=true;
   requestAnimationFrame(()=>{
    panel.current?.scrollIntoView({block:'nearest',behavior:'smooth'});
    panel.current?.querySelector('summary')?.focus({preventScroll:true});
   });
  }
 }
 return {panel,id,selected,show,clear:()=>setSelected(null)};
}
function Trail({result,answer,controls,showConsulted=true}){
 const t=result.research_trail||{};
 const catalog=citationCatalog(t.sources||[]);
 const used=citedIds(answer||result.answer,catalog);
 const cited=catalog.rows.filter(s=>used.has(s.id));
 const other=catalog.rows.filter(s=>!used.has(s.id));
 const visible=controls?.selected?catalog.rows.filter(s=>controls.selected.includes(s.id)):cited;
 const incomplete=(t.warnings||[]).filter(w=>/partial|unavailable|insufficient|not authorized|could not be|no matching|not all|limit reached|incomplete|no internal records|no attributable|not established/i.test(String(w)));
 function row(s){
  const title=s.title||'Saved reference';
  const date=String(s.published_at||'').slice(0,10);
  return <li key={s.id} data-testid="dania-source-row" className="flex gap-2 py-1.5 min-w-0">
   <span className="shrink-0 font-semibold text-[#802536]">[{s.label}]</span>
   <div className="min-w-0 flex-1">
    {s.originalUrl?<a href={s.originalUrl} target="_blank" rel="noopener noreferrer" className="dania-citation break-words">{title}</a>:<span className="break-words font-medium">{title}</span>}
    <p className="text-[11px] text-slate-500">{sourceKind(s)}{date?' · '+date:''}{s.section&&s.prefix!=='R'?' · '+s.section:''}</p>
    {!s.originalUrl&&<details open={controls?.selected?.length===1&&controls.selected[0]===s.id?true:undefined} className="mt-1 text-[11px] text-slate-600"><summary className="cursor-pointer">Source details</summary>
     <p className="break-words">{s.id}{s.section?' · '+s.section:''}</p>
     {/Original record IDs:/i.test(s.reason||'')&&<p>{String(s.reason).split(/Original record IDs:/i)[1].trim().replace(/^/,'Original record IDs: ')}</p>}
     {s.type==='SAVED_RADAR_SUMMARY'&&<p>Computed from saved monitoring records; not a confirmed legal finding.</p>}
    </details>}
   </div>
  </li>;
 }
 return <details id={controls?.id} ref={controls?.panel} data-testid="dania-research-trail" className="dania-sources">
  <summary onClick={controls?.clear} className="dania-sources-toggle"><BookOpen size={14}/> Sources · {cited.length}{incomplete.length?' · limited coverage':''} <ChevronDown size={12}/></summary>
  <div className="mt-2 text-xs text-slate-700">
   {controls?.selected&&<div className="flex items-center justify-between gap-2 pb-1.5"><span>{visible.length} supporting {visible.length===1?'source':'sources'}</span><button type="button" onClick={controls.clear} className="text-[#802536] underline">Show all</button></div>}
   {visible.length?<ul className="divide-y divide-slate-100">{visible.map(row)}</ul>:<p className="py-1.5 text-slate-500">No attributable source cited in this answer.</p>}
   {showConsulted&&!controls?.selected&&other.length>0&&<details className="mt-2 border-t border-slate-100 pt-2">
    <summary className="cursor-pointer text-slate-500">Other consulted sources ({other.length})</summary>
    <ul className="mt-1 divide-y divide-slate-100">{other.map(row)}</ul>
   </details>}
   {(t.searched_at||incomplete.length>0||t.read_public_count!=null||t.saved_count!=null)&&<details className="mt-2 border-t border-slate-100 pt-2">
    <summary className="cursor-pointer font-medium text-slate-600">Research details{incomplete.length?' · limited coverage':''}</summary>
    {t.searched_at&&<p className="mt-1">Consulted: {String(t.searched_at).slice(0,10)}</p>}
    {t.read_public_count!=null&&<p className="mt-1">Public pages read: {t.read_public_count}</p>}
    {t.saved_count!=null&&<p className="mt-1">Saved references supplied: {t.saved_count}</p>}
    {t.mixed_sources&&<div data-testid="dania-mixed-coverage" className="mt-1 text-slate-600">
     <p>WWW citations used: {t.mixed_sources.public_cited??0} · SmartRadar citations used: {t.mixed_sources.monitoring_cited??0}</p>
     <p>Authorized saved posts supplied: {t.mixed_sources.monitoring_posts??0}{Number.isInteger(t.mixed_sources.matched_groups)?' · Matched source groups: '+t.mixed_sources.matched_groups:''}</p>
     {Number.isInteger(t.mixed_sources.projects_checked)&&<p>Projects checked: {t.mixed_sources.projects_checked} · Watchlists checked: {t.mixed_sources.watchlists_checked}</p>}
     {t.mixed_sources.status==='BOTH_CITED'?<p>Both source groups cited.</p>:t.mixed_sources.status==='PARTIAL_FALLBACK'?<p>Partial synthesis; verified saved-record summary retained.</p>:t.mixed_sources.status==='NO_MATCHING_MONITORING'?<p>No matching authorized monitoring records.</p>:t.mixed_sources.status==='PUBLIC_UNAVAILABLE'?<p>Readable public evidence unavailable.</p>:t.mixed_sources.status==='UNAVAILABLE_OR_PARTIAL'?<p>Monitoring retrieval unavailable or partial.</p>:t.mixed_sources.status==='INCOMPLETE_SYNTHESIS'?<p>Source integration incomplete.</p>:null}
    </div>}
    {incomplete.length>0&&<p className="mt-1 text-amber-800">Some sources or requested evidence may be unavailable or incomplete. Review cited evidence before relying on the findings.</p>}
   </details>}
   {!!cited.some(s=>s.prefix==='R')&&<p className="mt-2 text-[11px] text-slate-500">Saved monitoring evidence may contain allegations. Verify before treating them as confirmed violations.</p>}
  </div>
 </details>;
}
function Response({item,conversationId,sourceMode,activeSourceMode,savedChatId,actionsDisabled,onFollowUp,onShare,onDraftChange,onDraftSave}){
 const a=item.answer||{},t=item.research_trail||{},table=a.table||{};
 const [draft,setDraft]=useState(a.draft||'');
 const [variant,setVariant]=useState(null);
 const [variants,setVariants]=useState(item.response_variants||{});
 const [includeTrail,setIncludeTrail]=useState(false);
 const referencePanel=useReferencePanel(item.turn_id);
 const sourceById=citationCatalog(t.sources||[]).byId;
 const primary=!variant&&!a.draft&&a.visual_primary===true&&visibleCharts(a.charts,sourceById).length>0;
 const hideTable=!variant&&a.hide_statistical_table===true&&(primary||!a.charts?.length);

 useEffect(()=>{referencePanel.clear()},[variant]);
 const [working,setWorking]=useState('');
 const [error,setError]=useState('');
 async function download(ext){
  setWorking('Generating '+ext.toUpperCase()+'…');setError('');
  try{
   const r=await fetch('/api/dania-ai/export/'+ext,{method:'POST',headers:{'Content-Type':'application/json',...headers()},
    body:JSON.stringify({conversationId,turnId:item.turn_id,sourceMode,editedText:a.draft?draft:'',includeResearchTrail:ext==='pdf'&&includeTrail})});
   if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.detail||'Export failed');}
   const blob=await r.blob();if(!blob.size)throw Error('Empty file');
   const url=URL.createObjectURL(blob),node=document.createElement('a');
   node.href=url;node.download='SmartRadar_DANIA_'+item.turn_id.slice(0,10)+'.'+ext;
   document.body.appendChild(node);node.click();node.remove();
   setTimeout(()=>URL.revokeObjectURL(url),5000);
   setWorking(ext.toUpperCase()+' downloaded');
  }catch(ex){setError(String(ex.message||ex)+'. The conversation is unchanged.');setWorking('')}
 }
 return <article data-testid="dania-response" className="dania-response space-y-4 rounded-2xl border border-slate-200 bg-white p-4 md:p-5">
  <div className="flex flex-wrap justify-between gap-2">
   <strong className="flex items-center gap-2 text-sm text-[#173950]"><Sparkles size={17}/> DANIA AI · {item.mode==='GENERAL_RESEARCH'?'General Research':'BAWASLU Action · '+item.action_mode}</strong>
   <span className="text-xs text-slate-500">For review</span>
  </div>
  <ResponseActions item={item} variants={variants} selected={variant} onSelect={setVariant} disabled={actionsDisabled} canTransform={!!savedChatId&&activeSourceMode===sourceMode} onTransform={async(action,language)=>{const result=await request("/api/dania-ai/saved/"+encodeURIComponent(savedChatId)+"/response-action",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({conversationId,turnId:item.turn_id,sourceMode:activeSourceMode,action,language})});if(result.turn_id!==item.turn_id||result.conversation_id!==conversationId)throw Error("Response identity mismatch");setVariants(v=>({...v,[result.variant.key]:result.variant}));setVariant(result.variant);}}/>
  {variant&&<p data-testid="dania-variant-label" className="rounded-lg bg-sky-50 px-3 py-2 text-xs text-[#173950]">{variant.label} · AI reformatted version, not independently verified. Original answer retained.</p>}
  <div data-testid="dania-answer" className="dania-answer-text"><Markdown value={variant?variant.text:a.body} trail={t} onSources={referencePanel.show} referencePanelId={referencePanel.id}/></div>
  {primary&&<DaniaCharts charts={a.charts} sourceById={sourceById} primary renderCitations={entries=><CitationCluster entries={entries} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>}/>}
  {!variant&&!hideTable&&!!table.columns?.length&&<section className="space-y-2">
   <details open={a.collapse_redundant_table!==true}
    data-testid={a.collapse_redundant_table===true?'dania-collapsed-table':undefined}
    className="space-y-2">
    {a.collapse_redundant_table===true&&<summary className="cursor-pointer text-sm font-semibold text-[#173950]">View detailed comparison table</summary>}
    <h3 className="text-sm font-bold">{table.title||'Structured comparison'}</h3>
    <div className="dania-table-scroll" role="region" aria-label="Structured comparison table" tabIndex={0}>
     <table className="dania-answer-table"><thead><tr>
      {table.columns.map((x,i)=><th key={i} scope="col">{x}</th>)}</tr></thead>
      <tbody>{(table.rows||[]).map((row,i)=><tr key={i}>
       {table.columns.map((_,j)=><td key={j}><Markdown value={row[j]||''} trail={t} onSources={referencePanel.show} referencePanelId={referencePanel.id}/></td>)}</tr>)}</tbody>
     </table>
    </div>
   </details>
  </section>}
  {!variant&&!!a.draft&&<section className="space-y-2">
   <h3 className="text-sm font-bold">Editable deliverable · review before use</h3>
   <textarea aria-label="DANIA AI editable draft" rows={9} value={draft} onChange={e=>{setDraft(e.target.value);onDraftChange?.(item.turn_id,e.target.value);}}
     onBlur={()=>onDraftSave?.(item.turn_id,draft)}
    className="w-full rounded-lg border border-slate-300 p-3 text-xs leading-6"/>
   <div className="flex flex-wrap gap-2">
    <button type="button" className="intel-ghost text-xs" onClick={()=>onFollowUp('Shorten the previous draft while retaining evidence caveats.',item.turn_id,draft)}>Shorten</button>
    <button type="button" className="intel-ghost text-xs" onClick={()=>onFollowUp('Change the audience for the earlier draft and preserve citations.',item.turn_id,draft)}>Change audience</button>
    <button type="button" className="intel-ghost text-xs" onClick={async()=>{try{await navigator.clipboard.writeText(draft);setWorking('Copied')}catch{setError('Copy unavailable')}}}>Copy</button>
   </div>
  </section>}
  {!variant&&!!a.open_questions?.length&&<details className="text-xs"><summary className="cursor-pointer font-semibold">Open questions and assumptions</summary>
   <ul className="list-disc pl-5">{a.open_questions.map((x,i)=><li key={i}><Markdown value={x} trail={t} onSources={referencePanel.show} referencePanelId={referencePanel.id}/></li>)}</ul>
  </details>}
  {!variant&&!primary&&!a.draft&&<DaniaCharts charts={a.charts} sourceById={citationCatalog(t.sources||[]).byId}
    renderCitations={entries=><CitationCluster entries={entries} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>}/>}
  <div className="flex flex-wrap items-center gap-2">
   <span className="text-xs font-bold text-[#173950]">{variant?"Download original":"Download"}</span>
   {['pdf','docx','xlsx'].map(ext=><button type="button" key={ext} onClick={()=>download(ext)}
    disabled={working.startsWith('Generating')} className="intel-ghost text-xs">
    <Download size={14}/>{ext==='docx'?'Word':ext==='xlsx'?'Excel':'PDF'}</button>)}
   <label className="flex items-center gap-1.5 text-xs text-slate-700">
    <input type="checkbox" checked={includeTrail} onChange={e=>setIncludeTrail(e.target.checked)}
      aria-label="Include detailed Research Trail appendix in PDF"/> Detailed references appendix (PDF)
   </label>
   <button type="button" className="intel-ghost text-xs" onClick={()=>onShare?.(item.turn_id)}>
    <Share2 size={14}/> {variant?"Share original":"Share"}</button>
   <button type="button" className="intel-ghost text-xs" onClick={()=>onFollowUp('Challenge this conclusion and consider alternative interpretations.',item.turn_id)}>
    <RotateCcw size={13}/> Challenge finding</button>
  </div>
  {working&&<p role="status" className="text-xs text-slate-600">{working}</p>}
  {error&&<p role="alert" className="text-xs text-red-800">{error}</p>}
  <Trail result={item} answer={variant?{body:variant.text}:{...a,draft}} controls={referencePanel}/>
  <p className="text-[11px] text-slate-500">Exports are authenticated. DANIA AI has not sent any messages or official actions.</p>
 </article>;
}

function SharedAnswer({t,i}){
 const referencePanel=useReferencePanel(t.turn_id);
 const trail={...(t.research_trail||{}),sources:t.sources||[]};
 const sourceById=citationCatalog(trail.sources).byId;
 const primary=!t.answer?.draft&&t.answer?.visual_primary===true&&visibleCharts(t.answer.charts,sourceById).length>0;
 const hideTable=t.answer?.hide_statistical_table===true&&(primary||!t.answer?.charts?.length);
 return <article className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
   <div className="rounded-lg bg-slate-50 p-3 text-sm"><strong>Question {i+1}:</strong> {t.question}</div>
   <Markdown value={t.answer?.body} trail={trail} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>
   {primary&&<DaniaCharts charts={t.answer?.charts} sourceById={sourceById} primary renderCitations={entries=><CitationCluster entries={entries} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>}/>}
   {!hideTable&&!!t.answer?.table?.columns?.length&&<div className="overflow-auto">
    <details open={t.answer?.collapse_redundant_table!==true}
     data-testid={t.answer?.collapse_redundant_table===true?'dania-shared-collapsed-table':undefined}>
     {t.answer?.collapse_redundant_table===true&&<summary className="cursor-pointer text-sm font-semibold text-[#173950]">View detailed comparison table</summary>}
     <h3 className="mb-2 text-sm font-semibold">{t.answer.table.title||'Comparison'}</h3>
     <table className="w-full border text-left text-xs"><thead><tr>{t.answer.table.columns.map((c,k)=><th key={k} className="border p-2">{c}</th>)}</tr></thead>
      <tbody>{(t.answer.table.rows||[]).map((row,j)=><tr key={j}>{row.map((v,k)=><td className="border p-2 align-top" key={k}>
       <Markdown value={v} trail={trail} onSources={referencePanel.show} referencePanelId={referencePanel.id}/></td>)}</tr>)}</tbody></table>
    </details>
   </div>}
   {!!t.answer?.draft&&<section><h3 className="text-sm font-semibold">Draft (read-only)</h3><Markdown value={t.answer.draft} trail={trail} onSources={referencePanel.show} referencePanelId={referencePanel.id}/></section>}
   {!!t.answer?.open_questions?.length&&<details className="text-xs"><summary>Evidence limits</summary>
    {t.answer.open_questions.map((q,k)=><Markdown key={k} value={q} trail={trail} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>)}</details>}
   {!primary&&!t.answer?.draft&&<DaniaCharts charts={t.answer?.charts} sourceById={citationCatalog(trail.sources).byId}
    renderCitations={entries=><CitationCluster entries={entries} onSources={referencePanel.show} referencePanelId={referencePanel.id}/>}/>}
   <Trail result={{...t,research_trail:trail}} controls={referencePanel} showConsulted={!!t.research_trail}/>
  </article>;
}
function SharedAnswers({snapshot}){
 return <div className="space-y-4">{(snapshot?.answers||[]).map((t,i)=><SharedAnswer key={t.turn_id||i} t={t} i={i}/>)}</div>;
}

function ShareDialog({initial,conversationId,messages,onClose,onShared}){
 const answers=messages.filter(m=>m.role==='assistant').map(m=>m.data);
 const answerLabel=(answer,index)=>{
  const position=messages.findIndex(m=>m.role==='assistant'&&m.data.turn_id===answer.turn_id);
  const previous=messages[position-1];
  return 'Answer '+(index+1)+' · '+String(previous?.role==='user'?previous.text:(answer.answer?.title||'Research')).slice(0,70);
 };
 const [scope,setScope]=useState(initial.scope);
 const [turnId,setTurnId]=useState(initial.turnId||answers.at(-1)?.turn_id||'');
 const [recipients,setRecipients]=useState('');
 const [includeTrail,setIncludeTrail]=useState(false);
 const [expiryDays,setExpiryDays]=useState(7);
 const [preview,setPreview]=useState(null);
 const [created,setCreated]=useState(null);
 const [working,setWorking]=useState('');
 const [error,setError]=useState('');
 const addresses=recipients.split(/[,;\n]/).map(x=>x.trim()).filter(Boolean);
 const data=()=>({conversationId,scope,turnId,recipients:addresses,
                   includeResearchTrail:includeTrail,expiryDays});
 function invalidate(next){setPreview(null);setCreated(null);setError('');next?.()}
 async function check(){
  setWorking('Checking recipients and evidence…');setError('');setCreated(null);
  try{const r=await request('/api/dania-ai/shared/preview',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(data())});
   setPreview(r);
  }catch(e){setError(e.message);setPreview(null)}
  finally{setWorking('')}
 }
 async function create(){
  if(!preview?.can_share)return;
  setWorking('Creating a frozen, read-only copy…');setError('');
  try{const r=await request('/api/dania-ai/shared',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({...data(),previewDigest:preview.preview_digest})});
   const link=window.location.origin+'/dania-ai?share='+encodeURIComponent(r.token);
   setCreated({...r,link});onShared?.();
  }catch(e){setError(e.message);setPreview(null)}
  finally{setWorking('')}
 }
 async function copyLink(){
  try{await navigator.clipboard.writeText(created.link);setWorking('Link copied')}
  catch{setError('Copy not available. Select and copy the link below.')}
 }
 function draftMail(){
  const subject='SmartRadar DANIA AI — shared research';
  const body='A read-only SmartRadar research copy was shared with you. Sign in with your authorised account to open it:\n'+created.link+'\nExpires: '+created.expires_at;
  window.location.href='mailto:'+addresses.join(',')+'?subject='+encodeURIComponent(subject)+'&body='+encodeURIComponent(body);
 }
 function draftWhatsApp(){
  const body='SmartRadar DANIA AI read-only research (sign-in required): '+created.link+'\nExpires: '+created.expires_at;
  window.open('https://wa.me/?text='+encodeURIComponent(body),'_blank','noopener,noreferrer');
 }
 return <div role="dialog" aria-modal="true" aria-label="Share DANIA AI content"
    className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-950/60 p-3">
  <div className="max-h-[95vh] w-full max-w-3xl overflow-auto rounded-2xl bg-white p-5 shadow-2xl space-y-3">
   <div className="flex items-center justify-between gap-2">
    <h2 className="flex items-center gap-2 text-lg font-bold text-[#173950]"><Share2 size={19}/> Share DANIA AI research</h2>
    <button type="button" aria-label="Close share" onClick={onClose}><X size={20}/></button>
   </div>
   <p className="text-sm text-slate-600">Create a frozen read-only copy for selected signed-in colleagues. Uploaded files and restricted SmartRadar data cannot be shared through this flow.</p>
   <div className="grid gap-3 sm:grid-cols-2">
    <label className="text-xs font-semibold">Content to share
     <select value={scope} onChange={e=>invalidate(()=>setScope(e.target.value))} className="mt-1 w-full rounded border p-2 text-sm">
      <option value="ANSWER">This answer only</option><option value="CONVERSATION">Conversation so far</option>
     </select></label>
    {scope==='ANSWER'&&<label className="text-xs font-semibold">Choose answer
     <select value={turnId} onChange={e=>invalidate(()=>setTurnId(e.target.value))}
       className="mt-1 w-full rounded border p-2 text-sm">
      {answers.map((a,i)=><option key={a.turn_id} value={a.turn_id}>{answerLabel(a,i)}</option>)}
     </select></label>}
   </div>
   <label className="block text-xs font-semibold">Colleague emails (comma or new line separated)
    <textarea rows={2} value={recipients} onChange={e=>invalidate(()=>setRecipients(e.target.value))}
     placeholder="analyst@organisation.gov, reviewer@organisation.gov"
     className="mt-1 w-full rounded border p-2 text-sm"/></label>
   <div className="flex flex-wrap gap-3 text-xs">
    <label className="flex items-center gap-2"><input type="checkbox" checked={includeTrail}
      onChange={e=>invalidate(()=>setIncludeTrail(e.target.checked))}/> Include research details</label>
    <label className="flex items-center gap-2">Link expires after
     <select value={expiryDays} onChange={e=>invalidate(()=>setExpiryDays(Number(e.target.value)))}
      className="rounded border p-1"><option value={1}>1 day</option><option value={7}>7 days</option><option value={30}>30 days</option></select>
    </label>
   </div>
   <div className="flex gap-2">
    <button type="button" className="intel-button" disabled={!addresses.length||!!working} onClick={check}>Preview & check access</button>
    <button type="button" className="intel-ghost" onClick={onClose}>Close</button>
   </div>
   {preview&&<div className="space-y-2 rounded-xl border border-slate-200 p-3">
    <h3 className="text-sm font-semibold">Exactly what recipients will receive ({preview.selected_count} answer(s))</h3>
    <p className="text-xs">Recipients: {preview.recipients?.join(', ')}</p>
    {!!preview.blocked_recipients?.length&&<p role="alert" className="rounded bg-amber-50 p-2 text-xs text-red-800">Access blocked: {preview.blocked_recipients.join('; ')}</p>}
    {!!preview.blocked_content?.length&&<div role="alert" className="rounded bg-amber-50 p-2 text-xs text-red-800">
      <strong>Content blocked — narrow to an eligible answer:</strong>
      {preview.blocked_content.map((x,i)=><p key={i}>{x.question} — {x.reason}</p>)}
    </div>}
    <div className="max-h-72 overflow-auto border-t pt-3"><SharedAnswers snapshot={preview.preview}/></div>
    <button type="button" className="intel-button" disabled={!preview.can_share||!!working||!!created}
     onClick={create}>Create read-only share</button>
   </div>}
   {created&&<div className="space-y-2 rounded-xl bg-emerald-50 p-3 text-sm">
    <p><Check size={15} className="inline"/> Shared copy created. Expires {new Date(created.expires_at).toLocaleString()}. You can revoke it under Shared links.</p>
    <input readOnly aria-label="Read-only share link" value={created.link} className="w-full rounded border p-2 text-xs"/>
    <div className="flex flex-wrap gap-2">
     <button className="intel-ghost text-xs" type="button" onClick={copyLink}><Copy size={14}/> Copy link</button>
     <button className="intel-ghost text-xs" type="button" onClick={draftMail}><Mail size={14}/> Email draft</button>
     <button className="intel-ghost text-xs" type="button" onClick={draftWhatsApp}><MessageCircle size={14}/> WhatsApp draft</button>
    </div>
   </div>}
   {working&&<p role="status" className="text-xs">{working}</p>}
   {error&&<p role="alert" className="text-xs text-red-800">{error}</p>}
  </div>
 </div>;
}

function SharedReadOnly({token}){
 const [view,setView]=useState(null);
 const [error,setError]=useState('');
 useEffect(()=>{
  let active=true;
  request('/api/dania-ai/shared/view/'+encodeURIComponent(token)).then(x=>{if(active)setView(x)})
   .catch(e=>{if(active)setError(e.message)});
  return ()=>{active=false};
 },[token]);
 return <main className="mx-auto max-w-[1120px] space-y-4 pb-6">
  <header className="rounded-xl bg-[#173950] p-5 text-white"><h1 className="text-xl font-bold">SmartRadar DANIA AI · Shared research</h1>
   <p className="mt-1 text-xs">Sign-in required · Frozen read-only copy · No access to the original conversation</p></header>
  {error&&<div role="alert" className="rounded border border-red-300 bg-red-50 p-4 text-red-900">{error}</div>}
  {!view&&!error&&<p role="status">Verifying your access…</p>}
  {view&&<><div className="rounded border border-slate-200 bg-white p-3 text-xs">
   Read-only share · Expires {new Date(view.expires_at).toLocaleString()} · {view.snapshot.scope==='ANSWER'?'One selected answer':'Conversation snapshot'}
   </div><SharedAnswers snapshot={view.snapshot}/></>}
 </main>;
}


function PrivateKnowledgeAnswer({item,onFollowUp}){
 const r=item.private_knowledge||{},findings=r.presentation_findings??(r.findings||[]);
 const language=r.response_language||'English';
 const labels=language==='Malay'?{
  draft:'Draf peribadi · Menunggu kelulusan institusi. Jangan gunakan sebagai panduan yang diluluskan.',missingDoc:'WWW sahaja · Bukti PDF belum disahkan',missing:'Nyatakan bahagian yang ingin anda gunakan atau berikan sumber awam yang berkaitan supaya saya dapat menerangkan langkah praktikal seterusnya.',languageGap:'Sebahagian maklumat tidak dapat disahkan dalam bahasa yang diminta.',conflict:'Sahkan panduan yang terpakai sebelum bertindak.',sources:'Sumber',version:'Versi',open:'Buka sumber asal',follow:'Tanya soalan susulan'
 }:language==='Indonesian'?{
  draft:'Draf pribadi · Menunggu persetujuan institusi. Jangan gunakan sebagai panduan yang disetujui.',missingDoc:'WWW saja · Bukti PDF belum terverifikasi',missing:'Sebutkan bagian yang ingin Anda terapkan atau berikan sumber publik yang relevan agar saya dapat menjelaskan langkah praktis berikutnya.',languageGap:'Sebagian informasi belum dapat diverifikasi dalam bahasa yang diminta.',conflict:'Pastikan panduan yang berlaku sebelum bertindak.',sources:'Sumber',version:'Versi',open:'Buka sumber asli',follow:'Ajukan pertanyaan lanjutan'
 }:{
  draft:'Private draft · Pending institutional approval. Do not rely on it as approved guidance.',missingDoc:"WWW only · PDF evidence not verified",missing:'Please clarify which part you want to apply or provide a relevant public source so I can explain the practical next steps.',languageGap:'Some information could not be verified in the requested language.',conflict:'Please confirm which guidance applies before acting.',sources:'Sources',version:'Version',open:'Open original source',follow:'Ask a follow-up'
 };
 const selected=r.selected_sources||[],hasDoc=findings.some(f=>f.group==='DOCUMENTS'||(f.evidence||[]).some(e=>/^D\d+$/.test(e.id))),hasWeb=findings.some(f=>f.group==='WEB'||(f.evidence||[]).some(e=>/^W\d+$/.test(e.id)));
 const documentGap=!hasDoc&&hasWeb&&selected.includes('DOCUMENTS');
 const conflicts=(r.source_comparison?.comparisons||[]).filter(f=>f.relation==='CONFLICT');
 const id=s=>'dania-private-'+item.turn_id+'-'+s;
 const allowed=new Set((r.sources||[]).map(s=>s.id));
 const privateLinks=new Map((r.sources||[]).map(s=>{
  const prefix=s.group==='WEB'?'W':s.group==='DOCUMENTS'?'D':s.id[0];
  const originalUrl=s.group==='WEB'&&/^https?:\/\/[^\s]+$/i.test(s.url||'')?s.url:'';
  const privateTarget='#'+id(s.id);
  return [privateTarget,{...s,prefix,label:s.id,originalUrl,privateTarget}];
 }));
 // dev3-197.8: keep claim-level evidence for audit, but cite the visible
 // paragraph once. Never trust model-authored source labels in prose.
 const openingEmphasis=prose=>{
  if(/\*\*[^*\n]+\*\*/.test(prose)||/^\s*(?:#{1,6}\s|[-*]\s|\d+[.)]\s|\|)/m.test(prose)||prose.includes('\n'))return prose;
  const first=prose.match(/^[^.!?\n]+/u)?.[0]||'';
  if(!first)return prose;
  const match=first.match(/(?:\b(?:should|must|needs? to|need to|is required to|are required to)\s+(?:record|include|contain|verify|review|check|identify|ensure|document|assign|retain|provide|report|refer|follow|monitor|conduct|confirm)\s+|\b(?:harus|perlu|hendaklah|mestilah|sebaiknya)\s+(?:mencatat|merekodkan|mencantumkan|menyertakan|memastikan|memeriksa|menyemak|memverifikasi|mengesahkan|menilai|menyimpan|melaporkan|mengurus)\s+|:\s+)(.+)$/iu);
  // Declarative answers and procedural imperatives also deserve emphasis.
  // Select an existing clause only; never alter claims or evidence IDs.
  const direct=match||first.match(/\b(?:is|are|means|requires?|includes?|identifies|specifies|consists of|adalah|merupakan|meliputi|mencakup|terdiri daripada)\s+(.+)$/iu)||first.match(/^((?:create|record|verify|review|check|identify|ensure|document|assign|retain|provide|report|refer|follow|monitor|conduct|confirm|apply|buat|catat|rekodkan|pastikan|semak|periksa|verifikasi)\b.+)$/iu);
  if(!direct)return prose;
  const candidate=direct[1].trim();
  const words=candidate.split(/\s+/);
  if(words.length<2||words.length>18||/[*[\]\x60<>]/.test(candidate))return prose;
  const at=first.lastIndexOf(candidate);
  return at>=0?prose.slice(0,at)+'**'+candidate+'**'+prose.slice(at+candidate.length):prose;
 };
 const markdownParagraph=(claims,highlightOpening=false)=>{
  const cleanClaim=f=>String(f.text||'')
   .replace(/(?:[ \t]*\[(?:D|W|I)\d+(?:-P\d+)?(?:[ \t]*[,;][ \t]*(?:D|W|I)\d+(?:-P\d+)?)*\])+/gi,'')
   .replace(/([.!?])[ \t]+\(\d{1,3}\)(?=[ \t]*(?:$|\n|\*\*|[A-Z]|\[|[.!?]))/g,'$1').trim();
  const visible=claims.map(f=>({f,prose:cleanClaim(f)})).filter(x=>x.prose);
  const ids=[...new Set(visible.flatMap(({f})=>(f.evidence||[]).map(e=>e.id)))].filter(key=>allowed.has(key)).sort((a,b)=>a.localeCompare(b,undefined,{numeric:true}));
  const links=ids.map(key=>'[\\['+key+'\\]](#'+id(key)+')').join('');
  let prose=claimReadingText(visible,structured);
  if(highlightOpening)prose=openingEmphasis(prose);
  if(links&&prose&&!/[.!?](?:\*\*)?$/.test(prose)&&!/\|$/.test(prose))prose+='.';
  return prose+(links?(/\|$/.test(prose)?'\n\n':' ')+links:'');
 };
 const verifiedParagraphs=[];
 const structured=f=>/^\s*(?:#{1,6}\s|[-*]\s|\d+[.)]\s|\|)/m.test(f?.text||'');
 findings.forEach((f,i)=>{
  const last=verifiedParagraphs[verifiedParagraphs.length-1];
  // Keep verified document and supporting public claims in the same topic.
  // Markdown block boundaries are preserved when rendering lists and tables.
  if(f.paragraph!=null&&last?.id===f.paragraph&&!f.heading&&(r.automatic_enrichment||(!structured(f)&&!last.claims.some(structured))))last.claims.push(f);
  else verifiedParagraphs.push({id:f.paragraph??'legacy-'+i,heading:f.heading,claims:[f]});
 });
 const paragraphs=verifiedParagraphs.flatMap(p=>verifiedReadingGroups(p,structured));
 const citedPrivate=new Set([...findings,...conflicts].flatMap(f=>(f.evidence||[]).map(e=>e.id)).filter(key=>allowed.has(key)));
 const privateRow=s=><details key={s.id} id={id(s.id)} className="my-2 rounded border p-2 text-xs"><summary>[{s.id}] {s.filename||s.title} · {s.locator}</summary><p>{s.publisher} {s.version?' · '+labels.version+' '+s.version:''}</p><p className="whitespace-pre-wrap">{s.excerpt}</p>{s.group==='WEB'&&/^https?:\/\//i.test(s.url||'')&&<a className="text-blue-800 underline" href={s.url} target="_blank" rel="noopener noreferrer">{labels.open}</a>}</details>;
 const openingIndex=paragraphs.findIndex(p=>p.claims.some(f=>!structured(f)&&!/^\s*(?:\*\*)?(?:this (?:guide|document)|the document|these (?:values|details)|treat the procedure|dokumen (?:ini|tersebut)|panduan ini).{0,150}\b(?:simulation|training material|fictional|synthetic|QA sample|not an official|simulasi|bukan prosedur|bahan latihan)\b/i.test(f.text||'')));
 return <article data-testid="dania-private-answer" className="dania-response space-y-4 rounded-2xl border border-slate-200 bg-white p-4 md:p-5">
  <strong className="flex items-center gap-2 text-sm text-[#173950]"><Sparkles size={17}/> DANIA AI</strong>
  {r.owner_private_draft&&<p className="rounded border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{labels.draft}</p>}
  {paragraphs.map((p,i)=><div key={i} className="dania-evidence-finding">{p.heading&&<h3 className="dania-topic-heading">{p.heading}</h3>}<Markdown value={markdownParagraph(p.claims,i===openingIndex)} privateLinks={privateLinks}/></div>)}
  {conflicts.map((f,i)=><div key={i} className="dania-evidence-finding"><Markdown value={markdownParagraph([f])} privateLinks={privateLinks}/><p className="text-sm">{labels.conflict}</p></div>)}
  {hasDoc&&r.public_stage_gap&&!!r.public_missing_stages?.length&&<p className="text-sm">{language==='Malay'?'Rujukan dokumen sahaja untuk: ':language==='Indonesian'?'Rujukan dokumen saja untuk: ':'Document-only support for: '}{r.public_missing_stages.map(stage=>(language==='Malay'?['persediaan pilihan raya','pengundian dan pengiraan undi','rekapitulasi dan penetapan keputusan','pengendalian pelanggaran dan pertikaian']:language==='Indonesian'?['persiapan pemilu','pemungutan dan penghitungan suara','rekapitulasi dan penetapan hasil','penanganan pelanggaran dan sengketa']:['election preparation','polling and vote counting','recapitulation and determination of results','violation and dispute handling'])[stage]).filter(Boolean).join('; ')}.</p>}
  {hasDoc&&!!r.public_research_gaps?.length&&<p className="text-sm">{language==='Malay'?'Perkara yang memerlukan pengesahan rasmi lanjut: ':language==='Indonesian'?'Hal yang masih memerlukan verifikasi resmi: ':'Points requiring further official verification: '}{r.public_research_gaps.join('; ')}.</p>}
  {!findings.length&&<p className="text-sm">{labels.missing}</p>}
  {!!findings.length&&!!r.presentation_omitted_document_ids?.length&&<p className="text-sm">{language==='Malay'?'Bukti yang tersedia belum menjawab semua bahagian soalan.':language==='Indonesian'?'Bukti yang tersedia belum menjawab seluruh bagian pertanyaan.':'The available evidence does not establish every part of the question.'}</p>}
  <DaniaCharts charts={r.charts} sourceById={new Map([...privateLinks.values()].map(s=>[s.id,s]))}
   renderCitations={entries=><CitationCluster entries={entries}/>}/>
  {!!r.sources?.length&&<details className="dania-sources"><summary className="dania-sources-toggle"><BookOpen size={14}/>{labels.sources} · {citedPrivate.size}{documentGap&&<span>· {labels.missingDoc}</span>} <ChevronDown size={12}/></summary>
   {r.sources.filter(s=>citedPrivate.has(s.id)).map(privateRow)}
   {r.sources.some(s=>!citedPrivate.has(s.id))&&<details className="mt-2 text-xs"><summary>{language==='English'?'Other consulted sources':'Sumber lain yang dirujuk'} ({r.sources.filter(s=>!citedPrivate.has(s.id)).length})</summary>
    {r.sources.filter(s=>!citedPrivate.has(s.id)).map(privateRow)}
   </details>}
  </details>}
  {documentGap&&!r.sources?.length&&<p className="text-xs text-slate-600">{labels.missingDoc}</p>}
  {r.context_available&&<button type="button" className="intel-ghost text-xs" onClick={onFollowUp}>{labels.follow}</button>}
 </article>;
}

export default function DANIAAssistant({workspace='OPERATIONAL',documentHandoffRef,activeWorkspace='chat',integrated=false,knowledgePanel,onOpenConversation}){
 const {access}=useOutletContext()||{};
 const leader=['National Administrator','National Leadership','Provincial Administrator'].includes(access?.role);
 const [conversationId,setConversationId]=useState(makeId);
 const [mode,setMode]=useState('GENERAL_RESEARCH');
 const [actionMode,setActionMode]=useState(workspace==='MANAGEMENT'?'MANAGEMENT':'OPERATIONAL');
 const [sourceMode,setSourceMode]=useState('WEB_ONLY');
 const [question,setQuestion]=useState(new URLSearchParams(window.location.search).get('q')||'');
 const sessionToken=window.localStorage.getItem('bawaslu_access_token')||'';
 const previousToken=useRef(sessionToken);
 const [messages,setMessages]=useState([]);
 const [openingChat,setOpeningChat]=useState(null);
 const [attachments,setAttachments]=useState([]);
 const [busy,setBusy]=useState(false);
 const [processing,setProcessing]=useState(false);
 const [linkOpen,setLinkOpen]=useState(false);
 const [linkValue,setLinkValue]=useState('');
 const [error,setError]=useState('');
 const [refTurn,setRefTurn]=useState(null);
 const [editedRefDraft,setEditedRefDraft]=useState('');
 const [savedChats,setSavedChats]=useState([]);
 const [currentSavedId,setCurrentSavedId]=useState(null);
 const [saveStatus,setSaveStatus]=useState('');
 const [showSaved,setShowSaved]=useState(false);
 const [historyOpen,setHistoryOpen]=useState(()=>window.matchMedia('(min-width: 1200px)').matches);
 const [savedSearch,setSavedSearch]=useState('');
 const [historyFilter,setHistoryFilter]=useState(activeWorkspace==='knowledge'?'DOCUMENTS':'ALL');
 useEffect(()=>{setHistoryFilter(activeWorkspace==='knowledge'?'DOCUMENTS':'ALL');setSavedSearch('');},[activeWorkspace]);
 const filteredChats=savedChatsForDisplay(savedChats,true,'',historyFilter);
 const [savedLoading,setSavedLoading]=useState(true);
 const [savedLoadError,setSavedLoadError]=useState('');
 const [sharedLinks,setSharedLinks]=useState([]);
 const [showShares,setShowShares]=useState(false);
 const [shareDialog,setShareDialog]=useState(null);
 const [draftRevisions,setDraftRevisions]=useState({});
 const [reopenNote,setReopenNote]=useState('');
 const shareToken=new URLSearchParams(window.location.search).get('share');
 const chooser=useRef(null);
 const composerInput=useRef(null);
 const threadRef=useRef(null);
 const lastUserRef=useRef(null);
 const activeConversation=useRef(conversationId);
 const openLock=useRef(false);
 const latestAnswer=[...messages].reverse().find(m=>m.role==='assistant')?.data;
 const hasPrivate=messages.some(m=>m.data?.private_knowledge);
 useEffect(()=>{if(previousToken.current!==sessionToken){previousToken.current=sessionToken;setMessages([]);setQuestion('');setCurrentSavedId(null);setSaveStatus('');setSavedChats([]);setSharedLinks([]);setDraftRevisions({});setAttachments([]);setRefTurn(null);setShareDialog(null);const next=makeId();activeConversation.current=next;setConversationId(next)}},[sessionToken]);
 // The explicit reference stays in editable question text, not a persistent
 // hidden document selection. Backend recognition and permissions remain authoritative.
 useEffect(()=>{
  if(!documentHandoffRef)return;
  documentHandoffRef.current=doc=>{
   if(busy||processing||openingChat||shareToken||(localStorage.getItem('bawaslu_access_token')||'')!==sessionToken)return false;
   if(doc?.can_ask_dania!==true||!(/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(doc.version_id||'')))return false;
   if(question.trim()&&!window.confirm('Replace the unsent question with a reference to the selected document?'))return false;
   setQuestion('Based on document version ID '+doc.version_id+', please explain the main requirements.');
   setRefTurn(null);setEditedRefDraft('');setError('');
   requestAnimationFrame(()=>composerInput.current?.focus());
   return true;
  };
  return()=>{documentHandoffRef.current=null};
 },[documentHandoffRef,busy,processing,openingChat,shareToken,sessionToken,question]);
 const activeTitle=savedChats.find(c=>c.id===currentSavedId)?.title||latestAnswer?.answer?.title||'New conversation';
 const privateLatest=latestAnswer?.private_knowledge;
 const rawSuggestions=privateLatest?(privateLatest.context_available?privateLatest.follow_up_suggestions:[]):latestAnswer?.answer?.follow_up_suggestions;
 const suggestions=latestAnswer?.conversation_id===conversationId&&Array.isArray(rawSuggestions)?rawSuggestions.filter(q=>typeof q==='string'&&q.trim()).slice(0,4):[];
 const selectedPrivate=!!refTurn&&messages.some(m=>m.data?.turn_id===refTurn&&m.data?.private_knowledge);
 function chooseSuggestion(q){
  if(privateLatest){
   if(!privateLatest.context_available||sourceMode!=='WEB_ONLY'||busy||processing)return;
   if(question.trim()&&question!==q&&!window.confirm('Replace your unsent question with this document follow-up?'))return;
   followup(q,latestAnswer.turn_id,'');
  }else followup(q,latestAnswer.turn_id,draftRevisions[latestAnswer.turn_id]??latestAnswer.answer?.draft??'');
 }
 const missingAttachment=!!latestAnswer?.research_trail?.sources?.some(s=>String(s.type||'').startsWith('ATTACHMENT_'))&&!!reopenNote;
 useEffect(()=>{if(threadRef.current)threadRef.current.scrollTop=0;},[conversationId]);
 useEffect(()=>{if(busy&&lastUserRef.current)lastUserRef.current.scrollIntoView({block:'start'});},[busy]);
 useEffect(()=>{
  if(shareToken)return;
  let active=true;
  request('/api/dania-ai/saved')
    .then(r=>{if(active){setSavedChats(r.saved_chats||[]);setSavedLoadError('')}})
    .catch(()=>{if(active)setSavedLoadError("Couldn't load saved chats")})
    .finally(()=>{if(active)setSavedLoading(false)});
  request('/api/dania-ai/shared').then(r=>{if(active)setSharedLinks(r.shares||[])}).catch(()=>{});
  return ()=>{active=false};
 },[shareToken,sessionToken]);
 async function refreshSaved(){
  setSavedLoadError('');
  try{
   const r=await request('/api/dania-ai/saved');
   setSavedChats(r.saved_chats||[]);
  }catch(e){
   setSavedLoadError("Couldn't load saved chats");
   throw e;
  }finally{setSavedLoading(false)}
 }
 async function refreshShares(){
  const r=await request('/api/dania-ai/shared');setSharedLinks(r.shares||[]);
 }
 async function retrySave(){
  // The server saves every completed reply; this is recovery on database failure.
  if(!messages.some(m=>m.role==='assistant')||busy||processing)return;
  setSaveStatus('Saving…');setError('');
  try{
   if(currentSavedId){
    const r=await request('/api/dania-ai/saved/'+encodeURIComponent(currentSavedId)+'/sync',{method:'POST'});
    if(r.status!=='SAVED')throw Error('The chat was not saved. Please retry.');
   }else{
    const title=messages.find(m=>m.role==='assistant')?.data?.answer?.title||
      messages.find(m=>m.role==='user')?.text?.slice(0,100)||'DANIA AI research';
    const r=await request('/api/dania-ai/saved',{method:'POST',
     headers:{'Content-Type':'application/json'},
     body:JSON.stringify({conversationId,title,draftRevisions})});
    setCurrentSavedId(r.id);
   }
   setSaveStatus('Saved');refreshSaved().catch(()=>{});
  }catch(e){setSaveStatus('Couldn’t save');setError(e.message)}
 }
 async function reopen(id){
  if(busy||processing||openLock.current)return;
  if(saveStatus==='Couldn’t save'&&!window.confirm('This conversation has unsaved answers. Open another chat anyway?'))return;
  openLock.current=true;setOpeningChat(id);setProcessing(true);setError('');
  try{
   const r=await request('/api/dania-ai/saved/'+encodeURIComponent(id));
   if((window.localStorage.getItem('bawaslu_access_token')||'')!==sessionToken)return;
   if(r.id!==id||!r.conversation_id||!Array.isArray(r.messages)||r.messages.some(m=>m.role==='assistant'&&m.data?.conversation_id!==r.conversation_id))throw Error('Conversation identity mismatch. Please retry opening this chat.');
   activeConversation.current=r.conversation_id;
   setConversationId(r.conversation_id);setMessages(r.messages);
   setAttachments([]);setCurrentSavedId(r.id);setSaveStatus('Saved');
   const last=[...(r.messages||[])].reverse().find(m=>m.role==='assistant')?.data;
   if(last){setMode('GENERAL_RESEARCH');setSourceMode(last.source_mode||'WEB_ONLY');
    setActionMode(last.action_mode||'OPERATIONAL')}
   setQuestion('');setRefTurn(null);setEditedRefDraft('');setLinkOpen(false);setLinkValue('');setShareDialog(null);
   setDraftRevisions({});setReopenNote(r.attachments_note||'');onOpenConversation?.();
    if(!window.matchMedia('(min-width: 1200px)').matches)setHistoryOpen(false);
    if(threadRef.current)threadRef.current.scrollTop=0;
  }catch(e){setError(e.message);refreshSaved().catch(()=>{});}
  finally{openLock.current=false;setOpeningChat(null);setProcessing(false)}
 }
 async function renameChat(item){
  const title=window.prompt('Rename saved chat',item.title);if(title===null)return;
  try{await request('/api/dania-ai/saved/'+encodeURIComponent(item.id),{
    method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({title})});
    await refreshSaved();
  }catch(e){setError(e.message)}
 }
 async function deleteChat(item){
  if(!window.confirm('Delete saved chat "'+item.title+'"? Any shared links from this chat will also be revoked.'))return;
  try{await request('/api/dania-ai/saved/'+encodeURIComponent(item.id),{method:'DELETE'});
   await refreshSaved();await refreshShares();
   if(item.id===currentSavedId)reset();
  }catch(e){setError(e.message)}
 }
 async function saveDraft(turnId,draft){
  if(!currentSavedId)return;
  const target=conversationId;
  setSaveStatus('Saving…');
  try{await request('/api/dania-ai/saved/'+encodeURIComponent(currentSavedId)+'/draft',{
   method:'PATCH',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({turnId,editedDraft:draft})});
   if(activeConversation.current===target)setSaveStatus('Saved');
  }catch(e){if(activeConversation.current===target){setSaveStatus('Couldn’t save');setError(e.message)}}
 }
 async function revokeShare(id){
  if(!window.confirm('Revoke this link? Colleagues will immediately lose access.'))return;
  try{await request('/api/dania-ai/shared/'+encodeURIComponent(id),{method:'DELETE'});
   await refreshShares();
  }catch(e){setError(e.message)}
 }
 async function copyOldShare(token){
  const link=window.location.origin+'/dania-ai?share='+encodeURIComponent(token);
  try{await navigator.clipboard.writeText(link);setSaveStatus('Link copied')}
  catch{setError('Copy unavailable: '+link)}
 }
 function reset(){
  fetch('/api/dania-ai/conversation/'+conversationId,{method:'DELETE',headers:headers()}).catch(()=>{});
  const nextId=makeId();activeConversation.current=nextId;
  setConversationId(nextId);setMessages([]);setAttachments([]);setQuestion('');setLinkOpen(false);setLinkValue('');setShareDialog(null);
  setMode('GENERAL_RESEARCH');setSourceMode('WEB_ONLY');setRefTurn(null);setEditedRefDraft('');setError('');
  setCurrentSavedId(null);setSaveStatus('');setDraftRevisions({});setReopenNote('');onOpenConversation?.();
 }
 async function upload(event){
  const items=Array.from(event.target.files||[]);event.target.value='';
  if(!items.length)return;
  setProcessing(true);setError('');
  try{
   for(const file of items){const data=new FormData();data.append('conversation_id',conversationId);data.append('file',file);
    const r=await request('/api/dania-ai/upload',{method:'POST',body:data});
    setAttachments(v=>[...v,r.attachment]);}
  }catch(e){setError(e.message)}finally{setProcessing(false)}
 }
 async function addLink(){
  setProcessing(true);setError('');
  try{const r=await request('/api/dania-ai/link',{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify({conversation_id:conversationId,url:linkValue.trim()})});
   setAttachments(v=>[...v,r.attachment]);setLinkOpen(false);setLinkValue('');
  }catch(e){setError(e.message)}finally{setProcessing(false)}
 }
 async function remove(aid){
  try{await request('/api/dania-ai/attachments/'+conversationId+'/'+aid,{method:'DELETE'});
   setAttachments(v=>v.filter(x=>x.id!==aid));
  }catch(e){setError(e.message)}
 }
 async function submit(overrideMode){
  const q=question.trim();if(!q||busy||processing)return;
  const requestedMode=typeof overrideMode==='string'?overrideMode:sourceMode;
  if(requestedMode!==sourceMode)setSourceMode(requestedMode);
  const old=messages,previousSaveStatus=saveStatus,target=conversationId,requestToken=sessionToken;
  const prior=refTurn?old.find(m=>m.data?.turn_id===refTurn)?.data:[...old].reverse().find(m=>m.role==='assistant')?.data;
  const privateContextTurnId=prior?.private_knowledge?.context_available?prior.turn_id:null;
  setMessages([...old,{role:'user',text:q}]);setBusy(true);
  setSaveStatus('Saving…');setQuestion('');setError('');
  try{
   const r=await request('/api/dania-ai/chat',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({question:q,mode,actionMode,sourceMode:requestedMode,conversationId,
      referenceTurnId:refTurn,editedDraft:editedRefDraft,...(privateContextTurnId?{privateContextTurnId}:{})})});
   if(activeConversation.current!==target||(window.localStorage.getItem('bawaslu_access_token')||'')!==requestToken)return;
   if(r.conversation_id!==target)throw Error('Answer belongs to a different conversation. Please retry.');
   setMessages([...old,{role:'user',text:q},{role:'assistant',data:r}]);
   setRefTurn(null);setEditedRefDraft('');
   if(r.private_knowledge&&r.save_status==='PRIVATE_SESSION_ONLY'){setSaveStatus('Private session');return;}
   if(r.save_status==='SAVED'&&r.saved_chat_id){
    // The first completed answer creates its owner-private history record.
    setCurrentSavedId(r.saved_chat_id);
    setSaveStatus('Saved');refreshSaved().catch(()=>{});
   }else{
    setSaveStatus('Couldn’t save');
    setError(r.save_error||'The answer is available, but it could not be saved. Retry before leaving.');
   }
  }catch(e){
   if(activeConversation.current===target){
    setMessages(old);setSaveStatus(previousSaveStatus);
    setQuestion(q);setError(e.message);
   }
  }finally{setBusy(false)}
 }
 function followup(value,id,draft=''){if(busy||processing)return;setQuestion(value);setRefTurn(id);setEditedRefDraft(draft);composerInput.current?.focus();}
 if(shareToken)return <SharedReadOnly token={shareToken}/>;
 if(workspace==='MANAGEMENT'&&!leader)return <div role="alert" className="rounded-lg border border-amber-200 p-5">Management access requires authorised leadership. Use DANIA AI in Operations for General Research.</div>;
 return <main data-testid="dania-page" className="dania-workspace mx-auto max-w-[1440px]">
  <header className="dania-workspace-header rounded-2xl bg-[#802536] px-4 py-3 text-white sm:px-5">
   <div className="flex items-center gap-3"><span className="rounded-xl bg-white/10 p-2.5"><Sparkles size={22}/></span><div><h1 className="text-xl font-bold sm:text-2xl">DANIA AI Assistant</h1><p className="text-xs text-sky-100">Research · Reasoning · Writing</p></div></div>
   <div className="flex flex-wrap items-center gap-2">
    <button type="button" data-testid="dania-history-toggle" aria-expanded={historyOpen} aria-controls="dania-history-panel" onClick={()=>setHistoryOpen(v=>!v)} className="inline-flex items-center gap-2 rounded-lg border border-white/40 px-3 py-2 text-xs font-semibold text-white"><History size={16}/> {historyOpen?'Hide history':'Show history'}</button>
    <button type="button" data-testid="dania-new-chat-header" disabled={busy||processing}
     onClick={reset} className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2.5 text-sm font-bold text-[#173950] shadow-sm transition hover:bg-sky-50">
     <Plus size={17}/> New chat</button>
    <span data-testid="dania-auto-save-indicator"
     className="inline-flex items-center gap-2 rounded-lg border border-white/30 bg-white/10 px-3 py-2.5 text-xs font-semibold text-white">
     <Check size={16}/> Auto-save is on
    </span>
    {saveStatus==='Couldn’t save'&&messages.some(m=>m.role==='assistant')&&
     <button type="button" data-testid="dania-retry-save" disabled={busy||processing}
      onClick={retrySave} className="inline-flex items-center gap-2 rounded-lg bg-amber-50 px-3 py-2.5 text-xs font-semibold text-amber-950">
      <RotateCcw size={15}/> Retry save
     </button>}
    <button type="button" data-testid="dania-share-chat" aria-label="Share chat" disabled={!messages.length||busy||processing||hasPrivate}
     onClick={()=>setShareDialog({scope:'CONVERSATION',turnId:null})}
     className="inline-flex items-center gap-2 rounded-lg border border-white/40 px-3 py-2.5 text-sm font-medium text-white transition hover:bg-white/10">
     <Share2 size={16}/> Share</button>
    {messages.length>0&&<span data-testid="dania-save-status" role="status" className={'rounded-lg px-3 py-2 text-xs font-semibold '+
      (saveStatus==='Couldn’t save'?'bg-red-100 text-red-900':
       saveStatus==='Saved'?'bg-emerald-50 text-emerald-950':'bg-white/10 text-white')}>
      {saveStatus==='Couldn’t save'?'Couldn’t save · Retry':
       saveStatus==='Saving…'?'Saving…':
       saveStatus==='Saved'?'Saved automatically':saveStatus==='Private session'?'Private answer · not saved':'Saving chat history…'}
     </span>}
   </div>
  </header>
  <div className={'dania-workspace-grid '+(historyOpen?'dania-history-open':'')}>
  <aside id="dania-history-panel" hidden={!historyOpen} className="dania-history-panel" aria-label="Conversation history">
  <nav aria-label="DANIA AI Saved Chats" data-testid="dania-saved-chats"
   className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
   <div className="flex flex-wrap items-center justify-between gap-3">
    <div className="flex items-start gap-3">
     <span className="rounded-lg bg-sky-50 p-2 text-[#173950]"><History size={21}/></span>
     <div>
      <h2 className="text-base font-bold text-[#173950]">Your conversations</h2>
      <p className="mt-0.5 text-xs text-slate-600">Private chats save automatically.</p>
     </div>
    </div>
    <div className="dania-history-nav-actions">
     {!savedLoading&&!savedLoadError&&canExpandSavedChats(filteredChats.length)&&
      <button type="button" data-testid="dania-saved-navigation"
       aria-expanded={showSaved} aria-controls="dania-saved-chat-list"
       onClick={()=>{setShowSaved(v=>!v);setSavedSearch('');if(!showSaved)refreshSaved().catch(()=>{})}}
       className="intel-ghost inline-flex items-center gap-1.5 text-xs font-semibold">
       {showSaved?'Show recent':`View all chats (${filteredChats.length})`}
       {showSaved?<ChevronUp size={14}/>:<ChevronDown size={14}/>}
      </button>}
     <button type="button" onClick={()=>{setShowShares(v=>!v);refreshShares().catch(()=>{})}}
      className="intel-ghost inline-flex items-center gap-1.5 text-xs">
      <Share2 size={14}/> Shared links</button>
    </div>
   </div>
   <label className="mt-3 block text-xs font-semibold text-slate-600">Conversation source
    <select aria-label="Filter conversations by source" value={historyFilter} onChange={e=>setHistoryFilter(e.target.value)} className="mt-1 block w-full rounded-lg border border-slate-200 bg-white p-2 text-xs">
     {HISTORY_FILTERS.map(([value,label])=><option key={value} value={value}>{label}</option>)}
    </select>
   </label>
   {!savedLoading&&!savedLoadError&&savedChats.length>0&&<label className="mt-3 flex items-center gap-2 rounded-lg border border-slate-200 px-3 text-slate-500">
     <Search size={16}/><input value={savedSearch} onChange={e=>setSavedSearch(e.target.value)}
      aria-label="Search saved chats" placeholder="Search chats"
      className="min-w-0 flex-1 bg-transparent py-2 text-sm text-slate-900 outline-none"/>
   </label>}
   <div id="dania-saved-chat-list" className="mt-3 space-y-2">
    {savedLoading&&<p role="status" className="p-3 text-xs text-slate-600">Loading your saved conversations…</p>}
    {savedLoadError&&<div role="alert" className="flex items-center gap-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
      {savedLoadError}<button type="button" className="font-semibold underline" onClick={()=>refreshSaved().catch(()=>{})}>Retry</button>
     </div>}
    {!savedLoading&&!savedLoadError&&savedChats.length===0&&<div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-3">
      <p className="text-sm text-slate-600">Your first conversation will appear here automatically after DANIA AI answers.</p>
     </div>}
    {savedChatsForDisplay(savedChats,showSaved,savedSearch,historyFilter).map(item=>
     <div key={item.id} data-testid="dania-saved-chat-item" className={'dania-history-card rounded-lg border '+(currentSavedId===item.id?'border-sky-400 bg-sky-50':'border-slate-200 bg-white hover:bg-slate-50')}>
      <button type="button" className="dania-history-open-button" onClick={()=>reopen(item.id)} disabled={processing||busy||item.access_blocked}
       aria-current={currentSavedId===item.id?'true':undefined} aria-label={'Open saved chat '+item.title} title={item.title}>
       <MessagesSquare size={15} className="shrink-0 text-slate-500"/>
       <span className="dania-history-title">{item.title}</span>
       {currentSavedId===item.id&&<Check size={14} className="shrink-0 text-emerald-800" aria-label="Current chat"/>}
      </button>
      <div className="dania-history-meta">
       <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">{historyLabel(item)}</span>
       <time dateTime={item.updated_at} title={new Date(item.updated_at).toLocaleString()}>{new Date(item.updated_at).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'})}</time>
       <div className="dania-history-actions">
        <button type="button" aria-label={'Rename '+item.title} title="Rename chat" disabled={busy||processing||item.access_blocked} onClick={()=>renameChat(item)}><Pencil size={14}/></button>
        <button type="button" aria-label={'Delete '+item.title} title="Delete saved chat" disabled={busy||processing} onClick={()=>deleteChat(item)}><Trash2 size={14}/></button>
       </div>
      </div>
     </div>)}
    {!savedLoading&&!savedLoadError&&(savedSearch.trim()||historyFilter!=='ALL')&&savedChatsForDisplay(savedChats,true,savedSearch,historyFilter).length===0&&
     <p className="p-3 text-xs text-slate-500">No saved chats match this filter.</p>}

   </div>
  </nav>
  {showShares&&<section aria-label="DANIA AI Shared links" className="space-y-2 rounded-xl border border-slate-200 bg-white p-4">
   <h2 className="text-sm font-bold">Shared links · Read-only copies</h2>
   {!sharedLinks.length&&<p className="text-xs text-slate-500">No shared links yet.</p>}
   {sharedLinks.map(item=><div key={item.id} className="flex flex-wrap items-center justify-between gap-2 border-b py-2">
    <div><p className="text-xs font-semibold">{item.scope==='ANSWER'?'One answer':'Conversation snapshot'} · {item.revoked?'Revoked':item.expired?'Expired':'Active'}</p>
     <p className="text-xs text-slate-600">Expires {new Date(item.expires_at).toLocaleString()}</p></div>
    <div className="flex gap-2">
     {!item.revoked&&!item.expired&&<button type="button" className="intel-ghost text-xs" onClick={()=>copyOldShare(item.token)}><Copy size={13}/> Copy link</button>}
     {!item.revoked&&<button type="button" className="intel-ghost text-xs" onClick={()=>revokeShare(item.id)}><X size={13}/> Revoke</button>}
    </div>
   </div>)}
  </section>}
  </aside>
  {integrated&&<div id="dania-feature-panel-knowledge" role="tabpanel" aria-labelledby="dania-feature-tab-knowledge" hidden={activeWorkspace!=='knowledge'} className="min-w-0">{knowledgePanel}</div>}
  <section id={integrated?'dania-feature-panel-chat':undefined} role={integrated?'tabpanel':undefined} aria-labelledby={integrated?'dania-feature-tab-chat':undefined} hidden={activeWorkspace!=='chat'} className="dania-conversation-panel" aria-label="DANIA conversation workspace">
  <div className="flex min-w-0 items-center justify-between gap-2 text-xs text-slate-600"><strong data-testid="dania-active-chat" className="truncate text-sm text-[#173950]" title={activeTitle}>{activeTitle}</strong>{openingChat&&<span role="status">Opening conversation…</span>}</div>
  {!!reopenNote&&<p role="status" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">{reopenNote}</p>}
  <section className="dania-research-controls rounded-xl border border-slate-200 bg-white p-3">
   <div>
    <h2 className="mb-2 text-xs font-bold uppercase tracking-wide">Conversation mode</h2>
    <div data-testid="dania-modes" role="group" aria-label="DANIA AI conversation mode" className="grid gap-2">
     <button type="button" disabled={busy||processing} aria-pressed={mode==='GENERAL_RESEARCH'} onClick={()=>setMode('GENERAL_RESEARCH')}
      className={'rounded-lg border px-2.5 py-2 text-left '+(mode==='GENERAL_RESEARCH'?'border-blue-700 bg-sky-50':'border-slate-200 bg-slate-50')}>
      <strong className="flex items-center gap-2 text-sm"><Globe2 size={17}/> General Research</strong>
      <span className="sr-only">Any topic or angle, no BAWASLU framing by default</span>
     </button>
    </div>
   </div>
   <div>
    <h2 className="mb-2 text-xs font-bold uppercase tracking-wide">Source access</h2>
    <div data-testid="dania-source-modes" role="group" aria-label="DANIA AI source mode" className="grid gap-2 sm:grid-cols-3">
     {MODES.map(([value,name,caption])=><button type="button" key={value} disabled={busy}
      aria-pressed={sourceMode===value} onClick={()=>{if(value===sourceMode&&selectedPrivate)return;if(selectedPrivate)setQuestion('');setSourceMode(value);setRefTurn(null);setEditedRefDraft('')}}
      className={'rounded-lg border px-2.5 py-2 text-left '+(sourceMode===value?'border-red-800 bg-red-50':'border-slate-200 bg-slate-50')}>
      <strong className="block text-sm">{name}</strong><span className="sr-only">{caption}</span>
     </button>)}
    </div>
    <p className="mt-2 text-[11px] text-slate-500">{MODES.find(([value])=>value===sourceMode)?.[2]}. Web only excludes saved SmartRadar records, including earlier mixed-source evidence. Name an approved document for a document-first answer supported by relevant official WWW evidence in the same explanation. Say “use only the document” to exclude WWW or “WWW only” to exclude documents.</p>
   </div>
  </section>
  <div className="dania-thread" ref={threadRef} aria-label="Conversation messages" aria-busy={!!openingChat}>
  {!messages.length&&<WelcomeScreen disabled={busy||processing} onChoose={q=>{setQuestion(q);composerInput.current?.focus()}}/>}
  <div className="space-y-4">{messages.map((m,i)=>m.role==='user'?
   <div key={i} ref={i===messages.length-1?lastUserRef:null} className="ml-auto max-w-[88%] whitespace-pre-wrap break-words rounded-2xl rounded-br-sm bg-[#e9eff5] px-4 py-3 text-sm text-slate-900">{m.text}</div>:
   m.data.private_knowledge?<PrivateKnowledgeAnswer key={conversationId+':private:'+i} item={m.data} onFollowUp={()=>{if(busy||processing)return;setQuestion('');setRefTurn(m.data.turn_id);setEditedRefDraft('');composerInput.current?.focus()}}/>:
   <Response key={conversationId+":"+i+":"+(m.data.turn_id||i)} item={m.data} conversationId={conversationId}
    sourceMode={m.data.source_mode||sourceMode} activeSourceMode={sourceMode} savedChatId={currentSavedId} actionsDisabled={busy||processing} onFollowUp={followup}
    onShare={id=>setShareDialog({scope:'ANSWER',turnId:id})}
    onDraftChange={(id,text)=>setDraftRevisions(v=>({...v,[id]:text}))}
    onDraftSave={saveDraft}/>)}</div>
  {busy&&<p role="status" className="mt-4 flex items-center gap-2 text-sm text-slate-600"><Loader2 size={16} className="animate-spin"/> Researching your question…</p>}
  </div>
  {error&&<div role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-900">
   <p>{error==='Unauthorized'?'Your session is not authorized. Sign in again and retry your question.':error}</p>
  </div>}
  <section data-testid="dania-composer" className="dania-composer rounded-xl border border-slate-200 bg-white p-3 shadow-sm">
   {!!attachments.length&&<div data-testid="dania-attachments" className="mb-2 flex flex-wrap gap-2">
    {attachments.map(a=><div key={a.id} className="flex items-center gap-2 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs">
     {a.kind==='LINK'?<Link2 size={13}/>:<FileText size={13}/>}
     <span className="max-w-44 truncate">{a.title}</span>
     <span className="text-green-800">{a.status}{a.truncated?' · Partial':''}</span>
     <button type="button" aria-label={'Remove '+a.title} disabled={busy||processing} onClick={()=>remove(a.id)}><Trash2 size={13}/></button>
    </div>)}
   </div>}
   {processing&&!openingChat&&<p role="status" className="mb-2 text-xs">Processing attachment securely…</p>}
   {linkOpen&&<div className="mb-2 flex gap-2">
    <input type="url" aria-label="DANIA AI public HTTPS URL" placeholder="https://..." value={linkValue}
     onChange={e=>setLinkValue(e.target.value)} className="min-w-0 flex-1 rounded-lg border border-slate-300 p-2 text-sm"/>
    <button type="button" className="intel-button" disabled={processing||!linkValue.trim()} onClick={addLink}>Add</button>
    <button type="button" className="intel-ghost" onClick={()=>setLinkOpen(false)}>Cancel</button>
   </div>}
   {messages.length>0&&<div data-testid="dania-chat-save-banner"
     className={'mb-2 flex flex-wrap items-center justify-between gap-2 rounded-lg px-3 py-2 text-xs '+
       (saveStatus==='Couldn’t save'?'bg-red-50 text-red-900':
        saveStatus==='Saved'?'bg-emerald-50 text-emerald-950':'bg-sky-50 text-sky-950')}>
     <span className="inline-flex items-center gap-2">
      {saveStatus==='Couldn’t save'?<Bookmark size={15}/>:<Check size={15}/>}
      {saveStatus==='Couldn’t save'?'Couldn’t save this conversation. Retry before leaving.':
       saveStatus==='Saving…'?'Saving this conversation…':
       saveStatus==='Private session'?'Private document answer is not saved or shared.':'Chat history is saved automatically — no action needed'}
     </span>
     {saveStatus==='Couldn’t save'&&<button type="button" data-testid="dania-retry-save-composer"
      className="font-semibold underline" disabled={busy||processing} onClick={retrySave}>
      Retry save
     </button>}
    </div>}
   {!!latestAnswer&&(!privateLatest||suggestions.length>0)&&!busy&&!openingChat&&<section data-testid="dania-follow-up-suggestions" aria-label="Suggested follow-up questions" className="mb-2 border-b border-slate-200 pb-2">
    <h3 className="mb-1 flex items-center gap-2 text-xs font-semibold text-[#173950]"><Sparkles size={14}/> Explore further</h3>
    {privateLatest&&<p className="mb-2 text-xs text-slate-600">Based on this private document answer. Access is checked again when you send.</p>}
    {missingAttachment?<p className="text-xs text-slate-600">This answer used a previously uploaded file. Reattach the document and ask a fresh question to continue.</p>:suggestions.length?<div className="grid gap-1 sm:grid-cols-2">{suggestions.map((q,i)=><button key={latestAnswer.turn_id+":"+i} type="button" disabled={processing||sourceMode!==(privateLatest?'WEB_ONLY':latestAnswer.source_mode)} onClick={()=>chooseSuggestion(q)} className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-left text-xs leading-4 text-[#173950] hover:border-slate-500">{q}</button>)}</div>:<p data-testid="dania-suggestions-empty" className="text-xs text-slate-600">No follow-up suggestions were saved for this answer. Ask a new question to generate relevant suggestions.</p>}
    {suggestions.length>0&&!missingAttachment&&sourceMode!==(privateLatest?'WEB_ONLY':latestAnswer.source_mode)&&<p className="mt-1 text-xs text-slate-600">Return to the answer’s source mode to use these suggestions.</p>}
   </section>}
   {refTurn&&messages.some(m=>m.data?.turn_id===refTurn&&m.data?.private_knowledge)&&<div className="mb-2 flex items-center justify-between gap-2 rounded-md border border-[#dfd4d7] px-3 py-2 text-xs text-[#802536]"><span>Continuing selected private document answer</span><button type="button" className="underline" onClick={()=>{setRefTurn(null);setQuestion('');setEditedRefDraft('')}}>Clear reference</button></div>}
   <form className="space-y-2" onSubmit={e=>{e.preventDefault();submit()}}>
    <textarea ref={composerInput} rows={3} maxLength={3200} aria-label="Ask DANIA AI" value={question}
     onChange={e=>setQuestion(e.target.value)}
     placeholder="Ask anything, challenge a finding, return to an earlier draft, or request a document…"
     className="w-full rounded-lg border border-slate-300 p-3 text-sm"/>
    <div className="flex flex-wrap items-center justify-between gap-2">
     <div className="flex flex-wrap gap-1">
      <input className="hidden" type="file" accept=".pdf,.docx,.txt" multiple ref={chooser} onChange={upload}/>
      <button type="button" className="intel-ghost text-xs" disabled={busy||processing} onClick={()=>chooser.current?.click()}><Paperclip size={14}/> Upload document</button>
      <button type="button" className="intel-ghost text-xs" disabled={busy||processing} onClick={()=>setLinkOpen(x=>!x)}><Link2 size={14}/> Add link</button>
      <button type="button" className="intel-ghost text-xs" disabled={busy||processing} onClick={reset}><Plus size={14}/> New conversation</button>
     </div>
     <button type="submit" className="intel-button" disabled={busy||processing||!question.trim()}>
      {busy?<Loader2 size={16} className="animate-spin"/>:<ArrowRight size={16}/>}
      {busy?'Researching…':'Ask DANIA AI'}
     </button>
    </div>
   </form>
   <p className="mt-2 flex items-center gap-1 text-[11px] text-slate-500"><ShieldCheck size={12}/> PDF/DOCX/TXT up to 5 MB and public HTTPS links. Extracted attachment text is provided to the configured AI model when answering, not to public search. DANIA AI automatically saves completed public and approved document answers to your private history. Document access is checked when reopening; pending or unsupported private answers remain session-only. Uploaded files themselves are not retained; reattach files if needed.</p>
  </section>
  </section>
  </div>
  {shareDialog&&<ShareDialog key={shareDialog.scope+String(shareDialog.turnId||'')}
    initial={shareDialog} conversationId={conversationId} messages={messages}
    onClose={()=>setShareDialog(null)} onShared={()=>refreshShares().catch(()=>{})}/>}
 </main>;
}
