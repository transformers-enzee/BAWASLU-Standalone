import {useEffect,useRef,useState} from 'react';
import {BAWASLU_DEPARTMENT_NAMES,BAWASLU_DIRECTORY_SOURCE} from './bawasluDepartmentReference.js';
const encode=encodeURIComponent;
const post=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
export default function DepartmentAdministration({token,request,onClose,onUnauthorized,onChanged}){
 const [directory,setDirectory]=useState(null),[selected,setSelected]=useState(''),[members,setMembers]=useState([]),[more,setMore]=useState(false),[offset,setOffset]=useState(0);
 const [code,setCode]=useState(''),[name,setName]=useState(''),[creationReason,setCreationReason]=useState('');
 const [users,setUsers]=useState([]),[query,setQuery]=useState(''),[searched,setSearched]=useState(''),[nextOffset,setNextOffset]=useState(null),[recipient,setRecipient]=useState(''),[reason,setReason]=useState(''),[confirm,setConfirm]=useState(false);
 const [revokeTarget,setRevokeTarget]=useState(''),[revokeReason,setRevokeReason]=useState('');
 const [busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const alive=useRef(false),working=useRef(false),generation=useRef(0);
 const valid=()=>alive.current&&localStorage.getItem('bawaslu_access_token')===token;
 const base='/departments';
 function fail(err){if(!valid())return;if(err.status===401||err.status===403){setDirectory(null);setMembers([]);setUsers([]);onUnauthorized(err);return}setError(err.message)}
 async function loadDirectory(){
  const data=await(await request(base,token)).json();
  if(!valid())return null;
  if(data.can_manage!==true){const err=Error('Department administration is not authorized.');err.status=403;throw err}
  setDirectory(data.departments||[]);return data.departments||[];
 }
 async function loadUsers(q='',start=0){
  const data=await(await request('/assignment-audiences?'+new URLSearchParams({q,offset:String(start)}),token)).json();
  if(valid()){setUsers(data.users||[]);setSearched(q);setNextOffset(data.has_more?data.next_offset:null);setRecipient('');setConfirm(false)}
 }
 const memberPath=id=>base+'/'+encode(id)+'/memberships';
 async function loadMembers(id,start=0){
  const data=await(await request(memberPath(id)+'?offset='+start,token)).json();
  if(valid()){setMembers(data.memberships||[]);setOffset(start);setMore(data.has_more===true);setRevokeTarget('');setRevokeReason('')}
 }
 useEffect(()=>{
  alive.current=true;const g=++generation.current;
  (async()=>{const list=await loadDirectory();if(!list||!valid()||g!==generation.current)return;await loadUsers()})().catch(err=>{if(g===generation.current)fail(err)}).finally(()=>{if(valid()&&g===generation.current)setBusy(false)});
  return()=>{alive.current=false;generation.current++};
 },[token]);
 async function perform(fn){
  if(busy||working.current||!valid())return;working.current=true;setBusy(true);setError('');setNotice('');
  try{await fn()}catch(err){fail(err)}finally{working.current=false;if(valid())setBusy(false)}
 }
 async function selectDepartment(id){
  setSelected(id);setMembers([]);setOffset(0);setMore(false);setRecipient('');setReason('');setConfirm(false);setRevokeTarget('');setRevokeReason('');
  if(id)await loadMembers(id);
 }
 async function create(e){
  e.preventDefault();if(!code.trim()||!name.trim()||!creationReason.trim())return;
  await perform(async()=>{const data=await(await request(base,token,post({code:code.trim(),name:name.trim(),reason:creationReason.trim()}))).json();
   if(!valid())return;onChanged();setCode('');setName('');setCreationReason('');setNotice('Department registered. No memberships or document assignments were created.');await loadDirectory();await selectDepartment(data.id)})
 }
 async function grant(){
  if(!selected||!recipient||!reason.trim()||!confirm||!users.some(u=>String(u.id)===recipient))return;
  await perform(async()=>{await request(memberPath(selected),token,post({user_id:Number(recipient),reason:reason.trim()}));if(!valid())return;
   onChanged();setRecipient('');setReason('');setConfirm(false);setNotice('Membership granted. Existing department document assignments may now apply.');await loadMembers(selected)})
 }
 async function revoke(id){
  if(!revokeReason.trim())return;
  await perform(async()=>{await request(memberPath(selected)+'/'+encode(id)+'/revoke',token,post({reason:revokeReason.trim()}));if(!valid())return;
   onChanged();setNotice('Membership revoked. Other valid document access paths remain unchanged.');await loadMembers(selected)})
 }
 const userLabel=id=>users.find(u=>u.id===id)?.name||'User account '+id;
 return <section className="dk-access-panel space-y-4" aria-label="Department administration">
  <div className="flex flex-wrap items-start justify-between gap-2"><div><h2>Department Administration</h2><p className="dk-muted">Register institutional departments and maintain verified officer memberships. Membership does not automatically approve documents.</p></div><button type="button" className="dk-button" disabled={busy} onClick={onClose}>Close departments</button></div>
  {error&&<p role="alert" className="dk-error">{error}</p>}{notice&&<p role="status" className="dk-success">{notice}</p>}
  {!directory&&busy&&<p role="status">Checking administrative authority…</p>}
  {directory&&<>
   <form className="dk-assignment-row space-y-3" onSubmit={create}>
    <h3>Register department</h3>
    <p className="dk-muted">Choose a published BAWASLU unit name from the reference directory. An authorized administrator must verify its official code once before registration; reference names alone do not grant access. <a href={BAWASLU_DIRECTORY_SOURCE} target="_blank" rel="noopener noreferrer" className="underline">BAWASLU organizational reference</a>.</p>
    <label className="dk-stack">BAWASLU department reference<select aria-label="BAWASLU department reference" disabled={busy} value={BAWASLU_DEPARTMENT_NAMES.includes(name)?name:''} onChange={e=>{setName(e.target.value);setCode('')}}><option value="">Choose published department</option>{BAWASLU_DEPARTMENT_NAMES.map(n=><option key={n} value={n}>{n}</option>)}</select></label>
    <div className="dk-fields"><label>Verified department code<input aria-label="Department code" required maxLength={64} disabled={busy} value={code} onChange={e=>setCode(e.target.value)}/></label><label>Department name<input aria-label="Department name" required maxLength={200} disabled={busy} value={name} onChange={e=>setName(e.target.value)} list="dania-bawaslu-names"/><datalist id="dania-bawaslu-names">{BAWASLU_DEPARTMENT_NAMES.map(n=><option key={n} value={n}/>)}</datalist></label></div>
    <label className="dk-stack">Registration reason<textarea required maxLength={1000} disabled={busy} value={creationReason} onChange={e=>setCreationReason(e.target.value)}/></label>
    <button type="submit" className="dk-button dk-primary" disabled={busy||!code.trim()||!name.trim()||!creationReason.trim()}>Register department</button>
   </form>
   <label className="dk-stack">Manage department<select aria-label="Manage department" value={selected} disabled={busy} onChange={e=>{const id=e.target.value;perform(()=>selectDepartment(id))}}><option value="">Select registered department</option>{directory.map(d=><option key={d.id} value={d.id}>{d.name} ({d.code})</option>)}</select></label>
   {!directory.length&&<p className="dk-muted">No departments registered. Use verified institutional names and codes.</p>}
   {selected&&<div className="space-y-3">
    <h3>Membership records</h3><p className="dk-muted">Page {Math.floor(offset/50)+1} · Active and revoked membership records</p>
    {!members.length&&<p className="dk-muted">No membership records on this page.</p>}
    {members.map(m=><div className="dk-assignment-row space-y-2" key={m.id}>
     <div className="flex flex-wrap justify-between gap-2 items-center"><strong>{userLabel(m.user_id)} · {m.revoked_at?'Revoked':'Active'}</strong>{!m.revoked_at&&<button type="button" className="dk-button" disabled={busy} onClick={()=>{setRevokeTarget(m.id);setRevokeReason('');setConfirm(false)}}>Revoke membership</button>}</div>
     <p className="dk-muted">Account {m.user_id} · Granted by account {m.granted_by} · {m.granted_at}</p><p className="dk-muted">Reason: {m.grant_reason}</p>
     {m.revoked_at&&<p className="dk-muted">Revoked by account {m.revoked_by} · {m.revoked_at} · {m.revoke_reason}</p>}
     {revokeTarget===m.id&&<div className="space-y-2"><label className="dk-stack">Membership revocation reason<textarea disabled={busy} maxLength={1000} value={revokeReason} onChange={e=>setRevokeReason(e.target.value)}/></label><p className="dk-muted">This removes the department-derived access path, not unrelated assignments.</p><div className="flex gap-2 flex-wrap"><button type="button" className="dk-button dk-primary" disabled={busy||!revokeReason.trim()} onClick={()=>revoke(m.id)}>Confirm membership revocation</button><button type="button" className="dk-button" disabled={busy} onClick={()=>setRevokeTarget('')}>Cancel membership revocation</button></div></div>}
    </div>)}
    {(more||offset>0)&&<div className="flex gap-2"><button type="button" className="dk-button" disabled={busy||offset===0} onClick={()=>perform(()=>loadMembers(selected,Math.max(0,offset-50)))}>Previous memberships</button><button type="button" className="dk-button" disabled={busy||!more} onClick={()=>perform(()=>loadMembers(selected,offset+50))}>Next memberships</button></div>}
    <div className="dk-assignment-row space-y-3"><h3>Add verified membership</h3>
     <div className="flex gap-2 flex-wrap"><input aria-label="Search membership users" maxLength={200} disabled={busy} value={query} onChange={e=>setQuery(e.target.value)} placeholder="Name or email"/><button type="button" className="dk-button" disabled={busy} onClick={()=>perform(()=>loadUsers(query.trim()))}>Find membership users</button>{nextOffset!==null&&<button type="button" className="dk-button" disabled={busy} onClick={()=>perform(()=>loadUsers(searched,nextOffset))}>Next membership users</button>}</div>
     <label className="dk-stack">Membership user<select aria-label="Membership user" disabled={busy} value={recipient} onChange={e=>{setRecipient(e.target.value);setConfirm(false)}}><option value="">Select authorized officer</option>{users.map(u=><option value={u.id} key={u.id}>{u.name} ({u.email})</option>)}</select></label>
     <label className="dk-stack">Membership reason<textarea disabled={busy} maxLength={1000} value={reason} onChange={e=>{setReason(e.target.value);setConfirm(false)}}/></label>
     <label className="flex gap-2 items-start"><input type="checkbox" disabled={busy} checked={confirm} onChange={e=>setConfirm(e.target.checked)}/>I verified this officer belongs to the selected department.</label>
     <p className="dk-muted">Membership can grant access to every currently applicable document assigned to this department. Confirm only verified organizational membership.</p>
     <button type="button" className="dk-button dk-primary" disabled={busy||!recipient||!reason.trim()||!confirm} onClick={grant}>Grant membership</button>
    </div>
   </div>}
  </>}
 </section>
}
