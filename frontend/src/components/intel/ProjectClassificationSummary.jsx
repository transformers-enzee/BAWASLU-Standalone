import {useEffect,useState} from 'react';
import {base44} from '@/api/base44Client';

const groups=[
 {key:'electoral',label:'Electoral Operations',color:'#386b93'},
 {key:'bawaslu',label:'BAWASLU Reputation',color:'#a52a2f'},
 {key:'both',label:'Both',color:'#7d608f'}
];
export default function ProjectClassificationSummary({campaignId,expectedTotal,dateFrom='',dateTo='',keyword='',filters={},onSelect,refreshToken}){
 const [result,setResult]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(true),[reload,setReload]=useState(0);
 useEffect(()=>{
  if(!campaignId)return;
  let active=true;
  setLoading(true);setError('');setResult(null);
  base44.functions.invoke('socialListening',{action:'campaignClassificationSummary',id:campaignId,
   data:{...filters,date_from:dateFrom,date_to:dateTo,keyword}})
   .then(response=>{
    if(!active)return;
    const data=response.data;
    if(String(data?.campaign_id)!==String(campaignId))throw new Error('Classification did not match this project.');
    if(data.available&&(!Number.isSafeInteger(data.total)||data.total<0||data.total!==expectedTotal))
     throw new Error('Classification and dashboard totals differ. Refresh saved evidence before comparing.');
    if(data.available){
     const sum=['electoral','bawaslu','both','not_relevant','unresolved','unassessed','needs_review']
       .reduce((n,key)=>n+Number(data.counts?.[key]||0),0);
     if(sum!==data.total)throw new Error('Classification coverage is incomplete. Refresh saved evidence.');
    }
    setResult(data);
   }).catch(e=>{if(active)setError(e?.response?.data?.detail||e.message||'Classification unavailable')})
   .finally(()=>{if(active)setLoading(false)});
  return()=>{active=false};
 },[campaignId,expectedTotal,dateFrom,dateTo,keyword,JSON.stringify(filters),refreshToken,reload]);
 const counts=result?.counts||{},classified=Number(result?.classified_count||0),total=Number(result?.total||0);
 return <section className="v18-classification-card space-y-4" aria-label="Classification" data-testid="project-saved-classification">
  <div className="flex flex-wrap items-start justify-between gap-3"><div><h5>Classification</h5><p>Current saved Electoral / BAWASLU two-layer relevance, not legacy topics.</p></div>
   <button type="button" className="intel-ghost text-xs" disabled={loading} onClick={()=>setReload(n=>n+1)}>Refresh classification</button></div>
  {loading&&<p role="status" className="text-sm text-slate-600">Checking saved assessments without AI requests…</p>}
  {error&&<p role="alert" className="text-sm text-amber-800">{error}</p>}
  {!loading&&!error&&result?.available===false&&<p role="status" className="text-sm text-slate-600">Current two-layer project assessments are unavailable for this account or deployment. No categories are inferred from legacy topics.</p>}
  {!loading&&!error&&result?.available===true&&<div className="v18-subject-results">
   <div className="v18-classification-keyline"><strong>{classified.toLocaleString()}</strong> classified of {total.toLocaleString()} captured posts <span>· compatible saved assessments only</span></div>
   {groups.map(group=>{const amount=Number(counts[group.key]||0);return <div key={group.key} className="v18-subject-row">
    <button type="button" className="v18-subject-caption v18-dashboard-classification-trigger" onClick={()=>onSelect?.(group.key)} aria-label={'Filter dashboard by '+group.label}><span><i style={{backgroundColor:group.color}}/>{group.label}</span><strong>{amount.toLocaleString()}</strong></button>
    <div className="v18-subject-track" role="progressbar" aria-label={group.label} aria-valuemin={0} aria-valuemax={total||1} aria-valuenow={amount}>
     <div style={{backgroundColor:group.color,width:(total?Math.min(amount/total,1)*100:0)+'%'}}/></div></div>})}
   <div className="v18-classification-secondary">{[['not_relevant','Not relevant'],['unresolved','Unresolved'],['unassessed','Unassessed'],['needs_review','Stale or needs review']].map(([key,label])=><button type="button" key={key} onClick={()=>onSelect?.(key)}>{label}: {Number(counts[key]||0).toLocaleString()}</button>)}</div>
   <p className="v18-subtle">Only current compatible assessments determine relevance. All source records remain saved; filtering does not initiate AI, collection or a legal decision.</p>
  </div>}
 </section>;
}
