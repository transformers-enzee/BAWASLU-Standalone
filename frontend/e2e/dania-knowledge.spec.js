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
 await expect(page.getByRole('button',{name:/BAWASLU Knowledge Assistant/})).toBeDisabled();
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByLabel('Document title').fill('Synthetic regulation');
 await page.getByLabel('Issuing authority').fill('Synthetic office');
 await page.getByLabel('Recorded version').fill('v1');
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

test('review approval enables institutional question with real citation references in embedded UI',async({page})=>{
 const version='aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa';let approved=false;let asks=[];
 const record={id:'doc',version_id:version,title:'Synthetic guidance',issuer:'Synthetic office',document_type:'GUIDANCE',version_label:'v1',scope:'NATIONAL',pages:1,readable_pages:1,indexed_chunks:1,filename:'synthetic.pdf',classification:'INTERNAL'};
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:[{...record,can_review:true,review_status:approved?'APPROVED':'PENDING_REVIEW',ai_processing_allowed:approved,authority_rank:approved?2:null}],assistant_ready:true,can_upload:false,has_more:false}});
  if(path.endsWith('/capabilities'))return route.fulfill({json:{unified_enabled:true,document_processing_allowed:true,internal_processing_allowed:false,model_configured:true}});
  if(path.endsWith('/review')){const body=route.request().postDataJSON();expect(body.decision).toBe('APPROVE');expect(body.ai_processing_allowed).toBe(true);approved=true;return route.fulfill({json:{review_status:'APPROVED'}})}
  if(path.endsWith('/ask')){asks.push(route.request().postDataJSON());return route.fulfill({json:{status:'COMPLETE',selected_sources:['DOCUMENTS'],source_status:{WEB:'NOT_SELECTED',DOCUMENTS:'AVAILABLE',INTERNAL:'NOT_SELECTED'},findings:[{group:'DOCUMENTS',text:'Synthetic institutional answer',evidence:[{id:'D1',quote:'Synthetic exact evidence'}]}],limitations:[],sources:[{id:'D1',group:'DOCUMENTS',title:record.title,version:'v1',version_id:version,publisher:record.issuer,locator:'Page 1',excerpt:'Synthetic exact evidence',status:'APPROVED'}]}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}})
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:'Review document'}).click();
 await page.getByLabel('Reviewer-assigned authority priority (1 highest)').selectOption('2');
 await page.getByLabel(/Explicitly authorize this version/).check();
 await page.getByLabel('Review reason').fill('Synthetic review verified original');
 await page.getByRole('button',{name:'Record review decision'}).click();
 await expect(page.getByText('APPROVED · AI processing allowed')).toBeVisible();
 await page.getByLabel('Select for AI').check();
 await page.getByRole('button',{name:/BAWASLU Knowledge Assistant/}).click();
 await expect(page.getByLabel('Answer sources')).toHaveValue('DOCUMENTS_ONLY');
 await page.getByLabel('Ask a question').fill('Summarize the selected document');
 await page.getByRole('button',{name:'Ask DANIA AI across selected sources'}).click();
 await expect(page.getByText('Synthetic institutional answer')).toBeVisible();
 await expect(page.getByText('[D1] Synthetic guidance · Page 1')).toBeVisible();
 expect(asks[0].version_ids).toEqual([version]);expect(asks[0].source_mode).toBe('DOCUMENTS_ONLY');
 await page.getByLabel('Answer sources').selectOption('WEB_ONLY');
 await expect(page.getByText('Synthetic institutional answer')).toHaveCount(0);
 await page.getByLabel('Ask a question').fill('General question');
 await page.getByRole('button',{name:'Ask DANIA AI across selected sources'}).click();
 expect(asks[1].version_ids).toEqual([]);
});


test('mixed sources show verified partial findings, unique citations and no disabled token field',async({page})=>{
 let asks=[];
 await page.route('**/api/dania-knowledge/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path.endsWith('/documents'))return route.fulfill({json:{documents:[],can_upload:false,assistant_ready:true,has_more:false}});
  if(path.endsWith('/capabilities'))return route.fulfill({json:{unified_enabled:true,document_processing_allowed:true,internal_processing_allowed:false,model_configured:true}});
  if(path.endsWith('/ask')){asks.push(route.request().postDataJSON());return route.fulfill({json:{status:'PARTIAL',selected_sources:['WEB','DOCUMENTS'],source_status:{WEB:'READ_SOURCES_AVAILABLE',DOCUMENTS:'NO_ELIGIBLE_PASSAGES',INTERNAL:'NOT_SELECTED'},findings:[{group:'WEB',text:'Synthetic public answer',evidence:[{id:'W1',quote:'Synthetic first quote'},{id:'W1',quote:'Synthetic second quote'}]}],limitations:['No comparison is possible.'],sources:[{id:'W1',group:'WEB',title:'Public reference',locator:'Read public page',url:'https://example.invalid/source',excerpt:'Synthetic first quote. Synthetic second quote.'}]}})}
  return route.fulfill({status:404,json:{detail:'Unexpected route'}});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:/BAWASLU Knowledge Assistant/}).click();
 await page.getByLabel('Answer sources').selectOption('AUTO');
 await expect(page.getByLabel(/Separate public-safe search query/)).toHaveCount(0);
 await expect(page.getByLabel(/Authorized upstream officer session/)).toHaveCount(0);
 await page.getByLabel('Answer sources').selectOption('WEB_DOCUMENTS');
 await page.getByLabel(/Separate public-safe search query/).fill('General public practices');
 await page.getByLabel(/I confirm this separate query/).check();
 await page.getByLabel('Ask a question').fill('Compare approved documents with public practices');
 await page.getByRole('button',{name:'Ask DANIA AI across selected sources'}).click();
 await expect(page.getByText(/Partial evidence-grounded answer/)).toBeVisible();
 await expect(page.getByText('Synthetic public answer')).toBeVisible();
 await expect(page.getByRole('link',{name:'[W1]',exact:true})).toHaveCount(1);
 expect(asks[0].internal_token).toBe('');
 expect(asks[0].public_query_confirmed).toBe(true);
 await page.getByLabel('Answer sources').selectOption('ALL');
 await expect(page.getByText('Internal processing is not enabled by the administrator.')).toBeVisible();
 await expect(page.getByLabel(/Authorized upstream officer session/)).toHaveCount(0);
});
