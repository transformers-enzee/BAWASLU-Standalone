import {electoralWibBounds} from './electoralWib.mjs';

export const ELECTORAL_STANDARD_PERIODS = ['7d','30d','90d','all'];

// Freeze all WIB date bounds at the start of a batch. The existing summary
// and generation endpoints remain the sole authority for each exact selection.
export function electoralGenerationSelections({period,params,now=new Date()}){
 const {date_from,date_to,...scope}=params;
 if(period==='custom')return [{period,params:{...scope,date_from,date_to}}];
 return ELECTORAL_STANDARD_PERIODS.map(key=>({period:key,params:{...scope,...electoralWibBounds(key,'','',now)}}));
}

// Serial requests respect the existing database-wide generation lease and
// per-provider-call budget. Current and empty selections never spend quota.
// Read fresh signatures for every period; do not copy evidence or AI output
// between windows. A failed period does not discard completed cache entries.
export async function generateElectoralPeriods({period,params,testRefresh=false,now,read,generate,onProgress=()=>{},signal}){
 const selections=electoralGenerationSelections({period,params,now});
 const results=[];
 let permissionFailure=null;
 for(const [index,selection] of selections.entries()){
  if(signal?.aborted)break;
  const key=selection.period;
  onProgress({period:key,index,total:selections.length});
  if(permissionFailure){
   results.push({period:key,...permissionFailure});
   continue;
  }
  try{
   const summary=await read(selection.params,signal);
   if(signal?.aborted)break;
   const ai=summary?.operations?.ai_briefing;
   if(summary?.complete!==true||!ai)throw {code:'SELECTION_UNAVAILABLE'};
   if(!ai.can_generate)throw {status:403,code:'FORBIDDEN'};
   if(!ai.enabled)throw {code:ai.status||'DISABLED'};
   const refresh=key===period&&testRefresh&&ai.status==='CURRENT'&&ai.test_refresh?.status==='READY';
   if(ai.status==='NO_DATA'){
    results.push({period:key,status:'NO_DATA'});
   }else if(ai.status==='CURRENT'&&!refresh){
    results.push({period:key,status:'CURRENT'});
   }else{
    if(!refresh&&!['READY','UPDATED_DATA'].includes(ai.status))throw {code:ai.status||'SELECTION_UNAVAILABLE'};
    if(!ai.signature)throw {code:'SELECTION_UNAVAILABLE'};
    const body={date_from:selection.params.date_from||null,date_to:selection.params.date_to||null,
     topic:selection.params.topic||'',region:selection.params.region||'',signature:ai.signature,test_refresh:!!refresh};
    const response=await generate(body,signal);
    if(signal?.aborted)break;
    if(!['GENERATED','CURRENT'].includes(response?.status))throw {code:'OUTPUT_UNAVAILABLE'};
    results.push({period:key,status:response.status});
   }
  }catch(error){
   if(signal?.aborted)break;
   const failure={status:'FAILED',httpStatus:error?.status||0,code:error?.data?.detail?.code||error?.code};
   results.push({period:key,...failure});
   if([401,403].includes(failure.httpStatus))permissionFailure=failure;
  }
 }
 return results;
}
