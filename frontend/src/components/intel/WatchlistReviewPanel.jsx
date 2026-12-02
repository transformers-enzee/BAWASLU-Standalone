import {useEffect,useState} from 'react';
import {registry} from '@/components/intel/useIntel';
const msg=e=>e?.response?.data?.detail||e.message||'Request failed';
export default function WatchlistReviewPanel({person,canManage,refresh}){
 const id=String(person.id),[policy,setPolicy]=useState(null),[review,setReview]=useState(null),[draft,setDraft]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const names=[...new Set([person.name,...(person.candidate_aliases||[])])];
 async function load(){
  const [p,a]=await Promise.all([registry('watchlistPolicyDraft',{},id),canManage?registry('watchlistAliasReview',{},id).catch(()=>({available:false})):Promise.resolve({available:false})]);
  setPolicy(p);setDraft(p.policy||null);setReview(a);
 }
 useEffect(()=>{let active=true;Promise.all([registry('watchlistPolicyDraft',{},id),canManage?registry('watchlistAliasReview',{},id).catch(()=>({available:false})):Promise.resolve({available:false})]).then(([p,a])=>{if(active){setPolicy(p);setDraft(p.policy||null);setReview(a)}}).catch(()=>{if(active)setPolicy({available:false})});return()=>{active=false}},[id,canManage]);
 async function act(fn){setBusy(true);setError('');setNotice('');try{await fn()}catch(e){setError(msg(e))}finally{setBusy(false)}}
 if(!policy?.available&&!review?.available)return null;
 function interval(key,value){setDraft(old=>({...old,[key]:value===''?null:Number(value)}))}
 return <section className="rounded border p-3 space-y-4">
  {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}{notice&&<p role="status" className="text-sm">{notice}</p>}
  {policy?.available&&draft&&<div className="space-y-2"><h4 className="font-semibold">Monitoring policy draft</h4><p className="text-xs text-slate-500">Saved preferences only. Automatic collection is not active, and this does not authorize spending.</p>
   {policy.state==='ALIAS_REVIEW_REQUIRED'&&<p className="text-xs text-amber-700">A saved alias is no longer registered. Update the draft.</p>}
   <fieldset disabled={!canManage||busy} className="space-y-2">
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.enabled} onChange={e=>setDraft(old=>({...old,enabled:e.target.checked}))}/>Request recurring monitoring</label>
    <label className="block text-sm">Account interval (minutes)<input type="number" min="15" max="1440" placeholder="Manual only" className="intel-input w-full" value={draft.own_interval_minutes??''} onChange={e=>interval('own_interval_minutes',e.target.value)}/></label>
    <label className="block text-sm">Related-post interval (minutes)<input type="number" min="60" max="10080" placeholder="Manual only" className="intel-input w-full" value={draft.related_interval_minutes??''} onChange={e=>interval('related_interval_minutes',e.target.value)}/></label>
    <label className="block text-sm">Related lookback days<input type="number" min="1" max="365" className="intel-input w-full" value={draft.related_lookback_days} onChange={e=>setDraft(old=>({...old,related_lookback_days:Number(e.target.value)}))}/></label>
    <fieldset><legend className="text-sm">Registered names for recurring related search</legend>{names.map(name=><label key={name} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={draft.aliases.includes(name)} onChange={e=>setDraft(old=>({...old,aliases:e.target.checked?[...old.aliases,name]:old.aliases.filter(x=>x!==name)}))}/>{name}</label>)}</fieldset>
    <button type="button" className="intel-button" onClick={()=>act(async()=>{const result=await registry('saveWatchlistPolicyDraft',{...draft,aliases:draft.aliases.filter(x=>names.includes(x)),expected_revision:policy.revision},id);setPolicy(result);setDraft(result.policy);setNotice('Policy draft saved. No paid collection initiated.')})}>Save monitoring policy draft</button>
   </fieldset></div>}
  {review?.available&&<div className="space-y-2"><h4 className="font-semibold">Suggested nickname review</h4><p className="text-xs text-slate-500">Proposals from your recent saved assessments only. Review the original evidence; approving adds the alias but does not start collection or confirm involvement.</p>
  {review.items.length===0&&<p className="text-sm">No current proposals available.</p>}
  {review.items.map(item=><article key={item.run_id+'-'+item.alias_key} className="rounded border p-2 space-y-2"><strong data-i18n-exempt>{item.alias}</strong><p className="text-xs">{item.assessor_agreement?'Both assessors proposed this alias':'One assessor proposed this alias'}</p>{item.evidence.map((x,j)=><p key={j} data-i18n-exempt className="text-sm">{x.quote}</p>)}<div className="flex gap-2">{['APPROVE','REJECT'].map(decision=><button key={decision} type="button" className="intel-ghost" disabled={busy} onClick={()=>act(async()=>{if(!window.confirm(decision==='APPROVE'?'Approve this alias for the candidate registry? No collection will run.':'Reject this nickname proposal?'))return;await registry('decideWatchlistAlias',{run_id:item.run_id,alias_key:item.alias_key,review_token:item.review_token,decision,confirmed:true},id);await refresh();await load();setNotice('Alias review saved.')})}>{decision==='APPROVE'?'Approve alias':'Reject alias'}</button>)}</div></article>)}</div>}
 </section>
}
