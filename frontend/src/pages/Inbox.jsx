import { useEffect, useMemo, useRef, useState } from 'react';
import TranslatedIntelligenceText from '@/components/intel/TranslatedIntelligenceText';
import SentimentCorrection from '@/components/intel/SentimentCorrection';
import Casework from '@/pages/Casework';
import {ClipboardList,FileText, X, UserRoundCheck} from 'lucide-react';
import { SlidersHorizontal } from 'lucide-react';
import { base44 } from '@/api/base44Client';
import { useIntel, useRegistry } from '@/components/intel/useIntel';
import IntelligenceTable from '@/components/intel/IntelligenceTable';
import { PRIORITIES, Notice } from '@/components/intel/Fields';
import { useLanguage } from '@/lib/LanguageContext';
import { deduplicateInboxEvidence } from '@/lib/inboxExactDedup';
import InboxHumanReview from '@/components/intel/InboxHumanReview';
import {Navigate,useLocation} from 'react-router-dom';

const platformLabel=value=>({youtube:'YouTube',instagram:'Instagram',tiktok:'TikTok',facebook:'Facebook',threads:'Threads',x:'X',twitter:'X',reddit:'Reddit',linkedin:'LinkedIn'}[String(value||'').toLowerCase()]||String(value||'Unknown'));
const safeOriginalUrl=value=>{try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)?url.href:null}catch{return null}};

const needsOfficerReview=item=>Boolean(item.is_flagged??((item.potential_issues||[]).length>0))&&!['FLAG_CONFIRMED','FLAG_DISMISSED'].includes(String(item.flag_review_status||'').toUpperCase());

function SocialEvidenceInbox({onOpenCasework}){
 const {language}=useLanguage();
 const deepLink=new URLSearchParams(window.location.search);
 const requestedCampaign=deepLink.get('campaign_id')||'';
 const requestedPost=deepLink.get('result_id')||'';
 const [processingSummary,setProcessingSummary]=useState(null);
 const [summaryReadiness,setSummaryReadiness]=useState(null),[summaryBusy,setSummaryBusy]=useState(false),[summaryError,setSummaryError]=useState('');
 const [qaHistory,setQAHistory]=useState(null),[qaBusy,setQABusy]=useState(false),[qaError,setQAError]=useState('');
 const [acceptance,setAcceptance]=useState(null),[acceptanceBusy,setAcceptanceBusy]=useState(false),[acceptanceError,setAcceptanceError]=useState('');
 const [chosenLocation,setChosenLocation]=useState('');
 const [availableProvinces,setAvailableProvinces]=useState([]);
 const [jurisdictionPreview,setJurisdictionPreview]=useState(null),[jurisdictionBusy,setJurisdictionBusy]=useState(false),[jurisdictionMessage,setJurisdictionMessage]=useState('');
 const [regencyReviewHistory,setRegencyReviewHistory]=useState(null),[regencyHistoryBusy,setRegencyHistoryBusy]=useState(false);
 const [jurisdictionReadiness,setJurisdictionReadiness]=useState(null),[jurisdictionReadinessBusy,setJurisdictionReadinessBusy]=useState(false);
 const [reviewLeadBusy,setReviewLeadBusy]=useState(false);
 const reviewLeadRequest=useRef(0);
 const [usageDiagnostics,setUsageDiagnostics]=useState(null),[usageBusy,setUsageBusy]=useState(false),[usageError,setUsageError]=useState('');
 const [violationDiagnostics,setViolationDiagnostics]=useState(null);const [readiness,setReadiness]=useState(null),[readinessBusy,setReadinessBusy]=useState(false),[reconBusy,setReconBusy]=useState(false),[reconNotice,setReconNotice]=useState(''),[reconciliation,setReconciliation]=useState(null),[jobCounts,setJobCounts]=useState(null),[findings,setFindings]=useState([]),[campaigns,setCampaigns]=useState([]),[campaign,setCampaign]=useState(requestedCampaign),[view,setView]=useState('all'),[term,setTerm]=useState(''),[selected,setSelected]=useState(null),[unassessed,setUnassessed]=useState(0),[error,setError]=useState(''),[loading,setLoading]=useState(true),[backlog,setBacklog]=useState(null),[backlogBusy,setBacklogBusy]=useState(false),[backlogStatus,setBacklogStatus]=useState(''),[assessmentCounts,setAssessmentCounts]=useState(null),[processingStatus,setProcessingStatus]=useState('');
 const [watchProgress,setWatchProgress]=useState(false),[watchSnapshot,setWatchSnapshot]=useState(null);
 const [inboxPagination,setInboxPagination]=useState({has_more:false,next_cursor:null,total_eligible:null});
 const [loadingMore,setLoadingMore]=useState(false),[loadMoreError,setLoadMoreError]=useState('');
 const [fullStatistics,setFullStatistics]=useState(null);
 const INBOX_PAGE_SIZE=100;
 const watchBaseline=useRef(null);
 const [issueCategories,setIssueCategories]=useState([]),[manualCategory,setManualCategory]=useState(''),[manualRationale,setManualRationale]=useState(''),[manualCue,setManualCue]=useState(null);
 const [correctionType,setCorrectionType]=useState('TOPICS'),[correctionTopics,setCorrectionTopics]=useState([]),[correctionQuote,setCorrectionQuote]=useState(''),[correctionConcern,setCorrectionConcern]=useState(''),[correctionRationale,setCorrectionRationale]=useState(''),[correctionBusy,setCorrectionBusy]=useState(false),[correctionMessage,setCorrectionMessage]=useState('');
 const [reviewDecision,setReviewDecision]=useState(''),[reviewRationale,setReviewRationale]=useState(''),[reviewBusy,setReviewBusy]=useState(false),[reviewError,setReviewError]=useState(''),[reviewNotice,setReviewNotice]=useState('');
 const [confirmedReview,setConfirmedReview]=useState(null);
 const [reviewMode,setReviewMode]=useState(false);
 // Keep the latest server-acknowledged decision for the active drawer stable
 // even when an older cached Inbox response finishes out of order.
 const acknowledgedReview=useRef(new Map());
 const [,bumpReviewVersion]=useState(0);
 useEffect(()=>{let active=true;setLoading(true);setError('');setFindings([]);setFullStatistics(null);setInboxPagination({has_more:false,next_cursor:null,total_eligible:null});setLoadMoreError('');
 base44.functions.invoke('socialListening',{action:'campaignIntelligenceInbox',data:{campaign_id:campaign,result_id:requestedPost,paged:true,page_size:INBOX_PAGE_SIZE,include_totals:true,province_filter:chosenLocation}})
 .then(r=>{if(!active)return;
  const options=r.data.available_provinces||[];
  setAvailableProvinces(options);
  if(chosenLocation&&!options.includes(chosenLocation)){
    setChosenLocation('');setJurisdiction('national');
  }
  setFindings(r.data.findings||[]);setInboxPagination(r.data.pagination||{has_more:false,next_cursor:null,total_eligible:null});setFullStatistics(r.data.full_statistics||null);
 if(requestedPost&&campaign===requestedCampaign){
  const found=(r.data.findings||[]).find(item=>String(item.id)===requestedPost&&String(item.campaign_id)===requestedCampaign);
  if(found)setSelected(found);
 }
 setIssueCategories(r.data.issue_categories||[]);setCampaigns(r.data.campaigns||[]);setUnassessed(r.data.unassessed_count||0);setAssessmentCounts(r.data.assessment_counts||null);setViolationDiagnostics(r.data.violation_diagnostics||null);setJobCounts(r.data.job_counts||null);setReconciliation(r.data.reconciliation||null);setProcessingStatus(r.data.processing_status||'');setProcessingSummary(r.data.classification_processing||null)})
 .catch(e=>{if(active)setError(e.response?.data?.detail||e.message||'Inbox unavailable')})
 .finally(()=>{if(active)setLoading(false)});
 return()=>{active=false}
 },[campaign,chosenLocation]);
 async function loadOlderInboxPosts(){
  if(loadingMore||!inboxPagination.has_more||!inboxPagination.next_cursor)return;
  setLoadingMore(true);setLoadMoreError('');
  try{
   const response=await base44.functions.invoke('socialListening',{action:'campaignIntelligenceInbox',data:{
    campaign_id:campaign,paged:true,page_size:INBOX_PAGE_SIZE,cursor:inboxPagination.next_cursor,province_filter:chosenLocation
   }});
   const incoming=response.data.findings||[];
   setFindings(previous=>{
    const known=new Set(previous.map(item=>String(item.campaign_id)+':'+String(item.id)));
    return previous.concat(incoming.filter(item=>!known.has(String(item.campaign_id)+':'+String(item.id))));
   });
   setInboxPagination(response.data.pagination||{has_more:false,next_cursor:null,total_eligible:null});
  }catch(e){setLoadMoreError(e.response?.data?.detail||e.message||'Unable to load older evidence')}
  finally{setLoadingMore(false)}
 }
 useEffect(()=>{
  if(!watchProgress||!campaign)return;
  let cancelled=false,attempts=0;
  const refresh=async()=>{
   try{
    const response=await base44.functions.invoke('socialListening',{action:'campaignIntelligenceInbox',data:{campaign_id:campaign,paged:true,page_size:INBOX_PAGE_SIZE,province_filter:chosenLocation}});
    if(cancelled)return;
    const payload=response.data||{};
    setFindings(previous=>{
     const incoming=payload.findings||[],keys=new Set(incoming.map(item=>String(item.campaign_id)+':'+String(item.id)));
     return incoming.concat(previous.filter(item=>!keys.has(String(item.campaign_id)+':'+String(item.id))));
    });setAssessmentCounts(payload.assessment_counts||null);setViolationDiagnostics(payload.violation_diagnostics||null);
    setJobCounts(payload.job_counts||null);setUnassessed(payload.unassessed_count||0);
    setReconciliation(payload.reconciliation||null);setProcessingStatus(payload.processing_status||'');setProcessingSummary(payload.classification_processing||null);
    setWatchSnapshot(payload.job_counts||{});
    const current=payload.job_counts||{},previous=watchBaseline.current;
    if(previous&&((current.COMPLETED||0)>(previous.COMPLETED||0)||(current.FAILED||0)>(previous.FAILED||0))){
     setBacklogStatus('Job status changed. Results refreshed automatically.');watchBaseline.current={...current};
    }
   }catch(e){if(!cancelled)setBacklogStatus('Progress refresh failed: '+(e.response?.data?.detail||e.message||'Unknown error'))}
   attempts++;
   if(!cancelled&&attempts>=15){setWatchProgress(false);setBacklogStatus('Progress checking paused after five minutes. No assessment completion is implied.')}
  };
  refresh();
  const interval=window.setInterval(refresh,20000);
  return()=>{cancelled=true;window.clearInterval(interval)};
 },[watchProgress,campaign,chosenLocation]);
 async function refreshReviewedPost(post,expectedStatus=null){
  try{
   const response=await base44.functions.invoke('socialListening',{
    action:'campaignIntelligenceInbox',
    data:{campaign_id:String(post.campaign_id),result_id:String(post.id),province_filter:chosenLocation}});
   const refreshed=(response.data.findings||[]).find(item=>
    String(item.id)===String(post.id)&&String(item.campaign_id)===String(post.campaign_id));
   if(refreshed){
    // Avoid overwriting a server-acknowledged decision with an older cached response.
    if(expectedStatus&&refreshed.flag_review_status!==expectedStatus)return;
    setSelected(refreshed);
    setFindings(previous=>previous.map(item=>
     String(item.id)===String(post.id)&&String(item.campaign_id)===String(post.campaign_id)
       ?refreshed:item));
   }
  }catch(_ignored){
   // Saved officer decisions remain saved even if the follow-up read fails.
  }
 }
 function selectKeywordCueForReview(lead){
  if(!selected?.can_review_flag||selected.is_flagged||(selected.potential_issues||[]).length)return;
  if(!issueCategories.some(item=>String(item.id)===String(lead.category_id))){
   setReviewError('This issue category is no longer active. Refresh the Inbox.');
   return;
  }
  setManualCategory(String(lead.category_id));
  setManualCue({post_id:String(selected.id),campaign_id:String(selected.campaign_id),
   category_id:String(lead.category_id),source_quote:lead.evidence_quote||''});
  setManualRationale('');
  setReviewError('');
 }
 async function submitFlagReview(){
  if(!selected||!reviewDecision||reviewRationale.trim().length<10||reviewBusy)return;
  if(!window.confirm('Save this human review decision to the evidence audit trail?'))return;
  setReviewBusy(true);setReviewError('');setReviewNotice('');
  try{
   const payload={result_id:selected.id,assessment_version:selected.assessment_version,decision:reviewDecision,rationale:reviewRationale.trim()};
   const saved=await base44.functions.invoke('socialListening',{action:'campaignFlagReview',id:selected.campaign_id,data:payload});
   // Resolve once from the acknowledged write, not from form state that is
   // cleared immediately after saving.
   const savedDecision=String(saved.data?.decision||payload.decision);
   const updated={...selected,flag_review_status:savedDecision,is_flagged:savedDecision!=='FLAG_DISMISSED'};
   setSelected(updated);setFindings(previous=>previous.map(item=>item.id===selected.id&&item.campaign_id===selected.campaign_id?updated:item));
   setReviewDecision('');setReviewRationale('');
   setConfirmedReview({id:String(selected.id),campaign_id:String(selected.campaign_id),decision:savedDecision});
   acknowledgedReview.current.set(String(selected.campaign_id)+':'+String(selected.id),savedDecision);
   bumpReviewVersion(previous=>previous+1);
   setReviewNotice({
     message:'Human review decision saved. Current status updated; original assessment preserved.',
     decision:savedDecision,id:String(selected.id),campaign_id:String(selected.campaign_id)
   });
   await refreshReviewedPost(selected,savedDecision);
   // The successful audit write is authoritative for this open drawer.
   // A concurrent pre-save feed response must not revert the visible status.
   setSelected(current=>current&&String(current.id)===String(selected.id)&&
     String(current.campaign_id)===String(selected.campaign_id)
     ?{...current,flag_review_status:savedDecision,is_flagged:savedDecision!=='FLAG_DISMISSED'}:current);
   setFindings(rows=>rows.map(row=>String(row.id)===String(selected.id)&&
     String(row.campaign_id)===String(selected.campaign_id)
     ?{...row,flag_review_status:savedDecision,is_flagged:savedDecision!=='FLAG_DISMISSED'}:row));
  }catch(e){setReviewError(e.response?.data?.detail||e.message||'Unable to save review')}
  finally{setReviewBusy(false)}
 }
 async function submitManualFlag(){
  if(!selected||!manualCategory||manualRationale.trim().length<10||reviewBusy)return;
  if(!window.confirm('Create a human-origin preliminary flag requiring further investigation?'))return;
  setReviewBusy(true);setReviewError('');setReviewNotice('');
  try{
   const verifiedCue=manualCue&&manualCue.post_id===String(selected.id)&&
     manualCue.campaign_id===String(selected.campaign_id)&&
     manualCue.category_id===String(manualCategory)?manualCue.source_quote:'';
   await base44.functions.invoke('socialListening',{action:'campaignManualFlag',id:selected.campaign_id,
     data:{result_id:selected.id,assessment_version:selected.assessment_version,category_id:manualCategory,
       rationale:manualRationale.trim(),...(verifiedCue?{source_quote:verifiedCue}:{})}});
   const updated={...selected,flag_review_status:'FURTHER_INVESTIGATION',is_flagged:true};
   setSelected(updated);
   setFindings(previous=>previous.map(item=>item.id===selected.id&&item.campaign_id===selected.campaign_id?updated:item));
   setManualCategory('');setManualRationale('');setManualCue(null);
   setReviewNotice('Human-origin preliminary flag saved for further investigation; AI evidence unchanged.');
   await refreshReviewedPost(selected,'FURTHER_INVESTIGATION');
  }catch(e){setReviewError(e.response?.data?.detail||e.message||'Unable to save manual flag')}
  finally{setReviewBusy(false)}
 }

 async function loadUsageDiagnostics(){
  if(!campaign){setUsageError('Select a campaign to view AI usage.');return;}
  setUsageBusy(true);setUsageError('');
  try{const r=await base44.functions.invoke('socialListening',{
    action:'campaignUsageDiagnostics',id:campaign,data:{}});
   setUsageDiagnostics(r.data);
  }catch(e){setUsageError(e.response?.data?.detail||e.message)}
  finally{setUsageBusy(false)}
 }

 async function previewIncidentJurisdiction(){
  setJurisdictionReadiness(null);setRegencyReviewHistory(null);
  if(!selected)return;
  setJurisdictionBusy(true);setJurisdictionMessage('');setJurisdictionPreview(null);
  try{
   const r=await base44.functions.invoke('socialListening',{action:'campaignJurisdictionPreview',
    id:selected.campaign_id,data:{result_id:selected.id}});
   setJurisdictionPreview(r.data);
  }catch(e){setJurisdictionMessage(e.response?.data?.detail||e.message)}
  finally{setJurisdictionBusy(false)}
 }
 async function confirmIncidentJurisdiction(decision){
  if(!selected||!jurisdictionPreview)return;
  const possible=jurisdictionPreview.source_context_provinces_unverified||[];
  if(decision==='CONFIRMED'&&possible.length!==1){
   setJurisdictionMessage('Incident location is ambiguous or missing. Confirmation is not allowed.');return;
  }
  const rationale=window.prompt('Explain which explicit source passage supports your jurisdiction decision (at least 10 characters):');
  if(rationale===null)return;
  if(rationale.trim().length<10){setJurisdictionMessage('Provide at least 10 characters.');return;}
  if(!window.confirm('Store the officer jurisdiction review? This does not change regional access permissions.'))return;
  setJurisdictionBusy(true);setJurisdictionMessage('');
  try{
   const r=await base44.functions.invoke('socialListening',{
    action:'campaignJurisdictionReview',id:selected.campaign_id,
    data:{result_id:selected.id,decision,province:decision==='CONFIRMED'?possible[0]:'',
          rationale:rationale.trim()}});
   setJurisdictionPreview(r.data);
   const review=r.data.latest_review;
   const updated={...selected,incident_jurisdiction_review:review,
     incident_jurisdiction_verified:review.incident_jurisdiction_verified};
   setSelected(updated);
   setFindings(all=>all.map(item=>item.id===updated.id&&item.campaign_id===updated.campaign_id?updated:item));
   setJurisdictionMessage('Officer jurisdiction decision saved; source permissions unchanged.');
  }catch(e){setJurisdictionMessage(e.response?.data?.detail||e.message)}
  finally{setJurisdictionBusy(false)}
 }
 async function reviewIncidentRegency(decision,candidate){
  if(!selected||!jurisdictionPreview)return;
  const possible=jurisdictionPreview.incident_kabupaten_kota_preview?.candidates||[];
  if(decision==='CONFIRMED'&&(possible.length!==1||!candidate)){
   setJurisdictionMessage('Kabupaten/Kota is ambiguous or unsupported; confirmation is blocked.');return;
  }
  const rationale=window.prompt('Explain which original source passage supports the Kabupaten/Kota decision (10-1200 characters):');
  if(rationale===null)return;
  if(rationale.trim().length<10||rationale.trim().length>1200){
   setJurisdictionMessage('Review rationale must be 10-1200 characters.');return;
  }
  if(!window.confirm('Record an auditable officer Kabupaten/Kota review? This does not change regional permissions or automatically confirm an incident.'))return;
  setJurisdictionBusy(true);setJurisdictionMessage('');
  try{
   const r=await base44.functions.invoke('socialListening',{
    action:'campaignRegencyReview',id:selected.campaign_id,
    data:{result_id:selected.id,decision,
      regency_city_code:candidate?.regency_city_code||'',
      rationale:rationale.trim(),
      expected_source_fingerprint:jurisdictionPreview.source_fingerprint,
      expected_assessment_version:jurisdictionPreview.current_assessment_version,
      expected_review_event_id:jurisdictionPreview.latest_review?.regency_city_review?.review_event_id||0}});
   setJurisdictionPreview(r.data);
   const review=r.data.latest_review;
   const updated={...selected,incident_jurisdiction_review:review,
     incident_jurisdiction_verified:review.incident_jurisdiction_verified};
   setSelected(updated);
   setFindings(all=>all.map(item=>item.id===updated.id&&item.campaign_id===updated.campaign_id?updated:item));
   setJurisdictionMessage('Officer Kabupaten/Kota review saved in audit history; access permissions unchanged.');
  }catch(e){setJurisdictionMessage(e.response?.data?.detail||e.message)}
  finally{setJurisdictionBusy(false)}
 }
 async function loadJurisdictionReadiness(cursor=null){
  const requestedCampaign=selected?.campaign_id||campaign;
  if(!requestedCampaign){setError('Select a campaign to open jurisdiction review.');return;}
  setJurisdictionReadinessBusy(true);setJurisdictionMessage('');
  try{
   const r=await base44.functions.invoke('socialListening',{
    action:'campaignJurisdictionReadiness',id:requestedCampaign,
    data:cursor?{cursor}:{}});
   setJurisdictionReadiness(r.data);
  }catch(e){setJurisdictionMessage(e.response?.data?.detail||e.message)}
  finally{setJurisdictionReadinessBusy(false)}
 }
 async function openJurisdictionReviewLead(resultId){
  if(reviewLeadBusy)return;
  const selectedCampaign=String(jurisdictionReadiness?.campaign_id||selected?.campaign_id||campaign||'');
  if(!selectedCampaign)return;
  const expectedSource=String(resultId);
  const token=++reviewLeadRequest.current;
  const applySource=item=>{
   if(token!==reviewLeadRequest.current)return;
   setSelected(item);
   setFindings(previous=>{
    const exists=previous.some(row=>String(row.id)===expectedSource&&
      String(row.campaign_id)===selectedCampaign);
    return exists?previous:[item,...previous];
   });
   setJurisdictionReadiness(null);
   setJurisdictionPreview(null);
   setRegencyReviewHistory(null);
   setJurisdictionMessage('');
   setError('');
  };
  const cached=findings.find(row=>String(row.id)===expectedSource&&
    String(row.campaign_id)===selectedCampaign);
  if(cached){applySource(cached);return}
  setReviewLeadBusy(true);setJurisdictionMessage('Loading authorized source evidence...');
  try{
   const response=await base44.functions.invoke('socialListening',{
    action:'campaignIntelligenceInbox',data:{
      campaign_id:selectedCampaign,result_id:expectedSource,paged:true,page_size:1}});
   if(token!==reviewLeadRequest.current)return;
   const item=(response.data.findings||[]).find(row=>
     String(row.id)===expectedSource&&String(row.campaign_id)===selectedCampaign);
   if(!item){
    setJurisdictionMessage('Source is not available in the authorized Intelligence Inbox. It may no longer be eligible for review.');
    return;
   }
   applySource(item);
  }catch(e){
   if(token===reviewLeadRequest.current)
    setJurisdictionMessage(e.response?.data?.detail||e.message||'Unable to open source.');
  }finally{if(token===reviewLeadRequest.current)setReviewLeadBusy(false)}
 }
 async function loadRegencyReviewHistory(){
  if(!selected)return;
  setRegencyHistoryBusy(true);setJurisdictionMessage('');
  try{
   const r=await base44.functions.invoke('socialListening',{
    action:'campaignRegencyReviewHistory',id:selected.campaign_id,
    data:{result_id:selected.id}});
   setRegencyReviewHistory(r.data);
  }catch(e){setJurisdictionMessage(e.response?.data?.detail||e.message)}
  finally{setRegencyHistoryBusy(false)}
 }
 async function saveOfficerClassification(){
  if(!selected||correctionBusy)return;
  if(!window.confirm('Save a new officer-reviewed assessment version? The original AI assessment will remain unchanged.'))return;
  setCorrectionBusy(true);setCorrectionMessage('');
  try{
   const payload={result_id:selected.id,expected_version:selected.assessment_version,
    correction_type:correctionType,rationale:correctionRationale.trim(),
    ...(correctionType==='TOPICS'?{topics:correctionTopics}:{source_quote:correctionQuote.trim(),concern:correctionConcern.trim()})};
   await base44.functions.invoke('socialListening',{action:'campaignOfficerClassificationCorrection',
     id:selected.campaign_id,data:payload});
   const response=await base44.functions.invoke('socialListening',{action:'campaignIntelligenceInbox',
     data:{campaign_id:selected.campaign_id,result_id:selected.id}});
   const record=(response.data.findings||[]).find(x=>String(x.id)===String(selected.id));
   if(record){setSelected(record);setFindings(rows=>rows.map(x=>String(x.id)===String(record.id)&&String(x.campaign_id)===String(record.campaign_id)?record:x));}
   setCorrectionMessage('Officer correction saved as a new assessment version.');
  }catch(e){setCorrectionMessage(e.response?.data?.detail||e.response?.data?.error||e.message||'Correction failed')}
  finally{setCorrectionBusy(false)}
 }
 async function loadSummaryReadiness(){
  if(!campaign)return;
  setSummaryBusy(true);setSummaryError('');
  try{
   const result=await base44.functions.invoke('socialListening',{
    action:'campaignSummaryReadiness',id:campaign,data:{}});
   setSummaryReadiness(result.data);
  }catch(e){setSummaryError(e.response?.data?.detail||e.message)}
  finally{setSummaryBusy(false)}
 }
 async function loadAcceptance(){
  if(!campaign)return;
  setAcceptanceBusy(true);setAcceptanceError('');
  try{const r=await base44.functions.invoke('socialListening',{
    action:'campaignAcceptanceSnapshot',id:campaign,data:{}});
    setAcceptance(r.data);
  }catch(e){setAcceptanceError(e.response?.data?.detail||e.message)}
  finally{setAcceptanceBusy(false)}
 }
 async function loadQAHistory(){
  setQABusy(true);setQAError('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignQAHistorySummary',data:{}});setQAHistory(r.data)}
  catch(e){setQAError(e.response?.data?.detail||e.message)}
  finally{setQABusy(false)}
 }
 function focusPlayerEvidence(resultId){
  const item=findings.find(row=>String(row.id)===String(resultId));
  if(item){setSelected(item);setError('')}
  else setError('This evidence is outside the current visible Inbox page.');
 }
 async function previewBacklog(){
  if(!campaign){setBacklogStatus('Select a campaign first.');return}
  setBacklogBusy(true);setBacklogStatus('');setBacklog(null);
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentBacklogPreview',id:campaign,data:{}});setBacklog(r.data)}
  catch(e){setBacklogStatus(e.response?.data?.detail||e.message)}
  finally{setBacklogBusy(false)}
 }
 async function startBacklog(){
  if(!backlog||!window.confirm('Use up to '+backlog.batch_limit+' billable AI requests to assess existing campaign evidence? No SocialCrawl credits will be used.'))return;
  setBacklogBusy(true);setBacklogStatus('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentBacklogStart',id:campaign,data:{confirm_ai_cost:true}});setBacklogStatus('Request acknowledged. Tracking stored job status; processing is not guaranteed.');watchBaseline.current={...(jobCounts||{})};setWatchSnapshot(jobCounts||{});setWatchProgress(true);setBacklog(null)}
  catch(e){setBacklogStatus(e.response?.data?.detail||e.message)}
  finally{setBacklogBusy(false)}
 }
 const [auditRows,setAuditRows]=useState([]),[auditOpen,setAuditOpen]=useState(false),[auditBusy,setAuditBusy]=useState(false),[auditError,setAuditError]=useState(''),[correctionNotes,setCorrectionNotes]=useState({});
 async function loadAudit(){
  setAuditBusy(true);setAuditError('');
  try{const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentAudit',id:campaign||undefined,data:{}});setAuditRows(r.data.assessments||[]);setAuditOpen(true)}
  catch(e){setAuditError(e.response?.data?.detail||e.message||'Cannot load audit')}
  finally{setAuditBusy(false)}
 }
 async function correctAssessment(x,decision){
  const rationale=correctionNotes[x.campaign_id+'-'+x.result_id]||'';
  if(rationale.trim().length<10){setAuditError('Provide at least 10 characters explaining this correction.');return}
  if(!window.confirm('Save a human relevance correction while retaining the original AI assessment?'))return;
  setAuditBusy(true);setAuditError('');
  try{await base44.functions.invoke('socialListening',{action:'campaignAssessmentCorrection',id:x.campaign_id,data:{result_id:x.result_id,decision,rationale}});await loadAudit()}
  catch(e){setAuditError(e.response?.data?.detail||e.message||'Correction failed')}
  finally{setAuditBusy(false)}
 }
const [sortDate,setSortDate]=useState('newest'),[dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState(''),[sentimentFilter,setSentimentFilter]=useState('ALL');
 const [jurisdiction,setJurisdiction]=useState('national'),[chosenRegency,setChosenRegency]=useState(''),[chosenCandidate,setChosenCandidate]=useState(''),[reviewStatusFilter,setReviewStatusFilter]=useState('');
 const locationAliases={'sumatra selatan':'Sumatera Selatan','sumsel':'Sumatera Selatan','sumbar':'Sumatera Barat','sumatera barat':'Sumatera Barat','sumut':'Sumatera Utara','sumsel':'Sumatera Selatan','dki jakarta':'DKI Jakarta','jakarta':'DKI Jakarta','jabar':'Jawa Barat','jateng':'Jawa Tengah','jatim':'Jawa Timur','bali':'Bali'};
 const normalizedLocation=name=>{const value=String(name||'').trim();return locationAliases[value.toLocaleLowerCase('id-ID')]||value};
 const signalNames=signals=>(signals||[]).map(s=>typeof s==='string'?s:(s?.name||s?.province||s?.regency_city||s?.value||'')).map(x=>String(x).trim()).filter(Boolean);
 const locationsFor=x=>[...new Set([
    ...signalNames(x.location_signals).map(normalizedLocation),
    ...(x.source_provinces||[]).map(normalizedLocation),
    ...(x.processing_hints?.province_mentions||[]).map(normalizedLocation),
    ...(x.incident_jurisdiction_review?.incident_jurisdiction_verified
       ?[normalizedLocation(x.incident_jurisdiction_review.incident_province)]:[])
   ].filter(Boolean))];
 const structuredPlaces=x=>(x.location_signals||[]).filter(s=>s&&typeof s==='object'&&s.province&&s.regency_city).map(s=>({province:normalizedLocation(s.province),regency:String(s.regency_city).trim()}));
 const canonicalCandidate=name=>{const raw=String(name||'').trim(),key=raw.toLocaleLowerCase('id-ID').replace(/^@/,'').replace(/[_\-.\s]+/g,'');return {prabowo:'Prabowo Subianto',prabowosubianto:'Prabowo Subianto',gibran:'Gibran Rakabuming Raka',gibranrakabuming:'Gibran Rakabuming Raka',gibranrakabumingraka:'Gibran Rakabuming Raka',anies:'Anies Baswedan',anis:'Anies Baswedan',aniesbaswedan:'Anies Baswedan',anisbaswedan:'Anies Baswedan',ganjar:'Ganjar Pranowo',ganjarpranowo:'Ganjar Pranowo',jokowi:'Joko Widodo',jokowidodo:'Joko Widodo',cakimin:'Muhaimin Iskandar',muhaiminiskandar:'Muhaimin Iskandar',cindymonicaid:'Cindy Monica',cindymonica:'Cindy Monica'}[key]||raw};
 const candidatesFor=x=>[...new Set(signalNames(x.candidate_signals).map(canonicalCandidate).filter(name=>name&&!name.startsWith('@')&&(!/^[a-z0-9_-]+[.][a-z0-9._-]+$/i.test(name)||name==='Cindy Monica')))];
 const displayFindings=useMemo(()=>deduplicateInboxEvidence(findings),[findings]);
 const duplicatesCollapsed=findings.length-displayFindings.length;
 const unlocatedCount=useMemo(()=>displayFindings.filter(x=>locationsFor(x).length===0).length,[displayFindings]);
 const locations=useMemo(()=>[...new Set(displayFindings.flatMap(locationsFor))].sort((a,b)=>a.localeCompare(b)),[displayFindings]);
 const provinceNames=new Set(['Aceh','Sumatera Utara','Sumatera Barat','Riau','Kepulauan Riau','Jambi','Bengkulu','Sumatera Selatan','Kepulauan Bangka Belitung','Lampung','Banten','DKI Jakarta','Jawa Barat','Jawa Tengah','DI Yogyakarta','Jawa Timur','Bali','Nusa Tenggara Barat','Nusa Tenggara Timur','Kalimantan Barat','Kalimantan Tengah','Kalimantan Selatan','Kalimantan Timur','Kalimantan Utara','Sulawesi Utara','Gorontalo','Sulawesi Tengah','Sulawesi Barat','Sulawesi Selatan','Sulawesi Tenggara','Maluku','Maluku Utara','Papua','Papua Barat','Papua Selatan','Papua Tengah','Papua Pegunungan','Papua Barat Daya']);
 const groupedLocations=useMemo(()=>({country:locations.filter(x=>x.toLowerCase()==='indonesia'),provinces:availableProvinces.filter(name=>provinceNames.has(name)).sort((a,b)=>a.localeCompare(b,'id')),other:locations.filter(x=>x.toLowerCase()!=='indonesia'&&!provinceNames.has(x))}),[locations,availableProvinces]);
 const provinceFor=x=>locationsFor(x).filter(name=>provinceNames.has(name)).concat(structuredPlaces(x).map(s=>s.province)).filter((name,index,array)=>array.indexOf(name)===index);
 const regencies=useMemo(()=>chosenLocation?[...new Set(displayFindings.flatMap(x=>structuredPlaces(x).filter(s=>s.province===chosenLocation).map(s=>s.regency)))].sort((a,b)=>a.localeCompare(b)):[],[findings,chosenLocation]);
 const uncategorizedCandidateCount=useMemo(()=>displayFindings.filter(x=>candidatesFor(x).length===0).length,[displayFindings]);
 const candidates=useMemo(()=>[...new Set(displayFindings.flatMap(candidatesFor))].sort((a,b)=>a.localeCompare(b)),[displayFindings]);
  const filtered=useMemo(()=>displayFindings.filter(x=>{
  if(jurisdiction==='location'&&chosenLocation==='__unresolved__'&&provinceFor(x).length>0)return false;
  if(jurisdiction==='location'&&chosenLocation&&chosenLocation!=='__unresolved__'&&!provinceFor(x).includes(chosenLocation))return false;
  if(jurisdiction==='unresolved'&&locationsFor(x).length>0)return false;
  if(jurisdiction==='province'&&(!provinceFor(x).length||(chosenLocation&&!provinceFor(x).includes(chosenLocation))))return false;
  if(jurisdiction==='province'&&chosenRegency&&!structuredPlaces(x).some(s=>s.province===chosenLocation&&s.regency===chosenRegency))return false;
  if(jurisdiction==='other'&&chosenLocation&&!locationsFor(x).includes(chosenLocation))return false;
  if(chosenCandidate==='__no_candidate__'&&candidatesFor(x).length>0)return false;
  if(chosenCandidate&&chosenCandidate!=='__no_candidate__'&&!candidatesFor(x).includes(chosenCandidate))return false;
  if(view==='violation'&&!(x.is_flagged??((x.potential_issues||[]).length>0)))return false;
  if(view==='review'&&!needsOfficerReview(x))return false;
   if(sentimentFilter!=='ALL'&&(['POSITIVE','NEUTRAL','NEGATIVE'].includes(String(x.sentiment||'').toUpperCase())?String(x.sentiment||'').toUpperCase():'UNCLASSIFIED')!==sentimentFilter)return false;
  if(reviewStatusFilter==='AWAITING_REVIEW'&&(x.flag_review_status||((x.is_flagged??((x.potential_issues||[]).length>0))?'AWAITING_REVIEW':'NONE'))!=='AWAITING_REVIEW')return false;
  if(reviewStatusFilter&&reviewStatusFilter!=='AWAITING_REVIEW'&&x.flag_review_status!==reviewStatusFilter)return false;
  const date=String(x.published_at||x.post_time||x.created_at||'').slice(0,10);
  if((dateFrom||dateTo)&&(!date||(dateFrom&&date<dateFrom)||(dateTo&&date>dateTo)))return false;
  return !term||(JSON.stringify([x.text_content,x.campaign_name,x.author_name,x.location_signals,x.candidate_signals,x.potential_issues]).toLowerCase().includes(term.toLowerCase()))
 }),[displayFindings,view,term,sentimentFilter,jurisdiction,chosenLocation,chosenRegency,chosenCandidate,reviewStatusFilter,dateFrom,dateTo]);
 const ordered=useMemo(()=>[...filtered].sort((a,b)=>{const da=Date.parse(a.published_at||a.post_time||a.created_at||0)||0,db=Date.parse(b.published_at||b.post_time||b.created_at||0)||0;return sortDate==='newest'?db-da:da-db}),[filtered,sortDate]);
 const summary=useMemo(()=>{const counts={POSITIVE:0,NEGATIVE:0,NEUTRAL:0,UNCLASSIFIED:0};let engagement=0,views=0,engagementAvailable=0,viewsAvailable=0;for(const item of filtered){if(typeof item.engagement_total==='number'){engagement+=item.engagement_total;engagementAvailable++}if(typeof item.views==='number'){views+=item.views;viewsAvailable++}const raw=String(item.sentiment||'').toUpperCase();counts[['POSITIVE','NEGATIVE','NEUTRAL'].includes(raw)?raw:'UNCLASSIFIED']++}return {engagement,views,engagementAvailable,viewsAvailable,counts}},[filtered]);
 const keywordCloud=useMemo(()=>{
  const counts=new Map();
  for(const post of filtered){
    const labels=[...(post.topic_labels||[]),...(post.main_keywords||[]),...(post.secondary_keywords||[])];
    const seen=new Set();
    for(const item of labels){
      const name=String(typeof item==='string'?item:(item?.name||item?.label||'')).trim();
      if(!name||seen.has(name.toLowerCase()))continue;
      seen.add(name.toLowerCase());const key=name.toLowerCase();
      const old=counts.get(key)||{name,count:0};old.count++;counts.set(key,old);
    }
  }
  return [...counts.values()].sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)).slice(0,22);
 },[filtered]);
 const platformCounts=useMemo(()=>{if(fullStatistics?.platforms)return Object.entries(fullStatistics.platforms).map(([name,count])=>({name,count})).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name));const grouped=new Map();for(const item of filtered){const raw=String(item.platform||'Unknown').trim();const name=platformLabel(raw);grouped.set(name,(grouped.get(name)||0)+1)}return [...grouped.entries()].map(([name,count])=>({name,count})).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name));},[filtered,fullStatistics]);
 const fullPostCount=fullStatistics?.posts??filtered.length;
 const fullSentiment=fullStatistics?.sentiments??summary.counts;
 const fullViews=fullStatistics?{value:fullStatistics.views,reported:fullStatistics.views_reported}:{value:summary.views,reported:summary.viewsAvailable};
 const fullEngagement=fullStatistics?{value:fullStatistics.engagement,reported:fullStatistics.engagement_reported}:{value:summary.engagement,reported:summary.engagementAvailable};
 const fullFlagged=fullStatistics?.potential_violations??filtered.filter(x=>x.is_flagged??((x.potential_issues||[]).length>0)).length;
 const platformColors=['#147b9c','#d19550','#658e7e','#887cb2','#9b7184','#8296a5'];
 const buttons=[['all','All Relevant'],['violation','Potential Violation']];
 const [showAdvancedFilters,setShowAdvancedFilters]=useState(false);
 const issueGroups=signals=>Object.entries((signals||[]).reduce((groups,signal)=>{const category=String(signal.category_name||'Uncategorized potential issue');(groups[category] ||= []).push(signal);return groups;},{}));
 const activeFilters=[jurisdiction!=='national',Boolean(chosenLocation),Boolean(chosenRegency),Boolean(chosenCandidate),Boolean(reviewStatusFilter),sentimentFilter!=='ALL'].filter(Boolean).length;
 const openAssessmentPost=(item,review=false)=>{
  setSelected(item);setReviewMode(Boolean(review));
  setReviewDecision('');setReviewRationale('');setReviewError('');setReviewNotice('');
  setCorrectionMessage('');setJurisdictionMessage('');setManualCue(null);setManualRationale('');setManualCategory('');
 };
 const jumpToReview=part=>{
  const element=document.getElementById('inbox-human-review-'+part);
  if(element){element.scrollIntoView({behavior:'smooth',block:'start'});element.focus({preventScroll:true})}
 };
 const reviewState=item=>item.flag_review_status==='FLAG_DISMISSED'?{label:'Dismissed · reviewed',cls:'text-slate-600'}:item.flag_review_status==='FLAG_CONFIRMED'?{label:'Flag confirmed · preliminary',cls:'text-amber-800'}:item.flag_review_status==='FURTHER_INVESTIGATION'?{label:'Further investigation',cls:'text-orange-700'}:(item.is_flagged??((item.potential_issues||[]).length>0))?{label:'Awaiting human review',cls:'text-amber-700'}:null;
 return <section className="space-y-4" aria-label="AI intelligence findings">
  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3" data-testid="inbox-human-gate1-entry">
    <div><strong className="text-sm">Human Review · Gate 1</strong><p className="text-xs text-slate-600">Review unassessed, uncertain and excluded election posts alongside ordinary Inbox evidence.</p></div>
    <a className="intel-ghost text-sm font-semibold" href={'/inbox?gate1=1'+(campaign?'&campaign_id='+encodeURIComponent(campaign):'')}>Open Needs Human Review</a>
  </div>
  <div data-testid="jurisdiction-review-toolbar" className="rounded-lg border border-slate-200 bg-white p-3 text-xs space-y-2">
   <div className="flex flex-wrap items-center justify-between gap-2">
    <p><strong>Jurisdiction officer review</strong> · Open a saved campaign evidence queue without first opening a post.</p>
    <button type="button" className="intel-ghost text-xs" disabled={!campaign||jurisdictionReadinessBusy} onClick={()=>loadJurisdictionReadiness()}>
     {jurisdictionReadinessBusy?'Loading review queue...':'Open jurisdiction review queue'}
    </button>
   </div>
   {!selected&&jurisdictionReadiness&&<div data-testid="jurisdiction-review-main-queue" className="space-y-2">
    <p>Campaign {jurisdictionReadiness.campaign_id} · Authorized evidence in this window: {jurisdictionReadiness.counts?.authorized_sources||0} · Relevant: {jurisdictionReadiness.counts?.relevant_sources||0}</p>
    <p>Confirmed cities: {jurisdictionReadiness.counts?.city_confirmed||0} · Rejected: {jurisdictionReadiness.counts?.city_rejected||0} · Stale/conflicted: {jurisdictionReadiness.counts?.city_stale_or_conflicted||0} · Unreviewed: {jurisdictionReadiness.counts?.city_unreviewed||0}</p>
    <div className="flex gap-2 flex-wrap">
     {jurisdictionReadiness.page_cursor&&<button type="button" className="intel-ghost text-xs" onClick={()=>loadJurisdictionReadiness()} disabled={jurisdictionReadinessBusy}>Latest window</button>}
     {jurisdictionReadiness.next_cursor&&<button type="button" className="intel-ghost text-xs" onClick={()=>loadJurisdictionReadiness(jurisdictionReadiness.next_cursor)} disabled={jurisdictionReadinessBusy}>Older evidence window</button>}
    </div>
    {(jurisdictionReadiness.officer_review_leads||[]).map(lead=><div key={lead.canonical_source_id} className="flex flex-wrap gap-2 items-center border-t border-slate-100 py-1">
     <span>{lead.canonical_source_id} · {String(lead.priority||'').replaceAll('_',' ')} · {(lead.candidate_regency_cities||[]).join(', ')||'Location not explicit'}</span>
     <button type="button" className="intel-ghost text-xs" disabled={reviewLeadBusy} onClick={()=>openJurisdictionReviewLead(lead.result_id)}>Open saved source</button>
    </div>)}
    <p className="text-amber-900">This is a bounded evidence review queue, not a geographic accuracy metric or automatically approved jurisdiction.</p>
   </div>}
  </div>
  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-end" aria-label="Campaign dates and totals">
   <label className="text-xs min-w-0 flex flex-col justify-end h-[70px]">Campaign<select className="intel-input mt-1 w-full h-10 min-w-0" aria-label="Filter campaign" value={campaign} onChange={e=>{setCampaign(e.target.value);setSelected(null)}}><option value="">All campaigns</option>{campaigns.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
   <label className="text-xs min-w-0 flex flex-col justify-end h-[70px]">From date<input type="date" className="intel-input mt-1 w-full h-10 min-w-0" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label>
   <label className="text-xs min-w-0 flex flex-col justify-end h-[70px]">To date<input type="date" className="intel-input mt-1 w-full h-10 min-w-0" min={dateFrom||undefined} value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label>
  </div>
  <div className="intel-card px-3 py-2" aria-label="Filter intelligence">
   <div className="flex flex-wrap xl:flex-nowrap items-end gap-2">
    <label className="text-xs flex-1 min-w-[125px]">Province (mentioned in posts)<select className="intel-input mt-1 w-full" value={chosenLocation} onChange={e=>{setChosenLocation(e.target.value);setJurisdiction('location');setSelected(null)}}><option value="">All provinces</option>{groupedLocations.provinces.map(name=><option key={name} value={name}>{name}</option>)}</select></label>
    <label className="text-xs flex-1 min-w-[125px]">Candidate<select className="intel-input mt-1 w-full" value={chosenCandidate} onChange={e=>{setChosenCandidate(e.target.value);setSelected(null)}}><option value="">All candidates</option>{candidates.map(name=><option key={name} value={name}>{name}</option>)}</select></label>
    <label className="text-xs flex-1 min-w-[125px]">Sentiment<select className="intel-input mt-1 w-full" aria-label="Filter by sentiment" value={sentimentFilter} onChange={e=>{setSentimentFilter(e.target.value);setSelected(null)}}><option value="ALL">All sentiments</option><option value="POSITIVE">Positive</option><option value="NEUTRAL">Neutral</option><option value="NEGATIVE">Negative</option></select></label>
     <label className="text-xs flex-1 min-w-[125px]">Sort by date<select className="intel-input mt-1 w-full" value={sortDate} onChange={e=>setSortDate(e.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select></label>
  <label className="flex items-center gap-2 text-xs font-medium whitespace-nowrap min-h-10"><input type="checkbox" checked={view==='violation'} onChange={e=>{setView(e.target.checked?'violation':'all');setSelected(null)}}/>Potential violation only</label>
   <label className="flex items-center gap-2 text-xs font-semibold whitespace-nowrap min-h-10"><input data-testid="inbox-pending-human-review-filter" type="checkbox" checked={view==='review'} onChange={e=>{setView(e.target.checked?'review':'all');setSelected(null)}}/>Awaiting officer review</label>
   </div>
  </div>
  {processingSummary&&new URLSearchParams(window.location.search).get("debug")==="qa"&&<section className="intel-card p-3 space-y-2" aria-label="Processing and QA diagnostics">
   <h3 className="text-sm font-semibold">Processing and QA diagnostics</h3>
   <p className="text-xs text-slate-500">Detailed classification screening stays in Command Centre. These controls are for assessment quality, coverage and acceptance checks.</p>
   <details className="text-xs"><summary className="cursor-pointer font-semibold">Coverage and evidence diagnostics</summary><p className="mt-2 text-slate-600">Missing source URLs: {processingSummary.processing_diagnostics?.missing_field_counts?.canonical_url??0} · Unclassified sentiment: {processingSummary.processing_diagnostics?.missing_field_counts?.sentiment??0} · Attention cues with a source quote: {processingSummary.processing_diagnostics?.posts_with_source_quoted_attention_evidence??0} · Officer follow-up requested: {processingSummary.processing_diagnostics?.human_follow_up_requested??0}. Source-specific model usage is available separately. Dollar costs remain unavailable unless reported by the provider.</p></details>
   <div className="space-y-2">
     <button type="button" className="intel-ghost text-xs" disabled={qaBusy} onClick={loadQAHistory}>Compare saved Shahrin QA results (admin · free)</button>
     {qaHistory&&<div className="text-xs space-y-2">
       <p>Historical predictions only; holdout data excluded. Target: {qaHistory.target_accuracy_percent}%.</p>
       {qaHistory.reference_signoff&&<section className="rounded border border-amber-200 p-2 space-y-1">
         <strong>Analyst-label sign-off: {qaHistory.reference_signoff.analyst_approved}/{qaHistory.reference_signoff.total_imported}</strong>
         <p>{qaHistory.reference_signoff.remaining_unsigned} labels still need a human decision; {qaHistory.reference_signoff.duplicate_source_unresolved} approved duplicate-source records still need source-relation reconciliation. Imported category labels are not automatically approved.</p>
         <a className="underline" href="/smart-radar/qa">Open the authenticated QA Lab for analyst review</a>
       </section>}
       {(qaHistory.analyst_reviewed_accuracy||[]).length>0&&<div className="rounded border p-2">
         <strong>Accuracy on analyst-approved labels only (not historical score)</strong>
         {qaHistory.analyst_reviewed_accuracy.slice(0,8).map((row,i)=><p key={i}>{row.prompt_version}: {row.matched}/{row.reviewed_posts} ({row.accuracy_percent}%) · {row.official_acceptance_eligible?'Reference coverage adequate':'Not ready for formal acceptance'}</p>)}
       </div>}<div className="max-h-52 overflow-y-auto"><table className="w-full text-left"><thead><tr><th>Version</th><th>Correct</th><th>Accuracy</th><th>Reference status</th></tr></thead><tbody>{(qaHistory.versions||[]).map(v=><tr key={v.prompt_version+v.model}><td>{v.prompt_version}</td><td>{v.correct}/{v.evaluated}</td><td>{v.accuracy_percent??'N/A'}%</td><td>{v.unsigned_reference_labels?'Pending sign-off':'Approved labels'}</td></tr>)}</tbody></table></div></div>}
     {qaHistory?.error_patterns?.length>0&&<details className="rounded border p-2">
      <summary className="cursor-pointer font-semibold">Most common saved category confusions · no new AI inference</summary>
      <p>Historical Shahrin labels still await sign-off. Sealed holdout excluded.</p>
      <div className="max-h-48 overflow-auto mt-2"><table className="w-full text-left"><thead><tr><th>Version</th><th>Expected</th><th>Predicted</th><th>Errors</th></tr></thead><tbody>
       {qaHistory.error_patterns.map((x,i)=><tr key={i}><td>{x.prompt_version} · {x.cohort}</td><td>{x.expected_category}</td><td>{x.predicted_category}</td><td>{x.error_count}</td></tr>)}
      </tbody></table></div>
     </details>}
     {qaError&&<p role="alert" className="text-red-700">{qaError}</p>}
   </div>
   {campaign&&<div className="space-y-2 border-t pt-2">
      <button type="button" className="intel-ghost text-xs" disabled={summaryBusy} onClick={loadSummaryReadiness}>Inspect #12 AI summary readiness (free)</button>
      {summaryReadiness&&<div className="text-xs rounded border p-2 space-y-1">
       <strong>#12 remains IN PROGRESS until real saved AI drafts are verified.</strong>
       <p>{summaryReadiness.posts_with_valid_saved_ai_drafts} / {summaryReadiness.visible_relevant_posts} relevant saved posts contain source-matched AI drafts. {summaryReadiness.posts_with_development_chatgpt_samples||0} are GPT-6 development samples; {summaryReadiness.posts_with_pipeline_ai_drafts||0} have app-pipeline drafts. {summaryReadiness.posts_needing_ai_drafts} still lack drafts.</p>
       <p>Development drafts do not count as app-pipeline acceptance or human approval.</p>
       <p>Suggested representative pilot source IDs: {(summaryReadiness.suggested_small_pilot_ids||[]).join(', ')||'None'}.</p>
       <p>Viewing this evidence never calls an AI provider. Source excerpts are NOT AI summaries.</p>
      </div>}
      {summaryError&&<p role="alert" className="text-red-700 text-xs">{summaryError}</p>}
      <button type="button" className="intel-ghost text-xs" disabled={acceptanceBusy} onClick={loadAcceptance}>Load production acceptance evidence (free)</button>
      {acceptance&&<div className="space-y-2">
       <p className="text-xs">{acceptance.relevant_posts} relevant saved / {acceptance.authorized_posts} authorized posts · {acceptance.unassessed_posts} unassessed · {acceptance.saved_groups_count} saved groups. No item below represents formal officer sign-off.</p>
       <div className="rounded border p-2 space-y-1 text-xs">
        <strong>Unfinished production acceptance — concrete next actions</strong>
        {(acceptance.next_actions||[]).map((item,i)=><p key={i}>
         <b>#{item.item} · {item.status.replaceAll('_',' ')}:</b> {item.instruction}
        </p>)}
        <p className="text-slate-500">Not marked DONE until all required evidence and approvals exist.</p>
       </div>
       <div className="max-h-72 overflow-y-auto space-y-1">{(acceptance.items||[]).map(x=><div key={x.number} className="rounded border p-2 text-xs">
        <strong>#{x.number} · {x.name}</strong> — {x.production_state.replaceAll('_',' ')} · {x.supporting_records} supporting record(s)
        <p className="text-slate-600">{x.note}</p></div>)}</div>
      </div>}
      {acceptanceError&&<p role="alert" className="text-xs text-red-700">{acceptanceError}</p>}
    </div>}
   {campaign&&<div className="space-y-2"><button type="button" className="intel-ghost text-xs" disabled={usageBusy} onClick={loadUsageDiagnostics}>Load AI usage and failure diagnostics (free)</button>{usageDiagnostics&&<p className="text-xs text-slate-600">Posts assessed: {usageDiagnostics.posts_with_assessment_version} / {usageDiagnostics.authorized_source_posts} · Failed jobs: {usageDiagnostics.failed_jobs} · Provider-reported tokens: {usageDiagnostics.ai_usage?.input_tokens_reported??0} input / {usageDiagnostics.ai_usage?.output_tokens_reported??0} output · Costs: {usageDiagnostics.ai_usage?.cost_status||'UNAVAILABLE'} · Missing source text: {usageDiagnostics.missing_fields?.content??0}</p>}{usageError&&<p role="alert" className="text-xs text-red-700">{usageError}</p>}</div>}
  </section>}
  {error&&<p role="alert" className="text-sm text-red-600">{error}</p>}
  {loading?<p className="text-sm text-slate-500">Loading assessed campaign evidence…</p>:<div className="space-y-2">
   <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_260px] gap-3 items-stretch">
   <section aria-label="Scrollable intelligence posts" className="min-w-0 flex flex-col gap-2 xl:relative xl:min-h-[680px]">
    <div className="flex items-center justify-between text-xs text-slate-500 px-1"><span>Posts · {filtered.length} unique matching loaded · {findings.length} source records loaded · {duplicatesCollapsed} exact duplicate(s) collapsed{inboxPagination.total_eligible!=null?' of '+inboxPagination.total_eligible+' eligible':''}</span></div>
    <div className="max-h-[680px] xl:max-h-none xl:absolute xl:inset-x-0 xl:top-6 xl:bottom-0 overflow-y-auto overscroll-contain pr-1 space-y-2 [scrollbar-width:none] [-ms-overflow-style:none] [&::-webkit-scrollbar]:hidden" tabIndex={0} aria-label="Post list, scroll to see more">
     {ordered.map(item=><div key={item.campaign_id+'-'+item.id} className="intel-card p-3 space-y-2" data-testid="inbox-source-review-card">
      <button type="button" onClick={()=>openAssessmentPost(item,false)} className="w-full min-h-[66px] text-left space-y-1 rounded-md hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-sky-500">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1 space-y-1">
         <div className="text-xs text-slate-500">{item.campaign_name} · {platformLabel(item.platform)}</div>
         {String(item.model_version||'').toLowerCase()==='mock-fixture'&&<span className="inline-flex rounded border border-violet-200 bg-violet-50 px-2 py-0.5 text-[11px] text-violet-800">Synthetic QA example</span>}
         <p className="line-clamp-2 text-sm text-slate-700 whitespace-pre-wrap">{item.text_content||'No text available'}</p>
         <p className="text-xs text-[#146a8b]">View source and assessment →</p>
        </div>
        <div className="shrink-0 flex flex-col gap-1 items-end text-right" aria-label="Saved flag and sentiment indicators">
         <span className={'rounded-md border px-2 py-1 text-[11px] font-semibold '+((item.is_flagged??((item.potential_issues||[]).length>0))?'bg-amber-50 border-amber-300 text-amber-800':'bg-slate-50 border-slate-200 text-slate-600')}>{(item.is_flagged??((item.potential_issues||[]).length>0))?'⚑ Flagged · unverified':'Not flagged'}</span>
         <span className={'rounded-md border px-2 py-1 text-[11px] font-semibold '+(String(item.sentiment||'').toUpperCase()==='POSITIVE'?'bg-teal-50 border-teal-200 text-teal-800':String(item.sentiment||'').toUpperCase()==='NEGATIVE'?'bg-orange-50 border-orange-200 text-orange-800':'bg-slate-50 border-slate-200 text-slate-600')}>{['POSITIVE','NEUTRAL','NEGATIVE'].includes(String(item.sentiment||'').toUpperCase())?String(item.sentiment).toUpperCase():'UNCLASSIFIED'}</span>
         {reviewState(item)&&<span className={'text-[10px] max-w-[125px] '+reviewState(item).cls}>{reviewState(item).label}</span>}
        </div>
       </div>
     </button>
     <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2">
      <span className="text-[11px] text-slate-600">{needsOfficerReview(item)?'Officer review pending':item.flag_review_status==='FLAG_DISMISSED'?'Preliminary flag dismissed':item.flag_review_status==='FLAG_CONFIRMED'?'Preliminary flag reviewed':'Saved AI assessment'}</span>
      <button type="button" data-testid="inbox-review-ai-assessment" className="shrink-0 rounded-lg bg-[#8b2430] px-3 py-2 text-xs font-semibold text-white hover:bg-[#701a24] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#8b2430]" onClick={()=>openAssessmentPost(item,true)}>Review AI Assessment</button>
     </div>
    </div>)}
     {!filtered.length&&<p className="intel-card p-5 text-sm text-slate-500">{chosenLocation?'No assessed posts match this province in your authorized campaign scope. Source mentions are unverified until officer review.':inboxPagination.has_more?'No matching posts in the loaded set. Load older posts to continue searching.':'No campaign-assessed findings match this view yet. New Social Listening evidence will appear here after collection and assessment.'}</p>}
     {inboxPagination.has_more&&<button type="button" className="intel-ghost w-full py-3 font-semibold" disabled={loadingMore} onClick={loadOlderInboxPosts}>{loadingMore?'Loading older posts…':'Load 100 older posts'}</button>}
     {loadMoreError&&<p role="alert" className="text-sm text-red-700">{loadMoreError}</p>}
     {findings.length>0&&<p className="text-[11px] text-slate-500 px-1">List filters apply to loaded posts. Statistics represent all eligible evidence in the selected campaign and province scope.</p>}
    </div>
   </section>
   <div className="grid grid-rows-2 gap-3 xl:sticky xl:top-4 min-w-0">
   <aside className="intel-card p-4 space-y-4 h-full min-h-0" aria-label="Inbox statistics">
    <div><h4 className="font-semibold text-sm">Statistics</h4><p className="text-xs text-slate-500 mt-1">{fullStatistics?'All eligible posts · selected campaign scope':'Loading full statistics…'}</p></div>
    <div className="grid grid-cols-2 gap-2">
      <div className="rounded-lg bg-teal-50 p-3"><p className="text-xs text-teal-900">Total eligible posts</p><strong className="text-lg tabular-nums">{fullStatistics?fullPostCount.toLocaleString():'—'}</strong><p className="text-[10px] text-slate-500">Across all pages</p></div>
      <div className="rounded-lg bg-amber-50 p-3"><p className="text-xs text-amber-900">Potential violations</p><strong className="text-lg tabular-nums">{fullStatistics?fullFlagged.toLocaleString():'—'}</strong><p className="text-[10px] text-slate-500">Preliminary signals</p></div>
      <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Views</p><strong className="text-lg tabular-nums">{fullStatistics&&fullViews.reported?fullViews.value.toLocaleString():'—'}</strong><p className="text-[10px] text-slate-500">{fullStatistics?fullViews.reported.toLocaleString()+' / '+fullPostCount.toLocaleString():'—'} reported</p></div>
      <div className="rounded-lg bg-slate-50 p-3"><p className="text-xs text-slate-500">Engagement</p><strong className="text-lg tabular-nums">{fullStatistics&&fullEngagement.reported?fullEngagement.value.toLocaleString():'—'}</strong><p className="text-[10px] text-slate-500">{fullStatistics?fullEngagement.reported.toLocaleString()+' / '+fullPostCount.toLocaleString():'—'} reported</p></div>
    </div>
    <div className="space-y-2"><h5 className="text-xs font-semibold">Sentiment</h5>{[['POSITIVE','Positive','#a52a2f'],['NEUTRAL','Neutral','#8195a5'],['NEGATIVE','Negative','#d97706']].map(([key,label,color])=><div key={key} className="space-y-1"><div className="flex justify-between text-xs"><span>{label}</span><strong className="tabular-nums">{fullStatistics?fullSentiment[key]:'—'}</strong></div><div className="h-1.5 bg-slate-100 rounded-full overflow-hidden"><div className="h-full rounded-full" style={{width:fullStatistics&&fullPostCount?(fullSentiment[key]/fullPostCount*100)+'%':'0%',backgroundColor:color}}/></div></div>)}</div>
    <p className="text-[11px] text-slate-500">Metrics are summed only where providers reported them. Missing values are not treated as zero. Sentiment is based on stored assessments.</p>
   </aside>
   <section className="intel-card p-3 h-full min-h-0" aria-label="Channel distribution"><h4 className="text-sm font-semibold text-[#365269]">Channel distribution</h4><div className="mt-3">
    
    <p className="text-[11px] text-slate-500 mt-1">Across all eligible posts</p>
    <div className="flex justify-center py-3"><div className="w-28 h-28 rounded-full grid place-items-center" role="img" aria-label={platformCounts.map(x=>x.name+': '+x.count).join(', ')||'No platform data'} style={{background:fullStatistics&&fullPostCount?`conic-gradient(${platformCounts.map((x,i)=>{const start=platformCounts.slice(0,i).reduce((n,v)=>n+v.count,0)/fullPostCount*100;const end=(platformCounts.slice(0,i).reduce((n,v)=>n+v.count,0)+x.count)/fullPostCount*100;return platformColors[i%platformColors.length]+' '+start+'% '+end+'%'}).join(', ')})`:'#dce7ec'}}><div className="w-20 h-20 rounded-full bg-white flex flex-col items-center justify-center"><strong className="text-2xl text-[#365269]">{fullStatistics?fullPostCount.toLocaleString():'—'}</strong><span className="text-[10px] text-slate-500">posts</span></div></div></div>
    <div className="space-y-3 flex-1">{platformCounts.map((item,i)=><div key={item.name} className="space-y-1"><div className="flex justify-between gap-1 text-xs"><span className="truncate text-[#536d80]">{item.name}</span><span className="font-semibold tabular-nums">{item.count}</span></div><div className="w-full bg-slate-100 rounded-full h-1.5 overflow-hidden"><div className="h-full rounded-full" style={{width:fullStatistics&&fullPostCount?item.count/fullPostCount*100+'%':'0%',backgroundColor:platformColors[i%platformColors.length]}}/></div></div>)}{!platformCounts.length&&<p className="text-xs text-slate-500">No platforms in this view.</p>}</div>
    <p className="border-t pt-3 mt-4 text-[11px] text-slate-500">Distribution covers all eligible posts in the selected campaign scope, not just the current page. Flags are preliminary, not confirmed violations.</p></div>
   </section>
   </div>
   </div>

  </div>}
  {selected&&<div className="fixed inset-0 z-50 flex justify-end"><button type="button" aria-label="Close finding preview" className="absolute inset-0 bg-slate-900/40" onClick={()=>setSelected(null)}/>
   <section role="dialog" aria-modal="true" aria-label={reviewMode?'Human Review Centre':'Finding details'} className="relative bg-white w-full max-w-2xl h-full shadow-2xl flex flex-col">
    <div className="p-4 border-b flex flex-wrap justify-between gap-3 items-center">
     <div><h3 className="font-semibold">{reviewMode?'Human Review Centre':'Post preview · AI assessment'}</h3><p className="text-xs text-slate-500">Post #{selected.id} · Assessment v{selected.assessment_version||'—'}</p></div>
     <div className="flex flex-wrap gap-2">
      <button type="button" data-testid="inbox-toggle-review-centre" className={reviewMode?'intel-ghost text-xs':'intel-button text-xs'} onClick={()=>setReviewMode(true)}>Review AI Assessment</button>
      <button type="button" className={reviewMode?'intel-button text-xs':'intel-ghost text-xs'} onClick={()=>setReviewMode(false)}>Full details</button>
      <button type="button" aria-label="Close finding preview" className="intel-ghost text-xs" onClick={()=>setSelected(null)}>Close ×</button>
     </div>
    </div>
    <div className="p-4 overflow-y-auto space-y-3 text-sm">
      {String(selected.model_version||'').toLowerCase()==='mock-fixture'&&<div role="note" className="rounded-lg border border-violet-200 bg-violet-50 p-3 text-xs text-violet-900"><strong>Synthetic QA example.</strong> This is not a real social-media post. Officer review is required; do not treat this fixture as election evidence.</div>}
     <section id="inbox-human-review-evidence" tabIndex={-1} className="rounded-xl border border-[#dce6e8] bg-[#f5f9f9] p-4 space-y-2">
      <h4 className="font-bold text-sm text-[#7f3038]">Original source provenance</h4>
      <p className="text-xs text-slate-600">Source post ID: <code className="break-all">{selected.id||'Not supplied'}</code></p>
      <p className="text-xs text-slate-600">Platform: {platformLabel(selected.platform)} · Publisher: {selected.observed_handle||selected.author_name||'Not recorded'}</p>
      <p className="text-xs text-slate-600">Published: {selected.published_at||'Publication time not recorded'}</p>
      {safeOriginalUrl(selected.canonical_url)?<a href={safeOriginalUrl(selected.canonical_url)} target="_blank" rel="noopener noreferrer" className="inline-block text-xs font-semibold text-[#a52a2f] hover:underline">Open original source ↗</a>:<p className="text-xs text-amber-700">Source URL not available; do not treat this record as independently verifiable.</p>}
      {!/^\/demo(?:\/|$)/.test(window.location.pathname)&&selected.campaign_id&&
      <div className="mt-3 flex flex-wrap gap-2" data-i18n-exempt>
       <button type="button" className="intel-button inline-flex items-center gap-1" onClick={()=>
         onOpenCasework({sourceType:'SOCIAL',sourceId:String(selected.id),campaignId:String(selected.campaign_id),tab:'assignments'})}>
         <ClipboardList size={14}/>{language==='en'?'Assign / Transfer':'Tugaskan / Alihkan'}
       </button>
       <button type="button" className="intel-ghost inline-flex items-center gap-1 text-xs" onClick={()=>
         onOpenCasework({sourceType:'SOCIAL',sourceId:String(selected.id),campaignId:String(selected.campaign_id),tab:'reports'})}>
         <FileText size={14}/>{language==='en'?'Draft report':'Buat draf laporan'}
       </button>
      </div>}
     </section>
     {reviewMode&&<section data-testid="inbox-human-review-centre" className="rounded-xl border-2 border-[#a52a2f] bg-[#fffaf9] p-4 space-y-3" aria-label="Review AI Assessment guided controls">
      <h4 className="font-bold text-[#801b24]">Review AI Assessment · officer checklist</h4>
      <p className="text-xs text-slate-700">Check the original source against the AI suggestions, then select a review area to reach its existing correction and decision controls.</p>
      <div className="rounded-lg border bg-white p-3 text-xs space-y-1">
       <p><strong>AI relevance:</strong> {selected.relevance_label||'Not assessed'} · Confidence: {selected.relevance_confidence||'Not provided'}</p>
       <p><strong>Potential issue:</strong> {(selected.potential_issues||[]).length?'Preliminary signal · not verified':'No saved potential issue signal'}</p>
       <p><strong>Flag review:</strong> {selected.flag_review_status||((selected.is_flagged||(selected.potential_issues||[]).length)?'Awaiting review':'Not flagged')}</p>
       <p><strong>Incident location:</strong> {selected.incident_jurisdiction_review?.incident_jurisdiction_verified?'Officer reviewed':'Not officer verified'}</p>
      </div>
      <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
       {[["evidence","1. Original evidence"],["assessment","2. AI suggestions"],["sentiment","Correct sentiment"],["jurisdiction","Verify location"],["classification","Correct topic / concern"],["flag","Decide on issue flag"]].map(([part,label])=><button type="button" key={part} className="rounded-lg border border-[#deb6b8] bg-white px-2 py-3 text-left font-semibold text-[#801b24] hover:bg-[#fbeaec] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#8b2430]" onClick={()=>jumpToReview(part)}>{label}</button>)}
      </div>
      <p className="text-xs text-amber-900"><strong>Review decisions are saved individually.</strong> There is no overall approval button. The original AI assessment and source remain preserved; confirming a preliminary issue flag does not establish a legal violation.</p>
      {!selected.can_review_flag&&<p className="text-xs text-slate-700">Flag review requires human-validation permission. Other correction actions also enforce their own permissions.</p>}
     </section>}
     <p className="text-xs text-slate-500">{selected.campaign_name} · {platformLabel(selected.platform)}</p><p className="whitespace-pre-wrap">{selected.text_content||'No text available'}</p><div id="inbox-human-review-assessment" tabIndex={-1} className="border-t pt-3 space-y-2"><p><strong>Why relevant:</strong> <TranslatedIntelligenceText text={selected.explanation||'No explanation stored'}/></p><p><strong>AI assessment:</strong> {selected.relevance_label} · Confidence: {selected.relevance_confidence||'Not provided'}</p><p id="inbox-human-review-sentiment" tabIndex={-1}><strong>Saved sentiment:</strong> {selected.sentiment||'UNCLASSIFIED'} · Confidence: {selected.sentiment_confidence||'Not provided'}{selected.sentiment_explanation&&<> · <TranslatedIntelligenceText text={selected.sentiment_explanation}/></>} · {selected.sentiment_correction||selected.sentiment_model==='OFFICER_CORRECTION'?'Officer corrected':selected.sentiment_model?'AI processed':'Not sentiment-assessed'}</p><SentimentCorrection campaignId={selected.campaign_id} resultId={selected.id}
        value={selected.sentiment} canEdit={selected.can_correct_sentiment}
        onSaved={correction=>{
         const previous=String(selected.sentiment||'UNCLASSIFIED').toUpperCase();
         const patch=row=>({...row,sentiment:correction.sentiment,
           sentiment_confidence:'HUMAN_REVIEWED',sentiment_model:'OFFICER_CORRECTION',
           sentiment_explanation:correction.rationale,sentiment_correction:correction});
         setSelected(patch);
         setFindings(rows=>rows.map(row=>
           String(row.id)===String(selected.id)&&String(row.campaign_id)===String(selected.campaign_id)
           ?patch(row):row));
         setFullStatistics(old=>{
           if(!old?.sentiments||previous===correction.sentiment)return old;
           const next={...old.sentiments};
           if(next[previous]>0)next[previous]--;
           next[correction.sentiment]=(next[correction.sentiment]||0)+1;
           return {...old,sentiments:next};
         });
        }}/>
     {selected.sentiment_correction&&<p data-i18n-exempt lang={language==='en'?'en':'id'} className="text-xs text-green-700">
       {language==='en'?'Sentiment corrected by officer':'Sentimen dikoreksi petugas'}
       {selected.sentiment_correction.corrected_at?' · '+selected.sentiment_correction.corrected_at:''}
       {selected.sentiment_correction.rationale?' · '+selected.sentiment_correction.rationale:''}
      </p>}
     <p><strong>Location signals:</strong> {signalNames(selected.location_signals).join(', ')||'None'}</p>
     <div id="inbox-human-review-jurisdiction" tabIndex={-1} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-2" aria-label="Officer incident jurisdiction review">
      <p><strong>Human incident location:</strong> {selected.incident_jurisdiction_review?.incident_jurisdiction_verified?selected.incident_jurisdiction_review.incident_province:'Not verified'} · {selected.incident_jurisdiction_review?.decision||'UNREVIEWED'} · Profile location does not establish incident jurisdiction.</p>
      <p data-testid="reviewed-regency-city"><strong>Human Kabupaten/Kota decision:</strong> {selected.incident_jurisdiction_review?.regency_city_review?.incident_regency_city_verified?selected.incident_jurisdiction_review.regency_city_review.incident_regency_city:'Not verified'} · {selected.incident_jurisdiction_review?.regency_city_review?.decision||'UNREVIEWED'} · Review is separate from regional access.</p>
      <button type="button" className="intel-ghost text-xs" disabled={jurisdictionReadinessBusy} onClick={()=>loadJurisdictionReadiness()}>View campaign jurisdiction readiness (free)</button>
      {jurisdictionReadiness&&<div data-testid="campaign-jurisdiction-readiness" className="rounded border border-slate-200 bg-white p-2 space-y-1">
       <p><strong>Jurisdiction review snapshot (read-only):</strong> {jurisdictionReadiness.counts?.authorized_sources||0} accessible posts from the latest {jurisdictionReadiness.sampled_link_count||0} campaign links, maximum {jurisdictionReadiness.scan_limit||0}.</p>
       <p>Relevant: {jurisdictionReadiness.counts?.relevant_sources||0} · No explicit city cue: {jurisdictionReadiness.counts?.no_explicit_city_candidate||0} · Multiple city cues: {jurisdictionReadiness.counts?.multiple_city_candidates||0} · Multiple provinces: {jurisdictionReadiness.counts?.multi_province_candidates||0}</p>
       <p>Officer city confirmations: {jurisdictionReadiness.counts?.city_confirmed||0} · Rejected: {jurisdictionReadiness.counts?.city_rejected||0} · Stale/conflicted: {jurisdictionReadiness.counts?.city_stale_or_conflicted||0} · Awaiting review: {jurisdictionReadiness.counts?.city_unreviewed||0}</p>
       {jurisdictionReadiness.more_evidence_may_exist&&<p role="status">Additional campaign posts exist beyond this window; these are not full-corpus totals.</p>}
       <div className="flex flex-wrap gap-2" data-testid="jurisdiction-review-pagination">
        {jurisdictionReadiness.page_cursor&&<button type="button" disabled={jurisdictionReadinessBusy} className="intel-ghost text-xs" onClick={()=>loadJurisdictionReadiness()}>Back to latest 30</button>}
        {jurisdictionReadiness.next_cursor&&<button type="button" disabled={jurisdictionReadinessBusy} className="intel-ghost text-xs" onClick={()=>loadJurisdictionReadiness(jurisdictionReadiness.next_cursor)}>Inspect older 30 campaign links</button>}
       </div>
       <p className="text-amber-900">Decision coverage and source cues do not measure actual geolocation accuracy or client acceptance.</p>
       <div data-testid="jurisdiction-officer-review-leads" className="space-y-1">
        <p><strong>Officer review leads (sample only, prioritized):</strong> {(jurisdictionReadiness.officer_review_leads||[]).length}</p>
        {(jurisdictionReadiness.officer_review_leads||[]).map(item=><div key={item.canonical_source_id} className="border-t border-slate-100 py-1">
         <p>{item.canonical_source_id} · {String(item.priority||'').replaceAll('_',' ')} · {item.current_city_decision}</p>
         <p>{(item.candidate_regency_cities||[]).join(', ')||'No explicit city cue'}</p>
         <button type="button" className="intel-ghost text-xs" disabled={reviewLeadBusy} onClick={()=>openJurisdictionReviewLead(item.result_id)}>Inspect source in Inbox</button>
         {item.original_source_url&&<a className="ml-2 underline" target="_blank" rel="noopener noreferrer" href={item.original_source_url}>Open saved original post</a>}
        </div>)}
        {jurisdictionReadiness.review_leads_truncated&&<p role="status">Only the highest priority review leads from the bounded sample are shown.</p>}
        <p>These are officer investigation leads, not an approval queue or proof of a real-world location.</p>
       </div>
      </div>}
      <button type="button" className="intel-ghost text-xs" disabled={regencyHistoryBusy} onClick={loadRegencyReviewHistory}>View officer Kabupaten/Kota decision history</button>
      {regencyReviewHistory&&<div data-testid="regency-review-history" className="rounded border border-slate-200 bg-white p-2 text-xs space-y-1">
       <p>Append-only officer decision history (most recent first). Historical decisions are not current jurisdiction verification.</p>
       {(regencyReviewHistory.history||[]).length===0?<p>No previous city reviews.</p>:(regencyReviewHistory.history||[]).map(item=><div key={item.event_id} className="border-b border-slate-100 py-1">
        <p>{item.decision} · {item.regency_city||'No city confirmed'} · {item.reviewed_at_utc||'Time unavailable'} · Officer {item.reviewed_by}</p>
        <p>Rationale: {item.rationale}</p>
       </div>)}
       {regencyReviewHistory.history_may_be_truncated&&<p>Only the latest decisions are shown.</p>}
      </div>}
      <button type="button" className="intel-ghost text-xs" disabled={jurisdictionBusy} onClick={previewIncidentJurisdiction}>Preview source-grounded location (free)</button>
      {jurisdictionPreview&&<div className="space-y-1"><p>Source-grounded incident province candidates (unverified): {(jurisdictionPreview.source_context_provinces_unverified||[]).join(', ')||'None identified'} · Assessment relevant: {jurisdictionPreview.source_post_relevance_assessed?'Yes':'No'}</p>{jurisdictionPreview.incident_kabupaten_kota_preview&&<div data-testid="incident-regency-candidates" className="rounded border border-slate-200 bg-white p-2 space-y-1">
       <p><strong>Kabupaten/Kota incident candidates (unverified):</strong> {jurisdictionPreview.incident_kabupaten_kota_preview.candidate_count||0} matched from explicit source wording.</p>
       {(jurisdictionPreview.incident_kabupaten_kota_preview.candidates||[]).length>0?<ul className="list-disc pl-4">{jurisdictionPreview.incident_kabupaten_kota_preview.candidates.map(item=><li key={item.regency_city_code}>{item.regency_city} · {item.province} (source: "{item.evidence_phrase}")</li>)}</ul>:<p>No explicit incident Kabupaten/Kota identified; absence is not proof the incident is province-wide.</p>}
       {jurisdictionPreview.incident_kabupaten_kota_preview.multiple_regency_candidates&&<p role="status">Multiple regency/city candidates require separate officer review; do not assume a single incident location.</p>}
       {jurisdictionPreview.incident_kabupaten_kota_preview.multiple_provinces&&<p role="alert">Candidates span multiple provinces. Do not confirm one province from this preview alone.</p>}
       <p className="text-slate-500">Source cues only. This cannot confirm Kabupaten/Kota, change regional access, or authorize a geographic reassignment.</p>
       {selected.can_review_flag&&jurisdictionPreview.source_post_relevance_assessed&&<div className="flex flex-wrap gap-2">
        <button type="button" className="intel-ghost text-xs" disabled={jurisdictionBusy||(jurisdictionPreview.incident_kabupaten_kota_preview.candidates||[]).length!==1} onClick={()=>reviewIncidentRegency('CONFIRMED',jurisdictionPreview.incident_kabupaten_kota_preview.candidates[0])}>Verify selected Kabupaten/Kota</button>
        <button type="button" className="intel-ghost text-xs" disabled={jurisdictionBusy} onClick={()=>reviewIncidentRegency('REJECTED',jurisdictionPreview.incident_kabupaten_kota_preview.candidates?.[0])}>Reject Kabupaten/Kota cue</button>
       </div>}
       <p className="text-slate-500">Unverified source cues are only evidence for a separate human review; verified city decisions are recorded in the existing append-only audit history.</p>
       {jurisdictionPreview.related_incident_place_mentions&&<div data-testid="related-incident-place-mentions" className="rounded border border-slate-200 p-2 space-y-1">
        <p><strong>Other saved campaign posts mentioning these places (review leads):</strong></p>
        {(jurisdictionPreview.related_incident_place_mentions.candidate_matches||[]).map(group=><div key={group.regency_city_code}>
         <p>{group.regency_city}: {group.related_mention_count||0} additional source mentions · Platforms: {(group.distinct_platforms||[]).join(', ')||'None'}</p>
         {group.cross_platform_review_lead&&<p>Cross-platform review lead; distinct platforms alone do not verify independent reports.</p>}
         {group.within_72_hours_count>0&&<p>{group.within_72_hours_count} source(s) published within 72 hours of this post; time proximity does not prove the same event.</p>}
         {(group.related_mentions||[]).length>0&&<ul className="list-disc pl-4">{group.related_mentions.map(mention=><li key={mention.canonical_source_id}>{mention.platform} · {mention.canonical_source_id} · {String(mention.publication_window_status||'UNKNOWN_PUBLICATION_TIME').replaceAll('_',' ').toLowerCase()}{mention.original_source_url&&<a className="ml-2 underline" href={mention.original_source_url} target="_blank" rel="noopener noreferrer" aria-label={'Open original source '+mention.canonical_source_id}>Open original source</a>}</li>)}</ul>}
        </div>)}
        {jurisdictionPreview.related_incident_place_mentions.truncated_possible&&<p role="status">Related source scan is capped; additional posts may exist.</p>}
        <p className="text-amber-900">Matching a location in another post does not prove the same incident or independent corroboration. Human review is required.</p>
       </div>}
      </div>}{selected.can_review_flag&&jurisdictionPreview.source_post_relevance_assessed&&<div className="flex flex-wrap gap-2"><button type="button" className="intel-ghost text-xs" disabled={jurisdictionBusy||(jurisdictionPreview.source_context_provinces_unverified||[]).length!==1} onClick={()=>confirmIncidentJurisdiction('CONFIRMED')}>Verify incident province</button><button type="button" className="intel-ghost text-xs" disabled={jurisdictionBusy} onClick={()=>confirmIncidentJurisdiction('REJECTED')}>Reject location cue</button></div>}</div>}
      {jurisdictionMessage&&<p role="status" className="text-slate-600">{jurisdictionMessage}</p>}
     </div><p><strong>Communication context (review hint):</strong> {selected.processing_hints?.communication_context?.category||'UNRESOLVED'} · Actionability not established; existing AI and human decisions remain unchanged.</p><p><strong>Topic suggestions (text-only):</strong> {(selected.processing_hints?.topic_suggestions||[]).join(', ')||'None'}</p><p><strong>Province mentions (not verified incident location):</strong> {(selected.processing_hints?.province_mentions||[]).join(', ')||'None'}</p><p><strong>Candidate signals:</strong> {signalNames(selected.candidate_signals).join(', ')||'None'}</p>{(selected.topic_labels||[]).length>0&&<p><strong>AI topic classification:</strong> {selected.topic_labels.join(', ')} · Based on saved assessment, not keyword hints.</p>}
     {selected.can_review_flag&&<section id="inbox-human-review-classification" tabIndex={-1} className="rounded-lg border border-teal-200 p-3 space-y-2" aria-label="Officer classification corrections">
      <h4 className="font-semibold">Officer topic / Public Concerns correction</h4>
      <p className="text-xs text-slate-500">Creates a new audited assessment version. Does not replace the original AI output or prove wrongdoing.</p>
      <select aria-label="Correction type" className="intel-input w-full" value={correctionType} onChange={e=>setCorrectionType(e.target.value)}><option value="TOPICS">Correct topic classification</option><option value="PUBLIC_CONCERN">Record source-grounded Public Concern</option></select>
      {correctionType==='TOPICS'?<div className="space-y-1">{['Electoral Operations','BAWASLU Reputation'].map(topic=><label className="flex gap-2 items-center text-xs" key={topic}><input type="checkbox" checked={correctionTopics.includes(topic)} onChange={e=>setCorrectionTopics(old=>e.target.checked?[...old,topic]:old.filter(x=>x!==topic))}/>{topic}</label>)}<p className="text-xs text-slate-500">Leave both unchecked to remove unsupported topic labels.</p></div>:<><textarea aria-label="Verbatim concern evidence" className="intel-input w-full" value={correctionQuote} onChange={e=>setCorrectionQuote(e.target.value)} placeholder="Copy a verbatim source excerpt (15+ characters)" rows={2}/><input aria-label="Public concern description" className="intel-input w-full" value={correctionConcern} onChange={e=>setCorrectionConcern(e.target.value)} placeholder="Concise description of the public concern"/></>}
      <textarea aria-label="Officer correction rationale" className="intel-input w-full" rows={2} value={correctionRationale} onChange={e=>setCorrectionRationale(e.target.value)} placeholder="Independent review rationale (15+ characters)" />
      <button type="button" className="intel-button" disabled={correctionBusy||correctionRationale.trim().length<15||(correctionType==='PUBLIC_CONCERN'&&(correctionQuote.trim().length<15||correctionConcern.trim().length<10))} onClick={saveOfficerClassification}>{correctionBusy?'Saving…':'Save officer classification review'}</button>
      {correctionMessage&&<p role="status" className="text-xs">{correctionMessage}</p>}
     </section>}
     {(selected.public_concern_signals||[]).length>0&&<section className="rounded-lg border border-amber-200 bg-amber-50 p-3 space-y-1"><strong>Public Concerns · unverified source quotations</strong>{selected.public_concern_signals.map((item,i)=><p key={i} className="text-xs">“{item.evidence_quote}” · {item.concern}</p>)}</section>}
     {selected.attention_assessment?.status==='AI_ASSESSMENT_UNVERIFIED'&&<p><strong>AI Needs Attention suggestion:</strong> Seriousness {selected.attention_assessment.seriousness} · Urgency {selected.attention_assessment.urgency} · Human triage required, not an automatic order.</p>}
     {(selected.player_summaries||[]).length>0&&<section className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-1" aria-label="AI player summary drafts"><strong>Source-referenced AI summary drafts</strong>{selected.player_summaries.map((item,i)=><p key={i} className="text-xs"><strong>{item.player}:</strong> <TranslatedIntelligenceText text={item.summary}/> <span className="text-slate-500">Evidence: “{item.source_quote}” · Human verification required</span></p>)}</section>}
     <p><strong>Canonical Watchlist candidate IDs:</strong> {(selected.canonical_candidate_ids||[]).join(', ')||'Not resolved'} · Alias matches require human verification.</p><p><strong>Potential issue categories:</strong> {[...new Set((selected.potential_issues||[]).map(x=>x.category_name).filter(Boolean))].join(', ')||'None flagged'}</p>{(selected.issue_review_leads||[]).length>0&&<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs" role="note" aria-label="Text-only review cues"><p className="font-semibold">Keyword review cues (not violation flags)</p><p>{[...new Set(selected.issue_review_leads.map(x=>x.category_name).filter(Boolean))].join(', ')}</p><p>Text patterns require independent confirmation and do not enter the Potential Violations or Needs Attention queues automatically.</p>
      {selected.can_review_flag&&!selected.is_flagged&&!(selected.potential_issues||[]).length&&
       <div className="space-y-2 mt-2">{selected.issue_review_leads.map((lead,i)=>
        <div key={i} className="border-t border-slate-200 pt-2"><p className="italic">“{lead.evidence_quote}”</p>
         <button type="button" className="intel-ghost text-xs" disabled={reviewBusy}
          onClick={()=>selectKeywordCueForReview(lead)}>Escalate source cue for officer review</button>
        </div>)}</div>}
     </div>}{(selected.potential_issues||[]).length>0&&<div className="rounded-lg border border-amber-200 bg-amber-50/50 p-3 space-y-2" aria-label="Potential issue evidence"><h4 className="text-sm font-semibold">Why this was flagged · preliminary evidence</h4>{issueGroups(selected.potential_issues).map(([category,signals])=><div key={category} className="text-xs space-y-2"><p className="font-semibold">{category} · {signals.length} {signals.length===1?'signal':'signals'} · Unverified</p>{signals.map((signal,index)=><div key={index} className="pl-2 border-l-2 border-amber-400 space-y-1"><p className="font-medium">{signal.signal_type==='REPORTED_INCIDENT'?'Reported incident · '+(signal.time_context||'UNKNOWN').toLowerCase():'Potential violation'}</p>{signal.evidence_quote&&<blockquote className="whitespace-pre-wrap"><span>{language==='id'?'Kutipan sumber: ':'Source excerpt: '}</span>“{signal.evidence_quote}”</blockquote>}<p><TranslatedIntelligenceText text={signal.explanation||'Requires human review against the original source.'}/></p></div>)}</div>)}<p className="text-xs text-amber-800">Source-supported text is not proof of a legal violation. Verify independently before acting.</p></div>}{(selected.potential_issues||[]).some(x=>x.signal_provenance==='LEGACY_MISSING_TYPE')&&<p className="text-xs text-amber-700" role="note">Legacy AI signal (original type missing) · Source quotation validated · Human verification required</p>}<p className="text-xs text-slate-500">Assessment v{selected.assessment_version} · Model {selected.model_version||'unspecified'} · Human verification required</p></div>
    {<div id="inbox-human-review-flag" tabIndex={-1} className="border-t pt-3 space-y-3">
     <h4 className="font-semibold">Human flag review</h4>
     <p className="text-xs text-slate-500">Flag decisions do not establish legal violations and do not change the original AI assessment.</p>
     <p className="text-xs">Current status: <strong data-testid="flag-review-current-status" data-i18n-exempt="true" aria-live="polite">{
      (reviewNotice&&typeof reviewNotice==='object'?reviewNotice.decision:null)
      ||acknowledgedReview.current.get(String(selected.campaign_id)+':'+String(selected.id))
      ||selected.flag_review_status
      ||((selected.is_flagged||(selected.potential_issues||[]).length>0)?'Awaiting review':'Not flagged for violation')
     }</strong></p>
     {(selected.flag_review_history||[]).length>0&&<details className="text-xs"><summary className="cursor-pointer font-semibold">Review history ({selected.flag_review_history.length} most recent)</summary><ol className="mt-2 space-y-2">{selected.flag_review_history.map((entry,index)=><li key={index} className="border-l-2 border-slate-200 pl-2"><strong>{entry.decision.replaceAll('_',' ')}</strong> · Assessment v{entry.assessment_version} · {entry.reviewed_at?new Date(entry.reviewed_at).toLocaleString():'Date unavailable'}<p className="text-slate-500">{entry.rationale}</p></li>)}</ol></details>}
     {selected.can_review_flag&&!(selected.potential_issues||[]).length&&!selected.is_flagged&&<div className="border border-amber-200 rounded-lg p-3 space-y-2"><p className="text-xs font-semibold">Flag this relevant post manually</p><p className="text-xs text-slate-500">Preliminary human concern only — not a legal finding.</p><label htmlFor="manual-issue-category" className="text-xs">Issue category</label><select id="manual-issue-category" className="intel-input w-full" value={manualCategory} onChange={e=>setManualCategory(e.target.value)}><option value="">Select active category</option>{issueCategories.map(category=><option key={category.id} value={category.id}>{category.name}</option>)}</select><label htmlFor="manual-flag-rationale" className="text-xs">Reason (at least 10 characters)</label>{manualCue?.post_id===String(selected.id)&&manualCue?.campaign_id===String(selected.campaign_id)&&
      manualCue?.category_id===String(manualCategory)&&
      <p className="text-xs text-amber-800">Selected unverified source cue: “{manualCue.source_quote}” · This does not verify a legal violation.</p>}
     <textarea id="manual-flag-rationale" className="intel-input w-full" value={manualRationale} onChange={e=>setManualRationale(e.target.value)} maxLength={1500} placeholder="Your independent evidence assessment and reason for further investigation (required)"/><button type="button" className="intel-button" disabled={reviewBusy||!manualCategory||manualRationale.trim().length<10} onClick={submitManualFlag}>Flag for investigation</button></div>}
     {selected.can_review_flag&&((selected.potential_issues||[]).length>0||selected.is_flagged)&&<><label className="block text-xs font-semibold" htmlFor="flag-review-decision">Decision</label>
      <select id="flag-review-decision" className="intel-input w-full" value={reviewDecision} onChange={e=>setReviewDecision(e.target.value)}><option value="">Select a decision</option><option value="FLAG_CONFIRMED">Confirm preliminary flag</option><option value="FLAG_DISMISSED">Dismiss preliminary flag</option><option value="FURTHER_INVESTIGATION">Request further investigation</option></select>
      <label className="block text-xs font-semibold" htmlFor="flag-review-rationale">Reason for decision (minimum 10 characters)</label>
      <textarea id="flag-review-rationale" className="intel-input w-full" rows={3} maxLength={1500} value={reviewRationale} onChange={e=>setReviewRationale(e.target.value)} placeholder="Explain the evidence supporting this decision"/>
      <button type="button" className="intel-button" disabled={reviewBusy||!reviewDecision||reviewRationale.trim().length<10} onClick={submitFlagReview}>{reviewBusy?'Saving…':'Save human review'}</button>
     </>}{!selected.can_review_flag&&<p className="text-xs text-slate-500">Human validation permission is required for review actions.</p>}
     {reviewError&&<p role="alert" className="text-xs text-red-700">{reviewError}</p>}
     {reviewNotice&&<p role="status" className="text-xs text-green-700">{
       typeof reviewNotice==='string'?reviewNotice:reviewNotice.message
      }</p>}
    </div>}
   </div>
   </section>
  </div>}
  <details hidden className="hidden" aria-label="AI operations and diagnostics"><summary className="cursor-pointer text-sm font-semibold py-1">AI operations &amp; diagnostics <span className="text-xs font-normal text-slate-500">· Internal tools</span></summary><div className="mt-3 space-y-3">
  <div className="intel-card p-3 space-y-2"><div className="flex flex-wrap items-center gap-2"><strong className="text-sm">AI backlog · controlled review</strong><button type="button" className="intel-ghost text-xs" disabled={backlogBusy||!campaign} onClick={previewBacklog}>Preview existing posts (free)</button></div>
  {backlog&&<div className="text-xs space-y-1"><p>{backlog.unassessed} pending links in this campaign · up to {backlog.batch_limit} AI requests this batch · 0 SocialCrawl credits.</p><p>AI provider: {backlog.ai_key_configured?'configured':'not configured'} · AI token costs vary by usage. No assessment is started by preview.</p><button className="intel-button text-xs" type="button" disabled={backlogBusy||!backlog.ai_key_configured||!backlog.batch_limit} onClick={startBacklog}>Confirm and assess up to {backlog.batch_limit} posts</button></div>}
  {backlogStatus&&<p className="text-xs" role="status">{backlogStatus}</p>}
  {(watchProgress||watchSnapshot)&&<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2" role="status" aria-live="polite">
   <div className="flex justify-between gap-2 text-xs"><strong>Manual AI status</strong><span>{watchProgress?'Updating every 20 seconds':'Updates paused'}</span></div>
   <div className="flex flex-wrap gap-4 text-xs"><span>Pending: {watchSnapshot?.PENDING??'—'}</span><span>Processing: {watchSnapshot?.PROCESSING??'—'}</span><span>Completed: {watchSnapshot?.COMPLETED??'—'}</span><span>Failed: {watchSnapshot?.FAILED??'—'}</span></div>
   <p className="text-[11px] text-slate-500">Campaign-wide stored job counts, not a batch percentage. Status checks make no paid AI or crawl requests.</p>
   <button type="button" className="intel-ghost text-xs" onClick={()=>setWatchProgress(v=>!v)}>{watchProgress?'Pause updates':'Resume free updates'}</button>
  </div>}</div>
  {campaign&&<div className="intel-card p-3 space-y-2"><div className="flex flex-wrap gap-2 items-center"><strong className="text-sm">Automatic AI worker readiness · free check</strong><button type="button" className="intel-ghost text-xs" disabled={readinessBusy} onClick={async()=>{setReadinessBusy(true);try{const r=await base44.functions.invoke('socialListening',{action:'campaignAIWorkerReadiness',id:campaign,data:{}});setReadiness(r.data)}catch(e){setReadiness({error:e.response?.data?.detail||e.message})}finally{setReadinessBusy(false)}}}>Check readiness (free)</button></div>{readiness&&<p className="text-xs text-slate-600" role="status">{readiness.error||('Auto screening: '+(readiness.automatic_screening_enabled?'ON':'OFF')+' · Worker: '+(readiness.worker_enabled?'ON':'OFF')+' · Provider: '+(readiness.ai_provider_configured?'Configured':'Unavailable')+' · Database reservation: '+(readiness.database_supports_reservations?'Supported':'Unsupported')+' · Daily reserved: '+readiness.daily_reserved+'/'+readiness.daily_request_limit+' · Lifetime reserved: '+readiness.lifetime_reserved+'/'+readiness.lifetime_request_limit+' · '+(readiness.ready_to_process?'Ready if enabled':'Not enabled or limits incomplete'))}</p>}</div>}
  {jobCounts&&<div className="intel-card p-3 space-y-2" aria-label="AI job progress"><h3 className="text-sm font-semibold">AI job progress · stored status</h3><div className="grid grid-cols-2 sm:grid-cols-4 gap-2">{[['Pending','PENDING'],['Processing','PROCESSING'],['Completed','COMPLETED'],['Failed','FAILED']].map(([label,key])=><div key={key} className="rounded-md bg-slate-50 p-2"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold">{jobCounts[key]||0}</p></div>)}</div><p className="text-xs text-slate-500">Job status is read-only and does not initiate provider calls. Reload to refresh.</p></div>}
  {reconciliation&&reconciliation.unassessed_without_job>0&&campaign&&<div className="intel-card p-3 flex flex-wrap items-center gap-3"><span className="text-xs text-slate-600">{reconciliation.unassessed_without_job} unassessed evidence records lack a job.</span><button type="button" className="intel-ghost text-xs" disabled={reconBusy} onClick={async()=>{setReconBusy(true);setReconNotice('');try{const r=await base44.functions.invoke('socialListening',{action:'campaignAssessmentJobReconcile',id:campaign,data:{}});setReconNotice((r.data.created_pending_jobs||0)+' missing pending job(s) created. Refresh to verify. No AI calls.')}catch(e){setReconNotice(e.response?.data?.detail||e.message)}finally{setReconBusy(false)}}}>Create missing jobs (free)</button>{reconNotice&&<span role="status" className="text-xs">{reconNotice}</span>}</div>}
  {reconciliation&&<div className="intel-card p-3 space-y-2" aria-label="AI assessment job reconciliation"><h3 className="text-sm font-semibold">Job / assessment reconciliation · read-only</h3><div className="grid grid-cols-2 sm:grid-cols-4 gap-2">{[['Unassessed without job','unassessed_without_job'],['Assessed without job','assessed_without_job'],['Pending job already assessed','pending_job_with_assessment'],['Completed job unassessed','completed_job_without_assessment']].map(([label,key])=><div key={key} className="rounded-md bg-slate-50 p-2"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold">{reconciliation[key]||0}</p></div>)}</div><p className="text-xs text-slate-500">Job and assessment counts use different records. These are reconciliation categories, not additional evidence. No data is changed or AI called.</p></div>}
  {violationDiagnostics&&<div className="intel-card p-3 space-y-2" aria-label="Potential violation diagnostics">
   <h3 className="text-sm font-semibold">Potential violation diagnostics · read only</h3>
   <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">{[['Relevant assessments','assessed_relevant'],['Relevant with no accepted flag','relevant_without_signal'],['Relevant with valid flag','relevant_with_valid_signal'],['Relevant with rejected signals','relevant_with_rejected_signal'],['Raw AI signals','raw_signals'],['Rejected signals','rejected_signals'],['Active issue categories','active_issue_categories']].map(([label,key])=><div key={key} className="rounded-md bg-slate-50 p-2"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold">{violationDiagnostics[key]??0}</p></div>)}</div>
   {(violationDiagnostics.rejected_signals??0)>0&&<div className="border-t border-slate-200 pt-2"><p className="text-xs font-semibold mb-2">Why AI signals were rejected</p><div className="grid grid-cols-2 sm:grid-cols-3 gap-2">{[['Invalid / inactive category','invalid_category'],['Invalid signal type','invalid_signal_type'],['Missing / short quote','missing_or_short_quote'],['Quote not in source','quote_not_in_source'],['Malformed signal','malformed_signal']].map(([label,key])=><div key={key} className="rounded-md bg-slate-50 p-2"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold">{violationDiagnostics.rejection_reasons?.[key]??0}</p></div>)}</div></div>}
   {Object.keys(violationDiagnostics.rejected_type_values||{}).length>0&&<div className="border-t border-slate-200 pt-2" aria-label="Rejected stored signal types"><strong className="text-xs">Stored rejected signal types</strong><div className="flex flex-wrap gap-2 mt-2">{Object.entries(violationDiagnostics.rejected_type_values||{}).map(([type,count])=><span key={type} className="text-xs rounded-md bg-slate-50 border border-slate-200 px-2 py-1"><code>{type}</code>: {count}</span>)}</div><p className="text-xs text-slate-500 mt-1">Read only. Unknown types stay rejected until a source-supported compatibility rule is verified.</p></div>}
   <p className="text-xs text-slate-500">{violationDiagnostics.scope}. Unassessed, irrelevant and uncertain evidence is excluded from violation review. Rejected signals may have unsupported quotes or inactive categories. Zero accepted signals does not establish absence of actual violations. No provider credits used.</p>
  </div>}
  {assessmentCounts&&<div className="intel-card p-3 space-y-2" aria-label="AI assessment diagnostics"><h3 className="text-sm font-semibold">Assessment diagnostics · stored results</h3><div className="grid grid-cols-2 sm:grid-cols-5 gap-2">{[['Pending','PENDING'],['Relevant','RELEVANT'],['Irrelevant','IRRELEVANT'],['Uncertain','UNCERTAIN'],['Other','OTHER']].map(([label,key])=><div key={key} className="rounded-md bg-slate-50 p-2"><p className="text-xs text-slate-500">{label}</p><p className="font-semibold">{assessmentCounts[key]||0}</p></div>)}</div><p className="text-xs text-slate-500">{processingStatus}. This panel never triggers AI calls.</p></div>}
  <div className="intel-card p-3 space-y-3"><div className="flex flex-wrap gap-2 items-center"><strong className="text-sm">Assessment audit</strong><button type="button" className="intel-ghost text-xs" disabled={auditBusy} onClick={loadAudit}>{auditBusy?'Loading…':'Review AI decisions (free)'}</button></div>
   {auditError&&<p role="alert" className="text-sm text-red-600">{auditError}</p>}
   {auditOpen&&<p className="text-xs text-slate-600">Human correction records a new assessment version. Routine suggestions never silently change the AI label.</p>}
   {auditOpen&&<div className="max-h-96 overflow-y-auto space-y-3">{auditRows.map(x=><div key={x.campaign_id+'-'+x.result_id} className="border rounded-lg p-3 space-y-2 text-sm">
    <p className="text-xs text-slate-500">{x.campaign_name} · {x.relevance_label} · {x.confidence||'No confidence'} · v{x.assessment_version} · {x.model_version}</p>
    <p className="whitespace-pre-wrap">{x.text_content}</p><p><strong>Reason:</strong> <TranslatedIntelligenceText text={x.explanation||'No AI explanation recorded'}/></p>
    <p className="text-xs">Main: {(x.main_keywords||[]).join(', ')||'None'} · Secondary: {(x.secondary_keywords||[]).join(', ')||'None'}</p>
    {x.canonical_url&&<a className="text-blue-700 underline" href={x.canonical_url} target="_blank" rel="noopener noreferrer">Original source</a>}
    {x.can_correct&&<div className="space-y-2"><textarea className="intel-input w-full" rows={2} placeholder="Reason for human correction (minimum 10 characters)" value={correctionNotes[x.campaign_id+'-'+x.result_id]||''} onChange={e=>setCorrectionNotes(v=>({...v,[x.campaign_id+'-'+x.result_id]:e.target.value}))}/><div className="flex flex-wrap gap-2">{['RELEVANT','IRRELEVANT','UNCERTAIN'].map(d=><button type="button" className="intel-ghost text-xs" disabled={auditBusy} key={d} onClick={()=>correctAssessment(x,d)}>Correct to {d}</button>)}</div></div>}
   </div>)}{!auditRows.length&&<p className="text-sm text-slate-500">No stored assessments found.</p>}</div>}
  </div>
  <p className="text-xs text-slate-500">Uncertain assessments are retained in Assessment Audit; they are not silently rejected. AI batch status is not yet durable, so accepted requests should not be interpreted as completed until stored counts change.</p>

  </div></details>
 </section>
}
const pendingReview=x=>['Pending Review','Awaiting Validation'].includes(x.review_status);
const validated=x=>x.review_status==='Validated as Relevant Intelligence';
const triagePending=x=>{const t=x.triage_review||x.triage_review_status||{};const state=typeof t==='string'?t:t.state;const generated=typeof t==='object'?t.generated:!!state;return generated&&state&&state!=='REVIEW COMPLETE';};

function initialFilters(){const q=new URLSearchParams(window.location.search),f={};for(const key of ['entity','verification_status','review_status','priority','province','regency_city','platform','evidence_type','reviewer','source_type','supervision_signal','date','search']){const value=q.get(key);if(value)f[key]=value}if(q.get('view'))f.view=q.get('view');return f}

function StandardInbox(){
 const {t,label,language}=useLanguage();
 const demo=Boolean(window.__BAWASLU_DEMO_REPLICA__||window.__BAWASLU_LIVE_DEMO__);
 const [caseworkRequest,setCaseworkRequest]=useState(()=>{
  if(demo)return null;
  const q=new URLSearchParams(window.location.search);
  if(q.get('casework')==='1'||q.has('case_id')||(q.has('source_id')&&q.has('source_type'))){
   return {caseId:q.get('case_id')||'',sourceType:q.get('source_type')||'SOCIAL',
     sourceId:q.get('source_id')||'',campaignId:q.get('campaign_id')||'',
     tab:q.get('tab')||'assignments',queue:q.get('queue')||'all'};
  }
  return null;
 });
 const openCasework=details=>{if(!demo)setCaseworkRequest(details)};
 const closeCasework=()=>{
  setCaseworkRequest(null);
  if(new URLSearchParams(window.location.search).has('casework')||
     new URLSearchParams(window.location.search).has('case_id')){
   window.history.replaceState(null,'','/inbox');
  }
 };
 const {items,loading,error}=useIntel(),{items:entities}=useRegistry();
 const [f,setF]=useState(initialFilters),[sort,setSort]=useState('updated-desc');
 const pick=(key,value)=>setF(v=>({...v,[key]:value}));
 const unique=key=>[...new Set(items.flatMap(x=>['province','regency_city'].includes(key)?(x.geographic_assignments||[]).map(a=>a[key]).filter(Boolean):[x[key]]).filter(Boolean))].sort();
 const options={province:unique('province'),regency_city:unique('regency_city'),entity:entities.map(x=>x.name),platform:unique('platform'),evidence_type:['OBSERVED','INFERRED'],verification_status:['UNVERIFIED','HUMAN_VERIFIED'],supervision_signal:['NO SIGNAL IDENTIFIED','MONITOR','REVIEW RECOMMENDED','POTENTIAL REGULATORY ISSUE'],priority:PRIORITIES,reviewer:unique('assigned_reviewer'),review_status:unique('review_status'),source_type:unique('source_type')};
 const quickViews=[['',t('all_intelligence')],['pending-review',t('pending_review')],['validated',t('validated')],['unverified',t('unverified')],['jurisdiction-unresolved',t('jurisdiction_unresolved')],['triage-pending',t('ai_triage_waiting')]];
 const labelForKey={search:t('filter_search'),date:t('filter_date'),entity:t('filter_entity'),verification_status:t('filter_verification'),review_status:t('filter_review_status'),priority:t('filter_priority'),province:t('filter_province'),regency_city:t('filter_regency_city'),platform:t('filter_platform'),evidence_type:t('filter_evidence_type'),reviewer:t('filter_reviewer'),source_type:t('filter_source_type'),supervision_signal:t('filter_supervision_signal')};
 const filtered=useMemo(()=>items.filter(x=>{const text=(x.intelligence_id+' '+x.title+' '+x.original_content+' '+(x.related_entities||[]).join(' ')+' '+x.province+' '+x.regency_city+' '+(x.geographic_assignments||[]).map(a=>a.province+' '+a.regency_city).join(' ')).toLowerCase();const specialOk=!f.view||(f.view==='pending-review'&&pendingReview(x))||(f.view==='validated'&&validated(x))||(f.view==='unverified'&&(x.verification_status||(x.evidence_state==='VERIFIED'?'HUMAN_VERIFIED':'UNVERIFIED'))==='UNVERIFIED')||(f.view==='jurisdiction-unresolved'&&x.jurisdiction_confirmed!==true)||(f.view==='triage-pending'&&triagePending(x));return specialOk&&(!f.search||text.includes(f.search.toLowerCase()))&&(!f.date||x.created_date?.slice(0,10)===f.date)&&Object.keys(options).every(k=>!f[k]||(k==='entity'?x.related_entities?.includes(f[k]):k==='reviewer'?x.assigned_reviewer===f[k]:k==='supervision_signal'?x.supervision_screening?.supervision_signal===f[k]:k==='evidence_type'?(x.evidence_type||(['OBSERVED','INFERRED'].includes(x.evidence_state)?x.evidence_state:''))===f[k]:k==='verification_status'?(x.verification_status||(x.evidence_state==='VERIFIED'?'HUMAN_VERIFIED':'UNVERIFIED'))===f[k]:['province','regency_city'].includes(k)?(x.geographic_assignments||[]).some(a=>a[k]===f[k]):x[k]===f[k]))}),[items,f]);
 const sorted=useMemo(()=>[...filtered].sort((a,b)=>{if(sort==='updated-desc')return new Date(b.updated_date||b.created_date||0)-new Date(a.updated_date||a.created_date||0);if(sort==='created-desc')return new Date(b.created_date||0)-new Date(a.created_date||0);if(sort==='created-asc')return new Date(a.created_date||0)-new Date(b.created_date||0);if(sort==='priority'){const rank={Critical:4,High:3,Medium:2,Low:1};return(rank[b.priority]||0)-(rank[a.priority]||0)}if(sort==='id')return String(a.intelligence_id||'').localeCompare(String(b.intelligence_id||''));return 0}),[filtered,sort]);
 const counts=useMemo(()=>({'':items.length,'pending-review':items.filter(pendingReview).length,validated:items.filter(validated).length,unverified:items.filter(x=>(x.verification_status||(x.evidence_state==='VERIFIED'?'HUMAN_VERIFIED':'UNVERIFIED'))==='UNVERIFIED').length,'jurisdiction-unresolved':items.filter(x=>x.jurisdiction_confirmed!==true).length,'triage-pending':items.filter(triagePending).length}),[items]);
 const needsAction=useMemo(()=>items.filter(x=>x.jurisdiction_confirmed!==true||(x.geographic_mismatch?.status||x.geographic_mismatch_review?.status)==='pending'||triagePending(x)||pendingReview(x)).length,[items]);
 const activeFilters=Object.entries(f).filter(([k,v])=>k!=='view'&&v),clearOne=key=>setF(v=>({...v,[key]:''})),currentView=quickViews.find(([value])=>value===(f.view||''))?.[1]||t('all_intelligence');
 const recordScope=items.length===1?t('record_authorized_scope'):t('records_authorized_scope');
 return <div className="space-y-6 max-w-[1350px] mx-auto">
 <header className="rounded-2xl bg-gradient-to-r from-[#801b24] to-[#a52a2f] text-white p-6 md:p-8">
  <p className="text-[11px] uppercase tracking-[.18em] text-[#f1d9d6] font-extrabold">BAWASLU · Collection &amp; Triage</p>
  <h1 className="text-2xl md:text-3xl font-bold mt-2">{t('intelligence_inbox')}</h1>
  <p className="text-sm text-[#f9e9e6] mt-2">Review stored Social Listening evidence, distinguish AI suggestions from officer decisions, and preserve original sources.</p>
  <div className="mt-4 flex flex-wrap items-center gap-2 text-xs"><span className="rounded-full border border-white/30 bg-white/10 px-3 py-1.5">Source-linked findings</span><span className="rounded-full border border-white/30 bg-white/10 px-3 py-1.5">Human review audit trail</span><span className="rounded-full border border-white/30 bg-white/10 px-3 py-1.5">No implied legal verdict</span></div>
 </header>
 <Notice error={error}/>
 {!demo&&<div className="flex flex-wrap gap-2 items-center" data-i18n-exempt lang={language==='en'?'en':'id'}>
  <button type="button" className="intel-ghost inline-flex items-center gap-2" onClick={()=>openCasework({queue:'assigned_to_me'})}>
   <UserRoundCheck size={16}/>{language==='en'?'Assigned to me':'Tugas saya'}
  </button>
  <button type="button" className="intel-ghost inline-flex items-center gap-2" onClick={()=>openCasework({queue:'needs_my_review',tab:'reports'})}>
   <FileText size={16}/>{language==='en'?'Reports to review':'Laporan untuk ditinjau'}
  </button>
 </div>}
 <SocialEvidenceInbox onOpenCasework={openCasework}/>
 {caseworkRequest&&!demo&&<div role="dialog" aria-modal="true" aria-label={language==='en'?'Assignments and reports':'Penugasan dan laporan'}
    className="fixed inset-0 z-[80] flex justify-end" data-inbox-workflow-drawer>
    <button type="button" onClick={closeCasework} aria-label={language==='en'?'Close assignment workspace':'Tutup panel penugasan'} className="absolute inset-0 bg-slate-900/30"/>
    <section className="relative z-10 flex h-[100dvh] min-w-0 w-full max-w-[640px] flex-col overflow-hidden border-l border-[#dce4ec] bg-[#f7f9fb] shadow-2xl sm:rounded-l-2xl">
     <div className="z-20 flex shrink-0 items-center justify-between border-b border-[#e7e9ef] bg-white px-5 py-4">
      <div className="min-w-0 pr-3" data-i18n-exempt lang={language==='en'?'en':'id'}>
       <h2 className="text-base font-bold text-[#801b24]">{caseworkRequest.sourceId?
        (language==='en'?'Work with this post':'Tindak lanjut unggahan'):
        caseworkRequest.caseId?(language==='en'?'Review assignment':'Tinjau penugasan'):
        (language==='en'?'My work':'Pekerjaan saya')}</h2>
       <p className="mt-1 truncate text-xs text-[#64748b]">{caseworkRequest.sourceId?
        (language==='en'?'Source post #':'Unggahan #')+caseworkRequest.sourceId:
        (language==='en'?'Within Intelligence Inbox':'Di dalam Kotak Masuk Intelijen')}</p>
      </div>
      <button type="button" className="intel-ghost inline-flex items-center gap-1" onClick={closeCasework}>
       <X size={16}/>{language==='en'?'Close':'Tutup'}
      </button>
     </div>
     <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden px-4 py-5 sm:px-5">
      <Casework key={JSON.stringify(caseworkRequest)} embedded
       initialSource={caseworkRequest.sourceId?caseworkRequest:null}
       initialCaseId={caseworkRequest.caseId||null}
       initialTab={caseworkRequest.tab||'assignments'}
       initialQueue={caseworkRequest.queue||'all'}/>
     </div>
    </section>
   </div>}
 <details hidden className="hidden" aria-label="Legacy intelligence records and administrative review"><summary className="cursor-pointer font-semibold">Legacy intelligence records and administrative review</summary><div className="mt-4 space-y-4"><div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3"><div className="intel-card p-4"><p className="text-xs text-[#8192a3]">{t('inbox_needs_action')}</p><p className="text-2xl font-semibold mt-1">{needsAction}</p></div><div className="intel-card p-4"><p className="text-xs text-[#8192a3]">{t('inbox_pending_review')}</p><p className="text-2xl font-semibold mt-1">{counts['pending-review']}</p></div><div className="intel-card p-4"><p className="text-xs text-[#8192a3]">{t('inbox_unresolved_jurisdiction')}</p><p className="text-2xl font-semibold mt-1">{counts['jurisdiction-unresolved']}</p></div><div className="intel-card p-4"><p className="text-xs text-[#8192a3]">{t('inbox_triage_pending')}</p><p className="text-2xl font-semibold mt-1">{counts['triage-pending']}</p></div></div><p className="text-xs text-[#8192a3]">{t('inbox_summary_note')}</p>
 <div className="intel-card p-4"><div className="flex flex-wrap gap-2">{quickViews.map(([value,text])=><button key={value||'all'} type="button" className={(f.view||'')===value?'intel-button':'intel-ghost'} onClick={()=>pick('view',value)}>{text} <span className="opacity-70">({counts[value]||0})</span></button>)}</div></div>
 <div className="intel-card p-5 space-y-4"><div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3"><input className="intel-input sm:col-span-2" placeholder={t('search_placeholder')} aria-label={t('filter_search')} value={f.search||''} onChange={e=>pick('search',e.target.value)}/><input className="intel-input" type="date" aria-label={t('filter_date')} value={f.date||''} onChange={e=>pick('date',e.target.value)}/>
 {Object.entries(options).map(([key,values])=><select key={key} className="intel-input" aria-label={labelForKey[key]} value={f[key]||''} onChange={e=>pick(key,e.target.value)}><option value="">{t('all_prefix')} {labelForKey[key].toLowerCase()}</option>{values.map(v=><option key={v} value={v}>{label(v)}</option>)}</select>)}
 <select className="intel-input" aria-label={t('sort_intelligence_aria')} value={sort} onChange={e=>setSort(e.target.value)}><option value="updated-desc">{t('sort_recently_updated')}</option><option value="created-desc">{t('sort_newest_created')}</option><option value="created-asc">{t('sort_oldest_created')}</option><option value="priority">{t('sort_highest_priority')}</option><option value="id">{t('sort_intelligence_id')}</option></select></div>
 {(activeFilters.length>0||f.view)&&<div className="flex flex-wrap items-center gap-2">{f.view&&<span className="rounded-full bg-[#eaf4f7] px-3 py-1 text-xs font-semibold text-[#176e8e]">{t('view')}: {currentView}</span>}{activeFilters.map(([key,value])=><button key={key} type="button" onClick={()=>clearOne(key)} className="rounded-full bg-[#f5f7f9] px-3 py-1 text-xs text-[#536d80] hover:bg-[#edf2f5]">{labelForKey[key]||key}: {label(value)} ×</button>)}<button className="text-xs font-semibold text-[#126b8b]" onClick={()=>setF({})}>{t('clear_all_filters')}</button></div>}</div>
 {new URLSearchParams(window.location.search).get('jurisdiction')==='pending'&&<p role="status" className="text-sm">{t('submitted_jurisdiction')}</p>}
 {loading?<p className="text-sm text-[#77899b]">{t('loading_intelligence')}</p>:error?null:<IntelligenceTable items={sorted}/>}</div></details></div>;
}

// Gate 1 is a dedicated, officer-facing lane inside /inbox. Unlike the
// standard feed, it can retrieve authorized excluded/unassessed evidence.
export default function Inbox(){
 const location=useLocation();
 const params=new URLSearchParams(location.search);
 // Existing assignment/report deep links still use the legacy casework drawer.
 // Ordinary Inbox URLs now open the dedicated Gate 1 Human Review workbench.
 const legacyCasework=params.get('casework')==='1'||params.has('case_id')||
  (params.has('source_id')&&params.has('source_type'));
 if(legacyCasework)return <StandardInbox/>;
 if(params.get('gate1')!=='1'){
  params.set('gate1','1');
  return <Navigate to={{pathname:'/inbox',search:'?'+params.toString(),hash:location.hash}} replace/>;
 }
 return <InboxHumanReview/>;
}
