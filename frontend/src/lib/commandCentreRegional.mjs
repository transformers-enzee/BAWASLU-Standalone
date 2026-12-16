// Coverage only: neither a risk rating nor a count of independent incidents.
const aliases={'daerah istimewa yogyakarta':'di yogyakarta','yogyakarta':'di yogyakarta','jakarta':'dki jakarta','daerah khusus ibukota jakarta':'dki jakarta','kepulauan bangka-belitung':'kepulauan bangka belitung'};
export function regionalName(value){const key=String(value||'').trim().toLowerCase().replace(/\s+/g,' ');return aliases[key]||key}
export function regionalCount(obj,name){return Object.entries(obj||{}).reduce((sum,[key,value])=>sum+(regionalName(key)===regionalName(name)&&Number.isInteger(value)&&value>=0?value:0),0)}
export function regionalCoverage(summary,allowed){if(!summary)return null;return {mentions:allowed.filter(p=>regionalCount(summary.mentions,p.name)>0).length,jurisdictions:allowed.filter(p=>regionalCount(summary.provinces,p.name)>0).length}}
// Electoral metrics use the authorized, currently selected summary. A province
// may be mentioned alongside other provinces in the same source; count only
// that selected province, and only its officer-recorded jurisdiction records.
export function electoralCoverageStats(summary,allowed,province){
 const unavailable={regionsMentioned:null,recordedJurisdictions:null,relatedRecords:null};
 if(!summary)return unavailable;
 const regions=province?allowed.filter(p=>p.code===province.code):allowed;
 const validCounts=value=>value&&typeof value==='object'&&!Array.isArray(value);
 return {
  regionsMentioned:validCounts(summary.mentions)?regionalCoverage(summary,regions).mentions:null,
  recordedJurisdictions:validCounts(summary.provinces)?regions.reduce((n,p)=>n+regionalCount(summary.provinces,p.name),0):null,
  relatedRecords:Number.isInteger(summary.eligible_cases)&&summary.eligible_cases>=0?summary.eligible_cases:null
 };
}
export const electoralRegionalColors=['#dce5e8','#f4c5c8','#de8187','#a52a2f'];
export function regionalBand(n){return !Number.isFinite(n)||n<=0?0:n<=5?1:n<=15?2:3}
export const regionalColors=['#dce5e8','#c7e5d9','#78b7a6','#287b69'];
export function regionalViewBox(zoom,center=[500,215]){
 const z=Math.max(1,Math.min(4,Number(zoom)||1)),w=1000/z,h=430/z;
 return [Math.max(0,Math.min(1000-w,center[0]-w/2)),Math.max(0,Math.min(430-h,center[1]-h/2)),w,h];
}
