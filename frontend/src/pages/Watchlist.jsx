import { useEffect, useState } from 'react';
import { Link, useOutletContext, useSearchParams } from 'react-router-dom';
import { registry, useRegistry } from '@/components/intel/useIntel';
import '@/components/intel/officer-v18.css';
import {useLanguage} from '@/lib/LanguageContext';
import {useRefreshOnlyDirectoryView} from '@/lib/useRefreshOnlyDirectoryView';
import WatchlistReviewPanel from '@/components/intel/WatchlistReviewPanel';
import WatchlistReferenceReadiness from '@/components/intel/WatchlistReferenceReadiness';
import CandidateProjectPanel from '@/components/intel/CandidateProjectPanel';
import CandidateAssessmentInventory from '@/components/intel/CandidateAssessmentInventory';
import WatchlistNativeDiagnostic from '@/components/intel/WatchlistNativeDiagnostic';
import {useDev1Tools,Dev1ToolsToggle} from '@/components/intel/Dev1Tools';
import ManualAssessmentDialog from '@/components/intel/ManualAssessmentDialog';
import WatchlistRelevanceReason from '@/components/intel/WatchlistRelevanceReason';
import {useRef} from 'react';
import WatchlistPlatformBadge from '@/components/intel/WatchlistPlatformBadge';
import PostDetailsDrawer from '@/components/intel/PostDetailsDrawer';
import BannerArtwork, {useBannerAssets} from '@/components/intel/BannerArtwork';
import * as Dialog from '@radix-ui/react-dialog';
import WatchlistOverview from '@/components/intel/WatchlistOverview';
import WatchlistSourceCard from '@/components/intel/WatchlistSourceCard';
import WatchlistBulkCollectDialog from '@/components/intel/WatchlistBulkCollectDialog';
import WatchlistAccountProgress from '@/components/intel/WatchlistAccountProgress';
import CandidateAppearanceMeta from '@/components/intel/CandidateAppearanceMeta';
import PostEvidenceDetails from '@/components/intel/PostEvidenceDetails';

const errorText=e=>e?.response?.data?.detail||e?.response?.data?.error||e.message||'Request failed';
const safeUrl=value=>{try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
const nameKey=value=>String(value||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
function AliasEditor({value,onChange,canonical,disabled=false}){
 const {language}=useLanguage();
 const [draft,setDraft]=useState(''),[error,setError]=useState('');
 function add(){
  const next=[...value],seen=new Set([nameKey(canonical),...value.map(nameKey)]);
  for(const raw of draft.split(',')){
   const alias=raw.trim().replace(/\s+/g,' '),key=nameKey(alias);
   if(!alias||seen.has(key))continue;
   if(alias.length<3||alias.length>120||!key){setError('Enter a valid name of 3–120 characters.');return}
   if(next.length>=30){setError('A maximum of 30 alternative names is supported.');return}
   next.push(alias);seen.add(key)
  }
  onChange(next);setDraft('');setError('')
 }
 return <div className="v18-alias-editor">
  <div className="v18-alias-entry"><label className="block text-xs font-semibold">Other names or nicknames<input className="intel-input mt-1 w-full" disabled={disabled} value={draft} placeholder="Type a nickname or comma-separated names…" onChange={e=>{setDraft(e.target.value);setError('')}} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();add()}}}/></label><button type="button" className="intel-ghost" disabled={disabled||!draft.trim()} onClick={add}>Add nickname</button></div>
  <div className="v18-alias-pills">{value.length?value.map((alias,index)=><span className="v18-alias-pill" key={alias+'-'+index}>{alias}<button type="button" disabled={disabled} aria-label={'Remove nickname '+alias} onClick={()=>onChange(value.filter((_,j)=>index!==j))}>×</button></span>):<span className="v18-alias-empty">No alternative names registered</span>}</div>
  <p className="text-xs text-slate-500" data-i18n-exempt="true">{language==='id'?`${value.length}/30 nama alternatif terdaftar · Pilih Tambah sebelum menyimpan perubahan.`:`${value.length}/30 registered alternatives · Press Add before saving changes.`}</p>
  {draft.trim()&&<p className="text-xs text-amber-700">Unadded text is not saved. Press Add nickname first.</p>}
  {error&&<p role="alert" className="text-xs text-red-700">{error}</p>}
 </div>
}
const displayPlatform=value=>({twitter:'X','twitter-ai-search':'X',x:'X',instagram:'Instagram',facebook:'Facebook',youtube:'YouTube',tiktok:'TikTok',threads:'Threads',reddit:'Reddit'})[String(value||'').toLowerCase()]||value;
export default function Watchlist(){
 const {language}=useLanguage();
 const [params,setParams]=useSearchParams(),id=params.get('person');
 function openPerson(value,section=null){const next=new URLSearchParams(params);if(value)next.set('person',String(value));else next.delete('person');if(value&&section)next.set('view',section);else next.delete('view');setParams(next);}
 const context=useOutletContext()||{},canManage=context.access?.status==='Active'&&context.access?.permissions?.manage_watchlist===true,canAssess=context.access?.permissions?.review_ai_suggestions===true;
 const canRecordAppearance=canManage&&context.access?.permissions?.verify_evidence===true;
 const {assets:bannerAssets,onSaved:onBannerSaved,onRemoved:onBannerRemoved}=useBannerAssets();
 const tools=useDev1Tools();
 const {items,accounts,loading,error,refresh}=useRegistry({candidateOnly:true});
 const [query,setQuery]=useState(''),[creating,setCreating]=useState(false),[name,setName]=useState(''),[aliases,setAliases]=useState([]);
 const [watchStep,setWatchStep]=useState(0);
 // Enter the existing candidate profile wizard from the global Add Monitoring menu.
 useEffect(()=>{
  if(id||!canManage||params.get('create')!=='1')return;
  setCreating(true);setWatchStep(0);setFailure('');
  setParams(previous=>{const next=new URLSearchParams(previous);next.delete('create');return next},{replace:true});
 },[id,canManage,params.get('create'),setParams]);
 const [directoryView,setDirectoryView]=useRefreshOnlyDirectoryView('/watchlist'),[directoryProvince,setDirectoryProvince]=useState('ALL');
 const previousProfileId=useRef(id);
 useEffect(()=>{
  // Returning from a candidate's profile to the directory is a new visit.
  if(previousProfileId.current&&!id)setDirectoryView('grid');
  previousProfileId.current=id;
 },[id,setDirectoryView]);
 const [busy,setBusy]=useState(false),[message,setMessage]=useState(''),[failure,setFailure]=useState('');
 const people=items.filter(x=>x.type==='Candidate'),person=people.find(x=>String(x.id)===id);
 const registeredPublicAccounts=accounts.filter(a=>people.some(p=>String(p.id)===String(a.watchlist_id))).length;
 const visiblePeople=people.filter(p=>(directoryProvince==='ALL'||p.province===directoryProvince)&&
  [p.name,...(p.candidate_aliases||[])].join(' ').toLocaleLowerCase().includes(query.toLocaleLowerCase()));
 const visibleIds=visiblePeople.map(x=>String(x.id)).join(',');
 // Read historical public appearance metadata separately; a missing migration
 // must never block the existing candidate directory or monitored post feeds.
 const appearanceIds=people.map(x=>String(x.id)).sort().join(',');
 const [appearanceByCandidate,setAppearanceByCandidate]=useState({});
 const [appearanceStatus,setAppearanceStatus]=useState('loading');
 const [appearanceRevision,setAppearanceRevision]=useState(0);
 useEffect(()=>{
  const ids=appearanceIds.split(',').filter(Boolean);
  if(!ids.length){setAppearanceByCandidate({});setAppearanceStatus('ready');return}
  let active=true;
  setAppearanceStatus('loading');
  const chunks=[];
  for(let start=0;start<ids.length;start+=60)chunks.push(ids.slice(start,start+60));
  Promise.all(chunks.map(candidate_ids=>registry('candidateAppearanceBatch',{candidate_ids}))).then(values=>{
   if(!active)return;
   const next={};
   for(const result of values){
    // Verified evidence supersedes unverified read-only geographic signals.
    for(const [key,verified] of Object.entries(result.items||{})){
     next[key]=verified||result.signals?.[key]||null;
    }
   }
   setAppearanceByCandidate(next);setAppearanceStatus('ready');
  }).catch(()=>{if(active)setAppearanceStatus('unavailable')});
  return ()=>{active=false};
 },[appearanceIds,appearanceRevision]);
 const refreshAppearances=()=>setAppearanceRevision(value=>value+1);
 const totalsCache=useRef(new Map()),totalsInFlight=useRef(new Map());
 const [directoryTotals,setDirectoryTotals]=useState({});
 const directoryMounted=useRef(false),directoryGeneration=useRef(0);
 useEffect(()=>{
  directoryMounted.current=true;
  return ()=>{directoryMounted.current=false};
 },[]);
 function rememberTotals(candidateId,own,about){
  const key=String(candidateId),a=Number(own),b=Number(about);
  if(![a,b].every(v=>Number.isSafeInteger(v)&&v>=0))return;
  const value={own:a,about:b};
  totalsCache.current.set(key,{value,expires:Date.now()+60000});
  setDirectoryTotals(prev=>({...prev,[key]:value}));
 }
 const [countRefresh,setCountRefresh]=useState(0);
 useEffect(()=>{
  if(!visibleIds)return;
  // The counts belong to candidates, not to one render of the directory.
  // Navigation/search must not discard an already successful batch response.
  const ids=visibleIds.split(',').filter(Boolean);
  const generation=directoryGeneration.current;
  const now=Date.now(),needed=[];
  const cached={};
  for(const key of ids){
   const entry=totalsCache.current.get(key);
   if(entry?.expires>now)cached[key]=entry.value;
   else needed.push(key);
  }
  setDirectoryTotals(old=>{
   const next={...old,...cached};
   for(const key of needed)next[key]={loading:true};
   return next;
  });
  for(let pos=0;pos<needed.length;pos+=8){
   const batch=needed.slice(pos,pos+8),batchKey='batch:'+batch.join(',');
   let pending=totalsInFlight.current.get(batchKey);
   if(!pending){
    let timer;
    pending=new Promise((resolve,reject)=>{
     timer=setTimeout(()=>reject(new Error('Saved candidate counts took too long')),30000);
     registry('independentWatchlistCounts',{candidate_ids:batch}).then(resolve,reject);
    }).finally(()=>{clearTimeout(timer);if(totalsInFlight.current.get(batchKey)===pending)totalsInFlight.current.delete(batchKey)});
    totalsInFlight.current.set(batchKey,pending);
   }
   pending.then(result=>{
    if(generation!==directoryGeneration.current||!directoryMounted.current)return;
    const values=result?.counts||result?.data?.counts||{};
    const patch={};
    for(const key of batch){
     const raw=values[key],own=raw?.own_posts,about=raw?.related_posts;
     if(Number.isSafeInteger(own)&&Number.isSafeInteger(about)&&own>=0&&about>=0){
      const value={own,about};
      totalsCache.current.set(key,{value,expires:Date.now()+60000});
      patch[key]=value;
     }else patch[key]={unavailable:true};
    }
    if(directoryMounted.current)setDirectoryTotals(old=>({...old,...patch}));
   }).catch(()=>{
    if(generation!==directoryGeneration.current||!directoryMounted.current)return;
    setDirectoryTotals(old=>({...old,...Object.fromEntries(batch.map(key=>[key,{unavailable:true}]))}));
   });
  }
  // Intentionally no cleanup cancellation: changes to filters or candidate
  // navigation should not suppress a valid response for the same candidate ID.
 },[visibleIds,countRefresh]);
 async function create(e){
  e.preventDefault();if(!name.trim()){setWatchStep(0);setFailure('Candidate name is required.');return;}setBusy(true);setFailure('');
  try{const r=await registry('createIndependentWatchlist',{name:name.trim(),candidate_aliases:aliases});await refresh();setCreating(false);setWatchStep(0);setName('');setAliases([]);openPerson(r.item.id);}
  catch(e){setFailure(errorText(e))}finally{setBusy(false)}
 }
 return <main data-candidate-localization="true" className="v18-app v18-watchlist mx-auto max-w-[1460px] text-[#1a2d46] space-y-5">
  <header className="monitoring-hero rounded-2xl bg-gradient-to-r from-[#801b24] to-[#a52a2f] px-6 py-5 text-white md:px-8" data-testid="candidate-listening-page-heading" data-i18n-exempt="true">
   <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between sm:gap-8">
    <div className="min-w-0 flex-1">
     <h1 className="text-2xl font-bold md:text-3xl">{language==='id'?'Pemantauan Kandidat':'Candidate Listening'}</h1>
     <p className="mt-2 text-sm text-[#f9e9e6]">{language==='id'?'Pantau profil kandidat, unggahan publik dari akun mereka, dan percakapan tentang mereka.':'Monitor candidate profiles, their public posts, and conversations about them.'}</p>
    </div>
    <dl className="flex shrink-0 items-center border-t border-white/20 pt-4 sm:border-0 sm:pt-0" aria-label="Candidate Listening totals">
     <div className="flex min-w-[104px] flex-col-reverse pr-5" data-testid="watchlist-candidate-total">
      <dt className="mt-1 text-xs text-[#f9e9e6]">{language==='id'?'Kandidat':'Candidates'}</dt>
      <dd className="text-2xl font-bold leading-tight tabular-nums md:text-3xl" data-i18n-exempt="true" aria-live="polite">{loading||error?'—':people.length.toLocaleString()}</dd>
     </div>
     <div className="flex min-w-[125px] flex-col-reverse border-l border-white/25 pl-5" data-testid="watchlist-public-account-total" title="Public accounts registered to candidate profiles.">
      <dt className="mt-1 text-xs text-[#f9e9e6]">{language==='id'?'Akun publik':'Public accounts'}</dt>
      <dd className="text-2xl font-bold leading-tight tabular-nums md:text-3xl" data-i18n-exempt="true" aria-live="polite">{loading||error?'—':registeredPublicAccounts.toLocaleString()}</dd>
     </div>
    </dl>
   </div>
  </header>
  {tools.enabled&&<Dev1ToolsToggle tools={tools}/>}
  
  {loading&&!items.length?<p role="status">Loading tracked individuals…</p>:error?<p role="alert" className="text-red-700">{error}</p>:id&&!person?<p role="alert">Profile unavailable. <Link to="/watchlist" className="underline">Return to Watchlist</Link></p>:person?
    <Profile key={id} initialSection={params.get('view')}
     appearance={appearanceByCandidate[String(person.id)]} appearanceStatus={appearanceStatus}
     canRecordAppearance={canRecordAppearance} onAppearanceChange={refreshAppearances}
     initialSummary={directoryTotals[String(person.id)]} onTotals={rememberTotals} person={person} bannerAssets={bannerAssets} onBannerSaved={onBannerSaved} onBannerRemoved={onBannerRemoved} accounts={accounts.filter(a=>String(a.watchlist_id)===id)} canManage={canManage} canAssess={canAssess} developerTools={tools.enabled} refresh={refresh} back={()=>openPerson(null)}/>:
    <>
     {creating&&<div className="v18-watch-heading"><h2>Add to watchlist</h2><p className="text-sm text-[#60768c]">Create a candidate profile in three guided steps.</p></div>}
     {creating&&<form noValidate className="v18-wizard-layout v18-candidate-wizard" onSubmit={e=>{if(watchStep!==2){e.preventDefault();setFailure('Please review the candidate details before saving.');return}create(e)}} aria-label="Candidate editor">
      <aside className="v18-wizard-steps" aria-label="Candidate setup steps">
       {['Candidate identity','Public post sources','Review and save'].map((label,i)=><div key={label} className={'v18-wizard-step '+(watchStep===i?'is-active':watchStep>i?'is-done':'')}>
        <span>{watchStep>i?'✓':i+1}</span><div><strong>{label}</strong><small>{watchStep===i?'Current step':watchStep>i?'Completed':'Upcoming'}</small></div>
       </div>)}
      </aside>
      <div className="v18-wizard-panel">
       {watchStep===0&&<div className="v18-wizard-fields" data-testid="candidate-wizard-identity">
        <h3>Who would you like to monitor?</h3><p className="v18-subtle">Use the canonical name and record alternative names that refer to the same individual.</p>
        <label className="block text-sm font-medium">Full name<input className="intel-input mt-2 w-full" required maxLength={255} value={name} onChange={e=>setName(e.target.value)}/></label>
        <AliasEditor value={aliases} onChange={setAliases} canonical={name} disabled={busy}/>
        <div className="v18-wizard-source-options"><div><strong>Posts from their accounts</strong><p>Register public account URLs after saving.</p></div><div><strong>Posts about them</strong><p>Reuse existing captured Social Listening evidence.</p></div></div>
       </div>}
       {watchStep===1&&<div className="v18-wizard-fields" data-testid="candidate-wizard-sources">
        <h3>Choose what to monitor</h3><p className="v18-subtle">Both saved-source views become available when the profile is created.</p>
        <div className="v18-wizard-source-options"><div><strong>Posts from their accounts</strong><p>Register and verify public profiles, then explicitly start collection where supported.</p></div><div><strong>Posts about them</strong><p>Browse saved mentions from Social Listening without initiating an additional provider search.</p></div></div>
        
       </div>}
       {watchStep===2&&<div className="v18-wizard-fields" data-testid="candidate-wizard-review">
        <h3>Review candidate details</h3><p className="v18-subtle">Confirm names before saving the monitored profile.</p>
        <dl className="v18-wizard-review"><div><dt>Canonical name</dt><dd>{name||'Not specified'}</dd></div><div><dt>Registered nicknames</dt><dd>{aliases.join(', ')||'None'}</dd></div><div><dt>Saved-source feeds</dt><dd>From their accounts · About them</dd></div></dl>
        
       </div>}
       <div className="v18-wizard-actions"><button type="button" className="intel-ghost" disabled={busy} onClick={()=>watchStep===0?setCreating(false):setWatchStep(n=>Math.max(0,n-1))}>{watchStep===0?'Cancel':'Back'}</button>
        <span className="v18-subtle">Step {watchStep+1} of 3</span>
        {watchStep<2?<button key={'candidate-next-'+watchStep} type="button" className="intel-button" disabled={busy} onClick={()=>{if(watchStep===0&&!name.trim()){setFailure('Candidate name is required.');return}setFailure('');setWatchStep(n=>Math.min(2,n+1))}}>Continue →</button>:<button key="candidate-save" type="submit" data-testid="candidate-wizard-save" className="intel-button" disabled={busy}>{busy?'Saving…':'Save and open profile'}</button>}
       </div>
      </div>
     </form>}
     {failure&&<p role="alert" className="text-red-700">{failure}</p>}
     {!creating&&<div className="v18-watch-directory">
     <div className="v18-entry-head flex flex-wrap items-center justify-between gap-3" data-testid="candidate-listening-directory-heading">
      <div><h2>Monitored candidates</h2><p>Browse registered profiles and saved public posts.</p></div>
      <button type="button" className="v18-watch-refresh-counts" onClick={()=>{directoryGeneration.current+=1;totalsCache.current.clear();totalsInFlight.current.clear();setDirectoryTotals({});setCountRefresh(n=>n+1)}} title="Recheck saved post counts">↻ Refresh counts</button>
     </div>
     <div className="v18-entry-toolbar">
      <label className="v18-search-label"><span aria-hidden="true">⌕</span><input aria-label="Search individuals" placeholder="Find a candidate or alias" value={query} onChange={e=>setQuery(e.target.value)}/></label>
      <select aria-label="Filter watchlist by province" value={directoryProvince} onChange={e=>setDirectoryProvince(e.target.value)}>
       <option value="ALL">All provinces</option>
       {[...new Set(people.map(p=>p.province).filter(Boolean))].sort().map(x=><option key={x} value={x}>{x}</option>)}
      </select>
      <div className="v18-view-toggle" role="group" aria-label="Candidate display mode">
       <button type="button" aria-pressed={directoryView==='grid'} onClick={()=>setDirectoryView('grid')}>Grid</button>
       <button type="button" aria-pressed={directoryView==='list'} onClick={()=>setDirectoryView('list')}>List</button>
      </div>
     </div>
     <section className={'v18-people-shelf '+(directoryView==='list'?'v18-people-list':'')} aria-label="Candidate watchlist directory">
      {visiblePeople.map(p=>{
       const linked=accounts.filter(a=>String(a.watchlist_id)===String(p.id));
       return <article className="v18-person-card" key={String(p.id)} data-candidate-id={String(p.id)} data-count-status={directoryTotals[String(p.id)]?.unavailable?'unavailable':directoryTotals[String(p.id)]?.about!=null?'ready':'loading'}>
        <div className="v18-portrait">
         <div className="v18-portrait-placeholder v18-person-art" aria-label="Candidate portrait unavailable">
          <span aria-hidden="true">{(p.name||'C').split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()}</span>
          <small>Portrait not recorded</small>
         </div>
         <BannerArtwork kind="candidate" id={p.id} label={p.name} asset={bannerAssets['candidate:'+p.id]} canEdit={canManage} compactControls={directoryView==='list'} onSaved={onBannerSaved} onRemoved={onBannerRemoved}/>
         <span className={'v18-status '+(p.status==='Active'?'v18-status-ready':'v18-status-muted')}>{language==='id'?({Active:'Aktif','Under Review':'Dalam peninjauan',Inactive:'Tidak aktif'}[p.status]||p.status||'Tidak diketahui'):(p.status||'Unspecified')}</span>
        </div>
        <div className="v18-person-content"><h3>{p.name}</h3><p>{[p.regency_city,p.province].filter(Boolean).join(', ')||'Nationwide'}</p>
          <CandidateAppearanceMeta candidateId={p.id} appearance={appearanceByCandidate[String(p.id)]}
           status={appearanceStatus} language={language} variant="directory"/>
         <div className="v18-alias-chips">{(p.candidate_aliases||[]).slice(0,5).map((a,i)=><span key={a+i}>{a}</span>)}{(p.candidate_aliases||[]).length>5&&<span>+{p.candidate_aliases.length-5} more</span>}</div>
         <div className="v18-person-channels"><span className="v18-channel-icons">{[...new Set(linked.map(a=>displayPlatform(a.platform)))].map(p=><WatchlistPlatformBadge key={p} platform={p}/>)}</span>
          <span data-i18n-exempt="true"><strong>{linked.length}</strong> {language==='id'?'akun publik terdaftar':`registered public ${linked.length===1?'account':'accounts'}`}</span></div>
        </div>
        <div className="v18-feed-links" aria-label={'Saved post counts for '+p.name}><button type="button" title={directoryTotals[String(p.id)]?.unavailable?'Count unavailable. Use Refresh counts to retry.':directoryTotals[String(p.id)]?.own==null?'Retrieving saved count…':'Open saved account posts'} onClick={()=>openPerson(p.id,'own')}>
          <strong>{directoryTotals[String(p.id)]?.own!=null?directoryTotals[String(p.id)].own.toLocaleString():linked.length===0?'0':directoryTotals[String(p.id)]?.unavailable?'—':'…'}</strong><span>Posts from their accounts</span></button>
         <button type="button" title={directoryTotals[String(p.id)]?.unavailable?'Count unavailable. Use Refresh counts to retry.':directoryTotals[String(p.id)]?.about==null?'Retrieving saved count…':'Open related posts'} onClick={()=>openPerson(p.id,'related')}><strong>{directoryTotals[String(p.id)]?.about!=null?directoryTotals[String(p.id)].about.toLocaleString():directoryTotals[String(p.id)]?.unavailable?'—':'…'}</strong><span>Posts about them</span></button></div>
        <div className="v18-person-footer"><button type="button" onClick={()=>openPerson(p.id)}>View profile <span aria-hidden="true">→</span></button></div>
       </article>
      })}
     </section>
     {!people.length&&<div className="v18-empty">{canManage?<div className="flex flex-col items-center gap-3"><p>No candidates are being monitored yet.</p><button type="button" className="intel-button" onClick={()=>{setCreating(true);setWatchStep(0);setFailure('')}}>Add your first candidate</button></div>:'No accessible tracked individuals.'}</div>}
     {people.length>0&&!people.some(p=>(directoryProvince==='ALL'||p.province===directoryProvince)&&[p.name,...(p.candidate_aliases||[])].join(' ').toLocaleLowerCase().includes(query.toLocaleLowerCase()))&&<p className="v18-empty">No candidates match the selected name, alias or province.</p>}
     </div>}
    </>}
 </main>
}

function Profile({person,accounts,canManage,canAssess,developerTools,refresh,back,initialSection,initialSummary,onTotals,bannerAssets,onBannerSaved,onBannerRemoved,appearance,appearanceStatus,canRecordAppearance,onAppearanceChange}){
 const {language}=useLanguage();
 const id=String(person.id),[tab,setTab]=useState(initialSection==='own'?'Own Posts':initialSection==='related'?'Related Posts':'Overview'),[page,setPage]=useState(1),[tick,setTick]=useState(0);
 const [countsSettled,setCountsSettled]=useState(()=>initialSummary?.own!=null&&initialSummary?.about!=null);
 const [feed,setFeed]=useState(null),[summary,setSummary]=useState(()=>initialSummary?.own!=null&&initialSummary?.about!=null?{own_posts:initialSummary.own,related_posts:initialSummary.about}:null),[sync,setSync]=useState(null),[busy,setBusy]=useState(false),[feedBusy,setFeedBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 useEffect(()=>{
  if(initialSummary?.own==null||initialSummary?.about==null)return;
  const own=Number(initialSummary.own),related=Number(initialSummary.about);
  if(!Number.isSafeInteger(own)||!Number.isSafeInteger(related)||own<0||related<0)return;
  setSummary({own_posts:own,related_posts:related});
  setCountsSettled(true);
 },[id,initialSummary?.own,initialSummary?.about]);
 const [pendingAccount,setPendingAccount]=useState(null),[accountNotice,setAccountNotice]=useState(null),[manualAssessmentOpen,setManualAssessmentOpen]=useState(false);
 const [accountProgressOpen,setAccountProgressOpen]=useState(false);
 const [bulkOpen,setBulkOpen]=useState(false),[bulkLoading,setBulkLoading]=useState(false),
  [bulkStarting,setBulkStarting]=useState(false),[bulkPreview,setBulkPreview]=useState(null),
  [bulkError,setBulkError]=useState(''),[bulkResults,setBulkResults]=useState({}),
  [bulkPending,setBulkPending]=useState(null);
 const [centralFilter,setCentralFilter]=useState('ALL');
 const [lookback,setLookback]=useState(''),[aliasText,setAliasText]=useState(person.candidate_aliases||[]),priority=person.priority||'Medium',[status,setStatus]=useState(person.status||'Active');
 const [platform,setPlatform]=useState('instagram'),[url,setUrl]=useState(''),[handle,setHandle]=useState('');
 const [showAddProfile,setShowAddProfile]=useState(false);
 const [feedSearch,setFeedSearch]=useState(''),[feedPlatform,setFeedPlatform]=useState('ALL'),[feedSort,setFeedSort]=useState('ENGAGEMENT');
 const [selectedPostId,setSelectedPostId]=useState(null);
 const [ownLookback,setOwnLookback]=useState(''),[feedFiltersOpen,setFeedFiltersOpen]=useState(false);
 const savedAliasKey=JSON.stringify(person.candidate_aliases||[]);
 useEffect(()=>{
  if(initialSummary?.own!=null&&initialSummary?.about!=null)return;
  let active=true;
  let timeout;
  const limited=new Promise((resolve,reject)=>{
   timeout=setTimeout(()=>reject(new Error('Candidate counts timed out')),15000);
   registry('independentWatchlistFeed',{page:1,page_size:1,relation:'ALL',counts_only:true},id).then(resolve,reject);
  });
  limited.then(r=>{
   if(active&&String(r.watchlist_id)===id&&Number.isSafeInteger(r.own_posts)&&Number.isSafeInteger(r.related_posts)){
    setSummary(old=>old||{own_posts:r.own_posts,related_posts:r.related_posts});
    onTotals?.(id,r.own_posts,r.related_posts);
   }
  }).catch(()=>{}).finally(()=>{clearTimeout(timeout);if(active)setCountsSettled(true)});
  return ()=>{active=false;clearTimeout(timeout)};
 },[id]);
 useEffect(()=>{setAliasText(JSON.parse(savedAliasKey))},[id,savedAliasKey]);
 const requestedRelation=tab==='Own Posts'?'OWN_POST':tab==='Related Posts'?'THIRD_PARTY_MENTION':'ALL';
 const relatedDays=requestedRelation==='THIRD_PARTY_MENTION'&&lookback?Number(lookback):null;
 const pageSize=tab==='Overview'?50:20;
 const feedKey=JSON.stringify([id,requestedRelation,page,pageSize,tick,relatedDays,savedAliasKey,centralFilter,canAssess,feedSort]);
 const data=feed?.key===feedKey?feed.data:null;
 useEffect(()=>{let active=true;setFeedBusy(true);setError('');
  // Avoid competing full-source scans. Resolve the lightweight counts first
  // on Overview; direct Own/Related feeds still load immediately.
  if(tab==='Overview'&&!countsSettled)return ()=>{active=false};
  let feedTimeout;
  const boundedFeed=new Promise((resolve,reject)=>{
   feedTimeout=setTimeout(()=>reject(new Error('Saved activity request timed out. Retry this tab.')),25000);
   registry('independentWatchlistFeed',{page,page_size:pageSize,relation:requestedRelation,sort:feedSort.toLowerCase(),related_lookback_days:relatedDays,include_central_relevance:canAssess&&requestedRelation!=='ALL',central_relevance:centralFilter},id).then(resolve,reject);
  });
  boundedFeed.then(r=>{
   if(!active)return;
   if(String(r.watchlist_id)!==id||Number(r.page)!==page||(r.relation&&r.relation!==requestedRelation)||(r.related_lookback_days??null)!==relatedDays||
      (requestedRelation!=='ALL'&&(r.posts||[]).some(p=>p.relation!==requestedRelation))){
    setError('The returned feed does not match this tab. Refresh saved posts.');setFeed(null);return
   }
   setFeed({key:feedKey,data:r});
   setSummary({own_posts:r.own_posts,related_posts:r.related_posts});
   onTotals?.(id,r.own_posts,r.related_posts)
  }).catch(e=>{if(active){setFeed(null);setError(errorText(e))}}).finally(()=>{clearTimeout(feedTimeout);if(active)setFeedBusy(false)});
  return ()=>{active=false;clearTimeout(feedTimeout)}
 },[feedKey,countsSettled]);
 useEffect(()=>{let active=true;registry('watchlistSyncStatus',{},id).then(r=>{if(active)setSync(r)}).catch(e=>{if(active&&['Channels','Own Posts'].includes(tab)){setSync(null);setAccountNotice({message:'Could not refresh collection status: '+errorText(e)})}});return ()=>{active=false}},[id,tick,tab]);
 useEffect(()=>{
  if(!pendingAccount)return;
  let active=true,timer,attempts=0;
  const poll=async()=>{
   try{
    const r=await registry('watchlistSyncStatus',{},id);
    if(!active)return;
    setSync(r);
    const s=r.accounts?.find(x=>String(x.account_id)===pendingAccount.id),receipt=s?.latest_collection;
    if(receipt&&receipt.run_id!==pendingAccount.previousRun&&['COMPLETED','PARTIAL','FAILED'].includes(receipt.status)){
     setPendingAccount(null);setAccountNotice({id:pendingAccount.id,receipt,message:(receipt.status==='COMPLETED'&&receipt.new_posts===0?'No new posts found; saved posts retained. ':'')+(receipt.attribution_gap?'Some returned posts could not be attributed to this account. ':'')+(receipt.provider_outcome_uncertain?'Provider outcome requires review. ':'')});setTick(x=>x+1);return;
    }
   }catch(e){if(!active)return;setAccountNotice({id:pendingAccount.id,message:'Could not refresh collection status. '+errorText(e)})}
   if(!active)return;
   if(++attempts>=30){setPendingAccount(null);setAccountNotice({id:pendingAccount.id,message:'Collection outcome not yet confirmed. Refresh collection status; do not submit another request until resolved.'});return;}
   timer=setTimeout(poll,3000);
  };
  timer=setTimeout(poll,1000);
  return ()=>{active=false;clearTimeout(timer)};
 },[id,pendingAccount]);
 // Bulk collections are server-approved, queued sequentially and polled
 // through the existing read-only status action. No extra paid requests on poll.
 useEffect(()=>{
  if(!bulkPending)return;
  let alive=true,timer,attempts=0;
  const poll=async()=>{
   try{
    const response=await registry('watchlistSyncStatus',{},id);
    if(!alive)return;
    setSync(response);
    const byId=new Map((response.accounts||[]).map(a=>[String(a.account_id),a]));
    const next={};
    for(const accountId of bulkPending.ids){
     const current=byId.get(accountId);
     const previous=bulkPending.previous[accountId]??null;
     const receipt=current?.latest_collection;
     const settled=receipt&&String(receipt.run_id)!==String(previous)
      &&['COMPLETED','PARTIAL','FAILED'].includes(receipt.status);
     if(settled){
      next[accountId]={state:'DONE',receipt,message:receipt.status+' · '+(receipt.new_posts??0)+' saved'+(receipt.attribution_gap||receipt.provider_outcome_uncertain?' · Review required':'')};
     }else if(current&&['BUDGET_PAUSED','RECOVERY_REQUIRED','OUTCOME_UNCERTAIN','UNSUPPORTED','NEEDS_HANDLE','ERROR'].includes(current.state)){
      next[accountId]={state:'BLOCKED',message:current.last_error||'Collection stopped: '+current.state};
     }else{
      next[accountId]={state:current?.state==='RUNNING'?'RUNNING':'QUEUED',
        message:current?.state==='RUNNING'?'Collecting…':'Queued…'};
     }
    }
    setBulkResults(next);
    if(bulkPending.ids.every(accountId=>['DONE','BLOCKED'].includes(next[accountId]?.state))){
     setBulkPending(null);setTick(t=>t+1);setNotice('Bulk collection finished. Review each account outcome below.');return;
    }
   }catch(e){
    if(alive)setBulkError('Could not refresh account collection status: '+errorText(e));
   }
   if(!alive)return;
   // Up to 25 sources can take a minute or longer each. The previous
   // three-minute watchdog stopped monitoring before large batches finished.
   if(++attempts>=540){
    setBulkPending(null);
    setBulkError('Some outcomes remain unconfirmed after extended monitoring. Collection may still be running on the server; check account status before another paid request.');
    return;
   }
   // Poll frequently while the officer is watching the initial batch,
   // then back off to reduce read-only status traffic for long queues.
   // Status checks never trigger provider collection or credit charges.
   timer=setTimeout(poll,attempts<=30?1200:5000);
  };
  timer=setTimeout(poll,1200);
  return ()=>{alive=false;clearTimeout(timer)};
 },[id,bulkPending]);
 async function openBulkCollection(){
  if(busy||bulkLoading||bulkStarting||pendingAccount||bulkPending)return;
  setBulkError('');setBulkPreview(null);
  setBulkResults({});setBulkLoading(true);setBulkOpen(true);
  try{
   const result=await registry('watchlistBulkFetchPreview',{},id);
   setBulkPreview(result);
  }catch(e){setBulkError(errorText(e))}
  finally{setBulkLoading(false)}
 }
 async function startBulkCollection(){
  if(!bulkPreview?.eligible_count||!bulkPreview?.preview_token||bulkStarting||pendingAccount||bulkPending)return;
  // The explicit cost-approval action is the Confirm collection button shown
  // after eligibility and maximum provider credits; no second native popup.

  setBulkError('');setBulkStarting(true);
  try{
   const result=await registry('watchlistBulkFetchStart',
    {preview_token:bulkPreview.preview_token,confirmed:true},id);
   const ids=result.queued_account_ids||[];
   const initial={};
   for(const a of bulkPreview.eligible)initial[a.account_id]={
    state:ids.includes(a.account_id)?'QUEUED':'BLOCKED',
    message:ids.includes(a.account_id)?'Queued…':'Not queued'};
   for(const blocked of result.skipped||[])initial[blocked.account_id]={
    state:'BLOCKED',message:blocked.reason||'Skipped'};
   setBulkResults(initial);
   setBulkPreview(v=>({...v,skipped:result.skipped||v.skipped,
    eligible_count:ids.length,eligible:v.eligible.filter(a=>ids.includes(a.account_id))}));
   if(ids.length){
    const previous={};
    for(const accountId of ids)previous[accountId]=sync?.accounts?.find(a=>String(a.account_id)===accountId)?.latest_collection?.run_id??null;
    setBulkPending({ids,previous});
    setNotice('Approved '+ids.length+' account collections; progress is shown per account.');
   }else setBulkError('No accounts were queued. Review the skipped-account reasons.');
  }catch(e){setBulkError(errorText(e));}
  finally{setBulkStarting(false)}
 }
 async function action(fn){setBusy(true);setError('');setNotice('');try{await fn()}catch(e){setError(errorText(e))}finally{setBusy(false)}}
 async function saveSettings(e){e.preventDefault();await action(async()=>{await registry('updateWatchlist',{candidate_aliases:aliasText,priority,status},id);await refresh();setTick(x=>x+1);setNotice('Monitoring settings saved.')})}
 async function addChannel(e){e.preventDefault();await action(async()=>{await registry('addAccount',{platform,url,handle},id);await refresh();setUrl('');setHandle('');setShowAddProfile(false);setTick(x=>x+1);setNotice('Channel registered.')})}
 async function continueAccount(a,s){await action(async()=>{if(!window.confirm('Continue the saved account collection? The next page may cost 1 credit. The administrator credit budget still applies.'))return;const r=await registry('requestAccountFetch',{account_id:String(a.id),recovery_run_id:s.continuation_run_id,confirmed:true},id);setAccountNotice({id:String(a.id),message:r.reason||(r.status==='QUEUED'?'Collection request submitted. Checking status…':'Collection status: '+r.status)});if(r.status==='QUEUED'){setAccountProgressOpen(true);setPendingAccount({id:String(a.id),previousRun:sync?.accounts?.find(x=>String(x.account_id)===String(a.id))?.latest_collection?.run_id??null});}else setTick(x=>x+1)})}
 async function restartAccount(a,s){await action(async()=>{if(!window.confirm('Start a fresh check from the retained checkpoint? The previous attribution gap will remain recorded. This may cost up to 2 credits.'))return;const r=await registry('requestAccountFetch',{account_id:String(a.id),recovery_run_id:s.restart_run_id,restart_after_review:true,confirmed:true},id);setAccountNotice({id:String(a.id),message:r.reason||(r.status==='QUEUED'?'Fresh check submitted. Checking status…':'Collection status: '+r.status)});if(r.status==='QUEUED'){setAccountProgressOpen(true);setPendingAccount({id:String(a.id),previousRun:s.latest_collection?.run_id??null});}else setTick(x=>x+1)})}
 async function fetchAccount(a){await action(async()=>{if(!window.confirm('Collect the latest posts from this registered public channel? The first check may use up to 2 credits. The configured account collection budget still applies.'))return;const r=await registry('requestAccountFetch',{account_id:String(a.id),confirmed:true},id);setAccountNotice({id:String(a.id),message:r.reason||(r.status==='QUEUED'?'Collection request submitted. Checking status…':'Collection status: '+r.status)});if(r.status==='QUEUED'){setAccountProgressOpen(true);setPendingAccount({id:String(a.id),previousRun:sync?.accounts?.find(x=>String(x.account_id)===String(a.id))?.latest_collection?.run_id??null});}else setTick(x=>x+1)})}
 function collectionBlock(a){
  const state=sync?.accounts?.find(x=>String(x.account_id)===String(a.id));
  if(!canManage)return 'Collection requires permission.';
  if(person.status!=='Active')return 'Activate tracking before collecting posts.';
  if(!sync)return 'Checking collection availability…';
  if(!state)return 'Account collection status unavailable. Refresh saved posts.';
  if(!['instagram','tiktok','youtube','facebook','x','twitter','threads','reddit'].includes(String(a.platform||'').toLowerCase()))
   return 'Account collection is not available for this platform. Online News is excluded.';
  if(state.identity_status!=='REGISTERED_PROFILE_URL_MATCH')
   return 'The account URL and handle must match a supported public profile.';
  if(state.state==='BUDGET_PAUSED')return 'Credit budget paused collection for this account.';
  if(['UNSUPPORTED','NEEDS_HANDLE'].includes(state.state))return 'This account must have a valid supported public profile.';
  if(state.provider_attribution_hold)return 'Collection on hold — provider returned posts from different accounts. Administrator investigation required.';
  if(state.state==='RECOVERY_REQUIRED')return 'Collection on hold — previous collection needs recovery.';
  if(state.state==='OUTCOME_UNCERTAIN')return 'Collection on hold — previous request outcome is uncertain.';
  if(state.state==='RUNNING'||pendingAccount?.id===String(a.id))return 'Collection in progress.';
  if(!sync.manual_fetch_available)return 'Collection unavailable — provider or credit allowance not configured.';
  if(busy||pendingAccount||bulkPending||bulkStarting)return 'Another collection request is in progress.';
  return '';
 }
 const soleSourceStatus=accounts.length===1?sync?.accounts?.find(x=>String(x.account_id)===String(accounts[0].id)):null;
 const soleRecoveryMode=soleSourceStatus?.state==='RECOVERY_REQUIRED'&&!soleSourceStatus?.provider_attribution_hold
  ?(soleSourceStatus.continuation_run_id?'CONTINUE':soleSourceStatus.restart_run_id?'RESTART':null):null;
 function collectOwnLatest(){
  if(!accounts.length){openTab('Channels');return}
  if(accounts.length===1){
   if(soleRecoveryMode==='CONTINUE'){continueAccount(accounts[0],soleSourceStatus);return}
   if(soleRecoveryMode==='RESTART'){restartAccount(accounts[0],soleSourceStatus);return}
   if(!collectionBlock(accounts[0]))fetchAccount(accounts[0]);
   return;
  }
  openBulkCollection();
 }
 const posts=data?.posts||[];
 const feedPlatforms=[...new Set(posts.map(p=>displayPlatform(p.platform)).filter(Boolean))].sort();
 const ownCutoff=ownLookback&&tab==='Own Posts'?Date.now()-Number(ownLookback)*86400000:null;
 // The server ranks the entire authorized feed before pagination.
 // Do not resort only the visible 20 posts and hide older high-engagement posts.
 const displayPosts=posts.filter(p=>(feedPlatform==='ALL'||displayPlatform(p.platform)===feedPlatform)&&[p.text,p.author_name,p.platform].join(' ').toLocaleLowerCase().includes(feedSearch.trim().toLocaleLowerCase())&&(!ownCutoff||(p.published_at&&Date.parse(p.published_at)>=ownCutoff)));
 const [assessmentPreview,setAssessmentPreview]=useState(null),[assessmentBusy,setAssessmentBusy]=useState(false),[correlationPreview,setCorrelationPreview]=useState(null),[correlationBusy,setCorrelationBusy]=useState(false);
 async function checkAssessmentPage(){
  const requestedKey=feedKey;
  setAssessmentBusy(true);setAssessmentPreview(null);setCorrelationPreview(null);
  try{const ids=posts.map(p=>String(p.id)),r=await registry('watchlistAssessmentBatchStatus',{result_ids:ids},id);
   if(r.available===true&&(!Array.isArray(r.items)||r.items.length!==ids.length||new Set(r.items.map(x=>String(x.result_id))).size!==ids.length||r.items.some(x=>!ids.includes(String(x.result_id)))))throw new Error('Assessment readiness does not match this page. Refresh and check again.');
   setAssessmentPreview({key:requestedKey,snapshot:data,data:r})
  }catch(e){setAssessmentPreview({key:requestedKey,snapshot:data,error:errorText(e)})}finally{setAssessmentBusy(false)}
 }
 useEffect(()=>{if(!developerTools&&canAssess&&data&&posts.length&&['Own Posts','Related Posts'].includes(tab))checkAssessmentPage()},[developerTools,canAssess,feedKey,data,tab]);
 const [pilot,setPilot]=useState(null),[pilotBusy,setPilotBusy]=useState(false);
 async function previewPilot(post){
  const key=feedKey;setPilotBusy(true);
  try{const result=await registry('watchlistAssessmentPilotPreview',{result_id:String(post.id)},id);setPilot({key,source:String(post.id),result})}
  catch(e){setPilot({key,source:String(post.id),error:errorText(e)})}finally{setPilotBusy(false)}
 }
 async function startPilot(post,preview){
  if(!window.confirm('Assess this saved capture using the configured AI provider? Up to two billable AI requests may be made. No new social collection or publication.'))return;
  const key=feedKey;setPilotBusy(true);
  try{const result=await registry('watchlistAssessmentPilotStart',{result_id:String(post.id),approval_request:preview.approval_request,confirmed:true},id);setPilot({key,source:String(post.id),result});setAssessmentPreview(null);setCorrelationPreview(null)}
  catch(e){setPilot({key,source:String(post.id),error:errorText(e)})}finally{setPilotBusy(false)}
 }
 const currentAssessment=assessmentPreview?.key===feedKey&&assessmentPreview.snapshot===data?assessmentPreview:null;
 const currentCorrelation=correlationPreview?.key===feedKey&&correlationPreview.snapshot===data?correlationPreview:null;
 const compatibleIds=currentAssessment?.data?.available===true?(currentAssessment.data.items||[]).filter(x=>x.state==='COMPATIBLE_SAVED_ASSESSMENT'&&x.reuse_available===true).map(x=>String(x.result_id)):[];
 const unresolvedCount=posts.length-compatibleIds.length;
 async function checkCorrelation(){
  if(!compatibleIds.length)return;
  const key=feedKey,ids=[...compatibleIds],selectedCount=posts.length;setCorrelationBusy(true);setCorrelationPreview(null);
  try{const r=await registry('watchlistCorrelationPreview',{result_ids:ids},id);
   if(r.available===true&&r.source_count!==ids.length)throw new Error('Correlation response does not match the selected assessed captures.');
   setCorrelationPreview({key,snapshot:data,selectedCount,ids,data:r})
  }catch(e){setCorrelationPreview({key,snapshot:data,error:errorText(e)})}finally{setCorrelationBusy(false)}
 }
 const assessmentLabels={NOT_ASSESSED:'No saved assessment',INPUT_CHANGED:'Source or assessment inputs changed',RECONCILIATION_REQUIRED:'Existing assessment requires reconciliation',QUALITY_REVIEW_REQUIRED:'Assessment format requires review',COMPATIBLE_SAVED_ASSESSMENT:'Compatible saved assessment'};
 const currentLoading=feedBusy||(!data&&!error);
 const feedHeading=requestedRelation==='OWN_POST'?(language==='id'?'Unggahan dari akun mereka':'Posts from their accounts'):(language==='id'?'Unggahan tentang mereka':'Posts about them');
 const tabLabels=language==='id'?{'Overview':'Ringkasan','Own Posts':'Unggahan dari akun mereka','Related Posts':'Unggahan tentang mereka','Channels':'Profil Media Sosial','Monitoring Settings':'Pengaturan Pemantauan'}:{'Overview':'Overview','Own Posts':'Posts from their accounts','Related Posts':'Posts about them','Channels':'Social Media Profiles','Monitoring Settings':'Monitoring Settings'};
 const tabHelp={'Overview':'Overview of saved public activity and monitoring sources.','Own Posts':'Saved posts matched to registered public profiles.','Related Posts':'Collect new public mentions through Candidate Listening or browse saved evidence for free.','Channels':'Register public profile URLs and collect posts from them.','Monitoring Settings':'Manage profile names and status.'};
 function openTab(t){setSelectedPostId(null);setManualAssessmentOpen(false);setCentralFilter('ALL');setFeedSearch('');setFeedPlatform('ALL');setFeedSort('ENGAGEMENT');setFeedFiltersOpen(false);setTab(t);setPage(1)}
 return <section className="v18-profile-detail space-y-4">
  <button type="button" onClick={back} className="text-sm font-semibold text-[#a52a2f]">← All tracked individuals</button>
  <div className="v18-profile-dossier">
   <div className="v18-profile-photo"><div className="v18-portrait-placeholder v18-person-art"><span aria-hidden="true">{(person.name||'C').split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase()}</span><small>Portrait not recorded</small></div><BannerArtwork kind="candidate" id={person.id} label={person.name} asset={bannerAssets['candidate:'+person.id]} canEdit={canManage} onSaved={onBannerSaved} onRemoved={onBannerRemoved}/></div>
   <div className="v18-profile-copy"><span className="v18-detail-kicker">CANDIDATE PROFILE</span><h2>{person.name}</h2>
    <p data-i18n-exempt="true">{language==='id'?({Active:'Aktif','Under Review':'Dalam peninjauan',Inactive:'Tidak aktif'}[person.status]||person.status):person.status} · {[person.regency_city,person.province].filter(Boolean).join(', ')||(language==='id'?'Nasional':'National')}</p>
     <CandidateAppearanceMeta candidateId={person.id} appearance={appearance} status={appearanceStatus}
      language={language} variant="profile" canRecord={canRecordAppearance} onSaved={onAppearanceChange}/>
    {(person.candidate_aliases||[]).length>0&&<div className="v18-alias-chips">{person.candidate_aliases.map((a,i)=><span key={a+i}>{a}</span>)}</div>}
    <p>{person.description||'Public profile monitoring; identity and allegations require verification.'}</p>
    <div className="v18-person-channels"><span className="v18-channel-icons">{[...new Set(accounts.map(a=>displayPlatform(a.platform)))].map(p=><WatchlistPlatformBadge key={p} platform={p}/>)}</span> {language==='id'?`${accounts.length} akun publik terdaftar`:`${accounts.length} registered public ${accounts.length===1?'account':'accounts'}`}</div>
   </div></div>
  <nav aria-label="Individual profile sections" className="flex flex-wrap gap-1 rounded-xl border border-[#e8e4e1] bg-white px-2 pt-2 shadow-sm">{['Overview','Own Posts','Related Posts','Channels','Monitoring Settings'].map(t=><button type="button" key={t} aria-pressed={tab===t} className={tab===t?'border-b-[3px] border-[#a52a2f] bg-[#fcf3f1] px-4 py-3 text-sm font-bold text-[#86282b]':'border-b-[3px] border-transparent px-4 py-3 text-sm font-semibold text-[#57616c] hover:bg-[#f7f5f4]'} onClick={()=>openTab(t)}>{tabLabels[t]}</button>)}</nav>{!['Own Posts','Related Posts'].includes(tab)&&<p className="px-1 text-sm text-slate-600">{tabHelp[tab]}</p>}
  {error&&<p role="alert" className="text-red-700">{error}</p>}{notice&&<p role="status" className="text-teal-800">{notice}</p>}
  {!['Overview','Own Posts','Related Posts'].includes(tab)&&<div className="grid grid-cols-1 overflow-hidden rounded-xl border border-[#e9e5e2] bg-white sm:grid-cols-3">{[[summary?.own_posts??(feedBusy?'…':'—'),'Posts from their accounts'],[summary?.related_posts??(feedBusy?'…':'—'),'Posts about them'],[accounts.length,'Public profiles']].map(([v,l])=><div key={l} className="flex flex-col gap-1 border-b border-[#e9e5e2] px-5 py-4 last:border-0 sm:border-b-0 sm:border-r"><span className="text-xs font-semibold text-[#66717b]">{l}</span><strong className="text-3xl font-bold tracking-tight text-[#243447]">{v}</strong><span className="text-xs text-[#848992]">{language==='id'?'Catatan pemantauan tersimpan':'Saved monitoring records'}</span></div>)}</div>}
  {(pendingAccount||accountNotice?.receipt)&&!accountProgressOpen&&<button type="button" className="intel-ghost text-xs" onClick={()=>setAccountProgressOpen(true)}>View account collection progress</button>}
  <Dialog.Root open={accountProgressOpen} onOpenChange={setAccountProgressOpen}>
   <Dialog.Portal>
    <Dialog.Overlay className="fixed inset-0 z-[100] bg-slate-900/50"/>
    <Dialog.Content data-candidate-listening-portal="true" className="fixed left-1/2 top-1/2 z-[101] flex w-[min(95vw,620px)] max-h-[86vh] -translate-x-1/2 -translate-y-1/2 flex-col gap-3 overflow-y-auto rounded-xl bg-white p-5 shadow-2xl" data-testid="watchlist-single-collection-dialog">
     <div className="flex items-start justify-between gap-4">
      <div><Dialog.Title className="text-lg font-bold text-[#243447]">Collect latest posts</Dialog.Title>
       <Dialog.Description className="mt-1 text-sm text-slate-600">{accounts.find(a=>String(a.id)===String(pendingAccount?.id??accountNotice?.id))?.handle||'Registered public account'}</Dialog.Description></div>
      <Dialog.Close className="rounded-md border px-3 py-1.5 text-sm" aria-label="Close account collection">✕</Dialog.Close>
     </div>
     <WatchlistAccountProgress rows={[{account_id:String(pendingAccount?.id??accountNotice?.id)}]}
      results={accountNotice?.receipt?{[String(accountNotice.id)]:{state:'DONE',receipt:accountNotice.receipt}}:{}} pending={Boolean(pendingAccount)}/>
     {accountNotice?.message&&<p role="status" className="text-xs text-slate-600">{accountNotice.message}</p>}
     <div className="flex justify-end border-t pt-3"><Dialog.Close className="rounded-lg bg-[#8d1f2e] px-4 py-2 text-sm font-semibold text-white">{pendingAccount?'Close':'Done'}</Dialog.Close></div>
    </Dialog.Content>
   </Dialog.Portal>
  </Dialog.Root>
  {summary&&(!data||feedBusy)&&<p className="text-xs text-slate-500" role="status">Showing last loaded totals while refreshing saved posts.</p>}
  
  {tab==='Overview'&&developerTools&&canAssess&&<CandidateAssessmentInventory key={id} candidateId={id} developerTools={developerTools}/>}
  {tab==='Overview'&&<WatchlistOverview data={data} summary={summary} accounts={accounts} loading={currentLoading} error={error} onNavigate={openTab}/>}
  {(tab==='Own Posts'||tab==='Related Posts')&&<section key={requestedRelation} data-testid="watchlist-post-feed" data-feed-relation={requestedRelation} aria-busy={currentLoading} className="space-y-4"><header className="v18-watch-feed-heading"><div><h3 data-i18n-exempt>{feedHeading}</h3><p>{language==='id'?'Jelajahi bukti yang sudah tersimpan.':'Browse existing saved evidence.'}</p></div>{tab==='Own Posts'?<button type="button" className="v18-watch-feed-action" aria-label={accounts.length>1?'Collect latest posts — All Accounts':soleRecoveryMode==='CONTINUE'?'Continue saved collection':soleRecoveryMode==='RESTART'?'Start fresh check':accounts.length?'Collect latest posts':'Add public profile'} disabled={!canManage||busy||!!pendingAccount||bulkLoading||bulkStarting||!!bulkPending||(accounts.length===1&&(soleRecoveryMode?!sync?.manual_fetch_available:!!collectionBlock(accounts[0])))} onClick={collectOwnLatest}>{accounts.length>1?'↻  Collect Latest — All Accounts':soleRecoveryMode==='CONTINUE'?'↻  Continue saved collection':soleRecoveryMode==='RESTART'?'↻  Start fresh check':accounts.length?'↻  Collect latest posts':'+ Add public profile'}</button>:<button type="button" className="v18-watch-feed-action" aria-label="Refresh saved posts" onClick={()=>setTick(x=>x+1)}>↻  Refresh saved posts</button>}</header>
{tab==='Related Posts'&&<div className="v18-watchlist-lower-section"><CandidateProjectPanel person={person} canManage={canManage} developerTools={developerTools} refreshKey={tick} onCollected={()=>setTick(x=>x+1)} onOpenSettings={()=>openTab('Monitoring Settings')}/></div>}
{tab==='Own Posts'&&accounts.length>1&&<div className="flex flex-wrap items-center gap-3 text-xs">
 
 {bulkPending&&<button type="button" className="font-semibold text-[#8d1f2e] underline" onClick={()=>setBulkOpen(true)} data-testid="reopen-bulk-progress">
  View collection progress ({bulkPending.ids.filter(accountId=>['DONE','BLOCKED'].includes(bulkResults[accountId]?.state)).length}/{bulkPending.ids.length})
 </button>}
 {bulkPreview&&!bulkPending&&Object.keys(bulkResults).length>0&&<button type="button" className="text-[#8d1f2e] underline" onClick={()=>setBulkOpen(true)}>View last collection results</button>}
 </div>}
 {tab==='Own Posts'&&<WatchlistBulkCollectDialog open={bulkOpen} onOpenChange={setBulkOpen}
  loading={bulkLoading} preview={bulkPreview} error={bulkError}
  starting={bulkStarting} onStart={startBulkCollection}
  results={bulkResults} pending={!!bulkPending}/>}
{tab==='Own Posts'&&accountNotice&&!accountProgressOpen&&(accountNotice.message||accountNotice.receipt)&&<p role="status" className="v18-watch-feed-note">{accountNotice.receipt&&('Collection '+accountNotice.receipt.status.toLowerCase()+'. '+(accountNotice.receipt.new_posts??0)+' posts saved. ')}{accountNotice.message}</p>}
{tab==='Own Posts'&&accounts.length===1&&collectionBlock(accounts[0])&&<p className="v18-watch-feed-note">{collectionBlock(accounts[0])} <button type="button" className="underline font-semibold text-[#8d1f2e]" onClick={()=>openTab('Channels')}>View source recovery details</button></p>}
<div className="v18-watch-feed-toolbar" aria-label="Saved posts filters">
<label className="v18-watch-feed-search"><span className="sr-only">Search captured posts</span><input aria-label="Search captured posts" placeholder="Search captured posts…" value={feedSearch} onChange={e=>setFeedSearch(e.target.value)}/></label>
<label><span className="sr-only">Publication date</span><select aria-label="Publication date" value={tab==='Related Posts'?lookback:ownLookback} onChange={e=>{if(tab==='Related Posts'){setLookback(e.target.value);setPage(1)}else setOwnLookback(e.target.value)}}><option value="">All saved dates</option>{[7,30,90,365].map(n=><option key={n} value={n}>{language==='id'?`Dalam ${n} hari terakhir`:'Last '+n+' days'}</option>)}</select></label>
<label><span className="sr-only">Filter posts by platform</span><select aria-label="Filter posts by platform" value={feedPlatform} onChange={e=>setFeedPlatform(e.target.value)}><option value="ALL">All platforms</option>{feedPlatforms.map(p=><option key={p} value={p}>{p}</option>)}</select></label>
{tab==='Related Posts'&&<div className="v18-watch-filter-anchor"><button type="button" className="v18-watch-filter-trigger" aria-expanded={feedFiltersOpen} onClick={()=>setFeedFiltersOpen(v=>!v)}>⚲  Filters</button>{feedFiltersOpen&&<div className="v18-watch-filter-popover" role="dialog" aria-label="Saved posts additional filters"><div className="v18-watch-filter-head"><strong>Filters</strong><button type="button" onClick={()=>setFeedFiltersOpen(false)}>× Close</button></div><p>AI candidate relevance filters use compatible saved assessments.</p>{data?.central_relevance?.available&&<div className="rounded border p-3 text-xs space-y-1" data-i18n-exempt data-testid="watchlist-relevance-filter"><div className="flex flex-wrap items-center gap-2"><strong>{language==='id'?'Relevansi kandidat AI':'AI candidate relevance'}</strong>{[['ALL',language==='id'?'Semua':'All'],['RELEVANT',language==='id'?'Relevan':'Relevant'],['IRRELEVANT',language==='id'?'Tidak relevan':'Irrelevant'],['UNDETERMINED',language==='id'?'Belum pasti':'Undetermined'],['UNASSESSED',language==='id'?'Belum dinilai':'Unassessed']].map(([v,label])=><button key={v} type="button" aria-pressed={centralFilter===v} className={centralFilter===v?'intel-button text-xs':'intel-ghost text-xs'} onClick={()=>{setCentralFilter(v);setPage(1)}}>{label} · {v==='ALL'?Object.values(data.central_relevance.counts||{}).reduce((a,b)=>a+b,0):data.central_relevance.counts?.[v]??0}</button>)}</div><p className="text-slate-500">{language==='id'?'Jumlah untuk kelompok sumber pada tab dan tanggal terpilih. Bukti tetap tersimpan.':'Counts cover representative source groups in this tab and date range. All saved evidence is retained.'}</p></div>}{centralFilter!=='ALL'&&!data?.central_relevance?.available&&<button className="intel-ghost" type="button" onClick={()=>{setCentralFilter('ALL');setPage(1)}}>Clear AI relevance filter</button>}<div className="v18-watch-filter-footer"><button type="button" onClick={()=>{setCentralFilter('ALL');setPage(1)}}>Reset</button><button type="button" onClick={()=>setFeedFiltersOpen(false)}>Apply filters</button></div></div>}</div>}</div>
<div className="v18-watch-feed-results"><span role="status" data-i18n-exempt="true">{language==='id'?`Menampilkan ${displayPosts.length} dari ${posts.length} unggahan tersimpan pada halaman ini`:`Showing ${displayPosts.length} of ${posts.length} saved posts on this page`}</span><div><label><span className="sr-only">Sort posts</span><select aria-label="Sort posts" value={feedSort} onChange={e=>{setFeedSort(e.target.value);setPage(1)}}><option value="ENGAGEMENT">Most engagements</option><option value="LATEST">Latest published</option><option value="OLDEST">Oldest published</option></select></label>{(feedSearch||feedPlatform!=='ALL'||feedSort!=='ENGAGEMENT'||tab==='Own Posts'&&ownLookback)&&<button type="button" onClick={()=>{setFeedSearch('');setFeedPlatform('ALL');setFeedSort('ENGAGEMENT');setOwnLookback('')}}>Clear filters</button>}</div></div>

{manualAssessmentOpen&&!developerTools&&canAssess&&sync?.manual_assessment_mode===true&&<ManualAssessmentDialog key={id+':'+requestedRelation} fixedKind="watchlist" fixedScope={id} fixedRelation={requestedRelation} onClose={()=>{setManualAssessmentOpen(false);setTick(x=>x+1)}} onSubmitted={()=>setTick(x=>x+1)}/>}{!developerTools&&canAssess&&posts.length>0&&<p className="text-xs text-slate-600" data-i18n-exempt data-testid="candidate-page-assessment-status">{assessmentBusy?(language==='id'?'Memeriksa asesmen tersimpan…':'Checking saved assessments…'):currentAssessment?.data?.available?(language==='id'?`${compatibleIds.length} dari ${posts.length} unggahan yang ditampilkan memiliki asesmen AI terkini`:`${compatibleIds.length} of ${posts.length} displayed posts have current AI assessments`):currentAssessment?.error?(language==='id'?'Status asesmen tidak tersedia':'Assessment status unavailable'):(language==='id'?'Menunggu status asesmen AI':'AI assessment status pending')}{currentAssessment?.data?.available&&unresolvedCount>0?(language==='id'?' · Unggahan tersisa menunggu asesmen atau tinjauan.':' · Remaining posts await assessment or review.'):''}</p>}{developerTools&&canAssess&&posts.length>0&&<div className="rounded border p-2 space-y-1"><button type="button" className="intel-ghost" disabled={assessmentBusy||currentLoading} onClick={checkAssessmentPage}>{assessmentBusy?'Checking saved assessments…':'Check assessment readiness for this page'}</button><p className="text-xs text-slate-500">Read-only check; no AI requests, changes or publication.</p>{currentAssessment?.error&&<p role="alert" className="text-xs text-red-700">{currentAssessment.error}</p>}{currentAssessment?.data?.available===false&&<p role="status" className="text-xs">Central assessment storage is not activated.</p>}{currentAssessment?.data?.available&&<p role="status" className="text-xs">{Object.entries(currentAssessment.data.counts||{}).map(([k,n])=>`${assessmentLabels[k]||k}: ${n}`).join(' · ')}</p>}{currentAssessment?.data?.available&&<div className="rounded border p-2 text-xs space-y-1" data-testid="candidate-assessment-coverage"><p data-i18n-exempt className="font-medium">{compatibleIds.length} of {posts.length} visible captures have compatible saved assessments.</p><p data-i18n-exempt>{unresolvedCount} visible captures not ready. Readiness is for this page, not all candidate evidence.</p>{unresolvedCount>0&&<p>Unassessed, changed or held captures are excluded from correlation; inspect their readiness below.</p>}{compatibleIds.length>0&&<button type="button" className="intel-ghost" disabled={correlationBusy||assessmentBusy||currentLoading||pilotBusy} onClick={checkCorrelation}>{correlationBusy?'Checking correlations…':unresolvedCount?'Preview correlations for assessed captures only':'Preview incident and activity correlations'}</button>}</div>}{currentCorrelation?.error&&<p role="alert" className="text-xs text-red-700">{currentCorrelation.error}</p>}{currentCorrelation?.data?.available===false&&<p role="status" className="text-xs">Current assessments unavailable; refresh readiness.</p>}{currentCorrelation?.data?.available&&<div className="rounded border p-2 text-xs space-y-2"><p><strong>{currentCorrelation.data.source_count} assessed captures · {currentCorrelation.data.links.length} pairwise proposals</strong></p><p data-testid="candidate-correlation-coverage" data-i18n-exempt>Included {currentCorrelation.ids.length} of {currentCorrelation.selectedCount} visible captures; {currentCorrelation.selectedCount-currentCorrelation.ids.length} excluded. Not complete candidate coverage.</p><p>Advisory only. No automatic merge, confirmed incident, or new AI request.</p>{currentCorrelation.data.links.map((x,i)=><p key={i}>{x.status.replaceAll('_',' ')} · captures {x.source_ids.join(', ')}</p>)}{currentCorrelation.data.activity_observations.map((x,i)=><p key={i}>{x.activity_type.replaceAll('_',' ')} · {x.observations.length} source observation(s), same event unconfirmed</p>)}{currentCorrelation.data.activity_timeline&&<section aria-label="Reported candidate activity timeline" className="mt-3 border-t pt-3 space-y-2"><h4 className="font-semibold text-sm">Reported candidate activity timeline</h4><p>Ordered by source publication date, not confirmed event date. Selected assessed captures only; not a complete activity record.</p>{currentCorrelation.data.activity_timeline.entries.length===0&&<p>No supported reported activity observations for this candidate in the selected captures.</p>}{currentCorrelation.data.activity_timeline.entries.map((entry,i)=><article key={entry.source_id+':'+i} className="rounded border bg-slate-50 p-2 space-y-1"><p className="font-semibold">{entry.activity_type?.replaceAll('_',' ')||'Reported activity'}</p><p data-i18n-exempt>{entry.status==='SINGLE_ASSESSOR_UNVERIFIED'?'Registered account report · single assessor · personal participation unverified':'AI agreement · independently unverified'}</p>{entry.activity_summary&&<p>{entry.activity_summary}</p>}<p>Source published: <span data-i18n-exempt>{entry.publication_date||'Unknown'}</span> · Capture #{entry.source_id}</p><p className="whitespace-pre-wrap break-words" data-i18n-exempt>{entry.source_quote}</p><p>Reported location context: <span data-i18n-exempt>{entry.reported_location_context?[entry.reported_location_context.regency_city,entry.reported_location_context.province].filter(Boolean).join(', '):'Unresolved'}</span></p><p>Activity date and location not independently verified.</p>{safeUrl(posts.find(x=>String(x.id)===entry.source_id)?.url)&&<a href={safeUrl(posts.find(x=>String(x.id)===entry.source_id)?.url)} target="_blank" rel="noreferrer" className="underline">Original source</a>}</article>)}<p>{currentCorrelation.data.activity_timeline.undated_observations} observations without source publication date · {currentCorrelation.data.activity_timeline.unresolved_candidate_observations} unresolved candidate observations</p></section>}</div>}</div>}{tab==='Related Posts'&&data&&!currentLoading&&<p data-testid="related-result-count" data-i18n-exempt className="text-sm font-medium text-slate-600">{data.total} {language==='id'?'dari':'of'} {data.related_posts} {language==='id'?'postingan terkait':'related posts'}</p>}{currentLoading?<p role="status">Loading saved posts…</p>:data&&posts.length===0?<div className="intel-card p-4 space-y-2"><p className="text-sm text-slate-600">{centralFilter!=='ALL'?'No saved posts match this AI relevance filter. Choose All to restore the feed.':tab==='Own Posts'?'No saved account posts yet. Register a profile or collect its latest posts.':'No saved mentions match the current profile and date filter. Check all dates, registered names or Project coverage.'}</p>{tab==='Own Posts'&&<button type="button" className="intel-ghost" onClick={()=>openTab('Channels')}>Open Social Media Profiles</button>}</div>:null}<div className="v18-watchlist-post-grid">{displayPosts.map(p=><article key={p.id} className="v18-watchlist-post-card" aria-label={'Saved post '+p.id}>
 {safeUrl(p.thumbnail_url||p.image_url)&&<div className="v18-watchlist-post-media"><img src={safeUrl(p.thumbnail_url||p.image_url)} alt="Saved source preview" loading="lazy" referrerPolicy="no-referrer"/></div>}
 <div className="v18-watchlist-post-main">
  <div className="v18-watchlist-post-publisher"><WatchlistPlatformBadge platform={p.platform}/><div><strong data-i18n-exempt="true">{p.author_name||(language==='id'?'Penerbit tidak diketahui':'Unknown publisher')}</strong><span>{displayPlatform(p.platform)} · {p.published_at||'Date unavailable'}</span></div></div>
  <p data-source-evidence="true" className="v18-watchlist-post-snippet">{p.text||(language==='id'?'Teks sumber tidak tersedia':'No source text available')}</p>
  <p className="v18-watchlist-post-evidence">{language==='id'?(p.relation==='OWN_POST'?'Catatan akun publik terdaftar · kepenulisan pribadi belum diverifikasi':'Penyebutan pihak ketiga · belum diverifikasi'):(p.relation==='OWN_POST'?'Registered public account record · personal authorship unverified':'Third-party mention · unverified')}</p>
  <div className="v18-watchlist-post-footer"><span className="v18-watchlist-post-state">{p.central_relevance?.state==='COMPATIBLE_SAVED_ASSESSMENT'?'AI candidate relevance: '+(p.central_relevance.label==='RELEVANT'?'Relevant':p.central_relevance.label==='IRRELEVANT'?'Irrelevant':'Undetermined'):'Assessment not current'}</span><button type="button" aria-haspopup="dialog" onClick={()=>setSelectedPostId(String(p.id))}>› <span>View details</span></button></div>
 </div>
 {selectedPostId===String(p.id)&&<PostDetailsDrawer open={true} onClose={()=>setSelectedPostId(null)}>
  <div className="v18-post-drawer-source"><WatchlistPlatformBadge platform={p.platform}/><div><strong data-i18n-exempt="true">{p.author_name||(language==='id'?'Penerbit tidak diketahui':'Unknown publisher')}</strong><p>{displayPlatform(p.platform)} · {p.published_at||'Date unavailable'}</p></div></div>
  <p data-source-evidence="true" className="v18-post-drawer-full-text">{p.text||(language==='id'?'Teks sumber tidak tersedia':'No source text available')}</p>
  {safeUrl(p.thumbnail_url||p.image_url)&&<figure className="v18-post-drawer-media"><img alt="Saved source preview" src={safeUrl(p.thumbnail_url||p.image_url)} loading="lazy" referrerPolicy="no-referrer"/><figcaption>Saved media preview · verify against the original source</figcaption></figure>}<PostEvidenceDetails post={p} kind="watchlist"/>
  <section className="v18-post-drawer-assessment"><h3>AI assessment</h3><p className="v18-watchlist-drawer-advisory">Saved findings are advisory; identity, account authorship, and alleged violations require verification.</p><p className="text-xs font-semibold text-[#5d6872]">{p.relation==='OWN_POST'?(p.account_evidence_link_verified?'Stored registered account evidence · personal authorship unverified':'Registered handle match · link not verified'):'Third-party mention · unverified'}</p>{developerTools&&p.relation==='THIRD_PARTY_MENTION'&&<div className="rounded border p-2 space-y-1 text-xs text-slate-600"><p className="font-medium">Candidate identity: contextual assessment pending</p>{(p.alias_matches||[]).map((m,j)=><p key={j}>{m.match_method==='NORMALIZED_ALIAS'?'Normalized nickname':'Registered phrase'}: <span data-i18n-exempt>{m.observed_reference}</span> · Registered as <span data-i18n-exempt>{m.registered_alias}</span></p>)}{(p.saved_candidate_leads||[]).length>0&&<p>Saved AI candidate signal (unverified): {(p.saved_candidate_leads||[]).map(x=>x.observed_reference).join(', ')}</p>}{p.match_method==='REFERENCE_OUTSIDE_DISPLAY_EXCERPT'&&<p>Reference occurs outside the displayed excerpt; consult the original source.</p>}<p>Discovery match only; not confirmed involvement.</p></div>}<WatchlistRelevanceReason key={p.id+':'+tick} candidateId={id} post={p} language={language}/>{p.source_group&&(p.source_group.record_count>1||p.source_group.status==='REVIEW_VARIANTS')&&<details className="rounded border p-2 text-xs text-slate-600"><summary className="cursor-pointer font-medium">{p.source_group.record_count} saved capture(s){p.source_group.status==='REVIEW_VARIANTS'?' · Source differences require review':''}</summary>{(p.source_group.reasons||[]).map(reason=><p key={reason}>{({CONTENT_VARIANT:'Captured text differs',AUTHOR_CONFLICT:'Publisher handle differs',PUBLICATION_DATE_VARIANT:'Publication date differs',PROVIDER_ID_CONFLICT:'Provider source ID differs',RELATION_CONFLICT:'Saved records disagree on account ownership versus mention'})[reason]||reason}</p>)}<p>Original source records remain separate. Assessments shown below apply only to the displayed capture.</p>{(p.source_group.other_captures||[]).map(v=><div key={v.id} className="mt-2 border-t pt-2"><p>Capture #{v.id} · {v.published_at||'Date unavailable'}</p><p className="whitespace-pre-wrap break-words">{v.text||'No text available'}</p></div>)}{p.source_group.additional_captures_omitted>0&&<p>{p.source_group.additional_captures_omitted} additional captures not shown.</p>}</details>}{safeUrl(p.url)&&<a href={safeUrl(p.url)} target="_blank" rel="noreferrer" className="text-sm underline">Original source</a>}{developerTools&&currentAssessment?.data?.items?.filter(a=>String(a.result_id)===String(p.id)).map(a=><div key={a.result_id} className="rounded border p-2 text-xs" data-testid="watchlist-assessment-readiness"><strong>{assessmentLabels[a.state]||a.state}</strong>{a.capture_text_truncated&&<p>Assessment excerpt is limited to 5,000 characters. Full capture changes invalidate reuse.</p>}<p>Advisory only; no automatic assessment or publication authorized.</p><p>Profile: {a.assessment_profile?.replaceAll('_',' ')}</p></div>)}{developerTools&&canAssess&&<div className="rounded border p-2 text-xs space-y-2"><button type="button" className="intel-ghost" disabled={pilotBusy} onClick={()=>previewPilot(p)} >{developerTools?'Preview controlled AI assessment':'View saved AI assessment'}</button>{pilot?.key===feedKey&&pilot.source===String(p.id)&&<div className="space-y-1">{pilot.error&&<p role="alert">{pilot.error}</p>}{pilot.result&&<><p role="status">{pilot.result.state.replaceAll('_',' ')} · {pilot.result.assessment_profile?.replaceAll('_',' ')}</p>{developerTools&&pilot.result.format_diagnostics&&<p>Output format review: {Object.entries(pilot.result.format_diagnostics).map(([k,v])=>k+': '+v.join(', ')).join(' · ')}</p>}{pilot.result.state==='QUEUED'&&<p>Submitted. Use Preview controlled AI assessment again to check the saved result. Do not submit again while outcome is unresolved.</p>}{developerTools&&pilot.result.approval_request&&!pilot.result.dispatch_authorized&&<><p>Exact administrator approval required. Copy this request for approval (no credentials).</p><textarea readOnly rows={5} className="intel-input w-full" value={JSON.stringify(pilot.result.approval_request)}/><button type="button" className="intel-ghost" onClick={()=>navigator.clipboard.writeText(JSON.stringify(pilot.result.approval_request))}>Copy approval request</button></>}{developerTools&&pilot.result.dispatch_authorized&&<button type="button" className="intel-button" disabled={pilotBusy} onClick={()=>startPilot(p,pilot.result)}>Run approved assessment (up to 2 AI requests)</button>}{pilot.result.saved?.available&&<div className="border-t pt-2 space-y-1"><strong>Saved advisory assessment</strong><p>Screening: {pilot.result.saved.assessment.screening}</p><p>Verification: {pilot.result.saved.assessment.verification_status}</p><p>Sentiment: {pilot.result.saved.assessment.sentiment?.label||'UNDETERMINED'}</p><p>Categories: {(pilot.result.saved.assessment.categories||[]).join(', ')}</p><p>Relevance: {pilot.result.saved.assessment.relevance?.label}</p><p>Review: {(pilot.result.saved.assessment.review_reasons||[]).join(', ')||'No flagged reason'}</p>{pilot.result.saved.assessment.issue_classification&&<div className="space-y-1 border-t pt-2"><strong>Monitoring issue classification (advisory)</strong>{(pilot.result.saved.assessment.issue_classification.issues||[]).map(x=><p key={x.code}>{x.code} — {x.label} · {x.priority.replaceAll('_',' ')} · {x.status.replaceAll('_',' ')}</p>)}{!pilot.result.saved.assessment.issue_classification.issues?.length&&<p>No supported issue proposal.</p>}<p>Legal category: {pilot.result.saved.assessment.issue_classification.legal_category_proposal?.label||pilot.result.saved.assessment.issue_classification.legal_category_status.replaceAll('_',' ')}</p></div>}{(pilot.result.saved.assessment.incident_context?.locations||[]).map((loc,i)=><div key={i}><p>Reported location ({loc.role}): {loc.mention} — {loc.quote}</p>{loc.options?.length===1?<p>Province: {loc.options[0].province||'Unidentified'} · Kabupaten/Kota: {loc.options[0].regency_city||'Unidentified'} · {loc.status.replaceAll('_',' ')}</p>:<p>{loc.options?.length>1?'Ambiguous administrative location: '+loc.options.map(o=>[o.province,o.regency_city].filter(Boolean).join(' / ')).join('; '):'Administrative location unresolved; reported context retained.'}</p>}</div>)}{Object.entries(pilot.result.saved.assessment.fields||{}).filter(([,v])=>v).map(([k,v])=><p key={k}>{k.replaceAll('_',' ')}: {v.value} — {v.quote}</p>)}<p>Not a legal finding or publication authorization.</p></div>}</>}</div>}</div>}{(p.saved_assessments||[]).map(a=><p key={a.campaign_id+'-'+a.assessment_version} className="text-xs text-slate-600">Saved project assessment: {a.campaign_name} · {a.sentiment||'Unclassified'} · <Link to={'/inbox?campaign_id='+encodeURIComponent(a.campaign_id)+'&result_id='+encodeURIComponent(p.id)} className="underline">Open original assessment</Link></p>)}</section>
 </PostDetailsDrawer>}
 </article>)}</div><div className="flex justify-between items-center"><button className="intel-ghost" disabled={page<=1||currentLoading} onClick={()=>setPage(x=>x-1)}>Previous</button><span className="text-xs">Page {page} · {data?.total??'—'} matching posts</span><button className="intel-ghost" disabled={currentLoading||!data||page*20>=data.total} onClick={()=>setPage(x=>x+1)}>Next</button></div></section>}
  {['Own Posts','Related Posts'].includes(tab)&&!developerTools&&canAssess&&sync?.manual_assessment_mode===true&&<details className="v18-watchlist-assessment-tools"><summary>Assessment tools</summary><button type="button" className="intel-ghost" aria-expanded={manualAssessmentOpen} onClick={()=>setManualAssessmentOpen(v=>!v)}>{manualAssessmentOpen?'Close AI assessment':'Run AI Assessment'}</button><p>Assessment is separate from collection; provider requests require explicit confirmation.</p></details>}

  {tab==='Channels'&&<section className="space-y-4"><header className="flex flex-wrap items-center justify-between gap-3"><div><span className="text-[11px] font-bold uppercase tracking-[0.14em] text-[#a52a2f]">Public sources</span><h3 className="mt-1 text-xl font-bold text-[#273746]">Social media profiles</h3><p className="mt-1 text-sm text-[#65717d]">Register public account URLs and review collection status for each source.</p></div><div className="flex flex-wrap gap-2">{canManage&&<button type="button" className="intel-button" aria-haspopup="dialog" onClick={()=>{setError('');setShowAddProfile(true)}}>+ Add public profile</button>}<button type="button" className="intel-ghost" onClick={()=>setTick(x=>x+1)}>Refresh collection status</button></div></header>{accountNotice&&!accountNotice.id&&<p role="status" className="text-sm text-slate-700">{accountNotice.message}</p>}{developerTools&&<WatchlistReferenceReadiness key={id+':'+tick} person={person} developerTools={developerTools}/>}{accounts.map(a=><WatchlistSourceCard key={a.id}
 account={a} status={sync?.accounts?.find(x=>String(x.account_id)===String(a.id))}
 notice={accountNotice?.id===String(a.id)?accountNotice:null}
 canManage={canManage} developerTools={developerTools} manualFetchAvailable={sync?.manual_fetch_available}
 busy={busy} pendingAccount={pendingAccount} person={person}
 onCollect={()=>fetchAccount(a)} onRestart={state=>restartAccount(a,state)} onContinue={state=>continueAccount(a,state)}/>)}{canManage&&<Dialog.Root open={showAddProfile} onOpenChange={setShowAddProfile}>
 <Dialog.Portal>
  <Dialog.Overlay className="v18-register-profile-overlay"/>
  <Dialog.Content data-candidate-listening-portal="true" className="v18-register-profile-modal" aria-describedby="v18-register-profile-description">
   <div className="v18-register-profile-heading">
    <div><span className="v18-settings-kicker">Public sources</span><Dialog.Title>Register a public profile</Dialog.Title>
    <Dialog.Description id="v18-register-profile-description">Register a public account URL for this candidate. Registration does not start collection or verify account ownership.</Dialog.Description></div>
    <Dialog.Close asChild><button type="button" className="v18-register-close" aria-label="Close profile registration" disabled={busy}>×</button></Dialog.Close>
   </div>
   <form className="v18-register-profile-form" onSubmit={addChannel}>
    <label>Platform<select className="intel-input" value={platform} onChange={e=>setPlatform(e.target.value)}>{['instagram','tiktok','youtube','facebook','x','threads','reddit'].map(p=><option key={p} value={p}>{p==='x'?'X':p.charAt(0).toUpperCase()+p.slice(1)}</option>)}</select></label>
    <label>Public profile URL<input type="url" required className="intel-input" value={url} onChange={e=>setUrl(e.target.value)} placeholder="https://www.instagram.com/username/" autoComplete="url"/></label>
    <label>Handle <span className="v18-register-optional">{language==='id'?'(opsional)':'(optional)'}</span><input className="intel-input" value={handle} onChange={e=>setHandle(e.target.value)} placeholder="@username" autoComplete="off"/></label>
    <p className="v18-register-profile-note">Use the public profile URL, not a link to an individual post. Saved evidence and collection settings will not change when you register the account.</p>
    {error&&<p className="v18-register-profile-error" role="alert">{error}</p>}
    <div className="v18-register-profile-actions"><Dialog.Close asChild><button type="button" className="intel-ghost" disabled={busy}>Cancel</button></Dialog.Close><button type="submit" className="intel-button" disabled={busy}>{busy?'Registering…':'Register profile'}</button></div>
   </form>
  </Dialog.Content>
 </Dialog.Portal>
</Dialog.Root>}</section>}
   {tab==='Monitoring Settings'&&<section className="v18-monitor-settings" aria-label="Monitoring settings">
     <div className="v18-monitor-heading"><div><span className="v18-settings-kicker">Profile settings</span><h3>Monitoring settings</h3><p>Manage this candidate and future collection without affecting saved posts.</p></div></div>
     <div className="v18-monitor-meta">
      <div><span>Candidate name</span><strong>{person.name}</strong></div>
      <div><span>Account collection</span><strong>{sync?.candidate_recurring_enabled?'Scheduled checks enabled':'Manual collection'}</strong></div>
      <div><span>Monitoring status</span><strong>{status}</strong></div>
     </div>
     <div className="v18-monitor-main">
      <form onSubmit={saveSettings} className="v18-monitor-form">
       <h4>Profile &amp; aliases</h4>
       <p className="v18-monitor-hint">Alternative names help detect mentions but do not confirm the candidate's involvement.</p>
       <AliasEditor value={aliasText} onChange={setAliasText} canonical={person.name} disabled={!canManage||busy}/>
       <div className="v18-monitor-fields">
        
        <label className="text-xs font-semibold">Status<select className="intel-input mt-1 w-full" disabled={!canManage} value={status} onChange={e=>setStatus(e.target.value)}>{['Active','Under Review','Inactive'].map(x=><option key={x} value={x}>{language==='id'?({Active:'Aktif','Under Review':'Dalam peninjauan',Inactive:'Tidak aktif'}[x]||x):x}</option>)}</select></label>
       </div>
       {canManage&&<div className="v18-monitor-submit"><button className="intel-button" disabled={busy}>Save settings</button><span>Updates do not trigger collection.</span></div>}
      </form>
      <aside className="v18-monitor-side">
       <h4>Monitoring preferences</h4><p className="v18-monitor-hint">Related posts reuse existing captured evidence; recurring account collection needs administrator approval.</p>
       <WatchlistReviewPanel person={person} canManage={canManage} developerTools={developerTools} refresh={async()=>{await refresh();setTick(x=>x+1)}}/>
       {!sync?.candidate_recurring_enabled&&<p className="v18-monitor-footnote">Manual collection remains the default. No automatic requests start here.</p>}
      </aside>
     </div>
    </section>}
 </section>
}
