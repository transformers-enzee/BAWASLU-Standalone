import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const project=read('src/components/intel/ProjectAssessmentReadiness.jsx');
const watch=read('src/pages/Watchlist.jsx');
const work=read('src/components/intel/Dev1SavedAssessmentWorkbench.jsx');
const campaign=read('src/components/intel/CampaignPanel.jsx');
assert.ok(project.includes('data?.manual_assessment_mode===true')&&project.includes('fixedKind="project"'));
assert.ok(watch.includes('sync?.manual_assessment_mode===true')&&watch.includes('fixedRelation={requestedRelation}'));
assert.ok(work.includes('[5,10,20]')&&work.includes('Assess all unassessed posts')&&work.includes('buildPlan')&&work.includes('runPlan'));
assert.ok(work.includes('result.approval_request')&&work.includes('confirmed:true'));
assert.ok(work.includes('No paid execution authorized'));
assert.ok(watch.includes('No new posts found; saved posts retained.'));
assert.ok(campaign.includes('timer=setTimeout(poll,quietPolls>=3?4000:1800)'));
console.log('PASS manual development assessment visibility and bounded existing dispatch contract');

// Social Listening now exposes assessment from Collected Posts; the earlier
// ProjectMonitoringSummary / ProjectAssessmentReadiness section was removed.
assert.ok(campaign.includes('onAssessSelected={readOnlyDemo?undefined:previewSelectedPosts}'),
  'Manual project assessment remains accessible from the saved posts feed');
assert.ok(campaign.includes('<ManualBatchAssessment')&&campaign.includes('async function startSelectedPosts()'),
  'Manual batch assessment still requires explicit selection and confirmation');
assert.ok(campaign.includes('developerTools&&<AssessmentOperationsPanel'),
  'Developer diagnostics remain gated separately from officer assessment');
assert.ok(!campaign.includes('<ProjectMonitoringSummary key='),
  'Removed redundant project monitoring status must not return');
assert.ok(project.includes('if(!developerTools&&data?.manual_assessment_mode!==true)'),'normal production mode remains compact');

assert.ok(work.includes('manual_batch:true')&&work.includes('Confirm & Run Assessment')&&work.includes('String(x.result_id)'));
assert.ok(project.includes('ManualAssessmentDialog')&&watch.includes('ManualAssessmentDialog'));

assert.ok(work.includes('status_only:true')&&work.includes('Refresh assessment progress (free)')&&work.includes('MANUAL_BATCH_STATUS'));
assert.ok(work.includes('clearTimeout(timer)')&&work.includes('current saved results'));

const {chunks,buildPlan,runPlan}=await import('../src/lib/manualAssessmentBulk.mjs');
const ids=Array.from({length:67},(_,i)=>String(i+1));
assert.deepEqual(chunks(ids).map(x=>x.length),[20,20,20,7]);
const preview=async group=>({available:true,state:'MANUAL_BATCH_PREVIEW',selected_result_ids:group,items:group.map(id=>({result_id:id,state:id==='1'?'COMPATIBLE_SAVED_ASSESSMENT':'NOT_ASSESSED',reuse_available:id==='1'})),counts:{},approval_request:group.filter(id=>id!=='1').map(result_id=>({result_id})),maximum_new_requests:2*group.filter(id=>id!=='1').length,dispatch_authorized:true,unlimited_development_requests:true});
const all=await buildPlan(ids,preview,{onlyUnassessed:true});
assert.equal(all.selected_result_ids.length,66);assert.equal(all.maximum_new_requests,132);assert.equal(all.skippedCurrent,1);assert.equal(all.plan.length,4);
let started=0;const outcome=await runPlan(all.plan,{start:async()=>{started++;return {state:'QUEUED'}},status:async group=>({state:'MANUAL_BATCH_STATUS',selected_result_ids:group,items:group.map(result_id=>({result_id,reuse_available:true}))}),sleep:async()=>{}});
assert.equal(started,4);assert.equal(outcome.completed,66);
started=0;await assert.rejects(runPlan(all.plan,{start:async()=>{started++;return {state:'QUEUED'}},status:async group=>({state:'MANUAL_BATCH_STATUS',selected_result_ids:group,items:group.map(result_id=>({result_id,receipt_state:'HELD'}))}),sleep:async()=>{}}),/held/);assert.equal(started,1);
