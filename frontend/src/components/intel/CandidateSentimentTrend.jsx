// Daily stacked sentiment volumes and a separate signed net-sentiment percentage.
import {useState} from 'react';
import {Bar,CartesianGrid,ComposedChart,Line,ReferenceLine,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';
import {SENTIMENT_KEYS,SENTIMENT_COLORS} from './candidateIntelligenceTimeline.mjs';
export function SentimentDayDetails({day,t,formatNumber,formatPercent}){
 if(!day?.classified)return <p className="text-slate-500">{t.noSentiment}</p>;
 return <div className="space-y-1.5">
  {SENTIMENT_KEYS.map(key=><div key={key} className="flex items-center justify-between gap-4">
   <span className="inline-flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>
   <span className="font-semibold tabular-nums">{formatPercent(day[key])} <span className="font-normal text-slate-500">({formatNumber(day.sentimentCounts[key])})</span></span>
  </div>)}
  <div className="flex items-center justify-between gap-4 border-t border-slate-200 pt-2 font-semibold text-[#365c9d]">
   <span>{t.netSentiment}</span>
   <span className="tabular-nums">{day.netSentiment>0?'+':''}{formatPercent(day.netSentiment)}</span>
  </div>
  <p className="text-[11px] text-slate-500">{formatNumber(day.classified)} {t.classifiedPosts}</p>
 </div>;
}
export default function CandidateSentimentTrend({chart,t,formatDate,formatNumber,formatPercent,onPick,selection=null}){
 const [showNet,setShowNet]=useState(true);
 const hasData=chart.some(day=>day.classified>0);
 const volume=chart.map(day=>({...day,positiveCount:day.classified?day.sentimentCounts.positive:null,neutralCount:day.classified?day.sentimentCounts.neutral:null,negativeCount:day.classified?day.sentimentCounts.negative:null}));
 return <>
  <div className="flex flex-wrap items-center gap-x-5 gap-y-2 py-1 text-xs font-medium text-slate-600" aria-label={t.sentimentShare}>
   {SENTIMENT_KEYS.map(key=><span key={key} className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>)}
   <button type="button" aria-label={t.netToggle} aria-pressed={showNet} title={t.netToggle} onClick={()=>setShowNet(v=>!v)}
    className={'inline-flex items-center gap-2 rounded-md border px-2 py-1 font-semibold transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#365c9d] '+(showNet?'border-[#c8d3e5] bg-[#f2f6fb] text-[#365c9d]':'border-slate-200 bg-white text-slate-400')}>
    <span aria-hidden="true" className="inline-block w-5 rounded-full border-t-[3px] border-[#365c9d]"/>{t.netSentiment}
   </button>
  </div>
  {!hasData&&<p className="text-xs text-slate-500">{t.shareNotAvailable}</p>}
  <div className="h-[270px] w-full min-w-0" aria-label={t.dailySentiment} data-testid="candidate-trend-chart">
   <ResponsiveContainer width="100%" height="100%">
    <ComposedChart data={volume} margin={{top:12,right:8,left:1,bottom:8}} barCategoryGap={chart.length>30?'12%':'28%'}>
     <CartesianGrid stroke="#dce1e6" strokeDasharray="3 4" vertical={false}/>
     <XAxis dataKey="date" tickFormatter={formatDate} tick={{fontSize:10,fill:'#6b7682'}} minTickGap={24}/>
     <YAxis yAxisId="posts" domain={[0,'auto']} allowDecimals={false} width={43} tick={{fontSize:10,fill:'#6b7682'}}/>
     {showNet&&<YAxis yAxisId="net" orientation="right" domain={[-100,100]} ticks={[-100,-50,0,50,100]}
      allowDataOverflow width={57} tickFormatter={n=>(n>0?'+':'')+n+'%'} tick={{fontSize:10,fill:'#365c9d'}}/>}
     {showNet&&<ReferenceLine yAxisId="net" y={0} stroke="#8294ae" strokeWidth={1.2} strokeDasharray="4 4"/>}
     <Tooltip filterNull={false} cursor={{fill:'#eef0f2',opacity:.65}} content={({active,label})=>!selection&&active&&label?<div className="min-w-[185px] rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs shadow-lg">
      <p className="mb-2 font-bold text-slate-800">{formatDate(label)}</p>
      <SentimentDayDetails day={chart.find(row=>row.date===label)} t={t} formatNumber={formatNumber} formatPercent={formatPercent}/>
     </div>:null}/>
     {SENTIMENT_KEYS.map(key=><Bar key={key} yAxisId="posts" name={t[key]} dataKey={key+'Count'} stackId="sentiment" fill={SENTIMENT_COLORS[key]} isAnimationActive={false} maxBarSize={72} cursor="pointer" onClick={item=>{const date=item?.payload?.date||item?.date;const count=Number(item?.payload?.[key+'Count']??item?.value);if(date&&count>0)onPick({date,sentiment:key})}}/>)}
     {showNet&&<Line yAxisId="net" type="linear" dataKey="netSentiment" name={t.netSentiment}
      stroke="#365c9d" strokeWidth={2.8} connectNulls={false} isAnimationActive={false}
      dot={chart.length<=30?{r:2.8,fill:'#365c9d',stroke:'#fff',strokeWidth:0.8}:false} activeDot={{r:5.5,fill:'#fff',stroke:'#365c9d',strokeWidth:2.5}}/>}
    </ComposedChart>
   </ResponsiveContainer>
  </div>
 </>;
}
