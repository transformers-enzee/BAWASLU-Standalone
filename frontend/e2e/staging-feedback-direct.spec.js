import {test,expect} from '@playwright/test';

test('direct demo feedback URL requires demo sign-in and opens the form; sidebar links to the same URL',async({page})=>{
 const token='synthetic-feedback-demo-token';
 let submitted=false;
 await page.route('**/api/**',async route=>{
  const request=route.request(),path=new URL(request.url()).pathname,auth=request.headers().authorization;
  // Prevent the backend mock from capturing Vite's /src/api/*.js modules.
  if(!path.startsWith('/api/'))return route.continue();
  if(path==='/api/demo/login')return route.fulfill({json:{access_token:token}});
  if(path==='/api/health')return route.fulfill({json:{build_version:'190.1'}});
  if(path==='/api/public-settings')return route.fulfill({json:{public_settings:{dania_enabled:true}}});
  if(auth!=='Bearer '+token)return route.fulfill({status:401,json:{detail:'Unauthorized'}});
  if(path==='/api/auth/me')return route.fulfill({json:{id:'-2026',email:'demo@bawaslu.id',full_name:'BAWASLU Demo Viewer'}});
  if(path==='/api/functions/getMyEffectiveAccess')return route.fulfill({json:{access:{id:'-2026',status:'Active',role:'Viewer',geographic_scope:'Nationwide',permissions:{view_intelligence:true},read_only_demo:true}}});
  if(path==='/api/demo/feedback'){
   expect(request.postDataJSON()).toEqual({message:'General improvement suggestion',page_path:'/demo/feedback'});
   submitted=true;
   return route.fulfill({status:201,json:{ok:true}});
  }
  return route.fulfill({status:403,json:{detail:'Disabled in demo'}});
 });
 await page.goto('/demo/feedback');
 await expect(page.getByRole('heading',{name:'SmartRadar Demo'})).toBeVisible();
 await page.getByLabel('Password').fill('fixture-only');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page).toHaveURL(/\/demo\/feedback$/);
 await expect(page.getByRole('heading',{name:'Share your feedback'})).toBeVisible();
 await expect(page.getByRole('link',{name:'Feedback',exact:true})).toHaveAttribute('href','/demo/feedback');
 await expect(page.getByRole('link',{name:'Demo Feedback'})).toHaveCount(0);
 await page.getByLabel('Your feedback').fill('General improvement suggestion');
 await page.getByRole('button',{name:'Submit feedback'}).click();
 await expect(page.getByText('Thank you for your feedback!')).toBeVisible();
 expect(submitted).toBe(true);
 await page.getByRole('button',{name:'Submit another response'}).click();
 await expect(page.getByLabel('Your feedback')).toHaveValue('');
 await page.goto('/demo/smart-radar');
 await expect(page.getByRole('link',{name:'Feedback',exact:true})).toHaveAttribute('href','/demo/feedback');
 await page.getByRole('link',{name:'Feedback',exact:true}).click();
 await expect(page).toHaveURL(new RegExp('/demo/feedback$'));
 await page.goto('/demo/smart-radar');
 const floatingFeedback=page.getByRole('link',{name:'Share feedback'});
 await expect(floatingFeedback).toHaveAttribute('href','/demo/feedback');
 await floatingFeedback.click();
 await expect(page).toHaveURL(new RegExp('/demo/feedback$'));
 await expect(page.getByRole('heading',{name:'Share your feedback'})).toBeVisible();
});
