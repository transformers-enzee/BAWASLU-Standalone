import {useEffect,useRef,useState} from 'react';
import {useOutletContext,Link} from 'react-router-dom';
import IntelligenceAssignmentPanel from './IntelligenceAssignmentPanel';
import {caseDeskRequest,canCoordinate,DESK_LINKS_CHANGED,priorityReference} from '@/lib/caseDesk.mjs';

import {ArrowRight,ExternalLink,FileSearch,Search,X} from 'lucide-react';
import {registry} from '@/components/intel/useIntel';
import {landscapeGenerationTargets,generateLandscapePeriods,matchingLandscapeReport,landscapeScopeKey,landscapeResultFor} from './candidateLandscapePeriods.mjs';
import CandidateAssignmentDraft from './CandidateAssignmentDraft';
import {ExpectedActionCoverage} from './ReputationPriorityProgress';
import {candidateActionCoverage} from './candidateActionCoverage.mjs';
import {buildAssignmentDraft,formatAssignmentDraft} from './candidateAssignmentDraft.mjs';

const STRINGS={
 en:{
  briefing:'Situation Briefing',briefDescription:'Evidence-grounded context for the active monitoring selection.',
  summary:'Intelligence Summary',focus:'Supervision focus',needs:'What BAWASLU needs to know',
  priority:'Priority Intelligence & Actions',priorityDescription:'Key issues and recommended actions for the selected context.',
  viewEvidence:'View evidence',evidence:'Supporting Evidence',evidenceDescription:'Exact saved Candidate Listening posts cited by this intelligence.',
  loading:'Loading saved Candidate Intelligence briefing…',
  generationProgress:'Preparing reports for all reporting periods',generatingPeriod:'Generating report for',days:'days',complete:'processed',failedPeriods:'Some reports could not be prepared:',retryFailed:'Retry unsuccessful reports',newerSources:'Newer source dates are available. The saved briefing may need updating.',
  generating:'Analyzing saved posts and preparing the bilingual intelligence report…',
  missing:'No AI-generated landscape briefing is saved for this selection.',
  generate:'Generate AI briefing for all 4 periods',regenerate:'Regenerate all 4 reports',
  storage:'Briefing storage has not been initialized on this deployment. Apply the additive database migration.',
  error:'The AI report could not be loaded or generated. No invented findings were substituted.',
  action:'Recommended action',outcome:'Expected outcome',gaps:'Information gaps',
  unit:'Suggested responsible unit',steps:'Supporting steps',
  more:'More details',less:'Less details',prepare:'Prepare assignment',
  overview:'Source basis',sourcePosts:'distinct saved posts',candidates:'registered candidates',
  updated:'Generated',aiModel:'AI model',priorities:'priorities',notices:'Evidence is not a finding; all operational decisions require authorized officer review.',
  noPriorities:'No evidence-supported priorities were identified. No filler cards are shown.',
  expand:'Expand priority',collapse:'Collapse priority',all:'All',count:'cited source posts',
  reviewed:'Officer-reviewed',unreviewed:'Not reviewed',reviewUnknown:'Review not recorded',
  provider:'Platform',association:'Candidate association',category:'Issue category',
  search:'Search evidence by text, record or platform',statuses:'All review statuses',
  allPlatforms:'All platforms',allCandidates:'All candidates',allIssues:'All issue categories',
  newest:'Newest first',oldest:'Oldest first',results:'matching records',page:'Page',
  excerpt:'Original excerpt & source context',source:'Open original source',
  sourceMissing:'Original source URL not available',close:'Close',
  selected:'selected',draft:'Assignment draft',copyDraft:'Copy assignment draft',
  draftIntro:'Review the cited records and copy this draft into the authorized Case Management workflow. No case is created automatically.',
  noSelection:'Select at least one supporting source before preparing an assignment.',
  openCases:'Open Case Management',none:'No matching evidence in the authorized saved sources.',
  reportScope:'Across all candidates in the selected jurisdiction and period.',
  sourceLimit:'Only registered candidates and saved, accessible public posts are included.',
  auto:'Automatically refreshed',manual:'Manually generated',disclaimer:'AI summarizes public source discussion; it does not establish misconduct, violations or candidate responsibility.',
  evidenceUnavailable:'Cited posts could not be retrieved from the currently authorized source population.',
  clear:'Clear filters',
 },
 id:{
  briefing:'Ringkasan Situasi',briefDescription:'Konteks berdasarkan bukti untuk pemantauan yang dipilih.',
  summary:'Ringkasan Intelijen',focus:'Fokus Pengawasan',needs:'Hal yang Perlu Diketahui BAWASLU',
  priority:'Prioritas Intelijen & Tindakan',priorityDescription:'Isu penting dan langkah tindak lanjut untuk konteks yang dipilih.',
  viewEvidence:'Lihat bukti',evidence:'Bukti Pendukung',evidenceDescription:'Unggahan tersimpan yang menjadi rujukan intelijen ini.',
  loading:'Memuat ringkasan Intelijen Kandidat tersimpan…',
  generationProgress:'Menyiapkan laporan untuk seluruh periode',generatingPeriod:'Membuat laporan untuk',days:'hari',complete:'diproses',failedPeriods:'Beberapa laporan tidak dapat disiapkan:',retryFailed:'Coba lagi laporan yang gagal',newerSources:'Tersedia sumber bertanggal lebih baru. Ringkasan tersimpan mungkin perlu diperbarui.',
  generating:'Menganalisis unggahan tersimpan dan menyiapkan laporan intelijen dwibahasa…',
  missing:'Belum ada ringkasan intelijen AI untuk pilihan ini.',
  generate:'Buat ringkasan AI untuk seluruh 4 periode',regenerate:'Buat ulang seluruh 4 laporan',
  storage:'Penyimpanan ringkasan belum diinisialisasi. Terapkan migrasi basis data tambahan.',
  error:'Laporan AI tidak dapat dimuat atau dibuat. Tidak ada temuan buatan yang ditampilkan.',
  action:'Tindakan yang Direkomendasikan',outcome:'Hasil yang Diharapkan',gaps:'Kekurangan Informasi',
  unit:'Unit yang Disarankan',steps:'Langkah Pendukung',
  more:'Detail lainnya',less:'Sembunyikan detail',prepare:'Siapkan penugasan',
  overview:'Dasar sumber',sourcePosts:'unggahan tersimpan unik',candidates:'kandidat terdaftar',
  updated:'Dibuat',aiModel:'Model AI',priorities:'prioritas',notices:'Bukti bukan temuan; setiap keputusan operasional memerlukan tinjauan petugas berwenang.',
  noPriorities:'Tidak ada prioritas yang didukung bukti. Tidak menampilkan kartu buatan.',
  expand:'Buka prioritas',collapse:'Tutup prioritas',all:'Semua',count:'unggahan sumber yang dirujuk',
  reviewed:'Ditinjau petugas',unreviewed:'Belum ditinjau',reviewUnknown:'Status tinjauan belum tercatat',
  provider:'Platform',association:'Keterkaitan kandidat',category:'Kategori isu',
  search:'Cari bukti berdasarkan teks, catatan atau platform',statuses:'Semua status tinjauan',
  allPlatforms:'Semua platform',allCandidates:'Semua kandidat',allIssues:'Semua kategori isu',
  newest:'Terbaru dahulu',oldest:'Terlama dahulu',results:'catatan yang cocok',page:'Halaman',
  excerpt:'Kutipan asli & konteks sumber',source:'Buka sumber asli',
  sourceMissing:'URL sumber asli tidak tersedia',close:'Tutup',
  selected:'dipilih',draft:'Draf Penugasan',copyDraft:'Salin draf penugasan',
  draftIntro:'Tinjau sumber dan salin draf ini ke alur Manajemen Kasus yang berwenang. Tidak ada kasus dibuat otomatis.',
  noSelection:'Pilih sedikitnya satu sumber pendukung sebelum menyiapkan penugasan.',
  openCases:'Buka Manajemen Kasus',none:'Tidak ada bukti yang cocok dalam sumber tersimpan yang diizinkan.',
  reportScope:'Mencakup semua kandidat dalam wilayah dan periode yang dipilih.',
  sourceLimit:'Hanya kandidat terdaftar dan unggahan publik tersimpan yang dapat diakses.',
  auto:'Diperbarui otomatis',manual:'Dibuat manual',disclaimer:'AI merangkum percakapan sumber publik; bukan penetapan pelanggaran atau tanggung jawab kandidat.',
  evidenceUnavailable:'Unggahan rujukan tidak dapat diambil dari sumber yang diizinkan saat ini.',
  clear:'Hapus filter',
 }
};
const number=n=>new Intl.NumberFormat('en-US').format(Number(n)||0);
const safeDate=(s,lang)=>{if(!s)return '—';const d=new Date(s);return Number.isNaN(d.getTime())?String(s).slice(0,10):new Intl.DateTimeFormat(lang==='id'?'id-ID':'en-US',{dateStyle:'medium'}).format(d)};
function Header({number:section,title,description,action}){
 return <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e6e8eb] px-5 py-4">
  <div><h2 className="flex items-baseline gap-2 text-[18px] font-bold text-[#162638]"><span className="text-[13px] font-black text-[#8f1928]">{section}</span>{title}</h2><p className="mt-1 text-sm text-slate-500">{description}</p></div>{action}
 </div>
}
const box='overflow-hidden rounded-xl border border-[#e0e4e9] bg-white shadow-sm';
const secondaryButton='rounded-lg border border-[#dce0e5] bg-white px-3 py-2 text-[13px] font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-40';
const primaryButton='rounded-lg bg-[#891c2a] px-3 py-2 text-[13px] font-semibold text-white hover:bg-[#751521] disabled:opacity-40';
const filterStyle='h-11 w-full rounded-lg border border-[#dce0e5] bg-white px-3 text-[13px] text-slate-700';

function Detail({heading,children}){return <div><h4 className="mb-2 text-[14px] font-bold text-[#193044]">{heading}</h4><div className="text-[13px] leading-6 text-slate-600">{children}</div></div>}

export default function CandidateIntelligenceLandscape({period,region,tier,language='en',latestSourceDate,onSnapshot,coverageCandidates,coverageDays}){
 const t=STRINGS[language==='id'?'id':'en'];
 const [scopeResults,setScopeResults]=useState({}),[scopeErrors,setScopeErrors]=useState({});
 const [busyKey,setBusyKey]=useState(''),[expanded,setExpanded]=useState([]);
 const [batchProgress,setBatchProgress]=useState(null),[batchFailures,setBatchFailures]=useState({});
 const requests=useRef({}),inFlight=useRef(new Set()),activeScope=useRef(''),drawerRequest=useRef(0),drawerScope=useRef('');
 const [drawer,setDrawer]=useState(null),[records,setRecords]=useState([]),[drawerBusy,setDrawerBusy]=useState(false);
 const [detailId,setDetailId]=useState(null),[drawerError,setDrawerError]=useState(''),[drawerWarning,setDrawerWarning]=useState('');
 const [search,setSearch]=useState(''),[status,setStatus]=useState('all'),[platform,setPlatform]=useState('all'),[candidate,setCandidate]=useState('all'),[issue,setIssue]=useState('all'),[sort,setSort]=useState('new'),[page,setPage]=useState(1);
 const [selected,setSelected]=useState([]),[draft,setDraft]=useState(false),[draftText,setDraftText]=useState('');
 const scope={period_days:period,jurisdiction:region,tier};
 const {access}=useOutletContext()||{},cc=canCoordinate(access);
 const [assignmentTarget,setAssignment]=useState(null);
 const [caseLinks,setCaseLinks]=useState([]);
 useEffect(()=>{const ctrl=new AbortController();setCaseLinks([]);let seq=0;const refresh=()=>{const n=++seq;if(access?.id)caseDeskRequest('/desk/links','GET',null,ctrl.signal).then(x=>{if(!ctrl.signal.aborted&&n===seq)setCaseLinks(x.links||[])}).catch(()=>{})};refresh();window.addEventListener(DESK_LINKS_CHANGED,refresh);return()=>{ctrl.abort();window.removeEventListener(DESK_LINKS_CHANGED,refresh)}},[access?.id]);
 const linkedCase=item=>item&&caseLinks.find(x=>x.origin?.domain==='candidate'&&x.origin?.priority_id===item.id&&x.origin?.title_en===item.title_en&&JSON.stringify([...(x.origin?.candidate_evidence_ids||[])].map(String).sort())===JSON.stringify([...(item.evidence_ids||[])].map(String).sort()));
 const scopeKey=landscapeScopeKey(scope);
 activeScope.current=scopeKey;
 const result=landscapeResultFor(scopeResults,scope),error=scopeErrors[scopeKey]||'';
 const groupKey=region+'|'+tier;
 const busy=Boolean(busyKey),busyHere=busyKey===groupKey;
 const failures=batchFailures[groupKey]||[];
 function publish(target,next,requestId){
  const key=landscapeScopeKey(target);
  if(requests.current[key]!==requestId)return;
  setScopeResults(old=>({...old,[key]:next||{status:'missing'}}));
  setScopeErrors(old=>({...old,[key]:''}));
 }
 async function readStatus(target){
  const key=landscapeScopeKey(target);
  if(inFlight.current.has(key))return null;
  const requestId=(requests.current[key]||0)+1;requests.current[key]=requestId;
  try{
   const next=await registry('candidateIntelligenceLandscapeStatus',target);
   if(next?.status==='ready'&&!matchingLandscapeReport(next,target))throw Error('Mismatched saved report scope');
   publish(target,next,requestId);
   return next;
  }catch(e){
   if(requests.current[key]===requestId){
    setScopeResults(old=>({...old,[key]:{status:'error'}}));
    setScopeErrors(old=>({...old,[key]:e?.response?.data?.error||e?.message||t.error}));
   }
   throw e;
  }
 }
 useEffect(()=>{
  const refresh=()=>readStatus(scope).catch(()=>{});
  refresh();
  const interval=setInterval(()=>{if(document.visibilityState!=='hidden')refresh()},180000);
  return ()=>clearInterval(interval);
 },[scopeKey]);
 // Never relabel a previous response with the newly selected filter.
 useEffect(()=>{onSnapshot?.({key:scopeKey,result:busyHere?{status:'loading'}:result})},[scopeKey,result,busyHere,onSnapshot]);
 useEffect(()=>{
  drawerRequest.current+=1;setDrawer(null);setRecords([]);setSelected([]);setDraft(false);setDrawerBusy(false);setExpanded([]);setDetailId(null);setDrawerError('');setDrawerWarning('');
 },[scopeKey]);
 const report=result.status==='ready'?result.report:null;
 const field=(item,key)=>item?.[key+(language==='id'?'_id':'_en')]||'';
 const priorities=busyHere?[]:report?.priorities||[];
 const coverageFor=item=>candidateActionCoverage(result.coverage_evidence?.[item.id],coverageCandidates,coverageDays,report?.scope?.candidate_ids);
 const newerSources=Boolean(result.generated_at&&latestSourceDate&&latestSourceDate>String(result.generated_at).slice(0,10));
 const generate=async(retryOnly=false)=>{
  if(busy||inFlight.current.size)return;
  const targets=landscapeGenerationTargets(scope,retryOnly?failures.map(f=>f.period):undefined);
  if(!targets.length)return;
  // Capture the original region/tier and protect all four period keys against
  // in-flight status reads. Changing a dashboard filter never redirects the batch.
  const versions={};
  for(const target of targets){
   const key=landscapeScopeKey(target);
   const requestId=(requests.current[key]||0)+1;
   requests.current[key]=requestId;versions[key]=requestId;inFlight.current.add(key);
  }
  drawerRequest.current+=1;setDrawer(null);setRecords([]);setSelected([]);setDraft(false);setDrawerBusy(false);
  setBusyKey(groupKey);setBatchFailures(old=>({...old,[groupKey]:[]}));
  setScopeErrors(old=>({...old,...Object.fromEntries(Object.keys(versions).map(key=>[key,'']))}));
  const force=!retryOnly&&result.status==='ready';
  try{
   const outcomes=await generateLandscapePeriods(targets,target=>registry('candidateIntelligenceLandscapeGenerate',
    {...target,confirm_ai_cost:true,force}),{
     onProgress:setBatchProgress,
     onResult:(target,response)=>{
      const key=landscapeScopeKey(target);
      publish(target,response,versions[key]);
      if(activeScope.current===key)setExpanded([]);
     },
     onError:(target,error)=>{
      const key=landscapeScopeKey(target);
      const message=error?.response?.data?.error||error?.message||t.error;
      setScopeErrors(old=>({...old,[key]:message}));
      // Preserve an older valid saved report if one exists; never substitute a
      // report for a different window after a failed generation.
      setScopeResults(old=>old[key]?.status==='ready'?old:{...old,[key]:{status:'error'}});
     }
    });
   setBatchFailures(old=>({...old,[groupKey]:outcomes.filter(x=>x.status==='error')}));
  }finally{
   for(const key of Object.keys(versions))inFlight.current.delete(key);
   setBusyKey('');setBatchProgress(null);
  }
 };
 const openEvidence=async(priorityId=null,prepare=false)=>{
  if(!report||busyHere)return;
  const requestedKey=scopeKey,requestId=++drawerRequest.current;
  drawerScope.current=requestedKey;
  const current=()=>activeScope.current===requestedKey&&drawerRequest.current===requestId;
  setDrawer(priorityId||'briefing');setDetailId(null);setRecords([]);setDrawerBusy(true);setDrawerError('');setDrawerWarning('');setDraft(false);setDraftText('');
  setSearch('');setStatus('all');setPlatform('all');setCandidate('all');setIssue('all');setSort('new');setPage(1);setSelected([]);
  try{
   const response=await registry('candidateIntelligenceLandscapeEvidence',
     {...scope,priority_id:priorityId||''});
   if(!current())return;
   if(response.status!=='ready')throw Error(t.evidenceUnavailable);
   const found=response.evidence||[];
   setRecords(found);
   const expected=priorityId?(report.priorities||[]).find(x=>x.id===priorityId)?.evidence_ids||[]:report.briefing_evidence_ids||[];
   if(expected.length>found.length)setDrawerWarning(language==='id'?'Sebagian bukti tidak dapat diakses atau sudah tidak tersedia.':'Some cited posts are no longer accessible or eligible.');
   if(prepare&&cc&&found.length){setSelected(found.filter(x=>x.review_status==='reviewed').map(x=>x.id));}
  }catch(e){if(current())setDrawerError(e?.response?.data?.error||e?.message||t.evidenceUnavailable)}
  finally{if(current())setDrawerBusy(false)}
 };
 const closeDrawer=()=>{drawerRequest.current+=1;setDrawer(null);setSelected([]);setDraft(false);setDrawerBusy(false);setDrawerError('');setDrawerWarning('')};
 useEffect(()=>{
  if(!drawer&&!detailId)return;
  const onKey=e=>{if(e.key==='Escape'){closeDrawer();setDetailId(null)}};
  document.addEventListener('keydown',onKey);
  return ()=>document.removeEventListener('keydown',onKey);
 },[drawer,detailId]);
 const currentPriority=priorities.find(p=>p.id===drawer);
 const selectedSources=records.filter(x=>selected.includes(x.id));
 const assignment=buildAssignmentDraft(selectedSources,currentPriority,report,scope,language);
 const options={
  platforms:[...new Set(records.map(x=>x.platform).filter(Boolean))].sort(),
  candidates:[...new Set(records.flatMap(x=>(x.candidates||[]).map(c=>c.name)))].sort()
 };
 const filtered=records.filter(record=>{
  const needle=search.toLowerCase().trim();
  return (!needle||[record.id,record.text,record.platform,(record.candidates||[]).map(c=>c.name).join(' ')].join(' ').toLowerCase().includes(needle))
   &&(status==='all'||(record.review_status||'not_recorded')===status)
   &&(platform==='all'||record.platform===platform)
   &&(candidate==='all'||(record.candidates||[]).some(c=>c.name===candidate))
   &&(issue==='all'||issue===(currentPriority?.id||'briefing'));
 }).sort((a,b)=>sort==='old'?String(a.date).localeCompare(String(b.date)):String(b.date).localeCompare(String(a.date)));
 const pageSize=8,pageCount=Math.max(1,Math.ceil(filtered.length/pageSize));
 const listing=filtered.slice((Math.min(page,pageCount)-1)*pageSize,Math.min(page,pageCount)*pageSize);
 const checked=id=>selected.includes(id);
 const toggleChecked=id=>{
  setSelected(prev=>prev.includes(id)?prev.filter(x=>x!==id):[...prev,id]);
  // Keep the draft consistent with the currently selected verified sources.
  setDraft(false);setDraftText('');
 };
 const assignmentScope=JSON.stringify([access?.id,scopeKey,result?.generated_at]);
 const openAssignment=(item,evidenceKeys=[])=>{
  if(!cc||!item||!result?.generated_at)return;
  closeDrawer();setDetailId(null);
  setAssignment({scopeKey:assignmentScope,origin:{domain:'candidate',signature:result.generated_at,priority_id:item.id,...scope},title:field(item,'title'),actions:[field(item,'action'),...(item['supporting_steps_'+(language==='id'?'id':'en')]||[])].filter(Boolean),citedCount:(item.evidence_ids||[]).length,priorityId:priorityReference('candidate',priorities.indexOf(item),item.id),domainLabel:language==='id'?'Intelijen Kandidat':'Candidate Intelligence',evidenceKeys});
 };
 const prepareDraft=()=>{
  if(!selected.length||!cc||!currentPriority)return;
  const keys=selectedSources.filter(x=>x.review_status==='reviewed').map(x=>String(x.id));
  if(!keys.length||keys.length>24){setDrawerError(language==='id'?'Pilih 1–24 bukti yang telah ditinjau.':'Select 1–24 reviewed evidence records.');return;}
  openAssignment(currentPriority,keys);
 };
 return <>
  <section className={box} data-testid="candidate-landscape-briefing">
   <Header number="03" title={t.briefing} description={t.briefDescription}
    action={<button type="button" className={secondaryButton} disabled={!report||busyHere} onClick={()=>openEvidence()}><FileSearch size={15} className="mr-2 inline"/>{t.viewEvidence}</button>}/>
   <div className="space-y-4 px-5 py-5">
    {error&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{error}</p>}
    {result.status==='storage_unavailable'&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{t.storage}</p>}
    {busyHere?<div role="status" data-testid="candidate-landscape-batch-progress" className="rounded-lg border border-slate-200 bg-slate-50 px-5 py-4">
     <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-slate-800"><span>{t.generationProgress}</span><span>{batchProgress?.done||0} / {batchProgress?.total||4} {t.complete}</span></div>
     <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-200" role="progressbar" aria-valuemin={0} aria-valuemax={batchProgress?.total||4} aria-valuenow={batchProgress?.done||0}><div className="h-full bg-[#891c2a] transition-all" style={{width:((batchProgress?.done||0)/(batchProgress?.total||4)*100)+'%'}}/></div>
     {batchProgress?.period&&<p className="mt-2 text-xs text-slate-600">{t.generatingPeriod} {batchProgress.period} {t.days}</p>}
    </div>:result.status==='loading'?<p role="status" className="py-7 text-sm text-slate-600">{t.loading}</p>:
    report?<><div className="rounded-lg border-l-[3px] border-[#931d2e] bg-[#faf4f4] px-6 py-5" data-testid="candidate-landscape-summary">
       <p className="text-xs font-bold uppercase tracking-[0.09em] text-slate-500">{t.summary}</p>
       <h3 className="mt-3 text-[20px] font-bold leading-snug text-[#142b40]">{field(report,'headline')}</h3>
       <p className="mt-3 text-[15px] leading-7 text-[#263d50]">{field(report,'summary')}</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
       <div className="rounded-lg border border-[#dce0e6] bg-white px-4 py-4"><h3 className="text-base font-bold text-[#152b40]">{t.focus}</h3><p className="mt-2 text-sm leading-6 text-slate-600">{field(report,'supervision_focus')}</p></div>
       <div className="rounded-lg border border-[#dce0e6] bg-white px-4 py-4"><h3 className="text-base font-bold text-[#152b40]">{t.needs}</h3><p className="mt-2 text-sm leading-6 text-slate-600">{field(report,'needs_to_know')}</p></div>
      </div>
      <div className="flex justify-end">
       <button type="button" className="text-xs font-semibold text-[#8f1d2a] underline underline-offset-2 disabled:opacity-50" onClick={()=>generate()} disabled={busy}>{t.regenerate}</button>
      </div>
     </>:<div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-slate-300 p-5">
      <p className="text-sm text-slate-600">{t.missing}</p>
      <button type="button" disabled={busy||result.status==='storage_unavailable'||(result.status==='error'&&!failures.length)} onClick={()=>generate()} className={primaryButton}>{t.generate}</button>
     </div>}
    {newerSources&&<p role="status" className="rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900">{t.newerSources}</p>}
    {!busyHere&&failures.length>0&&<div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
     <span>{t.failedPeriods} {failures.map(f=>f.period+' '+t.days).join(', ')}</span>
     <button type="button" className={secondaryButton} disabled={busy} onClick={()=>generate(true)}>{t.retryFailed}</button>
    </div>}
   </div>
  </section>
  <section className={box} data-testid="candidate-landscape-priorities">
   <Header number="04" title={t.priority} description={t.priorityDescription}
    action={<span className="rounded-md bg-slate-100 px-3 py-1.5 text-xs font-semibold text-slate-600">{priorities.length} {t.priorities}</span>}/>
   <div className="space-y-3 px-5 py-5">
    {busyHere||result.status==='loading'?<p role="status" className="py-3 text-sm text-slate-600">{busyHere?t.generating:t.loading}</p>:!priorities.length?<p className="rounded-lg border border-dashed border-slate-200 p-5 text-sm text-slate-600">{report?t.noPriorities:t.missing}</p>:
     <div className="grid gap-3 lg:grid-cols-2" data-testid="candidate-priority-grid">{priorities.map((item,index)=><article key={item.id} data-testid="candidate-priority-card" className="flex min-h-[225px] flex-col justify-between rounded-xl border border-[#dee3e8] bg-white p-4 shadow-sm hover:shadow-md">
       <div className="space-y-3"><div className="flex items-start gap-3"><span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#f8edef] text-sm font-black text-[#891c2a]">{String(index+1).padStart(2,'0')}</span>
        <div className="min-w-0 flex-1"><h3 className="text-[15px] font-bold leading-snug text-[#193044]">{field(item,'title')}</h3><p className="mt-1 text-[11px] text-slate-500">{number(item.evidence_ids?.length||0)} {t.count}</p></div></div>
        <p className="line-clamp-2 text-[13px] leading-5 text-slate-600">{field(item,'finding')}</p>
        <div className="rounded-lg bg-[#f7f8fa] p-3"><p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">{t.action}</p><p className="line-clamp-2 text-[13px] font-medium leading-5 text-slate-800">{field(item,'action')}</p></div>
        <ExpectedActionCoverage card={item} coverage={coverageFor(item)} language={language} candidateScope/>
       </div>
       <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3"><button type="button" className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#8a202d]" onClick={()=>setDetailId(item.id)}>{t.more}<ArrowRight size={14}/></button>
       <div className="flex gap-2"><button type="button" className={secondaryButton} onClick={()=>openEvidence(item.id)}>{t.viewEvidence} ({number(item.evidence_ids?.length||0)})</button>{linkedCase(item)?<Link className={primaryButton} to={'/case-management?case_id='+linkedCase(item).case_id}>{language==='id'?'Lihat Kasus':'View Case'}</Link>:cc&&<button type="button" className={primaryButton} onClick={()=>openAssignment(item)}>{t.prepare}</button>}</div></div>
      </article>)}</div>}
    <p className="text-xs text-slate-500">{t.notices}</p>
   </div>
  </section>
  {detailId&&priorities.some(x=>x.id===detailId)&&<div className="fixed inset-0 z-[95] flex justify-end bg-[#0e1724]/55" data-testid="candidate-priority-detail-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)setDetailId(null)}}>
   <aside role="dialog" aria-modal="true" aria-label={t.more} data-testid="candidate-priority-detail" className="flex h-full w-full max-w-[650px] flex-col bg-white shadow-2xl">
    <div className="flex items-center justify-between gap-3 bg-[#811924] px-6 py-5 text-white"><h2 className="text-lg font-bold">{t.priority}</h2><button type="button" aria-label={t.close} onClick={()=>setDetailId(null)}><X size={18}/></button></div>
    {priorities.filter(item=>item.id===detailId).map(item=><div key={item.id} className="flex-1 space-y-5 overflow-y-auto p-6">
      <h3 className="text-xl font-bold leading-snug text-[#193044]">{field(item,'title')}</h3>
      <Detail heading={t.summary}>{field(item,'finding')}</Detail><Detail heading={t.action}>{field(item,'action')}</Detail>
      <div className="grid gap-4 sm:grid-cols-2"><div className="rounded-lg bg-slate-50 p-4"><Detail heading={t.outcome}>{field(item,'outcome')}</Detail></div><div className="rounded-lg bg-slate-50 p-4"><Detail heading={t.unit}>{field(item,'responsible_unit')}</Detail></div></div>
      <Detail heading={t.gaps}>{field(item,'information_gaps')}</Detail>
      <Detail heading={t.steps}><ol className="list-decimal space-y-1 pl-5">{(item['supporting_steps_'+(language==='id'?'id':'en')]||[]).map((step,k)=><li key={k}>{step}</li>)}</ol></Detail>
      <p className="text-xs text-slate-500">{t.notices}</p>
     </div>)}
    <div className="flex gap-2 border-t border-slate-200 p-4"><button type="button" className={secondaryButton} onClick={()=>openEvidence(detailId)}>{t.viewEvidence}</button>{linkedCase(priorities.find(x=>x.id===detailId))?<Link className={primaryButton} to={'/case-management?case_id='+linkedCase(priorities.find(x=>x.id===detailId)).case_id}>{language==='id'?'Lihat Kasus':'View Case'}</Link>:cc&&<button type="button" className={primaryButton} onClick={()=>openAssignment(priorities.find(x=>x.id===detailId))}>{t.prepare}</button>}</div>
   </aside>
  </div>}
  {drawer&&drawerScope.current===scopeKey&&<div className="fixed inset-0 z-[100] flex justify-end bg-[#0e1724]/55" onMouseDown={e=>{if(e.target===e.currentTarget)closeDrawer()}} data-testid="candidate-evidence-overlay">
   <aside role="dialog" aria-modal="true" aria-label={t.evidence} className="flex h-full w-full max-w-[850px] flex-col overflow-hidden bg-white shadow-2xl" data-testid="candidate-evidence-drawer">
    <div className="flex items-start justify-between gap-3 bg-[#811924] px-6 py-5 text-white">
     <div><h2 className="text-[20px] font-bold">{t.evidence}</h2><p className="mt-1 text-sm text-red-100">{field(currentPriority,'title')||t.reportScope}</p></div>
     <button type="button" aria-label={t.close} onClick={closeDrawer} className="rounded-lg border border-white/25 px-3 py-2 hover:bg-white/10"><X size={17}/></button>
    </div>
    <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
     {drawerBusy?<p role="status" className="rounded-lg bg-slate-50 p-4 text-sm">{t.loading}</p>:drawerError?<div role="alert" className="space-y-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800"><p>{drawerError}</p><button type="button" className={secondaryButton} onClick={()=>openEvidence(drawer==='briefing'?null:drawer,false)}>{language==='id'?'Coba lagi':'Retry evidence retrieval'}</button></div>:<>
       {drawerWarning&&<p role="status" className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">{drawerWarning}</p>}
      {draft&&selected.length>0&&<CandidateAssignmentDraft data={assignment} text={draftText} onTextChange={setDraftText} language={language}/>}
      <div className="grid grid-cols-3 rounded-lg border border-slate-200 px-4 py-3">
       <div><p className="text-xs text-slate-500">{t.evidence}</p><strong className="mt-1 block text-lg">{number(records.length)}</strong></div>
       <div><p className="text-xs text-slate-500">{t.reviewed}</p><strong className="mt-1 block text-lg">{number(records.filter(x=>x.review_status==='reviewed').length)}</strong></div>
       <div><p className="text-xs text-slate-500">{t.unreviewed}</p><strong className="mt-1 block text-lg">{number(records.filter(x=>x.review_status!=='reviewed').length)}</strong></div>
      </div>
      <p className="text-xs text-slate-500">{t.evidenceDescription}</p>
      <label className="relative block"><Search size={17} className="absolute left-3 top-3 text-slate-400"/><input aria-label={t.search} className={filterStyle+' pl-10'} value={search} placeholder={t.search} onChange={e=>{setSearch(e.target.value);setPage(1)}}/></label>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
       <select aria-label={t.statuses} className={filterStyle} value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="all">{t.statuses}</option><option value="reviewed">{t.reviewed}</option><option value="not_recorded">{t.reviewUnknown}</option></select>
       <select aria-label={t.provider} className={filterStyle} value={platform} onChange={e=>{setPlatform(e.target.value);setPage(1)}}><option value="all">{t.allPlatforms}</option>{options.platforms.map(x=><option key={x} value={x}>{x}</option>)}</select>
       <select aria-label={t.association} className={filterStyle} value={candidate} onChange={e=>{setCandidate(e.target.value);setPage(1)}}><option value="all">{t.allCandidates}</option>{options.candidates.map(x=><option key={x} value={x}>{x}</option>)}</select>
       <select aria-label={t.category} className={filterStyle} value={issue} onChange={e=>{setIssue(e.target.value);setPage(1)}}><option value="all">{t.allIssues}</option>{currentPriority&&<option value={currentPriority.id}>{field(currentPriority,'title')}</option>}</select>
       <select aria-label="Sort evidence" className={filterStyle} value={sort} onChange={e=>setSort(e.target.value)}><option value="new">{t.newest}</option><option value="old">{t.oldest}</option></select>
      </div>
      <div className="flex items-center justify-between text-xs text-slate-500"><span>{filtered.length} {t.results}</span><span>{t.page} {Math.min(page,pageCount)} / {pageCount}</span></div>
      {!filtered.length&&<p className="rounded-lg border border-slate-200 p-4 text-sm text-slate-500">{t.none}</p>}
      {listing.map(record=><article key={record.id} className="rounded-lg border border-slate-200 px-4 py-4" data-testid="candidate-evidence-record">
       <div className="flex items-start gap-3">
        <input aria-label={'Select source '+record.id} type="checkbox" disabled={!cc||record.review_status!=='reviewed'||!currentPriority} checked={checked(record.id)} onChange={()=>toggleChecked(record.id)} className="mt-1 h-4 w-4"/>
        <div className="min-w-0 flex-1"><div className="flex items-center justify-between gap-3">
         <span className="text-xs text-slate-500">#{record.id} · {record.platform||'—'} · {safeDate(record.date,language)}</span>
         <span className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800">{record.review_status==='reviewed'?t.reviewed:t.reviewUnknown}</span>
        </div>
        <h3 className="mt-1 text-sm font-semibold text-[#173248]">{(record.text||'').slice(0,120)}{(record.text||'').length>120?'…':''}</h3>
        <p className="mt-1 text-xs text-slate-500">{(record.candidates||[]).map(x=>x.name).join(', ')}</p>
        </div>
       </div>
       <details className="mt-3 border-t border-slate-200 pt-3 text-sm">
        <summary className="cursor-pointer text-[13px] font-semibold text-[#841b2a]">{t.excerpt}</summary>
        <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">{record.text}</p>
        <div className="mt-3 flex flex-wrap gap-3 text-xs text-slate-500"><span>{t.provider}: {record.platform}</span><span>{t.updated}: {safeDate(record.date,language)}</span></div>
        {record.url?<a href={record.url} target="_blank" rel="noopener noreferrer" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#8f1c2b] hover:underline">{t.source}<ExternalLink size={13}/></a>:<p className="mt-3 text-xs text-slate-500">{t.sourceMissing}</p>}
       </details>
      </article>)}
      {filtered.length>pageSize&&<div className="flex items-center justify-between text-xs"><button className={secondaryButton} disabled={page<=1} onClick={()=>setPage(x=>Math.max(1,x-1))}>Previous</button><span>{t.page} {page} / {pageCount}</span><button className={secondaryButton} disabled={page>=pageCount} onClick={()=>setPage(x=>Math.min(pageCount,x+1))}>Next</button></div>}

     </>}
    </div>
    <div className="flex items-center justify-between gap-3 border-t border-slate-200 bg-white px-6 py-3">
     <div><p className="text-sm font-bold text-[#183043]">{selected.length} {t.selected}</p><p className="text-[11px] text-slate-500">{t.sourceLimit}</p></div>
     {cc&&currentPriority&&<button type="button" disabled={!selected.length||drawerBusy} onClick={prepareDraft} className={primaryButton}>{t.prepare}<ArrowRight size={14} className="ml-1 inline"/></button>}
    </div>
   </aside>
  </div>}
  {cc&&assignmentTarget?.scopeKey===assignmentScope&&<IntelligenceAssignmentPanel target={assignmentTarget} language={language} onClose={()=>setAssignment(null)}/>}
 </>;
}

