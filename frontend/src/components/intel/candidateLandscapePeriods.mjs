// Report selection always uses the full reporting scope, not the last response.
export const LANDSCAPE_PERIODS=Object.freeze([7,14,30,90]);
export const landscapeScopeKey=({period_days,jurisdiction,tier})=>[period_days,jurisdiction,tier].join('|');
export const LANDSCAPE_LOADING=Object.freeze({status:'loading'});
export const landscapeResultFor=(results,scope)=>results[landscapeScopeKey(scope)]||LANDSCAPE_LOADING;

// Fetches only saved, already-authorized reports. Generating a report remains
// an explicit per-period action on its existing screen, never a filter side effect.
export async function readLandscapePeriods(scope,read,onResult=()=>{}){
 const outcomes=[];
 for(const period_days of LANDSCAPE_PERIODS){
  const target={...scope,period_days};
  try{
   const result=await read(target);
   const ready=result?.status==='ready'&&result.report;
   outcomes.push({period_days,status:ready?'ready':result?.status||'missing'});
   onResult(target,result||{status:'missing'});
  }catch(error){
   outcomes.push({period_days,status:'error'});
  }
 }
 return outcomes;
}
