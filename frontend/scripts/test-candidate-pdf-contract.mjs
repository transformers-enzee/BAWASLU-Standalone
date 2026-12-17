import assert from 'node:assert/strict';
import {buildCandidateExportSnapshot} from '../src/components/intel/candidateIntelligencePdf.mjs';

const filters={region:'Jawa Tengah',tier:'provincial',period:7,metric:'engagement',
 sort:'engagement',chartFocus:'Candidate Purbaya',hidden:['Other candidate']};
const rows=[{id:4,name:'Purbaya Yudhi Sadewa',mentions:5,engagement:100,covered:true,
 violationStatus:'NO_VIOLATION_RECORDED',
 sentiments:{positive:1,neutral:3,negative:1},
 daily:[{date:'2026-12-16',mentions:5,engagement:100}]}];
const report={headline_en:'Saved evidence headline',summary_en:'Source-grounded summary',
 priorities:[{id:'priority-1',title_en:'Verified observation',evidence_ids:['123']}]};
const ready={status:'ready',report,generated_at:'2026-12-16T12:00:00Z',model:'test'};
const view=buildCandidateExportSnapshot({
 language:'en',filters,rows,
 chart:[{date:'2026-12-16','4':100}],series:[{id:'4',name:'Candidate Purbaya',color:'#a52a2f'}],
 reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial',selectedDate:'2026-12-16'
});
assert.equal(view.report.headline_en,'Saved evidence headline');
assert.equal(view.filters.region,'Jawa Tengah');
assert.equal(view.filters.metric,'engagement');
assert.equal(view.filters.chartFocus,'Candidate Purbaya');
assert.equal(view.selectedDate,'2026-12-16');
assert.equal(view.rows[0].sentiments.neutral,3);
assert.equal(view.rows[0].status,'NO_VIOLATION_RECORDED');
assert.equal(view.chart[0]['4'],100);
assert.equal(view.series.length,1);
assert.equal(view.rows[0].engagement,100);
assert.deepEqual(view.filters.hidden,['Other candidate']);
// Switching the report filters must never leak an earlier scope's AI briefing.
const changed=buildCandidateExportSnapshot({...{
 language:'id',filters:{...filters,period:30},rows,chart:[],
 series:[],reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial'}});
assert.equal(changed.report,null);
assert.equal(changed.language,'id');
const missing=buildCandidateExportSnapshot({
 language:'en',filters,rows:[{...rows[0],covered:false,missing:true}],
 chart:[],series:[],reportState:{status:'missing'},reportScopeKey:'7|Jawa Tengah|provincial'});
assert.equal(missing.report,null);
assert.equal(missing.rows[0].engagement,null);
assert.equal(missing.rows[0].missing,true);
console.log('Candidate PDF export snapshot contract PASS');
