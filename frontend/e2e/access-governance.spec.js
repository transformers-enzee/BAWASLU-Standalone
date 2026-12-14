import { test, expect } from '@playwright/test';

const ADMIN_EMAIL = 'admin@bawaslu.local';
const ADMIN_PASSWORD = 'ChangeMeNow!';
const ANALYST_EMAIL = 'qa.bali.analyst@example.com';
const ANALYST_PASSWORD = 'QaOnlyPassword123!';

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
  await ensureAnalyst(request);
});

test('national administrator sees governance modules and cannot edit own assignment', async ({ page }) => {
  await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);

  const nav = page.locator('aside');
  for (const name of ['Registry', 'Manage Users', 'Quota']) {
    await expect(nav.getByRole('link', { name, exact: true })).toBeVisible();
  }
  // V2.11 removes legacy navigation clutter; route-level authorization is unchanged.
  await expect(nav.getByRole('link', { name: /^(Data Sources|Validation)$/i })).toHaveCount(0);
  await nav.getByRole('link', { name: 'Manage Users', exact: true }).click();
  await expect(page.getByRole('heading', { name: /user access management/i })).toBeVisible();
  await expect(page.getByText(/your own access assignment cannot be changed/i)).toBeVisible();
});

test('provincial analyst only sees permitted navigation and protected routes are denied', async ({ page }) => {
  await uiLogin(page, ANALYST_EMAIL, ANALYST_PASSWORD);

  await expect(page.locator('aside').getByRole('link', { name: 'Human Review', exact: true })).toBeVisible();
  await expect(page.getByRole('link', { name: /AI-5 Assistant/i })).toBeVisible();
  await expect(page.getByRole('link', { name: /add intelligence/i })).toBeVisible();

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
  const reviewLink=page.locator('aside a[href="/inbox"]');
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
  await expect(page.locator('aside a[href="/inbox"]')).toBeVisible();
  const command=page.getByTestId('command-centre-navigation');
  await expect(command.getByRole('link',{name:'Electoral Intelligence'})).toBeVisible();
  await expect(command.getByRole('link',{name:'BAWASLU Intelligence'})).toBeVisible();
  await expect(command.getByRole('link',{name:'Candidate Intelligence'})).toBeVisible();
  await expect(page.locator('aside a[href="/case-management"]')).toBeVisible();
  const requests=[];
  page.on('request',r=>{if(/\/api\/(dania-ai|dania-knowledge|ai-6)(\/|$)/.test(new URL(r.url()).pathname))requests.push(r.url())});
  await page.locator('aside a[href="/dania-ai"]').click();
  await expect(page).toHaveURL(/\/dania-ai$/);
  await expect(page.getByTestId('workspace-section-status')).toContainText('Layout only');
  await page.locator('aside a[href="/dania-knowledge"]').click();
  await expect(page).toHaveURL(/\/dania-knowledge$/);
  await expect(page.getByTestId('workspace-section-status')).toContainText('No documents');
  expect(requests).toEqual([]);
});

// Monitoring is a static navigation guide; the remaining preview pages use fictional samples.
test('monitoring guide and sample pages render without connecting to operational module APIs', async ({ page }) => {
  await uiLogin(page, ADMIN_EMAIL, ADMIN_PASSWORD);
  await page.goto('/monitoring');
  const guide=page.getByTestId('workspace-sample-monitoring');
  await expect(guide).toContainText('This page is a navigation guide');
  await expect(guide.getByRole('link', {name:'Explore Social Listening'})).toHaveAttribute('href','/social-listening');
  await expect(guide.getByRole('link', {name:'Explore Candidate Listening'})).toHaveAttribute('href','/watchlist');
  await expect(page.getByTestId('monitoring-source-platforms')).toBeVisible();
  for (const [path,section] of [['/workspace-status/electoral','electoral'],['/workspace-status/bawaslu','bawaslu'],['/workspace-status/candidate','candidate'],['/case-management','cases'],['/administration/quota','quota']]) {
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
