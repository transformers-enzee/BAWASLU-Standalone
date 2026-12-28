import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {CASE_LANES,CASE_STAGES,STAGE_ACTIONS,caseLanes,caseBadge,canCoordinate,makeDeskHandoff,exactOriginMatch,eligibleOfficers,wibDay,priorityOrigin,assignmentOfficers,assignmentPayload,caseReference,priorityReference,caseDropIntent,caseDropTargets} from '../src/lib/caseDesk.mjs';
assert.equal(CASE_LANES.length,4);
assert.deepEqual(caseLanes(true)[0],['DRAFT',['DRAFT','ASSIGNED']]);
assert.equal(caseLanes(false)[0][0],'ASSIGNED');
assert.equal(caseBadge({stage:'DRAFT'},true)[0],'Incomplete');
assert.equal(caseBadge({stage:'DRAFT',returned:{}},true)[2],'amber');
assert.equal(caseBadge({stage:'REVISION'},false)[2],'red');
assert.equal(caseBadge({stage:'SUBMITTED'},true)[0],'Approval required');
assert.equal(caseBadge({stage:'SUBMITTED'},false)[0],'Pending approval');
assert.deepEqual(STAGE_ACTIONS.SUBMITTED,[['RESOLVED','APPROVE'],['REVISION','REVISION']]);
assert.ok(canCoordinate({role:'National Administrator',permissions:{add_intelligence:true,human_validation:true}}));
assert.ok(!canCoordinate({role:'National Analyst',permissions:{add_intelligence:true,human_validation:true}}));
assert.deepEqual(new Set(CASE_LANES.flatMap(([,s])=>s)),new Set(Object.keys(CASE_STAGES)));
assert.deepEqual(STAGE_ACTIONS.APPROVED,[['RESOLVED','RESOLVE']]);
assert.deepEqual(STAGE_ACTIONS.RESOLVED,[['ASSIGNED','REOPEN']]);
assert.ok(!Object.values(STAGE_ACTIONS).flat(2).includes('ESCALATE'));
assert.equal(wibDay(new Date('2026-12-21T17:30:00Z')),'2026-12-22');
assert.equal(caseReference({id:7,created_at:'2026-12-23T23:00:00'}),'CM-2026-007');
assert.equal(caseReference({id:12,created_at:'2026-12-31T18:00:00Z'}),'CM-2027-012');
assert.equal(caseReference(null),'');
assert.equal(priorityReference('reputation',4),'BI-005');
assert.equal(priorityReference('electoral',0),'EI-001');
assert.equal(priorityReference('candidate',1,'priority-2'),'CI-002');
assert.equal(priorityReference('reputation',0,'BI-005'),'BI-005');
const card={title:{en:'Source-backed issue',id:'Sinyal'},evidence_ids:['90:11','90:12'],actions:[{en:'Review source',id:'Tinjau sumber'}]};
const d=makeDeskHandoff({domain:'reputation',accessId:'1',card,index:0,signature:'a'.repeat(64),selection:{date_from:'2026-12-01'},rows:[{campaign_id:'90',result_id:'11',province:'Riau'}],language:'id'});
assert.equal(d.title,'Sinyal');assert.deepEqual(d.actions,['Tinjau sumber']);assert.equal(d.sources[0].key,'90:11');assert.equal(d.origin.date_from,'2026-12-01');
assert.equal(exactOriginMatch({domain:'reputation',title_en:card.title.en,evidence_ids:['90:12','90:11']},'reputation',card),true);
assert.equal(exactOriginMatch({domain:'electoral',title_en:card.title.en,evidence_ids:card.evidence_ids},'reputation',card),false);
assert.equal(exactOriginMatch({domain:'reputation',title_en:card.title.en,evidence_ids:['90:11']},'reputation',card),false);
assert.equal(eligibleOfficers({officers:[{id:1,province:'Riau',scope:'PROVINCE',can_receive:true},{id:2,province:'Bali',scope:'PROVINCE',can_receive:true},{id:3,province:'Riau',scope:'PROVINCE',can_approve:true}]},'PROVINCE','Riau').length,1);
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const nav=read('../src/components/intel/AccessNavigation.jsx').split('const operations=[')[1].split('];')[0];
assert.ok(nav.indexOf("'/case-management'")>nav.indexOf("'/inbox?gate1=1'"));
assert.ok(read('../src/App.jsx').includes('path="/case-management" element={<CaseManagement/>}'));
for(const p of ['WorkspaceSamplePages','BawasluIntelligencePage']){
 const page=read('../src/pages/'+p+'.jsx');
 assert.ok(page.includes('signature={ai?.signature} selection={scopedParams}'));
 assert.ok(!page.includes('caseDeskDraft:'));
}
const panel=read('../src/components/intel/IntelligenceAssignmentPanel.jsx');
assert.ok(panel.includes("caseDeskRequest('/desk/prepare-preview','POST'")&&panel.includes("caseDeskRequest('/desk/cases','POST'"));
assert.ok(panel.includes('Draft saved')&&panel.includes('Assignment sent to assigned officer')&&panel.includes('Assignment already exists')&&panel.includes('Go to Case Management')&&panel.includes('Stay here'));
assert.ok(panel.indexOf('const res=await caseDeskRequest')<panel.indexOf('setSuccess({caseId:res.case_id'));
assert.ok(panel.includes("to={'/case-management?case_id='+success.caseId}"));
const candidates=read('../src/components/intel/CandidateIntelligenceLandscape.jsx');
assert.ok(candidates.includes('openAssignment(item)')&&candidates.includes('IntelligenceAssignmentPanel target={assignmentTarget}')&&!candidates.includes('caseDeskDraft:'));
const origin=priorityOrigin('reputation','a'.repeat(64),0,{date_from:'2026-12-01',region:'Riau'});
const preview={options:{user_scope:'NATIONAL',officers:[{id:4,scope:'NATIONAL',can_receive:true},{id:5,scope:'PROVINCE',province:'Riau',can_receive:true},{id:6,scope:'PROVINCE',province:'Bali',can_receive:true},{id:7,scope:'NATIONAL',can_approve:true}]},sources:[{key:'90:11',verified_province:'Riau'}]};
const values={title:'  Test  ',department:'Pengawasan',assignee_id:5,due_date:'2026-12-26',priority:'Urgent'};
assert.deepEqual(assignmentOfficers(preview.options,preview.sources).map(x=>x.id),[4,5]);
assert.deepEqual(assignmentPayload(origin,preview,values,true),{origin,evidence_keys:['90:11'],title:'Test',objective:'',department:'Pengawasan',assignee_id:5,due_date:'2026-12-26',priority:'Urgent',target_scope:'PROVINCE',target_province:'Riau',send:true});
assert.equal(assignmentPayload(origin,preview,{...values,assignee_id:null},false).target_scope,'NATIONAL');
assert.equal(assignmentPayload(origin,preview,{...values,assignee_id:null},false).send,false);
assert.equal(assignmentPayload(origin,preview,{...values,objective:'  Note  '},true).objective,'Note');
assert.deepEqual(assignmentOfficers(preview.options,[]),[]);
assert.throws(()=>assignmentPayload(origin,{...preview,sources:[],blocked_reason:'NO_AUTHORIZED_EVIDENCE'},values,false));
assert.ok(panel.includes('className="ia-drawer"')&&panel.includes('Assignment draft')&&panel.includes('Additional instructions (optional)')&&panel.includes('Recommended actions')&&panel.includes('Select unit first'));
assert.ok(panel.includes("T('New draft','Draf baru')")&&panel.includes('DraftReference')&&panel.includes('DraftSourceCard'));
assert.ok(read('../src/pages/CaseManagement.jsx').includes('DraftReference reference={idLabel(c)}'));
assert.ok(panel.includes('NO_SCOPED_EVIDENCE')&&panel.includes('!canPersist||busy')&&panel.includes('className="ia-fields"'));
const pendingPreview={...preview,blocked_reason:null,sources:[{key:'90:11',verified_province:'',review_required:true}]};
assert.deepEqual(assignmentOfficers(pendingPreview.options,pendingPreview.sources).map(x=>x.id),[4]);
assert.equal(assignmentPayload(origin,pendingPreview,{...values,assignee_id:4},true).send,true);
assert.equal(assignmentPayload(origin,pendingPreview,{...values,assignee_id:null},false).send,false);
assert.throws(()=>assignmentPayload(origin,pendingPreview,values,true));
assert.ok(panel.includes('You can still save or send this assignment for verification.')&&!panel.includes('Complete Human Review before saving or sending'));
assert.throws(()=>assignmentPayload(origin,preview,{...values,assignee_id:6},true));
assert.deepEqual(assignmentOfficers(preview.options,[...preview.sources,{key:'90:12',verified_province:'Bali'}]).map(x=>x.id),[4]);
assert.ok(read('../src/components/intel/ElectoralGeneratedPriority.jsx').includes("caseDeskRequest('/desk/links'"));
assert.ok(read('../src/components/intel/CandidateIntelligenceLandscape.jsx').includes("domain:'candidate'"));
console.log('PASS Kanban lanes, allowed transitions, WIB, assignment handoff, exact source linkage, scope filters and menu route');

// The approved layout has a board pane and an independent details pane at
// page level; the header and filters must be inside the board pane.
const layoutPage=read('../src/pages/CaseManagement.jsx');
const layoutCss=read('../src/pages/case-management.css');
const root=layoutPage.slice(layoutPage.indexOf("return <main className={'cm-page '"));
assert.ok(root.includes('className="cm-board-space"'));
assert.ok(root.indexOf('className="cm-board-space"')<root.indexOf('className="cm-header cm-banner"'));
assert.ok(root.indexOf('className="cm-toolbar"')<root.indexOf('</section>\n {selected&&<aside className="cm-inline-drawer"'));
assert.ok(root.includes("aria-pressed={view==='board'}")&&root.includes("aria-pressed={view==='list'}")&&root.includes('<CaseList rows={rows}'));
assert.ok(root.includes('value={laneFilter}')&&layoutPage.includes("laneFilter==='all'||lanes.find"));
assert.ok(!root.includes('cm-board-layout'));
assert.ok(layoutCss.includes('.cm-page.has-detail{grid-template-columns:minmax(0,1fr) minmax(510px,41vw)}'));
assert.ok(layoutCss.includes('grid-template-columns:repeat(4,minmax(218px,1fr))')&&layoutCss.includes('.cm-lane-cards'));
assert.ok(layoutCss.includes('#workspace-main-content:has(>.cm-page)'));
assert.ok(root.includes('detail?.managed&&options')&&root.includes('<LegacyCaseDetail'));
console.log('PASS full-width board, page-level split details, role-specific stage filter and board/list layout');

// Catalog displays all three independent groups, including review-required
// cards; selecting Prepare only mounts the shared read-only assignment drawer.
const picker=layoutPage.slice(layoutPage.indexOf('function PreparePicker('),layoutPage.indexOf('function CaseList('));
assert.ok(picker.includes('for(const [domain] of DOMAINS)')&&picker.includes('DOMAINS.map'));
assert.ok(picker.includes('cm-prepare-group')&&picker.includes('cm-prepare-row')&&picker.includes('Human Review incomplete'));
assert.ok(picker.includes("'/desk/priorities/'+domain")&&!picker.includes("'/desk/cases'"));
assert.ok(picker.includes('No saved Priority Actions')&&picker.includes('Saved intelligence needs to be refreshed'));
assert.ok(!picker.includes('cm-source-tabs')&&!picker.includes('default reporting period'));
const prepareFlow=layoutPage.slice(layoutPage.indexOf('const prepare=useCallback('),layoutPage.indexOf('const handoffRef='));
assert.ok(prepareFlow.includes('setAssignmentTarget(')&&!prepareFlow.includes("'/desk/cases'"));
assert.ok(layoutPage.includes('<IntelligenceAssignmentPanel target={assignmentTarget}')&&panel.includes('fromCaseManagement')&&panel.includes('onViewCase(success.caseId)'));
console.log('PASS grouped priority catalog, review-required preview, deferred assignment creation and board return');

// One shared role-aware, server-backed notification button must be inside the
// board's priority filter group, not the global nav or another workflow.
const noticeComponent=read('../src/components/intel/CaseNotifications.jsx');
const priorityControls=root.slice(root.indexOf('className="cm-priority-tools"'),root.indexOf('</div>\n   </div>',root.indexOf('className="cm-priority-tools"')));
assert.ok(priorityControls.indexOf('All priorities')>=0&&priorityControls.indexOf('<CaseNotifications')>priorityControls.indexOf('All priorities'));
assert.ok(noticeComponent.includes("'/desk/notifications'")&&noticeComponent.includes("'/desk/notifications/read','POST'"));
assert.ok(noticeComponent.includes('30000')&&noticeComponent.includes('document.hidden'));
assert.ok(noticeComponent.includes('onOpenCase(n.case_id)')&&noticeComponent.includes('Mark all as read'));
assert.ok(noticeComponent.includes('data-testid="notification-unread-count"')&&noticeComponent.includes("unread>0&&"));
assert.ok(layoutCss.includes('.cm-notification-count{position:absolute;top:-5px;right:-5px')&&layoutCss.includes('.cm-priority-tools{display:flex'));
assert.ok(noticeComponent.includes('REPORT_RESUBMITTED')&&noticeComponent.includes('ASSIGNMENT_RETURNED')&&noticeComponent.includes('REVISION_REQUIRED')&&noticeComponent.includes('INFORMATION_REQUESTED'));
assert.ok(!noticeComponent.includes('localStorage')&&!noticeComponent.includes('sessionStorage'));
console.log('PASS notification placement, server-backed read receipts, role events and refresh contract');

// Drag and drop is strictly adjacent and role-specific; it only opens a
// fresh authorized case and existing confirmation form, never mutates it.
const dragRow=(stage,permissions,extra={})=>({managed:true,stage,permissions,checklist_done:2,checklist_total:2,...extra});
const coord={coordinator:true,send:true,reviewer:true,resolve:true,reopen:true};
const worker={worker:true,accept:true};
const expectedCC={DRAFT:{INVESTIGATING:'DRAFT'},SUBMITTED:{INVESTIGATING:'REVISION',RESOLVED:'APPROVE'},APPROVED:{RESOLVED:'RESOLVE'}};
const expectedAO={ASSIGNED:{INVESTIGATING:'ACCEPT'},INVESTIGATING:{SUBMITTED:'REPORT'},REVISION:{SUBMITTED:'REPORT'},INFORMATION:{SUBMITTED:'RESPOND'}};
for(const [isCC,permissions,allowed] of [[true,coord,expectedCC],[false,worker,expectedAO]]){
 for(const stage of Object.keys(CASE_STAGES)){
  const c=dragRow(stage,permissions);
  for(const [lane] of caseLanes(isCC)){
   assert.equal(caseDropIntent(c,isCC,lane),allowed[stage]?.[lane]||null,stage+' → '+lane+' (CC='+isCC+')');
   assert.equal(caseDropIntent({...c,managed:false},isCC,lane),null);
   assert.equal(caseDropIntent({...c,permissions:{}},isCC,lane),null);
  }
  assert.deepEqual(new Set(caseDropTargets(c,isCC)),new Set(Object.keys(allowed[stage]||{})));
 }
}
assert.equal(caseDropIntent(dragRow('INVESTIGATING',worker,{checklist_done:1}),false,'SUBMITTED'),'CHECKLIST');
assert.equal(caseDropIntent(dragRow('REVISION',worker,{checklist_done:0}),false,'SUBMITTED'),'CHECKLIST');
assert.equal(caseDropIntent(dragRow('INVESTIGATING',worker,{checklist_done:undefined,checklist_total:undefined}),false,'SUBMITTED'),'CHECKLIST');
assert.equal(caseDropIntent(dragRow('DRAFT',coord,{returned:{reason:'Return'}}),true,'INVESTIGATING'),'DRAFT');
const dropHandler=layoutPage.slice(layoutPage.indexOf('const dropCase='),layoutPage.indexOf('useEffect(()=>{if(dropGuide'));
assert.ok(dropHandler.includes('openCase(c.id,{dropLane:lane,sourceStage:c.stage,coordinator:cc})')&&!dropHandler.includes('POST')&&!dropHandler.includes('setData'));
assert.ok(layoutPage.includes('d.case.stage===pending.sourceStage')&&layoutPage.includes('permissions:d.permissions')&&layoutPage.includes("setDropGuide('STALE')"));
assert.ok(layoutPage.includes('setForm({action:intent,inline:true})')&&layoutPage.includes('form?.inline&&detail?.managed')&&layoutPage.includes('form&&!form.inline&&detail?.managed'));
assert.ok(layoutPage.includes('data-cm-checklist')&&layoutPage.includes('data-case-lane={lane}')&&layoutPage.includes('onDragStart={beginDrag}'));
assert.ok(layoutCss.includes('.cm-lane.cm-drop-eligible')&&layoutCss.includes('.cm-lane.cm-drop-over')&&layoutCss.includes('.cm-lane.cm-drop-unavailable'));
console.log('PASS role-scoped adjacent drag intents, legacy denial, checklist gating, fresh-state validation, no write on drop and inline form reuse');
