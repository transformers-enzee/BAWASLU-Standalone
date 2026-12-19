import {test,expect} from '@playwright/test';
const fixture='/e2e/dania-fixture.html';
const saved=['First','Second','Third','Fourth'].map((x,i)=>({id:String(i+1),title:x+' research',updated_at:'2026-12-02T00:00:00Z'}));
const turn='a'.repeat(32);
async function expectCitedProse(locator,prose,ids){
 await expect(locator).toBeVisible();
 const text=await locator.evaluate(node=>{const copy=node.cloneNode(true);copy.querySelectorAll('[data-testid="dania-citation-cluster"]').forEach(c=>c.remove());return copy.textContent.trim()});
 expect(text).toBe(prose);
 for(const id of ids)await expect(locator.locator('a[data-citation-id="'+id+'"]')).toHaveCount(1);
}
function answer(body){return {assistant:'DANIA AI',turn_id:turn,conversation_id:body.conversationId,mode:body.mode,action_mode:body.actionMode,source_mode:body.sourceMode,answer:{title:'Synthetic answer',body:'Verified synthetic answer [[WEB-TEST-1]].',draft:'',table:{},open_questions:[],follow_up_suggestions:['What evidence would challenge this finding?','How could this synthetic finding be verified?','Which limitations affect this conclusion?']},research_trail:{sources:[{id:'WEB-TEST-1',type:'PUBLIC_REPORT',title:'Synthetic source',url:'https://example.org/report',read_status:'READ'}],warnings:[],attempts:[],read_public_count:1},save_status:'SAVED',saved_chat_id:'1'};}
async function mock(page,requests){
 await page.route('**/api/**',route=>{
  const p=new URL(route.request().url()).pathname,method=route.request().method();
  const reply=data=>route.fulfill({json:data});
  if(p==='/api/dania-ai/saved'&&method==='GET')return reply({saved_chats:saved});
  if(p==='/api/dania-ai/shared')return reply({shares:[]});
  if(p==='/api/dania-ai/saved/1')return reply({id:'1',conversation_id:'first-conversation',messages:[{role:'user',text:'Preventive measures question'},{role:'assistant',data:{...answer({conversationId:'first-conversation',mode:'GENERAL_RESEARCH',actionMode:'MANAGEMENT',sourceMode:'WEB_ONLY'}),answer:{body:'Preventive measures answer',follow_up_suggestions:['How can prevention be improved?']}}}]});
  if(p==='/api/dania-ai/saved/2')return reply({id:'2',conversation_id:'second-conversation',messages:[{role:'user',text:'Summarise my document'},{role:'assistant',data:{...answer({conversationId:'second-conversation',mode:'GENERAL_RESEARCH',actionMode:'MANAGEMENT',sourceMode:'WEB_ONLY'}),answer:{body:'Document uncertainty answer',follow_up_suggestions:['Which document limitations matter?']}}}]});
  if(p==='/api/dania-ai/saved/3')return reply({id:'3',conversation_id:'legacy-conversation',messages:[{role:'user',text:'Legacy question'},{role:'assistant',data:{...answer({conversationId:'legacy-conversation',mode:'BAWASLU_ACTION',actionMode:'MANAGEMENT',sourceMode:'WEB_ONLY'}),answer:{body:'Legacy answer'}}}]});
  if(p==='/api/dania-ai/saved/4')return reply({id:'4',conversation_id:'saved-conversation',messages:[{role:'user',text:'Archived question'},{role:'assistant',data:answer({conversationId:'saved-conversation',mode:'GENERAL_RESEARCH',actionMode:'MANAGEMENT',sourceMode:'WEB_ONLY'})}]});
  if(p==='/api/dania-ai/saved/1/response-action'){const body=route.request().postDataJSON();return reply({conversation_id:body.conversationId,turn_id:body.turnId,variant:{key:body.action+(body.language?':'+body.language:''),label:body.action==='translate'?'Translation — '+body.language:'Summary',text:'Transformed synthetic answer'}});}
  if(p==='/api/dania-ai/chat'){const body=route.request().postDataJSON();requests.push(body);return reply(answer(body));}
  if(p==='/api/dania-ai/upload')return reply({attachment:{id:'a1',title:'analysis.txt',kind:'DOCUMENT',status:'READY'}});
  if(p.startsWith('/api/dania-ai/attachments/')&&method==='DELETE')return reply({removed:true});
  if(p.startsWith('/api/dania-ai/conversation/')&&method==='DELETE')return reply({ok:true});
  return route.fulfill({status:404,json:{detail:'Unmocked API '+p}});
 });
}
test('desktop history search, collapse, reopen and welcome example',async({page})=>{
 await page.setViewportSize({width:1440,height:900});await mock(page,[]);await page.goto(fixture);
 await expect(page.getByTestId('dania-welcome')).toBeVisible();
 await expect(page.getByTestId('dania-saved-chat-item')).toHaveCount(3);
 await page.getByLabel('Search saved chats').fill('Fourth');
 await expect(page.getByTestId('dania-saved-chat-item')).toHaveCount(1);
 await page.getByRole('button',{name:'Open saved chat Fourth research'}).click();
 await expect(page.getByText('Archived question')).toBeVisible();
 await page.getByTestId('dania-history-toggle').click();
 await expect(page.getByTestId('dania-saved-chats')).toBeHidden();
 await page.getByTestId('dania-history-toggle').click();
 await expect(page.getByTestId('dania-saved-chats')).toBeVisible();
 await page.getByTestId('dania-new-chat-header').click();
 await page.getByRole('button',{name:/Research a topic/}).click();
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue(/urban heat islands/);
 await page.screenshot({path:'dania-test-results/desktop.png',fullPage:true});
});
test('chat retains source selection, followup reference and attachment behavior',async({page})=>{
 const requests=[];await page.setViewportSize({width:1440,height:900});await mock(page,requests);await page.goto(fixture);
 await page.locator('input[type=file]').setInputFiles({name:'analysis.txt',mimeType:'text/plain',buffer:Buffer.from('Synthetic data')});
 await expect(page.getByTestId('dania-attachments')).toContainText('analysis.txt');
 await expect(page.getByTestId('dania-use-bawaslu')).toHaveCount(0);
 await expect(page.getByTestId('dania-modes').getByRole('button')).toHaveCount(1);
 await expect(page.getByTestId('dania-modes').getByRole('button',{name:/General Research/})).toHaveAttribute('aria-pressed','true');
 await expect(page.getByTestId('dania-source-modes').getByRole('button')).toHaveCount(3);
 await expect(page.getByTestId('dania-source-modes').getByRole('button',{name:/^Web only/})).toHaveAttribute('aria-pressed','true');
 await expect(page.getByTestId('dania-source-modes').getByRole('button',{name:/^Default/})).toHaveCount(0);
 await page.getByTestId('dania-source-modes').getByRole('button',{name:/Web \+ SmartRadar/}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Assess a synthetic source.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Verified synthetic answer');
 await expect(page.getByTestId('dania-save-status')).toContainText('Saved automatically');
 await page.getByRole('button',{name:'Challenge finding'}).click();
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue(/Challenge this conclusion/);
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-answer')).toHaveCount(2);
 expect(requests[1].referenceTurnId).toBe(turn);
 expect(requests[1].conversationId).toBe(requests[0].conversationId);
 expect(requests[0].sourceMode).toBe('WEB_SMARTRADAR');
 expect(requests[0].mode).toBe('GENERAL_RESEARCH');
 await page.getByRole('button',{name:'Remove analysis.txt'}).click();
 await expect(page.getByTestId('dania-attachments')).toHaveCount(0);
});
test('mobile history and composer in normal flow',async({page})=>{
 await page.setViewportSize({width:390,height:844});await mock(page,[]);await page.goto(fixture);
 await expect(page.getByTestId('dania-history-toggle')).toHaveAttribute('aria-expanded','false');
 await page.getByTestId('dania-history-toggle').click();
 await expect(page.getByTestId('dania-saved-chats')).toBeVisible();
 await page.getByTestId('dania-history-toggle').click();
 await expect(page.getByTestId('dania-welcome')).toBeVisible();
 await expect(page.getByTestId('dania-composer')).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await page.screenshot({path:'dania-test-results/mobile.png',fullPage:true});
});

test('contextual suggestions populate composer without automatic submission and preserve reference',async({page})=>{
 const requests=[];await page.setViewportSize({width:1440,height:900});await mock(page,requests);await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Assess synthetic evidence.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const suggestions=page.getByTestId('dania-follow-up-suggestions');
 await expect(suggestions.getByRole('button')).toHaveCount(3);
 await suggestions.getByRole('button',{name:'What evidence would challenge this finding?'}).click();
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('What evidence would challenge this finding?');
 expect(requests.length).toBe(1);
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-answer')).toHaveCount(2);
 expect(requests[1].referenceTurnId).toBe(turn);
 expect(requests[1].conversationId).toBe(requests[0].conversationId);
 expect(requests[1].sourceMode).toBe(requests[0].sourceMode);
});

test('history switches answer and composer suggestions together; legacy and new chats clear old suggestions',async({page})=>{
 await page.setViewportSize({width:1440,height:900});await mock(page,[]);await page.goto(fixture);
 await page.getByRole('button',{name:'Open saved chat First research'}).click();
 await expect(page.getByTestId('dania-active-chat')).toHaveText('First research');
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 await expect(page.getByTestId('dania-follow-up-suggestions')).toContainText('How can prevention be improved?');
 await page.getByRole('button',{name:'How can prevention be improved?'}).click();
 await page.getByRole('button',{name:'Open saved chat Second research'}).click();
 await expect(page.getByTestId('dania-active-chat')).toHaveText('Second research');
 await expect(page.getByTestId('dania-answer')).toContainText('Document uncertainty answer');
 await expect(page.getByTestId('dania-answer')).not.toContainText('Preventive measures answer');
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('');
 await expect(page.getByTestId('dania-composer').getByTestId('dania-follow-up-suggestions')).toContainText('Which document limitations matter?');
 await expect(page.getByRole('button',{name:'How can prevention be improved?'})).toHaveCount(0);
 expect(await page.evaluate(()=>document.querySelector('[data-testid=dania-follow-up-suggestions]').compareDocumentPosition(document.querySelector('textarea[aria-label="Ask SMARTR AI"]'))&Node.DOCUMENT_POSITION_FOLLOWING)).toBeTruthy();
 await page.getByRole('button',{name:'Open saved chat Third research'}).click();
 await expect(page.getByTestId('dania-modes').getByRole('button',{name:/General Research/})).toHaveAttribute('aria-pressed','true');
 await expect(page.getByTestId('dania-use-bawaslu')).toHaveCount(0);
 await expect(page.getByTestId('dania-suggestions-empty')).toBeVisible();
 await expect(page.getByRole('button',{name:'Which document limitations matter?'})).toHaveCount(0);
 await page.getByTestId('dania-new-chat-header').click();
 await expect(page.getByTestId('dania-follow-up-suggestions')).toHaveCount(0);
 await expect(page.getByTestId('dania-welcome')).toBeVisible();
});


test('response actions preserve original and restore it; translation is explicit',async({page})=>{
 await page.setViewportSize({width:1440,height:900});await mock(page,[]);await page.goto(fixture);
 await page.getByRole('button',{name:'Open saved chat First research'}).click();
 const bar=page.getByTestId('dania-response-actions');
 await bar.getByRole('button',{name:'Summarize',exact:true}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Transformed synthetic answer');
 await bar.getByRole('button',{name:'Restore original'}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 await bar.getByRole('button',{name:'Translate',exact:true}).click();
 await bar.getByLabel('Translation language').selectOption('Indonesian');
 await bar.getByRole('button',{name:'Apply translation'}).click();
 await expect(page.getByTestId('dania-variant-label')).toContainText('Translation — Indonesian');
 await page.getByRole('button',{name:'Open saved chat Second research'}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Document uncertainty answer');
 await expect(page.getByTestId('dania-variant-label')).toHaveCount(0);
});
test('history titles have independent width and compact action rows',async({page})=>{
 await page.setViewportSize({width:1440,height:900});await mock(page,[]);
 await page.route('**/api/dania-ai/saved',route=>route.fulfill({json:{saved_chats:[{id:'1',title:'Ringkasan Dokumen dan Ketidakpastian Utama untuk analisis',updated_at:'2026-12-02T00:00:00Z'}]}}));
 await page.goto(fixture);
 const card=page.getByTestId('dania-saved-chat-item');
 await expect(card).toBeVisible();
 const bounds=await card.evaluate(el=>{const title=el.querySelector('.dania-history-title').getBoundingClientRect(),actions=el.querySelector('.dania-history-actions').getBoundingClientRect();return {width:title.width,nonOverlap:title.bottom<=actions.top,height:el.getBoundingClientRect().height}});
 expect(bounds.width).toBeGreaterThan(120);expect(bounds.nonOverlap).toBe(true);expect(bounds.height).toBeLessThan(120);
});


for(const viewport of [{width:1775,height:864},{width:1280,height:800}]){
 test('answer-first layout with full suggestions and attachment notice at '+viewport.width+'x'+viewport.height,async({page})=>{
  await page.setViewportSize(viewport);await mock(page,[]);
  await page.route('**/api/dania-ai/saved/4',route=>{
   const cid='saved-conversation';
   const response=answer({conversationId:cid,mode:'GENERAL_RESEARCH',actionMode:'MANAGEMENT',sourceMode:'WEB_ONLY'});
   response.answer.body=Array.from({length:35},(_,i)=>'Paragraph '+(i+1)+': Synthetic evidence and limitations. This is a long reading sample for layout testing.').join('\n\n');
   response.answer.follow_up_suggestions=['What evidence would challenge this finding?','How could the synthetic findings be verified using independent evidence?','Which limitations affect this conclusion and its practical application?','What alternative interpretation deserves closer examination?'];
   return route.fulfill({json:{id:'4',conversation_id:cid,attachments_note:'Previously uploaded files are not retained. Reattach them if needed.',messages:[{role:'user',text:'Long reading sample'},{role:'assistant',data:response}]}});
  });
  await page.goto(fixture);
  // Approximate the actual BAWASLU shell/sidebar width in this isolated fixture.
  await page.locator('#root').evaluate(el=>{el.style.marginLeft='250px';el.style.padding='20px'});
  await page.getByLabel('Search saved chats').fill('Fourth');
  await page.getByRole('button',{name:'Open saved chat Fourth research'}).click();
  await expect(page.getByTestId('dania-answer')).toContainText('Paragraph 35');
  await expect(page.getByTestId('dania-follow-up-suggestions').getByRole('button')).toHaveCount(4);
  const layout=await page.evaluate(()=>{
   const thread=document.querySelector('.dania-thread'),composer=document.querySelector('.dania-composer');
   const t=thread.getBoundingClientRect(),c=composer.getBoundingClientRect();
   const input=composer.querySelector('textarea[aria-label="Ask SMARTR AI"]').getBoundingClientRect();
   const send=composer.querySelector('button[type="submit"]').getBoundingClientRect();
   const questions=[...composer.querySelectorAll('[data-testid="dania-follow-up-suggestions"] button')].map(b=>b.getBoundingClientRect());
   return {answerHeight:t.height,composerHeight:c.height,nonOverlap:t.bottom<=c.top,inputHeight:input.height,
    inputInside:input.top>=c.top&&input.bottom<=c.bottom,sendInside:send.top>=c.top&&send.bottom<=c.bottom,
    questionsAbove:questions.every(q=>q.bottom<=input.top&&q.top>=c.top),
    noHorizontalOverflow:document.documentElement.scrollWidth<=innerWidth+1,canScroll:thread.scrollHeight>thread.clientHeight,
    composerUnclipped:composer.scrollHeight<=composer.clientHeight+2};
  });
  expect(layout.answerHeight).toBeGreaterThanOrEqual(380);
  expect(layout.answerHeight).toBeGreaterThan(layout.composerHeight*(viewport.width===1775?1.3:1));
  expect(layout.nonOverlap&&layout.inputInside&&layout.sendInside&&layout.questionsAbove&&layout.noHorizontalOverflow&&layout.canScroll&&layout.composerUnclipped).toBeTruthy();
  expect(layout.inputHeight).toBeGreaterThanOrEqual(58);
  await page.getByRole('button',{name:'What evidence would challenge this finding?'}).click();
  await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('What evidence would challenge this finding?');
  await page.locator('.dania-thread').evaluate(el=>{el.scrollTop=el.scrollHeight});
  expect(await page.locator('.dania-thread').evaluate(el=>el.scrollTop)).toBeGreaterThan(0);
  await page.screenshot({path:'dania-test-results/answer-first-'+viewport.width+'.png',fullPage:true});
 });
}


test('embedded Knowledge Depository preserves chat, draft, permissions and private API boundaries',async({page})=>{
 const requests=[];let allowed=true;let knowledgeReads=0;await page.setViewportSize({width:1440,height:900});await mock(page,requests);
 await page.route('**/api/dania-knowledge/documents*',route=>{
  knowledgeReads++;
  if(!allowed)return route.fulfill({status:403,json:{detail:'Active officer access required'}});
  return route.fulfill({json:{documents:[{id:'doc-private',version_id:'version-private',title:'Institutional document',issuer:'Synthetic QA',document_type:'GUIDANCE',scope:'NATIONAL',version_label:'v1',pages:1,readable_pages:1,indexed_chunks:1,review_status:'PENDING_REVIEW',ai_processing_allowed:false,filename:'test.pdf'}],can_upload:true,upload_scope:'NATIONAL',has_more:false,assistant_ready:false}});
 });
 await page.goto(fixture+'?knowledge=1');
 const chat=page.getByRole('tab',{name:'GENERAL ASSISTANT (WORLDWIDE)',exact:true}),knowledge=page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY',exact:true});
 await expect(chat).toHaveAttribute('aria-selected','true');
 await expect(page.getByTestId('dania-welcome')).toBeVisible();expect(knowledgeReads).toBe(0);
 await page.getByRole('button',{name:'Open saved chat First research'}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Keep this unsent draft');
 await knowledge.click();
 await expect(page.getByRole('heading',{name:'Institutional document',exact:true})).toBeVisible();
 await expect(page.getByTestId('dania-answer')).toBeHidden();
 await expect(page.getByRole('button',{name:/BAWASLU Knowledge Assistant/})).toHaveCount(0);
 await page.getByRole('button',{name:'Upload document',exact:true}).click();
 await page.getByText('Additional document details (optional)',{exact:true}).click();
 await page.getByLabel('Document title').fill('Unsubmitted institutional metadata');
 await chat.click();
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('Keep this unsent draft');
 await expect(page.getByTestId('dania-active-chat')).toHaveText('First research');
 await knowledge.click();
 await expect(page.getByLabel('Choose File')).toBeVisible();
 await expect(page.getByLabel('Choose Category')).toHaveCount(0);
 await expect(page.getByLabel('Document title')).toHaveValue('Unsubmitted institutional metadata');
 expect(knowledgeReads).toBeGreaterThanOrEqual(2);
 await chat.click();allowed=false;await knowledge.click();
 await expect(page.getByRole('alert')).toContainText('Active officer access required');
 await expect(page.getByRole('heading',{name:'Institutional document',exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Upload document',exact:true})).toHaveCount(0);
 await chat.click();
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('Keep this unsent draft');
 expect(requests.length).toBe(0);
 await page.screenshot({path:'dania-test-results/integrated-chat.png',fullPage:true});
});
test('both tabs remain visible before setup without fetching institutional data; shared research stays read-only',async({page})=>{
 const requests=[];let knowledgeReads=0;
 await mock(page,requests);
 await page.route('**/api/dania-knowledge/**',route=>{knowledgeReads++;return route.fulfill({status:403,json:{detail:'Disabled'}})});
 await page.goto(fixture);
 const chat=page.getByRole('tab',{name:'GENERAL ASSISTANT (WORLDWIDE)',exact:true});
 const knowledge=page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY',exact:true});
 await expect(chat).toHaveAttribute('aria-selected','true');
 await expect(knowledge).toBeVisible();
 await expect(page.getByTestId('dania-welcome')).toBeVisible();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Keep the existing prompt');
 await knowledge.click();
 await expect(page.getByRole('region',{name:'Knowledge Depository setup'})).toBeVisible();
 await expect(page.getByText('Institutional document access is not enabled in this environment.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Upload document',exact:true})).toHaveCount(0);
 expect(knowledgeReads).toBe(0);
 await page.getByRole('button',{name:'Return to General Assistant'}).click();
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('Keep the existing prompt');
 expect(requests.length).toBe(0);
 await page.route('**/api/dania-ai/shared/view/synthetic',route=>route.fulfill({status:403,json:{detail:'Share unavailable'}}));
 await page.goto(fixture+'?knowledge=1&share=synthetic');
 await expect(page.getByRole('heading',{name:/Shared research/})).toBeVisible();
 await expect(page.getByRole('tablist',{name:'SMARTR AI features'})).toHaveCount(0);
 expect(knowledgeReads).toBe(0);
});
test('embedded panel opens from legacy destination and is keyboard accessible on mobile',async({page})=>{
 await page.setViewportSize({width:390,height:844});await mock(page,[]);
 await page.route('**/api/dania-knowledge/documents*',route=>route.fulfill({json:{documents:[],can_upload:false,assistant_ready:false,has_more:false}}));
 await page.goto(fixture+'?knowledge=1&panel=knowledge');
 const knowledge=page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY',exact:true}),chat=page.getByRole('tab',{name:'GENERAL ASSISTANT (WORLDWIDE)',exact:true});
 await expect(knowledge).toHaveAttribute('aria-selected','true');
 await expect(page.getByText('No accessible matching documents.')).toBeVisible();
 const a=await chat.boundingBox(),b=await knowledge.boundingBox();
 expect(Math.abs(a.y-b.y)).toBeLessThan(2);
 expect(Math.abs(a.width-b.width)).toBeLessThan(2);
 expect(a.x+a.width).toBeLessThanOrEqual(b.x);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBeTruthy();
 await page.screenshot({path:'dania-test-results/integrated-knowledge-mobile.png',fullPage:true});
 await knowledge.focus();await knowledge.press('ArrowLeft');
 await expect(chat).toHaveAttribute('aria-selected','true');
 await expect(chat).toBeFocused();
 await expect(page.getByTestId('dania-welcome')).toBeVisible();
});

test('private document answer is displayed inside normal DANIA chat without a separate assistant',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();requests.push(body);
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'a'.repeat(32),source_mode:body.sourceMode,save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{status:'COMPLETE',findings:[{group:'DOCUMENTS',text:'Synthetic private answer',evidence:[{id:'D1',quote:'Synthetic exact evidence'}]}],sources:[{id:'D1',group:'DOCUMENTS',title:'Private file',filename:'synthetic.pdf',locator:'Page 1',excerpt:'Synthetic exact evidence'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await expect(page.getByRole('button',{name:/Unified Intelligence — Auto/})).toHaveCount(0);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Summarize synthetic.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-private-answer')).toContainText('Synthetic private answer');
 await expect(page.getByTestId('dania-private-answer')).toContainText('synthetic.pdf · Page 1');
 await expect(page.getByTestId('dania-share-chat')).toBeDisabled();
 expect(requests[0].question).toBe('Summarize synthetic.pdf');
});

test('Ask DANIA hands off an authorized exact version without submitting or losing chat history',async({page})=>{
 const requests=[];await page.setViewportSize({width:1440,height:900});await mock(page,requests);
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','normal-dania-test'));
 const version='12345678-1234-1234-1234-123456789abc';
 await page.route('**/api/dania-knowledge/documents*',route=>route.fulfill({json:{documents:[
  {id:'d1',version_id:version,title:'Assigned policy',filename:'policy.pdf',review_status:'APPROVED',ai_processing_allowed:true,can_ask_dania:true,is_owner:false,owner_user_id:2,access_paths:['REGION','DEPARTMENT']},
  {id:'d2',version_id:'22345678-1234-1234-1234-123456789abc',title:'Pending policy',filename:'pending.pdf',review_status:'PENDING_REVIEW',ai_processing_allowed:false,can_ask_dania:false,is_owner:true,access_paths:['OWNER']}
 ],assistant_ready:true,private_mode:true,reviewer_workflow:true,has_more:false}}));
 await page.goto(fixture+'?knowledge=1');
 await page.getByRole('button',{name:'Open saved chat First research'}).click();
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 const chat=page.getByRole('tab',{name:'GENERAL ASSISTANT (WORLDWIDE)',exact:true}),knowledge=page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY',exact:true});
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Keep this draft');
 await knowledge.click();
 const assignedDetails=page.getByRole('article').filter({has:page.getByRole('heading',{name:'Assigned policy',exact:true})}).getByTestId('dk-document-details');
 const accessPath=assignedDetails.getByText('Access via: Regional assignment · Department assignment',{exact:true});
 await expect(accessPath).toBeHidden();
 await assignedDetails.getByText('Document details',{exact:true}).click();
 await expect(accessPath).toBeVisible();
 await expect(page.getByRole('button',{name:'Ask DANIA about Pending policy'})).toBeDisabled();
 page.once('dialog',dialog=>dialog.dismiss());
 await page.getByRole('button',{name:'Ask DANIA about Assigned policy'}).click();
 await expect(knowledge).toHaveAttribute('aria-selected','true');
 await chat.click();await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('Keep this draft');
 await knowledge.click();page.once('dialog',dialog=>dialog.accept());
 await page.getByRole('button',{name:'Ask DANIA about Assigned policy'}).click();
 await expect(chat).toHaveAttribute('aria-selected','true');
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toHaveValue('Based on document version ID '+version+', please explain the main requirements.');
 await expect(page.getByTestId('dania-answer')).toContainText('Preventive measures answer');
 expect(requests.length).toBe(0);
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect.poll(()=>requests.length).toBe(1);
 expect(requests[0].question).toContain(version);
 expect(requests[0].referenceTurnId).toBeNull();
 expect(requests[0].conversationId).toBe('first-conversation');
});


test('private mixed answer presents independently verified conflict and both evidence references',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();requests.push(body);
  const d={id:'D1',quote:'Synthetic policy requires 24 hours.'},w={id:'W1',quote:'Public guidance specifies 48 hours.'};
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'b'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',mixed_sections:true,findings:[{group:'DOCUMENTS',text:d.quote,evidence:[d]},{group:'WEB',text:w.quote,evidence:[w]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2',excerpt:d.quote},{id:'W1',group:'WEB',title:'Public guidance',locator:'Read public page',url:'https://example.invalid/guidance',excerpt:w.quote}],
   source_comparison:{status:'VERIFIED',comparisons:[{relation:'CONFLICT',group:'COMPARISON',text:'The two sources specify different review periods.',evidence:[d,w]}]},limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const answer=page.getByTestId('dania-private-answer');
 await expect(answer).toContainText('Synthetic policy requires 24 hours.');
 await expect(answer).toContainText('Public guidance specifies 48 hours.');
 await expect(answer).toContainText('The two sources specify different review periods.');
 await expect(answer).toContainText('Please confirm which guidance applies before acting.');
 await expect(answer.getByRole('region',{name:'Source comparison'})).toHaveCount(0);
 await expect(answer.getByText(/Part A|Part B|No verified synthesis available/)).toHaveCount(0);
 const conflict=answer.locator('.dania-evidence-finding').filter({hasText:'The two sources specify different review periods.'});
 await expect(conflict.locator('a[data-citation-id="D1"]')).toHaveAttribute('href','#dania-private-'+'b'.repeat(32)+'-D1');
 await expect(conflict.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://example.invalid/guidance');
 await conflict.locator('a[data-citation-id="D1"]').click();
 await expect(answer.locator('#dania-private-'+'b'.repeat(32)+'-D1')).toHaveAttribute('open','');
 await expect(answer.locator('#dania-private-'+'b'.repeat(32)+'-D1')).toContainText('Synthetic policy requires 24 hours.');
 await answer.locator('#dania-private-'+'b'.repeat(32)+'-W1 > summary').click();
 await expect(answer.locator('#dania-private-'+'b'.repeat(32)+'-W1')).toHaveAttribute('open','');
 await expect(answer.locator('#dania-private-'+'b'.repeat(32)+'-W1')).toContainText('Public guidance specifies 48 hours.');
 await expect(page.getByTestId('dania-share-chat')).toBeDisabled();
});


test('private follow-up selects prior turn without repeating the previous question',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();requests.push(body);
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:requests.length===1?'c'.repeat(32):'d'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{status:'COMPLETE',context_available:true,findings:[{group:'DOCUMENTS',text:'Synthetic private finding',evidence:[{id:'D1',quote:'Synthetic evidence'}]}],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2',excerpt:'Synthetic evidence'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 const composer=page.getByLabel('Ask SMARTR AI',{exact:true});
 await composer.fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await page.getByRole('button',{name:'Ask a follow-up',exact:true}).click();
 await expect(composer).toHaveValue('');
 await expect(page.getByText('Continuing selected private document answer')).toBeVisible();
 await composer.fill('Can you explain the second requirement?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect.poll(()=>requests.length).toBe(2);
 expect(requests[1].question).toBe('Can you explain the second requirement?');
 expect(requests[1].referenceTurnId).toBe('c'.repeat(32));
 expect(requests[1].privateContextTurnId).toBe('c'.repeat(32));
 await expect(page.getByTestId('dania-private-answer')).toHaveCount(2);
 await expect(page.getByText('Continuing selected private document answer')).toHaveCount(0);
});


test('private follow-up suggestions use latest answer, prepare a scoped draft and do not auto-send',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();requests.push(body);
  const first=requests.length===1;
  return route.fulfill({json:{conversation_id:body.conversationId,source_mode:'WEB_ONLY',turn_id:first?'e'.repeat(32):'f'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{status:'COMPLETE',context_available:true,follow_up_suggestions:first?['What does this rule mean in practice?']:['What evidence is required for verification?'],findings:[{group:'DOCUMENTS',text:'Synthetic private finding',evidence:[{id:'D1',quote:'Synthetic evidence'}]}],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2',excerpt:'Synthetic evidence'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 const composer=page.getByLabel('Ask SMARTR AI',{exact:true});
 const send=page.getByRole('button',{name:'Ask SMARTR AI',exact:true});
 await composer.fill('Explain policy.pdf');await send.click();
 const panel=page.getByTestId('dania-follow-up-suggestions');
 const suggestion=panel.getByRole('button',{name:'What does this rule mean in practice?',exact:true});
 await expect(suggestion).toBeVisible();
 await composer.fill('Existing draft');
 page.once('dialog',d=>d.dismiss());await suggestion.click();
 await expect(composer).toHaveValue('Existing draft');
 page.once('dialog',d=>d.accept());await suggestion.click();
 await expect(composer).toHaveValue('What does this rule mean in practice?');
 expect(requests.length).toBe(1);
 await page.locator('button[aria-pressed="true"]').filter({hasText:/Web only/i}).click();
 await expect(composer).toHaveValue('What does this rule mean in practice?');
 await expect(page.getByText('Continuing selected private document answer')).toBeVisible();
 await page.getByRole('button',{name:'Clear reference',exact:true}).click();
 await expect(composer).toHaveValue('');
 await suggestion.click();await send.click();
 await expect.poll(()=>requests.length).toBe(2);
 expect(requests[1].referenceTurnId).toBe('e'.repeat(32));
 expect(requests[1].privateContextTurnId).toBe('e'.repeat(32));
 await expect(panel.getByRole('button',{name:'What evidence is required for verification?',exact:true})).toBeVisible();
 await expect(suggestion).toHaveCount(0);
});


test('professional DANIA answer renders headings, numbered lists, pipe tables and safe citations on mobile',async({page})=>{
 const requests=[];await page.setViewportSize({width:390,height:844});await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();const data=answer(body);
  data.answer.body=['## Monitoring priorities','A clear explanation with **important evidence**.','5. First requirement','6. Second requirement','','| Risk | Priority |','| --- | --- |','| **High** | Verify first |','| Low | Routine monitoring |','','Additional numbered requirements:','','8. Third requirement','9. Fourth requirement','','Verified source [[WEB-TEST-1]]. [Unverified link](https://unverified.example/).','','~~~','| Code | Remains |','| --- | --- |','| x | y |','~~~'].join('\n');
  data.answer.table={title:'Additional comparison',columns:['Source','Status'],rows:[['Document','Approved']]};
  return route.fulfill({json:data});
 });
 await page.goto(fixture);await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain monitoring priorities');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-answer');
 await expect(main.getByRole('heading',{name:'Monitoring priorities'})).toBeVisible();
 await expect(main.locator('ol')).toHaveCount(2);
 await expect(main.locator('ol').nth(0)).toHaveAttribute('start','5');
 await expect(main.locator('ol').nth(1)).toHaveAttribute('start','8');
 await expect(main.locator('ol').nth(0).locator('li')).toHaveCount(2);
 await expect(main.locator('ol').nth(1).locator('li')).toHaveCount(2);
 await expect(main.getByText('A clear explanation with important evidence.',{exact:true})).toBeVisible();
 await expect(main.locator('p').filter({hasText:'A clear explanation with important evidence.'})).toHaveCSS('text-align','justify');
 await expect(main.locator('strong').filter({hasText:'important evidence'})).toHaveCSS('color','rgb(180, 35, 44)');
 await expect(main.locator('strong').filter({hasText:'important evidence'})).toHaveCSS('font-weight','700');
 await expect(main.getByRole('table')).toHaveCount(1);
 await expect(main.getByRole('columnheader',{name:'Risk'})).toBeVisible();
 await expect(main.getByRole('cell',{name:'High',exact:true}).locator('strong')).toHaveText('High');
 await expect(main.locator('pre')).toContainText('| Code | Remains |');
 await expect(main.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://example.org/report');
 await expect(main.getByRole('link',{name:'Unverified link'})).toHaveCount(0);
 await expect(page.getByRole('region',{name:'Structured comparison table'}).getByRole('columnheader',{name:'Source'})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
});


test('collapsible comparison table preserves detail without repeating a long answer',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON(),data=answer(body);
  data.answer.body=[
   '## Prioritas berita Bawaslu',
   '1. Data pengawasan: koordinasi dan dokumentasi harus diperiksa. [[WEB-TEST-1]]',
   '2. Netralitas aparatur: dugaan harus dibedakan dari keputusan.',
   '3. Prosedur penelusuran: verifikasi kronologi dan bukti.',
   'Jawaban ini sengaja mempertahankan seluruh analisis dalam narasi.'
  ].join('\n\n');
  data.answer.table={title:'Detailed optional comparison',columns:['Development','Additional detail'],
   rows:[['Data pengawasan','Cross-office audit trail'],['Netralitas aparatur','Legal authority check'],
         ['Prosedur penelusuran','Evidence handling checklist']]};
  data.answer.collapse_redundant_table=true;
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Prioritize the cited news.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const panel=page.getByTestId('dania-collapsed-table');
 await expect(panel).toBeVisible();
 await expect(panel).not.toHaveAttribute('open','');
 await expect(page.getByTestId('dania-answer')).toContainText('Netralitas aparatur');
 await expect(panel.locator('table')).toBeHidden();
 await panel.getByText('View detailed comparison table').click();
 await expect(panel.locator('table')).toBeVisible();
 await expect(panel.locator('tbody tr')).toHaveCount(3);
 await expect(panel).toContainText('Cross-office audit trail');
});

test('private DANIA answers use consistent typography and evidence links open exact source',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'9'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{status:'COMPLETE',findings:[{group:'DOCUMENTS',text:'## Requirements\n\n1. Verify evidence.\n2. Review findings.',evidence:[{id:'D1',quote:'Synthetic evidence'}]}],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2',excerpt:'Synthetic evidence'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-private-answer');
 await expect(main.getByRole('heading',{name:'Requirements'})).toBeVisible();
 await expect(main.locator('.dania-rich-answer ol > li')).toHaveCount(2);
 await main.locator('a[data-citation-id="D1"]').click();
 await expect(main.locator('details[id="dania-private-'+'9'.repeat(32)+'-D1"]')).toHaveAttribute('open','');
 await expect(main.getByText('Synthetic evidence',{exact:true})).toBeVisible();
});


test('unified conversation filters, filenames and document chat reopening across tabs',async({page})=>{
 const requests=[];await page.setViewportSize({width:1440,height:900});await mock(page,requests);
 const cid='12345678-1234-4234-8234-123456789abc';
 const privateTurn='b'.repeat(32);
 const chats=[
  {id:'1',title:'First research',source_types:['WWW'],updated_at:'2026-12-08T00:00:00Z'},
  {id:'pdf',title:'Policy discussion',source_types:['PDF'],document_names:['PERATURAN BAWASLU.pdf'],updated_at:'2026-12-08T00:00:00Z'},
  {id:'mixed',title:'Combined research',source_types:['PDF','WWW'],document_names:['policy.pdf'],updated_at:'2026-12-08T00:00:00Z'},
  {id:'blocked',title:'Restricted conversation',source_types:[],access_blocked:true,updated_at:'2026-12-08T00:00:00Z'}];
 await page.route('**/api/dania-ai/saved',route=>route.fulfill({json:{saved_chats:chats}}));
 await page.route('**/api/dania-ai/saved/pdf',route=>route.fulfill({json:{id:'pdf',conversation_id:cid,messages:[{role:'user',text:'Summarize the policy.'},{role:'assistant',data:{conversation_id:cid,turn_id:privateTurn,mode:'GENERAL_RESEARCH',source_mode:'WEB_ONLY',private_knowledge:{status:'COMPLETE',context_available:true,findings:[{group:'DOCUMENTS',text:'Saved policy answer',evidence:[{id:'D1'}]}],sources:[{id:'D1',group:'DOCUMENTS',filename:'PERATURAN BAWASLU.pdf',locator:'Page 1'}],limitations:[]}}}]}}));
 await page.route('**/api/dania-knowledge/documents*',route=>route.fulfill({json:{documents:[],can_upload:false,has_more:false}}));
 await page.goto(fixture+'?knowledge=1');
 const filter=page.getByLabel('Filter conversations by source');
 await expect(filter).toHaveValue('ALL');
 await filter.selectOption('MIXED');
 await expect(page.getByTestId('dania-saved-chat-item')).toHaveCount(1);
 await expect(page.getByTestId('dania-saved-chat-item')).toContainText('PDF + WWW');
 await page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY',exact:true}).click();
 await expect(filter).toHaveValue('DOCUMENTS');
 await expect(page.getByTestId('dania-saved-chat-item')).toHaveCount(2);
 await page.getByLabel('Search saved chats').fill('PERATURAN');
 await expect(page.getByTestId('dania-saved-chat-item')).toHaveCount(1);
 await page.getByRole('button',{name:'Open saved chat Policy discussion'}).click();
 await expect(page.getByRole('tab',{name:'GENERAL ASSISTANT (WORLDWIDE)',exact:true})).toHaveAttribute('aria-selected','true');
 await expect(page.getByTestId('dania-private-answer')).toContainText('Saved policy answer');
 await expect(page.getByTestId('dania-share-chat')).toBeDisabled();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('What does this mean?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect.poll(()=>requests.length).toBe(1);
 expect(requests[0].conversationId).toBe(cid);
 expect(requests[0].privateContextTurnId).toBe(privateTurn);
 await filter.selectOption('ALL');
 await page.getByTestId('dania-saved-navigation').click();
 await expect(page.getByRole('button',{name:'Open saved chat Restricted conversation'})).toBeDisabled();
});

test('inline document and public enumerations render as actual numbered lists',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'8'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{status:'COMPLETE',findings:[{group:'DOCUMENTS',text:'Prevention activities: 1) data consolidation; 2) coordination and supervision; 3) public outreach; 4) *community forums*.',evidence:[{id:'D1'}]}],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('List activities in policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-private-answer');
 await expect(main.locator('ol > li')).toHaveCount(4);
 await expect(main.locator('ol > li').nth(3)).toContainText('community forums.');
 await expect(main.locator('a[data-citation-id="D1"]')).toBeVisible();
});
test('public answer supports standalone Unicode bullets and simple tables without outer pipes',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='Recommended actions:\n• Verify evidence\n• Record findings\n\nRisk | Action\n--- | ---\nHigh | Review promptly\nLow | Routine monitoring';
  return route.fulfill({json:data});
 });
 await page.goto(fixture);await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain actions');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-answer');
 await expect(main.locator('ul > li')).toHaveCount(2);
 await expect(main.getByRole('columnheader',{name:'Risk'})).toBeVisible();
});



test('1978 private integrated claims share prose paragraphs with deduplicated end citations and bold',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'7'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',selected_sources:['DOCUMENTS','WEB'],
   findings:[{group:'DOCUMENTS',text:'Raw document finding must not appear.',evidence:[{id:'D1'}]}],
   presentation_findings:[
    {group:'COMPARISON',paragraph:1,text:'Record the **incident time and location** with accessible evidence.',evidence:[{id:'W1'},{id:'D1'},{id:'D1'}]},
    {group:'WEB',paragraph:1,text:'An authorized officer receives reports.',evidence:[{id:'W2'}]},
    {group:'DOCUMENTS',paragraph:2,text:'Assign a responsible officer to each follow-up.',evidence:[{id:'D2'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'D2',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2'},{id:'W1',group:'WEB',title:'Guidance',url:'https://example.invalid/report'},{id:'W2',group:'WEB',title:'Intake guidance',url:'https://example.invalid/intake'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('What should officers record in policy.pdf?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const answer=page.getByTestId('dania-private-answer');
 const paragraphs=answer.locator('.dania-evidence-finding');
 await expect(paragraphs).toHaveCount(2);
 await expect(paragraphs.first().locator('strong')).toHaveText('incident time and location');
 await expect(paragraphs.first().locator('strong')).toHaveCSS('color','rgb(180, 35, 44)');
 await expect(paragraphs.first().locator('strong')).toHaveCSS('font-weight','700');
 await expect(paragraphs.first().locator('p')).toHaveCSS('text-align','justify');
 await expect(paragraphs.nth(1).locator('p')).toHaveCSS('text-align','justify');
 await expectCitedProse(paragraphs.first().locator('p'), 'Record the incident time and location with accessible evidence. An authorized officer receives reports.', ['D1','W1']);
 await expect(paragraphs.first().locator('a[data-citation-id="D1"]')).toHaveCount(1);
 await expect(paragraphs.nth(1).locator('a[data-citation-id="W1"]')).toHaveCount(0);
 await expect(answer).not.toContainText('Raw document finding');
 await expect(paragraphs.first().locator('a[data-citation-id="W2"]')).toHaveCount(0);
 await paragraphs.first().getByRole('button',{name:'+1',exact:true}).click();
 await expect(paragraphs.first().locator('a[data-citation-id="W2"]')).toHaveAttribute('href','https://example.invalid/intake');
 await answer.locator('.dania-sources-toggle').click();
 await answer.locator('details[id="dania-private-'+'7'.repeat(32)+'-W2"] > summary').click();
 await expect(answer.locator('details[id="dania-private-'+'7'.repeat(32)+'-W2"]')).toHaveAttribute('open','');
});



test('1974 document answer keeps the approved opening and topic headings without numbered fragments',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'6'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',selected_sources:['DOCUMENTS','WEB'],
   findings:[{group:'DOCUMENTS',text:'Raw findings are not the presentation.',evidence:[{id:'D1'}]}],
   presentation_findings:[
    {group:'COMPARISON',paragraph:1,text:'A report should contain **complete incident details and verifiable evidence**.',evidence:[{id:'D1'},{id:'W1'}]},
    {group:'DOCUMENTS',paragraph:2,heading:'Information to include in the report',text:'Record the number, receipt date and location.',evidence:[{id:'D1'}]},
    {group:'COMPARISON',paragraph:3,heading:'Managing follow-up actions',text:'Assign each action to a **responsible officer** and track verification.',evidence:[{id:'D2'},{id:'W1'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'D2',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2'},{id:'W1',group:'WEB',title:'Guidance',url:'https://example.invalid/report'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('What information should be included in a report and how should officers manage follow-up actions in policy.pdf?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const answer=page.getByTestId('dania-private-answer');
 await expectCitedProse(answer.locator('.dania-evidence-finding').first().locator('p'), 'A report should contain complete incident details and verifiable evidence.', ['D1', 'W1']);
 await expect(answer.getByRole('heading',{name:'Information to include in the report'})).toBeVisible();
 await expect(answer.getByRole('heading',{name:'Managing follow-up actions'})).toBeVisible();
 await expect(answer.locator('ol')).toHaveCount(0);
 await expect(answer.locator('.dania-topic-heading')).toHaveCount(2);
 await expect(answer).not.toContainText('Raw findings are not the presentation.');
});


test('1974 separate ordered findings are not concatenated with a supporting prose claim',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'5'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',
   presentation_findings:[
    {group:'DOCUMENTS',paragraph:1,text:'1. Record evidence.\n2. Verify evidence.',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:1,text:'A checklist can support review.',evidence:[{id:'W1'}]}],
   findings:[],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'W1',group:'WEB',title:'Guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const answer=page.getByTestId('dania-private-answer');
 await expect(answer.locator('ol li')).toHaveCount(2);
 await expect(answer.locator('ol')).not.toContainText('A checklist can support review.');
 await expect(answer.locator('.dania-evidence-finding')).toHaveCount(2);
});



test('1992 supplementary WWW stays with the document topic while preserving Markdown lists and citations',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'a'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',automatic_enrichment:true,selected_sources:['DOCUMENTS','WEB'],
   presentation_findings:[
    {group:'DOCUMENTS',paragraph:1,heading:'Evidence checks',text:'1. Record evidence.\n2. Verify evidence.',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:1,text:'A checklist can support evidence review.',evidence:[{id:'W1'}]},
    {group:'DOCUMENTS',paragraph:2,heading:'Risk classification',text:'**Classify safety risks** into High, Medium and Low categories.',evidence:[{id:'D2'}]},
    {group:'WEB',paragraph:2,text:'Severity and likelihood help prioritize safety risks.',evidence:[{id:'W2'}]}],
   findings:[],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'D2',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2'},{id:'W1',group:'WEB',title:'Evidence guidance'},{id:'W2',group:'WEB',title:'Risk guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Based on policy.pdf, explain the procedures with supplementary WWW guidance.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const topics=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(topics).toHaveCount(2);
 await expect(topics.first().locator('ol li')).toHaveCount(2);
 await expect(topics.first().locator('ol')).not.toContainText('A checklist');
 await expect(topics.first()).toContainText('A checklist can support evidence review.');
 await expect(topics.first().locator('a[data-citation-id="D1"]')).toHaveCount(1);
 await expect(topics.first().locator('a[data-citation-id="W1"]')).toHaveCount(1);
 await expect(topics.nth(1)).toContainText('Severity and likelihood help prioritize safety risks.');
 await expect(topics.nth(1).locator('a[data-citation-id="D2"]')).toHaveCount(1);
 await expect(topics.nth(1).locator('a[data-citation-id="W2"]')).toHaveCount(1);
 await expect(topics.nth(1).locator('strong')).toContainText('Classify safety risks');
});


test('1978 removes source enumerators and renders paragraph-end citations without changing legal references',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'4'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',selected_sources:['DOCUMENTS','WEB'],
   presentation_language_gap:true,presentation_omitted_document_ids:["D1"],
   presentation_findings:[
    {group:'COMPARISON',paragraph:1,text:'Record the **incident details** and verify accessible evidence. (2)',evidence:[{id:'D1'},{id:'W1'}]},
    {group:'DOCUMENTS',paragraph:1,text:'Preserve original evidence under Article 4(2). (4)',evidence:[{id:'D1'}]}],
   findings:[],sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'W1',group:'WEB',title:'Guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const answer=page.getByTestId('dania-private-answer');
 await expectCitedProse(answer.locator('.dania-evidence-finding p'), 'Record the incident details and verify accessible evidence. Preserve original evidence under Article 4(2).', ['D1', 'W1']);
 await expect(answer.getByText('Some information could not be verified in the requested language.')).toHaveCount(0);
 await expect(answer.getByText('A translation of the following document passages could not be verified:',{exact:false})).toHaveCount(0);
 await expect(answer.locator('ol')).toHaveCount(0);
});

test('1978 repeated citations in model and fallback text are rendered once per paragraph from authorized evidence',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'3'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',selected_sources:['DOCUMENTS','WEB'],
   findings:[
    {group:'DOCUMENTS',paragraph:1,text:'Record the report number. [D1]',evidence:[{id:'D1'}]},
    {group:'DOCUMENTS',paragraph:1,text:'Record the incident location. [D1]',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:1,text:'Verify the receiving officer. [W1-P17, W1-P18] [W99]',evidence:[{id:'W1'},{id:'W99'}]},
    {group:'DOCUMENTS',paragraph:2,text:'Keep original evidence under Article 4(2). [D1]',evidence:[{id:'D1'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'W1',group:'WEB',title:'Guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const paragraphs=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(paragraphs).toHaveCount(2);
 await expectCitedProse(paragraphs.first().locator('p'), 'Record the report number. Record the incident location. Verify the receiving officer.', ['D1', 'W1']);
 await expectCitedProse(paragraphs.nth(1).locator('p'), 'Keep original evidence under Article 4(2).', ['D1']);
 await expect(paragraphs.first().locator('a[data-citation-id="D1"]')).toHaveCount(1);
 await expect(paragraphs.first().locator('a[data-citation-id="W1"]')).toHaveCount(1);
 await expect(paragraphs.first()).not.toContainText('W99');
 await expect(paragraphs.first()).not.toContainText('W1-P17');
});

test('1980 opening document paragraph highlights its direct answer when the model did not add bold',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'2'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',context_available:true,selected_sources:['DOCUMENTS','WEB'],
   findings:[
    {group:'DOCUMENTS',paragraph:1,text:'The document is simulation material and not an official procedure.',evidence:[{id:'D1'}]},
    {group:'DOCUMENTS',paragraph:2,text:'The report should record the report number, receipt date, incident location and supporting evidence.',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:2,text:'Officers should use authorized receiving channels.',evidence:[{id:'W1'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},{id:'W1',group:'WEB',title:'Guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain policy.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const paragraphs=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(paragraphs).toHaveCount(2);
 await expect(paragraphs.first().locator('strong')).toHaveCount(0);
 await expect(paragraphs.nth(1).locator('strong')).toHaveText('the report number, receipt date, incident location and supporting evidence');
 await expect(paragraphs.nth(1).locator('strong')).toHaveCSS('color','rgb(180, 35, 44)');
 await expectCitedProse(paragraphs.nth(1).locator('p'), 'The report should record the report number, receipt date, incident location and supporting evidence. Officers should use authorized receiving channels.', ['D1', 'W1']);
 await expect(paragraphs.nth(1).locator('p')).toHaveCSS('text-align','justify');
});

test('1981 exact English election supervision question renders complete sections and traceable citation',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON(),data=answer(body);
  data.answer.body='Your priority is to **document observations and verify evidence**. [[WEB-TEST-1]]\n\n## Before the election\n\nPrepare a supervision plan and identify risks.\n\n## During the election\n\nObserve procedures and record potential violations.\n\n## After the election\n\nReview records and track follow-up actions.\n\n## Suspected violations\n\n1. Record the incident.\n2. Verify supporting evidence.\n3. Refer to an authorized officer. [[WEB-TEST-1]]\n\nConfirm the applicable official requirements before acting.';
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('As a BAWASLU officer responsible for election supervision, what are the key responsibilities I need to carry out before, during, and after an election? Explain the procedures, important things I should monitor, potential violations, and the actions I should take if I identify a suspected violation.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-answer');
 for(const [heading,explanation] of [['Before the election','Prepare a supervision plan and identify risks.'],['During the election','Observe procedures and record potential violations.'],['After the election','Review records and track follow-up actions.']]){
  await expect(main.getByRole('heading',{name:heading,exact:true})).toBeVisible();
  await expect(main.getByText(explanation,{exact:true})).toBeVisible();
 }
 await expect(main.getByRole('heading',{name:'Suspected violations'})).toBeVisible();
 await expect(main.locator('ol li')).toHaveCount(3);
 await expect(main.locator('ol li').last()).toContainText('Refer to an authorized officer.');
 await expect(main.getByText('Confirm the applicable official requirements before acting.')).toBeVisible();
 await expect(main.locator('a[data-citation-id="W1"]').first()).toHaveAttribute('href','https://example.org/report');
 await expect(main.getByText('document observations and verify evidence',{exact:true})).toHaveCSS('color','rgb(180, 35, 44)');
});

test('1984 DOCX direct procedural answer highlights a substantive clause without changing evidence',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'3'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',context_available:true,selected_sources:['DOCUMENTS','WEB'],
   findings:[
    {group:'DOCUMENTS',paragraph:1,text:'The document is a fictional QA sample.',evidence:[{id:'D1'}]},
    {group:'DOCUMENTS',paragraph:2,text:'The procedure specifies an escalation deadline of 37 hours after test-record creation.',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:2,text:'Public guidance recommends tracking review actions against recorded deadlines.',evidence:[{id:'W1'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'qa.docx',locator:'Section 1'},{id:'W1',group:'WEB',title:'Public guidance'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Summarize qa.docx');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const paragraphs=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(paragraphs.first().locator('strong')).toHaveCount(0);
 await expect(paragraphs.nth(1).locator('strong')).toHaveText('an escalation deadline of 37 hours after test-record creation');
 await expect(paragraphs.nth(1).locator('strong')).toHaveCSS('color','rgb(180, 35, 44)');
 await expect(paragraphs.nth(1).locator('strong')).toHaveCSS('font-weight','700');
 await expectCitedProse(paragraphs.nth(1).locator('p'), 'The procedure specifies an escalation deadline of 37 hours after test-record creation. Public guidance recommends tracking review actions against recorded deadlines.', ['D1', 'W1']);
});

test('polling risk answer uses Web only by default and renders short document-led risks with red emphasis',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();requests.push(body);
  return route.fulfill({json:{conversation_id:body.conversationId,source_mode:'WEB_ONLY',turn_id:'c'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'Indonesian',automatic_enrichment:true,selected_sources:['DOCUMENTS','WEB'],
   presentation_findings:[
    {group:'DOCUMENTS',paragraph:1,text:'**Ketidaksesuaian kelayakan pemilih** dapat mengganggu penggunaan hak pilih di TPS.',evidence:[{id:'D1'}]},
    {group:'WEB',paragraph:1,text:'Pemeriksaan data DPT membantu memastikan kelayakan pemilih.',evidence:[{id:'W1'}]},
    {group:'DOCUMENTS',paragraph:2,text:'**Ketidaktepatan hasil penghitungan** perlu diperhatikan ketika mencatat hasil suara di TPS.',evidence:[{id:'D2'}]},
    {group:'WEB',paragraph:2,text:'Pencocokan formulir hasil dapat membantu mendeteksi selisih penghitungan.',evidence:[{id:'W2'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 1'},
            {id:'D2',group:'DOCUMENTS',filename:'policy.pdf',locator:'Page 2'},
            {id:'W1',group:'WEB',title:'Synthetic public verification 1',url:'https://example.go.id/voters'},
            {id:'W2',group:'WEB',title:'Synthetic public verification 2',url:'https://example.go.id/counting'}],
   limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 const modes=page.getByTestId('dania-source-modes');
 await expect(modes.getByRole('button')).toHaveCount(3);
 await expect(modes.getByRole('button',{name:/^Web only/})).toHaveAttribute('aria-pressed','true');
 await expect(modes.getByRole('button',{name:/^Default/})).toHaveCount(0);
 const q='Berdasarkan QA_POLLING_RULES_SYNTHETIC.pdf, Apa saja potensi kerawanan yang perlu diawasi Bawaslu selama tahapan pemungutan dan penghitungan suara dalam Pemilihan?';
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(q);
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 expect(requests[0].sourceMode).toBe('WEB_ONLY');
 const rows=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(rows).toHaveCount(2);
 for(let i=0;i<2;i++){
  await expect(rows.nth(i).locator('strong')).toHaveCSS('color','rgb(180, 35, 44)');
  await expect(rows.nth(i).locator('strong')).toHaveCSS('font-weight','700');
  await expect(rows.nth(i).locator('a[data-citation-id="D'+(i+1)+'"]')).toHaveCount(1);
  await expect(rows.nth(i).locator('a[data-citation-id="W'+(i+1)+'"]')).toHaveCount(1);
 }
 await expect(rows.first().locator('p')).toHaveText(/Ketidaksesuaian kelayakan pemilih.*Pemeriksaan data DPT.*D1 · .*W1 · /);
});

test('document gap opens with supported answers and discloses WWW-only evidence in sources',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'6'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
    status:'PARTIAL',response_language:'Indonesian',selected_sources:['DOCUMENTS','WEB'],document_gap:true,
    findings:[{group:'WEB',text:'**Akurasi penghitungan suara** perlu diperiksa.',evidence:[{id:'W1'}]}],
    sources:[{id:'W1',group:'WEB',title:'Synthetic source',url:'https://example.invalid/count',locator:'Public guidance'}],limitations:[]
  }}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Berdasarkan synthetic.pdf, apa potensi kerawanan penghitungan suara?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-private-answer');
 await expect(main).not.toContainText('Informasi ini belum dapat dipastikan dari dokumen');
 await expect(main.locator('.dania-evidence-finding').first()).toContainText('Akurasi penghitungan suara');
 await expect(main.locator('.dania-evidence-finding strong')).toHaveCSS('color','rgb(180, 35, 44)');
 await expect(main.locator('a[data-citation-id="W1"]')).toBeVisible();
 await expect(main.locator('a[data-citation-id="D1"]')).toHaveCount(0);
 await expect(main.locator('details > summary').first()).toContainText('WWW saja · Bukti PDF belum terverifikasi');
});

test('1999 compact SmartRadar and web labels expand extra sources next to the finding',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='The monitoring records indicate a recurring issue. [[RADAR-SUMMARY-ONE]] [[SOCIAL-1]] [[SOCIAL-2]][[SOCIAL-2]] [[WEB-TEST-1]].\n\nA separate observation. [[SOCIAL-1]]';
  data.research_trail.sources=[
   {id:'RADAR-SUMMARY-ONE',type:'SAVED_RADAR_SUMMARY',title:'SmartRadar reviewed batch 1',read_status:'SAVED_SNAPSHOT'},
   {id:'SOCIAL-1',type:'SAVED_SOCIAL',title:'SmartRadar reviewed batch 2',url:'https://example.invalid/post/1',read_status:'SAVED_SNAPSHOT',published_at:'2026-12-01'},
   {id:'SOCIAL-2',type:'SAVED_SOCIAL',title:'SmartRadar reviewed batch 3',url:'https://example.invalid/post/2',read_status:'SAVED_SNAPSHOT'},
   {id:'WEB-TEST-1',type:'PUBLIC_REPORT',title:'Official guidance',url:'https://example.invalid/law',read_status:'READ'},
   {id:'SOCIAL-3',type:'SAVED_SOCIAL',title:'Other consulted post',read_status:'SAVED_SNAPSHOT'},
   {id:'WEB-UNREAD',type:'PUBLIC_REPORT',title:'Unverified result',url:'https://example.invalid/unread',read_status:'SNIPPET_ONLY'}];
  data.research_trail.attempts=[{phase:'Technical debug query',query:'Sensitive internal query',status:'OK'}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});
 await page.goto(fixture);
 await page.getByRole('button',{name:/Web \+ SmartRadar/}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Analyze the saved monitoring records');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-answer'),panel=page.getByTestId('dania-research-trail');
 const cluster=main.getByTestId('dania-citation-cluster').first();
 await expect(cluster.locator('a')).toHaveCount(2);
 await expect(cluster.locator('a[data-citation-id="R1"]')).toHaveText('R1 · SmartRadar');
 await expect(cluster.getByRole('button',{name:'+2',exact:true})).toBeVisible();
 await expect(main.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://example.invalid/law');
 await expect(main.locator('a[data-citation-id="R2"]')).toHaveAttribute('href','https://example.invalid/post/1');
 await expect(main).not.toContainText('SmartRadar reviewed batch');
 await expect(panel.locator('summary').first()).toContainText('Sources · 4');
 await expect(panel).not.toHaveAttribute('open','');
 await cluster.getByRole('button',{name:'+2',exact:true}).click();
 await expect(cluster.locator('a')).toHaveCount(4);
 await expect(cluster.locator('a[data-citation-id="R3"]')).toHaveAttribute('href','https://example.invalid/post/2');
 await expect(panel).not.toHaveAttribute('open','');
 await cluster.getByRole('button',{name:'Less',exact:true}).click();
 await expect(cluster.locator('a')).toHaveCount(2);
 await cluster.locator('a[data-citation-id="R1"]').click();
 await expect(panel).toHaveAttribute('open','');
 await expect(panel.getByTestId('dania-source-row')).toHaveCount(1);
 await panel.getByRole('button',{name:'Show all'}).click();
 await expect(panel.getByTestId('dania-source-row').filter({hasText:'SmartRadar reviewed batch 2'})).toBeVisible();
 await expect(panel.getByRole('link',{name:'SmartRadar reviewed batch 2'})).toHaveAttribute('href','https://example.invalid/post/1');
 await expect(panel).not.toContainText('Technical debug query');
 await expect(panel.getByText('Official guidance')).toBeVisible();
 await expect(panel.getByText('Other consulted post')).not.toBeVisible();
 await expect(panel.getByText('Unverified result')).toHaveCount(0);
 await panel.getByText('Other consulted sources (1)').click();
 await expect(panel.getByText('Other consulted post')).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
});


test('1999 legacy WWW links and raw references use compact labels without changing code or prose',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='**Synthetic main answer.** [[WEB-TEST-1]] [Old source title](https://jdih.bawaslu.go.id/qa-synthetic) [[WEB-TEST-2]] [[WEB-TEST-3]] [[WEB-UNKNOWN]]\n\nCode example: `[[WEB-TEST-1]]`.';
  data.research_trail.sources=[
   {id:'WEB-TEST-1',type:'PUBLIC_REPORT',title:'Synthetic JDIH source',url:'https://jdih.bawaslu.go.id/qa-synthetic',read_status:'READ'},
   {id:'WEB-TEST-2',type:'PUBLIC_REPORT',title:'Synthetic Bawaslu source',url:'https://www.bawaslu.go.id/qa-synthetic',read_status:'READ'},
   {id:'WEB-TEST-3',type:'PUBLIC_REPORT',title:'Synthetic third source',url:'https://example.invalid/qa',read_status:'READ'}];
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Explain the synthetic sources');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-answer'),cluster=main.getByTestId('dania-citation-cluster'),panel=page.getByTestId('dania-research-trail');
 await expect(cluster).toHaveCount(1);
 await expect(cluster.locator('a')).toHaveCount(2);
 await expect(cluster.locator('a[data-citation-id="W1"]')).toHaveText('W1 · JDIH Bawaslu');
 await expect(cluster.locator('a[data-citation-id="W2"]')).toHaveText('W2 · BAWASLU');
 await expect(cluster.getByRole('button',{name:'+1',exact:true})).toBeVisible();
 await cluster.getByRole('button',{name:'+1',exact:true}).press('Enter');
 await expect(cluster.locator('a[data-citation-id="W3"]')).toHaveAttribute('href','https://example.invalid/qa');
 await expect(main.locator('code')).toHaveText('[[WEB-TEST-1]]');
 await expect(main.locator('strong')).toHaveText('Synthetic main answer.');
 await expect(main).not.toContainText('WEB-UNKNOWN');
 await expect(panel.locator('summary').first()).toHaveText('Sources · 3');
 await expect(panel).not.toHaveAttribute('open','');
 await panel.locator('summary').first().click();
 await expect(panel.getByTestId('dania-source-row')).toHaveCount(3);
});

test('2000 chart follows the cited written answer, displays exact data and compact links on mobile',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='**Recorded cases are higher in East.** The synthetic report compares East: 120 cases and West: 75 cases. [[WEB-TEST-1]]';
  data.answer.charts=[{type:'bar',title:'Reported cases',unit:'cases',period:'2024',language:'English',points:[{label:'East',value:120,source_id:'WEB-TEST-1'},{label:'West',value:75,source_id:'WEB-TEST-1'}]}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Compare cases in the synthetic report');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const response=page.getByTestId('dania-response'),chart=response.getByTestId('dania-chart');
 await expect(response.getByTestId('dania-answer')).toContainText('Recorded cases are higher in East');
 await expect(chart).toBeVisible();
 await expect(chart.locator('.recharts-bar-rectangle')).toHaveCount(2);
 await expect(chart.getByRole('heading',{name:'Reported cases'})).toBeVisible();
 await expect(chart.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://example.org/report');
 await chart.getByText('View data',{exact:true}).click();
 await expect(chart.getByRole('row',{name:'East 120'})).toBeVisible();
 await expect(chart.getByRole('row',{name:'West 75'})).toBeVisible();
 expect(await response.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING)&&!!(n.querySelector('[data-testid=dania-chart]').compareDocumentPosition(n.querySelector('[data-testid=dania-research-trail]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 await chart.screenshot({path:'dania-test-results/chart-mobile.png'});
});

test('2000 authorized line and doughnut charts; missing evidence suppresses a chart',async({page})=>{
 await mock(page,[]);
 let requests=0;
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='The synthetic report includes measured trends and a complete percentage distribution. [[WEB-TEST-1]]';
  const pts=[{label:'2023',value:30,source_id:'WEB-TEST-1'},{label:'2024',value:40,source_id:'WEB-TEST-1'}];
  data.answer.charts=requests++?[{type:'bar',title:'Unavailable source',unit:'cases',points:[pts[0],{...pts[1],source_id:'UNAUTHORIZED'}]}]:[
   {type:'line',title:'Cases over time',unit:'cases',points:pts},
   {type:'doughnut',title:'Complete shares',unit:'%',points:[{label:'A',value:40,source_id:'WEB-TEST-1'},{label:'B',value:60,source_id:'WEB-TEST-1'}]}];
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Compare trend and shares');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-chart')).toHaveCount(2);
 await expect(page.locator('.recharts-line-dot')).toHaveCount(2);
 await expect(page.locator('.recharts-pie-sector')).toHaveCount(2);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Try unauthorized chart');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByTestId('dania-response')).toHaveCount(2);
 await expect(page.getByTestId('dania-response').last().getByTestId('dania-chart')).toHaveCount(0);
});

test('2000 private document chart preserves authorized citation anchors and written context',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const b=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:b.conversationId,turn_id:'d'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',findings:[{group:'DOCUMENTS',text:'The document records East: 120 cases and West: 75 cases. East has more recorded cases.',evidence:[{id:'D1'}]}],
   sources:[{id:'D1',group:'DOCUMENTS',filename:'QA-statistics.pdf',locator:'Page 1',excerpt:'East: 120 cases, West: 75 cases'}],
   charts:[{type:'bar',title:'Document case data',unit:'cases',period:'2024',points:[{label:'East',value:120,source_id:'D1'},{label:'West',value:75,source_id:'D1'}]}]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Compare case data in QA-statistics.pdf');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const main=page.getByTestId('dania-private-answer'),chart=main.getByTestId('dania-chart');
 await expect(chart).toBeVisible();
 await expect(main.locator('.dania-evidence-finding')).toContainText('East has more recorded cases');
 await chart.locator('a[data-citation-id="D1"]').click();
 await expect(main.locator('#dania-private-'+'d'.repeat(32)+'-D1')).toHaveAttribute('open','');
 await expect(main.locator('#dania-private-'+'d'.repeat(32)+'-D1')).toContainText('East: 120 cases');
});

test('2000 SmartRadar publication chart displays observed-period caveat and saved evidence details',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='Recorded publication periods: 2026-01-01: 2 groups and 2026-01-03: 1 group. Missing dates are not zero activity. [[RADAR-SUMMARY-1]]';
  data.research_trail.sources=[{id:'RADAR-SUMMARY-1',type:'SAVED_RADAR_SUMMARY',read_status:'SAVED_SNAPSHOT',title:'SmartRadar computed monitoring analysis'}];
  data.answer.charts=[{type:'line',title:'Publication-date trend',unit:'Matched source groups',period:'2026-01-01 – 2026-01-03',monitoring:true,monitoring_time:true,points:[
   {label:'2026-01-01',value:2,source_id:'RADAR-SUMMARY-1'},{label:'2026-01-03',value:1,source_id:'RADAR-SUMMARY-1'}]}];
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:/SmartRadar only/}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Analyze monitoring trend');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const chart=page.getByTestId('dania-chart');
 await expect(chart.locator('.recharts-line-dot')).toHaveCount(2);
 await expect(chart).toContainText('Missing dates are not zero activity');
 await chart.getByText('View data',{exact:true}).click();
 await expect(chart.getByRole('row',{name:'2026-01-01 2'})).toBeVisible();
 await expect(chart.getByRole('row',{name:'2026-01-02'})).toHaveCount(0);
 await chart.locator('a[data-citation-id="R1"]').click();
 await expect(page.getByTestId('dania-research-trail')).toHaveAttribute('open','');
 await expect(page.getByTestId('dania-source-row')).toContainText('SmartRadar computed monitoring analysis');
});

test('2001 incomplete annual statistics display only verified periods with citations after the analysis',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.research_trail.sources.push({id:'WEB-TEST-2',type:'PUBLIC_OFFICIAL',title:'Synthetic second official report',url:'https://example.org/second',read_status:'READ'});
  data.answer.body='Jumlah pemilih terdaftar meningkat dari 192.100.000 pada 2019 menjadi 204.200.000 pada 2024. [[WEB-TEST-1]] [[WEB-TEST-2]]';
  data.answer.charts=[{type:'bar',title:'Jumlah pemilih terdaftar',unit:'pemilih',language:'Indonesian',missing_periods:['2014'],points:[{label:'2019',value:192100000,source_id:'WEB-TEST-1'},{label:'2024',value:204200000,source_id:'WEB-TEST-2'}]}];
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Bandingkan DPT 2014, 2019 dan 2024');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const chart=page.getByTestId('dania-chart');
 await expect(chart).toBeVisible();
 await expect(chart.locator('.recharts-bar-rectangle')).toHaveCount(2);
 await expect(chart).toContainText('Periode yang belum terverifikasi atau tidak sebanding tidak ditampilkan: 2014');
 await chart.getByText('Lihat data',{exact:true}).click();
 await expect(chart.getByRole('row',{name:/2019/})).toBeVisible();
 await expect(chart.getByRole('row',{name:/2024/})).toBeVisible();
 await expect(chart.getByRole('row',{name:/2014/})).toHaveCount(0);
 await expect(chart.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://example.org/report');
 await expect(chart.locator('a[data-citation-id="W2"]')).toHaveAttribute('href','https://example.org/second');
 expect(await page.getByTestId('dania-response').evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
});

test('200.3 long document-led response remains readable with exact source links',async({page})=>{
 await mock(page,[]);
 const details=n=>Array(n).fill('This synthetic operational check includes a recorded condition and a clear reason.').join(' ');
 const content=[
  {group:'DOCUMENTS',paragraph:1,heading:'Operational priorities',text:'**First priority — site security.** '+details(4),evidence:[{id:'D1'}]},
  {group:'WEB',paragraph:1,text:'Supporting official context for security. '+details(5),evidence:[{id:'W1'}]},
  {group:'DOCUMENTS',paragraph:1,text:'**Second priority — logistics readiness.** '+details(4),evidence:[{id:'D2'}]},
  {group:'WEB',paragraph:1,text:'Supporting official context for logistics. '+details(5),evidence:[{id:'W2'}]},
 ];
 await page.route('**/api/dania-ai/chat',route=>{
  const body=route.request().postDataJSON();
  return route.fulfill({json:{conversation_id:body.conversationId,turn_id:'e'.repeat(32),save_status:'PRIVATE_SESSION_ONLY',private_knowledge:{
   status:'COMPLETE',response_language:'English',automatic_enrichment:true,selected_sources:['DOCUMENTS','WEB'],presentation_findings:content,
   sources:[{id:'D1',group:'DOCUMENTS',filename:'synthetic.pdf',locator:'Page 1'},{id:'D2',group:'DOCUMENTS',filename:'synthetic.pdf',locator:'Page 2'},
    {id:'W1',group:'WEB',title:'Security reference',url:'https://example.go.id/security'},{id:'W2',group:'WEB',title:'Logistics reference',url:'https://example.go.id/logistics'}],limitations:[]}}});
 });
 await page.goto(fixture+'?knowledge=1');
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Based on synthetic.pdf, how should officers prioritize security and logistics?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const rows=page.getByTestId('dania-private-answer').locator('.dania-evidence-finding');
 await expect(rows).toHaveCount(2);
 for(let i=0;i<2;i++){
  await expectCitedProse(rows.nth(i).locator('p'),content.slice(i*2,i*2+2).map(f=>f.text.replace(/\*\*/g,'')).join(' '),['D'+(i+1),'W'+(i+1)]);
  await expect(rows.nth(i).locator('strong')).toHaveCSS('color','rgb(180, 35, 44)');
  await expect(rows.nth(i).locator('a[data-citation-id="W'+(i+1)+'"]')).toHaveAttribute('href','https://example.go.id/'+(i?'logistics':'security'));
 }
 await expect(rows.first().locator('h3')).toHaveText('Operational priorities');
 await expect(rows.nth(1).locator('h3')).toHaveCount(0);
});

test('200.5 official BPS and KPU archived evidence renders actual line and bar after cited analysis',async({page})=>{
 const {readFileSync}=await import('node:fs');
 const archive=JSON.parse(readFileSync(new URL('../../backend/app/dania/statistical_archive.json',import.meta.url),'utf8'));
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON(),data=answer(req);
  const population=req.question.includes('BPS'),metric=population?'population':'dpt';
  const pubs=archive.publications.filter(s=>s.metric===metric);
  const byYear=new Map();
  const sources=pubs.map(s=>{
   const id='WEB-ARCHIVE-'+s.key.toUpperCase();
   for(const [year,value] of Object.entries(s.values)){
    if(!byYear.has(year))byYear.set(year,{label:year,value:Number(value.replaceAll('.','').replace(',','.'))*(s.unit==='thousand_people'?1000:1),source_id:id});
   }
   return {id,title:s.title,url:s.url,type:'PUBLIC_OFFICIAL',read_status:'SAVED_SNAPSHOT',basis:'VERIFIED_PUBLIC_ARCHIVE',section:s.section};
  });
  const points=[...byYear.values()].sort((a,b)=>a.label.localeCompare(b.label));
  const first=points[0],last=points.at(-1),title=population?'Jumlah penduduk Indonesia':'DPT nasional';
  data.answer.body='**Perubahan terukur:** '+first.label+' '+first.value+' menjadi '+last.label+' '+last.value+'. Arsip publikasi resmi. '+sources.map(s=>'[['+s.id+']]').join(' ');
  data.answer.charts=[{type:population?'line':'bar',title,unit:'Jiwa',language:'Indonesian',points,annual_series:true,missing_periods:[]}];
  data.research_trail.sources=sources;
  data.research_trail.read_public_count=0;
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 for(const [question,count,selector] of [
  ['Analisis perkembangan jumlah penduduk Indonesia berdasarkan statistik resmi BPS dari tahun 2020 hingga 2025.',6,'.recharts-line-dot'],
  ['Bandingkan jumlah pemilih terdaftar pada Pemilu 2014, 2019 dan 2024 berdasarkan data resmi KPU. Jelaskan trennya.',3,'.recharts-bar-rectangle']
 ]){
  await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(question);
  await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
  const response=page.getByTestId('dania-response').last(),chart=response.getByTestId('dania-chart');
  await expect(chart).toBeVisible();
  await expect(chart.locator(selector)).toHaveCount(count);
  await expect(response.getByTestId('dania-answer')).toContainText('Perubahan terukur');
  await expect(chart.locator('a[data-citation-id="W1"]')).toHaveAttribute('href',/^https:\/\/(?:[^/]+\.)?(?:bps|kpu)\.go\.id\//);
  expect(await response.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  await chart.screenshot({path:'dania-test-results/2005-'+(count===6?'population-line':'dpt-bar')+'.png'});
 }
});

test('200.7 full statistical explanation precedes large category bars and trend lines without duplicated table',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON(),data=answer(req),trend=req.question.includes('trend'),pie=req.question.includes('pie chart');
  const values=pie?[['Yes',60],['No',40]]:trend?[['2020',270203900],['2021',272679200],['2022',275719900]]:[['Other activities',53735],['Risk identification',39225],['Official correspondence',30976],['Publications',10986],['Public participation',3765],['Cooperation',3765],['Education',3060]];
  data.answer.body='**Verified official statistical data.** [[WEB-TEST-1]]\n\n**Key finding:** the figures are comparable. [[WEB-TEST-1]]';
  data.answer.visual_primary=true;data.answer.hide_statistical_table=true;
  data.answer.table={title:'Retained numeric rows',columns:['Category','Value'],rows:values.map(p=>[p[0],String(p[1])])};
  data.answer.charts=[{type:pie?'doughnut':trend?'line':'bar',title:pie?'Responses by category':trend?'Population trend':'BAWASLU prevention categories',unit:pie?'Responses':trend?'People':'Activities',period:'2024',language:'English',points:values.map(([label,value])=>({label,value,source_id:'WEB-TEST-1'}))}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 for(const [q,count,selector] of [
  ['BAWASLU monitoring activities in a bar chart',7,'.recharts-bar-rectangle'],
  ['Show population trend as a line chart',3,'.recharts-line-dot'],
  ['Show survey result as a pie chart',2,'.recharts-pie-sector']
 ]){
  await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(q);
  await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
  const res=page.getByTestId('dania-response').last(),chart=res.getByTestId('dania-chart');
  await expect(chart).toBeVisible();await expect(chart.locator(selector)).toHaveCount(count);
  await expect(res.getByTestId('dania-answer')).toContainText('Key finding');
  await expect(res.getByRole('region',{name:'Structured comparison table'})).toHaveCount(0);
  expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
  expect((await chart.locator('.dania-chart-plot').boundingBox()).height).toBeGreaterThanOrEqual(330);
  await chart.screenshot({path:'dania-test-results/2007-explanation-first-'+(count===7?'bar':count===3?'line':'pie')+'.png'});
 }
});

test('200.8 recovered violations, monthly timeline and all 38 verified categories render after prose',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON(),data=answer(req),timeline=req.question.includes('timeline'),large=req.question.includes('38 provinces');
  const values=large?Array.from({length:38},(_,i)=>['Province '+String(i+1).padStart(2,'0'),i+10]):timeline?[['January 2024',20],['February 2024',35],['March 2024',18]]:[['Ethical-code violations',510],['Administrative violations',365],['Other statutory violations',279],['Criminal violations',245]];
  data.answer.body=large?'**Verified cases in 38 provinces.** [[WEB-TEST-1]]':timeline?'**Measured monthly observations.** [[WEB-TEST-1]]':'**The four published categories sum to 1,399 cases.** A separately reported total differs. [[WEB-TEST-1]]';
  data.answer.visual_primary=true;data.answer.hide_statistical_table=true;
  data.answer.charts=[{type:timeline?'line':'bar',title:timeline?'Monthly cases':'Classified electoral cases',unit:'Cases',period:'2024',language:'English',public_statistical:true,points:values.map(([label,value])=>({label,value,source_id:'WEB-TEST-1'}))}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 for(const [query,count,selector] of [
  ['How many electoral violations were recorded by BAWASLU during the 2024 General Election? Categorize the cases by violation type and present the results in a bar chart.',4,'.recharts-bar-rectangle'],
  ['Show monthly cases on a timeline',3,'.recharts-line-dot'],
  ['Compare cases in all 38 provinces using a bar chart',38,'.recharts-bar-rectangle']
 ]){
  await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(query);
  await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
  const res=page.getByTestId('dania-response').last(),chart=res.getByTestId('dania-chart');
  await expect(chart).toBeVisible();await expect(chart.locator(selector)).toHaveCount(count);
  expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
  await chart.screenshot({path:'dania-test-results/2008-recovered-'+count+'.png'});
 }
});

test('200.9 historical official source fallback renders four bars, analysis and clickable citation',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON(),data=answer(req);
  const id='WEB-ARCHIVE-BAWASLU-VIOLATIONS-RENSTRA',alternative='WEB-ARCHIVE-BAWASLU-VIOLATIONS-CIMAHI';
  data.research_trail.sources=[
   {id,type:'PUBLIC_OFFICIAL',title:'Perbawaslu 3/2025 — Renstra, Table 7',url:'https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=14',read_status:'SAVED_SNAPSHOT',basis:'VERIFIED_PUBLIC_ARCHIVE'},
   {id:alternative,type:'PUBLIC_OFFICIAL',title:'Bawaslu Cimahi — May 2025 release',url:'https://cimahikota.bawaslu.go.id/berita/bawaslu-rilis-data-penanganan-pelanggaran-pemilu-dan-pemilihan-tahun-2019-2024-apa-jenis',read_status:'SAVED_SNAPSHOT',basis:'VERIFIED_PUBLIC_ARCHIVE'}
  ];
  data.research_trail.read_public_count=0;
  data.answer.body='**BAWASLU recorded 1,459 classified violations.** The four categories total 1,499; a separate official release reports 365 rather than 465 administrative violations. [['+id+']] [['+alternative+']]\n\nSource note: previously checked official historical publications, not live retrieval today.';
  data.answer.visual_primary=true;data.answer.hide_statistical_table=true;
  data.answer.charts=[{type:'bar',title:'Classified electoral violations by type',unit:'Cases',period:'2024',language:'English',public_statistical:true,points:[['Ethical-code violations',510],['Administrative violations',465],['Other statutory violations',279],['Criminal violations',245]].map(([label,value])=>({label,value,source_id:id}))}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('How many electoral violations were recorded by BAWASLU during the 2024 General Election? Categorize the cases by violation type and present the results in a bar chart.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const res=page.getByTestId('dania-response').last(),chart=res.getByTestId('dania-chart');
 await expect(res.getByTestId('dania-answer')).toContainText('1,499');
 await expect(res.getByTestId('dania-answer')).toContainText('not live retrieval today');
 await expect(chart.locator('.recharts-bar-rectangle')).toHaveCount(4);
 await expect(chart.locator('a[data-citation-id="W1"]')).toHaveAttribute('href','https://ppidapp.bawaslu.go.id/api/services/file/public/dip/32/1777258687880-Renstra%20Bawaslu%202025-2029.pdf#page=14');
 expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
 await chart.screenshot({path:'dania-test-results/2009-official-archive-bar.png'});
});

test('201.0 percentage doughnut and monthly timeline render with verified points and no fabricated gaps',async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON(),data=answer(req),pie=req.question.includes('percentage');
  const values=pie?[['Registered',2805],['Not registered',1740]]:[['2024-01',13],['2024-02',25],['2024-04',18],['2024-05',31]];
  data.answer.body=pie?'**Registered: 61.72%; not registered: 38.28%.** Both use 4,545 matters as the denominator. [[WEB-TEST-1]]':'**Four of five requested months have comparable observations.** March is unverified, not zero. Synthetic test data only. [[WEB-TEST-1]]';
  data.answer.visual_primary=true;data.answer.hide_statistical_table=true;
  data.answer.charts=[{type:pie?'doughnut':'line',title:pie?'Percentage distribution':'Monthly monitoring',unit:'Cases',period:pie?'2024':'2024-01 – 2024-05',language:'English',public_statistical:true,...(pie?{}:{monthly_series:true,missing_periods:['2024-03']}),points:values.map(([label,value])=>({label,value,source_id:'WEB-TEST-1'}))}];
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 for(const [q,count,selector] of [
  ['What percentage of electoral violation cases recorded by BAWASLU during the 2024 General Election were registered and not registered? Explain the findings and present the percentage distribution in a pie chart using official BAWASLU statistics.',2,'.recharts-pie-sector'],
  ['Show monthly monitoring from January to May 2024 in a line chart',4,'.recharts-line-dot']
 ]){
  await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(q);
  await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
  const res=page.getByTestId('dania-response').last(),chart=res.getByTestId('dania-chart');
  await expect(chart).toBeVisible();await expect(chart.locator(selector)).toHaveCount(count);
  if(count===2){
   await expect(chart.locator('.dania-chart-legend')).toContainText('61.72%');
   await expect(chart.locator('.dania-chart-legend')).toContainText('38.28%');
  }else{
   await expect(chart.locator('.dania-chart-note')).toContainText('2024-03');
  }
  await expect(chart.locator('a[data-citation-id="W1"]')).toBeVisible();
  expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
  await chart.screenshot({path:'dania-test-results/2010-'+(count===2?'distribution':'monthly')+'.png'});
 }
});

test('201.1 mixed-source request submits correct mode and displays actual WWW and SmartRadar citations and coverage',async({page})=>{
 await mock(page,[]);
 const calls=[];
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON();calls.push(req);
  const data=answer(req);
  data.answer.body='Saved monitoring records describe a neutrality discussion. [[SOCIAL-740]] Public guidance provides separate verification context. [[WEB-TEST-1]]';
  data.research_trail.sources=[
   {id:'SOCIAL-740',type:'SAVED_SOCIAL',title:'Synthetic saved post',url:'https://example.invalid/saved-post',read_status:'SAVED_SNAPSHOT'},
   {id:'WEB-TEST-1',type:'PUBLIC_OFFICIAL',title:'Synthetic official guidance',url:'https://example.invalid/official-guidance',read_status:'READ'}
  ];
  data.research_trail.saved_count=1;data.research_trail.read_public_count=1;
  data.research_trail.mixed_sources={status:'BOTH_CITED',public_cited:1,monitoring_cited:1,monitoring_posts:1,matched_groups:1,projects_checked:2,watchlists_checked:2};
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:/Web \+ SmartRadar/}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Compare SmartRadar neutrality findings with official public guidance.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 expect(calls[0].sourceMode).toBe('WEB_SMARTRADAR');
 const res=page.getByTestId('dania-response').last();
 await expect(res.getByTestId('dania-answer').locator('a[data-citation-id="R1"]')).toBeVisible();
 await expect(res.getByTestId('dania-answer').locator('a[data-citation-id="W1"]')).toBeVisible();
 const panel=res.getByTestId('dania-research-trail');
 await panel.locator('summary').first().click();
 await panel.getByText('Research details',{exact:true}).click();
 await expect(panel.getByTestId('dania-mixed-coverage')).toContainText('WWW citations used: 1 · SmartRadar citations used: 1');
 await expect(panel.getByTestId('dania-mixed-coverage')).toContainText('Projects checked: 2 · Watchlists checked: 2');
 await expect(panel.getByTestId('dania-mixed-coverage')).toContainText('Both source groups cited.');
});

test('201.3 sentiment donut works in every source mode without forced consent switch',async({page})=>{
 await mock(page,[]); const calls=[];
 await page.route('**/api/dania-ai/chat',route=>{
  const req=route.request().postDataJSON();calls.push(req);
  const data=answer(req),sid='RADAR-SUMMARY-ABC123';
  const hasWeb=req.sourceMode!=='SMARTRADAR_ONLY',hasRadar=req.sourceMode!=='WEB_ONLY';
  data.answer.body=(hasRadar?'**20 matching conversations** were retrieved. 18 were classified. Positive sentiment was the largest group. [[RADAR-SUMMARY-ABC123]]\n\n':'')+(hasWeb?'**12 distinct attributed public reactions** were classified. [[WEB-TEST-1]] [[WEB-TEST-2]]':'')+(hasRadar&&hasWeb?'\n\nThe samples are not added together.':'');
  data.answer.visual_primary=false;data.answer.hide_statistical_table=true;
  const chart=(title,unit,counts,source)=>({type:'doughnut',title,unit,period:'2026-11-19 – 2026-12-18',language:'English',sentiment_distribution:true,points:['Positive','Neutral','Negative'].map((label,i)=>({label,value:counts[i],source_id:source}))});
  data.answer.charts=[];
  if(hasRadar){
   data.answer.charts.push({...chart('SmartRadar sentiment distribution','Classified conversations',[9,6,3],sid),monitoring:true});
   data.research_trail.sources.unshift({id:sid,type:'SAVED_RADAR_SUMMARY',title:'SmartRadar summary',read_status:'SAVED_SNAPSHOT'});
   data.research_trail.saved_count=1;
  }
  if(hasWeb){
   data.answer.charts.push({...chart('WWW sentiment distribution','Classified public statements',[6,4,2],'WEB-TEST-1'),source_ids:['WEB-TEST-1','WEB-TEST-2']});
   data.research_trail.sources.push({id:'WEB-TEST-2',type:'PUBLIC_REPORT',title:'Second public source',url:'https://example.org/reactions',read_status:'READ'});
  }else{data.research_trail.sources=data.research_trail.sources.filter(s=>s.type.startsWith('SAVED_'));data.research_trail.read_public_count=0;}
  return route.fulfill({json:data});
 });
 await page.setViewportSize({width:390,height:844});await page.goto(fixture);
 const question='whats the sentiment distribution of the overall conversation in indonesia about election in the past 30 dsys?';
 for(const [mode,name,count] of [['WEB_ONLY',/Web only/i,1],['WEB_SMARTRADAR',/Web \+ SmartRadar/i,2],['SMARTRADAR_ONLY',/SmartRadar only/i,1]]){
  if(calls.length)await page.getByTestId('dania-new-chat-header').click();
  await page.getByRole('button',{name}).click();
  await page.getByLabel('Ask SMARTR AI',{exact:true}).fill(question);
  await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
  const res=page.getByTestId('dania-response').last(),charts=res.getByTestId('dania-chart');
  await expect(charts).toHaveCount(count);
  expect(calls.at(-1).sourceMode).toBe(mode);
  for(let i=0;i<count;i++){
   const chart=charts.nth(i);
   await expect(chart).toBeVisible();
   await expect(chart.locator('.recharts-pie-sector')).toHaveCount(3);
   for(const pct of ['50.00%','33.33%','16.67%'])await expect(chart.locator('.dania-chart-legend')).toContainText(pct);
  }
  if(mode!=='SMARTRADAR_ONLY'){
   const c=charts.last();
   await expect(c.locator('.dania-chart-note')).toContainText('public statements');
   await expect(c.locator('.dania-chart-sources a')).toHaveCount(2);
  }
  if(mode==='WEB_SMARTRADAR')await expect(res.getByTestId('dania-answer')).toContainText('not added together');
  expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
  await charts.last().screenshot({path:'dania-test-results/2013-'+mode+'-sentiment-donut.png'});
 }
});

test('201.7 source-derived theme charts follow explanation and retain all contributing sources', async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='DANIA classified 3 distinct news articles. Neutrality appeared in 2 and transparency in 2; themes can overlap. [[WEB-TEST-1]] [[WEB-TEST-2]] [[WEB-TEST-3]]';
  data.answer.visual_primary=false;data.answer.hide_statistical_table=true;
  data.research_trail.sources=[
   {id:'WEB-TEST-1',type:'PUBLIC_REPORT',title:'Article 1',url:'https://example.invalid/a1',read_status:'READ'},
   {id:'WEB-TEST-2',type:'PUBLIC_OFFICIAL',title:'Official update',url:'https://example.invalid/a2',read_status:'READ'},
   {id:'WEB-TEST-3',type:'PUBLIC_REPORT',title:'Article 3',url:'https://example.invalid/a3',read_status:'READ'}
  ];
  data.answer.charts=[{type:'bar',title:'Retrieved article themes',unit:'Articles',language:'English',public_statistical:true,public_discourse:true,source_ids:['WEB-TEST-1','WEB-TEST-2','WEB-TEST-3'],points:[{label:'Neutrality',value:2,source_id:'WEB-TEST-1'},{label:'Transparency',value:2,source_id:'WEB-TEST-2'}]}];
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:/Web only/i}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Identify the most frequently discussed concerns regarding election integrity in Indonesia using recent public discussions and news coverage.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const res=page.getByTestId('dania-response').last(),chart=res.getByTestId('dania-chart');
 await expect(chart).toBeVisible();
 const chartSources=chart.locator('.dania-chart-sources');
 await expect(chartSources.locator('a')).toHaveCount(2);
 await chartSources.getByRole('button',{name:'+1',exact:true}).click();
 await expect(chartSources.locator('a')).toHaveCount(3);
 for(const url of ['https://example.invalid/a1','https://example.invalid/a2','https://example.invalid/a3']){
  await expect(chartSources.locator('a[href="'+url+'"]')).toHaveCount(1);
 }
 await expect(chart.locator('.dania-chart-note')).toContainText('not a national poll');
 expect(await res.evaluate(n=>!!(n.querySelector('[data-testid=dania-answer]').compareDocumentPosition(n.querySelector('[data-testid=dania-chart]'))&Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
});

test('201.8 partial WWW research remains a useful answer without inventing a visualization', async({page})=>{
 await mock(page,[]);
 await page.route('**/api/dania-ai/chat',route=>{
  const data=answer(route.request().postDataJSON());
  data.answer.body='For election-integrity monitoring, group distinct relevant public statements by subject. Separate allegations from confirmed outcomes. These are suggested review categories, not measured findings.\n\nResearch basis: general analytical guidance; current public-source verification is pending.';
  data.answer.charts=[];data.answer.source_ids=[];data.answer.table={title:'',columns:[],rows:[]};
  data.answer.open_questions=[];data.research_trail.sources=[];
  data.research_trail.public_status='TIMEOUT';data.synthesis_status='PARTIAL';
  return route.fulfill({json:data});
 });
 await page.goto(fixture);
 await page.getByRole('button',{name:/Web only/i}).click();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Which election integrity concerns are most discussed?');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 const res=page.getByTestId('dania-response').last();
 await expect(res.getByTestId('dania-answer')).toContainText('group distinct relevant public statements');
 await expect(res.getByTestId('dania-answer')).toContainText('Research basis: general analytical guidance');
 await expect(res.getByTestId('dania-chart')).toHaveCount(0);
 await expect(res.getByTestId('dania-answer')).not.toContainText('Public statistical research did not complete');
});


test('staging SMARTR AI hides Knowledge Depository even when enabled',async({page})=>{
 const requests=[];await mock(page,requests);
 await page.goto(fixture+'?staging=1&knowledge=1&panel=knowledge');
 await expect(page.getByRole('heading',{name:'SMARTR AI',exact:true})).toBeVisible();
 await expect(page.getByRole('tablist',{name:'SMARTR AI features'})).toHaveCount(0);
 await expect(page.getByRole('tab',{name:'KNOWLEDGE DEPOSITORY'})).toHaveCount(0);
 await expect(page.getByLabel('Ask SMARTR AI',{exact:true})).toBeVisible();
 await page.getByLabel('Ask SMARTR AI',{exact:true}).fill('Assess synthetic evidence.');
 await page.getByRole('button',{name:'Ask SMARTR AI',exact:true}).click();
 await expect(page.getByText('Verified synthetic answer',{exact:false})).toBeVisible();
 expect(requests).toHaveLength(1);
});
