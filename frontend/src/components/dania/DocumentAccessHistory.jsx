import {useEffect,useRef,useState} from 'react';
const titles={PDF_REPROCESSED:'PDF processing recovered',UPLOADED_PRIVATE:'Document uploaded privately',UPLOADED_PENDING_REVIEW:'Document uploaded',APPROVE:'Reviewer approved',REJECT:'Reviewer rejected',WITHDRAW:'Document withdrawn',SUPERSEDED_BY_REVIEW:'Version superseded',ACCESS_POLICY_UPDATED:'Access permissions updated',ACCESS_GRANTED:'Access granted',ACCESS_REVOKED:'Access revoked',AI_CLASSIFICATION_RECORDED:'AI classification recorded',CATEGORY_CONFIRMED:'Reviewer category confirmed'};
function audience(a){
 if(a.audience_kind==='USER')return 'Specific user: '+(a.recipient_name||'Account '+a.recipient_user_id);
 if(a.audience_kind==='DEPARTMENT')return 'Department: '+(a.department_name||a.department_id||'Unknown');
 if(a.audience_kind==='REGION')return 'Region: '+(a.province_name||a.province_code)+(a.district_code?' / '+(a.district_name||a.district_code):' — Entire province');
 if(a.audience_kind==='ALL_USERS')return 'Organization-wide';
 return '';
}
const timeLabel=value=>{const t=new Date(value);return Number.isNaN(t.getTime())?String(value||''):t.toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'})};
export default function DocumentAccessHistory({document:doc,token,request,currentAccess,originalCategory,finalCategory,onUnauthorized}){
 const [events,setEvents]=useState([]),[data,setData]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState('');
 const alive=useRef(false),generation=useRef(0);
 async function load(offset=0){
  const g=++generation.current;setBusy(true);setError('');
  const valid=()=>alive.current&&generation.current===g&&localStorage.getItem('bawaslu_access_token')===token;
  try{const result=await(await request('/documents/'+encodeURIComponent(doc.version_id)+'/access-history?'+new URLSearchParams({q:'',event_type:'ALL',offset:String(offset)}),token)).json();if(valid()){setData(result);setEvents(old=>offset?[...new Map([...old,...result.events].map(e=>[e.event_id,e])).values()]:result.events)}}
  catch(err){if(valid()){if(err.status===401||err.status===403)onUnauthorized(err);else setError(err.message)}}finally{if(valid())setBusy(false)}
 }
 useEffect(()=>{alive.current=true;load();return()=>{alive.current=false;generation.current++}},[doc.version_id,token]);
 return <section aria-label="Document access history" className="dk-review-history">
  <div className="dk-review-history-grid"><div><span>Original AI category</span><strong>{originalCategory}</strong></div><div><span>Reviewer final category</span><strong>{finalCategory}</strong></div><div className="dk-review-history-access"><span>Current access</span><p>{currentAccess}</p></div></div>
  {error&&<p role="alert" className="dk-error">{error}</p>}{busy&&<p role="status" className="dk-muted">Loading access history…</p>}
  {data&&!data.assignment_history_ready&&<p className="dk-note">Assignment history unavailable until the DANIA assignment database update is applied. Document lifecycle events remain available.</p>}
  {data&&!events.length&&<p className="dk-muted">No recorded events.</p>}
  <ol className="dk-review-audit-list">{events.map(a=><li key={a.event_id}><strong>{titles[a.action]||a.action}</strong>{audience(a)&&<p>{audience(a)}</p>}{a.reason&&<p className="dk-review-audit-note">{a.reason}</p>}<p className="dk-muted">{a.actor_name||'Account '+(a.actor_id??'unknown')} · <time dateTime={a.occurred_at}>{timeLabel(a.occurred_at)}</time></p></li>)}</ol>
  {data?.has_more&&<button className="dk-button" disabled={busy} onClick={()=>load(data.offset+50)}>Load more events</button>}
 </section>
}
