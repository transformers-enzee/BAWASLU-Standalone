// Presentation only: a supplied visual must have a source reference and valid data.
const text=v=>typeof v==='string'&&v.trim().length>0;
const number=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0;
export function validIntelligenceVisual(v){
 if(!v||!text(v.source_ref)||!text(v.caption)||!Array.isArray(v.entries))return false;
 const e=v.entries;
 if(v.kind==='relationship')return text(v.connection_label)&&e.length>=2&&e.length<=4&&e.every(x=>text(x.label)&&text(x.detail));
 if(v.kind==='trend'||v.kind==='comparison')return text(v.unit)&&e.length>=2&&e.length<=8&&e.every(x=>text(x.label)&&number(x.value))&&(v.kind!=='trend'||v.comparable_periods===true);
 if(v.kind==='timeline')return e.length>=2&&e.length<=6&&e.every(x=>text(x.label)&&text(x.date));
 return false;
}
