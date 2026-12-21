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
  return route.fulfill({json:fixture(url.searchParams.get('period')||'30d',url.searchParams.get('scope')||'all')});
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
 await expect(ring.getByTestId('monitoring-ring-value')).toHaveText('7');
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
 await expect(ring.getByTestId('monitoring-ring-value')).toHaveText('18.5%');
 await expect(ring.locator('text')).toHaveCount(1);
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


test('ActivityRibbon headline responds to hovering every collection date in both directions',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 await page.getByRole('button',{name:'30D',exact:true}).click();
 const headline=page.getByTestId('monitoring-activity-value');
 const context=page.getByTestId('monitoring-activity-context');
 const hit=page.getByTestId('monitoring-ribbon-hitarea');
 await expect(headline).toHaveText('3,007');
 const box=await hit.boundingBox();
 expect(box).toBeTruthy();
 const y=box.y+box.height*.5;
 async function hoverAt(fraction,index){
  await page.mouse.move(box.x+box.width*fraction,y);
  await expect(headline).toHaveText(String((index+1)*7));
  await expect(headline).toHaveAttribute('data-selected-bucket','Day '+(index+1));
  await expect(context).toContainText('Period total: 3,007 posts');
 }
 await hoverAt(.01,0);
 await hoverAt(.98,29);
 await hoverAt(.43,13);
 await hoverAt(.17,5);
 await page.mouse.move(box.x+box.width/2,box.y-35);
 await expect(headline).toHaveText('3,007');
 await expect(headline).toHaveAttribute('data-selected-bucket','all');
 await page.getByRole('button',{name:'7D',exact:true}).click();
 await expect(headline).toHaveText('3,007');
});

test('Platform composition shows post counts without growth badges',async({page})=>{
 await mockOverview(page);await page.goto('/monitoring');
 const row=page.getByTestId('monitoring-platform-rows').getByRole('button',{name:/^Facebook:/});
 await expect(row).toContainText('557');await expect(row.locator('.mo-delta')).toHaveCount(0);
 await row.hover();await expect(page.getByTestId('monitoring-meter-selection')).toContainText('557');
});

test('Posts fetched uses a smooth count-up and count-down animation on hover',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 await page.getByRole('button',{name:'30D',exact:true}).click();
 const count=page.getByTestId('monitoring-activity-value');
 await expect(count).toHaveAttribute('data-target-value','3007');
 await expect(count).toHaveText('3,007');
 const area=page.getByTestId('monitoring-ribbon-hitarea');
 const box=await area.boundingBox();
 expect(box).toBeTruthy();
 const y=box.y+box.height*.5;
 // The rendered number should begin tweening from the previous value, rather
 // than immediately snapping to the new date's count.
 await page.mouse.move(box.x+box.width*.01,y);
 await expect(count).toHaveAttribute('data-target-value','7');
 const nearStart=Number((await count.textContent()).replace(/,/g,''));
 expect(nearStart).toBeGreaterThan(7);
 await expect(count).toHaveText('7');
 // Verify the reverse transition.
 await page.mouse.move(box.x+box.width*.98,y);
 await expect(count).toHaveAttribute('data-target-value','210');
 const earlyUpswing=Number((await count.textContent()).replace(/,/g,''));
 expect(earlyUpswing).toBeLessThan(210);
 await expect(count).toHaveText('210');
 // Leaving the chart restores the selected period's total with animation.
 await page.mouse.move(box.x+box.width/2,box.y-35);
 await expect(count).toHaveAttribute('data-target-value','3007');
 await expect(count).toHaveText('3,007');
});


test('ActivityRibbon highlights selected dates and only shows their saved quantity',async({page})=>{
 await mockOverview(page);await page.goto('/monitoring');
 const clip=page.getByTestId('monitoring-active-clip');const count=page.getByTestId('monitoring-activity-value');
 await expect(page.getByRole('button',{name:'30D'})).toHaveAttribute('aria-pressed','true');
 await expect(page.getByTestId('monitoring-activity-delta')).toHaveCount(0);
 const hit=page.getByTestId('monitoring-ribbon-hitarea');const box=await hit.boundingBox();expect(box).toBeTruthy();
 await page.mouse.move(box.x+box.width*.01,box.y+box.height/2);
 await expect(count).toHaveAttribute('data-selected-bucket','Day 1');await expect(count).toHaveText('7');
 await expect.poll(async()=>Number(await clip.getAttribute('width'))).toBeLessThan(25);
 await page.mouse.move(box.x+box.width*.43,box.y+box.height/2);
 await expect(count).toHaveAttribute('data-selected-bucket','Day 14');await expect(count).toHaveText('98');
 await page.mouse.move(box.x+box.width*.98,box.y+box.height/2);await expect(count).toHaveText('210');
 await page.mouse.move(box.x+box.width/2,box.y-35);await expect(count).toHaveText('3,007');
});

test('Rolling post readout uses directional glyphs and preserves accessibility',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 await page.getByRole('button',{name:'30D',exact:true}).click();
 const readout=page.getByTestId('monitoring-activity-value');
 await expect(readout).toHaveAttribute('data-target-value','3007');
 await expect(readout).toHaveAttribute('aria-label','3,007 posts fetched');
 await expect(readout).toHaveText('3,007');
 const box=await page.getByTestId('monitoring-ribbon-hitarea').boundingBox();
 expect(box).toBeTruthy();
 await page.mouse.move(box.x+box.width*.17,box.y+box.height*.5);
 await expect(readout).toHaveAttribute('data-target-value','42');
 await expect(readout).toHaveAttribute('aria-label','42 posts fetched');
 await expect(readout).toHaveText('42');
 await page.mouse.move(box.x+box.width*.98,box.y+box.height*.5);
 await expect(readout).toHaveAttribute('data-target-value','210');
 await expect(readout).toHaveText('210');
});


test('Zero and nonzero saved-post buckets show counts without percentage changes',async({page})=>{
 await page.route('**/api/monitoring/overview?**',route=>{
  const url=new URL(route.request().url());const data=fixture(url.searchParams.get('period')||'30d',url.searchParams.get('scope')||'all');
  data.points[0].count=0;data.points[1].count=717;data.points[2].count=4;
  return route.fulfill({json:data});
 });
 await page.goto('/monitoring');const area=page.getByTestId('monitoring-ribbon-hitarea');const box=await area.boundingBox();expect(box).toBeTruthy();
 const readout=page.getByTestId('monitoring-activity-value');
 for(const [index,value] of [[0,'0'],[1,'717'],[2,'4']]){
  await page.mouse.move(box.x+box.width*index/29,box.y+box.height/2);
  await expect(page.getByTestId('monitoring-ribbon-tooltip')).toHaveAttribute('data-active-index',String(index));
  await expect(readout).toHaveText(value);
 }
 await expect(page.locator('.mo-total .mo-delta')).toHaveCount(0);
});

test('Monitoring quantity stays simple even with huge preceding-period changes',async({page})=>{
 await page.route('**/api/monitoring/overview?**',route=>{
  const u=new URL(route.request().url());const data=fixture(u.searchParams.get('period')||'30d',u.searchParams.get('scope')||'all');
  data.total_posts=1695;data.previous_total_posts=1;data.change_pct=169400;
  return route.fulfill({json:data});
 });
 await page.goto('/monitoring');await expect(page.getByTestId('monitoring-activity-value')).toHaveText('1,695');
 await expect(page.getByTestId('monitoring-activity-delta')).toHaveCount(0);
});

test('Monitoring translates natively when the workspace language toggles to Indonesian',async({page})=>{
 await mockOverview(page);
 await page.goto('/monitoring');
 const dashboard=page.getByTestId('monitoring-v240');
 await expect(dashboard.getByRole('heading',{name:'Monitoring',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Bahasa Indonesia'}).click();
 await expect(dashboard.getByRole('heading',{name:'Pemantauan',exact:true})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Unggahan dikumpulkan'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Distribusi platform'})).toBeVisible();
 await expect(dashboard).toContainText('RINGKASAN PEMANTAUAN · DATA TERSIMPAN');
 await expect(dashboard).toContainText('WAKTU LANGSUNG · INDONESIA');
 await expect(dashboard.getByRole('button',{name:'Pemantauan Kandidat'})).toBeVisible();
 await page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:/^EN$/}).click();
 await expect(dashboard.getByRole('heading',{name:'Monitoring',exact:true})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Posts fetched'})).toBeVisible();
});

test('Monitoring cards fit in one desktop viewport with no page scroll',async({page})=>{
 await mockOverview(page);
 for(const [width,height] of [[1280,720],[1366,768],[1440,900]]){
  await page.setViewportSize({width,height});
  await page.goto('/monitoring');
  // Wait for the actual Monitoring panels to mount before sampling geometry.
  // Route hydration is asynchronous; undefined DOM measurements are not overflow.
  await expect(page.getByTestId('monitoring-v240').locator('.mo-panels')).toBeVisible();
  await expect(page.getByTestId('monitoring-platform-rows').locator('.mo-platform-row').first()).toBeVisible();
  const layout=await page.evaluate(()=>{
   const rect=document.querySelector('.mo-panels')?.getBoundingClientRect();
   const last=document.querySelector('.mo-platform-row:last-of-type')?.getBoundingClientRect();
   return {scrollHeight:document.documentElement.scrollHeight,innerHeight:innerHeight,
    panelsBottom:rect?.bottom,lastBottom:last?.bottom};
  });
  expect(layout.scrollHeight).toBeLessThanOrEqual(height+2);
  expect(layout.panelsBottom).toBeLessThanOrEqual(height);
  expect(layout.lastBottom).toBeLessThanOrEqual(height);
 }
});


test('Monitoring displays quantities for empty and populated dates',async({page})=>{
 await page.route('**/api/monitoring/overview?**',route=>{
  const url=new URL(route.request().url());const data=fixture(url.searchParams.get('period')||'30d',url.searchParams.get('scope')||'all');
  data.points[0].count=0;data.points[1].count=0;data.points[2].count=330;
  return route.fulfill({json:data});
 });
 await page.goto('/monitoring');const hit=page.getByTestId('monitoring-ribbon-hitarea');const box=await hit.boundingBox();expect(box).toBeTruthy();
 for(const [index,value] of [[0,'0'],[1,'0'],[2,'330']]){
  await page.mouse.move(box.x+box.width*index/29,box.y+box.height/2);
  await expect(page.getByTestId('monitoring-activity-value')).toHaveText(value);
 }
 await expect(page.getByTestId('monitoring-activity-delta')).toHaveCount(0);
});

test('Regional clocks show live WIB WITA WIT without status or redirect links',async({page})=>{
 await mockOverview(page);await page.goto('/monitoring');
 const section=page.getByTestId('monitoring-v240');const zone=section.getByTestId('monitoring-regional-clocks');
 for(const label of ['wib','wita','wit'])await expect(zone.getByTestId('monitoring-clock-'+label)).toHaveText(/^\d{2}:\d{2}:\d{2}$/);
 await expect(zone.locator('svg.mo-clock-face[role="img"]')).toHaveCount(3);
 const geometry=await zone.evaluate(el=>{
  const outer=el.getBoundingClientRect();
  const clocks=['wib','wita','wit'].map(label=>{
   const block=el.querySelector('[data-testid="monitoring-zone-'+label+'"]');
   const face=block.querySelector('svg.mo-clock-face');
   const digital=block.querySelector('time');
   return {label,face:face.getBoundingClientRect().toJSON(),digital:digital.getBoundingClientRect().toJSON(),hourAngle:Number(face.dataset.hourAngle)};
  });
  return {outer:outer.toJSON(),clocks};
 });
 for(const clock of geometry.clocks){
  for(const rect of [clock.face,clock.digital]){
   expect(rect.left).toBeGreaterThanOrEqual(geometry.outer.left-1);
   expect(rect.right).toBeLessThanOrEqual(geometry.outer.right+1);
   expect(rect.top).toBeGreaterThanOrEqual(geometry.outer.top-1);
   expect(rect.bottom).toBeLessThanOrEqual(geometry.outer.bottom+1);
  }
 }
 // The independent faces must be one hour apart, not three copies of WIB.
 expect((geometry.clocks[1].hourAngle-geometry.clocks[0].hourAngle+360)%360).toBeCloseTo(30,0);
 expect((geometry.clocks[2].hourAngle-geometry.clocks[1].hourAngle+360)%360).toBeCloseTo(30,0);
 const before=await zone.getByTestId('monitoring-clock-wib').textContent();
 await expect.poll(async()=>zone.getByTestId('monitoring-clock-wib').textContent(),{timeout:5000}).not.toBe(before);
 await expect(section.getByText('Snapshot checked')).toHaveCount(0);
 await expect(section.getByText('No new collection started by this page')).toHaveCount(0);
 await expect(section.getByText('NEXT CYCLE IN')).toHaveCount(0);
 await expect(section.locator('.mo-panel-foot a')).toHaveCount(0);
});

