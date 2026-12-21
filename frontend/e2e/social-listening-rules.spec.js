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
 const globalMonitoring=page.getByTestId('add-monitoring-menu');
 await expect(globalMonitoring.locator('summary')).toBeVisible();
 await expect(page.getByRole('button',{name:/create project/i})).toHaveCount(0);
 await globalMonitoring.locator('summary').click();
 await expect(globalMonitoring.getByRole('link',{name:'Social Listening Project'})).toHaveAttribute('href','/social-listening?create=1');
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
 await expect(page.getByLabel('Search captured posts',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Filters',exact:true}).click();
 await page.getByRole('button',{name:'Standard search',exact:true}).click();
 await expect(page.getByText('Candidate / actor',{exact:true})).toBeVisible();
 await page.getByText('Additional evidence filters',{exact:true}).click();
 await expect(page.getByText('Location evidence',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Boolean search',exact:true}).click();
 await expect(page.getByTestId('social-listening-boolean-query')).toBeVisible();
 await page.getByRole('button',{name:'Standard search',exact:true}).click();
 await expect(sections.getByRole('button',{name:/Candidate Watchlist|Candidate Tracking/i})).toHaveCount(0);
 await expect(page.locator('iframe[src*="watchlist-v2_2.html"]')).toHaveCount(0);
 await page.goto('/social-listening/campaigns/'+campaign.id+'?tab=watchlist');
 await page.getByRole('link',{name:'Watchlist workspace',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Monitored candidates'})).toBeVisible();
 await expect(page.getByTestId('candidate-listening-page-heading')).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Social Listening workspaces'})).toHaveCount(0);
 await expect(page.locator('#workspace-desktop-sidebar').getByRole('link',{name:'Candidate Listening',exact:true})).toHaveAttribute('aria-current','page');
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

test('campaign editor keeps fixed default sources and reviews cost without starting collection',async({page})=>{
 const calls=[];
 await page.route('**/api/functions/socialListening',async route=>{
  const payload=route.request().postDataJSON();
  if(payload.action==='createCampaign'){calls.push(payload);return route.fulfill({json:{campaign:{...payload.data,id:99001,status:'DRAFT'}}});}
  if(payload.action==='campaignDiscoverPreview'){calls.push(payload);return route.fulfill({json:{production_collection:true,credit_cap:15,signature:'fixture',search_pages:3}});}
  if(payload.action==='campaignDiscoverStart')throw new Error('Save must not start collection');
  return route.continue();
 });
 await page.goto('/social-listening');
 // Project creation is in the global Add Monitoring menu, not a page-local button.
 const addMenu=page.getByTestId('add-monitoring-menu');
 await addMenu.locator('summary').click();
 await addMenu.getByRole('link',{name:'Social Listening Project'}).click();
 const editor=page.getByRole('form',{name:'Project editor'});
 await expect(editor.getByLabel('Description')).toBeVisible();
 for(const label of ['Language','End date','Province (optional)','Regency / City'])await expect(editor.getByText(label,{exact:true})).toHaveCount(0);
 await expect(editor.getByRole('group',{name:/platforms/i})).toHaveCount(0);
 await editor.getByLabel('Project name *').fill('Fixed sources QA');
 await editor.getByRole('button',{name:'Continue →'}).click();
 await expect(editor.getByTestId('automatic-platform-coverage')).toBeVisible();
 await editor.getByRole('textbox',{name:'Main keywords'}).fill('pemilu');
 await editor.getByRole('textbox',{name:'Main keywords'}).press('Enter');
 await editor.getByRole('button',{name:'Continue →'}).click();
 await expect(editor.getByTestId('project-wizard-review')).toBeVisible();
 await editor.getByTestId('project-wizard-save').click();
 await expect.poll(()=>calls.length).toBe(2);
 expect(calls[0].data.platforms).toEqual(['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news']);
 expect(calls[1].action).toBe('campaignDiscoverPreview');
 await expect(page.getByRole('dialog',{name:'Activation and AI assessment progress'})).toBeVisible();
});

test('Social Listening onboarding has no redundant live monitoring notice', async ({page})=>{
 await page.goto('/social-listening');
 await expect(page.getByRole('heading',{name:'Social Listening'})).toBeVisible();
 await expect(page.getByText('Live BAWASLU monitoring.',{exact:false})).toHaveCount(0);
});
