// Calendar grouping never changes the reporting window or invents post counts.
import {SENTIMENT_KEYS,candidateSentimentDay} from './candidateIntelligenceTimeline.mjs';

const validDate=date=>typeof date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(date);
const startOfWeek=date=>{
 const day=new Date(date+'T12:00:00Z');
 day.setUTCDate(day.getUTCDate()-(day.getUTCDay()+6)%7);
 return day.toISOString().slice(0,10);
};
const keyFor=(date,group)=>group==='monthly'?date.slice(0,7):startOfWeek(date);

export function allowedSentimentGroups(period){
 if(period>=90)return ['weekly','monthly'];
 if(period>=14)return ['daily','weekly'];
 return ['daily'];
}
export function defaultSentimentGroup(period){
 return period>=90?'monthly':period>=30?'weekly':'daily';
}
export const nextSentimentDrillGroup=group=>group==='monthly'?'weekly':group==='weekly'?'daily':null;

export function sentimentChartPeriods(chart,group='daily'){
 const values=(chart||[]).filter(row=>validDate(row.date)).sort((a,b)=>a.date.localeCompare(b.date));
 if(group==='daily')return values.map(row=>({...row,start:row.date,end:row.date,days:1,partial:false}));
 if(!['weekly','monthly'].includes(group))throw Error('Invalid sentiment grouping');
 const groups=[];
 for(const row of values){
  const key=keyFor(row.date,group),last=groups[groups.length-1];
  if(!last||last.key!==key)groups.push({key,start:row.date,end:row.date,days:0,values:[]});
  const entry=groups[groups.length-1];
  entry.end=row.date;entry.days++;entry.values.push(row);
 }
 return groups.map(entry=>{
  const sentiment_counts=Object.fromEntries(SENTIMENT_KEYS.map(tone=>[
   tone,entry.values.reduce((total,row)=>total+(Number(row.sentimentCounts?.[tone])||0),0)
  ]));
  const expectedDays=group==='weekly'?7:new Date(Date.UTC(Number(entry.key.slice(0,4)),Number(entry.key.slice(5,7)),0)).getUTCDate();
  return {...candidateSentimentDay({sentiment_counts}),date:entry.start,
   start:entry.start,end:entry.end,days:entry.days,partial:entry.days<expectedDays};
 });
}
