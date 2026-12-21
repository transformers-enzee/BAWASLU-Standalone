import {test,expect} from '@playwright/test';
const fixture='/e2e/dania-knowledge-fixture.html';
test('D3.2 upload, pending status, indexed search and disabled assistant',async({page})=>{
 let uploaded=false;let calls=[];
 const doc={id:'d1',version_id:'v1',title:'Synthetic regulation',issuer:'Synthetic office',document_type:'REGULATION',version_label:'v1',scope:'NATIONAL',pages:2,readable_pages:2,indexed_chunks:2,review_status:'PENDING_REVIEW',ai_processing_allowed:false,filename:'synthetic.pdf'};
 await page.route('**/api/**',route=>{
  const url=new URL(route.request().url());calls.push(url.pathname);
  if(url.pathname==='/api/dania-knowledge/documents')return route.fulfill({json:{documents:uploaded?[doc]:[],can_upload:true,upload_scope:'NATIONAL',has_more:false,assistant_ready:false}});
  if(url.pathname==='/api/dania-knowledge/upload'){uploaded=true;return route.fulfill({status:201,json:{indexed_chunks:2,review_status:'PENDING_REVIEW'}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await expect(page.getByRole('button',{name:/BAWASLU Knowledge Assistant/})).toHaveCount(0);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await expect(page.getByLabel('Document title')).toBeHidden();
 await page.getByLabel('Choose File').setInputFiles({name:'synthetic.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic browser fixture')});
 await expect(page.getByLabel('Choose Category')).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Upload',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Upload',exact:true}).click();
 await expect(page.getByText('PENDING REVIEW · AI processing not allowed')).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await page.getByLabel('Search documents').fill('uniquekeyword');
 await page.getByRole('button',{name:'Search',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Synthetic regulation'})).toBeVisible();
 expect(calls.every(p=>p.startsWith('/api/dania-knowledge/'))).toBeTruthy();
 await page.screenshot({path:'dania-test-results/knowledge-desktop.png',fullPage:true});
});
test('library document metadata is collapsed by default and expands independently',async({page})=>{
 const base={id:'metadata-1',version_id:'metadata-v1',title:'Metadata document',filename:'metadata.docx',document_type:'GUIDANCE',issuer:'Synthetic office',scope:'NATIONAL',version_label:'v1',file_format:'DOCX',indexed_chunks:17,classification:'INTERNAL',storage_backend:'DATABASE',uploaded_at:'2026-12-10T00:00:00Z',reviewed_at:'2026-12-11T00:00:00Z',reviewed_by:1,review_status:'APPROVED',ai_processing_allowed:true,is_owner:true,access_paths:['OWNER']};
 const assigned={...base,id:'metadata-2',version_id:'metadata-v2',title:'Assigned metadata document',is_owner:false,owner_user_id:22,access_paths:['USER']};
 await page.route('**/api/dania-knowledge/**',route=>{
  if(new URL(route.request().url()).pathname.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  return route.fulfill({json:{documents:[base,assigned],private_mode:true,reviewer_workflow:true,has_more:false}});
 });
 await page.goto(fixture);
 const owned=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Metadata document',exact:true})});
 const other=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Assigned metadata document',exact:true})});
 const details=owned.getByTestId('dk-document-details');
 const summary=details.getByText('Document details',{exact:true});
 await expect(owned.getByText('Owned By: You',{exact:true})).toBeVisible();
 // AI-derived category labels are intentionally absent from Relevant Documents.
 await expect(owned.getByLabel('Document category',{exact:true})).toContainText('Guidelines & Technical Manuals');
 await expect(other.getByText('Owned By: Account 22',{exact:true})).toBeVisible();
 await expect(owned.getByText('APPROVED · AI processing allowed',{exact:true})).toBeVisible();
 await expect(owned.getByRole('button',{name:'Download Metadata document'})).toBeVisible();
 await expect(owned.getByRole('button',{name:'Audit history'})).toBeVisible();
 await expect(summary).toBeVisible();
 await expect(details.getByText('Document Name: metadata.docx',{exact:true})).toBeHidden();
 await expect(details.getByText('Access via: Original owner',{exact:true})).toBeHidden();
 await summary.click();
 await expect(details.getByText('Document Name: metadata.docx',{exact:true})).toBeVisible();
 await expect(details.getByText('Uploaded Date: 2026-12-10',{exact:true})).toBeVisible();
 await expect(details.getByText('Document ID: metadata-1',{exact:true})).toBeVisible();
 await expect(details.getByText(/17 indexed passages/)).toBeVisible();
 await expect(details.getByText('Private DANIA database',{exact:true})).toBeVisible();
 await expect(details.getByText('Classification: INTERNAL',{exact:true})).toBeVisible();
 await expect(details.getByText(/Reviewed: 2026-12-11/)).toBeVisible();
 await expect(other.getByTestId('dk-document-details').getByText('Document Name: metadata.docx',{exact:true})).toBeHidden();
 await summary.click();
 await expect(details.getByText('Document Name: metadata.docx',{exact:true})).toBeHidden();
 await page.setViewportSize({width:390,height:844});
 await summary.focus();
 await summary.press('Enter');
 await expect(details.getByText('Document ID: metadata-1',{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 await summary.press('Enter');
 await expect(details.getByText('Document ID: metadata-1',{exact:true})).toBeHidden();
});
test('read-only officer sees no upload and mobile remains readable',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.route('**/api/dania-knowledge/documents*',route=>route.fulfill({json:{documents:[],can_upload:false,assistant_ready:false,has_more:false}}));
 await page.goto(fixture);
 await expect(page.getByText('No accessible matching documents.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Upload document',exact:true})).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 await page.screenshot({path:'dania-test-results/knowledge-mobile.png',fullPage:true});
});


test('normal private repository shows pending approval and no review controls',async({page})=>{
 const record={id:'p',version_id:'v',title:'Private PDF',filename:'private.pdf',issuer:'Synthetic',document_type:'OTHER',version_label:'v1',scope:'NATIONAL',classification:'INTERNAL',pages:1,readable_pages:1,indexed_chunks:1,review_status:'PENDING_REVIEW',ai_processing_allowed:false,can_review:false};
 await page.route('**/api/dania-knowledge/documents*',route=>route.fulfill({json:{documents:[record],private_mode:true,reviewer_workflow:true,can_upload:true,has_more:false}}));
 await page.goto(fixture);
 await expect(page.getByText('PENDING REVIEW · AI processing not allowed')).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
});

test('reviewer uses existing session, preview and approval',async({page})=>{
 let approved=false;const doc={version_id:'review-1',title:'Synthetic review PDF',filename:'review.pdf',uploaded_at:'2026-12-04T00:00:00Z',classification:'INTERNAL',scope:'NATIONAL',file_format:'PDF',pages:1,readable_pages:1,indexed_chunks:1,id:'doc-1',processing_status:'PROCESSED'};
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const path=new URL(route.request().url()).pathname;
  expect(route.request().headers().authorization).toBe('Bearer normal-dania-test');
  if(path.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA reviewer',scope:'Nationwide'}}});
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:[{...doc,own_upload:true,can_approve:!approved,approval_status:approved?'APPROVED':'PENDING APPROVAL'}],has_more:false,intake_tracking_ready:true,self_approval_ready:true}});
  if(path.endsWith('/preview'))return route.fulfill({json:{title:doc.title,passages:[{page:1,locator_kind:'PDF_PAGE',text_content:'Synthetic QA marker 37 hours'}]}});
  if(path.endsWith('/download'))return route.fulfill({contentType:'application/pdf',body:'%PDF-1.4\n%%EOF'});
  if(path.endsWith('/approve')){approved=true;return route.fulfill({json:{review_status:'APPROVED',ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('heading',{name:'Reviewer Management'})).toBeVisible();
 const reviewCard=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Synthetic review PDF',exact:true})});
 await expect(reviewCard).toBeVisible();
 await expect(reviewCard.getByRole('button',{name:'Manage Access',exact:true})).toBeDisabled();
 await expect(reviewCard.getByText('doc-1',{exact:true})).toBeVisible();
 await expect(page.getByLabel('Password')).toHaveCount(0);
 await page.getByRole('button',{name:'View original PDF'}).click();
 const preview=page.getByRole('dialog',{name:'Original Document'});
 await expect(preview).toBeVisible();
 await expect(preview.getByRole('link',{name:'Open original'})).toHaveAttribute('href',/^blob:/);
 await preview.getByRole('button',{name:'Close preview'}).click();
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await page.getByRole('button',{name:'Confirm Approval',exact:true}).click();
 await expect(page.getByText('Available in Knowledge Depository',{exact:true})).toBeVisible();
 await expect(reviewCard.getByRole('button',{name:'Manage Access',exact:true})).toBeEnabled();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await page.getByLabel('Search reviewer documents').fill('doc-1');
 await expect(page.getByText('Available in Knowledge Depository',{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>localStorage.getItem('bawaslu_access_token'))).toBe('normal-dania-test');
});
test('library views and embedded reviewer entry use server authorization',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const base={id:'d1',version_id:'v1',title:'Owned PDF',filename:'owned.pdf',document_type:'OTHER',version_label:'v1',scope:'NATIONAL',review_status:'APPROVED',ai_processing_allowed:true,is_owner:true,reviewed_by:1};
 const assigned={...base,id:'d2',version_id:'v2',title:'Assigned PDF',filename:'assigned.pdf',is_owner:false,owner_user_id:22};
 await page.route('**/api/dania-knowledge/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/reviewer/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA reviewer',scope:'Nationwide'}}});
  if(url.pathname.endsWith('/reviewer/documents'))return route.fulfill({json:{documents:[],has_more:false}});
  const view=url.searchParams.get('view');
  return route.fulfill({json:{documents:view==='mine'?[base]:view==='assigned'?[assigned]:[base,assigned],private_mode:true,reviewer_workflow:true,has_more:false}});
 });
 await page.goto(fixture);
 await expect(page.getByRole('heading',{name:'Owned PDF'})).toBeVisible();
 await page.getByLabel('Owned By').selectOption('assigned');
 await expect(page.getByRole('heading',{name:'Assigned PDF'})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Owned PDF'})).toHaveCount(0);
 await expect(page.getByText('Assigned to you',{exact:true})).toBeVisible();
 await expect(page.getByText('Owned By: Account 22',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Audit history'})).toHaveCount(0);
 const entry=page.getByRole('button',{name:'Reviewer Management',exact:true});
 await expect(page.locator('#dania-reviewer-header-slot').getByRole('button',{name:'Reviewer Management',exact:true})).toBeVisible();
 await expect(page.getByRole('region',{name:'BAWASLU Knowledge Depository'}).getByRole('button',{name:'Reviewer Management',exact:true})).toHaveCount(0);
 await entry.click();
 await expect(page.getByRole('heading',{name:'Reviewer Management'})).toBeVisible();
 await expect(page.getByText('No AI-completed documents awaiting review.')).toBeVisible();
 await page.getByRole('button',{name:'Back to Knowledge Depository'}).click();
 await expect(page.getByRole('heading',{name:'Assigned PDF'})).toBeVisible();
});
test('ordinary account cannot open reviewer management',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','ordinary-dania-test'));
 await page.route('**/api/dania-knowledge/**',route=>{
  if(new URL(route.request().url()).pathname.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Authorized Reviewer access required'}});
  return route.fulfill({json:{documents:[],has_more:false}});
 });
 await page.goto(fixture);
 await expect(page.getByText('No accessible matching documents.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Reviewer Management',exact:true})).toHaveCount(0);
 await expect(page.locator('#dania-reviewer-header-slot button')).toHaveCount(0);
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('alert')).toContainText('Authorized Reviewer');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
});

test('reviewer edits full hybrid policy with scope cards, preview, reload and private reset',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const doc={id:'d',version_id:'v1',title:'Approved policy',filename:'policy.pdf',review_status:'APPROVED',approval_status:'APPROVED',processing_status:'PROCESSED',owner_user_id:1};
 const owner={eligible:true,owner_user_id:1};
 let records=[{id:'a1',audience_kind:'USER',recipient_user_id:2,grant_reason:'Existing access',granted_by:1,granted_at:'2026-12-07'}],revision='r1',writes=[],previews=[],stale=false;
 const active=()=>records.filter(a=>!a.revoked_at);
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname,m=route.request().method();
  expect(route.request().headers().authorization).toBe('Bearer normal-dania-test');
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[doc],assignment_schema_ready:true}});
  if(p.endsWith('/assignment-audiences'))return route.fulfill({json:{users:[{id:2,name:'Recipient',email:'qa@example.invalid'},{id:3,name:'Another',email:'other@example.invalid'}],regions:[{code:'32',name:'Jawa Barat'}],districts:[{code:'3201',province_code:'32',name:'Bogor'}],departments:[{id:'dep',name:'Synthetic Legal',code:'SYNTH'}],department_ready:true}});
  if(p.endsWith('/assignments/policy/preview')&&m==='POST'){const b=route.request().postDataJSON();previews.push(b);return route.fulfill({json:{new_access_count:b.audiences.length?1:0,removed_access_count:b.audiences.length?0:2,current_access_count:2,resulting_access_count:b.audiences.length?3:1,recipients:[{user_id:2,name:'Recipient',already_has_access:true,will_have_access:!!b.audiences.length}]}})}
  if(p.endsWith('/assignments/policy')&&m==='GET')return route.fulfill({json:{document:owner,active:active(),revision}});
  if(p.endsWith('/assignments/policy')&&m==='POST'){const b=route.request().postDataJSON();writes.push(b);if(stale||b.expected_revision!==revision)return route.fulfill({status:409,json:{detail:'Document permissions changed. Reload before editing.'}});for(const a of active())Object.assign(a,{revoked_at:'2026-12-07',revoked_by:1,revoke_reason:b.reason});records.push(...b.audiences.map((a,i)=>({...a,id:'b'+writes.length+'-'+i,grant_reason:b.reason,granted_by:1,granted_at:'2026-12-07'})));revision='r'+(writes.length+1);return route.fulfill({json:{active:active(),revision}})}
  if(p.endsWith('/assignments')&&m==='GET')return route.fulfill({json:{document:owner,assignments:records}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await page.getByRole('button',{name:'Manage Access',exact:true}).click();
 await expect(page.getByText('Selected permissions (1)',{exact:true})).toBeVisible();
 await expect(page.getByLabel('Search eligible users')).toBeVisible();
 await expect(page.getByRole('button',{name:'Collapse selections'})).toHaveAttribute('aria-expanded','true');
 await expect(page.getByRole('checkbox',{name:'Recipient (qa@example.invalid)',exact:true})).toBeChecked();
 await page.getByRole('checkbox',{name:'Another (other@example.invalid)',exact:true}).check();
 await page.getByRole('button',{name:'Access scope: Department',exact:true}).click();
 await expect(page.getByLabel('Search departments')).toBeVisible();
 await page.getByLabel('Search departments').fill('SYNTH');
 await page.getByRole('checkbox',{name:/Synthetic Legal/}).check();
 await page.getByRole('button',{name:'Access scope: Region',exact:true}).click();
 await expect(page.getByLabel('Search provinces')).toBeVisible();
 await page.getByLabel('Search provinces').fill('32');
 await page.getByRole('combobox',{name:'Province',exact:true}).selectOption('32');
 await page.getByLabel('Search districts').fill('3201');
 await page.getByRole('checkbox',{name:'Bogor',exact:true}).check();
 await expect(page.getByText('Selected permissions (4)',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Remove Recipient',exact:true}).click();
 await page.getByLabel('Reason for permission changes').fill('Hybrid QA');
 await page.getByRole('button',{name:'Save / Update Permissions',exact:true}).click();
 await expect(page.getByText('Accounts losing access',{exact:true})).toBeVisible();
 expect(writes.length).toBe(0);
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByText('Active assignments (3) · Owner access retained',{exact:true})).toBeVisible();
 expect(writes[0]).toEqual({expected_revision:'r1',reason:'Hybrid QA',audiences:[{audience_kind:'USER',recipient_user_id:3},{audience_kind:'DEPARTMENT',department_id:'dep'},{audience_kind:'REGION',region_province_code:'32',region_regency_code:'3201'}]});
 expect(previews[0]).toEqual(writes[0]);
 await page.getByRole('button',{name:'Close access manager'}).click();
 await page.getByRole('button',{name:'Manage Access',exact:true}).click();
 await expect(page.getByText('Selected permissions (3)',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Access scope: Organization-wide',exact:true}).click();
 await expect(page.getByRole('button',{name:'Set Organization-wide Access'})).toBeDisabled();
 await page.getByLabel('Confirm organization-wide access').check();
 await page.getByRole('button',{name:'Set Organization-wide Access'}).click();
 await expect(page.getByText('Selected permissions (1)',{exact:true})).toBeVisible();
 await page.getByLabel('Reason for permission changes').fill('Organization QA');
 await page.getByRole('button',{name:'Save / Update Permissions'}).click();
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByText('Saved access: Organization-wide',{exact:true})).toBeVisible();
 expect(writes[1].audiences).toEqual([{audience_kind:'ALL_USERS',confirm_all:true}]);
 await page.getByRole('button',{name:'Access scope: Private — Original uploader only',exact:true}).click();
 await page.getByRole('button',{name:'Set as Private'}).click();
 await page.getByLabel('Reason for permission changes').fill('Private QA');
 await page.getByRole('button',{name:'Save / Update Permissions'}).click();
 stale=true;
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByRole('alert')).toContainText('Reload before editing');
 await expect(page.getByText('Saved access: Organization-wide',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Reload saved permissions (discard edits)'}).click();
 await expect(page.getByText('Selected permissions (1)',{exact:true})).toBeVisible();
 stale=false;
 await page.getByRole('button',{name:'Set as Private'}).click();
 await page.getByLabel('Reason for permission changes').fill('Private QA');
 await page.getByRole('button',{name:'Save / Update Permissions'}).click();
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByText('Saved access: Private',{exact:true})).toBeVisible();
 expect(writes.at(-1).audiences).toEqual([]);
 await expect(page.getByText('Private — Original uploader only.',{exact:true})).toBeVisible();
 await expect(page.getByText(/Access History \(/)).toHaveCount(0);
});
test('reviewer rejection reason is optional and preserves private state',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let rejected=false;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[{id:'d',version_id:'v',title:'Pending policy',review_status:rejected?'REJECTED':'PENDING_REVIEW',approval_status:rejected?'REJECTED':'PENDING APPROVAL',processing_status:'PROCESSED',can_approve:!rejected}],assignment_schema_ready:false}});
  if(p.endsWith('/reject')){expect(route.request().postDataJSON().reason).toBe('');rejected=true;return route.fulfill({json:{review_status:'REJECTED',ai_processing_allowed:false}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Reject',exact:true}).click();
 await expect(page.getByRole('button',{name:'Confirm Rejection'})).toBeEnabled();
 await page.getByRole('button',{name:'Confirm Rejection'}).click();
 await expect(page.getByRole('button',{name:'Rejected',exact:true})).toHaveAttribute('aria-pressed','true');
 await expect(page.getByRole('heading',{name:'Pending policy',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Manage Access'})).toBeDisabled();
 await expect(page.getByText('PROCESSED · REJECTED',{exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Reject',exact:true})).toHaveCount(0);
});

test('department administrators register and manage verified memberships',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let departments=[],members=[],writes=[];
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname,m=route.request().method();
  expect(route.request().headers().authorization).toBe('Bearer normal-dania-test');
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'Admin',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[],assignment_schema_ready:true,department_schema_ready:true,can_manage_departments:true}});
  if(p.endsWith('/departments')&&m==='GET')return route.fulfill({json:{departments,can_manage:true}});
  if(p.endsWith('/departments')&&m==='POST'){const b=route.request().postDataJSON();writes.push(b);const d={...b,id:'dep',code:b.code.toUpperCase()};departments.push(d);return route.fulfill({status:201,json:d})}
  if(p.endsWith('/assignment-audiences'))return route.fulfill({json:{users:[{id:2,name:'Recipient',email:'qa@example.invalid'}],has_more:false}});
  if(p.endsWith('/memberships')&&m==='GET')return route.fulfill({json:{memberships:members,has_more:false}});
  if(p.endsWith('/memberships')&&m==='POST'){const b=route.request().postDataJSON();writes.push(b);const record={id:'m1',user_id:b.user_id,granted_by:1,granted_at:'2026-12-07',grant_reason:b.reason};members.push(record);return route.fulfill({status:201,json:record})}
  if(p.endsWith('/revoke')){const b=route.request().postDataJSON();writes.push(b);Object.assign(members[0],{revoked_at:'2026-12-07',revoked_by:1,revoke_reason:b.reason});return route.fulfill({json:members[0]})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('button',{name:'Manage departments',exact:true})).toHaveCount(0);
 await page.goto('/e2e/dania-reviewer-fixture.html?departmentFixture=1');
 await expect(page.getByRole('heading',{name:'Department Administration'})).toBeVisible();
 await page.getByLabel('BAWASLU department reference').selectOption('Biro Hukum dan Hubungan Masyarakat');
 await expect(page.getByLabel('Department name',{exact:true})).toHaveValue('Biro Hukum dan Hubungan Masyarakat');
 await expect(page.getByLabel('Department code',{exact:true})).toHaveValue('');
 await page.getByLabel('Department code',{exact:true}).fill('QA-LEGAL');
 await page.getByLabel('Department name',{exact:true}).fill('Synthetic Legal');
 await page.getByLabel('Registration reason').fill('Verified QA directory');
 await page.getByRole('button',{name:'Register department',exact:true}).click();
 await expect(page.getByRole('combobox',{name:'Manage department',exact:true})).toHaveValue('dep');
 await page.getByRole('combobox',{name:'Membership user',exact:true}).selectOption('2');
 await page.getByLabel('Membership reason').fill('Verified QA member');
 await expect(page.getByRole('button',{name:'Grant membership'})).toBeDisabled();
 await page.getByLabel('I verified this officer belongs to the selected department.').check();
 await page.getByRole('button',{name:'Grant membership'}).click();
 await expect(page.getByText('Recipient · Active',{exact:true})).toBeVisible();
 expect(writes[1]).toEqual({user_id:2,reason:'Verified QA member'});
 await page.getByRole('button',{name:'Revoke membership',exact:true}).click();
 await page.getByLabel('Membership revocation reason').fill('QA transfer');
 await page.getByRole('button',{name:'Confirm membership revocation'}).click();
 await expect(page.getByText('Recipient · Revoked',{exact:true})).toBeVisible();
 expect(writes[2]).toEqual({reason:'QA transfer'});
 await page.getByRole('button',{name:'Close departments'}).click();
 await expect(page.getByRole('heading',{name:'Department Administration'})).toHaveCount(0);
});
test('reviewers without department administrative permissions cannot see membership controls',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let departmentReads=0;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'Reviewer',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[],assignment_schema_ready:true,department_schema_ready:true,can_manage_departments:false}});
  departmentReads++;return route.fulfill({status:403,json:{detail:'Denied'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByText('No AI-completed documents awaiting review.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Manage departments',exact:true})).toHaveCount(0);
 expect(departmentReads).toBe(0);
});

test('reviewer sees saved scopes in the compact access strip',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let calls=0;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[{id:'d',version_id:'v',title:'Approved policy',approval_status:'APPROVED',processing_status:'PROCESSED',saved_access_counts:{USER:1,REGION:1}}],assignment_schema_ready:true}});
  if(p.endsWith('/effective')){calls++;const q=u.searchParams.get('q');return route.fulfill({json:{total:2,matching:q?1:2,offset:0,has_more:false,accounts:[...(!q?[{user_id:1,name:'Owner',nation:true,access_paths:['OWNER'],ai_eligible:true}]:[]),{user_id:2,name:'Recipient',province_name:'Jawa Barat',access_paths:['USER','REGION'],ai_eligible:true}]}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await expect(page.getByText('1 specific user · 1 region · Owner retains access',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Who Can Access'})).toHaveCount(0);
 expect(calls).toBe(0);
});

test('reviewer opens version access history in the timeline popup',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let queries=[];
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[{id:'d',version_id:'v1',title:'Approved policy',approval_status:'APPROVED',processing_status:'PROCESSED'}],assignment_schema_ready:true}});
  if(p.endsWith('/access-history')){queries.push(Object.fromEntries(u.searchParams));const k=u.searchParams.get('event_type');return route.fulfill({json:{offset:0,has_more:false,assignment_history_ready:true,events:[...(k==='ALL'?[{event_id:'upload',action:'UPLOADED_PRIVATE',occurred_at:'2026-12-07T01:00:00Z',actor_id:2,actor_name:'Owner'}]:[]),{event_id:'revoke:a',action:'ACCESS_REVOKED',occurred_at:'2026-12-07T02:00:00Z',actor_id:1,actor_name:'Reviewer QA',audience_kind:'USER',recipient_user_id:3,recipient_name:'Recipient',reason:'Synthetic access change',assignment_id:'a'}]}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await page.getByRole('button',{name:'Access History',exact:true}).click();
 const panel=page.getByRole('dialog',{name:'Access & Review History'});
 await expect(panel.getByText('Original AI category',{exact:true})).toBeVisible();
 await expect(panel.getByText('Reviewer final category',{exact:true})).toBeVisible();
 await expect(panel.getByText('Current access',{exact:true})).toBeVisible();
 await expect(panel.getByText('Document uploaded privately',{exact:true})).toBeVisible();
 await expect(panel.getByText('Access revoked',{exact:true})).toBeVisible();
 await expect(panel.getByText('Specific user: Recipient',{exact:true})).toBeVisible();
 await expect(panel.getByText('Synthetic access change',{exact:true})).toBeVisible();
 await expect(panel.getByLabel('Event type')).toHaveCount(0);
 expect(queries.at(-1)).toEqual({q:'',event_type:'ALL',offset:'0'});
 await panel.getByRole('button',{name:'Close',exact:true}).click();
 await expect(panel).toHaveCount(0);
});

test('reviewer sees access controls before assignment database activation without bypassing security',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let assignmentCalls=0,historyCalls=0;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[{id:'d',version_id:'v1',title:'Existing policy',approval_status:'APPROVED',processing_status:'PROCESSED'},{id:'i',version_id:null,title:'Failed intake',approval_status:'PENDING APPROVAL',processing_status:'PROCESSING FAILED'}],assignment_schema_ready:false,department_schema_ready:false,intake_tracking_ready:false}});
  if(p.endsWith('/access-history')){historyCalls++;return route.fulfill({json:{offset:0,has_more:false,assignment_history_ready:false,events:[{event_id:'upload',action:'UPLOADED_PRIVATE',occurred_at:'2026-12-07T01:00:00Z',actor_id:1}]}})}
  if(p.includes('/assignments'))assignmentCalls++;
  return route.fulfill({status:503,json:{detail:'Unavailable'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 const existing=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Existing policy',exact:true})});
 const failed=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Failed intake',exact:true})});
 await expect(failed.getByRole('button',{name:'Manage Access',exact:true})).toBeDisabled();
 await expect(failed.getByRole('button',{name:'Access History',exact:true})).toBeDisabled();
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await existing.getByRole('button',{name:'Manage Access',exact:true}).click();
 const blocker=page.getByRole('region',{name:'Document access unavailable'});
 await expect(blocker).toBeVisible();
 await expect(blocker.getByText(/Permission management is unavailable/)).toBeVisible();
 await expect(page.getByRole('button',{name:'Save / Update Permissions'})).toHaveCount(0);
 expect(assignmentCalls).toBe(0);
 await blocker.getByRole('button',{name:'Close',exact:true}).click();
 await existing.getByRole('button',{name:'Access History',exact:true}).click();
 const history=page.getByRole('region',{name:'Document access history'});
 await expect(history.getByText('Document uploaded privately',{exact:true})).toBeVisible();
 await expect(history.getByText(/Assignment history unavailable/)).toBeVisible();
 expect(historyCalls).toBe(1);
 expect(assignmentCalls).toBe(0);
});

test('authorized reviewer has no manual retry and can approve after processing completes',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let recovered=false,approved=false,retries=0,approvals=0;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{self_approval_ready:true,assignment_schema_ready:true,documents:[{id:'d',version_id:'v',title:'Partial PDF',filename:'partial.pdf',own_upload:true,file_format:'PDF',pages:2,readable_pages:recovered?2:1,classification:'INTERNAL',review_status:approved?'APPROVED':'PENDING_REVIEW',approval_status:approved?'APPROVED':'PENDING APPROVAL',processing_status:recovered?'PROCESSED':'PROCESSING FAILED',can_approve:recovered&&!approved,can_retry_processing:!recovered,approval_blocker:recovered?'':'Complete PDF extraction and indexed content are required.'}]}});
  if(p.endsWith('/retry-processing')){retries++;return route.fulfill({status:403,json:{detail:'Manual reviewer retry is not expected'}})}
  if(p.endsWith('/approve')){approvals++;approved=true;return route.fulfill({json:{ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 const approve=page.getByRole('button',{name:'Approve',exact:true});
 await expect(approve).toBeVisible();await expect(approve).toBeDisabled();
 await expect(page.getByRole('button',{name:'Reject',exact:true})).toBeEnabled();
 await expect(page.getByRole('button',{name:'View original PDF'})).toBeEnabled();
 await expect(page.getByRole('button',{name:'Retry Processing',exact:true})).toHaveCount(0);
 expect(retries).toBe(0);expect(approvals).toBe(0);
 // Simulate an externally completed recovery; the reviewer only refreshes status.
 recovered=true;
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(approve).toBeEnabled();expect(retries).toBe(0);expect(approvals).toBe(0);
 await expect(page.getByRole('button',{name:'Retry Processing',exact:true})).toHaveCount(0);
 await approve.click();await page.getByRole('button',{name:'Confirm Approval',exact:true}).click();await expect(page.getByText('Available in Knowledge Depository',{exact:true})).toBeVisible();
 expect(approvals).toBe(1);
 await expect(page.getByRole('button',{name:'Manage Access',exact:true})).toBeEnabled();
});

test('reviewer V3 scrolls all queues and opens document and history popups',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const queues={PENDING:'PENDING APPROVAL',RELEVANT:'APPROVED',REJECTED:'REJECTED'},png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aH1sAAAAASUVORK5CYII=','base64');
 const docs=Object.fromEntries(Object.entries(queues).map(([queue,status])=>[queue,Array.from({length:25},(_,i)=>({id:queue+'-'+i,version_id:queue+'-v'+i,title:queue+' document '+i,filename:queue+' document '+i+'.pdf',approval_status:status,can_approve:queue==='PENDING',file_format:'PDF',pages:2,document_type:'SOP',screening_status:'RELEVANT',ai_analysis_complete:true,screening_assessment:{category:'SOP',summary:'Review-ready document.'}}))]));
 let requestedPages=[];
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents')){const q=u.searchParams.get('q')||'',list=docs[u.searchParams.get('space')].filter(d=>d.filename.includes(q)||d.id.includes(q));return route.fulfill({json:{documents:list,queue_counts:{PENDING:25,RELEVANT:25,REJECTED:25},screening_ready:true,assignment_schema_ready:true,self_approval_ready:true}})}
  if(p.endsWith('/preview-page')){requestedPages.push(u.searchParams.get('page'));return route.fulfill({contentType:'image/png',body:png})}
  if(p.endsWith('/download'))return route.fulfill({contentType:'application/pdf',body:'%PDF-1.4\n%%EOF'});
  if(p.endsWith('/access-history'))return route.fulfill({json:{events:[{event_id:'1',action:'APPROVE',actor_name:'QA',occurred_at:'2026-12-07T00:00:00Z'}],assignment_history_ready:true,offset:0,has_more:false}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.setViewportSize({width:1440,height:900});
 await page.goto('/e2e/dania-reviewer-fixture.html');
 const search=page.getByLabel('Search reviewer documents');
 for(const [queue,label] of [['PENDING','Pending Review'],['RELEVANT','Approved'],['REJECTED','Rejected']]){
  await page.getByRole('button',{name:label,exact:true}).click();
  const list=page.getByRole('region',{name:label+' documents',exact:true});
  await expect(list.getByRole('button')).toHaveCount(25);
  const y=(await search.boundingBox()).y;
  expect(await list.evaluate(el=>el.scrollHeight>el.clientHeight)).toBeTruthy();
  const last=list.getByRole('button',{name:new RegExp(queue+' document 24')});
  await last.scrollIntoViewIfNeeded();await last.click();
  expect(await list.evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
  await expect(page.getByRole('heading',{name:queue+' document 24',exact:true})).toBeVisible();
  expect(Math.abs((await search.boundingBox()).y-y)).toBeLessThan(2);
  await expect(list.getByText('SOP & Guidelines').first()).toBeVisible();
 }
 await page.getByRole('button',{name:'View original PDF'}).click();
 const preview=page.getByRole('dialog',{name:'Original Document'});
 await expect(preview.getByRole('img',{name:'Original PDF page 1'})).toBeVisible();
 await preview.getByRole('button',{name:'Next page'}).click();
 await expect(preview.getByRole('img',{name:'Original PDF page 2'})).toBeVisible();
 await preview.getByRole('button',{name:'Zoom in'}).click();
 await expect(preview.getByRole('button',{name:'Fit to width'})).toHaveText('125%');
 expect(requestedPages).toEqual(['1','2']);
 await expect(preview.getByRole('link',{name:'Download'})).toHaveAttribute('download','REJECTED document 24.pdf');
 await preview.getByRole('button',{name:'Close preview'}).click();
 await page.getByRole('button',{name:'Access History',exact:true}).click();
 const history=page.getByRole('dialog',{name:'Access & Review History'});
 await expect(history.getByText('Reviewer approved')).toBeVisible();
 await history.getByRole('button',{name:'Close',exact:true}).click();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Who Can Access'})).toHaveCount(0);
 await search.fill('REJECTED-24');await expect(page.getByRole('region',{name:'Rejected documents'}).getByRole('button')).toHaveCount(1);
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
});

test('specific user search uses name email and account ID and preserves multiple selections',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const doc={id:'d',version_id:'v1',title:'Specific users QA',filename:'policy.pdf',review_status:'APPROVED',approval_status:'APPROVED',processing_status:'PROCESSED',owner_user_id:1};
 const owner={eligible:true,owner_user_id:1};
 const users=[{id:1,name:'Administrator',email:'admin@example.invalid'},{id:2,name:'First Officer',email:'first@example.invalid'},{id:3,name:'Second Officer',email:'second@example.invalid'},{id:4,name:'Third Officer',email:'third@example.invalid'}];
 let active=[],writes=[],queries=[],failOnce=true;
 await page.route('**/api/dania-knowledge/reviewer/**',async route=>{
  const url=new URL(route.request().url()),p=url.pathname,m=route.request().method();
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[doc],assignment_schema_ready:true}});
  if(p.endsWith('/assignment-audiences')){
   const q=(url.searchParams.get('q')||'').toLowerCase();queries.push(q);
   if(q==='third@example.invalid'&&failOnce){failOnce=false;return route.fulfill({status:503,json:{detail:'Temporary search failure'}})}
   const matching=users.filter(u=>u.name.toLowerCase().includes(q)||u.email.includes(q)||String(u.id)===q);
   return route.fulfill({json:{users:matching,regions:[],districts:[],departments:[],department_ready:false,has_more:false}});
  }
  if(p.endsWith('/assignments/policy/preview')&&m==='POST')return route.fulfill({json:{new_access_count:3,removed_access_count:0,current_access_count:1,resulting_access_count:4,recipients:[]}});
  if(p.endsWith('/assignments/policy')&&m==='GET')return route.fulfill({json:{document:owner,active,revision:'r1'}});
  if(p.endsWith('/assignments/policy')&&m==='POST'){const b=route.request().postDataJSON();writes.push(b);active=b.audiences.map((a,i)=>({...a,id:'a'+i}));return route.fulfill({json:{active,revision:'r2'}})}
  if(p.endsWith('/assignments')&&m==='GET')return route.fulfill({json:{document:owner,assignments:active}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await page.getByRole('button',{name:'Manage Access',exact:true}).click();
 const input=page.getByLabel('Search eligible users');
 await expect(page.getByRole('checkbox',{name:/First Officer/})).toBeVisible();
 await input.fill('First Officer');await page.getByRole('checkbox',{name:/First Officer/}).check();
 await input.fill('3');await page.getByRole('checkbox',{name:/Second Officer/}).check();
 await input.fill('third@example.invalid');
 await expect(page.getByRole('button',{name:'Retry user search'})).toBeVisible();
 await page.getByRole('button',{name:'Retry user search'}).click();
 await page.getByRole('checkbox',{name:/Third Officer/}).check();
 await input.fill('unregistered@example.invalid');
 await expect(page.getByText('No eligible users found.',{exact:true})).toBeVisible();
 await expect(page.getByText('Selected permissions (3)',{exact:true})).toBeVisible();
 await input.fill('');
 await expect(page.getByRole('checkbox',{name:/First Officer/})).toBeChecked();
 await expect(page.getByRole('checkbox',{name:/Second Officer/})).toBeChecked();
 await expect(page.getByRole('checkbox',{name:/Third Officer/})).toBeChecked();
 await page.getByLabel('Reason for permission changes').fill('Specific user QA');
 await page.getByRole('button',{name:'Save / Update Permissions',exact:true}).click();
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByText('Active assignments (3) · Owner access retained',{exact:true})).toBeVisible();
 expect(writes[0].audiences.map(a=>a.recipient_user_id)).toEqual([2,3,4]);
 expect(queries).toEqual(expect.arrayContaining(['first officer','3','third@example.invalid','unregistered@example.invalid','']));
});

test('score-free reviewer workspace opens pending documents and optional remarks',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let approved=false;
 const assessment={category:'GUIDANCE',confidence:'HIGH',summary:'Document describes supervision procedures.',reason:'Institutional oversight connection.',indicators:['Electoral supervision'],evidence:[{locator:'Page 1',quote:'Supervision procedures'}],verification:{outcome:'RELEVANT',reason:'Independent agreement',evidence:[]},coverage:{analysed:2,passages:2}};
 const uncertainAssessment={...assessment,confidence:'UNCERTAIN',reason:'The independent assessments disagree about the institutional connection.',verification:{outcome:'IRRELEVANT',reason:'Independent assessment did not confirm the connection.',evidence:[]}};
 // A confidently relevant document is already accepted and belongs in Relevant Documents.
 const base={id:'screened',version_id:'v',title:'Relevant policy',filename:'policy.pdf',document_type:'GUIDANCE',file_format:'PDF',processing_status:'PROCESSED',review_status:'APPROVED',approval_status:'APPROVED',can_approve:false,screening_status:'RELEVANT',screening_assessment:assessment};
 const uncertain={...base,id:'uncertain',version_id:'u',title:'Uncertain policy',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',can_approve:true,screening_status:'UNCERTAIN',screening_assessment:uncertainAssessment};
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(url.pathname.endsWith('/documents'))return route.fulfill({json:{documents:url.searchParams.get('space')==='PENDING'?(approved?[]:[uncertain]):[base],screening_ready:true,self_approval_ready:true,has_more:false}});
  if(url.pathname.endsWith('/approve')){expect(route.request().postDataJSON()).toEqual({category:'GUIDANCE',reason:''});approved=true;return route.fulfill({json:{ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('heading',{name:'Uncertain policy',exact:true})).toBeVisible();
 await expect(page.getByRole('region',{name:'Pending Review documents'}).getByRole('button',{name:/policy.pdf/})).toContainText('Guidelines & Technical Manuals');
 await expect(page.getByRole('region',{name:'Document Summary'})).toBeVisible();
 await expect(page.getByText(assessment.summary,{exact:true})).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await expect(page.getByText(/full verification required|confidence/i)).toHaveCount(0);
 await page.getByLabel('Search reviewer documents').fill('Uncertain');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await expect(page.getByRole('heading',{name:'Uncertain policy',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await page.getByRole('button',{name:'Confirm Approval',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Uncertain policy',exact:true})).toHaveCount(0);
});

test('missing screening migration keeps upload entry visible but blocks unsafe submission',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let ready=false;
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:[],can_upload:true,screening_ready:ready,storage_enabled:true,private_mode:true,has_more:false}});
  return route.fulfill({status:404,json:{detail:'Unexpected request'}});
 });
 await page.goto('/e2e/dania-knowledge-fixture.html');
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Choose File').setInputFiles({name:'sample.csv',mimeType:'text/csv',buffer:Buffer.from('topic,content')});
 await expect(page.getByRole('button',{name:'Upload',exact:true})).toBeDisabled();
 ready=true;
 await page.reload();
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Choose File').setInputFiles({name:'sample.csv',mimeType:'text/csv',buffer:Buffer.from('topic,content')});
 await expect(page.getByRole('button',{name:'Upload',exact:true})).toBeEnabled();
});
test('approved documents never appear in Pending Review even before migration',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{screening_ready:false,department_schema_ready:true,can_manage_departments:true,documents:[{id:'a',version_id:'v',title:'Already approved',review_status:'APPROVED',approval_status:'APPROVED',can_approve:false}],has_more:false}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Already approved'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Manage departments',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByText('No AI-completed documents awaiting review.',{exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Already approved'})).toHaveCount(0);
});


test('Pending Review requires completed AI category and summary before reviewer approval',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let approved=false,screenStatus='ERROR';
 const doc={id:'manual',version_id:'manual-v',title:'Manual review policy',filename:'manual.pdf',document_type:'GUIDANCE',file_format:'PDF',processing_status:'PROCESSED',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',can_approve:true};
 const assessment={category:'GUIDANCE',summary:'DANIA identified institutional oversight procedures.',indicators:['Electoral oversight'],evidence:[{locator:'Page 1',quote:'Institutional oversight procedures'}]};
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(url.pathname.endsWith('/documents'))return route.fulfill({json:{documents:url.searchParams.get('space')==='PENDING'&&!approved?[{...doc,screening_status:screenStatus,ai_analysis_complete:screenStatus==='RELEVANT',screening_assessment:screenStatus==='RELEVANT'?assessment:{}}]:[],screening_ready:true,self_approval_ready:true,has_more:false}});
  if(url.pathname.endsWith('/approve')){expect(route.request().postDataJSON()).toEqual({category:'SOP',reason:'Inspected original and confirmed relevance.'});approved=true;return route.fulfill({json:{ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Manual review policy'})).toHaveCount(0);
 screenStatus='RUNNING';
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Manual review policy'})).toHaveCount(0);
 screenStatus='RELEVANT';
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByText('AI generated',{exact:true})).toBeVisible();
 await expect(page.getByText(assessment.summary,{exact:true})).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toHaveValue('GUIDANCE');
 await page.getByLabel('Document category',{exact:true}).selectOption('SOP');
 await page.getByText('Reviewer remarks (optional)',{exact:true}).click();
 await page.getByLabel('Reviewer remarks').fill('Inspected original and confirmed relevance.');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await page.getByRole('button',{name:'Confirm Approval',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Manual review policy'})).toHaveCount(0);
});

test('upload completion popup requires both detected category and AI summary',async({page})=>{
 let uploaded=false,complete=false;
 const doc={id:'uploaded-doc',version_id:'uploaded-version',title:'New policy',filename:'new.pdf',document_type:'LEGAL',review_status:'PENDING_REVIEW',is_owner:true,ai_processing_allowed:false};
 await page.route('**/api/dania-knowledge/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  if(p.endsWith('/upload')){uploaded=true;return route.fulfill({status:201,json:{version_id:doc.version_id,review_status:'PENDING_REVIEW'}})}
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:uploaded?[{...doc,screening_status:complete?'RELEVANT':'ERROR',ai_analysis_complete:complete,...(complete?{document_summary:'DANIA detected electoral oversight duties.'}:{})}]:[],can_upload:true,private_mode:true,screening_ready:true,has_more:false,storage_enabled:true,upload_scope:'NATIONAL'}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Choose File').setInputFiles({name:'new.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic')});
 await page.getByRole('button',{name:'Upload',exact:true}).click();
 await expect(page.getByRole('heading',{name:'New policy'})).toBeVisible();
 await expect(page.getByRole('dialog',{name:'Document category detected'})).toHaveCount(0);
 complete=true;
 await page.getByRole('button',{name:'Search',exact:true}).click();
 const popup=page.getByRole('dialog',{name:'Document category detected'});
 await expect(popup).toBeVisible();
 await expect(popup.getByText('Legal & Regulations',{exact:true})).toBeVisible();
 await expect(popup.getByText('DANIA detected electoral oversight duties.',{exact:true})).toBeVisible();
});

test('KD V2 filters categories and blocks pending owner Ask DANIA',async({page})=>{
 const pending={id:'d-p',version_id:'v-p',title:'Pending owner document',filename:'owner.pdf',document_type:'INSTITUTIONAL_COOPERATION',file_format:'PDF',review_status:'PENDING_REVIEW',is_owner:true,can_ask_dania:true,can_ask_privately:true,ai_analysis_complete:true,ai_processing_allowed:false};
 const approved={...pending,id:'d-a',version_id:'v-a',title:'Approved owner document',review_status:'APPROVED',ai_processing_allowed:true};
 await page.route('**/api/dania-knowledge/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  return route.fulfill({json:{documents:url.searchParams.get('status')==='PENDING'?[pending]:url.searchParams.get('status')==='APPROVED'?[approved]:[pending,approved],private_mode:true,reviewer_workflow:true,screening_ready:true,has_more:false}});
 });
 await page.goto('/e2e/dania-knowledge-fixture.html');
 const card=page.getByRole('article').filter({has:page.getByRole('heading',{name:pending.title,exact:true})});
 await expect(card.getByLabel('Document category')).toContainText('Kerja Sama Kelembagaan');
 await expect(card.getByRole('button',{name:'Ask DANIA about '+pending.title})).toBeDisabled();
 await page.getByRole('button',{name:'Approved',exact:true}).click();
 await expect(page.getByRole('heading',{name:pending.title})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Ask DANIA about '+approved.title})).toBeEnabled();
 await page.getByLabel('Document category filter').selectOption('INSTITUTIONAL_COOPERATION');
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
});
