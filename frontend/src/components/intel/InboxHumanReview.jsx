import {useEffect,useRef,useState} from 'react';
import {base44} from '@/api/base44Client';
import Gate1FullWorkbench from './Gate1FullWorkbench';
import Gate1OfficerValuesV1880 from './Gate1OfficerValuesV1880';
import Gate1OperationalRelevance from './Gate1OperationalRelevance';
import {useLanguage} from '@/lib/LanguageContext';
import {Layers3,AlertTriangle,UserRound,Search,ArrowUpDown,SlidersHorizontal,CalendarDays,CheckCircle2,FileText,ExternalLink} from 'lucide-react';
import {captureReviewScope,readScopedReview,completeScopedReview} from './reviewRequestScope.mjs';
import AssessmentReviewProjection from './AssessmentReviewProjection';

const copy=(data)=>String(data||'');
const formatCaseAuditValue=(raw,field,language='en')=>{
  const missing=language==='id'?'Tidak tercatat':'Not recorded';
  if(raw===null||raw===undefined||String(raw).trim()===''||String(raw).trim()==='—')return missing;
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
    const parts=Object.entries(value).filter(([,v])=>v!==null&&v!==undefined&&String(v).trim()!=='').map(([key,v])=>key.replaceAll('_',' ').replace(/\\b\\w/g,ch=>ch.toUpperCase())+': '+String(v));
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
  const [focus,setFocus]=useState('attention');
  const [queueSearch,setQueueSearch]=useState('');
  const [queueSort,setQueueSort]=useState('newest');
  const currentCampaign=useRef(initialCampaign);
  const currentSelectedId=useRef(initialSource);
  const currentCategory=useRef('all');
  const currentReviewStatus=useRef('all');
  const currentFocus=useRef('attention');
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
  const [nextCursor,setNextCursor]=useState(null);
  const [hasMore,setHasMore]=useState(false);
  const [loadingMore,setLoadingMore]=useState(false);
  const [detail,setDetail]=useState(null);
  const [officerDecision,setOfficerDecision]=useState(null);
  const [officerDecisionLoading,setOfficerDecisionLoading]=useState(false);
  const [caseAuditHistory,setCaseAuditHistory]=useState({corrections:[],decisions:[]});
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



  const [sourceModalOpen,setSourceModalOpen]=useState(false);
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
  const [pilotBusy,setPilotBusy]=useState(false);
  const [pilotError,setPilotError]=useState('');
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
    if(!campaignId){setSample(null);setNextCursor(null);setHasMore(false);return}
    let active=true;
    setSample(null);setNextCursor(null);setHasMore(false);
    setSampleLoading(true);setError('');
    base44.inboxHumanReview.queue(campaignId,{category,reviewStatus,focus}).then(r=>{
      if(!active)return;
      setSample(r);setNextCursor(r.next_cursor||null);setHasMore(Boolean(r.has_more));
    }).catch(e=>{if(active){setSample(null);setError(e.message||'Review queue unavailable')}})
      .finally(()=>{if(active)setSampleLoading(false)});
    return ()=>{active=false};
  },[campaignId,category,reviewStatus,focus,version]);
  async function loadMore(){
    if(!campaignId||!hasMore||!nextCursor||loadingMore||sampleLoading)return;
    setLoadingMore(true);setError('');
    try{
      const cursor=nextCursor, activeCampaign=campaignId, activeCategory=category, activeStatus=reviewStatus, activeFocus=focus;
      const r=await base44.inboxHumanReview.queue(activeCampaign,{category:activeCategory,reviewStatus:activeStatus,focus:activeFocus,cursor});
      // Navigation during an in-flight request must not append another campaign's records.
      if(activeCampaign!==currentCampaign.current||activeCategory!==currentCategory.current||activeStatus!==currentReviewStatus.current||activeFocus!==currentFocus.current)return;
      setSample(previous=>({...r,items:[...(previous?.items||[]),...(r.items||[])]}));
      setNextCursor(r.next_cursor||null);setHasMore(Boolean(r.has_more));
    }catch(e){setError(e.message||'Unable to load more sources')}
    finally{setLoadingMore(false)}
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
    if(!campaignId||!selectedId||!detail){setOfficerDecision(null);return undefined;}
    let active=true;
    setOfficerDecisionLoading(true);
    base44.inboxHumanReview.officerDecision(campaignId,selectedId)
      .then(result=>{
        if(!active)return;
        setOfficerDecision(result);
        const saved=result?.decision||{};
        setOfficerRelevance(saved.election_relevance||'');
        setOfficerViolation(saved.violation_assessment||'');
        setRelevanceRationale(saved.relevance_rationale||'');
        setViolationRationale(saved.violation_rationale||'');
        setCorrectionBasis(saved.correction_basis||'');
        setAdditionalInformation(saved.additional_information||'');
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load officer decision','Tidak dapat memuat keputusan petugas'));})
      .finally(()=>{if(active)setOfficerDecisionLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.assessment_id,version]);
  useEffect(()=>{
    if(!campaignId||!selectedId||!detail?.result_id){setCaseAuditHistory({corrections:[],decisions:[]});return undefined;}
    let active=true;
    setCaseAuditHistoryLoading(true);setCaseAuditHistoryError('');
    Promise.all([
      base44.inboxHumanReview.history(campaignId,detail.result_id),
      base44.inboxHumanReview.officerDecision(campaignId,detail.result_id)
    ]).then(([corrections,decisions])=>{
      if(!active)return;
      setCaseAuditHistory({
        corrections:Array.isArray(corrections?.audit_history)?corrections.audit_history:[],
        decisions:Array.isArray(decisions?.history)?decisions.history:[]
      });
    }).catch(error=>{
      if(active)setCaseAuditHistoryError(error.message||T('Unable to load case history.','Tidak dapat memuat riwayat kasus.'));
    }).finally(()=>{if(active)setCaseAuditHistoryLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.result_id,version]);
  useEffect(()=>{
    if(!campaignId||!selectedId||!detail||!detail.qa_audit_only){setJurisdictionRecord(null);return undefined;}
    let active=true;
    setJurisdictionLoading(true);setInvolvedPartiesLoading(true);
    base44.inboxHumanReview.fullReview(campaignId,selectedId)
      .then(result=>{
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
        setJurisdictionDraft(normalized);
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load incident jurisdiction','Tidak dapat memuat wilayah kejadian'));})
      .finally(()=>{if(active)setJurisdictionLoading(false);});
    base44.inboxHumanReview.fullReview(campaignId,selectedId)
      .then(result=>{
        if(!active)return;
        const fields=result?.fields||{};
        const parseRows=key=>{try{const x=JSON.parse(fields[key]?.effective||'[]');return Array.isArray(x)?x.map(item=>typeof item==='string'?{name:item,role:'Mentioned',notes:''}:{name:String(item.name||item.label||''),role:String(item.role||item.type||'Mentioned'),notes:String(item.notes||'')}):[];}catch{return [];}};
        const parties={candidate_names:parseRows('candidate_names'),political_parties:parseRows('political_parties'),organizations:parseRows('organizations')};
        const hasParty=Object.values(parties).some(rows=>rows.some(row=>row.name.trim()&&row.role.trim()));
        setInvolvedPartiesRecord({revision:result.revision||0,assessmentId:detail.assessment_id,digest:detail.source_integrity_digest,hasSaved:hasParty,value:parties});
        setInvolvedPartiesDraft(parties);
      })
      .catch(e=>{if(active)setError(e.message||T('Unable to load involved parties','Tidak dapat memuat pihak terkait'));})
      .finally(()=>{if(active)setInvolvedPartiesLoading(false);});
    return ()=>{active=false;};
  },[campaignId,selectedId,detail?.assessment_id,detail?.source_integrity_digest,detail?.qa_audit_only]);
  function parseJurisdiction(raw){
    try{return raw?JSON.parse(raw):{};}catch{return {};}
  }
  const jurisdictionComplete=Boolean(jurisdictionRecord?.value?.country?.trim()&&jurisdictionRecord?.value?.province?.trim());
  const involvedPartiesComplete=Boolean(involvedPartiesRecord?.hasSaved&&Object.values(involvedPartiesRecord?.value||{}).some(rows=>Array.isArray(rows)&&rows.some(row=>String(row.name||'').trim()&&String(row.role||'').trim())));
  const correctionBasisOptions=[
    ['SOURCE_MISMATCH',T('Source differs from saved value','Sumber berbeda dari nilai tersimpan')],
    ['WRONG_ATTRIBUTION',T('Incorrect identity or jurisdiction','Identitas atau yurisdiksi tidak tepat')],
    ['MISSING_CONTEXT',T('Missing or incomplete information','Informasi hilang atau tidak lengkap')],
    ['CONTEXT_ERROR',T('Incorrect contextual interpretation','Interpretasi konteks tidak tepat')],
    ['OUTSIDE_SCOPE',T('Outside electoral supervision scope','Di luar lingkup pengawasan pemilu')],
    ['FICTION_SATIRE',T('Fictional or satirical context','Konteks fiksi atau satir')],
    ['INSUFFICIENT_EVIDENCE',T('Insufficient supporting evidence','Bukti pendukung tidak memadai')],
    ['OTHER',T('Other','Lainnya')],
  ];
  async function saveIncidentJurisdiction(){
    if(!detail||!jurisdictionRecord||jurisdictionSaving)return;
    const value={...jurisdictionDraft};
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
      setJurisdictionPanelOpen(false);
      setSuccess(T('Incident jurisdiction saved.','Wilayah kejadian berhasil disimpan.'));
      if(officerDecision?.decision){
        setOfficerDecision(previous=>({...previous,decision:{...previous.decision,incident_jurisdiction:value,review_status:value.country.trim()&&value.province.trim()?'COMPLETED':'PENDING'}}));
      }
    }catch(e){setError(e.message||T('Unable to save incident jurisdiction','Tidak dapat menyimpan wilayah kejadian'));}
    finally{setJurisdictionSaving(false);}
  }
  async function saveInvolvedParties(){
    if(!detail||!involvedPartiesRecord||involvedPartiesSaving)return;
    const fields=[];
    for(const key of ['candidate_names','political_parties','organizations']){
      const rows=(involvedPartiesDraft[key]||[]).map(x=>({name:String(x.name||'').trim(),role:String(x.role||'').trim(),notes:String(x.notes||'').trim()})).filter(x=>x.name);
      if(rows.some(x=>!x.role)){setError(T('Each involved party needs a role or type.','Setiap pihak terkait memerlukan peran atau jenis.'));return;}
      fields.push({field:key,value:JSON.stringify(rows),mode:'CORRECTED',verification:'UNVERIFIED',field_reason:'Officer recorded involved parties for review completion.',correction_basis:'MISSING_CONTEXT'});
    }
    // Empty arrays are valid corrections: they explicitly clear AI-suggested parties.
    setInvolvedPartiesSaving(true);setError('');setSuccess('');
    try{
      const result=await base44.inboxHumanReview.saveFullReview(campaignId,detail.result_id,{
        fields,expected_revision:involvedPartiesRecord.revision,expected_assessment_id:involvedPartiesRecord.assessmentId,
        expected_source_digest:involvedPartiesRecord.digest,reason:'Officer recorded involved parties for review completion.'
      });
      const savedParties=Object.fromEntries(fields.map(field=>[field.field,JSON.parse(field.value)]));
      const hasSavedParty=Object.values(savedParties).some(rows=>rows.some(row=>row.name.trim()&&row.role.trim()));
      setInvolvedPartiesRecord({...involvedPartiesRecord,revision:result.revision||involvedPartiesRecord.revision+1,hasSaved:hasSavedParty,value:savedParties});
      setInvolvedPartiesDraft(savedParties);
      setInvolvedPartiesPanelOpen(false);
      setSuccess(hasSavedParty?T('Involved parties saved.','Pihak terkait berhasil disimpan.'):T('Involved parties cleared. Review remains Pending until at least one party is recorded.','Pihak terkait dihapus. Tinjauan tetap Tertunda sampai minimal satu pihak dicatat.'));
    }catch(e){setError(e.message||T('Unable to save involved parties','Tidak dapat menyimpan pihak terkait'));}
    finally{setInvolvedPartiesSaving(false);}
  }
  async function saveUnifiedOfficerDecision(){
    if(!detail||!officerRelevance||officerDecisionSaving)return;
    if(officerRelevance==='RELEVANT'&&!officerViolation)return;
    if(officerViolation==='POTENTIAL_VIOLATION'&&!correctionBasis)return;
    setOfficerDecisionSaving(true);setError('');setSuccess('');
    try{
      const result=await base44.inboxHumanReview.saveOfficerDecision(campaignId,detail.result_id,{
        election_relevance:officerRelevance,
        violation_assessment:officerRelevance==='RELEVANT'?officerViolation:null,
        relevance_rationale:'',
        violation_rationale:'',
        correction_basis:officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'?correctionBasis:'',
        additional_information:additionalInformation.trim(),
        expected_decision_revision:officerDecision?.decision_revision||0,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest
      });
      setOfficerDecision(previous=>({...previous,...result,decision:result.decision,decision_revision:result.decision_revision}));
      setCorrectionBasis(result.decision?.correction_basis||correctionBasis);
      setAdditionalInformation(result.decision?.additional_information||additionalInformation);
      setSuccess(T('Officer decision saved. This QA build does not publish or route the case.','Keputusan petugas tersimpan. Build QA ini tidak menerbitkan atau meneruskan case.'));
    }catch(e){setError(e.message||T('Unable to save officer decision','Tidak dapat menyimpan keputusan petugas'));}
    finally{setOfficerDecisionSaving(false);}
  }
  function changeFocus(next){
    if(next===focus)return;
    currentFocus.current=next;
    currentCategory.current='all';currentReviewStatus.current='all';
    setFocus(next);setCategory('all');setReviewStatus('all');
  }
  function selectSource(id){
    if(String(id)===currentSelectedId.current)return;
    if(pendingCorrectionsRef.current&&!window.confirm(T('Discard unsaved Human Review field changes and open another record?','Buang perubahan bidang Human Review yang belum disimpan dan buka catatan lain?')))return;
    updatePendingCorrections(false);
    reviewGeneration.current+=1;
    currentSelectedId.current=String(id);
    setDetail(null);setSourceModalOpen(false);setSourceMetadata(null);setError('');setTriageReason('');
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
    setCampaignId(String(id));setSelectedId('');setDetail(null);setSourceModalOpen(false);setSourceMetadata(null);setSuccess('');setRationale('');setHistory(null);
    setPilotStatus(null);setPilotError('');setFeedbackQueue(null);setHandoff(null);setFeedback(null);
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
  async function checkPilotReadiness(){
    if(!campaignId||pilotBusy)return;
    const requestCampaign=campaignId;
    setPilotBusy(true);setPilotStatus(null);setPilotError('');
    try {
      const result=await base44.inboxHumanReview.pilotReadiness(requestCampaign);
      if(requestCampaign===currentCampaign.current)setPilotStatus(result);
    } catch(e) {
      if(requestCampaign===currentCampaign.current)
        setPilotError(T('Administrator access is required to check pilot readiness.','Akses administrator diperlukan untuk memeriksa kesiapan pilot.'));
    } finally {setPilotBusy(false)}
  }
  const selectedCampaign=campaigns.find(c=>String(c.id)===String(campaignId));
  const qaCampaignSelected=['BAWASLU Gate 1 QA Pilot','Politik Uang'].includes(selectedCampaign?.name);
  const realQaSelected=String(campaignId)==='9'&&selectedCampaign?.name==='Politik Uang';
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
  const attentionCount=focus==='attention'?loaded.length:loaded.filter(item=>item.requires_human_attention).length;
  const queueItems=loaded.filter(item=>{
    const q=queueSearch.trim().toLowerCase();
    if(!q)return true;
    return [item.result_id,item.platform,item.author_name,item.text_preview,item.action,item.relevance,
      ...(item.attention_reasons||[]).map(reason=>reason.label)].join(' ').toLowerCase().includes(q);
  }).sort((a,b)=>{
    const ad=Date.parse(a.published_at||'')||Number(a.result_id)||0;
    const bd=Date.parse(b.published_at||'')||Number(b.result_id)||0;
    return queueSort==='newest'?bd-ad:ad-bd;
  });
  async function openSourceDetails(){
    if(!detail)return;
    setSourceModalOpen(true);
    if(sourceMetadata||sourceMetadataLoading||String(campaignId)!=='9'||!detail.qa_audit_only)return;
    setSourceMetadataLoading(true);
    try{setSourceMetadata(await base44.inboxHumanReview.fullReview(campaignId,detail.result_id))}
    catch(e){setError(e.message||T('Unable to load source metadata','Tidak dapat memuat metadata sumber'))}
    finally{setSourceMetadataLoading(false)}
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
  const savedOfficerChoice=officerDecision?.decision||null;
  const savedRelevance=savedOfficerChoice?.election_relevance||'';
  const savedViolation=savedOfficerChoice?.violation_assessment||'';
  const officerDecisionStatus=(()=>{
    if(!savedRelevance)return null;
    if(savedRelevance==='NOT_RELEVANT')return {label:T('Reviewed — Not Relevant','Ditinjau — Tidak Relevan'),detail:T('Excluded from active Electoral Operations; source evidence remains stored.','Dikeluarkan dari Operasi Pemilu aktif; bukti sumber tetap tersimpan.'),tone:'border-slate-200 bg-slate-100 text-slate-700'};
    if(savedRelevance==='UNCERTAIN')return {label:T('Pending — Relevance Uncertain','Tertunda — Relevansi Belum Pasti'),detail:T('This case remains pending until election relevance can be determined.','Kasus ini tetap tertunda sampai relevansi pemilunya dapat ditentukan.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(savedRelevance==='INSUFFICIENT_INFORMATION')return {label:T('Pending — More Information Needed','Tertunda — Memerlukan Informasi Tambahan'),detail:T('More source information is needed before deciding election relevance.','Informasi sumber tambahan diperlukan sebelum menentukan relevansi pemilu.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='INSUFFICIENT_INFORMATION')return {label:T('Pending — Violation Assessment','Tertunda — Penilaian Pelanggaran'),detail:T('Election relevance is confirmed, but more information is needed to assess potential violation.','Relevansi pemilu sudah dikonfirmasi, tetapi informasi tambahan diperlukan untuk menilai potensi pelanggaran.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='POTENTIAL_VIOLATION'&&(!jurisdictionComplete||!involvedPartiesComplete))return {label:T('Pending — Review Details Incomplete','Tertunda — Detail Pemeriksaan Belum Lengkap'),detail:T('Country, Province and at least one involved party are required to complete this review.','Negara, Provinsi, dan minimal satu pihak terkait wajib diisi untuk menyelesaikan tinjauan ini.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='POTENTIAL_VIOLATION')return {label:T('Completed — Ready for Command Centre','Selesai — Siap ke Command Centre'),detail:T('The officer decision is complete and the required jurisdiction and involved parties are recorded. This is an operational classification, not a confirmed legal finding.','Keputusan petugas selesai dan wilayah kejadian serta pihak terkait sudah dicatat. Ini adalah klasifikasi operasional, bukan penetapan pelanggaran hukum.'),tone:'border-emerald-200 bg-emerald-50 text-emerald-900'};
    if(savedRelevance==='RELEVANT'&&savedViolation==='NON_VIOLATION')return {label:T('Completed — Ready for Command Centre','Selesai — Siap ke Command Centre'),detail:T('The officer decision is complete. The case is classified as relevant and non-violation and is ready for the appropriate Command Centre view.','Keputusan petugas selesai. Kasus diklasifikasikan relevan dan bukan pelanggaran, serta siap untuk tampilan Command Centre yang sesuai.'),tone:'border-emerald-200 bg-emerald-50 text-emerald-900'};
    return {label:T('Pending Review','Menunggu Tinjauan'),detail:T('The officer decision needs further review.','Keputusan petugas memerlukan peninjauan lebih lanjut.'),tone:'border-amber-200 bg-amber-50 text-amber-900'};
  })();
  return <div className="space-y-4" data-testid="inbox-human-gate1">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h2 className="text-xl font-bold text-slate-900">{T('Human Review · Gate 1','Tinjauan Petugas · Gate 1')}</h2>
        <p className="text-sm text-slate-600">{T('Review saved election information, including posts excluded from the standard Inbox. Not a legal violation finding.','Periksa informasi pemilu tersimpan, termasuk unggahan yang dikecualikan dari Inbox biasa. Bukan temuan pelanggaran hukum.')}</p>
      </div>
      <a className="intel-ghost text-sm" href="/inbox">{T('Back to standard Inbox','Kembali ke Inbox biasa')}</a>
    </div>

    <section className="intel-card p-3 space-y-3" data-testid="gate1-campaign-toolbar">
      <div className="grid items-end gap-3 xl:grid-cols-[minmax(210px,.8fr)_minmax(260px,1fr)_minmax(310px,1.2fr)]">
        <label className="block text-xs font-semibold">{T('Campaign','Kampanye')}
          <select aria-label="Human Review campaign" className="intel-input mt-1 w-full" value={campaignId} disabled={loading}
            onChange={e=>chooseCampaign(e.target.value)}>
            <option value="">{T('Select campaign','Pilih kampanye')}</option>
            {campaigns.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        {qaCampaignSelected?<details className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm" data-testid="gate1-qa-pilot-preflight" open={!realQaSelected}>
          <summary className="cursor-pointer text-xs font-semibold">{realQaSelected?T('Pilot safeguards & readiness (optional)','Pengamanan & kesiapan pilot (opsional)'):T('QA pilot safeguards','Pengamanan pilot QA')}</summary>
          <div className="space-y-2 pt-2">
            <h3 className="font-semibold text-xs">{realQaSelected?T('Politik Uang · officer override QA','Politik Uang · QA koreksi petugas'):T('Synthetic QA write-pilot preflight','Pemeriksaan kesiapan pilot QA sintetis')}</h3>
            <p className="text-xs text-slate-600">{realQaSelected?T('Existing campaign evidence is for controlled QA only. Officer overrides are stored as separate audit events; original evidence and saved AI assessments are unchanged. No publication or AI training.','Bukti kampanye yang ada hanya untuk QA. Koreksi petugas dicatat terpisah; bukti asli dan penilaian AI tidak berubah. Tanpa publikasi atau pelatihan AI.'):T('This read-only check cannot enable correction writes or create test evidence. The QA campaign must remain a draft and all pilot posts must be synthetic.','Pemeriksaan hanya-baca ini tidak dapat mengaktifkan koreksi atau membuat bukti uji. Kampanye QA harus tetap draf dan semua unggahan harus sintetis.')}</p>
            <button type="button" data-testid="gate1-check-pilot-readiness" className="intel-ghost text-xs" onClick={checkPilotReadiness} disabled={pilotBusy}>
              {pilotBusy?T('Checking pilot readiness…','Memeriksa kesiapan pilot…'):T('Check staging pilot readiness','Periksa kesiapan pilot staging')}
            </button>
            {pilotError&&<p role="alert" className="text-red-700 text-xs">{pilotError}</p>}
            {pilotStatus&&<div className="space-y-1 text-xs" data-testid="gate1-pilot-readiness-report">
              <p>{T('Campaign status','Status kampanye')}: <strong>{pilotStatus.pilot_campaign_draft_and_named?'QA DRAFT':'NOT ELIGIBLE'}</strong></p>
              <p>{realQaSelected?T('Real evidence for QA','Bukti nyata untuk QA'):T('Synthetic linked sources','Sumber sintetis tertaut')}: <strong>{realQaSelected?pilotStatus.qa_real_evidence_count:pilotStatus.synthetic_source_count}</strong></p>
              {pilotStatus.linked_source_count===0&&<p className="rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-900" data-testid="gate1-empty-campaign-diagnosis">{T('This QA campaign has no linked evidence. Changing filters cannot reveal posts. Test fixtures must be provisioned in an isolated QA database; do not import fictional posts into the shared operational database.','Kampanye QA ini belum memiliki bukti tertaut. Mengganti filter tidak akan menampilkan unggahan. Data uji harus disiapkan di basis data QA terisolasi; jangan masukkan unggahan fiktif ke basis data operasional bersama.')}</p>}
              {!realQaSelected&&<p>{T('Non-synthetic links','Tautan non-sintetis')}: <strong>{pilotStatus.non_synthetic_link_count}</strong></p>}
              <p>{T('Correction writes','Koreksi')}: <strong>{pilotStatus.correction_writes_enabled?'ENABLED':'DISABLED'}</strong></p>
              <p>{T('Pilot eligibility','Kelayakan pilot')}: <strong>{pilotStatus.ready_for_write_pilot?'ELIGIBLE FOR QA':'NOT READY · SAFE BLOCK'}</strong></p>
            </div>}
          </div>
        </details>:<div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
          {T('Authorized campaign review','Tinjauan kampanye berizin')}
        </div>}
        <div className="grid grid-cols-2 gap-2" role="group" aria-label={T('Information queue view','Tampilan antrean informasi')}>
          <button type="button" data-testid="gate1-focus-attention" aria-pressed={focus==='attention'}
            onClick={()=>changeFocus('attention')}
            className={'rounded-lg border px-3 py-2.5 text-sm font-semibold '+(focus==='attention'?'border-[#b45d63] bg-[#fff4f2] text-[#801b24]':'border-slate-200 bg-white text-slate-600')}>
            {T('Needs Attention','Perlu Perhatian')}
          </button>
          <button type="button" data-testid="gate1-focus-all" aria-pressed={focus==='all'}
            onClick={()=>changeFocus('all')}
            className={'rounded-lg border px-3 py-2.5 text-sm font-semibold '+(focus==='all'?'border-[#b45d63] bg-[#fff4f2] text-[#801b24]':'border-slate-200 bg-white text-slate-600')}>
            {T('All Information','Semua Informasi')}
          </button>
        </div>
      </div>
      {loading&&<p role="status" className="text-xs text-slate-500">{T('Loading authorized campaigns…','Memuat kampanye yang diizinkan…')}</p>}
      {sampleLoading&&<p role="status" className="text-xs text-slate-500">{T('Loading review queue…','Memuat antrean tinjauan…')}</p>}
      {error&&<p role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">{error}</p>}
      {!error&&!loading&&campaigns.length===0&&<p className="text-sm text-slate-500">{T('No authorized campaigns.','Tidak ada kampanye yang diizinkan.')}</p>}
    </section>

    <section className="intel-card flex flex-wrap items-center gap-3 px-4 py-3" data-testid="gate1-review-summary">
      <div className="flex items-center gap-2 border-r border-slate-200 pr-4 text-sm font-semibold text-slate-900">
        <Layers3 className="h-5 w-5 text-[#801b24]"/>
        {T('Review Summary','Ringkasan Tinjauan')}
      </div>
      <div className="flex items-center gap-2 rounded-lg bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">
        <AlertTriangle className="h-4 w-4"/>
        <span>{T('Needs Attention','Perlu Perhatian')} | {attentionCount}</span>
      </div>
      <div className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-800">
        <Layers3 className="h-4 w-4 text-slate-600"/>
        <span>{loaded.length} {T('records','catatan')}</span>
      </div>
      <div className="flex items-center gap-2 rounded-lg bg-orange-50 px-3 py-2 text-xs font-semibold text-orange-900">
        <UserRound className="h-4 w-4"/>
        <span>{T('Human verification required','Memerlukan verifikasi petugas')}</span>
      </div>
      <p className="ml-auto text-[10px] text-slate-500">{T('Counts reflect the currently loaded page only.','Jumlah hanya mencerminkan halaman yang sedang dimuat.')}</p>
    </section>

    <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(310px,.78fr)_minmax(0,1.55fr)]">
      <section className="intel-card flex min-h-[560px] min-w-0 flex-col gap-3 p-3" aria-label="Human Review source queue">
        <div className="flex items-center justify-between gap-2">
          <h3 className="font-bold text-base">{T('Review Queue','Antrean Tinjauan')} ({loaded.length})</h3>
          <span className="text-[10px] text-slate-500">{T('Loaded page','Halaman dimuat')}</span>
        </div>
        <div className="flex items-center gap-2">
          <label className="relative min-w-0 flex-1">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"/>
            <input aria-label="Search loaded review records" data-testid="gate1-queue-search"
              className="intel-input w-full pl-9" value={queueSearch} onChange={e=>setQueueSearch(e.target.value)}
              placeholder={T('Search case ID, keyword, or content…','Cari ID kasus, kata kunci, atau konten…')}/>
          </label>
          <button type="button" aria-label="Toggle queue sort order" className="intel-ghost shrink-0 px-3"
            onClick={()=>setQueueSort(value=>value==='newest'?'oldest':'newest')}>
            <ArrowUpDown className="h-4 w-4"/>
          </button>
        </div>
        <p className="text-[10px] text-slate-500">{T('Search applies to currently loaded records.','Pencarian berlaku pada catatan yang sudah dimuat.')}</p>
              <details className="rounded-lg border border-slate-200 p-3 text-sm" data-testid="gate1-advanced-filters">
        <summary className="cursor-pointer font-medium flex items-center gap-2"><SlidersHorizontal className="h-4 w-4"/>{T('More filters & QA statistics','Filter & statistik QA lainnya')}</summary>
      <div className="mt-3 space-y-3">
      <label className="block text-sm font-semibold">{T('Review category','Kategori tinjauan')}
        <select data-testid="gate1-category-filter" className="intel-input mt-1 w-full" value={category} onChange={e=>{currentCategory.current=e.target.value;setCategory(e.target.value)}}>
          <option value="all">{T('All ordinary evidence','Semua bukti biasa')}</option>
          <option value="unassessed">{T('Unassessed','Belum dinilai')}</option>
          <option value="uncertain">{T('Uncertain','Tidak pasti')}</option>
          <option value="excluded">{T('AI-excluded · false-negative checks','Dikecualikan AI · cek kelalaian')}</option>
          <option value="relevant">{T('Relevant · sampled checks','Relevan · pemeriksaan')}</option>
          <option value="other">{T('Unknown assessment labels','Label penilaian lain')}</option>
        </select>
      </label>
      {sample&&<div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-sm">
        <p>{T('Loaded sources','Sumber dimuat')}: <strong>{sample.items?.length||0}</strong></p>
        <p>{T('Unassessed (loaded)','Belum dinilai (dimuat)')}: <strong>{counts.unassessed||0}</strong></p>
        <p>{T('Excluded / uncertain (loaded)','Dikecualikan / ragu (dimuat)')}: <strong>{counts.excluded_or_uncertain||0}</strong></p>
        <p>{T('Relevant (loaded)','Relevan (dimuat)')}: <strong>{counts.relevant||0}</strong></p>
      </div>}
      <label className="block text-sm font-semibold">{T('Information QA status','Status QA informasi')}
        <select data-testid="gate1-review-status-filter" className="intel-input mt-1 w-full" value={reviewStatus} onChange={e=>{currentReviewStatus.current=e.target.value;setReviewStatus(e.target.value)}}>
          <option value="all">{T('All QA statuses','Semua status QA')}</option>
          <option value="needs_review">{T('Needs review','Perlu ditinjau')}</option>
          <option value="officer_verified">{T('Information reviewed','Informasi diperiksa petugas')}</option>
          <option value="held">{T('Held for verification','Ditahan untuk verifikasi')}</option>
          <option value="excluded">{T('Excluded by officer','Dikecualikan oleh petugas')}</option>
          <option value="revalidation_required">{T('Needs revalidation','Perlu validasi ulang')}</option>
        </select>
      </label>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs rounded-lg border border-slate-200 p-3" data-testid="gate1-qa-coverage">
        <p>{T('Needs review','Perlu ditinjau')}: <strong>{statusCounts.NEEDS_REVIEW||0}</strong></p>
        <p>{T('Reviewed information','Informasi diperiksa')}: <strong>{statusCounts.OFFICER_VERIFIED||0}</strong></p>
        <p>{T('Held / excluded','Ditahan / dikecualikan')}: <strong>{(statusCounts.HELD||0)+(statusCounts.EXCLUDED||0)}</strong></p>
        <p>{T('Revalidation required','Perlu validasi ulang')}: <strong>{statusCounts.REVALIDATION_REQUIRED||0}</strong></p>
      </div>
      <p className="text-xs text-slate-500">{T('Counts reflect the currently loaded authorized evidence only—not the full campaign, AI accuracy, or a violation rate. Watchlist-only links are excluded.','Jumlah hanya berdasarkan bukti yang sudah dimuat dan diizinkan—bukan seluruh kampanye, akurasi AI, atau tingkat pelanggaran. Tautan khusus watchlist dikecualikan.')}</p>
      <div className="border-t border-slate-200 pt-3 space-y-2" data-testid="gate1-feedback-queue">
        <button type="button" className="intel-ghost text-xs" disabled={feedbackQueueBusy} onClick={()=>openFeedbackQueue(false)}>
          {feedbackQueueBusy?T('Loading feedback…','Memuat umpan balik…'):T('View officer correction feedback queue','Lihat antrean umpan balik koreksi petugas')}
        </button>
        {feedbackQueue&&<div className="space-y-2">
          <p className="text-xs text-slate-600">{T('Correction feedback candidates (loaded only). These are NOT training examples or verified legal findings.','Kandidat umpan balik koreksi (yang dimuat saja). Ini BUKAN contoh pelatihan atau temuan hukum terverifikasi.')}</p>
          {(feedbackQueue.items||[]).map(item=><button type="button" key={item.correction_event_id}
            onClick={()=>selectSource(item.result_id)} className="w-full rounded-lg border border-slate-200 bg-white p-2 text-left text-xs">
            <strong>#{item.result_id} · {item.field}</strong> · {item.previous_effective_value} → {item.officer_value}
            <span className="block text-slate-600">{item.triage_decision} · {item.correction_current?T('Current','Berlaku'):T('Superseded','Diganti')}</span>
          </button>)}
          {feedbackQueue.items?.length===0&&<p className="text-xs text-slate-500">{T('No audited officer corrections found for authorized evidence.','Belum ada koreksi petugas yang diaudit untuk bukti berizin.')}</p>}
          {feedbackQueue.has_more&&<button className="intel-ghost text-xs" type="button" disabled={feedbackQueueBusy} onClick={()=>openFeedbackQueue(true)}>{T('Load more feedback','Muat umpan balik lagi')}</button>}
          <p className="text-xs text-slate-500">{T('This queue does not export data or trigger AI training.','Antrean ini tidak mengekspor data atau melatih AI.')}</p>
        </div>}
      </div>
      </div>
      </details>
        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1" data-testid="gate1-review-queue-items">
          {queueItems.map(item=><button type="button" key={item.result_id}
            onClick={()=>selectSource(item.result_id)}
            className={'block w-full rounded-lg border p-3 text-left transition-colors '+(String(selectedId)===String(item.result_id)?'border-[#b45d63] bg-[#fff8f7] shadow-sm':'border-slate-200 bg-white hover:bg-slate-50')}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-slate-900">#{item.result_id}</span>
                {focus==='attention'&&item.attention_reasons?.length>0?
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900">{T('Needs Attention','Perlu Perhatian')}</span>:
                  item.requires_human_attention&&<span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900">{T('Needs Attention','Perlu Perhatian')}</span>}
              </div>
              <span className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-medium text-slate-700">{item.platform||'Social'}</span>
            </div>
            <p className="mt-2 line-clamp-2 text-xs font-semibold leading-5 text-slate-900">
              {item.text_preview||actionLabels[item.action]||T('Source content unavailable','Konten sumber tidak tersedia')}
            </p>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[10px] text-slate-500">
              <span>{T('Category','Kategori')}: {item.category||T('Undetermined','Belum ditentukan')}</span>
              <span className="flex items-center gap-1"><CalendarDays className="h-3 w-3"/>{item.published_at||T('Date unavailable','Tanggal tidak tersedia')}</span>
            </div>
            <AssessmentReviewProjection record={item} language={language} compact/>
          </button>)}
          {!sampleLoading&&queueItems.length===0&&<p className="rounded-lg border border-dashed border-slate-200 p-4 text-center text-xs text-slate-500">
            {queueSearch?T('No loaded records match this search.','Tidak ada catatan yang dimuat cocok dengan pencarian ini.'):
              focus==='attention'?T('No material exceptions found in the loaded records. Use All Information to inspect eligible posts.','Tidak ada pengecualian penting pada catatan yang dimuat. Gunakan Semua Informasi untuk memeriksa unggahan yang memenuhi syarat.'):
              T('No eligible campaign evidence matches the current filters.','Tidak ada bukti kampanye yang cocok dengan filter saat ini.')}
          </p>}
          {sample?.scan_limited&&<p className="text-xs text-amber-800">{T('Search continues on the next request; results are not complete yet.','Pencarian berlanjut pada permintaan berikutnya; hasil belum lengkap.')}</p>}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          <span className="text-[10px] text-slate-500">{T('Showing','Menampilkan')} {queueItems.length} {T('of','dari')} {loaded.length} {T('loaded records','catatan yang dimuat')}</span>
          {hasMore&&<button data-testid="gate1-load-more" type="button" className="intel-ghost text-xs"
            disabled={loadingMore||sampleLoading} onClick={loadMore}>
            {loadingMore?T('Loading more…','Memuat lagi…'):T('Load more','Muat lainnya')}
          </button>}
        </div>
      </section>

      <div className="min-w-0 space-y-3">
        <section className="intel-card p-3 space-y-3" aria-label="Human Review case overview" data-testid="gate1-case-overview">
          <h3 className="font-bold text-sm">{T('Case Overview','Ringkasan Kasus')}</h3>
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
            <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
              <div className="min-w-0">
                <p className="text-[10px] text-slate-500">{T('Case','Kasus')}</p>
                <p className="text-sm font-bold text-slate-900">#{detail.result_id}</p>
                <span className={'mt-1 inline-block rounded-full px-2 py-1 text-[10px] font-semibold '+(selectedQueueItem?.requires_human_attention?'bg-amber-100 text-amber-900':'bg-slate-100 text-slate-700')}>
                  {selectedQueueItem?.requires_human_attention?T('Needs Attention','Perlu Perhatian'):T('Selected record','Catatan dipilih')}
                </span>
              </div>
              <div><p className="text-[10px] text-slate-500">{T('Platform','Platform')}</p><p className="mt-1 text-xs font-semibold">{detail.platform||'—'}</p></div>
              <div><p className="text-[10px] text-slate-500">{T('Publication date','Tanggal publikasi')}</p><p className="mt-1 text-xs font-semibold">{formatPublicationDate(detail.published_at)}</p></div>
              <div><p className="text-[10px] text-slate-500">{T('Source completeness','Kelengkapan sumber')}</p>
                <span className={'mt-1 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[10px] font-semibold '+(sourceCompleteness==='Complete'?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-800')}>
                  {sourceCompleteness==='Complete'?<CheckCircle2 className="h-3 w-3"/>:<AlertTriangle className="h-3 w-3"/>}{T(sourceCompleteness,sourceCompleteness==='Complete'?'Lengkap':sourceCompleteness==='Partial'?'Sebagian':'Belum tercatat')}
                </span>
              </div>
              <div><p className="text-[10px] text-slate-500">{T('Information completeness','Kelengkapan informasi')}</p>
                <span className={'mt-1 inline-flex items-center gap-1 rounded-md px-2 py-1 text-[10px] font-semibold '+(informationCompleteness==='Complete'?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-800')}>
                  {informationCompleteness==='Complete'?<CheckCircle2 className="h-3 w-3"/>:<AlertTriangle className="h-3 w-3"/>}{T(informationCompleteness,informationCompleteness==='Complete'?'Lengkap':informationCompleteness==='Not assessed'?'Belum dinilai':'Perlu ditinjau')}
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
              <select data-testid="gate1-officer-election-relevance" aria-label={T('Election relevance decision','Keputusan relevansi pemilu')} className="intel-input mt-1 w-full"
                value={officerRelevance} onChange={e=>{setOfficerRelevance(e.target.value);if(e.target.value!=='RELEVANT'){setOfficerViolation('');setCorrectionBasis('');setAdditionalInformation('');}}}>
                <option value="">{T('Select election relevance…','Pilih relevansi pemilu…')}</option>
                <option value="RELEVANT">{T('Relevant','Relevan')}</option>
                <option value="NOT_RELEVANT">{T('Not Relevant','Tidak Relevan')}</option>
                <option value="UNCERTAIN">{T('Uncertain','Belum Pasti')}</option>
                <option value="INSUFFICIENT_INFORMATION">{T('Insufficient Information','Informasi Tidak Cukup')}</option>
              </select>

            </fieldset>
            {officerRelevance==='RELEVANT'&&<fieldset className="space-y-2 border-t border-slate-100 pt-3">
              <legend className="text-xs font-semibold text-slate-800">{T('2. Does this case indicate a potential electoral violation?','2. Apakah kasus ini menunjukkan indikasi potensi pelanggaran pemilu?')}</legend>
              <select data-testid="gate1-officer-violation-assessment" aria-label={T('Violation assessment decision','Keputusan penilaian pelanggaran')} className="intel-input mt-1 w-full"
                value={officerViolation} onChange={e=>{setOfficerViolation(e.target.value);if(e.target.value!=='POTENTIAL_VIOLATION')setCorrectionBasis('');if(!['POTENTIAL_VIOLATION','INSUFFICIENT_INFORMATION'].includes(e.target.value))setAdditionalInformation('');}}>
                <option value="">{T('Select violation assessment…','Pilih penilaian pelanggaran…')}</option>
                <option value="NON_VIOLATION">{T('Non-Violation','Bukan Pelanggaran')}</option>
                <option value="POTENTIAL_VIOLATION">{T('Potential Violation','Potensi Pelanggaran')}</option>
                <option value="INSUFFICIENT_INFORMATION">{T('Insufficient Information','Informasi Tidak Cukup')}</option>
              </select>
              {officerViolation==='POTENTIAL_VIOLATION'&&<label className="block text-xs font-semibold">{T('3. Correction Basis *','3. Dasar Koreksi *')}
                <select data-testid="gate1-officer-correction-basis" className="intel-input mt-1 w-full" value={correctionBasis} onChange={e=>setCorrectionBasis(e.target.value)}>
                  <option value="">{T('Select correction basis…','Pilih dasar koreksi…')}</option>
                  {correctionBasisOptions.map(([value,label])=><option key={value} value={value}>{label}</option>)}
                </select>
              </label>}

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
                <button type="button" className="intel-ghost shrink-0 text-xs" disabled={jurisdictionLoading||jurisdictionSaving}
                  onClick={()=>{setError('');setJurisdictionDraft({...jurisdictionRecord?.value||{country:'',province:'',city:'',district:'',specific_location:''}});setJurisdictionPanelOpen(true);}}>
                  {T('Open Incident Jurisdiction','Buka Wilayah Kejadian')} →
                </button>
              </div>
            </section>}
            {officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&<section className="space-y-2 border-t border-slate-100 pt-3" data-testid="gate1-officer-involved-parties">
              <div className="flex items-center justify-between gap-2"><div><h4 className="text-xs font-semibold text-slate-800">{T('5. Involved Parties','5. Pihak Terkait')}</h4><p className="text-[11px] text-slate-500">{T('At least one involved party is required for a Completed review.','Minimal satu pihak terkait wajib diisi agar tinjauan Selesai.')}</p></div>
                {involvedPartiesComplete?<span className="rounded-full bg-emerald-50 px-2 py-1 text-[10px] font-semibold text-emerald-800">{T('Complete','Lengkap')}</span>:<span className="rounded-full bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-800">{T('Incomplete','Belum lengkap')}</span>}</div>
              <div className="rounded-lg border border-slate-200 p-3 flex items-center justify-between gap-3"><p className="text-xs text-slate-700">{involvedPartiesLoading?T('Loading involved parties…','Memuat pihak terkait…'):involvedPartiesComplete?T('At least one involved party is recorded.','Minimal satu pihak terkait sudah dicatat.'):T('No complete involved-party entry is recorded. Add at least one name and role/type.','Belum ada pihak terkait lengkap yang dicatat. Tambahkan minimal satu nama dan peran/jenis.')}</p>
                <button type="button" className="intel-ghost shrink-0 text-xs" disabled={involvedPartiesLoading||involvedPartiesSaving} onClick={()=>setInvolvedPartiesPanelOpen(true)}>{T('Open Involved Parties','Buka Pihak Terkait')} →</button></div>
            </section>}
            {(officerRelevance&&(!['RELEVANT'].includes(officerRelevance)||officerViolation))&&<label className="block text-xs font-semibold border-t border-slate-100 pt-3">{T('Additional Information (optional)','Informasi Tambahan (opsional)')}
              <textarea data-testid="gate1-officer-additional-information" className="intel-input mt-1 w-full" rows={3} maxLength={1500} value={additionalInformation} onChange={e=>setAdditionalInformation(e.target.value)} placeholder={T('Add any context, explanation or notes that may help future reviewers…','Tambahkan konteks, penjelasan, atau catatan untuk membantu pemeriksa berikutnya…')}/>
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
                <footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-4"><button type="button" className="intel-ghost text-xs" onClick={()=>setInvolvedPartiesPanelOpen(false)}>{T('Cancel','Batal')}</button><button type="button" className="rounded-md bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50" disabled={involvedPartiesSaving||!involvedPartiesRecord} onClick={saveInvolvedParties}>{involvedPartiesSaving?T('Saving…','Menyimpan…'):Object.values(involvedPartiesDraft).some(rows=>rows.some(x=>String(x.name||'').trim()))?T('Save Involved Parties','Simpan Pihak Terkait'):T('Clear Involved Parties','Hapus Pihak Terkait')}</button></footer>
              </aside>
            </div>}
            {jurisdictionPanelOpen&&<div className="fixed inset-0 z-[100] flex justify-end" data-testid="gate1-officer-jurisdiction-panel">
              <button type="button" aria-label={T('Close jurisdiction panel','Tutup panel wilayah')} className="absolute inset-0 bg-slate-900/35" onClick={()=>setJurisdictionPanelOpen(false)}/>
              <aside role="dialog" aria-modal="true" aria-label={T('Incident Jurisdiction','Wilayah Kejadian')} className="relative z-10 flex h-full w-full max-w-[560px] flex-col border-l border-slate-200 bg-white shadow-2xl">
                <header className="flex items-center justify-between border-b border-slate-200 px-5 py-4"><div><h3 className="font-semibold">{T('Incident Jurisdiction','Wilayah Kejadian')}</h3><p className="mt-1 text-xs text-slate-500">{T('Enter where the reported incident allegedly occurred.','Masukkan lokasi dugaan kejadian.')}</p></div><button type="button" className="intel-ghost" onClick={()=>setJurisdictionPanelOpen(false)}>{T('Close','Tutup')}</button></header>
                <div className="min-h-0 flex-1 overflow-y-auto space-y-3 px-5 py-4">
                  {[
                    ['country',T('Country *','Negara *')],
                    ['province',T('Province *','Provinsi *')],
                    ['city',T('Regency / City','Kabupaten / Kota')],
                    ['district',T('District','Kecamatan')],
                    ['specific_location',T('Specific Location','Lokasi Spesifik')]
                  ].map(([key,label])=><label key={key} className="block text-xs font-semibold">{label}
                    <input className="intel-input mt-1 w-full" value={jurisdictionDraft[key]||''} maxLength={300}
                      onChange={e=>setJurisdictionDraft(old=>({...old,[key]:e.target.value}))}
                      placeholder={T('Enter '+label.replace(' *','').toLowerCase(),'Masukkan '+label.replace(' *','').toLowerCase())}/>
                  </label>)}
                  <p className="text-[11px] text-slate-500">{T('Only Country and Province determine review completion. The other fields are optional.','Hanya Negara dan Provinsi yang menentukan kelengkapan tinjauan. Kolom lainnya opsional.')}</p>
                </div>
                <footer className="flex justify-end gap-2 border-t border-slate-200 px-5 py-4">
                  <button type="button" className="intel-ghost text-xs" onClick={()=>setJurisdictionPanelOpen(false)}>{T('Cancel','Batal')}</button>
                  <button type="button" className="rounded-md bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50" disabled={jurisdictionSaving||!jurisdictionRecord||!Object.values(jurisdictionDraft).some(value=>String(value||'').trim())}
                    onClick={saveIncidentJurisdiction}>{jurisdictionSaving?T('Saving…','Menyimpan…'):T('Save Jurisdiction','Simpan Wilayah')}</button>
                </footer>
              </aside>
            </div>}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3">
              <p className="text-[11px] text-slate-500">{T('QA only: saved decisions are audited and do not publish or route cases to Command Centre.','Khusus QA: keputusan tersimpan dalam audit dan tidak menerbitkan atau meneruskan kasus ke Command Centre.')}</p>
              <button type="button" data-testid="gate1-save-unified-officer-decision" className="rounded-md border border-[#801b24] bg-[#801b24] px-4 py-2 text-xs font-semibold text-white shadow-sm transition-colors hover:bg-[#68151d] hover:border-[#68151d] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#801b24] disabled:cursor-not-allowed disabled:border-slate-300 disabled:bg-slate-300 disabled:text-slate-600 disabled:shadow-none"
                disabled={officerDecisionSaving||!detail.can_review_information||!detail.can_correct_relevance||!officerRelevance||
                  (officerRelevance==='RELEVANT'&&!officerViolation)||
                  (officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'&&!correctionBasis)}
                onClick={saveUnifiedOfficerDecision}>
                {officerDecisionSaving?T('Saving…','Menyimpan…'):T('Submit Officer Decision','Kirim Keputusan Petugas')}
              </button>
            </div>
            {(!detail.can_review_information||!detail.can_correct_relevance)&&<p className="text-xs text-amber-800">{T('This record is currently read-only for your account or QA configuration.','Catatan ini sedang hanya-baca untuk akun atau konfigurasi QA Anda.')}</p>}
          </>}
        </section>}
        {detail&&!detail.qa_audit_only&&<section className="intel-card p-4 space-y-3" data-testid="gate1-officer-audit-history">
            <div className="flex items-center justify-between gap-3">
              <div><h3 className="text-sm font-bold text-slate-900">{T('Value Changes & Audit History','Perubahan Nilai & Riwayat Audit')}</h3>
                <p className="mt-1 text-xs text-slate-500">{T('Review previous officer decisions and recorded changes to this case. Original AI and source information remain preserved.','Lihat keputusan petugas sebelumnya dan perubahan yang tercatat pada kasus ini. Data AI dan sumber asli tetap dipertahankan.')}</p>
              </div>
              <button type="button" className="intel-ghost shrink-0 text-xs" disabled={caseAuditHistoryLoading} onClick={()=>setVersion(v=>v+1)}>{caseAuditHistoryLoading?T('Refreshing…','Memuat…'):T('Refresh','Muat ulang')}</button>
            </div>
            <details className="rounded-lg border border-slate-200 p-3" data-testid="gate1-officer-audit-history-details">
              <summary className="cursor-pointer text-sm font-semibold flex items-center justify-between gap-2">
                <span>{T('View history','Lihat riwayat')}</span>
                <span className="text-[11px] font-normal text-slate-500">{caseAuditHistory.corrections.length+caseAuditHistory.decisions.length} {T('events','aktivitas')}</span>
              </summary>
              <div className="pt-3 space-y-3">
                {caseAuditHistoryLoading&&<p role="status" className="text-xs text-slate-500">{T('Loading case history…','Memuat riwayat kasus…')}</p>}
                {caseAuditHistoryError&&<p role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{caseAuditHistoryError}</p>}
                {[...caseAuditHistory.decisions.map(item=>({...item,_kind:'decision',_at:item.reviewed_at||item.occurred_at})),...caseAuditHistory.corrections.map(item=>({...item,_kind:'correction',_at:item.created_at||item.occurred_at}))].sort((a,b)=>String(b._at||'').localeCompare(String(a._at||''))).map((item,index)=>{
                  const payload=item.decision||item;
                  const actor=item.reviewer_id||item.actor_id||payload.reviewer_id||'—';
                  const isDecision=item._kind==='decision';
                  const changes=isDecision?[
                    ['Election relevance',payload.election_relevance],
                    ['Violation assessment',payload.violation_assessment],
                    ['Correction basis',payload.correction_basis],
                    ['Additional information',payload.additional_information]
                  ].filter(([,value])=>value):null;
                  const correctionField=payload.field_name||payload.field||item.action||'';
                  const previousValue=payload.old_effective_value??payload.previous_value??payload.old_value;
                  const updatedValue=payload.new_effective_value??payload.value??payload.new_value;
                  return <article key={String(item._kind)+'-'+String(item.revision||index)} className="rounded-lg border border-slate-200 bg-white p-3 space-y-2" data-testid="gate1-officer-audit-event">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-800">{isDecision?T('Officer decision','Keputusan petugas'):T('Information correction','Koreksi informasi')}</span>
                      <span className="text-[10px] text-slate-500">#{item.revision||'—'} · {item._at?new Date(item._at).toLocaleString():'—'}</span>
                    </div>
                    <p className="text-[11px] text-slate-500">{T('Officer','Petugas')}: {actor}</p>
                    {isDecision?<div className="space-y-1">{changes.map(([label,value])=><div key={label} className="grid grid-cols-[minmax(105px,.65fr)_minmax(0,1fr)] gap-2 text-xs"><span className="text-slate-500">{T(label,label)}</span><strong className="break-words font-medium text-slate-800">{formatCaseAuditValue(value,'',language)}</strong></div>)}</div>:
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-slate-800">{T(correctionField.replaceAll('_',' ').replace(/\\b\\w/g,ch=>ch.toUpperCase()),correctionField.replaceAll('_',' ').replace(/\\b\\w/g,ch=>ch.toUpperCase()))}</p>
                        <div className="grid gap-2 sm:grid-cols-2">
                          <div className="rounded-md bg-slate-50 px-3 py-2"><p className="text-[10px] font-semibold uppercase tracking-wide text-slate-500">{T('Previous value','Nilai sebelumnya')}</p><p className="mt-1 text-xs text-slate-700">{formatCaseAuditValue(previousValue,correctionField,language)}</p></div>
                          <div className="rounded-md bg-blue-50 px-3 py-2"><p className="text-[10px] font-semibold uppercase tracking-wide text-blue-700">{T('Updated value','Nilai terbaru')}</p><p className="mt-1 text-xs font-medium text-slate-800">{formatCaseAuditValue(updatedValue,correctionField,language)}</p></div>
                        </div>
                      </div>}
                    {(payload.reason||payload.rationale)&&<p className="border-t border-slate-100 pt-2 text-xs text-slate-600">{T('Reason','Alasan')}: {payload.reason||payload.rationale}</p>}
                  </article>;
                })}
                {!caseAuditHistoryLoading&&!caseAuditHistoryError&&!caseAuditHistory.decisions.length&&!caseAuditHistory.corrections.length&&<p className="text-xs text-slate-500">{T('No previous officer changes have been recorded for this case.','Belum ada perubahan petugas yang tercatat untuk kasus ini.')}</p>}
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
                    <span className="text-slate-500">{T(...(sourceMetadataLabels[key]||[key.replaceAll('_',' ').replace(/\\b\\w/g,char=>char.toUpperCase()),key.replaceAll('_',' ').replace(/\\b\\w/g,char=>char.toUpperCase())]))}</span>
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
            <Gate1OfficerValuesV1880 campaignId={campaignId} detail={detail} labelHistory={history} historyBusy={historyBusy} onLoadHistory={openHistory}
              onNext={nextReviewSource} onSaved={onWorkbenchSaved} onPendingChange={updatePendingCorrections}/>:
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