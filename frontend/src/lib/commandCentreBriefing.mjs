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

// Multi-label composition: denominator is assignments, never unique records.
export function topicComposition(topics){
 const rows=ranked(topics),total=rows.reduce((n,[,v])=>n+v,0);
 return {rows,total};
}
export function mergeAuditPage(acc,page){
 if(!page||page.scope!=='AUTHORIZED_ACTIVE_CAMPAIGN_SOURCE_PAIRS_IN_PERIOD'||!page.reconciled)throw Error('AUDIT_PAGE_INVALID');
 const merge=(a,b)=>{const out={...a};for(const [k,v] of Object.entries(b||{})){if(!Number.isSafeInteger(v)||v<0)throw Error('AUDIT_COUNT_INVALID');out[k]=(Object.hasOwn(out,k)?out[k]:0)+v}return out};
 const campaigns=new Map((acc?.campaigns||[]).map(c=>[c.id,c]));
 for(const c of page.campaigns||[]){const previous=campaigns.get(c.id);campaigns.set(c.id,{id:c.id,name:c.name,dispositions:merge(previous?.dispositions,c.dispositions)})}
 const counts=merge(acc?.counts,page.counts),dispositions=merge(acc?.dispositions,page.dispositions);
 return {scope:page.scope,counts,dispositions,campaigns:[...campaigns.values()],
  reconciled:Object.values(dispositions).reduce((a,b)=>a+b,0)===(counts.authorized_period_pairs||0),
  scanned:(acc?.scanned||0)+(page.page_pairs_scanned||0)};
}
