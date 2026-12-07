import {useEffect,useRef,useState} from 'react';
const labels={OWNER:'Original uploader',USER:'Specific user',REGION:'Region',DEPARTMENT:'Department',ALL_USERS:'Organization-wide'};
export default function EffectiveDocumentAccess({document:doc,token,request,onClose,onUnauthorized}){
 const [data,setData]=useState(null),[query,setQuery]=useState(''),[searched,setSearched]=useState(''),[busy,setBusy]=useState(true),[error,setError]=useState('');
 const generation=useRef(0),alive=useRef(false);
 async function load(q='',offset=0){
  const g=++generation.current;setBusy(true);setError('');setData(null);
  const valid=()=>alive.current&&g===generation.current&&localStorage.getItem('bawaslu_access_token')===token;
  try{
   const path='/documents/'+encodeURIComponent(doc.version_id)+'/assignments/effective?'+new URLSearchParams({q,offset:String(offset)});
   const result=await(await request(path,token)).json();
   if(valid()){setData(result);setSearched(q)}
  }catch(err){if(valid()){if(err.status===401||err.status===403)onUnauthorized(err);else setError(err.message)}}
  finally{if(valid())setBusy(false)}
 }
 useEffect(()=>{alive.current=true;load();return()=>{alive.current=false;generation.current++}},[doc.version_id,token]);
 return <section className="dk-access-panel w-full space-y-3" aria-label="Effective document access">
  <div className="flex justify-between items-start gap-2"><div><h3>Who has access?</h3><p className="dk-muted">{doc.title}</p></div><button type="button" className="dk-button" onClick={onClose}>Close effective access</button></div>
  <p className="dk-muted">Current ordinary document access only. Reviewer authority is not a distribution grant. Membership, approval and access can change; refresh for the latest snapshot.</p>
  <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();load(query.trim())}}><input aria-label="Search authorized accounts" maxLength={200} value={query} onChange={e=>setQuery(e.target.value)} placeholder="Name or account ID"/><button type="submit" className="dk-button" disabled={busy}>Search accounts</button><button type="button" className="dk-button" disabled={busy} onClick={()=>load(searched,data?.offset||0)}>Refresh access</button></form>
  {error&&<p className="dk-error" role="alert">{error}</p>}{busy&&<p role="status">Checking effective access…</p>}
  {data&&<><p><strong>{data.total} authorized accounts</strong> · {data.matching} matching search</p>
   {data.accounts.length===0&&<p className="dk-muted">No authorized accounts match this search.</p>}
   {data.accounts.map(a=><div className="dk-assignment-row space-y-1" key={a.user_id}><strong>{a.name} · Account {a.user_id}</strong><p className="dk-muted">{a.nation?'Nationwide':[a.province_name,a.district_name].filter(Boolean).join(' / ')||'Jurisdiction unspecified'}</p>
    <div className="flex flex-wrap gap-2">{a.access_paths.map(p=><span className="rounded border px-2 py-1 text-xs" key={p}>{labels[p]||p}</span>)}</div><p className="dk-muted">{a.ai_eligible?'Document eligible for AI retrieval (subject to assistant availability)':'Document access only · AI retrieval not eligible'}</p></div>)}
   {(data.offset>0||data.has_more)&&<div className="flex gap-2"><button className="dk-button" disabled={busy||data.offset===0} onClick={()=>load(searched,Math.max(0,data.offset-50))}>Previous accounts</button><button className="dk-button" disabled={busy||!data.has_more} onClick={()=>load(searched,data.offset+50)}>Next accounts</button></div>}
  </>}
 </section>
}
