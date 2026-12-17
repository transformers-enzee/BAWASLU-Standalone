// Daily composition chart (not a score): all three shares use classified posts only.
import {BarChart,Bar,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from 'recharts';
import {SENTIMENT_KEYS,SENTIMENT_COLORS} from './candidateIntelligenceTimeline.mjs';
export function SentimentDayDetails({day,t,formatNumber,formatPercent}){
 if(!day?.classified)return <p className="text-slate-500">{t.noSentiment}</p>;
 return <div className="space-y-1.5">
  {SENTIMENT_KEYS.map(key=><div key={key} className="flex items-center justify-between gap-4">
   <span className="inline-flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>
   <span className="font-semibold tabular-nums">{formatPercent(day[key])} <span className="font-normal text-slate-500">({formatNumber(day.sentimentCounts[key])})</span></span>
  </div>)}
  <p className="border-t border-slate-200 pt-2 text-[11px] text-slate-500">{formatNumber(day.classified)} {t.classifiedPosts}</p>
 </div>;
}
export default function CandidateSentimentTrend({chart,t,formatDate,formatNumber,formatPercent,onPick}){
 const hasData=chart.some(day=>day.classified>0);
 const volume=chart.map(day=>({...day,positiveCount:day.classified?day.sentimentCounts.positive:null,neutralCount:day.classified?day.sentimentCounts.neutral:null,negativeCount:day.classified?day.sentimentCounts.negative:null}));
 return <>
  <div className="flex flex-wrap items-center gap-x-5 gap-y-2 py-1 text-xs font-medium text-slate-600" aria-label={t.sentimentShare}>
   {SENTIMENT_KEYS.map(key=><span key={key} className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>)}
   <span className="inline-flex items-center gap-2"><i className="h-3 w-3 rounded-sm border border-dashed border-slate-400 bg-white"/>{t.blankDates}</span>
  </div>
  <p className="text-[11px] text-slate-500">{t.dailySentiment}. {hasData?(t.sentimentVolumeExplanation||'Bar height is the number of classified saved posts. Colors show daily counts.'):t.shareNotAvailable}</p>
  <div className="h-[270px] w-full min-w-0" aria-label={t.dailySentiment} data-testid="candidate-trend-chart">
   <ResponsiveContainer width="100%" height="100%">
    <BarChart data={volume} margin={{top:12,right:14,left:1,bottom:8}} barCategoryGap={chart.length>30?'12%':'28%'} onClick={e=>{if(e?.activeLabel)onPick(e.activeLabel)}}>
     <CartesianGrid stroke="#dce1e6" strokeDasharray="3 4" vertical={false}/>
     <XAxis dataKey="date" tickFormatter={formatDate} tick={{fontSize:10,fill:'#6b7682'}} minTickGap={24}/>
     <YAxis domain={[0,'auto']} allowDecimals={false} width={49} tick={{fontSize:10,fill:'#6b7682'}}/>
     <Tooltip filterNull={false} cursor={{fill:'#eef0f2',opacity:.65}} content={({active,label})=>active&&label?<div className="min-w-[185px] rounded-lg border border-slate-200 bg-white px-3 py-2.5 text-xs shadow-lg">
      <p className="mb-2 font-bold text-slate-800">{formatDate(label)}</p>
      <SentimentDayDetails day={chart.find(row=>row.date===label)} t={t} formatNumber={formatNumber} formatPercent={formatPercent}/>
     </div>:null}/>
     {SENTIMENT_KEYS.map(key=><Bar key={key} name={t[key]} dataKey={key+'Count'} stackId="sentiment" fill={SENTIMENT_COLORS[key]} isAnimationActive={false} maxBarSize={72}/>)}
    </BarChart>
   </ResponsiveContainer>
  </div>
 </>;
}
