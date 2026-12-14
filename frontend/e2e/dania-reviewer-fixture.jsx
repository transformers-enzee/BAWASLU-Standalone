import React from 'react';
import {createRoot} from 'react-dom/client';
import '../src/index.css';
import DANIAReviewer from '../src/pages/DANIAReviewer.jsx';
import DepartmentAdministration from '../src/components/dania/DepartmentAdministration.jsx';
function DepartmentFixture(){
 const [open,setOpen]=React.useState(true);
 const token=localStorage.getItem('bawaslu_access_token')||'';
 async function request(path,t,options={}){
  const r=await fetch('/api/dania-knowledge/reviewer'+path,{...options,headers:{Authorization:'Bearer '+t,...options.headers}});
  if(!r.ok){const e=Error('Request failed');e.status=r.status;throw e}return r;
 }
 return open?<DepartmentAdministration token={token} request={request} onClose={()=>setOpen(false)} onUnauthorized={()=>setOpen(false)} onChanged={()=>{}}/>:null;
}
createRoot(document.getElementById('root')).render(new URLSearchParams(location.search).has('departmentFixture')?<DepartmentFixture/>:<DANIAReviewer/>);
