import {test,expect} from './fixtures/local-admin.js';

// Frontend-only regression: the sidebar brand must return every officer to
// Command Centre, never the legacy leadership /management page.
test('sidebar brand opens the Command Centre from Candidate Listening',async({page})=>{
 await page.goto('/watchlist');
 const brand=page.getByRole('link',{name:'BAWASLU workspace home'});
 await expect(brand).toHaveAttribute('href','/smart-radar');
 await brand.click();
 await expect(page).toHaveURL(/\/smart-radar(?:\?.*)?$/);
});

// A later .v18-people-shelf rule used to override list-mode columns, putting
// four-column row contents into 238px cards and rendering names vertically.
test('Candidate Listening defaults to full-width readable list rows',async({page})=>{
 await page.setViewportSize({width:1280,height:900});
 const names=['Joko Widodo','Prabowo Subianto','Purbaya Yudhi Sadhewa'];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='list')return route.fulfill({json:{
   items:names.map((name,i)=>({id:i+1,name,type:'Candidate',status:'Active',candidate_aliases:[],province:null})),
   accounts:[],relationships:[],sources:[],categories:[]
  }});
  if(req.action==='independentWatchlistCounts')return route.fulfill({json:{
   counts:Object.fromEntries((req.data?.candidate_ids||[]).map(id=>[id,{own_posts:0,related_posts:0}]))
  }});
  return route.continue();
 });
 await page.goto('/watchlist');
 const shelf=page.locator('.v18-people-shelf.v18-people-list');
 await expect(page.getByRole('button',{name:'List',exact:true})).toHaveAttribute('aria-pressed','true');
 const cards=shelf.locator('.v18-person-card');
 await expect(cards).toHaveCount(3);
 await expect(cards.first().getByRole('heading',{name:'Joko Widodo'})).toBeVisible();
 const layout=await shelf.evaluate(element=>{
  const rows=[...element.querySelectorAll('.v18-person-card')];
  const first=rows[0],second=rows[1];
  const rect=node=>node.getBoundingClientRect();
  return {
   gridColumns:getComputedStyle(element).gridTemplateColumns.trim().split(/\s+/).length,
   containerWidth:rect(element).width,
   rowWidth:rect(first).width,
   portraitWidth:rect(first.querySelector('.v18-portrait')).width,
   portraitHeight:rect(first.querySelector('.v18-portrait')).height,
   nameWidth:rect(first.querySelector('.v18-person-content h3')).width,
   nameHeight:rect(first.querySelector('.v18-person-content h3')).height,
   secondBelowFirst:rect(second).top>=rect(first).bottom,
   noHorizontalOverflow:first.scrollWidth<=first.clientWidth+1
  };
 });
 expect(layout.gridColumns).toBe(1);
 expect(layout.rowWidth).toBeGreaterThan(layout.containerWidth*0.90);
 expect(layout.portraitWidth).toBeGreaterThanOrEqual(90);
 expect(layout.portraitWidth).toBeLessThanOrEqual(140);
 expect(layout.portraitHeight).toBeLessThanOrEqual(180);
 expect(layout.nameWidth).toBeGreaterThan(150);
 expect(layout.nameHeight).toBeLessThan(70);
 expect(layout.secondBelowFirst).toBe(true);
 expect(layout.noHorizontalOverflow).toBe(true);
 // The optional Grid view is still available; it has not been redesigned.
 await page.getByRole('button',{name:'Grid',exact:true}).click();
 await expect(page.locator('.v18-people-shelf.v18-people-list')).toHaveCount(0);
 await page.getByRole('button',{name:'List',exact:true}).click();
 await expect(page.locator('.v18-people-shelf.v18-people-list')).toBeVisible();
});
