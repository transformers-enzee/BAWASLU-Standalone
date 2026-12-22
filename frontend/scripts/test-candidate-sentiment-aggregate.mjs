import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {candidateVolumeTrend} from '../src/components/intel/candidateIntelligenceTimeline.mjs';
import {electoralCoverageStats} from '../src/lib/commandCentreRegional.mjs';
import {aggregateCandidateSentiment,candidateSentimentLeaders,candidateSentimentEvidenceScope} from '../src/components/intel/candidateSentimentAggregate.mjs';

const days=['2026-12-16','2026-12-17'];
const candidates=[
 {id:1,sources:[
  {date:days[0],source_key:'shared',tone:'positive'},
  {date:days[0],source_key:'neutral',tone:'neutral'},
  {date:days[1],source_key:'conflict',tone:'negative'}]},
 {id:2,sources:[
  {date:days[0],source_key:'shared',tone:'positive'},
  {date:days[0],source_key:'not-classified',tone:null},
  {date:days[1],source_key:'conflict',tone:'positive'},
  {date:days[1],source_key:'unique',tone:'negative'}]}
];
const result=aggregateCandidateSentiment(candidates,days);
assert.deepEqual(result.get(days[0]),{positive:1,neutral:1,negative:0});
assert.deepEqual(result.get(days[1]),{positive:0,neutral:0,negative:1});
assert.deepEqual([...aggregateCandidateSentiment(candidates.slice(0,1),days)].map(x=>x[1]),
 [{positive:1,neutral:1,negative:0},{positive:0,neutral:0,negative:1}]);

// Supporting evidence must mirror the chart's deduplication and exclusion of
// contradictory classifications; no fabricated or unclassified post may appear.
const evidence=candidateSentimentEvidenceScope(candidates,days[0],'all');
assert.equal(evidence.total,2);
assert.deepEqual(evidence.candidates.find(c=>c.id==='1').keys,['shared','neutral']);
assert.deepEqual(evidence.candidates.find(c=>c.id==='2').keys,['shared']);
assert.equal(candidateSentimentEvidenceScope(candidates,days[0],'positive').total,1);
assert.equal(candidateSentimentEvidenceScope(candidates,days[1],'negative').total,1);
assert.deepEqual(candidateSentimentEvidenceScope(candidates,days[1],'positive').candidates,[]);

const ranked=candidateSentimentLeaders([
 {id:1,name:'Alpha',sources:[
  {date:days[1],source_key:'same',tone:'negative'},
  {date:days[1],source_key:'alpha-extra',tone:'negative'},
  {date:days[1],source_key:'alpha-extra',tone:'negative'}]},
 {id:2,name:'Beta',sources:[{date:days[1],source_key:'same',tone:'negative'}]},
 {id:3,name:'Gamma',sources:[{date:days[1],source_key:'neutral-only',tone:'neutral'}]}
],days[1],'negative');
assert.deepEqual(ranked,[{id:'1',name:'Alpha',count:2},{id:'2',name:'Beta',count:1}]);
assert.deepEqual(candidateSentimentLeaders(candidates.map((c,i)=>({...c,name:'Test '+i})),days[1],'negative'),
 [{id:'2',name:'Test 1',count:1}]);
assert.deepEqual(candidateSentimentLeaders(candidates,days[1],'unknown'),[]);

const trendDays=Array.from({length:30},(_,i)=>'2026-12-'+String(i+1).padStart(2,'0'));
const sourceAt=(index,mentions,engagement=mentions*2)=>({date:trendDays[index],mentions,engagement,engagement_available_posts:mentions>0?1:0});
// The final two days are both zero; historical comparisons must still show
// an actual directional trend for the full selected 30-day period.
assert.equal(candidateVolumeTrend([sourceAt(4,70),sourceAt(8,20)],trendDays).direction,'down');
assert.equal(candidateVolumeTrend([sourceAt(21,70),sourceAt(25,20)],trendDays).direction,'up');
assert.equal(candidateVolumeTrend(trendDays.map(date=>({date,mentions:9})),trendDays).direction,'flat');
assert.equal(candidateVolumeTrend([],trendDays).direction,'flat');
assert.equal(candidateVolumeTrend([sourceAt(4,80,5),sourceAt(26,2,400)],trendDays,'engagement').direction,'up');
assert.equal(candidateVolumeTrend([sourceAt(4,80,5),sourceAt(26,2,400)],trendDays,'mentions').direction,'down');
// Exact overall slope may cancel; the most recent real change is used as a tie break.
assert.equal(candidateVolumeTrend([sourceAt(0,10),sourceAt(2,10)],trendDays.slice(0,3)).direction,'up');
// Potential violations must come from their own explicit flag count. Merely
// assessing all 265 records must not inflate a 0-flag situation.
assert.deepEqual(electoralCoverageStats({
 eligible_cases:265,reviewed_cases:0,ai_assessed_records:265,
 potential_violation_records:0,potential_violation_breakdown:{officer_flagged:0,ai_review_leads:0}
}),{relatedRecords:265,officerReviewed:0,potentialViolation:0,
 potentialViolationBreakdown:{officer:0,aiReviewLeads:0}});
assert.deepEqual(electoralCoverageStats({
 eligible_cases:265,reviewed_cases:2,ai_assessed_records:265,
 potential_violation_records:5,potential_violation_breakdown:{officer_flagged:2,ai_review_leads:3}
}),{relatedRecords:265,officerReviewed:2,potentialViolation:5,
 potentialViolationBreakdown:{officer:2,aiReviewLeads:3}});
assert.equal(electoralCoverageStats({eligible_cases:265,reviewed_cases:0,ai_assessed_records:265}).potentialViolation,null);
const electoralUi=readFileSync(new URL('../src/pages/WorkspaceSamplePages.jsx',import.meta.url),'utf8');
const electoralMetric=electoralUi.match(/const statRows=([^\n]+)/)?.[1]||'';
assert.ok(electoralMetric.includes("Potential Violation") && electoralMetric.includes("stats.potentialViolation"),
 'Potential Violation label must use the dedicated flagged-record count');
assert.ok(!electoralMetric.includes("stats.aiAssessed"),
 'Never substitute the total AI-assessed count for potential violation evidence');

console.log('All-candidate sentiment deduplication and leaders PASS');
