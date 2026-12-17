// Report selection always uses the full reporting scope, not the last response.
export const LANDSCAPE_PERIODS=Object.freeze([7,14,30,90]);
export const landscapeScopeKey=({period_days,jurisdiction,tier})=>[period_days,jurisdiction,tier].join('|');
export const LANDSCAPE_LOADING=Object.freeze({status:'loading'});
export const landscapeResultFor=(results,scope)=>results[landscapeScopeKey(scope)]||LANDSCAPE_LOADING;

// Generate each reporting window separately; never reuse a final report across
// different time ranges. Start with the currently selected period. Sequential
// requests avoid four simultaneous provider jobs and allow partial completion.
export function landscapeGenerationTargets(scope,periods=LANDSCAPE_PERIODS){
 const ordered=[scope.period_days,...LANDSCAPE_PERIODS];
 return [...new Set(ordered)].filter(days=>LANDSCAPE_PERIODS.includes(days)&&periods.includes(days))
  .map(period_days=>({...scope,period_days}));
}
export function matchingLandscapeReport(result,target){
 if(result?.status!=='ready'||!result.report)return false;
 const returned=result.report.scope;
 // Older saved reports may not include scope metadata; the server still stores
 // and retrieves them by scope. If metadata exists it must agree exactly.
 return !returned||['period_days','jurisdiction','tier'].every(key=>returned[key]===undefined||returned[key]===target[key]);
}
export async function generateLandscapePeriods(targets,generate,{onProgress=()=>{},onResult=()=>{},onError=()=>{}}={}){
 const outcomes=[];
 for(const target of targets){
  const done=outcomes.length;
  onProgress({done,total:targets.length,period:target.period_days});
  try{
   const result=await generate(target);
   if(!matchingLandscapeReport(result,target))throw Error('Incomplete or mismatched Candidate Intelligence report');
   outcomes.push({period:target.period_days,status:'ready'});
   onResult(target,result);
  }catch(error){
   outcomes.push({period:target.period_days,status:'error',error});
   onError(target,error);
  }
 }
 onProgress({done:outcomes.length,total:targets.length,period:null});
 return outcomes;
}
