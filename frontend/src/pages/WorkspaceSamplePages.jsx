import {useEffect,useMemo,useRef,useState} from 'react';
import {useOutletContext} from 'react-router-dom';
import {Map,MapPin,FileText,RefreshCw,ChevronRight,Plus,Minus,RotateCcw,Maximize,Minimize,X} from 'lucide-react';
import {useLiveSummary,reportingBounds,summaryStatus,groupTitle} from '@/components/intel/CommandCentreLive';
import ExecutiveSituationBriefing from '@/components/intel/ExecutiveSituationBriefing';
import RegionalIntelligenceBrief from '@/components/intel/RegionalIntelligenceBrief';
import RegionalProvinceCombobox from '@/components/intel/RegionalProvinceCombobox';
import {PROVINCES} from '@/components/intel/officerDecisionReferences.mjs';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {regionalCount,regionalCoverage,regionalBand,regionalColors,regionalViewBox} from '@/lib/commandCentreRegional.mjs';
import {priorityGroups,groupGuidance,prioritySourceSubjects} from '@/lib/commandCentrePriority.mjs';
import {Link} from 'react-router-dom';
import {Radio,Users,Shield,BookOpen,ArrowRight,Briefcase,Sparkles,Newspaper} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';

// Remaining sample workspaces are fictional, static, and independent of the operational system.
// Electoral Intelligence is implemented separately below using the authorized read-only summary.
const domains={
 bawaslu:{name:['BAWASLU Intelligence','Intelijen BAWASLU'],icon:Shield,topics:[['Public guidance','Panduan publik'],['Service accessibility','Akses layanan'],['Institutional information','Informasi kelembagaan']],numbers:[18,12,6]},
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
 if(section==='electoral')return <ElectoralWorkspace/>;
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
const electoralPanel='rounded-[10px] border border-[#dfe4e8] bg-white min-w-0';
const electoralButton='inline-flex items-center justify-center gap-2 rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-slate-50 disabled:opacity-50 disabled:cursor-not-allowed';
const electoralGreen='inline-flex items-center justify-center gap-2 rounded-[7px] bg-[#236e64] px-3 py-2 text-sm font-semibold text-white hover:bg-[#195b52] disabled:opacity-50 disabled:cursor-not-allowed';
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
  <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="flex items-center gap-2 font-semibold text-base"><Map size={17} className="text-[#236e64]"/>{T('Intelligence map','Peta intelijen')}</h3><button type="button" className={electoralButton+' !py-1.5 !text-xs'} onClick={()=>onChoose('')}>{T('All authorized regions','Semua wilayah dalam cakupan')}</button></div>
  <div className="relative rounded-lg border border-[#dce5e8] bg-[#f0f5f6] overflow-hidden">
   <div className="absolute right-2 top-2 z-10 flex flex-col bg-white rounded-md border shadow-sm">
    {[[Plus,T('Zoom in','Perbesar'),()=>setZoom(z=>Math.min(4,z*1.5)),zoom>=4],[Minus,T('Zoom out','Perkecil'),()=>setZoom(z=>Math.max(1,z/1.5)),zoom<=1],[RotateCcw,T('Reset zoom','Atur ulang zoom'),()=>setZoom(1),zoom===1],[fullscreen?Minimize:Maximize,T('Fullscreen map','Peta layar penuh'),toggle,!document.fullscreenEnabled]].map(([Icon,label,fn,disabled])=><button type="button" key={label} aria-label={label} title={label} disabled={disabled} onClick={fn} className="p-2 hover:bg-slate-100 disabled:opacity-40"><Icon size={16}/></button>)}
   </div>
   {mapError?<p role="alert" className="p-8 text-sm text-slate-600">{T('Map unavailable. Use the province selector.','Peta tidak tersedia. Gunakan pilihan provinsi.')}</p>:!geo?<p className="py-20 text-center text-sm text-slate-500">{T('Loading province boundaries…','Memuat batas provinsi…')}</p>:<svg viewBox={regionalViewBox(zoom,center).join(' ')} role="group" aria-label={T('Indonesia province map','Peta provinsi Indonesia')} className={'w-full h-auto '+(fullscreen?'max-h-[75vh]':'min-h-[210px]')}>
    {geo.map(f=>{const p=allowed.find(x=>x.code===f.code),name=PROVINCES.find(x=>x.code===f.code)?.name||f.code,n=p?count(p,'mentions'):null;return <path key={f.code} d={f.d} fill={!p?'#edf1f2':regionalColors[regionalBand(n)]} stroke={selected===f.code?'#176b68':'white'} strokeWidth={selected===f.code?2.5:1} vectorEffect="non-scaling-stroke" fillRule="evenodd" role={p?'button':undefined} tabIndex={p?0:undefined} aria-pressed={p?selected===f.code:undefined} aria-label={name} className={p?'cursor-pointer hover:stroke-[#176b68] focus-visible:stroke-[#176b68]':''} onClick={()=>p&&onChoose(p.code)} onMouseEnter={()=>p&&setHover(p.code)} onMouseLeave={()=>setHover('')} onFocus={()=>p&&setHover(p.code)} onBlur={()=>setHover('')} onKeyDown={e=>{if(p&&(e.key==='Enter'||e.key===' ')){e.preventDefault();onChoose(p.code)}}}><title>{name} {p?fmt(n):T('Outside assigned scope','Di luar cakupan')}</title></path>})}
    {summary&&geo.filter(f=>allowed.some(p=>p.code===f.code&&count(p,'provinces')>0)).map(f=><g key={'j'+f.code} transform={'translate('+f.center.join(' ')+')'} pointerEvents="none"><circle r={7/zoom} fill="white" stroke="#236e64" strokeWidth={1.6/zoom}/><circle r={3/zoom} fill="#236e64"/></g>)}
   </svg>}
   <p className="border-t bg-white/90 px-3 py-2 text-xs text-slate-600" aria-live="polite">{active?active.name+' · '+fmt(count(active,'mentions'))+' '+T('source mentions','penyebutan sumber')+' · '+fmt(count(active,'provinces'))+' '+T('jurisdiction records','catatan yurisdiksi'):T('Select a province to explore related intelligence.','Pilih provinsi untuk menjelajahi intelijen terkait.')}</p>
  </div>
  <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs text-slate-600"><strong>{T('Source mentions','Penyebutan sumber')}</strong>{regionalColors.map((color,i)=><span key={color} className="flex items-center gap-1"><i className="h-3 w-3 rounded-sm border" style={{backgroundColor:color}}/>{i===0?summary?'0':T('Unavailable','Tidak tersedia'):['','1–5','6–15','16+'][i]}</span>)}<span className="flex items-center gap-1"><i className="h-3 w-3 rounded-full border-2 border-[#236e64]"/>{T('Recorded jurisdiction','Yurisdiksi tercatat')}</span></div>
  <p className="text-[11px] text-slate-500">{T('Coverage, not risk. Markers indicate province-level jurisdiction, not incident sites.','Cakupan, bukan risiko. Penanda menunjukkan yurisdiksi provinsi, bukan lokasi kejadian.')} <a className="underline" href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">{T('Simplified boundaries','Batas disederhanakan')}</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>.</p>
 </section>
}
function electoralStage(stage,T){
 const labels={
  SAVED_AI_MONITORING:T('Saved AI assessment · monitoring','Penilaian AI tersimpan · pemantauan'),
  OFFICER_REVIEWED:T('Officer reviewed','Ditinjau petugas'),
  AI_REVIEW_REQUIRED:T('AI assessment · review required','Penilaian AI · perlu ditinjau'),
  OFFICER_FIELDS_INCOMPLETE:T('Pending · potential violation','Tertunda · potensi pelanggaran'),
  OFFICER_DECISION_STALE:T('Officer decision needs revalidation','Keputusan petugas perlu divalidasi ulang')
 };
 return labels[stage]||T('Review status unavailable','Status tinjauan tidak tersedia');
}
function pendingViolationTitle(key,T){
 return key==='incident_jurisdiction'?T('Incident jurisdiction incomplete','Wilayah kejadian belum lengkap'):T('Involved parties incomplete','Pihak terkait belum lengkap');
}
function electoralMissing(key,T){
 return ({country:T('Country','Negara'),province:T('Province','Provinsi'),involved_party:T('Involved party and role','Pihak terkait dan peran')})[key]||key;
}
function ElectoralEvidenceList({response,offset,setOffset,language,access}){
 const T=(en,id)=>language==='id'?id:en,e=response.data?.evidence;
 if(!e)return <p role="status" className="text-sm text-slate-600">{summaryStatus(response,T)}</p>;
 const safeUrl=url=>{try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
 return <div data-testid="electoral-evidence-list" className="space-y-3">
  <p className="text-sm font-medium">{e.total} {T('matching records','catatan cocok')}</p>
  {e.items.map(r=>{
   const alert=r.source_stage&&!['SAVED_AI_MONITORING','OFFICER_REVIEWED'].includes(r.source_stage),officer=r.officer_review;
   return <article key={r.campaign_id+':'+r.result_id} className="rounded-lg border border-[#dfe4e8] p-3 space-y-2">
    <p className={'text-xs font-semibold '+(alert?'text-amber-800':'text-[#236e64]')}>{electoralStage(r.source_stage,T)}</p>
    <p className="text-sm font-semibold">{r.campaign_name} · {r.platform} · #{r.result_id}</p>
    <p className="text-xs text-slate-500">{r.published_at||T('Publication date unavailable','Tanggal publikasi belum tersedia')}</p>
    {r.assessment_version!=null&&<p className="text-xs text-slate-500">{T('Saved assessment version','Versi penilaian tersimpan')}: {r.assessment_version}{r.assessment_model?' · '+r.assessment_model:''}</p>}
    {r.ai_relevance&&<div className="rounded-md bg-slate-50 border p-2.5 space-y-1"><p className="text-xs font-semibold text-slate-700">{T('Saved AI assessment','Penilaian AI tersimpan')}</p><p className="text-xs">{T('Election relevance','Relevansi pemilu')}: {r.ai_relevance.replaceAll('_',' ')}</p><p className="text-xs">{T('Violation screening','Pemeriksaan pelanggaran')}: {r.ai_screening?.replaceAll('_',' ')||'—'}</p><p className="text-xs">{T('Source-supported potential signals','Sinyal potensial didukung sumber')}: {r.ai_signal_count??'—'}</p>{r.topics?.length>0&&<p className="text-xs">{T('AI topics','Topik AI')}: {r.topics.join(' · ')}</p>}</div>}
    <p className="text-sm break-words">{r.excerpt||T('No saved source excerpt','Tidak ada kutipan sumber tersimpan')}</p>
    {officer&&<div className="rounded-md bg-[#f6f7f9] border p-2.5 space-y-1"><p className="text-xs font-semibold text-[#236e64]">{T('Latest current officer decision','Keputusan petugas terkini')} · #{officer.decision_revision}</p><p className="text-sm">{officer.election_relevance?.replaceAll('_',' ')}{officer.violation_assessment?' · '+officer.violation_assessment.replaceAll('_',' '):''}{officer.correction_basis?' · '+groupTitle({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:officer.correction_basis},language):''}</p>{officer.violation_rationale&&<p className="text-sm break-words">{T('Officer rationale:','Alasan petugas:')} {officer.violation_rationale}</p>}{officer.relevance_rationale&&<p className="text-sm break-words">{T('Relevance rationale:','Alasan relevansi:')} {officer.relevance_rationale}</p>}{officer.additional_information&&<p className="text-sm break-words">{T('Additional information:','Informasi tambahan:')} {officer.additional_information}</p>}</div>}
    {!!r.missing_fields?.length&&<p className="text-xs font-medium text-amber-800">{T('Missing for operational routing:','Belum lengkap untuk alur operasional:')} {r.missing_fields.map(k=>electoralMissing(k,T)).join(' · ')}</p>}
    {r.province&&<p className="text-xs">{T('Officer-recorded jurisdiction:','Yurisdiksi tercatat petugas:')} {r.province}</p>}
    {!!r.mentions?.length&&<p className="text-xs">{T('Source mentions:','Penyebutan sumber:')} {r.mentions.join(', ')}</p>}
    <div className="flex flex-wrap gap-3">{safeUrl(r.source_url)&&<a href={safeUrl(r.source_url)} target="_blank" rel="noopener noreferrer" className="text-sm font-semibold text-[#236e64] hover:underline">{T('Open original source','Buka sumber asli')}</a>}{access?.permissions?.view_intelligence&&<Link to={'/inbox?gate1=1&campaign_id='+encodeURIComponent(r.campaign_id)+'&result_id='+encodeURIComponent(r.result_id)} className="text-sm font-semibold text-[#801b24] hover:underline">{T('Open Human Review','Buka Tinjauan Petugas')}</Link>}</div>
   </article>
  })}
  {!e.items.length&&<p className="text-sm text-slate-500">{T('No records match the selection.','Tidak ada catatan sesuai pilihan.')}</p>}
  <div className="flex justify-between gap-2"><button className={electoralButton} disabled={!offset} type="button" onClick={()=>setOffset(o=>Math.max(0,o-10))}>{T('Previous','Sebelumnya')}</button><button className={electoralButton} disabled={!e.has_more} type="button" onClick={()=>setOffset(o=>o+10)}>{T('Next','Berikutnya')}</button></div>
 </div>
}
function ElectoralPriority({g,index,language,onEvidence}){
 const T=(en,id)=>language==='id'?id:en,guide=groupGuidance(g,language,true),subjects=prioritySourceSubjects(g,language,true),verify=g.type==='verify';
 const fmt=n=>Number.isFinite(n)?n.toLocaleString(language==='id'?'id-ID':'en-US'):'—';
 const officer=g.sample_officer_review,officerText=officer?.violation_rationale||officer?.additional_information||officer?.relevance_rationale;
 return <article id={'cc-priority-'+(index+1)} className={electoralPanel+' flex flex-col gap-4 p-4 scroll-mt-5'} data-testid="electoral-priority-card">
  <div className="flex flex-wrap justify-between gap-2 text-xs"><span className={'rounded-full px-2 py-1 font-semibold '+(verify?'bg-amber-50 text-amber-800':'bg-[#edf5f1] text-[#236e64]')}>{verify?T('Officer-classified · verify','Klasifikasi petugas · verifikasi'):T('Monitoring · clarify','Pemantauan · klarifikasi')}</span><span className="text-slate-500">{fmt(g.total)} {T('records','catatan')}</span></div>
  <div><h4 className="font-semibold text-lg leading-snug break-words">{guide.title||groupTitle(g,language)}</h4><p className="mt-1 text-xs text-slate-500">{T('Saved topic','Topik tersimpan')}: {groupTitle(g,language)}</p><p className="text-xs text-slate-500 mt-1">{fmt(g.direct)} {T('AI monitoring','pemantauan AI')} · {fmt(g.reviewed)} {T('officer reviewed','ditinjau petugas')}</p></div>
  <div className="rounded-lg bg-[#f0f6f3] border border-[#dce7e2] p-3 space-y-2"><h5 className="font-semibold text-sm text-[#236e64]">{T('What the evidence shows','Yang ditunjukkan bukti')}</h5><p className="text-sm leading-relaxed break-words">{verify&&officerText?officerText:g.sample_annotation?.description||(verify?T('Officer decisions identify a potential violation category. Examine original evidence before drawing a conclusion.','Keputusan petugas mengidentifikasi kategori potensi pelanggaran. Periksa bukti asli sebelum menarik kesimpulan.'):T('Records share a saved topic or concern label. No source-level annotation is available for this group.','Catatan berbagi label topik atau perhatian tersimpan. Anotasi tingkat sumber belum tersedia untuk kelompok ini.'))}</p>{subjects.length>0&&<div className="flex flex-wrap gap-1.5">{subjects.map(s=><span key={s.label} className="rounded bg-white border border-[#dce7e2] px-2 py-1 text-xs">{s.label}</span>)}</div>}<p className="text-xs text-slate-500">{verify&&officerText?T('One current officer rationale · not a legal finding.','Satu alasan petugas terkini · bukan temuan hukum.'):T('Saved annotation / phrase matches, not verified events.','Anotasi tersimpan / kecocokan frasa, bukan kejadian terverifikasi.')}</p></div>
  <div><h5 className="text-sm font-semibold">{T('Why it matters','Mengapa penting')}</h5><p className="mt-1 text-sm text-slate-600 leading-relaxed">{guide.why}</p></div>
  <div className="rounded-lg border border-[#e4e7eb] bg-[#fafafa] p-3 space-y-2"><h5 className="text-sm font-semibold text-[#236e64]">{T('Recommended action','Rekomendasi tindakan')}</h5><p className="text-sm leading-relaxed">{guide.steps?.[0]||T('Review original evidence.','Tinjau bukti asli.')}</p><div className="border-t pt-2"><h5 className="text-xs font-semibold">{T('Expected outcome','Hasil yang diharapkan')}</h5><p className="text-sm text-slate-600 mt-1">{guide.outcome}</p></div></div>
  <details className="border-t pt-3"><summary className="cursor-pointer text-sm font-semibold">{T('Verification checklist & unknowns','Checklist verifikasi dan hal yang belum diketahui')}</summary><p className="text-sm text-slate-600 mt-2">{T('Event timing, relationships and developments require verification. No legal finding or urgency rating is implied.','Waktu kejadian, hubungan dan perkembangan perlu diverifikasi. Bukan temuan hukum atau peringkat urgensi.')}</p><ol className="list-decimal pl-5 mt-2 space-y-1 text-sm text-slate-600">{(guide.steps||[]).map((s,i)=><li key={i}>{s}</li>)}</ol></details>
  <button className={electoralButton+' mt-auto w-full'} type="button" onClick={onEvidence}>{T('View evidence','Lihat bukti')}<ChevronRight size={16}/></button>
 </article>
}
function ElectoralWorkspace(){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const {access}=useOutletContext();
 const [period,setPeriod]=useState('all'),[from,setFrom]=useState(''),[to,setTo]=useState(''),[topic,setTopic]=useState(''),[reload,setReload]=useState(0),[provinceCode,setProvinceCode]=useState('');
 const [drawer,setDrawer]=useState(null),[offset,setOffset]=useState(0);
 const dialogue=useRef(null),trigger=useRef(null);
 const allowed=useMemo(()=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)),[access?.geographic_scope,access?.province]);
 const province=allowed.find(p=>p.code===provinceCode);
 const national=access?.geographic_scope==='Nationwide';
 const scope=national?T('Indonesia — National','Indonesia — Nasional'):[access?.regency_city,access?.province].filter(Boolean).join(', ')||T('Assigned scope','Cakupan penugasan');
 const selectedName=province?.name||scope;
 const date=reportingBounds(period,from,to),params=date?{...date,electoral_workspace:true,...(topic?{topic}:{})}:null;
 const main=useLiveSummary(access,params,reload);
 const scopedParams=params&&province?{...params,region:province.name,region_basis:'either'}:params;
 const regional=useLiveSummary(access,province?scopedParams:null,reload);
 const result=province?regional:main,summary=main.data?.operations,current=result.data?.operations;
 const groups=current?.groups||[],preview=priorityGroups(groups);
 const extra=groups.filter(g=>g.type==='verify'&&!preview.some(p=>p.id===g.id)&&g.total>0);
 const alerts=current?.review_alerts,pendingInsights=current?.additional_violation_insights;
 const pendingGroups=Object.entries(pendingInsights?.by_missing_group||{}).filter(([,n])=>n>0);
 const coverage=regionalCoverage(summary,allowed);
 const fmt=n=>typeof n==='number'&&Number.isFinite(n)?n.toLocaleString(language==='id'?'id-ID':'en-US'):'—';
 const choices=allowed.map(p=>({value:p.code,label:p.name,search:[p.code,p.en].join(' ')}));
 const status=summaryStatus(result,T);
 const topics=main.data?.filter_options?.operations?.topics||[];
 const detailKind=drawer?.kind==='evidence'&&drawer.group?'group':drawer?.kind==='alerts'?'review_alert':drawer?.kind==='pendingViolation'?'additional_violation':drawer?.kind==='all'?'all':'';
 const detailParams=detailKind&&scopedParams?{...scopedParams,detail_view:'operations',detail_kind:detailKind,detail_key:detailKind==='group'?drawer.group.id:detailKind==='review_alert'?drawer.group?.status||'':detailKind==='additional_violation'?drawer.group?.missingGroup||'':'',detail_offset:offset}:null;
 const detail=useLiveSummary(access,detailParams,reload);
 // Re-read on return to this browser tab; no polling or AI reruns.
 useEffect(()=>{const visible=()=>{if(document.visibilityState==='visible')setReload(r=>r+1)};document.addEventListener('visibilitychange',visible);return()=>document.removeEventListener('visibilitychange',visible)},[]);
 const open=(kind,group=null)=>{if(!dialogue.current?.open)trigger.current=document.activeElement;setOffset(0);setDrawer({kind,group})};
 const close=()=>{setDrawer(null);requestAnimationFrame(()=>trigger.current?.focus?.())};
 useEffect(()=>{if(drawer&&!dialogue.current?.open)dialogue.current?.showModal();else if(!drawer&&dialogue.current?.open)dialogue.current.close()},[drawer]);
 const choose=code=>{if(code===''||allowed.some(p=>p.code===code)){setProvinceCode(code);setDrawer(null)}};
 const reset=()=>{setPeriod('all');setFrom('');setTo('');setTopic('');choose('')};
 const countAll=field=>summary&&summary[field]?allowed.reduce((n,p)=>n+regionalCount(summary[field],p.name),0):null;
 const mentionCount=province?summary?regionalCount(summary.mentions,province.name):null:countAll('mentions');
 const jurisdictionCount=province?summary?regionalCount(summary.provinces,province.name):null:countAll('provinces');
 const statRows=[[Map,T('Regions mentioned','Wilayah disebutkan'),coverage?.mentions],[MapPin,T('Recorded jurisdictions','Yurisdiksi tercatat'),coverage?.jurisdictions],[FileText,national?T('National records','Catatan nasional'):T('Authorized records','Catatan dalam cakupan'),summary?.eligible_cases]];
 const periodLabel=period==='custom'?from+' – '+to:T(...(periods.find(p=>p[0]===period)||periods[3]).slice(1));
 return <main data-testid="electoral-intelligence-live" data-i18n-exempt="true" className="mx-auto max-w-[1480px] space-y-4 text-[#202a36]">
  <header className="rounded-[10px] bg-[#801b24] px-5 py-5 md:px-7 md:py-6 text-white"><p className="text-[11px] font-semibold uppercase tracking-[.13em] text-white/85">{T('Electoral operations','Operasi pemilu')}</p><h1 className="mt-1 text-[27px] leading-tight font-bold">{T('Electoral Intelligence','Intelijen Pemilu')}</h1><p className="mt-2 text-sm text-white/90">{T('Understand the situation. Examine the evidence. Coordinate supervision.','Pahami situasi. Periksa bukti. Koordinasikan pengawasan.')}</p></header>
  <section aria-label={T('Intelligence filters','Filter intelijen')} className={electoralPanel+' p-4 space-y-3'}><h2 className="font-semibold text-base">{T('Intelligence filters','Filter intelijen')}</h2>
   <div className="grid gap-3 md:grid-cols-3">
    <label className="text-xs font-semibold text-slate-600">{T('Supervision jurisdiction','Yurisdiksi pengawasan')}<select disabled className={electoralInput}><option>{scope}</option></select></label>
    <label className="text-xs font-semibold text-slate-600">{T('Reporting period','Periode pelaporan')}<select className={electoralInput} value={period} onChange={e=>{setPeriod(e.target.value);setDrawer(null)}}>{periods.map(([v,en,id])=><option key={v} value={v}>{T(en,id)}</option>)}</select></label>
    <label className="text-xs font-semibold text-slate-600">{T('Issue focus','Fokus isu')}<select className={electoralInput} value={topic} disabled={!main.data&&!topic} onChange={e=>{setTopic(e.target.value);setDrawer(null)}}><option value="">{T('All saved topics','Semua topik tersimpan')}</option>{[...new Set([...topics,...(topic?[topic]:[])])].map(t=><option key={t} value={t}>{/^[A-Z][A-Z_]+$/.test(t)?groupTitle({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:t},language):t}</option>)}</select></label>
    {period==='custom'&&<><label className="text-xs font-semibold">{T('From','Dari')}<input type="date" className={electoralInput} value={from} max={to||undefined} onChange={e=>{setFrom(e.target.value);setDrawer(null)}}/></label><label className="text-xs font-semibold">{T('To','Sampai')}<input type="date" className={electoralInput} value={to} min={from||undefined} onChange={e=>{setTo(e.target.value);setDrawer(null)}}/></label></>}
   </div><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs text-slate-500">{T('Publication date (UTC)','Tanggal publikasi (UTC)')}</p><div className="flex flex-wrap gap-2"><button type="button" className={electoralButton+' !text-xs'} onClick={reset}>{T('Reset filters','Atur ulang filter')}</button><button type="button" className={electoralButton+' !text-xs'} disabled={!params||main.state==='loading'} onClick={()=>{setDrawer(null);setReload(r=>r+1)}}><RefreshCw size={14}/>{T('Refresh intelligence','Segarkan intelijen')}</button></div></div>
  </section>
  {(main.state!=='ready'||result.state!=='ready')&&<p role={main.state==='error'||result.state==='error'?'alert':'status'} className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">{summaryStatus(main.state!=='ready'?main:result,T)} {T('No substitute figures are shown.','Tidak ada angka pengganti yang ditampilkan.')}</p>}
  <section className={electoralPanel} aria-label={T('Electoral Intelligence & Supervision','Intelijen dan Pengawasan Pemilu')}>
   <header className="border-b border-[#dfe4e8] flex flex-wrap gap-3 items-center px-4 py-4"><span className="rounded-lg bg-[#edf5f1] text-[#236e64] p-2.5"><Map size={22}/></span><h2 className="text-xl font-semibold flex-1 min-w-0">{T('Electoral Intelligence & Supervision','Intelijen dan Pengawasan Pemilu')}</h2><span className="rounded-full border border-[#dfe4e8] bg-slate-50 px-3 py-1.5 text-xs font-semibold">{selectedName}</span></header>
   <div className="p-3 md:p-4 space-y-5">
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1.8fr)_minmax(250px,1fr)] items-start">
     <div className="space-y-3 min-w-0"><div className="grid grid-cols-3 gap-2">{statRows.map(([Icon,label,value])=><article key={label} className={electoralPanel+' p-3 min-w-0'}><div className="flex justify-between items-center gap-1 text-[#236e64]"><Icon size={18}/><span className="text-[10px] text-slate-500">{national?T('National','Nasional'):T('Assigned','Penugasan')}</span></div><p className="text-2xl md:text-3xl font-semibold tabular-nums leading-tight mt-2">{fmt(value)}</p><p className="mt-1 text-xs font-semibold text-slate-600 break-words">{label}</p></article>)}</div><ElectoralMap summary={summary} allowed={allowed} selected={province?.code||''} onChoose={choose} T={T} fmt={fmt}/></div>
     <aside className={electoralPanel+' p-4 space-y-4'}><h3 className="font-semibold text-lg">{T('Intelligence overview','Ringkasan intelijen')}</h3><div><p className="text-xs font-semibold text-slate-600">{T('Country / province','Negara / provinsi')}</p><RegionalProvinceCombobox testId="electoral-province" value={province?.code||''} options={choices} onChange={choose} disabled={!allowed.length} language={language} label={T('Country / province','Negara / provinsi')} placeholder={national?T('All Indonesia','Seluruh Indonesia'):scope}/></div>
      <div><p className="text-[10px] uppercase tracking-wider font-semibold text-slate-500">{T('Selected coverage','Cakupan terpilih')}</p><h4 className="text-lg font-semibold mt-1">{selectedName}</h4></div>
      <div className="grid grid-cols-2 gap-2"><div className="rounded-lg bg-[#edf5f1] p-3"><p className="text-xs text-[#236e64]">{T('Source mentions','Penyebutan sumber')}</p><p className="text-2xl font-semibold text-[#236e64] tabular-nums">{fmt(mentionCount)}</p><p className="text-[11px] text-slate-500">{province?T('Related records','Catatan terkait'):T('Province associations','Asosiasi provinsi')}</p></div><div className="rounded-lg bg-[#eff5fa] p-3"><p className="text-xs text-[#42698b]">{T('Recorded jurisdiction','Yurisdiksi tercatat')}</p><p className="text-2xl font-semibold text-[#42698b] tabular-nums">{fmt(jurisdictionCount)}</p><p className="text-[11px] text-slate-500">{T('Officer-classified','Klasifikasi petugas')}</p></div></div>
      <div className="rounded-lg border border-[#e2e7e5] p-3 space-y-2" data-testid="electoral-source-breakdown"><h4 className="font-semibold text-sm">{T('Intelligence sources','Sumber intelijen')}</h4><div className="flex justify-between gap-3 text-sm"><span>{T('Saved AI monitoring','Pemantauan AI tersimpan')}</span><b className="tabular-nums">{fmt(current?.direct_records)}</b></div><div className="flex justify-between gap-3 text-sm"><span>{T('Officer reviewed','Ditinjau petugas')}</span><b className="tabular-nums">{fmt(current?.reviewed_cases)}</b></div><div className="border-t pt-2 flex justify-between gap-3 text-sm text-amber-800"><span>{T('Separate review alerts','Peringatan tinjauan terpisah')}</span><b className="tabular-nums">{fmt(alerts?.total)}</b></div></div>
      <div className="rounded-lg border border-[#e2e7e5] p-3 space-y-3"><h4 className="font-semibold text-sm">{T('What the sources discuss','Topik yang dibahas sumber')}</h4>{current?preview.length?preview.map(g=><div key={g.id} className="space-y-1"><div className="flex justify-between gap-2 text-xs"><span className="min-w-0 break-words">{groupTitle(g,language)}</span><strong>{fmt(g.total)}</strong></div><div className="h-2 rounded-full bg-slate-100 overflow-hidden"><div className="h-full rounded-full bg-[#236e64]" style={{width:Math.min(100,100*g.total/Math.max(1,current.eligible_cases||1))+'%'}}/></div></div>):<p className="text-sm text-slate-500">{T('No classified groups for this selection.','Tidak ada kelompok terklasifikasi untuk pilihan ini.')}</p>:<p className="text-sm text-slate-500">{status}</p>}<p className="text-xs text-slate-500">{T('Topics may overlap; mentions alone do not establish incident location.','Topik dapat tumpang tindih; penyebutan saja tidak menetapkan lokasi kejadian.')}</p></div>
      <div className="grid gap-2"><button type="button" className={electoralButton} disabled={!current} onClick={()=>open('region')}>{T('View intelligence details','Lihat rincian intelijen')}<ChevronRight size={16}/></button><button type="button" className={electoralGreen} disabled={!current} onClick={()=>document.getElementById('electoral-priorities')?.scrollIntoView({behavior:'smooth',block:'start'})}>{T('View related intelligence','Lihat intelijen terkait')}<ChevronRight size={16}/></button></div>
     </aside>
    </div>
    <section className={electoralPanel}><div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3"><h3 className="text-lg font-semibold">{T('Situation briefing','Ringkasan situasi')}</h3><span className="text-xs text-slate-500">{selectedName}</span></div><div className="p-4"><ExecutiveSituationBriefing current={current} status={status} operations language={language} historical={period==='all'} groups={preview}/></div></section>
    <section id="electoral-priorities" className="scroll-mt-4 space-y-3"><div className="flex flex-wrap justify-between items-center gap-3"><div><h3 className="text-lg font-semibold">{T('Priority intelligence & actions','Intelijen prioritas dan tindakan')}</h3><p className="text-xs text-slate-500 mt-1">{selectedName} · {fmt(current?.eligible_cases)} {T('related records','catatan terkait')} · {current?fmt(groups.length):'—'} {T('issue groups','kelompok isu')}</p></div><button type="button" disabled={!current} className={electoralButton+' !text-xs'} onClick={()=>open('all')}>{T('Explore all records','Jelajahi semua catatan')}<ChevronRight size={15}/></button></div><div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">{preview.map((g,i)=><ElectoralPriority key={g.id} g={g} index={i} language={language} onEvidence={()=>open('evidence',g)}/>)}</div>{!preview.length&&<p className={electoralPanel+' p-4 text-sm text-slate-500'}>{current?T('No classified priority intelligence for these filters.','Tidak ada intelijen prioritas terklasifikasi untuk filter ini.'):status}</p>}</section>
    <section className="rounded-[10px] border border-[#e8dfcf] bg-[#fcfaf5] p-4 space-y-3"><div><h3 className="text-lg font-semibold">{T('Additional Violation Insights','Wawasan Pelanggaran Tambahan')}</h3><p className="text-sm text-slate-600">{T('Other officer-identified potential violations, including Pending cases with exactly one required section incomplete.','Potensi pelanggaran lain yang diidentifikasi petugas, termasuk kasus Tertunda dengan tepat satu bagian wajib belum lengkap.')}</p></div>{current?(extra.length||pendingGroups.length)?<div className="grid md:grid-cols-2 gap-3">{pendingGroups.map(([missingGroup,total])=><article key={missingGroup} data-testid="electoral-pending-violation-insight" className={electoralPanel+' p-3 space-y-2 border-amber-200'}><div className="flex items-start justify-between gap-2"><h4 className="font-semibold">{pendingViolationTitle(missingGroup,T)}</h4><span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">{T('Pending','Tertunda')}</span></div><p className="text-sm text-slate-600">{missingGroup==='incident_jurisdiction'?T('Involved parties are recorded; the incident jurisdiction still needs completion.','Pihak terkait telah dicatat; wilayah kejadian masih perlu dilengkapi.'):T('Incident jurisdiction is recorded; involved parties still need completion.','Wilayah kejadian telah dicatat; pihak terkait masih perlu dilengkapi.')}</p><p className="text-sm font-semibold text-amber-900">{fmt(total)} {T('pending cases','kasus tertunda')}</p><button type="button" className={electoralButton+' !text-xs'} onClick={()=>open('pendingViolation',{missingGroup})}>{T('View evidence','Lihat bukti')}<ChevronRight size={14}/></button></article>)}{extra.map(g=><article key={g.id} className={electoralPanel+' p-3 space-y-2'}><h4 className="font-semibold">{groupTitle(g,language)}</h4><p className="text-sm text-slate-600">{g.sample_officer_review?.violation_rationale||g.sample_officer_review?.additional_information||g.sample_officer_review?.relevance_rationale||T('Review the saved officer classification and source evidence.','Tinjau klasifikasi petugas dan bukti sumber tersimpan.')}</p><p className="text-xs font-medium text-amber-800">{T('Potential violation · needs verification','Potensi pelanggaran · perlu verifikasi')} · {fmt(g.total)} {T('records','catatan')}</p><button type="button" className={electoralButton+' !text-xs'} onClick={()=>open('evidence',g)}>{T('View evidence','Lihat bukti')}<ChevronRight size={14}/></button></article>)}</div>:<p className="text-sm text-slate-500">{T('No additional officer-classified groups in the authorized summary.','Tidak ada kelompok tambahan terklasifikasi petugas pada ringkasan yang diizinkan.')}</p>:<p className="text-sm text-slate-500">{status}</p>}<p className="text-xs text-slate-500">{T('Pending cases are excluded from operational totals, priorities and map counts. Potential violations are not legal findings.','Kasus Tertunda tidak termasuk total operasional, prioritas, dan hitungan peta. Potensi pelanggaran bukan temuan hukum.')}</p>{current&&!pendingInsights&&<p role="status" className="text-xs text-slate-500">{T('Pending insight data is unavailable.','Data wawasan kasus Tertunda tidak tersedia.')}</p>}</section>
    <section data-testid="electoral-review-alerts" className="rounded-[10px] border border-amber-200 bg-amber-50/60 p-4 space-y-3">
     <div className="flex items-start justify-between gap-3 flex-wrap"><div><h3 className="text-lg font-semibold text-amber-950">{T('Human Review alerts','Peringatan Tinjauan Petugas')}</h3><p className="text-sm text-slate-600 mt-1">{T('Electoral assessment records that need review or information before operational routing.','Catatan penilaian pemilu yang membutuhkan tinjauan atau informasi sebelum masuk alur operasional.')}</p></div><span className="text-2xl font-semibold tabular-nums text-amber-900">{fmt(alerts?.total)}</span></div>
     {!alerts?<p className="text-sm text-slate-600">{T('Review alert data is unavailable for this selection.','Data peringatan tinjauan tidak tersedia untuk pilihan ini.')}</p>:alerts.total===0?<p className="text-sm text-slate-600">{T('No matching review alerts for these filters.','Tidak ada peringatan tinjauan sesuai filter.')}</p>:<><div className="grid gap-2 sm:grid-cols-2">{Object.entries(alerts.by_status||{}).filter(([,n])=>n>0).map(([stage,n])=><button key={stage} type="button" className={electoralButton+' !justify-between text-left'} onClick={()=>open('alerts',{status:stage})}><span className="text-sm">{electoralStage(stage,T)}</span><span className="flex gap-1 items-center text-amber-900 tabular-nums">{fmt(n)}<ChevronRight size={16}/></span></button>)}</div><button type="button" className={electoralButton+' !text-xs'} onClick={()=>open('alerts')}>{T('Inspect review alerts','Periksa peringatan tinjauan')}<ChevronRight size={15}/></button></>}
     <p className="text-xs text-slate-500">{T('Alerts are excluded from the operational case total, priority groups, and map counts.','Peringatan tidak termasuk jumlah kasus operasional, kelompok prioritas, atau hitungan peta.')}</p>
    </section>
   </div>
  </section>
  <dialog ref={dialogue} aria-labelledby="electoral-drawer-title" onCancel={e=>{e.preventDefault();close()}} className="fixed inset-y-0 right-0 left-auto m-0 h-[100dvh] max-h-none w-full max-w-xl border-0 p-0 bg-white shadow-xl backdrop:bg-black/35">
   <div className="flex h-full flex-col"><header className="shrink-0 border-b p-5 flex items-center justify-between gap-3"><div><p className="text-xs font-semibold text-[#236e64]">{selectedName}</p><h2 id="electoral-drawer-title" className="text-xl font-semibold">{drawer?.kind==='evidence'&&drawer.group?groupTitle(drawer.group,language):drawer?.kind==='region'?T('Intelligence details','Rincian intelijen'):drawer?.kind==='alerts'?drawer.group?.status?electoralStage(drawer.group.status,T):T('Human Review alerts','Peringatan Tinjauan Petugas'):drawer?.kind==='pendingViolation'?pendingViolationTitle(drawer.group?.missingGroup,T):drawer?.kind==='all'?T('All matching evidence','Semua bukti yang cocok'):T('All intelligence groups','Semua kelompok intelijen')}</h2></div><button type="button" aria-label={T('Close','Tutup')} onClick={close} className="p-2 rounded-md border"><X size={20}/></button></header>
    <div className="flex-1 min-h-0 overflow-y-auto p-5 space-y-3">{detailKind?<>{drawer?.kind==='evidence'&&<button type="button" className={electoralButton} onClick={()=>open('groups')}>{T('Back to all groups','Kembali ke semua kelompok')}</button>}<ElectoralEvidenceList response={detail} offset={offset} setOffset={setOffset} language={language} access={access}/></>:drawer?.kind==='region'&&province&&current?<RegionalIntelligenceBrief summary={current} province={province} language={language} periodLabel={periodLabel} topic={topic} onGroup={g=>open('evidence',g)} onRelated={()=>open('groups')}/>:current?<><p className="text-sm text-slate-600">{fmt(current.eligible_cases)} {T('eligible records · groups may overlap','catatan memenuhi syarat · kelompok dapat beririsan')}</p>{groups.length?groups.map(g=><button type="button" key={g.id} className={electoralButton+' w-full !justify-between text-left'} onClick={()=>open('evidence',g)}><span>{groupTitle(g,language)}</span><span className="text-xs text-slate-500 flex items-center gap-1">{fmt(g.total)}<ChevronRight size={15}/></span></button>):<p className="text-sm text-slate-500">{T('No matching groups.','Tidak ada kelompok yang cocok.')}</p>}</>:<p role="status" className="text-sm text-slate-500">{status}</p>}</div><footer className="border-t p-4"><button type="button" className={electoralButton+' w-full'} onClick={close}>{T('Return to Electoral Intelligence','Kembali ke Intelijen Pemilu')}</button></footer>
   </div>
  </dialog>
 </main>
}
