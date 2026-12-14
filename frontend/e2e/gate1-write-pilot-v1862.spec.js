import fs from 'node:fs';
import {test, expect} from '@playwright/test';

// Current Human Review UI, unchanged. Browser points ONLY at the disposable
// runner's Vite + FastAPI + localhost PostgreSQL; never Render or Supabase.
const LOCAL_URL='http://127.0.0.1:5173';
const PASSWORD='Fictional-Gate1-CI-Only-1862!';
const enabled=process.env.BAWASLU_GATE1_ISOLATED_E2E==='YES'
  && process.env.PLAYWRIGHT_BASE_URL===LOCAL_URL
  && Boolean(process.env.GATE1_CI_SEED_FILE);
test.skip(!enabled,'Isolated fictional localhost QA only');

function ids(){
  return JSON.parse(fs.readFileSync(process.env.GATE1_CI_SEED_FILE,'utf8'));
}
async function login(page,email){
  await page.goto('/login');
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(PASSWORD);
  await page.getByRole('button',{name:/log in|masuk/i}).click();
  await page.waitForURL(u=>!u.pathname.startsWith('/login'));
  const token=await page.evaluate(()=>localStorage.getItem('bawaslu_access_token'));
  expect(token?.length).toBeGreaterThan(20);
  return {Authorization:'Bearer '+token};
}
async function sourceSnapshot(request,headers,campaignId,sourceId){
  const response=await request.get(
    '/api/inbox/human-review/campaign/'+campaignId+'/source/'+sourceId,
    {headers},
  );
  expect(response.ok()).toBeTruthy();
  return response.json();
}
async function openSource(page,data){
  await page.goto('/inbox?gate1=1&campaign_id='+data.campaign_id);
  await expect(page.getByTestId('inbox-human-gate1')).toBeVisible();
  await expect(page.getByTestId('gate1-decision-status-filters')).toBeVisible();
  const queue=page.getByTestId('gate1-review-queue-items');
  const item=queue.getByRole('button',{name:new RegExp('#'+data.source_id+'\\b')});
  await expect(item).toBeVisible();
  await item.click();
  await expect(page.getByTestId('gate1-source-title')).toBeVisible();
  await expect(page.getByTestId('gate1-case-overview')).toContainText('#'+data.source_id);
  await expect(page.getByTestId('gate1-open-original-source')).toBeVisible();
}

test('synthetic QA: original Human Review page and authenticated audit API stay functional',async({page,request})=>{
  const data=ids();
  const outbound=[],pageErrors=[];
  page.on('request',req=>{
    if(/api\\.openai\\.com|socialcrawl|api\\.anthropic\\.com/i.test(req.url()))outbound.push(req.url());
  });
  page.on('pageerror',err=>pageErrors.push(err.message));
  const headers=await login(page,'gate1-ci-admin@example.invalid');
  await openSource(page,data);

  // Read-only diagnostics are available, but must not authorize writes.
  const diagnostics=page.getByTestId('gate1-pilot-diagnostics-disclosure');
  await diagnostics.locator('summary').click();
  await expect(page.getByTestId('gate1-qa-pilot-preflight')).toBeVisible();
  await page.getByTestId('gate1-check-pilot-readiness').click();
  await expect(page.getByTestId('gate1-pilot-readiness-report')).toBeVisible();

  const before=await sourceSnapshot(request,headers,data.campaign_id,data.source_id);
  expect(before.qa_audit_only).toBe(false);
  expect(before.can_review_information).toBe(true);
  expect(before.original_source_preserved).toBe(true);
  const correctionUrl='/api/inbox/human-review/campaign/'+data.campaign_id+
    '/source/'+data.source_id+'/corrections';
  const payload={
    field:'relevance',value:'RELEVANT',
    expected_revision:before.relevance_revision,
    expected_assessment_id:before.assessment_id,
    expected_source_digest:before.source_integrity_digest,
    reason:'Fictional source is relevant to the offline mock election forum',
  };
  const saved=await request.post(correctionUrl,{headers,data:payload});
  expect(saved.ok(),await saved.text()).toBeTruthy();
  const after=await sourceSnapshot(request,headers,data.campaign_id,data.source_id);
  expect(after.effective_relevance).toBe('RELEVANT');
  expect(after.source_integrity_digest).toBe(before.source_integrity_digest);
  expect(after.text_content).toBe(before.text_content);
  expect(after.original_source_preserved).toBe(true);
  // Same old revision must not win an optimistic-lock race.
  const stale=await request.post(correctionUrl,{headers,data:payload});
  expect(stale.status()).toBe(409);

  // Reloading the unchanged officer UI must still show this original source.
  await openSource(page,data);
  await expect(page.getByTestId('gate1-source-title')).toBeVisible();
  expect(outbound).toEqual([]);
  expect(pageErrors).toEqual([]);
});

test('viewer, protected campaign and watchlist-only source are denied',async({page,request})=>{
  const data=ids();
  const headers=await login(page,'gate1-ci-viewer@example.invalid');
  await openSource(page,data);
  const snapshot=await sourceSnapshot(request,headers,data.campaign_id,data.source_id);
  expect(snapshot.can_review_information).toBe(false);
  await expect(page.getByTestId('gate1-correction-workbench')).toHaveCount(0);

  const body={
    field:'relevance',value:'RELEVANT',
    expected_revision:snapshot.relevance_revision,
    expected_assessment_id:snapshot.assessment_id,
    expected_source_digest:snapshot.source_integrity_digest,
    reason:'This viewer is not authorized to change fictional evidence',
  };
  const url='/api/inbox/human-review/campaign/'+data.campaign_id+
    '/source/'+data.source_id+'/corrections';
  expect((await request.post(url,{headers,data:body})).status()).toBe(403);
  expect((await request.post(url,{data:body})).status()).toBe(401);
  expect((await request.get(
    '/api/inbox/human-review/campaign/'+data.campaign_id+
      '/source/'+data.watchlist_source_id,{headers}
  )).status()).toBe(404);

  await page.evaluate(()=>localStorage.removeItem('bawaslu_access_token'));
  const admin=await login(page,'gate1-ci-admin@example.invalid');
  const ordinary=await sourceSnapshot(
    request,admin,data.protected_campaign_id,data.protected_source_id);
  const protectedUrl='/api/inbox/human-review/campaign/'+data.protected_campaign_id+
    '/source/'+data.protected_source_id+'/corrections';
  const denied=await request.post(protectedUrl,{headers:admin,data:{
    field:'relevance',value:'IRRELEVANT',
    expected_revision:ordinary.relevance_revision,
    expected_assessment_id:ordinary.assessment_id,
    expected_source_digest:ordinary.source_integrity_digest,
    reason:'Operational evidence must not be writable through synthetic QA',
  }});
  expect(denied.status()).toBe(403);
});
