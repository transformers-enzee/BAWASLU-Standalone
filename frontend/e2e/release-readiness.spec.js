import {test, expect} from './fixtures/local-admin.js';


test('release navigation exposes active modules and hides deferred modules',async({page})=>{

  await page.goto('/');
  const nav=page.locator('aside');
  // Staging's compact sidebar exposes active modules without removing authenticated routes.
  const modules=['Command Centre','Electoral Intelligence',
    'BAWASLU Intelligence','Candidate Intelligence','Monitoring','Social Listening',
    'Candidate Listening','Human Review'];
  for(const name of modules){
    await expect(nav.getByRole('link',{name,exact:true})).toBeVisible();
  }
  for(const hidden of ['Data Sources','Validation','Command Centre (New)','Command Centre (Old)',
    'Case Management','AI-5 Assistant','DANIA AI Assistant','Knowledge Depository']){
    await expect(nav.getByRole('link',{name:hidden,exact:true})).toHaveCount(0);
  }
  // The full administrative sidebar intentionally still exposes these authorized destinations.
  for(const href of ['/administration/reference-registry','/administration','/administration/quota']){
    await expect(nav.locator('a[href="'+href+'"]').first()).toBeVisible();
  }
  await expect(nav.locator('a[href="/management/ai-5"]')).toHaveCount(0);
  for(const href of ['/assistant','/ai-assistant','/ai-assistant-v2-new','/ai-4',
                      '/management/assistant','/management/ai-assistant',
                      '/management/ai-assistant-v2-new','/management/ai-4']){
    await expect(nav.locator('a[href="'+href+'"]')).toHaveCount(0);
  }
  await expect(nav.getByRole('link',{name:/^Watchlist$/i})).toHaveCount(0);
  await expect(nav.getByRole('link',{name:/^Add Intelligence$/i})).toHaveCount(0);
  const addMenu=page.getByTestId('add-monitoring-menu');
  await expect(addMenu.locator('summary')).toBeVisible();
  await addMenu.locator('summary').click();
  await expect(addMenu.getByRole('link',{name:'Social Listening Project'})).toHaveAttribute('href','/social-listening?create=1');
  await expect(addMenu.getByRole('link',{name:'Candidate Listening Profile'})).toHaveAttribute('href','/watchlist?create=1');
});

test('completed module routes remain authenticated, error-free and free of paid-provider navigation calls',async({page})=>{
  const paidCalls=[],pageErrors=[];
  page.on('request',request=>{
    if(/socialcrawl\.dev|api\.openai\.com/i.test(request.url())) paidCalls.push(request.url());
  });
  page.on('pageerror',error=>pageErrors.push(String(error)));
  const routes=['/','/command-centre-old','/command-center','/watchlist','/social-listening','/inbox','/assistant','/add','/sources','/validation','/administration'];
  // One traversal preserves the former three route-health checks.
  for(const route of routes){
    const response=await page.goto(route);
    expect(response?.status()||200).toBeLessThan(500);
    await expect(page).toHaveURL(new RegExp(route==='/'?'/$':route.replace('/','\\/')));
    await expect(page.getByRole('button',{name:/log out|keluar/i})).toBeVisible();
    await expect(page.getByText(/page not found/i)).toHaveCount(0);
    await expect(page.getByRole('alert').filter({hasText:/access denied/i})).toHaveCount(0);
    await expect(page.locator('body')).not.toContainText(/application error|uncaught runtime error/i);
  }
  expect(pageErrors).toEqual([]);
  expect(paidCalls).toEqual([]);
});
