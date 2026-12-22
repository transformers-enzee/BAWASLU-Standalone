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
 await expect(page.getByTestId('ai6-readiness')).toContainText('Ready for public research');
 const textarea=page.getByLabel('Ask AI-6',{exact:true});
 await textarea.fill('Explain public oversight');
 await textarea.press('Shift+Enter');
 await textarea.type('with a public source');
 await expect(textarea).toHaveValue('Explain public oversight\\nwith a public source');
 await textarea.press('Enter');
 await expect(page.getByTestId('ai6-answer')).toHaveCount(1);
 expect(calls).toHaveLength(1);
});
