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
  if(path.endsWith('/review')){const body=route.request().postDataJSON();expect(body.decision).toBe('APPROVE');expect(body.ai_processing_allowed).toBe(true);approved=true;return route.fulfill({json:{review_status:'APPROVED'}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Review document'}).click();
 await page.getByLabel('Reviewer-assigned authority priority (1 highest)').selectOption('2');
 await page.getByLabel(/Explicitly authorize this version/).check();
 await page.getByLabel('Review reason').fill('Synthetic review verified original');
 await page.getByRole('button',{name:'Record review decision'}).click();
 await expect(page.getByText('APPROVED · AI processing allowed')).toBeVisible();
 await expect(page.getByRole('button',{name:/BAWASLU Knowledge Assistant/})).toHaveCount(0);
 await expect(page.getByText('Filename: synthetic.pdf')).toBeVisible();
 await expect(page.getByText(/mention its filename, exact title, document ID or reference number in General Assistant/)).toBeVisible();
});
