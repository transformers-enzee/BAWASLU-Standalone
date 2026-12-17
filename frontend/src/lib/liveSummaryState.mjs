// No persistent or cross-account cache. Retain only the last successful
// response of the same mounted, authorized selection during a refresh.
export function liveSummaryScopeKey(access,params){
 return params&&access?.id?JSON.stringify([access.id,access.role,access.status,access.geographic_scope,access.province_code,access.province,access.regency_city_code,access.regency_city,access.permissions,params]):null;
}
export function liveSummaryRequestKey(scopeKey,reload){
 return scopeKey?JSON.stringify([scopeKey,reload]):null;
}
export function liveSummaryState(scopeKey,requestKey,response,retainOnRefresh=false){
 if(!scopeKey)return {state:'idle'};
 if(response?.scopeKey===scopeKey&&response.key===requestKey){
  return response.error?{state:'error',reason:response.error,loadedAt:response.loadedAt,settledReload:response.reload}:{state:'ready',data:response.data,refreshing:false,loadedAt:response.loadedAt,settledReload:response.reload};
 }
 if(retainOnRefresh&&response?.scopeKey===scopeKey&&response.data&&!response.error){
  return {state:'ready',data:response.data,refreshing:true,loadedAt:response.loadedAt,settledReload:response.reload};
 }
 return {state:'loading'};
}
// Avoid duplicate expensive scans for a brief tab switch. A long absence or
// an expired availability timer still revalidates, never calls the AI provider.
export function shouldRefreshOnReturn({hiddenAt,now,loading,refreshing,error,retryDueAt,minAwayMs=60000}){
 if(loading||refreshing)return false;
 if(retryDueAt&&now>=retryDueAt)return true;
 if(error)return true;
 return Number.isFinite(hiddenAt)&&now-hiddenAt>=minAwayMs;
}
