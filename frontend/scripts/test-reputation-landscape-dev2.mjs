import assert from 'node:assert/strict';
import {squarifyTopics,reputationDetailBucket,reputationActivityTimeline} from '../src/lib/reputationTreemap.mjs';
import {cardTargetProgress,expectedActionCoverage,expectedActionProjection} from '../src/lib/reputationPriorityActions.mjs';
const tiles=squarifyTopics([{key:'a',area:80},{key:'b',area:15},{key:'c',area:5},{key:'d',area:0}],900,400);
assert.equal(tiles.length,3);
for(const t of tiles){
 assert.ok(Math.abs(t.w*t.h/(900*400)-t.area/100)<1e-8);
 assert.ok(t.x>=0&&t.y>=0&&t.x+t.w<=900.0001&&t.y+t.h<=400.0001);
}
const topics=['integrity','complaints','education'];
const card={priority_action_id:'pa-1',topic_keys:['integrity','complaints'],evidence_ids:['12:1']};
const actions=[
 {id:'a',priority_action_id:'pa-1',topic_keys:['integrity','complaints'],source_id:'12:1',status:'RESOLVED'},
 {id:'a',priority_action_id:'pa-1',topic_keys:['integrity','complaints'],source_id:'12:1',status:'RESOLVED'},
 {id:'b',priority_action_id:'pa-1',topic:'integrity',source_id:'12:1',status:'INVESTIGATION'},
 {id:'c',priority_action_id:'pa-2',topic:'integrity',source_id:'12:1',status:'RESOLVED'},
 {id:'d',priority_action_id:'pa-1',topic:'education',source_id:'12:1',status:'RESOLVED'},
 {id:'e',priority_action_id:'pa-1',topic:'complaints',source_id:'12:2',status:'RESOLVED'}
];
const result=cardTargetProgress(card,actions,topics);
assert.deepEqual([result.total,result.resolved,result.outstanding,result.overlap],[2,1,1,true]);
assert.deepEqual(result.rows.map(r=>[r.key,r.total,r.resolved,r.outstanding]),[['integrity',2,1,1],['complaints',1,1,0]]);
assert.equal(cardTargetProgress({...card,priority_action_id:undefined},actions,topics),null);
assert.equal(cardTargetProgress(card,undefined,topics),null);
assert.equal(cardTargetProgress(card,[],topics).total,0);
assert.equal(cardTargetProgress(card,[...actions,{...actions[0],status:'INVESTIGATION'}],topics),null);
console.log('Reputation landscape proportional tiles and strict action linkage passed');

const landscape={
 period:{from:'2026-12-15',to:'2026-12-17'},
 totals:{records:5,engagement:18,engagement_known:3,dated_records:4},
 topics:{integrity:{records:3},complaints:{records:1},pending:{records:1}},
 activity:{
  integrity:{'2026-12-15':{records:2,engagement:10,engagement_known:2}},
  complaints:{'2026-12-15':{records:1,engagement:8,engagement_known:1}},
  pending:{'2026-12-17':{records:1,engagement:0,engagement_known:0}}
 }
};
assert.equal(reputationDetailBucket(landscape,''),landscape.totals);
assert.equal(reputationDetailBucket(landscape,'integrity'),landscape.topics.integrity);
assert.equal(reputationDetailBucket(landscape,'missing'),undefined);
assert.deepEqual(reputationActivityTimeline(landscape,'').map(({records,engagement,known})=>[records,engagement,known]),[[3,18,3],[0,0,0],[1,0,0]]);
assert.deepEqual(reputationActivityTimeline(landscape,'integrity').map(r=>r.records),[2,0,0]);
assert.deepEqual(reputationActivityTimeline(undefined,''),[]);
const cited={
 '12:1':{institutional_topics:{integrity:[],complaints:[]}},
 '12:2':{institutional_topics:{integrity:[]}},
 '12:3':{institutional_topics:{pending:[]}},
 '12:4':{institutional_topics:{education:[]}}
};
const expected=expectedActionCoverage({evidence_ids:['12:1','12:1','12:2','12:3','unknown']},cited,topics);
assert.deepEqual(expected,{records:3,topicCount:2,classified:2,rows:[{key:'integrity',records:2},{key:'complaints',records:1}],overlap:true});
assert.deepEqual(expectedActionCoverage({evidence_ids:['12:1'],topic_keys:['complaints']},cited,topics),{records:1,topicCount:1,classified:1,rows:[{key:'complaints',records:1}],overlap:false});
assert.equal(expectedActionCoverage({evidence_ids:['12:1']},null,topics),null);
assert.equal(expectedActionCoverage({evidence_ids:['missing']},cited,topics).records,0);
const {readFileSync}=await import('node:fs');
const detailSource=readFileSync(new URL('../src/pages/ReputationTopicMap.jsx',import.meta.url),'utf8');
const coverageSource=readFileSync(new URL('../src/components/intel/ReputationPriorityProgress.jsx',import.meta.url),'utf8');
assert.ok(detailSource.includes("data-detail-scope={focus||'overall'}")&&!detailSource.includes('Leading topic')&&!detailSource.includes('Clear selection'));
assert.ok(coverageSource.includes('Expected action coverage')&&!coverageSource.includes('Resolved')&&coverageSource.includes('rep-inline-track')&&coverageSource.includes('Expected to address')&&coverageSource.includes('Remaining')&&!coverageSource.includes('This priority is not linked to Case Management.'));
console.log('Overall reputation metrics, timeline, and evidence-bounded expected action coverage passed');

const exclusiveLandscape={method:'AI_EXCLUSIVE_REPUTATION_TOPIC_V1',topics:{integrity:{records:10},complaints:{records:4},education:{records:20}}};
const singleTopicCited={'12:1':{institutional_topics:{integrity:[]}},'12:2':{institutional_topics:{integrity:[]}},'12:3':{institutional_topics:{complaints:[]}},'12:4':{institutional_topics:{pending:[]}}};
const projection=expectedActionProjection({evidence_ids:['12:1','12:1','12:2','12:3','12:4']},singleTopicCited,topics,exclusiveLandscape);
assert.deepEqual([projection.expected,projection.total,projection.remaining],[3,14,11]);
assert.deepEqual(projection.rows.map(r=>[r.key,r.expected,r.total,r.remaining]),[['integrity',2,10,8],['complaints',1,4,3]]);
assert.equal(expectedActionProjection({evidence_ids:['12:1']},cited,topics,exclusiveLandscape).total,null);
assert.equal(expectedActionProjection({evidence_ids:['12:1','12:2']},singleTopicCited,topics,{...exclusiveLandscape,topics:{integrity:{records:1}}}).remaining,null);
assert.equal(expectedActionProjection({evidence_ids:['12:3']},singleTopicCited,topics,null).total,null);
console.log('Expected coverage bars use only evidence-linked topic populations; remaining and unavailable states passed');

const overviewSource=readFileSync(new URL('../src/pages/BawasluIntelligencePage.jsx',import.meta.url),'utf8');
const overviewCss=readFileSync(new URL('../src/pages/reputation-topic-preview.css',import.meta.url),'utf8');
assert.equal((overviewSource.match(/Clear topic selection/g)||[]).length,1);
assert.ok(overviewSource.includes("setTopic('');setTile('');setDrawer(null)")&&overviewSource.includes('rep-overview-grid')&&overviewSource.includes('rep-overview-prose')&&overviewSource.includes('rep-overview-controls'));
assert.ok(overviewCss.includes('max-width:82ch')&&overviewCss.includes('max-width:400px')&&overviewCss.includes('@container (min-width:820px)'));
console.log('Single topic reset and responsive compact intelligence overview passed');
