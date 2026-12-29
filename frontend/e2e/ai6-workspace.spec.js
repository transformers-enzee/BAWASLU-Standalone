import {test,expect} from '@playwright/test';
const fixture='/e2e/ai6-fixture.html';
const cid='11111111-1111-4111-8111-111111111111';
const source={id:'WEB-FIX-1',title:'Public source',type:'PUBLIC_REPORT',url:'https://example.org/report',read_status:'READ',published_at:'2026-12-20'};
const first={id:'saved-1',conversation_id:cid,title:'Synthetic research',updated_at:'2026-12-22T00:00:00Z'};
function answer(b){return {assistant:'AI-6',conversation_id:b.conversationId,turn_id:'abcdef0123456789abcdef0123456789',mode:b.mode,source_mode:'WEB_ONLY',research_status:'READ_SOURCES_AVAILABLE',synthesis_status:'COMPLETE',save_status:'SAVED',saved_chat_id:'saved-1',answer:{title:'Public answer',body:'Verified synthetic source [[WEB-FIX-1]].',draft:'',table:{columns:[],rows:[]},open_questions:[]},sources:[source]};}
async function mock(page,calls){
 let saved=[];
 await page.route('**/api/ai-6/**',route=>{
  const p=new URL(route.request().url()).pathname,m=route.request().method();
  const reply=data=>route.fulfill({json:data});
  if(p==='/api/ai-6/readiness'&&m==='GET')return reply({status:'READY',model_configured:true,persistence:'READY'});
  if(p==='/api/ai-6/saved'&&m==='GET')return reply({saved_chats:saved});
  if(p==='/api/ai-6/chat'&&m==='POST'){const b=route.request().postDataJSON();calls.push(b);saved=[first];return reply(answer(b));}
  if(p==='/api/ai-6/saved/saved-1'&&m==='GET')return reply({id:first.id,conversation_id:cid,title:first.title,messages:[{role:'user',text:'Original question'},{role:'assistant',data:answer({conversationId:cid,mode:'GENERAL_RESEARCH'})}]});
  if(p==='/api/ai-6/saved/saved-1'&&m==='PATCH'){saved=[{...first,title:route.request().postDataJSON().title}];return reply(saved[0]);}
  if(p==='/api/ai-6/saved/saved-1'&&m==='DELETE'){saved=[];return reply({ok:true});}
  throw Error('Unexpected AI-6 URL '+m+' '+p);
 });
}
test('AI-6 saves automatically, reopens history and renders safe citations',async({page})=>{
 const calls=[];await mock(page,calls);await page.goto(fixture);
 await expect(page.getByTestId('ai6-page')).toBeVisible();
 await expect(page.getByTestId('ai6-readiness')).toHaveCount(0);
 await expect(page.getByText('AI-5 reasoning engine · DANIA-inspired chat workspace')).toHaveCount(0);
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain public oversight');
 await page.getByTestId('ai6-send').click();
 await expect(page.getByTestId('ai6-answer-body')).toContainText('Verified synthetic source');
 await expect(page.getByTestId('ai6-save-indicator')).toContainText('Saved automatically');
 await expect(page.getByTestId('ai6-saved-item')).toHaveCount(1);
 expect(calls).toHaveLength(1);expect(calls[0].sourceMode).toBe('WEB_ONLY');
 expect(calls[0].requestId).toMatch(/^[0-9a-f-]{36}$/);
 await page.getByTestId('ai6-new-chat').click();
 await expect(page.getByTestId('ai6-answer')).toHaveCount(0);
 await page.getByTestId('ai6-saved-item').locator('.dania-history-open-button').click();
 await expect(page.getByTestId('ai6-answer-body')).toContainText('Verified synthetic source');
 await page.getByTestId('ai6-research-trail').locator('summary').click();
 await expect(page.getByText('Open source')).toHaveAttribute('href','https://example.org/report');
});
test('AI-6 chat search, rename and delete stay in its isolated API',async({page})=>{
 const calls=[];await mock(page,calls);await page.goto(fixture);
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain public oversight');
 await page.getByTestId('ai6-send').click();
 await page.getByLabel('Search AI-6 history').fill('not present');
 await expect(page.getByTestId('ai6-saved-item')).toHaveCount(0);
 await page.getByLabel('Search AI-6 history').fill('');
 page.once('dialog',d=>d.accept('Renamed research'));
 await page.getByRole('button',{name:'Rename Synthetic research'}).click();
 await expect(page.getByTestId('ai6-saved-item')).toContainText('Renamed research');
 page.once('dialog',d=>d.accept());
 await page.getByRole('button',{name:'Delete Renamed research'}).click();
 await expect(page.getByTestId('ai6-saved-item')).toHaveCount(0);
});
test('AI-6 shows unsupported knowledge modes honestly',async({page})=>{
 await mock(page,[]);await page.goto(fixture);
 await expect(page.getByText('Public WWW only')).toBeVisible();
 await expect(page.getByText('Knowledge Depository and internal SmartRadar retrieval are not connected to AI-6 yet.')).toBeVisible();
 await expect(page.getByTestId('ai6-page').getByText('How can I help you today?')).toBeVisible();
});

test('AI-6 preflight prevents failed showcases when model setup is incomplete',async({page})=>{
 await page.route('**/api/ai-6/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/ai-6/readiness')return route.fulfill({json:{status:'MODEL_NOT_CONFIGURED',model_configured:false}});
  if(path==='/api/ai-6/saved')return route.fulfill({json:{saved_chats:[]}});
  throw Error('Unexpected request while preflight disabled: '+path);
 });
 await page.goto(fixture);
 await expect(page.getByTestId('ai6-readiness')).toContainText('model credentials are not configured');
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain public oversight');
 await expect(page.getByTestId('ai6-send')).toBeDisabled();
});
test('AI-6 supports Enter-to-send and preserves Shift+Enter multiline input',async({page})=>{
 const calls=[];await mock(page,calls);await page.goto(fixture);
 await expect(page.getByTestId('ai6-readiness')).toHaveCount(0);
 await expect(page.getByText('AI-5 reasoning engine · DANIA-inspired chat workspace')).toHaveCount(0);
 await expect(page.getByRole('heading',{name:'AI-6 Assistant'})).toBeVisible();
 const textarea=page.getByLabel('Ask AI-6',{exact:true});
 await textarea.fill('Explain public oversight');
 await textarea.press('Shift+Enter');
 await textarea.type('with a public source');
 await expect(textarea).toHaveValue('Explain public oversight\nwith a public source');
 await textarea.press('Enter');
 await expect(page.getByTestId('ai6-answer')).toHaveCount(1);
 expect(calls).toHaveLength(1);
});


test('AI-6 DANIA-style citation opens verified original source in a new tab',async({page})=>{
 const calls=[];await mock(page,calls);
 await page.context().route('https://example.org/**',route=>route.fulfill({
  status:200,contentType:'text/html',body:'<html><title>Original public source</title></html>'
 }));
 await page.goto(fixture);
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain public oversight');
 await page.getByTestId('ai6-send').click();
 const chip=page.getByTestId('ai6-inline-citation').first();
 await expect(chip).toContainText('W1 · example.org');
 await expect(chip).toHaveAttribute('href','https://example.org/report');
 await expect(chip).toHaveAttribute('target','_blank');
 await expect(chip).toHaveAttribute('rel','noopener noreferrer');
 const popupPromise=page.waitForEvent('popup');
 await chip.click();
 const popup=await popupPromise;
 await expect(popup).toHaveURL('https://example.org/report');
 await popup.close();
 await page.getByTestId('ai6-new-chat').click();
 await page.getByTestId('ai6-saved-item').locator('.dania-history-open-button').click();
 await expect(page.getByTestId('ai6-inline-citation').first()).toHaveAttribute('href','https://example.org/report');
});

test('AI-6 only links original HTTPS evidence and removes unverified model URLs',async({page})=>{
 await page.route('**/api/ai-6/**',route=>{
  const path=new URL(route.request().url()).pathname;
  if(path==='/api/ai-6/readiness')return route.fulfill({json:{status:'READY'}});
  if(path==='/api/ai-6/saved')return route.fulfill({json:{saved_chats:[]}});
  if(path==='/api/ai-6/chat'){
   const b=route.request().postDataJSON(),r=answer(b);
   r.sources=[
    {id:'WEB-BAWASLU',type:'PUBLIC_REPORT',title:'BAWASLU official guidance',
      url:'https://www.bawaslu.go.id/guidance',read_status:'READ'},
    {id:'WEB-BAD',type:'PUBLIC_REPORT',title:'Unusable URL',
      url:'javascript:alert(1)',read_status:'READ'}
   ];
   r.answer.body='Read [[WEB-BAWASLU]]. Missing [[WEB-MADE-UP]]. Unsafe [[WEB-BAD]].';
   return route.fulfill({json:r});
  }
  throw Error('Unexpected AI-6 fixture request '+path);
 });
 await page.goto(fixture);
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain public oversight');
 await page.getByTestId('ai6-send').click();
 const chip=page.getByTestId('ai6-inline-citation');
 await expect(chip).toHaveCount(1);
 await expect(chip).toContainText('W1 · BAWASLU');
 await expect(chip).toHaveAttribute('href','https://www.bawaslu.go.id/guidance');
 await expect(page.getByTestId('ai6-source-unavailable')).toContainText('Link unavailable');
 await expect(page.getByTestId('ai6-answer-body')).toContainText('[unverified citation]');
 await expect(page.getByTestId('ai6-answer-body').locator('a[href^="javascript:"]')).toHaveCount(0);
});


test('expired login gives a clear reauthentication path and preserves the same question for safe retry',async({page})=>{
 let chatCalls=0;
 const submitted=[];
 await page.addInitScript(()=>window.localStorage.setItem('bawaslu_access_token','expired-token'));
 await page.route('**/api/ai-6/**',route=>{
  const path=new URL(route.request().url()).pathname;
  const token=route.request().headers()['authorization'];
  if(path==='/api/ai-6/readiness')return route.fulfill({json:{status:'READY',persistence:'READY'}});
  if(path==='/api/ai-6/saved')return route.fulfill({json:{saved_chats:[]}});
  if(path==='/api/ai-6/chat'){
   const body=route.request().postDataJSON();submitted.push({body,token});chatCalls++;
   if(chatCalls===1)return route.fulfill({status:401,json:{detail:'Unauthorized'}});
   if(token!=='Bearer renewed-token')return route.fulfill({status:401,json:{detail:'Unauthorized'}});
   return route.fulfill({json:answer(body)});
  }
  throw Error('Unexpected mocked AI-6 request: '+path);
 });
 await page.goto(fixture);
 const question='How does Bawaslu detect and prevent online election violations?';
 await page.getByLabel('Ask AI-6',{exact:true}).fill(question);
 await page.getByTestId('ai6-send').click();
 await expect(page.getByTestId('ai6-signin-required')).toBeVisible();
 await expect(page.getByTestId('ai6-signin-required')).toContainText('Your question is still in the editor');
 await expect(page.getByTestId('ai6-sign-in-again')).toHaveAttribute('target','_blank');
 await expect(page.getByTestId('ai6-sign-in-again')).toHaveAttribute('href',/\/login\?returnTo=/);
 await expect(page.getByTestId('ai6-answer')).toHaveCount(0);
 await expect(page.getByLabel('Ask AI-6',{exact:true})).toHaveValue(question);
 await expect(page.getByTestId('ai6-save-indicator')).not.toContainText('Not saved');
 await expect(page.getByTestId('ai6-send')).toBeDisabled();
 // Signing in from another tab updates the shared localStorage token;
 // this page must keep its in-memory question without a full reload.
 await page.evaluate(()=>window.localStorage.setItem('bawaslu_access_token','renewed-token'));
 await page.getByTestId('ai6-recheck-session').click();
 await expect(page.getByTestId('ai6-signin-required')).toHaveCount(0);
 await expect(page.getByTestId('ai6-send')).toBeEnabled();
 await page.getByTestId('ai6-send').click();
 await expect(page.getByTestId('ai6-answer')).toHaveCount(1);
 expect(submitted).toHaveLength(2);
 expect(submitted[0].body.question).toBe(question);
 expect(submitted[1].body.question).toBe(question);
 expect(submitted[0].body.requestId).toBe(submitted[1].body.requestId);
 expect(submitted[0].body.conversationId).toBe(submitted[1].body.conversationId);
 expect(submitted[1].token).toBe('Bearer renewed-token');
});

test('unauthorized preflight is recoverable without changing protected AI-6 request contracts',async({page})=>{
 await page.addInitScript(()=>window.localStorage.setItem('bawaslu_access_token','expired-token'));
 const requests=[];
 await page.route('**/api/ai-6/**',route=>{
  const url=new URL(route.request().url()).pathname;
  const current=route.request().headers()['authorization'];
  requests.push({url,current});
  if(current!=='Bearer renewed-token')return route.fulfill({status:401,json:{detail:'Unauthorized'}});
  if(url==='/api/ai-6/readiness')return route.fulfill({json:{status:'READY',persistence:'READY'}});
  if(url==='/api/ai-6/saved')return route.fulfill({json:{saved_chats:[]}});
  if(url==='/api/ai-6/chat')return route.fulfill({json:answer(route.request().postDataJSON())});
  throw Error('Unexpected AI-6 request '+url);
 });
 await page.goto(fixture);
 await expect(page.getByTestId('ai6-signin-required')).toBeVisible();
 await expect(page.getByTestId('ai6-send')).toBeDisabled();
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Explain impartial election observation');
 await page.evaluate(()=>window.localStorage.setItem('bawaslu_access_token','renewed-token'));
 await page.getByTestId('ai6-recheck-session').click();
 await expect(page.getByTestId('ai6-signin-required')).toHaveCount(0);
 await expect(page.getByTestId('ai6-readiness')).toHaveCount(0);
 await page.getByTestId('ai6-send').click();
 await expect(page.getByTestId('ai6-answer')).toHaveCount(1);
 expect(requests.some(r=>r.url==='/api/ai-6/chat'&&r.current==='Bearer renewed-token')).toBeTruthy();
});

test('AI-6 retains completed answers when saved history is full, including repeated QA questions', async ({page})=>{
 const calls=[];
 await page.route('**/api/ai-6/**',route=>{
  const path=new URL(route.request().url()).pathname;
  const method=route.request().method();
  const reply=data=>route.fulfill({json:data});
  if(path==='/api/ai-6/readiness'&&method==='GET')
   return reply({status:'READY',model_configured:true,persistence:'READY'});
  if(path==='/api/ai-6/saved'&&method==='GET')
   return reply({saved_chats:[first]});
  if(path==='/api/ai-6/chat'&&method==='POST'){
   const input=route.request().postDataJSON();
   calls.push(input);
   const result=answer(input);
   result.turn_id='unsaved-answer-'+calls.length;
   result.save_status='HISTORY_FULL';
   result.saved_chat_id=null;
   result.save_error='AI-6 answered but history is full.';
   return reply(result);
  }
  throw Error('Unexpected AI-6 history capacity fixture: '+method+' '+path);
 });
 await page.goto(fixture);
 for(let i=1;i<=3;i++){
  await page.getByLabel('Ask AI-6',{exact:true}).fill('Repeated QA research question');
  await page.getByTestId('ai6-send').click();
  await expect(page.getByTestId('ai6-answer')).toHaveCount(i);
  await expect(page.getByTestId('ai6-save-indicator')).toContainText('History full');
  await expect(page.getByTestId('ai6-history-full-warning')).toContainText(
   'Unsaved messages are not retained as follow-up context');
  await expect(page.getByTestId('ai6-answer-body').last()).toContainText(
   'Verified synthetic source');
  await expect(page.getByText(/Request failed:/)).toHaveCount(0);
 }
 expect(calls).toHaveLength(3);
 await expect(page.getByTestId('ai6-saved-item')).toHaveCount(1);
 const priorConversation=calls[0].conversationId;
 // A completely new QA conversation must also work at the saved-chat cap.
 page.once('dialog',dialog=>dialog.accept());
 await page.getByTestId('ai6-new-chat').click();
 await expect(page.getByTestId('ai6-answer')).toHaveCount(0);
 await page.getByLabel('Ask AI-6',{exact:true}).fill('Repeated QA research question');
 await page.getByTestId('ai6-send').click();
 await expect(page.getByTestId('ai6-answer')).toHaveCount(1);
 await expect(page.getByTestId('ai6-history-full-warning')).toBeVisible();
 expect(calls).toHaveLength(4);
 expect(calls[3].conversationId).not.toBe(priorConversation);
});
