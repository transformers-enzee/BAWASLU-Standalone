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
 // Judge the selected X-day trend using all available days, not only the
 // last two calendar days (which are frequently both zero). Missing engagement
 // observations remain null and are excluded, rather than invented as zero.
 const observed=points.map((point,index)=>({index,value:point[metric]}))
  .filter(item=>item.value!==null&&Number.isFinite(item.value));
 if(observed.length<2)return {points,direction:'flat'};
 // Least-squares line direction, without division. This uses the entire
 // selected reporting period while preserving the original daily chart data.
 const n=observed.length;
 const sumX=observed.reduce((sum,row)=>sum+row.index,0);
 const sumY=observed.reduce((sum,row)=>sum+row.value,0);
 const sumXY=observed.reduce((sum,row)=>sum+row.index*row.value,0);
 const movement=n*sumXY-sumX*sumY;
 let direction=movement>0?'up':movement<0?'down':'flat';
 // An oscillating series can have exactly zero long-run slope despite real
 // movement. In that case, use the most recent observed change. Only genuinely
 // unchanged / insufficient series stay grey.
 if(direction==='flat'){
  for(let i=observed.length-1;i>0;i--){
   const delta=observed[i].value-observed[i-1].value;
   if(delta!==0){direction=delta>0?'up':'down';break;}
  }
 }
 return {points,direction};
}
export const candidateMentionTrend=(daily,days)=>candidateVolumeTrend(daily,days,'mentions');
export function candidateSentimentDay(row){
 const counts=Object.fromEntries(SENTIMENT_KEYS.map(key=>[key,count(row?.sentiment_counts?.[key])]));
 const classified=SENTIMENT_KEYS.reduce((sum,key)=>sum+counts[key],0);
 const shares=Object.fromEntries(SENTIMENT_KEYS.map(key=>[key,classified?100*counts[key]/classified:null]));
 // Share difference using all classified posts (neutral included).
 // Null means no classified evidence, not a 0% score.
 const netSentiment=classified?100*(counts.positive-counts.negative)/classified:null;
 return {sentimentCounts:counts,classified,...shares,netSentiment};
}
export function candidateDateRange(days){
 if(!days?.length)throw Error('No reporting days');
 return {start:days[0],end:days.at(-1),days:days.length};
}
