// Join exact currently authorized action citations to the dashboard's existing
// canonical source population. No inference from names, text, or sentiment.
export function candidateActionCoverage(citedKeys,candidates,days,scopeIds){
 if(!Array.isArray(citedKeys)||!citedKeys.length||!Array.isArray(scopeIds)||!scopeIds.length)return null;
 const scope=new Set(scopeIds.map(String)),window=new Set(days||[]);
 const scoped=(candidates||[]).filter(c=>scope.has(String(c.id)));
 // An incomplete metrics response cannot establish the full action population.
 if(new Set(scoped.map(c=>String(c.id))).size!==scope.size||scoped.some(c=>!Array.isArray(c.sources)))return null;
 const cited=new Set(citedKeys.filter(key=>typeof key==='string'&&key.length));
 const total=new Set(),expected=new Set(),rows=[];
 for(const candidate of scoped){
  const all=new Set(candidate.sources.filter(s=>s?.source_key&&window.has(s.date)).map(s=>s.source_key));
  const matched=[...all].filter(key=>cited.has(key));
  if(!matched.length)continue;
  for(const key of all)total.add(key);
  for(const key of matched)expected.add(key);
  rows.push({key:String(candidate.id),name:candidate.name,records:matched.length,expected:matched.length,total:all.size,remaining:all.size-matched.length});
 }
 if(!expected.size)return null;
 rows.sort((a,b)=>b.expected-a.expected||b.total-a.total||String(a.name).localeCompare(String(b.name)));
 return {records:cited.size,classified:expected.size,topicCount:rows.length,expected:expected.size,total:total.size,
  remaining:total.size-expected.size,overlap:rows.reduce((n,r)=>n+r.total,0)>total.size,rows};
}
