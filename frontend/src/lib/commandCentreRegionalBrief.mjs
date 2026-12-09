import {regionalCount} from './commandCentreRegional.mjs';
import {briefingPresentation} from './commandCentreExecutive.mjs';
export function regionalBriefModel(summary,province,language='en'){
 if(!summary||!province)return null;
 const m=regionalCount(summary.mentions,province.name),j=regionalCount(summary.provinces,province.name);
 const c=summary.regional_context?.[province.code], total=summary.eligible_cases;
 const valid=!!c&&c.related_records===total&&c.mentions?.records===m&&c.jurisdiction?.records===j&&c.overlap_records===m+j-total;
 const id=language==='id';
 if(!valid)return {m,j,total,context:null,topics:[],officer:[],regencies:[],guidance:null};
 const order=o=>Object.entries(o||{}).filter(([,n])=>Number.isSafeInteger(n)&&n>0).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 const topics=(c.mentions.themes||[]).filter(x=>Number.isSafeInteger(x.records)&&x.records>0);
 const guidance=topics.length?briefingPresentation({eligible_cases:m,executive_briefing:{method:'SOURCE_PHRASE_AND_OFFICER_BASIS_V1',themes:topics,matched_records:c.mentions.matched_records,unmatched_records:c.mentions.unmatched_records}},true,language):null;
 return {m,j,total,context:c,topics,officer:order(c.jurisdiction.officer_bases),regencies:order(c.regencies),platforms:order(c.platforms),days:order(c.publication_days),guidance};
}
