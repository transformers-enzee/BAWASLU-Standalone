import React,{useEffect,useState} from 'react';
import {LogIn,Lock,Mail} from 'lucide-react';

export const DEMO_TOKEN_KEY='bawaslu_live_demo_token';

export default function LiveDemoRoot(){
 const [App,setApp]=useState(null),[checking,setChecking]=useState(true);
 const [email,setEmail]=useState('demo@bawaslu.id'),[password,setPassword]=useState('');
 const [error,setError]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{
  let active=true;
  const token=sessionStorage.getItem(DEMO_TOKEN_KEY);
  if(!token){setChecking(false);return}
  const original=window.fetch.bind(window);
  original('/api/auth/me',{headers:{Authorization:'Bearer '+token},cache:'no-store'})
   .then(async r=>{
    if(!r.ok)throw Error('Please sign in again.');
    const user=await r.json();
    if(user.email!=='demo@bawaslu.id'||String(user.id)!=='-2026')throw Error('Invalid demo session.');
    if(!active)return;
    window.__BAWASLU_LIVE_DEMO__=true;
    // Existing pages use several API helpers. Every same-origin API call must
    // carry the dedicated demo token, never a saved operational access token.
    window.fetch=async(input,init={})=>{
     const url=new URL(typeof input==='string'?input:input instanceof URL?input.href:input.url,location.href);
     if(url.origin!==location.origin)return new Response(JSON.stringify({detail:'External requests disabled in demo'}),{status:403});
     if(!url.pathname.startsWith('/api/'))return original(input,init);
     const headers=new Headers(init.headers||(input instanceof Request?input.headers:undefined));
     headers.set('Authorization','Bearer '+token);
     const result=await original(input,{...init,headers,cache:'no-store'});
     if(result.status===401){sessionStorage.removeItem(DEMO_TOKEN_KEY);location.reload();}
     return result;
    };
    const xhrOpen=XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open=function(method,url,...rest){
     const target=new URL(String(url),location.href);
     if(target.origin!==location.origin||target.pathname.startsWith('/api/')||!['GET','HEAD'].includes(String(method).toUpperCase()))throw Error('XHR is disabled for demo API requests');
     return xhrOpen.call(this,method,url,...rest);
    };
    try{if(navigator.sendBeacon)navigator.sendBeacon=()=>false}catch(_){}
    const mod=await import('@/App.jsx');if(active)setApp(()=>mod.default);
   }).catch(e=>{sessionStorage.removeItem(DEMO_TOKEN_KEY);if(active)setError(e.message)})
   .finally(()=>{if(active)setChecking(false)});
  return ()=>{active=false};
 },[]);
 async function submit(e){
  e.preventDefault();setError('');setBusy(true);
  try{
   const r=await fetch('/api/demo/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email,password}),cache:'no-store'});
   const data=await r.json();
   if(!r.ok||!data.access_token)throw Error(data.detail||'Unable to sign in.');
   sessionStorage.setItem(DEMO_TOKEN_KEY,data.access_token);
   location.reload();
  }catch(e){setError(e.message);setPassword('')}
  finally{setBusy(false)}
 }
 if(App)return <App/>;
 if(checking)return <div className="min-h-screen grid place-items-center text-sm text-slate-600">Loading demo…</div>;
 return <main className="min-h-screen grid place-items-center bg-[#f7f5f2] p-5">
  <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
   <img src="/bawaslu-emblem.svg" alt="BAWASLU" className="mx-auto mb-5 h-16 w-16 object-contain"/>
   <h1 className="text-center font-bold text-2xl text-[#801b24]">SmartRadar Demo</h1>
   <p className="text-center text-sm text-slate-600 mt-2">Sign in to explore the read-only staging showcase.</p>
   <form onSubmit={submit} className="space-y-4 mt-7">
    <label className="block text-sm font-semibold">Email <div className="relative mt-1"><Mail size={16} className="absolute left-3 top-3.5 text-slate-400"/><input type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)} required className="intel-input w-full pl-9" /></div></label>
    <label className="block text-sm font-semibold">Password <div className="relative mt-1"><Lock size={16} className="absolute left-3 top-3.5 text-slate-400"/><input type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} required className="intel-input w-full pl-9" /></div></label>
    {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
    <button type="submit" className="w-full flex items-center justify-center gap-2 rounded-lg bg-[#801b24] px-4 py-3 font-semibold text-white disabled:opacity-60" disabled={busy}><LogIn size={17}/>{busy?'Signing in…':'Sign in'}</button>
   </form>
  </section>
 </main>;
}
