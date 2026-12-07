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
 await page.getByLabel('Document file').setInputFiles({name:'synthetic.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic browser fixture')});
 await page.getByRole('button',{name:'Upload & index document'}).click();
 await expect(page.getByText('PENDING REVIEW · AI processing not allowed')).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await page.getByLabel('Search documents').fill('uniquekeyword');
 await page.getByRole('button',{name:'Search',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Synthetic regulation'})).toBeVisible();
 expect(calls.every(p=>p.startsWith('/api/dania-knowledge/'))).toBeTruthy();
 await page.screenshot({path:'dania-test-results/knowledge-desktop.png',fullPage:true});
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
 await expect(page.getByText('PENDING APPROVAL · AI processing not allowed')).toBeVisible();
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
 await expect(page.getByRole('heading',{name:'Document Management'})).toBeVisible();
 await expect(page.getByLabel('Password')).toHaveCount(0);
 await page.getByRole('button',{name:'View document'}).click();
 await expect(page.getByText('Synthetic QA marker 37 hours')).toBeVisible();
 await page.getByRole('button',{name:'Preview original PDF'}).click();
 await expect(page.getByRole('link',{name:'Open original PDF in browser'})).toHaveAttribute('href',/^blob:/);
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await expect(page.getByRole('link',{name:'Open original PDF in browser'})).toHaveCount(0);
 await expect(page.getByText('Approved · AI processing allowed for the original uploader.')).toBeVisible();
 await expect(page.getByText('PROCESSED · APPROVED',{exact:true})).toBeVisible();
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
 await expect(page.getByRole('heading',{name:'Document Management'})).toBeVisible();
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

test('reviewer assigns and revokes explicit audiences with confirmation',async({page})=>{
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const doc={id:'d',version_id:'v1',title:'Approved policy',filename:'policy.pdf',review_status:'APPROVED',approval_status:'APPROVED',processing_status:'PROCESSED',owner_user_id:1};
 let records=[],writes=[],previews=[];
 await page.route('**/api/dania-knowledge/reviewer/**',route=>{
  const p=new URL(route.request().url()).pathname,m=route.request().method();
  expect(route.request().headers().authorization).toBe('Bearer normal-dania-test');
  if(p.endsWith('/access'))return route.fulfill({json:{authorized:true,reviewer:{name:'QA',scope:'Nationwide'}}});
  if(p.endsWith('/documents'))return route.fulfill({json:{documents:[doc],assignment_schema_ready:true}});
  if(p.endsWith('/assignment-audiences'))return route.fulfill({json:{users:[{id:2,name:'Recipient',email:'qa@example.invalid'}],regions:[{code:'32',name:'Jawa Barat'}],districts:[{code:'3201',province_code:'32',name:'Bogor'}],departments:[{id:'dep',name:'Synthetic Legal',code:'SYNTH'}],department_ready:true}});
  if(p.endsWith('/assignments/batch/preview')&&m==='POST'){previews.push(route.request().postDataJSON());return route.fulfill({json:{audience_count:2,already_authorized_count:1,new_access_count:1,current_access_count:1,resulting_access_count:2,recipients:[{user_id:2,name:'Recipient',already_has_access:false}]}})}
  if(p.endsWith('/assignments/batch')&&m==='POST'){const body=route.request().postDataJSON();writes.push(body);const created=body.audiences.map((a,i)=>({...a,id:'batch'+i,grant_reason:body.reason,granted_by:1,granted_at:'2026-12-07'}));records.push(...created);return route.fulfill({status:201,json:{assignments:created}})}
  if(p.endsWith('/assignments/preview')&&m==='POST'){previews.push(route.request().postDataJSON());return route.fulfill({json:{audience_count:2,already_authorized_count:1,new_access_count:1,current_access_count:1,resulting_access_count:2,recipients:[{user_id:2,name:'Recipient',already_has_access:false}],snapshot_only:true}})}
  if(p.endsWith('/assignments')&&m==='GET')return route.fulfill({json:{document:{eligible:true,owner_user_id:1},assignments:records}});
  if(p.endsWith('/assignments')&&m==='POST'){const body=route.request().postDataJSON();writes.push(body);records.push({...body,id:'a'+writes.length,granted_by:1,granted_at:'2026-12-07',grant_reason:body.reason});return route.fulfill({status:201,json:records.at(-1)})}
  if(p.endsWith('/revoke')){const id=p.split('/').at(-2);const a=records.find(r=>r.id===id);a.revoked_at='2026-12-07';a.revoked_by=1;a.revoke_reason=route.request().postDataJSON().reason;return route.fulfill({json:a})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await page.getByRole('button',{name:'Manage access',exact:true}).click();
 await expect(page.getByText('No active distribution assignments. Owner access only.')).toBeVisible();
 await page.getByLabel('Recipient user').selectOption('2');
 await page.getByLabel('Assignment reason').fill('Individual QA');
 await page.getByRole('button',{name:'Review assignment'}).click();
 await expect(page.getByText('Newly authorized accounts',{exact:true})).toBeVisible();
 expect(writes.length).toBe(0);
 expect(previews[0]).toEqual({audience_kind:'USER',recipient_user_id:2,reason:'Individual QA'});
 await page.getByRole('button',{name:'Confirm assignment'}).click();
 await expect(page.getByText('Active assignments (1)')).toBeVisible();
 expect(writes[0]).toEqual({audience_kind:'USER',recipient_user_id:2,reason:'Individual QA'});
 await page.getByRole('button',{name:'Revoke access',exact:true}).click();
 await page.getByLabel('Revocation reason').fill('Remove access QA');
 await page.getByRole('button',{name:'Confirm revocation'}).click();
 await expect(page.getByText('Revoked assignment history (1)')).toBeVisible();
 await page.getByLabel('Audience type').selectOption('REGION');
 await expect(page.getByRole('combobox',{name:'Province',exact:true})).toBeVisible();
 await page.getByRole('combobox',{name:'Province',exact:true}).selectOption('32');
 await expect(page.getByRole('combobox',{name:'Kabupaten/Kota',exact:true})).toBeEnabled();
 await page.getByRole('combobox',{name:'Kabupaten/Kota',exact:true}).selectOption('3201');
 await page.getByLabel('Assignment reason').fill('Regional QA');
 await page.getByRole('button',{name:'Review assignment'}).click();
 await page.getByRole('button',{name:'Confirm assignment'}).click();
 await expect(page.getByText('Active assignments (1)')).toBeVisible();
 expect(writes[1]).toEqual({audience_kind:'REGION',region_province_code:'32',region_regency_code:'3201',reason:'Regional QA'});
 await page.getByLabel('Audience type').selectOption('DEPARTMENT');
 await expect(page.getByRole('combobox',{name:'Department',exact:true})).toBeVisible();
 await page.getByRole('combobox',{name:'Department',exact:true}).selectOption('dep');
 await page.getByLabel('Assignment reason').fill('Department QA');
 await page.getByRole('button',{name:'Review assignment'}).click();
 await page.getByRole('button',{name:'Confirm assignment'}).click();
 await expect(page.getByText('Active assignments (2)')).toBeVisible();
 expect(writes[2]).toEqual({audience_kind:'DEPARTMENT',department_id:'dep',reason:'Department QA'});
 await page.getByLabel('Audience type').selectOption('ALL_USERS');
 await page.getByLabel('Assignment reason').fill('National QA');
 await expect(page.getByRole('button',{name:'Review assignment'})).toBeDisabled();
 await page.getByLabel('I confirm institution-wide access for all authorized DANIA users.').check();
 await page.getByRole('button',{name:'Review assignment'}).click();
 await page.getByRole('button',{name:'Confirm assignment'}).click();
 await expect(page.getByText('Active assignments (3)')).toBeVisible();
 expect(writes[3]).toEqual({audience_kind:'ALL_USERS',confirm_all:true,reason:'National QA'});
 expect(previews).toEqual(writes);
 await page.getByLabel('Audience type').selectOption('USER');
 await page.getByLabel('Recipient user').selectOption('2');
 await page.getByRole('button',{name:'Add to selection'}).click();
 await page.getByLabel('Audience type').selectOption('REGION');
 await page.getByRole('combobox',{name:'Province',exact:true}).selectOption('32');
 await page.getByRole('button',{name:'Add to selection'}).click();
 await page.getByLabel('Assignment reason').fill('Combined QA');
 await expect(page.getByText('Combined audience selection (2)',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Review combined assignment'}).click();
 expect(writes.length).toBe(4);
 await page.getByRole('button',{name:'Confirm assignment'}).click();
 await expect(page.getByText('Active assignments (5)',{exact:true})).toBeVisible();
 expect(writes[4]).toEqual({reason:'Combined QA',audiences:[{audience_kind:'USER',recipient_user_id:2},{audience_kind:'REGION',region_province_code:'32',region_regency_code:''}]});
 expect(previews).toEqual(writes);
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
 await expect(page.getByText('PROCESSED · REJECTED',{exact:true})).toBeVisible();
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
 await page.getByRole('button',{name:'Manage departments',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Department Administration'})).toBeVisible();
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
