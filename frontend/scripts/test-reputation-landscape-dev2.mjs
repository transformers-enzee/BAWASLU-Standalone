import assert from 'node:assert/strict';
import {squarifyTopics,reputationDetailBucket,reputationActivityTimeline,reputationActivitySegments} from '../src/lib/reputationTreemap.mjs';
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
assert.ok(overviewCss.includes('max-width:82ch')&&overviewCss.includes('grid-template-columns:minmax(0,min(82ch,58%)) minmax(0,1fr);gap:24px')&&!overviewCss.includes('max-width:400px')&&overviewCss.includes('.rep-overview-controls{width:100%;min-width:0}')&&overviewCss.includes('@container (min-width:820px)'));
console.log('Single topic reset and responsive fluid sentiment/action overview passed');

// Stack by actual saved sentiment within each date bin, not the overall
// dominant sentiment. Engagement uses recorded interactions, not post ratios.
const sentimentLandscape={
 period:{from:'2026-12-01',to:'2026-12-14'},
 activity:{
  integrity:{
   '2026-12-01':{records:3,engagement:105,engagement_known:2,sentiments:{POSITIVE:1,NEUTRAL:1,NEGATIVE:1},engagement_by_sentiment:{POSITIVE:100,NEUTRAL:5,NEGATIVE:0}},
   '2026-12-02':{records:2,engagement:40,engagement_known:2,sentiments:{NEGATIVE:1,UNCLASSIFIED:1},engagement_by_sentiment:{NEGATIVE:30,UNCLASSIFIED:10}}
  },
  education:{'2026-12-01':{records:1,engagement:3,engagement_known:1,sentiments:{POSITIVE:1},engagement_by_sentiment:{POSITIVE:3}}}
 }
};
const stacked=reputationActivityTimeline(sentimentLandscape,'')[0];
assert.deepEqual(stacked.sentiments,{POSITIVE:2,NEUTRAL:1,NEGATIVE:2});
assert.deepEqual(stacked.engagement_by_sentiment,{POSITIVE:103,NEUTRAL:5,NEGATIVE:30});
const segments=(b,metric)=>reputationActivitySegments(b,metric).map(p=>[p.key,p.value]);
assert.deepEqual(segments(stacked,'posts'),[['POSITIVE',2],['NEUTRAL',1],['NEGATIVE',2],['UNAVAILABLE',1]]);
assert.deepEqual(segments(stacked,'engagement'),[['POSITIVE',103],['NEUTRAL',5],['NEGATIVE',30],['UNAVAILABLE',10]]);
assert.deepEqual(segments(reputationActivityTimeline(sentimentLandscape,'education')[0],'posts'),[['POSITIVE',1]]);
assert.deepEqual(segments(reputationActivityTimeline(sentimentLandscape,'education')[0],'engagement'),[['POSITIVE',3]]);
assert.deepEqual(segments(reputationActivityTimeline(sentimentLandscape,'')[1],'posts'),[]);
assert.deepEqual(segments({records:3,engagement:50,sentiments:{POSITIVE:1,NEGATIVE:2}},'engagement'),[['UNAVAILABLE',50]]);
assert.deepEqual(segments({records:1,sentiments:{POSITIVE:2}},'posts'),[['UNAVAILABLE',1]]);
const {SENTIMENT_COLORS,TILE_COLORS}=await import('../src/lib/bawasluFeedback.mjs');
assert.deepEqual([SENTIMENT_COLORS.POSITIVE,SENTIMENT_COLORS.NEUTRAL,SENTIMENT_COLORS.NEGATIVE],['#358567','#d2a23c','#bd5058']);
assert.equal(TILE_COLORS.NEUTRAL,'#f0dea3');
assert.ok(detailSource.includes('reputationActivitySegments(r,metric)')&&detailSource.includes('data-sentiment={p.key}')&&!detailSource.includes('fill={barColor}'));
console.log('Reputation sentiment stacks: scoped daily counts, actual engagement, neutral palette, zero and unavailable data passed');

const {adaptiveTopicLayout,reputationActivityTopicRank,reputationActivityEvidenceParams}=await import('../src/lib/reputationTreemap.mjs');
const skew=[{key:'supervision',area:13774},{key:'credibility',area:893},{key:'integrity',area:218},{key:'transparency',area:6},{key:'education',area:2},{key:'unclassified',area:1},{key:'unavailable',area:0}];
const adaptive=adaptiveTopicLayout(skew,750,400);
assert.deepEqual(adaptive.rects.map(r=>r.key),['supervision','credibility','integrity']);
assert.deepEqual(adaptive.compact.map(r=>r.key),['transparency','education','unclassified','unavailable']);
assert.equal(adaptive.adjusted,true);
assert.equal(adaptive.plotted,14885);
assert.equal(adaptive.total,14894);
assert.deepEqual(new Set([...adaptive.rects,...adaptive.compact].map(r=>r.key)),new Set(skew.map(r=>r.key)));
assert.equal(adaptive.plotted+adaptive.compact.reduce((n,r)=>n+r.area,0),adaptive.total);
assert.ok(adaptive.rects.every(r=>r.w>=118&&r.h>=83));
assert.ok(Math.abs(adaptive.rects.reduce((n,r)=>n+r.w*r.h,0)-750*400)<1e-6);
assert.ok(adaptive.rects.every(r=>r.x>=0&&r.y>=0&&r.x+r.w<=750.0001&&r.y+r.h<=400.0001));
assert.equal(adaptive.rects[1].x,adaptive.rects[2].x);
assert.equal(adaptive.rects[1].w,adaptive.rects[2].w);
assert.ok(adaptive.rects[1].h>=adaptive.rects[2].h);
const balanced=adaptiveTopicLayout([{key:'a',area:1},{key:'b',area:1}],650,400);
assert.deepEqual(balanced.compact,[]);
assert.equal(balanced.adjusted,false);
assert.ok(balanced.rects.every(r=>Math.abs(r.w*r.h/(650*400)-r.area/balanced.plotted)<1e-8));
assert.deepEqual(adaptiveTopicLayout(skew,360,270).rects.map(r=>r.key),['supervision','credibility','integrity']);
assert.equal(adaptiveTopicLayout(skew,80,240).compact.length,skew.length);
assert.ok(detailSource.includes('Size adjusted')&&detailSource.includes('actual recorded metric, not tile area'));
const bucket={from:'2026-12-01',to:'2026-12-02'};
assert.deepEqual(reputationActivityTopicRank(sentimentLandscape,bucket,'NEGATIVE','posts'),[{key:'integrity',posts:2,engagement:30,value:2}]);
assert.deepEqual(reputationActivityTopicRank(sentimentLandscape,bucket,'POSITIVE','engagement').map(r=>[r.key,r.value]),[['integrity',100],['education',3]]);
assert.deepEqual(reputationActivityTopicRank(sentimentLandscape,bucket,'UNAVAILABLE','posts'),[]);
assert.deepEqual(reputationActivityTopicRank(sentimentLandscape,{from:'2026-12-03',to:'2026-12-04'},'POSITIVE','posts'),[]);
const params=reputationActivityEvidenceParams({bawaslu_workspace:true,region:'Jawa Barat'},'integrity',bucket,'NEGATIVE');
assert.deepEqual(params,{bawaslu_workspace:true,region:'Jawa Barat',date_from:'2026-12-01',date_to:'2026-12-02',topic:'integrity',detail_view:'reputation',detail_kind:'all',detail_offset:0,feedback_sentiment:'NEGATIVE',feedback_sort:'engagement'});
assert.equal(reputationActivityEvidenceParams(params,'integrity',bucket,'NEGATIVE','12:1').detail_key,'12:1');
assert.equal(reputationActivityEvidenceParams(params,'integrity',bucket,'UNAVAILABLE'),null);
const popupSource=readFileSync(new URL('../src/pages/ReputationActivityPopover.jsx',import.meta.url),'utf8');
assert.ok(detailSource.includes('adaptiveTopicLayout')&&detailSource.includes('reputation-compact-topics')&&detailSource.includes('ReputationActivityPopover'));
assert.ok(popupSource.includes('PopoverAnchor asChild')&&popupSource.includes('onPointerEnter={hoverIn}')&&popupSource.includes('onInteractOutside')&&popupSource.includes('onKeyDown=')&&popupSource.includes('reputationActivityTopicRank')&&popupSource.includes('reputationActivityEvidenceParams')&&popupSource.includes('useLiveSummary'));
assert.ok(overviewSource.includes("detail_kind:drawer.caseKey?'case':'all'")&&overviewSource.includes('activitySentiment:sentiment'));
console.log('Adaptive treemap with readable minimum side rail, exact sentiment topic ranks, scoped evidence popovers and linked detail passed');
