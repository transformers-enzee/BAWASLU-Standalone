import { test as base, expect } from '@playwright/test';
import {test} from './fixtures/local-admin.js';
import config from '../playwright.config.js';

const email='admin@bawaslu.local';
const password=config.webServer?.[0]?.env?.BAWASLU_BOOTSTRAP_ADMIN_PASSWORD;
async function login(page){
 await page.goto('/login');
 await page.getByLabel(/email/i).fill(email);
 await page.getByLabel(/^password$/i).fill(password);
 await page.getByRole('button',{name:/log in|masuk/i}).click();
 await page.waitForURL(url=>!url.pathname.startsWith('/login'));
}
async function makeCampaign(request, name, token){
 const created=await request.post('/api/functions/socialListening',{
  headers:{Authorization:'Bearer '+token},
  data:{action:'createCampaign',data:{
    name,primary_keywords:['gibran'],platforms:['tiktok'],description:'Local E2E saved campaign'
  }}
 });
 expect(created.ok()).toBeTruthy();
 return {campaign:(await created.json()).campaign,token};
}
base('V3 Social Listening navigation shows campaigns, not retired Saved Searches or Review Queue',async({page})=>{
 await login(page);
 await page.goto('/social-listening');
 await expect(page.getByRole('heading',{name:'Social Listening'})).toBeVisible();
 await expect(page.getByRole('button',{name:/create project/i})).toBeVisible();
 await expect(page.getByRole('button',{name:/saved searches|review queue|discover sources/i})).toHaveCount(0);
});
test('V1.3 collected posts stay project-scoped and Watchlist is independent',async({page,request,localAdmin})=>{
 const {campaign}=await makeCampaign(request,'QA Campaign tabs '+Date.now(),localAdmin.token);
 await page.goto('/social-listening/campaigns/'+campaign.id);
 const reads=[];
 page.on('request',r=>{if(r.method()==='POST'&&r.url().includes('/api/functions/socialListening')){const data=r.postDataJSON();if(data?.action==='campaignCapturedPosts')reads.push(String(data.id));}});
 const sections=page.getByRole('navigation',{name:'Selected project sections'});
 await expect(sections.getByRole('button',{name:'Overview'})).toBeVisible();
 await sections.getByRole('button',{name:'Collected Posts',exact:true}).click();
 await expect(page.getByRole('region',{name:'Captured posts list',exact:true})).toBeVisible();
 await expect.poll(()=>reads.length).toBeGreaterThan(0);
 expect(reads.every(id=>id===String(campaign.id))).toBeTruthy();
 await page.getByRole('button',{name:'Standard search',exact:true}).click();
 await expect(page.getByLabel('Search captured posts',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:/Advanced filters/}).click();
 await expect(page.getByText('Candidate / actor',{exact:true})).toBeVisible();
 await expect(page.getByText('Location evidence',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Boolean search',exact:true}).click();
 await expect(page.getByTestId('social-listening-boolean-query')).toBeVisible();
 await page.getByRole('button',{name:'Standard search',exact:true}).click();
 await expect(sections.getByRole('button',{name:/Candidate Watchlist|Candidate Tracking/i})).toHaveCount(0);
 await expect(page.locator('iframe[src*="watchlist-v2_2.html"]')).toHaveCount(0);
 await page.goto('/social-listening/campaigns/'+campaign.id+'?tab=watchlist');
 await page.getByRole('link',{name:'Watchlist workspace',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Tracked individuals'})).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Social Listening workspaces'}).getByRole('link',{name:'Watchlist',exact:true})).toHaveAttribute('aria-current','page');
});
test('V1.3 Start Monitoring requires explicit preview and cannot silently collect on navigation',async({page,request,localAdmin})=>{
 await makeCampaign(request,'QA Discover guard '+Date.now(),localAdmin.token);
 const paid=[],actions=[];page.on('request',r=>{if(/socialcrawl\.dev|api\.openai\.com/.test(r.url()))paid.push(r.url());if(r.method()==='POST'&&r.url().includes('/api/functions/socialListening'))actions.push(r.postDataJSON()?.action)});
 await page.route('**/api/functions/socialListening',async route=>{
  const data=route.request().postDataJSON();
  if(data.action==='campaignDiscoverPreview')return route.fulfill({json:{production_collection:true,signature:'synthetic-preview',credit_cap:100,search_pages:10}});
  if(data.action==='campaignDiscoverStart')return route.abort();
  return route.continue();
 });
 await page.goto('/social-listening');
 const start=page.getByRole('button',{name:'Start Monitoring',exact:true}).first();
 await expect(start).toBeVisible();
 expect(actions).not.toContain('campaignDiscoverPreview');
 expect(actions).not.toContain('campaignDiscoverStart');
 await start.click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(dialog.getByRole('button',{name:'Activate',exact:true})).toBeEnabled();
 expect(actions).toContain('campaignDiscoverPreview');
 expect(actions).not.toContain('campaignDiscoverStart');
 await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
 expect(actions).not.toContain('campaignDiscoverStart');
 expect(paid).toEqual([]);
});

test('campaign editor offers seven selectable sources without legacy filters',async({page})=>{
 await page.goto('/social-listening');
 await page.getByRole('button',{name:/create project/i}).click();
 const editor=page.getByRole('form',{name:'Project editor'});
 // All seven sources remain selected by default; explicit selection is now supported.
 await expect(editor.getByLabel('Description')).toBeVisible();
 await expect(editor.getByRole('textbox',{name:'Main keywords'})).toBeVisible();
 await expect(editor.getByText(/Language|End date|Province \(optional|Regency \/ City/)).toHaveCount(0);
 const platforms=editor.getByRole('group',{name:'Monitoring platforms'});
 await expect(platforms).toBeVisible();
 await expect(platforms.getByRole('checkbox')).toHaveCount(7);
 for(const label of ['TikTok','Instagram','YouTube','Facebook','X','Threads','Online news'])await expect(platforms.getByRole('checkbox',{name:label,exact:true})).toBeChecked();
 await platforms.getByRole('checkbox',{name:'Instagram',exact:true}).uncheck();
 await expect(platforms.getByRole('checkbox',{name:'Instagram',exact:true})).not.toBeChecked();
 // Assert actual checkbox state instead of localized summary text.
 await expect(platforms.locator('input[type="checkbox"]:checked')).toHaveCount(6);
 await editor.getByRole('textbox',{name:'Main keywords'}).fill('pemilu');
 await editor.getByRole('textbox',{name:'Main keywords'}).press('Enter');
 const save=editor.getByRole('button',{name:'Save Draft',exact:true});
 await expect(save).toBeEnabled();
 for(const box of await platforms.getByRole('checkbox').all())await box.uncheck();
 await expect(platforms.locator('input[type="checkbox"]:checked')).toHaveCount(0);
 await expect(platforms.getByRole('alert')).toBeVisible();
 await expect(save).toBeDisabled();
 await platforms.getByRole('checkbox',{name:'Instagram',exact:true}).check();
 await expect(platforms.locator('input[type="checkbox"]:checked')).toHaveCount(1);
 await expect(platforms.getByRole('alert')).toHaveCount(0);
 await expect(save).toBeEnabled();
});


test('Social Listening onboarding has no redundant live monitoring notice', async ({page})=>{
 await page.goto('/social-listening');
 await expect(page.getByRole('heading',{name:'Social Listening'})).toBeVisible();
 await expect(page.getByText('Live BAWASLU monitoring.',{exact:false})).toHaveCount(0);
});
