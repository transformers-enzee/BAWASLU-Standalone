import {test,expect} from './fixtures/local-admin.js';

const today=()=>new Date().toISOString().slice(0,10);
async function mockIntelligenceSources(page,{failBawaslu=false}={}){
 const calls={electoral:0,bawaslu:0,candidates:0};
 await page.route('**/api/inbox/human-review/command-centre/summary?**',route=>{
  const q=new URL(route.request().url()).searchParams;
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
     totals:{records:31,reviewed:4},topics:{integrity:{records:9},services:{records:7}}
    }}}});
  }
  return route.continue();
 });
 await page.route('**/api/functions/registry',route=>{
  const body=route.request().postDataJSON()||{};
  if(body.action==='list')return route.fulfill({json:{items:[
   {id:'81',type:'Candidate',status:'Active',name:'Candidate Alpha'},
   {id:'82',type:'Candidate',status:'Active',name:'Candidate Beta'}
  ],accounts:[],relationships:[],sources:[],categories:[]}});
  if(body.action==='candidateIntelligenceMetricsBatch'){
   calls.candidates++;
   const day=today();
   return route.fulfill({json:{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:{
     '81':{daily:[{date:day,mentions:12}]},
     '82':{daily:[{date:day,mentions:4}]}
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
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('31');
 await expect(root.getByTestId('command-centre-bawaslu')).toContainText('9');
 await expect(root.getByTestId('command-centre-candidate')).toContainText('Candidate Alpha');
 await expect(root.getByTestId('command-centre-candidate')).toContainText('12');
 await expect(root.getByTestId('command-centre-situation-briefing')).toContainText('16');
 expect(calls.electoral).toBeGreaterThan(0);
 expect(calls.bawaslu).toBeGreaterThan(0);
 expect(calls.candidates).toBeGreaterThan(0);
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
