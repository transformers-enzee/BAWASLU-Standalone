import {useEffect,useMemo,useState} from 'react';
import {Link} from 'react-router-dom';
import {ArrowRight,BarChart3,Landmark,RefreshCw,Shield,UsersRound} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {useLiveSummary,groupTitle} from '@/components/intel/CommandCentreLive';
import {electoralWibBounds} from '@/lib/electoralWib.mjs';
import {electoralCoverageStats} from '@/lib/commandCentreRegional.mjs';
import {topicLabel} from '@/lib/bawasluFeedback.mjs';
import {candidateReportingDays} from '@/components/intel/candidateIntelligenceTimeline.mjs';
import {registry,useRegistry} from '@/components/intel/useIntel';

// Read-only landing: each card uses its owning intelligence module's source
// contract. Never infer cross-domain unique counts or invoke paid AI generation.
const numeric=value=>Number.isInteger(value)&&value>=0?value:null;
const fmt=(value,language)=>value==null?'—':value.toLocaleString(language==='id'?'id-ID':'en-US');
const sumDaily=(rows,days)=>Array.isArray(rows)?rows.reduce((sum,row)=>days.has(row?.date)?sum+(numeric(row.mentions)||0):sum,0):0;
const card='flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-[0_2px_10px_#1b273008] sm:p-5';
const plain='text-xs leading-relaxed text-slate-500';
const formatDate=(value,language)=>value?new Date(value+'T12:00:00Z').toLocaleDateString(language==='id'?'id-ID':'en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}):'';

function Metric({label,value,language}){
 return <div className="min-w-0 rounded-lg bg-[#f8f7f6] px-3 py-2.5">
  <p className="text-[11px] font-semibold text-slate-500">{label}</p>
  <strong className="mt-1 block text-2xl font-bold leading-tight tabular-nums text-[#282c33]">{fmt(value,language)}</strong>
 </div>;
}
function SourceCard({title,description,Icon,path,action,items,metrics,state,error,language,emptyHint,footnote,testid}){
 const T=(en,id)=>language==='id'?id:en;
 const ready=state==='ready';
 return <article data-testid={testid} data-source-state={state} className={card}>
  <div className="flex items-start gap-3">
   <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-[#f7ebec] text-[#801b24]"><Icon size={20} aria-hidden="true"/></span>
   <div className="min-w-0"><h2 className="text-base font-bold text-slate-900">{title}</h2><p className={plain+' mt-1'}>{description}</p></div>
  </div>
  <div className="mt-4 grid grid-cols-2 gap-2">{metrics.map(metric=><Metric key={metric.label} label={metric.label} value={ready?metric.value:null} language={language}/>)}</div>
  <div className="mt-4 flex-1 min-w-0">
   <h3 className="text-xs font-bold uppercase tracking-[.08em] text-[#8b4951]">{T('Leading saved topics / profiles','Topik / profil tersimpan teratas')}</h3>
   {state==='loading'&&<p role="status" className={plain+' mt-3'}>{T('Loading authorized saved data…','Memuat data tersimpan yang diizinkan…')}</p>}
   {state==='error'&&<p role="alert" className="mt-3 rounded-md bg-amber-50 p-2 text-xs text-amber-900">{error||T('This intelligence source is unavailable.','Sumber intelijen ini belum tersedia.')}</p>}
   {ready&&(items?.length?<ol className="mt-2 divide-y divide-slate-100">{items.map((item,i)=><li key={item.id||item.name} className="flex min-w-0 items-center gap-2 py-2 text-xs">
    <span className="w-4 shrink-0 font-bold text-slate-400">{i+1}.</span>
    <span className="min-w-0 flex-1 truncate font-medium text-slate-700" title={item.name}>{item.name}</span>
    <strong className="shrink-0 tabular-nums text-[#801b24]">{fmt(item.count,language)}</strong>
   </li>)}</ol>:<p className={plain+' mt-3'}>{emptyHint}</p>)}
  </div>
  <p className="mt-3 text-[10px] leading-relaxed text-slate-500">{footnote}</p>
  <Link to={path} className="mt-4 inline-flex items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs font-bold text-[#801b24] hover:underline">
   {action}<ArrowRight size={15} aria-hidden="true"/>
  </Link>
 </article>;
}
export default function CommandCentreLanding({access}){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const [reload,setReload]=useState(0);
 const date=useMemo(()=>electoralWibBounds('30d','',''),[]);
 const days=useMemo(()=>new Set(candidateReportingDays(30)),[]);
 const electoral=useLiveSummary(access,{...date,electoral_workspace:true,electoral_compact:true},reload,{retainOnRefresh:true});
 const bawaslu=useLiveSummary(access,{...date,bawaslu_workspace:true},reload,{retainOnRefresh:true});
 const {items:registryItems,loading:registryLoading,error:registryError}=useRegistry({candidateOnly:true});
 const candidates=useMemo(()=>registryItems.filter(c=>c.type==='Candidate'&&c.status!=='Inactive'),[registryItems]);
 const ids=candidates.map(c=>String(c.id)).join(',');
 const [candidateResult,setCandidateResult]=useState({state:'loading',metrics:null,error:''});
 useEffect(()=>{
  if(registryLoading){setCandidateResult({state:'loading',metrics:null,error:''});return;}
  if(registryError){setCandidateResult({state:'error',metrics:null,error:registryError});return;}
  if(!candidates.length){setCandidateResult({state:'ready',metrics:{},error:''});return;}
  let active=true;
  setCandidateResult({state:'loading',metrics:null,error:''});
  registry('candidateIntelligenceMetricsBatch',{candidate_ids:candidates.map(c=>Number(c.id))})
   .then(response=>{
    if(!active)return;
    if(response?.contract!=='BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1'||!response.metrics||candidates.some(c=>!response.metrics[String(c.id)]))
     throw Error('Candidate saved-metrics contract unavailable');
    setCandidateResult({state:'ready',metrics:response.metrics,error:''});
   }).catch(error=>{if(active)setCandidateResult({state:'error',metrics:null,error:error?.message||'Candidate saved metrics unavailable'});});
  return()=>{active=false};
 },[registryLoading,registryError,ids,reload]);
 const ops=electoral.state==='ready'?electoral.data?.operations:null;
 const electoralState=electoral.state==='ready'&&!ops?'error':electoral.state;
 const electorStats=electoralCoverageStats(ops);
 const issueRows=(ops?.groups||[]).filter(g=>numeric(g.total)>0)
  .sort((a,b)=>b.total-a.total).slice(0,3)
  .map(g=>({id:g.id,name:groupTitle(g,language),count:g.total}));
 const feedback=bawaslu.state==='ready'?bawaslu.data?.reputation?.feedback_landscape:null;
 const bawasluState=bawaslu.state==='ready'&&!feedback?'error':bawaslu.state;
 const topicRows=Object.entries(feedback?.topics||{}).map(([key,value])=>({id:key,name:topicLabel(key,language),count:numeric(value?.records)||0}))
  .filter(x=>x.count>0).sort((a,b)=>b.count-a.count).slice(0,3);
 const candidateRows=candidates.map(c=>({id:String(c.id),name:c.name||String(c.id),
  count:sumDaily(candidateResult.metrics?.[String(c.id)]?.daily,days)}))
  .filter(row=>row.count>0).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)).slice(0,3);
 const candidateMentionTotal=candidates.reduce((sum,c)=>sum+sumDaily(candidateResult.metrics?.[String(c.id)]?.daily,days),0);
 const loading=electoral.state==='loading'||bawaslu.state==='loading'||registryLoading||candidateResult.state==='loading';
 const scope=access?.geographic_scope==='Nationwide'?T('Indonesia · national scope','Indonesia · cakupan nasional'):[access?.regency_city,access?.province].filter(Boolean).join(', ')||T('Assigned geographic scope','Cakupan wilayah penugasan');
 const period=formatDate(date?.date_from,language)+' – '+formatDate(date?.date_to,language);
 return <div data-testid="command-centre-landing" data-i18n-exempt="true" className="mx-auto max-w-[1500px] space-y-4 p-4 text-[#202a36] md:p-7">
  <header className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-[#801b24] px-5 py-4 text-white sm:px-6">
   <div className="min-w-0">
    <p className="text-[10px] font-bold uppercase tracking-[.14em] text-[#f1cdd0]">BAWASLU · {T('Intelligence Platform','Platform Intelijen')}</p>
    <h1 className="mt-1 text-2xl font-bold">{T('Command Centre','Pusat Komando')}</h1>
    <p className="mt-1 text-xs text-[#f7e4e6]">{T('Three intelligences · one saved-data overview','Tiga intelijen · satu ringkasan data tersimpan')}</p>
   </div>
   <button type="button" data-testid="command-centre-refresh" disabled={loading} onClick={()=>setReload(n=>n+1)}
    className="inline-flex items-center gap-2 rounded-lg border border-white/40 bg-white/10 px-3 py-2 text-xs font-bold text-white hover:bg-white/20 disabled:opacity-60">
    <RefreshCw size={14}/>{T('Refresh saved data','Segarkan data tersimpan')}
   </button>
  </header>
  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
   <span className="font-medium">{T('Last 30 days','30 hari terakhir')} · {period}</span>
   <span>{scope}</span>
  </div>
  <div className="grid gap-3 lg:grid-cols-3" data-testid="command-centre-intelligence-cards">
   <SourceCard testid="command-centre-electoral" title={T('Electoral Intelligence','Intelijen Pemilu')} Icon={Landmark}
    description={T('Source mentions and officer-reviewed electoral evidence.','Penyebutan sumber dan bukti pemilu yang ditinjau petugas.')}
    language={language} state={electoralState} error={electoralState==='error'?T('Electoral saved-data summary is unavailable.','Ringkasan data tersimpan Pemilu belum tersedia.'):''}
    metrics={[{label:T('Source mentions','Penyebutan sumber'),value:electorStats.relatedRecords},{label:T('Officer reviewed','Ditinjau petugas'),value:electorStats.officerReviewed}]}
    items={issueRows} emptyHint={T('No saved issue groups for this selection.','Belum ada kelompok isu tersimpan untuk pilihan ini.')}
    footnote={T('Source-derived groups are not adjudicated violations.','Kelompok bersumber dari data, bukan pelanggaran yang telah diputuskan.')}
    path="/workspace-status/electoral" action={T('Open Electoral Intelligence','Buka Intelijen Pemilu')}/>
   <SourceCard testid="command-centre-bawaslu" title={T('BAWASLU Intelligence','Intelijen BAWASLU')} Icon={Shield}
    description={T('Institutional public feedback and topic distribution.','Masukan publik institusional dan distribusi topik.')}
    language={language} state={bawasluState} error={bawasluState==='error'?T('BAWASLU feedback summary is unavailable.','Ringkasan masukan BAWASLU belum tersedia.'):''}
    metrics={[{label:T('Public conversations','Percakapan publik'),value:numeric(feedback?.totals?.records)},{label:T('Officer reviewed','Ditinjau petugas'),value:numeric(feedback?.totals?.reviewed)}]}
    items={topicRows} emptyHint={T('No saved institutional topics for this selection.','Belum ada topik institusional tersimpan untuk pilihan ini.')}
    footnote={T('Saved feedback topics, not an institutional misconduct determination.','Topik masukan tersimpan, bukan penetapan pelanggaran institusi.')}
    path="/workspace-status/bawaslu" action={T('Open BAWASLU Intelligence','Buka Intelijen BAWASLU')}/>
   <SourceCard testid="command-centre-candidate" title={T('Candidate Intelligence','Intelijen Kandidat')} Icon={UsersRound}
    description={T('Saved candidate-linked public posts and mentions.','Unggahan publik dan penyebutan kandidat yang tersimpan.')}
    language={language} state={candidateResult.state} error={candidateResult.error}
    metrics={[{label:T('Candidates monitored','Kandidat dipantau'),value:candidates.length},{label:T('Candidate-linked mentions','Penyebutan terkait kandidat'),value:candidateMentionTotal}]}
    items={candidateRows} emptyHint={T('No dated candidate mentions in this period.','Tidak ada penyebutan kandidat bertanggal pada periode ini.')}
    footnote={T('One source may mention several candidates; per-candidate counts can overlap.','Satu sumber dapat menyebut beberapa kandidat; hitungan per kandidat dapat tumpang tindih.')}
    path="/workspace-status/candidate" action={T('Open Candidate Intelligence','Buka Intelijen Kandidat')}/>
  </div>
  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-[#faf9f8] px-4 py-3 text-[11px] text-slate-500">
   <span className="inline-flex items-center gap-2"><BarChart3 size={14} aria-hidden="true"/>{T('Read-only, authorized saved sources · no automatic AI generation','Sumber tersimpan yang diizinkan, hanya baca · tanpa generasi AI otomatis')}</span>
   <span>{T('Publication-date windows follow each module’s documented convention.','Rentang tanggal publikasi mengikuti ketentuan masing-masing modul.')}</span>
  </div>
 </div>;
}
