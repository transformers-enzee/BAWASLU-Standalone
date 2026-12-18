import {test,expect} from './fixtures/local-admin.js';

async function assertHeroLayout(page,testId){
 const hero=page.getByTestId(testId);
 await expect(hero).toBeVisible();
 const bg=await hero.evaluate(node=>getComputedStyle(node).backgroundImage);
 expect(bg).toContain('linear-gradient');
 const title=hero.locator('h1'),metrics=hero.locator('dl');
 await expect(title).toBeVisible();
 await expect(metrics.locator('dt')).toHaveCount(2);
 const measure=await hero.evaluate(el=>{
  const rect=node=>node.getBoundingClientRect();
  const a=rect(el),b=rect(el.querySelector('h1')),c=rect(el.querySelector('dl'));
  return {fits:c.right<=a.right+1&&c.left>=a.left-1,
    headingFits:b.right<=a.right+1&&b.left>=a.left-1,
    metricsUnderTitle:c.top>=b.bottom-1};
 });
 expect(measure.fits).toBe(true);
 expect(measure.headingFits).toBe(true);
 if((await page.viewportSize()).width<640)expect(measure.metricsUnderTitle).toBe(true);
}

test('Social Listening hero displays two real saved-data metrics without duplicate summaries',async({page})=>{
 const projects=[
  {id:'1',name:'Regional Listening',status:'ACTIVE',description:'Saved monitoring',
   search_mode:'KEYWORDS',primary_keywords:['pemilu'],secondary_keywords:[],
   platforms:['facebook'],evidence_count:245,created_at:'2026-12-01T00:00:00Z'},
  {id:'2',name:'Public Questions',status:'ACTIVE',description:'Saved monitoring',
   search_mode:'KEYWORDS',primary_keywords:['public'],secondary_keywords:[],
   platforms:['youtube'],evidence_count:55,created_at:'2026-12-02T00:00:00Z'}
 ];
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='listCampaigns')return route.fulfill({json:{campaigns:projects,total:projects.length}});
  return route.continue();
 });
 await page.setViewportSize({width:1280,height:900});
 await page.goto('/social-listening');
 const hero=page.getByTestId('social-listening-page-heading');
 await expect(hero.getByRole('heading',{name:'Social Listening'})).toBeVisible();
 await expect(hero.locator('[data-campaign-summary="Monitoring projects"] dd')).toHaveText('2');
 await expect(hero.locator('[data-campaign-summary="Project-linked source posts"] dd')).toHaveText('300');
 await expect(hero.locator('dt')).toContainText(['Projects','Saved posts']);
 await expect(page.getByTestId('social-listening-directory-heading')).not.toContainText('300');
 await expect(page.locator('[data-campaign-summary]')).toHaveCount(2);
 await assertHeroLayout(page,'social-listening-page-heading');
 await page.setViewportSize({width:390,height:844});
 await assertHeroLayout(page,'social-listening-page-heading');
 await page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:/^ID$/}).click();
 await expect(hero.getByRole('heading',{name:'Pemantauan Media Sosial'})).toBeVisible();
 await expect(hero.locator('dt')).toContainText(['Proyek','Unggahan tersimpan']);
});

test('Candidate Listening hero counts registered candidates and candidate-linked public accounts only',async({page})=>{
 const items=[
  {id:1,name:'Candidate One',type:'Candidate',status:'Active',candidate_aliases:[]},
  {id:2,name:'Candidate Two',type:'Candidate',status:'Active',candidate_aliases:[]},
  {id:3,name:'Other Entity',type:'Organization',status:'Active',candidate_aliases:[]}
 ];
 const accounts=[
  {id:11,watchlist_id:1,platform:'facebook',profile_url:'https://example.com/1'},
  {id:12,watchlist_id:1,platform:'instagram',profile_url:'https://example.com/2'},
  {id:13,watchlist_id:2,platform:'youtube',profile_url:'https://example.com/3'},
  {id:14,watchlist_id:3,platform:'tiktok',profile_url:'https://example.com/4'}
 ];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='list')return route.fulfill({json:{items,accounts,relationships:[],sources:[],categories:[]}});
  if(req.action==='independentWatchlistCounts')return route.fulfill({json:{counts:Object.fromEntries((req.data?.candidate_ids||[]).map(id=>[id,{own_posts:0,related_posts:0}]))}});
  return route.continue();
 });
 await page.setViewportSize({width:1280,height:900});
 await page.goto('/watchlist');
 const hero=page.getByTestId('candidate-listening-page-heading');
 await expect(hero.getByRole('heading',{name:'Candidate Listening'})).toBeVisible();
 await expect(hero.getByTestId('watchlist-candidate-total').locator('dd')).toHaveText('2');
 await expect(hero.getByTestId('watchlist-public-account-total').locator('dd')).toHaveText('3');
 await expect(hero.locator('dt')).toContainText(['Candidates','Public accounts']);
 await expect(page.getByTestId('candidate-listening-directory-heading')).not.toContainText('3 public accounts');
 await assertHeroLayout(page,'candidate-listening-page-heading');
 await page.setViewportSize({width:390,height:844});
 await assertHeroLayout(page,'candidate-listening-page-heading');
 await page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:/^ID$/}).click();
 await expect(hero.getByRole('heading',{name:'Pemantauan Kandidat'})).toBeVisible();
 await expect(hero.locator('dt')).toContainText(['Kandidat','Akun publik']);
});
