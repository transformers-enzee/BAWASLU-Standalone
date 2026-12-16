
import {useEffect,useMemo,useState} from 'react';
import {Link} from 'react-router-dom';
import {RotateCcw,ArrowRight,ImageOff} from 'lucide-react';
import {LineChart,Line,ResponsiveContainer,CartesianGrid,Tooltip,XAxis,YAxis,AreaChart,Area} from 'recharts';
import {useLanguage} from '@/lib/LanguageContext';
import {registry,useRegistry} from '@/components/intel/useIntel';
import {useBannerAssets} from '@/components/intel/BannerArtwork';

// Candidate Intelligence intentionally has no fixture candidates or synthetic metrics.
// Counts and daily buckets come from the same scoped, deduplicated Watchlist feed.
const strings={
 en:{title:'Candidate Intelligence',subtitle:'Saved public conversation activity about registered candidates.',jur:'Jurisdiction',all:'All jurisdictions',period:'Reporting period',last:'Last',days:'days',metric:'Trend metric',mentions:'Mentions',engagement:'Engagement',candidate:'Candidate',allCandidates:'All candidates',reset:'Reset filters',trend:'Candidate Intelligence Trend',trendDescription:'Saved mentions and reported engagement by publication date.',overview:'Candidate Intelligence Overview',overviewDescription:'Registered candidates and their saved public-post activity.',status:'Violation review status',own:'Own posts',related:'Posts about them',daily:'Daily trend',brief:'Situation Briefing',briefDescription:'Source-grounded AI briefing for the selected candidate and period.',priority:'Priority Intelligence & Actions',priorityDescription:'AI-generated observations for officer verification.',notGenerated:'No AI-generated briefing has been saved for this selection.',noPriority:'No AI-generated priorities have been saved for this selection.',noPosts:'No saved posts in the selected period.',loading:'Loading saved candidate activity…',failed:'Some candidate data could not be loaded. Figures are not estimated.',portrait:'No saved candidate portrait',notAvailable:'Not available',coverage:'Reported engagement totals omit posts without engagement metrics.',full:'Open Candidate Listening',source:'No verified review summary',candidateNames:'Registered candidates',positive:'Positive',neutral:'Neutral',negative:'Negative',aiNotice:'AI assessment is still under development. This page does not invent sentiment, findings or priorities.',allDates:'Select a point on the trend to see its date.',summaryLabel:'AI intelligence report',refresh:'Refresh saved data',noCandidates:'No registered candidate profiles are available.',date:'Date',postCount:'Saved posts',sample:'Verified source scope: stored Watchlist posts only',notAssessed:'Not assessed',sortOverview:'Sort overview',mostMentions:'Most mentions',mostEngagement:'Most engagement',showAll:'Show all',hideLine:'Hide candidate line',showLine:'Show candidate line',latest:'Latest saved post',link:'View source profile',selected:'Selected date',cleared:'Clear date'},
 id:{title:'Intelijen Kandidat',subtitle:'Aktivitas percakapan publik tersimpan tentang kandidat terdaftar.',jur:'Wilayah',all:'Semua wilayah',period:'Periode laporan',last:'',days:'hari terakhir',metric:'Metrik tren',mentions:'Penyebutan',engagement:'Interaksi',candidate:'Kandidat',allCandidates:'Semua kandidat',reset:'Atur ulang filter',trend:'Tren Intelijen Kandidat',trendDescription:'Penyebutan tersimpan dan interaksi yang dilaporkan menurut tanggal publikasi.',overview:'Ringkasan Intelijen Kandidat',overviewDescription:'Kandidat terdaftar dan aktivitas unggahan publik tersimpan.',status:'Status tinjauan pelanggaran',own:'Unggahan akun resmi',related:'Unggahan tentang mereka',daily:'Tren harian',brief:'Ringkasan Situasi',briefDescription:'Ringkasan AI berdasarkan sumber untuk kandidat dan periode yang dipilih.',priority:'Prioritas Intelijen & Tindakan',priorityDescription:'Pengamatan AI untuk verifikasi petugas.',notGenerated:'Belum ada ringkasan AI yang tersimpan untuk pilihan ini.',noPriority:'Belum ada prioritas AI yang tersimpan untuk pilihan ini.',noPosts:'Tidak ada unggahan tersimpan dalam periode ini.',loading:'Memuat aktivitas kandidat tersimpan…',failed:'Sebagian data kandidat tidak dapat dimuat. Angka tidak diestimasi.',portrait:'Potret kandidat belum tersimpan',notAvailable:'Tidak tersedia',coverage:'Total interaksi yang dilaporkan tidak mencakup unggahan tanpa metrik interaksi.',full:'Buka Pemantauan Kandidat',source:'Belum ada ringkasan tinjauan terverifikasi',candidateNames:'Kandidat terdaftar',positive:'Positif',neutral:'Netral',negative:'Negatif',aiNotice:'Penilaian AI masih dikembangkan. Halaman ini tidak membuat-buat sentimen, temuan atau prioritas.',allDates:'Pilih titik grafik untuk melihat tanggalnya.',summaryLabel:'Laporan intelijen AI',refresh:'Perbarui data tersimpan',noCandidates:'Tidak ada profil kandidat terdaftar.',date:'Tanggal',postCount:'Unggahan tersimpan',sample:'Cakupan sumber terverifikasi: hanya unggahan Watchlist tersimpan',notAssessed:'Belum dinilai',sortOverview:'Urutkan ringkasan',mostMentions:'Penyebutan terbanyak',mostEngagement:'Interaksi terbanyak',showAll:'Tampilkan semua',hideLine:'Sembunyikan garis kandidat',showLine:'Tampilkan garis kandidat',latest:'Unggahan terakhir tersimpan',link:'Lihat profil sumber',selected:'Tanggal dipilih',cleared:'Hapus tanggal'}
};
const colors=['#a52a2f','#297c70','#3b6b96','#946f46','#6a6398','#ad6a8c','#567f40','#43515f'];
const parseDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s||'')?s:null;
const int=v=>Number.isFinite(Number(v))?Number(v):0;
const formatDate=(s,locale)=>s?new Intl.DateTimeFormat(locale,{month:'short',day:'numeric',timeZone:'UTC'}).format(new Date(s+'T12:00:00Z')):'—';
const pastDay=(n)=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()-n+1);return d.toISOString().slice(0,10)};
const cls='rounded-xl border border-[#e1e5e9] bg-white shadow-sm';
function Section({title,description,children,action}){return <section className={cls}><div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4"><div><h2 className="text-base font-bold text-slate-900">{title}</h2><p className="mt-1 text-sm text-slate-500">{description}</p></div>{action}</div>{children}</section>}
function Spark({daily,locale}){const data=daily.slice(-7).map(x=>({date:x.date,mentions:int(x.mentions)}));return <div className="h-9 w-32" role="img" aria-label={'Daily mentions: '+data.map(d=>formatDate(d.date,locale)+': '+d.mentions).join(', ')}>{data.length>1?<ResponsiveContainer width="100%" height="100%"><AreaChart data={data} margin={{top:3,bottom:2,left:2,right:2}}><Area dataKey="mentions" type="monotone" stroke="#2f9b62" fill="#d9eee3" fillOpacity={0.75} strokeWidth={2} dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer>:<span className="text-xs text-slate-500">—</span>}</div>}
function Portrait({name,asset}){const [failed,setFailed]=useState(false);useEffect(()=>setFailed(false),[asset?.url]);return <span className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-full border bg-slate-100 text-sm font-semibold text-slate-600">{asset?.url&&!failed?<img src={asset.url} onError={()=>setFailed(true)} referrerPolicy="no-referrer" alt={name} className="h-full w-full object-cover"/>:<span title="No stored candidate portrait">{name?.split(/\s+/).slice(0,2).map(s=>s[0]).join('').toUpperCase()||<ImageOff size={16}/>}</span>}</span>}
export default function CandidateIntelligence(){
 const {language}=useLanguage(),t=strings[language==='id'?'id':'en'],locale=language==='id'?'id-ID':'en-US';
 const {items,loading:registryLoading,error:registryError}=useRegistry({candidateOnly:true});
 const {assets}=useBannerAssets();
 const [snapshots,setSnapshots]=useState({}),[pending,setPending]=useState(false),[refreshKey,setRefreshKey]=useState(0),[region,setRegion]=useState('all'),[period,setPeriod]=useState(30),[metric,setMetric]=useState('mentions'),[overviewSort,setOverviewSort]=useState('mentions'),[hiddenSeries,setHiddenSeries]=useState([]),[selected,setSelected]=useState('all'),[pickedDate,setPickedDate]=useState(null);
 const candidates=useMemo(()=>items.filter(c=>c.type==='Candidate'&&c.status!=='Inactive'),[items]);
 useEffect(()=>{
   if(!candidates.length)return;
   let active=true;setPending(true);
   Promise.all(candidates.map(async c=>{
    try{
      const response=await registry('independentWatchlistFeed',{relation:'ALL',sort:'latest',page:1,page_size:1,include_intelligence_metrics:true},String(c.id));
      if(!response?.intelligence_metrics||response.intelligence_metrics.contract!=='BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1')throw Error('Candidate metrics contract unavailable');
      return [String(c.id),{data:response.intelligence_metrics}];
    }catch(error){return [String(c.id),{error:error?.message||'Unable to read candidate sources'}]}
   })).then(rows=>{if(active){setSnapshots(Object.fromEntries(rows));setPending(false)}}).catch(()=>{if(active)setPending(false)});
   return ()=>{active=false};
 },[JSON.stringify(candidates.map(c=>c.id)),refreshKey]);
 const regions=[...new Set(candidates.map(c=>c.province).filter(Boolean))].sort();
 const visible=candidates.filter(c=>region==='all'||c.province===region);
 const available=selected==='all'||visible.some(c=>String(c.id)===selected)?selected:'all';
 const cutoff=pastDay(period);
 const inPeriod=post=>post.date>=cutoff;
 const byCandidate=visible.map((c,index)=>{
   const r=snapshots[String(c.id)]||{},allDaily=r.data?.daily||[];
   const daily=allDaily.filter(inPeriod),mentions=daily.reduce((a,x)=>a+int(x.mentions),0),engagement=daily.reduce((a,x)=>a+int(x.engagement),0);
   const covered=daily.reduce((a,x)=>a+int(x.engagement_available_posts),0);
   return {...c,index,daily,mentions,engagement,covered,missing:!r.data,error:r.error};
 });
 const focus=byCandidate.filter(x=>available==='all'||String(x.id)===available);
 const overviewRows=[...byCandidate].sort((a,b)=>a.missing!==b.missing?(a.missing?1:-1):(b[overviewSort]-a[overviewSort])||a.name.localeCompare(b.name));
 const chartCandidates=focus.filter(c=>!hiddenSeries.includes(String(c.id)));
 const selectCandidate=id=>{setSelected(id);setHiddenSeries(old=>old.filter(v=>v!==id));setPickedDate(null)};
 const toggleLine=id=>{setHiddenSeries(old=>old.includes(id)?old.filter(v=>v!==id):[...old,id]);setPickedDate(null)};
 const days=Array.from({length:period},(_,i)=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()-(period-1-i));return d.toISOString().slice(0,10)});
 const chart=days.map(date=>{
   const obj={date};for(const p of focus){const d=p.daily.find(d=>d.date===date);obj[String(p.id)]=int(d?.[metric])}return obj
 });
 const sum=field=>focus.reduce((a,x)=>a+int(x[field]),0),total=sum('mentions'),engagement=sum('engagement');
 const errors=registryError||byCandidate.some(x=>x.error);
 const last=focus.flatMap(c=>c.daily.map(d=>d.date)).sort().at(-1);
 const fmt=n=>new Intl.NumberFormat(locale).format(n);
 const reset=()=>{setRegion('all');setPeriod(30);setMetric('mentions');setOverviewSort('mentions');setHiddenSeries([]);setSelected('all');setPickedDate(null)};
 const chosen=focus.find(x=>String(x.id)===available);
 const selectedDatePosts=pickedDate?focus.reduce((a,c)=>a+int(c.daily.find(d=>d.date===pickedDate)?.mentions),0):null;
 return <div data-testid="candidate-intelligence-live" className="mx-auto max-w-[1500px] space-y-4 pb-8">
  <header className="v211-section-banner"><div><p className="v211-kicker">{language==='id'?'Pusat Komando':'Command Centre'}</p><h1>{t.title}</h1><p>{t.subtitle}</p></div></header>
  <div className={cls+' grid items-end gap-3 p-4 sm:grid-cols-2 xl:grid-cols-[1fr_1fr_1fr_auto]'}>
   <label className="space-y-1 text-xs font-semibold text-slate-600"><span>{t.jur}</span><select aria-label={t.jur} className="h-10 w-full rounded-lg border bg-white px-3 text-sm" value={region} onChange={e=>{setRegion(e.target.value);setSelected('all');setPickedDate(null)}}><option value="all">{t.all}</option>{regions.map(x=><option key={x} value={x}>{x}</option>)}</select></label>
   <label className="space-y-1 text-xs font-semibold text-slate-600"><span>{t.period}</span><select aria-label={t.period} className="h-10 w-full rounded-lg border bg-white px-3 text-sm" value={period} onChange={e=>{setPeriod(Number(e.target.value));setPickedDate(null)}}>{[7,14,30,90].map(n=><option key={n} value={n}>{language==='id'?n+' '+t.days:t.last+' '+n+' '+t.days}</option>)}</select></label>
   <label className="space-y-1 text-xs font-semibold text-slate-600"><span>{t.candidate}</span><select aria-label={t.candidate} className="h-10 w-full rounded-lg border bg-white px-3 text-sm" value={available} onChange={e=>selectCandidate(e.target.value)}><option value="all">{t.allCandidates}</option>{visible.map(c=><option key={c.id} value={String(c.id)}>{c.name}</option>)}</select></label>
   <div className="flex gap-2"><button type="button" className="h-10 rounded-lg border px-3 text-xs font-semibold" onClick={reset}><RotateCcw size={14} className="inline mr-2"/>{t.reset}</button><button type="button" className="h-10 rounded-lg border px-3 text-xs font-semibold" onClick={()=>setRefreshKey(v=>v+1)}>{t.refresh}</button></div>
  </div>
  {(registryLoading||pending)&&<p role="status" className="text-sm text-slate-600">{t.loading}</p>}
  {errors&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm">{t.failed}</p>}
  {!registryLoading&&!candidates.length&&<p className={cls+' p-5 text-sm'}>{t.noCandidates}</p>}
  <Section title={t.trend} description={t.trendDescription}>
   <div className="space-y-3 p-5">
    <label className="inline-flex items-center gap-3 text-sm">{t.metric}<select aria-label={t.metric} className="rounded-lg border p-2" value={metric} onChange={e=>setMetric(e.target.value)}><option value="mentions">{t.mentions}</option><option value="engagement">{t.engagement}</option></select></label>
    <div className="flex flex-wrap items-center gap-2" aria-label={t.candidateNames}>{focus.map((c,i)=>{const hidden=hiddenSeries.includes(String(c.id));return <button key={c.id} type="button" aria-pressed={!hidden} aria-label={(hidden?t.showLine:t.hideLine)+': '+c.name} title={(hidden?t.showLine:t.hideLine)+': '+c.name} onClick={()=>toggleLine(String(c.id))} className={'inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs transition-opacity '+(hidden?'bg-slate-50 opacity-40 line-through':'bg-white opacity-100')}><i style={{backgroundColor:colors[c.index%colors.length]}} className="h-2.5 w-2.5 rounded-full"/>{c.name}</button>})}{hiddenSeries.length>0&&<button type="button" onClick={()=>setHiddenSeries([])} className="rounded-full border border-slate-200 px-3 py-1.5 text-xs font-semibold">{t.showAll}</button>}</div>
    <div className="h-[270px] w-full min-w-0" aria-label={t.trend}><ResponsiveContainer width="100%" height="100%"><LineChart data={chart} margin={{top:10,right:15,left:0,bottom:5}} onClick={e=>{if(e?.activeLabel)setPickedDate(e.activeLabel)}}><CartesianGrid stroke="#edf0f2" vertical={false}/><XAxis dataKey="date" tickFormatter={d=>formatDate(d,locale)} tick={{fontSize:11}} minTickGap={26}/><YAxis width={52} tick={{fontSize:11}}/><Tooltip labelFormatter={d=>formatDate(d,locale)} formatter={(v,k)=>[fmt(v),focus.find(x=>String(x.id)===String(k))?.name||k]}/>{chartCandidates.filter(c=>!c.missing).map(c=><Line key={c.id} type="monotone" dataKey={String(c.id)} stroke={colors[c.index%colors.length]} strokeWidth={2.5} dot={false} activeDot={{r:5}} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></div>
    {pickedDate&&<div className="flex items-center gap-3 rounded-md bg-slate-50 p-2 text-sm"><strong>{t.selected}: {formatDate(pickedDate,locale)}</strong><span>{fmt(selectedDatePosts)} {t.mentions}</span><button type="button" className="text-[#a52a2f] underline" onClick={()=>setPickedDate(null)}>{t.cleared}</button></div>}
    <p className="text-xs text-slate-500">{t.allDates}</p>
   </div>
  </Section>
  <Section title={t.overview} description={t.overviewDescription} action={<div className="flex flex-wrap items-center gap-2"><label className="flex items-center gap-2 text-xs font-semibold text-slate-600">{t.sortOverview}<select aria-label={t.sortOverview} className="h-9 rounded-lg border bg-white px-2 text-sm" value={overviewSort} onChange={e=>setOverviewSort(e.target.value)}><option value="mentions">{t.mostMentions}</option><option value="engagement">{t.mostEngagement}</option></select></label><Link to="/watchlist" className="inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-semibold">{t.full}<ArrowRight size={15}/></Link></div>}>
   <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="bg-slate-50 text-xs text-slate-500"><tr>{[t.candidate,t.status,t.mentions,t.engagement,t.own+' / '+t.related,t.daily].map(x=><th scope="col" key={x} className="px-5 py-3 font-semibold">{x}</th>)}</tr></thead><tbody className="divide-y divide-slate-100">{overviewRows.map(c=><tr key={c.id} className={String(c.id)===available?'bg-red-50/30':''}><td className="px-5 py-4"><button type="button" onClick={()=>selectCandidate(String(c.id))} className="flex items-center gap-3 text-left font-semibold hover:text-[#a52a2f]"><Portrait name={c.name} asset={assets['candidate:'+c.id]}/><span>{c.name}<small className="mt-1 block font-normal text-slate-500">{[c.regency_city,c.province].filter(Boolean).join(', ')}</small></span></button></td><td className="px-5 py-4 text-xs text-slate-600">{c.missing?t.notAvailable:t.source}</td><td className="px-5 py-4 font-semibold tabular-nums">{c.missing?'—':fmt(c.mentions)}</td><td className="px-5 py-4 font-semibold tabular-nums">{c.missing?'—':fmt(c.engagement)}</td><td className="px-5 py-4 text-xs text-slate-600">{c.missing?'—':fmt(c.daily.reduce((a,d)=>a+int(d.own_posts),0))+' / '+fmt(c.daily.reduce((a,d)=>a+int(d.related_posts),0))}</td><td className="px-5 py-4"><Spark daily={c.daily} locale={locale}/></td></tr>)}</tbody></table></div>
   <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">{t.coverage}</p>
  </Section>
  <Section title={t.brief} description={t.briefDescription}><div className="space-y-3 p-5"><div className="rounded-lg bg-[#f9f3f3] p-4"><p className="text-xs font-bold uppercase text-[#a52a2f]">{t.summaryLabel}</p><h3 className="mt-2 font-semibold">{chosen?.name||t.allCandidates}</h3><p className="mt-2 text-sm text-slate-700">{t.notGenerated}</p></div><p className="text-xs text-slate-500">{t.aiNotice}</p></div></Section>
  <Section title={t.priority} description={t.priorityDescription}><div className="p-5"><p className="text-sm text-slate-700">{t.noPriority}</p><p className="mt-3 text-xs text-slate-500">{t.aiNotice}</p></div></Section>
 </div>
}
