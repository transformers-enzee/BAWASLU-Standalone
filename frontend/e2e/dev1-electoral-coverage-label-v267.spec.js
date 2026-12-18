import {test,expect} from './fixtures/local-admin.js';

// Uses a saved-response fixture. This is a provenance label test, not a
// classifier test, and it never starts a provider request or AI assessment.
test('Electoral Intelligence distinguishes AI-assessed records from violations in EN and ID',async({page})=>{
 await page.route('**/api/inbox/human-review/command-centre/summary?**',route=>{
  const q=new URL(route.request().url()).searchParams;
  if(q.get('electoral_compact')==='true')return route.fulfill({json:{
   complete:true,
   operations:{
    eligible_cases:265,reviewed_cases:0,ai_assessed_records:265,
    mentions:{'Jawa Barat':8},provinces:{},groups:[],
    daily:{},topics:{},concerns:{},sentiments:{},platforms:{}
   },
   filter_options:{operations:{topics:[]}}
  }});
  return route.continue();
 });
 await page.goto('/workspace-status/electoral');
 const root=page.getByTestId('electoral-intelligence-live');
 const assessed=root.getByTestId('electoral-ai-assessed-card');
 await expect(assessed).toBeVisible();
 await expect(assessed).toContainText('265');
 await expect(assessed).toContainText('AI-Assessed Records');
 await expect(assessed).toHaveAttribute('title',/not a count of potential or confirmed violations/);
 await expect(root.getByText('Potential Violation',{exact:true})).toHaveCount(0);
 const cards=root.locator('article').filter({hasText:'Officer Reviewed'});
 await expect(cards.first()).toContainText('0');
 await page.getByRole('button',{name:'Bahasa Indonesia',exact:true}).click();
 await expect(assessed).toContainText('Catatan Dinilai AI');
 await expect(assessed).toHaveAttribute('title',/bukan jumlah potensi pelanggaran/);
 await page.getByRole('button',{name:'English',exact:true}).click();
 await expect(assessed).toContainText('AI-Assessed Records');
});
