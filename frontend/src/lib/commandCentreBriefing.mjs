// Deterministic interpretation of the authorized reviewed-summary contract.
export const ranked=(obj)=>Object.entries(obj||{}).filter(([,n])=>Number.isFinite(n)&&n>0).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
export const leaders=(obj)=>{const r=ranked(obj);return r.filter(x=>x[1]===r[0]?.[1]);};
export const share=(n,total)=>Number.isFinite(total)&&total>0?Math.round(n/total*100):null;
export function briefingFacts(current,operations){
 if(!current||!Number.isFinite(current.eligible_cases)||current.eligible_cases<0)return null;
 const total=current.eligible_cases;
 return {total,regions:ranked(current.provinces),regionalLeaders:leaders(current.provinces),
  days:ranked(current.daily),peakDays:leaders(current.daily),
  sentiments:ranked(current.sentiments),sentimentLeaders:leaders(current.sentiments),
  platforms:ranked(current.platforms),platformLeaders:leaders(current.platforms),
  negative:current.sentiments?.NEGATIVE,operations};
}
