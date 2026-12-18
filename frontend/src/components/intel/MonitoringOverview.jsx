import {useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState} from 'react';
import {Link} from 'react-router-dom';
import {Activity, ArrowRight, Clock3, FileText, Newspaper, RadioTower, RefreshCw} from 'lucide-react';
import {base44} from '@/api/base44Client';
import {useLanguage} from '@/lib/LanguageContext';
import './monitoring-overview.css';

// ActivityRibbon-inspired: rounded SVG path, grid, animated draw/area,
// precise hover index, period controls and delta; no sample token data.
const SOURCES = [
 {name:'Facebook',icon:'facebook.svg',color:'#2a7bd5'},
 {name:'Instagram',icon:'instagram.svg',color:'#ca5185'},
 {name:'TikTok',icon:'tiktok.svg',color:'#21a99d'},
 {name:'X',icon:'x.svg',color:'#536172'},
 {name:'YouTube',icon:'youtube.svg',color:'#e75166'},
 {name:'Threads',icon:'threads.svg',color:'#9673bf'},
 {name:'Online News',icon:null,color:'#c39a3b'},
 {name:'Other',icon:null,color:'#9e9ea5'},
];
const fmt = n => Number(n || 0).toLocaleString('en-US');
const MONITORING_COPY={
 en:{
  heading:'Monitoring',intro:'Public-source monitoring · Collection & activity overview',
  all:'All',social:'Social Listening',candidate:'Candidate Listening',
  briefing:'MONITORING BRIEFING · SAVED DATA',loadingBrief:'Reading authorized monitoring activity…',
  unavailableBrief:'Monitoring records are unavailable.',
  emptyBrief:'No newly saved posts in the selected collection period.',
  savedBrief:n=>fmt(n)+' distinct posts were saved in this period',
  leadingBrief:name=>' · '+name+' contributed the largest recorded volume.',
  evidenceNote:'Counts reflect when unique posts entered saved monitoring data, not when the posts were published.',
  emptyNote:'Open a monitoring module to inspect saved posts and source activity.',
  snapshot:'Snapshot checked',readonly:'Read-only monitoring snapshot',
  noCollection:'No new collection started by this page',
  clockTitle:'NEXT CYCLE IN · PREVIEW',clockAria:'Illustrative two-hour monitoring cycle; not connected to the actual scheduler',
  clockDial:'Current Jakarta time on an analogue clock with two-hour preview progress',
  nextSlot:'Illustrative next slot',clockDisclaimer:'Visual demo only · not linked to a cron job',
  activity:'MONITORING ACTIVITY',fetched:'Posts fetched',source:'SOURCE COMPOSITION',
  platforms:'Platform distribution',platform:'Platforms',uniquePosts:'unique posts fetched',
  selectedPeriod:'Current selected period',totalShare:'of total',priorPeriod:'vs prior period',
  noPosts:'No captured posts in the selected period.',
  barsNote:'Bars relative to highest-volume platform · unique saved posts',
  posts:'posts',postsFetched:'posts fetched',oneDay:'Today',
  week:'Last 7 calendar days',month:'Last 30 calendar days',
  distinct:'Distinct saved posts',total:'Period total',daily:'daily collection',
  twoHourly:'2-hour collection window',collectionTimestamps:'Saved-post collection timestamps',
  twoHourlyIntervals:'2-hour intervals',dailyIntervals:'daily intervals',
  previousBucket:'vs previous collection bucket',previousPeriod:'vs preceding equivalent period',
  comparedWith:'Change in fetched-post volume ',smallBaseline:'Percentage capped for readability. Exact growth: ',
  zeroBaseline:'Previous bucket had zero posts; percentage growth is undefined.',
  firstBucketNoComparison:'No previous collection bucket is available for comparison.',
  bothZero:'Both buckets contain zero posts.',unknownComparison:'Comparison unavailable.',
  error:'Unable to load monitoring activity',retry:'Retry',
  fetching:'Loading saved collection activity…',scope:'Monitoring scope',timeframe:'Timeframe',
  chartAria:'Newly saved post volume over selected collection-time windows',
  bucketSlider:'Select collection time bucket',noCaptured:'No captured posts',
  notLive:'Not an estimated live feed',scopeSummary:'All monitoring',
  socialLink:'Social Listening',candidateLink:'Candidate Listening',periodLabel:'Selected period',
  onlineNews:'Online News',other:'Other',sourceCompositionAria:'Platform distribution',
  ringDescription:'48-segment distribution of captured posts across platforms',
  sourceCount:'sources',platformPosts:'posts',change:'Change',
  percentOfPeriod:'of period',shareExplanation:'Share of posts collected within the selected period; this is not a growth rate.'
 },
 id:{
  heading:'Pemantauan',intro:'Pemantauan sumber publik · Ikhtisar pengumpulan dan aktivitas',
  all:'Semua',social:'Pemantauan Media Sosial',candidate:'Pemantauan Kandidat',
  briefing:'RINGKASAN PEMANTAUAN · DATA TERSIMPAN',loadingBrief:'Memuat aktivitas pemantauan sesuai kewenangan…',
  unavailableBrief:'Data pemantauan tidak tersedia.',
  emptyBrief:'Belum ada unggahan baru yang tersimpan dalam periode yang dipilih.',
  savedBrief:n=>fmt(n)+' unggahan unik tersimpan dalam periode ini',
  leadingBrief:name=>' · '+name+' mencatat volume terbanyak.',
  evidenceNote:'Jumlah dihitung berdasarkan waktu unggahan tersimpan, bukan waktu unggahan dipublikasikan.',
  emptyNote:'Buka modul pemantauan untuk melihat unggahan tersimpan dan aktivitas sumber.',
  snapshot:'Data diperiksa',readonly:'Ringkasan pemantauan tersimpan',
  noCollection:'Halaman ini tidak memulai pengumpulan baru',
  clockTitle:'SIKLUS BERIKUTNYA · PRATINJAU',clockAria:'Simulasi siklus pemantauan dua jam; tidak terhubung ke penjadwal',
  clockDial:'Jam analog waktu Jakarta dan progres simulasi dua jam',
  nextSlot:'Simulasi jadwal berikutnya',clockDisclaimer:'Hanya simulasi tampilan · tidak terhubung ke cron',
  activity:'AKTIVITAS PEMANTAUAN',fetched:'Unggahan dikumpulkan',source:'KOMPOSISI SUMBER',
  platforms:'Distribusi platform',platform:'Platform',uniquePosts:'unggahan unik dikumpulkan',
  selectedPeriod:'Periode terpilih',totalShare:'dari total',priorPeriod:'vs periode sebelumnya',
  noPosts:'Tidak ada unggahan terkumpul dalam periode terpilih.',
  barsNote:'Panjang batang dibandingkan platform tertinggi · unggahan unik tersimpan',
  posts:'unggahan',postsFetched:'unggahan dikumpulkan',oneDay:'Hari ini',
  week:'7 hari kalender terakhir',month:'30 hari kalender terakhir',
  distinct:'Unggahan unik tersimpan',total:'Total periode',daily:'pengumpulan harian',
  twoHourly:'interval pengumpulan 2 jam',collectionTimestamps:'Waktu unggahan tersimpan',
  twoHourlyIntervals:'interval 2 jam',dailyIntervals:'interval harian',
  previousBucket:'dibanding interval pengumpulan sebelumnya',previousPeriod:'dibanding periode setara sebelumnya',
  comparedWith:'Perubahan volume unggahan ',smallBaseline:'Persentase dibatasi agar mudah dibaca. Kenaikan sebenarnya: ',
  zeroBaseline:'Interval sebelumnya berisi 0 unggahan; persentase pertumbuhan tidak terdefinisi.',
  firstBucketNoComparison:'Tidak ada interval pengumpulan sebelumnya sebagai pembanding.',
  bothZero:'Kedua interval berisi 0 unggahan.',unknownComparison:'Perbandingan tidak tersedia.',
  error:'Gagal memuat aktivitas pemantauan',retry:'Coba lagi',
  fetching:'Memuat aktivitas pengumpulan tersimpan…',scope:'Cakupan pemantauan',timeframe:'Rentang waktu',
  chartAria:'Jumlah unggahan baru berdasarkan waktu pengumpulan',
  bucketSlider:'Pilih interval pengumpulan',noCaptured:'Tidak ada unggahan terkumpul',
  notLive:'Bukan umpan langsung yang diperkirakan',scopeSummary:'Semua pemantauan',
  socialLink:'Pemantauan Media Sosial',candidateLink:'Pemantauan Kandidat',periodLabel:'Periode terpilih',
  onlineNews:'Berita Daring',other:'Lainnya',sourceCompositionAria:'Distribusi platform',
  ringDescription:'Distribusi 48 segmen unggahan terkumpul menurut platform',
  sourceCount:'sumber',platformPosts:'unggahan',change:'Perubahan',
  percentOfPeriod:'dari periode',shareExplanation:'Porsi unggahan yang dikumpulkan selama periode terpilih; ini bukan persentase pertumbuhan.'
 }
};
const platformName=(name,copy)=>name==='Online News'?copy.onlineNews:name==='Other'?copy.other:name;

const signed = n => n === null || n === undefined ? '—' : (n > 0 ? '+' : '') + Number(n).toFixed(1) + '%';
const trend = n => n === null || n === undefined ? 'new' : n > 0 ? 'up' : n < 0 ? 'down' : 'flat';
// Percentage growth from a zero baseline is undefined: show absolute increase.
const changeLabel = (value,posts=0,previousPosts=0,copy) =>
 (value === null || value === undefined) && Number(previousPosts)===0 && Number(posts)>0
  ? '+' + fmt(posts) + ' ' + (copy?.posts||'posts') : signed(value);
// Consistent, mathematically honest percentages for Monitoring Activity.
// 0 -> positive has no definable percent increase. Very small baselines can
// create huge but legitimate ratios (e.g. 1 -> 1,695 = +169,400%).
// Cap the visible badge at >999% while retaining the actual result in tooltip.
const activityPercent = (value,posts=0,previousPosts=0,firstBucket=false) => {
 if(firstBucket)return {label:'0.0%',direction:'flat',reason:'first'};
 if(previousPosts<=0 && posts>0)return {label:'+100.0%',direction:'up',reason:'zero'};
 if(previousPosts<=0 && posts===0)return {label:'0.0%',direction:'flat',reason:'empty'};
 if(value===null||value===undefined||!Number.isFinite(value))return {label:'0.0%',direction:'flat',reason:'unknown'};
 if(value>999)return {label:'>999%',direction:'up',reason:'capped'};
 if(value< -999)return {label:'<−999%',direction:'down',reason:'capped'};
 return {label:signed(value),direction:trend(value),reason:'standard'};
};
const DELTA = ({value,posts=0,previousPosts=0,comparisonLabel='vs preceding equivalent period',percentageOnly=false,firstBucket=false,copy,periodTotal=null}) => {
 if(percentageOnly){
  const output=activityPercent(value,posts,previousPosts,firstBucket);
  // When growth is undefined, show the selected bucket's share of all
  // captured posts in the active period. The caption distinguishes the
  // share metric from the adjacent-date growth metric.
  const selectedShare=periodTotal!==null&&['first','zero','empty','unknown'].includes(output.reason);
  if(selectedShare){
   const share=Number(periodTotal)>0?100*Math.max(0,Number(posts)||0)/Number(periodTotal):0;
   const label=share.toFixed(1)+'%';
   const explanation=(copy?.shareExplanation||'Share of posts in the selected period; not growth.')+
    ' '+fmt(posts)+' / '+fmt(periodTotal)+' '+(copy?.posts||'posts')+'.';
   return <span data-testid="monitoring-activity-delta"
    className="mo-delta is-share" data-delta-reason="period-share"
    title={explanation} aria-label={label+' '+(copy?.percentOfPeriod||'of period')+'. '+explanation}>
    {label} <small>{copy?.percentOfPeriod||'of period'}</small>
   </span>;
  }
  const explain=output.reason==='first'?(copy?.firstBucketNoComparison||'No previous collection bucket is available for comparison.')+' 0.0% is only a visual placeholder, not a measured change.'
   :output.reason==='zero'?(copy?.zeroBaseline||'Previous bucket had zero posts; percentage growth is undefined.')+' +100.0% is only a visual convention, not a mathematical percentage increase.'
   :output.reason==='empty'?copy?.bothZero||'Both buckets contain zero posts.'
   :output.reason==='capped'?(copy?.smallBaseline||'Percentage capped for readability. Exact growth: ')+signed(value)+' ('+fmt(previousPosts)+' → '+fmt(posts)+' '+(copy?.posts||'posts')+').'
   :output.reason==='unknown'?(copy?.unknownComparison||'Comparison unavailable.')+' 0.0% is a visual placeholder.'
   :(copy?.comparedWith||'Change in fetched-post volume ') + comparisonLabel;
  return <span data-testid="monitoring-activity-delta" className={'mo-delta is-'+output.direction}
   data-delta-reason={output.reason} title={explain} aria-label={output.label+', '+explain}>
   {output.direction==='up'?'↗ ':output.direction==='down'?'↘ ':''}{output.label}
  </span>;
 }
 const noBaseline=(value===null||value===undefined)&&Number(previousPosts)===0&&Number(posts)>0;
 const label=changeLabel(value,posts,previousPosts,copy);
 const explanation=noBaseline
  ? copy?.zeroBaseline||'Previous equivalent period: 0 posts. Percentage change is undefined; showing absolute new posts.'
  : (copy?.comparedWith||'Change in fetched-post volume ')+comparisonLabel;
 return <span className={'mo-delta is-'+trend(value)} title={explanation}
  aria-label={noBaseline?label+', no previous baseline for percentage change':'Change '+label}>
  {value>0||noBaseline?'↗ ':value<0?'↘ ':''}{label}
 </span>;
};

// ActivityRibbon Readout-style rolling glyphs, using the selected sample's
// index to choose direction and a damped spring to handle rapid scrubbing.
function AnimatedPostCount({value,selectedBucket,selectedIndex=0,measure,copy}){
 const count=Math.max(0,Math.round(Number(value)||0));
 const text=fmt(count),index=selectedIndex;
 const [roll,setRoll]=useState({
  from:{text:'0',index:0},to:{text:'0',index:0},
  direction:1,position:0,velocity:0
 });
 const target=useRef({text:'0',index:0}),start=useRef(()=>{});
 useLayoutEffect(()=>{
  const reduced=window.matchMedia('(prefers-reduced-motion: reduce)');
  const wheel={from:target.current,to:target.current,direction:1,position:0,velocity:0};
  let frame=0,last=0;
  function settle(){
   cancelAnimationFrame(frame);
   frame=0;
   wheel.from=wheel.to=target.current;
   wheel.position=wheel.velocity=0;
   setRoll({...wheel});
  }
  function tick(now){
   const goal=target.current;
   const reverse=(goal.index-wheel.from.index)*wheel.direction<0;
   const dest=goal.text===wheel.from.text?0:goal.text===wheel.to.text?1:reverse?-1:2;
   const dt=Math.max(0,Math.min((now-last)/1000,.05));
   last=now;
   const rate=dest===2||dest===-1?18:27;
   const distance=wheel.position-dest,slope=wheel.velocity+rate*distance,decay=Math.exp(-rate*dt);
   wheel.position=dest+(distance+slope*dt)*decay;
   wheel.velocity=(wheel.velocity-rate*slope*dt)*decay;
   if(dest===2&&wheel.position>=1){
    wheel.from=wheel.to;wheel.to=goal;wheel.position-=1;
   }else if(dest===-1&&wheel.position<=0){
    wheel.to=wheel.from;wheel.from=goal;wheel.position+=1;
   }
   if((dest===0&&wheel.position<.002)||(dest===1&&wheel.position>.998)){
    settle();return;
   }
   setRoll({...wheel});
   frame=requestAnimationFrame(tick);
  }
  start.current=()=>{
   const next=target.current;
   if(reduced.matches){settle();return;}
   if(frame){
    if(wheel.position<.03&&(next.index-wheel.from.index)*wheel.direction>0)wheel.to=next;
    return;
   }
   if(next.text===wheel.from.text){wheel.from=next;return;}
   wheel.direction=next.index>=wheel.from.index?1:-1;
   wheel.to=next;
   last=performance.now();
   frame=requestAnimationFrame(tick);
  };
  reduced.addEventListener('change',settle);
  return ()=>{cancelAnimationFrame(frame);reduced.removeEventListener('change',settle);};
 },[]);
 useLayoutEffect(()=>{
  target.current={text,index};
  start.current();
 },[text,index]);
 const before=Array.from(roll.from.text),after=Array.from(roll.to.text);
 const aligned=before.length===after.length;
 const blur=Math.min(1.05,Math.abs(roll.velocity)*.072);
 const style=offset=>{
  const y=(offset-roll.position)*roll.direction;
  return {transform:'translateY('+(y*84)+'%) scaleY('+(1-y*y*.15)+')',
   opacity:Math.min(1,(1-Math.abs(y))*2.5),
   filter:blur>.1?'blur('+blur.toFixed(2)+'px)':undefined};
 };
 return <strong data-testid="monitoring-activity-value" data-selected-bucket={selectedBucket||'all'}
  data-target-value={count} aria-label={text+' '+(copy?.postsFetched||'posts fetched')}>
  <span className="mo-roll-number" data-measure={measure||text} aria-hidden="true">
   <span className="mo-roll-digits">
    {(aligned?before:[roll.from.text]).map((char,i)=>{
     const next=aligned?after[i]:roll.to.text;
     return <span className="mo-roll-glyph" key={i}>
      {char===next?char:<>
       <span className="mo-roll-digit" style={style(0)}>{char}</span>
       <span className="mo-roll-ghost" style={style(1)} data-in={next}/>
      </>}
     </span>;
    })}
   </span>
  </span>
 </strong>;
}

function pointPath(points){
 if(!points.length)return '';
 if(points.length===1)return 'M '+points[0].x+' '+points[0].y;
 // Smooth horizontal cubic interpolation, retaining the true sampled values.
 let p='M '+points[0].x+' '+points[0].y;
 for(let i=1;i<points.length;i++){
  const left=points[i-1],right=points[i],half=(left.x+right.x)/2;
  p+=' C '+half+' '+left.y+', '+half+' '+right.y+', '+right.x+' '+right.y;
 }
 return p;
}
// The active/past and inactive/future portions follow the supplied
// ActivityRibbon implementation: a muted full curve with a smooth animated
// clip over the selected prefix, synchronized scrubber and date stamp.
function ActivityRibbon({points,period,onIndexChange,copy}){
 const [index,setIndex]=useState(null);
 const clipId='mo-clip-'+useId().replace(/:/g,'');
 const clipRef=useRef(null),pathRef=useRef(null),markerRef=useRef(null);
 const hairRef=useRef(null),stampRef=useRef(null),progressRef=useRef(0);
 const selectedIndex=index===null?Math.max(0,points.length-1):index;
 useEffect(()=>{
  setIndex(null);
  onIndexChange?.(null,null);
 },[points,period,onIndexChange]);
 const {positions,path,area,max}=useMemo(()=>{
  const padX=38,top=18,base=213,plotWidth=684;
  const high=Math.max(1,...points.map(p=>Number(p.count)||0));
  const positions=points.map((p,i)=>({
   x:padX+(points.length===1?0:i*plotWidth/(points.length-1)),
   y:base-((Number(p.count)||0)/high)*(base-top-11),
   ...p
  }));
  const path=pointPath(positions);
  const area=positions.length?path+' L '+positions[positions.length-1].x+' '+base+' L '+positions[0].x+' '+base+' Z':'';
  return {positions,path,area,max:high};
 },[points]);
 const active=positions[selectedIndex];
 // Match the source's cubic ease-out scrub animation. Update SVG geometry
 // directly per frame so the highlight and marker stay locked together.
 useEffect(()=>{
  const target=positions.length<2?1:selectedIndex/(positions.length-1);
  const from=progressRef.current;
  const reduce=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const duration=reduce?0:Math.min(260,80+Math.abs(target-from)*350);
  const started=performance.now();
  let frame=0;
  function draw(now){
   const t=duration?Math.max(0,Math.min(1,(now-started)/duration)):1;
   const fraction=target+(from-target)*(1-t)**3;
   progressRef.current=fraction;
   const x=positions.length===1?positions[0].x:38+684*fraction;
   const clipWidth=Math.max(0,x-38);
   clipRef.current?.setAttribute('width',String(clipWidth));
   if(pathRef.current){
    const curve=pathRef.current;
    const length=curve.getTotalLength();
    let left=0,right=length;
    for(let i=0;i<13;i++){
     const middle=(left+right)/2;
     if(curve.getPointAtLength(middle).x<x)left=middle;
     else right=middle;
    }
    const y=curve.getPointAtLength((left+right)/2).y;
    markerRef.current?.setAttribute('cx',String(x));
    markerRef.current?.setAttribute('cy',String(y));
   }
   if(hairRef.current){
    hairRef.current.setAttribute('x1',String(x));
    hairRef.current.setAttribute('x2',String(x));
   }
   if(stampRef.current){
    stampRef.current.setAttribute('transform','translate('+Math.max(68,Math.min(690,x))+',224)');
   }
   if(t<1)frame=requestAnimationFrame(draw);
  }
  draw(started);
  return ()=>cancelAnimationFrame(frame);
 },[positions,selectedIndex]);
 function changeIndex(next){
  if(index===next)return;
  setIndex(next);
  onIndexChange?.(next,next===null?null:positions[next]);
 }
 function selectFromPointer(event){
  if(!positions.length)return;
  const svg=event.currentTarget,ctm=svg.getScreenCTM();
  if(!ctm)return;
  const pt=svg.createSVGPoint();
  pt.x=event.clientX;pt.y=event.clientY;
  const cursor=pt.matrixTransform(ctm.inverse());
  if(cursor.x<32||cursor.x>732||cursor.y<10||cursor.y>222){
   changeIndex(null);return;
  }
  const first=positions[0].x,last=positions[positions.length-1].x;
  const fraction=last===first?0:Math.max(0,Math.min(1,(cursor.x-first)/(last-first)));
  changeIndex(Math.round(fraction*(positions.length-1)));
 }
 function selectFromKeyboard(event){
  if(!positions.length)return;
  const current=index??0;
  const jump=Math.max(1,Math.floor(positions.length/10));
  const next={
   ArrowRight:current+1,ArrowUp:current+1,ArrowLeft:current-1,ArrowDown:current-1,
   Home:0,End:positions.length-1,PageUp:current+jump,PageDown:current-jump
  }[event.key];
  if(next!==undefined){
   event.preventDefault();
   changeIndex(Math.max(0,Math.min(positions.length-1,next)));
  }
 }
 const labelIndex=period==='1d'?[0,2,4,6,8,10,11]:period==='7d'?[0,3,6]:[0,7,14,21,29];
 return <div className="mo-ribbon" data-testid="monitoring-activity-ribbon">
  <svg viewBox="0 0 760 258" role="img" aria-label={copy.chartAria} className="mo-activity-svg"
   onPointerMove={selectFromPointer} onPointerLeave={()=>changeIndex(null)}>
   <defs>
    <linearGradient id="mo-area" x1="0" y1="0" x2="0" y2="1">
     <stop offset="0" stopColor="#4e9a79" stopOpacity=".30"/>
     <stop offset="1" stopColor="#4e9a79" stopOpacity=".01"/>
    </linearGradient>
    <clipPath id={clipId}><rect ref={clipRef} data-testid="monitoring-active-clip" x="38" y="0" width="0" height="220"/></clipPath>
   </defs>
   {[0,0.5,1].map((v,i)=>{
    const y=213-v*184;
    return <g key={i}>
     <line x1="38" x2="728" y1={y} y2={y} className="mo-gridline"/>
     <text x="31" y={y+4} textAnchor="end" className="mo-axis">{Math.round(max*v).toLocaleString()}</text>
    </g>;
   })}
   {path&&<path ref={pathRef} d={path} className="mo-muted-line" fill="none" stroke="#99a2a4"
    strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round"/>}
   <g data-testid="monitoring-active-curve" clipPath={'url(#'+clipId+')'}>
    {area&&<path d={area} className="mo-active-area" fill="url(#mo-area)"/>}
    {path&&<path d={path} className="mo-active-line" fill="none" stroke="#4e9a79"
     strokeWidth="2.65" strokeLinecap="round" strokeLinejoin="round"/>}
   </g>
   {active&&<g data-testid="monitoring-ribbon-tooltip" data-active-index={selectedIndex}
    data-active-label={active.label} data-active-count={active.count}>
    <line ref={hairRef} x1={active.x} x2={active.x} y1="25" y2="213"
     stroke="#4e9a79" strokeWidth="1.1" opacity=".65"/>
    <circle ref={markerRef} cx={active.x} cy={active.y} r="6.1"
     fill="#4e9a79" stroke="#fff" strokeWidth="2.4" className="mo-scrubber-point"/>
   </g>}
   <rect data-testid="monitoring-ribbon-hitarea" x="38" y="12" width="690" height="207"
    fill="transparent" pointerEvents="all" tabIndex={0} role="slider"
    aria-label={copy.bucketSlider} aria-valuemin={0}
    aria-valuemax={Math.max(0,positions.length-1)}
    aria-valuenow={selectedIndex}
    aria-valuetext={active?active.label+': '+fmt(active.count)+' '+copy.posts:copy.noCaptured}
    onKeyDown={selectFromKeyboard} onFocus={()=>changeIndex(index??0)}
    onBlur={()=>changeIndex(null)}/>
   {[...new Set([...labelIndex,positions.length-1])].filter(i=>positions[i]&&
    Math.abs(positions[i].x-positions[selectedIndex].x)>65).map(i=>
     <text key={i} x={positions[i].x} y="244"
      textAnchor={i===0?'start':i===positions.length-1?'end':'middle'}
      className="mo-axis-label">{positions[i].label}</text>)}
   {active&&<g ref={stampRef} className="mo-ribbon-stamp" transform={'translate('+Math.max(68,Math.min(690,active.x))+',224)'}>
    <rect x="-36" y="0" width="72" height="23" rx="6" fill={index===null?'#344540':'#4e9a79'}/>
    <text y="16" textAnchor="middle" fontWeight="650" fontSize="11" fill="#fff">{active.label}</text>
   </g>}
  </svg>
  <p className="mo-chart-caption">{copy.collectionTimestamps} · {period==='1d'?copy.twoHourlyIntervals:copy.dailyIntervals} · WIB</p>
 </div>;
}

function MonitoringClock({copy}){
 // Frontend-only preview: the countdown illustrates a two-hour WIB cycle.
 // It is NOT a scheduler, run status, collection trigger or cron prediction.
 const [now,setNow]=useState(()=>Date.now());
 useEffect(()=>{const i=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(i)},[]);
 const wib=new Date(now+7*60*60*1000);
 const hour=wib.getUTCHours(),minute=wib.getUTCMinutes(),second=wib.getUTCSeconds();
 const hourAngle=((hour%12)+minute/60)*30,minuteAngle=(minute+second/60)*6;
 const elapsed=(hour%2)*3600+minute*60+second;
 const remaining=7200-elapsed;
 const nextHour=String((hour-(hour%2)+2)%24).padStart(2,'0');
 const formatted=[Math.floor(remaining/3600),Math.floor(remaining/60)%60,remaining%60].map(x=>String(x).padStart(2,'0')).join(':');
 const circumference=2*Math.PI*38;
 const progress=(elapsed/7200)*circumference;
 return <div className="mo-clock" data-testid="monitoring-next-run" aria-label={copy.clockAria}>
  <span className="mo-kicker">{copy.clockTitle}</span>
  <svg viewBox="0 0 88 88" width="80" height="80" role="img" aria-label={copy.clockDial}>
   <circle cx="44" cy="44" r="38" fill="#fff" stroke="#e5dcda" strokeWidth="2"/>
   <circle cx="44" cy="44" r="38" fill="none" stroke="#801b24" strokeWidth="3.5" strokeDasharray={progress+' '+circumference} strokeLinecap="round" transform="rotate(-90 44 44)"/>
   {Array.from({length:12},(_,i)=><line key={i} x1="44" y1="10" x2="44" y2={i%3===0?17:14}
    transform={'rotate('+(i*30)+' 44 44)'} stroke="#9b8689" strokeWidth={i%3===0?1.8:1}/>)}
   <line x1="44" y1="44" x2="44" y2="24" stroke="#34343a" strokeWidth="3" strokeLinecap="round" transform={'rotate('+hourAngle+' 44 44)'}/>
   <line x1="44" y1="44" x2="44" y2="17" stroke="#801b24" strokeWidth="2" strokeLinecap="round" transform={'rotate('+minuteAngle+' 44 44)'}/>
   <circle cx="44" cy="44" r="3" fill="#801b24"/>
  </svg>
  <strong className="mo-clock-digital">{formatted}</strong>
  <span className="mo-clock-text">{copy.nextSlot} · {nextHour}:00 WIB</span>
  <small>{copy.clockDisclaimer}</small>
 </div>;
}
function PlatformMeter({rows,copy}){
 const [hovered,setHovered]=useState(null);
 const max=Math.max(1,...rows.map(r=>r.posts||0));
 const total=rows.reduce((n,r)=>n+Number(r.posts||0),0);
 const distribution=useMemo(()=>{
  const raw=rows.map(r=>total?Number(r.posts||0)*48/total:0);
  if(!total)return Array.from({length:48},()=>null);
  const result=raw.map(Math.floor);
  const ranked=raw.map((v,i)=>({i,frac:v-result[i]})).sort((a,b)=>b.frac-a.frac);
  const remaining=48-result.reduce((n,v)=>n+v,0);
  for(let i=0;i<remaining;i++)result[ranked[i%ranked.length].i]++;
  return result.flatMap((n,i)=>Array.from({length:n},()=>rows[i]?.platform));
 },[rows,total]);
 const sourceMap=Object.fromEntries(SOURCES.map(p=>[p.name,p]));
 const selected=rows.find(row=>row.platform===hovered)||null;
 const share=selected&&total?100*Number(selected.posts||0)/total:0;
 const activeCount=rows.filter(r=>r.posts>0).length;
 function onRingPointerMove(event){
  if(!total)return;
  const svg=event.currentTarget,ctm=svg.getScreenCTM();
  if(!ctm)return;
  const client=svg.createSVGPoint();client.x=event.clientX;client.y=event.clientY;
  const point=client.matrixTransform(ctm.inverse());
  const dx=point.x-46,dy=point.y-46,radius=Math.hypot(dx,dy);
  if(radius<27||radius>48){setHovered(null);return;}
  const angle=(Math.atan2(dx,-dy)+Math.PI*2)%(Math.PI*2);
  const segment=Math.round(angle/(2*Math.PI)*48)%48;
  setHovered(current=>current===distribution[segment]?current:(distribution[segment]||null));
 }
 return <section className="mo-panel mo-platform-panel" aria-label={copy.platforms}>
  <div className="mo-panel-head"><div><span className="mo-kicker">{copy.source}</span><h2>{copy.platforms}</h2></div></div>
  <div className="mo-meter-top">
   <svg viewBox="0 0 92 92" width="92" height="92" role="img"
    aria-label={selected?platformName(selected.platform,copy)+': '+fmt(selected.posts)+' '+copy.posts+', '+share.toFixed(1)+'% '+copy.totalShare:copy.ringDescription}
    onPointerMove={onRingPointerMove} onPointerLeave={()=>setHovered(null)}>
    <circle cx="46" cy="46" r="38" fill="none" stroke="transparent" strokeWidth="20" pointerEvents="stroke"/>
    {Array.from({length:48},(_,i)=>{
      const platform=distribution[i],color=sourceMap[platform]?.color||'#e0e0e0';
      const angle=i*2*Math.PI/48;
      // Explicit endpoints: mixing SVG rotate and CSS transform-origin
      // double-rotates each spoke and clips most of the ring.
      const x1=46+Math.sin(angle)*34,y1=46-Math.cos(angle)*34;
      const x2=46+Math.sin(angle)*41,y2=46-Math.cos(angle)*41;
      return <line key={i} className={'mo-ring-segment'+(hovered&&hovered!==platform?' is-muted':'')}
       data-ring-platform={platform||'none'} x1={x1} y1={y1} x2={x2} y2={y2}
       stroke={color} strokeWidth={hovered===platform?5.5:4.2}
       strokeLinecap="round" style={{animationDelay:(i*9)+'ms'}}/>;
    })}
    <text x="46" y="49" fill="#222d38" fontSize={selected?16:22} textAnchor="middle" fontWeight="750" data-testid="monitoring-ring-value">{selected?share.toFixed(1)+'%':activeCount}</text>
   </svg>
   <div className="mo-meter-total" data-testid="monitoring-meter-selection" data-selected-platform={selected?.platform||'all'}>
    <strong>{fmt(selected?.posts??total)}</strong>
    <span>{selected?platformName(selected.platform,copy)+' '+copy.platformPosts:copy.uniquePosts}</span>
    <small>{selected?share.toFixed(1)+'% '+copy.totalShare+' · '+changeLabel(selected.change_pct,selected.posts,selected.previous_posts,copy)+' '+copy.priorPeriod:copy.selectedPeriod}</small>
   </div>
  </div>
  <div className="mo-platform-rows" data-testid="monitoring-platform-rows">
    {rows.map(p=>{
      const source=sourceMap[p.platform]||sourceMap.Other;
      return <button key={p.platform} type="button"
       className={'mo-platform-row'+(hovered===p.platform?' is-selected':'')}
       aria-label={platformName(p.platform,copy)+': '+fmt(p.posts)+' '+copy.posts+', '+changeLabel(p.change_pct,p.posts,p.previous_posts,copy)+' '+copy.change}
       aria-pressed={hovered===p.platform}
       onMouseEnter={()=>setHovered(p.platform)} onMouseLeave={()=>setHovered(null)}
       onFocus={()=>setHovered(p.platform)} onBlur={()=>setHovered(null)}
       onClick={()=>setHovered(p.platform)}>
       <span className="mo-platform-main">
        <span className="mo-platform-name">
          {source.icon?<img width="20" height="20" src={'/brand-icons/'+source.icon} alt="" aria-hidden="true"/>:
           <Newspaper size={18} color={source.color} aria-hidden="true"/>}
          <span>{platformName(p.platform,copy)}</span>
        </span>
        <span className="mo-platform-volume"><strong>{fmt(p.posts)}</strong><DELTA value={p.change_pct} posts={p.posts} previousPosts={p.previous_posts} copy={copy}/></span>
       </span>
       <span className="mo-track"><span className="mo-track-fill" style={{background:source.color,width:((Number(p.posts)||0)/max*100)+'%'}}/></span>
      </button>;
    })}
    {!rows.length&&<p className="mo-empty">{copy.noPosts}</p>}
  </div>
  <div className="mo-panel-foot"><span>{copy.barsNote}</span><Link to="/watchlist">{copy.candidateLink} <ArrowRight size={13}/></Link></div>
 </section>;
}
export default function MonitoringOverview(){
 const {language}=useLanguage();
 const copy=MONITORING_COPY[language==='id'?'id':'en'];
 const [scope,setScope]=useState('all'),[period,setPeriod]=useState('30d'),[version,setVersion]=useState(0);
 const [data,setData]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState('');
 const [hoveredPoint,setHoveredPoint]=useState(null);
 const handleRibbonIndexChange=useCallback((index,point)=>{
  setHoveredPoint(current=>{
   if(!point)return null;
   if(current?.index===index&&current?.count===point.count&&current?.label===point.label)return current;
   return {index,label:point.label,count:point.count};
  });
 },[]);
 useEffect(()=>setHoveredPoint(null),[scope,period,version]);
 useEffect(()=>{
  let alive=true;setLoading(true);setError('');
  base44.monitoring.overview(period,scope).then(result=>{if(alive)setData(result)})
   .catch(err=>{if(alive){setData(null);setError(err?.message||'Unable to load monitoring activity')}})
   .finally(()=>{if(alive)setLoading(false)});
  return()=>{alive=false};
 },[period,scope,version]);
 const rows=useMemo(()=>{
  const byName=Object.fromEntries((data?.platforms||[]).map(row=>[row.platform,row]));
  return SOURCES.filter(p=>p.name!=='Other'||byName.Other).map(p=>byName[p.name]||{platform:p.name,posts:0,previous_posts:0,change_pct:0});
 },[data]);
 const points=useMemo(()=>{
  const raw=data?.points||[];
  if(language!=='id')return raw;
  return raw.map(p=>{
   if(period==='1d'||!p.date)return p;
   const date=new Date(p.date);
   if(!Number.isFinite(date.getTime()))return p;
   return {...p,label:new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',timeZone:'Asia/Jakarta'}).format(date)};
  });
 },[data?.points,period,language]);
 const activeBucket=!loading&&!error?hoveredPoint:null;
 const lead=rows.slice().sort((a,b)=>b.posts-a.posts)[0];
 const brief=loading?copy.loadingBrief:error?copy.unavailableBrief:!data?.total_posts?
  copy.emptyBrief:
  copy.savedBrief(data.total_posts)+(lead?.posts?copy.leadingBrief(platformName(lead.platform,copy)):'.');
 return <main className="mo-page" data-testid="monitoring-v240" data-i18n-exempt="true" lang={language}>
  <header className="mo-header">
   <div><h1>{copy.heading}</h1><p>{copy.intro}</p></div>
   <nav className="mo-switch" aria-label={copy.scope}>
    {[['all',copy.all],['social',copy.social],['candidate',copy.candidate]].map(([value,label])=>
     <button key={value} type="button" aria-pressed={scope===value} onClick={()=>setScope(value)}>{label}</button>)}
   </nav>
  </header>
  <section className="mo-hero" aria-label={copy.briefing}>
   <div className="mo-brief">
    <div className="mo-brief-title"><span className="mo-brief-icon"><FileText size={20}/></span><div>
     <span className="mo-kicker">{copy.briefing}</span>
     <h2>{brief}</h2>
     <p>{data?.total_posts?copy.evidenceNote:copy.emptyNote}</p>
    </div></div>
    <div className="mo-brief-foot"><Clock3 size={15}/><span>{data?.generated_at?copy.snapshot+' · '+new Date(data.generated_at).toLocaleTimeString(language==='id'?'id-ID':'en-GB',{timeZone:'Asia/Jakarta',hour:'2-digit',minute:'2-digit'})+' WIB':copy.readonly}</span><span>{copy.noCollection}</span></div>
   </div>
   <MonitoringClock copy={copy}/>
  </section>
  <div className="mo-panels">
   <section className="mo-panel mo-chart-panel" aria-label={copy.activity}>
    <div className="mo-panel-head"><div><span className="mo-kicker">{copy.activity}</span><h2>{copy.fetched}</h2></div>
     <div className="mo-range" role="group" aria-label={copy.timeframe}>
      {[['1d','1D'],['7d','7D'],['30d','30D']].map(([value,label])=>
       <button type="button" key={value} aria-pressed={period===value} onClick={()=>setPeriod(value)}>{label}</button>)}
     </div>
    </div>
    <div className="mo-total">
     {loading||error
      ? <strong data-testid="monitoring-activity-value">{loading?'…':'—'}</strong>
      : <AnimatedPostCount value={activeBucket?activeBucket.count:data?.total_posts}
         selectedBucket={activeBucket?.label||'all'}
         selectedIndex={activeBucket?.index??points.length}
         measure={fmt(Math.max(Number(data?.total_posts)||0,...points.map(p=>Number(p.count)||0)))} copy={copy}/>}
     {!loading&&!error&&(()=>{
      // In scrub mode, percentage change follows the selected bucket.
      // First bucket has no preceding bucket; never reuse the period-wide delta.
      const selected=activeBucket!==null;
      const firstBucket=selected&&activeBucket.index===0;
      const current=selected?Number(activeBucket.count)||0:Number(data?.total_posts)||0;
      const previous=selected?Number(points[activeBucket.index-1]?.count)||0:Number(data?.previous_total_posts)||0;
      const delta=selected?(firstBucket?null:previous>0?100*(current-previous)/previous:current===0?0:null):data?.change_pct;
      return <DELTA value={delta} posts={current} previousPosts={previous} percentageOnly firstBucket={firstBucket}
       periodTotal={selected?Number(data?.total_posts)||0:null}
       comparisonLabel={selected?copy.previousBucket:copy.previousPeriod} copy={copy}/>;
     })()}
    </div>
    <p className="mo-subtext" data-testid="monitoring-activity-context">
     {activeBucket
      ? activeBucket.label+' · '+(period==='1d'?copy.twoHourly:copy.daily)+' · '+copy.total+': '+fmt(data?.total_posts)+' '+copy.posts
      : copy.distinct+' · '+(scope==='all'?copy.scopeSummary:scope==='social'?copy.social:copy.candidate)+' · '+(period==='1d'?copy.oneDay:period==='7d'?copy.week:copy.month)}
    </p>
    {error?<div className="mo-error" role="alert">{error} <button type="button" onClick={()=>setVersion(v=>v+1)}>{copy.retry}</button></div>:
     loading?<p className="mo-loading" role="status">{copy.fetching}</p>:
     <ActivityRibbon key={scope+'-'+period+'-'+language} points={points} period={period} onIndexChange={handleRibbonIndexChange} copy={copy}/>}
    <div className="mo-panel-foot"><span>{copy.previousPeriod} · {copy.notLive}</span><Link to="/social-listening">{copy.socialLink} <ArrowRight size={13}/></Link></div>
   </section>
   <PlatformMeter key={scope+'-'+period} rows={loading||error?[]:rows} copy={copy}/>
  </div>
 </main>;
}
