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
