import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {registry} from '@/components/intel/useIntel';

const message=e=>e?.response?.data?.detail||e?.response?.data?.error||e.message||'Request failed';
export default function CandidateProjectPanel({person,canManage,refreshKey}){
 const id=String(person.id),[view,setView]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const [choice,setChoice]=useState('');
 useEffect(()=>{let active=true;setView(null);setError('');setChoice('');
  registry('candidateProjectStatus',{},id).then(r=>{if(active)setView(r)}).catch(e=>{if(active)setError(message(e))});
  return()=>{active=false}
 },[id,refreshKey,person.name,person.status,JSON.stringify(person.candidate_aliases||[])]);
 async function run(action,data){
  setBusy(true);setError('');
  try{const next=await registry(action,data,id);setView(next);setChoice('')}catch(e){setError(message(e))}finally{setBusy(false)}
 }
 const project=view?.project;
 const state=view?.state;
 return <section className="intel-card p-4 space-y-3" aria-label="Candidate Monitoring Project">
  <div><h3 className="font-semibold">Candidate Monitoring Project</h3><p className="text-xs text-slate-600">Collect public conversations through Social Listening using approved candidate names. Opening Watchlist and saving keywords never starts a paid search.</p></div>
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
  {!view&&!error&&<p role="status" className="text-xs">Loading project association…</p>}
  {view?.available===false&&<p className="text-xs text-slate-500">Candidate Project linking is awaiting coordinated activation. You can still use saved evidence and ordinary Social Listening Projects.</p>}
  {view?.available&&<>
   <p className="text-xs">Status: <strong>{({NOT_LINKED:'Not linked',READY:'Ready for manual collection',PAUSED:'Paused',KEYWORDS_STALE:'Keywords need synchronization',CANDIDATE_INACTIVE:'Candidate inactive'})[state]||state?.replaceAll('_',' ').toLowerCase()}</strong></p>
   <div><p className="text-xs font-medium">Approved collection keywords (OR)</p><div className="flex flex-wrap gap-1 mt-1">{(view.approved_keywords||[]).map(x=><span key={x} data-i18n-exempt className="rounded border px-2 py-1 text-xs">{x}</span>)}</div></div>
   {project?<div className="space-y-2"><p className="text-sm font-medium" data-i18n-exempt>{project.name}</p><Link className="intel-ghost inline-block" to={'/social-listening/campaigns/'+encodeURIComponent(project.id)}>Open Candidate Project</Link>{state==='KEYWORDS_STALE'&&canManage&&view.can_manage&&<button className="intel-button ml-2" disabled={busy} onClick={()=>run('syncCandidateProject',{expected_revision:project.revision})}>Synchronize keywords</button>}<p className="text-xs text-slate-500">Collection requires the normal Project preview and confirmation. Pausing the Project does not pause direct account tracking.</p></div>:
   state==='NOT_LINKED'&&canManage&&view.can_manage&&((view.equivalent_projects||[]).length?<div className="space-y-2"><label className="block text-sm">Existing equivalent Project<select className="intel-input mt-1 w-full" value={choice} onChange={e=>setChoice(e.target.value)}><option value="">Choose existing Project</option>{view.equivalent_projects.map(x=><option key={x.id} value={x.id} disabled={!x.can_link}>{x.name}{x.can_link?'':' (owner approval needed)'}</option>)}</select></label><button className="intel-button" disabled={busy||!choice} onClick={()=>{if(window.confirm('Link this existing Project and use candidate-owned keywords and monitoring context? Saved evidence will be preserved. No collection will run.'))run('linkCandidateProject',{campaign_id:choice,confirmed:true})}}>Link existing Project</button></div>:<button className="intel-button" disabled={busy} onClick={()=>{if(window.confirm('Create a Candidate Monitoring Project draft with the approved names? No collection will run.'))run('createCandidateProject',{confirmed:true})}}>Create Candidate Project draft</button>)}
  </>}
 </section>
}
