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
 await expect(reviewCard.getByText('Original Document',{exact:true})).toBeVisible();
 await expect(reviewCard.getByText('Reviewer Decision',{exact:true})).toBeVisible();
 await expect(reviewCard.getByText('Access and audit',{exact:true})).toBeVisible();
 await expect(reviewCard.getByRole('button',{name:'Manage access',exact:true})).toBeDisabled();
 await reviewCard.getByText('Document details',{exact:true}).click();
 await expect(reviewCard.getByText('doc-1',{exact:true})).toBeVisible();
 await reviewCard.getByText('Document details',{exact:true}).click();
 expect(await reviewCard.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBeTruthy();
 await expect(page.getByLabel('Password')).toHaveCount(0);
 await page.getByRole('button',{name:'View document'}).click();
 await expect(page.getByText('Synthetic QA marker 37 hours')).toBeVisible();
 await page.getByRole('button',{name:'Preview original PDF'}).click();
 await expect(page.getByRole('link',{name:'Open original PDF in browser'})).toHaveAttribute('href',/^blob:/);
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await expect(page.getByRole('link',{name:'Open original PDF in browser'})).toHaveCount(0);
 await expect(page.getByText('Approved · AI processing allowed for the original uploader.')).toBeVisible();
 await expect(page.getByText('PROCESSED · APPROVED',{exact:true})).toBeVisible();
 await expect(reviewCard.getByRole('button',{name:'Manage access',exact:true})).toBeEnabled();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await page.getByLabel('Search reviewer documents').fill('doc-1');
 await page.getByRole('button',{name:'Search',exact:true}).click();
 await expect(page.getByText('PROCESSED · APPROVED',{exact:true})).toBeVisible();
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
 await page.getByRole('button',{name:'Assigned to Me'}).click();
 await expect(page.getByRole('heading',{name:'Assigned PDF'})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Owned PDF'})).toHaveCount(0);
 await expect(page.getByText('Assigned to you · Owner account 22')).toBeVisible();
 await expect(page.getByRole('button',{name:'Audit history'})).toHaveCount(0);
 const entry=page.getByRole('button',{name:'Reviewer Management',exact:true});
 await expect(page.locator('#dania-reviewer-header-slot').getByRole('button',{name:'Reviewer Management',exact:true})).toBeVisible();
 await expect(page.getByRole('region',{name:'BAWASLU Knowledge Depository'}).getByRole('button',{name:'Reviewer Management',exact:true})).toHaveCount(0);
 await entry.click();
 await expect(page.getByRole('heading',{name:'Reviewer Management'})).toBeVisible();
 await expect(page.getByText('No matching uploaded documents.')).toBeVisible();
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

test('reviewer edits full hybrid policy with dropdowns, preview, reload and private reset',async({page})=>{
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
 await page.getByRole('button',{name:'Manage access',exact:true}).click();
 await expect(page.getByText('Selected permissions (1)',{exact:true})).toBeVisible();
 await expect(page.getByLabel('Search eligible users')).toBeVisible();
 await expect(page.getByRole('button',{name:'Collapse selections'})).toHaveAttribute('aria-expanded','true');
 await expect(page.getByRole('checkbox',{name:'Recipient (qa@example.invalid)',exact:true})).toBeChecked();
 await page.getByRole('checkbox',{name:'Another (other@example.invalid)',exact:true}).check();
 await page.getByLabel('Access scope').selectOption('DEPARTMENT');
 await expect(page.getByLabel('Search departments')).toBeVisible();
 await page.getByLabel('Search departments').fill('SYNTH');
 await page.getByRole('checkbox',{name:/Synthetic Legal/}).check();
 await page.getByLabel('Access scope').selectOption('REGION');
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
 await page.getByRole('button',{name:'Manage access',exact:true}).click();
 await expect(page.getByText('Selected permissions (3)',{exact:true})).toBeVisible();
 await page.getByLabel('Access scope').selectOption('ALL_USERS');
 await expect(page.getByRole('button',{name:'Set Organization-wide Access'})).toBeDisabled();
 await page.getByLabel('Confirm organization-wide access').check();
 await page.getByRole('button',{name:'Set Organization-wide Access'}).click();
 await expect(page.getByText('Selected permissions (1)',{exact:true})).toBeVisible();
 await page.getByLabel('Reason for permission changes').fill('Organization QA');
 await page.getByRole('button',{name:'Save / Update Permissions'}).click();
 await page.getByRole('button',{name:'Confirm & Save Permissions'}).click();
 await expect(page.getByText('Saved access: Organization-wide',{exact:true})).toBeVisible();
 expect(writes[1].audiences).toEqual([{audience_kind:'ALL_USERS',confirm_all:true}]);
 await page.getByLabel('Access scope').selectOption('PRIVATE');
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
 await page.getByText(/Access History \(/).click();
 await expect(page.getByText(/Revoked:.*Private QA/)).toBeVisible();
});
test('reviewer rejection requires reason and preserves private state',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let rejected=false;
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[{id:'d',version_id:'v',title:'Pending policy',review_status:rejected?'REJECTED':'PENDING_REVIEW',approval_status:rejected?'REJECTED':'PENDING APPROVAL',processing_status:'PROCESSED',can_approve:!rejected}],assignment_schema_ready:false}});
  if(p.endsWith('/reject')){expect(route.request().postDataJSON().reason).toBe('QA correction');rejected=true;return route.fulfill({json:{review_status:'REJECTED',ai_processing_allowed:false}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Reject',exact:true}).click();
 await expect(page.getByRole('button',{name:'Confirm rejection'})).toBeDisabled();
 await page.getByLabel('Rejection reason').fill('QA correction');
 await page.getByRole('button',{name:'Confirm rejection'}).click();
 await expect(page.getByRole('heading',{name:'Pending policy',exact:true})).toHaveCount(0);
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
 await expect(page.getByText('No matching uploaded documents.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Manage departments',exact:true})).toHaveCount(0);
 expect(departmentReads).toBe(0);
});

test('reviewer sees saved scopes and current effective access separately',async({page})=>{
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
 await expect(page.getByText('Controlled access',{exact:true})).toBeVisible();
 await expect(page.getByText('1 specific users · 0 departments · 1 regions',{exact:true})).toBeVisible();
 expect(calls).toBe(0);
 await page.getByRole('button',{name:'Who Can Access'}).click();
 const panel=page.getByRole('region',{name:'Effective document access'});
 await expect(panel.getByText('2 authorized accounts',{exact:true})).toBeVisible();
 await expect(panel.getByText('Specific user',{exact:true})).toBeVisible();
 await expect(panel.getByText('Region',{exact:true})).toBeVisible();
 await panel.getByLabel('Search authorized accounts').fill('Recipient');
 await panel.getByRole('button',{name:'Search accounts'}).click();
 await expect(panel.getByText('Owner · Account 1',{exact:true})).toHaveCount(0);
 await expect(panel.getByText('Recipient · Account 2',{exact:true})).toBeVisible();
 await panel.getByRole('button',{name:'Close effective access'}).click();
 await expect(panel).toHaveCount(0);
});

test('reviewer opens version access history and filters recorded events',async({page})=>{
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
 await page.getByRole('button',{name:'Access History',exact:true}).click();
 const panel=page.getByRole('region',{name:'Document access history'});
 await expect(panel.getByText('Document uploaded privately',{exact:true})).toBeVisible();
 await expect(panel.getByRole('article').getByText('Access revoked',{exact:true})).toBeVisible();
 await expect(panel.getByText('Specific user: Recipient',{exact:true})).toBeVisible();
 await panel.getByLabel('Event type').selectOption('REVOKED');
 await panel.getByLabel('Search history').fill('Synthetic');
 await panel.getByRole('button',{name:'Search history',exact:true}).click();
 await expect(panel.getByText('Document uploaded privately',{exact:true})).toHaveCount(0);
 await expect(panel.getByText('Reason / record: Synthetic access change',{exact:true})).toBeVisible();
 expect(queries.at(-1)).toEqual({q:'Synthetic',event_type:'REVOKED',offset:'0'});
 await panel.getByRole('button',{name:'Close access history'}).click();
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
 await expect(existing.getByRole('button',{name:'Manage access',exact:true})).toBeVisible();
 await expect(failed.getByRole('button',{name:'Manage access',exact:true})).toBeDisabled();
 await expect(failed.getByRole('button',{name:'Access History',exact:true})).toBeDisabled();
 await existing.getByRole('button',{name:'Manage access',exact:true}).click();
 const blocker=page.getByRole('region',{name:'Document access unavailable'});
 await expect(blocker).toBeVisible();
 await expect(blocker.getByText(/Permission management is unavailable/)).toBeVisible();
 await expect(page.getByRole('button',{name:'Save / Update Permissions'})).toHaveCount(0);
 expect(assignmentCalls).toBe(0);
 await blocker.getByRole('button',{name:'Close access manager'}).click();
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
 await expect(page.getByRole('button',{name:'Preview original PDF'})).toBeEnabled();
 await expect(page.getByRole('button',{name:'Retry Processing',exact:true})).toHaveCount(0);
 expect(retries).toBe(0);expect(approvals).toBe(0);
 // Simulate an externally completed recovery; the reviewer only refreshes status.
 recovered=true;
 await page.getByRole('button',{name:'Refresh',exact:true}).click();
 await expect(approve).toBeEnabled();expect(retries).toBe(0);expect(approvals).toBe(0);
 await expect(page.getByRole('button',{name:'Retry Processing',exact:true})).toHaveCount(0);
 await approve.click();await expect(page.getByText('PROCESSED · APPROVED',{exact:true})).toBeVisible();
 expect(approvals).toBe(1);
 await expect(page.getByRole('button',{name:'Manage access',exact:true})).toBeEnabled();
});

test('reviewer action buttons share fixed columns, height and spacing across document states',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const common={classification:'INTERNAL',scope:'NATIONAL',processing_status:'PROCESSED',indexed_chunks:1};
 const docs=[
  {...common,id:'p',version_id:'p1',title:'Pending alignment PDF',filename:'pending.pdf',file_format:'PDF',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',can_approve:true},
  {...common,id:'a',version_id:'a1',title:'Approved alignment DOCX',filename:'approved.docx',file_format:'DOCX',review_status:'APPROVED',approval_status:'APPROVED',can_approve:false}
 ];
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:docs,assignment_schema_ready:true,self_approval_ready:true}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.setViewportSize({width:1440,height:900});
 await page.goto('/e2e/dania-reviewer-fixture.html');
 const pending=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Pending alignment PDF',exact:true})});
 const approved=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Approved alignment DOCX',exact:true})});
 await expect(pending).toBeVisible();await expect(approved).toBeVisible();
 const groups=card=>card.locator('.dk-review-action-group > div').evaluateAll(rows=>rows.map(row=>Array.from(row.querySelectorAll(':scope > button')).map(b=>{const r=b.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}})));
 const close=(a,b)=>expect(Math.abs(a-b)).toBeLessThan(1);
 const p=await groups(pending),a=await groups(approved);
 expect(p.map(r=>r.length)).toEqual([3,2,3]);expect(a.map(r=>r.length)).toEqual([2,0,3]);
 for(const row of [...p,...a])for(let i=0;i<row.length;i++){
  close(row[i].x,p[0][i].x);close(row[i].w,p[0][0].w);close(row[i].h,40);close(row[i].y,row[0].y);
  if(i)close(row[i].x-row[i-1].x-row[i-1].w,8);
 }
 await page.setViewportSize({width:390,height:844});
 const mobile=await groups(pending);
 for(const row of mobile)for(const b of row){close(b.h,48);close(b.w,mobile[0][0].w)}
 close(mobile[0][0].x,mobile[1][0].x);close(mobile[0][1].x,mobile[1][1].x);close(mobile[0][2].x,mobile[0][0].x);
 expect(await pending.evaluate(el=>el.scrollWidth<=el.clientWidth+1)).toBeTruthy();
 await expect(approved.getByText('No pending decision',{exact:true})).toBeVisible();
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
 await page.getByRole('button',{name:'Manage access',exact:true}).click();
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

test('AI screening routes matching, uncertain and unmatched documents for human decisions',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let approved=false;
 const assessment={category:'GUIDANCE',confidence:'HIGH',summary:'Document describes supervision procedures.',reason:'Institutional oversight connection.',indicators:['Electoral supervision'],evidence:[{locator:'Page 1',quote:'Supervision procedures'}],verification:{outcome:'RELEVANT',reason:'Independent agreement',evidence:[]},coverage:{analysed:2,passages:2}};
 const uncertainAssessment={...assessment,confidence:'UNCERTAIN',reason:'The independent assessments disagree about the institutional connection.',verification:{outcome:'IRRELEVANT',reason:'Independent assessment did not confirm the connection.',evidence:[]}};
 // A confidently relevant document is already accepted and belongs in Relevant Documents.
 const base={id:'screened',version_id:'v',title:'Relevant policy',filename:'policy.pdf',document_type:'GUIDANCE',file_format:'PDF',processing_status:'PROCESSED',review_status:'APPROVED',approval_status:'APPROVED',can_approve:false,screening_status:'RELEVANT',screening_assessment:assessment,review_space:'RELEVANT'};
 const suggested={...base,id:'suggested',version_id:'s',title:'AI matched policy',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',can_approve:true};
 const unmatched={...suggested,id:'unmatched',version_id:'m',title:'BAWASLU archive catalogue',review_space:'IRRELEVANT',screening_status:'IRRELEVANT',document_type:'OTHER',screening_assessment:{...assessment,category:'OTHER',outcome:'UNMATCHED',summary:'Institutional photographic archive.',reason:'Related archive has no existing category.'}};
 const uncertain={...base,id:'uncertain',version_id:'u',title:'Uncertain policy',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',can_approve:true,screening_status:'UNCERTAIN',screening_assessment:uncertainAssessment,review_space:'PENDING'};
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(url.pathname.endsWith('/documents'))return route.fulfill({json:{documents:url.searchParams.get('space')==='PENDING'?(approved?[]:[uncertain]):url.searchParams.get('space')==='IRRELEVANT'?[unmatched]:[base,suggested],screening_ready:true,self_approval_ready:true,has_more:false}});
  if(url.pathname.endsWith('/approve')){expect(route.request().postDataJSON()).toEqual({category:'GUIDANCE',reason:'Verified substantive institutional oversight duties.'});approved=true;return route.fulfill({json:{ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('heading',{name:'Relevant policy',exact:true})).toBeVisible();
 await expect(page.getByRole('region',{name:'Document Summary'})).toHaveCount(0);
 await expect(page.getByText('Electoral supervision',{exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 const matched=page.locator('article').filter({has:page.getByRole('heading',{name:'AI matched policy',exact:true})});
 await matched.getByRole('button',{name:'Review document',exact:true}).click();
 await expect(matched.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Irrelevant',exact:true}).click();
 await expect(page.getByRole('heading',{name:'BAWASLU archive catalogue'})).toBeVisible();
 await page.getByRole('button',{name:'Review document',exact:true}).click();
 await expect(page.getByText('AI-detected category: No matching existing category')).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toHaveValue('');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeDisabled();
 await page.getByLabel('Document category',{exact:true}).selectOption('REPORT');
 await page.getByLabel('Reviewer remarks').fill('Verified original archive report.');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Uncertain policy',exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Relevant policy',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Review document',exact:true}).click();
  await expect(page.getByRole('region',{name:'Document Summary'})).toBeVisible();
 await expect(page.getByText('Electoral supervision',{exact:true})).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeDisabled();
 await page.getByLabel('Reviewer remarks').fill('Verified substantive institutional oversight duties.');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Approve',exact:true}).click();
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
 await expect(page.getByRole('heading',{name:'Already approved'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Manage departments',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByText('No documents awaiting review.',{exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Already approved'})).toHaveCount(0);
});


test('Pending Review permits verified manual approval after partial extraction',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 let approved=false,screenStatus='QUEUED';
 const doc={id:'manual',version_id:'manual-v',title:'Manual review policy',filename:'manual.pdf',document_type:'GUIDANCE',file_format:'PDF',pages:2,readable_pages:1,processing_status:'PARTIAL EXTRACTION',review_status:'PENDING_REVIEW',approval_status:'PENDING APPROVAL',review_space:'PENDING'};
 const assessment={category:'GUIDANCE',summary:'DANIA identified institutional oversight procedures.',indicators:['Electoral oversight'],review_relevance:'BAWASLU operational duties.',partial_extraction:true,summary_provisional:true,evidence:[{locator:'Page 1',quote:'Institutional oversight procedures'}]};
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(url.pathname.endsWith('/documents'))return route.fulfill({json:{documents:url.searchParams.get('space')==='PENDING'&&!approved?[{...doc,screening_status:screenStatus,ai_analysis_complete:false,ai_assessment_available:screenStatus==='INCOMPLETE',can_approve:screenStatus==='INCOMPLETE',manual_review_required:screenStatus==='INCOMPLETE',screening_assessment:screenStatus==='INCOMPLETE'?assessment:{}}]:[],screening_ready:true,self_approval_ready:true,has_more:false}});
  if(url.pathname.endsWith('/approve')){expect(route.request().postDataJSON()).toEqual({category:'SOP',reason:'Inspected original and confirmed relevance.',original_verified:true});approved=true;return route.fulfill({json:{ai_processing_allowed:true}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Pending Review',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Manual review policy'})).toBeVisible();
 await expect(page.getByText('Analyzing document…',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Review document',exact:true}).click();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeDisabled();
 await expect(page.getByRole('button',{name:'Manage access',exact:true})).toHaveCount(0);
 screenStatus='INCOMPLETE';
 await page.getByRole('button',{name:'Refresh',exact:true}).click();
 await page.getByRole('button',{name:'Review document',exact:true}).click();
 await expect(page.getByText('Generated by DANIA · Preliminary analysis',{exact:true})).toBeVisible();
 await expect(page.getByText(assessment.summary,{exact:true})).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toHaveValue('GUIDANCE');
 await page.getByLabel('Document category',{exact:true}).selectOption('SOP');
 await page.getByLabel('Reviewer remarks').fill('Inspected original and confirmed relevance.');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeDisabled();
 await page.getByRole('checkbox',{name:/I inspected the original document/}).check();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeEnabled();
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Manual review policy'})).toHaveCount(0);
});

test('upload completion popup requires both detected category and AI summary',async({page})=>{
 let uploaded=false,complete=false;
 const doc={id:'uploaded-doc',version_id:'uploaded-version',title:'New policy',filename:'new.pdf',document_type:'LEGAL',review_status:'PENDING_REVIEW',is_owner:true,ai_processing_allowed:false};
 await page.route('**/api/dania-knowledge/**',route=>{
  const p=new URL(route.request().url()).pathname;
  if(p.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  if(p.endsWith('/upload')){uploaded=true;return route.fulfill({status:201,json:{version_id:doc.version_id,review_status:'PENDING_REVIEW'}})}
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:uploaded?[{...doc,document_type:complete?'LEGAL':'OTHER',screening_status:complete?'RELEVANT':'RUNNING',ai_analysis_complete:complete,...(complete?{document_summary:'DANIA detected electoral oversight duties.'}:{})}]:[],can_upload:true,private_mode:true,screening_ready:true,has_more:false,storage_enabled:true,upload_scope:'NATIONAL'}});
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Choose File').setInputFiles({name:'new.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic')});
 await page.getByRole('button',{name:'Upload',exact:true}).click();
 await expect(page.getByRole('heading',{name:'New policy'})).toBeVisible();
 await expect(page.getByLabel('Document category',{exact:true})).toContainText('Analyzing document…');
 await expect(page.getByText('Automatic document analysis in progress',{exact:true})).toBeVisible();
 await expect(page.getByRole('dialog',{name:'Document category detected'})).toHaveCount(0);
 complete=true;
 await page.getByRole('button',{name:'Search',exact:true}).click();
 const popup=page.getByRole('dialog',{name:'Document category detected'});
 await expect(popup).toBeVisible();
 await expect(popup.getByText('Legal & Regulations',{exact:true})).toBeVisible();
 await expect(popup.getByText('DANIA detected electoral oversight duties.',{exact:true})).toBeVisible();
});


test('Document Management selects all eligible pages, cancels, confirms and preserves shared files',async({page})=>{
 const base={title:'Owned policy 1',id:'d1',version_id:'v1',filename:'policy.pdf',document_type:'GUIDANCE',issuer:'Synthetic',version_label:'v1',scope:'NATIONAL',pages:1,readable_pages:1,indexed_chunks:1,review_status:'APPROVED',is_owner:true,can_delete:true,ai_processing_allowed:true};
 let docs=[base,{...base,id:'d2',version_id:'v2',title:'Owned policy 2'},{...base,id:'shared',version_id:'vs',title:'Assigned policy',is_owner:false,can_delete:false}];
 let deletes=[];
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/reviewer/access'))return route.fulfill({status:403,json:{detail:'Not reviewer'}});
  if(path.endsWith('/manageable'))return route.fulfill({json:{documents:docs.filter(x=>x.can_delete).map(x=>({id:x.id,title:x.title}))}});
  if(path.endsWith('/deletion-history'))return route.fulfill({json:{events:deletes.flatMap(ids=>ids.map(id=>({document_id:id,actor_user_id:1,deleted_at:'2026-12-17',storage_cleaned_at:'2026-12-17'})))}});
  if(path.endsWith('/delete')){
   const body=route.request().postDataJSON(); expect(body.confirm).toBe(true);
   deletes.push(body.document_ids);docs=docs.filter(d=>!body.document_ids.includes(d.id));
   return route.fulfill({json:{deleted_count:body.document_ids.length,deleted_ids:body.document_ids}});
  }
  return route.fulfill({json:{documents:docs,document_management_ready:true,private_mode:true,reviewer_workflow:true,has_more:false}});
 });
 await page.goto(fixture);
 const management=page.getByRole('region',{name:'Document Management'});
 await expect(management).toBeVisible();
 await expect(page.getByLabel('Select Assigned policy')).toHaveCount(0);
 await page.getByLabel('Select Owned policy 1').check();
 await expect(management).toContainText('1 selected');
 await management.getByRole('button',{name:'Cancel selection'}).click();
 await expect(management).toContainText('0 selected');
 await management.getByRole('button',{name:'Select All'}).click();
 await expect(management).toContainText('2 selected');
 await management.getByRole('button',{name:'Delete Selected'}).click();
 await expect(page.getByRole('alertdialog',{name:'Confirm document deletion'})).toBeVisible();
 await page.getByRole('alertdialog').getByRole('button',{name:'Cancel',exact:true}).click();
 expect(deletes).toHaveLength(0);
 await management.getByRole('button',{name:'Delete Selected'}).click();
 await page.getByRole('alertdialog').getByRole('button',{name:'Confirm Delete',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Assigned policy',exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Owned policy 1',exact:true})).toHaveCount(0);
 expect(deletes).toEqual([['d1','d2']]);
 await management.getByRole('button',{name:'Deletion history'}).click();
 await expect(management.getByText(/d1 · Account 1/)).toBeVisible();
});
