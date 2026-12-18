import {useEffect,useRef,useState} from 'react';
import {fetchReviewPage,reviewPageRange} from './reviewQueuePagination.mjs';
import {base44} from '@/api/base44Client';
import Gate1FullWorkbench from './Gate1FullWorkbench';
import Gate1OfficerValuesV1880 from './Gate1OfficerValuesV1880';
import Gate1OperationalRelevance from './Gate1OperationalRelevance';
import {useLanguage} from '@/lib/LanguageContext';
import {Layers3,AlertTriangle,UserRound,Search,ArrowUpDown,ChevronLeft,ChevronRight,SlidersHorizontal,CalendarDays,CheckCircle2,FileText,ExternalLink,Youtube,Instagram,Facebook,Music2,Globe,Twitter} from 'lucide-react';
import {captureReviewScope,readScopedReview,completeScopedReview} from './reviewRequestScope.mjs';
import AssessmentReviewProjection from './AssessmentReviewProjection';
import OfficerReferenceDropdown from './OfficerReferenceDropdown';
import {basisOptions,basisLabel,provinceOptions,regencyOptions,findProvince,changeProvince,changeRegency} from './officerDecisionReferences.mjs';

const copy=(data)=>String(data||'');
const formatCaseAuditValue=(raw,field,language='en')=>{
  const missing=language==='id'?'Tidak tercatat':'Not recorded';
  if(raw===null||raw===undefined||String(raw).trim()===''||String(raw).trim()==='—')return missing;
  if(field==='correction_basis')return basisLabel(raw,language).replaceAll('_',' ');
  let value=raw;
  if(typeof raw==='string'){
    const trimmed=raw.trim();
    if(['unavailable','null','undefined','n/a'].includes(trimmed.toLowerCase()))return missing;
    if(trimmed.startsWith('{')||trimmed.startsWith('[')){try{value=JSON.parse(trimmed)}catch{return trimmed}}
    else return trimmed.replaceAll('_',' ');
  }
  if(Array.isArray(value)){
    const entries=value.map(item=>{
      if(typeof item==='string')return item;
      if(item&&typeof item==='object'){
        const name=item.name||item.candidate_name||item.party_name||item.label||item.title||'';
        const role=item.role||item.type||'';
        return [name,role].filter(Boolean).join(' · ');
      }
      return '';
    }).filter(Boolean);
    return entries.length?entries.join('; '):missing;
  }
  if(value&&typeof value==='object'){
    if(field==='incident_jurisdiction'||['country','province','city','district','specific_location'].some(key=>key in value)){
      const labels=language==='id'?['Negara','Provinsi','Kabupaten/Kota','Kecamatan','Lokasi spesifik']:['Country','Province','City / Regency','District','Specific location'];
      const keys=['country','province','city','district','specific_location'];
      const parts=keys.map((key,i)=>value[key]?labels[i]+': '+value[key]:'').filter(Boolean);
      return parts.length?parts.join(' · '):missing;
    }
    const parts=Object.entries(value).filter(([,v])=>v!==null&&v!==undefined&&String(v).trim()!=='').map(([key,v])=>key.replaceAll('_',' ').replace(/\b\w/g,ch=>ch.toUpperCase())+': '+String(v));
    return parts.length?parts.join(' · '):missing;
  }
  return String(value).replaceAll('_',' ');
};
const sourceMetadataLabels={
  content_type:['Content Type','Jenis Konten'],
  country:['Country','Negara'],
  incident_date:['Incident Date','Tanggal Kejadian'],
  location_basis:['Location Basis','Dasar Lokasi'],
  observed_handle:['Observed Handle','Akun yang Diamati'],
  province:['Province','Provinsi'],
  city:['City / Regency','Kota / Kabupaten'],
  transcript:['Transcript','Transkrip'],
  translation:['Translation','Terjemahan'],
  engagement_likes:['Likes','Suka'],
  engagement_comments:['Comments','Komentar'],
  engagement_shares:['Shares','Dibagikan'],
  engagement_views:['Views','Tayangan'],
  review_priority:['Review Priority','Prioritas Tinjauan'],
  relevance_explanation:['Relevance Explanation','Penjelasan Relevansi'],
  sentiment_explanation:['Sentiment Explanation','Penjelasan Sentimen'],
  missing_data:['Missing Data','Data yang Belum Tersedia'],
  duplicate_reference:['Duplicate Reference','Referensi Duplikat'],
  officer_notes:['Officer Notes','Catatan Petugas'],
  provider_fetch_status:['Source Retrieval Status','Status Pengambilan Sumber']
};

const originalLink=(value)=>{try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)?u.href:null}catch{return null}};
const actionLabels={
  VERIFY_UNASSESSED:'Unassessed — verify election relevance',
  REVIEW_UNCERTAIN:'Uncertain — officer review',
  SPOT_CHECK_EXCLUDED:'Excluded — check possible false negative',
  CHECK_RELEVANT_EVIDENCE:'Relevant — spot-check evidence',
  REVIEW_UNKNOWN_LABEL:'Unknown label — investigate'
};

const normalizeOfficerChoice=value=>['UNCERTAIN','INSUFFICIENT_INFORMATION','UNABLE_TO_DETERMINE'].includes(value)?'UNABLE_TO_DETERMINE':value||'';
const presentOperationalField=value=>typeof value==='string'&&!!value.trim()&&!['unknown','unavailable','not available','n/a','none','null','-','—'].includes(value.trim().toLowerCase());

export default function InboxHumanReview(){
  const {language}=useLanguage();
  const T=(en,id)=>language==='id'?id:en;
  const params=new URLSearchParams(window.location.search);
  const initialCampaign=params.get('campaign_id')||'';
  const initialSource=params.get('result_id')||'';
  const [campaigns,setCampaigns]=useState([]);
  const [campaignId,setCampaignId]=useState(initialCampaign);
  const [selectedId,setSelectedId]=useState(initialSource);
  const [sample,setSample]=useState(null);
  const [category,setCategory]=useState('all');
  const [reviewStatus,setReviewStatus]=useState('all');
  const focus='all';
  const [queueSearch,setQueueSearch]=useState('');
  const [queueSort,setQueueSort]=useState('newest');
  const [decisionFilter,setDecisionFilter]=useState('all');
  const queueRequestGeneration=useRef(0);
  const currentCampaign=useRef(initialCampaign);
  const currentSelectedId=useRef(initialSource);
  const currentCategory=useRef('all');
  const currentReviewStatus=useRef('all');
  const currentFocus=useRef('all');
  const reviewGeneration=useRef(0);
  const pendingCorrectionsRef=useRef(false);
  const updatePendingCorrections=(value)=>{
    pendingCorrectionsRef.current=Boolean(value);
    setHasPendingCorrections(Boolean(value));
  };
  const reviewScope=()=>captureReviewScope(currentCampaign.current,currentSelectedId.current,reviewGeneration.current);
  currentCampaign.current=campaignId;
  currentSelectedId.current=selectedId;
  currentCategory.current=category;
  currentReviewStatus.current=reviewStatus;
  currentFocus.current=focus;
  const [pageHistory,setPageHistory]=useState([{cursor:null,offset:0}]);
  const [pageIndex,setPageIndex]=useState(0);
  const pageRequestBusy=useRef(false);
  const queueScrollRef=useRef(null);
  const [detail,setDetail]=useState(null);
  const [officerDecision,setOfficerDecision]=useState(null);
  const [officerDecisionLoading,setOfficerDecisionLoading]=useState(false);
  const [caseAuditHistory,setCaseAuditHistory]=useState({items:[],total:0,page:1});
  const [auditPage,setAuditPage]=useState(1);
  const [auditRefresh,setAuditRefresh]=useState(0);
  const [caseAuditHistoryLoading,setCaseAuditHistoryLoading]=useState(false);
  const [caseAuditHistoryError,setCaseAuditHistoryError]=useState('');

  const [officerDecisionSaving,setOfficerDecisionSaving]=useState(false);
  const [officerRelevance,setOfficerRelevance]=useState('');
  const [officerViolation,setOfficerViolation]=useState('');
  const [relevanceRationale,setRelevanceRationale]=useState('');
  const [violationRationale,setViolationRationale]=useState('');
  const [jurisdictionPanelOpen,setJurisdictionPanelOpen]=useState(false);
  const [jurisdictionLoading,setJurisdictionLoading]=useState(false);
  const [jurisdictionSaving,setJurisdictionSaving]=useState(false);
  const [jurisdictionRecord,setJurisdictionRecord]=useState(null);
  const [jurisdictionDraft,setJurisdictionDraft]=useState({country:'',province:'',city:'',district:'',specific_location:''});
  const [involvedPartiesPanelOpen,setInvolvedPartiesPanelOpen]=useState(false);
  const [involvedPartiesLoading,setInvolvedPartiesLoading]=useState(false);
  const [involvedPartiesSaving,setInvolvedPartiesSaving]=useState(false);
  const [involvedPartiesRecord,setInvolvedPartiesRecord]=useState(null);
  const [involvedPartiesDraft,setInvolvedPartiesDraft]=useState({candidate_names:[],political_parties:[],organizations:[]});
  const [correctionBasis,setCorrectionBasis]=useState('');
  const [additionalInformation,setAdditionalInformation]=useState('');
  const [revisionJustification,setRevisionJustification]=useState('');
  const decisionSaveBusy=useRef(false);



  const [sourceModalOpen,setSourceModalOpen]=useState(false);
  const fullReviewRead=useRef(null);
  const [sourceMetadata,setSourceMetadata]=useState(null);
  const [sourceMetadataLoading,setSourceMetadataLoading]=useState(false);
  const [hasPendingCorrections,setHasPendingCorrections]=useState(false);
  const [loading,setLoading]=useState(true);
  const [sampleLoading,setSampleLoading]=useState(false);
  const [detailLoading,setDetailLoading]=useState(false);
  const [error,setError]=useState('');
  const [actionBusy,setActionBusy]=useState(false);
  const [rationale,setRationale]=useState('');
  const [correctionField,setCorrectionField]=useState('relevance');
  const [correctionValue,setCorrectionValue]=useState('NEUTRAL');
  const [reviewDecision,setReviewDecision]=useState('NEEDS_REVIEW');
  const [history,setHistory]=useState(null);
  const [historyBusy,setHistoryBusy]=useState(false);
  const [handoff,setHandoff]=useState(null);
  const [handoffBusy,setHandoffBusy]=useState(false);
  const [feedback,setFeedback]=useState(null);
  const [feedbackBusy,setFeedbackBusy]=useState(false);
  const [triageChoice,setTriageChoice]=useState('NEEDS_RECHECK');
  const [triageReason,setTriageReason]=useState('');
  const [feedbackQueue,setFeedbackQueue]=useState(null);
  const [feedbackQueueBusy,setFeedbackQueueBusy]=useState(false);
  const [pilotStatus,setPilotStatus]=useState(null);
  const [pilotError,setPilotError]=useState('');
  const [pilotBusy,setPilotBusy]=useState(false);
  const [success,setSuccess]=useState('');
  const [version,setVersion]=useState(0);
  useEffect(()=>{
    if(!hasPendingCorrections)return undefined;
    const warn=(event)=>{event.preventDefault();event.returnValue='';};
    window.addEventListener('beforeunload',warn);
    return ()=>window.removeEventListener('beforeunload',warn);
  },[hasPendingCorrections]);
  useEffect(()=>{
    let active=true;
    setLoading(true);setError('');
    base44.inboxHumanReview.campaigns()
      .then(r=>{
        if(!active)return;
        const list=r.campaigns||[];
        setCampaigns(list);
        setCampaignId(id=>list.some(c=>String(c.id)===String(id))?id:String(list[0]?.id||''));
      })
      .catch(e=>{if(active){setError(e.message||T('Unable to load review campaigns','Gagal memuat kampanye'));setCampaigns([]);}})
      .finally(()=>{if(active)setLoading(false)});
    return ()=>{active=false};
  },[]);
  useEffect(()=>{
    const generation=++queueRequestGeneration.current;
    pageRequestBusy.current=false;
    setPageIndex(0);setPageHistory([{cursor:null,offset:0}]);
    if(!campaignId){setSample(null);setSampleLoading(false);return}
    let active=true;
    const isCurrent=()=>active&&generation===queueRequestGeneration.current;
    setSample(previous=>previous&&String(previous.campaign_id)===String(campaignId)?{...previous,items:[]}:null);
    setSampleLoading(true);setError('');
    fetchReviewPage((cursor,pageSize,includeCounts)=>base44.inboxHumanReview.queue(campaignId,{category,reviewStatus,focus,decisionStatus:decisionFilter,cursor,pageSize,includeCounts}),null,isCurrent).then(r=>{
      if(!isCurrent()||!r)return;
      setSample(r);
      if(queueScrollRef.current)queueScrollRef.current.scrollTop=0;
    }).catch(e=>{if(isCurrent()){setSample(null);setError(e.message||'Review queue unavailable')}})
      .finally(()=>{if(isCurrent())setSampleLoading(false)});
    return ()=>{active=false};
  },[campaignId,category,reviewStatus,focus,version,decisionFilter]);
  // Read-only administrator diagnostics. This GET cannot enable review writes.
  async function checkPilotReadiness(){
    if(!campaignId||pilotBusy)return;
    const requestedCampaign=String(campaignId);
    setPilotBusy(true);setPilotError('');setPilotStatus(null);
    try{
      const result=await base44.inboxHumanReview.pilotReadiness(requestedCampaign);
      if(String(currentCampaign.current)===requestedCampaign)setPilotStatus(result);
    }catch(e){
      if(String(currentCampaign.current)===requestedCampaign){
        setPilotError(e.message||T('Unable to check pilot readiness','Gagal memeriksa kesiapan pilot'));
      }
    }finally{
      if(String(currentCampaign.current)===requestedCampaign)setPilotBusy(false);
    }
  }
  async function moveReviewPage(direction){
    if(!campaignId||sampleLoading||pageRequestBusy.current||!sample)return;
    const target=pageIndex+direction;
    if(target<0||direction>0&&(!sample.has_more||!sample.next_cursor))return;
    const current=pageHistory[pageIndex];
    const destination=direction<0?pageHistory[target]:{cursor:sample.next_cursor,offset:current.offset+sample.items.length};
    if(!destination)return;
    const generation=++queueRequestGeneration.current;
    const isCurrent=()=>generation===queueRequestGeneration.current;
    pageRequestBusy.current=true;setSampleLoading(true);setError('');
    try{
      const r=await fetchReviewPage((cursor,pageSize,includeCounts)=>base44.inboxHumanReview.queue(campaignId,{category,reviewStatus,focus,decisionStatus:decisionFilter,cursor,pageSize,includeCounts}),destination.cursor,isCurrent,false);
      if(!isCurrent()||!r)return;
      setSample(previous=>({...r,decision_status_counts:previous?.decision_status_counts||r.decision_status_counts}));
      if(direction>0)setPageHistory(previous=>[...previous.slice(0,target),destination]);
      setPageIndex(target);
      if(queueScrollRef.current)queueScrollRef.current.scrollTop=0;
    }catch(e){if(isCurrent())setError(e.message||'Unable to load review page')}
    finally{if(isCurrent()){pageRequestBusy.current=false;setSampleLoading(false)}}
  }
  useEffect(()=>{
    if(!campaignId||!selectedId){setDetail(null);return}
    let active=true;
    setDetailLoading(true);setError('');setDetail(null);
    base44.inboxHumanReview.source(campaignId,selectedId)
      .then(r=>{if(active)setDetail(r)})
      .catch(e=>{if(active)setError(e.message||'Evidence unavailable or outside scope')})
      .finally(()=>{if(active)setDetailLoading(false)});
    return ()=>{active=false};
  },[campaignId,selectedId,version]);
  useEffect(()=>{
    if(!campaignId||!selectedId||!detail){setOfficerDecision(null);setRevisionJustification('');return undefined;}
    let active=true;
    setOfficerDecisionLoading(true);
    base44.inboxHumanReview.officerDecision(campaignId,selectedId)
      .then(result=>{
        if(!active)return;
        setOfficerDecision(result);
        const saved=result?.decision||{};
        setOfficerRelevance(normalizeOfficerChoice(saved.election_relevance));
        setOfficerViolation(normalizeOfficerChoice(saved.violation_assessment));
        setRelevanceRationale(saved.relevance_rationale||'');
        setViolationRationale(saved.violation_rationale||'');
        setCorrectionBasis(saved.correction_basis||'');
        setAdditionalInformation(saved.additional_information||'');
        setRevisionJustification('');
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load officer decision','Tidak dapat memuat keputusan petugas'));})
      .finally(()=>{if(active)setOfficerDecisionLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.assessment_id,version]);
  useEffect(()=>{
    setAuditPage(1);setCaseAuditHistory({items:[],total:0,page:1});
  },[campaignId,selectedId,version]);
  useEffect(()=>{
    if(!campaignId||!selectedId||!detail?.result_id||String(detail.result_id)!==String(selectedId))return undefined;
    let active=true;
    setCaseAuditHistoryLoading(true);setCaseAuditHistoryError('');
    base44.inboxHumanReview.caseAuditEvents(campaignId,detail.result_id,auditPage).then(result=>{
      if(!active)return;
      setCaseAuditHistory(result);
      if(result.page!==auditPage)setAuditPage(result.page);
    }).catch(error=>{
      if(active)setCaseAuditHistoryError(error.message||T('Unable to load case history.','Tidak dapat memuat riwayat kasus.'));
    }).finally(()=>{if(active)setCaseAuditHistoryLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.result_id,version,auditPage,auditRefresh]);
  useEffect(()=>{
    if(!campaignId||!selectedId||!detail||String(detail.result_id)!==String(selectedId)){fullReviewRead.current=null;setJurisdictionRecord(null);setInvolvedPartiesRecord(null);return undefined;}
    let active=true;
    setJurisdictionLoading(true);setInvolvedPartiesLoading(true);
    const fieldRequest=base44.inboxHumanReview.fullReview(campaignId,selectedId);
    const entry={campaignId:String(campaignId),resultId:String(selectedId),assessmentId:detail.assessment_id,digest:detail.source_integrity_digest,promise:fieldRequest};
    fullReviewRead.current=entry;
    fieldRequest.catch(()=>{if(fullReviewRead.current===entry)fullReviewRead.current=null;});
    fieldRequest.then(result=>{
        if(!active)return;
        const raw=result?.fields?.incident_jurisdiction?.effective||'';
        let parsed={};
        try{parsed=raw?JSON.parse(raw):{};}catch{parsed={};}
        const normalized={
          country:String(parsed.country||''),
          province:String(parsed.province||''),
          city:String(parsed.city||parsed.regency_city||''),
          district:String(parsed.district||''),
          specific_location:String(parsed.specific_location||parsed.location||'')
        };
        setJurisdictionRecord({revision:result.revision||0,assessmentId:detail.assessment_id,digest:detail.source_integrity_digest,hasSaved:Boolean(raw),value:normalized});
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load incident jurisdiction','Tidak dapat memuat wilayah kejadian'));})
      .finally(()=>{if(active)setJurisdictionLoading(false);});
    fieldRequest.then(result=>{
        if(!active)return;
        const fields=result?.fields||{};
        const parseRows=key=>{try{const x=JSON.parse(fields[key]?.effective||'[]');return Array.isArray(x)?x.map(item=>typeof item==='string'?{name:item,role:'',notes:''}:{name:String(item.name||item.label||''),role:String(item.role||item.type||''),notes:String(item.notes||'')}):[];}catch{return [];}};
        const parties={candidate_names:parseRows('candidate_names'),political_parties:parseRows('political_parties'),organizations:parseRows('organizations')};
        const hasParty=Object.values(parties).some(rows=>rows.some(row=>row.name.trim()&&row.role.trim()));
        setInvolvedPartiesRecord({revision:result.revision||0,assessmentId:detail.assessment_id,digest:detail.source_integrity_digest,hasSaved:hasParty,value:parties});
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load involved parties','Tidak dapat memuat pihak terkait'));})
      .finally(()=>{if(active)setInvolvedPartiesLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.assessment_id,detail?.source_integrity_digest,detail?.qa_audit_only,auditRefresh]);
  function parseJurisdiction(raw){
    try{return raw?JSON.parse(raw):{};}catch{return {};}
  }
  const jurisdictionComplete=Boolean(presentOperationalField(jurisdictionRecord?.value?.country)&&presentOperationalField(jurisdictionRecord?.value?.province));
  const involvedPartiesComplete=Boolean(involvedPartiesRecord?.hasSaved&&Object.values(involvedPartiesRecord?.value||{}).some(rows=>Array.isArray(rows)&&rows.some(row=>presentOperationalField(row.name)&&presentOperationalField(row.role))));
  const normalizeJurisdiction=value=>Object.fromEntries(['country','province','city','district','specific_location'].map(key=>[key,String(value?.[key]||'').trim()]));
  const normalizePartyRows=rows=>(rows||[]).map(x=>({name:String(x.name||'').trim(),role:String(x.role||'').trim(),notes:String(x.notes||'').trim()})).filter(x=>x.name||x.role||x.notes);
  const jurisdictionChanged=Boolean(jurisdictionRecord&&JSON.stringify(normalizeJurisdiction(jurisdictionDraft))!==JSON.stringify(normalizeJurisdiction(jurisdictionRecord.value)));
  const partyKeys=['candidate_names','political_parties','organizations'];
  const changedPartyKeys=partyKeys.filter(key=>JSON.stringify(normalizePartyRows(involvedPartiesDraft[key]))!==JSON.stringify(normalizePartyRows(involvedPartiesRecord?.value?.[key])));
  const invalidPartyDraft=partyKeys.some(key=>normalizePartyRows(involvedPartiesDraft[key]).some(row=>!row.name||!row.role));
  const correctionBasisOptions=basisOptions(language);
  const otherNeedsExplanation=officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&correctionBasis==='OTHER_SPECIFIED'&&!additionalInformation.trim();
  const provinceReference=findProvince(jurisdictionDraft.province);
  const jurisdictionReferenceInvalid=Boolean(jurisdictionDraft.province&&!provinceReference&&jurisdictionDraft.province!==jurisdictionRecord?.value?.province)||
    Boolean(jurisdictionDraft.city&&!regencyOptions(jurisdictionDraft.province).some(x=>x.value===jurisdictionDraft.city)&&
      (jurisdictionDraft.city!==jurisdictionRecord?.value?.city||jurisdictionDraft.province!==jurisdictionRecord?.value?.province));
  async function saveIncidentJurisdiction(){
    if(!detail?.can_review_information||!detail.can_correct_relevance||!jurisdictionRecord||jurisdictionSaving||jurisdictionLoading||!jurisdictionChanged||jurisdictionReferenceInvalid)return;
    const value=normalizeJurisdiction(jurisdictionDraft);
    setJurisdictionSaving(true);setError('');setSuccess('');
    try{
      const result=await base44.inboxHumanReview.saveFullReview(campaignId,detail.result_id,{
        fields:[{field:'incident_jurisdiction',value:JSON.stringify(value),mode:'CORRECTED',verification:'UNVERIFIED',field_reason:'Officer updated incident jurisdiction for review completion.',correction_basis:'MISSING_CONTEXT'}],
        expected_revision:jurisdictionRecord.revision,
        expected_assessment_id:jurisdictionRecord.assessmentId,
        expected_source_digest:jurisdictionRecord.digest,
        reason:'Officer updated incident jurisdiction.'
      });
      const next={...jurisdictionRecord,revision:result.revision||jurisdictionRecord.revision+1,hasSaved:true,value};
      setJurisdictionRecord(next);
      setJurisdictionPanelOpen(false);setAuditPage(1);setAuditRefresh(v=>v+1);setVersion(v=>v+1);
      setSuccess(T('Incident jurisdiction saved.','Wilayah kejadian berhasil disimpan.'));
    }catch(e){setError(e.message||T('Unable to save incident jurisdiction','Tidak dapat menyimpan wilayah kejadian'));}
    finally{setJurisdictionSaving(false);}
  }
  async function saveInvolvedParties(){
    if(!detail?.can_review_information||!detail.can_correct_relevance||!involvedPartiesRecord||involvedPartiesSaving||involvedPartiesLoading||!changedPartyKeys.length)return;
    const fields=[];
    for(const key of changedPartyKeys){
      const rows=normalizePartyRows(involvedPartiesDraft[key]);
      if(rows.some(x=>!x.name||!x.role)){setError(T('Each involved party needs a role or type.','Setiap pihak terkait memerlukan peran atau jenis.'));return;}
      fields.push({field:key,value:JSON.stringify(rows),mode:'CORRECTED',verification:'UNVERIFIED',field_reason:'Officer recorded involved parties for review completion.',correction_basis:'MISSING_CONTEXT'});
    }
    // Empty arrays are valid corrections: they explicitly clear AI-suggested parties.
    setInvolvedPartiesSaving(true);setError('');setSuccess('');
    try{
      const result=await base44.inboxHumanReview.saveFullReview(campaignId,detail.result_id,{
        fields,expected_revision:involvedPartiesRecord.revision,expected_assessment_id:involvedPartiesRecord.assessmentId,
        expected_source_digest:involvedPartiesRecord.digest,reason:'Officer recorded involved parties for review completion.'
      });
      const savedParties={...involvedPartiesRecord.value,...Object.fromEntries(fields.map(field=>[field.field,JSON.parse(field.value)]))};
      const hasSavedParty=Object.values(savedParties).some(rows=>rows.some(row=>row.name.trim()&&row.role.trim()));
      setInvolvedPartiesRecord({...involvedPartiesRecord,revision:result.revision||involvedPartiesRecord.revision+1,hasSaved:hasSavedParty,value:savedParties});
      setInvolvedPartiesDraft(savedParties);
      setInvolvedPartiesPanelOpen(false);setAuditPage(1);setAuditRefresh(v=>v+1);setVersion(v=>v+1);
      setSuccess(hasSavedParty?T('Involved parties saved.','Pihak terkait berhasil disimpan.'):T('Involved parties cleared. Review remains Pending until at least one party is recorded.','Pihak terkait dihapus. Tinjauan tetap Tertunda sampai minimal satu pihak dicatat.'));
    }catch(e){setError(e.message||T('Unable to save involved parties','Tidak dapat menyimpan pihak terkait'));}
    finally{setInvolvedPartiesSaving(false);}
  }
  const decisionDraft={
    election_relevance:officerRelevance,
    violation_assessment:officerRelevance==='RELEVANT'?officerViolation||null:null,
    relevance_rationale:relevanceRationale.trim(),
    violation_rationale:violationRationale.trim(),
    correction_basis:officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'?correctionBasis||null:null,
    additional_information:additionalInformation.trim()
  };
  const previousDecision=officerDecision?.decision;
  const isDecisionRevision=Boolean(officerDecision?.decision_revision);
  const decisionChanged=Boolean(previousDecision&&Object.keys(decisionDraft).some(key=>['election_relevance','violation_assessment'].includes(key)?normalizeOfficerChoice(previousDecision[key])!==normalizeOfficerChoice(decisionDraft[key]):(previousDecision[key]??'')!==(decisionDraft[key]??'')));
  const revisionRequired=isDecisionRevision&&(decisionChanged||!officerDecision?.decision_current);
  const revisionBlocked=isDecisionRevision&&(!revisionRequired||revisionJustification.trim().length<10);
  const canEditOfficerDecision=Boolean(detail?.can_review_information&&detail?.can_correct_relevance);
  const decisionReady=Boolean(officerDecision&&!officerDecisionLoading&&String(officerDecision.result_id)===String(detail?.result_id)&&String(officerDecision.campaign_id)===String(campaignId));
  async function saveUnifiedOfficerDecision(){
    if(!detail||!officerRelevance||officerDecisionSaving||decisionSaveBusy.current||!decisionReady||revisionBlocked||!detail.can_review_information||!detail.can_correct_relevance)return;
    if(officerRelevance==='RELEVANT'&&!officerViolation)return;
    if(officerViolation==='POTENTIAL_VIOLATION'&&(!correctionBasis||otherNeedsExplanation))return;
    const scope=reviewScope();
    const isCurrent=()=>scope.campaignId===currentCampaign.current&&String(scope.resultId)===String(currentSelectedId.current)&&scope.generation===reviewGeneration.current;
    decisionSaveBusy.current=true;setOfficerDecisionSaving(true);setError('');setSuccess('');
    try{
      const result=await base44.inboxHumanReview.saveOfficerDecision(campaignId,detail.result_id,{
        ...decisionDraft,correction_basis:decisionDraft.correction_basis||'',
        revision_justification:revisionRequired?revisionJustification.trim():'',
        expected_decision_revision:officerDecision?.decision_revision||0,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest
      });
      if(!isCurrent()){setVersion(v=>v+1);return;}
      setOfficerDecision(previous=>({...previous,...result,decision:result.decision,decision_revision:result.decision_revision,decision_current:true,decision_stale:false}));
      setRevisionJustification('');
      setCorrectionBasis(result.decision?.correction_basis||correctionBasis);
      setAdditionalInformation(result.decision?.additional_information||additionalInformation);
      setSuccess(T('Officer decision saved. This QA build does not publish or route the case.','Keputusan petugas tersimpan. Build QA ini tidak menerbitkan atau meneruskan case.'));
      setVersion(v=>v+1);
    }catch(e){if(isCurrent())setError(e.message||T('Unable to save officer decision','Tidak dapat menyimpan keputusan petugas'));}
    finally{decisionSaveBusy.current=false;setOfficerDecisionSaving(false);}
  }
  function selectSource(id){
    if(String(id)===currentSelectedId.current)return;
    if(pendingCorrectionsRef.current&&!window.confirm(T('Discard unsaved Human Review field changes and open another record?','Buang perubahan bidang Human Review yang belum disimpan dan buka catatan lain?')))return;
    updatePendingCorrections(false);
    reviewGeneration.current+=1;
    currentSelectedId.current=String(id);
    setDetail(null);setSourceModalOpen(false);setSourceMetadata(null);setSourceMetadataLoading(false);setError('');setTriageReason('');
    setSelectedId(String(id));
    setSuccess('');setRationale('');setHistory(null);setHandoff(null);setFeedback(null);
    const q=new URLSearchParams(window.location.search);
    q.set('gate1','1');q.set('campaign_id',String(campaignId));q.set('result_id',String(id));
    window.history.replaceState(null,'','/inbox?'+q.toString());
  }
  function nextReviewSource(){
    const items=sample?.items||[];
    const index=items.findIndex(item=>String(item.result_id)===String(selectedId));
    if(index<0||index>=items.length-1)return false;
    selectSource(items[index+1].result_id);
    return true;
  }
  function chooseCampaign(id){
    if(String(id)===currentCampaign.current)return;
    if(pendingCorrectionsRef.current&&!window.confirm(T('Discard unsaved Human Review field changes and switch campaign?','Buang perubahan bidang Human Review yang belum disimpan dan ganti kampanye?')))return;
    updatePendingCorrections(false);
    reviewGeneration.current+=1;
    setError('');setTriageReason('');
    currentCampaign.current=String(id);currentSelectedId.current='';
    queueRequestGeneration.current+=1;setSample(null);setDecisionFilter('all');setCampaignId(String(id));setSelectedId('');setDetail(null);setSourceModalOpen(false);setSourceMetadata(null);setSourceMetadataLoading(false);setSuccess('');setRationale('');setHistory(null);
    setFeedbackQueue(null);setHandoff(null);setFeedback(null);
    const q=new URLSearchParams(window.location.search);
    q.set('gate1','1');q.set('campaign_id',String(id));q.delete('result_id');
    window.history.replaceState(null,'','/inbox?'+q.toString());
  }
  // The Gate 1 endpoint retains the versioned EvidenceAssessment model of
  // campaignAssessmentCorrection, but has its own pilot and optimistic-lock gate.
  async function correct(fieldOverride=null){
    const targetField=fieldOverride||correctionField;
    if(!detail?.can_correct_relevance||actionBusy||rationale.trim().length<10)return;
    if(!window.confirm(T('Save this field correction and append an audit event?','Simpan koreksi bidang ini beserta jejak audit?')))return;
    setActionBusy(true);setError('');setSuccess('');
    try{
      const expected_revision=targetField==='relevance'?detail.relevance_revision:detail.sentiment_revision;
      await base44.inboxHumanReview.correct(campaignId,detail.result_id,{
        field:targetField,value:correctionValue,expected_revision,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest,reason:rationale.trim()
      });
      setSuccess(T('Correction saved. Earlier versions remain available.','Koreksi tersimpan. Versi sebelumnya tetap tersedia.'));
      setRationale('');setHistory(null);setHandoff(null);setFeedback(null);setFeedbackQueue(null);reviewGeneration.current+=1;setHistory(null);setHandoff(null);setFeedback(null);setVersion(v=>v+1);
    }catch(e){setError(e.message||'Unable to save correction')}
    finally{setActionBusy(false)}
  }
  async function decide(){
    if(!detail?.can_review_information||actionBusy||rationale.trim().length<10)return;
    if(!window.confirm(T('Record this information review decision? This does not publish an insight.','Catat keputusan tinjauan informasi? Ini tidak menerbitkan insight.')))return;
    setActionBusy(true);setError('');setSuccess('');
    try{
      await base44.inboxHumanReview.decide(campaignId,detail.result_id,{
        status:reviewDecision,expected_revision:detail.information_review_revision,
        expected_assessment_id:detail.assessment_id,
        expected_sentiment_revision:detail.sentiment_revision,
        expected_enrichment_revision:detail.full_field_revision||0,
        expected_source_digest:detail.source_integrity_digest,
        reason:rationale.trim()
      });
      setSuccess(T('Information review decision recorded.','Keputusan tinjauan informasi tercatat.'));
      setRationale('');setHistory(null);reviewGeneration.current+=1;setHistory(null);setHandoff(null);setFeedback(null);setVersion(v=>v+1);
    }catch(e){setError(e.message||'Unable to save review decision')}
    finally{setActionBusy(false)}
  }
  async function openHistory(){
    if(!campaignId||!selectedId||historyBusy)return;
    setHistoryBusy(true);setError('');
    const scope=reviewScope();
    try{
      await readScopedReview({scope,current:reviewScope,
        request:()=>base44.inboxHumanReview.history(scope.campaignId,scope.resultId),
        onSuccess:setHistory,onError:e=>setError(e.message||'Review history unavailable')});
    }finally{setHistoryBusy(false)}
  }
  async function restore(field,targetRevision){
    if(!detail?.can_correct_relevance||actionBusy||rationale.trim().length<10)return;
    if(!window.confirm(T('Restore this historical value as a NEW audited correction?','Kembalikan nilai lama sebagai koreksi BARU yang diaudit?')))return;
    setActionBusy(true);setError('');setSuccess('');
    try{
      await base44.inboxHumanReview.restore(campaignId,detail.result_id,{
        field,target_revision:targetRevision,
        expected_revision:field==='relevance'?detail.relevance_revision:detail.sentiment_revision,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest,
        reason:rationale.trim()
      });
      setSuccess(T('Historical value restored as a new revision.','Nilai lama dikembalikan sebagai revisi baru.'));
      setRationale('');setHistory(null);reviewGeneration.current+=1;setHistory(null);setHandoff(null);setFeedback(null);setVersion(v=>v+1);
    }catch(e){setError(e.message||'Could not restore historical value')}
    finally{setActionBusy(false)}
  }
  const realQaSelected=String(campaignId)==='9'&&campaigns.find(c=>String(c.id)===String(campaignId))?.name==='Politik Uang';
  async function openGate2Readiness(){
    if(!campaignId||!detail||handoffBusy)return;
    const scope=reviewScope();
    if(scope.resultId!==String(detail.result_id))return;
    setHandoffBusy(true);setHandoff(null);setError('');
    try{
      await readScopedReview({scope,current:reviewScope,
        request:()=>base44.inboxHumanReview.gate2Readiness(scope.campaignId,scope.resultId),
        onSuccess:setHandoff,onError:e=>setError(e.message||T('Handoff readiness unavailable','Kesiapan alih tahap tidak tersedia'))});
    }finally{setHandoffBusy(false)}
  }
  async function openFeedback(){
    if(!campaignId||!detail||feedbackBusy)return;
    const scope=reviewScope();
    if(scope.resultId!==String(detail.result_id))return;
    setFeedbackBusy(true);setFeedback(null);setError('');
    try{
      await readScopedReview({scope,current:reviewScope,
        request:()=>base44.inboxHumanReview.sourceFeedback(scope.campaignId,scope.resultId),
        onSuccess:setFeedback,onError:e=>setError(e.message||T('Feedback history unavailable','Riwayat umpan balik tidak tersedia'))});
    }finally{setFeedbackBusy(false)}
  }
  async function triageFeedback(event){
    if(!feedback?.can_triage||actionBusy||triageReason.trim().length<10||!detail)return;
    if(!window.confirm(T('Record this offline feedback triage? This will NOT train the AI.','Catat triase umpan balik offline ini? AI TIDAK akan dilatih.')))return;
    setActionBusy(true);setError('');setSuccess('');
    try{
      await base44.inboxHumanReview.triageFeedback(campaignId,detail.result_id,{
        correction_event_id:event.correction_event_id,
        expected_decision_revision:event.triage_revision,
        decision:triageChoice,rationale:triageReason.trim(),
        expected_source_digest:detail.source_integrity_digest
      });
      setSuccess(T('Offline feedback triage saved. Model training remains disabled.','Triase umpan balik offline tersimpan. Pelatihan model tetap nonaktif.'));
      setTriageReason('');setFeedback(null);setFeedbackQueue(null);setHandoff(null);
      reviewGeneration.current+=1;setHistory(null);setHandoff(null);setFeedback(null);setVersion(v=>v+1);
    }catch(e){setError(e.message||T('Feedback decision rejected; refresh and try again','Keputusan ditolak; segarkan dan coba lagi'))}
    finally{setActionBusy(false)}
  }
  async function openFeedbackQueue(more=false){
    if(!campaignId||feedbackQueueBusy)return;
    const campaign=String(campaignId);
    setFeedbackQueueBusy(true);setError('');
    try{
      const response=await base44.inboxHumanReview.campaignFeedback(campaign,{
        cursor:more?feedbackQueue?.next_cursor:null
      });
      if(campaign!==currentCampaign.current)return;
      setFeedbackQueue(previous=>more?{
        ...response,items:[...(previous?.items||[]),...(response.items||[])]
      }:response);
    }catch(e){setError(e.message||T('Cannot load correction feedback','Tidak dapat memuat umpan balik koreksi'))}
    finally{setFeedbackQueueBusy(false)}
  }
  // Capture the rendered evidence generation, not the selection at response time.
  const workbenchScope=reviewScope();
  const onWorkbenchSaved=(next=false)=>completeScopedReview({
    scope:workbenchScope,current:reviewScope,onComplete:()=>{
      if(next)nextReviewSource();
      reviewGeneration.current+=1;
      setHandoff(null);setFeedback(null);setFeedbackQueue(null);setHistory(null);setVersion(v=>v+1);
    }
  });
  // Indicators refer only to currently loaded, authorized review items.
  const loaded=sample?.items||[];
  const counts=loaded.reduce((acc,item)=>({...acc,[item.category]:(acc[item.category]||0)+1}),{});
  const statusCounts=loaded.reduce((acc,item)=>({...acc,[item.information_review_status||'NEEDS_REVIEW']:(acc[item.information_review_status||'NEEDS_REVIEW']||0)+1}),{});
  const selectedQueueItem=loaded.find(item=>String(item.result_id)===String(selectedId));
  const decisionStatusFor=item=>{
    if(item?.decision_status)return item.decision_status;
    const hasDecision=Boolean(item?.officer_decision);
    if(hasDecision&&!item.officer_decision_current)return 'pending';
    const decision=item?.officer_decision_current?item.officer_decision:null;
    if(!decision)return 'unreviewed';
    const relevance=String(decision.election_relevance||'').toUpperCase();
    const violation=String(decision.violation_assessment||'').toUpperCase();
    if(relevance==='NOT_RELEVANT')return 'completed_not_relevant';
    if(normalizeOfficerChoice(relevance)==='UNABLE_TO_DETERMINE'||
       (relevance==='RELEVANT'&&normalizeOfficerChoice(violation)==='UNABLE_TO_DETERMINE'))return 'unable_to_determine';
    if(relevance==='RELEVANT'&&violation==='NON_VIOLATION')return 'completed_non_violation';
    if(relevance==='RELEVANT'&&violation==='POTENTIAL_VIOLATION'){
      return item.operational_completeness?.complete?'completed_violation':'pending';
    }
    return 'pending';
  };
  const decisionStatusMeta={
    unreviewed:{label:T('Unreviewed','Belum Ditinjau'),tone:'bg-slate-100 text-slate-700'},
    completed_non_violation:{label:T('Non-Violation','Bukan Pelanggaran'),tone:'bg-emerald-100 text-emerald-900'},
    completed_violation:{label:T('Violation','Pelanggaran'),tone:'bg-emerald-100 text-emerald-900'},
    completed_not_relevant:{label:T('Not Relevant','Tidak Relevan'),tone:'bg-slate-100 text-slate-700'},
    pending:{label:T('Pending','Tertunda'),tone:'bg-amber-100 text-amber-900'},
    unable_to_determine:{label:T('Unable to Determine','Belum Dapat Ditentukan'),tone:'bg-slate-200 text-slate-800'}
  };
  const decisionStatusOrder={unreviewed:0,completed_non_violation:1,completed_violation:2,completed_not_relevant:3,pending:4,unable_to_determine:5};
  // Population totals are independent of the selected decision filter and cursor.
  const decisionStatusCounts=String(sample?.campaign_id??'')===String(campaignId)&&sample?.decision_status_counts?.is_population_total
    ?sample.decision_status_counts:{};
  const decisionStatusCountsAreTotals=decisionStatusCounts.is_population_total===true;
  const displayCount=value=>decisionStatusCountsAreTotals?Number(value??0):'—';
  const decisionStatusFilterOptions=[
    ['all',T('All','Semua')],
    ['unreviewed',T('Unreviewed','Belum Ditinjau')],
    ['completed_non_violation',T('Non-Violation','Bukan Pelanggaran')],
    ['completed_violation',T('Violation','Pelanggaran')],
    ['completed_not_relevant',T('Not Relevant','Tidak Relevan')],
    ['pending',T('Pending','Tertunda')],
    ['unable_to_determine',T('Unable to Determine','Belum Dapat Ditentukan')]
  ];
  const queuePlatform=raw=>{
    const key=String(raw||'').trim().toLowerCase();
    return ({
      youtube:{label:'YouTube',Icon:Youtube,tone:'text-red-600'},
      instagram:{label:'Instagram',Icon:Instagram,tone:'text-pink-600'},
      facebook:{label:'Facebook',Icon:Facebook,tone:'text-blue-600'},
      tiktok:{label:'TikTok',Icon:Music2,tone:'text-slate-700'},
      twitter:{label:'X / Twitter',Icon:Twitter,tone:'text-slate-700'},
      x:{label:'X',Icon:Twitter,tone:'text-slate-700'}
    })[key]||{label:raw||T('Social','Sosial'),Icon:Globe,tone:'text-slate-500'};
  };
  const queueRelevance=raw=>({
    RELEVANT:T('Relevant','Relevan'),
    HIGHLY_RELEVANT:T('Highly relevant','Sangat relevan'),
    IRRELEVANT:T('Not relevant','Tidak relevan'),
    UNCERTAIN:T('Uncertain','Tidak pasti'),
    UNASSESSED:T('Not assessed','Belum dinilai')
  })[String(raw||'').toUpperCase()]||T('Undetermined','Belum ditentukan');
  const queueDate=raw=>{
    if(!raw)return T('Date unavailable','Tanggal tidak tersedia');
    const date=new Date(raw);
    return Number.isNaN(date.getTime())?T('Date unavailable','Tanggal tidak tersedia'):new Intl.DateTimeFormat(language==='id'?'id-ID':'en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(date);
  };
  const queueItems=loaded.filter(item=>{
    if(decisionFilter!=='all'&&decisionStatusFor(item)!==decisionFilter)return false;
    const q=queueSearch.trim().toLowerCase();
    if(!q)return true;
    return [item.result_id,item.platform,item.author_name,item.text_preview,item.action,item.relevance,
      ...(item.attention_reasons||[]).map(reason=>reason.label)].join(' ').toLowerCase().includes(q);
  }).sort((a,b)=>{
    const statusDelta=decisionStatusOrder[decisionStatusFor(a)]-decisionStatusOrder[decisionStatusFor(b)];
    if(statusDelta)return statusDelta;
    const ad=Date.parse(a.published_at||'')||Number(a.result_id)||0;
    const bd=Date.parse(b.published_at||'')||Number(b.result_id)||0;
    return queueSort==='newest'?bd-ad:ad-bd;
  });
  const pageOffset=pageHistory[pageIndex]?.offset||0;
  const pageTotal=displayCount(decisionStatusCounts[decisionFilter]);
  const pageRange=reviewPageRange(pageOffset,loaded.length,pageTotal);
  async function openSourceDetails(){
    if(!detail)return;
    setSourceModalOpen(true);
    if(sourceMetadata||String(campaignId)!=='9'||!detail.qa_audit_only)return;
    const scope=reviewScope();
    const isCurrent=()=>scope.campaignId===currentCampaign.current&&String(scope.resultId)===String(currentSelectedId.current)&&scope.generation===reviewGeneration.current;
    const entry=fullReviewRead.current;
    const reusable=entry&&entry.campaignId===String(campaignId)&&entry.resultId===String(detail.result_id)&&entry.assessmentId===detail.assessment_id&&entry.digest===detail.source_integrity_digest;
    setSourceMetadataLoading(true);
    try{
      const result=await (reusable?entry.promise:base44.inboxHumanReview.fullReview(campaignId,detail.result_id));
      if(isCurrent())setSourceMetadata(result);
    }catch(e){if(isCurrent())setError(e.message||T('Unable to load source metadata','Tidak dapat memuat metadata sumber'))}
    finally{if(isCurrent())setSourceMetadataLoading(false)}
  }
  function closeSourceDetails(){setSourceModalOpen(false)}
  const sourceText=String(detail?.text_content||'').trim();
  const sourceUrl=originalLink(detail?.canonical_url);
  const sourceCompleteness=!detail?'—':sourceText&&sourceUrl?'Complete':sourceText||sourceUrl?'Partial':'Not recorded';
  const projection=detail?.assessment_v11;
  const informationCompleteness=!detail?'—':!projection?'Not assessed':
    projection.classification_status==='UNDETERMINED'||projection.violation_screening==='UNDETERMINED'||
    (projection.review_reasons||[]).length>0?'Needs review':'Complete';
  const sourceLines=sourceText.split(/\r?\n/).map(line=>line.trim()).filter(Boolean);
  const sourceHeading=sourceLines[0]||T('Original source content','Konten sumber asli');
  const sourceDisplayTitle=sourceUrl?sourceHeading.replace(sourceUrl,'').trim():sourceHeading;
  const formatPublicationDate=value=>{
    if(!value)return T('Not recorded','Belum tercatat');
    const date=new Date(value);
    if(Number.isNaN(date.getTime()))return String(value);
    return new Intl.DateTimeFormat(language==='id'?'id-ID':'en-GB',{
      day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'UTC',timeZoneName:'short'
    }).format(date);
  };
  const sourceOriginalContent=String(sourceMetadata?.fields?.text_content?.original??sourceMetadata?.fields?.text_content?.effective??sourceText);
  const normalizeSourceLine=value=>String(value||'').trim().replace(/\/+$/,'').toLocaleLowerCase();
  const sourceHeadingKey=normalizeSourceLine(sourceHeading);
  const sourceUrlKey=normalizeSourceLine(sourceUrl);
  const sourceBodyLines=sourceLines.slice(1).filter(line=>{
    const key=normalizeSourceLine(line);
    const lineUrl=originalLink(line);
    return key&&key!==sourceHeadingKey&&key!==sourceUrlKey&&
      !(lineUrl&&normalizeSourceLine(lineUrl)===sourceUrlKey);
  });
  const sourceBody=sourceBodyLines.join('\n').trim();
  const savedOfficerChoice=officerDecision?.decision_current?officerDecision.decision:null;
  const savedOfficerDecisionStale=Boolean(officerDecision?.decision&&!officerDecision?.decision_current);
  const savedRelevance=savedOfficerChoice?.election_relevance||'';
  const savedViolation=savedOfficerChoice?.violation_assessment||'';
  const officerDecisionStatus=(()=>{
    if(savedOfficerDecisionStale)return {label:T('Pending — Revalidation Required','Tertunda — Perlu Validasi Ulang'),detail:T('The original source has changed since this officer decision was saved. Review the current evidence and submit a new decision.','Sumber asli berubah sejak keputusan petugas disimpan. Periksa bukti terbaru dan kirim keputusan baru.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(!savedRelevance)return null;
    if(savedRelevance==='NOT_RELEVANT')return {label:T('Reviewed — Not Relevant','Ditinjau — Tidak Relevan'),detail:T('Excluded from active Electoral Operations; source evidence remains stored.','Dikeluarkan dari Operasi Pemilu aktif; bukti sumber tetap tersimpan.'),tone:'border-slate-200 bg-slate-100 text-slate-700'};
    if(normalizeOfficerChoice(savedRelevance)==='UNABLE_TO_DETERMINE'||(savedRelevance==='RELEVANT'&&normalizeOfficerChoice(savedViolation)==='UNABLE_TO_DETERMINE'))return {label:T('Unable to Determine','Belum Dapat Ditentukan'),detail:T('The assessment cannot yet be determined. This case remains in Human Review only.','Penilaian belum dapat ditentukan. Kasus ini tetap berada di Tinjauan Petugas saja.'),tone:'border-slate-200 bg-slate-100 text-slate-800'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='POTENTIAL_VIOLATION'&&(jurisdictionLoading||involvedPartiesLoading||!jurisdictionRecord||!involvedPartiesRecord))return {label:T('Checking review details','Memeriksa detail tinjauan'),detail:T('Saved field completeness is not yet available.','Kelengkapan bidang tersimpan belum tersedia.'),tone:'border-slate-200 bg-slate-100 text-slate-700'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='POTENTIAL_VIOLATION'&&(!jurisdictionComplete||!involvedPartiesComplete))return {label:T('Pending — Review Details Incomplete','Tertunda — Detail Pemeriksaan Belum Lengkap'),detail:jurisdictionComplete!==involvedPartiesComplete?T('One required section is incomplete. The case remains in Human Review and appears in Additional Violation Insights, not operational priorities.','Satu bagian wajib belum lengkap. Kasus tetap di Tinjauan Petugas dan muncul di Wawasan Pelanggaran Tambahan, bukan prioritas operasional.'):T('Both required sections are incomplete. The case remains in Human Review only.','Kedua bagian wajib belum lengkap. Kasus tetap berada di Tinjauan Petugas saja.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='POTENTIAL_VIOLATION')return {label:T('Completed — Ready for Command Centre','Selesai — Siap ke Command Centre'),detail:T('The officer decision is complete and the required jurisdiction and involved parties are recorded. This is an operational classification, not a confirmed legal finding.','Keputusan petugas selesai dan wilayah kejadian serta pihak terkait sudah dicatat. Ini adalah klasifikasi operasional, bukan penetapan pelanggaran hukum.'),tone:'border-emerald-200 bg-emerald-50 text-emerald-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='NON_VIOLATION')return {label:T('Completed — Ready for Command Centre','Selesai — Siap ke Command Centre'),detail:T('The officer decision is complete. The case is classified as relevant and non-violation and is ready for the appropriate Command Centre view.','Keputusan petugas selesai. Kasus diklasifikasikan relevan dan bukan pelanggaran, serta siap untuk tampilan Command Centre yang sesuai.'),tone:'border-emerald-200 bg-emerald-50 text-emerald-900'};
    return {label:T('Review Required','Perlu Tinjauan'),detail:T('The officer decision needs further review.','Keputusan petugas memerlukan peninjauan lebih lanjut.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
  })();
  return <div className="space-y-4" data-testid="inbox-human-gate1">
    <header className="rounded-2xl bg-gradient-to-r from-[#801b24] to-[#a52a2f] text-white px-6 py-5 md:px-8 flex flex-col sm:flex-row sm:items-center gap-4">
      <div className="min-w-0 flex-1">
        <h2 className="text-2xl md:text-3xl font-bold">{T('Human Review','Tinjauan Petugas')}</h2>
        <p className="mt-2 text-sm text-[#f9e9e6]">{T('Review saved election information, including posts excluded from the standard Inbox. Not a legal violation finding.','Periksa informasi pemilu tersimpan, termasuk unggahan yang dikecualikan dari Inbox biasa. Bukan temuan pelanggaran hukum.')}</p>
      </div>
      <a className="inline-flex shrink-0 self-start sm:self-center items-center justify-center whitespace-nowrap rounded-lg border border-white/40 bg-white/10 px-4 py-2.5 text-sm font-semibold text-white hover:bg-white/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white" href="/inbox">{T('Back to standard Inbox','Kembali ke Inbox biasa')}</a>
    </header>

    <section className="intel-card p-3 space-y-3" data-testid="gate1-campaign-toolbar">
      <div className="grid items-center gap-4 lg:grid-cols-[minmax(220px,1fr)_minmax(0,3fr)]">
        <label className="block min-w-0 text-sm font-semibold">{T('Campaign','Kampanye')}
          <select aria-label="Human Review campaign" className="intel-input mt-1 w-full" value={campaignId} disabled={loading}
            onChange={e=>chooseCampaign(e.target.value)}>
            <option value="">{T('Select campaign','Pilih kampanye')}</option>
            {campaigns.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <div className="min-w-0 md:border-l md:border-slate-200 md:pl-5" data-testid="gate1-review-summary" aria-label={T('Review Summary','Ringkasan Tinjauan')}>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <div className="text-sm font-medium text-slate-500">{T('Total cases','Total kasus')}</div>
              <div data-i18n-exempt="" className="text-3xl font-bold tabular-nums text-slate-900">{displayCount(decisionStatusCounts.all)}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-slate-500">{T('Completed','Selesai')}</div>
              <div data-i18n-exempt="" className="text-3xl font-bold tabular-nums text-emerald-800">{displayCount((decisionStatusCounts.completed_non_violation||0)+(decisionStatusCounts.completed_violation||0)+(decisionStatusCounts.completed_not_relevant||0))}</div>
            </div>
            <div>
              <div className="text-sm font-medium text-slate-500">{T('Pending','Tertunda')}</div>
              <div data-i18n-exempt="" className="text-3xl font-bold tabular-nums text-amber-800">{displayCount(decisionStatusCounts.pending)}</div>
            </div>
            <div>
              <div className="text-sm font-medium leading-tight text-slate-500">{T('Unable to Determine','Belum Dapat Ditentukan')}</div>
              <div data-i18n-exempt="" className="text-3xl font-bold tabular-nums text-slate-700">{displayCount(decisionStatusCounts.unable_to_determine)}</div>
            </div>
          </div>
          {!decisionStatusCountsAreTotals&&<div role="status" className="mt-1 text-xs text-slate-500">{T('Loading campaign totals…','Memuat total kampanye…')}</div>}
        </div>
      </div>
      {loading&&<p role="status" className="text-xs text-slate-500">{T('Loading authorized campaigns…','Memuat kampanye yang diizinkan…')}</p>}
      {sampleLoading&&<p role="status" className="text-xs text-slate-500">{T('Loading review queue…','Memuat antrean tinjauan…')}</p>}
      {error&&<p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      {!error&&!loading&&campaigns.length===0&&<p className="text-sm text-slate-500">{T('No authorized campaigns.','Tidak ada kampanye yang diizinkan.')}</p>}
    </section>

    


    <details className="intel-card p-3" data-testid="gate1-pilot-diagnostics-disclosure">
      <summary className="cursor-pointer text-xs font-semibold">{T('QA pilot preflight (administrator only)','Pemeriksaan awal pilot QA (khusus administrator)')}</summary>
            <section className="space-y-2 rounded-lg border border-slate-200 p-3" data-testid="gate1-qa-pilot-preflight">
              <h4 className="text-xs font-semibold">{T('Administrator pilot preflight (read only)','Pemeriksaan awal pilot administrator (hanya-baca)')}</h4>
              <p className="text-xs text-slate-500">{T('Checks existing pilot configuration only. Does not create data, enable corrections, call providers or publish intelligence.','Hanya memeriksa konfigurasi pilot yang ada. Tidak membuat data, mengaktifkan koreksi, memanggil penyedia, atau menerbitkan intelijen.')}</p>
              <button type="button" className="intel-ghost text-xs" data-testid="gate1-check-pilot-readiness"
                disabled={pilotBusy||!campaignId} onClick={checkPilotReadiness}>
                {pilotBusy?T('Checking…','Memeriksa…'):T('Check pilot readiness','Periksa kesiapan pilot')}
              </button>
              {pilotError&&<p role="alert" className="text-xs text-rose-800">{pilotError}</p>}
              {pilotStatus&&<div data-testid="gate1-pilot-readiness-report" role="status" className="space-y-1 rounded-md bg-slate-50 p-2 text-xs">
                <p><strong>{T('Pilot type','Jenis pilot')}:</strong> {pilotStatus.qa_pilot_type||'—'}</p>
                <p><strong>{T('Linked evidence','Bukti tertaut')}:</strong> {pilotStatus.linked_source_count??'—'} · <strong>{T('Synthetic','Sintetis')}:</strong> {pilotStatus.synthetic_source_count??'—'} · <strong>{T('Non-synthetic','Non-sintetis')}:</strong> {pilotStatus.non_synthetic_link_count??'—'}</p>
                <p><strong>{T('Pilot write eligibility (diagnostic only)','Kelayakan tulis pilot (hanya diagnostik)')}:</strong> {pilotStatus.ready_for_write_pilot?T('Eligible in isolated QA','Memenuhi syarat di QA terisolasi'):T('Not eligible','Tidak memenuhi syarat')}</p>
                <p className="text-slate-500">{T('This check does not authorize or perform any write.','Pemeriksaan ini tidak mengizinkan atau menjalankan operasi tulis.')}</p>
              </div>}
            </section>
    </details>

    <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(310px,.78fr)_minmax(0,1.55fr)]">
      <section className="intel-card flex min-h-[560px] min-w-0 flex-col gap-3 p-3" aria-label="Human Review source queue">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-bold text-lg">{T('Review Queue','Antrean Tinjauan')}</h3>
        </div>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={T('Officer decision status filter','Filter status keputusan petugas')} data-testid="gate1-decision-status-filters">
          {decisionStatusFilterOptions.map(([value,label])=>
            <button key={value} type="button" aria-pressed={decisionFilter===value} onClick={()=>{if(value!==decisionFilter){queueRequestGeneration.current+=1;setDecisionFilter(value);}}}
              className={'rounded-md border px-2.5 py-1.5 text-[11px] font-semibold '+(decisionFilter===value?'border-[#801b24] bg-[#fff4f2] text-[#801b24]':'border-slate-200 bg-white text-slate-600')}>
              {label} <span data-i18n-exempt="" data-testid={'gate1-count-'+value} className="opacity-70">{'('+displayCount(decisionStatusCounts[value])+')'}</span>
            </button>)}
        </div>
        <div className="flex items-center gap-2">
          <label className="relative min-w-0 flex-1">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"/>
            <input aria-label="Search current review page" data-testid="gate1-queue-search"
              className="intel-input w-full pl-9" value={queueSearch} onChange={e=>setQueueSearch(e.target.value)}
              placeholder={T('Search case ID, keyword, or content…','Cari ID kasus, kata kunci, atau konten…')}/>
          </label>
          <button type="button" aria-label="Toggle queue sort order" className="intel-ghost shrink-0 px-3"
            onClick={()=>setQueueSort(value=>value==='newest'?'oldest':'newest')}>
            <ArrowUpDown className="h-4 w-4"/>
          </button>
        </div>
        <p className="text-[10px] text-slate-500">{T('Search applies to the current page.','Pencarian berlaku pada halaman saat ini.')}</p>
       <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1" data-testid="gate1-review-queue-items" ref={queueScrollRef}>
          {queueItems.map(item=>{const {label:platformLabel,Icon:PlatformIcon,tone:platformTone}=queuePlatform(item.platform);return <button type="button" key={item.result_id}
            onClick={()=>selectSource(item.result_id)}
            className={'block w-full rounded-lg border p-3 text-left transition-colors '+(String(selectedId)===String(item.result_id)?'border-[#b45d63] bg-[#fff8f7] shadow-sm':'border-slate-200 bg-white hover:bg-slate-50')}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-slate-900">#{item.result_id}</span>
                <span className={'rounded-full px-2 py-0.5 text-[10px] font-semibold '+decisionStatusMeta[decisionStatusFor(item)].tone}>
                  {decisionStatusMeta[decisionStatusFor(item)].label}
                </span>
              </div>
              <span className="inline-flex items-center gap-1 text-[10px] font-medium text-slate-600"><PlatformIcon aria-hidden="true" className={'h-3.5 w-3.5 '+platformTone}/>{platformLabel}</span>
            </div>
            <p className="mt-2 line-clamp-2 text-xs font-semibold leading-5 text-slate-900">
              {item.text_preview||actionLabels[item.action]||T('Source content unavailable','Konten sumber tidak tersedia')}
            </p>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
              <span>{T('AI relevance','Relevansi AI')}: {queueRelevance(item.relevance)}</span>
              <span className="flex items-center gap-1"><CalendarDays className="h-3 w-3"/>{queueDate(item.published_at)}</span>
            </div>
          </button>})}
          {!sampleLoading&&queueItems.length===0&&<p data-testid="gate1-empty-campaign-diagnosis" role="status" className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
            {queueSearch?T('No loaded records match this search.','Tidak ada catatan yang dimuat cocok dengan pencarian ini.'):
              T('No eligible campaign evidence matches the current filters.','Tidak ada bukti kampanye yang cocok dengan filter saat ini.')}
          </p>}
          {sample?.scan_limited&&<p className="text-xs text-amber-800">{T('Search continues on the next request; results are not complete yet.','Pencarian berlanjut pada permintaan berikutnya; hasil belum lengkap.')}</p>}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          <span data-i18n-exempt="" data-testid="gate1-page-range" className="text-[10px] text-slate-500" aria-live="polite">
            {sampleLoading?T('Loading page…','Memuat halaman…'):queueSearch.trim()
              ?T('Matches on this page: ','Cocok di halaman ini: ')+queueItems.length
              :T('Showing','Menampilkan')+' '+(pageRange.first===0?'0':pageRange.first+'–'+pageRange.last)+' '+T('of','dari')+' '+pageRange.total+' '+T('cases','kasus')}
          </span>
          <div className="flex items-center gap-1">
            <button type="button" data-testid="gate1-page-prev" aria-label={T('Previous page','Halaman sebelumnya')} className="intel-ghost px-2 py-1 disabled:opacity-40" disabled={sampleLoading||pageIndex===0} onClick={()=>moveReviewPage(-1)}><ChevronLeft className="h-4 w-4"/></button>
            <span data-i18n-exempt="" className="text-[10px] tabular-nums text-slate-500">{pageIndex+1}{typeof pageTotal==='number'?' / '+Math.max(1,Math.ceil(pageTotal/10)):''}</span>
            <button type="button" data-testid="gate1-page-next" aria-label={T('Next page','Halaman berikutnya')} className="intel-ghost px-2 py-1 disabled:opacity-40" disabled={sampleLoading||!sample?.has_more||!sample?.next_cursor||(typeof pageTotal==='number'&&pageRange.last>=pageTotal)} onClick={()=>moveReviewPage(1)}><ChevronRight className="h-4 w-4"/></button>
          </div>
        </div>
      </section>

      <div className="min-w-0 space-y-3">
        <section className="intel-card p-3 space-y-3" aria-label="Human Review case overview" data-testid="gate1-case-overview">
          <h3 className="font-bold text-base">{T('Case Overview','Ringkasan Kasus')}</h3>
          {detail?<>
            <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2" data-testid="gate1-source-title">
              <p className="text-sm font-semibold leading-5 text-slate-900 break-words">
                {sourceDisplayTitle||T('Original source content','Konten sumber asli')}
                {sourceUrl&&<> <a className="break-all text-slate-800 underline decoration-slate-400 underline-offset-2" href={sourceUrl} target="_blank" rel="noopener noreferrer">{sourceUrl}</a></>}
              </p>
              <button type="button" className="inline-flex items-center gap-1 text-xs font-semibold text-[#801b24] underline underline-offset-2"
                data-testid="gate1-open-original-source" onClick={openSourceDetails}>
                {T('Open original source','Buka sumber asli')}
              </button>
            </div>
            <div className="grid grid-cols-2 items-start gap-x-4 gap-y-3 rounded-lg border border-slate-200 bg-slate-50/60 px-3 py-3 sm:grid-cols-3 xl:grid-cols-[minmax(0,.65fr)_minmax(0,.85fr)_minmax(0,1.65fr)_minmax(0,1.25fr)_minmax(0,1.4fr)]">
              <div className="min-w-0">
                <p className="text-xs font-medium leading-4 text-slate-500">{T('Case','Kasus')}</p>
                <p className="mt-1 text-sm font-semibold leading-6 text-slate-900">#{detail.result_id}</p>

              </div>
              <div className="min-w-0"><p className="text-xs font-medium leading-4 text-slate-500">{T('Platform','Platform')}</p><p className="mt-1 text-sm font-semibold leading-6 text-slate-900">{detail.platform||'—'}</p></div>
              <div className="min-w-0"><p className="text-xs font-medium leading-4 text-slate-500">{T('Publication date','Tanggal publikasi')}</p><p className="mt-1 text-sm font-semibold leading-6 text-slate-900">{formatPublicationDate(detail.published_at)}</p></div>
              <div className="min-w-0"><p className="text-xs font-medium leading-4 text-slate-500">{T('Source completeness','Kelengkapan sumber')}</p>
                <span className={'mt-1 inline-flex min-h-6 items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold leading-5 '+(sourceCompleteness==='Complete'?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-800')}>
                  {sourceCompleteness==='Complete'?<CheckCircle2 className="h-3.5 w-3.5 shrink-0"/>:<AlertTriangle className="h-3.5 w-3.5 shrink-0"/>}{T(sourceCompleteness,sourceCompleteness==='Complete'?'Lengkap':sourceCompleteness==='Partial'?'Sebagian':'Belum tercatat')}
                </span>
              </div>
              <div className="min-w-0"><p className="text-xs font-medium leading-4 text-slate-500">{T('Information completeness','Kelengkapan informasi')}</p>
                <span className={'mt-1 inline-flex min-h-6 items-center gap-1.5 rounded-md px-2 py-0.5 text-xs font-semibold leading-5 '+(informationCompleteness==='Complete'?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-800')}>
                  {informationCompleteness==='Complete'?<CheckCircle2 className="h-3.5 w-3.5 shrink-0"/>:<AlertTriangle className="h-3.5 w-3.5 shrink-0"/>}{T(informationCompleteness,informationCompleteness==='Complete'?'Lengkap':informationCompleteness==='Not assessed'?'Belum dinilai':'Perlu ditinjau')}
                </span>
              </div>
            </div>
          </>:<p className="text-xs text-slate-500">{detailLoading?T('Loading selected case…','Memuat kasus terpilih…'):T('Select a record from the Review Queue to see its overview.','Pilih catatan dari Antrean Tinjauan untuk melihat ringkasannya.')}</p>}
        </section>

        <section className="intel-card p-3" aria-label="AI assessment" data-testid="gate1-ai-assessment-full-width">
          {detail?<div data-testid="gate1-ai-assessment-card">
            {realQaSelected?<AssessmentReviewProjection record={detail} language={language} humanReview/>:<AssessmentReviewProjection record={detail} language={language}/>}
          </div>:<div className="min-h-[220px] rounded-lg border border-slate-200 p-3 text-xs text-slate-500">
            {T('The saved AI assessment will appear here.','Penilaian AI tersimpan akan muncul di sini.')}
          </div>}
        </section>

        {detail&&<section className="intel-card p-4 space-y-4" data-testid="gate1-unified-officer-decision">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-900">{T('Officer Decision','Keputusan Petugas')}</h3>
            {officerDecisionStatus&&<span data-testid="gate1-officer-decision-status" className={'rounded-full border px-2.5 py-1 text-[11px] font-semibold '+officerDecisionStatus.tone}>{officerDecisionStatus.label}</span>}
          </div>
          <p className="text-xs text-slate-600">{T('Use the saved AI assessment and original evidence as guidance. These decisions record the officer assessment; they do not establish a legal violation.','Gunakan penilaian AI tersimpan dan bukti asli sebagai panduan. Keputusan ini mencatat penilaian petugas, bukan menetapkan pelanggaran hukum.')}</p>
          {officerDecisionStatus&&!officerDecisionLoading&&<div data-testid="gate1-officer-decision-status-detail" className={'rounded-lg border p-3 text-xs '+officerDecisionStatus.tone}>
            <p className="font-semibold">{officerDecisionStatus.label}</p>
            <p className="mt-1 leading-5">{officerDecisionStatus.detail}</p>
            <p className="mt-1 text-[10px] opacity-75">{T('Last submitted officer decision','Keputusan petugas terakhir dikirim')}{officerDecision?.reviewed_at?' · '+officerDecision.reviewed_at:''}</p>
          </div>}
          {officerDecisionLoading?<p role="status" className="text-xs text-slate-500">{T('Loading previous officer decision…','Memuat keputusan petugas sebelumnya…')}</p>:<>
            <fieldset className="space-y-2">
              <legend className="text-xs font-semibold text-slate-800">{T('1. Is this information relevant to the election?','1. Apakah informasi ini relevan dengan pemilu?')}</legend>
              <select data-testid="gate1-officer-election-relevance" disabled={!canEditOfficerDecision} aria-label={T('Election relevance decision','Keputusan relevansi pemilu')} className="intel-input mt-1 w-full"
                value={officerRelevance} onChange={e=>{setOfficerRelevance(e.target.value);if(e.target.value!=='RELEVANT'){setOfficerViolation('');setCorrectionBasis('');setAdditionalInformation('');}}}>
                <option value="">{T('Select election relevance…','Pilih relevansi pemilu…')}</option>
                <option value="RELEVANT">{T('Relevant','Relevan')}</option>
                <option value="NOT_RELEVANT">{T('Not Relevant','Tidak Relevan')}</option>
                <option value="UNABLE_TO_DETERMINE">{T('Unable to Determine','Belum Dapat Ditentukan')}</option>
              </select>

            </fieldset>
            {officerRelevance==='RELEVANT'&&<fieldset className="space-y-2 border-t border-slate-100 pt-3">
              <legend className="text-xs font-semibold text-slate-800">{T('2. Does this case indicate a potential electoral violation?','2. Apakah kasus ini menunjukkan indikasi potensi pelanggaran pemilu?')}</legend>
              <select data-testid="gate1-officer-violation-assessment" disabled={!canEditOfficerDecision} aria-label={T('Violation assessment decision','Keputusan penilaian pelanggaran')} className="intel-input mt-1 w-full"
                value={officerViolation} onChange={e=>{setOfficerViolation(e.target.value);if(e.target.value!=='POTENTIAL_VIOLATION')setCorrectionBasis('');if(!['POTENTIAL_VIOLATION','UNABLE_TO_DETERMINE'].includes(e.target.value))setAdditionalInformation('');}}>
                <option value="">{T('Select violation assessment…','Pilih penilaian pelanggaran…')}</option>
                <option value="NON_VIOLATION">{T('Non-Violation','Bukan Pelanggaran')}</option>
                <option value="POTENTIAL_VIOLATION">{T('Potential Violation','Potensi Pelanggaran')}</option>
                <option value="UNABLE_TO_DETERMINE">{T('Unable to Determine','Belum Dapat Ditentukan')}</option>
              </select>
              {officerViolation==='POTENTIAL_VIOLATION'&&<div className="block text-xs font-semibold">{T('3. Correction Basis *','3. Dasar Koreksi *')}
                <OfficerReferenceDropdown testId="gate1-officer-correction-basis" label={T('Correction Basis','Dasar Koreksi')} disabled={!canEditOfficerDecision} value={correctionBasis} options={correctionBasisOptions} onChange={setCorrectionBasis} language={language} placeholder={T('Select correction basis…','Pilih dasar koreksi…')}/>
              </div>}

            </fieldset>}
            {officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&<section className="space-y-2 border-t border-slate-100 pt-3" data-testid="gate1-officer-jurisdiction">
              <div className="flex items-center justify-between gap-2">
                <div><h4 className="text-xs font-semibold text-slate-800">{T('4. Incident Jurisdiction','4. Wilayah Kejadian')}</h4>
                  <p className="text-[11px] text-slate-500">{T('Country and Province are required for a Completed review. Other location details are optional.','Negara dan Provinsi wajib diisi agar tinjauan Selesai. Detail lokasi lainnya opsional.')}</p>
                </div>
                {jurisdictionComplete?<span className="rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-semibold text-emerald-800">{T('Complete','Lengkap')}</span>:<span className="rounded-full bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-800">{T('Incomplete','Belum lengkap')}</span>}
              </div>
              <div className="rounded-lg border border-slate-200 p-3 flex items-center justify-between gap-3">
                <div className="min-w-0 text-xs text-slate-700">
                  {jurisdictionLoading?T('Loading jurisdiction…','Memuat wilayah kejadian…'):
                    jurisdictionComplete?[jurisdictionRecord.value.country,jurisdictionRecord.value.province,jurisdictionRecord.value.city].filter(Boolean).join(' · '):T('Country and Province have not both been provided.','Negara dan Provinsi belum sama-sama diisi.')}
                </div>
                <button type="button" className="intel-ghost shrink-0 text-xs" disabled={!canEditOfficerDecision||jurisdictionLoading||jurisdictionSaving}
                  onClick={()=>{setError('');setJurisdictionDraft({...jurisdictionRecord?.value||{country:'',province:'',city:'',district:'',specific_location:''}});setJurisdictionPanelOpen(true);}}>
                  {T('Open Incident Jurisdiction','Buka Wilayah Kejadian')} →
                </button>
              </div>
            </section>}
            {officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&<section className="space-y-2 border-t border-slate-100 pt-3" data-testid="gate1-officer-involved-parties">
              <div className="flex items-center justify-between gap-2"><div><h4 className="text-xs font-semibold text-slate-800">{T('5. Involved Parties','5. Pihak Terkait')}</h4><p className="text-[11px] text-slate-500">{T('At least one involved party is required for a Completed review.','Minimal satu pihak terkait wajib diisi agar tinjauan Selesai.')}</p></div>
                {involvedPartiesComplete?<span className="rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-semibold text-emerald-800">{T('Complete','Lengkap')}</span>:<span className="rounded-full bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-800">{T('Incomplete','Belum lengkap')}</span>}</div>
              <div className="rounded-lg border border-slate-200 p-3 flex items-center justify-between gap-3"><p className="text-xs text-slate-700">{involvedPartiesLoading?T('Loading involved parties…','Memuat pihak terkait…'):involvedPartiesComplete?T('At least one involved party is recorded.','Minimal satu pihak terkait sudah dicatat.'):T('No complete involved-party entry is recorded. Add at least one name and role/type.','Belum ada pihak terkait lengkap yang dicatat. Tambahkan minimal satu nama dan peran/jenis.')}</p>
                <button type="button" className="intel-ghost shrink-0 text-xs" disabled={!canEditOfficerDecision||involvedPartiesLoading||involvedPartiesSaving} onClick={()=>{setError('');setInvolvedPartiesDraft(Object.fromEntries(partyKeys.map(key=>[key,(involvedPartiesRecord?.value?.[key]||[]).map(row=>({...row}))])));setInvolvedPartiesPanelOpen(true);}}>{T('Open Involved Parties','Buka Pihak Terkait')} →</button></div>
            </section>}
            {(officerRelevance&&(!['RELEVANT'].includes(officerRelevance)||officerViolation))&&<label className="block text-xs font-semibold border-t border-slate-100 pt-3">{officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&correctionBasis==='OTHER_SPECIFIED'?T('Additional Information * (specify other basis)','Informasi Tambahan * (jelaskan dasar lainnya)'):T('Additional Information (optional)','Informasi Tambahan (opsional)')}
              <textarea data-testid="gate1-officer-additional-information" disabled={!canEditOfficerDecision} className="intel-input mt-1 w-full" rows={3} maxLength={1500} value={additionalInformation} onChange={e=>setAdditionalInformation(e.target.value)} placeholder={T('Add any context, explanation or notes that may help future reviewers…','Tambahkan konteks, penjelasan, atau catatan untuk membantu pemeriksa berikutnya…')}/>
            </label>}
            {involvedPartiesPanelOpen&&<div className="fixed inset-0 z-[101] flex justify-end" data-testid="gate1-officer-involved-parties-panel">
              <button type="button" aria-label={T('Close involved parties panel','Tutup panel pihak terkait')} className="absolute inset-0 bg-slate-900/35" onClick={()=>setInvolvedPartiesPanelOpen(false)}/>
              <aside role="dialog" aria-modal="true" aria-label={T('Involved Parties','Pihak Terkait')} className="relative z-10 flex h-full w-full max-w-[560px] flex-col border-l border-slate-200 bg-white shadow-2xl">
                <header className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><h3 className="font-semibold">{T('Involved Parties','Pihak Terkait')}</h3><p className="mt-1 text-xs text-slate-500">{T('Record at least one person, political party or organization connected to the reported incident.','Catat minimal satu orang, partai politik, atau organisasi yang terkait dengan dugaan kejadian.')}</p></div><button type="button" className="intel-ghost" onClick={()=>setInvolvedPartiesPanelOpen(false)}>{T('Close','Tutup')}</button></header>
                <div className="min-h-0 flex-1 overflow-y-auto space-y-3 px-5 py-4">
                  {['candidate_names','political_parties','organizations'].map(key=><section key={key} className="rounded-lg border border-slate-200 p-3 space-y-2"><h4 className="text-xs font-semibold">{key==='candidate_names'?T('People / candidates','Orang / kandidat'):key==='political_parties'?T('Political parties','Partai politik'):T('Organizations','Organisasi')}</h4>
                    {(involvedPartiesDraft[key]||[]).map((item,index)=><div key={index} className="rounded bg-slate-50 p-2 space-y-2">
                      <label className="block text-xs font-semibold">{T('Name *','Nama *')}<input className="intel-input mt-1 w-full" value={item.name} onChange={e=>setInvolvedPartiesDraft(old=>({...old,[key]:old[key].map((x,j)=>j===index?{...x,name:e.target.value}:x)}))}/></label>
                      <label className="block text-xs font-semibold">{T('Role / type *','Peran / jenis *')}<input className="intel-input mt-1 w-full" value={item.role} onChange={e=>setInvolvedPartiesDraft(old=>({...old,[key]:old[key].map((x,j)=>j===index?{...x,role:e.target.value}:x)}))}/></label>
                      <label className="block text-xs font-semibold">{T('Notes (optional)','Catatan (opsional)')}<textarea className="intel-input mt-1 w-full" rows={2} value={item.notes} onChange={e=>setInvolvedPartiesDraft(old=>({...old,[key]:old[key].map((x,j)=>j===index?{...x,notes:e.target.value}:x)}))}/></label>
                      <button type="button" className="text-xs text-[#801b24] underline" onClick={()=>setInvolvedPartiesDraft(old=>({...old,[key]:old[key].filter((_,j)=>j!==index)}))}>{T('Remove','Hapus')}</button>
                    </div>)}
                    <button type="button" className="intel-ghost text-xs" onClick={()=>setInvolvedPartiesDraft(old=>({...old,[key]:[...old[key],{name:'',role:'',notes:''}]}))}>{T('Add entry','Tambah entri')}</button>
                  </section>)}
                  <p className="text-[11px] text-slate-500">{T('At least one complete entry with a name and role/type is required. Do not infer a person’s role or allegation from a mention alone.','Minimal satu entri lengkap dengan nama dan peran/jenis wajib diisi. Jangan menyimpulkan peran atau tuduhan hanya dari penyebutan nama.')}</p>
                </div>
                <footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-4"><button type="button" className="intel-ghost text-xs" onClick={()=>setInvolvedPartiesPanelOpen(false)}>{T('Cancel','Batal')}</button><button type="button" className="rounded-md bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50" disabled={!canEditOfficerDecision||involvedPartiesSaving||involvedPartiesLoading||!involvedPartiesRecord||!changedPartyKeys.length||invalidPartyDraft} onClick={saveInvolvedParties}>{involvedPartiesSaving?T('Saving…','Menyimpan…'):T('Save Involved Parties','Simpan Pihak Terkait')}</button></footer>
              </aside>
            </div>}
            {jurisdictionPanelOpen&&<div className="fixed inset-0 z-[100] flex justify-end" data-testid="gate1-officer-jurisdiction-panel">
              <button type="button" aria-label={T('Close jurisdiction panel','Tutup panel wilayah')} className="absolute inset-0 bg-slate-900/35" onClick={()=>setJurisdictionPanelOpen(false)}/>
              <aside role="dialog" aria-modal="true" aria-label={T('Incident Jurisdiction','Wilayah Kejadian')} className="relative z-10 flex h-full w-full max-w-[560px] flex-col border-l border-slate-200 bg-white shadow-2xl">
                <header className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><h3 className="font-semibold">{T('Incident Jurisdiction','Wilayah Kejadian')}</h3><p className="mt-1 text-xs text-slate-500">{T('Enter where the reported incident allegedly occurred.','Masukkan lokasi dugaan kejadian.')}</p></div><button type="button" className="intel-ghost" onClick={()=>setJurisdictionPanelOpen(false)}>{T('Close','Tutup')}</button></header>
                <div className="min-h-0 flex-1 overflow-y-auto space-y-3 px-5 py-4">
                  <label className="block text-xs font-semibold">{T('Country *','Negara *')}<input className="intel-input mt-1 w-full" value={jurisdictionDraft.country||''} maxLength={300} onChange={e=>setJurisdictionDraft(old=>({...old,country:e.target.value}))}/></label>
                  <div className="block text-xs font-semibold">{T('Province *','Provinsi *')}<OfficerReferenceDropdown testId="gate1-jurisdiction-province" label={T('Province','Provinsi')} value={jurisdictionDraft.province||''} options={provinceOptions()} onChange={v=>setJurisdictionDraft(old=>changeProvince(old,v))} searchable language={language} placeholder={T('Select province…','Pilih provinsi…')}/></div>
                  <div className="block text-xs font-semibold">{T('Regency / City','Kabupaten / Kota')}<OfficerReferenceDropdown key={jurisdictionDraft.province} testId="gate1-jurisdiction-regency" label={T('Regency / City','Kabupaten / Kota')} value={jurisdictionDraft.city||''} options={regencyOptions(jurisdictionDraft.province)} onChange={v=>setJurisdictionDraft(old=>changeRegency(old,v))} searchable disabled={!provinceReference} language={language} placeholder={provinceReference?T('Select regency / city…','Pilih kabupaten / kota…'):T('Select province first','Pilih provinsi terlebih dahulu')}/></div>
                  {['district','specific_location'].map((key,i)=><label key={key} className="block text-xs font-semibold">{i===0?T('District','Kecamatan'):T('Specific Location','Lokasi Spesifik')}<input className="intel-input mt-1 w-full" value={jurisdictionDraft[key]||''} maxLength={300} onChange={e=>setJurisdictionDraft(old=>({...old,[key]:e.target.value}))}/></label>)}
                  <p className="text-[11px] text-slate-500">{T('Province and regency reference: supplied draft list, not an approved access registry. Previously saved values remain visible.','Referensi provinsi dan kabupaten/kota: daftar draf yang diberikan, bukan registri akses yang disahkan. Nilai tersimpan sebelumnya tetap terlihat.')}</p>
                  <p className="text-[11px] text-slate-500">{T('Only Country and Province determine review completion. The other fields are optional.','Hanya Negara dan Provinsi yang menentukan kelengkapan tinjauan. Kolom lainnya opsional.')}</p>
                </div>
                <footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-4">
                  <button type="button" className="intel-ghost text-xs" onClick={()=>setJurisdictionPanelOpen(false)}>{T('Cancel','Batal')}</button>
                  <button type="button" className="rounded-md bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50" disabled={!canEditOfficerDecision||jurisdictionSaving||!jurisdictionRecord||jurisdictionLoading||!jurisdictionChanged||jurisdictionReferenceInvalid}
                    onClick={saveIncidentJurisdiction}>{jurisdictionSaving?T('Saving…','Menyimpan…'):T('Save Jurisdiction','Simpan Wilayah')}</button>
                </footer>
              </aside>
            </div>}
            {canEditOfficerDecision&&revisionRequired&&<section className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2" data-testid="gate1-decision-revision">
              <h4 className="text-xs font-semibold">{T('Decision Revision','Revisi Keputusan')}</h4>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div><p className="text-slate-500">{T('Previous decision','Keputusan sebelumnya')}</p><p className="font-medium">{formatCaseAuditValue(previousDecision?.election_relevance,'',language)} · {formatCaseAuditValue(previousDecision?.violation_assessment,'',language)}</p></div>
                <div><p className="text-slate-500">{T('New decision','Keputusan baru')}</p><p className="font-medium">{formatCaseAuditValue(decisionDraft.election_relevance,'',language)} · {formatCaseAuditValue(decisionDraft.violation_assessment,'',language)}</p></div>
              </div>
              <label className="block text-xs font-semibold">{T('Revision Justification *','Alasan Revisi *')}
                <textarea data-testid="gate1-revision-justification" disabled={!canEditOfficerDecision} className="intel-input mt-1 w-full" rows={3} maxLength={1500} value={revisionJustification} onChange={e=>setRevisionJustification(e.target.value)} placeholder={T('Explain why this decision is being revised (minimum 10 characters)…','Jelaskan alasan revisi keputusan ini (minimal 10 karakter)…')}/>
              </label>
              <p className="text-[11px] text-slate-500">{T('The revised decision takes effect immediately. Previous decisions remain in audit history.','Keputusan revisi langsung berlaku. Keputusan sebelumnya tetap tersimpan dalam riwayat audit.')}</p>
            </section>}
            {isDecisionRevision&&!revisionRequired&&<p className="text-xs text-slate-500">{T('No changes to the saved decision.','Tidak ada perubahan pada keputusan tersimpan.')}</p>}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
              <p className="text-[11px] text-slate-500">{T('QA only: saved decisions are audited and do not publish or route cases to Command Centre.','Khusus QA: keputusan tersimpan dalam audit dan tidak menerbitkan atau meneruskan kasus ke Command Centre.')}</p>
              <button type="button" data-testid="gate1-save-unified-officer-decision" className="rounded-md border border-[#801b24] bg-[#801b24] px-4 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-[#68151d] hover:border-[#68151d] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#801b24] disabled:cursor-not-allowed disabled:border-slate-300 disabled:bg-slate-300 disabled:text-slate-600 disabled:shadow-none"
                disabled={officerDecisionSaving||!decisionReady||revisionBlocked||!detail.can_review_information||!detail.can_correct_relevance||!officerRelevance||
                  (officerRelevance==='RELEVANT'&&!officerViolation)||
                  (officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&(!correctionBasis||otherNeedsExplanation))}
                onClick={saveUnifiedOfficerDecision}>
                {officerDecisionSaving?T('Saving…','Menyimpan…'):isDecisionRevision?T('Submit Revised Decision','Kirim Revisi Keputusan'):T('Submit Officer Decision','Kirim Keputusan Petugas')}
              </button>
            </div>
            {(!detail.can_review_information||!detail.can_correct_relevance)&&<p className="text-xs text-amber-800">{T('This record is currently read-only for your account or QA configuration.','Catatan ini sedang hanya-baca untuk akun atau konfigurasi QA Anda.')}</p>}
          </>}
        </section>}
        {detail&&<section className="intel-card p-4 space-y-3" data-testid="gate1-officer-audit-history">
            <div className="flex items-center justify-between gap-3">
              <div><h3 className="text-sm font-bold text-slate-900">{T('Value Changes & Audit History','Perubahan Nilai & Riwayat Audit')}</h3>
                <p className="mt-1 text-xs text-slate-500">{T('Review previous officer decisions and recorded changes to this case. Original AI and source information remain preserved.','Lihat keputusan petugas sebelumnya dan perubahan yang tercatat pada kasus ini. Data AI dan sumber asli tetap dipertahankan.')}</p>
              </div>
            </div>
            <details className="rounded-lg border border-slate-200 p-3" data-testid="gate1-officer-audit-history-details">
              <summary className="cursor-pointer text-sm font-semibold flex items-center justify-between gap-2">
                <span>{T('View history','Lihat riwayat')}</span>
              </summary>
              <div className="pt-3 space-y-3">
                {caseAuditHistoryLoading&&<p role="status" className="text-xs text-slate-500">{T('Loading case history…','Memuat riwayat kasus…')}</p>}
                {caseAuditHistoryError&&<p role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{caseAuditHistoryError}</p>}
                {!caseAuditHistoryLoading&&!caseAuditHistoryError&&caseAuditHistory.items.map(item=>{
                  const payload=item.decision||item;
                  const actor=item.reviewer_name||item.reviewer_id||'—';
                  const isDecision=item.event_kind==='initial_decision'||item.event_kind==='decision_revision';
                  const isRevision=item.event_kind==='decision_revision';
                  const previous=item.previous_decision||{};
                  const fields=[['election_relevance',T('Election Relevance','Relevansi Pemilu')],['violation_assessment',T('Violation Assessment','Penilaian Pelanggaran')],['correction_basis',T('Correction Basis','Dasar Koreksi')],['additional_information',T('Additional Information','Informasi Tambahan')],['relevance_rationale',T('Relevance rationale','Alasan relevansi')],['violation_rationale',T('Violation rationale','Alasan pelanggaran')]];
                  const changes=fields.filter(([key])=>isRevision?(previous[key]??'')!==(payload[key]??''):Boolean(payload[key]));
                  const groupedFields=Array.isArray(item.fields)?item.fields.filter(x=>x&&typeof x.field==='string'):[];
                  const correctionField=payload.field_name||payload.field||item.action||'';
                  const previousValue=payload.old_effective_value??payload.previous_value??payload.old_value;
                  const updatedValue=payload.new_effective_value??payload.value??payload.new_value;
                  const compare=(before,after,field)=><div className="grid gap-2 sm:grid-cols-2">
                    <div className="rounded-md bg-slate-50 px-3 py-2"><p className="text-[10px] font-semibold text-slate-500">{T('Previous value','Nilai sebelumnya')}</p><p className="mt-1 text-xs break-words">{formatCaseAuditValue(before,field,language)}</p></div>
                    <div className="rounded-md bg-blue-50 px-3 py-2"><p className="text-[10px] font-semibold text-blue-700">{T('Updated value','Nilai terbaru')}</p><p className="mt-1 text-xs break-words font-medium">{formatCaseAuditValue(after,field,language)}</p></div>
                  </div>;
                  return <article key={item.revision} className="rounded-lg border border-slate-200 bg-white p-3 space-y-2" data-testid="gate1-officer-audit-event">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-800">{isRevision?T('Decision Revision','Revisi Keputusan'):isDecision?T('Initial Officer Decision','Keputusan Petugas Awal'):T('Information change','Perubahan informasi')}</span>
                      {item.is_current_decision&&<span className="rounded-full bg-emerald-50 px-2 py-1 text-[10px] text-emerald-800">{T('Current decision','Keputusan aktif')}</span>}
                    </div>
                    <p className="text-[10px] text-slate-500">#{item.revision} · {item.occurred_at?new Date(item.occurred_at).toLocaleString(language==='id'?'id-ID':'en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Asia/Jakarta'})+' WIB':'—'}</p>
                    <p className="text-[11px] text-slate-500">{T('Officer','Petugas')}: {actor}</p>
                    {isDecision?<div className="space-y-2">{changes.map(([key,label])=><div key={key}><p className="text-xs font-semibold text-slate-700">{label}</p>{isRevision?compare(previous[key],payload[key],key):<p className="text-xs break-words">{formatCaseAuditValue(payload[key],key,language)}</p>}</div>)}{isRevision&&!changes.length&&<p className="text-xs text-slate-500">{T('Decision revalidated; no decision values changed.','Keputusan divalidasi ulang; nilai keputusan tidak berubah.')}</p>}</div>:groupedFields.length?<div className="space-y-3" data-testid="gate1-grouped-audit-fields">{groupedFields.map((x,i)=><div key={x.field+'-'+i} className="space-y-1">
                      <p className="text-xs font-semibold">{x.field.replaceAll('_',' ')}</p>
                      {compare(x.previous,x.value,x.field)}
                      {x.correction_basis&&<p className="text-xs text-slate-600">{T('Correction basis','Dasar koreksi')}: {formatCaseAuditValue(x.correction_basis,'correction_basis',language)}</p>}
                      {x.field_reason&&<p className="text-xs break-words">{T('Officer note','Catatan petugas')}: {x.field_reason}</p>}
                      {x.verification&&<p className="text-xs text-slate-500">{T('Verification','Verifikasi')}: {formatCaseAuditValue(x.verification,'',language)}</p>}
                      {originalLink(x.evidence_url)&&<a className="text-xs underline break-all" href={originalLink(x.evidence_url)} target="_blank" rel="noopener noreferrer">{T('Supporting reference','Referensi pendukung')}</a>}
                    </div>)}</div>:<div className="space-y-2">
                      <p className="text-xs font-semibold">{correctionField.replaceAll('_',' ')}</p>
                      {(previousValue!==undefined||updatedValue!==undefined)?compare(previousValue,updatedValue,correctionField):<p className="text-xs text-slate-500">{T('Recorded audit action','Aktivitas audit tercatat')}: {item.action}</p>}
                    </div>}
                    {item.revision_justification&&<p className="border-t border-slate-100 pt-2 text-xs break-words">{T('Revision Justification','Alasan Revisi')}: {item.revision_justification}</p>}
                    {(payload.reason||payload.rationale)&&<p className="border-t border-slate-100 pt-2 text-xs break-words">{T('Justification','Alasan')}: {payload.reason||payload.rationale}</p>}
                  </article>;
                })}
                {!caseAuditHistoryLoading&&!caseAuditHistoryError&&!caseAuditHistory.total&&<p className="text-xs text-slate-500">{T('No previous officer changes have been recorded for this case.','Belum ada perubahan petugas yang tercatat untuk kasus ini.')}</p>}
                {!caseAuditHistoryLoading&&!caseAuditHistoryError&&caseAuditHistory.total>0&&<div className="flex items-center justify-between gap-2 border-t border-slate-100 pt-3" data-testid="gate1-audit-pagination">
                  <span data-i18n-exempt="" className="text-[10px] text-slate-500">{T('Showing','Menampilkan')} {(caseAuditHistory.page-1)*10+1}–{(caseAuditHistory.page-1)*10+caseAuditHistory.items.length} {T('of','dari')} {caseAuditHistory.total} {T('events','aktivitas')}</span>
                  <div className="flex items-center gap-1">
                    <button type="button" aria-label={T('Previous audit page','Halaman audit sebelumnya')} className="intel-ghost px-2 py-1 disabled:opacity-40" disabled={auditPage<=1} onClick={()=>setAuditPage(p=>p-1)}><ChevronLeft className="h-4 w-4"/></button>
                    <span className="text-[10px] tabular-nums">{caseAuditHistory.page} / {Math.ceil(caseAuditHistory.total/10)}</span>
                    <button type="button" aria-label={T('Next audit page','Halaman audit berikutnya')} className="intel-ghost px-2 py-1 disabled:opacity-40" disabled={auditPage>=Math.ceil(caseAuditHistory.total/10)} onClick={()=>setAuditPage(p=>p+1)}><ChevronRight className="h-4 w-4"/></button>
                  </div>
                </div>}
                <p className="text-[10px] text-slate-400">{T('History is read-only and limited to records available to your account. Original AI assessments and source evidence are not overwritten.','Riwayat hanya-baca dan terbatas pada catatan yang dapat diakses akun Anda. Penilaian AI dan bukti sumber asli tidak ditimpa.')}</p>
              </div>
            </details>
          </section>}

        {sourceModalOpen&&detail&&<div className="fixed inset-0 z-[90] flex justify-end" data-testid="gate1-source-details-modal">
          <button type="button" aria-label={T('Close original data','Tutup data asli')} className="absolute inset-0 bg-slate-900/35" onClick={closeSourceDetails}/>
          <aside role="dialog" aria-modal="true" aria-label={T('Original data','Data asli')}
            className="relative z-10 flex h-full w-full max-w-[680px] flex-col border-l border-slate-200 bg-white shadow-2xl">
            <header className="flex items-center justify-between gap-3 border-b border-slate-200 px-5 py-4">
              <div>
                <h3 className="text-base font-semibold text-slate-900">{T('Original Data','Data Asli')}</h3>
                <p className="mt-1 text-xs text-slate-500">{T('Original source information is read-only.','Informasi sumber asli hanya-baca.')}</p>
              </div>
              <button type="button" className="intel-ghost px-3 py-1.5 text-xs" onClick={closeSourceDetails}>{T('Close','Tutup')}</button>
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-4 space-y-5">
              {sourceMetadataLoading&&<p role="status" className="text-xs text-slate-500">{T('Loading original metadata…','Memuat metadata asli…')}</p>}
              <section className="space-y-2">
                <h4 className="text-sm font-semibold">{T('Basic information','Informasi dasar')}</h4>
                {[
                  ['Source ID',detail.result_id],['Collection time',detail.published_at],
                  ['Ingestion method',detail.provider||''],['Source type',detail.content_type||''],
                ].map(([label,value])=><div key={label} className="grid grid-cols-[minmax(120px,.7fr)_minmax(0,1fr)] gap-3 border-b border-slate-100 py-2 text-xs"><span className="text-slate-500">{T(label,label)}</span><strong className="break-words">{value||T('Not recorded','Belum tercatat')}</strong></div>)}
              </section>
              <section className="space-y-2">
                <h4 className="text-sm font-semibold">{T('Source details','Detail sumber')}</h4>
                {[
                  ['Platform',detail.platform],['Publication date',formatPublicationDate(detail.published_at)],
                  ['Author',detail.author_name||''],['Language',detail.language||''],
                  ['Source URL',detail.canonical_url||''],
                ].map(([label,value])=><div key={label} className="grid grid-cols-[minmax(120px,.7fr)_minmax(0,1fr)] gap-3 border-b border-slate-100 py-2 text-xs">
                  <span className="text-slate-500">{T(label,label)}</span>
                  {label==='Source URL'&&value?<a className="break-all font-semibold text-[#801b24] underline" href={originalLink(value)||'#'} target="_blank" rel="noopener noreferrer">{value}</a>:
                    <span className="break-words">{value||T('Not recorded','Belum tercatat')}</span>}
                </div>)}
              </section>
              <section className="space-y-2">
                <h4 className="text-sm font-semibold">{T('Content information','Informasi konten')}</h4>
                <div className="border-b border-slate-100 py-2 text-xs">
                  <p className="text-slate-500">{T('Title','Judul')}</p>
                  <p className="mt-1 font-semibold text-slate-800">{sourceDisplayTitle||T('Not recorded','Belum tercatat')}</p>
                </div>
                <div className="border-b border-slate-100 py-2 text-xs">
                  <p className="text-slate-500">{T('Content','Konten')}</p>
                  <p className="mt-1 whitespace-pre-wrap break-words leading-5 text-slate-700">{sourceOriginalContent||T('No original text was saved for this source.','Tidak ada teks asli yang tersimpan untuk sumber ini.')}</p>
                  {detail.content_truncated&&<p className="mt-2 text-[11px] text-amber-800">{T('The saved content is an excerpt and may be truncated. Use the source URL above for the full article.','Konten tersimpan berupa cuplikan dan mungkin terpotong. Gunakan URL sumber di atas untuk artikel lengkap.')}</p>}
                </div>
                {[
                  ['Media type',detail.media_type||detail.content_type||''],
                  ['Tags / keywords',detail.tags_keywords||detail.keywords||''],
                ].map(([label,value])=><div key={label} className="grid grid-cols-[minmax(120px,.7fr)_minmax(0,1fr)] gap-3 border-b border-slate-100 py-2 text-xs"><span className="text-slate-500">{T(label,label)}</span><span className="break-words">{value||T('Not recorded','Belum tercatat')}</span></div>)}
              </section>
              <section className="space-y-2">
                <h4 className="text-sm font-semibold">{T('Other source & technical metadata','Metadata sumber dan teknis lainnya')}</h4>
                {[
                  'content_type','country','incident_date','location_basis','observed_handle','province','city',
                  'transcript','translation','engagement_likes','engagement_comments','engagement_shares',
                  'engagement_views','review_priority','relevance_explanation','sentiment_explanation',
                  'missing_data','duplicate_reference','officer_notes','provider_fetch_status'
                ].map(key=>{
                  const field=sourceMetadata?.fields?.[key];
                  const value=field?.original??field?.effective??detail[key]??'';
                  return <div key={key} className="grid grid-cols-[minmax(120px,.7fr)_minmax(0,1fr)] gap-3 border-b border-slate-100 py-2 text-xs">
                    <span className="text-slate-500">{T(...(sourceMetadataLabels[key]||[key.replaceAll('_',' ').replace(/\b\w/g,char=>char.toUpperCase()),key.replaceAll('_',' ').replace(/\b\w/g,char=>char.toUpperCase())]))}</span>
                    <span className="break-words whitespace-pre-wrap">{value||T('Not recorded','Belum tercatat')}</span>
                  </div>;
                })}
              </section>
              <p className="rounded-md bg-slate-50 p-3 text-[11px] leading-5 text-slate-500">
                {T('Original provider data is read-only. Officer corrections are recorded separately and never overwrite the source evidence or original AI assessment.',
                  'Data asli penyedia hanya-baca. Koreksi petugas dicatat terpisah dan tidak menimpa bukti sumber atau penilaian AI asli.')}
              </p>
            </div>
          </aside>
        </div>}

        {detail&&<div className="space-y-3">
          {!realQaSelected&&<Gate1OperationalRelevance campaignId={campaignId} detail={detail} onSaved={onWorkbenchSaved}/>}
          {realQaSelected&&detail.qa_audit_only?
            <Gate1OfficerValuesV1880 campaignId={campaignId} detail={detail}
              onNext={nextReviewSource} onSaved={onWorkbenchSaved} onPendingChange={updatePendingCorrections} showLegacyAudit={false}/>:
            <div className="intel-card p-3 space-y-3">
              <h3 className="font-semibold text-sm">{T('Intelligence Values','Nilai Intelijen')}</h3>
              {!(realQaSelected&&detail.qa_audit_only)&& (detail.can_review_information?<div className="border-t pt-3 space-y-3" data-testid="gate1-correction-workbench">
            {detail.qa_audit_only&&<p data-testid="gate1-real-qa-safety" className="rounded-md border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">{T('QA ONLY — your override changes Human Gate 1 review views, not the saved AI assessment, original Social Listening data, or Command Centre.','KHUSUS QA — koreksi hanya mengubah tampilan Human Gate 1, bukan penilaian AI tersimpan, data Social Listening asli, atau Command Centre.')}</p>}
            <h4 className="font-semibold text-sm">{T('Officer information review & corrections','Tinjauan informasi & koreksi petugas')}</h4>
            <p className="text-xs text-slate-500">{T('Officer Verified means this saved INFORMATION snapshot was reviewed; it does not verify allegations or legal violations. Field corrections are not whole-record verification. No automatic AI training or Command Centre publication.','Terverifikasi Petugas berarti cuplikan INFORMASI ini telah ditinjau; bukan verifikasi tuduhan atau pelanggaran hukum. Koreksi satu bidang bukan verifikasi seluruh catatan. Tidak ada pelatihan AI atau publikasi otomatis.')}</p>
            <textarea aria-label="Review reason" className="intel-input w-full" rows={3} value={rationale} onChange={e=>setRationale(e.target.value)} placeholder={T('Reason and supporting explanation (minimum 10 characters)','Alasan dan penjelasan pendukung (minimal 10 karakter)')}/>
            {detail.can_correct_sentiment&&<div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <label className="text-xs font-semibold">{T('Correct sentiment','Koreksi sentimen')}
                <select className="intel-input w-full mt-1" value={correctionValue} onChange={e=>{setCorrectionField('sentiment');setCorrectionValue(e.target.value)}}>
                  {['POSITIVE','NEUTRAL','NEGATIVE'].map(v=><option value={v} key={v}>{v}</option>)}
                </select>
              </label>
              <button type="button" data-testid="gate1-save-sentiment-correction" className="intel-ghost text-xs self-end" onClick={()=>correct('sentiment')} disabled={actionBusy||rationale.trim().length<10}>{T('Save audited sentiment correction','Simpan koreksi sentimen yang diaudit')}</button>
            </div>}
            <label className="text-xs font-semibold">{T('Information review decision','Keputusan tinjauan informasi')}
              <select data-testid="gate1-review-decision" className="intel-input w-full mt-1" value={reviewDecision} onChange={e=>setReviewDecision(e.target.value)}>
                {['NEEDS_REVIEW','OFFICER_VERIFIED','HELD','EXCLUDED'].map(v=><option value={v} key={v}>{v}</option>)}
              </select>
            </label>
            <button type="button" className="intel-ghost text-xs" data-testid="gate1-save-review-decision" disabled={actionBusy||rationale.trim().length<10} onClick={decide}>{T('Record information QA decision','Catat keputusan QA informasi')}</button>
          </div>:<p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">{detail.reason_if_not_actionable||T('Read-only. Officer corrections are not enabled.','Hanya-baca. Koreksi belum diaktifkan.')}</p>)}
                            <Gate1FullWorkbench campaignId={campaignId} detail={detail}
                onNext={nextReviewSource} onSaved={onWorkbenchSaved}/>
            </div>}
          {!realQaSelected&&<details className="intel-card p-3" data-testid="gate1-internal-qa-tools-details">
            <summary className="cursor-pointer text-xs font-semibold">{T('Advanced QA & audit tools','Alat QA & audit lanjutan')}</summary>
            <div className="pt-3 space-y-3">{!realQaSelected&&<div data-testid="gate1-internal-qa-tools" className="border-t pt-3 space-y-2">
            <p className="text-xs font-semibold text-slate-500">{T('Internal QA diagnostics','Diagnostik QA internal')}</p>
          <details className="border-t pt-3 space-y-2" data-testid="gate1-gate2-readiness" open={!realQaSelected}>
            <summary className="cursor-pointer text-xs font-semibold">{T('Advanced: Insight handoff checks','Lanjutan: pemeriksaan alih tahap insight')}</summary>
            <h4 className="font-semibold text-sm">{T('Human Gate 2 handoff readiness','Kesiapan alih tahap Human Gate 2')}</h4>
            <p className="text-xs text-slate-600">{T('Information is not an insight. This preview never creates, approves, or publishes an insight.','Informasi bukan insight. Pratinjau ini tidak membuat, menyetujui, atau menerbitkan insight.')}</p>
            <button className="intel-ghost text-xs" type="button" disabled={handoffBusy} onClick={openGate2Readiness}>{handoffBusy?T('Checking…','Memeriksa…'):T('Check insight-draft readiness','Periksa kesiapan draf insight')}</button>
            {handoff&&<div className="rounded-lg bg-slate-50 border border-slate-200 p-3 space-y-2 text-xs" data-testid="gate1-gate2-packet">
              <p><strong>{T('Status','Status')}:</strong> {handoff.readiness}</p>
              <p><strong>{T('Source ID','ID sumber')}:</strong> #{handoff.result_id} · {T('Assessment','Penilaian')} v{handoff.assessment_version??'-'}</p>
              {handoff.review_blockers?.length>0&&<p><strong>{T('Blockers','Hambatan')}:</strong> {handoff.review_blockers.join(' · ')}</p>}
              <p className="text-slate-600">{T('Preliminary only. Independent Gate 2 approval is always required. No Command Centre publication.','Hanya pendahuluan. Persetujuan Human Gate 2 secara independen selalu diperlukan. Tidak ada publikasi ke Command Centre.')}</p>
            </div>}
          </details>
          <details className="border-t pt-3 space-y-2" data-testid="gate1-offline-feedback" open={!realQaSelected}>
            <summary className="cursor-pointer text-xs font-semibold">{T('Advanced: Offline AI evaluation','Lanjutan: evaluasi AI offline')}</summary>
            <h4 className="font-semibold text-sm">{T('Officer feedback for future AI evaluation','Umpan balik petugas untuk evaluasi AI mendatang')}</h4>
            <p className="text-xs text-slate-600">{T('Officer corrections can be reviewed offline; they do not train or update the AI automatically.','Koreksi petugas dapat ditinjau secara offline; tidak melatih atau memperbarui AI secara otomatis.')}</p>
            <button className="intel-ghost text-xs" type="button" disabled={feedbackBusy} onClick={openFeedback}>{feedbackBusy?T('Loading…','Memuat…'):T('View correction feedback','Lihat umpan balik koreksi')}</button>
            {feedback&&<div className="space-y-3">
              {(feedback.items||[]).map(item=><div key={item.correction_event_id} className="rounded-lg border border-slate-200 p-3 space-y-2 text-xs" data-testid="gate1-feedback-item">
                <p><strong>{item.field}</strong>: {item.previous_effective_value} → {item.officer_value}</p>
                <p>{T('Reviewer','Pemeriksa')}: {item.officer_id} · {T('Correction','Koreksi')} #{item.correction_event_id}</p>
                <p>{T('Information QA','QA informasi')}: {item.information_review_status}</p>
                <p>{T('Offline disposition','Keputusan offline')}: <strong>{item.triage_decision}</strong> {item.correction_current?'':'· '+T('Superseded','Diganti')}</p>
                {feedback.can_triage&&<div className="space-y-2" data-testid="gate1-feedback-triage">
                  <label className="block">{T('Evaluation disposition','Keputusan evaluasi')}
                    <select className="intel-input w-full mt-1" value={triageChoice} onChange={e=>setTriageChoice(e.target.value)}>
                      <option value="NEEDS_RECHECK">{T('Needs recheck','Perlu pemeriksaan ulang')}</option>
                      <option value="ACCEPT_OFFLINE_EVALUATION">{T('Accept for offline evaluation only','Terima hanya untuk evaluasi offline')}</option>
                      <option value="REJECT_OFFLINE_EVALUATION">{T('Reject from offline evaluation','Tolak evaluasi offline')}</option>
                    </select>
                  </label>
                  <textarea aria-label="Offline feedback triage reason" className="intel-input w-full" rows={2} value={triageReason} onChange={e=>setTriageReason(e.target.value)} placeholder={T('Reason, minimum 10 characters','Alasan, minimal 10 karakter')}/>
                  <button type="button" className="intel-ghost text-xs" disabled={actionBusy||triageReason.trim().length<10} onClick={()=>triageFeedback(item)}>{T('Record audited offline decision','Catat keputusan offline yang diaudit')}</button>
                </div>}
              </div>)}
              {feedback.items?.length===0&&<p className="text-xs text-slate-500">{T('No officer corrections have been recorded for this evidence.','Belum ada koreksi petugas untuk bukti ini.')}</p>}
              <p className="text-xs text-slate-500">{T('Gate 3 must separately govern any later model-learning process. Training remains disabled.','Gate 3 harus mengatur proses pembelajaran model terpisah. Pelatihan tetap nonaktif.')}</p>
            </div>}
          </details>
          <details className="border-t pt-3 space-y-2" data-testid="gate1-audit-history" open={!realQaSelected}>
            <summary className="cursor-pointer text-xs font-semibold">{T('Advanced: Full correction history','Lanjutan: riwayat koreksi lengkap')}</summary>
            <button type="button" className="intel-ghost text-xs" onClick={openHistory} disabled={historyBusy}>{historyBusy?T('Loading history…','Memuat riwayat…'):T('View review & correction history','Lihat riwayat tinjauan & koreksi')}</button>
            {history&&<div className="rounded-lg border p-3 text-xs space-y-3">
              <p className="text-slate-600">{T('Original records are retained. Restoring creates a new revision; enter a reason above first.','Catatan asli disimpan. Pemulihan membuat revisi baru; masukkan alasan di atas dahulu.')}</p>
              <h5 className="font-semibold">{T('Relevance versions','Versi relevansi')}</h5>
              {(history.relevance_history||[]).map(x=><div className="flex items-center justify-between gap-2" key={'relevance'+x.revision}>
                <span>v{x.revision} · {x.value} · {x.model_version}</span>
                {detail.can_correct_relevance&&x.revision!==detail.relevance_revision&&<button className="intel-ghost text-xs" type="button" disabled={actionBusy||rationale.trim().length<10} onClick={()=>restore('relevance',x.revision)}>{T('Restore','Pulihkan')}</button>}
              </div>)}
              <h5 className="font-semibold">{T('Sentiment corrections','Koreksi sentimen')}</h5>
              {detail.can_correct_sentiment&&detail.sentiment_revision>0&&
                <button className="intel-ghost text-xs" type="button" disabled={actionBusy||rationale.trim().length<10} onClick={()=>restore('sentiment',0)}>{T('Restore saved AI sentiment as new revision','Pulihkan sentimen AI tersimpan sebagai revisi baru')}</button>}
              {(history.sentiment_history||[]).map(x=><div className="flex items-center justify-between gap-2" key={'sentiment'+x.revision}>
                <span>#{x.revision} · {x.value} · {T('Officer','Petugas')} {x.reviewer_id}</span>
                {detail.can_correct_sentiment&&x.revision!==detail.sentiment_revision&&<button className="intel-ghost text-xs" type="button" disabled={actionBusy||rationale.trim().length<10} onClick={()=>restore('sentiment',x.revision)}>{T('Restore','Pulihkan')}</button>}
              </div>)}
              <h5 className="font-semibold">{T('Audit trail','Jejak audit')}</h5>
              {(history.audit_history||[]).map(x=><p key={x.revision} className="break-words text-slate-600">#{x.revision} · {x.action} · {x.reviewer_id} · {x.created_at} · {x.reason||''}</p>)}
            </div>}
          </details>
          </div>}</div>
          </details>}
          {success&&<p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{success}</p>}
        </div>}
      </div>
    </div>
  </div>;
}