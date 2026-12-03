import {captureReviewScope,sameReviewScope,readScopedReview,completeScopedReview} from '../src/components/intel/reviewRequestScope.mjs';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';

async function regression(captureReviewScope,sameReviewScope,readScopedReview){
  let passed=0;
  const check=(condition,label)=>{if(!condition)throw Error(label);passed++;};
  let current=captureReviewScope(1,10,0);
  check(sameReviewScope(current,captureReviewScope('1','10',0)),'Normalize numeric IDs');
  check(!sameReviewScope(current,captureReviewScope(2,10,0)),'Different campaign');
  check(!sameReviewScope(current,captureReviewScope(1,11,0)),'Different evidence');
  check(!sameReviewScope(current,captureReviewScope(1,10,1)),'Same evidence after invalidation');
  const run=async (next,error=false)=>{
    const scope=current,events=[];
    let resolve,reject;
    const promise=new Promise((a,b)=>{resolve=a;reject=b;});
    const pending=readScopedReview({request:()=>promise,scope,current:()=>current,onSuccess:x=>events.push(x),onError:e=>events.push(e.message)});
    if(next)current=next;
    if(error)reject(new Error('request failed'));else resolve('history');
    await pending;
    return events;
  };
  check((await run(null)).join()==='history','Current success delivered');
  check((await run(null,true)).join()==='request failed','Current error delivered');
  check((await run(captureReviewScope(1,11,1))).length===0,'Old source success ignored');
  check((await run(captureReviewScope(2,11,2),true)).length===0,'Old campaign error ignored');
  check((await run(captureReviewScope(2,11,4))).length===0,'A-B-A navigation response ignored');
  check((await run(captureReviewScope(2,11,5),true)).length===0,'Post-save stale error ignored');
  let completed=0;
  const complete=old=>completeScopedReview({scope:old,current:()=>current,onComplete:()=>{completed++;}});
  check(complete(current)&&completed===1,'Current correction completion delivered once');
  check(!complete(captureReviewScope(2,11,4))&&completed===1,'Old generation cannot refresh or navigate');
  check(!complete(captureReviewScope(2,99,5))&&completed===1,'Other evidence cannot refresh or navigate');
  check(!complete(captureReviewScope(9,11,5))&&completed===1,'Other campaign cannot refresh or navigate');
  return passed;
}

const passed=await regression(captureReviewScope,sameReviewScope,readScopedReview);
const source=readFileSync(new URL('../src/components/intel/InboxHumanReview.jsx',import.meta.url),'utf8');
assert.equal((source.match(/await readScopedReview\(/g)||[]).length,3);
for(const method of ['history','gate2Readiness','sourceFeedback'])assert.ok(source.includes(method+'(scope.campaignId,scope.resultId)'));
assert.ok(source.includes('reviewGeneration.current+=1'));
assert.ok(source.includes('expected_source_digest:detail.source_integrity_digest'));
console.log(`PASS DEV2 review request scope: ${passed} behavior checks and 6 wiring checks`);

assert.ok(source.includes('const workbenchScope=reviewScope()'));
assert.equal((source.match(/onSaved=\{onWorkbenchSaved\}/g)||[]).length,3);
for(const name of ['Gate1OfficerValuesV1880.jsx','Gate1FullWorkbench.jsx']){
 const child=readFileSync(new URL('../src/components/intel/'+name,import.meta.url),'utf8');
 assert.ok(child.includes('onSaved?.(next)'));
 assert.ok(!child.includes('onNext?.()'));
}
const operationalEditor=readFileSync(new URL('../src/components/intel/Gate1OperationalRelevance.jsx',import.meta.url),'utf8');
assert.ok(operationalEditor.includes('onSaved?.(false)'));
assert.ok(!operationalEditor.includes('onNext?.()'));
console.log('PASS scoped correction completion wiring');
