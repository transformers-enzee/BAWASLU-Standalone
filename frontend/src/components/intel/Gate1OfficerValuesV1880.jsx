import {useEffect,useMemo,useState} from 'react';
import {base44} from '@/api/base44Client';
import {useLanguage} from '@/lib/LanguageContext';
import Gate1RightDrawer from './Gate1RightDrawer';

// Officer workbench has seven primary information areas. Technical fields stay stored
// but do not appear as routine tasks. Merged areas still edit their original keys.
const PRIMARY=[
  {id:'actors',label:'Involved parties',indo:'Pihak terkait',keys:['candidate_names','political_parties','organizations']},
  {id:'jurisdiction',label:'Incident jurisdiction',indo:'Wilayah kejadian',keys:['incident_jurisdiction','geographic_context']},
  {id:'narrative',label:'Main issue & narrative',indo:'Isu utama & narasi',keys:['topic_labels','narrative','public_concerns']},
  {id:'evidence',label:'Evidence status',indo:'Status bukti',keys:['evidence_quality','verification_gaps']},
];
const INFO_TYPES=[
  ['POTENTIAL_ELECTORAL_VIOLATION','Potential electoral issue'],
  ['CANDIDATE_ACTIVITY','Candidate activity'],
  ['ELECTION_ADMINISTRATION','Election administration'],
  ['PUBLIC_CONCERN','Public concern'],
  ['ELECTORAL_DISPUTE','Election dispute'],
  ['GENERAL_ELECTION_INTELLIGENCE','General election intelligence'],
  ['OTHER','Other election intelligence'],
];
const SOURCE_SUMMARY=['platform','author_name','published_at','canonical_url','text_content'];
const ROUTINE_HIDE=new Set([
  'relevance_explanation','sentiment_explanation','missing_data','duplicate_reference',
  'officer_notes','provider_fetch_status','review_priority','engagement_likes',
  'engagement_comments','engagement_shares','engagement_views','transcript','translation',
  'language'
]);
const LABELS={
  information_type:'Information type',potential_issue_categories:'Potential election issue',candidate_names:'People mentioned',
  political_parties:'Political parties',organizations:'Other organizations',
  incident_jurisdiction:'Incident jurisdiction',geographic_context:'Geographic context',
  relevance:'Election relevance',topic_labels:'Topics',narrative:'Narrative',
  public_concerns:'Public concerns',sentiment:'Sentiment',evidence_quality:'Evidence quality',
  verification_gaps:'Verification gaps',incident_chronology:'Incident chronology',
  review_priority:'Review priority',canonical_url:'Original post URL',text_content:'Post content',
  published_at:'Publication date',author_name:'Post author',observed_handle:'Account handle',
  engagement_likes:'Likes',engagement_comments:'Comments',engagement_shares:'Shares',
  engagement_views:'Views',transcript:'Video transcription',translation:'Translation'
};
const OPTIONS={information_type:INFO_TYPES.map(x=>x[0]),relevance:['RELEVANT','HIGHLY_RELEVANT','UNCERTAIN','IRRELEVANT'],
  sentiment:['POSITIVE','NEUTRAL','NEGATIVE'],
  evidence_quality:['COMPLETE','PARTIAL','MISSING','CONFLICTING','UNVERIFIABLE','DUPLICATE'],
  platform:['youtube','facebook','instagram','tiktok','x','other'],
  provider_fetch_status:['AVAILABLE','PARTIAL','API_FAILED','DELETED','ACCESS_RESTRICTED','NOT_RETURNED']};
const SENSITIVE=new Set(['information_type','potential_issue_categories','candidate_names','political_parties','organizations',
  'incident_jurisdiction','geographic_context','incident_chronology','author_name',
  'observed_handle','canonical_url','text_content','country','province','city','incident_date',
  'transcript','translation']);
const REASONS=[
  ['SOURCE_MISMATCH','Source differs from saved value'],
  ['WRONG_ATTRIBUTION','Incorrect identity or jurisdiction'],
  ['MISSING_CONTEXT','Missing or incomplete information'],
  ['CONTEXT_ERROR','Incorrect contextual interpretation'],
  ['OUTSIDE_SCOPE','Possibly outside electoral supervision scope'],
  ['FICTION_SATIRE','Fictional or satirical context'],
  ['INSUFFICIENT_EVIDENCE','Insufficient supporting evidence'],
  ['OTHER','Other (explain)'],
];
const TITLE=(key)=>LABELS[key]||String(key).replaceAll('_',' ').replace(/\b\w/g,c=>c.toUpperCase());
const decoded=(raw)=>{
  const text=String(raw??'').trim();
  if(!(text.startsWith('[')||text.startsWith('{')))return text;
  try{return JSON.parse(text)}catch{return text}
};
const pretty=(raw)=>{
  const v=decoded(raw);
  const name=(x)=>{
    if(x===null||x===undefined)return '';
    if(typeof x==='string'||typeof x==='number')return String(x).replaceAll('_',' ');
    if(Array.isArray(x))return x.map(name).filter(Boolean).join(', ');
    if(typeof x==='object')return name(x.category_name||x.candidate_name||x.party_name||
      x.name||x.topic||x.label||x.title||x.value||x.summary||'');
    return '';
  };
  return name(v)||'';
};
const present=(raw)=>{
  const s=String(raw??'').trim();
  return !!s&&!['[]','{}','null','unknown','unclassified'].includes(s.toLowerCase());
};
const urlOkay=(raw)=>{
  if(!raw)return true;
  try{const url=new URL(raw);return ['http:','https:'].includes(url.protocol)&&!!url.hostname}catch{return false}
};
const INPUT='intel-input w-full mt-1';
const infoLabel=(key)=>INFO_TYPES.find(x=>x[0]===key)?.[1]||String(key||'').replaceAll('_',' ');
const formatDate=(raw)=>{
  const d=new Date(raw);
  return Number.isNaN(d.valueOf())?String(raw):d.toLocaleString('en-GB',{
    timeZone:'UTC',day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'
  })+' UTC';
};
const formatGeo=(raw)=>{
  const text=String(raw??'');
  const json=decoded(text);
  const source=typeof json==='object'&&json&&!Array.isArray(json)?json:null;
  const match=(key)=>text.match(new RegExp("[\\\"']"+key+"[\\\"']\\s*:\\s*[\\\"']?([^\\\"',}]+)","i"))?.[1]?.trim()||'';
  const code=(source?.value||match('value'));
  const rawConfidence=source?.confidence??match('confidence');
  const from=source?.source||match('source');
  if(!code)return '';
  const name=code==='ID'?'Indonesia':code;
  const pct=rawConfidence!==''&&rawConfidence!==null&&rawConfidence!==undefined&&
    Number.isFinite(Number(rawConfidence))&&Number(rawConfidence)>=0&&Number(rawConfidence)<=1?
    ' · '+Math.round(Number(rawConfidence)*100)+'% confidence':'';
  return name+(from?' · '+from:'')+pct;
};


export default function Gate1OfficerValuesV1880({campaignId,detail,onSaved,onNext,onPendingChange,labelHistory,historyBusy,onLoadHistory}){
  const {language}=useLanguage();
  const T=(en,id)=>language==='id'?id:en;
  const [view,setView]=useState(null);
  const [field,setField]=useState('');
  const [draft,setDraft]=useState('');
  const [unavailable,setUnavailable]=useState(false);
  const [basis,setBasis]=useState('SOURCE_MISMATCH');
  const [explanation,setExplanation]=useState('');
  const [evidence,setEvidence]=useState('');
  const [sourceVerified,setSourceVerified]=useState(false);
  const [search,setSearch]=useState('');
  const [openArea,setOpenArea]=useState('');
  const [adminOverride,setAdminOverride]=useState(false);
  const [reportField,setReportField]=useState('');
  const [reportNote,setReportNote]=useState('');
  const [reviewerNote,setReviewerNote]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const [pendingDraft,setPendingDraft]=useState({});
  const [drawerPanel,setDrawerPanel]=useState('');
  const [drawerDraft,setDrawerDraft]=useState(null);
  const [drawerInitial,setDrawerInitial]=useState('');
  const [savingDraft,setSavingDraft]=useState(false);

  useEffect(()=>{
    if(String(campaignId)!=='9'||!detail?.result_id||!detail?.qa_audit_only){setView(null);return}
    let active=true;
    setView(null);setField('');setDraft('');setUnavailable(false);setError('');setNotice('');
    setPendingDraft({});setDrawerPanel('');setDrawerDraft(null);setDrawerInitial('');
    onPendingChange?.(false);
    base44.inboxHumanReview.fullReview(campaignId,detail.result_id)
      .then(x=>{if(active)setView(x)})
      .catch(e=>{if(active)setError(e.message||'Unable to load effective values')});
    return ()=>{active=false};
  },[campaignId,detail?.result_id,detail?.assessment_id,detail?.source_integrity_digest,detail?.full_field_revision]);

  const data=view?.fields||{};
  const rawSaved=(key)=>key==='relevance'?String(data[key]?.effective??detail?.effective_relevance??''):
    key==='sentiment'?String(detail?.effective_sentiment||''):
    String(data[key]?.effective??'');
  const current=(key)=>String(pendingDraft[key]?.value??rawSaved(key));
  const original=(key)=>key==='relevance'?String(detail?.original_ai_relevance??data[key]?.original??''):
    key==='sentiment'?String(detail?.ai_sentiment||''):
    String(data[key]?.original??'');
  const availableKeys=useMemo(()=>[...new Set([
    ...Object.values(view?.field_groups||{}).flat(),'relevance','sentiment'
  ])],[view?.field_groups]);
  const mainKeys=useMemo(()=>new Set([
    'relevance','information_type','potential_issue_categories','sentiment','incident_chronology',
    ...PRIMARY.flatMap(g=>g.keys)
  ]),[]);
  const sourceKeys=(view?.source_exception_fields||[]);
  const diagnosticsKeys=availableKeys.filter(k=>!mainKeys.has(k)&&!SOURCE_SUMMARY.includes(k));
  const filteredSourceKeys=[...new Set([...SOURCE_SUMMARY,...sourceKeys,...diagnosticsKeys])].filter(k=>
    !search||TITLE(k).toLowerCase().includes(search.toLowerCase())||
    String(data[k]?.effective||'').toLowerCase().includes(search.toLowerCase()));
  const infoType=current('information_type');
  const hasIssue=present(current('potential_issue_categories'));
  const hasNarrative=['topic_labels','narrative','public_concerns'].some(k=>present(current(k)));
  const showSentiment=present(current('sentiment'))&&(infoType==='PUBLIC_CONCERN'||hasNarrative||!hasIssue);
  const showChronology=present(current('incident_chronology'))||
    (view?.missing_review_tasks||[]).some(x=>x.area==='timeline');
  const infoSuggestion=hasIssue?'POTENTIAL_ELECTORAL_VIOLATION':
    hasNarrative?'PUBLIC_CONCERN':'';

  const taskKeys=new Set((view?.missing_review_tasks||[]).map(x=>x.field));
  const hintedKeys=new Set((view?.quality_hints||[]).map(x=>x.field));
  const snapshotMismatch=!!view&&(String(view.result_id)!==String(detail?.result_id)||String(view.campaign_id)!==String(campaignId)||Number(view.revision)!==Number(detail?.full_field_revision||0));
  const canEditBase=!!(!snapshotMismatch&&view?.can_edit&&detail?.can_review_information&&!view?.stale);
  const canCompleteImportantSource=(key)=>!!(view?.can_complete_missing&&taskKeys.has(key)&&
    (view?.completable_fields||[]).includes(key)&&
    !present(original(key))&&!present(current(key)));
  const QA_AUDIT_EDITABLE_FIELDS=new Set([
    'relevance','information_type',
    'incident_jurisdiction','geographic_context',
    'topic_labels','narrative','public_concerns',
    'evidence_quality','verification_gaps',
  ]);
  const canEdit=(key)=>{
    if(!canEditBase)return false;
    if((key==='relevance'||key==='sentiment')&&!detail?.can_correct_relevance)return false;
    // The server's can_edit flag is the authoritative QA permission decision.
    // Keep the grouped controls aligned with the explicitly permitted QA
    // assessment fields even if an older projection omits assessment_fields.
    if(String(campaignId)==='9'&&view?.qa_audit_only&&view?.can_edit&&
       QA_AUDIT_EDITABLE_FIELDS.has(key))return true;
    if((view?.assessment_fields||[]).includes(key))return true;
    // Source/provider and technical fields are inspection-only unless the officer
    // deliberately opens the advanced exception path.
    if(!adminOverride&&sourceKeys.includes(key))return canCompleteImportantSource(key);
    if(!adminOverride&&ROUTINE_HIDE.has(key))return false;
    if(view?.can_correct_source&&adminOverride)return true;
    return canCompleteImportantSource(key);
  };
  const selectedCurrent=field?current(field):'';
  const highImpact=SENSITIVE.has(field);
  const needsJustification=field==='relevance'||field==='sentiment';
  const needsBasis=highImpact||needsJustification;
  const baseText=basis==='OTHER'?explanation.trim():
    (REASONS.find(x=>x[0]===basis)?.[1]||'Corrected saved value')+
    (explanation.trim()?' — '+explanation.trim():'');
  const proposed=draft.trim();
  const unchanged=proposed===(present(selectedCurrent)?
    (OPTIONS[field]?String(selectedCurrent).trim():pretty(selectedCurrent)):'');
  const canSave=!!(field&&canEdit(field)&&!busy&&view&&!view.stale&&(
    unavailable?(field!=='relevance'&&field!=='sentiment'&&data[field]?.mode!=='UNAVAILABLE'):
      (proposed.length>0&&!unchanged))&&
    (!needsBasis||baseText.length>=10)&&(!needsJustification||explanation.trim().length>=10)&&urlOkay(evidence)&&
    (!sourceVerified||evidence.trim().length>0));

  function begin(key){
    if(!canEdit(key))return;
    setField(key);setDraft(present(current(key))?
      (OPTIONS[key]?String(current(key)).trim():pretty(current(key))):'');
    setUnavailable(false);setBasis('SOURCE_MISMATCH');setExplanation('');
    setEvidence('');setSourceVerified(false);setError('');setNotice('');
  }
  function cancel(){setField('');setDraft('');setUnavailable(false);setError('')}
  function auditReason(key){
    return 'Automatic Gate 1 audit note: officer adjusted effective '+TITLE(key)+
      '; original provider and AI values remain unchanged.';
  }
  async function reload(){
    const updated=await base44.inboxHumanReview.fullReview(campaignId,detail.result_id);
    setView(updated);return updated;
  }
  async function save(next=false){
    if(!canSave)return;
    const key=field;
    const text=unavailable?'':proposed;
    const reason=needsBasis?baseText:auditReason(key);
    setBusy(true);setError('');setNotice('');
    try{
      if(key==='relevance'||key==='sentiment'){
        await base44.inboxHumanReview.correct(campaignId,detail.result_id,{
          field:key,value:text,
          expected_revision:key==='relevance'?detail.relevance_revision:detail.sentiment_revision,
          expected_assessment_id:detail.assessment_id,
          expected_source_digest:detail.source_integrity_digest,
          reason
        });
      }else{
        await base44.inboxHumanReview.saveFullReview(campaignId,detail.result_id,{
          fields:[{
            field:key,value:text,
            mode:unavailable?'UNAVAILABLE':present(selectedCurrent)?'CORRECTED':'SUPPLEMENTED',
            verification:unavailable?'UNVERIFIED':sourceVerified?'SOURCE_CONFIRMED':
              !present(selectedCurrent)?'OFFICER_SUPPLIED':'UNVERIFIED',
            evidence_url:evidence.trim(),field_reason:reason
          }],
          expected_revision:view.revision,
          expected_assessment_id:detail.assessment_id,
          expected_source_digest:detail.source_integrity_digest,
          reason
        });
      }
      cancel();
      setNotice(T('Value saved to audit history. Original source is protected.',
        'Nilai disimpan dalam riwayat audit. Sumber asli tetap terlindungi.'));
      onSaved?.(next);
    }catch(e){
      setError(e.message||T('Could not save; refresh the record and try again.',
        'Gagal menyimpan; muat ulang catatan dan coba lagi.'));
    }finally{setBusy(false)}
  }
  async function report(){
    if(!reportField||!view?.can_report_data_error||busy)return;
    setBusy(true);setError('');setNotice('');
    try{
      await base44.inboxHumanReview.reportDataError(campaignId,detail.result_id,{
        field:reportField,note:reportNote.trim(),
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest
      });
      await reload();setReportNote('');
      setNotice(T('Data issue reported. No value was changed.','Masalah data dilaporkan. Nilai tidak diubah.'));
    }catch(e){setError(e.message||'Unable to report data issue')}
    finally{setBusy(false)}
  }
  async function secondary(status){
    if(!view?.can_secondary_review||reviewerNote.trim().length<10||busy)return;
    setBusy(true);setError('');setNotice('');
    try{
      await base44.inboxHumanReview.secondFullReview(campaignId,detail.result_id,{
        status,expected_revision:view.revision,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest,
        reason:reviewerNote.trim()
      });
      await reload();setReviewerNote('');
      setNotice(T('Independent review recorded.','Pemeriksaan independen tersimpan.'));
      onSaved?.();
    }catch(e){setError(e.message||'Independent review failed')}
    finally{setBusy(false)}
  }
  const display=(key,raw)=>{
    if(!present(raw))return '';
    if(key==='information_type')return infoLabel(String(raw).trim());
    if(key==='published_at'||key==='incident_date')return formatDate(raw);
    if(['country','province','city'].includes(key)){
      const geo=formatGeo(raw);
      if(geo)return geo;
    }
    return pretty(raw)||String(raw);
  };
  const compact=(v,n=135)=>v.length>n?v.slice(0,n-1)+'…':v;
  const PANEL_FIELDS={
    relevance:['relevance'],
    information_type:['information_type'],
    potential_issue:['potential_issue_categories'],
    actors:['candidate_names','political_parties','organizations'],
    jurisdiction:['incident_jurisdiction','geographic_context'],
    narrative:['topic_labels','narrative','public_concerns'],
    evidence:['evidence_quality','verification_gaps'],
  };
  const PANEL_FOR_FIELD={
    relevance:'relevance',information_type:'information_type',
    potential_issue_categories:'potential_issue',candidate_names:'actors',
    political_parties:'actors',organizations:'actors',
    incident_jurisdiction:'jurisdiction',geographic_context:'jurisdiction',
    topic_labels:'narrative',narrative:'narrative',public_concerns:'narrative',
    evidence_quality:'evidence',verification_gaps:'evidence',
  };
  const basisLabel=(id)=>REASONS.find(x=>x[0]===id)?.[1]||'Correction basis recorded';
  const comparable=(raw)=>{
    const value=decoded(raw);
    if(value&&typeof value==='object')return JSON.stringify(value);
    return String(raw??'').trim();
  };
  const partyRows=(raw)=>{
    const value=decoded(raw);
    const rows=Array.isArray(value)?value:(value&&typeof value==='object'?[value]:[]);
    if(rows.length)return rows.map(item=>typeof item==='string'?
      {name:item,role:'Mentioned',notes:''}:{
        name:String(item?.name||item?.candidate_name||item?.party_name||item?.organization_name||item?.label||item?.title||''),
        role:String(item?.role||item?.relationship||item?.type||'Mentioned'),
        notes:String(item?.notes||item?.description||item?.context||''),
      }).filter(item=>item.name||item.notes);
    return present(raw)?[{name:pretty(raw),role:'Mentioned',notes:''}]:[];
  };
  const jurisdictionParts=(raw)=>{
    const value=decoded(raw);
    if(value&&typeof value==='object'&&!Array.isArray(value))return {
      country:String(value.country||''),province:String(value.province||''),
      regency_city:String(value.regency_city||value.city||value.regency||''),
      district:String(value.district||''),specific_location:String(value.specific_location||value.location||value.place||''),
      notes:String(value.notes||''),
    };
    return {country:'',province:'',regency_city:'',district:'',specific_location:String(raw||''),notes:''};
  };
  const topicText=(raw)=>{
    const value=decoded(raw);
    if(Array.isArray(value))return value.map(item=>typeof item==='string'?item:
      String(item?.topic||item?.label||item?.name||item?.title||'')).filter(Boolean).join(', ');
    if(value&&typeof value==='object')return String(value.topic||value.label||value.name||value.title||'');
    return String(raw||'');
  };
  const concernState=(raw)=>{
    const value=decoded(raw);
    if(value&&typeof value==='object'&&!Array.isArray(value)&&value.status==='NONE_IDENTIFIED')
      return {none:true,text:''};
    if(Array.isArray(value))return {none:false,text:value.map(item=>typeof item==='string'?item:
      String(item?.label||item?.name||item?.concern||'')).filter(Boolean).join('; ')};
    if(value&&typeof value==='object')return {none:false,text:String(value.label||value.concern||value.text||'')};
    return {none:false,text:String(raw||'')};
  };
  function beginPanel(panel){
    if(!canEditBase||!PANEL_FIELDS[panel])return;
    const fields=PANEL_FIELDS[panel];
    const first=fields.map(key=>pendingDraft[key]).find(Boolean)||fields.map(key=>data[key]).find(Boolean)||{};
    const latestPatch=(key)=>view?.history?.find(event=>(event.fields||[]).some(patch=>patch.field===key))
      ?.fields?.find(patch=>patch.field===key)||{};
    const concern=concernState(current('public_concerns'));
    const next={
      values:Object.fromEntries(fields.map(key=>[key,current(key)])),
      basis:first.correction_basis||'SOURCE_MISMATCH',
      justification:pendingDraft.relevance?.field_reason||latestPatch('relevance').field_reason||'',
      auditNote:pendingDraft.information_type?.field_reason||latestPatch('information_type').field_reason||'',
      otherExplanation:first.correction_basis==='OTHER'?(first.field_reason||''):'',
      supportingReference:first.evidence_url||data.evidence_quality?.evidence_url||'',
      verification:pendingDraft.evidence_quality?.verification||data.evidence_quality?.verification||'UNVERIFIED',
      partyGroups:{
        candidate_names:partyRows(current('candidate_names')),
        political_parties:partyRows(current('political_parties')),
        organizations:partyRows(current('organizations')),
      },
      location:jurisdictionParts(current('incident_jurisdiction')),
      geographicContext:current('geographic_context'),
      mainIssue:topicText(current('topic_labels')),
      narrative:current('narrative'),
      publicConcern:concern.text,
      noPublicConcern:concern.none,
      evidenceQuality:current('evidence_quality'),
      verificationGaps:current('verification_gaps'),
    };
    setDrawerPanel(panel);setDrawerDraft(next);setDrawerInitial(JSON.stringify(next));setError('');
    onPendingChange?.(Object.keys(pendingDraft).length>0);
  }
  function changeDrawer(key,value){
    setDrawerDraft(previous=>({...previous,[key]:value}));
    onPendingChange?.(true);
  }
  function closeDrawer(){
    if(drawerDraft&&JSON.stringify(drawerDraft)!==drawerInitial&&
       !window.confirm(T('Discard the changes currently being edited in this panel? Previously staged changes will be kept.',
         'Buang perubahan yang sedang diedit pada panel ini? Perubahan yang sudah disiapkan tetap disimpan.')))return;
    setDrawerPanel('');setDrawerDraft(null);setDrawerInitial('');
    onPendingChange?.(Object.keys(pendingDraft).length>0);
  }
  function makePatch(field,value,{basis='',fieldReason='',reference='',verification='UNVERIFIED',comparisonValue,allowMetadataOnly=false,mode=''}={}){
    const previous=rawSaved(field);
    const priorMeta=data[field]||{};
    const sameValue=comparable(value)===comparable(comparisonValue===undefined?previous:comparisonValue);
    const sameMetadata=(String(priorMeta.verification||'UNVERIFIED')===String(verification||'UNVERIFIED')&&
      String(priorMeta.evidence_url||'')===String(reference||'')&&
      String(priorMeta.correction_basis||'')===String(basis||''));
    if(sameValue&&(!allowMetadataOnly||sameMetadata))return null;
    const reason=String(fieldReason||(
      basis?('Correction basis: '+basisLabel(basis)):
      'Officer reviewed and updated '+TITLE(field)+'.')).trim();
    const clean=String(value);
    return {
      field,value:clean,mode:mode||(clean.trim()===''&&present(previous)?'UNAVAILABLE':present(previous)?'CORRECTED':'SUPPLEMENTED'),
      verification,evidence_url:String(reference||''),field_reason:reason,
      correction_basis:basis||'',
    };
  }
  function stagePanel(){
    if(!drawerDraft||!drawerPanel)return;
    const d=drawerDraft,fields=PANEL_FIELDS[drawerPanel],patches=[],finalValues={};
    const add=(field,value,meta={})=>{
      finalValues[field]=String(value);
      const patch=makePatch(field,value,meta);
      if(patch)patches.push(patch);
    };
    const support=String(d.supportingReference||'').trim();
    if(!urlOkay(support)){setError(T('Supporting reference must be a valid public HTTP(S) URL.','Referensi pendukung harus berupa URL HTTP(S) publik yang valid.'));return;}
    if(d.verification==='SOURCE_CONFIRMED'&&!support){
      setError(T('A supporting reference is required when marking information source-confirmed.','Referensi pendukung wajib jika informasi ditandai terkonfirmasi sumber.'));return;
    }
    if(drawerPanel==='relevance'){
      const value=String(d.values.relevance||'').trim();
      if(!OPTIONS.relevance.includes(value)||d.basis===''||String(d.justification||'').trim().length<10){
        setError(T('Choose election relevance, select a correction basis, and enter a justification of at least 10 characters.',
          'Pilih relevansi pemilu, dasar koreksi, dan alasan minimal 10 karakter.'));return;
      }
      add('relevance',value,{basis:d.basis,fieldReason:d.justification,reference:support});
    }else if(drawerPanel==='information_type'){
      const value=String(d.values.information_type||'').trim();
      if(!INFO_TYPES.some(item=>item[0]===value)||!d.basis||String(d.auditNote||'').trim().length<10){
        setError(T('Choose an information type, correction basis, and audit note of at least 10 characters.',
          'Pilih jenis informasi, dasar koreksi, dan catatan audit minimal 10 karakter.'));return;
      }
      add('information_type',value,{basis:d.basis,fieldReason:d.auditNote,reference:support});
    }else if(drawerPanel==='potential_issue'){
      const value=String(d.values.potential_issue_categories||'').trim();
      if(!value||!d.basis||(d.basis==='OTHER'&&String(d.otherExplanation||'').trim().length<10)){
        setError(T('Enter an evidence-supported issue description and correction basis. Explain Other in at least 10 characters.',
          'Masukkan uraian isu berdasarkan bukti dan dasar koreksi. Jelaskan Lainnya minimal 10 karakter.'));return;
      }
      add('potential_issue_categories',value,{basis:d.basis,
        fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support,
        comparisonValue:pretty(rawSaved('potential_issue_categories'))});
    }else if(drawerPanel==='actors'){
      if(!d.basis||(d.basis==='OTHER'&&String(d.otherExplanation||'').trim().length<10)){
        setError(T('Select a correction basis. Explain Other in at least 10 characters.',
          'Pilih dasar koreksi. Jelaskan Lainnya minimal 10 karakter.'));return;
      }
      for(const key of fields){
        const rows=(d.partyGroups[key]||[]).map(item=>({
          name:String(item.name||'').trim(),role:String(item.role||'').trim(),notes:String(item.notes||'').trim(),
        })).filter(item=>item.name||item.notes);
        if(rows.some(item=>!item.name||!item.role)){
          setError(T('Each involved-party entry needs both a name and a role/type.','Setiap pihak terkait harus memiliki nama dan peran/jenis.'));return;
        }
        add(key,JSON.stringify(rows),{basis:d.basis,
          fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support,
          comparisonValue:JSON.stringify(partyRows(rawSaved(key)))});
      }
    }else if(drawerPanel==='jurisdiction'){
      if(!d.basis||(d.basis==='OTHER'&&String(d.otherExplanation||'').trim().length<10)){
        setError(T('Select a correction basis. Explain Other in at least 10 characters.',
          'Pilih dasar koreksi. Jelaskan Lainnya minimal 10 karakter.'));return;
      }
      const location={...d.location};
      const hasLocation=Object.values(location).some(value=>String(value||'').trim());
      if(hasLocation&&!location.country.trim()){
        setError(T('Select a country when recording an incident location.','Pilih negara saat mencatat lokasi kejadian.'));return;
      }
      if(hasLocation)add('incident_jurisdiction',JSON.stringify(location),{
        basis:d.basis,fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support,
        comparisonValue:JSON.stringify(jurisdictionParts(rawSaved('incident_jurisdiction')))});
      else if(present(rawSaved('incident_jurisdiction')))add('incident_jurisdiction','',{
        basis:d.basis,fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support,mode:'UNAVAILABLE'});
      else finalValues.incident_jurisdiction=rawSaved('incident_jurisdiction');
      const geoText=String(d.geographicContext||'');
      if(geoText)add('geographic_context',geoText,{
        basis:d.basis,fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support});
      else if(present(rawSaved('geographic_context')))add('geographic_context','',{
        basis:d.basis,fieldReason:d.basis==='OTHER'?d.otherExplanation:basisLabel(d.basis),reference:support,mode:'UNAVAILABLE'});
      else finalValues.geographic_context=rawSaved('geographic_context');
    }else if(drawerPanel==='narrative'){
      const issue=String(d.mainIssue||'').trim(),narrative=String(d.narrative||'').trim();
      if(!issue||!narrative||(!d.noPublicConcern&&!String(d.publicConcern||'').trim())){
        setError(T('Complete Main issue, Narrative, and explicitly identify Public concerns or select No specific public concern identified.',
          'Lengkapi Isu utama, Narasi, dan tentukan Kekhawatiran publik atau pilih Tidak ada kekhawatiran publik khusus.'));return;
      }
      add('topic_labels',JSON.stringify([issue]),{comparisonValue:JSON.stringify([topicText(rawSaved('topic_labels'))])});
      add('narrative',narrative);
      const concernValue=d.noPublicConcern?JSON.stringify({status:'NONE_IDENTIFIED',items:[]}):
        JSON.stringify([{label:String(d.publicConcern).trim()}]);
      const priorConcern=concernState(rawSaved('public_concerns'));
      const priorConcernValue=priorConcern.none?JSON.stringify({status:'NONE_IDENTIFIED',items:[]}):
        (priorConcern.text?JSON.stringify([{label:priorConcern.text}]):'');
      add('public_concerns',concernValue,{comparisonValue:priorConcernValue});
    }else if(drawerPanel==='evidence'){
      const quality=String(d.evidenceQuality||'').trim();
      if(!OPTIONS.evidence_quality.includes(quality)){
        setError(T('Select an evidence quality value.','Pilih kualitas bukti.'));return;
      }
      add('evidence_quality',quality,{reference:support,verification:d.verification||'UNVERIFIED',
        allowMetadataOnly:true,fieldReason:'Officer updated evidence status after reviewing the available source.'});
      const gaps=String(d.verificationGaps||'');
      if(gaps)add('verification_gaps',gaps,{reference:support,verification:d.verification||'UNVERIFIED',
        fieldReason:'Officer updated evidence status after reviewing the available source.'});
      else if(present(rawSaved('verification_gaps')))add('verification_gaps','',{reference:support,
        verification:'UNVERIFIED',mode:'UNAVAILABLE',
        fieldReason:'Officer updated evidence status after reviewing the available source.'});
      else finalValues.verification_gaps=rawSaved('verification_gaps');
    }
    const removesStaged=fields.some(key=>pendingDraft[key]&&
      Object.prototype.hasOwnProperty.call(finalValues,key)&&
      comparable(finalValues[key])===comparable(rawSaved(key)));
    if(!patches.length&&!removesStaged){
      setDrawerPanel('');setDrawerDraft(null);setDrawerInitial('');setError('');
      onPendingChange?.(Object.keys(pendingDraft).length>0);
      return;
    }
    const next={...pendingDraft};
    for(const key of fields){
      if(!Object.prototype.hasOwnProperty.call(finalValues,key))continue;
      const replacement=patches.find(p=>p.field===key);
      if(comparable(finalValues[key])===comparable(rawSaved(key)))delete next[key];
      else if(replacement)next[key]=replacement;
    }
    for(const patch of patches)next[patch.field]=patch;
    setPendingDraft(next);
    setDrawerPanel('');setDrawerDraft(null);setDrawerInitial('');setError('');
    onPendingChange?.(Object.keys(next).length>0);
  }
  async function saveStaged(next=false){
    const fields=Object.values(pendingDraft);
    if(!fields.length||savingDraft||!view?.can_edit||view.stale)return;
    setSavingDraft(true);setError('');setNotice('');
    try{
      const result=await base44.inboxHumanReview.saveFullReview(campaignId,detail.result_id,{
        fields,
        expected_revision:view.revision,
        expected_relevance_revision:detail.relevance_revision,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest,
        reason:'Officer saved '+fields.length+' staged Human Review field correction(s).',
      });
      setPendingDraft({});onPendingChange?.(false);
      await reload();
      setNotice(result.secondary_review_required?
        T('Draft saved. Significant changes are awaiting independent review; original values remain protected.',
          'Draf tersimpan. Perubahan penting menunggu pemeriksaan independen; nilai asli tetap terlindungi.'):
        T('Draft saved. Original provider and AI values remain protected.',
          'Draf tersimpan. Nilai asli penyedia dan AI tetap terlindungi.'));
      onSaved?.(next);
    }catch(e){
      setError(e.message||T('Unable to save draft. Your staged changes have been kept.','Gagal menyimpan draf. Perubahan yang disiapkan tetap dipertahankan.'));
    }finally{setSavingDraft(false)}
  }
  const pendingCount=Object.keys(pendingDraft).length;
  const drawerTitle=({
    relevance:'Election relevance',information_type:'Information type',
    potential_issue:'Potential election issue',actors:'Involved parties',
    jurisdiction:'Incident jurisdiction',narrative:'Main issue & narrative',
    evidence:'Evidence status',
  })[drawerPanel]||'Edit intelligence value';
  const updateParty=(key,index,prop,value)=>{
    const groups={...drawerDraft.partyGroups};
    const rows=[...(groups[key]||[])];rows[index]={...rows[index],[prop]:value};
    groups[key]=rows;changeDrawer('partyGroups',groups);
  };
  const addParty=(key)=>{
    const groups={...drawerDraft.partyGroups,[key]:[...(drawerDraft.partyGroups[key]||[]),{name:'',role:'',notes:''}]};
    changeDrawer('partyGroups',groups);
  };
  const removeParty=(key,index)=>{
    const groups={...drawerDraft.partyGroups,[key]:(drawerDraft.partyGroups[key]||[]).filter((_,i)=>i!==index)};
    changeDrawer('partyGroups',groups);
  };
  function row(key,{readOnly=false}={}){
    const value=current(key);
    const effective=display(key,value);
    const flagged=taskKeys.has(key)||hintedKeys.has(key);
    const drawerKey=PANEL_FOR_FIELD[key];
    const editor=field===key&&!drawerKey;
    const editable=!readOnly&&canEdit(key);
    const emptyLabel=key==='information_type'?
      T('Not classified','Belum diklasifikasi'):
      key==='potential_issue_categories'?T('No issue assessed','Belum ada isu dinilai'):
      T('Not recorded','Belum dicatat');
    const staged=Boolean(pendingDraft[key]);
    return <div key={key} className={'border-b border-slate-100 py-2.5 space-y-2 '+
      (editor?'rounded-md bg-[#fffafb] px-2 -mx-2':'')}
      data-testid={'gate1-variable-'+key}>
      <div className="flex gap-2 items-center justify-between min-w-0">
        <div className="min-w-0 flex-1">
          <div className="flex gap-2 items-center flex-wrap">
            <p className="text-xs text-slate-500">{TITLE(key)}</p>
            {flagged&&<span className="text-[10px] rounded bg-amber-50 text-amber-900 px-1.5 py-0.5">{T('Check','Periksa')}</span>}
            {staged&&<span className="text-[10px] rounded bg-blue-50 text-blue-800 px-1.5 py-0.5">{T('Draft change','Perubahan draf')}</span>}
          </div>
          <p className={'text-sm leading-5 break-words '+(effective?'text-slate-900':'text-slate-400')}
            data-testid={'gate1-effective-'+key} title={effective||emptyLabel}>
            {effective?compact(effective,150):emptyLabel}
          </p>
          {(data[key]?.basis==='QA_OFFICER_ENRICHMENT'||(key==='relevance'&&detail.relevance_basis==='QA_OFFICER_OVERRIDE')||(key==='sentiment'&&detail.sentiment_basis==='QA_OFFICER_OVERRIDE'))&&
            <div className="text-[10px] text-slate-500">
              {T('Officer-adjusted','Disesuaikan petugas')} · {data[key]?.verification||T('QA override','Koreksi QA')}
              <p>{T('Original value','Nilai asli')}: {compact(display(key,original(key)),150)||T('Not provided','Tidak tersedia')}</p>
            </div>}
          {key==='potential_issue_categories'&&effective&&<p className="text-xs text-amber-900">
            {data[key]?.basis==='QA_OFFICER_ENRICHMENT'?T('Officer description — not a standardized issue category or legal finding.','Deskripsi petugas — bukan kategori baku atau temuan hukum.'):T('Preliminary signal — requires human verification; not a legal finding.','Sinyal awal — perlu verifikasi manusia; bukan temuan hukum.')}
          </p>}
          {key==='information_type'&&!effective&&infoSuggestion&&<span className="block text-[11px] text-slate-500">
            {T('Suggested from saved context','Saran dari konteks tersimpan')}: {infoLabel(infoSuggestion)}. {T('Preliminary; verify against original evidence before selecting.','Awal; periksa bukti asli sebelum memilih.')}
          </span>}
        </div>
        {editable&&<button type="button" className="intel-ghost text-xs shrink-0" disabled={busy||savingDraft}
          data-testid={'gate1-edit-'+key}
          onClick={()=>drawerKey?beginPanel(drawerKey):(editor?cancel():begin(key))}>
          {drawerKey?T('Edit','Ubah'):editor?T('Close','Tutup'):T('Edit','Ubah')}
        </button>}
      </div>
      {editor&&<div className="border-t border-rose-100 pt-2 space-y-2" data-testid="gate1-inline-editor">
        <div className="text-xs text-slate-600">
          {T('Original value','Nilai asli')}: <strong className="break-words">
            {present(original(key))?compact(display(key,original(key)),180):T('Not provided','Tidak tersedia')}</strong>
        </div>
        {OPTIONS[key]?<label className="block text-xs font-semibold">
          {T('Effective value','Nilai efektif')}
          <select value={draft} onChange={e=>{setDraft(e.target.value);setUnavailable(false)}}
            className={INPUT} data-testid="gate1-inline-value">
            <option value="">{T('Choose value','Pilih nilai')}</option>
            {OPTIONS[key].map(v=><option key={v} value={v}>{key==='information_type'?infoLabel(v):v.replaceAll('_',' ')}</option>)}
          </select>
        </label>:key==='incident_date'?
          <label className="block text-xs font-semibold">{T('Incident date','Tanggal kejadian')}
            <input type="date" className={INPUT} value={draft.slice(0,10)}
              onChange={e=>{setDraft(e.target.value);setUnavailable(false)}} data-testid="gate1-inline-value"/>
          </label>:
          <label className="block text-xs font-semibold">{T('Effective value','Nilai efektif')}
            <textarea rows={['potential_issue_categories','text_content','narrative'].includes(key)?3:2}
              className={INPUT} value={draft} disabled={unavailable} data-testid="gate1-inline-value"
              placeholder={T('Enter an evidence-supported value','Masukkan nilai berdasarkan bukti')}
              onChange={e=>{setDraft(e.target.value);setUnavailable(false)}}/>
          </label>}
        {!['relevance','sentiment'].includes(key)&&<details className="text-xs">
          <summary className="cursor-pointer">{T('Value unavailable?','Nilai tidak tersedia?')}</summary>
          <label className="flex items-center gap-2 mt-2">
            <input type="checkbox" checked={unavailable} onChange={e=>{setUnavailable(e.target.checked);if(e.target.checked)setDraft('')}}/>
            {T('Mark effective value unavailable','Tandai nilai tidak tersedia')}
          </label>
        </details>}
        {needsBasis&&<label className="block text-xs font-semibold">{T('Correction basis','Dasar koreksi')}
          <select value={basis} onChange={e=>setBasis(e.target.value)} className={INPUT}>
            {REASONS.filter(([id])=>needsJustification||!['CONTEXT_ERROR','OUTSIDE_SCOPE','FICTION_SATIRE','INSUFFICIENT_EVIDENCE'].includes(id)).map(([id,label])=><option key={id} value={id}>{label}</option>)}
          </select>
        </label>}
        {(needsJustification||(highImpact&&basis==='OTHER'))&&<>
          <label className="block text-xs font-semibold">{T('Officer justification (10+ characters)','Alasan petugas (10+ karakter)')}
            <textarea rows={2} className={INPUT} value={explanation} onChange={e=>setExplanation(e.target.value)}
              placeholder={T('Short reason (10+ characters)','Alasan singkat (10+ karakter)')}/>
          </label>
          {needsJustification&&<p className="text-[11px] text-slate-500">{T('Enter at least 10 characters to enable saving.','Masukkan minimal 10 karakter agar dapat menyimpan.')}</p>}
        </>}
        <details className="text-xs">
          <summary className="cursor-pointer">{T('Supporting reference (optional)','Referensi pendukung (opsional)')}</summary>
          <input type="url" className={INPUT} value={evidence} onChange={e=>setEvidence(e.target.value)} placeholder="https://..."/>
        </details>
        <div className="flex gap-2 flex-wrap">
          <button type="button" className="intel-ghost text-xs" disabled={!canSave} onClick={()=>save(false)}>{busy?T('Saving…','Menyimpan…'):T('Save value','Simpan nilai')}</button>
          {onNext&&<button type="button" className="intel-ghost text-xs" disabled={!canSave} onClick={()=>save(true)}>{T('Save & Next','Simpan & Berikutnya')}</button>}
          <button type="button" className="intel-ghost text-xs" disabled={busy} onClick={cancel}>{T('Cancel','Batal')}</button>
        </div>
      </div>}
    </div>;
  }
  function area(group){
    const values=group.keys.map(k=>display(k,current(k))).filter(Boolean);
    const summary=values.length?compact(values.join(' · '),130):
      T('No applicable value recorded','Belum ada nilai yang relevan');
    const editable=group.keys.some(key=>canEdit(key));
    const staged=group.keys.some(key=>Boolean(pendingDraft[key]));
    return <div key={group.id} className="border-b border-slate-100 py-2.5" data-testid={'gate1-area-'+group.id}>
      <div className="w-full text-left flex justify-between items-center gap-2">
        <button type="button" className="min-w-0 flex-1 text-left" disabled={!editable}
          onClick={()=>editable?beginPanel(group.id):setOpenArea(group.id)}>
          <span className="block text-xs text-slate-500">{T(group.label,group.indo)}</span>
          <span className={'block text-sm break-words '+(values.length?'text-slate-900':'text-slate-400')}>{summary}</span>
          {staged&&<span className="mt-1 inline-block text-[10px] rounded bg-blue-50 text-blue-800 px-1.5 py-0.5">{T('Draft change','Perubahan draf')}</span>}
        </button>
        <button type="button" className="shrink-0 text-xs text-[#801b24]" disabled={!editable}
          onClick={()=>beginPanel(group.id)}>{T('View / Edit','Lihat / Ubah')}</button>
      </div>
      {!editable&&openArea===group.id&&<div className="pl-3 mt-2 border-l-2 border-slate-100">{group.keys.map(key=>row(key,{readOnly:true}))}</div>}
    </div>;
  }

  if(String(campaignId)!=='9'||!detail?.qa_audit_only)return null;
  return <section className="space-y-2" data-testid="gate1-officer-values-v1880">
    <div className="flex items-center justify-between gap-2">
      <div>
        <h3 className="font-semibold text-base">{T('Intelligence Values','Nilai Intelijen')}</h3>
        <p className="text-xs text-slate-500">{T('Current values. Edit only when needed.','Nilai yang tersimpan. Ubah hanya jika diperlukan.')}</p>
      </div>
      <span className="text-[10px] rounded border border-amber-200 bg-amber-50 px-2 py-1 text-amber-900">QA only</span>
    </div>
    {error&&<p className="text-xs rounded bg-red-50 border border-red-200 p-2" role="alert">{error}</p>}
    {notice&&<p className="text-xs rounded bg-slate-50 border p-2" role="status">{notice}</p>}
    {!view?<p className="text-xs border rounded p-3" role="status">{error?T('Current values unavailable. Refresh to retry.','Nilai saat ini tidak tersedia. Muat ulang.'):T('Loading current values…','Memuat nilai…')}</p>:snapshotMismatch?<p role="alert" data-testid="gate1-snapshot-mismatch" className="text-xs border rounded p-3">{T('Review snapshot changed. Refresh the page before editing.','Cuplikan tinjauan berubah. Muat ulang halaman sebelum mengubah.')}</p>:<>
      {view.stale&&<p className="text-xs rounded border border-amber-200 bg-amber-50 p-2">{T('The source changed; refresh before editing.','Sumber berubah; muat ulang sebelum mengubah.')}</p>}
      {(view?.missing_review_tasks||[]).length>0&&<p className="text-xs text-amber-800" data-testid="gate1-contextual-hints">
        {T('Some source values may need checking. Empty fields do not automatically require completion.','Beberapa nilai mungkin perlu diperiksa. Bidang kosong tidak selalu wajib dilengkapi.')}</p>}
      <div className="rounded-lg border border-slate-200 px-3 py-1" data-testid="gate1-essential-values">
        {row('relevance')}
        {row('information_type')}
        {row('potential_issue_categories')}
        {PRIMARY.map(area)}
      </div>
      {(showSentiment||showChronology)&&<details className="rounded-lg border border-slate-200 p-3" data-testid="gate1-contextual-values">
        <summary className="text-sm font-medium cursor-pointer">{T('Additional relevant context','Konteks terkait lainnya')}</summary>
        <div className="pt-2">{showSentiment&&row('sentiment')}{showChronology&&row('incident_chronology')}</div>
      </details>}
      <details className="rounded-lg border border-slate-200 p-3" data-testid="gate1-source-evidence">
        <summary className="text-sm font-medium cursor-pointer">{T('Source evidence & original data','Bukti sumber & data asli')}</summary>
        <div className="pt-2 space-y-2">
          <p className="text-xs text-slate-500">{T('Provider values are read-only by default. Original evidence is preserved.',
            'Nilai penyedia hanya-baca secara bawaan. Bukti asli tetap tersimpan.')}</p>
          {SOURCE_SUMMARY.map(k=>row(k,{readOnly:!adminOverride&&!canCompleteImportantSource(k)}))}
          <details className="border-t border-slate-100 pt-2 text-xs" data-testid="gate1-provider-metadata">
            <summary className="cursor-pointer">{T('Other source & technical metadata','Metadata sumber dan teknis lainnya')}</summary>
            <div className="pt-2 space-y-2">
              <input className={INPUT} value={search} onChange={e=>setSearch(e.target.value)}
                data-testid="gate1-all-values-search" placeholder={T('Search source fields','Cari bidang sumber')}/>
              {filteredSourceKeys.filter(k=>!SOURCE_SUMMARY.includes(k)).map(k=>row(k,{readOnly:!adminOverride&&!canCompleteImportantSource(k)}))}
              {filteredSourceKeys.filter(k=>!SOURCE_SUMMARY.includes(k)).length===0&&
                <p className="text-slate-500">{T('No matching fields','Tidak ada bidang yang cocok')}</p>}
            </div>
          </details>
          {view.can_correct_source&&<details className="text-xs border-t border-slate-100 pt-2" data-testid="gate1-authorized-overrides">
            <summary className="cursor-pointer">{T('Authorized source / technical correction','Koreksi sumber / teknis berwenang')}</summary>
            <p className="text-slate-500 pt-2">{T('Only correct a verified mismatch. Every exception is audited.','Hanya perbaiki kesalahan yang terverifikasi. Semua pengecualian diaudit.')}</p>
            <label className="flex gap-2 items-center mt-2">
              <input type="checkbox" checked={adminOverride} onChange={e=>{setAdminOverride(e.target.checked);cancel()}}/>
              {T('Enable authorized exception editing','Aktifkan koreksi pengecualian berwenang')}
            </label>
            {adminOverride&&<p className="text-amber-800 pt-2">{T('Source and technical fields now offer Edit. Independent review still applies.','Bidang sumber dan teknis dapat diubah. Pemeriksaan independen tetap berlaku.')}</p>}
          </details>}
          {view.can_report_data_error&&<details className="text-xs border-t border-slate-100 pt-2" data-testid="gate1-data-error-report">
            <summary className="cursor-pointer">{T('Report incorrect provider or technical data','Laporkan data sumber atau teknis yang salah')}</summary>
            <label className="block mt-2">{T('Field','Bidang')}
              <select className={INPUT} value={reportField} onChange={e=>setReportField(e.target.value)}>
                <option value="">{T('Choose field','Pilih bidang')}</option>
                {[...(view.source_exception_fields||[]),...(view.technical_read_only_fields||[])].map(k=>
                  <option key={k} value={k}>{TITLE(k)}</option>)}
              </select>
            </label>
            <textarea className={INPUT} rows={2} value={reportNote} onChange={e=>setReportNote(e.target.value)}
              placeholder={T('Optional context','Keterangan opsional')}/>
            <button type="button" className="intel-ghost text-xs mt-2" onClick={report}
              disabled={busy||!reportField}>{T('Record data issue','Catat masalah')}</button>
          </details>}
        </div>
      </details>
      {view.secondary_review_required&&view.secondary_review?.status==='PENDING'&&
        <details className="rounded-lg border border-amber-200 p-3" data-testid="gate1-secondary-review">
          <summary className="cursor-pointer text-sm font-medium">
            {T('Independent review required','Pemeriksaan independen diperlukan')}
          </summary>
          <p className="text-xs text-slate-600 mt-2">
            {T('An authorized second officer must review the current set of significant changes. Original data remains protected.',
              'Petugas kedua yang berwenang perlu meninjau perubahan penting. Data asli terlindungi.')}
          </p>
          {view.can_secondary_review&&<div className="space-y-2 pt-2">
            <textarea rows={2} className={INPUT} value={reviewerNote}
              onChange={e=>setReviewerNote(e.target.value)}
              placeholder={T('Independent review basis (10+ characters)','Dasar pemeriksaan independen (10+ karakter)')}/>
            <div className="flex gap-2 flex-wrap">
              <button type="button" className="intel-ghost text-xs" disabled={busy||reviewerNote.trim().length<10}
                onClick={()=>secondary('APPROVED')}>{T('Approve change','Setujui perubahan')}</button>
              <button type="button" className="intel-ghost text-xs" disabled={busy||reviewerNote.trim().length<10}
                onClick={()=>secondary('REJECTED')}>{T('Reject change','Tolak perubahan')}</button>
            </div>
          </div>}
        </details>}
      <details className="rounded-lg border border-slate-200 p-3" data-testid="gate1-variable-audit-history">
        <summary className="cursor-pointer text-sm font-medium">{T('Value changes & audit history',
          'Perubahan nilai & riwayat audit')}</summary>
        <div className="pt-2 space-y-2 text-xs">
          <p>{T('Original provider and AI data are retained. These corrections are QA-only effective values.',
            'Data asli penyedia dan AI tetap tersimpan. Koreksi ini hanya untuk nilai efektif QA.')}</p>
          {view.secondary_review_required&&<p>
            {T('Independent check','Pemeriksaan independen')}: <strong>{view.secondary_review?.status||'PENDING'}</strong>
            {view.secondary_review?.reviewer_id?' · '+T('Reviewer','Pemeriksa')+' '+view.secondary_review.reviewer_id:''}
          </p>}
          {(view.history||[]).slice(0,20).map(h=><div key={h.revision} className="border-t pt-2 space-y-1 break-words">
            <p><strong>#{h.revision}</strong> · {T('Officer','Petugas')} {h.actor_id} · {h.at}
              {h.stale?' · '+T('Older source version','Versi sumber lama'):''}</p>
            {(h.fields||[]).map((x,i)=><div key={i}>
              <strong>{TITLE(x.field)}</strong>
              <p className="text-slate-600">{T('Previous','Sebelumnya')}: {compact(display(x.field,x.previous||''),180)||'—'}</p>
              <p>{T('New value','Nilai baru')}: {compact(display(x.field,x.value||''),180)||T('Unavailable','Tidak tersedia')}</p>
              {x.correction_basis&&<p className="text-slate-500">{T('Correction basis','Dasar koreksi')}: {basisLabel(x.correction_basis)}</p>}
              {x.field_reason&&<p className="text-slate-500">{T('Officer note','Catatan petugas')}: {x.field_reason}</p>}
              {x.verification&&<span className="text-slate-500">{x.verification}</span>}
            </div>)}
            {h.reason&&<p className="text-slate-500">{T('Basis','Dasar')}: {h.reason}</p>}
          </div>)}
          {!(view.history||[]).length&&<p>{T('No field changes yet','Belum ada perubahan bidang')}</p>}
          <div className="border-t pt-2 space-y-2" data-testid="gate1-label-audit-history">
            <h5 className="font-semibold">{T('Election relevance & sentiment corrections','Koreksi relevansi pemilu & sentimen')}</h5>
            <button type="button" className="intel-ghost text-xs" disabled={historyBusy} onClick={onLoadHistory}>{historyBusy?T('Loading history…','Memuat riwayat…'):T('Load label correction history','Muat riwayat koreksi label')}</button>
            {labelHistory&&<>
              {['relevance','sentiment'].map(key=><div key={key} className="space-y-1"><strong>{TITLE(key)}</strong>
                {(labelHistory[key+'_history']||[]).filter(x=>x.model_version==='QA_AUDIT_ONLY').map(x=><p key={x.revision} className="break-words">#{x.revision} · {x.previous_value??'—'} → {x.value} · {T('Officer','Petugas')} {x.reviewer_id} · {x.created_at} · {x.reason||''}</p>)}
                {!(labelHistory[key+'_history']||[]).some(x=>x.model_version==='QA_AUDIT_ONLY')&&<p>{T('No QA label corrections returned','Tidak ada koreksi label QA')}</p>}
              </div>)}
              <p>{T('History is limited; original AI versions are retained separately.','Riwayat terbatas; versi AI asli disimpan terpisah.')}</p>
            </>}
          </div>
        </div>
      </details>
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-3" data-testid="gate1-page-draft-actions">
        <div className="text-xs text-slate-500">
          {pendingCount>0?T(pendingCount+' field changes staged. Save to persist them.',''+pendingCount+' perubahan bidang disiapkan. Simpan untuk menerapkannya.'):
            T('No unsaved field changes.','Tidak ada perubahan bidang yang belum disimpan.')}
        </div>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className="intel-ghost text-xs disabled:opacity-60 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:border-slate-200"
            disabled={!pendingCount||savingDraft||!canEditBase} onClick={()=>saveStaged(false)}
            data-testid="gate1-save-draft">{savingDraft?T('Saving…','Menyimpan…'):T('Save Draft','Simpan Draf')}</button>
          <button type="button" className="rounded-lg bg-[#801b24] px-4 py-2 text-xs font-semibold text-white disabled:opacity-60 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:border-slate-200"
            disabled={!pendingCount||savingDraft||!canEditBase} onClick={()=>saveStaged(true)}
            data-testid="gate1-save-and-next">{T('Save & Next','Simpan & Berikutnya')}</button>
        </div>
      </div>
      {!canEditBase&&<p className="text-xs text-slate-600">{detail?.reason_if_not_actionable||
        T('Read-only review; field editing is not enabled for this record.','Tampilan hanya-baca; edit bidang tidak diaktifkan.')}</p>}
    </>}
    <Gate1RightDrawer open={Boolean(drawerPanel)} title={T(drawerTitle,drawerTitle)}
      description={drawerPanel==='relevance'?'':T('Review the current value, compare it with the preserved original, then stage your correction.','Periksa nilai saat ini, bandingkan dengan nilai asli yang dipertahankan, lalu siapkan koreksi.')}
      widthClass={['relevance','information_type','jurisdiction','narrative','evidence'].includes(drawerPanel)?'max-w-[600px]':'max-w-[620px]'}
      onClose={closeDrawer} onSave={stagePanel}
      saveDisabled={!drawerDraft||!canEditBase||
        (drawerPanel==='relevance'&&(!OPTIONS.relevance.includes(String(drawerDraft.values.relevance||''))||
          !drawerDraft.basis||String(drawerDraft.justification||'').trim().length<10||
          !urlOkay(drawerDraft.supportingReference||'')))||
        (drawerPanel==='information_type'&&(!INFO_TYPES.some(item=>item[0]===String(drawerDraft.values.information_type||''))||
          !drawerDraft.basis||String(drawerDraft.auditNote||'').trim().length<10||
          !urlOkay(drawerDraft.supportingReference||'')))}
      saveLabel={T('OK','OK')}>
      {drawerDraft&&<div className="space-y-4 text-sm">
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2"
          data-testid="gate1-relevance-case-content">
          <p className="text-xs font-semibold text-slate-700">{['relevance','information_type','jurisdiction','narrative','evidence'].includes(drawerPanel)?T('Case content','Konten kasus'):T('Case','Kasus')}</p>
          <p className="text-sm font-semibold leading-5 text-slate-900 whitespace-pre-wrap break-words">
            {compact(String(detail?.text_content||''),['relevance','information_type','jurisdiction','narrative','evidence'].includes(drawerPanel)?520:220)||T('No source excerpt available.','Cuplikan sumber tidak tersedia.')}
          </p>
          {['relevance','information_type','jurisdiction','narrative','evidence'].includes(drawerPanel)&&detail?.canonical_url&&<a
            className="inline-flex max-w-full items-center gap-1 break-all text-[11px] font-semibold text-[#801b24] underline"
            href={detail.canonical_url} target="_blank" rel="noopener noreferrer" data-testid="gate1-relevance-source-link">
            {detail.canonical_url}<span aria-hidden="true">↗</span>
          </a>}
        </div>
        {drawerPanel==='relevance'&&<>
          <section className="space-y-2" data-testid="gate1-relevance-current-value">
            <h3 className="text-sm font-semibold text-slate-900">{T('Current value','Nilai saat ini')}</h3>
            <div className="rounded-lg bg-slate-100 px-4 py-3">
              <p className="text-sm font-bold text-slate-900">{display('relevance',current('relevance'))||'UNASSESSED'}</p>
            </div>
            <div className="flex items-center gap-2 text-xs text-blue-800" data-testid="gate1-relevance-original-value">
              <span aria-hidden="true">ⓘ</span>
              <span>{T('Original value','Nilai asli')}: <strong>{display('relevance',original('relevance'))||T('Not provided','Tidak tersedia')}</strong></span>
            </div>
          </section>
          <label className="block text-xs font-semibold" htmlFor="gate1-relevance-effective">
            {T('Effective value *','Nilai efektif *')}
            <select id="gate1-relevance-effective" className={INPUT} value={drawerDraft.values.relevance||''}
              data-testid="gate1-relevance-effective-value"
              onChange={e=>changeDrawer('values',{...drawerDraft.values,relevance:e.target.value})}>
              <option value="">{T('Select effective value','Pilih nilai efektif')}</option>
              {OPTIONS.relevance.map(value=><option key={value} value={value}>
                {T(({RELEVANT:'Relevant',HIGHLY_RELEVANT:'Highly relevant',UNCERTAIN:'Uncertain',IRRELEVANT:'Irrelevant'})[value],value.replaceAll('_',' '))}
              </option>)}
            </select>
          </label>
          <label className="block text-xs font-semibold" htmlFor="gate1-relevance-correction-basis">
            {T('Correction basis *','Dasar koreksi *')}
            <select id="gate1-relevance-correction-basis" className={INPUT} value={drawerDraft.basis}
              data-testid="gate1-relevance-correction-basis"
              onChange={e=>changeDrawer('basis',e.target.value)}>
              {REASONS.map(([id,label])=><option key={id} value={id}>{T(label,({
                SOURCE_MISMATCH:'Sumber berbeda dari nilai tersimpan',
                WRONG_ATTRIBUTION:'Identitas atau wilayah tidak tepat',
                MISSING_CONTEXT:'Informasi kurang atau tidak lengkap',
                CONTEXT_ERROR:'Interpretasi konteks tidak tepat',
                OUTSIDE_SCOPE:'Kemungkinan di luar lingkup pengawasan pemilu',
                FICTION_SATIRE:'Konteks fiksi atau satire',
                INSUFFICIENT_EVIDENCE:'Bukti pendukung tidak memadai',
                OTHER:'Lainnya (jelaskan)',
              })[id])}</option>)}
            </select>
          </label>
          <label className="block text-xs font-semibold" htmlFor="gate1-officer-justification">
            {T('Justification *','Justifikasi *')}
            <span className="mt-1 block font-normal text-slate-500">{T('Short reason','Alasan singkat')}</span>
            <textarea id="gate1-officer-justification" className={INPUT} rows={3} maxLength={600}
              value={drawerDraft.justification} data-testid="gate1-officer-justification"
              onChange={e=>changeDrawer('justification',e.target.value)}
              placeholder={T('Enter justification for the change...','Masukkan alasan perubahan...')}/>
          </label>
          <div className="flex items-center justify-between gap-2 text-[11px] text-slate-500">
            <p id="gate1-officer-justification-help" data-testid="gate1-officer-justification-help">
              {T('Required: at least 10 characters.','Wajib: minimal 10 karakter.')}
            </p>
            <span>{String(drawerDraft.justification||'').trim().length}/600</span>
          </div>
        </>}
        {drawerPanel==='information_type'&&<>
          <section className="space-y-2" data-testid="gate1-information-type-current-value">
            <h3 className="text-sm font-semibold text-slate-900">{T('Current value','Nilai saat ini')}</h3>
            <div className="rounded-lg bg-slate-100 px-4 py-3">
              <p className="text-sm font-bold text-slate-900">{display('information_type',current('information_type'))||T('Not classified','Belum diklasifikasikan')}</p>
            </div>
            <div className="flex items-center gap-2 text-xs text-blue-800">
              <span aria-hidden="true">ⓘ</span>
              <span>{T('Original value','Nilai asli')}: <strong>{display('information_type',original('information_type'))||T('Not provided','Tidak tersedia')}</strong></span>
            </div>
          </section>
          <label className="block text-xs font-semibold" htmlFor="gate1-information-type-effective">
            {T('Effective value *','Nilai efektif *')}
            <select id="gate1-information-type-effective" className={INPUT} value={drawerDraft.values.information_type||''}
              data-testid="gate1-information-type-effective-value"
              onChange={e=>changeDrawer('values',{...drawerDraft.values,information_type:e.target.value})}>
              <option value="">{T('Select information type','Pilih jenis informasi')}</option>
              {INFO_TYPES.map(([value,label])=><option key={value} value={value}>{label}</option>)}
            </select>
          </label>
          <label className="block text-xs font-semibold" htmlFor="gate1-information-type-correction-basis">
            {T('Correction basis *','Dasar koreksi *')}
            <select id="gate1-information-type-correction-basis" className={INPUT} value={drawerDraft.basis}
              data-testid="gate1-information-type-correction-basis"
              onChange={e=>changeDrawer('basis',e.target.value)}>
              {REASONS.map(([id,label])=><option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <label className="block text-xs font-semibold" htmlFor="gate1-information-type-audit-note">
            {T('Audit note *','Catatan audit *')}
            <span className="mt-1 block font-normal text-slate-500">{T('Short reason (minimum 10 characters)','Alasan singkat (minimal 10 karakter)')}</span>
            <textarea id="gate1-information-type-audit-note" className={INPUT} rows={3} maxLength={600}
              value={drawerDraft.auditNote} data-testid="gate1-information-type-audit-note"
              onChange={e=>changeDrawer('auditNote',e.target.value)}
              placeholder={T('Explain why the information type is being changed.','Jelaskan alasan perubahan jenis informasi...')}/>
            <span className="mt-1 block text-right text-[11px] font-normal text-slate-500">{String(drawerDraft.auditNote||'').trim().length}/600</span>
          </label>
        </>}
        {drawerPanel==='potential_issue'&&<>
          <label className="block text-xs font-semibold">{T('Current value · Effective value','Nilai saat ini · Nilai efektif')}
            <textarea className={INPUT} rows={3} value={pretty(drawerDraft.values.potential_issue_categories)}
              onChange={e=>changeDrawer('values',{...drawerDraft.values,potential_issue_categories:e.target.value})}
              placeholder={T('Enter an evidence-supported issue description.','Masukkan uraian isu berdasarkan bukti.')}/>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('potential_issue_categories',original('potential_issue_categories'))||T('Not provided','Tidak tersedia')}</p>
          <p className="text-xs text-amber-800">{T('A reported issue is not a proven electoral violation.','Isu yang dilaporkan bukan pelanggaran pemilu yang terbukti.')}</p>
          {(String(original('potential_issue_categories')).startsWith('[')||String(original('potential_issue_categories')).startsWith('{'))&&
            <details className="text-xs" data-testid="gate1-raw-original">
              <summary className="cursor-pointer">{T('Full original value','Nilai asli lengkap')}</summary>
              <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-all">{original('potential_issue_categories')}</pre>
            </details>}
          <label className="block text-xs font-semibold">{T('Correction basis*','Dasar koreksi*')}
            <select className={INPUT} value={drawerDraft.basis} onChange={e=>changeDrawer('basis',e.target.value)}>
              {REASONS.map(([id,label])=><option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          {drawerDraft.basis==='OTHER'&&<label className="block text-xs font-semibold">{T('Explanation for Other* (10+ characters)','Penjelasan Lainnya* (minimal 10 karakter)')}
            <textarea className={INPUT} rows={2} value={drawerDraft.otherExplanation} onChange={e=>changeDrawer('otherExplanation',e.target.value)}/>
          </label>}
        </>}
        {drawerPanel==='actors'&&<>
          {['candidate_names','political_parties','organizations'].map(key=><section key={key} className="rounded-lg border border-slate-200 p-3 space-y-3">
            <div>
              <h3 className="text-sm font-semibold">{TITLE(key)}</h3>
              <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display(key,original(key))||T('Not provided','Tidak tersedia')}</p>
            </div>
            {(drawerDraft.partyGroups[key]||[]).map((item,index)=><div key={index} className="rounded-md bg-slate-50 p-2 space-y-2">
              <label className="block text-xs font-semibold">{T('Name*','Nama*')}
                <input className={INPUT} value={item.name} onChange={e=>updateParty(key,index,'name',e.target.value)}/>
              </label>
              <label className="block text-xs font-semibold">{T('Role / type*','Peran / jenis*')}
                <input className={INPUT} value={item.role} onChange={e=>updateParty(key,index,'role',e.target.value)} placeholder={T('e.g. mentioned person, party, organization','mis. orang yang disebut, partai, organisasi')}/>
              </label>
              <label className="block text-xs font-semibold">{T('Notes (optional)','Catatan (opsional)')}
                <textarea className={INPUT} rows={2} value={item.notes} onChange={e=>updateParty(key,index,'notes',e.target.value)}/>
              </label>
              <button type="button" className="text-xs text-[#801b24] underline" onClick={()=>removeParty(key,index)}>{T('Remove entry','Hapus entri')}</button>
            </div>)}
            <button type="button" className="intel-ghost text-xs" onClick={()=>addParty(key)}>{T('Add entry','Tambah entri')}</button>
          </section>)}
          <p className="text-[11px] text-slate-500">{T('A person mentioned in a source is not automatically a candidate, accused party, or confirmed participant.','Orang yang disebut dalam sumber tidak otomatis merupakan kandidat, pihak terduga, atau peserta yang terkonfirmasi.')}</p>
          <details className="rounded-lg border border-slate-200 p-3">
            <summary className="cursor-pointer text-xs font-semibold">{T('Correction details','Detail koreksi')}</summary>
            <label className="mt-2 block text-xs font-semibold">{T('Correction basis*','Dasar koreksi*')}
              <select className={INPUT} value={drawerDraft.basis} onChange={e=>changeDrawer('basis',e.target.value)}>
                {REASONS.map(([id,label])=><option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            {drawerDraft.basis==='OTHER'&&<textarea className={INPUT} rows={2} value={drawerDraft.otherExplanation}
              onChange={e=>changeDrawer('otherExplanation',e.target.value)} placeholder={T('Explain Other (10+ characters)','Jelaskan Lainnya (minimal 10 karakter)')}/>}
          </details>
        </>}
        {drawerPanel==='jurisdiction'&&<>
          <section className="rounded-lg border border-slate-200 p-3 space-y-2">
            <h3 className="text-sm font-semibold">{T('Incident location','Lokasi kejadian')}</h3>
            <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('incident_jurisdiction',original('incident_jurisdiction'))||T('Not provided','Tidak tersedia')}</p>
            {[
              ['country','Country'],['province','Province / state'],['regency_city','Regency / city'],
              ['district','District / area'],['specific_location','Specific location'],
            ].map(([key,label])=><label key={key} className="block text-xs font-semibold">{T(label,label)}
              <input className={INPUT} value={drawerDraft.location[key]||''}
                onChange={e=>changeDrawer('location',{...drawerDraft.location,[key]:e.target.value})}/>
            </label>)}
            <label className="block text-xs font-semibold">{T('Location notes','Catatan lokasi')}
              <textarea className={INPUT} rows={2} value={drawerDraft.location.notes}
                onChange={e=>changeDrawer('location',{...drawerDraft.location,notes:e.target.value})}/>
            </label>
          </section>
          <label className="block text-xs font-semibold">{T('Additional geographic context','Konteks geografis tambahan')}
            <textarea className={INPUT} rows={2} value={drawerDraft.geographicContext}
              onChange={e=>changeDrawer('geographicContext',e.target.value)}/>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('geographic_context',original('geographic_context'))||T('Not provided','Tidak tersedia')}</p>
          <p className="text-xs text-amber-800">{T('Use the location of the alleged event, not the social account or author profile location.','Gunakan lokasi peristiwa yang diduga, bukan lokasi akun media sosial atau profil penulis.')}</p>
          <details className="rounded-lg border border-slate-200 p-3">
            <summary className="cursor-pointer text-xs font-semibold">{T('Correction details','Detail koreksi')}</summary>
            <label className="mt-2 block text-xs font-semibold">{T('Correction basis*','Dasar koreksi*')}
              <select className={INPUT} value={drawerDraft.basis} onChange={e=>changeDrawer('basis',e.target.value)}>
                {REASONS.map(([id,label])=><option key={id} value={id}>{label}</option>)}
              </select>
            </label>
            {drawerDraft.basis==='OTHER'&&<textarea className={INPUT} rows={2} value={drawerDraft.otherExplanation}
              onChange={e=>changeDrawer('otherExplanation',e.target.value)} placeholder={T('Explain Other (10+ characters)','Jelaskan Lainnya (minimal 10 karakter)')}/>}
          </details>
        </>}
        {drawerPanel==='narrative'&&<>
          <label className="block text-xs font-semibold">{T('Main issue*','Isu utama*')}
            <input className={INPUT} value={drawerDraft.mainIssue} onChange={e=>changeDrawer('mainIssue',e.target.value)}
              placeholder={T('Enter the main issue supported by the source','Masukkan isu utama yang didukung sumber')}/>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('topic_labels',original('topic_labels'))||T('Not provided','Tidak tersedia')}</p>
          <label className="block text-xs font-semibold">{T('Narrative*','Narasi*')}
            <textarea className={INPUT} rows={4} value={drawerDraft.narrative} onChange={e=>changeDrawer('narrative',e.target.value)}
              placeholder={T('Summarize the main issue using the available evidence.','Ringkas isu utama berdasarkan bukti yang tersedia.')}/>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('narrative',original('narrative'))||T('Not provided','Tidak tersedia')}</p>
          <div className="space-y-2">
            <label className="block text-xs font-semibold">{T('Public concerns*','Kekhawatiran publik*')}
              <textarea className={INPUT} rows={3} value={drawerDraft.publicConcern} disabled={drawerDraft.noPublicConcern}
                onChange={e=>changeDrawer('publicConcern',e.target.value)}
                placeholder={T('Describe the public concern reflected in the source.','Jelaskan kekhawatiran publik yang tercermin dalam sumber.')}/>
            </label>
            <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('public_concerns',original('public_concerns'))||T('Not provided','Tidak tersedia')}</p>
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={drawerDraft.noPublicConcern}
                onChange={e=>changeDrawer('noPublicConcern',e.target.checked)}/>
              {T('No specific public concern identified','Tidak ada kekhawatiran publik khusus yang teridentifikasi')}
            </label>
          </div>
        </>}
        {drawerPanel==='evidence'&&<>
          <label className="block text-xs font-semibold">{T('Evidence quality*','Kualitas bukti*')}
            <select className={INPUT} value={drawerDraft.evidenceQuality||''}
              onChange={e=>changeDrawer('evidenceQuality',e.target.value)}>
              <option value="">{T('Choose value','Pilih nilai')}</option>
              {OPTIONS.evidence_quality.map(value=><option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('evidence_quality',original('evidence_quality'))||T('Not provided','Tidak tersedia')}</p>
          <label className="block text-xs font-semibold">{T('Verification status','Status verifikasi')}
            <select className={INPUT} value={drawerDraft.verification}
              onChange={e=>changeDrawer('verification',e.target.value)}>
              <option value="UNVERIFIED">UNVERIFIED</option>
              <option value="OFFICER_SUPPLIED">OFFICER_SUPPLIED</option>
              <option value="SOURCE_CONFIRMED">SOURCE_CONFIRMED</option>
            </select>
          </label>
          <label className="block text-xs font-semibold">{T('Verification notes','Catatan verifikasi')}
            <textarea className={INPUT} rows={3} value={drawerDraft.verificationGaps}
              onChange={e=>changeDrawer('verificationGaps',e.target.value)}/>
          </label>
          <p className="text-[11px] text-slate-500">{T('Original value','Nilai asli')}: {display('verification_gaps',original('verification_gaps'))||T('Not provided','Tidak tersedia')}</p>
          <p className="text-[11px] text-slate-500">{T('Source completeness is a read-only indicator derived from the original source data.','Kelengkapan sumber adalah indikator hanya-baca yang dihitung dari data sumber asli.')}</p>
        </>}
        {['relevance','information_type','potential_issue','actors','jurisdiction','evidence'].includes(drawerPanel)&&<label className="block text-xs font-semibold" htmlFor="gate1-supporting-reference">
          {T('Supporting reference (optional)','Referensi pendukung (opsional)')}
          <input id="gate1-supporting-reference" type="url" className={INPUT} value={drawerDraft.supportingReference}
            data-testid="gate1-relevance-supporting-reference"
            onChange={e=>changeDrawer('supportingReference',e.target.value)} placeholder="https://..."/>
          {drawerPanel==='relevance'&&<p className="mt-1 text-[11px] font-normal text-slate-500">
            {T('Add a public source that supports the corrected relevance, if available.','Tambahkan sumber publik yang mendukung koreksi relevansi, jika tersedia.')}
          </p>}
        </label>}
        {error&&<p role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{error}</p>}
        <p className="flex gap-2 rounded-lg border border-amber-100 bg-amber-50 p-3 text-xs leading-5 text-slate-700">
          <span className="shrink-0" aria-hidden="true">ⓘ</span>
          <span>{T('Changes in this panel are staged. Use Save Draft or Save & Next on the main screen to save the overall record.',
            'Perubahan pada panel ini disiapkan terlebih dahulu. Gunakan Simpan Draf atau Simpan & Berikutnya pada halaman utama untuk menyimpan seluruh catatan.')}</span>
        </p>
      </div>}
    </Gate1RightDrawer>
  </section>;
}
