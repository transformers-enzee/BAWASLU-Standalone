import {test,expect} from './fixtures/local-admin.js';

const today=()=>new Date().toISOString().slice(0,10);
async function mockIntelligenceSources(page,{failBawaslu=false,fiveCandidates=false}={}){
 const calls={electoral:0,bawaslu:0,candidates:0,queries:[]};
 await page.route('**/api/inbox/human-review/command-centre/summary?**',route=>{
  const q=new URL(route.request().url()).searchParams;
  calls.queries.push(Object.fromEntries(q.entries()));
  if(q.get('electoral_compact')==='true'){
   calls.electoral++;
   return route.fulfill({json:{complete:true,operations:{
    eligible_cases:23,reviewed_cases:7,ai_assessed_records:0,
    mentions:{'Jawa Barat':9,'Jawa Timur':4,'Jawa Tengah':3},
    groups:[{id:'e-1',type:'monitor',label:'Election administration',total:10}]}}});
  }
  if(q.get('bawaslu_workspace')==='true'){
   calls.bawaslu++;
   return failBawaslu?route.fulfill({status:503,json:{reason:'UNAVAILABLE'}}):
    route.fulfill({json:{complete:true,reputation:{feedback_landscape:{
     totals:{records:27,reviewed:4},topics:{credibility:{records:10,sentiments:{NEGATIVE:10}},supervision:{records:7,sentiments:{NEGATIVE:7}},education:{records:5,sentiments:{POSITIVE:5}},transparency:{records:3,sentiments:{POSITIVE:3}},integrity:{records:1,sentiments:{NEGATIVE:1}},unclassified:{records:1,sentiments:{POSITIVE:1}}}
    }}}});
  }
  return route.continue();
 });
 await page.route('**/api/functions/registry',route=>{
  const body=route.request().postDataJSON()||{};
  if(body.action==='list')return route.fulfill({json:{items:[
   {id:'81',type:'Candidate',status:'Active',name:'Candidate Alpha'},
   {id:'82',type:'Candidate',status:'Active',name:'Candidate Beta'},
   ...(fiveCandidates?[
    {id:'83',type:'Candidate',status:'Active',name:'Candidate Gamma'},
    {id:'84',type:'Candidate',status:'Active',name:'Candidate Delta'},
    {id:'85',type:'Candidate',status:'Active',name:'Candidate Epsilon'}]:[])
  ],accounts:[],relationships:[],sources:[],categories:[]}});
  if(body.action==='candidateIntelligenceMetricsBatch'){
   calls.candidates++;
   const day=today();
   return route.fulfill({json:{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:{
     '81':{daily:[{date:day,mentions:12}]},
     '82':{daily:[{date:day,mentions:4}]},
     ...(fiveCandidates?{'83':{daily:[{date:day,mentions:3}]},'84':{daily:[{date:day,mentions:2}]},'85':{daily:[{date:day,mentions:1}]}}:{})
    }
   }});
  }
  return route.continue();
 });
 return calls;
}
test('authenticated root opens Command Centre and reads three independent saved intelligence sources',async({page})=>{
 const paid=[];
 page.on('request',request=>{if(/api\.openai\.com|socialcrawl\.dev/i.test(request.url()))paid.push(request.url())});
 const calls=await mockIntelligenceSources(page);
 await page.goto('/');
 await expect(page).toHaveURL(/\/smart-radar(?:\?.*)?$/);
 const root=page.getByTestId('command-centre-landing');
 await expect(root).toBeVisible();
 await expect(root.getByTestId('command-centre-electoral')).toHaveAttribute('data-source-state','ready');
 await expect(root.getByTestId('command-centre-bawaslu')).toHaveAttribute('data-source-state','ready');
 await expect(root.getByTestId('command-centre-candidate')).toHaveAttribute('data-source-state','ready');
 await expect(root.getByTestId('command-centre-electoral')).toContainText('23');
 await expect(root.getByTestId('command-centre-regions')).toContainText('Jawa Barat');
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('27');
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('10');
 await expect(root.getByTestId('command-centre-candidate')).toContainText('Candidate Alpha');
 await expect(root.getByTestId('command-centre-candidate')).toContainText('12');
 await expect(root.getByTestId('command-centre-situation-briefing')).toContainText('16');
 const note=root.locator('.ccm-brief-note');
 await expect(note).toHaveText('Electoral/BAWASLU: All-time · Candidate: 7D');
 await expect(note).toHaveAttribute('title',/Counts may overlap across modules/);
 expect(calls.electoral).toBeGreaterThan(0);
 expect(calls.bawaslu).toBeGreaterThan(0);
 expect(calls.candidates).toBeGreaterThan(0);
 for(const query of calls.queries.filter(q=>q.electoral_compact==='true'||q.bawaslu_workspace==='true')){
  expect(query.date_from).toBeUndefined();expect(query.date_to).toBeUndefined();
 }
 await expect(root.getByTestId('command-centre-bawaslu-treemap').locator('.ccm-tile')).toHaveCount(6);
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('all history');
 await expect(root.getByTestId('command-centre-electoral')).toContainText('all history');
 expect(paid).toEqual([]);
 await expect(root.getByRole('link',{name:/Explore Electoral Intelligence/i})).toHaveAttribute('href','/workspace-status/electoral');
 await expect(root.getByRole('link',{name:/Explore BAWASLU Intelligence/i})).toHaveAttribute('href','/workspace-status/bawaslu');
 await expect(root.getByRole('link',{name:/Explore Candidate Intelligence/i})).toHaveAttribute('href','/workspace-status/candidate');
 await expect(root.getByRole('heading',{name:'Election Cycle'})).toBeVisible();
 await expect(root.getByTestId('command-centre-situation-briefing')).toBeVisible();
 await expect(page.getByRole('group',{name:'Command Centre workspace'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Detailed Framework'})).toHaveCount(0);
 await page.goto('/smart-radar?view=framework');
 await expect(page.getByTestId('dev2-command-centre-framework')).toBeVisible();
});
test('a failed intelligence source shows unavailable rather than fabricated zero',async({page})=>{
 await mockIntelligenceSources(page,{failBawaslu:true});
 await page.goto('/smart-radar');
 const root=page.getByTestId('command-centre-landing');
 await expect(root.getByTestId('command-centre-bawaslu')).toHaveAttribute('data-source-state','error');
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('unavailable');
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('—');
 await expect(root.getByTestId('command-centre-electoral')).toHaveAttribute('data-source-state','ready');
 await expect(root.getByTestId('command-centre-candidate')).toHaveAttribute('data-source-state','ready');
});

test('desktop Command Centre fits viewport and five candidates without nested scroll',async({page})=>{
 await page.setViewportSize({width:1500,height:820});
 await mockIntelligenceSources(page,{fiveCandidates:true});
 await page.goto('/smart-radar');
 const root=page.getByTestId('command-centre-landing');
 await expect(root.getByTestId('command-centre-candidate')).toHaveAttribute('data-source-state','ready');
 const table=root.locator('.ccm-candidate-table');
 await expect(table.locator('tbody tr')).toHaveCount(5);
 const metrics=await page.evaluate(()=>{
  const box=selector=>document.querySelector(selector).getBoundingClientRect();
  const candidate=document.querySelector('.ccm-candidate-body');
  const rows=[...document.querySelectorAll('.ccm-candidate-table tbody tr')];
  return {
   documentHeight:document.documentElement.scrollHeight,viewport:window.innerHeight,
   rootBottom:box('.ccm-root').bottom,mainBottom:box('#workspace-main-content').bottom,
   candidateOverflow:getComputedStyle(candidate).overflowY,
   candidateScrollHeight:candidate.scrollHeight,candidateClientHeight:candidate.clientHeight,
   rowBottom:rows.at(-1)?.getBoundingClientRect().bottom,
   footerTop:box('.ccm-candidate .ccm-foot').top,
   titleBottom:box('.ccm-title').bottom,
   cycleTop:box('.ccm-cycle').top,
   cycleBottom:box('.ccm-cycle').bottom,
   disclaimerBottom:box('.ccm-disclaimer').bottom,
   progressBottom:box('.ccm-progress').bottom,
   briefingTop:box('.ccm-brief').top,
   briefingBottom:box('.ccm-brief').bottom,
   panelsTop:box('.ccm-panels').top
  };
 });
 expect(metrics.documentHeight).toBeLessThanOrEqual(metrics.viewport+2);
 expect(metrics.rootBottom).toBeLessThanOrEqual(metrics.viewport+2);
 expect(metrics.mainBottom).toBeLessThanOrEqual(metrics.viewport+2);
 expect(metrics.candidateOverflow).not.toBe('auto');
 expect(metrics.candidateOverflow).not.toBe('scroll');
 expect(metrics.rowBottom).toBeLessThan(metrics.footerTop);
 expect(metrics.candidateScrollHeight).toBeLessThanOrEqual(metrics.candidateClientHeight+1);
 // Three distinct vertical sections must have visible gaps, not touch or overlap.
 expect(metrics.cycleTop-metrics.titleBottom).toBeGreaterThanOrEqual(5);
 expect(metrics.briefingTop-metrics.cycleBottom).toBeGreaterThanOrEqual(5);
 expect(metrics.panelsTop-metrics.briefingBottom).toBeGreaterThanOrEqual(5);
 // The election schedule note and empty phase bar must not be clipped.
 expect(metrics.disclaimerBottom).toBeLessThanOrEqual(metrics.cycleBottom-3);
 expect(metrics.progressBottom).toBeLessThanOrEqual(metrics.cycleBottom-3);
 // The candidate list should use its body rather than leave a large empty band.
 expect(metrics.footerTop-metrics.rowBottom).toBeLessThanOrEqual(28);
 await expect(root.getByTestId('command-centre-bawaslu-treemap').locator('.ccm-tile')).toHaveCount(6);
});

test('large desktop Command Centre has clean spacing without clipping or page scroll',async({page})=>{
 await page.setViewportSize({width:1600,height:900});
 await mockIntelligenceSources(page,{fiveCandidates:true});
 await page.goto('/smart-radar');
 const root=page.getByTestId('command-centre-landing');
 await expect(root.getByTestId('command-centre-candidate')).toHaveAttribute('data-source-state','ready');
 await expect(root.locator('.ccm-candidate-table tbody tr')).toHaveCount(5);
 const v=await root.evaluate(el=>{
  const r=sel=>el.querySelector(sel).getBoundingClientRect();
  const candidate=el.querySelector('.ccm-candidate-body');
  const rows=[...el.querySelectorAll('.ccm-candidate-table tbody tr')];
  return {
   documentHeight:document.documentElement.scrollHeight,viewport:window.innerHeight,
   titleBottom:r('.ccm-title').bottom,cycleTop:r('.ccm-cycle').top,
   cycleBottom:r('.ccm-cycle').bottom,disclaimerBottom:r('.ccm-disclaimer').bottom,
   briefingTop:r('.ccm-brief').top,briefingBottom:r('.ccm-brief').bottom,
   panelsTop:r('.ccm-panels').top,lastRowBottom:rows.at(-1).getBoundingClientRect().bottom,
   candidateFootTop:r('.ccm-candidate .ccm-foot').top,
   candidateScrollHeight:candidate.scrollHeight,candidateClientHeight:candidate.clientHeight
  };
 });
 expect(v.documentHeight).toBeLessThanOrEqual(v.viewport+2);
 expect(v.cycleTop-v.titleBottom).toBeGreaterThanOrEqual(5);
 expect(v.briefingTop-v.cycleBottom).toBeGreaterThanOrEqual(5);
 expect(v.panelsTop-v.briefingBottom).toBeGreaterThanOrEqual(5);
 expect(v.disclaimerBottom).toBeLessThanOrEqual(v.cycleBottom-3);
 expect(v.candidateScrollHeight).toBeLessThanOrEqual(v.candidateClientHeight+1);
 expect(v.candidateFootTop-v.lastRowBottom).toBeLessThanOrEqual(28);
});

test('BAWASLU Command Centre topic areas match the full intelligence treemap proportions',async({page})=>{
 await page.setViewportSize({width:1600,height:900});
 await mockIntelligenceSources(page);
 await page.goto('/smart-radar');
 const treemap=page.getByTestId('command-centre-bawaslu-treemap');
 await expect(treemap.locator('.ccm-tile')).toHaveCount(6);
 const area=await treemap.evaluate(el=>{
  const bounds=el.getBoundingClientRect(),totalArea=bounds.width*bounds.height;
  return [...el.querySelectorAll('.ccm-tile')].map(tile=>{
   const rect=tile.getBoundingClientRect();
   return {key:tile.dataset.topic,count:Number(tile.dataset.records),
    area:(rect.width*rect.height)/totalArea,
    color:getComputedStyle(tile).backgroundColor,
    title:tile.getAttribute('title')
   };
  });
 });
 expect(area.reduce((total,row)=>total+row.count,0)).toBe(27);
 expect(area.map(row=>row.key)).toEqual(['credibility','supervision','education','transparency','integrity','unclassified']);
 for(const tile of area){
  // Reuse the source page's treemap allocation: area = records / total records.
  expect(Math.abs(tile.area-tile.count/27)).toBeLessThan(0.015);
  expect(tile.title).toContain(String(tile.count));
 }
 const largest=area.find(row=>row.key==='credibility');
 const smallest=area.find(row=>row.key==='unclassified');
 expect(largest.area).toBeGreaterThan(smallest.area*8);
 expect(largest.color).toBe('rgb(220, 175, 178)');
 expect(area.find(row=>row.key==='education').color).toBe('rgb(185, 215, 197)');
 expect(area.some(row=>row.key==='other')).toBe(false);
});
