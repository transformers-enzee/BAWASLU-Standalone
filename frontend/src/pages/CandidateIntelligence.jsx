
import {useEffect,useMemo,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {RotateCcw,ArrowRight,ImageOff} from 'lucide-react';
import {LineChart,Line,ResponsiveContainer,CartesianGrid,Tooltip,XAxis,YAxis,AreaChart,Area} from 'recharts';
import {useLanguage} from '@/lib/LanguageContext';
import {registry,useRegistry} from '@/components/intel/useIntel';
import {useBannerAssets} from '@/components/intel/BannerArtwork';

// Candidate Intelligence intentionally has no fixture candidates or synthetic metrics.
// Counts and daily buckets come from the same scoped, deduplicated Watchlist feed.
const strings={
 en:{title:'Candidate Intelligence',subtitle:'Saved public conversation activity about registered candidates.',jur:'Authorized jurisdiction',all:'All jurisdictions',period:'Reporting period',last:'Last',days:'days',metric:'Trend metric',sentiment:'Sentiment',leadingSentiment:'Leading sentiment share',chooseSentimentCandidate:'Select candidate for sentiment trend',shareNotAvailable:'No classified sentiment for this candidate and period.',chartMethod:'Chart details & data coverage',chartHint:'Select one or more candidates to compare daily mentions. Click a candidate in the overview to focus.',chartHover:'Hover for details · Click a point to explore',savedPeriod:'Saved sources',mentions:'Mentions',engagement:'Engagement',candidate:'Candidate',allCandidates:'All candidates',reset:'Reset filters',trend:'Candidate Intelligence Trend',trendDescription:'Compare candidate mentions or engagement, or examine one candidate’s sentiment trend.',overview:'Candidate Intelligence Overview',overviewDescription:'Candidate-related conversations, sentiment and supervision findings.',status:'Violation Status',own:'Own posts',related:'Posts about them',daily:'7-Day Trend',brief:'Situation Briefing',briefDescription:'Source-grounded AI briefing for the selected candidate and period.',priority:'Priority Intelligence & Actions',priorityDescription:'AI-generated observations for officer verification.',notGenerated:'No AI briefing has been generated for this candidate and reporting period.',generate:'Generate AI briefing (uses API credits)',autoStatus:'When automatic updates are enabled, new saved posts refresh this briefing within the configured interval and API budget.',autoLabel:'Automatically refreshed',manualLabel:'Manually generated',regenerate:'Regenerate briefing (uses API credits)',generating:'Analyzing all eligible saved candidate posts with AI…',briefError:'AI briefing could not be generated or loaded. No artificial insight was substituted.',storageUnavailable:'AI briefing storage is not initialized on this deployment. An administrator must apply the additive database schema migration before AI reports can be generated.',sourceLinks:'Supporting saved posts',generatedAt:'Generated',sourcePosts:'Posts analyzed',provider:'AI model',onlyCandidate:'Displaying the most-mentioned candidate. Select another candidate to generate its briefing.',priorityEmpty:'The AI found no source-supported priority observations.',limitations:'Coverage limitations',noPriority:'No AI-generated priorities have been saved for this selection.',noPosts:'No saved posts in the selected period.',loading:'Loading saved candidate activity…',failed:'Some candidate data could not be loaded. Figures are not estimated.',portrait:'No saved candidate portrait',notAvailable:'Not available',coverage:'Reported engagement excludes missing values. Sentiment share is calculated from classified saved posts only; unclassified posts are excluded.',full:'Open Candidate Listening',source:'No violation recorded',potentialViolation:'Potential Violation',verifiedNoViolation:'No Violation Identified',requiresVerification:'Requires Verification',openListening:'Open Candidate Listening for',sentimentShare:'Sentiment Share',noSentiment:'No classified sentiment',tier:'Candidate tier',allTiers:'All tiers',national:'National',provincial:'Provincial',local:'Regency / City',reviewDisclaimer:'Violation status requires officer-verified review. Mentions, engagement and sentiment do not establish a violation.',candidateNames:'Registered candidates',positive:'Positive',neutral:'Neutral',negative:'Negative',aiNotice:'AI assessment is still under development. This page does not invent sentiment, findings or priorities.',allDates:'Select a point on the trend to see its date.',summaryLabel:'AI intelligence report',refresh:'Refresh saved data',noCandidates:'No registered candidate profiles are available.',date:'Date',postCount:'Saved posts',sample:'Verified source scope: stored Watchlist posts only',notAssessed:'Not assessed',sortOverview:'Sort overview',mostMentions:'Most mentions',mostEngagement:'Most engagement',showAll:'Show all',hideLine:'Hide candidate line',showLine:'Show candidate line',latest:'Latest saved post',link:'View source profile',selected:'Selected date',cleared:'Clear date'},
 id:{title:'Intelijen Kandidat',subtitle:'Aktivitas percakapan publik tersimpan tentang kandidat terdaftar.',jur:'Wilayah yang berwenang',all:'Semua wilayah',period:'Periode laporan',last:'',days:'hari terakhir',metric:'Metrik tren',sentiment:'Sentimen',leadingSentiment:'Proporsi sentimen dominan',chooseSentimentCandidate:'Pilih kandidat untuk tren sentimen',shareNotAvailable:'Tidak ada sentimen terklasifikasi untuk kandidat dan periode ini.',chartMethod:'Detail grafik & cakupan data',chartHint:'Pilih satu atau beberapa kandidat untuk membandingkan penyebutan harian. Klik kandidat pada ringkasan untuk melihat lebih lanjut.',chartHover:'Arahkan kursor untuk detail · Klik titik untuk menjelajah',savedPeriod:'Sumber tersimpan',mentions:'Penyebutan',engagement:'Interaksi',candidate:'Kandidat',allCandidates:'Semua kandidat',reset:'Atur ulang filter',trend:'Tren Intelijen Kandidat',trendDescription:'Bandingkan penyebutan atau interaksi kandidat, atau amati tren sentimen satu kandidat.',overview:'Ringkasan Intelijen Kandidat',overviewDescription:'Percakapan tentang kandidat, sentimen, dan temuan pengawasan.',status:'Status Pelanggaran',own:'Unggahan akun resmi',related:'Unggahan tentang mereka',daily:'Tren 7 Hari',brief:'Ringkasan Situasi',briefDescription:'Ringkasan AI berdasarkan sumber untuk kandidat dan periode yang dipilih.',priority:'Prioritas Intelijen & Tindakan',priorityDescription:'Pengamatan AI untuk verifikasi petugas.',notGenerated:'Belum ada ringkasan AI untuk kandidat dan periode yang dipilih.',generate:'Buat ringkasan AI (menggunakan kredit API)',autoStatus:'Jika pembaruan otomatis diaktifkan, unggahan baru akan memperbarui ringkasan sesuai interval dan batas biaya API.',autoLabel:'Diperbarui otomatis',manualLabel:'Dibuat secara manual',regenerate:'Buat ulang ringkasan (menggunakan kredit API)',generating:'AI sedang menganalisis semua unggahan kandidat tersimpan yang memenuhi syarat…',briefError:'Ringkasan AI tidak dapat dibuat atau dimuat. Tidak ada kesimpulan buatan yang ditampilkan.',storageUnavailable:'Penyimpanan ringkasan AI belum diinisialisasi pada deployment ini. Administrator perlu menerapkan migrasi skema basis data tambahan sebelum laporan AI dapat dibuat.',sourceLinks:'Unggahan sumber pendukung',generatedAt:'Dibuat',sourcePosts:'Unggahan dianalisis',provider:'Model AI',onlyCandidate:'Menampilkan kandidat dengan penyebutan terbanyak. Pilih kandidat lain untuk membuat ringkasannya.',priorityEmpty:'AI tidak menemukan prioritas yang didukung sumber.',limitations:'Batasan cakupan',noPriority:'Belum ada prioritas AI yang tersimpan untuk pilihan ini.',noPosts:'Tidak ada unggahan tersimpan dalam periode ini.',loading:'Memuat aktivitas kandidat tersimpan…',failed:'Sebagian data kandidat tidak dapat dimuat. Angka tidak diestimasi.',portrait:'Potret kandidat belum tersimpan',notAvailable:'Tidak tersedia',coverage:'Total interaksi tidak mencakup nilai yang tidak tersedia. Proporsi sentimen dihitung hanya dari unggahan tersimpan yang memiliki klasifikasi; unggahan tanpa klasifikasi dikecualikan.',full:'Buka Pemantauan Kandidat',source:'Tidak ada pelanggaran tercatat',potentialViolation:'Potensi Pelanggaran',verifiedNoViolation:'Tidak Ada Pelanggaran Teridentifikasi',requiresVerification:'Perlu Verifikasi',openListening:'Buka Pemantauan Kandidat untuk',sentimentShare:'Proporsi Sentimen',noSentiment:'Belum ada sentimen terklasifikasi',tier:'Tingkat kandidat',allTiers:'Semua tingkat',national:'Nasional',provincial:'Provinsi',local:'Kabupaten / Kota',reviewDisclaimer:'Status pelanggaran memerlukan tinjauan petugas terverifikasi. Penyebutan, interaksi, dan sentimen tidak menetapkan adanya pelanggaran.',candidateNames:'Kandidat terdaftar',positive:'Positif',neutral:'Netral',negative:'Negatif',aiNotice:'Penilaian AI masih dikembangkan. Halaman ini tidak membuat-buat sentimen, temuan atau prioritas.',allDates:'Pilih titik grafik untuk melihat tanggalnya.',summaryLabel:'Laporan intelijen AI',refresh:'Perbarui data tersimpan',noCandidates:'Tidak ada profil kandidat terdaftar.',date:'Tanggal',postCount:'Unggahan tersimpan',sample:'Cakupan sumber terverifikasi: hanya unggahan Watchlist tersimpan',notAssessed:'Belum dinilai',sortOverview:'Urutkan ringkasan',mostMentions:'Penyebutan terbanyak',mostEngagement:'Interaksi terbanyak',showAll:'Tampilkan semua',hideLine:'Sembunyikan garis kandidat',showLine:'Tampilkan garis kandidat',latest:'Unggahan terakhir tersimpan',link:'Lihat profil sumber',selected:'Tanggal dipilih',cleared:'Hapus tanggal'}
};
const colors=['#a52a2f','#297c70','#3b6b96','#946f46','#6a6398','#ad6a8c','#567f40','#43515f'];
const parseDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s||'')?s:null;
const int=v=>Number.isFinite(Number(v))?Number(v):0;
const formatDate=(s,locale)=>s?new Intl.DateTimeFormat(locale,{month:'short',day:'numeric',timeZone:'UTC'}).format(new Date(s+'T12:00:00Z')):'—';
const pastDay=(n)=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()-n+1);return d.toISOString().slice(0,10)};
const cls='rounded-xl border border-[#e1e5e9] bg-white shadow-sm';
// Only election metadata can establish a candidate's level. A monitoring
// jurisdiction or candidate address is not evidence of electoral office level.
const candidateTier=c=>{
 const election=String(c.related_election||'').toLowerCase();
 if(/presiden|presidential|national|nasional/.test(election))return 'national';
 if(/gubernur|governor|provinsi|provincial|pilgub/.test(election))return 'provincial';
 if(/bupati|walikota|wali kota|regency|mayor|kabupaten|kota/.test(election))return 'local';
 return null;
};
const sumSentiment=daily=>{
 const result={positive:0,neutral:0,negative:0};
 for(const item of daily||[]){
  const counts=item.sentiment_counts||{};
  for(const label of Object.keys(result))result[label]+=int(counts[label]);
 }
 return result;
};
function SentimentShare({counts,t}){
 const labels=['positive','neutral','negative'],total=labels.reduce((n,k)=>n+int(counts?.[k]),0);
 if(!total)return <span className="text-xs text-slate-500">{t.noSentiment}</span>;
 const shares=labels.map(k=>int(counts[k])*100/total);
 const tones=['#358567','#d2a23c','#bd5058'];
 const info=labels.map((k,i)=>t[k]+' '+shares[i].toFixed(0)+'%').join(', ');
 return <div className="w-full min-w-0" role="img" aria-label={info} data-testid="candidate-sentiment-share">
  <div className="flex h-[10px] w-full overflow-hidden rounded bg-slate-100">
   {labels.map((k,i)=><span key={k} title={t[k]+' '+shares[i].toFixed(1)+'%'} style={{width:shares[i]+'%',backgroundColor:tones[i]}}/>)}
  </div>
  <div className="mt-2 flex justify-between gap-1 text-[11px] font-semibold tabular-nums">
   {shares.map((pct,i)=><span key={labels[i]} style={{color:tones[i]}}>{pct.toFixed(0)}%</span>)}
  </div>
 </div>;
}

function ViolationPill({status,t}){
 const values={
  POTENTIAL_VIOLATION:{label:t.potentialViolation,color:'bg-red-50 text-red-800'},
  NO_VIOLATION_IDENTIFIED:{label:t.verifiedNoViolation,color:'bg-emerald-50 text-emerald-800'},
  REQUIRES_VERIFICATION:{label:t.requiresVerification,color:'bg-amber-50 text-amber-800'},
  NO_VIOLATION_RECORDED:{label:t.source,color:'bg-slate-100 text-slate-600'}
 };
 const current=values[status]||values.NO_VIOLATION_RECORDED;
 return <span data-testid="candidate-violation-pill" data-status={status||'NO_VIOLATION_RECORDED'} className={'inline-flex max-w-full items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-semibold leading-snug '+current.color}><i className="h-1.5 w-1.5 shrink-0 rounded-full bg-current"/>{current.label}</span>;
}
function Section({title,description,children,action,number}){
 return <section className={cls}>
  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e8ebee] px-4 py-3.5 sm:px-5">
   <div className="min-w-0"><h2 className="flex items-baseline gap-2 text-[15px] font-bold text-slate-900">
    {number&&<span aria-hidden="true" className="text-[13px] font-black text-[#a52a2f]">{number}</span>}{title}
   </h2><p className="mt-1 text-xs text-slate-500">{description}</p></div>{action}
  </div>{children}
 </section>;
}
function Spark({daily,locale}){
 // Use seven consecutive calendar days, not seven non-empty buckets.
 // Otherwise gaps in collection can make the trend direction misleading.
 const byDate=new Map((daily||[]).map(row=>[row.date,int(row.mentions)]));
 const utcToday=new Date();utcToday.setUTCHours(0,0,0,0);
 const data=Array.from({length:7},(_,i)=>{
  const day=new Date(utcToday);day.setUTCDate(day.getUTCDate()-6+i);
  const date=day.toISOString().slice(0,10);
  return {date,mentions:byDate.get(date)||0};
 });
 const movement=data[6].mentions-data[5].mentions;
 const trend=movement>0?'up':movement<0?'down':'flat';
 const colors=trend==='up'?{line:'#2f9b62',area:'#d9eee3'}:trend==='down'?{line:'#bd5058',area:'#f9e4e6'}:{line:'#64748b',area:'#e2e8f0'};
 const hasData=data.some(d=>d.mentions>0);
 return <div className="h-11 w-full max-w-[132px]" role="img" data-testid="candidate-daily-sparkline" data-trend={trend} aria-label={'Daily mentions ('+trend+'): '+data.map(d=>formatDate(d.date,locale)+': '+d.mentions).join(', ')}>
  {hasData?<ResponsiveContainer width="100%" height="100%"><AreaChart data={data} margin={{top:3,bottom:2,left:2,right:2}}><Area dataKey="mentions" type="monotone" stroke={colors.line} fill={colors.area} fillOpacity={0.75} strokeWidth={2} dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer>:<span className="text-xs text-slate-500">—</span>}
 </div>;
}
function Portrait({name,asset,small=false}){const [failed,setFailed]=useState(false);useEffect(()=>setFailed(false),[asset?.url]);return <span className={(small?'h-[42px] w-[40px] rounded-md text-sm':'h-11 w-11 rounded-full text-sm')+' flex shrink-0 items-center justify-center overflow-hidden border bg-slate-100 font-semibold text-slate-600'}>{asset?.url&&!failed?<img src={asset.url} onError={()=>setFailed(true)} referrerPolicy="no-referrer" alt={name} className="h-full w-full object-cover"/>:<span title="No stored candidate portrait">{name?.split(/\s+/).slice(0,2).map(s=>s[0]).join('').toUpperCase()||<ImageOff size={16}/>}</span>}</span>}
export default function CandidateIntelligence(){
 const navigate=useNavigate();
 const {language}=useLanguage(),t=strings[language==='id'?'id':'en'],locale=language==='id'?'id-ID':'en-US';
 const {items,loading:registryLoading,error:registryError}=useRegistry({candidateOnly:true});
 const {assets}=useBannerAssets();
 const [briefState,setBriefState]=useState({status:'missing'}),[briefBusy,setBriefBusy]=useState(false),[briefError,setBriefError]=useState('');
 const [snapshots,setSnapshots]=useState({}),[pending,setPending]=useState(false),[refreshKey,setRefreshKey]=useState(0),[region,setRegion]=useState('all'),[tier,setTier]=useState('all'),[period,setPeriod]=useState(30),[metric,setMetric]=useState('mentions'),[overviewSort,setOverviewSort]=useState('mentions'),[hiddenSeries,setHiddenSeries]=useState([]),[selected,setSelected]=useState('all'),[pickedDate,setPickedDate]=useState(null);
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
 const visible=candidates.filter(c=>(region==='all'||c.province===region)&&(tier==='all'||candidateTier(c)===tier));
 const available=selected==='all'||visible.some(c=>String(c.id)===selected)?selected:'all';
 const cutoff=pastDay(period);
 const inPeriod=post=>post.date>=cutoff;
 const byCandidate=visible.map((c,index)=>{
   const r=snapshots[String(c.id)]||{},allDaily=r.data?.daily||[];
   const daily=allDaily.filter(inPeriod),mentions=daily.reduce((a,x)=>a+int(x.mentions),0),engagement=daily.reduce((a,x)=>a+int(x.engagement),0);
   const covered=daily.reduce((a,x)=>a+int(x.engagement_available_posts),0);
   return {...c,index,daily,mentions,engagement,covered,sentiments:sumSentiment(daily),violationStatus:r.data?.violation_status||'NO_VIOLATION_RECORDED',missing:!r.data,error:r.error};
 });
 const focus=byCandidate.filter(x=>available==='all'||String(x.id)===available);
 const overviewRows=[...byCandidate].sort((a,b)=>a.missing!==b.missing?(a.missing?1:-1):(b[overviewSort]-a[overviewSort])||a.name.localeCompare(b.name));
 const chartCandidates=focus.filter(c=>!hiddenSeries.includes(String(c.id)));
 const selectCandidate=id=>{setSelected(id);setHiddenSeries(old=>old.filter(v=>v!==id));setPickedDate(null)};
 const toggleLine=id=>{setHiddenSeries(old=>old.includes(id)?old.filter(v=>v!==id):[...old,id]);setPickedDate(null)};
 const days=Array.from({length:period},(_,i)=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()-(period-1-i));return d.toISOString().slice(0,10)});
 const sentimentFocus=focus.find(x=>String(x.id)===available)||[...focus].sort((a,b)=>b.mentions-a.mentions)[0]||null;
 const chart=days.map(date=>{
  const obj={date};
  for(const p of focus){
   const d=p.daily.find(x=>x.date===date);
   obj[String(p.id)]=int(d?.[metric]);
  }
  if(sentimentFocus){
   const today=sentimentFocus.daily.find(x=>x.date===date);
   const counts=today?.sentiment_counts||{};
   const labels=['positive','neutral','negative'],values=labels.map(k=>int(counts[k]));
   const n=values.reduce((a,b)=>a+b,0),top=Math.max(...values);
   const winners=values.filter(v=>v===top).length;
   obj.sentimentShare=n>0&&winners===1?top/n*100:null;
   obj.sentimentTone=n>0&&winners===1?labels[values.indexOf(top)]:null;
  }
  return obj;
 });
 const sum=field=>focus.reduce((a,x)=>a+int(x[field]),0),total=sum('mentions'),engagement=sum('engagement');
 const errors=registryError||byCandidate.some(x=>x.error);
 const last=focus.flatMap(c=>c.daily.map(d=>d.date)).sort().at(-1);
 const fmt=n=>new Intl.NumberFormat(locale).format(n);
 const reset=()=>{setRegion('all');setTier('all');setPeriod(30);setMetric('mentions');setOverviewSort('mentions');setHiddenSeries([]);setSelected('all');setPickedDate(null)};
 const chosen=focus.find(x=>String(x.id)===available);
 const selectedDatePosts=pickedDate?focus.reduce((a,c)=>a+int(c.daily.find(d=>d.date===pickedDate)?.mentions),0):null;
 const briefingCandidate=chosen||[...byCandidate].filter(c=>!c.missing&&c.mentions>0).sort((a,b)=>b.mentions-a.mentions)[0]||null;
 const briefingId=briefingCandidate?String(briefingCandidate.id):null;
 useEffect(()=>{
   if(!briefingId){setBriefState({status:'missing'});return}
   let active=true;setBriefState({status:'loading'});setBriefError('');
   const update=()=>{
     registry('candidateIntelligenceBriefStatus',{period_days:period},briefingId).then(result=>{
       if(active&&!briefBusy)setBriefState(result||{status:'missing'});
     }).catch(error=>{
       if(active){setBriefState({status:'error'});setBriefError(error?.message||t.briefError)}
     });
   };
   update();
   // Read-only polling. Language changes render the SAME bilingual saved
   // report and never trigger generation or additional paid model calls.
   const timer=setInterval(update,45000);
   return ()=>{active=false;clearInterval(timer)};
 },[briefingId,period,refreshKey]);
 async function generateBrief(){
   if(!briefingId||briefBusy)return;
   setBriefBusy(true);setBriefError('');
   try{
     const response=await registry('candidateIntelligenceBriefGenerate',
       {period_days:period,confirm_ai_cost:true,force:briefState.status==='ready'},briefingId);
     if(response?.status!=='ready'||!response?.brief)throw Error('AI report did not return evidence');
     setBriefState(response);
   }catch(error){setBriefError(error?.message||t.briefError)}
   finally{setBriefBusy(false)}
 }
 const readyBrief=briefState.status==='ready'?briefState.brief:null;
 const localized=id=>readyBrief?.[id+(language==='id'?'_id':'_en')]||'';
 const formattedGenerated=briefState.generated_at?new Intl.DateTimeFormat(locale,{dateStyle:'medium',timeStyle:'short'}).format(new Date(briefState.generated_at)):null;
 const sourceLinks=items=><div className="mt-3 flex flex-wrap items-center gap-2 text-xs"><span className="font-semibold text-slate-500">{t.sourceLinks}:</span>{(items||[]).map(source=>source.url?<a key={source.id} target="_blank" rel="noopener noreferrer" href={source.url} className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 font-medium text-[#a52a2f] hover:underline">{source.platform||'Post'} #{source.id}</a>:<span key={source.id} className="rounded-md border px-2 py-1">#{source.id}</span>)}</div>;
 const aiAction=briefingId?<button type="button" disabled={briefBusy||['loading','storage_unavailable'].includes(briefState.status)} onClick={generateBrief} className="rounded-lg border border-[#a52a2f] px-3 py-2 text-xs font-semibold text-[#a52a2f] disabled:cursor-wait disabled:opacity-60">{briefBusy?t.generating:readyBrief?t.regenerate:t.generate}</button>:null;

 return <div data-testid="candidate-intelligence-live" className="mx-auto max-w-[1500px] space-y-4 pb-8">
  <header className="v211-section-banner"><div><p className="v211-kicker">{language==='id'?'Pusat Komando':'Command Centre'}</p><h1>{t.title}</h1><p>{t.subtitle}</p></div></header>
  <section aria-label={language==='id'?'Filter intelijen':'Intelligence filters'} className={cls+' grid grid-cols-1 gap-3 p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_auto] md:items-end'} data-testid="candidate-intelligence-filters">
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.jur}</span><select aria-label={t.jur} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={region} onChange={e=>{setRegion(e.target.value);setSelected('all');setPickedDate(null)}}><option value="all">{t.all}</option>{regions.map(x=><option key={x} value={x}>{x}</option>)}</select></label>
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.period}</span><select aria-label={t.period} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={period} onChange={e=>{setPeriod(Number(e.target.value));setPickedDate(null)}}>{[7,14,30,90].map(n=><option key={n} value={n}>{language==='id'?n+' '+t.days:t.last+' '+n+' '+t.days}</option>)}</select></label>
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.tier}</span><select aria-label={t.tier} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={tier} onChange={e=>{setTier(e.target.value);setSelected('all');setPickedDate(null)}}><option value="all">{t.allTiers}</option>{['national','provincial','local'].map(k=><option key={k} value={k}>{t[k]}</option>)}</select></label>
   <button type="button" className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg border px-3 text-xs font-semibold" onClick={reset}><RotateCcw size={14}/>{t.reset}</button>
  </section>
  {(registryLoading||pending)&&<p role="status" className="text-sm text-slate-600">{t.loading}</p>}
  {errors&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm">{t.failed}</p>}
  {!registryLoading&&!candidates.length&&<p className={cls+' p-5 text-sm'}>{t.noCandidates}</p>}
  <Section number="01" title={t.trend} description={t.trendDescription} action={<span className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600">{t.savedPeriod}</span>}>
   <div className="space-y-2.5 px-4 py-4 sm:px-5" data-testid="candidate-trend-prototype">
    <div className="flex flex-wrap items-end justify-between gap-3">
     <label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><span>{t.metric}</span><select aria-label={t.metric} className="h-9 rounded-md border border-slate-300 bg-white px-2 text-xs" value={metric} onChange={e=>{setMetric(e.target.value);setPickedDate(null)}}>
      <option value="mentions">{t.mentions}</option><option value="engagement">{t.engagement}</option><option value="sentiment">{t.sentiment}</option>
     </select></label>
     {metric==='sentiment'?<label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><span>{t.candidate}</span><select className="h-9 max-w-[220px] rounded-md border border-slate-300 bg-white px-2 text-xs" aria-label={t.chooseSentimentCandidate} value={sentimentFocus?String(sentimentFocus.id):'all'} onChange={e=>selectCandidate(e.target.value)}>{focus.map(c=><option value={String(c.id)} key={c.id}>{c.name}</option>)}</select></label>
     :<button type="button" className="rounded-md border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-50" onClick={()=>{setHiddenSeries([]);setSelected('all')}}>{t.showAll}</button>}
    </div>
    {metric==='sentiment'?<div className="flex flex-wrap gap-3 py-1 text-xs text-slate-600" aria-label={t.sentimentShare}>{['positive','neutral','negative'].map((key,i)=><span key={key} className="inline-flex items-center gap-1.5"><i className="h-2 w-2 rounded-full" style={{backgroundColor:['#358567','#d2a23c','#bd5058'][i]}}/>{t[key]}</span>)}</div>:
    <div className="flex flex-wrap items-center gap-1.5 py-1" aria-label={t.candidateNames}>{focus.map(c=>{const hidden=hiddenSeries.includes(String(c.id));return <button key={c.id} type="button" aria-pressed={!hidden} aria-label={(hidden?t.showLine:t.hideLine)+': '+c.name} title={(hidden?t.showLine:t.hideLine)+': '+c.name} onClick={()=>toggleLine(String(c.id))} className={'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] transition-opacity '+(hidden?'border-slate-200 bg-slate-50 opacity-40 line-through':'border-slate-200 bg-white opacity-100 hover:bg-slate-50')}><i style={{backgroundColor:colors[c.index%colors.length]}} className="h-2 w-2 rounded-full"/>{c.name}</button>})}</div>}
    <p className="text-[11px] text-slate-500">{metric==='sentiment'?t.leadingSentiment+' · '+t.shareNotAvailable:t.chartHint}</p>
    <div className="h-[270px] w-full min-w-0" aria-label={t.trend} data-testid="candidate-trend-chart">
     <ResponsiveContainer width="100%" height="100%">
      <LineChart data={chart} margin={{top:12,right:14,left:1,bottom:8}} onClick={e=>{if(e?.activeLabel)setPickedDate(e.activeLabel)}}>
       <CartesianGrid stroke="#dce1e6" strokeDasharray="3 4" vertical={false}/>
       <XAxis dataKey="date" tickFormatter={d=>formatDate(d,locale)} tick={{fontSize:10,fill:'#6b7682'}} minTickGap={24}/>
       <YAxis domain={metric==='sentiment'?[0,100]:[0,'auto']} tickFormatter={metric==='sentiment'?n=>n+'%':undefined} width={49} tick={{fontSize:10,fill:'#6b7682'}}/>
       <Tooltip labelFormatter={d=>formatDate(d,locale)} formatter={(v,k)=>{
        if(metric==='sentiment')return [Number(v).toFixed(1)+'%',t.leadingSentiment];
        return [fmt(v),focus.find(x=>String(x.id)===String(k))?.name||k];
       }} contentStyle={{border:'1px solid #d9dfe5',borderRadius:9,fontSize:12,boxShadow:'0 8px 25px #24344726'}}/>
       {metric==='sentiment'?
        <Line key="sentimentShare" name={t.leadingSentiment} type="linear" dataKey="sentimentShare" stroke="#89939d" strokeWidth={2.5} connectNulls={false} isAnimationActive={false}
         dot={({cx,cy,payload})=>payload?.sentimentShare==null?null:<circle key={payload.date} cx={cx} cy={cy} r={3.5} fill={{positive:'#358567',neutral:'#d2a23c',negative:'#bd5058'}[payload.sentimentTone]||'#89939d'} stroke="#fff" strokeWidth={1}/>}
         activeDot={{r:5}}/>:
        chartCandidates.filter(c=>!c.missing).map(c=><Line key={c.id} type="monotone" dataKey={String(c.id)} stroke={colors[c.index%colors.length]} strokeWidth={2.5} dot={false} activeDot={{r:5}} isAnimationActive={false}/>)}
      </LineChart>
     </ResponsiveContainer>
    </div>
    {pickedDate&&<div className="flex flex-wrap items-center gap-3 rounded-md border border-[#eee6e5] bg-[#f8f6f5] px-3 py-2 text-xs"><strong>{t.selected}: {formatDate(pickedDate,locale)}</strong>{metric!=='sentiment'&&<span>{fmt(selectedDatePosts)} {t.mentions}</span>}<button type="button" className="font-semibold text-[#a52a2f] underline" onClick={()=>setPickedDate(null)}>{t.cleared}</button></div>}
    <div className="flex flex-wrap justify-between gap-2 text-[11px] text-slate-500"><span>{days.length>0?formatDate(days[0],locale)+' – '+formatDate(days[days.length-1],locale):''}</span><span>{t.chartHover}</span></div>
    <details className="text-[11px] text-slate-500"><summary className="w-fit cursor-pointer underline underline-offset-2">{t.chartMethod}</summary><p className="mt-2">{t.sample}. {metric==='sentiment'?t.coverage:t.trendDescription}</p></details>
   </div>
  </Section>
  <Section number="02" title={t.overview} description={t.overviewDescription} action={<div className="flex flex-wrap items-center gap-2">
   <span className="rounded-md bg-slate-100 px-2.5 py-1.5 text-xs font-medium text-slate-600">{language==='id'?period+' '+t.days:t.last+' '+period+' '+t.days}</span>
   <label className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600">{t.sortOverview}<select aria-label={t.sortOverview} className="h-9 rounded-md border border-slate-200 bg-white px-2.5 text-sm" value={overviewSort} onChange={e=>setOverviewSort(e.target.value)}><option value="mentions">{t.mostMentions}</option><option value="engagement">{t.mostEngagement}</option></select></label>
   <Link to="/watchlist" className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 px-3 py-2 text-sm font-semibold hover:bg-slate-50">{t.full}<ArrowRight size={13}/></Link>
   </div>}>
   <div className="overflow-x-auto px-4 sm:px-5" data-testid="candidate-overview-prototype">
    <table className="w-full min-w-[940px] table-fixed border-collapse text-left text-[13px]">
     <colgroup><col style={{width:'22%'}}/><col style={{width:'18%'}}/><col style={{width:'10%'}}/><col style={{width:'12%'}}/><col style={{width:'22%'}}/><col style={{width:'16%'}}/></colgroup>
     <thead><tr>{[t.candidate,t.status,t.mentions,t.engagement,t.sentimentShare,t.daily].map((x,i)=><th scope="col" key={x} className={'border-b border-slate-200 px-2.5 py-3.5 text-[11px] font-bold uppercase leading-tight tracking-wide text-slate-500 '+([2,3].includes(i)?'text-right':'')}>{x}</th>)}</tr></thead>
     <tbody className="divide-y divide-slate-100">{overviewRows.map(c=><tr key={c.id} tabIndex={0} title={t.openListening+': '+c.name} aria-label={t.openListening+': '+c.name}
     onClick={e=>{if(!e.target.closest('a,button,input,select'))navigate('/watchlist/'+c.id)}}
     onKeyDown={e=>{if(e.target===e.currentTarget&&(e.key==='Enter'||e.key===' ')){e.preventDefault();navigate('/watchlist/'+c.id)}}}
     className={'cursor-pointer transition-colors hover:bg-[#faf0f1] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#a52a2f] '+(String(c.id)===available?'bg-red-50/25':'')}>
      <td className="px-2.5 py-3.5"><Link to={'/watchlist/'+c.id} aria-label={t.openListening+': '+c.name} className="flex min-w-0 items-center gap-3 text-left text-[14px] font-semibold text-slate-800 hover:text-[#a52a2f]"><Portrait name={c.name} asset={assets['candidate:'+c.id]} small/><span className="min-w-0 break-words leading-tight">{c.name}<small className="mt-1 block text-[11px] font-normal text-slate-500">{candidateTier(c)?t[candidateTier(c)]+' · ':''}{[c.regency_city,c.province].filter(Boolean).join(', ')}</small></span></Link></td>
      <td className="px-2.5 py-3.5"><ViolationPill status={c.violationStatus} t={t}/></td>
      <td className="px-2.5 py-3.5 text-right text-sm font-bold tabular-nums">{c.missing?'—':fmt(c.mentions)}</td>
      <td className="px-2.5 py-3.5 text-right text-sm font-bold tabular-nums">{c.missing?'—':c.covered?fmt(c.engagement):t.notAvailable}</td>
      <td className="px-2.5 py-3.5">{c.missing?'—':<SentimentShare counts={c.sentiments} t={t}/>}</td>
      <td className="px-2.5 py-3.5"><Spark daily={c.daily} locale={locale}/></td>
     </tr>)}</tbody>
    </table>
   </div>
   <div className="flex flex-wrap items-center gap-3 px-5 pb-2 pt-3 text-[11px] text-slate-500"><div className="flex flex-wrap gap-3">{['positive','neutral','negative'].map((key,i)=><span className="inline-flex items-center gap-1.5" key={key}><i className="h-2 w-2 rounded-full" style={{backgroundColor:['#358567','#d2a23c','#bd5058'][i]}}/>{t[key]}</span>)}</div><span className="ml-auto">{t.coverage}</span></div>
   <p className="px-5 pb-4 text-[11px] text-slate-500">{t.reviewDisclaimer}</p>
  </Section>
  <Section number="03" title={t.brief} description={t.briefDescription} action={aiAction}>
   <div className="space-y-3 p-5">
    {briefError&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm">{briefError}</p>}
    {briefState.status==='storage_unavailable'&&<p role="alert" data-testid="candidate-brief-schema-not-ready" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{t.storageUnavailable}</p>}
    {briefBusy||briefState.status==='loading'?<p role="status" className="text-sm text-slate-600">{briefBusy?t.generating:t.loading}</p>:
    briefState.status==='storage_unavailable'?null:
    <div className="rounded-lg bg-[#f9f3f3] p-4">
      <p className="text-xs font-bold uppercase text-[#a52a2f]">{t.summaryLabel}</p>
      <h3 className="mt-2 font-semibold">{briefingCandidate?.name||t.allCandidates}</h3>
      {readyBrief?<><p className="mt-2 text-sm leading-relaxed text-slate-800">{localized('briefing')}</p>
        <p className="mt-3 text-xs text-slate-500">{t.sourcePosts}: {fmt(readyBrief.analyzed_saved_posts||0)} · {t.provider}: {briefState.model||'—'}{formattedGenerated?' · '+t.generatedAt+': '+formattedGenerated:''}{briefState.generation_mode?' · '+(briefState.generation_mode==='AUTO'?t.autoLabel:t.manualLabel):''}</p>
        {sourceLinks(readyBrief.briefing_sources)}
        {localized('limitations')&&<p className="mt-3 text-xs text-slate-500">{t.limitations}: {localized('limitations')}</p>}
      </>:<p className="mt-2 text-sm text-slate-700">{t.notGenerated}</p>}
    </div>}
    {available==='all'&&briefingCandidate&&<p className="text-xs text-slate-500">{t.onlyCandidate}</p>}
    <p className="text-xs text-slate-500">{t.autoStatus}</p>
    <p className="text-xs text-slate-500">{t.aiNotice}</p>
   </div>
  </Section>
  <Section number="04" title={t.priority} description={t.priorityDescription}>
    <div className="space-y-3 p-5">
      {readyBrief&&readyBrief.priorities?.length?readyBrief.priorities.map((item,i)=><article key={i} className="rounded-lg border border-slate-200 p-4">
        <h3 className="font-semibold text-slate-900">{language==='id'?item.title_id:item.title_en}</h3>
        <p className="mt-2 text-sm leading-relaxed text-slate-700">{language==='id'?item.explanation_id:item.explanation_en}</p>
        <p className="mt-2 text-sm text-slate-600"><strong>{language==='id'?'Langkah verifikasi':'Suggested verification'}:</strong> {language==='id'?item.verification_id:item.verification_en}</p>
        {sourceLinks(item.sources)}
      </article>):<p className="text-sm text-slate-700">{readyBrief?t.priorityEmpty:t.noPriority}</p>}
      <p className="text-xs text-slate-500">{t.aiNotice}</p>
    </div>
  </Section>
 </div>
}
