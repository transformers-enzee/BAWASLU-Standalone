import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../src/components/intel/'+p,import.meta.url),'utf8');
const o=read('Gate1OfficerValuesV1880.jsx'),i=read('InboxHumanReview.jsx'),f=read('Gate1FullWorkbench.jsx');
for(const s of ['explanation.trim().length>=10','const reason=needsBasis?baseText:auditReason(key)','gate1-officer-justification','snapshotMismatch','gate1-snapshot-mismatch','Potential signal','not a standardized issue category','gate1-raw-original','x.previous','x.value'])assert.ok(o.includes(s),s);
assert.ok(!o.includes('gate1-label-audit-history'), 'Obsolete Election Relevance & Sentiment QA history subsection must be removed');
assert.ok(!o.includes('Load label correction history'), 'Obsolete QA label history control must be removed');
assert.ok(i.includes('async function openHistory()')&&i.includes('onClick={openHistory}')&&i.includes('base44.inboxHumanReview.history(scope.campaignId,scope.resultId)'), 'Advanced review and correction history remains available through the existing scoped history action');
assert.ok(f.includes('(!needsJustification||note.trim().length>=10)'));
assert.ok(o.includes('expected_source_digest:detail.source_integrity_digest'));
console.log('PASS correction quality: 15 source wiring assertions (not browser tests)');

for(const s of ['gate1-officer-justification-help','Enter at least 10 characters to enable saving.','CONTEXT_ERROR','OUTSIDE_SCOPE','FICTION_SATIRE','INSUFFICIENT_EVIDENCE'])assert.ok(o.includes(s),`OfficerValues missing ${s}`);
assert.ok(o.includes('saveDisabled={savingDraft||!drawerDraft||!canEditBase'), 'Per-panel save must be disabled while saving or when the record cannot be edited');
assert.ok(o.includes("saveLabel={savingDraft?T('Saving…','Menyimpan…'):T('Save changes','Simpan perubahan')}"), 'Per-panel save button must show saving state');
for(const s of ['disabled:opacity-60','disabled:cursor-not-allowed','gate1-full-justification-help','CONTEXT_ERROR','OUTSIDE_SCOPE','FICTION_SATIRE','INSUFFICIENT_EVIDENCE'])assert.ok(f.includes(s),`FullWorkbench missing ${s}`);
console.log('PASS D2.1 correction usability: disabled-state feedback, accessible justification guidance, and consistent contextual reason options');

for(const s of [
  "['relevance','information_type','jurisdiction','narrative','evidence'].includes(drawerPanel)?'max-w-[600px]'",
  "gate1-information-type-current-value",
  "gate1-information-type-effective-value",
  "gate1-information-type-correction-basis",
  "gate1-information-type-audit-note",
  "Audit note *",
  "Supporting reference (optional)",
])assert.ok(o.includes(s),`Information type editor missing ${s}`);
assert.ok(o.includes("maxLength={600}"));
const relevance=read('Gate1OperationalRelevance.jsx');
assert.ok(relevance.includes('widthClass="max-w-[600px]"'));
console.log('PASS DEV2 drawer sizing and Information Type editor contract');

for(const panel of ["narrative","evidence"]){
 assert.ok(o.includes("drawerPanel==='"+panel+"'&&<>"),"Missing "+panel+" drawer");
 assert.ok(o.includes("drawerPanel==='"+panel+"'"),"Missing "+panel+" validation branch");
}
for(const key of ["topic_labels","narrative","public_concerns","evidence_quality","verification_gaps"])
 assert.ok(o.includes("'"+key+"'"),"Missing field "+key);
assert.ok(o.includes("Supporting reference (optional)"));
assert.ok(o.includes("max-w-[600px]"));
assert.ok(!o.includes("id:'jurisdiction',label:'Incident jurisdiction'"),"Incident Jurisdiction must be removed from optional intelligence details");
console.log('PASS DEV2 narrative and evidence drawer contract; jurisdiction moved to Officer Decision');

for(const field of ["incident_jurisdiction","geographic_context","topic_labels","narrative","public_concerns","evidence_quality","verification_gaps"]){
 assert.ok(o.includes(`'${field}'`),`QA grouped edit allowlist missing ${field}`);
}
assert.ok(o.includes("view?.qa_audit_only&&view?.can_edit"));
assert.ok(o.includes("QA_AUDIT_EDITABLE_FIELDS.has(key)"));
console.log('PASS QA grouped edit controls follow server-authorized assessment fields');

const inbox=read('InboxHumanReview.jsx');
assert.ok(inbox.includes('data-testid="gate1-officer-jurisdiction"'), 'Jurisdiction summary must be inside Officer Decision');
assert.ok(inbox.includes('data-testid="gate1-officer-jurisdiction-panel"'), 'Jurisdiction must open in a separate panel');
assert.ok(inbox.includes("officerViolation==='POTENTIAL_VIOLATION'"), 'Jurisdiction panel must only appear for Relevant + Potential Violation');
assert.ok(inbox.includes("const activeCampaignId=campaignId==='all'?sourceCampaignId:campaignId"), 'All-project views must resolve the selected record to its concrete campaign');
const jurisdictionSave=inbox.slice(inbox.indexOf('async function saveIncidentJurisdiction()'),inbox.indexOf('async function saveInvolvedParties()'));
const partiesSave=inbox.slice(inbox.indexOf('async function saveInvolvedParties()'),inbox.indexOf('const decisionDraft='));
assert.ok(jurisdictionSave.includes("saveFullReview(activeCampaignId,detail.result_id,{")&&jurisdictionSave.includes("field:'incident_jurisdiction'")&&jurisdictionSave.includes('expected_source_digest:jurisdictionRecord.digest'), 'Jurisdiction must save through the audited full-review API bound to the active campaign and source');
assert.ok(partiesSave.includes("saveFullReview(activeCampaignId,detail.result_id,{")&&partiesSave.includes('expected_source_digest:involvedPartiesRecord.digest'), 'Involved Parties must save through the audited full-review API bound to the active campaign and source');
assert.ok(inbox.includes("Boolean(presentOperationalField(jurisdictionRecord?.value?.country)&&presentOperationalField(jurisdictionRecord?.value?.province))"), 'Country and Province must both be required for Completed');
assert.ok(inbox.includes("Pending — Review Details Incomplete"), 'Missing jurisdiction or involved parties must produce Pending status');
assert.ok(inbox.includes("Save Jurisdiction"), 'Jurisdiction panel must have its own save action');
assert.ok(inbox.includes('gate1-officer-correction-basis'), 'Potential Violation must require a correction basis');
assert.ok(inbox.includes("correction_basis:officerRelevance==='RELEVANT'&&officerViolation==='POTENTIAL_VIOLATION'?correctionBasis||null:null"), 'Correction basis must be normalized in the decision draft only for Relevant + Potential Violation');
assert.ok(inbox.includes("...decisionDraft,correction_basis:decisionDraft.correction_basis||''"), 'Correction basis must be submitted with the officer decision');
assert.ok(inbox.includes("Additional Information (optional)"), 'Decision rationale must be replaced by optional Additional Information');
assert.ok(inbox.includes('data-testid="gate1-officer-additional-information"'), 'Optional additional information field missing');
const decisionOrder=['gate1-officer-election-relevance','gate1-officer-violation-assessment','gate1-officer-correction-basis','gate1-officer-jurisdiction','gate1-officer-involved-parties','gate1-officer-additional-information'].map(marker=>inbox.indexOf(marker));
assert.ok(decisionOrder.every(index=>index>=0), 'All Officer Decision sections must be present');
assert.ok(decisionOrder.every((index,i)=>i===0||decisionOrder[i-1]<index), 'Officer Decision order must be Relevance, Violation, Correction Basis, Jurisdiction, Involved Parties, Additional Information');
assert.ok(!inbox.includes("Decision rationale (required"), 'Mandatory decision rationale must be replaced by optional additional information');
assert.ok(inbox.includes("!jurisdictionComplete||!involvedPartiesComplete"), 'Completed requires jurisdiction and at least one involved party');
assert.ok(inbox.includes("Completed — Ready for Command Centre"), 'Completed decisions must be identified as ready for Command Centre');
assert.ok(inbox.includes("QA only: saved decisions are audited and do not publish or route cases to Command Centre."), 'QA build must clearly distinguish readiness from actual routing');
assert.ok(inbox.includes('gate1-officer-involved-parties'), 'Involved Parties summary must be part of Officer Decision');
assert.ok(inbox.includes('gate1-officer-involved-parties-panel'), 'Involved Parties must open in a separate panel');
assert.ok(inbox.includes("for(const key of changedPartyKeys)")&&inbox.includes("JSON.stringify(rows)"), 'Save only changed party categories, including empty arrays to clear');
assert.ok(inbox.includes("T('Save Involved Parties','Simpan Pihak Terkait')")&&!inbox.includes("T('Clear Involved Parties','Hapus Pihak Terkait')"), 'Use consistent save action even when all parties are removed');
assert.ok(inbox.includes("const savedParties={...involvedPartiesRecord.value,"), 'Preserve unchanged party categories');
assert.ok(inbox.includes("setInvolvedPartiesDraft(Object.fromEntries(partyKeys.map"), 'Open panel with fresh saved values rather than stale draft');
assert.ok(!inbox.includes("setInvolvedPartiesDraft(parties);")&&!inbox.includes("setJurisdictionDraft(normalized);"), 'Background reload must not overwrite active drafts');
assert.ok(inbox.includes("value:JSON.stringify(rows)"), 'Empty party lists must be persisted as explicit cleared values');
assert.ok(inbox.includes('async function saveInvolvedParties()'), 'Involved Parties must save independently');
assert.ok(inbox.includes("involvedPartiesRecord?.hasSaved&&Object.values(involvedPartiesRecord?.value||{})"), 'Involved Parties completion must depend only on persisted party values');
assert.ok(!inbox.includes("involvedPartiesRecord?.hasSaved||Object.values(involvedPartiesDraft)"), 'Unsaved draft entries must not mark review Completed');
assert.ok(inbox.includes("const hasSavedParty=Object.values(savedParties).some"), 'Completion must be recalculated from the saved party values after each save');

assert.ok(inbox.includes('!jurisdictionComplete||!involvedPartiesComplete'), 'Completed requires jurisdiction and at least one involved party');

assert.ok(inbox.includes("!jurisdictionChanged")&&!inbox.includes("!Object.values(jurisdictionDraft).some"), 'Jurisdiction can be saved partially or cleared entirely when changed');
// Inspect the actual jurisdiction editor, not the obsolete array of free-text inputs.
const jurisdictionPanel=inbox.slice(inbox.indexOf('data-testid="gate1-officer-jurisdiction-panel"'),inbox.indexOf('{canEditOfficerDecision&&revisionRequired'));
for(const marker of ['value={jurisdictionDraft.country','testId="gate1-jurisdiction-province"','testId="gate1-jurisdiction-regency"',"['district','specific_location']",'value={jurisdictionDraft[key]'])assert.ok(jurisdictionPanel.includes(marker),'Jurisdiction editor missing '+marker);
assert.ok(jurisdictionPanel.includes('options={provinceOptions()}')&&jurisdictionPanel.includes('options={regencyOptions(jurisdictionDraft.province)}'));
assert.ok(jurisdictionPanel.includes('changeProvince(old,v)')&&jurisdictionPanel.includes('changeRegency(old,v)')&&jurisdictionPanel.includes('disabled={!provinceReference}'));
assert.ok(jurisdictionPanel.includes('!jurisdictionChanged||jurisdictionReferenceInvalid'));
const referenceDropdown=read('OfficerReferenceDropdown.jsx');
assert.ok(referenceDropdown.includes('max-h-64 overflow-y-auto')&&referenceDropdown.includes('filterOptions(options,q)'));
assert.ok(referenceDropdown.includes('disabled={disabled}')&&referenceDropdown.includes('data-testid={testId}'));
assert.ok(inbox.includes("Pending — Review Details Incomplete"), 'Incomplete jurisdiction or involved parties must remain pending after save');
for(const marker of [
  'gate1-unified-officer-decision',
  'gate1-save-unified-officer-decision',
  'officerDecision(activeCampaignId,selectedId)',
  'saveOfficerDecision(activeCampaignId,detail.result_id',
  'NOT_RELEVANT',
  'UNABLE_TO_DETERMINE',
  'POTENTIAL_VIOLATION',
  "detail.can_review_information",
  "detail.can_correct_relevance",
  "QA only: saved decisions are audited",
  "gate1-officer-election-relevance",
  "gate1-officer-violation-assessment",
  "Select election relevance…",
  "Select violation assessment…",
  "Unable to Determine",
  "Completed — Ready for Command Centre",
  "Completed — Ready for Command Centre",
  "gate1-officer-decision-status-detail"
])assert.ok(inbox.includes(marker),`Unified officer decision UI missing ${marker}`);
assert.ok(!inbox.includes("Previously submitted"));
assert.ok(!inbox.includes("· v{officerDecision.decision_revision}"));
assert.ok(!inbox.includes('name="officer-election-relevance"'));
assert.ok(!inbox.includes('name="officer-violation-assessment"'));
console.log('PASS unified officer decision UI: dropdowns, conditional second decision, rationale and QA safeguards');

const qaRender=inbox.slice(inbox.indexOf('{detail&&<div className="space-y-3">'));
assert.ok(qaRender.includes('{!realQaSelected&&<Gate1OperationalRelevance'), 'Standalone relevance editor must not render for Campaign 9 QA');
assert.ok(!qaRender.includes('gate1-extended-assessment-details'), 'Remove original AI technical status panel from main review');
assert.ok(!qaRender.includes('gate1-source-evidence'), 'Remove duplicate source evidence panel from main review');
const values=read('Gate1OfficerValuesV1880.jsx');
assert.ok(!inbox.includes('gate1-qa-pilot-preflight'), 'QA pilot safeguards must not appear in regular Human Review');
assert.ok(!inbox.includes('Pilot safeguards & readiness'), 'Regular officers must not see pilot readiness controls');
assert.ok(!inbox.includes('Check staging pilot readiness'), 'Pilot readiness check must be removed from the officer interface');
assert.ok(!inbox.includes('async function checkPilotReadiness'), 'Pilot readiness action must not be wired into the officer interface');
const {canShowGate1PilotDiagnostics}=await import('../src/components/intel/gate1PilotDiagnosticsAccess.mjs');
const qaAdmin={status:'Active',role:'National Administrator',geographic_scope:'Nationwide',permissions:{administration:true,view_intelligence:true}};
assert.equal(canShowGate1PilotDiagnostics(qaAdmin,'1'),true);
for(const request of [null,undefined,'','0','true'])assert.equal(canShowGate1PilotDiagnostics(qaAdmin,request),false);
for(const denied of [null,undefined,{}, {...qaAdmin,status:'Inactive'}, {...qaAdmin,role:'Viewer'}, {...qaAdmin,role:'Officer'}, {...qaAdmin,geographic_scope:'Province'}, {...qaAdmin,permissions:{administration:false,view_intelligence:true}}, {...qaAdmin,permissions:{administration:true,view_intelligence:false}}])assert.equal(canShowGate1PilotDiagnostics(denied,'1'),false);
assert.ok(inbox.includes("campaignId!=='all'&&canShowGate1PilotDiagnostics(access,params.get('pilot_diagnostics'))&&<Gate1PilotDiagnostics key={String(access?.id)+':'+String(campaignId)}"),'Only the explicit, authorized QA view may mount campaign/account-scoped diagnostics');
const pilotDiagnostics=read('Gate1PilotDiagnostics.jsx');
assert.ok(pilotDiagnostics.includes('base44.inboxHumanReview.pilotReadiness(String(campaignId))')&&pilotDiagnostics.includes('if(active.current)setPilotStatus(result)'),'Preserve the existing read-only administrator diagnostics without stale campaign results');
console.log('PASS explicit administrator-only diagnostic opt-in, hidden from ordinary Human Review and unauthorized accounts');

assert.ok(inbox.includes("const realQaSelected="), 'Existing controlled QA campaign handling must remain intact');

assert.ok(inbox.includes('data-testid="gate1-officer-audit-history"'), 'Authorized officers must have a case audit history panel');
assert.ok(inbox.includes('{detail&&<section className="intel-card p-4 space-y-3" data-testid="gate1-officer-audit-history">'), 'Unified audit history must render for both QA and operational case details');
assert.ok(inbox.includes('base44.inboxHumanReview.caseAuditEvents(activeCampaignId,detail.result_id,auditPage)'), 'Officer audit history must use the scoped paginated audit endpoint');
assert.ok(inbox.includes("item.event_kind==='decision_revision'")&&inbox.includes('item.previous_decision'), 'Officer decision revisions must compare previous values');
assert.ok(inbox.includes('data-testid="gate1-officer-audit-event"'), 'Audit history must render readable timeline events');
assert.ok(inbox.includes("const formatCaseAuditValue="), 'Audit values must be normalized before display');
assert.ok(inbox.includes("labels[i]+': '+value[key]"), 'Jurisdiction JSON must be displayed as readable location labels');
assert.ok(inbox.includes("Previous value"), 'Audit corrections must label previous values clearly');
assert.ok(inbox.includes("Updated value"), 'Audit corrections must label updated values clearly');
assert.ok(inbox.includes("formatCaseAuditValue(before,field,language)"), 'Previous audit values must use the readable formatter');
assert.ok(inbox.includes("formatCaseAuditValue(after,field,language)"), 'Updated audit values must use the readable formatter');
assert.ok(inbox.includes('History is read-only and limited to records available to your account.'), 'Audit history must be read-only and access-scoped');
assert.ok(!values.includes('gate1-secondary-review'), 'No second-officer approval panel must be shown');
assert.ok(!values.includes('Independent review required'), 'Officer changes must not require independent approval');
assert.ok(!values.includes('awaiting independent review'), 'Saving must not imply a mandatory second review');
assert.ok(!values.includes("id:'actors',label:'Involved parties'"), 'Involved Parties must be removed from Additional Intelligence Details');
assert.ok(!values.includes('gate1-additional-intelligence-fields'), 'Additional Intelligence Details panel must be removed entirely');
assert.ok(!values.includes("Open additional intelligence fields"), 'Additional Intelligence Details toggle must not render');
assert.ok(!values.includes('gate1-source-evidence'), 'Source evidence must not be repeated in Additional Intelligence Details');
assert.ok(values.includes('data-testid="gate1-variable-audit-history"'), 'Value Changes & Audit History must remain available after removing Additional Intelligence Details');
assert.ok(values.includes("const auditValue="), 'Legacy audit values must be formatted instead of displaying serialized JSON');
assert.ok(values.includes("Previous value"), 'Legacy audit history must label previous values clearly');
assert.ok(values.includes("Updated value"), 'Legacy audit history must label updated values clearly');
assert.ok(!values.includes("Independent check"), 'Obsolete second-officer approval status must not appear in audit history');
assert.ok(!values.includes("These corrections are QA-only effective values"), 'Audit history should describe preserved source and AI data without QA-only wording');
assert.ok(inbox.includes('data-testid="gate1-save-unified-officer-decision"')&&inbox.includes("bg-[#801b24]")&&inbox.includes("text-white"), 'Submit Officer Decision must have filled primary colour');
assert.ok(!values.includes('gate1-page-draft-actions'), 'Remove page-level Save Draft and Save & Next footer');
assert.ok(values.includes('saveFullReview(campaignId,detail.result_id,{'), 'Each optional details panel must persist directly through the full-review API');
assert.ok(values.includes('onSave={stagePanel}')&&values.includes('saveLabel={savingDraft?T(\'Saving…\',\'Menyimpan…\'):T(\'Save changes\',\'Simpan perubahan\')}'), 'Panel save action must save directly and show progress');
assert.ok(values.includes('Changes saved successfully.'), 'Show a confirmation after panel save');
const essential=values.slice(values.indexOf('data-testid="gate1-essential-values"'),values.indexOf('data-testid="gate1-contextual-values"'));
assert.ok(!essential.includes("row('relevance')"), 'Legacy Election Relevance editor must not be repeated in optional details');
assert.ok(values.includes('gate1-potential-issue-cards'), 'Potential Election Issue must render structured signal cards');
for(const label of ['Potential signal','Issue category reference','Why it was flagged','Source excerpt','Time context','AI-generated preliminary signal. Verify it against the original evidence; it is not a legal finding.'])assert.ok(values.includes(label), 'Potential issue card missing '+label);
console.log('PASS DEV2-189.37: single relevance decision, collapsible optional details and filled submit button');

const unifiedQueue=read('InboxHumanReview.jsx');
assert.ok(unifiedQueue.includes("const focus='all';"), 'Human Review continues to load the complete eligible queue');
assert.ok(!unifiedQueue.includes('gate1-focus-attention')&&!unifiedQueue.includes('gate1-focus-all'), 'No separate priority filters are rendered');
assert.ok(!unifiedQueue.includes('attentionCount')&&!unifiedQueue.includes('noPriorityCount'), 'Priority summary counts are temporarily removed');
assert.ok(unifiedQueue.includes('data-testid="gate1-review-summary"'), 'Compact campaign review summary is rendered');
assert.ok(unifiedQueue.includes("T('Total cases','Total kasus')"), 'Summary shows total campaign cases');
assert.ok(unifiedQueue.includes("T('Completed','Selesai')"), 'Summary shows completed cases');
assert.ok(unifiedQueue.includes("T('Pending','Tertunda')"), 'Summary shows pending cases');
assert.ok(unifiedQueue.includes('grid items-center gap-4 lg:grid-cols-[minmax(220px,1fr)_minmax(0,3fr)]'), 'Campaign and summary share a vertically aligned responsive row');
const campaignToolbar=unifiedQueue.slice(unifiedQueue.indexOf('data-testid="gate1-campaign-toolbar"'),unifiedQueue.indexOf('data-testid="gate1-decision-status-filters"'));
assert.ok(campaignToolbar.includes('md:border-l md:border-slate-200 md:pl-5'), 'Summary uses a divider instead of a nested card');
assert.ok(!campaignToolbar.includes("T('All Human Review cases'"), 'Redundant summary footer is removed');
assert.ok(campaignToolbar.includes("T('Loading project totals…'"), 'Loading totals remain visible');
assert.ok(campaignToolbar.includes('value={campaignId}')&&campaignToolbar.includes('chooseCampaign(e.target.value)'), 'Campaign selector retains selected campaign binding');
assert.ok(!campaignToolbar.includes("campaigns.find(item=>String(item.id)===String(campaignId))?.name"), 'Selected campaign name is not duplicated in the summary');
assert.ok(campaignToolbar.includes('displayCount(decisionStatusCounts.all)')&&campaignToolbar.includes('displayCount(decisionStatusCounts.pending)')&&campaignToolbar.includes('decisionStatusCounts.completed_non_violation||0')&&campaignToolbar.includes('decisionStatusCounts.completed_violation||0')&&campaignToolbar.includes('decisionStatusCounts.completed_not_relevant||0'), 'Summary retains all population count calculations');
assert.ok(!unifiedQueue.includes('gate1-advanced-filters'), 'More filters and QA statistics panel is removed');
assert.ok(!unifiedQueue.includes('const priority=Number(Boolean(b.requires_human_attention))'), 'Queue no longer prioritizes records using the temporary attention classification');
assert.ok(!unifiedQueue.includes("T('Needs Attention','Perlu Perhatian')"), 'Needs Attention labels are temporarily removed');
assert.ok(!unifiedQueue.includes("T('No Priority Exception','Tidak Ada Pengecualian Prioritas')"), 'No Priority Exception labels are temporarily removed');
assert.ok(unifiedQueue.includes("return queueSort==='newest'?bd-ad:ad-bd;"), 'Queue retains its normal date sorting');
assert.ok(unifiedQueue.includes("completed_not_relevant"), 'Not Relevant has its own completed category');
assert.ok(unifiedQueue.includes("completed_non_violation"), 'Non-Violation has its own completed category');
assert.ok(unifiedQueue.includes("completed_violation"), 'Violation has its own completed category');
assert.ok(unifiedQueue.includes("decisionFilter"), 'Officer decision status filter state exists');
assert.ok(unifiedQueue.includes("T('Unreviewed','Belum Ditinjau')"), 'Unreviewed filter label exists');
assert.ok(unifiedQueue.includes("['completed_non_violation',T('Non-Violation','Bukan Pelanggaran')]")&&!unifiedQueue.includes("['completed_non_violation',T('Completed — Non-Violation','Selesai — Bukan Pelanggaran')]"), 'Non-Violation filter label omits redundant completion prefix');
assert.ok(unifiedQueue.includes("['completed_violation',T('Violation','Pelanggaran')]")&&!unifiedQueue.includes("['completed_violation',T('Completed — Violation','Selesai — Pelanggaran')]"), 'Violation filter label omits redundant completion prefix');
assert.ok(unifiedQueue.includes("['completed_not_relevant',T('Not Relevant','Tidak Relevan')]")&&!unifiedQueue.includes("['completed_not_relevant',T('Completed — Not Relevant','Selesai — Tidak Relevan')]"), 'Not Relevant filter label omits redundant completion prefix');
assert.ok(unifiedQueue.includes("T('Pending','Tertunda')"), 'Pending filter label exists');
assert.ok(unifiedQueue.includes("sample?.decision_status_counts?.is_population_total"), 'Counts come from the full authorized Human Review population');
assert.ok(!unifiedQueue.includes("const decisionStatusCounts=loaded.reduce"), 'Pagination must not determine totals');
assert.ok(unifiedQueue.includes("decisionStatusFilterOptions.map(([value,label])=>"), 'Filter labels are separate from counts');
assert.ok(unifiedQueue.includes("displayCount(decisionStatusCounts[value])"), 'Filter count is rendered directly from population counts');
assert.ok(unifiedQueue.includes('data-i18n-exempt="" data-testid='), 'React-owned numeric counts are excluded from global localization');
assert.ok(unifiedQueue.includes("decisionStatus:decisionFilter"), 'Status filter is applied by the backend');
assert.ok(unifiedQueue.includes("displayCount(decisionStatusCounts.all)"), 'Summary uses population total');
assert.ok(unifiedQueue.includes("decisionStatusOrder"), 'Queue sorts in the agreed decision-status order');
assert.ok(unifiedQueue.includes("data-testid=\"gate1-decision-status-filters\""), 'Decision status filters are rendered');
assert.ok(unifiedQueue.includes("if(hasDecision&&!item.officer_decision_current)return 'pending'"), 'Stale saved officer decisions must be Pending, not Unreviewed');
assert.ok(unifiedQueue.includes("officerDecision?.decision_current?officerDecision.decision:null"), 'Case Overview must only treat a current source-bound officer decision as completed');
assert.ok(unifiedQueue.includes("savedOfficerDecisionStale"), 'Case Overview must surface stale officer decisions as pending revalidation');
assert.ok(inbox.includes('decisionStatusCounts.unable_to_determine')&&inbox.includes('jurisdictionComplete!==involvedPartiesComplete'));
assert.ok(inbox.includes('item.operational_completeness?.complete'));
console.log('PASS DEV2 decision status queue: unreviewed, completed, pending and unable-to-determine filters');
const {fetchReviewPage,reviewPageRange}=await import('../src/components/intel/reviewQueuePagination.mjs');
const fixture=Array.from({length:227},(_,i)=>({result_id:i+1}));
const request=async(cursor,size)=>{
  const start=Number(cursor||0),items=fixture.slice(start,start+size),end=start+items.length;
  return {items,next_cursor:end<fixture.length?String(end):null,has_more:end<fixture.length,decision_status_counts:{all:227,is_population_total:true}};
};
const first=await fetchReviewPage(request);
assert.equal(first.items.length,10);
assert.deepEqual(reviewPageRange(0,first.items.length,227),{first:1,last:10,total:227});
const second=await fetchReviewPage(request,first.next_cursor);
assert.deepEqual(second.items.map(x=>x.result_id),[11,12,13,14,15,16,17,18,19,20]);
assert.deepEqual(reviewPageRange(10,second.items.length,227),{first:11,last:20,total:227});
const previous=await fetchReviewPage(request,null);
assert.deepEqual(previous.items,first.items);
const last=await fetchReviewPage(request,'220');
assert.equal(last.items.length,7);
assert.equal(last.has_more,false);
assert.deepEqual(reviewPageRange(220,7,227),{first:221,last:227,total:227});
assert.deepEqual(reviewPageRange(0,0,0),{first:0,last:0,total:0});
const sparse=await fetchReviewPage(async(cursor,size)=>cursor===null?{items:[],next_cursor:'2000',has_more:true}:{items:fixture.slice(0,size),next_cursor:null,has_more:false});
assert.equal(sparse.items.length,10);
assert.equal(await fetchReviewPage(request,null,()=>false),null);
assert.ok(unifiedQueue.includes('gate1-page-prev')&&unifiedQueue.includes('gate1-page-next')&&!unifiedQueue.includes('gate1-load-more'));
console.log('PASS DEV2 ten-case pagination, ranges, previous/next cursors, last page and sparse scan continuation');


assert.ok(unifiedQueue.includes('gate1-revision-justification')&&unifiedQueue.includes('revisionBlocked'), 'Revision reason and duplicate guard must be wired');
assert.ok(unifiedQueue.includes('revision_justification:revisionRequired?revisionJustification.trim()'), 'Revision justification must reach backend');
console.log('PASS DEV2 revision justification and no-change guard wiring');

assert.ok(inbox.includes('gate1-audit-pagination')&&inbox.includes('setAuditPage(1)'), 'Audit pagination must reset for each case');

assert.ok(inbox.includes('compare(previousValue,updatedValue,correctionField)'), 'Information changes must pass both values to the readable comparison');
assert.ok(inbox.includes('compare(previous[key],payload[key],key)'), 'Decision revisions must pass both values to the readable comparison');

assert.ok(inbox.includes('showLegacyAudit={false}')&&values.includes('{showLegacyAudit&&<details'), 'Unified Human Review must suppress duplicate legacy history');
assert.ok(inbox.includes('gate1-grouped-audit-fields')&&inbox.includes('compare(x.previous,x.value,x.field)')&&inbox.includes('x.field_reason'), 'Grouped QA corrections must retain field comparisons and officer notes in unified history');

assert.ok(!inbox.includes("caseAuditHistoryLoading?T('Refreshing…'"), 'Audit history must not show a manual refresh button');
assert.ok(!inbox.includes("{caseAuditHistory.total} {T('events','aktivitas')}</span>\n              </summary>"), 'Audit accordion header must not show redundant event count');

for(const marker of ['gate1-officer-election-relevance','gate1-officer-violation-assessment','gate1-officer-additional-information','gate1-revision-justification'])assert.ok(inbox.includes('data-testid="'+marker+'" disabled={!canEditOfficerDecision}'), 'Read-only decision controls must be disabled: '+marker);
const basisControl=inbox.split('<OfficerReferenceDropdown testId="gate1-officer-correction-basis"')[1]?.split('/>')[0]||'';
assert.ok(basisControl.includes('disabled={!canEditOfficerDecision}')&&basisControl.includes('options={correctionBasisOptions}')&&basisControl.includes('onChange={setCorrectionBasis}'),'Correction Basis must retain permissions and use the new category dropdown');

// Counts are requested once per initial snapshot, never on continuation or page navigation.
const countFlags=[];
const sparseCounts=await fetchReviewPage(async(cursor,size,includeCounts)=>{
  countFlags.push(includeCounts);
  return cursor===null?{items:[],next_cursor:'2000',has_more:true,decision_status_counts:{all:227,is_population_total:true}}:{items:fixture.slice(0,size),next_cursor:null,has_more:false};
});
assert.deepEqual(countFlags,[true,false]);
assert.equal(sparseCounts.decision_status_counts.all,227);
countFlags.length=0;
await fetchReviewPage(async(cursor,size,includeCounts)=>{countFlags.push(includeCounts);return {items:fixture.slice(0,size),has_more:false};},null,()=>true,false);
assert.deepEqual(countFlags,[false]);

assert.ok(inbox.includes("reusable?entry.promise:base44.inboxHumanReview.fullReview"), 'Original metadata shares the current full review request');
assert.ok(inbox.includes("entry.digest===detail.source_integrity_digest")&&inbox.includes("if(isCurrent())setSourceMetadata(result)"), 'Metadata reuse must be scoped to current source and integrity');

assert.ok(!inbox.includes('<AssessmentReviewProjection record={item} language={language} compact/>'), 'Queue cards omit detailed assessment projection');
assert.ok(inbox.includes('queueRelevance(item.relevance)')&&inbox.includes('queueDate(item.published_at)'),'Queue cards use concise relevance and publication date');
assert.ok(inbox.includes('record={detail} language={language} humanReview'),'Detailed assessment remains available inside selected case');

const refs=await import('../src/components/intel/officerDecisionReferences.mjs');
assert.equal(refs.PROVINCES.length,38);
assert.equal(refs.PROVINCES.flatMap(p=>p.regencies).length,514);
assert.equal(new Set(refs.PROVINCES.flatMap(p=>p.regencies.map(r=>r.code))).size,514);
assert.deepEqual(refs.PROVINCES.map(p=>p.regencies.length),[23,33,19,12,11,17,10,15,7,7,6,27,35,5,38,8,9,10,22,14,14,13,10,5,15,13,24,17,6,6,11,10,9,7,4,8,8,6]);
assert.equal(refs.CORRECTION_BASES.length,25);
assert.equal(refs.regencyOptions('Jawa Barat').length,27);
assert.equal(refs.regencyOptions('Bali').length,9);
assert.equal(refs.filterOptions(refs.provinceOptions(),'West Java')[0].value,'Jawa Barat');
assert.equal(refs.filterOptions(refs.provinceOptions(),'32')[0].value,'Jawa Barat');
assert.equal(refs.filterOptions(refs.regencyOptions('Jawa Barat'),'Bogor').length,2);
assert.deepEqual(refs.changeProvince({country:'Indonesia',province:'Jawa Barat',city:'Kota Bogor',district:'X',specific_location:'Y'},'Bali'),{country:'Indonesia',province:'Bali',city:'',district:'',specific_location:''});
console.log('PASS 38 provinces, 514 unique regency/city codes, 25 decision categories and dependent selection');

for(const p of refs.PROVINCES){
 const option=refs.provinceOptions().find(o=>o.value===p.name);
 assert.equal(option.label,p.name);
 assert.equal(refs.selectedOptionLabel(refs.provinceOptions(),p.name,'Select province'),p.name);
 for(const r of p.regencies){
   const choices=refs.regencyOptions(p.name);
   assert.equal(choices.find(o=>o.value===r.name).label,r.name);
   assert.equal(refs.selectedOptionLabel(choices,r.name,'Select regency'),r.name);
   assert.ok(refs.filterOptions(choices,r.code).some(o=>o.value===r.name));
 }
}
for(const language of ['id','en'])for(const [value,id,en] of refs.CORRECTION_BASES)
 assert.equal(refs.selectedOptionLabel(refs.basisOptions(language),value,'Select basis'),language==='id'?id:en);
assert.equal(refs.selectedOptionLabel(refs.provinceOptions(),'','Select province'),'Select province');
assert.equal(refs.selectedOptionLabel(refs.provinceOptions(),'Previously saved value','Select province'),'Previously saved value');
assert.ok(referenceDropdown.includes('data-i18n-exempt="true"')&&referenceDropdown.includes('selectedOptionLabel(options,value,placeholder)')&&referenceDropdown.includes('{selectedText}'));
console.log('PASS selected option display, name-only jurisdiction labels and retained code search');
