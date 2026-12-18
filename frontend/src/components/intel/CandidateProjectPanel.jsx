import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import * as Dialog from '@radix-ui/react-dialog';
import {Radio,Settings2} from 'lucide-react';
import {registry} from '@/components/intel/useIntel';
import {base44} from '@/api/base44Client';
import CampaignPanel from '@/components/intel/CampaignPanel';
import {useLanguage} from '@/lib/LanguageContext';

const message=e=>e?.response?.data?.detail||e?.response?.data?.error||e.message||'Request failed';
const canonicalPlatforms=values=>[...new Set((Array.isArray(values)?values:[]).map(x=>x==='twitter'?'twitter-ai-search':x))];
const samePlatforms=(a,b)=>JSON.stringify(canonicalPlatforms(a).sort())===JSON.stringify(canonicalPlatforms(b).sort());
const defaultPlatforms=['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news'];
const platformNames={'twitter-ai-search':'X',twitter:'X',online_news:'Online news',instagram:'Instagram',facebook:'Facebook',youtube:'YouTube',tiktok:'TikTok',threads:'Threads',reddit:'Reddit'};
function CoverageForm({project,supported,onSave,onCancel,busy}){
 const [platforms,setPlatforms]=useState(canonicalPlatforms(project.platforms)),[from,setFrom]=useState(project.date_from||''),[to,setTo]=useState(project.date_to||''),[language,setLanguage]=useState(project.language||'');
 const invalid=!platforms.length||(from&&to&&from>to);
 return <form className="space-y-3 rounded-lg border bg-slate-50 p-3" onSubmit={e=>{e.preventDefault();if(!invalid&&!busy)onSave({platforms,language,date_from:from,date_to:to});}} aria-label="Candidate Listening coverage">
  <p className="text-sm font-semibold">Collection coverage</p><fieldset><legend className="text-sm">Platforms</legend><div className="mt-2 flex flex-wrap gap-2">{canonicalPlatforms(supported).map(x=><label key={x} className="flex items-center gap-2 rounded border bg-white px-3 py-2 text-sm"><input type="checkbox" checked={platforms.includes(x)} disabled={busy} onChange={e=>setPlatforms(v=>e.target.checked?[...v,x]:v.filter(y=>y!==x))}/>{platformNames[x]||x}</label>)}</div></fieldset>
  <div className="grid gap-2 sm:grid-cols-2"><label className="text-sm">From (optional)<input className="intel-input mt-1 w-full" type="date" value={from} disabled={busy} onChange={e=>setFrom(e.target.value)}/></label><label className="text-sm">To (optional)<input className="intel-input mt-1 w-full" type="date" value={to} disabled={busy} onChange={e=>setTo(e.target.value)}/></label></div>
  <label className="block text-sm">Language<select className="intel-input mt-1 w-full" value={language} disabled={busy} onChange={e=>setLanguage(e.target.value)}><option value="">All languages</option><option value="id">Indonesian</option><option value="en">English</option><option value="ms">Malay</option></select></label>
  {invalid&&<p className="text-xs text-red-700">Choose at least one platform and a valid date range.</p>}<p className="text-xs text-slate-600">Changes apply to future collection only. Saved posts and candidate-owned keywords remain unchanged. No collection starts when saving.</p>
  <div className="flex gap-2"><button className="intel-button" disabled={busy||invalid} type="submit">Save coverage</button><button className="intel-ghost" type="button" disabled={busy} onClick={onCancel}>Cancel</button></div>
 </form>
}
const stateLabels={NOT_LINKED:'Not set up',READY:'Ready to collect',PAUSED:'Paused',KEYWORDS_STALE:'Keywords need synchronization',CANDIDATE_INACTIVE:'Candidate inactive',ASSOCIATION_REVIEW_REQUIRED:'Association needs review'};
const stateLabelsId={NOT_LINKED:'Belum disiapkan',READY:'Siap mengumpulkan',PAUSED:'Dijeda',KEYWORDS_STALE:'Kata kunci perlu disinkronkan',CANDIDATE_INACTIVE:'Kandidat tidak aktif',ASSOCIATION_REVIEW_REQUIRED:'Asosiasi perlu ditinjau',PLATFORM_REVIEW_REQUIRED:'Platform perlu ditinjau',STATE_REVIEW_REQUIRED:'Status perlu ditinjau',SCOPE_REVIEW_REQUIRED:'Wilayah perlu ditinjau',RETIRED:'Dihentikan'};
export default function CandidateProjectPanel({person,canManage,developerTools=false,refreshKey,onCollected,onOpenSettings}){
 const {language}=useLanguage();
 const id=String(person.id),[view,setView]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const [configOpen,setConfigOpen]=useState(false);
 const [choice,setChoice]=useState(''),[editingCoverage,setEditingCoverage]=useState(false),[preview,setPreview]=useState(null),[previewPlatforms,setPreviewPlatforms]=useState([]),[confirmedPlatforms,setConfirmedPlatforms]=useState(null);
 useEffect(()=>{let active=true;setView(null);setError('');setChoice('');setEditingCoverage(false);setConfigOpen(false);setPreview(null);setPreviewPlatforms([]);setConfirmedPlatforms(null);
  registry('candidateProjectStatus',{},id).then(r=>{if(active)setView(r)}).catch(e=>{if(active)setError(message(e))});
  return()=>{active=false}
 },[id,refreshKey,person.name,person.status,JSON.stringify(person.candidate_aliases||[])]);
 async function run(action,data){
  setBusy(true);setError('');
  try{const next=await registry(action,data,id);setView(next);setChoice('');if(action==='createCandidateProject'||action==='linkCandidateProject'){setPreview(null);setPreviewPlatforms([]);setConfirmedPlatforms(null)}}catch(e){setError(message(e))}finally{setBusy(false)}
 }
 async function previewSetup(platforms=[]){
  const requested=canonicalPlatforms(developerTools?platforms:defaultPlatforms);
  if(!developerTools)setPreviewPlatforms(requested);
  setBusy(true);setError('');setConfirmedPlatforms(null);
  try{
   const next=await registry('candidateProjectSetupPreview',{platforms:requested},id);
   setPreview(next);
   if(!Array.isArray(next.platforms)||!samePlatforms(requested,next.platforms))throw new Error('Server preview did not confirm your selected platforms. No collection was started.');
   setConfirmedPlatforms(canonicalPlatforms(next.platforms));
  }catch(e){setError(message(e))}finally{setBusy(false)}
 }
 async function lifecycle(action,data){
  setBusy(true);setError('');
  try{await base44.functions.invoke('socialListening',{action,id:project.id,data});
      setView(await registry('candidateProjectStatus',{},id));setChoice('');setEditingCoverage(false)}
  catch(e){setError(message(e))}finally{setBusy(false)}
 }
 const project=view?.project,state=view?.state;
 const keywords=view?.approved_keywords||[person.name,...(person.candidate_aliases||[])];
 const manage=canManage&&view?.can_manage;
 const setupNew=view?.available&&state==='NOT_LINKED'&&manage&&!(view.equivalent_projects||[]).length;
 const selectionConfirmed=Boolean(confirmedPlatforms&&previewPlatforms.length&&samePlatforms(previewPlatforms,confirmedPlatforms));
 const previewConfirmed=Boolean(preview?.plan_fingerprint&&selectionConfirmed);
 function togglePreviewPlatform(platform){
  setConfirmedPlatforms(null);
  setPreviewPlatforms(previous=>previous.includes(platform)?previous.filter(x=>x!==platform):canonicalPlatforms([...previous,platform]));
 }
 return <section className="rounded-xl border-2 border-[#e1b9ba] bg-white p-4 sm:p-5 space-y-4" aria-label="Candidate Listening">
  <div className="flex items-start gap-3"><span className="rounded-lg bg-[#faebea] p-3 text-[#a52a2f]"><Radio size={23} aria-hidden="true"/></span><div className="flex-1"><h3 className="text-lg font-bold text-[#152c47]">Candidate Listening</h3><p className="text-sm text-slate-600">Find new public posts about this candidate.</p></div></div>
  {view?.available&&project&&<div className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3" data-testid="candidate-listening-configuration">
   <div className="flex flex-wrap items-center justify-between gap-2"><div className="space-y-1">
    <p className="text-sm font-semibold text-[#19324a]">Listening setup</p>
    <p className="text-xs text-slate-700">Searching <strong>{keywords[0]||person.name}</strong>{keywords.length>1?' + '+(keywords.length-1)+' approved alternatives':''}</p>
    <p className="text-xs text-slate-600">{project.platforms?.length||0} platforms · {project.date_from||'Latest available'}{project.date_to?' to '+project.date_to:''}</p>
   </div>
   {manage&&<Dialog.Root open={configOpen} onOpenChange={next=>{setConfigOpen(next);if(!next)setEditingCoverage(false)}}>
    <Dialog.Trigger asChild><button type="button" className="intel-ghost" aria-expanded={configOpen} data-testid="configure-candidate-listening"><Settings2 size={15} aria-hidden="true"/> Configure Listening</button></Dialog.Trigger>
    <Dialog.Portal>
     <Dialog.Overlay className="fixed inset-0 z-[100] bg-slate-900/55"/>
     <Dialog.Content data-candidate-listening-portal="true" className="fixed right-0 top-0 z-[101] flex h-screen w-full max-w-md flex-col overflow-hidden border-l border-slate-200 bg-white shadow-2xl" data-testid="candidate-listening-advanced">
      <header className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
       <div><Dialog.Title className="text-lg font-bold text-[#19324a]">Configure Listening</Dialog.Title>
        <Dialog.Description className="mt-1 text-xs text-slate-600">Choose how future public mentions of this candidate are collected. You can review the settings before saving.</Dialog.Description></div>
       <Dialog.Close className="rounded-lg border px-3 py-1.5 text-sm" aria-label="Close listening configuration">Close</Dialog.Close>
      </header>
      <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4">
       <div className="space-y-2"><p className="text-sm font-semibold">Approved names and nicknames</p>
        <div className="flex flex-wrap gap-1">{keywords.filter(Boolean).map(x=><span key={x} className="rounded border border-slate-200 bg-slate-50 px-2 py-1 text-xs" data-i18n-exempt>{x}</span>)}</div>
        <p className="text-xs text-slate-600">Terms come from the candidate registry. A keyword match alone does not verify the referenced person.</p>
        {onOpenSettings&&<button type="button" className="intel-ghost" onClick={onOpenSettings}>Manage approved aliases in Monitoring Settings</button>}
       </div>
       <div className="space-y-2 border-t border-slate-200 pt-4">
        <p className="text-sm font-semibold">Collection coverage</p>
        <p className="text-xs text-slate-600">{(project.platforms||[]).map(x=>platformNames[x]||x).join(', ')||'No platforms selected'} · {project.date_from||'Any start'} to {project.date_to||'Latest'}.</p>
        {Array.isArray(project.platforms)&&['READY','PAUSED','KEYWORDS_STALE','PLATFORM_REVIEW_REQUIRED'].includes(state)&&!editingCoverage&&<button type="button" className="intel-ghost" onClick={()=>setEditingCoverage(true)}>Edit platforms, dates and language</button>}
        {editingCoverage&&<CoverageForm project={project} supported={view.supported_platforms||project.platforms} busy={busy} onCancel={()=>setEditingCoverage(false)} onSave={data=>lifecycle('updateCampaign',data)}/>}
       </div>
      </div>
     </Dialog.Content>
    </Dialog.Portal>
   </Dialog.Root>}
   </div>
  </div>}
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  {!view&&!error&&<p role="status" className="text-xs">Loading monitoring status…</p>}
  {view?.available===false&&<div role="status" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900"><strong>New collection not yet enabled</strong><p className="mt-1">Candidate Listening is awaiting administrator activation. You can still browse saved related posts below.</p>{developerTools&&<button type="button" className="intel-ghost mt-2" disabled={busy} onClick={()=>previewSetup(previewPlatforms)}>Preview candidate listening setup (no collection)</button>}</div>}
  {(view?.available===false||setupNew)&&preview&&<div className="space-y-2 rounded-lg border p-3 text-sm"><strong>{setupNew?'Review collection plan':'Read-only collection plan'}</strong><p>Existing Prism Discover engine · OR across approved names · no collection or project created.</p><p>Scope: {[preview.scope?.province,preview.scope?.regency_city].filter(Boolean).join(' / ')||'Nationwide'}</p>{developerTools&&<fieldset><legend>Preview platforms</legend><div className="flex flex-wrap gap-2">{canonicalPlatforms(preview.supported_platforms).map(x=><button key={x} type="button" role="checkbox" aria-checked={previewPlatforms.includes(x)} disabled={busy} data-i18n-exempt className={'flex items-center gap-2 rounded border px-2 py-1 '+(previewPlatforms.includes(x)?'border-[#a52a2f] bg-[#faebea]':'bg-white')} onClick={()=>togglePreviewPlatform(x)}><span aria-hidden="true" className="inline-flex h-4 w-4 items-center justify-center rounded border border-slate-500">{previewPlatforms.includes(x)?'✓':''}</span>{platformNames[x]||x}</button>)}</div></fieldset>}<p data-testid="candidate-plan-selection" data-i18n-exempt>{'Selected platforms: '+(previewPlatforms.map(x=>platformNames[x]||x).join(', ')||'None')}</p>{developerTools&&<button className="intel-ghost" disabled={busy||!previewPlatforms.length} type="button" onClick={e=>{e.preventDefault();e.stopPropagation();previewSetup([...previewPlatforms])}}>{busy?'Refreshing preview…':'Refresh plan preview'}</button>}<p role="status" data-testid="candidate-plan-confirmation" data-confirmed={selectionConfirmed?'true':'false'} data-i18n-exempt>{busy?'Checking selected platforms…':selectionConfirmed?'Preview confirmed: '+confirmedPlatforms.map(x=>platformNames[x]||x).join(', '):'Selection not yet confirmed by server.'}</p>{preview.equivalent_projects?.length>0&&<div><strong>Existing equivalent Projects</strong>{preview.equivalent_projects.map(x=><p key={x.id}>{x.name}{x.can_link?' (eligible for later linking)':' (owner approval needed)'}</p>)}</div>}<p className="text-xs text-slate-600">{setupNew?'Creating a draft does not authorize or schedule collection.':'Activation requires coordinated writer compatibility. Preview does not authorize or schedule collection.'}</p>{setupNew&&<button type="button" className="intel-button" disabled={busy||!previewConfirmed} onClick={()=>{if(window.confirm('Create the reviewed Candidate Listening draft? No collection will run.'))run('createCandidateProject',{confirmed:true,platforms:canonicalPlatforms(previewPlatforms),plan_fingerprint:preview.plan_fingerprint})}} >{developerTools?'Create reviewed listening plan':'Set up monitoring'}</button>}</div>}
  {view?.available&&<>
   <p className="text-xs text-slate-600">Status: <strong key={state} data-i18n-exempt data-testid="candidate-listening-state" data-state={state}>{(language==='id'?stateLabelsId[state]:stateLabels[state])||state?.replaceAll('_',' ').toLowerCase()}</strong></p>
   {project?<div className="space-y-3">{developerTools&&<p className="text-xs text-slate-600">Linked collection plan: <span data-i18n-exempt>{project.name}</span></p>}
    {developerTools&&Array.isArray(project.platforms)&&<div className="text-xs text-slate-600">Platforms: {project.platforms.map(x=>platformNames[x]||x).join(', ')||'None'} · {project.date_from||'Any start'} to {project.date_to||'Any end'} · {({id:'Indonesian',en:'English',ms:'Malay'})[project.language]||'All languages'}</div>}
    {state==='READY'&&manage&&!editingCoverage&&<CampaignPanel key={JSON.stringify([project.id,project.revision,project.platforms,project.language,project.date_from,project.date_to])} candidateCollection={{project,state}} onCandidateCollected={onCollected}/>}
    {state==='KEYWORDS_STALE'&&manage&&<button className="intel-button" disabled={busy} onClick={()=>run('syncCandidateProject',{expected_revision:project.revision})}>Synchronize keywords</button>}
    <details className="rounded-lg border p-3"><summary className="cursor-pointer text-sm font-medium inline-flex items-center gap-2"><Settings2 size={16}/> Collection management</summary><div className="mt-3 flex flex-wrap gap-2">
      <Link className="intel-ghost" to={'/social-listening/campaigns/'+encodeURIComponent(project.id)+(developerTools?'?dev1_qa=1':'')}>View collection details</Link>
      {manage&&project.status==='DRAFT'&&<button className="intel-ghost" disabled={busy} onClick={()=>{if(window.confirm('Pause future Candidate Listening collection?'))run('pauseCandidateProject',{expected_revision:project.revision,confirmed:true})}}>Pause Candidate Listening</button>}
      {manage&&project.status==='PAUSED'&&<button className="intel-ghost" disabled={busy} onClick={()=>{if(window.confirm('Resume manual collection eligibility? This does not start a search.'))run('resumeCandidateProject',{expected_revision:project.revision,confirmed:true})}}>Resume Candidate Listening</button>}
      {manage&&<button className="intel-ghost text-red-700" disabled={busy} onClick={()=>{const name=window.prompt('Remove this listening plan? Saved evidence is preserved. Enter its exact name to confirm: '+project.name);if(name===project.name)run('retireCandidateProject',{confirm_name:name,expected_revision:project.revision,confirmed:true});}}>Remove listening plan</button>}
    </div><p className="mt-2 text-xs text-slate-600">Pausing Candidate Listening does not pause direct account collection.</p></details></div>:
   state==='NOT_LINKED'&&manage&&((view.equivalent_projects||[]).length?<div className="space-y-2"><label className="block text-sm">Existing equivalent Project<select className="intel-input mt-1 w-full" value={choice} onChange={e=>setChoice(e.target.value)}><option value="">Choose existing Project</option>{view.equivalent_projects.map(x=><option key={x.id} value={x.id} disabled={!x.can_link}>{x.name}{x.can_link?'':' (owner approval needed)'}</option>)}</select></label><button className="intel-button" disabled={busy||!choice} onClick={()=>{if(window.confirm('Use this existing collection plan for Candidate Listening? Saved evidence will be preserved. No collection will run.'))run('linkCandidateProject',{campaign_id:choice,confirmed:true})}}>Link existing Project</button></div>:<button type="button" className="intel-button" disabled={busy} onClick={()=>previewSetup(previewPlatforms)}>Set up Candidate Listening</button>)}
  </>}
 </section>
}
