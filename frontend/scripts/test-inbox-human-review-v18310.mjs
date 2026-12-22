import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const inbox=read('../src/pages/Inbox.jsx');
const gate1=read('../src/components/intel/InboxHumanReview.jsx');
const officer=read('../src/components/intel/Gate1OfficerValuesV1880.jsx');
const assessment=read('../src/components/intel/AssessmentReviewProjection.jsx');
const main=read('../../backend/app/main.py');
const docker=read('../../Dockerfile');

for(const fragment of [
 'data-testid="inbox-pending-human-review-filter"',
 "if(view==='review'&&!needsOfficerReview(x))return false",
 'data-testid="inbox-source-review-card"',
 'data-testid="inbox-review-ai-assessment"',
 'onClick={()=>openAssessmentPost(item,true)}',
 'data-testid="inbox-toggle-review-centre"',
 'data-testid="inbox-human-review-centre"',
 'Review AI Assessment · officer checklist',
 'no overall approval button',
 'Original source provenance',
 'Officer topic / Public Concerns correction',
 'Human flag review',
 'SentimentCorrection',
 "action:'campaignFlagReview'",
 "action:'campaignOfficerClassificationCorrection'",
 'role="dialog"',
])assert.ok(inbox.includes(fragment),'Missing human review feature: '+fragment);

for(const anchor of ['evidence','assessment','sentiment','jurisdiction','classification','flag']){
 assert.ok(inbox.includes('id="inbox-human-review-'+anchor+'"'),'Missing review section '+anchor);
}
assert.equal((inbox.match(/data-testid="inbox-review-ai-assessment"/g)||[]).length,1);
assert.ok(inbox.includes('needsOfficerReview=item=>'));
assert.ok(inbox.includes("['FLAG_CONFIRMED','FLAG_DISMISSED']"));
assert.ok(inbox.includes('selected.can_review_flag'), 'Officer permissions must continue to gate review');
assert.ok(inbox.includes('reviewRationale.trim().length<10'), 'Existing rationale guard must remain');
assert.ok(inbox.includes('selected.assessment_version'), 'Existing version-aware review must remain');
assert.ok(inbox.includes('acknowledgedReview.current'), 'Saved review state must not be overwritten by stale response');

// Gate 1 source preview must avoid repeating the heading/source URL and keep
// the source actions close to the evidence content instead of pinning them low.
assert.ok(gate1.includes('sourceBodyLines=sourceLines.slice(1).filter'), 'Duplicate source heading and URL lines must be filtered');
assert.ok(gate1.includes('sourceHeadingKey'), 'Source heading normalization must be present');
assert.ok(gate1.includes('data-testid="gate1-source-title"'), 'Source title belongs in Case Overview');
assert.ok(gate1.includes('data-testid="gate1-open-original-source"'), 'Open original source action belongs beneath the title');
assert.ok(gate1.includes('overflow-y-auto overscroll-contain'), 'Original Data panel must scroll independently');
assert.ok(!gate1.includes('mt-auto border-t border-slate-100 pt-3 space-y-2'), 'Removed evidence-card footer must not return');

// AI explanation and officer guidance retain their distinct, subtle fills.
assert.ok(assessment.includes('bg-[#f3f4f6]'), 'AI explanation must use a light-grey fill');
assert.ok(assessment.includes('border-[#f0d4d6] bg-[#fff5f5]'), 'Officer next actions must use a light-red fill');

// Original source summary belongs in Case Overview; the AI assessment takes
// the full content width. Original Data is one scrollable panel with no tabs.
assert.ok(gate1.includes('data-testid="gate1-source-title"'), 'Source title and URL must appear in Case Overview');
assert.ok(gate1.includes('data-testid="gate1-open-original-source"'), 'Case Overview must open the unified Original Data panel');
assert.ok(gate1.includes('data-testid="gate1-ai-assessment-full-width"'), 'AI assessment must occupy the full content width');
assert.ok(!gate1.includes('data-testid="gate1-original-evidence-card"'), 'Separate Original Evidence card must be removed');
assert.ok(gate1.includes("T('Original Data','Data Asli')"), 'Unified panel must be titled Original Data');
assert.ok(gate1.includes('data-testid="gate1-source-details-modal"'), 'Original Data panel must remain an overlay');
assert.ok(!gate1.includes('sourceModalTab'), 'Original Data panel must not use separate tabs');
assert.ok(gate1.includes("label==='Source URL'&&value?<a"), 'Source URL in Original Data must be clickable');
assert.ok(!gate1.includes("T('More','Selengkapnya')"), 'Old More label must be removed');
assert.ok(gate1.includes("T('Open original source','Buka sumber asli')"), 'Case Overview action must be labelled Open original source');
  
// Unified Officer Decision owns Election Relevance. Additional Intelligence
// Details must not expose a second legacy Election Relevance correction editor.
// Each optional information panel saves directly and independently.
assert.ok(!officer.includes("row('relevance')"), 'Legacy Election Relevance row must not be rendered in optional details');
assert.ok(officer.includes('async function stagePanel()'), 'Optional detail panels must use an async direct-save handler');
assert.ok(officer.includes('saveFullReview(campaignId,detail.result_id,{'), 'Optional detail panels must persist through the full-review API');
assert.ok(officer.includes("saveLabel={savingDraft?T('Saving…','Menyimpan…'):T('Save changes','Simpan perubahan')}"), 'Optional detail drawer must use a direct Save changes action');
assert.ok(officer.includes('Changes saved successfully.'), 'Successful per-panel save must be confirmed to the officer');
assert.ok(!officer.includes('data-testid="gate1-page-draft-actions"'), 'Page-level Save Draft and Save & Next actions must remain removed');



// Validate version parity without pinning the test to a previous release.
const dockerVersion=docker.match(/^ARG BAWASLU_BUILD_VERSION=([0-9]+[.][0-9]+)$/m)?.[1];
const backendVersion=main.match(/'build_version':os[.]getenv[(]'BAWASLU_BUILD_VERSION','([0-9]+[.][0-9]+)'[)]/)?.[1];
assert.ok(dockerVersion,'Docker build version is required');
assert.ok(backendVersion,'Backend fallback build version is required');
assert.equal(backendVersion,dockerVersion,'Docker and backend versions must match');
const apiClient=read('../src/api/base44Client.js');
assert.ok(!gate1.includes('Back to standard Inbox'),'Human Review must not link to the hidden legacy Inbox');
assert.ok(gate1.includes("T('Project','Proyek')"),'Human Review selector label must say Project');
assert.ok(gate1.includes('<option value="all">'),'All Projects must be the default selector option');
assert.ok(gate1.includes("params.get('campaign_id')||'all'"),'Ordinary Gate 1 navigation must default to all projects');
assert.ok(gate1.includes('base44.inboxHumanReview.queueAll('),'All Projects must request a real combined review queue');
assert.ok(gate1.includes('sourceCampaignId'),'Each selected case must retain its own project scope');
assert.ok(apiClient.includes('/api/inbox/human-review/projects/queue?'),'Combined queue must use the authorized API');
console.log('PASS v183.10: visible Human Review Centre, saved review guards, navigation and release identity');
