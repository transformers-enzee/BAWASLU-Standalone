import {useEffect,useRef,useState} from 'react';
const titles={PDF_REPROCESSED:'PDF processing recovered',UPLOADED_PRIVATE:'Document uploaded privately',UPLOADED_PENDING_REVIEW:'Document uploaded',APPROVE:'Document approved',REJECT:'Document rejected',WITHDRAW:'Document withdrawn',SUPERSEDED_BY_REVIEW:'Version superseded',ACCESS_POLICY_UPDATED:'Permissions updated',ACCESS_GRANTED:'Access granted',ACCESS_REVOKED:'Access revoked'};
const filters=[['ALL','All events'],['GRANTED','Access granted'],['REVOKED','Access revoked'],['POLICY','Permission updates'],['REVIEW','Review decisions'],['UPLOAD','Upload events']];
function audience(a){
 if(a.audience_kind==='USER')return 'Specific user: '+(a.recipient_name||'Account '+a.recipient_user_id);
 if(a.audience_kind==='DEPARTMENT')return 'Department: '+(a.department_name||a.department_id||'Unknown');
 if(a.audience_kind==='REGION')return 'Region: '+(a.province_name||a.province_code)+(a.district_code?' / '+(a.district_name||a.district_code):' — Entire province');
 if(a.audience_kind==='ALL_USERS')return 'Organization-wide';
 return '';
}
export default function DocumentAccessHistory({document:doc,token,request,onClose,onUnauthorized}){
 const [data,setData]=useState(null),[query,setQuery]=useState(''),[kind,setKind]=useState('ALL'),[applied,setApplied]=useState({q:'',kind:'ALL'}),[busy,setBusy]=useState(true),[error,setError]=useState('');
 const alive=useRef(false),generation=useRef(0);
 async function load(q='',type='ALL',offset=0){
  const g=++generation.current;setBusy(true);setError('');setData(null);
  const valid=()=>alive.current&&generation.current===g&&localStorage.getItem('bawaslu_access_token')===token;
  try{
   const result=await(await request('/documents/'+encodeURIComponent(doc.version_id)+'/access-history?'+new URLSearchParams({q,event_type:type,offset:String(offset)}),token)).json();
   if(valid()){setData(result);setApplied({q,kind:type})}
  }catch(err){if(valid()){if(err.status===401||err.status===403)onUnauthorized(err);else setError(err.message)}}
  finally{if(valid())setBusy(false)}
 }
 useEffect(()=>{alive.current=true;load();return()=>{alive.current=false;generation.current++}},[doc.version_id,token]);
 return <section aria-label="Document access history" className="dk-access-panel w-full space-y-3">
  <div className="flex justify-between items-start gap-2"><div><h3>Access History</h3><p className="dk-muted">{doc.title} · Selected document version</p></div><button type="button" className="dk-button" onClick={onClose}>Close access history</button></div>
  <p className="dk-muted">Recorded document lifecycle and permission changes. Individual grants and revocations remain separate; new combined saves also have a transaction summary. Names reflect the current directory. An assignment event does not guarantee current effective access.</p>
  <form className="flex flex-wrap gap-2 items-end" onSubmit={ev=>{ev.preventDefault();load(query.trim(),kind)}}>
   <label className="dk-stack">Event type<select value={kind} onChange={ev=>setKind(ev.target.value)}>{filters.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
   <label className="dk-stack">Search history<input value={query} maxLength={200} placeholder="Reviewer, recipient, reason or code" onChange={ev=>setQuery(ev.target.value)}/></label>
   <button className="dk-button" type="submit" disabled={busy}>Search history</button><button className="dk-button" type="button" disabled={busy} onClick={()=>load(applied.q,applied.kind,data?.offset||0)}>Refresh history</button>
  </form>
  {error&&<p className="dk-error" role="alert">{error}</p>}{busy&&<p role="status">Loading access history…</p>}
  {data&&<>
   {!data.assignment_history_ready&&<p className="dk-note">Assignment history unavailable until the DANIA assignment database update is applied. Document lifecycle events remain available.</p>}
   {!data.events.length&&<p className="dk-muted">No recorded events match this filter.</p>}
   {data.events.map(a=><article key={a.event_id} className="dk-assignment-row space-y-1">
    <div className="flex flex-wrap justify-between gap-2"><strong>{titles[a.action]||a.action}</strong><time className="dk-muted" dateTime={a.occurred_at}>{a.occurred_at}</time></div>
    <p className="dk-muted">Actor: {a.actor_name||'Account '+a.actor_id} · Account {a.actor_id}</p>
    {audience(a)&&<p>{audience(a)}</p>}
    {a.reason&&<p className="whitespace-pre-wrap break-words">Reason / record: {a.reason}</p>}
    {a.assignment_id&&<p className="dk-muted break-all">Assignment ID: {a.assignment_id}</p>}
   </article>)}
   {(data.offset>0||data.has_more)&&<div className="flex gap-2"><button type="button" className="dk-button" disabled={busy||data.offset===0} onClick={()=>load(applied.q,applied.kind,Math.max(0,data.offset-50))}>Previous events</button><button type="button" className="dk-button" disabled={busy||!data.has_more} onClick={()=>load(applied.q,applied.kind,data.offset+50)}>Next events</button></div>}
  </>}
 </section>
}
