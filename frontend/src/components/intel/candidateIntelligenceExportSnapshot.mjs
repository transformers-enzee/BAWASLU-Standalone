import {candidateReportingDays,candidateDateRange} from './candidateIntelligenceTimeline.mjs';

const n=v=>Number.isFinite(Number(v))?Number(v):0;
function scopeKey(x){return [x.period,x.region,x.tier].join('|')}
export function buildCandidateExportSnapshot({language='en',filters,rows,chart,series,reportingDays,reportState,reportScopeKey,selectedDate=null,sentimentCandidate=null,errors=false}){
 if(!filters||!Number.isInteger(filters.period)||filters.period<1)throw new Error('A valid Candidate Intelligence reporting period is required');
 // Prefer the exact dates already used to build the dashboard series.
 const chartEnd=(chart||[]).map(row=>row.date).filter(Boolean).sort().at(-1);
 const dates=reportingDays?.length===filters.period?reportingDays:candidateReportingDays(filters.period,chartEnd||new Date());
 const range=candidateDateRange(dates);
 const selectedKey=scopeKey(filters);
 // Never attach an old report after the user changed filters.
 const valid=reportScopeKey===selectedKey&&reportState?.status==='ready';
 return {
  language:language==='id'?'id':'en',filters:{...filters},reportingRange:range,
  rows:(rows||[]).map(c=>({
   id:String(c.id),name:String(c.name||''),portraitUrl:typeof c.portraitUrl==='string'?c.portraitUrl:null,mentions:n(c.mentions),
   engagement:c.covered?n(c.engagement):null,missing:Boolean(c.missing),
   status:c.violationStatus||'NO_VIOLATION_RECORDED',
   sentiments:{positive:n(c.sentiments?.positive),neutral:n(c.sentiments?.neutral),negative:n(c.sentiments?.negative)},
   daily:(c.daily||[]).map(d=>({date:d.date,mentions:n(d.mentions),engagement:n(d.engagement)}))
  })),
  chart:(chart||[]).map(d=>({...d})),
  series:(series||[]).map(c=>({id:String(c.id),name:String(c.name),color:c.color||'#801b24'})),
  selectedDate,sentimentCandidate,errors:Boolean(errors),
  report:valid?reportState.report:null,
  reportGeneratedAt:valid?reportState.generated_at:null,
  reportModel:valid?reportState.model:null
 };
}
// Load only stored, authorized artwork already supplied by the dashboard.
// Crop to a square and normalize JPEG/PNG/WebP to PDF-compatible JPEG.
export function loadCandidatePortrait(url){
 if(!url||typeof Image==='undefined'||typeof document==='undefined')return Promise.resolve(null);
 return new Promise(resolve=>{
  const image=new Image();
  const finish=value=>{clearTimeout(timer);image.onload=null;image.onerror=null;resolve(value)};
  const timer=setTimeout(()=>finish(null),8000);
  image.crossOrigin='anonymous';image.referrerPolicy='no-referrer';
  image.onerror=()=>finish(null);
  image.onload=()=>{
   try{
    const side=Math.min(image.naturalWidth,image.naturalHeight);
    if(!side)return finish(null);
    const canvas=document.createElement('canvas');canvas.width=canvas.height=144;
    const ctx=canvas.getContext('2d');
    if(!ctx)return finish(null);
    ctx.fillStyle='#ffffff';ctx.fillRect(0,0,144,144);
    ctx.drawImage(image,(image.naturalWidth-side)/2,(image.naturalHeight-side)/2,side,side,0,0,144,144);
    finish(canvas.toDataURL('image/jpeg',.85));
   }catch{finish(null)}
  };
  image.src=url;
 });
}

