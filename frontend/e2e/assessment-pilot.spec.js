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
  // V18 keeps specialist document QA accessible without cluttering the main evidence feed.
  await page.locator('details[aria-label="Document assessment tools"] summary').click();
  const assessment=page.getByTestId('project-document-assessment');
  await assessment.getByRole('button',{name:'AI Assessment',exact:true}).click();
  await expect(assessment.getByText('0 approved documents',{exact:true})).toBeVisible();
  await expect(assessment.getByTestId('document-evaluation-modes')).toHaveCount(0);
  await expect(assessment.getByRole('button',{name:'Quick QA (free)',exact:true})).toHaveCount(0);
  await expect(assessment.getByRole('button',{name:'Two-layer model QA',exact:true})).toHaveCount(0);
  await expect(assessment.getByRole('button',{name:'Run AI Assessment (1 request)',exact:true})).toHaveCount(0);
  await assessment.getByRole('button',{name:'Developer QA tools',exact:true}).click();
  await expect(assessment.getByRole('group',{name:'Prepared software checks',exact:true})).toBeVisible();
  await expect(assessment.getByRole('group',{name:'Fictional model evaluation',exact:true})).toBeVisible();
  await assessment.getByRole('button',{name:'Run Quick QA',exact:true}).click();
  await expect(assessment.getByText('6/6 prepared answers correct',{exact:true})).toBeVisible();
  await assessment.getByRole('button',{name:'Regression QA (free)',exact:true}).click();
  await assessment.getByRole('button',{name:'Run Regression QA',exact:true}).click();
  await expect(assessment.getByText('3/6 → 6/6 prepared answers correct',{exact:true})).toBeVisible();
  await assessment.getByRole('button',{name:'Back to approved documents',exact:true}).click();
  await expect(assessment.getByText('0 approved documents',{exact:true})).toBeVisible();
  await expect(assessment.getByText('No approved documents in this project. No AI request made.',{exact:true})).toBeVisible();
  await expect(assessment.getByTestId('approved-notice-review-next-steps')).toContainText('Independent review');
  await expect(assessment.getByTestId('approved-notice-review-next-steps')).toContainText('No general post scanning');
  await expect(assessment.getByRole('button',{name:'Run AI Assessment (1 request)',exact:true})).toHaveCount(0);
  await expect(assessment.getByTestId('document-evaluation-modes')).toHaveCount(0);
  await assessment.getByRole('button',{name:'Developer QA tools',exact:true}).click();
  await assessment.getByRole('button',{name:'Two-layer model QA',exact:true}).click();
  await expect(assessment.getByTestId('fictional-evaluation-basis')).toContainText('None establishes real-world accuracy.');
  await assessment.getByRole('button',{name:'Preview two-layer request (free)',exact:true}).click();
  await expect(assessment.getByText('6 fictional cases · 2 planned requests',{exact:true})).toBeVisible();
  await expect(assessment.getByText('Paid fixture execution disabled.',{exact:true})).toBeVisible();
  await expect(assessment.getByRole('button',{name:'Run two-layer model QA (2 requests)',exact:true})).toHaveCount(0);
  await assessment.getByRole('button',{name:'Preview error diagnostics (free)',exact:true}).click();
  await expect(assessment.getByTestId('pair-error-diagnostics')).toBeVisible();
  await assessment.getByText('Value and evidence review (free)',{exact:true}).click();
  await expect(assessment.getByTestId('fictional-evidence-review')).toContainText('Strict scores unchanged.');
  await expect(assessment.getByTestId('fictional-evidence-review')).toContainText('Shared genuinely incorrect values');
  await expect(assessment.getByText('3/6 both correct · 1 both incorrect · 1 shared failed answers with matching values',{exact:true})).toBeVisible();
  await assessment.getByLabel('Fixture split').selectOption('challenge');
  await assessment.getByRole('button',{name:'Preview two-layer request (free)',exact:true}).click();
  await expect(assessment.getByText('12 fictional cases · 2 planned requests',{exact:true})).toBeVisible();
  await expect(assessment.getByText('Output token cap: 4800',{exact:true})).toBeVisible();
  await expect(assessment.getByText('Configured pair limits (daily / lifetime): 1 / 2',{exact:true})).toBeVisible();
  await assessment.getByRole('button',{name:'Check Phase 2 execution readiness (free)',exact:true}).click();
  await expect(assessment.getByTestId('actual-fictional-phase2')).toContainText('Complete the actual advanced benchmark first.');
  await expect(assessment.getByTestId('actual-fictional-phase2')).toContainText('Paid Phase 2 execution disabled.');
  await expect(assessment.getByTestId('actual-fictional-phase2').getByTestId('fixture-execution-readiness')).toContainText('A completed actual advanced Phase 1 receipt is required.');
  await assessment.getByRole('button',{name:'Preview error diagnostics (free)',exact:true}).click();
  await assessment.getByText('Consolidated neutral review readiness (free)',{exact:true}).click();
  await expect(assessment.getByTestId('neutral-notice-readiness')).toContainText('5/5 local checks passed');
  await expect(assessment.getByTestId('neutral-notice-readiness')).toContainText('12/12 draft labels awaiting independent review');
  await expect(assessment.getByTestId('neutral-notice-readiness')).toContainText('Local software checks are not model accuracy.');
  await assessment.getByText('New fictional notice review set (free)',{exact:true}).click();
  await expect(assessment.getByTestId('neutral-notice-review-pack')).toContainText('12 draft examples — independent review pending.');
  await expect(assessment.getByTestId('neutral-notice-review-pack')).toContainText('NR12');
  await expect(assessment.getByTestId('neutral-notice-scoring-demo')).toContainText('Reference examples: 12/12 · Deliberate errors: 8/12');
  await expect(assessment.getByTestId('neutral-notice-scoring-demo')).toContainText('No model execution.');
  const reviewDownloadPromise=page.waitForEvent('download');
  await assessment.getByRole('button',{name:'Download draft notice review CSV',exact:true}).click();
  const reviewDownload=await reviewDownloadPromise;
  expect(reviewDownload.suggestedFilename()).toBe('neutral-notice-draft-review.csv');
  const {readFile:readReviewCsv}=await import('node:fs/promises');
  const reviewCsv=await readReviewCsv(await reviewDownload.path(),'utf8');
  expect(reviewCsv).toContain('"source_digest"');
  expect(reviewCsv).toContain('"reviewer_expected"');
  expect(reviewCsv).toContain('"NR12"');
  const independentDownloadPromise=page.waitForEvent('download');
  await assessment.getByRole('button',{name:'Download independent first-pass worksheet',exact:true}).click();
  const independentDownload=await independentDownloadPromise;
  expect(independentDownload.suggestedFilename()).toBe('neutral-notice-independent-first-pass.csv');
  const independentCsv=await readReviewCsv(await independentDownload.path(),'utf8');
  expect(independentCsv).toContain('"reviewer_decision"');
  expect(independentCsv).toContain('"source_digest"');
  expect(independentCsv).not.toContain('"draft_expected"');
  expect(independentCsv).not.toContain('"draft_quote"');
  expect(independentCsv).not.toContain('"2025-01-08"');
  expect(independentCsv).not.toContain('Publication versus activity');
  await assessment.getByText('Conditional factual follow-up (free)',{exact:true}).click();
  await expect(assessment.getByTestId('fictional-reference-followup')).toContainText('No new model requests.');
  await expect(assessment.getByTestId('fictional-reference-followup')).toContainText('ABSTENTION WITH EXPLICIT CLUES CONTEXT REVIEW');
  await expect(assessment.getByTestId('fictional-reference-followup')).toContainText('2025-05-12');
  await expect(assessment.getByTestId('fictional-reference-followup')).toContainText('Review count is not an error count.');
  await assessment.getByText('Phase 2 verification plan (free)',{exact:true}).click();
  await expect(assessment.getByTestId('fictional-phase2-preview')).toContainText('2 proposed requests · execution disabled');
  await assessment.getByText('Prepared revision comparison (free)',{exact:true}).click();
  await expect(assessment.getByTestId('fictional-revision-demo')).toContainText('Layer 1: 10/12 → 12/12');
  await expect(assessment.getByText('Paid fixture execution disabled.',{exact:true})).toBeVisible();
  await assessment.getByRole('button',{name:'Close assessment',exact:true}).click();
  await assessment.getByRole('button',{name:'AI Assessment',exact:true}).click();
  await expect(assessment.getByText('0 approved documents',{exact:true})).toBeVisible();
  await expect(assessment.getByTestId('document-evaluation-modes')).toHaveCount(0);
  await assessment.getByRole('button',{name:'Close assessment',exact:true}).click();
  await expect(sections.getByRole('button',{name:/Candidate Watchlist|Candidate Tracking/i})).toHaveCount(0);
  await expect(page.getByRole('navigation',{name:'Project breadcrumb'}).getByRole('button',{name:/Projects/})).toBeVisible();
  expect(paid).toEqual([]);
});

test('draft reference registry is authorized, read-only and lazy loads bilingual criteria', async({page,request})=>{
 const denied=await request.post('/api/functions/registry',{data:{action:'dev1ReferenceReview',data:{}}});
 expect([401,403]).toContain(denied.status());
 await page.goto('/login');
 await page.getByLabel(/email/i).fill(email);
 await page.getByLabel(/^password$/i).fill(password);
 await page.getByRole('button',{name:/log in|masuk/i}).click();
 await page.waitForURL(url=>!url.pathname.startsWith('/login'));
 await page.goto('/administration/reference-registry');
 await expect(page.getByTestId('dev1-reference-review')).toBeVisible();
 await expect(page.getByText('Draft · Read-only / Draf · Hanya baca.',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Violation Registry',exact:true}).click();
 await page.getByRole('textbox',{name:/Search by ID or name/i}).fill('V08');
 await page.getByRole('button',{name:/V08.*Politik Uang/i}).click();
 await expect(page.getByRole('heading',{name:'V08 — Politik Uang'})).toBeVisible();
 await expect(page.getByText('V08-C01 · CORE',{exact:true})).toBeVisible();
 await expect(page.getByText('Legal mappings and approval pending. No executable legal rule.')).toBeVisible();
});

test('geographic registry loads province list and scoped administrative children', async({page})=>{
 await page.goto('/login');
 await page.getByLabel(/email/i).fill(email);
 await page.getByLabel(/^password$/i).fill(password);
 await page.getByRole('button',{name:/log in|masuk/i}).click();
 await page.waitForURL(url=>!url.pathname.startsWith('/login'));
 await page.goto('/administration/reference-registry');
 await page.getByRole('button',{name:'Geographic Registry',exact:true}).click();
 await page.getByRole('textbox',{name:/Search province/i}).fill('Aceh');
 await page.getByRole('button',{name:/11 — Aceh/}).click();
 await expect(page.getByText(/11\.01 — Kabupaten Aceh Selatan/)).toBeVisible();
 const downloadPromise=page.waitForEvent('download');
 await page.getByRole('button',{name:'Download draft reference CSV',exact:true}).click();
 const download=await downloadPromise;
 expect(download.suggestedFilename()).toBe('BAWASLU-draft-R02.csv');
 const {readFile}=await import('node:fs/promises');
 const csv=await readFile(await download.path(),'utf8');
 expect(csv).toContain('"reviewer_comment"');
 expect(csv).toContain('Kabupaten Aceh Selatan');
 expect(csv).not.toContain('Kabupaten Sleman');
 expect(csv).toContain('"11.10"');
 const workbookPromise=page.waitForEvent('download');
 await page.getByRole('button',{name:'Download draft reference Excel',exact:true}).click();
 const workbook=await workbookPromise;
 expect(workbook.suggestedFilename()).toBe('BAWASLU-draft-R02.xlsx');
 const {execFileSync}=await import('node:child_process');
 const result=JSON.parse(execFileSync('python',['-c',`import sys,json,zipfile,xml.etree.ElementTree as ET
with zipfile.ZipFile(sys.argv[1]) as z:
 assert z.testzip() is None
 root=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
 ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
 rows=root.findall('s:sheetData/s:row',ns)
 cells=[c for r in rows for c in r]
 assert all(c.attrib.get('t')=='inlineStr' for c in cells)
 assert not root.findall('.//s:f',ns)
 print(json.dumps({'rows':len(rows),'codes':[r[2].find('s:is/s:t',ns).text for r in rows[1:]]}))`,await workbook.path()],{encoding:'utf8'}));
 expect(result.rows).toBe(24);
 expect(result.codes).toContain('11.10');
 expect(result.codes).not.toContain('11.1');
 await page.getByRole('textbox',{name:/Search Kabupaten/i}).fill('Selatan');
 await expect(page.getByText(/11\.01 — Kabupaten Aceh Selatan/)).toBeVisible();
 await page.getByRole('button',{name:/Back to provinces/}).click();
 await expect(page.getByRole('textbox',{name:/Search province/i})).toBeVisible();
 await page.getByRole('button',{name:'Candidate Registry',exact:true}).click();
 await expect(page.getByText('0 populated draft records',{exact:true})).toBeVisible();
});

test('public document regression demonstration uses prepared answers only', async({page,request})=>{
 const denied=await request.post('/api/functions/registry',{data:{action:'dev1PublicDocumentDemo',data:{}}});
 expect([401,403]).toContain(denied.status());
 await page.goto('/login');
 await page.getByLabel(/email/i).fill(email);
 await page.getByLabel(/^password$/i).fill(password);
 await page.getByRole('button',{name:/log in|masuk/i}).click();
 await page.waitForURL(url=>!url.pathname.startsWith('/login'));
 await page.goto('/administration/public-document-evaluation');
 await expect(page.getByTestId('dev1-public-document-demo')).toBeVisible();
 await page.getByRole('button',{name:'Run reference-answer demo'}).click();
 await expect(page.getByText('6/6 correct',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Run example-error demo'}).click();
 await expect(page.getByText('3/6 correct',{exact:true})).toBeVisible();
 await expect(page.getByText('Actual provider requests: 0 · Live execution disabled',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Preview model request (free)'}).click();
 await expect(page.getByRole('heading',{name:'Free model request preview'})).toBeVisible();
 await expect(page.getByText('Shared accounting proposed; not provisioned. Paid browser execution remains disabled.')).toBeVisible();
 await page.getByRole('button',{name:'Compare prepared examples'}).click();
 await expect(page.getByText('3/6 → 6/6 correct',{exact:true})).toBeVisible();
 await page.goto('/administration/reference-registry');
 await page.getByRole('button',{name:'Legal & Regulatory Registry',exact:true}).click();
 await expect(page.getByText('PKPU-25-2023',{exact:true})).toBeVisible();
 await page.getByText('Bibliographic metadata audit / Audit metadata bibliografi',{exact:true}).click();
 await expect(page.getByTestId('reference-metadata-audit')).toContainText('8 draft documents');
 await expect(page.getByTestId('reference-metadata-audit')).toContainText('No external sources checked by this audit.');
 await expect(page.getByTestId('reference-metadata-audit')).toContainText('Review digest:');
 await page.getByRole('button',{name:'Social Media Policy Registry',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Supplementary platform documentation'})).toBeVisible();
});

test('official notice assessment endpoint denies unauthenticated requests', async({request})=>{
 const r=await request.post('/api/functions/socialListening',{data:{action:'campaignPublicNoticeEvaluation',id:1,data:{result_id:'1',mode:'preview'}}});
 expect([401,403]).toContain(r.status());
});

test('draft reference CSV protects spreadsheet cells', async()=>{
 const {csvCell,referenceCsv}=await import('../src/lib/referenceReviewCsv.mjs');
 expect(csvCell('=1+1')).toBe('"\'=1+1"');
 expect(csvCell('  +1')).toBe('"\'  +1"');
 expect(csvCell('a"b')).toBe('"a""b"');
 expect(referenceCsv([{id:'11.01',name_id:'Kabupaten Aceh Selatan'}])).toContain('"11.01"');
});

test('geographic workbook keeps formula-like values as text and rejects malformed codes',async()=>{
 const {geographicReferenceXlsx}=await import('../src/lib/geographicReferenceXlsx.mjs');
 const {execFileSync}=await import('node:child_process');
 const content=geographicReferenceXlsx([{id:'11.10',name_id:'=1+1 & <test>',province_code:'11'}]);
 const result=execFileSync('python',['-c',`import sys,io,zipfile,xml.etree.ElementTree as ET
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:
 assert z.testzip() is None
 root=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
 ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
 assert not root.findall('.//s:f',ns)
 cell=root.find(".//s:c[@r='D2']",ns)
 assert cell.attrib['t']=='inlineStr'
 print(cell.find('s:is/s:t',ns).text)`],{input:content,encoding:'utf8'});
 expect(result.trim()).toBe('=1+1 & <test>');
 expect(()=>geographicReferenceXlsx([{id:'11.1'}])).toThrow();
 expect(()=>geographicReferenceXlsx([{id:'=1+1'}])).toThrow();
});
