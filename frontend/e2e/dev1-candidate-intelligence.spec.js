import {test,expect} from './fixtures/local-admin.js';

test('Candidate Intelligence keeps all four sections bilingual and never displays invented profiles',async({page})=>{
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 await expect(dash.getByRole('heading',{name:'Candidate Intelligence',exact:true})).toBeVisible();
 for(const heading of ['Candidate Intelligence Trend','Candidate Intelligence Overview','Situation Briefing','Priority Intelligence & Actions'])await expect(dash.getByRole('heading',{name:heading})).toBeVisible();
 await expect(dash).not.toContainText('Candidate A');
 await expect(dash).not.toContainText('Candidate B');
 await expect(dash).not.toContainText('Fictional sample data');
 await dash.getByLabel('Trend metric').selectOption('engagement');
 await dash.getByLabel('Reporting period').selectOption('7');
 await page.locator('header button[aria-pressed]').nth(1).click();
 await expect(dash.getByRole('heading',{name:'Intelijen Kandidat',exact:true})).toBeVisible();
 await expect(dash.getByRole('heading',{name:'Tren Intelijen Kandidat'})).toBeVisible();
 await expect(dash.getByRole('heading',{name:'Ringkasan Intelijen Kandidat'})).toBeVisible();
 await expect(dash.getByLabel('Periode laporan')).toHaveValue('7');
 await dash.getByRole('button',{name:'Atur ulang filter'}).click();
 await expect(dash.getByLabel('Periode laporan')).toHaveValue('30');
 await page.locator('header button[aria-pressed]').nth(0).click();
 await expect(dash.getByRole('heading',{name:'Candidate Intelligence',exact:true})).toBeVisible();
});
