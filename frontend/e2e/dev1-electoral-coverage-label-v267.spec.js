import {test,expect} from './fixtures/local-admin.js';

// Uses a saved-response fixture. This is a provenance label test, not a
// classifier test, and it never starts a provider request or AI assessment.
test('Electoral Intelligence displays only explicitly flagged potential violations in EN and ID',async({page})=>{
 let potential=0;
 await page.route('**/api/inbox/human-review/command-centre/summary?**',route=>{
  const q=new URL(route.request().url()).searchParams;
  if(q.get('electoral_compact')==='true')return route.fulfill({json:{
   complete:true,
   operations:{
    eligible_cases:265,reviewed_cases:0,ai_assessed_records:265,
    potential_violation_records:potential,potential_violation_breakdown:{officer_flagged:0,ai_review_leads:potential},
    mentions:{'Jawa Barat':8},provinces:{},groups:[],
    daily:{},topics:{},concerns:{},sentiments:{},platforms:{}
   },
   filter_options:{operations:{topics:[]}}
  }});
  return route.continue();
 });
 await page.goto('/workspace-status/electoral');
 const root=page.getByTestId('electoral-intelligence-live');
 const flagged=root.getByTestId('electoral-potential-violation-card');
 await expect(flagged).toBeVisible();
 await expect(flagged).toContainText('Potential Violation');
 // 265 AI relevance assessments, but 0 explicit potential-violation flags.
 await expect(flagged).toContainText('0');
 await expect(flagged).toHaveAttribute('title',/Relevance-only AI assessments are excluded/);
 const cards=root.locator('article').filter({hasText:'Officer Reviewed'});
 await expect(cards.first()).toContainText('0');
 // A new saved summary with five actual flags updates the same metric.
 potential=5;
 await page.reload();
 await expect(flagged).toContainText('5');
 await expect(flagged).toHaveAttribute('title',/AI review leads: 5/);
 await page.getByRole('button',{name:'Bahasa Indonesia',exact:true}).click();
 await expect(flagged).toContainText('Potensi Pelanggaran');
 await expect(flagged).toHaveAttribute('title',/Petunjuk AI untuk ditinjau: 5/);
 await page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:/^EN$/}).click();
 await expect(flagged).toContainText('Potential Violation');
});
