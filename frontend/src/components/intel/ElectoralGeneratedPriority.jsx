import {useEffect,useState} from 'react';
import {Link,useOutletContext} from 'react-router-dom';
import IntelligenceAssignmentPanel from './IntelligenceAssignmentPanel';
import {CASE_STAGES,caseDeskRequest,exactOriginMatch,priorityOrigin,priorityReference,DESK_LINKS_CHANGED} from '@/lib/caseDesk.mjs';
import {FileSearch,ChevronRight,MapPin,ClipboardList,ChevronDown,X} from 'lucide-react';
import {Popover,PopoverTrigger,PopoverContent} from '@/components/ui/popover';
import {groupTitle} from './CommandCentreLive';
import {topicLabel} from '@/lib/bawasluFeedback.mjs';
import ReputationPriorityProgress,{ExpectedActionCoverage} from './ReputationPriorityProgress';
import {electoralIssueTopicLabel} from '@/lib/electoralIssueTopics.mjs';

const panel='rounded-[10px] border-2 border-[#b9c4ce] bg-white min-w-0';
const secondary='inline-flex items-center justify-center gap-2 rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-slate-50';
const primary='inline-flex items-center justify-center gap-2 rounded-[7px] bg-[#801b24] px-3 py-2 text-sm font-semibold text-white hover:bg-[#a52a2f]';

function RecommendedActionsPopover({actions,language}){
 const [open,setOpen]=useState(false);
 const T=(en,id)=>language==='id'?id:en;
 const label=T('Recommended Actions','Rekomendasi Tindakan');
 return <Popover open={open} onOpenChange={setOpen}>
   <PopoverTrigger asChild>
    <button type="button" className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-[#eadad7] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#922b28] hover:bg-[#fdf6f4] focus-visible:ring-2 focus-visible:ring-[#a52a2f]">
     <ClipboardList size={15} aria-hidden="true" className="shrink-0"/><span className="text-left">{label}</span><ChevronDown size={14} aria-hidden="true" className={'shrink-0 transition-transform '+(open?'rotate-180':'')}/>
    </button>
   </PopoverTrigger>
   <PopoverContent align="end" sideOffset={8} collisionPadding={12} aria-label={label} className="w-[calc(100vw_-_1.5rem)] max-w-sm max-h-[min(70vh,var(--radix-popover-content-available-height))] overflow-y-auto rounded-xl border-[1.5px] border-[#c1cbd4] bg-white p-0 shadow-lg">
    <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b-[1.5px] border-[#c1cbd4] bg-[#faf5f4] px-4 py-3">
     <h5 className="flex items-center gap-2 text-sm font-semibold text-[#801b24]"><ClipboardList size={17} aria-hidden="true" className="shrink-0"/>{label}</h5>
     <button type="button" onClick={()=>setOpen(false)} aria-label={T('Close recommended actions','Tutup rekomendasi tindakan')} className="shrink-0 rounded-md p-1 text-slate-600 hover:bg-[#f0e3e1] focus-visible:ring-2 focus-visible:ring-[#a52a2f]"><X size={17}/></button>
    </div>
    <ol className="list-none divide-y divide-[#c1cbd4] px-4 py-1">
     {actions.map((a,i)=><li key={i} className="flex items-start gap-3 py-3">
      <span aria-hidden="true" className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#f8eae7] text-xs font-bold text-[#922b28]">{i+1}</span>
      <p className="min-w-0 break-words text-sm leading-relaxed text-slate-700">{a[language]}</p>
     </li>)}
    </ol>
   </PopoverContent>
 </Popover>;
}

function Metadata({card,evidence,language,priority,perspective}){
 const T=(en,id)=>language==='id'?id:en;
 const rows=card.evidence_ids.map(k=>evidence[k]).filter(Boolean);
 if(perspective==='reputation'){
  const offices=[...new Set(rows.flatMap(r=>(r.office_references||[]).map(o=>o.label)))];
  const categories=[...new Set(rows.flatMap(r=>Object.keys(r.institutional_topics||{}).map(k=>topicLabel(k,language))))];
  const reviewed=rows.filter(r=>r.reviewed).length;
  const requiresReview=rows.some(r=>r.source_stage==='AI_REVIEW_REQUIRED'&&!r.reviewed);
  const aiAssessed=rows.some(r=>!r.reviewed);
  const locationHint=offices.length?T('Offices referenced by sources; responsibility is not verified.','Kantor dirujuk oleh sumber; tanggung jawab belum terverifikasi.'):undefined;
  const assessmentHint=requiresReview?T('AI-assessed public perception. Human Review required.','Persepsi publik dinilai AI. Tinjauan petugas diperlukan.'):reviewed?T('Mixed officer-reviewed and AI-assessed feedback; not verified findings.','Gabungan masukan ditinjau petugas dan dinilai AI; bukan temuan terverifikasi.'):T('AI-assessed public perception; not a verified finding.','Persepsi publik dinilai AI; bukan temuan terverifikasi.');
  return <div className="mt-2 space-y-1.5 text-xs text-slate-600">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
     <p className="flex min-w-0 items-start gap-1.5" title={locationHint}><MapPin aria-hidden="true" size={15} className="mt-px shrink-0 text-[#a52a2f]"/><span className="break-words">{offices.length?offices.join(' · '):T('Location not established','Lokasi belum ditetapkan')}{locationHint&&<span className="sr-only"> — {locationHint}</span>}</span></p>
     {aiAssessed?<span title={assessmentHint} className="inline-flex shrink-0 items-center rounded-full bg-amber-50 px-2 py-1 font-semibold text-amber-800">{T('AI assessment','Penilaian AI')}</span>:reviewed>0&&<span className="inline-flex shrink-0 items-center rounded-full bg-[#e5f3ea] px-2 py-1 font-semibold text-[#17633b]">{T('Officer reviewed','Ditinjau petugas')}</span>}
    </div>
    {!!categories.length&&<p className="font-medium break-words">{categories.slice(0,3).join(' · ')}</p>}
  </div>;
 }
 const places=[...new Set(rows.filter(r=>r.province).map(r=>[r.city,r.province].filter(Boolean).join(', ')))];
 const mentions=[...new Set(rows.flatMap(r=>r.mentions||[]))];
 const aiPriority=rows.some(r=>r.source_stage==='AI_PRIORITY_REVIEW_REQUIRED');
 const categories=[...new Set(rows.flatMap(r=>r.correction_basis?[groupTitle({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:r.correction_basis},language)]:(r.topics||[])))];
 const sourceOnly=!places.length&&!(priority&&!aiPriority)&&mentions.length>0;
 const location=places.length?places.join(' · '):priority&&!aiPriority?T('Incident location undetermined','Lokasi kejadian belum ditentukan'):mentions.length?mentions.join(', '):T('Location not established','Lokasi belum ditetapkan');
 const locationHint=sourceOnly?T('Location mentioned by sources; not a verified jurisdiction.','Lokasi disebut oleh sumber; bukan yurisdiksi terverifikasi.'):undefined;
 return <div className="mt-2 space-y-1.5 text-xs text-slate-600">
  <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
   <p className="flex min-w-0 items-start gap-1.5" title={locationHint}><MapPin aria-hidden="true" size={15} className="mt-px shrink-0 text-[#a52a2f]"/><span className="break-words">{location}{sourceOnly&&<span className="sr-only"> — {locationHint}</span>}</span></p>
   {priority&&aiPriority&&<span title={T('AI-assessed signal. Human Review required before case preparation.','Sinyal dinilai AI. Tinjauan petugas diperlukan sebelum persiapan kasus.')} className="inline-flex shrink-0 items-center rounded-full bg-amber-50 px-2 py-1 font-semibold text-amber-800">{T('AI assessment','Penilaian AI')}</span>}
  </div>
  {!!categories.length&&<p className="font-medium break-words">{categories.slice(0,3).join(' · ')}</p>}
 </div>;
}

function Card({card,language,evidence,priority,onEvidence,onRelated,perspective,landscape,canPrepareAssignment=false,linkedCase,expectedCoverage}){
 const T=(en,id)=>language==='id'?id:en;
 return <article className={panel+' flex flex-col gap-3 p-4'+(priority?' self-start':'')} data-testid={perspective==='reputation'?'bawaslu-priority-card':priority?'electoral-priority-card':'electoral-fyi-card'}>
  <div className="flex flex-wrap items-center justify-between gap-2">
   <span className={'inline-block rounded-md px-2.5 py-1 text-xs font-bold '+(priority?'bg-[#fbe9df] text-[#a43717]':'bg-[#e5f3ea] text-[#17633b]')}>{priority?T('Priority','Prioritas'):T('For Your Information','Buat Diketahui')}</span>
   {priority&&linkedCase&&<span className="rounded-md border border-[#c1cbd4] bg-slate-50 px-2 py-1 text-xs font-semibold text-slate-700">{CASE_STAGES[linkedCase.stage]?.[language==='id'?1:0]||linkedCase.stage}</span>}
   {priority&&<RecommendedActionsPopover actions={card.actions} language={language}/>}
  </div>
  <div>
   <div className="flex items-start gap-2"><h3 className={priority?'text-lg md:text-xl font-bold leading-snug break-words flex-1 min-w-0':'text-base font-bold leading-snug break-words flex-1 min-w-0'}>{card.title[language]}</h3>
   </div>
   <Metadata card={card} evidence={evidence} language={language} priority={priority} perspective={perspective}/>
  </div>
  <div className="border-t-[1.5px] border-[#c1cbd4] pt-3 space-y-3">
   {priority&&<h4 className="font-semibold text-sm">{T('Intelligence','Intelijen')}</h4>}
   <p className="text-sm leading-relaxed break-words text-slate-800">{card.intelligence[language]}</p>
   {priority&&<div className="space-y-1.5 rounded-lg border-[1.5px] border-[#c1cbd4] bg-slate-50 p-3"><h4 className="font-semibold text-sm">{T('Why It Matters','Mengapa Penting')}</h4><p className="text-sm leading-relaxed break-words text-slate-700">{card.why[language]}</p></div>}
  </div>
  {priority&&perspective==='reputation'&&<ReputationPriorityProgress card={card} landscape={landscape} evidence={evidence} language={language}/>}
  {priority&&perspective!=='reputation'&&<ExpectedActionCoverage card={card} coverage={expectedCoverage} language={language} topicName={key=>electoralIssueTopicLabel(key,language)} issueTopic/>}
  <div className={'mt-auto gap-2 pt-3 border-t-[1.5px] border-[#c1cbd4] '+(priority&&(canPrepareAssignment||linkedCase)?'grid grid-cols-1 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]':'flex flex-col')}>
   <button type="button" className={secondary+' min-w-0'} onClick={()=>onEvidence(card)}><FileSearch size={16} className="shrink-0"/><span>{T('View Evidence','Lihat Bukti')}</span><ChevronRight size={15} className="shrink-0"/></button>
   {priority&&linkedCase?<Link to={'/case-management?case_id='+linkedCase.case_id} className={primary+' min-w-0'}><span>{T('View Case','Lihat Kasus')}</span><ChevronRight size={15} className="shrink-0"/></Link>:priority&&canPrepareAssignment&&<button type="button" onClick={()=>onRelated(card)} className={primary+' min-w-0'}><span>{T('Prepare Assignment','Siapkan Penugasan')}</span><ChevronRight size={15} className="shrink-0"/></button>}
  </div>
 </article>;
}

export default function ElectoralGeneratedPriority({generated,language,onEvidence,signature,selection,status,perspective="electoral",landscape,canPrepareAssignment=false}){
 const lang=language==='id'?'id':'en',T=(en,id)=>lang==='id'?id:en;
 const {access}=useOutletContext()||{};
 const [linkState,setLinkState]=useState({accessId:null,links:[]}),[assignment,setAssignment]=useState(null);
 const scopeKey=JSON.stringify([access?.id,signature,selection]);
 const activeAssignment=assignment?.scopeKey===scopeKey&&canPrepareAssignment?assignment:null;
 const onRelated=card=>{const index=(generated?.output?.priorities||[]).indexOf(card);const rows=(card.evidence_ids||[]).map(k=>generated?.evidence?.[k]).filter(Boolean),verified=[...new Set(rows.filter(r=>r.source_stage==='OFFICER_REVIEWED'&&r.province).map(r=>r.province))];if(canPrepareAssignment&&signature&&index>=0)setAssignment({scopeKey,origin:priorityOrigin(perspective,signature,index,selection),title:card.title[lang],actions:(card.actions||[]).map(a=>a[lang]).filter(Boolean),citedCount:(card.evidence_ids||[]).length,priorityId:priorityReference(perspective,index,card.priority_action_id),location:verified.join(' · '),domainLabel:perspective==='reputation'?T('Reputation Intelligence','Intelijen Reputasi'):T('Electoral Intelligence','Intelijen Pemilu')})};
 const assignmentPanel=activeAssignment&&<IntelligenceAssignmentPanel target={activeAssignment} language={lang} onClose={()=>setAssignment(null)}/>;
 useEffect(()=>{
  if(!generated||!access?.permissions?.view_intelligence)return;
  const ctl=new AbortController();
  let seq=0;
  const refresh=()=>{const n=++seq;return caseDeskRequest('/desk/links','GET',null,ctl.signal).then(d=>{if(!ctl.signal.aborted&&n===seq)setLinkState({accessId:access.id,links:d.links||[]})}).catch(()=>{if(!ctl.signal.aborted&&n===seq)setLinkState(old=>old.accessId===access.id?old:{accessId:access.id,links:[]})})};
  refresh();window.addEventListener(DESK_LINKS_CHANGED,refresh);
  const visible=()=>{if(document.visibilityState==='visible')refresh()};
  document.addEventListener('visibilitychange',visible);window.addEventListener('focus',visible);
  return()=>{ctl.abort();window.removeEventListener(DESK_LINKS_CHANGED,refresh);document.removeEventListener('visibilitychange',visible);window.removeEventListener('focus',visible)};
 },[generated,access?.id,access?.permissions?.view_intelligence]);
 const linkFor=card=>linkState.accessId===access?.id?linkState.links.filter(l=>exactOriginMatch(l.origin,perspective,card)).sort((a,b)=>Number(a.stage==='RESOLVED')-Number(b.stage==='RESOLVED')||b.case_id-a.case_id)[0]:undefined;
 if(!generated)return <p role="status" className={panel+' p-4 text-sm text-slate-600'}>{status}</p>;
 const {output,evidence}=generated;
 const priorities=output.priorities||[],fyi=output.fyi||[];
 if(perspective==='reputation')return <>{priorities.length?<div className="grid gap-3 lg:grid-cols-2" data-testid="bawaslu-generated-grid">{priorities.map((card,i)=><Card key={card.priority_action_id||i} card={card} language={lang} evidence={evidence} priority onEvidence={onEvidence} onRelated={onRelated} perspective={perspective} landscape={landscape} canPrepareAssignment={canPrepareAssignment} linkedCase={linkFor(card)}/>)}</div>:<p className="text-sm text-slate-600">{T('No supported institutional priority in this selection.','Tidak ada prioritas institusional yang didukung bukti pada pilihan ini.')}</p>}{assignmentPanel}</>;

 // Empty slots report the real absence of supported intelligence; never
 // supply example cards or re-label generic discussion as a violation.
 return <><div className="grid gap-3 lg:grid-cols-2" data-testid="electoral-generated-grid">
   {Array.from({length:3},(_,i)=>priorities[i]?<Card key={i} card={priorities[i]} language={lang} evidence={evidence} priority onEvidence={onEvidence} onRelated={onRelated} perspective={perspective} expectedCoverage={generated.expected_action_coverage?.[i]} canPrepareAssignment={canPrepareAssignment} linkedCase={linkFor(priorities[i])}/>:<div key={i} className={panel+' p-4 min-h-[100px] flex items-center justify-center text-center text-sm text-slate-500'}>{T('No further supported priority intelligence.','Tidak ada intelijen prioritas tambahan yang didukung bukti.')}</div>)}
   <div className="grid gap-3 content-start lg:grid-rows-2" data-testid="electoral-fyi-stack">
    {Array.from({length:2},(_,i)=>fyi[i]?<Card key={i} card={fyi[i]} language={lang} evidence={evidence} onEvidence={onEvidence}/>:<div key={i} className={panel+' p-4 min-h-[100px] flex items-center justify-center text-center text-sm text-slate-500'}>{T('No further supported information.','Tidak ada informasi tambahan yang didukung bukti.')}</div>)}
   </div>
 </div>{assignmentPanel}</>;
}
