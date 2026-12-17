// Presentation-only labels. Stored evidence IDs, answer text and permissions
// are unchanged. Use the same per-type source order as PDF/Word exports.
const ELIGIBLE=new Set(['READ','SAVED_SNAPSHOT']);
export function citationCatalog(rows=[]){
 const counts={},byId=new Map(),byUrl=new Map();
 for(const s of rows){
  if(!s?.id||!ELIGIBLE.has(s.read_status)||s.duplicate_of||byId.has(s.id))continue;
  const type=String(s.type||'');
  const prefix=type.startsWith('PUBLIC_')?'W':type==='SAVED_LEGAL'?'D':type.startsWith('SAVED_')?'R':type.startsWith('ATTACHMENT_')?'A':'S';
  const number=counts[prefix]=(counts[prefix]||0)+1;
  const url=[s.resolved_url,s.url].find(value=>typeof value==='string'&&/^https:\/\/[^\s]+$/i.test(value))||'';
  const entry={...s,prefix,number,label:prefix+number,originalUrl:url};
  byId.set(s.id,entry);
  for(const candidate of [s.resolved_url,s.url])if(candidate&&/^https:\/\//i.test(candidate)&&!byUrl.has(candidate))byUrl.set(candidate,entry);
 }
 return {byId,byUrl,rows:[...byId.values()]};
}
export function compactGroups(ids,catalog){
 const entries=[...new Set(ids)].map(id=>catalog.byId.get(id)).filter(Boolean);
 const groups=new Map();
 for(const entry of entries){
  if(!groups.has(entry.prefix))groups.set(entry.prefix,[]);
  groups.get(entry.prefix).push(entry);
 }
 return [...groups.values()].map(members=>{
  members.sort((a,b)=>a.number-b.number);
  const ranges=[];
  for(const s of members){
   const last=ranges.at(-1);
   if(last&&last.end.number+1===s.number)last.end=s;
   else ranges.push({start:s,end:s});
  }
  const label=ranges.map(({start,end})=>start===end?start.label:start.label+'–'+end.label).join(', ');
  return {ids:members.map(s=>s.id),label:'['+(label.length>25?members[0].label+' + '+(members.length-1):label)+']'};
 });
}
export function citedIds(answer,catalog){
 const table=answer?.table||{};
 const values=[answer?.body,answer?.title,answer?.draft,table.title,...(table.columns||[]),...(table.rows||[]).flat(),...(answer?.open_questions||[])];
 const used=new Set();
 for(const text of values){
  const value=String(text||'');
  for(const [,id] of value.matchAll(/\[\[([A-Z0-9:_-]{3,80})\]\]/g))if(catalog.byId.has(id))used.add(id);
  for(const [,id] of value.matchAll(/\]\(#dania-source-([A-Z0-9:_-]{3,80})\)/g))if(catalog.byId.has(id))used.add(id);
  for(const [url] of value.matchAll(/https:\/\/[^\s<>()\]]+/g)){
   const s=catalog.byUrl.get(url.replace(/[.,;:!?]+$/,''));if(s)used.add(s.id);
  }
 }
 return used;
}
export function sourceKind(s){
 if(s.prefix==='W')return 'Web';
 if(s.prefix==='D')return 'Document';
 if(s.prefix==='A')return 'Attachment';
 if(s.type==='SAVED_RADAR_SUMMARY')return 'Monitoring analysis';
 if(s.type==='SAVED_RADAR_PROFILE')return 'Monitoring configuration';
 return s.prefix==='R'?'Saved monitoring evidence':'Source';
}
