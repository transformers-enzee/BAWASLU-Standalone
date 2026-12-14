import { defineConfig, devices } from '@playwright/test';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const backendDir = path.resolve(__dirname, '../backend');
const lifecycleQA = process.env.BAWASLU_DEV1_LOCAL_LIFECYCLE_QA === 'YES' && !process.env.PLAYWRIGHT_BASE_URL;

export default defineConfig({
  testDir: './e2e',
  timeout: 45_000,
  expect: { timeout: 8_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI
    ? [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]
    : [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]],
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
  ],
  webServer: process.env.PLAYWRIGHT_BASE_URL ? undefined : [
    {
      command: 'rm -f playwright.db && '+(lifecycleQA?'python tests/prepare_dev1_browser_lifecycle.py && ':'')+'python -m uvicorn app.main:app --host 127.0.0.1 --port 8000',
      cwd: backendDir,
      url: 'http://127.0.0.1:8000/api/health',
      reuseExistingServer: !process.env.CI&&!lifecycleQA,
      timeout: 120_000,
      env: {
        ...process.env,
        DATABASE_URL: 'sqlite:///./playwright.db',
        ...(lifecycleQA?{BAWASLU_DEV1_LOCAL_LIFECYCLE_QA:'YES',BAWASLU_DEV1_CANDIDATE_PROJECTS_ENABLED:'true',OPENAI_API_KEY:'',SOCIALCRAWL_API_KEY:'',BAWASLU_WATCHLIST_AUTO_FETCH_ENABLED:'false',BAWASLU_DEV1_APPROVED_ACCOUNT_WORKER_ENABLED:'false'}:{}),
        BAWASLU_BOOTSTRAP_ADMIN_EMAIL: 'admin@bawaslu.local',
        BAWASLU_BOOTSTRAP_ADMIN_PASSWORD: 'ChangeMeNow!',
      },
    },
    {
      command: 'npm run dev -- --host 127.0.0.1',
      cwd: __dirname,
      url: 'http://127.0.0.1:5173/login',
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
