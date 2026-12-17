import {test,expect} from './fixtures/local-admin.js';

test('Social Listening directory shows all accessible projects and exports all captured CSV rows from card menu',async({page})=>{
 const projects=['BAWASLU','Politik Uang','Bandung BAWASLU','Ijazah Gibran','QA Additional Project']
   .map((name,i)=>({
    id:String(i+1),name,status:'DRAFT',description:'Saved post monitoring',
    search_mode:'KEYWORDS',primary_keywords:['pemilu'],secondary_keywords:[],
    platforms:['facebook'],evidence_count:i===0?225:3,run_count:1,
    created_at:'2026-12-01T00:00:00Z'
   }));
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='listCampaigns')
   return route.fulfill({status:200,contentType:'application/json',
    body:JSON.stringify({campaigns:projects,total:projects.length})});
  return route.continue();
 });
 let called=0;
 await page.route('**/api/social-listening/campaign/1/export.csv',async route=>{
  called++;
  return route.fulfill({status:200,
   headers:{'content-type':'text/csv; charset=utf-8',
    'content-disposition':'attachment; filename="bawaslu_campaign_1_all_captured_posts.csv"'},
   body:'\ufeffid,platform,text_content\r\n1,facebook,First captured post\r\n225,facebook,Last captured post\r\n'});
 });
 await page.goto('/social-listening');
 const projectDirectory=page.locator('.v18-project-card');
 await expect(projectDirectory).toHaveCount(5);
 await expect(page.getByTestId('featured-projects-view')).toHaveCount(0);
 await expect(page.getByRole('heading',{name:'QA Additional Project',exact:true})).toBeVisible();
 const main=projectDirectory.filter({hasText:'BAWASLU'}).first();
 await main.getByRole('button',{name:'More actions for BAWASLU'}).click();
 const action=page.getByRole('menuitem',{name:'Export all captured posts to CSV for BAWASLU'});
 await expect(action).toBeVisible();
 const incoming=page.waitForEvent('download');
 await action.click();
 const download=await incoming;
 expect(download.suggestedFilename()).toBe('bawaslu_campaign_1_all_captured_posts.csv');
 const fs=await import('node:fs/promises');
 const text=await fs.readFile(await download.path(),'utf8');
 expect(text).toContain('Last captured post');
 expect(called).toBe(1);
});
