import {test,expect} from '@playwright/test';

test('staging demo requires separate sign-in and reuses live project directory without mutation controls',async({page})=>{
 const token='demo-synthetic-token-for-browser-fixture';
 const calls=[];
 let submitted=false;
 await page.addInitScript(()=>localStorage.setItem('bawaslu_access_token','ordinary-session-must-not-be-used'));
 await page.route('**/api/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname;
  // Only stub backend endpoints; /src/api/base44Client.js must load normally.
  if(!path.startsWith('/api/'))return route.continue();
  if(path==='/api/demo/login'){
   expect(request.postDataJSON()).toEqual({email:'demo@bawaslu.id',password:'synthetic-fixture-password'});
   return route.fulfill({json:{access_token:token}});
  }
  calls.push({path,auth:request.headers().authorization});
  expect(request.headers().authorization).toBe('Bearer '+token);
  if(path==='/api/auth/me')return route.fulfill({json:{id:'-2026',email:'demo@bawaslu.id',full_name:'BAWASLU Demo Viewer'}});
  if(path==='/api/public-settings')return route.fulfill({json:{public_settings:{dania_enabled:true,dania_knowledge_enabled:false}}});
  if(path==='/api/health')return route.fulfill({json:{build_version:'190.0'}});
  if(path==='/api/functions/getMyEffectiveAccess')return route.fulfill({json:{access:{id:'-2026',status:'Active',role:'Viewer',geographic_scope:'Nationwide',permissions:{view_intelligence:true},read_only_demo:true}}});
  if(path==='/api/demo/feedback'){
   expect(request.postDataJSON()).toEqual({message:'Please add a filter.',page_path:'/demo/feedback'});
   submitted=true;
   return route.fulfill({status:201,json:{ok:true}});
  }
  if(path==='/api/banner-assets')return route.fulfill({json:{assets:[]}});
  if(path==='/api/functions/registry')return route.fulfill({json:{items:[],accounts:[]}});
  if(path==='/api/functions/socialListening'){
   expect(request.postDataJSON().action).toBe('listCampaigns');
   return route.fulfill({json:{campaigns:[{id:'17',name:'Actual QA project',description:'Fetched through the real API',status:'DRAFT',primary_keywords:['test'],evidence_count:35,run_count:1,platforms:['facebook']}]}});
  }
  return route.fulfill({status:403,json:{detail:'Disabled in demo'}});
 });
 await page.goto('/demo/social-listening');
 await expect(page.getByRole('heading',{name:'SmartRadar Demo'})).toBeVisible();
 expect(calls).toEqual([]);
 await page.getByLabel('Password').fill('synthetic-fixture-password');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByRole('heading',{name:'Actual QA project',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Open dashboard'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Start Monitoring'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Edit',exact:true})).toHaveCount(0);
 await expect(page.getByTestId('add-monitoring-menu')).toHaveCount(0);
 await expect(page.getByRole('link',{name:'SMARTR AI',exact:true})).toBeVisible();
 await expect(page.getByText('Read-only demo',{exact:true})).toBeVisible();
 await expect(page.getByRole('link',{name:'Demo Feedback'})).toHaveCount(0);
 await page.getByRole('link',{name:'Share feedback'}).click();
 await expect(page).toHaveURL(/\/demo\/feedback$/);
 await page.getByLabel('Your feedback').fill('Please add a filter.');
 await page.getByRole('button',{name:'Submit feedback'}).click();
 await expect(page.getByText('Thank you for your feedback!')).toBeVisible();
 expect(submitted).toBe(true);
 await page.getByRole('link',{name:'Return to Command Centre'}).click();
 await page.getByRole('button',{name:/log out|keluar/i}).click();
 await expect(page.getByRole('heading',{name:'SmartRadar Demo'})).toBeVisible();
 expect(await page.evaluate(()=>sessionStorage.getItem('bawaslu_live_demo_token'))).toBeNull();
 expect(await page.evaluate(()=>localStorage.getItem('bawaslu_access_token'))).toBe('ordinary-session-must-not-be-used');
});
