// Actual authorized casework state. No fictional records or stored client cases.
const API=import.meta.env?.VITE_API_BASE_URL||'';
export const CASE_STAGES={
 DRAFT:['Draft','Draf','gray'],ASSIGNED:['Awaiting acceptance','Menunggu penerimaan','blue'],
 INVESTIGATING:['In investigation','Dalam investigasi','blue'],INFORMATION:['Awaiting information','Menunggu informasi','amber'],
 SUBMITTED:['Pending approval','Menunggu persetujuan','purple'],REVISION:['Revision required','Perlu revisi','red'],
 APPROVED:['Ready for resolution','Siap diselesaikan','teal'],RESOLVED:['Resolved','Selesai','green']
};
export const CASE_LANES=[
 ['DRAFT',['DRAFT','ASSIGNED']],['INVESTIGATING',['INVESTIGATING','INFORMATION','REVISION']],
 ['SUBMITTED',['SUBMITTED','APPROVED']],['RESOLVED',['RESOLVED']]
];
export function caseLanes(coordinator){return CASE_LANES.map(([name,stages])=>[!coordinator&&name==='DRAFT'?'ASSIGNED':name,stages]);}
export function caseBadge(c,coordinator){
 if(c.stage==='DRAFT')return c.returned?['Returned','Dikembalikan','amber']:['Incomplete','Belum lengkap','gray'];
 if(c.stage==='SUBMITTED'&&coordinator)return ['Approval required','Perlu persetujuan','purple'];
 return CASE_STAGES[c.stage]||[c.stage,c.stage,'gray'];
}
export const canCoordinate=access=>['National Administrator','Province Administrator','Provincial Administrator','Administrator'].includes(access?.role||access?.access_role)&&!!access?.permissions?.add_intelligence&&!!access?.permissions?.human_validation;
export const STAGE_ACTIONS={
 DRAFT:[['ASSIGNED','SEND']],ASSIGNED:[['INVESTIGATING','ACCEPT'],['DRAFT','RETURN']],
 INVESTIGATING:[['SUBMITTED','REPORT'],['INFORMATION','REQUEST_INFO']],INFORMATION:[['INVESTIGATING','RESPOND']],
 REVISION:[['SUBMITTED','REPORT'],['INFORMATION','REQUEST_INFO']],SUBMITTED:[['RESOLVED','APPROVE'],['REVISION','REVISION']],
 APPROVED:[['RESOLVED','RESOLVE']],RESOLVED:[['ASSIGNED','REOPEN']]
};
export const PRIORITIES=['No priority','Urgent'];
export const exactOriginMatch=(ref,domain,card)=>!!ref&&ref.domain===domain&&ref.title_en===card?.title?.en&&
 JSON.stringify([...new Set(ref.evidence_ids||[])].sort())===JSON.stringify([...new Set(card?.evidence_ids||[])].sort());
export function wibDay(now=new Date()){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Jakarta',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(now);
 return ['year','month','day'].map(k=>parts.find(p=>p.type===k)?.value).join('-');
}
export function displayDate(value,language='en'){
 if(!value)return '—';
 const d=new Date(value.length===10?value+'T00:00:00+07:00':/Z$|[+-]\d\d:\d\d$/.test(value)?value:value+'Z');
 return Number.isFinite(d.getTime())?d.toLocaleDateString(language==='id'?'id-ID':'en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Jakarta'}):'—';
}
export async function caseDeskRequest(path,method='GET',body=null,signal){
 if(window.__BAWASLU_DEMO_REPLICA__)throw Error('Live Case Management is unavailable in the training demo.');
 const token=window.localStorage.getItem('bawaslu_access_token')||'';
 if(!token)throw Error('Session unavailable. Please sign in again.');
 const r=await fetch(API+'/api/casework'+path,{method,cache:'no-store',signal,headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
 const data=await r.json().catch(()=>({}));
 if(!r.ok)throw Object.assign(Error(typeof data.detail==='string'?data.detail:Array.isArray(data.detail)?data.detail.map(e=>e.msg).join('; '):'Case Management request failed ('+r.status+')'),{status:r.status});
 return data;
}
export function eligibleOfficers(options,scope,province,review=false){
 return (options?.officers||[]).filter(o=>o.scope===scope&&(scope==='NATIONAL'||o.province===province)&&(review?o.can_approve:o.can_receive));
}
// Navigation state is only a draft. The server revalidates current signature,
// card index, scope, review completeness, and selected evidence on save.
export function makeDeskHandoff({domain,accessId,card,index,signature,selection,rows,language}){
 const l=language==='id'?'id':'en';
 if(!card||index<0||!signature||!rows?.length)return null;
 return {accessId,origin:{domain,signature,card_index:index,date_from:selection?.date_from||null,date_to:selection?.date_to||null,region:selection?.region||'',topic:selection?.topic||''},title:card.title?.[l]||'',actions:(card.actions||[]).map(a=>a[l]).filter(Boolean),
   sources:rows.map(r=>({key:r.campaign_id+':'+r.result_id,title:r.campaign_name||'',excerpt:r.excerpt||'',province:r.province||'',verified_province:r.province||'',platform:r.platform||'',published_at:r.published_at||'',source_url:r.source_url||''}))};
}

export async function filePayload(file){
 if(!file)return {};
 if(file.size>5*1024*1024)throw Error('Document limit is 5 MB.');
 const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file)});
 return {document_name:file.name,document_data:data};
}
export async function downloadCaseDocument(caseId,doc){
 const token=localStorage.getItem('bawaslu_access_token')||'';
 const r=await fetch(API+'/api/casework/desk/cases/'+caseId+'/documents/'+doc.id,{headers:{Authorization:'Bearer '+token},cache:'no-store'});
 if(!r.ok)throw Error('Document unavailable');
 const url=URL.createObjectURL(await r.blob()),a=document.createElement('a');a.href=url;a.download=doc.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
