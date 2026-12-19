import { test, expect } from '@playwright/test';
import { randomUUID } from 'node:crypto';
import config from '../playwright.config.js';

const ADMIN_EMAIL = 'admin@bawaslu.local';
const ADMIN_PASSWORD = config.webServer?.[0]?.env?.BAWASLU_BOOTSTRAP_ADMIN_PASSWORD;
const ANALYST_EMAIL = `qa.bali.${randomUUID()}@example.com`;
const ANALYST_PASSWORD = randomUUID();

async function apiLogin(request, email, password) {
  const response = await request.post('/api/auth/login', { data: { email, password } });
  expect(response.ok()).toBeTruthy();
  return (await response.json()).access_token;
}

async function ensureAnalyst(request) {
  const register = await request.post('/api/auth/register', {
    data: { email: ANALYST_EMAIL, password: ANALYST_PASSWORD, full_name: 'QA Bali Analyst' },
  });
  expect([200, 409]).toContain(register.status());

  const adminToken = await apiLogin(request, ADMIN_EMAIL, ADMIN_PASSWORD);
  const list = await request.post('/api/functions/registry', {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: { action: 'users', data: {} },
  });
  expect(list.ok()).toBeTruthy();
  const payload = await list.json();
  const analyst = payload.users.find((u) => u.email === ANALYST_EMAIL);
  expect(analyst).toBeTruthy();

  const assignment = await request.post('/api/functions/registry', {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: {
      action: 'setUser',
      id: analyst.id,
      data: {
        access_role: 'Provincial Analyst',
        geographic_scope: 'Province',
        province: 'Bali',
        regency_city: '',
        status: 'Active',
        permissions: {
          view_intelligence: true,
          add_intelligence: true,
          edit_intelligence: true,
          review_ai_suggestions: true,
          human_validation: false,
          verify_evidence: false,
          manage_watchlist: false,
          upload_evidence: true,
          manage_users: false,
          administration: false,
        },
      },
    },
  });
  expect(assignment.ok()).toBeTruthy();
}

async function uiLogin(page, email, password) {
  await page.goto('/login');
  await page.getByLabel(/email/i).fill(email);
  await page.getByLabel(/^password$/i).fill(password);
  await page.getByRole('button', { name: /log in|masuk/i }).click();
  await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test.beforeEach(async ({ request }) => {
  if(!config.webServer || !['127.0.0.1','localhost'].includes(new URL(config.use.baseURL).hostname)) throw new Error('QA auth fixture requires an isolated local backend');
  await ensureAnalyst(request);
});

test('national administrator retains governance access without exposing hidden navigation', async ({ page }) => {
  await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);

  const nav = page.locator('aside');
  for (const name of ['Registry', 'Manage Users', 'Quota']) {
    await expect(nav.getByRole('link', { name, exact: true })).toHaveCount(0);
  }
  // The staging sidebar hides governance and legacy entries; authorized routes remain available.
  await expect(nav.getByRole('link', { name: /^(Data Sources|Validation)$/i })).toHaveCount(0);
  await page.goto('/administration');
  await expect(page.getByRole('heading', { name: /user access management/i })).toBeVisible();
  await expect(page.getByText(/your own access assignment cannot be changed/i)).toBeVisible();
});

test('provincial analyst only sees permitted navigation and protected routes are denied', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);

  await expect(page.locator('aside').getByRole('link', { name: 'Human Review', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: /AI-5 Assistant/i })).toHaveCount(0);
  const addMenu=page.getByTestId('add-monitoring-menu');
  await expect(addMenu.locator('summary')).toBeVisible();
  await addMenu.locator('summary').click();
  await expect(addMenu.getByRole('link',{name:'Social Listening Project'})).toHaveAttribute('href','/social-listening?create=1');
  await expect(addMenu.getByRole('link',{name:'Candidate Listening Profile'})).toHaveCount(0);
  await addMenu.locator('summary').click();

  await expect(page.getByRole('link', { name: /data sources/i })).toHaveCount(0);
  await expect(page.getByRole('link', { name: /validation/i })).toHaveCount(0);
  await expect(page.getByRole('link', { name: /administration|manage users/i })).toHaveCount(0);

  for (const route of ['/sources', '/validation', '/administration']) {
    await page.goto(route);
    await expect(page.getByRole('alert')).toContainText(/access denied/i);
  }
});

test('logout returns the user to login and clears authenticated access', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);

  await page.getByRole('button', { name: /log out|keluar/i }).click();
  await page.waitForURL(/\/login/);
  await expect(page.getByRole('button', { name: /log in|masuk/i })).toBeVisible();

  await page.goto('/inbox');
  await page.waitForURL(/\/login/);
});

test('language toggle switches app-owned navigation labels', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);

  await page.locator('header button[aria-pressed]').nth(1).click();
  await expect(page.locator('html')).toHaveAttribute('lang','id');
  const reviewLink=page.locator('aside a[href="/inbox?gate1=1"]');
  await expect(reviewLink).toBeVisible();
  await expect(reviewLink).toHaveText('Tinjauan Petugas');
  await page.locator('header button[aria-pressed]').nth(0).click();
  await expect(page.locator('html')).toHaveAttribute('lang','en');
  await expect(reviewLink).toHaveText('Human Review');
});

// Generic shared shell accessibility: no additional permissions or routes.
test('keyboard skip link moves focus to the existing main landmark', async ({ page }) => {
  await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await page.goto('/administration');
  await expect(page.getByRole('heading', { name: /user access management/i })).toBeVisible();
  const skip=page.getByTestId('workspace-skip-content');
  await skip.focus();
  await expect(skip).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#workspace-main-content')).toBeFocused();
  await expect(page).toHaveURL(/\/administration$/);
});

// Verify the updated actual account-management view; no permissions added.
test('V2.11 account page uses reference banner and responsive account summary', async ({ page }) => {
  await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await page.goto('/administration');
  await expect(page.locator('.v211-section-banner h1')).toBeVisible();
  await expect(page.locator('.v211-statstrip > .intel-card')).toHaveCount(4);
  await expect(page.locator('.v211-admin-table .v211-table-scroll')).toBeVisible();
  await page.setViewportSize({width:390,height:844});
  await expect(page.locator('.v211-statstrip')).toBeVisible();
  await expect(page.locator('.v211-statstrip')).toHaveCSS('grid-template-columns', /px .*px/);
});

// Navigation-only verification on the isolated browser QA environment.
test('V2.11 monitoring group reuses routes and resource layout opens safely', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);
  const group=page.getByTestId('monitoring-navigation');
  const toggle=group.getByRole('button');
  await expect(toggle).toHaveAttribute('aria-expanded','true');
  await expect(group.locator('a[href="/social-listening"]')).toBeVisible();
  await expect(group.locator('a[href="/watchlist"]')).toBeVisible();
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-expanded','false');
  await expect(group.locator('a[href="/watchlist"]')).toBeHidden();
  await toggle.click();
  await expect(group.locator('a[href="/watchlist"]')).toBeVisible();
  await expect(page.locator('aside a[href="/inbox?gate1=1"]')).toBeVisible();
  const command=page.getByTestId('command-centre-navigation');
  await expect(command.getByRole('link',{name:'Electoral Intelligence'})).toBeVisible();
  await expect(command.getByRole('link',{name:'BAWASLU Intelligence'})).toBeVisible();
  await expect(command.getByRole('link',{name:'Candidate Intelligence'})).toBeVisible();
  for(const href of ['/case-management','/smartr-ai','/dania-knowledge']) {
    await expect(page.locator(`aside a[href="${href}"]`)).toHaveCount(0);
  }
  const requests=[];
  page.on('request',r=>{if(/\/api\/(dania-ai|dania-knowledge|ai-6)(\/|$)/.test(new URL(r.url()).pathname))requests.push(r.url())});
  await page.goto('/dania-ai?share=legacy-test#saved');
  await expect(page).toHaveURL(/\/smartr-ai\?share=legacy-test#saved$/);
  await page.goto('/smartr-ai');
  await expect(page).toHaveURL(/\/smartr-ai$/);
  await expect(page.getByTestId('workspace-section-status')).toContainText('Layout only');
  await page.goto('/dania-knowledge');
  await expect(page).toHaveURL(/\/dania-knowledge$/);
  await expect(page.getByTestId('workspace-section-status')).toContainText('No documents');
  expect(requests).toEqual([]);
});

// Monitoring now displays scoped saved data. Other workspace preview pages
// intentionally remain fictional and isolated.
test('monitoring dashboard and resource sample pages render with isolated saved data',async({page})=>{
 await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);
 let reads=0;
 await page.route('**/api/monitoring/overview?**',route=>{
  reads++;
  return route.fulfill({json:{
   period:'1d',scope:'all',points:[],total_posts:0,previous_total_posts:0,
   change_pct:0,platforms:[],generated_at:'2026-12-17T02:00:00Z',
   comparison:'previous equivalent period'
  }});
 });
 await page.goto('/monitoring');
 const overview=page.getByTestId('monitoring-v240');
 await expect(overview.getByRole('heading',{name:'Monitoring',exact:true})).toBeVisible();
 await expect(page.getByTestId('monitoring-activity-value')).toHaveText('0');
 // Monitoring uses scope selector buttons rather than duplicate route links.
 // Existing governance navigation QA separately verifies sidebar routes.
 const socialScope=overview.getByRole('button',{name:'Social Listening'});
 const candidateScope=overview.getByRole('button',{name:'Candidate Listening'});
 await expect(socialScope).toBeVisible();
 await expect(candidateScope).toBeVisible();
 await socialScope.click();
 await expect(socialScope).toHaveAttribute('aria-pressed','true');
 await expect(page.locator('.mo-ring-segment')).toHaveCount(48);
 expect(reads).toBeGreaterThan(0);
 await page.goto('/workspace-status/candidate');
 await expect(page.getByTestId('candidate-intelligence-live')).toBeVisible();
 // Electoral and BAWASLU Intelligence are live scoped workspaces;
 // Case Management and Quota remain explicit fictional UI samples.
 await page.goto('/workspace-status/electoral');
 await expect(page.getByTestId('electoral-intelligence-live')).toBeVisible();
 await page.goto('/workspace-status/bawaslu');
 await expect(page.getByTestId('bawaslu-intelligence-live')).toBeVisible();
 for(const [path,section] of [['/case-management','cases'],['/administration/quota','quota']]){
  await page.goto(path);
  await expect(page.getByTestId('workspace-sample-'+section)).toContainText('Fictional sample data');
 }
 await expect(page.getByRole('progressbar')).toHaveCount(3);
});
test('quota is not exposed to users without administration permission', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);
  await expect(page.locator('aside a[href="/administration/quota"]')).toHaveCount(0);
  await page.goto('/administration/quota');
  await expect(page.getByRole('alert')).toContainText(/access denied/i);
});
