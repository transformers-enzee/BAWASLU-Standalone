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
 await page.getByRole('button',{name:'Manage documents'}).click();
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
 await expect(page.getByRole('button',{name:'Manage documents'})).toHaveCount(0);
 await page.goto('/e2e/dania-reviewer-fixture.html');
 await expect(page.getByRole('alert')).toContainText('Authorized Reviewer');
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
});
