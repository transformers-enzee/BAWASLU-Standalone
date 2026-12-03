import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const project=read('src/components/intel/ProjectAssessmentReadiness.jsx');
const watch=read('src/pages/Watchlist.jsx');
const work=read('src/components/intel/Dev1SavedAssessmentWorkbench.jsx');
const campaign=read('src/components/intel/CampaignPanel.jsx');
assert.ok(project.includes('data?.manual_assessment_mode===true')&&project.includes('fixedKind="project"'));
assert.ok(watch.includes('sync?.manual_assessment_mode===true')&&watch.includes('fixedRelation={requestedRelation}'));
assert.ok(work.includes('[5,10,20]')&&work.includes("compact||kind==='project'?20:1"));
assert.ok(work.includes('result.approval_request')&&work.includes('confirmed:true'));
assert.ok(work.includes('No paid execution authorized'));
assert.ok(watch.includes('No new posts found; saved posts retained.'));
assert.ok(campaign.includes('timer=setTimeout(poll,4000)'));
console.log('PASS manual development assessment visibility and bounded existing dispatch contract');

const normalSummary=campaign.indexOf('<ProjectMonitoringSummary key={selected.id}');
const central=campaign.indexOf('<ProjectAssessmentReadiness key={\'central-\'+selected.id}');
const developerBlock=campaign.indexOf('{developerTools&&<>',normalSummary);
assert.ok(normalSummary>=0&&central>normalSummary&&developerBlock>central,'manual Project control must be outside developer-only diagnostics');
assert.ok(project.includes('if(!developerTools&&data?.manual_assessment_mode!==true)'),'normal production mode remains compact');

assert.ok(work.includes('manual_batch:true')&&work.includes('Confirm & Run Assessment')&&work.includes('String(x.result_id)'));
assert.ok(project.includes('ManualAssessmentDialog')&&watch.includes('ManualAssessmentDialog'));

assert.ok(work.includes('status_only:true')&&work.includes('Refresh assessment progress (free)')&&work.includes('MANUAL_BATCH_STATUS'));
assert.ok(work.includes('clearTimeout(timer)')&&work.includes('current saved results'));
