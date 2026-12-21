
import {useEffect,useMemo,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {RotateCcw,ArrowRight,ImageOff,Download} from 'lucide-react';
import {LineChart,Line,ResponsiveContainer,CartesianGrid,Tooltip,XAxis,YAxis,AreaChart,Area} from 'recharts';
import {useLanguage} from '@/lib/LanguageContext';
import {registry,useRegistry} from '@/components/intel/useIntel';
import {useBannerAssets} from '@/components/intel/BannerArtwork';
import CandidateIntelligenceLandscape from '@/components/intel/CandidateIntelligenceLandscape';
import {candidateReportingDays,candidateVolumeTrend,candidateDailyValue,candidateSentimentDay,SENTIMENT_KEYS,SENTIMENT_COLORS} from '@/components/intel/candidateIntelligenceTimeline.mjs';

import CandidateSentimentTrend from '@/components/intel/CandidateSentimentTrend';
import CandidateSentimentEvidence from '@/components/intel/CandidateSentimentEvidence';
import {aggregateCandidateSentiment} from '@/components/intel/candidateSentimentAggregate.mjs';

// Candidate Intelligence intentionally has no fixture candidates or synthetic metrics.
// Counts and daily buckets come from the same scoped, deduplicated Watchlist feed.
const strings={
 en:{downloadPdf:'Download PDF report',preparingPdf:'Preparing PDF…',pdfFailed:'Unable to create the PDF report.',title:'Candidate Intelligence',subtitle:'Saved public conversation activity about registered candidates.',jur:'Authorized jurisdiction',all:'All jurisdictions',period:'Reporting period',last:'Last',days:'days',metric:'Trend metric',sentiment:'Sentiment',dailySentiment:'Daily sentiment volume',netSentiment:'Net sentiment',netToggle:'Toggle net sentiment line',sentimentExplanation:'Bar height shows classified post counts; colors identify sentiment and blank dates have no classified posts',sentimentVolumeExplanation:'Bar height shows classified post counts. Each segment represents the number of positive, neutral or negative posts',classifiedPosts:'classified posts',blankDates:'Blank dates: no classified posts',chooseSentimentCandidate:'Select candidate for sentiment trend',shareNotAvailable:'No classified sentiment for candidates within this reporting scope.',chartMethod:'Chart details & data coverage',chartHint:'Select one or more candidates to compare daily mentions. Click a candidate in the overview to focus.',chartHover:'Hover for details · Click a point to explore',savedPeriod:'Saved sources',mentions:'Mentions',engagement:'Engagement',candidate:'Candidate',allCandidates:'All candidates',reset:'Reset filters',trend:'Candidate Intelligence Trend',trendDescription:'Explore daily mentions, engagement and sentiment across the selected candidates.',overview:'Candidate Intelligence Overview',overviewDescription:'Candidate-related conversations, sentiment and supervision findings.',status:'Violation Status',own:'Own posts',related:'Posts about them',brief:'Situation Briefing',briefDescription:'Source-grounded AI briefing for the selected candidate and period.',priority:'Priority Intelligence & Actions',priorityDescription:'AI-generated observations for officer verification.',notGenerated:'No AI briefing has been generated for this candidate and reporting period.',generate:'Generate AI briefing (uses API credits)',autoStatus:'When automatic updates are enabled, new saved posts refresh this briefing within the configured interval and API budget.',autoLabel:'Automatically refreshed',manualLabel:'Manually generated',regenerate:'Regenerate briefing (uses API credits)',generating:'Analyzing all eligible saved candidate posts with AI…',briefError:'AI briefing could not be generated or loaded. No artificial insight was substituted.',storageUnavailable:'AI briefing storage is not initialized on this deployment. An administrator must apply the additive database schema migration before AI reports can be generated.',sourceLinks:'Supporting saved posts',generatedAt:'Generated',sourcePosts:'Posts analyzed',provider:'AI model',onlyCandidate:'Displaying the most-mentioned candidate. Select another candidate to generate its briefing.',priorityEmpty:'The AI found no source-supported priority observations.',limitations:'Coverage limitations',noPriority:'No AI-generated priorities have been saved for this selection.',noPosts:'No saved posts in the selected period.',loading:'Loading saved candidate activity…',failed:'Some candidate data could not be loaded. Figures are not estimated.',portrait:'No saved candidate portrait',notAvailable:'Not available',coverage:'Reported engagement excludes missing values. Sentiment share is calculated from classified saved posts only; unclassified posts are excluded.',full:'Open Candidate Listening',source:'No violation recorded',potentialViolation:'Potential Violation',verifiedNoViolation:'No Violation Identified',requiresVerification:'Requires Verification',openListening:'Open Candidate Listening for',sentimentShare:'Sentiment Share',noSentiment:'No classified sentiment',tier:'Candidate tier',allTiers:'All tiers',national:'National',provincial:'Provincial',local:'Regency / City',reviewDisclaimer:'Violation status requires officer-verified review. Mentions, engagement and sentiment do not establish a violation.',candidateNames:'Registered candidates',positive:'Positive',neutral:'Neutral',negative:'Negative',aiNotice:'AI assessment is still under development. This page does not invent sentiment, findings or priorities.',allDates:'Select a point on the trend to see its date.',summaryLabel:'AI intelligence report',refresh:'Refresh saved data',noCandidates:'No registered candidate profiles are available.',date:'Date',postCount:'Saved posts',sample:'Verified source scope: stored Watchlist posts only',notAssessed:'Not assessed',sortOverview:'Sort overview',mostMentions:'Most mentions',mostEngagement:'Most engagement',showAll:'Show all',hideLine:'Hide candidate line',showLine:'Show candidate line',latest:'Latest saved post',link:'View source profile',selected:'Selected date',cleared:'Clear date',sentimentLeadersTitle:'Top 3 candidates',noSentimentLeaders:'No candidates with classified posts of this sentiment on this date.',sentimentLeaderCount:'classified posts',sentimentOverlapNote:'A post can mention multiple candidates; these per-candidate totals may overlap.',clickSentiment:'Click a sentiment bar or net sentiment point to explore supporting saved posts'},
 id:{downloadPdf:'Unduh laporan PDF',preparingPdf:'Menyiapkan PDF…',pdfFailed:'Gagal membuat laporan PDF.',title:'Intelijen Kandidat',subtitle:'Aktivitas percakapan publik tersimpan tentang kandidat terdaftar.',jur:'Wilayah yang berwenang',all:'Semua wilayah',period:'Periode laporan',last:'',days:'hari terakhir',metric:'Metrik tren',sentiment:'Sentimen',dailySentiment:'Volume sentimen harian',netSentiment:'Sentimen bersih',netToggle:'Tampilkan atau sembunyikan garis sentimen bersih',sentimentExplanation:'Tinggi batang menunjukkan jumlah unggahan terklasifikasi; warna menunjukkan sentimen',sentimentVolumeExplanation:'Tinggi batang menunjukkan jumlah unggahan terklasifikasi. Setiap bagian menunjukkan jumlah unggahan positif, netral, atau negatif',classifiedPosts:'unggahan terklasifikasi',blankDates:'Tanggal kosong: tidak ada unggahan terklasifikasi',chooseSentimentCandidate:'Pilih kandidat untuk tren sentimen',shareNotAvailable:'Tidak ada sentimen terklasifikasi untuk kandidat dalam cakupan laporan ini.',chartMethod:'Detail grafik & cakupan data',chartHint:'Pilih satu atau beberapa kandidat untuk membandingkan penyebutan harian. Klik kandidat pada ringkasan untuk melihat lebih lanjut.',chartHover:'Arahkan kursor untuk detail · Klik titik untuk menjelajah',savedPeriod:'Sumber tersimpan',mentions:'Penyebutan',engagement:'Interaksi',candidate:'Kandidat',allCandidates:'Semua kandidat',reset:'Atur ulang filter',trend:'Tren Intelijen Kandidat',trendDescription:'Amati penyebutan, interaksi, dan sentimen harian kandidat dalam cakupan yang dipilih.',overview:'Ringkasan Intelijen Kandidat',overviewDescription:'Percakapan tentang kandidat, sentimen, dan temuan pengawasan.',status:'Status Pelanggaran',own:'Unggahan akun resmi',related:'Unggahan tentang mereka',brief:'Ringkasan Situasi',briefDescription:'Ringkasan AI berdasarkan sumber untuk kandidat dan periode yang dipilih.',priority:'Prioritas Intelijen & Tindakan',priorityDescription:'Pengamatan AI untuk verifikasi petugas.',notGenerated:'Belum ada ringkasan AI untuk kandidat dan periode yang dipilih.',generate:'Buat ringkasan AI (menggunakan kredit API)',autoStatus:'Jika pembaruan otomatis diaktifkan, unggahan baru akan memperbarui ringkasan sesuai interval dan batas biaya API.',autoLabel:'Diperbarui otomatis',manualLabel:'Dibuat secara manual',regenerate:'Buat ulang ringkasan (menggunakan kredit API)',generating:'AI sedang menganalisis semua unggahan kandidat tersimpan yang memenuhi syarat…',briefError:'Ringkasan AI tidak dapat dibuat atau dimuat. Tidak ada kesimpulan buatan yang ditampilkan.',storageUnavailable:'Penyimpanan ringkasan AI belum diinisialisasi pada deployment ini. Administrator perlu menerapkan migrasi skema basis data tambahan sebelum laporan AI dapat dibuat.',sourceLinks:'Unggahan sumber pendukung',generatedAt:'Dibuat',sourcePosts:'Unggahan dianalisis',provider:'Model AI',onlyCandidate:'Menampilkan kandidat dengan penyebutan terbanyak. Pilih kandidat lain untuk membuat ringkasannya.',priorityEmpty:'AI tidak menemukan prioritas yang didukung sumber.',limitations:'Batasan cakupan',noPriority:'Belum ada prioritas AI yang tersimpan untuk pilihan ini.',noPosts:'Tidak ada unggahan tersimpan dalam periode ini.',loading:'Memuat aktivitas kandidat tersimpan…',failed:'Sebagian data kandidat tidak dapat dimuat. Angka tidak diestimasi.',portrait:'Potret kandidat belum tersimpan',notAvailable:'Tidak tersedia',coverage:'Total interaksi tidak mencakup nilai yang tidak tersedia. Proporsi sentimen dihitung hanya dari unggahan tersimpan yang memiliki klasifikasi; unggahan tanpa klasifikasi dikecualikan.',full:'Buka Pemantauan Kandidat',source:'Tidak ada pelanggaran tercatat',potentialViolation:'Potensi Pelanggaran',verifiedNoViolation:'Tidak Ada Pelanggaran Teridentifikasi',requiresVerification:'Perlu Verifikasi',openListening:'Buka Pemantauan Kandidat untuk',sentimentShare:'Proporsi Sentimen',noSentiment:'Belum ada sentimen terklasifikasi',tier:'Tingkat kandidat',allTiers:'Semua tingkat',national:'Nasional',provincial:'Provinsi',local:'Kabupaten / Kota',reviewDisclaimer:'Status pelanggaran memerlukan tinjauan petugas terverifikasi. Penyebutan, interaksi, dan sentimen tidak menetapkan adanya pelanggaran.',candidateNames:'Kandidat terdaftar',positive:'Positif',neutral:'Netral',negative:'Negatif',aiNotice:'Penilaian AI masih dikembangkan. Halaman ini tidak membuat-buat sentimen, temuan atau prioritas.',allDates:'Pilih titik grafik untuk melihat tanggalnya.',summaryLabel:'Laporan intelijen AI',refresh:'Perbarui data tersimpan',noCandidates:'Tidak ada profil kandidat terdaftar.',date:'Tanggal',postCount:'Unggahan tersimpan',sample:'Cakupan sumber terverifikasi: hanya unggahan Watchlist tersimpan',notAssessed:'Belum dinilai',sortOverview:'Urutkan ringkasan',mostMentions:'Penyebutan terbanyak',mostEngagement:'Interaksi terbanyak',showAll:'Tampilkan semua',hideLine:'Sembunyikan garis kandidat',showLine:'Tampilkan garis kandidat',latest:'Unggahan terakhir tersimpan',link:'Lihat profil sumber',selected:'Tanggal dipilih',cleared:'Hapus tanggal',sentimentLeadersTitle:'3 kandidat teratas',noSentimentLeaders:'Tidak ada kandidat dengan unggahan terklasifikasi untuk sentimen ini pada tanggal tersebut.',sentimentLeaderCount:'unggahan terklasifikasi',sentimentOverlapNote:'Satu unggahan dapat menyebut beberapa kandidat; total per kandidat dapat tumpang tindih.',clickSentiment:'Klik batang sentimen atau titik sentimen bersih untuk melihat unggahan pendukung'}
};
const colors=['#a52a2f','#297c70','#3b6b96','#946f46','#6a6398','#ad6a8c','#567f40','#43515f'];
const parseDate=s=>/^\d{4}-\d{2}-\d{2}$/.test(s||'')?s:null;
const int=v=>Number.isFinite(Number(v))?Number(v):0;
const formatDate=(s,locale)=>s?new Intl.DateTimeFormat(locale,{month:'short',day:'numeric',timeZone:'UTC'}).format(new Date(s+'T12:00:00Z')):'—';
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
function Spark({daily,days,locale,metric,t}){
 // The sparkline uses exactly the same selected dates as the main chart.
 const {points:data,direction:trend}=candidateVolumeTrend(daily,days,metric);
 const colors=trend==='up'?{line:'#2f9b62',area:'#d9eee3'}:trend==='down'?{line:'#bd5058',area:'#f9e4e6'}:{line:'#64748b',area:'#e2e8f0'};
 const hasData=data.some(d=>d[metric]!=null);
 return <div className="h-11 w-full max-w-[132px]" role="img" data-testid="candidate-daily-sparkline" data-trend={trend} data-metric={metric} data-period={days.length} data-start={days[0]} data-end={days.at(-1)} aria-label={t[metric]+' ('+trend+'): '+data.map(d=>formatDate(d.date,locale)+': '+(d[metric]??t.notAvailable)).join(', ')}>
  {hasData?<ResponsiveContainer width="100%" height="100%"><AreaChart data={data} margin={{top:3,bottom:2,left:2,right:2}}><Area dataKey={metric} connectNulls={false} type="monotone" stroke={colors.line} fill={colors.area} fillOpacity={0.75} strokeWidth={2} dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer>:<span className="text-xs text-slate-500">—</span>}
 </div>;
}
function Portrait({name,asset,small=false}){const [failed,setFailed]=useState(false);useEffect(()=>setFailed(false),[asset?.url]);return <span className={(small?'h-[42px] w-[40px] rounded-md text-sm':'h-11 w-11 rounded-full text-sm')+' flex shrink-0 items-center justify-center overflow-hidden border bg-slate-100 font-semibold text-slate-600'}>{asset?.url&&!failed?<img src={asset.url} onError={()=>setFailed(true)} referrerPolicy="no-referrer" alt={name} className="h-full w-full object-cover"/>:<span title="No stored candidate portrait">{name?.split(/\s+/).slice(0,2).map(s=>s[0]).join('').toUpperCase()||<ImageOff size={16}/>}</span>}</span>}
export default function CandidateIntelligence(){
 const navigate=useNavigate();
 const {language}=useLanguage(),t=strings[language==='id'?'id':'en'],locale=language==='id'?'id-ID':'en-US';
 const {items,loading:registryLoading,error:registryError}=useRegistry({candidateOnly:true});
 const {assets,loading:artworkLoading}=useBannerAssets();
 const [snapshots,setSnapshots]=useState({}),[pending,setPending]=useState(false),[refreshKey,setRefreshKey]=useState(0),[region,setRegion]=useState('all'),[tier,setTier]=useState('all'),[period,setPeriod]=useState(30),[metric,setMetric]=useState('mentions'),[volumeMetric,setVolumeMetric]=useState('mentions'),[overviewSort,setOverviewSort]=useState('mentions'),[hiddenSeries,setHiddenSeries]=useState([]),[selected,setSelected]=useState('all'),[pickedDate,setPickedDate]=useState(null);
 const [sentimentSelection,setSentimentSelection]=useState(null);
 const chartContainerRef=useRef(null);
 useEffect(()=>{
  if(!sentimentSelection)return undefined;
  const close=()=>setSentimentSelection(null);
  const key=event=>{if(event.key==='Escape')close()};
  const outside=event=>{
   if(!event.target?.closest?.('[data-testid="candidate-sentiment-evidence"]')&&
      !event.target?.closest?.('[data-testid="candidate-trend-chart"]'))close();
  };
  // Keep clicked evidence open while navigating around the chart. The overlay
  // is positioned inside the chart, so it follows its source while scrolling.
  // Dismiss only once the chart itself has left the visible viewport.
  const chart=chartContainerRef.current;
  const observer=chart&&typeof IntersectionObserver!=='undefined'?new IntersectionObserver(entries=>{
   if(entries[0]&&!entries[0].isIntersecting)close();
  },{threshold:0}):null;
  if(observer&&chart)observer.observe(chart);
  window.addEventListener('keydown',key);
  document.addEventListener('pointerdown',outside);
  window.addEventListener('resize',close);
  return()=>{observer?.disconnect();window.removeEventListener('keydown',key);
   document.removeEventListener('pointerdown',outside);window.removeEventListener('resize',close)};
 },[sentimentSelection]);
 const [landscapePdfSnapshot,setLandscapePdfSnapshot]=useState({key:'',result:null});
 const [pdfBusy,setPdfBusy]=useState(false),[pdfError,setPdfError]=useState('');
 const candidates=useMemo(()=>items.filter(c=>c.type==='Candidate'&&c.status!=='Inactive'),[items]);
 useEffect(()=>{
   if(!candidates.length){setSnapshots({});setPending(false);return}
   let active=true;setPending(true);
   const candidateIds=candidates.map(c=>Number(c.id));
   registry('candidateIntelligenceMetricsBatch',{
     candidate_ids:candidateIds,
     force_refresh:refreshKey>0,
     include_sentiment_sources:true
   }).then(response=>{
     if(!active)return;
     if(response?.contract!=='BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1')
       throw Error('Candidate metrics batch contract unavailable');
     const values={};
     for(const c of candidates){
       const data=response?.metrics?.[String(c.id)];
       values[String(c.id)]=data?{data}:{error:'Unable to read candidate sources'};
     }
     setSnapshots(values);
     setPending(false);
   }).catch(error=>{
     if(!active)return;
     setSnapshots(Object.fromEntries(candidates.map(c=>[String(c.id),{
       error:error?.message||'Unable to read candidate sources'
     }])));
     setPending(false);
   });
   return ()=>{active=false};
 },[JSON.stringify(candidates.map(c=>c.id)),refreshKey]);
 const regions=[...new Set(candidates.map(c=>c.province).filter(Boolean))].sort();
 const visible=candidates.filter(c=>(region==='all'||c.province===region)&&(tier==='all'||candidateTier(c)===tier));
 const available=selected==='all'||visible.some(c=>String(c.id)===selected)?selected:'all';
 const days=candidateReportingDays(period);
 const inPeriod=post=>post.date>=days[0]&&post.date<=days.at(-1);
 const byCandidate=visible.map((c,index)=>{
   const r=snapshots[String(c.id)]||{},allDaily=r.data?.daily||[];
   const daily=allDaily.filter(inPeriod),mentions=daily.reduce((a,x)=>a+int(x.mentions),0),engagement=daily.reduce((a,x)=>a+int(x.engagement),0);
   const covered=daily.reduce((a,x)=>a+int(x.engagement_available_posts),0);
   return {...c,index,daily,mentions,engagement,covered,sentiments:sumSentiment(daily),violationStatus:r.data?.violation_status||'NO_VIOLATION_RECORDED',missing:!r.data,error:r.error};
 });
 const focus=byCandidate.filter(x=>available==='all'||String(x.id)===available);
 const overviewRows=[...byCandidate].sort((a,b)=>a.missing!==b.missing?(a.missing?1:-1):(b[overviewSort]-a[overviewSort])||a.name.localeCompare(b.name));
 const chartCandidates=focus.filter(c=>!hiddenSeries.includes(String(c.id)));
 const selectCandidate=id=>{setSelected(id);setHiddenSeries(old=>old.filter(v=>v!==id));setPickedDate(null);setSentimentSelection(null)};
 const toggleLine=id=>{setHiddenSeries(old=>old.includes(id)?old.filter(v=>v!==id):[...old,id]);setPickedDate(null);setSentimentSelection(null)};
 const sentimentSourceScope=focus.filter(x=>!x.missing).map(x=>({id:x.id,name:x.name,sources:snapshots[String(x.id)]?.data?.sentiment_sources||[]}));
 const allCandidateSentiment=aggregateCandidateSentiment(sentimentSourceScope,days);
 const activeSentimentSelection=sentimentSelection?.metric===metric&&days.includes(sentimentSelection.date)?sentimentSelection:null;
 const anchorForClick=(date,event)=>{
  const evt=event?.nativeEvent||event;
  if(Number.isFinite(evt?.clientX)&&Number.isFinite(evt?.clientY)&&(evt.clientX||evt.clientY))
   return {x:evt.clientX,y:evt.clientY};
  const rect=chartContainerRef.current?.getBoundingClientRect();
  if(!rect)return null;
  const i=days.indexOf(date);
  return {x:rect.left+50+Math.max(i,0)*(rect.width-105)/Math.max(days.length-1,1),y:rect.top+125};
 };
 const chart=days.map(date=>{
  const obj={date};
  for(const p of focus){
   const d=p.daily.find(x=>x.date===date);
   obj[String(p.id)]=p.missing?null:candidateDailyValue(d,volumeMetric);
  }
  Object.assign(obj,candidateSentimentDay({sentiment_counts:allCandidateSentiment.get(date)}));
  return obj;
 });
 const sum=field=>focus.reduce((a,x)=>a+int(x[field]),0),total=sum('mentions'),engagement=sum('engagement');
 const errors=registryError||byCandidate.some(x=>x.error);
 const last=focus.flatMap(c=>c.daily.map(d=>d.date)).sort().at(-1);
 const fmt=n=>new Intl.NumberFormat(locale).format(n);
 const fmtPercent=n=>new Intl.NumberFormat(locale,{maximumFractionDigits:1}).format(n)+'%';
 const reset=()=>{setRegion('all');setTier('all');setPeriod(30);setMetric('mentions');setVolumeMetric('mentions');setOverviewSort('mentions');setHiddenSeries([]);setSelected('all');setPickedDate(null);setSentimentSelection(null)};
 const chosen=focus.find(x=>String(x.id)===available);
 const selectedDay=chart.find(row=>row.date===pickedDate);
 const selectedValues=focus.map(c=>selectedDay?.[String(c.id)]).filter(v=>v!=null);
 const selectedDatePosts=selectedValues.length?selectedValues.reduce((a,v)=>a+v,0):null;
 const pdfScopeReady=landscapePdfSnapshot.key===(period+'|'+region+'|'+tier)&&landscapePdfSnapshot.result?.status!=='loading';
 async function downloadPdf(){
  if(pdfBusy||pending||registryLoading||artworkLoading||!pdfScopeReady)return;
  setPdfBusy(true);setPdfError('');
  try{
   const {buildCandidateExportSnapshot,downloadCandidateIntelligencePdf}=await import('@/components/intel/candidateIntelligencePdf.mjs');
   const series=metric==='sentiment'?SENTIMENT_KEYS.map(key=>({id:key,name:t[key],color:SENTIMENT_COLORS[key]})):
    chartCandidates.filter(c=>!c.missing).map(c=>({id:String(c.id),name:c.name,color:colors[c.index%colors.length]}));
   const chosenName=available==='all'?t.allCandidates:focus.find(c=>String(c.id)===available)?.name||t.allCandidates;
   const snapshot=buildCandidateExportSnapshot({
    language,filters:{region,tier,period,metric,sort:overviewSort,chartFocus:chosenName,
     hidden:hiddenSeries.map(id=>byCandidate.find(c=>String(c.id)===id)?.name||id)},
    sentimentCandidate:metric==='sentiment'?t.allCandidates:null,rows:overviewRows.map(row=>({...row,portraitUrl:assets['candidate:'+row.id]?.url||null})),chart,series,reportingDays:days,
    reportState:landscapePdfSnapshot.result,reportScopeKey:landscapePdfSnapshot.key,
    selectedDate:metric==='sentiment'?activeSentimentSelection?.date:pickedDate,errors
   });
   await downloadCandidateIntelligencePdf(snapshot);
  }catch(err){setPdfError(err?.message||t.pdfFailed)}
  finally{setPdfBusy(false)}
 }
 return <div data-testid="candidate-intelligence-live" className="mx-auto max-w-[1500px] space-y-4 pb-8">
  <header className="v211-section-banner flex flex-wrap items-center justify-between gap-3"><div><p className="v211-kicker">{language==='id'?'Pusat Komando':'Command Centre'}</p><h1>{t.title}</h1><p>{t.subtitle}</p></div>
   <button type="button" aria-label={t.downloadPdf} data-testid="candidate-intelligence-pdf-export" disabled={pdfBusy||registryLoading||pending||artworkLoading||!candidates.length||!pdfScopeReady}
    onClick={downloadPdf} className="inline-flex items-center gap-2 rounded-lg border border-white/50 bg-white px-4 py-2.5 text-sm font-semibold text-[#801b24] hover:bg-red-50 disabled:cursor-wait disabled:opacity-60"><Download size={16}/>{pdfBusy?t.preparingPdf:t.downloadPdf}</button>
  </header>
  {pdfError&&<p role="alert" data-testid="candidate-pdf-error" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">{t.pdfFailed} {pdfError}</p>}
  <section aria-label={language==='id'?'Filter intelijen':'Intelligence filters'} className={cls+' grid grid-cols-1 gap-3 p-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_auto] md:items-end'} data-testid="candidate-intelligence-filters">
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.jur}</span><select aria-label={t.jur} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={region} onChange={e=>{setRegion(e.target.value);setSelected('all');setPickedDate(null);setSentimentSelection(null)}}><option value="all">{t.all}</option>{regions.map(x=><option key={x} value={x}>{x}</option>)}</select></label>
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.period}</span><select aria-label={t.period} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={period} onChange={e=>{setPeriod(Number(e.target.value));setPickedDate(null);setSentimentSelection(null)}}>{[7,14,30,90].map(n=><option key={n} value={n}>{language==='id'?n+' '+t.days:t.last+' '+n+' '+t.days}</option>)}</select></label>
   <label className="min-w-0 space-y-1 text-xs font-semibold text-slate-600"><span>{t.tier}</span><select aria-label={t.tier} className="h-10 w-full min-w-0 rounded-lg border bg-white px-3 text-sm" value={tier} onChange={e=>{setTier(e.target.value);setSelected('all');setPickedDate(null);setSentimentSelection(null)}}><option value="all">{t.allTiers}</option>{['national','provincial','local'].map(k=><option key={k} value={k}>{t[k]}</option>)}</select></label>
   <button type="button" className="inline-flex h-10 items-center justify-center gap-2 whitespace-nowrap rounded-lg border px-3 text-xs font-semibold" onClick={reset}><RotateCcw size={14}/>{t.reset}</button>
  </section>
  {(registryLoading||pending)&&<p role="status" className="text-sm text-slate-600">{t.loading}</p>}
  {errors&&<p role="alert" className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm">{t.failed}</p>}
  {!registryLoading&&!candidates.length&&<p className={cls+' p-5 text-sm'}>{t.noCandidates}</p>}
  <Section number="01" title={t.trend} description={t.trendDescription} action={<button type="button" disabled={pending||registryLoading} onClick={()=>setRefreshKey(k=>k+1)} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 disabled:opacity-50"><RotateCcw size={13}/>{t.refresh}</button>}>
   <div className="space-y-2.5 px-4 py-4 sm:px-5" data-testid="candidate-trend-prototype">
    <div className="flex flex-wrap items-end justify-between gap-3">
     <label className="flex items-center gap-2 text-xs font-semibold text-slate-600"><span>{t.metric}</span><select aria-label={t.metric} className="h-9 rounded-md border border-slate-300 bg-white px-2 text-xs" value={metric} onChange={e=>{const next=e.target.value;setMetric(next);if(next!=='sentiment')setVolumeMetric(next);else setSelected('all');setPickedDate(null);setSentimentSelection(null)}}>
      <option value="mentions">{t.mentions}</option><option value="engagement">{t.engagement}</option><option value="sentiment">{t.sentiment}</option>
     </select></label>

    </div>
    {metric==='sentiment'?<div ref={chartContainerRef} className="relative isolate" data-testid="candidate-sentiment-chart-with-popover">
     <CandidateSentimentTrend chart={chart} t={t} formatDate={date=>formatDate(date,locale)} formatNumber={fmt} formatPercent={fmtPercent}
      selection={activeSentimentSelection}
      onPick={item=>setSentimentSelection(current=>current?.kind==='bar'&&current?.date===item.date&&current?.sentiment===item.sentiment?null:{...item,kind:'bar',metric:'sentiment'})}
      onPickNet={item=>setSentimentSelection(current=>current?.kind==='net'&&current?.date===item.date?null:{...item,kind:'net',metric:'sentiment'})}/>
     {activeSentimentSelection&&<CandidateSentimentEvidence
      key={activeSentimentSelection.date+'|'+activeSentimentSelection.kind+'|'+activeSentimentSelection.sentiment}
      selection={activeSentimentSelection} candidates={sentimentSourceScope} metricCandidates={focus}
      language={language} formatDate={date=>formatDate(date,locale)} formatNumber={fmt}
      containerRef={chartContainerRef} onClose={()=>setSentimentSelection(null)}/>}

    </div>:<>
    <div className="flex flex-wrap items-center gap-1.5 py-1" aria-label={t.candidateNames}>{focus.map(c=>{const hidden=hiddenSeries.includes(String(c.id));return <button key={c.id} type="button" aria-pressed={!hidden} aria-label={(hidden?t.showLine:t.hideLine)+': '+c.name} title={(hidden?t.showLine:t.hideLine)+': '+c.name} onClick={()=>toggleLine(String(c.id))} className={'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] transition-opacity '+(hidden?'border-slate-200 bg-slate-50 opacity-40 line-through':'border-slate-200 bg-white opacity-100 hover:bg-slate-50')}><i style={{backgroundColor:colors[c.index%colors.length]}} className="h-2 w-2 rounded-full"/>{c.name}</button>})}</div>
    <p className="text-[11px] text-slate-500">{t.chartHint}</p>
    <div ref={chartContainerRef} className="relative h-[270px] w-full min-w-0" aria-label={t.trend} data-testid="candidate-trend-chart">
     <ResponsiveContainer width="100%" height="100%">
      <LineChart data={chart} margin={{top:12,right:14,left:1,bottom:8}} onClick={(e,event)=>{
       const date=e?.activeLabel;
       if(!date||!chartCandidates.some(c=>Number(c.daily.find(d=>d.date===date)?.mentions)>0))return;
       setPickedDate(date);
       setSentimentSelection(current=>current?.date===date&&current?.metric===metric?null:
        {date,kind:'volume',metric,anchor:anchorForClick(date,event)});
      }}>
       <CartesianGrid stroke="#dce1e6" strokeDasharray="3 4" vertical={false}/>
       <XAxis dataKey="date" tickFormatter={d=>formatDate(d,locale)} tick={{fontSize:10,fill:'#6b7682'}} minTickGap={24}/>
       <YAxis domain={[0,'auto']} width={49} tickFormatter={n=>new Intl.NumberFormat(locale,{notation:'compact',maximumFractionDigits:1}).format(n)} tick={{fontSize:10,fill:'#6b7682'}}/>
       <Tooltip labelFormatter={d=>formatDate(d,locale)} formatter={(v,k)=>{
        return [fmt(v),focus.find(x=>String(x.id)===String(k))?.name||k];
       }} contentStyle={{border:'1px solid #d9dfe5',borderRadius:9,fontSize:12,boxShadow:'0 8px 25px #24344726'}}/>
       {chartCandidates.filter(c=>!c.missing).map(c=><Line key={c.id} type="monotone" dataKey={String(c.id)} stroke={colors[c.index%colors.length]} strokeWidth={2.5} dot={false} activeDot={{r:5}} isAnimationActive={false}/>)}
      </LineChart>
     </ResponsiveContainer>
     {activeSentimentSelection&&<CandidateSentimentEvidence
      key={activeSentimentSelection.date+'|'+metric}
      selection={activeSentimentSelection} candidates={sentimentSourceScope} metricCandidates={chartCandidates}
      language={language} formatDate={date=>formatDate(date,locale)} formatNumber={fmt}
      containerRef={chartContainerRef} onClose={()=>setSentimentSelection(null)}/>}
    </div>
    </>}
    {metric!=='sentiment'&&pickedDate&&<div className="flex flex-wrap items-center gap-3 rounded-md border border-[#eee6e5] bg-[#f8f6f5] px-3 py-2 text-xs"><strong>{t.selected}: {formatDate(pickedDate,locale)}</strong><span>{selectedDatePosts==null?t.notAvailable:fmt(selectedDatePosts)} {t[volumeMetric]}</span><button type="button" className="font-semibold text-[#a52a2f] underline" onClick={()=>setPickedDate(null)}>{t.cleared}</button></div>}
    <div className="flex flex-wrap justify-between gap-2 text-[11px] text-slate-500"><span>{days.length>0?formatDate(days[0],locale)+' – '+formatDate(days[days.length-1],locale):''}</span><span>{metric==='sentiment'?t.clickSentiment:language==='id'?'Arahkan kursor untuk angka · Klik titik untuk melihat kandidat dan unggahan':'Hover for numbers · Click a point to see candidates and posts'}</span></div>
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
     <thead><tr>{[t.candidate,t.status,t.mentions,t.engagement,t.sentimentShare,language==='id'?'Tren '+period+' Hari':period+'-Day Trend'].map((x,i)=><th scope="col" key={x} className={'border-b border-slate-200 px-2.5 py-3.5 text-[11px] font-bold uppercase leading-tight tracking-wide text-slate-500 '+([2,3].includes(i)?'text-right':'')}>{x}{i===5&&<span className="mt-1 block text-[10px] font-medium normal-case text-slate-500">{t[volumeMetric]}</span>}</th>)}</tr></thead>
     <tbody className="divide-y divide-slate-100">{overviewRows.map(c=><tr key={c.id} tabIndex={0} title={t.openListening+': '+c.name} aria-label={t.openListening+': '+c.name}
     onClick={e=>{if(!e.target.closest('a,button,input,select'))navigate('/watchlist?person='+encodeURIComponent(c.id))}}
     onKeyDown={e=>{if(e.target===e.currentTarget&&(e.key==='Enter'||e.key===' ')){e.preventDefault();navigate('/watchlist?person='+encodeURIComponent(c.id))}}}
     className={'cursor-pointer transition-colors hover:bg-[#faf0f1] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[#a52a2f] '+(String(c.id)===available?'bg-red-50/25':'')}>
      <td className="px-2.5 py-3.5"><Link to={'/watchlist?person='+encodeURIComponent(c.id)} aria-label={t.openListening+': '+c.name} className="flex min-w-0 items-center gap-3 text-left text-[14px] font-semibold text-slate-800 hover:text-[#a52a2f]"><Portrait name={c.name} asset={assets['candidate:'+c.id]} small/><span className="min-w-0 break-words leading-tight">{c.name}<small className="mt-1 block text-[11px] font-normal text-slate-500">{candidateTier(c)?t[candidateTier(c)]+' · ':''}{[c.regency_city,c.province].filter(Boolean).join(', ')}</small></span></Link></td>
      <td className="px-2.5 py-3.5"><ViolationPill status={c.violationStatus} t={t}/></td>
      <td className="px-2.5 py-3.5 text-right text-sm font-bold tabular-nums">{c.missing?'—':fmt(c.mentions)}</td>
      <td className="px-2.5 py-3.5 text-right text-sm font-bold tabular-nums">{c.missing?'—':c.covered?fmt(c.engagement):t.notAvailable}</td>
      <td className="px-2.5 py-3.5">{c.missing?'—':<SentimentShare counts={c.sentiments} t={t}/>}</td>
      <td className="px-2.5 py-3.5">{c.missing?'—':<Spark daily={c.daily} days={days} locale={locale} metric={volumeMetric} t={t}/>}</td>
     </tr>)}</tbody>
    </table>
   </div>
   <div className="flex flex-wrap items-center gap-3 px-5 pb-2 pt-3 text-[11px] text-slate-500"><div className="flex flex-wrap gap-3">{['positive','neutral','negative'].map((key,i)=><span className="inline-flex items-center gap-1.5" key={key}><i className="h-2 w-2 rounded-full" style={{backgroundColor:['#358567','#d2a23c','#bd5058'][i]}}/>{t[key]}</span>)}</div><span className="ml-auto">{t.coverage}</span></div>
   <p className="px-5 pb-4 text-[11px] text-slate-500">{t.reviewDisclaimer}</p>
  </Section>
  <CandidateIntelligenceLandscape period={period} region={region} tier={tier} language={language} latestSourceDate={byCandidate.flatMap(c=>c.daily.filter(d=>int(d.mentions)>0).map(d=>d.date)).sort().at(-1)} onSnapshot={setLandscapePdfSnapshot}/>
 </div>
}

