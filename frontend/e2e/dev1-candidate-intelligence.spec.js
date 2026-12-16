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
 await expect(dash.getByLabel('Sort overview')).toHaveValue('mentions');
 await dash.getByLabel('Reporting period').selectOption('7');
 await page.locator('header button[aria-pressed]').nth(1).click();
 await expect(dash.getByRole('heading',{name:'Intelijen Kandidat',exact:true})).toBeVisible();
 await expect(dash.getByRole('heading',{name:'Tren Intelijen Kandidat'})).toBeVisible();
 await expect(dash.getByRole('heading',{name:'Ringkasan Intelijen Kandidat'})).toBeVisible();
 await expect(dash.getByLabel('Periode laporan')).toHaveValue('7');
 await expect(dash.getByLabel('Urutkan ringkasan')).toHaveValue('mentions');
 await dash.getByRole('button',{name:'Atur ulang filter'}).click();
 await expect(dash.getByLabel('Periode laporan')).toHaveValue('30');
 await page.locator('header button[aria-pressed]').nth(0).click();
 await expect(dash.getByRole('heading',{name:'Candidate Intelligence',exact:true})).toBeVisible();
});

test('candidate trend legend toggles lines and overview sort uses saved metric totals',async({page})=>{
 const date=new Date().toISOString().slice(0,10);
 await page.route('**/api/functions/registry',async route=>{
  const payload=route.request().postDataJSON()||{};
  if(payload.action==='list')return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({items:[
   {id:'11',name:'QA Candidate One',type:'Candidate',status:'Active',province:''},
   {id:'12',name:'QA Candidate Two',type:'Candidate',status:'Active',province:''}
  ],accounts:[]})});
  if(payload.action==='independentWatchlistFeed'){
   const first=String(payload.id)==='11';
   return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({intelligence_metrics:{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    daily:[{date,mentions:first?35:12,engagement:first?80:900,engagement_available_posts:first?35:12,own_posts:3,related_posts:first?32:9}]
   }})});
  }
  if(payload.action==='candidateIntelligenceBriefStatus'){
   return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({status:'missing',paid_provider_called:false})});
  }
  if(payload.action==='candidateIntelligenceBriefGenerate'){
   return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({
    status:'ready',model:'test-model',generated_at:new Date().toISOString(),
    brief:{version:'CANDIDATE_LISTENING_BRIEF_V1',candidate_name:'QA Candidate One',
      analyzed_saved_posts:35,briefing_en:'A factual discussion summary backed by saved posts.',
      briefing_id:'Ringkasan percakapan berdasarkan unggahan tersimpan.',
      briefing_sources:[{id:'111',url:'https://example.org/public-post/111',platform:'Facebook'}],
      priorities:[{title_en:'Verify public timetable',title_id:'Verifikasi jadwal publik',
        explanation_en:'Sampled sources discuss dates.',explanation_id:'Sumber contoh membahas tanggal.',
        verification_en:'Check the official calendar.',verification_id:'Periksa kalender resmi.',
        sources:[{id:'111',url:'https://example.org/public-post/111',platform:'Facebook'}]}],
      limitations_en:'Saved posts are not a public opinion survey.',
      limitations_id:'Unggahan tersimpan bukan survei opini publik.'}
   })});
  }
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 await expect(dash.getByRole('button',{name:'Hide candidate line: QA Candidate One'})).toBeVisible();
 const firstRow=dash.locator('tbody tr').first();
 await expect(firstRow).toContainText('QA Candidate One');
 await dash.getByLabel('Sort overview').selectOption('engagement');
 await expect(firstRow).toContainText('QA Candidate Two');
 const firstLine=dash.getByRole('button',{name:'Hide candidate line: QA Candidate One'});
 await firstLine.click();
 await expect(dash.getByRole('button',{name:'Show candidate line: QA Candidate One'})).toHaveAttribute('aria-pressed','false');
 await expect(dash.getByRole('button',{name:'Show all'})).toBeVisible();
 await dash.getByRole('button',{name:'Show all'}).click();
 await expect(dash.getByRole('button',{name:'Hide candidate line: QA Candidate One'})).toHaveAttribute('aria-pressed','true');
 await dash.getByRole('button',{name:'Generate AI briefing (uses API credits)'}).click();
 await expect(dash).toContainText('A factual discussion summary backed by saved posts.');
 await expect(dash).toContainText('Verify public timetable');
 await expect(dash.getByText('Facebook #111')).toHaveCount(2);
 await dash.getByRole('button',{name:'Reset filters'}).click();
 await expect(dash.getByLabel('Sort overview')).toHaveValue('mentions');
 await expect(firstRow).toContainText('QA Candidate One');
});

test('automatic Candidate Listening report is bilingual without extra paid model calls', async({page})=>{
 let paidCalls=0;
 const date=new Date().toISOString().slice(0,10);
 await page.route('**/api/functions/registry',async route=>{
  const data=route.request().postDataJSON()||{};
  const send=body=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  if(data.action==='list')return send({items:[{id:'11',name:'Registered Candidate',type:'Candidate',status:'Active'}],accounts:[]});
  if(data.action==='independentWatchlistFeed')return send({intelligence_metrics:{
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
   daily:[{date,mentions:8,engagement:46,engagement_available_posts:8,own_posts:2,related_posts:6}]}});
  if(data.action==='candidateIntelligenceBriefStatus')return send({
   status:'ready',generation_mode:'AUTO',model:'test-model',generated_at:new Date().toISOString(),
   paid_provider_called:false,
   brief:{version:'CANDIDATE_LISTENING_BRIEF_V2',
    candidate_name:'Registered Candidate',analyzed_saved_posts:8,
    briefing_en:'Saved posts discuss an official public event.',
    briefing_id:'Unggahan tersimpan membahas acara publik resmi.',
    briefing_sources:[{id:'11',url:'https://example.org/post/11',platform:'facebook'}],
    priorities:[{title_en:'Verify public event schedule',title_id:'Periksa jadwal acara publik',
     explanation_en:'Saved posts mention scheduling.',explanation_id:'Unggahan membahas penjadwalan.',
     verification_en:'Check an authoritative calendar.',verification_id:'Periksa kalender resmi.',
     sources:[{id:'11',url:'https://example.org/post/11',platform:'facebook'}]}],
    limitations_en:'Saved sample only.',limitations_id:'Hanya unggahan yang tersimpan.'}});
  if(data.action==='candidateIntelligenceBriefGenerate'){paidCalls++;return send({error:'Not expected'})}
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 await expect(dash).toContainText('Saved posts discuss an official public event.');
 await expect(dash).toContainText('Verify public event schedule');
 await expect(dash).toContainText('Automatically refreshed');
 await page.locator('header button[aria-pressed]').nth(1).click();
 await expect(dash).toContainText('Unggahan tersimpan membahas acara publik resmi.');
 await expect(dash).toContainText('Periksa jadwal acara publik');
 await expect(dash).toContainText('Diperbarui otomatis');
 await page.locator('header button[aria-pressed]').nth(0).click();
 await expect(dash).toContainText('Saved posts discuss an official public event.');
 expect(paidCalls).toBe(0);
});

test('Candidate Intelligence admin settings are saved in-app without new environment configuration',async({page})=>{
 let saved=null;
 const settings={enabled:false,max_calls_24h:0,period_days:30,min_refresh_minutes:15,
   candidate_ids:[],api_key_configured:true,runtime_available:true,active:false};
 await page.route('**/api/functions/registry',async route=>{
  const request=route.request().postDataJSON()||{};
  if(request.action==='candidateIntelligenceAutoSettingsGet'){
   return route.fulfill({status:200,contentType:'application/json',
    body:JSON.stringify({settings,paid_provider_called:false})});
  }
  if(request.action==='candidateIntelligenceAutoSettingsSave'){
   saved=request.data;
   return route.fulfill({status:200,contentType:'application/json',
    body:JSON.stringify({settings:{...settings,...request.data,active:true},paid_provider_called:false})});
  }
  return route.continue();
 });
 await page.goto('/administration');
 const panel=page.getByTestId('candidate-auto-settings');
 await expect(panel).toBeVisible();
 await expect(panel.getByText('Automatic refresh off')).toBeVisible();
 await panel.getByLabel('Daily API call limit').fill('12');
 await panel.getByLabel('AI reporting period').selectOption('7');
 await panel.getByLabel('Minimum refresh interval').selectOption('30');
 await panel.getByRole('checkbox',{name:'Refresh AI briefing when new candidate posts are saved'}).check();
 await panel.getByRole('checkbox',{name:/I authorize automatic paid API calls/}).check();
 await panel.getByRole('button',{name:'Save AI settings'}).click();
 await expect(panel).toContainText('Settings saved.');
 await expect.poll(()=>saved?.max_calls_24h).toBe(12);
 expect(saved?.period_days).toBe(7);
 expect(saved?.min_refresh_minutes).toBe(30);
 expect(saved?.confirm_paid_api).toBe(true);
});

test('candidate overview sparkline colour follows latest daily direction',async({page})=>{
 const day=offset=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)};
 const yesterday=day(-1),today=day(0);
 const samples={
  '41':[{date:yesterday,mentions:24},{date:today,mentions:8}],
  '42':[{date:yesterday,mentions:4},{date:today,mentions:15}],
  '43':[{date:yesterday,mentions:9},{date:today,mentions:9}]
 };
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const send=body=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  if(req.action==='list')return send({items:[
   {id:'41',name:'Trending Down',type:'Candidate',status:'Active'},
   {id:'42',name:'Trending Up',type:'Candidate',status:'Active'},
   {id:'43',name:'Unchanged Trend',type:'Candidate',status:'Active'}
  ],accounts:[]});
  if(req.action==='independentWatchlistFeed')return send({
   intelligence_metrics:{contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    daily:samples[String(req.id)].map(row=>({
     ...row,engagement:row.mentions*3,engagement_available_posts:row.mentions,
     own_posts:0,related_posts:row.mentions
    }))}});
  if(req.action==='candidateIntelligenceBriefStatus')return send({status:'missing',paid_provider_called:false});
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 const spark=name=>dash.locator('tbody tr').filter({hasText:name}).getByTestId('candidate-daily-sparkline');
 await expect(spark('Trending Down')).toHaveAttribute('data-trend','down');
 await expect(spark('Trending Down').locator('path.recharts-area-curve')).toHaveAttribute('stroke','#bd5058');
 await expect(spark('Trending Up')).toHaveAttribute('data-trend','up');
 await expect(spark('Trending Up').locator('path.recharts-area-curve')).toHaveAttribute('stroke','#2f9b62');
 await expect(spark('Unchanged Trend')).toHaveAttribute('data-trend','flat');
 await expect(spark('Unchanged Trend').locator('path.recharts-area-curve')).toHaveAttribute('stroke','#64748b');
});

test('Candidate Intelligence matches HTML overview columns and one-row desktop filters', async ({page})=>{
 await page.setViewportSize({width:1440,height:900});
 const today=new Date().toISOString().slice(0,10);
 await page.route('**/api/functions/registry',async route=>{
  const body=route.request().postDataJSON()||{};
  const reply=output=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(output)});
  if(body.action==='list')return reply({items:[
   {id:'31',name:'QA Candidate with Sentiment',type:'Candidate',status:'Active',related_election:'Presidential Election',province:'Jawa Barat'},
   {id:'32',name:'QA Candidate without Sentiment',type:'Candidate',status:'Active',related_election:'Governor Election',province:'Jawa Barat'}
  ],accounts:[]});
  if(body.action==='independentWatchlistFeed'){
   const first=String(body.id)==='31';
   return reply({intelligence_metrics:{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    daily:[{date:today,mentions:first?20:9,engagement:first?100:50,
     engagement_available_posts:first?20:9,
     sentiment_counts:first?{positive:10,neutral:5,negative:5}:{positive:0,neutral:0,negative:0}}]
   }});
  }
  if(body.action==='candidateIntelligenceBriefStatus')return reply({status:'missing',paid_provider_called:false});
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 const table=dash.getByRole('table');
 await expect(table.getByRole('columnheader')).toHaveText([
  'Candidate','Violation Status','Mentions','Engagement','Sentiment Share','7-Day Trend'
 ]);
 await expect(table).not.toContainText('Own posts / Posts about them');
 await expect(table).not.toContainText('Source coverage');
 const first=table.getByRole('row').filter({hasText:'QA Candidate with Sentiment'});
 await expect(first.getByTestId('candidate-sentiment-share')).toHaveAttribute(
  'aria-label', 'Positive 50%, Neutral 25%, Negative 25%'
 );
 const second=table.getByRole('row').filter({hasText:'QA Candidate without Sentiment'});
 await expect(second).toContainText('No classified sentiment');
 const filters=dash.getByTestId('candidate-intelligence-filters');
 await expect(filters.locator('select')).toHaveCount(3);
 await expect(filters.getByLabel('Authorized jurisdiction')).toBeVisible();
 await expect(filters.getByLabel('Reporting period')).toBeVisible();
 await expect(filters.getByLabel('Candidate tier')).toBeVisible();
 const positions=await Promise.all([
  filters.getByLabel('Authorized jurisdiction'),
  filters.getByLabel('Reporting period'),
  filters.getByLabel('Candidate tier'),
  filters.getByRole('button',{name:'Reset filters'})
 ].map(el=>el.boundingBox()));
 expect(positions.every(p=>p!==null)).toBe(true);
 expect(Math.max(...positions.map(p=>p.y))-Math.min(...positions.map(p=>p.y))).toBeLessThan(4);
 await filters.getByLabel('Candidate tier').selectOption('national');
 await expect(table.getByRole('row').filter({hasText:'QA Candidate with Sentiment'})).toBeVisible();
 await expect(table.getByRole('row').filter({hasText:'QA Candidate without Sentiment'})).toHaveCount(0);
 await filters.getByRole('button',{name:'Reset filters'}).click();
 await expect(filters.getByLabel('Candidate tier')).toHaveValue('all');
 await expect(table.getByRole('row').filter({hasText:'QA Candidate without Sentiment'})).toBeVisible();
});

test('prototype-aligned chart includes Sentiment, numbered sections and compact overview',async({page})=>{
 const today=new Date().toISOString().slice(0,10);
 await page.route('**/api/functions/registry',async route=>{
  const data=route.request().postDataJSON()||{};
  const send=content=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(content)});
  if(data.action==='list')return send({items:[
   {id:'21',name:'QA Registered Candidate',status:'Active',type:'Candidate',related_election:'Presidential Election'}
  ],accounts:[]});
  if(data.action==='independentWatchlistFeed')return send({intelligence_metrics:{
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
   daily:[{date:today,mentions:5,engagement:18,engagement_available_posts:5,
    sentiment_counts:{positive:3,neutral:1,negative:1}}]
  }});
  if(data.action==='candidateIntelligenceBriefStatus')return send({status:'missing',paid_provider_called:false});
  return route.continue();
 });
 await page.setViewportSize({width:1350,height:900});
 await page.goto('/workspace-status/candidate');
 const root=page.getByTestId('candidate-intelligence-live');
 const trend=root.getByTestId('candidate-trend-prototype');
 const overview=root.getByTestId('candidate-overview-prototype');
 await expect(trend).toBeVisible();
 await expect(overview).toBeVisible();
 const chart=trend.getByTestId('candidate-trend-chart');
 await expect(chart).toBeVisible();
 await expect(trend.getByText('Chart details & data coverage')).toBeVisible();
 const options=await root.getByLabel('Trend metric').locator('option').allTextContents();
 expect(options).toEqual(['Mentions','Engagement','Sentiment']);
 await root.getByLabel('Trend metric').selectOption('sentiment');
 await expect(root.getByLabel('Select candidate for sentiment trend')).toBeVisible();
 await expect(trend.getByText('Leading sentiment share',{exact:false})).toBeVisible();
 await expect(overview.getByRole('columnheader')).toHaveCount(6);
 await expect(overview.getByRole('row').filter({hasText:'QA Registered Candidate'}).getByTestId('candidate-sentiment-share')).toBeVisible();
 await root.getByLabel('Trend metric').selectOption('mentions');
 await expect(root.getByRole('button',{name:'Hide candidate line: QA Registered Candidate'})).toBeVisible();
});

test('missing briefing database schema never shows a permanent loading indicator or triggers paid AI',async({page})=>{
 const date=new Date().toISOString().slice(0,10);let paid=0;
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const respond=x=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(x)});
  if(req.action==='list')return respond({items:[{id:'31',name:'QA Candidate',type:'Candidate',status:'Active'}],accounts:[]});
  if(req.action==='independentWatchlistFeed')return respond({intelligence_metrics:{
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
   daily:[{date,mentions:4,engagement:5,engagement_available_posts:4}] }});
  if(req.action==='candidateIntelligenceBriefStatus')return respond({
   status:'storage_unavailable',reason:'CANDIDATE_BRIEF_SCHEMA_MISSING',paid_provider_called:false
  });
  if(req.action==='candidateIntelligenceBriefGenerate'){paid++;return respond({status:'error'})}
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const root=page.getByTestId('candidate-intelligence-live');
 await expect(root.getByTestId('candidate-brief-schema-not-ready')).toContainText('AI briefing storage is not initialized');
 await expect(root.getByRole('button',{name:'Generate AI briefing (uses API credits)'})).toBeDisabled();
 await expect(root.getByText('Loading saved candidate activity…')).toHaveCount(0);
 await page.locator('header button[aria-pressed]').nth(1).click();
 await expect(root.getByTestId('candidate-brief-schema-not-ready')).toContainText('Penyimpanan ringkasan AI');
 expect(paid).toBe(0);
});

test('Candidate Intelligence rows navigate to Candidate Listening and pills use officer statuses',async({page})=>{
 const today=new Date().toISOString().slice(0,10);
 await page.setViewportSize({width:1370,height:900});
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const send=value=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(value)});
  if(req.action==='list')return send({items:[
    {id:'77',name:'Candidate With Review',type:'Candidate',status:'Active'},
    {id:'78',name:'Candidate Without Review',type:'Candidate',status:'Active'},
    {id:'79',name:'Candidate Cleared By Review',type:'Candidate',status:'Active'}
   ],accounts:[]});
  if(req.action==='independentWatchlistFeed')return send({intelligence_metrics:{
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
   violation_status:String(req.id)==='77'?'POTENTIAL_VIOLATION':String(req.id)==='79'?'NO_VIOLATION_IDENTIFIED':'NO_VIOLATION_RECORDED',
   daily:[{date:today,mentions:12,engagement:60,engagement_available_posts:12,
    sentiment_counts:{positive:6,neutral:3,negative:3}}]
  }});
  if(req.action==='candidateIntelligenceBriefStatus')return send({status:'missing',paid_provider_called:false});
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const panel=page.getByTestId('candidate-overview-prototype');
 const violation=panel.getByRole('row').filter({hasText:'Candidate With Review'});
 const defaultRow=panel.getByRole('row').filter({hasText:'Candidate Without Review'});
 const cleared=panel.getByRole('row').filter({hasText:'Candidate Cleared By Review'});
 await expect(violation.getByTestId('candidate-violation-pill')).toHaveAttribute('data-status','POTENTIAL_VIOLATION');
 await expect(violation.getByTestId('candidate-violation-pill')).toHaveClass(/bg-red-50/);
 await expect(defaultRow.getByTestId('candidate-violation-pill')).toContainText('No violation recorded');
 await expect(cleared.getByTestId('candidate-violation-pill')).toHaveClass(/bg-emerald-50/);
 await expect(violation.getByTestId('candidate-sentiment-share').locator('span[title="Neutral 25.0%"]')).toHaveCSS('background-color','rgb(210, 162, 60)');
 await expect(violation.getByRole('link',{name:'Open Candidate Listening for: Candidate With Review'})).toHaveAttribute('href','/watchlist/77');
 // Enlarged but still prototype-consistent, readable at 1250px desktop.
 await page.setViewportSize({width:1250,height:850});
 const overviewTable=panel.getByRole('table');
 const tableWidth=await overviewTable.evaluate(el=>el.getBoundingClientRect().width);
 expect(tableWidth).toBeGreaterThanOrEqual(940);
 const rowHeight=await violation.evaluate(el=>el.getBoundingClientRect().height);
 expect(rowHeight).toBeGreaterThanOrEqual(65);
 const link=violation.getByRole('link',{name:'Open Candidate Listening for: Candidate With Review'});
 const candidateFont=await link.evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
 expect(candidateFont).toBeGreaterThanOrEqual(14);
 const pillFont=await violation.getByTestId('candidate-violation-pill').evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
 expect(pillFont).toBeGreaterThanOrEqual(11);
 const sparkHeight=await violation.getByTestId('candidate-daily-sparkline').evaluate(el=>el.getBoundingClientRect().height);
 expect(sparkHeight).toBeGreaterThanOrEqual(44);
 const sentimentLabels=await violation.getByTestId('candidate-sentiment-share').locator('div').nth(1).evaluate(el=>parseFloat(getComputedStyle(el).fontSize));
 expect(sentimentLabels).toBeGreaterThanOrEqual(11);
 await violation.locator('td').nth(3).click();
 await expect(page).toHaveURL(/\/watchlist\/77$/);
});
