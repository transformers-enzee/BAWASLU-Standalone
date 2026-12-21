import {useEffect,useRef,useState} from 'react';
const empty={users:[],regions:[],districts:[],departments:[],department_ready:false,has_more:false};
const kinds=[['PRIVATE','Private — Original uploader only'],['USER','Specific Users'],['DEPARTMENT','Department'],['REGION','Region'],['ALL_USERS','Organization-wide']];
const enc=encodeURIComponent;
const post=body=>({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const key=a=>JSON.stringify([a.audience_kind,a.recipient_user_id??null,a.region_province_code||'',a.region_regency_code||'',a.department_id??null]);
function audience(a){
 const k=a.audience_kind;
 if(k==='USER')return {audience_kind:k,recipient_user_id:Number(a.recipient_user_id)};
 if(k==='DEPARTMENT')return {audience_kind:k,department_id:a.department_id};
 if(k==='REGION')return {audience_kind:k,region_province_code:String(a.region_province_code),region_regency_code:String(a.region_regency_code||'')};
 return {audience_kind:k,confirm_all:true};
}
const signature=list=>JSON.stringify(list.map(key).sort());
export default function DocumentAccessManager({document:doc,token,request,onClose,onUnauthorized,onChanged,compact=false}){
 const base='/documents/'+enc(doc.version_id)+'/assignments',policyUrl=base+'/policy';
 const [directory,setDirectory]=useState(empty),[knownUsers,setKnownUsers]=useState({}),[history,setHistory]=useState(null),[policy,setPolicy]=useState(null),[draft,setDraft]=useState([]);
 const [kind,setKind]=useState('USER'),[query,setQuery]=useState(''),[searched,setSearched]=useState(''),[filter,setFilter]=useState(''),[province,setProvince]=useState('');
 const [pickerOpen,setPickerOpen]=useState(true),[directoryBusy,setDirectoryBusy]=useState(false),[provinceQuery,setProvinceQuery]=useState('');
 const [userSearchError,setUserSearchError]=useState(null);
 const [reason,setReason]=useState(''),[confirm,setConfirm]=useState(false),[review,setReview]=useState(null);
 const [busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const alive=useRef(false),working=useRef(false),generation=useRef(0),directorySeq=useRef(0);
 const valid=()=>alive.current&&localStorage.getItem('bawaslu_access_token')===token;
 function fail(err){if(!valid())return;if(err.status===401||err.status===403){onUnauthorized(err);return}setError(err.message)}
 async function getDirectory(q='',offset=0){
  const seq=++directorySeq.current;setDirectoryBusy(true);setUserSearchError(null);
  try{
   const data=await(await request('/assignment-audiences?'+new URLSearchParams({q,offset:String(offset)}),token)).json();
   if(valid()&&seq===directorySeq.current){setDirectory(old=>({...empty,...data,users:offset?[...new Map([...old.users,...(data.users||[])].map(u=>[u.id,u])).values()]:(data.users||[])}));setKnownUsers(old=>({...old,...Object.fromEntries((data.users||[]).map(u=>[u.id,u.name]))}));setSearched(q)}
  }catch(err){if(valid()&&seq===directorySeq.current){setUserSearchError({query:q});throw err}}
  finally{if(valid()&&seq===directorySeq.current)setDirectoryBusy(false)}
 }
 async function load(){
  const [p,h]=await Promise.all([request(policyUrl,token).then(r=>r.json()),request(base,token).then(r=>r.json())]);
  if(valid()){setPolicy(p);setKnownUsers(old=>({...old,...Object.fromEntries(p.active.filter(a=>a.recipient_name).map(a=>[a.recipient_user_id,a.recipient_name]))}));setDraft(p.active.map(audience));setHistory(h);setReason('');setConfirm(false);setReview(null)}
 }
 useEffect(()=>{
  alive.current=true;const g=++generation.current;
  Promise.all([load(),getDirectory()]).catch(err=>{if(g===generation.current)fail(err)}).finally(()=>{if(valid()&&g===generation.current)setBusy(false)});
  return()=>{alive.current=false;generation.current++;directorySeq.current++};
 },[base,token]);
 useEffect(()=>{
  if(kind!=='USER'||!policy||!pickerOpen||query.trim()===searched)return;
  const timer=setTimeout(()=>getDirectory(query.trim()).catch(fail),250);
  return()=>clearTimeout(timer);
 },[query,kind,pickerOpen,policy,searched]);
 async function perform(fn){
  if(working.current||busy||!valid())return;working.current=true;setBusy(true);setError('');setNotice('');
  try{await fn()}catch(err){fail(err)}finally{working.current=false;if(valid())setBusy(false)}
 }
 const active=policy?.active||[];
 const dirty=Boolean(policy&&signature(draft)!==signature(active));
 const all=draft.some(a=>a.audience_kind==='ALL_USERS');
 const ready=Boolean(policy&&dirty&&draft.length<=50&&reason.trim()&&(!draft.length||policy.document?.eligible));
 function change(next){setDraft(next);setReview(null);setNotice('');setError('')}
 function toggle(a,checked){
  if(busy||all||!policy?.document?.eligible)return;
  if(checked){if(draft.length>=50){setError('Select at most 50 access scopes.');return}if(!draft.some(x=>key(x)===key(a)))change([...draft,a])}
  else change(draft.filter(x=>key(x)!==key(a)));
 }
 function updateUserQuery(value){
  if(value.trim()!==query.trim()){
   // Invalidate an in-flight response immediately, before the next debounce.
   directorySeq.current++;setDirectoryBusy(false);setUserSearchError(null);
  }
  setQuery(value);setPickerOpen(true);
 }
 function selectKind(next){setKind(next);setPickerOpen(true);setFilter('');setProvinceQuery('');setConfirm(false);setReview(null)}
 function audienceLabel(a){
  if(a.audience_kind==='ALL_USERS')return 'All authorized organizational users';
  if(a.audience_kind==='USER')return knownUsers[a.recipient_user_id]||'User account '+a.recipient_user_id;
  if(a.audience_kind==='DEPARTMENT'){const d=directory.departments.find(d=>d.id===a.department_id);return d?d.code+' — '+d.name:'Department '+a.department_id;}
  const region=directory.regions.find(d=>String(d.code)===String(a.region_province_code))?.name||a.region_province_code;
  return a.region_province_code+' — '+region+(a.region_regency_code?' / '+a.region_regency_code+' — '+(directory.districts.find(d=>String(d.code)===String(a.region_regency_code))?.name||a.region_regency_code):' — Entire province');
 }
 const selected=a=>draft.some(x=>key(x)===key(a));
 const match=s=>String(s).toLowerCase().includes(filter.toLowerCase());
 function choice(a,label,detail){
  return <label className="dk-picker-option" key={key(a)}><input type="checkbox" aria-label={label} checked={selected(a)} disabled={busy||all||!policy?.document?.eligible||(kind==='USER'&&(directoryBusy||query.trim()!==searched))||(!selected(a)&&draft.length>=50)} onChange={ev=>toggle(a,ev.target.checked)}/><span>{label}{detail&&<span className="dk-muted block">{detail}</span>}</span></label>;
 }
 async function preview(){
  if(!ready)return;
  setReview(null);
  const body={expected_revision:policy.revision,reason:reason.trim(),audiences:draft};
  await perform(async()=>{const snapshot=await(await request(policyUrl+'/preview',token,post(body))).json();if(valid())setReview({snapshot,body})});
 }
 async function save(){
  if(!ready||!review)return;
  await perform(async()=>{
   const result=await(await request(policyUrl,token,post(review.body))).json();if(!valid())return;
   // Use the committed response immediately. A failed history refresh must
   // never turn a successful save into a repeated write.
   setPolicy(old=>({...old,active:result.active,revision:result.revision}));
   setKnownUsers(old=>({...old,...Object.fromEntries(result.active.filter(a=>a.recipient_name).map(a=>[a.recipient_user_id,a.recipient_name]))}));setDraft(result.active.map(audience));setReview(null);setReason('');setConfirm(false);
   setNotice('Permissions updated. Original uploader access remains unchanged.');onChanged(result.active);
   try{const h=await(await request(base,token)).json();if(valid())setHistory(h)}catch(err){if(valid())fail(err)}
  })
 }
 return <section className={compact?"dk-review-compact-access space-y-3":"dk-access-panel w-full space-y-3"} aria-label="Document access manager">
  <div className="flex flex-wrap justify-between gap-2 items-start"><div><h3>{compact?"Access permissions":"Document Access Manager"}</h3><p className="dk-muted">{doc.title} · Owner account {policy?.document?.owner_user_id??doc.owner_user_id??'unknown'}</p></div><button type="button" className="dk-button" disabled={busy||dirty} onClick={onClose}>Close access manager</button></div>
  {error&&<p role="alert" className="dk-error">{error}</p>}{notice&&<p role="status" className="dk-success">{notice}</p>}
  {busy&&!policy&&<p role="status">Loading authorized permissions…</p>}
  {!policy&&!busy&&<button type="button" className="dk-button" onClick={()=>perform(async()=>{await Promise.all([load(),getDirectory()])})}>Reload permissions</button>}
  {policy&&<>
   <p className="dk-muted">Approval and distribution are independent. The original uploader retains ownership access. Permissions apply to this document version only.</p>
   <div className="dk-assignment-row"><strong>Saved access: {active.some(a=>a.audience_kind==='ALL_USERS')?'Organization-wide':active.length?'Controlled access':'Private'}</strong><p className="dk-muted">Active assignments ({active.length}) · Owner access retained</p></div>
   {!policy.document.eligible&&<p className="dk-note">New sharing requires an approved, current, AI-eligible document. You may reset existing distribution to Private.</p>}
   {compact?<div className="dk-review-scope-grid" role="group" aria-label="Access scope">{kinds.map(([id,name])=><button type="button" className="dk-review-scope-card" key={id} aria-label={'Access scope: '+name} aria-pressed={kind===id} disabled={busy||(id!=='PRIVATE'&&(!policy.document.eligible||(id==='DEPARTMENT'&&!directory.department_ready)))} onClick={()=>selectKind(id)}><strong>{name}</strong><span className="dk-muted">{id==='PRIVATE'?(draft.length?'Owner retains access':'Selected · Owner only'):id==='ALL_USERS'?(draft.some(a=>a.audience_kind===id)?'Selected':'All eligible accounts'):draft.filter(a=>a.audience_kind===id).length+' selected'}</span></button>)}</div>:<label className="dk-stack">Access scope<select aria-label="Access scope" disabled={busy} value={kind} onChange={ev=>selectKind(ev.target.value)}>{kinds.map(([id,name])=><option key={id} value={id} disabled={id!=='PRIVATE'&&(!policy.document.eligible||(id==='DEPARTMENT'&&!directory.department_ready))}>{name}</option>)}</select></label>}
   {kind==='PRIVATE'?<div className="dk-note flex-col"><p>Remove all additional grants. The original uploader retains access.</p><button type="button" className="dk-button" disabled={busy||!draft.length} onClick={()=>change([])}>Set as Private</button></div>:
    kind==='ALL_USERS'?<div className="space-y-2"><p className="dk-muted">Organization-wide replaces narrower scopes. Eligible organizational accounts are determined by the backend.</p><label className="flex gap-2 items-start"><input type="checkbox" checked={confirm} disabled={busy} onChange={ev=>setConfirm(ev.target.checked)}/>Confirm organization-wide access</label><button type="button" className="dk-button" disabled={busy||!confirm||!policy.document.eligible} onClick={()=>change([{audience_kind:'ALL_USERS',confirm_all:true}])}>Set Organization-wide Access</button></div>:
    <div className="space-y-2">
     {all&&<p className="dk-note">Remove the Organization-wide selection before choosing narrower scopes.</p>}
     <div className="dk-picker" key={kind}>
      <div className="dk-picker-header">
       <label className="dk-stack dk-picker-search">{kind==='USER'?'Select users':kind==='DEPARTMENT'?'Select department code and name':'Select region'}
        {kind==='USER'?<input aria-label="Search eligible users" placeholder="Name, email or account ID" maxLength={200} value={query} disabled={busy} onFocus={()=>setPickerOpen(true)} onChange={ev=>updateUserQuery(ev.target.value)}/>:
         kind==='DEPARTMENT'?<input aria-label="Search departments" value={filter} disabled={busy} onFocus={()=>setPickerOpen(true)} onChange={ev=>{setFilter(ev.target.value);setPickerOpen(true)}} placeholder="Department code or name"/>:
         <input aria-label="Search provinces" value={provinceQuery} disabled={busy} onFocus={()=>setPickerOpen(true)} onChange={ev=>{setProvinceQuery(ev.target.value);setPickerOpen(true)}} placeholder="Province code or name"/>}
       </label>
       <button type="button" className="dk-button dk-picker-arrow" aria-label={pickerOpen?'Collapse selections':'Expand selections'} aria-expanded={pickerOpen} aria-controls="dania-access-picker-options" disabled={busy} onClick={()=>setPickerOpen(v=>!v)}>{pickerOpen?'▴':'▾'}</button>
      </div>
      {pickerOpen&&<div id="dania-access-picker-options" className="dk-picker-body">
       {kind==='USER'?<>
        {userSearchError?.query===query.trim()?<div className="dk-muted">User search could not be completed. <button type="button" className="dk-button" disabled={busy||directoryBusy} onClick={()=>getDirectory(query.trim()).catch(fail)}>Retry user search</button></div>:(directoryBusy||query.trim()!==searched)?<p role="status" className="dk-muted">Searching authorized users…</p>:<div className="dk-picker-options">{directory.users.map(u=>choice({audience_kind:'USER',recipient_user_id:u.id},u.name+' ('+u.email+')','Account '+u.id+' · '+(u.geographic_scope||'Authorized account')))}{!directory.users.length&&<p className="dk-muted">No eligible users found.</p>}</div>}
        {!userSearchError&&directory.has_more&&query.trim()===searched&&<button type="button" className="dk-button" disabled={busy||directoryBusy} onClick={()=>perform(()=>getDirectory(searched,directory.next_offset))}>Load more users</button>}
       </>:kind==='DEPARTMENT'?<>
        <div className="dk-picker-options">{directory.departments.filter(d=>match(d.name+' '+d.code)).map(d=>choice({audience_kind:'DEPARTMENT',department_id:d.id},d.code+' — '+d.name))}</div>
        {!directory.departments.length?<p className="dk-muted">No verified departments registered yet. Ask an authorized administrator to load BAWASLU's official department codes and memberships. No placeholder departments can grant access.</p>:!directory.departments.some(d=>match(d.name+' '+d.code))&&<p className="dk-muted">No matching departments.</p>}
       </>:<>
        <label className="dk-stack">Province<select aria-label="Province" value={province} disabled={busy} onChange={ev=>{setProvince(ev.target.value);setFilter('')}}><option value="">Choose province</option>{directory.regions.filter(r=>String(r.code)===province||(r.code+' '+r.name).toLowerCase().includes(provinceQuery.toLowerCase())).map(r=><option key={r.code} value={r.code}>{r.code} — {r.name||r.code}</option>)}</select></label>
        {province&&<><input aria-label="Search districts" value={filter} disabled={busy} onChange={ev=>setFilter(ev.target.value)} placeholder="Kabupaten/Kota code or name"/><div className="dk-picker-options">{choice({audience_kind:'REGION',region_province_code:province,region_regency_code:''},'Entire province',province+' — All eligible accounts in province')}{directory.districts.filter(d=>String(d.province_code)===province&&match(d.code+' '+(d.name||''))).map(d=>choice({audience_kind:'REGION',region_province_code:province,region_regency_code:String(d.code)},d.name||d.code,String(d.code)))}</div></>}
       </>}
      </div>}
      <p className="dk-muted dk-picker-count">{draft.filter(a=>a.audience_kind===kind).length} selected · Multiple selections supported</p>
     </div>
    </div>}
   <div className="space-y-2"><h4 className="font-semibold">Selected permissions ({draft.length})</h4>
    {!draft.length&&<p className="dk-muted">Private — Original uploader only.</p>}
    {kinds.filter(([k])=>k!=='PRIVATE').map(([k,label])=>draft.some(a=>a.audience_kind===k)&&<div key={k}><p className="dk-muted">{label}</p><div className="flex flex-wrap gap-2">{draft.filter(a=>a.audience_kind===k).map(a=><div key={key(a)} className="dk-assignment-row flex items-center gap-2"><span>{audienceLabel(a)}</span><button type="button" className="dk-button" disabled={busy} aria-label={'Remove '+audienceLabel(a)} onClick={()=>change(draft.filter(x=>key(x)!==key(a)))}>×</button></div>)}</div></div>)}
   </div>
   {dirty&&<p className="dk-muted">Unsaved permission changes. Review and confirm before leaving.</p>}
   {draft.length>50&&<p className="dk-note">Reduce the selected scopes to 50 or fewer before saving.</p>}
   <label className="dk-stack">Reason for permission changes<textarea disabled={busy} maxLength={1000} required value={reason} onChange={ev=>{setReason(ev.target.value);setReview(null)}}/></label>
   {review?<div className="dk-note flex-col"><strong>Review permission changes</strong><dl className="grid grid-cols-2 gap-2"><dt>Newly authorized accounts</dt><dd>{review.snapshot.new_access_count}</dd><dt>Accounts losing access</dt><dd>{review.snapshot.removed_access_count}</dd><dt>Current total access</dt><dd>{review.snapshot.current_access_count}</dd><dt>Resulting total access</dt><dd>{review.snapshot.resulting_access_count}</dd></dl>
    <details><summary>Eligible account preview</summary>{review.snapshot.recipients?.map(u=><p key={u.user_id}>{u.name} (account {u.user_id}) · {u.will_have_access?(u.already_has_access?'Retains access':'Gains access'):'Loses access'}</p>)}{review.snapshot.recipients_truncated&&<p>First 50 accounts shown; counts include all eligible accounts.</p>}</details>
    <p>Snapshot only. Membership can change. The backend validates permissions again at confirmation; other valid access paths may remain.</p><div className="flex flex-wrap gap-2"><button type="button" className="dk-button dk-primary" disabled={busy||!ready} onClick={save}>Confirm &amp; Save Permissions</button><button type="button" className="dk-button" disabled={busy} onClick={()=>setReview(null)}>Continue editing</button></div></div>:
    <button type="button" className="dk-button dk-primary" disabled={busy||!ready} onClick={preview}>Save / Update Permissions</button>}
   {dirty&&<button type="button" className="dk-button" disabled={busy} onClick={()=>{setDraft(active.map(audience));setReview(null);setReason('');setConfirm(false);setNotice('')}}>Discard changes</button>}
   <button type="button" className="dk-button" disabled={busy} onClick={()=>perform(load)}>Reload saved permissions (discard edits)</button>
   {!compact&&history&&<details><summary className="font-semibold cursor-pointer">Access History ({history.assignments?.length||0})</summary>{history.assignments?.map(a=><div key={a.id} className="dk-assignment-row mt-2"><strong>{audienceLabel(a)} · {a.revoked_at?'Revoked':'Active'}</strong><p className="dk-muted">Granted: {a.granted_at} by account {a.granted_by} · {a.grant_reason}</p>{a.revoked_at&&<p className="dk-muted">Revoked: {a.revoked_at} by account {a.revoked_by} · {a.revoke_reason}</p>}</div>)}{history.truncated&&<p className="dk-note">Only the latest 500 assignment records are shown.</p>}</details>}
  </>}
 </section>
}
