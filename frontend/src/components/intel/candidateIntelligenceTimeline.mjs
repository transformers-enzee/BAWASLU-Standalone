// Shared UTC-day semantics for dashboard charts, sparklines and PDF exports.
export const SENTIMENT_KEYS=['positive','neutral','negative'];
export const SENTIMENT_COLORS={positive:'#358567',neutral:'#d2a23c',negative:'#bd5058'};
const count=value=>Number.isFinite(Number(value))?Math.max(0,Number(value)):0;
export function candidateReportingDays(period,asOf=new Date()){
 if(!Number.isInteger(period)||period<1)throw Error('Invalid reporting period');
 const end=new Date(asOf);
 if(!Number.isFinite(end.getTime()))throw Error('Invalid reporting end date');
 end.setUTCHours(0,0,0,0);
 return Array.from({length:period},(_,i)=>{
  const day=new Date(end);day.setUTCDate(end.getUTCDate()-period+1+i);
  return day.toISOString().slice(0,10);
 });
}
export function candidateDailyValue(row,metric='mentions'){
 if(metric==='engagement'){
  if(count(row?.mentions)>0&&count(row?.engagement_available_posts)===0)return null;
  return count(row?.engagement);
 }
 return count(row?.mentions);
}
export function candidateVolumeTrend(daily,days,metric='mentions'){
 const rows=new Map((daily||[]).map(row=>[row.date,row]));
 const points=days.map(date=>({date,[metric]:candidateDailyValue(rows.get(date),metric)}));
 const start=points.at(-2)?.[metric],end=points.at(-1)?.[metric];
 const movement=start==null||end==null?0:end-start;
 return {points,direction:movement>0?'up':movement<0?'down':'flat'};
}
export const candidateMentionTrend=(daily,days)=>candidateVolumeTrend(daily,days,'mentions');
export function candidateSentimentDay(row){
 const counts=Object.fromEntries(SENTIMENT_KEYS.map(key=>[key,count(row?.sentiment_counts?.[key])]));
 const classified=SENTIMENT_KEYS.reduce((sum,key)=>sum+counts[key],0);
 const shares=Object.fromEntries(SENTIMENT_KEYS.map(key=>[key,classified?100*counts[key]/classified:null]));
 return {sentimentCounts:counts,classified,...shares};
}
export function candidateDateRange(days){
 if(!days?.length)throw Error('No reporting days');
 return {start:days[0],end:days.at(-1),days:days.length};
}
