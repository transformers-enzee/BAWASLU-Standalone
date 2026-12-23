// Direction follows signed net sentiment; color bands show composition, not count.
import {useEffect,useId,useMemo,useState} from 'react';
import {SENTIMENT_KEYS,SENTIMENT_COLORS,candidateSentimentDay} from './candidateIntelligenceTimeline.mjs';
import {allowedSentimentGroups,defaultSentimentGroup,nextSentimentDrillGroup,sentimentChartPeriods} from './candidateSentimentGrouping.mjs';

const signed=value=>(value>0?'+':'')+value.toFixed(1)+'%';
const share=value=>value==null?'—':value.toFixed(1)+'%';
// Keep the end touching the zero axis square, with a subtle 2px outer cap.
function divergingBarPath(cx,width,top,height,net){
 const x=cx-width/2,right=cx+width/2,bottom=top+height,r=Math.min(2,width/2,height/2);
 if(net>=0)return `M ${x} ${bottom} L ${x} ${top+r} Q ${x} ${top} ${x+r} ${top} L ${right-r} ${top} Q ${right} ${top} ${right} ${top+r} L ${right} ${bottom} Z`;
 return `M ${x} ${top} L ${right} ${top} L ${right} ${bottom-r} Q ${right} ${bottom} ${right-r} ${bottom} L ${x+r} ${bottom} Q ${x} ${bottom} ${x} ${bottom-r} Z`;
}
export function SentimentDayDetails({day,t,formatPercent}){
 if(!day?.classified)return <p className="text-xs text-slate-500">{t.noSentiment}</p>;
 return <div className="space-y-1.5">
  {SENTIMENT_KEYS.map(tone=><div key={tone} className="flex items-center justify-between gap-4 text-xs">
   <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm" style={{background:SENTIMENT_COLORS[tone]}}/>{t[tone]}</span>
   <strong className="tabular-nums">{formatPercent(day[tone])}</strong>
  </div>)}
  <div className="flex justify-between border-t border-slate-200 pt-2 text-xs font-semibold">
   <span>{t.netSentiment}</span>
   <span className={day.netSentiment<0?'text-[#bd5058]':'text-[#358567]'}>
    {day.netSentiment>0?'+':''}{formatPercent(day.netSentiment)}
   </span>
  </div>
 </div>;
}
export default function CandidateSentimentTrend({
 chart,t,formatDate,formatPercent,onPick,onPickNet,onClearSelection,selection=null,language='en',reportingPeriod=chart.length
}){
 const copy=language==='id'?{
  daily:'Harian',weekly:'Mingguan',back:'Kembali ke mingguan',positiveZone:'NET POSITIF',
  negativeZone:'NET NEGATIF',hint:'Arah batang = sentimen bersih. Warna di dalam batang = proporsi sentimen.',
  weeklyHint:'Pilih pekan untuk melihat tanggal harian dan unggahan pendukung.',
  dailyHint:'Klik warna pada batang untuk melihat unggahan pendukung.',
  monthlyHint:'Pilih bulan untuk melihat tren mingguan dan unggahan pendukung.',
  partial:'periode parsial',none:'Tidak ada sentimen terklasifikasi untuk periode ini.',
  group:'Kelompokkan',selected:'Periode',monthly:'Bulanan',backTo:'Kembali ke',net:'Sentimen bersih',selectedPeriod:'PERIODE TERPILIH',balanced:'SEIMBANG',unavailable:'BELUM ADA DATA SENTIMEN'
 }:{
  daily:'Daily',weekly:'Weekly',back:'Back to weekly',positiveZone:'NET POSITIVE',
  negativeZone:'NET NEGATIVE',hint:'Bar direction = net sentiment. Colors inside each bar = sentiment shares.',
  weeklyHint:'Select a week to inspect its individual days and supporting posts.',
  dailyHint:'Click a colored bar segment to inspect its supporting posts.',
  monthlyHint:'Select a month to inspect its weekly trend and supporting posts.',
  partial:'partial period',none:'No classified sentiment is available for this period.',
  group:'Group by',selected:'Period',monthly:'Monthly',backTo:'Back to',net:'Net sentiment',selectedPeriod:'SELECTED PERIOD',balanced:'BALANCED',unavailable:'NO CLASSIFIED SENTIMENT'
 };
 const periodIdentity=(chart?.[0]?.date||'')+'|'+(chart?.[chart.length-1]?.date||'')+'|'+chart.length;
 const [selectedGroup,setSelectedGroup]=useState(()=>defaultSentimentGroup(reportingPeriod));
 const [drillStack,setDrillStack]=useState([]);
 const [chosen,setChosen]=useState(null);
 const [hover,setHover]=useState(null);
 const svgId=useId().replace(/:/g,'');
 const allowedGroups=allowedSentimentGroups(reportingPeriod);
 const drill=drillStack.at(-1);
 const group=drill?.group||selectedGroup;
 useEffect(()=>{
  setSelectedGroup(previous=>allowedSentimentGroups(reportingPeriod).includes(previous)
   ?previous:defaultSentimentGroup(reportingPeriod));
  setDrillStack([]);setChosen(null);setHover(null);
 },[periodIdentity,reportingPeriod]);
 const scopedChart=useMemo(()=>drill
  ?chart.filter(row=>row.date>=drill.start&&row.date<=drill.end):chart,[chart,drill]);
 const rows=useMemo(()=>sentimentChartPeriods(scopedChart,group),[scopedChart,group]);
 // Calculate reporting totals from classified counts, never daily-average net scores.
 const wholePeriod=useMemo(()=>{
  if(!rows.length)return null;
  const sentiment_counts=Object.fromEntries(SENTIMENT_KEYS.map(tone=>[
   tone,rows.reduce((total,row)=>total+(Number(row.sentimentCounts?.[tone])||0),0)
  ]));
  return {...candidateSentimentDay({sentiment_counts}),start:rows[0].start,end:rows[rows.length-1].end};
 },[rows]);
 const selectedRow=rows.find(d=>d.start===hover)||rows.find(d=>d.start===chosen);
 const summary=selectedRow||wholePeriod;
 const pctFormat=new Intl.NumberFormat(language==='id'?'id-ID':'en-US',{minimumFractionDigits:1,maximumFractionDigits:1});
 const summaryPercent=value=>value==null?'—':pctFormat.format(value)+'%';
 const summaryNet=summary?.classified?(summary.netSentiment>0?'+':'')+summaryPercent(summary.netSentiment):'—';
 const summaryTone=!summary?.classified?'none':summary.netSentiment>0?'positive':summary.netSentiment<0?'negative':'balanced';
 const summaryColor=summaryTone==='positive'?'#358567':summaryTone==='negative'?'#bd5058':'#64748b';
 const summaryStatus=summaryTone==='positive'?copy.positiveZone:summaryTone==='negative'?copy.negativeZone:summaryTone==='balanced'?copy.balanced:copy.unavailable;
 const hasData=rows.some(d=>d.classified>0);
 const selectGroup=next=>{
  if(!allowedGroups.includes(next))return;
  setSelectedGroup(next);setDrillStack([]);setHover(null);setChosen(null);
  onClearSelection?.();
 };
 const goBack=()=>{
  setDrillStack(previous=>previous.slice(0,-1));
  setHover(null);setChosen(null);onClearSelection?.();
 };
 const anchorFor=(event,fallback)=>{
  const e=event?.nativeEvent||event;
  if(Number.isFinite(e?.clientX)&&Number.isFinite(e?.clientY)&&(e.clientX||e.clientY))
   return {x:e.clientX,y:e.clientY};
  const rect=e?.currentTarget?.getBoundingClientRect?.();
  return rect?{x:rect.left+rect.width/2,y:rect.top+rect.height/2}:fallback;
 };
 const choose=(row,event,tone=null)=>{
  if(!row?.classified)return;
  setChosen(row.start);
  const next=nextSentimentDrillGroup(group);
  if(next){
   setDrillStack(previous=>[...previous,{group:next,start:row.start,end:row.end}]);
   setChosen(null);setHover(null);
   onClearSelection?.();
   return;
  }
  const anchor=anchorFor(event,null);
  if(tone)onPick?.({date:row.date,sentiment:tone,anchor});
  else onPickNet?.({date:row.date,score:row.netSentiment,
   sentiment:row.netSentiment<0?'negative':row.netSentiment>0?'positive':'all',anchor});
 };
 const W=Math.max(820,rows.length>14?rows.length*46+112:820);
 // Reserve a right-side label gutter. Even a full-height bar at the final
 // date must never be able to cover the positive/negative zone annotations.
 const x0=58,zoneEnd=W-28,x1=zoneEnd-140,mid=189,half=130;
 const step=(x1-x0)/Math.max(rows.length,1);
 const barWidth=Math.min(78,Math.max(17,step*(rows.length>15?.67:.55)));
 const labelStep=rows.length<=14?1:Math.ceil(rows.length/10);
 const lineValues=[-100,-50,0,50,100];
 const zoneTop=mid-half,zoneBottom=mid+half;
 const rangeLabel=row=>formatDate(row.start)+(row.start===row.end?'':' – '+formatDate(row.end));
 const monthFormatter=new Intl.DateTimeFormat(language==='id'?'id-ID':'en-US',{month:'short',year:'2-digit',timeZone:'UTC'});
 const axisLabel=row=>group==='monthly'
  ?monthFormatter.format(new Date(row.start+'T00:00:00Z')):formatDate(row.start);
 const showNumber=(row,index)=>rows.length<=14||row.start===hover||row.start===chosen;
 return <div className="min-w-0" data-testid="candidate-sentiment-diverging">
  <div className="flex flex-wrap items-center justify-between gap-3 py-1">
   <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-medium text-slate-600" aria-label={t.sentimentShare}>
    {SENTIMENT_KEYS.map(key=><span key={key} className="inline-flex items-center gap-2">
     <i className="h-3 w-3 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>)}
    <span className="text-[11px] text-slate-500">{copy.net} (%)</span>
   </div>
   <div className="flex flex-wrap items-center gap-2">
    {drillStack.length>0&&<button type="button" onClick={goBack}
     className="rounded-md border border-[#e1e5e9] bg-white px-2.5 py-1.5 text-[11px] font-semibold text-[#801b24] hover:bg-[#fbf3f1]">
     ← {copy.backTo} {copy[drillStack.length>1?drillStack[drillStack.length-2].group:selectedGroup]}</button>}
    <div className="inline-flex items-center gap-2">
     <span className="text-[11px] font-semibold text-slate-500">{copy.group}</span>
     <div role="group" aria-label={copy.group} className="inline-flex rounded-md border border-[#e1e5e9] bg-white p-0.5"
      data-testid="candidate-sentiment-group-toggle">
      {allowedGroups.map(value=><button type="button" key={value} onClick={()=>selectGroup(value)}
       aria-pressed={!drillStack.length&&selectedGroup===value} disabled={drillStack.length>0}
       className={'rounded px-3 py-1.5 text-[11px] font-semibold transition-colors '+(
        !drillStack.length&&selectedGroup===value?'bg-[#f8e9ea] text-[#801b24]':
        'text-slate-600 hover:bg-slate-50')}>{copy[value]}</button>)}
     </div>
    </div>
   </div>
  </div>
  <p className="mt-2 text-[11px] text-slate-500">{copy.hint} {group==='monthly'?copy.monthlyHint:group==='weekly'?copy.weeklyHint:copy.dailyHint}</p>
  {!hasData&&<p className="mt-2 text-xs text-slate-500">{copy.none}</p>}
  <style>{'.candidate-sentiment-scroll{scrollbar-width:none;-ms-overflow-style:none}.candidate-sentiment-scroll::-webkit-scrollbar{display:none;width:0;height:0}'}</style>
  <div className="candidate-sentiment-scroll mt-3 w-full overflow-x-auto rounded-lg border border-[#e1e5e9]"
   data-testid="candidate-trend-chart" data-grouping={group} data-zoomed={drillStack.length>0?'true':'false'}
   style={{scrollbarWidth:'none',msOverflowStyle:'none'}}>
   <svg viewBox={'0 0 '+W+' 365'} data-plot-end={x1}
    style={{minWidth:W,width:'100%',height:'auto',display:'block'}}
    role="img" aria-label={t.netSentiment+'; '+copy.hint}>
    <rect x={x0} y={zoneTop} width={zoneEnd-x0} height={half} fill="#f2faf4" data-testid="candidate-sentiment-zone-positive"/>
    <rect x={x0} y={mid} width={zoneEnd-x0} height={half} fill="#fff4f5" data-testid="candidate-sentiment-zone-negative"/>
    {lineValues.map(v=>{
     const y=mid-v*half/100;
     return <g key={v}>
      {v!==0&&<line x1={x0} x2={x1} y1={y} y2={y} stroke="#dce4e5"
       strokeWidth=".8" strokeDasharray="3 4"/>}
      <text x={x0-9} y={y+4} textAnchor="end" fontSize="11" fill="#64748b">
       {v>0?'+':''}{v}%</text>
     </g>;
    })}
    <text x={x0} y="25" fontSize="10" fontWeight="700" fill="#64748b" letterSpacing=".4">
     {copy.net.toUpperCase()} (%)</text>
    <text x={zoneEnd-12} y={zoneTop+18} textAnchor="end" fontSize="10" fontWeight="700"
     fill="#578568" pointerEvents="none" data-testid="candidate-positive-zone-label">
     {copy.positiveZone} ↑</text>
    <text x={zoneEnd-12} y={zoneBottom-12} textAnchor="end" fontSize="10" fontWeight="700"
     fill="#b66a74" pointerEvents="none" data-testid="candidate-negative-zone-label">
     {copy.negativeZone} ↓</text>
    {rows.map((row,index)=>{
     const cx=x0+step*(index+.5),valid=row.classified>0;
     const net=valid?row.netSentiment:0;
     const height=Math.abs(net)*half/100;
     const topY=net>=0?mid-height:mid;
     const focused=row.start===(hover||chosen||(selection?.date||''));
     const nearPositiveLimit=net>0&&topY<zoneTop+23;
      const nearNegativeLimit=net<0&&topY+height>zoneBottom-25;
      const labelY=nearPositiveLimit?topY+17:nearNegativeLimit?topY+height-11:
       net>=0?Math.max(39,topY-10):topY+height+17;
      const labelFill=nearPositiveLimit||nearNegativeLimit?'#ffffff':net<0?'#ad4955':'#2f795d';
     const clipId=svgId+'-band-'+index;
     const barPath=divergingBarPath(cx,barWidth,topY,height,net);
     let y=topY;
     const parts=SENTIMENT_KEYS.map((tone,i)=>{
      const pct=valid?row[tone]:0;
      const h=i===SENTIMENT_KEYS.length-1?Math.max(0,topY+height-y):height*pct/100;
      const startY=y;y+=h;
      return {tone,pct,h,y:startY};
     });
     return <g key={row.start} tabIndex={valid?0:-1} role={valid?'button':undefined}
      aria-label={rangeLabel(row)+': '+(valid?signed(net)+', '+SENTIMENT_KEYS.map(k=>t[k]+' '+share(row[k])).join(', '):copy.none)}
      onMouseEnter={()=>setHover(row.start)}
      onMouseLeave={()=>setHover(null)}
      onFocus={()=>setHover(row.start)}
      onBlur={()=>setHover(null)}
      onClick={event=>choose(row,event)}
      onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose(row,event)}}}
      style={{cursor:valid?'pointer':'default',outline:'none'}}>
      <rect x={cx-step/2} y={zoneTop} width={step} height={half*2} fill="transparent"/>
      {valid&&height>=2?<g>
       <defs><clipPath id={clipId}>
        <path d={barPath}/>
       </clipPath></defs>
       {parts.map(p=><g key={p.tone}>
        <rect x={cx-barWidth/2} y={p.y} width={barWidth} height={p.h}
         fill={SENTIMENT_COLORS[p.tone]} clipPath={'url(#'+clipId+')'}
         data-testid={'candidate-sentiment-segment-'+p.tone}
         onClick={event=>{event.stopPropagation();choose(row,event,p.tone)}}/>
        {p.h>21&&barWidth>48&&<text x={cx} y={p.y+p.h/2+4} textAnchor="middle"
         pointerEvents="none" fontSize="10" fontWeight="700" fill={p.tone==='neutral'?'#5b481d':'white'}>
         {Math.round(p.pct)}%</text>}
       </g>)}
       <path d={barPath} fill="none" stroke="#ffffff88" strokeWidth="1"
        pointerEvents="none" data-testid="candidate-net-sentiment-bar"/>
      </g>:null}
      {valid&&showNumber(row,index)&&<text x={cx} y={height<2?mid-11:labelY} textAnchor="middle"
       fontSize="11" fontWeight="700" fill={labelFill}>{signed(net)}</text>}
      {index%labelStep===0||index===rows.length-1?<g>
       <text x={cx} y="345" textAnchor="middle" fontSize="11"
        fontWeight={focused?'700':'500'} fill={focused?'#801b24':'#64748b'}>{axisLabel(row)}</text>
       {group!=='daily'&&row.partial&&<text x={cx} y="358" textAnchor="middle" fontSize="9" fill="#94a3b8">
        {copy.partial}</text>}
      </g>:null}
     </g>;
    })}
     {/* Draw above colored bars to keep the zero reference continuous. */}
     <line x1={x0} x2={zoneEnd} y1={mid} y2={mid} stroke="#718096" strokeWidth="1.8"
      vectorEffect="non-scaling-stroke" pointerEvents="none"
      data-testid="candidate-sentiment-zero-baseline"/>
     {rows.map((row,index)=>row.classified&&row.netSentiment===0?
      <circle key={row.start} cx={x0+step*(index+.5)} cy={mid} r="3.5" fill="#fff"
       stroke="#64748b" strokeWidth="2" pointerEvents="none" data-testid="candidate-net-zero"/>:null)}
   </svg>
  </div>
  {summary&&<section className="mt-3 rounded-xl border border-[#e1e5e9] bg-[#fcfcfd] px-4 py-4 sm:px-5 sm:py-5"
   aria-label={copy.selectedPeriod} aria-live="polite" data-testid="candidate-sentiment-period-details">
   <div className="grid grid-cols-1 gap-5 sm:grid-cols-[minmax(175px,0.95fr)_minmax(0,1.8fr)] sm:items-center">
    <div className="min-w-0">
     <p className="text-[10px] font-extrabold uppercase tracking-[.10em] text-[#88919b]">{copy.selectedPeriod}</p>
     <p className="mt-1 text-[17px] font-bold tracking-tight text-[#202a36]" data-testid="candidate-sentiment-summary-range">
      {rangeLabel(summary)}</p>
     <p className="mt-4 text-[10px] font-extrabold uppercase tracking-[.10em] text-[#88919b]">{copy.net}</p>
     <p className="mt-0.5 text-[29px] font-extrabold leading-tight tracking-tight tabular-nums"
      style={{color:summaryColor}} data-testid="candidate-sentiment-summary-net">{summaryNet}</p>
     <p className="mt-0.5 text-[10px] font-extrabold uppercase tracking-[.04em]" style={{color:summaryColor}}>
      {summaryStatus}</p>
    </div>
    <div className="grid grid-cols-3 gap-x-3 gap-y-2">
     {SENTIMENT_KEYS.map(tone=><div key={tone} className="min-w-0">
      <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold text-slate-500">
       <i className="h-2.5 w-2.5 shrink-0 rounded-[2px]" style={{background:SENTIMENT_COLORS[tone]}}/>
       <span>{t[tone]}</span>
      </div>
      <p className="mt-1 text-[clamp(16px,2vw,22px)] font-extrabold tracking-tight text-[#202a36] tabular-nums"
       data-testid={'candidate-sentiment-summary-'+tone}>{summaryPercent(summary[tone])}</p>
     </div>)}
    </div>
   </div>
  </section>}
 </div>;
}
