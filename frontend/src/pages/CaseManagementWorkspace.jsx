import React,{useEffect,useRef,useState} from 'react';
import {useLocation,useNavigate,useOutletContext} from 'react-router-dom';
import {Briefcase,Zap} from 'lucide-react';
import CaseManagement from './CaseManagement';
import {caseDeskRequest} from '@/lib/caseDesk.mjs';
import {attachRapidResponse} from '@/lib/rapidResponseRenderer.mjs';
import './rapid-response.css';

const API=import.meta.env.VITE_API_BASE_URL||'';

function RapidWorkspace({access,onCount,goFull}) {
 const root=useRef(null),navigate=useNavigate(),callbacks=useRef({onCount,goFull});
 callbacks.current={onCount,goFull};
 useEffect(()=>{
  if(!access?.id||!root.current)return;
  const ctl=new AbortController();
  const request=(path,method='GET',body=null)=>caseDeskRequest('/rapid'+path,method,body,ctl.signal);
  const download=async(ref,eventId,name)=>{
   const token=localStorage.getItem('bawaslu_access_token');
   if(!token)throw Error('Session unavailable. Please sign in again.');
   const r=await fetch(API+'/api/casework/rapid/issues/'+encodeURIComponent(ref)+'/documents/'+encodeURIComponent(eventId),{headers:{Authorization:'Bearer '+token},signal:ctl.signal,cache:'no-store'});
   if(!r.ok)throw Error('Unable to retrieve the response document.');
   const url=URL.createObjectURL(await r.blob());
   const a=document.createElement('a');a.href=url;a.download=name||'response-document';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  };
  const controller=attachRapidResponse(root.current,{request,download,onFull:()=>callbacks.current.goFull(),onCount:n=>callbacks.current.onCount(n),fullCount:null,onPrepare:s=>{
   if(!s.related)return;
   navigate('/case-management',{state:{caseDeskDraft:{accessId:access.id,origin:s.related,title:s.title,actions:(s.recommendation||'').split('\n').filter(Boolean),location:s.location,cited_count:s.evidence?.length}}});
  }});
  caseDeskRequest('/desk/board','GET',null,ctl.signal).then(d=>controller.setFullCount(d.next_offset==null?d.cases.filter(c=>c.stage!=='RESOLVED').length:null)).catch(()=>{});
  return ()=>{ctl.abort();controller.dispose()};
 },[access?.id,navigate]);
 return <div className="rr-system" ref={root} data-testid="rapid-response-workspace" data-i18n-exempt="true"/>;
}

export default function CaseManagementWorkspace(){
 const {access}=useOutletContext()||{},location=useLocation(),navigate=useNavigate();
 const query=new URLSearchParams(location.search);
 const rapid=query.get('workflow')==='rapid'&&!query.has('case_id')&&!location.state?.caseDeskDraft;
 const [rapidCount,setRapidCount]=useState(null);
 useEffect(()=>{
  if(!access?.id)return;
  setRapidCount(null);
  if(rapid)return;
  const ctl=new AbortController();
  const update=()=>caseDeskRequest('/rapid/count','GET',null,ctl.signal).then(d=>{if(!ctl.signal.aborted)setRapidCount(d.active)}).catch(()=>{});
  update();const timer=setInterval(update,60000);
  return ()=>{ctl.abort();clearInterval(timer)};
 },[access?.id,rapid]);
 const goFull=()=>navigate('/case-management');
 if(rapid)return <RapidWorkspace access={access} onCount={setRapidCount} goFull={goFull}/>;
 return <CaseManagement workflowTabs={count=><div className="rr-tabs rr-framework-tabs" role="group" aria-label="Case handling workflow">
  <button type="button" className="active" aria-pressed="true"><Briefcase size={15}/>Full Investigation <span className="rr-tab-count">{count??'—'}</span></button>
  <button type="button" aria-pressed="false" onClick={()=>navigate('/case-management?workflow=rapid')}><Zap size={15}/>Rapid Response <span className="rr-tab-count">{rapidCount??'—'}</span></button>
 </div>}/>;
}
