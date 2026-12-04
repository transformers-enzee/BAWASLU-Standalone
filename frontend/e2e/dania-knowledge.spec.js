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

test('review approval remains available without separate Knowledge Assistant',async({page})=>{
 const version='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';let approved=false;
 const record={id:'doc',version_id:version,title:'Synthetic guidance',issuer:'Synthetic office',document_type:'GUIDANCE',version_label:'v1',scope:'NATIONAL',pages:1,readable_pages:1,indexed_chunks:1,filename:'synthetic.pdf',classification:'INTERNAL'};
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:[{...record,can_review:true,review_status:approved?'APPROVED':'PENDING_REVIEW',ai_processing_allowed:approved}],assistant_ready:true,can_upload:false,has_more:false}});
  if(path.endsWith('/approve')){expect(route.request().method()).toBe('POST');expect(route.request().postData()).toBeNull();approved=true;return route.fulfill({json:{review_status:'APPROVED',ai_processing_allowed:true,reviewed_by:123,reviewed_at:'2026-12-04T00:00:00Z'}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Approve',exact:true}).click();
 await expect(page.getByRole('form',{name:'Document review'})).toHaveCount(0);
 await expect(page.getByText('APPROVED · AI processing allowed',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:/BAWASLU Knowledge Assistant/})).toHaveCount(0);
 await expect(page.getByText('Filename: synthetic.pdf')).toBeVisible();
 await expect(page.getByText(/mention its filename, exact title, document ID or reference number in General Assistant/)).toBeVisible();
});

test('synthetic QA upload auto-approves with no reviewer controls',async({page})=>{
 let uploaded=false;
 const record={id:'qa-doc',version_id:'qa-version',title:'QA-1915-A.pdf',filename:'QA-1915-A.pdf',issuer:'Unspecified',document_type:'OTHER',version_label:'v1',scope:'NATIONAL',classification:'INTERNAL',pages:1,readable_pages:1,indexed_chunks:1,review_status:'APPROVED',ai_processing_allowed:true,approval_method:'AUTO_QA',processed_at:'2026-12-04T00:00:00Z',validation_results:{policy:'DANIA-QA-SYNTHETIC-V1',fixture_hash:'PASS'},can_review:false};
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:uploaded?[record]:[],qa_auto_approval:true,can_upload:true,upload_scope:'NATIONAL',has_more:false}});
  if(path.endsWith('/upload')){uploaded=true;return route.fulfill({status:201,json:record})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Document file').setInputFiles({name:'QA-1915-A.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic browser fixture')});
 await page.getByRole('button',{name:'Upload & index document'}).click();
 await expect(page.getByText('APPROVED · AI processing allowed',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await expect(page.getByText(/Automatically approved · 2026/)).toBeVisible();
 await page.getByText('Validation results',{exact:true}).click();
 await expect(page.getByText('fixture_hash: PASS',{exact:true})).toBeVisible();
});

test('approval configuration unavailable does not hide private listing, refresh, search or upload',async({page})=>{
 const queries=[];
 const record={id:'own-doc',version_id:'own-version',title:'Private recovery fixture',filename:'recovery.pdf',issuer:'Unspecified',document_type:'OTHER',version_label:'v1',scope:'NATIONAL',classification:'INTERNAL',pages:1,readable_pages:1,indexed_chunks:1,review_status:'PENDING_REVIEW',ai_processing_allowed:false,can_review:false};
 await page.route('**/api/dania-knowledge/**',route=>{
  const url=new URL(route.request().url());
  if(url.pathname.endsWith('/documents')){queries.push(url.searchParams.get('q'));return route.fulfill({json:{documents:[record],qa_auto_requested:true,qa_auto_approval:false,approval_schema_ready:false,qa_auto_reason:'Automatic approval provenance migration is not installed.',can_upload:true,has_more:false}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await expect(page.getByText('Filename: recovery.pdf')).toBeVisible();
 await expect(page.getByRole('button',{name:'Upload document',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'Refresh',exact:true}).click();
 await page.getByLabel('Search documents').fill('recovery');
 await page.getByRole('button',{name:'Search',exact:true}).click();
 await expect(page.getByText('Filename: recovery.pdf')).toBeVisible();
 expect(queries).toContain('recovery');
});

test('private system approval uses the existing interface with no reviewer controls',async({page})=>{
 let uploaded=false;
 const doc={id:'p1',version_id:'p2',title:'routine.pdf',filename:'routine.pdf',issuer:'Unspecified',document_type:'OTHER',version_label:'v1',scope:'NATIONAL',pages:1,readable_pages:1,indexed_chunks:1,review_status:'APPROVED',ai_processing_allowed:true,approval_method:'SYSTEM_AUTO',processed_at:'2026-12-04T00:00:00Z',validation_results:{embedding_algorithm:'LOCAL_HASHED_LEXICAL_V1'},can_review:false};
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:uploaded?[doc]:[],private_mode:true,system_auto_approval:true,can_upload:true,upload_scope:'NATIONAL',has_more:false}});
  if(path.endsWith('/upload')){uploaded=true;return route.fulfill({status:201,json:doc})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Document file').setInputFiles({name:'routine.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-synthetic browser fixture')});
 await page.getByRole('button',{name:'Upload & index document'}).click();
 await expect(page.getByText('APPROVED · AI processing allowed',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Approve',exact:true})).toHaveCount(0);
 await expect(page.getByText('Validation results',{exact:true})).toBeVisible();
 await page.getByText('Validation results',{exact:true}).click();
 await expect(page.getByText('embedding_algorithm: LOCAL_HASHED_LEXICAL_V1',{exact:true})).toBeVisible();
});
