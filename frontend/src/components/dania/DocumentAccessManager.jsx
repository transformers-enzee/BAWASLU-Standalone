import {useEffect,useRef,useState} from 'react';
const empty={users:[],regions:[],districts:[],departments:[],department_ready:false,has_more:false};
const kinds=[['USER','Specific user'],['REGION','Region'],['DEPARTMENT','Department'],['ALL_USERS','All authorized users']];
const enc=encodeURIComponent;
const post=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
export default function DocumentAccessManager({document:doc,token,request,onClose,onUnauthorized,onChanged}){
 const base='/documents/'+enc(doc.version_id)+'/assignments';
 const [directory,setDirectory]=useState(empty),[history,setHistory]=useState(null);
 const [kind,setKind]=useState('USER'),[recipient,setRecipient]=useState(''),[province,setProvince]=useState(''),[district,setDistrict]=useState(''),[department,setDepartment]=useState('');
 const [query,setQuery]=useState(''),[searched,setSearched]=useState(''),[reason,setReason]=useState(''),[confirm,setConfirm]=useState(false);
 const [queued,setQueued]=useState([]);
 const [review,setReview]=useState(null),[revoking,setRevoking]=useState(''),[revokeReason,setRevokeReason]=useState('');
 const [busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const alive=useRef(false),working=useRef(false),generation=useRef(0);
 const valid=()=>alive.current&&localStorage.getItem('bawaslu_access_token')===token;
 function fail(err){if(!valid())return;if(err.status===401||err.status===403){onUnauthorized(err);return}setError(err.message)}
 async function getHistory(){const data=await(await request(base,token)).json();if(valid())setHistory(data)}
 async function getDirectory(q='',offset=0){
  const data=await(await request('/assignment-audiences?'+new URLSearchParams({q,offset:String(offset)}),token)).json();
  if(valid()){setDirectory({...empty,...data});setSearched(q);setRecipient('');setReview(null)}
 }
 useEffect(()=>{
  alive.current=true;const g=++generation.current;
  Promise.all([getHistory(),getDirectory()]).catch(err=>{if(g===generation.current)fail(err)}).finally(()=>{if(valid()&&g===generation.current)setBusy(false)});
  return()=>{alive.current=false;generation.current++};
 },[base,token]);
 async function perform(fn){
  if(working.current||busy||!valid())return;working.current=true;setBusy(true);setError('');setNotice('');
  try{await fn()}catch(err){fail(err)}finally{working.current=false;if(valid())setBusy(false)}
 }
 function selectKind(next){setKind(next);setRecipient('');setProvince('');setDistrict('');setDepartment('');setConfirm(false);setReview(null)}
 const selection=kind==='USER'?directory.users.find(u=>String(u.id)===recipient):kind==='REGION'?directory.regions.find(u=>String(u.code)===province):kind==='DEPARTMENT'?directory.departments.find(u=>String(u.id)===department):null;
 const label=kind==='ALL_USERS'?'All authorized DANIA users':kind==='REGION'&&district?directory.districts.find(d=>String(d.code)===district)?.name:selection?.name;
 const selected=Boolean(kind==='ALL_USERS'?confirm:selection&&label);
 const ready=Boolean(history?.document?.eligible&&reason.trim()&&(queued.length||selected));
 const keyOf=b=>[b.audience_kind,b.recipient_user_id??'',b.region_province_code??'',b.region_regency_code??'',b.department_id??''].join(':');
 const currentLabel=kind==='REGION'&&district?selection?.name+' / '+label:label;
 function queueAudience(){
  if(!selected||busy||queued.length>=50)return;
  const {reason:ignored,...body}=assignmentBody();
  if(queued.some(x=>keyOf(x.body)===keyOf(body)))return;
  if(queued.length&&(kind==='ALL_USERS'||queued.some(x=>x.body.audience_kind==='ALL_USERS'))){setError('All authorized users must be assigned separately.');return}
  setQueued(old=>[...old,{body,label:currentLabel}]);setReview(null);setError('');setRecipient('');setProvince('');setDistrict('');setDepartment('');setConfirm(false);
 }
 function requestBody(){return queued.length?{reason:reason.trim(),audiences:queued.map(x=>x.body)}:assignmentBody()}
 function audienceLabel(a){
  if(a.audience_kind==='ALL_USERS')return 'All authorized users';
  if(a.audience_kind==='USER')return directory.users.find(u=>u.id===a.recipient_user_id)?.name||'User account '+a.recipient_user_id;
  if(a.audience_kind==='DEPARTMENT')return directory.departments.find(d=>d.id===a.department_id)?.name||'Department '+a.department_id;
  const region=directory.regions.find(d=>String(d.code)===String(a.region_province_code))?.name||a.region_province_code;
  return region+(a.region_regency_code?' / '+(directory.districts.find(d=>String(d.code)===String(a.region_regency_code))?.name||a.region_regency_code):'');
 }
 function assignmentBody(){
   const body={audience_kind:kind,reason:reason.trim()};
   if(kind==='USER')body.recipient_user_id=Number(recipient);
   if(kind==='REGION'){body.region_province_code=province;body.region_regency_code=district}
   if(kind==='DEPARTMENT')body.department_id=department;
   if(kind==='ALL_USERS')body.confirm_all=true;
   return body;
 }
 async function previewAssignment(){
  if(!ready)return;
  setRevoking('');setReview(null);
  await perform(async()=>{
   const snapshot=await(await request(base+(queued.length?'/batch/preview':'/preview'),token,post(requestBody()))).json();
   if(valid())setReview(snapshot);
  })
 }
 async function grant(){
  if(!ready||!review)return;
  await perform(async()=>{
   await request(base+(queued.length?'/batch':''),token,post(requestBody()));if(!valid())return;
   onChanged();setReview(null);setQueued([]);setReason('');setConfirm(false);setNotice('Assignment saved. Owner access remains unchanged.');await getHistory();
  })
 }
 async function revoke(id){
  if(!revokeReason.trim())return;
  await perform(async()=>{await request(base+'/'+enc(id)+'/revoke',token,post({reason:revokeReason.trim()}));if(!valid())return;
   onChanged();setRevoking('');setRevokeReason('');setNotice('Assignment revoked. Other active access paths may still apply.');await getHistory()})
 }
 const active=history?.assignments?.filter(a=>!a.revoked_at)||[],past=history?.assignments?.filter(a=>a.revoked_at)||[];
 return <section className="dk-access-panel w-full space-y-3" aria-label="Document access manager">
  <div className="flex flex-wrap justify-between gap-2 items-start"><div><h3>Document Access Manager</h3><p className="dk-muted">{doc.title} · Owner account {history?.document?.owner_user_id??doc.owner_user_id??'unknown'}</p></div><button type="button" className="dk-button" onClick={onClose} disabled={busy}>Close access manager</button></div>
  {error&&<p role="alert" className="dk-error">{error}</p>}{notice&&<p role="status" className="dk-success">{notice}</p>}
  {busy&&!history&&<p role="status">Loading authorized assignment records…</p>}
  {history&&<><p className="dk-muted">Approval and sharing are independent. The owner retains access. Assignments apply to this document version only.</p>
   <h4 className="font-semibold">Active assignments ({active.length})</h4>
   {!active.length&&<p className="dk-muted">No active distribution assignments. Owner access only.</p>}
   {active.map(a=><div className="dk-assignment-row space-y-2" key={a.id}>
    <div className="flex flex-wrap justify-between items-center gap-2"><strong>{audienceLabel(a)}</strong><button className="dk-button" type="button" disabled={busy} onClick={()=>{setRevoking(a.id);setRevokeReason('');setReview(null)}}>Revoke access</button></div>
    <p className="dk-muted">{a.audience_kind} · Granted by account {a.granted_by} · {a.granted_at}</p><p className="dk-muted">Reason: {a.grant_reason}</p>
    {revoking===a.id&&<div className="space-y-2"><label className="dk-stack">Revocation reason<textarea required maxLength={1000} value={revokeReason} onChange={ev=>setRevokeReason(ev.target.value)}/></label><p className="dk-muted">Revoking this grant will not remove the owner's access or other active assignments.</p><div className="flex flex-wrap gap-2"><button type="button" className="dk-button dk-primary" disabled={busy||!revokeReason.trim()} onClick={()=>revoke(a.id)}>Confirm revocation</button><button type="button" className="dk-button" onClick={()=>setRevoking('')} disabled={busy}>Cancel revocation</button></div></div>}
   </div>)}
   {past.length>0&&<details><summary className="font-semibold cursor-pointer">Revoked assignment history ({past.length})</summary>{past.map(a=><div key={a.id} className="dk-assignment-row mt-2"><strong>{audienceLabel(a)} · Revoked</strong><p className="dk-muted">Granted: {a.granted_at} by account {a.granted_by} · {a.grant_reason}</p><p className="dk-muted">Revoked: {a.revoked_at} by account {a.revoked_by} · {a.revoke_reason}</p></div>)}</details>}
   {history.truncated&&<p className="dk-note">Only the latest 500 assignment records are shown.</p>}
   {!history.document.eligible?<p className="dk-note">New assignments require an approved, current, AI-eligible document.</p>:<div className="space-y-3">
    <h4 className="font-semibold">Add assignment</h4>
    <label className="dk-stack">Audience type<select aria-label="Audience type" disabled={busy} value={kind} onChange={e=>selectKind(e.target.value)}>{kinds.map(([id,name])=><option key={id} value={id} disabled={id==='DEPARTMENT'&&!directory.department_ready}>{name}</option>)}</select></label>
    {kind==='USER'&&<><div className="flex flex-wrap gap-2"><input aria-label="Search eligible users" placeholder="Name or email" value={query} maxLength={200} onChange={e=>setQuery(e.target.value)}/><button type="button" className="dk-button" disabled={busy} onClick={()=>perform(()=>getDirectory(query.trim()))}>Find users</button>{directory.has_more&&<button type="button" className="dk-button" disabled={busy} onClick={()=>perform(()=>getDirectory(searched,directory.next_offset))}>Next users</button>}</div><label className="dk-stack">Recipient user<select aria-label="Recipient user" value={recipient} disabled={busy} onChange={e=>{setRecipient(e.target.value);setReview(null)}}><option value="">Select authorized user</option>{directory.users.map(u=><option value={u.id} key={u.id}>{u.name} ({u.email})</option>)}</select></label></>}
    {kind==='REGION'&&<div className="dk-fields"><label>Province<select aria-label="Province" value={province} disabled={busy} onChange={e=>{setProvince(e.target.value);setDistrict('');setReview(null)}}><option value="">Select province</option>{directory.regions.map(u=><option key={u.code} value={u.code}>{u.name||u.code}</option>)}</select></label><label>Kabupaten/Kota<select aria-label="Kabupaten/Kota" value={district} disabled={busy||!province} onChange={e=>{setDistrict(e.target.value);setReview(null)}}><option value="">Entire province</option>{directory.districts.filter(d=>String(d.province_code)===province).map(d=><option key={d.code} value={d.code}>{d.name||d.code}</option>)}</select></label></div>}
    {kind==='DEPARTMENT'&&<label className="dk-stack">Department<select aria-label="Department" value={department} disabled={busy} onChange={e=>{setDepartment(e.target.value);setReview(null)}}><option value="">Select registered department</option>{directory.departments.map(d=><option key={d.id} value={d.id}>{d.name} ({d.code})</option>)}</select>{!directory.departments.length&&<span className="dk-muted">No registered departments. An authorized administrator must establish membership first.</span>}</label>}
    {kind==='ALL_USERS'&&<label className="flex gap-2 items-start"><input type="checkbox" disabled={busy} checked={confirm} onChange={e=>{setConfirm(e.target.checked);setReview(null)}}/>I confirm institution-wide access for all authorized DANIA users.</label>}
    <div className="space-y-2 rounded-lg border border-slate-200 p-3">
     <p className="font-semibold">Combined audience selection ({queued.length})</p>
     <p className="dk-muted">Select an account, region or department above and add it to the selection. Repeat across audience types. Queued audiences are saved together; a selection not added to the queue is not included.</p>
     <button type="button" className="dk-button" disabled={busy||!selected||queued.length>=50||queued.some(x=>keyOf(x.body)===keyOf(assignmentBody()))} onClick={queueAudience}>Add to selection</button>
     {queued.map(x=><div className="flex items-center justify-between gap-2" key={keyOf(x.body)}><span>{x.label} · {x.body.audience_kind}</span><button type="button" className="dk-button" aria-label={'Remove '+x.label} disabled={busy} onClick={()=>{setQueued(old=>old.filter(y=>keyOf(y.body)!==keyOf(x.body)));setReview(null)}}>Remove</button></div>)}
     {!!queued.length&&<button type="button" className="dk-button" disabled={busy} onClick={()=>{setQueued([]);setReview(null)}}>Clear selection</button>}
    </div>
    <label className="dk-stack">Assignment reason<textarea disabled={busy} value={reason} maxLength={1000} onChange={e=>{setReason(e.target.value);setReview(null)}} required/></label>
    {review?<div className="dk-note flex-col"><strong>Confirm assignment: {queued.length?queued.length+' selected audiences':label}</strong><p>Audience: {queued.length?'Combined selection':kinds.find(([id])=>id===kind)?.[1]}. Current backend permission snapshot. Overlapping recipients are counted once.</p><dl className="grid grid-cols-2 gap-2"><dt>Selected eligible accounts</dt><dd>{review.audience_count}</dd><dt>Already authorized in audience</dt><dd>{review.already_authorized_count}</dd><dt>Newly authorized accounts</dt><dd>{review.new_access_count}</dd><dt>Current total access</dt><dd>{review.current_access_count}</dd><dt>Resulting total access</dt><dd>{review.resulting_access_count}</dd></dl><details><summary>Eligible account preview</summary>{review.recipients?.map(u=><p key={u.user_id}>{u.name} (account {u.user_id}) · {u.already_has_access?'Already authorized':'New access'}</p>)}{review.recipients_truncated&&<p>First 50 accounts shown; counts include all matching accounts.</p>}</details><p>Membership and permissions can change after this preview. The backend validates the assignment again at confirmation. Owner access is retained.</p><div className="flex flex-wrap gap-2"><button type="button" className="dk-button dk-primary" disabled={busy||!ready} onClick={grant}>Confirm assignment</button><button type="button" className="dk-button" disabled={busy} onClick={()=>setReview(null)}>Edit assignment</button></div></div>:<button type="button" className="dk-button dk-primary" disabled={busy||!ready} onClick={previewAssignment}>{queued.length?'Review combined assignment':'Review assignment'}</button>}
   </div>}
  </>}
 </section>
}
