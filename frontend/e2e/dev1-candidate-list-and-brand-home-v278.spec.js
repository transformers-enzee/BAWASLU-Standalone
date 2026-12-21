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

// Candidate directory mock: no live collection, credits or external images.
test('Candidate Listening list has unclipped image controls and aligned rows on desktop and mobile',async({page})=>{
 await page.setViewportSize({width:1260,height:900});
 const names=['Joko Widodo','Prabowo Subianto','Purbaya Yudhi Sadhewa'];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='list')return route.fulfill({json:{
   items:names.map((name,i)=>({id:i+1,name,type:'Candidate',status:'Active',candidate_aliases:i===1?['Pak Wowo','Pak Bowo','Mas Bowo']:['Joko'],province:null})),
   accounts:[],relationships:[],sources:[],categories:[]
  }});
  if(req.action==='independentWatchlistCounts')return route.fulfill({json:{
   counts:Object.fromEntries((req.data?.candidate_ids||[]).map(id=>[id,{own_posts:0,related_posts:281}]))
  }});
  return route.continue();
 });
 await page.route('**/api/banner-assets',async route=>route.fulfill({json:{
  storage_configured:true,
  assets:[{kind:'candidate',entity_id:'1',url:'/bawaslu-emblem.svg'}]
 }}));
 await page.goto('/watchlist');
 // Grid is the default for a fresh visit; this test explicitly selects List.
 await expect(page.getByRole('button',{name:'Grid',exact:true})).toHaveAttribute('aria-pressed','true');
 await page.getByRole('button',{name:'List',exact:true}).click();
 const shelf=page.locator('.v18-people-shelf.v18-people-list');
 await expect(page.getByRole('button',{name:'List',exact:true})).toHaveAttribute('aria-pressed','true');
 const cards=shelf.locator('.v18-person-card');
 await expect(cards).toHaveCount(3);
 await expect(cards.first().getByRole('heading',{name:'Joko Widodo'})).toBeVisible();
 const upload=cards.first().getByRole('button',{name:'Replace candidate portrait for Joko Widodo'});
 const remove=cards.first().getByRole('button',{name:'Remove saved image for Joko Widodo'});
 await expect(upload).toBeVisible();
 await expect(remove).toBeVisible();
 await expect(cards.first().getByRole('button',{name:'View profile'})).toBeVisible();
 await expect(cards.first().getByRole('button',{name:/Posts about them/})).toBeVisible();
 const desktop=await shelf.evaluate(element=>{
  const rows=[...element.querySelectorAll('.v18-person-card')];
  const first=rows[0],second=rows[1],rect=node=>node.getBoundingClientRect();
  const card=rect(first),portrait=rect(first.querySelector('.v18-portrait'));
  const footer=rect(first.querySelector('.v18-person-footer'));
  const controls=[...first.querySelectorAll('.v18-banner-compact-control')].map(rect);
  return {
   gridColumns:getComputedStyle(element).gridTemplateColumns.trim().split(/\s+/).length,
   shelfWidth:rect(element).width,cardWidth:card.width,cardHeight:card.height,
   portraitWidth:portrait.width,portraitHeight:portrait.height,
   nameWidth:rect(first.querySelector('h3')).width,
   footerInSameRow:Math.abs(footer.top-card.top)<3,
   secondBelowFirst:rect(second).top>=card.bottom,
   controlsCount:controls.length,
   controlsInsidePortrait:controls.every(r=>r.left>=portrait.left-1&&r.right<=portrait.right+1&&r.top>=portrait.top-1&&r.bottom<=portrait.bottom+1),
   noHorizontalOverflow:first.scrollWidth<=first.clientWidth+1
  };
 });
 expect(desktop.gridColumns).toBe(1);
 expect(desktop.cardWidth).toBeGreaterThan(desktop.shelfWidth*0.9);
 expect(desktop.cardHeight).toBeLessThan(230);
 expect(desktop.portraitWidth).toBeGreaterThanOrEqual(140);
 expect(desktop.portraitHeight).toBeLessThan(230);
 expect(desktop.nameWidth).toBeGreaterThan(150);
 expect(desktop.footerInSameRow).toBe(true);
 expect(desktop.secondBelowFirst).toBe(true);
 expect(desktop.controlsCount).toBe(2);
 expect(desktop.controlsInsidePortrait).toBe(true);
 expect(desktop.noHorizontalOverflow).toBe(true);
 // The new icon-only control still opens the existing upload dialog.
 await upload.click();
 await expect(page.getByRole('dialog')).toBeVisible();
 await page.getByRole('button',{name:'Close image upload'}).click();
 await page.setViewportSize({width:390,height:844});
 const mobile=await cards.first().evaluate(first=>{
  const rect=node=>node.getBoundingClientRect(),card=rect(first),portrait=rect(first.querySelector('.v18-portrait'));
  return {
   noOverflow:first.scrollWidth<=first.clientWidth+1,
   photoInBounds:portrait.left>=card.left-1&&portrait.right<=card.right+1,
   controlsInBounds:[...first.querySelectorAll('.v18-banner-compact-control')].every(node=>{const r=rect(node);return r.left>=portrait.left-1&&r.right<=portrait.right+1&&r.top>=portrait.top-1&&r.bottom<=portrait.bottom+1;})
  };
 });
 expect(mobile.noOverflow).toBe(true);
 expect(mobile.photoInBounds).toBe(true);
 expect(mobile.controlsInBounds).toBe(true);
 // Grid remains available and unchanged; List can be reselected.
 await page.getByRole('button',{name:'Grid',exact:true}).click();
 await expect(page.locator('.v18-people-shelf.v18-people-list')).toHaveCount(0);
 await page.getByRole('button',{name:'List',exact:true}).click();
 await expect(page.locator('.v18-people-shelf.v18-people-list')).toBeVisible();
});
