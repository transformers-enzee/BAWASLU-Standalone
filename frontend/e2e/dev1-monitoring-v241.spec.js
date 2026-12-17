import {test,expect} from './fixtures/local-admin.js';

// Isolated browser regression: saved-data fixtures only; never starts a crawl or AI request.
const sources=[
 ['Facebook',557,23.4],['Instagram',133,107.8],['TikTok',211,160.5],
 ['X',521,714.1],['YouTube',639,898.4],['Threads',84,200.0],['Online News',862,2593.8]
];
const total=sources.reduce((n,row)=>n+row[1],0);
function fixture(period,scope){
 const length=period==='1d'?9:period==='7d'?7:30;
 const points=Array.from({length},(_,i)=>({label:'Day '+(i+1),date:'2026-12-17T00:00:00+07:00',count:(i+1)*7}));
 return {period,scope,points,total_posts:total,previous_total_posts:400,change_pct:651.8,
  platforms:sources.map(([platform,posts,change_pct])=>({platform,posts,previous_posts:10,change_pct})),
  comparison:'previous equivalent period',generated_at:'2026-12-17T02:00:00+00:00'};
}
async function mockOverview(page){
 await page.route('**/api/monitoring/overview?**',route=>{
  const url=new URL(route.request().url());
  return route.fulfill({json:fixture(url.searchParams.get('period')||'1d',url.searchParams.get('scope')||'all')});
 });
}
test('Monitoring ring renders all 48 colored spokes and hover changes selected platform',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 const selection=page.getByTestId('monitoring-meter-selection');
 await expect(selection).toHaveAttribute('data-selected-platform','all');
 const ring=page.locator('.mo-meter-top svg');
 const segments=ring.locator('line.mo-ring-segment');
 await expect(segments).toHaveCount(48);
 await page.waitForTimeout(850);
 const positions=await ring.evaluate(svg=>{
  const box=svg.getBoundingClientRect();
  return Array.from(svg.querySelectorAll('line.mo-ring-segment')).map(line=>{
   const item=line.getBoundingClientRect();
   return {x:item.x-box.x,y:item.y-box.y,right:item.right-box.x,bottom:item.bottom-box.y,w:box.width,h:box.height};
  });
 });
 // Previous bug double-rotated the spokes; most were outside the viewport.
 expect(positions.every(p=>p.x>=-3&&p.y>=-3&&p.right<=p.w+3&&p.bottom<=p.h+3)).toBe(true);
 const rows=page.getByTestId('monitoring-platform-rows');
 await rows.getByRole('button',{name:/^Facebook:/}).hover();
 await expect(selection).toHaveAttribute('data-selected-platform','Facebook');
 await expect(selection).toContainText('557');
 await expect(selection).toContainText('18.5%');
 expect(await ring.locator('line.mo-ring-segment.is-muted').count()).toBeGreaterThan(25);
 await rows.getByRole('button',{name:/^YouTube:/}).hover();
 await expect(selection).toHaveAttribute('data-selected-platform','YouTube');
 await expect(selection).toContainText('639');
 await rows.getByRole('button',{name:/^Instagram:/}).focus();
 await expect(selection).toHaveAttribute('data-selected-platform','Instagram');
 await expect(selection).toContainText('133');
 await rows.getByRole('button',{name:/^Facebook:/}).hover();
 await expect(selection).toHaveAttribute('data-selected-platform','Facebook');
});
test('Monitoring activity tooltip tracks all horizontal positions and keyboard navigation',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 await page.getByRole('button',{name:'30D',exact:true}).click();
 const area=page.getByTestId('monitoring-ribbon-hitarea');
 const tooltip=page.getByTestId('monitoring-ribbon-tooltip');
 await expect(area).toBeVisible();
 const box=await area.boundingBox();expect(box).toBeTruthy();
 const y=box.y+box.height/2;
 async function at(fraction,index){
  await page.mouse.move(box.x+box.width*fraction,y);
  await expect(tooltip).toHaveAttribute('data-active-index',String(index));
  await expect(tooltip).toHaveAttribute('data-active-count',String((index+1)*7));
 }
 await at(.01,0);
 await at(.98,29);
 await at(.43,13);
 await at(.17,5);
 await area.focus();
 await area.press('Home');
 await expect(tooltip).toHaveAttribute('data-active-index','0');
 await area.press('ArrowRight');
 await expect(tooltip).toHaveAttribute('data-active-index','1');
 await area.press('End');
 await expect(tooltip).toHaveAttribute('data-active-index','29');
});
