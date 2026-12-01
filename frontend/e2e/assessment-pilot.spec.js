import { test, expect } from '@playwright/test';
import config from '../playwright.config.js';

const email='admin@bawaslu.local';
const password=config.webServer?.[0]?.env?.BAWASLU_BOOTSTRAP_ADMIN_PASSWORD;

test('50-post assessment pilot preview reads campaign captures without paid provider calls', async({page,request})=>{
  const paid=[];
  page.on('request',req=>{if(/socialcrawl\.dev|api\.openai\.com/.test(req.url()))paid.push(req.url())});
  const auth=await request.post('/api/auth/login',{data:{email,password}});
  expect(auth.ok()).toBeTruthy();
  const token=(await auth.json()).access_token;
  const headers={Authorization:'Bearer '+token};
  const created=await request.post('/api/functions/socialListening',{
    headers,data:{action:'createCampaign',data:{
      name:'QA Pilot '+Date.now(),primary_keywords:['pemilu'],platforms:['tiktok'],
      description:'Synthetic browser QA campaign; no provider actions permitted.'
    }}
  });
  expect(created.ok()).toBeTruthy();
  const campaign=(await created.json()).campaign;
  const response=await request.post('/api/functions/socialListening',{
    headers,data:{action:'campaignAssessmentPilotPreview',id:campaign.id,
      data:{sample_size:50}}
  });
  expect(response.ok()).toBeTruthy();
  const pilot=await response.json();
  expect(pilot.requested).toBe(50);
  expect(pilot.total).toBe(0);
  expect(pilot.records).toEqual([]);
  expect(pilot.paid_provider_called).toBe(false);
  expect(pilot.cost_note).toMatch(/0 AI and 0 crawl credits/i);
  await page.goto('/login');
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByRole('button',{name:/log in|masuk/i}).click();
  await page.waitForURL(url=>!url.pathname.startsWith('/login'));
  const detail=await request.post('/api/functions/socialListening',{
    headers,data:{action:'getCampaign',id:campaign.id,data:{}}
  });
  expect(detail.ok(), 'Newly created project must be readable by its authorized officer').toBeTruthy();
  await page.goto('/social-listening/campaigns/'+campaign.id);
  await expect(page.getByRole('navigation',{name:'Selected project sections'})).toBeVisible();
  const sections=page.getByRole('navigation',{name:'Selected project sections'});
  await sections.getByRole('button',{name:'Collected Posts',exact:true}).click();
  await expect(page.getByRole('region',{name:'Captured posts list',exact:true})).toBeVisible();
  await expect(sections.getByRole('button',{name:/Candidate Watchlist|Candidate Tracking/i})).toHaveCount(0);
  await expect(page.getByRole('navigation',{name:'Social Listening workspaces'}).getByRole('link',{name:'Watchlist',exact:true})).toBeVisible();
  expect(paid).toEqual([]);
});
