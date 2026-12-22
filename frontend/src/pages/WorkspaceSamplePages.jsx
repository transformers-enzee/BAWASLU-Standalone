import {makeDeskHandoff} from '@/lib/caseDesk.mjs';
import {useEffect,useMemo,useRef,useState} from 'react';
import {useOutletContext,useLocation} from 'react-router-dom';
import {base44} from '@/api/base44Client';
import ElectoralGeneratedPriority from '@/components/intel/ElectoralGeneratedPriority';
import ElectoralPhasePanel from '@/components/intel/ElectoralPhasePanel';
import {electoralIssueTopicLabel} from '@/lib/electoralIssueTopics.mjs';
import {Map,ClipboardCheck,FileSearch,ListChecks,ShieldAlert,ChevronRight,Plus,Minus,RotateCcw,Maximize,Minimize,X,Info} from 'lucide-react';
import {useLiveSummary,summaryStatus,groupTitle} from '@/components/intel/CommandCentreLive';
import {shouldRefreshOnReturn,liveSummaryScopeKey} from '@/lib/liveSummaryState.mjs';
import {generateElectoralPeriods} from '@/lib/electoralPeriodGeneration.mjs';
import {electoralWibBounds,electoralWibTimestamp} from '@/lib/electoralWib.mjs';
import ElectoralSituationAnalysis from '@/components/intel/ElectoralSituationAnalysis';
import RegionalIntelligenceBrief from '@/components/intel/RegionalIntelligenceBrief';
import RegionalProvinceCombobox from '@/components/intel/RegionalProvinceCombobox';
import {PROVINCES} from '@/components/intel/officerDecisionReferences.mjs';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {regionalCount,regionalCoverage,electoralCoverageStats,regionalBand,electoralRegionalColors,regionalViewBox} from '@/lib/commandCentreRegional.mjs';
import {priorityGroups} from '@/lib/commandCentrePriority.mjs';
import {Link} from 'react-router-dom';
import {Radio,Users,Shield,BookOpen,ArrowRight,Briefcase,Sparkles,Newspaper} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import BawasluIntelligencePage from './BawasluIntelligencePage';

// Remaining sample workspaces are fictional, static, and independent of the operational system.
// Electoral Intelligence is implemented separately below using the authorized read-only summary.
const domains={
 candidate:{name:['Candidate Intelligence','Intelijen Kandidat'],icon:Users,topics:[['Fictional profile A','Profil fiktif A'],['Fictional profile B','Profil fiktif B'],['Fictional profile C','Profil fiktif C']],numbers:[3,2,4]}
};
const quota=[
 {label:['Social Listening collection','Pengumpulan media sosial'],unit:['collection credits','kredit pengumpulan'],used:120,limit:1000,icon:Radio},
 {label:['Candidate Listening collection','Pengumpulan pemantauan kandidat'],unit:['collection credits','kredit pengumpulan'],used:60,limit:500,icon:Users},
 {label:['AI Assistant usage','Penggunaan asisten AI'],unit:['requests','permintaan'],used:85,limit:1000,icon:Sparkles}
];
const platforms=['Facebook','Instagram','TikTok','YouTube','X','Threads','Online News'];
const platformLogos={Facebook:'facebook.svg',Instagram:'instagram.svg',TikTok:'tiktok.svg',YouTube:'youtube.svg',X:'x.svg',Threads:'threads.svg'};
const sampleCases=[
 {id:'DEMO-001',title:['Public information follow-up','Tindak lanjut informasi publik'],scope:['Example jurisdiction','Wilayah contoh'],officer:['Demo Officer A','Petugas demo A'],stage:['Example record','Catatan contoh']},
 {id:'DEMO-002',title:['Public guidance documentation','Dokumentasi panduan publik'],scope:['Example jurisdiction','Wilayah contoh'],officer:['Unassigned (sample)','Belum ditugaskan (contoh)'],stage:['Draft example','Contoh draf']}
];
function Banner({kicker,title,description}){return <header className="v211-section-banner"><div><p className="v211-kicker">{kicker}</p><h1>{title}</h1><p>{description}</p></div></header>}
function Symbol({Icon}){return <span className="grid h-11 w-11 shrink-0 place-items-center rounded-lg bg-[#f8e9ea] text-[#801b24]"><Icon size={23} aria-hidden="true"/></span>}
function Stat({label,value}){return <div className="intel-card p-4"><p>{label}</p><p className="font-semibold">{value}</p></div>}
export default function WorkspaceSamplePages({section}){
 const {language}=useLanguage(),id=language==='id',T=(en,local)=>id?local:en,L=pair=>pair[id?1:0],N=n=>n.toLocaleString(id?'id-ID':'en-US');
 const location=useLocation(),{access:workspaceAccess}=useOutletContext()||{};
 const proposed=location.state?.electoralDraft;
 const draft=proposed?.accessId===workspaceAccess?.id&&workspaceAccess?.permissions?.view_intelligence&&workspaceAccess?.permissions?.add_intelligence&&Array.isArray(proposed.keys)?proposed:null;
 if(section==='electoral')return <ElectoralWorkspace/>;
 if(section==='bawaslu')return <BawasluIntelligencePage/>;
 const notice=<div role="note" className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950"><BookOpen size={17} className="mt-0.5 shrink-0" aria-hidden="true"/><span>{T('Fictional sample data for interface review only. No live records, requests, assignments, billing or quota changes.','Data contoh fiktif hanya untuk tinjauan antarmuka. Tidak ada catatan langsung, permintaan, penugasan, penagihan, atau perubahan kuota.')}</span></div>;
 const wrap=(title,kicker,description,children)=><div data-testid={'workspace-sample-'+section} data-i18n-exempt="true" className="max-w-[1500px] mx-auto space-y-5"><Banner title={title} kicker={kicker} description={description}/>{notice}{children}</div>;
 if(section==='monitoring')return <div data-testid="workspace-sample-monitoring" data-i18n-exempt="true" className="mx-auto max-w-[1500px] space-y-4">
  <Banner title={T('Monitoring','Pemantauan')}
    kicker={T('Intelligence sources','Sumber intelijen')}
    description={T('Explore collected conversations and public candidate information.','Jelajahi percakapan yang terkumpul dan informasi publik kandidat.')}/>
  <div className="flex items-center justify-between gap-3">
    <div>
      <h2 className="text-lg font-semibold text-[#202a36]">{T('Monitoring coverage','Cakupan pemantauan')}</h2>
      <p className="mt-1 text-xs text-slate-500">{T('Choose a workspace to view its saved projects and profiles.','Pilih ruang kerja untuk melihat proyek dan profil tersimpan.')}</p>
    </div>
  </div>
  <div className="grid gap-4 lg:grid-cols-2" data-testid="monitoring-coverage">
    <article className="intel-card flex min-w-0 flex-col gap-4 p-5" data-testid="monitoring-social-listening">
      <div className="flex items-center gap-3">
        <Symbol Icon={Radio}/>
        <div><h3 className="text-lg font-semibold text-[#202a36]">{T('Social Listening','Pemantauan Media Sosial')}</h3>
          <p className="text-xs text-slate-500">{T('Explore by topic or keyword','Jelajahi berdasarkan topik atau kata kunci')}</p></div>
      </div>
      <div>
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-[#5e6975]">{T('What you can explore','Yang dapat dijelajahi')}</h4>
        <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed marker:text-[#a52a2f]">
          <li>{T('Public conversations on electoral and BAWASLU topics','Percakapan publik terkait pemilu dan BAWASLU')}</li>
          <li>{T('Project dashboards, trends and engagement','Dasbor proyek, tren dan interaksi')}</li>
          <li>{T('Original posts, media and news articles','Unggahan asli, media dan artikel berita')}</li>
        </ul>
      </div>
      <div className="border-t border-[#e0e4e9] pt-3">
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-slate-500">{T('Monitored topics','Topik terpantau')}</h4>
        <p className="text-[13px] leading-relaxed text-slate-600">{T('Open the existing project list to see saved topics, available results and collection dates.','Buka daftar proyek yang ada untuk melihat topik tersimpan, hasil yang tersedia dan tanggal pengumpulan.')}</p>
      </div>
      <div className="mt-auto flex items-center justify-between gap-2 rounded-md bg-[#f6f7f9] px-3 py-2 text-xs">
        <span className="text-slate-500">{T('Latest collection','Pengumpulan terbaru')}</span>
        <span className="font-semibold text-[#202a36]">{T('See project dashboard','Lihat dasbor proyek')}</span>
      </div>
      <Link className="flex items-center justify-between gap-3 border-t border-[#e0e4e9] pt-3 text-[13px] font-semibold text-[#a52a2f] hover:underline" to="/social-listening">
        {T('Explore Social Listening','Jelajahi Pemantauan Media Sosial')} <ArrowRight size={17} aria-hidden="true"/>
      </Link>
    </article>
    <article className="intel-card flex min-w-0 flex-col gap-4 p-5" data-testid="monitoring-candidate-listening">
      <div className="flex items-center gap-3">
        <Symbol Icon={Users}/>
        <div><h3 className="text-lg font-semibold text-[#202a36]">{T('Candidate Listening','Pemantauan Kandidat')}</h3>
          <p className="text-xs text-slate-500">{T('Explore by candidate','Jelajahi berdasarkan kandidat')}</p></div>
      </div>
      <div>
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-[#5e6975]">{T('What you can explore','Yang dapat dijelajahi')}</h4>
        <ul className="list-disc space-y-1.5 pl-5 text-[13px] leading-relaxed marker:text-[#a52a2f]">
          <li>{T('Registered candidates and public social profiles','Kandidat terdaftar dan profil sosial publik')}</li>
          <li>{T('Posts from their own accounts','Unggahan dari akun mereka sendiri')}</li>
          <li>{T('Posts and news about them','Unggahan dan berita tentang mereka')}</li>
        </ul>
      </div>
      <div className="border-t border-[#e0e4e9] pt-3">
        <h4 className="mb-2 text-[11px] font-bold uppercase tracking-[.08em] text-slate-500">{T('Available coverage','Cakupan yang tersedia')}</h4>
        <div className="space-y-2 text-[13px]">
          <div className="flex justify-between gap-3"><span>{T('Candidate profiles','Profil kandidat')}</span><span className="text-right text-slate-500">{T('View Watchlist','Lihat daftar pantauan')}</span></div>
          <div className="flex justify-between gap-3"><span>{T('Registered channels','Kanal terdaftar')}</span><span className="text-right text-slate-500">{T('See each profile','Lihat setiap profil')}</span></div>
          <div className="flex justify-between gap-3"><span>{T('Profile jurisdictions','Wilayah profil')}</span><span className="text-right text-slate-500">{T('See profile details','Lihat detail profil')}</span></div>
        </div>
      </div>
      <div className="mt-auto flex items-center justify-between gap-2 rounded-md bg-[#f6f7f9] px-3 py-2 text-xs">
        <span className="text-slate-500">{T('Latest collection','Pengumpulan terbaru')}</span>
        <span className="font-semibold text-[#202a36]">{T('See candidate profile','Lihat profil kandidat')}</span>
      </div>
      <Link className="flex items-center justify-between gap-3 border-t border-[#e0e4e9] pt-3 text-[13px] font-semibold text-[#a52a2f] hover:underline" to="/watchlist">
        {T('Explore Candidate Listening','Jelajahi Pemantauan Kandidat')} <ArrowRight size={17} aria-hidden="true"/>
      </Link>
    </article>
  </div>
  <section className="intel-card p-4" data-testid="monitoring-source-platforms">
    <h3 className="text-sm font-semibold text-[#202a36]">{T('Source platforms','Platform sumber')}</h3>
    <p className="mt-1 text-xs text-slate-500">{T('These are source types, not a live availability or collection-status indicator.','Ini adalah jenis sumber, bukan indikator ketersediaan atau status pengumpulan langsung.')}</p>
    <div className="mt-3 flex flex-wrap gap-2">
      {platforms.map(p=><span key={p} className="inline-flex items-center gap-2 rounded-md border border-[#e0e4e9] bg-white px-2.5 py-1.5 text-xs font-semibold text-[#202a36]">
        {p==='Online News'?<Newspaper size={19} aria-hidden="true" className="text-[#a52a2f]"/>:
          <img alt="" aria-hidden="true" src={'/brand-icons/'+platformLogos[p]} width={19} height={19} className="h-[19px] w-[19px] object-contain"/>}
        {p}
      </span>)}
    </div>
  </section>
  <p className="text-xs text-slate-500">{T('This page is a navigation guide; opening it does not start collection or make an AI assessment. Actual totals and dates remain in the existing dashboards.','Halaman ini adalah panduan navigasi; membukanya tidak memulai pengumpulan atau penilaian AI. Jumlah dan tanggal aktual tetap tersedia pada dasbor yang ada.')}</p>
 </div>;
 if(section==='quota')return wrap(T('Quota','Kuota'),T('Administration','Administrasi'),T('Illustrative monthly usage and resource allowances.','Contoh penggunaan bulanan dan alokasi sumber daya.'),<>
  <div className="grid gap-4 lg:grid-cols-3">{quota.map(q=><article key={q.label[0]} className="intel-card p-5 space-y-4"><Symbol Icon={q.icon}/><div><h2 className="text-lg font-semibold">{L(q.label)}</h2><p className="text-sm text-slate-500">{T('Monthly','Bulanan')} {L(q.unit)}</p></div><div className="flex items-baseline flex-wrap gap-1"><strong className="text-3xl tabular-nums">{N(q.used)}</strong><span className="text-sm text-slate-500"> / {N(q.limit)}</span></div><div role="progressbar" aria-label={L(q.label)} aria-valuemin={0} aria-valuemax={q.limit} aria-valuenow={q.used} className="h-2.5 rounded-full bg-slate-100 overflow-hidden"><div className="h-full rounded-full bg-[#801b24]" style={{width:(q.used/q.limit*100)+'%'}}/></div><div className="flex justify-between gap-2 text-xs text-slate-600"><span>{N(q.limit-q.used)} {T('remaining','tersisa')}</span><span>{Math.round(q.used/q.limit*100)}% {T('used','terpakai')}</span></div><p className="border-t pt-3 text-xs text-slate-500">{T('Sample monthly limit · read only','Contoh batas bulanan · hanya baca')}</p></article>)}</div>
  <section className="intel-card p-5"><h2 className="font-semibold">{T('Quota policy','Kebijakan kuota')}</h2><p className="text-sm text-slate-600 mt-2">{T('These example values are not actual provider usage or enforced limits.','Nilai contoh ini bukan penggunaan penyedia atau batas yang diberlakukan.')}</p></section>
 </>);
 if(section==='cases')return wrap(T('Case Management','Manajemen Kasus'),T('Operations','Operasi'),T('Fictional internal follow-up records.','Catatan tindak lanjut internal fiktif.'),<>
  {draft&&<section className="intel-card p-5 space-y-3"><h2 className="font-semibold text-lg text-[#801b24]">{T('Prepared electoral evidence','Bukti pemilu yang disiapkan')}</h2><p className="text-sm text-slate-700">{T('Selected references for a future case. No case has been created; the live case register is not implemented yet.','Referensi terpilih untuk kasus mendatang. Belum ada kasus yang dibuat; registri kasus langsung belum diimplementasikan.')}</p><ul className="space-y-1">{draft.keys.filter(k=>typeof k==='string'&&/^\d+:\d+$/.test(k)).slice(0,24).map(k=><li key={k}><Link className="text-sm font-medium text-[#801b24] underline" to={'/inbox?gate1=1&campaign_id='+encodeURIComponent(k.split(':')[0])+'&result_id='+encodeURIComponent(k.split(':')[1])}>{T('Review record','Tinjau catatan')} {k}</Link></li>)}</ul></section>}
  <div className="v211-statstrip"><Stat label={T('Sample records','Catatan contoh')} value="2"/><Stat label={T('Draft example','Contoh draf')} value="1"/><Stat label={T('Example record','Catatan contoh')} value="1"/><Stat label={T('Live assignments','Penugasan langsung')} value="—"/></div>
  <section className="intel-card v211-admin-table"><div className="p-5"><h2 className="font-semibold text-lg">{T('Case register','Daftar kasus')}</h2><p className="text-sm text-slate-500 mt-1">{T('Read-only examples, not registered cases.','Contoh hanya baca, bukan kasus terdaftar.')}</p></div><div className="v211-table-scroll"><table className="intel-table min-w-[700px]"><thead><tr>{[T('Case','Kasus'),T('Title & jurisdiction','Judul & wilayah'),T('Assigned officer','Petugas'),T('Stage','Tahap')].map(x=><th key={x} scope="col">{x}</th>)}</tr></thead><tbody>{sampleCases.map(c=><tr key={c.id}><td>{c.id}</td><td><strong>{L(c.title)}</strong><p className="text-xs text-slate-500 mt-1">{L(c.scope)}</p></td><td>{L(c.officer)}</td><td><span className="v211-account-status">{L(c.stage)}</span></td></tr>)}</tbody></table></div></section>
 </>);
 const domain=domains[section];
 if(!domain)return null;
 return wrap(L(domain.name),T('Command Centre','Pusat Komando'),T('Small illustrative overview for interface review.','Ringkasan contoh kecil untuk tinjauan antarmuka.'),<>
  {section==='candidate'?<div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{domain.topics.map((p,i)=><article key={p[0]} className="intel-card p-5 space-y-4"><div className="flex items-center gap-3"><Symbol Icon={Users}/><div><h2 className="font-semibold">{L(p)}</h2><p className="text-xs text-slate-500">{T('Example profile','Profil contoh')}</p></div></div><div className="grid grid-cols-2 gap-2 border-t pt-3"><div><p className="text-xs text-slate-500">{T('Sample channels','Kanal contoh')}</p><p className="text-xl font-semibold">{domain.numbers[i]}</p></div><div><p className="text-xs text-slate-500">{T('Example documents','Dokumen contoh')}</p><p className="text-xl font-semibold">{i+2}</p></div></div></article>)}</div>:<><div className="v211-statstrip">{domain.topics.map((p,i)=><Stat key={p[0]} label={L(p)} value={N(domain.numbers[i])}/>)}<Stat label={T('Total examples','Total contoh')} value={N(domain.numbers.reduce((a,v)=>a+v,0))}/></div><section className="intel-card p-5 space-y-4"><div className="flex items-center gap-3"><Symbol Icon={domain.icon}/><div><h2 className="text-lg font-semibold">{T('Illustrative topic distribution','Distribusi topik contoh')}</h2><p className="text-xs text-slate-500">{T('Static sample counts','Jumlah contoh statis')}</p></div></div>{domain.topics.map((p,i)=><div key={p[0]} className="space-y-1.5"><div className="flex justify-between gap-2 text-sm"><span>{L(p)}</span><strong>{N(domain.numbers[i])}</strong></div><div className="h-3 rounded-full bg-slate-100" aria-hidden="true"><div className="h-full rounded-full bg-[#a52a2f]" style={{width:(domain.numbers[i]/Math.max(...domain.numbers)*100)+'%'}}/></div></div>)}</section></>}
  <section className="intel-card p-5"><h2 className="font-semibold">{T('Sample source context','Konteks sumber contoh')}</h2><p className="text-sm text-slate-600 mt-2">{T('Illustrations are unrelated to actual individuals, events or findings. No assessments are generated.','Ilustrasi tidak terkait individu, peristiwa, atau temuan nyata. Tidak ada penilaian yang dihasilkan.')}</p></section>
 </>);
}

/* Electoral workspace: layout from the approved HTML, live read-only evidence through
   the existing Command Centre contract. No fixture records or new data mutation. */
const electoralPanel='rounded-[10px] border border-slate-200 bg-white min-w-0';
const electoralButton='inline-flex items-center justify-center gap-2 rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed';
const electoralInput='intel-input mt-1.5 w-full min-h-[42px] rounded-md bg-white';
const periods=[['7d','Last 7 days','7 hari terakhir'],['30d','Last 30 days','30 hari terakhir'],['90d','Last 90 days','90 hari terakhir'],['all','Historical','Historis'],['custom','Custom range','Rentang khusus']];
const electoralProject=([lon,lat])=>[26+((lon-94)/48.5)*950,17+((7.4-lat)/19.5)*390];
const electoralRing=ring=>ring.length>=3?'M'+ring.map(p=>electoralProject(p).map(v=>v.toFixed(1)).join(',')).join('L')+'Z':'';
function electoralFeature(f){
 const g=f.geometry,polys=g?.type==='Polygon'?[g.coordinates]:g?.type==='MultiPolygon'?g.coordinates:[];
 const points=polys.flat(2).map(electoralProject);
 let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity;
 for(const [x,y] of points){x1=Math.min(x1,x);x2=Math.max(x2,x);y1=Math.min(y1,y);y2=Math.max(y2,y)}
 return {code:String(f.properties.KODE_PROV),d:polys.map(p=>p.map(electoralRing).join('')).join(''),center:Number.isFinite(x1)?[(x1+x2)/2,(y1+y2)/2]:[500,215]};
}
function ElectoralMap({summary,allowed,selected,onChoose,T,fmt}){
 const [geo,setGeo]=useState(null),[mapError,setMapError]=useState(false);
 const [zoom,setZoom]=useState(1),[hover,setHover]=useState(''),[fullscreen,setFullscreen]=useState(false);
 const mapRef=useRef(null);
 useEffect(()=>{const c=new AbortController();fetch('/maps/indonesia-provinces.geojson',{signal:c.signal,cache:'force-cache'}).then(r=>{if(!r.ok)throw Error('map');return r.json()}).then(j=>{
  if(c.signal.aborted)return;
  if(!Array.isArray(j.features)||j.features.length!==38||!PROVINCES.every(p=>j.features.some(f=>String(f.properties?.KODE_PROV)===p.code)))throw Error('boundaries');
  setGeo(j.features.map(electoralFeature));
 }).catch(()=>{if(!c.signal.aborted)setMapError(true)});return()=>c.abort()},[]);
 useEffect(()=>{setZoom(1);setHover('')},[selected]);
 useEffect(()=>{const handler=()=>setFullscreen(document.fullscreenElement===mapRef.current);document.addEventListener('fullscreenchange',handler);return()=>document.removeEventListener('fullscreenchange',handler)},[]);
 const toggle=async()=>{try{if(document.fullscreenElement===mapRef.current)await document.exitFullscreen();else await mapRef.current?.requestFullscreen?.()}catch{}};
 const active=allowed.find(p=>p.code===(hover||selected));
 const center=geo?.find(p=>p.code===selected)?.center||[500,215];
 const count=(p,field)=>summary?regionalCount(summary[field],p.name):null;
 return <section ref={mapRef} className={electoralPanel+' p-3 sm:p-4 space-y-3 overflow-auto'} aria-label={T('Intelligence map','Peta intelijen')}>
  <div className="rounded-lg border-[1.5px] border-[#c1cbd4] bg-[#f0f5f6] overflow-hidden">
   <div className="relative" data-testid="electoral-map-canvas">
   <details className="absolute left-2 top-2 z-20">
    <summary className="list-none cursor-pointer rounded-md border bg-white p-2 text-slate-500 shadow-sm" aria-label={T('Map attribution','Atribusi peta')} title={T('Map attribution','Atribusi peta')}><Info size={16}/></summary>
    <div className="mt-1 rounded-md border bg-white p-2.5 text-xs text-slate-600 shadow-md"><a className="underline" href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">{T('Simplified boundaries','Batas disederhanakan')}</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></div>
   </details>
   <div className="absolute right-2 top-2 z-10 flex flex-col bg-white rounded-md border shadow-sm">
    {[[Plus,T('Zoom in','Perbesar'),()=>setZoom(z=>Math.min(4,z*1.5)),zoom>=4],[Minus,T('Zoom out','Perkecil'),()=>setZoom(z=>Math.max(1,z/1.5)),zoom<=1],[RotateCcw,T('Reset zoom','Atur ulang zoom'),()=>setZoom(1),zoom===1],[fullscreen?Minimize:Maximize,T('Fullscreen map','Peta layar penuh'),toggle,!document.fullscreenEnabled]].map(([Icon,label,fn,disabled])=><button type="button" key={label} aria-label={label} title={label} disabled={disabled} onClick={fn} className="p-2 hover:bg-slate-100 disabled:opacity-40"><Icon size={16}/></button>)}
   </div>
   {mapError?<p role="alert" className="p-8 text-sm text-slate-600">{T('Map unavailable. Use the province selector.','Peta tidak tersedia. Gunakan pilihan provinsi.')}</p>:!geo?<p className="py-20 text-center text-sm text-slate-500">{T('Loading province boundaries…','Memuat batas provinsi…')}</p>:<svg viewBox={regionalViewBox(zoom,center).join(' ')} role="group" aria-label={T('Indonesia province map','Peta provinsi Indonesia')} className={'w-full h-auto '+(fullscreen?'max-h-[75vh]':'min-h-[210px]')}>
    {geo.map(f=>{const p=allowed.find(x=>x.code===f.code),name=PROVINCES.find(x=>x.code===f.code)?.name||f.code,n=p?count(p,'mentions'):null;return <path key={f.code} d={f.d} fill={!p?'#edf1f2':electoralRegionalColors[regionalBand(n)]} stroke={selected===f.code?'#801b24':'white'} strokeWidth={selected===f.code?2.5:1} vectorEffect="non-scaling-stroke" fillRule="evenodd" role={p?'button':undefined} tabIndex={p?0:undefined} aria-pressed={p?selected===f.code:undefined} aria-label={name} className={p?'cursor-pointer hover:stroke-[#801b24] focus-visible:stroke-[#801b24]':''} onClick={()=>p&&onChoose(p.code)} onMouseEnter={()=>p&&setHover(p.code)} onMouseLeave={()=>setHover('')} onFocus={()=>p&&setHover(p.code)} onBlur={()=>setHover('')} onKeyDown={e=>{if(p&&(e.key==='Enter'||e.key===' ')){e.preventDefault();onChoose(p.code)}}}><title>{name} {p?fmt(n):T('Outside assigned scope','Di luar cakupan')}</title></path>})}
    {summary&&geo.filter(f=>allowed.some(p=>p.code===f.code&&count(p,'provinces')>0)).map(f=><g key={'j'+f.code} transform={'translate('+f.center.join(' ')+')'} pointerEvents="none"><circle r={7/zoom} fill="white" stroke="#a52a2f" strokeWidth={1.6/zoom}/><circle r={3/zoom} fill="#a52a2f"/></g>)}
   </svg>}
    <p className="pointer-events-none absolute bottom-2 left-2 rounded-md border border-[#dce5e8] bg-white/90 px-2 py-1 text-xs font-semibold text-slate-600 shadow-sm" data-testid="electoral-regions-mentioned">{T('Regions mentioned','Wilayah disebutkan')}: <span className="tabular-nums">{fmt(regionalCoverage(summary,allowed)?.mentions)}</span></p>
   </div>
   <div className="border-t-[1.5px] border-[#c1cbd4] bg-white/90 px-3 py-2 flex flex-wrap sm:flex-nowrap items-center justify-between gap-x-3 gap-y-2 text-xs text-slate-600" data-testid="electoral-map-footer">
    <p className="flex-1 min-w-[180px] sm:min-w-0" aria-live="polite">{active?active.name+' · '+fmt(count(active,'mentions'))+' '+T('source mentions','penyebutan sumber')+' · '+fmt(count(active,'provinces'))+' '+T('jurisdiction records','catatan yurisdiksi'):T('Select a province to explore related intelligence.','Pilih provinsi untuk menjelajahi intelijen terkait.')}</p>
    <div className="ml-auto flex shrink-0 flex-wrap items-center justify-end gap-x-2 gap-y-1" data-testid="electoral-map-legend" aria-label={T('Province map legend','Legenda peta provinsi')}>{electoralRegionalColors.map((color,i)=><span key={color} className="flex items-center gap-1"><i className="h-3 w-3 rounded-sm border" style={{backgroundColor:color}}/>{i===0?summary?'0':T('Unavailable','Tidak tersedia'):['','1–5','6–15','16+'][i]}</span>)}<span className="flex items-center gap-1"><i className="h-3 w-3 rounded-full border-2 border-[#a52a2f]"/>{T('Recorded jurisdiction','Yurisdiksi tercatat')}</span></div>
   </div>
  </div>
 </section>
}
function electoralStage(stage,T){
 const labels={
  SAVED_AI_MONITORING:T('Saved AI assessment · monitoring','Penilaian AI tersimpan · pemantauan'),
  AI_PRIORITY_REVIEW_REQUIRED:T('AI-assessed potential violation · Human Review required','Potensi pelanggaran dinilai AI · wajib ditinjau petugas'),
  OFFICER_REVIEWED:T('Officer reviewed','Ditinjau petugas'),
  OFFICER_FIELDS_INCOMPLETE:T('Pending · potential violation','Tertunda · potensi pelanggaran')
 };
 return labels[stage]||T('Review status unavailable','Status tinjauan tidak tersedia');
}
function pendingViolationTitle(key,T){
 return key==='incident_jurisdiction'?T('Incident jurisdiction incomplete','Wilayah kejadian belum lengkap'):T('Involved parties incomplete','Pihak terkait belum lengkap');
}
function electoralMissing(key,T){
 return ({country:T('Country','Negara'),province:T('Province','Provinsi'),involved_party:T('Involved party and role','Pihak terkait dan peran')})[key]||key;
}
function ElectoralEvidenceList({response,offset,setOffset,language,access,selectedKeys,onToggle}){
 const T=(en,id)=>language==='id'?id:en,e=response.data?.evidence;
 if(!e)return <p role="status" className="text-sm text-slate-600">{summaryStatus(response,T)}</p>;
 const safeUrl=url=>{try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
 return <div data-testid="electoral-evidence-list" className="space-y-3">
  <p className="text-sm font-medium">{e.total} {T('matching records','catatan cocok')}</p>
  {e.items.map(r=>{
   const canAssign=r.source_stage==='OFFICER_REVIEWED'&&!!r.officer_review&&!r.missing_fields?.length;
   const alert=r.source_stage&&!['SAVED_AI_MONITORING','OFFICER_REVIEWED'].includes(r.source_stage),officer=r.officer_review;
   return <article key={r.campaign_id+':'+r.result_id} className="rounded-lg border border-slate-200 p-3 space-y-2">
    {onToggle&&!canAssign&&<p className="text-xs text-amber-800 font-medium">{T('Human Review required before case preparation.','Wajib ditinjau petugas sebelum persiapan kasus.')}</p>}
    {onToggle&&canAssign&&<label className="flex gap-2 items-center text-sm font-medium"><input type="checkbox" checked={selectedKeys.includes(r.campaign_id+':'+r.result_id)} onChange={()=>onToggle(r.campaign_id+':'+r.result_id)}/>{T('Select for case preparation','Pilih untuk persiapan kasus')}</label>}
    <p className={'text-xs font-semibold '+(alert?'text-amber-800':'text-[#236e64]')}>{electoralStage(r.source_stage,T)}</p>
    <p className="text-sm font-semibold">{r.campaign_name} · {r.platform} · #{r.result_id}</p>
    <p className="text-xs text-slate-500">{electoralWibTimestamp(r.published_at)||T('Publication date unavailable','Tanggal publikasi belum tersedia')}</p>
    {r.assessment_version!=null&&<p className="text-xs text-slate-500">{T('Saved assessment version','Versi penilaian tersimpan')}: {r.assessment_version}{r.assessment_model?' · '+r.assessment_model:''}</p>}
    {r.ai_relevance&&<div className="rounded-md bg-slate-50 border-[1.5px] border-[#c1cbd4] p-2.5 space-y-1"><p className="text-xs font-semibold text-slate-700">{T('Saved AI assessment','Penilaian AI tersimpan')}</p><p className="text-xs">{T('Election relevance','Relevansi pemilu')}: {r.ai_relevance.replaceAll('_',' ')}{r.ai_relevance_confidence==='HIGH'?' · '+T('High relevance confidence','Keyakinan relevansi tinggi'):''}</p><p className="text-xs">{T('Violation screening','Pemeriksaan pelanggaran')}: {r.ai_screening?.replaceAll('_',' ')||'—'}</p><p className="text-xs">{T('Source-supported potential signals','Sinyal potensial didukung sumber')}: {r.ai_signal_count??'—'}</p>{r.topics?.length>0&&<p className="text-xs">{T('AI topics','Topik AI')}: {r.topics.join(' · ')}</p>}</div>}
    <p className="text-sm break-words">{r.excerpt||T('No saved source excerpt','Tidak ada kutipan sumber tersimpan')}</p>
    {!!r.ai_priority_signals?.length&&<div className="rounded-md border border-amber-200 bg-amber-50 p-2.5 space-y-2"><p className="text-xs font-semibold text-amber-800">{T('Source-quoted AI violation indicators (unverified)','Indikasi pelanggaran AI dengan kutipan sumber (belum diverifikasi)')}</p>{r.ai_priority_signals.map((signal,i)=><blockquote key={i} className="text-sm break-words border-l border-amber-300 pl-2">{signal.quote}</blockquote>)}</div>}
    {officer&&<div className="rounded-md bg-[#f6f7f9] border-[1.5px] border-[#c1cbd4] p-2.5 space-y-1"><p className="text-xs font-semibold text-[#236e64]">{T('Latest current officer decision','Keputusan petugas terkini')} · #{officer.decision_revision}</p><p className="text-sm">{officer.election_relevance?.replaceAll('_',' ')}{officer.violation_assessment?' · '+officer.violation_assessment.replaceAll('_',' '):''}{officer.correction_basis?' · '+groupTitle({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:officer.correction_basis},language):''}</p>{officer.violation_rationale&&<p className="text-sm break-words">{T('Officer rationale:','Alasan petugas:')} {officer.violation_rationale}</p>}{officer.relevance_rationale&&<p className="text-sm break-words">{T('Relevance rationale:','Alasan relevansi:')} {officer.relevance_rationale}</p>}{officer.additional_information&&<p className="text-sm break-words">{T('Additional information:','Informasi tambahan:')} {officer.additional_information}</p>}</div>}
    {!!r.missing_fields?.length&&<p className="text-xs font-medium text-amber-800">{T('Missing for operational routing:','Belum lengkap untuk alur operasional:')} {r.missing_fields.map(k=>electoralMissing(k,T)).join(' · ')}</p>}
    {r.province&&<p className="text-xs">{T('Officer-recorded jurisdiction:','Yurisdiksi tercatat petugas:')} {[r.city,r.province].filter(Boolean).join(', ')}</p>}
    {!!r.mentions?.length&&<p className="text-xs">{T('Source mentions:','Penyebutan sumber:')} {r.mentions.join(', ')}</p>}
    <div className="flex flex-wrap gap-3">{safeUrl(r.source_url)&&<a href={safeUrl(r.source_url)} target="_blank" rel="noopener noreferrer" className="text-sm font-semibold text-[#236e64] hover:underline">{T('Open original source','Buka sumber asli')}</a>}{access?.permissions?.view_intelligence&&<Link to={'/inbox?gate1=1&campaign_id='+encodeURIComponent(r.campaign_id)+'&result_id='+encodeURIComponent(r.result_id)} className="text-sm font-semibold text-[#801b24] hover:underline">{T('Open Human Review','Buka Tinjauan Petugas')}</Link>}</div>
   </article>
  })}
  {!e.items.length&&<p className="text-sm text-slate-500">{T('No records match the selection.','Tidak ada catatan sesuai pilihan.')}</p>}
  <div className="flex justify-between gap-2"><button className={electoralButton} disabled={!offset} type="button" onClick={()=>setOffset(o=>Math.max(0,o-10))}>{T('Previous','Sebelumnya')}</button><button className={electoralButton} disabled={!e.has_more} type="button" onClick={()=>setOffset(o=>o+10)}>{T('Next','Berikutnya')}</button></div>
 </div>
}
function ElectoralWorkspace(){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const {access}=useOutletContext();
 const [period,setPeriod]=useState('all'),[from,setFrom]=useState(''),[to,setTo]=useState(''),[topic,setTopic]=useState(''),[reload,setReload]=useState(0),[provinceCode,setProvinceCode]=useState('');
 const [drawer,setDrawer]=useState(null),[offset,setOffset]=useState(0),[selectedKeys,setSelectedKeys]=useState([]);
 const [generationBusy,setGenerationBusy]=useState(false),[generationReport,setGenerationReport]=useState(null),[generationProgress,setGenerationProgress]=useState(null);
 const generationRun=useRef(null),generationAuthKey=liveSummaryScopeKey(access,{});
 useEffect(()=>{setGenerationBusy(false);setGenerationReport(null);setGenerationProgress(null);return()=>{generationRun.current?.abort();generationRun.current=null}},[generationAuthKey]);
 const dialogue=useRef(null),trigger=useRef(null);
 const allowed=useMemo(()=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)),[access?.geographic_scope,access?.province]);
 const province=allowed.find(p=>p.code===provinceCode);
 const national=access?.geographic_scope==='Nationwide';
 const scope=national?T('Indonesia — National','Indonesia — Nasional'):[access?.regency_city,access?.province].filter(Boolean).join(', ')||T('Assigned scope','Cakupan penugasan');
 const selectedName=province?.name||scope;
 const overviewName=province?.name||(national?'Indonesia':scope);
 const date=electoralWibBounds(period,from,to),params=date?{...date,electoral_workspace:true,electoral_compact:true,...(topic?{topic}:{})}:null;
 const main=useLiveSummary(access,params,reload,{retainOnRefresh:true});
 const scopedParams=params&&province?{...params,region:province.name,region_basis:'either'}:params;
 // The national map/overview must finish before a second scoped scan starts.
 const regional=useLiveSummary(access,province&&main.state==='ready'?scopedParams:null,main.settledReload??reload,{retainOnRefresh:true});
 const result=province?regional:main,summary=main.data?.operations,current=result.data?.operations;
 const refreshing=!!(main.refreshing||result.refreshing),initialLoading=main.state==='loading'||result.state==='loading';
 const groups=current?.groups||[],preview=priorityGroups(groups);
 const pendingInsights=current?.additional_violation_insights;
 const ai=current?.ai_briefing,generated=ai?.result,lang=language==='id'?'id':'en';
 const scopeKey=JSON.stringify([access?.id,scopedParams]);
 const generationKey=JSON.stringify([generationAuthKey,topic,province?.name||'',period==='custom'?date:electoralWibBounds('7d','','')?.date_to]);
 const testRefresh=ai?.status==='CURRENT'&&ai?.test_refresh?.status==='READY';
 const availabilityStatus=ai?.status==='CURRENT'&&ai?.test_refresh?ai.test_refresh.status:ai?.status;
 const retrySeconds=ai?.status==='CURRENT'?ai?.test_refresh?.retry_after_seconds:ai?.retry_after_seconds;
 const currentStatus=ai?.test_refresh?.status==='BUSY'?T('AI generated. Waiting for another generation to finish.','Dihasilkan AI. Menunggu generasi lain selesai.'):ai?.test_refresh?.status==='COOLDOWN'?T('AI generated. Test update available after cooldown.','Dihasilkan AI. Pembaruan uji coba tersedia setelah jeda.'):ai?.test_refresh?.status==='DAILY_LIMIT'?T('AI generated. Daily generation limit reached.','Dihasilkan AI. Batas generasi harian tercapai.'):'';
 const generationStatus=ai?.status==='CURRENT'?currentStatus:ai?.status==='UPDATED_DATA'?T('New or revised eligible information is available.','Informasi baru atau hasil revisi tersedia.'):ai?.status==='READY'?(period==='custom'?T('Ready to generate bilingual intelligence.','Siap menghasilkan intelijen dwibahasa.'):T('Ready to generate all four reporting periods.','Siap menghasilkan keempat periode pelaporan.')):ai?.status==='NO_DATA'?T('No eligible intelligence to generate.','Tidak ada intelijen yang memenuhi syarat untuk dihasilkan.'):ai?.status==='BUSY'?T('Another intelligence generation is running. Availability will refresh automatically.','Generasi intelijen lain sedang berjalan. Ketersediaan akan diperbarui otomatis.'):ai?.status==='COOLDOWN'?T('Retry available after a short cooldown (about','Percobaan ulang tersedia setelah jeda singkat (sekitar')+' '+(ai.retry_after_seconds||60)+' '+T('seconds).','detik).'):ai?.status==='DAILY_LIMIT'?T('Daily generation limit reached. Resets at 07:00 WIB.','Batas generasi harian tercapai. Diatur ulang pukul 07.00 WIB.'):ai?.status==='BUSY_OR_LIMIT'?T('Generation is temporarily unavailable.','Generasi sementara tidak tersedia.'):ai?.status==='CACHE_UNAVAILABLE'?T('AI briefing cache is unavailable; contact the administrator.','Cache ringkasan AI belum tersedia; hubungi administrator.'):ai?.status==='DISABLED'?T('AI generation is not configured.','Generasi AI belum dikonfigurasi.'):T('Waiting for authorized data.','Menunggu data yang diizinkan.');
 // A standard-period click also fills missing windows when the selected
 // window is already current or contains no eligible records.
 const canGenerate=!!ai?.can_generate&&ai.enabled&&(['READY','UPDATED_DATA'].includes(ai.status)||testRefresh||(period!=='custom'&&['CURRENT','NO_DATA'].includes(ai.status)))&&!generationBusy&&!refreshing&&result.state==='ready';
 const generate=async()=>{
   if(!canGenerate||generationRun.current)return;
   const controller=new AbortController();generationRun.current=controller;
   setGenerationBusy(true);setGenerationReport(null);setGenerationProgress(null);
   try{
     const results=await generateElectoralPeriods({period,params:scopedParams,testRefresh,signal:controller.signal,
       read:base44.inboxHumanReview.commandCentreSummary,generate:base44.inboxHumanReview.generateElectoralBriefing,
       onProgress:progress=>{if(!controller.signal.aborted)setGenerationProgress(progress)}});
     if(!controller.signal.aborted)setGenerationReport({key:generationKey,results});
   }finally{
     if(generationRun.current===controller){
       generationRun.current=null;setGenerationBusy(false);setGenerationProgress(null);setReload(r=>r+1);
     }
   }
 };
 const failureMessages={
   NO_DATA:T('No eligible intelligence.','Tidak ada intelijen yang memenuhi syarat.'),
   DISABLED:T('AI generation is not configured.','Generasi AI belum dikonfigurasi.'),
   FORBIDDEN:T('National administrator required.','Administrator nasional diperlukan.'),
   SELECTION_UNAVAILABLE:T('Authorized evidence selection unavailable.','Pilihan bukti yang diizinkan tidak tersedia.'),
   CACHE_UNAVAILABLE:T('AI briefing cache is unavailable.','Cache ringkasan AI tidak tersedia.'),
   BUSY:T('Another generation is running.','Generasi lain sedang berjalan.'),
   COOLDOWN:T('Please wait for the cooldown to end.','Tunggu hingga jeda berakhir.'),
   DAILY_LIMIT:T('Daily generation limit reached.','Batas generasi harian tercapai.'),
   PROVIDER_AUTH:T('OpenAI rejected the credentials or model access. Contact the administrator.','OpenAI menolak kredensial atau akses model. Hubungi administrator.'),
   PROVIDER_LIMIT:T('OpenAI rejected the request due to a provider usage limit. Check API quota or billing.','OpenAI menolak permintaan karena batas penggunaan penyedia. Periksa kuota API atau penagihan.'),
   PROVIDER_REQUEST_REJECTED:T('OpenAI rejected the model or request configuration. Contact the administrator.','OpenAI menolak konfigurasi model atau permintaan. Hubungi administrator.'),
   PROVIDER_TIMEOUT:T('OpenAI did not respond in time.','OpenAI tidak merespons dalam batas waktu.'),
   PROVIDER_CONNECTION:T('Could not connect to OpenAI.','Tidak dapat terhubung ke OpenAI.'),
   PROVIDER_UNAVAILABLE:T('OpenAI is temporarily unavailable.','OpenAI sementara tidak tersedia.'),
   PROVIDER_HTTP_ERROR:T('OpenAI returned an unexpected HTTP error.','OpenAI mengembalikan kesalahan HTTP yang tidak terduga.'),
   OUTPUT_TOKEN_LIMIT:T('The AI output reached its token limit before completion.','Keluaran AI mencapai batas token sebelum selesai.'),
   OUTPUT_INCOMPLETE:T('The AI returned an incomplete response.','AI mengembalikan respons yang belum lengkap.'),
   OUTPUT_UNAVAILABLE:T('The AI did not return a usable response.','AI tidak mengembalikan respons yang dapat digunakan.'),
   OUTPUT_INVALID_JSON:T('The AI output could not be read.','Keluaran AI tidak dapat dibaca.'),
   OUTPUT_VALIDATION:T('The AI output did not meet the required format.','Keluaran AI tidak memenuhi format yang diperlukan.'),
   INVALID_EVIDENCE_REFERENCES:T('The AI cited invalid evidence references.','AI menggunakan referensi bukti yang tidak valid.'),
   INELIGIBLE_EVIDENCE:T('The AI used evidence outside the required review category.','AI menggunakan bukti di luar kategori review yang diperlukan.'),
   DUPLICATE_EVIDENCE:T('The AI repeated evidence across intelligence cards.','AI mengulangi bukti pada beberapa kartu intelijen.'),
   CACHE_WRITE_FAILED:T('Could not save the generated intelligence. Contact the administrator.','Intelijen yang dihasilkan tidak dapat disimpan. Hubungi administrator.'),
   LEASE_EXPIRED:T('Generation took too long and expired.','Generasi memerlukan waktu terlalu lama dan kedaluwarsa.'),
 };
 const generationFailure=error=>error?.httpStatus===409?T('Evidence changed. Retry the generation.','Bukti berubah. Ulangi generasi.'):failureMessages[error?.code]||T('Generation did not finish. Check the service logs for the failure category.','Generasi tidak selesai. Periksa log layanan untuk kategori kegagalan.');
 const periodName=key=>T(...(periods.find(p=>p[0]===key)||periods[3]).slice(1));
 const report=generationReport?.key===generationKey?generationReport.results:null;
 const readyCount=report?.filter(r=>['CURRENT','GENERATED'].includes(r.status)).length||0;
 const emptyCount=report?.filter(r=>r.status==='NO_DATA').length||0;
 const failedPeriods=report?.filter(r=>r.status==='FAILED')||[];
 // Only re-read authorized availability after a temporary block, never call AI
 // in a timer. Remember an elapsed deadline while the tab is hidden.
 const retryDueRef=useRef(null);
 useEffect(()=>{
   if(result.state!=='ready'||generationBusy||refreshing||!['BUSY','COOLDOWN'].includes(availabilityStatus)){retryDueRef.current=null;return;}
   const seconds=Math.min(availabilityStatus==='BUSY'?30:120,Math.max(1,Number(retrySeconds)||60));
   retryDueRef.current=Date.now()+(seconds+1)*1000;
   const timer=setTimeout(()=>{if(document.visibilityState==='visible')setReload(r=>r+1)},(seconds+1)*1000);
   return()=>clearTimeout(timer);
 },[scopeKey,result.state,generationBusy,refreshing,availabilityStatus,retrySeconds,reload]);
 const generatedDrawer=['generatedEvidence','related'].includes(drawer?.kind)&&drawer?.signature===ai?.signature&&generated;
 const drawerRows=generatedDrawer?(drawer.group?.evidence_ids||[]).map(k=>generated.evidence[k]).filter(Boolean):[];
 const generatedDetail={state:'ready',data:{evidence:{total:drawerRows.length,items:drawerRows.slice(offset,offset+10),has_more:offset+10<drawerRows.length}}};
 const stats=electoralCoverageStats(result.state==='ready'?current:null);
 const fmt=n=>typeof n==='number'&&Number.isFinite(n)?n.toLocaleString(language==='id'?'id-ID':'en-US'):'—';
 const choices=allowed.map(p=>({value:p.code,label:p.name,search:[p.code,p.en].join(' ')}));
 const status=initialLoading?T('Loading…','Memuat…'):summaryStatus(result,T);
 const topics=main.data?.filter_options?.operations?.topics||[];
 const detailKind=drawer?.kind==='evidence'&&drawer.group?'group':drawer?.kind==='pendingViolation'?'additional_violation':drawer?.kind==='case'?'case':drawer?.kind==='all'?'all':'';
 const detailParams=detailKind&&scopedParams?{...scopedParams,detail_view:'operations',detail_kind:detailKind,detail_key:detailKind==='group'?drawer.group.id:detailKind==='additional_violation'?drawer.group?.missingGroup||'':detailKind==='case'?drawer.group?.caseKey||'':'',detail_offset:offset}:null;
 const detail=useLiveSummary(access,result.state==='ready'?detailParams:null,result.settledReload??reload,{retainOnRefresh:true});
 const overviewState=useRef(null);
 overviewState.current={loading:initialLoading,refreshing,error:main.state==='error'||result.state==='error',generationBusy};
 const hiddenAtRef=useRef(document.visibilityState==='hidden'?Date.now():null);
 // Brief tab switches leave the current authorized view untouched. A longer
 // absence revalidates in the background, retaining only this same selection.
 useEffect(()=>{
   const visible=()=>{
     if(document.visibilityState==='hidden'){hiddenAtRef.current=Date.now();return;}
     const hiddenAt=hiddenAtRef.current;hiddenAtRef.current=null;
     const view=overviewState.current;
     if(!view?.generationBusy&&shouldRefreshOnReturn({...view,hiddenAt,now:Date.now(),retryDueAt:retryDueRef.current}))setReload(r=>r+1);
   };
   document.addEventListener('visibilitychange',visible);
   return()=>document.removeEventListener('visibilitychange',visible);
 },[]);
 const open=(kind,group=null)=>{if(!dialogue.current?.open)trigger.current=document.activeElement;setOffset(0);setSelectedKeys([]);setDrawer({kind,group,signature:ai?.signature})};
 const close=()=>{setDrawer(null);requestAnimationFrame(()=>trigger.current?.focus?.())};
 useEffect(()=>{if(['generatedEvidence','related'].includes(drawer?.kind)&&result.state==='ready'&&(!generated||drawer.signature!==ai?.signature))setDrawer(null)},[result.state,ai?.signature,generated,drawer]);
 useEffect(()=>{if(drawer&&!dialogue.current?.open)dialogue.current?.showModal();else if(!drawer&&dialogue.current?.open)dialogue.current.close()},[drawer]);
 const choose=code=>{if(code===''||allowed.some(p=>p.code===code)){setProvinceCode(code);setDrawer(null)}};
 const reset=()=>{setPeriod('all');setFrom('');setTo('');setTopic('');choose('')};
 const flaggedHelp=T('Distinct saved potential-violation records: officer-recorded flags and source-anchored AI leads awaiting Human Review. Not confirmed legal findings. Relevance-only AI assessments are excluded.','Catatan potensi pelanggaran tersimpan yang berbeda: penandaan oleh petugas dan petunjuk AI berbasis sumber yang menunggu Tinjauan Petugas. Bukan temuan hukum terkonfirmasi. Asesmen AI yang hanya menilai relevansi tidak dihitung.');
  const flaggedBreakdown=stats.potentialViolationBreakdown;
  const flaggedDetail=flaggedBreakdown.officer!==null&&flaggedBreakdown.aiReviewLeads!==null?
   ' · '+T('Officer flags:','Penandaan petugas:')+' '+fmt(flaggedBreakdown.officer)+
   ' · '+T('AI review leads:','Petunjuk AI untuk ditinjau:')+' '+fmt(flaggedBreakdown.aiReviewLeads):'';
  const statRows=[[Map,T('Source mentions','Penyebutan sumber'),stats.relatedRecords],[ClipboardCheck,T('Officer Reviewed','Ditinjau petugas'),stats.officerReviewed],[FileSearch,T('Potential Violation','Potensi Pelanggaran'),stats.potentialViolation,flaggedHelp+flaggedDetail]];
 const periodLabel=period==='custom'?from+' – '+to:T(...(periods.find(p=>p[0]===period)||periods[3]).slice(1));
 return <main data-testid="electoral-intelligence-live" data-i18n-exempt="true" className="mx-auto max-w-[1480px] space-y-4 text-[#202a36]">
  <header className="rounded-2xl bg-gradient-to-r from-[#801b24] to-[#a52a2f] text-white px-6 py-5 md:px-8 flex flex-col sm:flex-row sm:items-center gap-4">
   <div className="min-w-0 flex-1">
    <h1 className="text-2xl md:text-3xl font-bold">{T('Electoral Intelligence','Intelijen Pemilu')}</h1>
    <p className="mt-2 text-sm text-[#f9e9e6]">{T('Monitor electoral developments and potential violations across Indonesia to support evidence-based supervision and follow-up.','Pantau perkembangan pemilu dan potensi pelanggaran di seluruh Indonesia untuk mendukung pengawasan dan tindak lanjut berbasis bukti.')}</p>
   </div>
  </header>
  <div className="grid gap-3 items-stretch xl:grid-cols-[minmax(0,1.85fr)_minmax(280px,1fr)]">
  <section aria-label={T('Intelligence filters','Filter intelijen')} className={electoralPanel+' p-4'}>
   <div className="grid items-end gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
    <label className="block min-w-0 text-base font-semibold text-slate-700">
     <span className="flex flex-wrap items-baseline justify-between gap-x-2"><span>{T('Reporting period','Periode pelaporan')}</span><span className="text-xs font-normal text-slate-500">{T('Publication date (WIB)','Tanggal publikasi (WIB)')}</span></span>
     <select className={electoralInput} value={period} onChange={e=>{setPeriod(e.target.value);setDrawer(null)}}>{periods.map(([v,en,id])=><option key={v} value={v}>{T(en,id)}</option>)}</select>
    </label>
    <label className="block min-w-0 text-base font-semibold text-slate-700">{T('Issue topic','Topik isu')}<select className={electoralInput} value={topic} disabled={!main.data&&!topic} onChange={e=>{setTopic(e.target.value);setDrawer(null)}}><option value="">{T('All saved topics','Semua topik tersimpan')}</option>{[...new Set([...topics,...(topic?[topic]:[])])].map(t=><option key={t} value={t}>{electoralIssueTopicLabel(t,language)}</option>)}</select></label>
    <button type="button" className="inline-flex min-h-[42px] items-center justify-center gap-2 whitespace-nowrap rounded-[7px] border border-[#cbd5e1] bg-[#e9edf1] px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-[#dfe5eb] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-500" onClick={reset}>{T('Reset filters','Atur ulang filter')}</button>
    {period==='custom'&&<><label className="block min-w-0 text-base font-semibold text-slate-700">{T('From','Dari')}<input type="date" className={electoralInput} value={from} max={to||undefined} onChange={e=>{setFrom(e.target.value);setDrawer(null)}}/></label><label className="block min-w-0 text-base font-semibold text-slate-700">{T('To','Sampai')}<input type="date" className={electoralInput} value={to} min={from||undefined} onChange={e=>{setTo(e.target.value);setDrawer(null)}}/></label></>}
   </div>
  </section>
  <ElectoralPhasePanel language={language}/>
  </div>
  {(main.state==='error'||result.state==='error')&&<div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950"><span>{summaryStatus(main.state==='error'?main:result,T)}</span><button type="button" className={electoralButton+' !text-xs'} onClick={()=>setReload(r=>r+1)}>{T('Retry','Coba lagi')}</button></div>}
  <section className={electoralPanel} aria-label={T('Electoral Intelligence & Supervision','Intelijen dan Pengawasan Pemilu')}>
   <header className="border-b border-slate-200 flex flex-wrap gap-3 items-center px-4 py-4"><span className="rounded-lg bg-[#f9e8e9] text-[#a52a2f] p-2.5"><Map size={24}/></span><h2 className="text-xl font-semibold text-[#a52a2f] flex-1 min-w-0">{T('Electoral Intelligence & Supervision','Intelijen dan Pengawasan Pemilu')}</h2><div className="w-full sm:w-[300px] shrink-0"><RegionalProvinceCombobox large testId="electoral-province" value={province?.code||''} options={choices} onChange={choose} disabled={!allowed.length} language={language} label={T('Country / province','Negara / provinsi')} placeholder={national?T('All Indonesia','Seluruh Indonesia'):scope}/></div></header>
   <div className="p-3 md:p-4 space-y-5">
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.8fr)_minmax(250px,1fr)] items-start">
     <div className="space-y-3 min-w-0"><div className="grid grid-cols-1 sm:grid-cols-3 gap-2">{statRows.map(([Icon,label,value,help])=><article key={label} data-testid={help?'electoral-potential-violation-card':undefined} title={help} aria-description={help} className={electoralPanel+' p-3 md:p-4 min-w-0'}><Icon size={24} className="text-[#a52a2f]"/><p className="text-3xl md:text-[34px] font-semibold tabular-nums leading-tight mt-2">{fmt(value)}</p><p className="mt-1 text-sm font-semibold text-slate-600 break-words">{label}</p></article>)}</div><ElectoralMap summary={summary} allowed={allowed} selected={province?.code||''} onChoose={choose} T={T} fmt={fmt}/></div>
     <aside className={electoralPanel+' p-4 space-y-4'}><h3 className="font-bold text-[22px] leading-snug break-words border-b-[1.5px] border-[#c1cbd4] pb-3">{T('Intelligence Overview','Ringkasan Intelijen')} - {overviewName}</h3>
      {generated?<div className="space-y-3">{[generated.output.overview.paragraph1,generated.output.overview.paragraph2].map((p,i)=><p key={i} className="text-sm leading-relaxed text-justify text-slate-800 break-words" data-testid="electoral-ai-overview-paragraph">{p[lang]}</p>)}{electoralWibTimestamp(generated.generated_at)&&<p className="text-xs text-slate-500" data-testid="electoral-generated-time" title={T('Evidence sampled: ','Sampel bukti: ')+fmt(generated.sampled_records)+'/'+fmt(generated.total_records)}>{electoralWibTimestamp(generated.generated_at)}</p>}</div>:<><p className="text-xs font-medium text-slate-500">{T('Saved-data rule-based preview (not AI-generated)','Pratinjau berbasis aturan dari data tersimpan (bukan hasil AI)')}</p><ElectoralSituationAnalysis compact current={current} status={status} language={language} onEvidence={caseKey=>open('case',{caseKey})}/></>}
      <div className="rounded-lg border-[1.5px] border-[#c1cbd4] p-3 space-y-3"><h4 className="font-semibold text-sm">{T('What the sources discuss','Topik yang dibahas sumber')}</h4>{current?preview.length?preview.map(g=><div key={g.id} className="space-y-1"><div className="flex justify-between gap-2 text-xs"><span className="min-w-0 break-words">{groupTitle(g,language)}</span><strong>{fmt(g.total)}</strong></div><div className="h-2 rounded-full bg-slate-100 overflow-hidden"><div className="h-full rounded-full bg-[#236e64]" style={{width:Math.min(100,100*g.total/Math.max(1,current.eligible_cases||1))+'%'}}/></div></div>):<p className="text-sm text-slate-500">{T('No classified groups for this selection.','Tidak ada kelompok terklasifikasi untuk pilihan ini.')}</p>:<p className="text-sm text-slate-500">{status}</p>}<p className="text-xs text-slate-500">{T('Topics may overlap; mentions alone do not establish incident location.','Topik dapat tumpang tindih; penyebutan saja tidak menetapkan lokasi kejadian.')}</p></div>
      {generated&&<button type="button" className={electoralButton+' w-full'} onClick={()=>open('generatedEvidence',{...generated.output.overview,title:{en:'Overview evidence',id:'Bukti ringkasan'}})}>{T('View Evidence','Lihat Bukti')}<ChevronRight size={16}/></button>}
      <div className="space-y-2"><button type="button" onClick={generate} disabled={!canGenerate} data-testid="electoral-generate" title={period==='custom'?T('Generate the custom date range','Hasilkan rentang tanggal khusus'):T('Generate Last 7, 30, 90 days and Historical','Hasilkan 7, 30, 90 hari terakhir dan Historis')} className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#801b24] px-3 py-2.5 text-sm font-semibold text-white disabled:bg-slate-200 disabled:text-slate-500 disabled:cursor-not-allowed"><Sparkles size={16}/>{generationBusy?T('Generating intelligence…','Menghasilkan intelijen…'):testRefresh?T('Update Intelligence (Test)','Perbarui Intelijen (Uji Coba)'):ai?.status==='CURRENT'||ai?.status==='UPDATED_DATA'?T('Update Intelligence','Perbarui Intelijen'):T('Generate Intelligence','Hasilkan Intelijen')}</button>{(generationBusy||refreshing||initialLoading||generationStatus||ai?.enabled&&!ai?.can_generate)&&<p role="status" className="text-xs text-slate-500">{generationBusy?(generationProgress?T('Processing','Memproses')+' '+(generationProgress.index+1)+'/'+generationProgress.total+' · '+periodName(generationProgress.period):T('Preparing reporting periods…','Menyiapkan periode pelaporan…')):refreshing?T('Checking for updates…','Memeriksa pembaruan…'):initialLoading?T('Loading…','Memuat…'):generationStatus}{ai?.enabled&&!ai?.can_generate?' · '+T('National administrator generation only','Generasi khusus administrator nasional'):''}</p>}{report&&!generationBusy&&<div className="space-y-1 text-xs" role="status" data-testid="electoral-generation-report"><p className="text-slate-600">{readyCount}/{report.length} {T('periods ready','periode siap')}{emptyCount>0?' · '+emptyCount+' '+T('with no eligible data','tanpa data yang memenuhi syarat'):''}</p>{failedPeriods.map(failed=><p key={failed.period} className="text-amber-800">{periodName(failed.period)}: {generationFailure(failed)}</p>)}</div>}</div>
     </aside>
    </div>
   </div>
  </section>
  <section id="electoral-priorities" className={electoralPanel+' scroll-mt-4'} aria-label={T('Priority intelligence & actions','Intelijen prioritas dan tindakan')}>
   <header className="border-b border-slate-200 flex flex-wrap gap-3 items-center px-4 py-4"><span className="rounded-lg bg-[#f9e8e9] text-[#a52a2f] p-2.5"><ListChecks size={24}/></span><h2 className="text-xl font-semibold text-[#a52a2f] flex-1 min-w-0">{T('Priority intelligence & actions','Intelijen prioritas dan tindakan')}</h2><button type="button" disabled={!current} className={electoralButton+' !text-xs'} onClick={()=>open('all')}>{T('Explore all records','Jelajahi semua catatan')}<ChevronRight size={15}/></button></header>
   <div className="p-3 md:p-4 space-y-3">
    {generated&&!generated.output.priorities?.length&&typeof ai?.priority_input_records==='number'&&<p className="text-sm text-slate-600">{ai.priority_input_records===0?T('No eligible officer or strong AI violation signals in this selection.','Tidak ada sinyal pelanggaran petugas atau AI yang kuat dan memenuhi syarat pada pilihan ini.'):T('Eligible priority evidence records:','Catatan bukti prioritas yang memenuhi syarat:')+' '+fmt(ai.priority_input_records)+' · '+T('AI did not select a supported event.','AI tidak memilih peristiwa yang didukung bukti.')}</p>}
    <ElectoralGeneratedPriority canPrepareAssignment={!!access?.permissions?.add_intelligence} generated={generated} language={language} status={generationBusy?T('Generating intelligence…','Menghasilkan intelijen…'):generationStatus} onEvidence={card=>open('generatedEvidence',card)} onRelated={card=>open('related',card)}/>
    <p className="text-xs text-slate-500">{T('Priority entries are potential violations, not legal findings. Strong AI signals and eligible incomplete officer cases may inform this draft but remain excluded from operational totals and map counts.','Entri prioritas adalah potensi pelanggaran, bukan temuan hukum. Sinyal AI yang kuat dan kasus petugas yang belum lengkap serta memenuhi syarat dapat menjadi masukan draf ini, tetapi tetap dikecualikan dari total operasional dan hitungan peta.')}</p>
   </div>
  </section>
  <dialog ref={dialogue} aria-labelledby="electoral-drawer-title" onCancel={e=>{e.preventDefault();close()}} className="fixed inset-y-0 right-0 left-auto m-0 h-[100dvh] max-h-none w-full max-w-xl border-0 p-0 bg-white shadow-xl backdrop:bg-black/35">
   <div className="flex h-full flex-col"><header className="shrink-0 border-b border-slate-200 p-5 flex items-center justify-between gap-3"><div><p className="text-xs font-semibold text-[#236e64]">{selectedName}</p><h2 id="electoral-drawer-title" className="text-xl font-semibold">{['generatedEvidence','related'].includes(drawer?.kind)?drawer.group?.title?.[lang]:drawer?.kind==='evidence'&&drawer.group?groupTitle(drawer.group,language):drawer?.kind==='region'?T('Intelligence details','Rincian intelijen'):drawer?.kind==='pendingViolation'?drawer.group?.missingGroup?pendingViolationTitle(drawer.group.missingGroup,T):T('Eligible pending evidence','Bukti tertunda memenuhi syarat'):drawer?.kind==='case'?T('Source evidence','Bukti sumber'):drawer?.kind==='all'?T('All matching evidence','Semua bukti yang cocok'):T('All intelligence groups','Semua kelompok intelijen')}</h2></div><button type="button" aria-label={T('Close','Tutup')} onClick={close} className="p-2 rounded-md border"><X size={20}/></button></header>
    <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-3">{generatedDrawer?<><ElectoralEvidenceList response={generatedDetail} offset={offset} setOffset={setOffset} language={language} access={access} selectedKeys={selectedKeys} onToggle={drawer.kind==='related'&&access?.permissions?.add_intelligence?key=>setSelectedKeys(old=>old.includes(key)?old.filter(k=>k!==key):[...old,key]):undefined}/>{drawer.kind==='related'&&access?.permissions?.add_intelligence&&<div className="rounded-lg border-[1.5px] border-[#c1cbd4] p-3 space-y-2"><p className="text-sm">{T('Select reviewed evidence for this assignment. No case is created until you save or send it.','Pilih bukti yang telah ditinjau. Kasus dibuat hanya setelah disimpan atau dikirim.')}</p>{selectedKeys.length>0?<Link to="/case-management" state={{caseDeskDraft:makeDeskHandoff({domain:'electoral',accessId:access?.id,card:drawer.group,index:generated.output.priorities.indexOf(drawer.group),signature:ai.signature,selection:scopedParams,rows:drawerRows.filter(r=>selectedKeys.includes(r.campaign_id+':'+r.result_id)),language})}} className="inline-flex rounded-md bg-[#801b24] text-white font-semibold px-3 py-2 text-sm">{T('Continue to Prepare Assignment','Lanjutkan ke Siapkan Penugasan')}</Link>:<p className="text-sm text-slate-500">{T('Select at least one record.','Pilih setidaknya satu catatan.')}</p>}</div>}</>:detailKind?<>{drawer?.kind==='all'&&pendingInsights?.total>0&&<button type="button" className={electoralButton} onClick={()=>open('pendingViolation')}>{T('View eligible pending evidence','Lihat bukti tertunda yang memenuhi syarat')} · {fmt(pendingInsights.total)}</button>}{drawer?.kind==='evidence'&&<button type="button" className={electoralButton} onClick={()=>open('groups')}>{T('Back to all groups','Kembali ke semua kelompok')}</button>}<ElectoralEvidenceList response={detail} offset={offset} setOffset={setOffset} language={language} access={access}/></>:drawer?.kind==='region'&&province&&current?<RegionalIntelligenceBrief summary={current} province={province} language={language} periodLabel={periodLabel} topic={topic} onGroup={g=>open('evidence',g)} onRelated={()=>open('groups')}/>:current?<><p className="text-sm text-slate-600">{fmt(current.eligible_cases)} {T('eligible records · groups may overlap','catatan memenuhi syarat · kelompok dapat beririsan')}</p>{groups.length?groups.map(g=><button type="button" key={g.id} className={electoralButton+' w-full !justify-between text-left'} onClick={()=>open('evidence',g)}><span>{groupTitle(g,language)}</span><span className="text-xs text-slate-500 flex items-center gap-1">{fmt(g.total)}<ChevronRight size={15}/></span></button>):<p className="text-sm text-slate-500">{T('No matching groups.','Tidak ada kelompok yang cocok.')}</p>}</>:<p role="status" className="text-sm text-slate-500">{status}</p>}</div><footer className="border-t border-slate-200 p-4"><button type="button" className={electoralButton+' w-full'} onClick={close}>{T('Return to Electoral Intelligence','Kembali ke Intelijen Pemilu')}</button></footer>
   </div>
  </dialog>
 </main>
}
