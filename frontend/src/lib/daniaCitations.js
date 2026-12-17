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
// Prefer one representative from each of two source types in mixed claims.
export function compactSelection(entries){
 const rows=[...new Map(entries.filter(Boolean).map(s=>[s.id,s])).values()];
 if(rows.length<=2)return {primary:rows,extra:[]};
 const second=rows.find(s=>s.prefix!==rows[0].prefix)||rows[1];
 const primary=[rows[0],second];
 return {primary,extra:rows.filter(s=>!primary.includes(s))};
}
export function citationName(s){
 const url=s.originalUrl||'';
 let host='';
 try{host=new URL(url).hostname.toLowerCase().replace(/^www\./,'')}catch{}
 const domain=name=>host===name||host.endsWith('.'+name);
 if(s.prefix==='W'){
  if(domain('jdih.bawaslu.go.id'))return 'JDIH Bawaslu';
  if(domain('bawaslu.go.id'))return 'BAWASLU';
  if(domain('kpu.go.id'))return 'KPU';
  if(s.basis==='VERIFIED_PUBLIC_ARCHIVE'&&domain('bps.go.id'))return 'BPS';
  if(domain('peraturan.bpk.go.id'))return 'BPK';
  return host&&host.length<=22?host:'Web';
 }
 if(s.prefix==='D'){
  const name=String(s.filename||s.title||'').replace(/\s+/g,' ').trim();
  return name&&name.length<=22?name:'Document';
 }
 if(s.prefix==='A')return 'Attachment';
 if(s.type==='SAVED_RADAR_SUMMARY')return 'SmartRadar';
 if(s.type==='SAVED_RADAR_PROFILE')return s.id.startsWith('RADAR-WATCHLIST-')?'Watchlist':'Project';
 if(s.prefix==='R'){
  if(domain('x.com')||domain('twitter.com'))return 'X';
  if(domain('facebook.com')||domain('fb.com'))return 'Facebook';
  if(domain('instagram.com'))return 'Instagram';
  if(domain('tiktok.com'))return 'TikTok';
  if(domain('youtube.com')||domain('youtu.be'))return 'YouTube';
  if(s.type==='SAVED_SOCIAL'){
   const scope=String(s.section||'');
   if(/(?:^|; )Watchlist:/.test(scope)&&!/(?:^|; )Project:/.test(scope))return 'Watchlist';
   return 'Social Listening';
  }
  return 'SmartRadar';
 }
 return 'Source';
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
 if(s.prefix==='W')return s.basis==='VERIFIED_PUBLIC_ARCHIVE'?'Web · archived publication':'Web';
 if(s.prefix==='D')return 'Document';
 if(s.prefix==='A')return 'Attachment';
 if(s.type==='SAVED_RADAR_SUMMARY')return 'Monitoring analysis';
 if(s.type==='SAVED_RADAR_PROFILE')return 'Monitoring configuration';
 return s.prefix==='R'?'Saved monitoring evidence':'Source';
}

