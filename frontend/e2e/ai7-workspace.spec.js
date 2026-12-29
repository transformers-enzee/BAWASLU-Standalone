import {test,expect} from '@playwright/test'
for(const width of [390,1366]){
test('AI-7 research, chart and private history at '+width,async({page,context})=>{
 await context.grantPermissions(['clipboard-read','clipboard-write'])
 await page.setViewportSize({width,height:840})
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 let sent=0,turn,stored=false
 await page.route('**/api/ai-7/**',async route=>{
  const req=route.request(),path=new URL(req.url()).pathname.slice('/api/ai-7'.length)
  if(path==='/readiness')return route.fulfill({json:{configured:true,management:true,radar:true}})
  if(path==='/chat'){
    sent++
    turn={...req.postDataJSON(),title:'North coast intake',language:'English',coverage:'complete',verification:'reviewed',
     blocks:[{text:'Reports fell by **50%** from January to March.',refs:['W1']}],
     sources:[{id:'W1',url:'https://example.org/registry',title:'Intake register',group:'web',excerpt:'January 120, February 90, March 60.'}],
     series:[{metric:'Monthly receipts',population:'North',period:'Q1',unit:'reports',kind:'line',points:['January','February','March'].map((label,i)=>({label,value:120-i*30,source:'W1'}))}],
     trail:[],show_visual:true,suggestions:['What can we conclude?']}
    return route.fulfill({json:{turn,saved:false,reason:'full'}})
  }
  if(path.endsWith('/retry')){stored=true;return route.fulfill({json:{turn,saved:true}})}
  if(path==='/history')return route.fulfill({json:stored?[turn]:[]})
  return route.fulfill({json:{turns:[turn],files:[]}})
 })
 await page.goto('/e2e/ai7-fixture.html')
 const q=page.getByLabel('Message AI-7')
 await expect(q).toBeVisible()
 await page.screenshot({path:'ai7-test-results/empty-'+width+'.png'})
 await q.fill('How did reports change?')
 await q.dispatchEvent('keydown',{key:'Enter',isComposing:true,bubbles:true})
 await q.press('Shift+Enter')
 expect(await q.inputValue()).toContain('\n')
 await q.press('Enter')
 await expect(page.getByText('50%',{exact:true})).toBeVisible()
 await expect(page.locator('.recharts-line-curve')).toBeVisible()
 await page.getByRole('button',{name:'Copy',exact:true}).click()
 expect(await page.evaluate(()=>navigator.clipboard.readText())).toContain('February')
 await page.getByText('Retry save').click()
 await expect(page.getByText('Saved privately')).toBeVisible()
 await page.getByText('Hide chart').click()
 await expect(page.getByText('50%',{exact:true})).toBeVisible()
 await page.getByText('Show chart').click()
 await page.getByText('What can we conclude?').click()
 await expect(q).toHaveValue('What can we conclude?')
 await q.fill('')
 await expect.poll(()=>sent).toBe(1)
 await page.screenshot({path:'ai7-test-results/answer-'+width+'.png'})
 expect(await page.evaluate(()=>document.body.scrollWidth<=window.innerWidth)).toBeTruthy()
 await page.getByText('New chat').click()
 if(width<1100)await page.getByLabel('Chat history').click()
 await page.getByTitle('North coast intake').click()
 await expect(page.getByText('50%',{exact:true})).toBeVisible()
 expect(errors).toEqual([])
})}
