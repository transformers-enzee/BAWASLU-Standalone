const API = import.meta.env.VITE_API_BASE_URL || '';
const TOKEN_KEY = 'bawaslu_access_token';
// Bounded per-tab RAM cache: never localStorage, never shared across users.
const inboxReadCache=new Map();
let lastReadToken=null;
export function invalidateInboxCache(){inboxReadCache.clear();}
function cachedInboxRead(payload){
  const current=token();
  if(lastReadToken!==current){invalidateInboxCache();lastReadToken=current;}
  const data=payload.data||{};
  const key=JSON.stringify([current,data.campaign_id||'',data.result_id||'',data.paged===true,data.cursor||'',data.page_size||'',data.include_totals===true,data.province_filter||'']);
  const now=Date.now();
  const cached=inboxReadCache.get(key);
  if(cached&&cached.expires>now)return cached.promise;
  inboxReadCache.delete(key);
  const pending=request('/api/functions/socialListening',{method:'POST',body:JSON.stringify(payload)})
    .catch(error=>{if(inboxReadCache.get(key)?.promise===pending)inboxReadCache.delete(key);throw error;});
  inboxReadCache.set(key,{expires:now+45000,promise:pending});
  if(inboxReadCache.size>24)inboxReadCache.delete(inboxReadCache.keys().next().value);
  return pending;
}

function token(){ if(window.__BAWASLU_LIVE_DEMO__)return sessionStorage.getItem('bawaslu_live_demo_token')||''; return window.__BAWASLU_DEMO_REPLICA__ ? '' : (window.localStorage.getItem(TOKEN_KEY) || ''); }
function apiError(status, data){
  const e = new Error(data?.detail || data?.error || `Request failed (${status})`);
  e.status = status; e.data = data; e.response = { status, data: { error: data?.detail || data?.error || e.message } };
  return e;
}
async function request(path, options={}){
  const headers = {...(options.headers||{})};
  if (token()) headers.Authorization = `Bearer ${token()}`;
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const r = await fetch(`${API}${path}`, {...options, headers});
  let data={}; try{ data=await r.json(); }catch{}
  if(!r.ok) throw apiError(r.status,data);
  return data;
}

export const base44 = {
  monitoring:{overview:(period='1d',scope='all')=>request('/api/monitoring/overview?'+new URLSearchParams({period,scope}),{cache:'no-store'})},
  radar:{
    dashboard:()=>request('/api/smart-radar/dashboard'),
    issueDistribution:()=>request('/api/smart-radar/issue-distribution')
  },
  app:{ getPublicSettings:()=>request('/api/public-settings') },
  stagingDemoFeedback:{
    submit:payload=>request('/api/demo/feedback',{method:'POST',body:JSON.stringify(payload)}),
    admin:filters=>request('/api/admin/demo-feedback?'+new URLSearchParams(Object.entries(filters).filter(([,value])=>value!=='')),{cache:'no-store'}),
    review:id=>request('/api/admin/demo-feedback/'+encodeURIComponent(id)+'/review',{method:'POST'}),
    async export(filters){
      const response=await fetch(API+'/api/admin/demo-feedback/export.csv?'+new URLSearchParams(Object.entries(filters).filter(([,value])=>value!=='')),{headers:{Authorization:'Bearer '+token()},cache:'no-store'});
      if(!response.ok)throw new Error('Export failed');
      const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=url;link.download='demo-feedback.csv';document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    },
  },
  demoFeedback:{admin:()=>request('/api/demo-feedback/admin'),remove:(id)=>request('/api/demo-feedback/admin/'+encodeURIComponent(id),{method:'DELETE'})},
  auth:{
    me:()=>request('/api/auth/me'),
    async loginViaEmailPassword(email,password){ const r=await request('/api/auth/login',{method:'POST',body:JSON.stringify({email,password})}); window.localStorage.setItem(TOKEN_KEY,r.access_token);invalidateInboxCache();return r; },
    async register({email,password}){ sessionStorage.setItem('bawaslu_pending_email',email); sessionStorage.setItem('bawaslu_pending_password',password); return request('/api/auth/register',{method:'POST',body:JSON.stringify({email,password})}); },
    async verifyOtp({email}){ const password=sessionStorage.getItem('bawaslu_pending_password')||''; const r=await request('/api/auth/login',{method:'POST',body:JSON.stringify({email,password})}); window.localStorage.setItem(TOKEN_KEY,r.access_token); sessionStorage.removeItem('bawaslu_pending_password'); return r; },
    resendOtp:async()=>({ok:true}),
    setToken:(v)=>{invalidateInboxCache();window.localStorage.setItem(TOKEN_KEY,v);},
    async logout(redirect){ if(window.__BAWASLU_LIVE_DEMO__){sessionStorage.removeItem('bawaslu_live_demo_token');invalidateInboxCache();window.location.href='/demo';return;} try{await request('/api/auth/logout',{method:'POST'});}catch{} window.localStorage.removeItem(TOKEN_KEY);invalidateInboxCache(); if(redirect) window.location.href='/login'; },
    redirectToLogin:(returnTo='/')=>{ window.location.href=`/login?returnTo=${encodeURIComponent(returnTo)}`; },
    loginWithProvider:()=>{ throw new Error('Google login is not configured in standalone v0.1. Use email/password.'); },
    resetPasswordRequest:async()=>{ throw new Error('Password reset email is not configured in standalone v0.1. Contact an administrator.'); },
    resetPassword:async()=>{ throw new Error('Password reset is not configured in standalone v0.1. Contact an administrator.'); },
  },
  externalImport:{
    async downloadCampaign(campaignId){
      const token=window.localStorage.getItem(TOKEN_KEY)||'';
      const response=await fetch(API+'/api/social-listening/campaign/'+encodeURIComponent(campaignId)+'/export.csv',{headers:{Authorization:'Bearer '+token}});
      if(!response.ok)throw apiError(response.status,await response.json().catch(()=>({})));
      const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');
      a.href=url;a.download='bawaslu_campaign_'+campaignId+'_all_captured_posts.csv';document.body.appendChild(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(url),30000);
    },
    async repairMetrics(campaignId){return request('/api/social-listening/campaign/'+encodeURIComponent(campaignId)+'/repair-external-metrics',{method:'POST'});},
    async start(campaignId,file){
      const form=new FormData();form.append('file',file);
      return request('/api/social-listening/external-import/start?campaign_id='+encodeURIComponent(campaignId),{method:'POST',body:form});
    },
    async status(runId){return request('/api/social-listening/external-import/status/'+encodeURIComponent(runId));},
    async preview(campaignId,file){
      const form=new FormData();form.append('file',file);
      return request('/api/social-listening/external-import/preview?campaign_id='+encodeURIComponent(campaignId),{method:'POST',body:form});
    }
  },
  inboxHumanReview:{
    commandCentreSummary:(params,signal)=>request('/api/inbox/human-review/command-centre/summary?'+new URLSearchParams(params),{cache:'no-store',signal}),
    generateBawasluBriefing:(body,signal)=>request('/api/inbox/human-review/command-centre/bawaslu-briefing',{method:'POST',body:JSON.stringify(body),signal}),
    generateElectoralBriefing:(body,signal)=>request('/api/inbox/human-review/command-centre/electoral-briefing',{method:'POST',body:JSON.stringify(body),signal}),
    classifyBawasluTopics:(body,signal)=>request('/api/inbox/human-review/command-centre/bawaslu-topic-classification',{method:'POST',body:JSON.stringify(body),signal}),
    generateCommandCentreBriefing:(body,signal)=>request('/api/inbox/human-review/command-centre/semantic-briefing',{method:'POST',body:JSON.stringify(body),signal}),
    campaigns:()=>request('/api/inbox/human-review/campaigns',{cache:'no-store'}),
    pilotReadiness:campaignId=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/pilot-readiness',{cache:'no-store'}),
    gate2Readiness:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/gate2-readiness',{cache:'no-store'}),
    sourceFeedback:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/feedback',{cache:'no-store'}),
    campaignFeedback:(campaignId,{cursor=null,limit=20}={})=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/feedback?'+new URLSearchParams({limit:String(limit),...(cursor?{cursor:String(cursor)}:{})}),{cache:'no-store'}),
    triageFeedback:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/feedback/triage',{method:'POST',body:JSON.stringify(data)}),
    sample:campaignId=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/sample',{cache:'no-store'}),
    queue:(campaignId,{cursor=null,category='all',reviewStatus='all',focus='all',pageSize=40,decisionStatus='all',includeCounts=true}={})=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/queue?'+new URLSearchParams({page_size:String(pageSize),category,review_status:reviewStatus,focus,decision_status:decisionStatus,include_counts:String(includeCounts),...(cursor?{cursor:String(cursor)}:{})}),{cache:'no-store'}),
    queueAll:({cursor=null,category='all',reviewStatus='all',focus='all',pageSize=40,decisionStatus='all',includeCounts=true}={})=>request('/api/inbox/human-review/projects/queue?'+new URLSearchParams({page_size:String(pageSize),category,review_status:reviewStatus,focus,decision_status:decisionStatus,include_counts:String(includeCounts),...(cursor?{cursor:String(cursor)}:{})}),{cache:'no-store'}),
    source:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId),{cache:'no-store'}),
    caseAuditEvents:(campaignId,resultId,page=1)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/audit-events?page='+encodeURIComponent(page),{cache:'no-store'}),
    officerDecision:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/officer-decision',{cache:'no-store'}),
    saveOfficerDecision:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/officer-decision',{method:'POST',body:JSON.stringify(data)}),
    history:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/history',{cache:'no-store'}),
    correct:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/corrections',{method:'POST',body:JSON.stringify(data)}),
    restore:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/restore',{method:'POST',body:JSON.stringify(data)}),
    decide:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/decision',{method:'POST',body:JSON.stringify(data)}),
    fullReview:(campaignId,resultId)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/full-review',{cache:'no-store'}),
    saveFullReview:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/full-review',{method:'POST',body:JSON.stringify(data)}),
    secondFullReview:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/full-review/secondary',{method:'POST',body:JSON.stringify(data)}),
    reportDataError:(campaignId,resultId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/source/'+encodeURIComponent(resultId)+'/source-error',{method:'POST',body:JSON.stringify(data)}),
    manualIntake:campaignId=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/manual-intake',{cache:'no-store'}),
    addManualIntake:(campaignId,data)=>request('/api/inbox/human-review/campaign/'+encodeURIComponent(campaignId)+'/manual-intake',{method:'POST',body:JSON.stringify(data)}),
  },
  governance:{
    readiness:()=>request('/api/governance/readiness',{cache:'no-store'}),
    qaCampaigns:()=>request('/api/governance/qa/campaigns',{cache:'no-store'}),
    qaSummary:campaignId=>request('/api/governance/qa/campaign/'+encodeURIComponent(campaignId)+'/summary',{cache:'no-store'}),
  },
  bannerAssets:{
    list:()=>request('/api/banner-assets'),
    async upload(kind,id,file){const data=new FormData();data.append('file',file);
      return request('/api/banner-assets/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id),{method:'POST',body:data});},
    importUrl:(kind,id,url)=>request('/api/banner-assets/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id)+'/import-url',{method:'POST',body:JSON.stringify({url})}),
    remove:(kind,id)=>request('/api/banner-assets/'+encodeURIComponent(kind)+'/'+encodeURIComponent(id),{method:'DELETE'})
  },
  relevanceGates:{
    list:()=>request('/api/relevance-gates'),
    create:data=>request('/api/relevance-gates',{method:'POST',body:JSON.stringify(data)}),
    update:(id,data)=>request('/api/relevance-gates/'+id,{method:'PUT',body:JSON.stringify(data)}),
    remove:id=>request('/api/relevance-gates/'+id,{method:'DELETE'})
  },
  functions:{
    async invoke(name,payload={}){
      const path = ['intelligence','registry'].includes(name) ? `/api/functions/${name}` : `/api/functions/${name}`;
      const inbox=name==='socialListening'&&payload.action==='campaignIntelligenceInbox';
      // A read-only Inbox call is the only cached POST. Every mutation
      // invalidates cached Inbox evidence before reaching Supabase.
      if(name==='socialListening'&&!inbox)invalidateInboxCache();
      const data = inbox?await cachedInboxRead(payload):
        await request(path,{method:'POST',body:JSON.stringify(payload)});
      return {data};
    }
  },
  integrations:{ Core:{
    async UploadPrivateFile({file}){ const form=new FormData(); form.append('file',file); return request('/api/upload',{method:'POST',body:form}); }
  }}
};
