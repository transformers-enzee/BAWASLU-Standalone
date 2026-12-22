import assert from 'node:assert/strict';
import {squarifyTopics} from '../src/lib/reputationTreemap.mjs';
import {cardTargetProgress} from '../src/lib/reputationPriorityActions.mjs';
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
