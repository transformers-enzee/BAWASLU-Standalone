// Aggregate only saved classified posts across the currently authorized candidate
// list. A canonical source mentioned under two profiles counts once; conflicts
// and missing classifications do not create synthetic sentiment.
export function aggregateCandidateSentiment(candidates,days){
 const result=new Map(days.map(day=>[day,{positive:0,neutral:0,negative:0}]));
 const seen=new Map();
 for(const candidate of candidates||[]){
  for(const source of candidate.sources||[]){
   if(!result.has(source.date)||!source.source_key)continue;
   const key=String(source.source_key),tone=['positive','neutral','negative'].includes(source.tone)?source.tone:null;
   if(!seen.has(key)){seen.set(key,{date:source.date,tone,conflict:false});continue}
   const previous=seen.get(key);
   if(previous.date!==source.date||previous.tone!==tone)previous.conflict=true;
  }
 }
 for(const item of seen.values()){
  if(!item.conflict&&item.tone)result.get(item.date)[item.tone]++;
 }
 return result;
}

// Drill-down ranks the number of unique classified saved posts ABOUT/FROM each
// candidate on one date. A post may belong to multiple candidates, so these
// per-candidate counts are not additive. Match the chart's conflict exclusions.
export function candidateSentimentLeaders(candidates,day,tone,limit=3){
 if(!day||!['positive','neutral','negative'].includes(tone))return [];
 const sourceMap=new Map();
 for(const candidate of candidates||[]){
  for(const source of candidate.sources||[]){
   if(!source?.source_key)continue;
   const key=String(source.source_key);
   const sourceTone=['positive','neutral','negative'].includes(source.tone)?source.tone:null;
   if(!sourceMap.has(key))sourceMap.set(key,{date:source.date,tone:sourceTone,conflict:false,candidates:new Set()});
   const record=sourceMap.get(key);
   if(record.date!==source.date||record.tone!==sourceTone)record.conflict=true;
   record.candidates.add(String(candidate.id));
  }
 }
 const counts=new Map();
 for(const record of sourceMap.values()){
  if(record.conflict||record.date!==day||record.tone!==tone)continue;
  for(const id of record.candidates)counts.set(id,(counts.get(id)||0)+1);
 }
 return (candidates||[]).map(c=>({id:String(c.id),name:c.name,count:counts.get(String(c.id))||0}))
  .filter(c=>c.count>0).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)||a.id.localeCompare(b.id))
  .slice(0,limit);
}
