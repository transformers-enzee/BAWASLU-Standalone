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

test('candidate sparklines follow selected period, actual volume and refresh; sentiment shows all three shares',async({page})=>{
 const day=offset=>{const d=new Date();d.setUTCHours(0,0,0,0);d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)};
 const yesterday=day(-1),today=day(0);
 let refreshed=false;
 const samples={
  '41':[{date:day(-10),mentions:73},{date:day(-25),mentions:81},{date:day(-80),mentions:95},{date:yesterday,mentions:24},{date:today,mentions:8,sentiment_counts:{positive:3,neutral:3,negative:2}}],
  '42':[{date:yesterday,mentions:4},{date:today,mentions:15}],
  '43':Array.from({length:90},(_,i)=>({date:day(-i),mentions:9}))
 };
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const send=body=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  if(req.action==='list')return send({items:[
   {id:'41',name:'Trending Down',type:'Candidate',status:'Active'},
   {id:'42',name:'Trending Up',type:'Candidate',status:'Active'},
   {id:'43',name:'Unchanged Trend',type:'Candidate',status:'Active'}
  ],accounts:[]});
  if(req.action==='candidateIntelligenceMetricsBatch'){
   refreshed=Boolean(req.data.force_refresh);
   return send({
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
   metrics:Object.fromEntries(req.data.candidate_ids.map(id=>[String(id),{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    sentiment_sources:String(id)==='41'?[
      // Two classified days are required to exercise regular line-dot rendering.
      {date:yesterday,source_key:'previous-day-tone',tone:'positive'},
      {date:today,source_key:'shared-post',tone:'positive'},
      {date:today,source_key:'neutral-post',tone:'neutral'},
      {date:today,source_key:'negative-post',tone:'negative'}]:String(id)==='42'?
      [{date:today,source_key:'shared-post',tone:'positive'},{date:today,source_key:'negative-second',tone:'negative'}]:[{date:today,source_key:'negative-third',tone:'negative'}],
    daily:samples[String(id)].map(row=>({
     ...row,engagement:refreshed&&row.date===today?1234:row.mentions*3,engagement_available_posts:row.mentions,
     own_posts:0,related_posts:row.mentions
    }))
   }]))
  });
  }
  if(req.action==='independentWatchlistFeed'){
   const sampleEvidence={
    '41':[{source_group_id:'shared-post',text:'Positive candidate announcement',engagement_total:120,platform:'facebook',url:'https://example.org/shared',published_at:today},
     {source_group_id:'neutral-post',text:'Neutral candidate update',engagement_total:80,platform:'youtube',published_at:today},
     {source_group_id:'negative-post',text:'Negative public concern one',engagement_total:450,platform:'instagram',url:'https://example.org/negative1',published_at:today}],
    '42':[{source_group_id:'shared-post',text:'Positive candidate announcement',engagement_total:120,platform:'facebook',url:'https://example.org/shared',published_at:today},
     {source_group_id:'negative-second',text:'Negative public concern two',engagement_total:340,platform:'tiktok',url:'https://example.org/negative2',published_at:today}],
    '43':[{source_group_id:'negative-third',text:'Negative public concern three',engagement_total:210,platform:'facebook',url:'https://example.org/negative3',published_at:today}]
   };
   const posts=sampleEvidence[String(req.id)].filter(post=>(!req.data?.evidence_source_keys||req.data.evidence_source_keys.includes(post.source_group_id))&&(!req.data?.evidence_published_on||post.published_at===req.data.evidence_published_on));
   return send({contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',posts,page:1,page_size:50,total:posts.length,paid_provider_called:false});
  }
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
 // Constant observations across the entire 90-day fixture are genuinely flat.
 await expect(spark('Unchanged Trend')).toHaveAttribute('data-trend','flat');
 await expect(spark('Unchanged Trend').locator('path.recharts-area-curve')).toHaveAttribute('stroke','#64748b');
 for(const period of [7,14,30,90]){
  await dash.getByLabel('Reporting period').selectOption(String(period));
  await expect(dash.getByRole('columnheader',{name:new RegExp(period+'-Day Trend')})).toBeVisible();
  await expect(spark('Trending Down')).toHaveAttribute('data-period',String(period));
  await expect(spark('Trending Down')).toHaveAttribute('data-start',day(1-period));
  await expect(spark('Trending Down')).toHaveAttribute('data-end',today);
  const label=await spark('Trending Down').getAttribute('aria-label');
  // The older observations appear only when their dates are in the selected window.
  expect(label.includes(': 73')).toBe(period>=14);
  expect(label.includes(': 81')).toBe(period>=30);
  expect(label.includes(': 95')).toBe(period>=90);
 }
 await dash.getByLabel('Trend metric').selectOption('engagement');
 await expect(spark('Trending Down')).toHaveAttribute('data-metric','engagement');
 await expect(spark('Trending Down')).toHaveAttribute('aria-label',/Engagement.*: 285/);
 await dash.getByRole('button',{name:'Refresh saved data'}).click();
 await expect.poll(()=>refreshed).toBe(true);
 await expect(spark('Trending Down')).toHaveAttribute('aria-label',/Engagement.*: 1234/);
 await dash.getByLabel('Trend metric').selectOption('sentiment');
 // Previous overview checks end at 90 days. The new default is monthly;
 // switch to 30 days to exercise the weekly default and daily alternative.
 await expect(dash.getByTestId('candidate-trend-chart')).toHaveAttribute('data-grouping','monthly');
 await dash.getByLabel('Reporting period').selectOption('30');
 await expect(spark('Trending Down')).toHaveAttribute('data-metric','engagement');
 const select=dash.getByLabel('Select candidate for sentiment trend');
 await expect(select).toHaveCount(1);
 await expect(dash.getByTestId('candidate-trend-prototype')).not.toContainText('All candidates · 3');
 await expect(dash.getByTestId('candidate-trend-prototype').getByRole('button',{name:'Show all'})).toHaveCount(0);
 const chart=dash.getByTestId('candidate-trend-chart');
 await expect(chart.getByTestId('candidate-sentiment-zone-positive')).toBeVisible();
 await expect(chart.getByTestId('candidate-sentiment-zone-negative')).toBeVisible();
 // Both zone labels live outside the bar plotting area, even if the final
 // visible bar reaches +100% or -100% of the vertical axis.
 const labelsClearOfBars=await chart.locator('svg').evaluate(svg=>{
  const plotEnd=Number(svg.getAttribute('data-plot-end'));
  const labelIds=['candidate-positive-zone-label','candidate-negative-zone-label'];
  return labelIds.every(id=>{
   const label=svg.querySelector('[data-testid="'+id+'"]');
   if(!label)return false;
   const rect=label.getBBox();
   return rect.x>plotEnd+5 && rect.x+rect.width<svg.viewBox.baseVal.width;
  });
 });
 expect(labelsClearOfBars).toBe(true);
 const zeroLine=chart.getByTestId('candidate-sentiment-zero-baseline');
 await expect(zeroLine).toHaveCount(1);
 await expect(zeroLine).toHaveAttribute('stroke','#718096');
 // An SVG <line> has a zero-height bounding box in Chromium and must not
 // be checked using Playwright's toBeVisible() assertion.
 const zeroLineGeometry=await zeroLine.evaluate(line=>{
  const x1=Number(line.getAttribute('x1')),x2=Number(line.getAttribute('x2'));
  const y1=Number(line.getAttribute('y1')),y2=Number(line.getAttribute('y2'));
  return x2>x1&&y1===y2&&Number(line.getAttribute('stroke-width'))>0;
 });
 expect(zeroLineGeometry).toBe(true);
 const baselineOverBars=await chart.getByTestId('candidate-sentiment-zero-baseline').evaluate(line=>{
  const bar=line.ownerSVGElement?.querySelector('[data-testid="candidate-net-sentiment-bar"]');
  return Boolean(bar&&(bar.compareDocumentPosition(line)&Node.DOCUMENT_POSITION_FOLLOWING));
 });
 expect(baselineOverBars).toBe(true);
 const sentimentSummary=dash.getByTestId('candidate-sentiment-period-details');
 await expect(sentimentSummary.getByTestId('candidate-sentiment-summary-net')).toBeVisible();
 await expect(sentimentSummary.getByTestId('candidate-sentiment-summary-positive')).toBeVisible();
 await expect(sentimentSummary.getByTestId('candidate-sentiment-summary-neutral')).toBeVisible();
 await expect(sentimentSummary.getByTestId('candidate-sentiment-summary-negative')).toBeVisible();
 await expect(chart.getByTestId('candidate-net-sentiment-bar').first()).toBeVisible();
 const groupBy=dash.getByRole('group',{name:'Group by'});
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await expect(chart).toHaveCSS('scrollbar-width','none');
 await expect(groupBy.getByRole('button',{name:'Weekly'})).toHaveAttribute('aria-pressed','true');
 await expect(groupBy.getByRole('button',{name:'Daily'})).toBeVisible();
 await expect(groupBy.getByRole('button',{name:'Monthly'})).toHaveCount(0);
 await groupBy.getByRole('button',{name:'Daily'}).click();
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await groupBy.getByRole('button',{name:'Weekly'}).click();
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await chart.locator('svg g[role="button"]').last().click();
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await expect(dash.getByRole('button',{name:'Back to Weekly'})).toBeVisible();
 await dash.getByRole('button',{name:'Back to Weekly'}).click();
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await dash.getByLabel('Reporting period').selectOption('7');
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await expect(groupBy.getByRole('button',{name:'Weekly'})).toHaveCount(0);
 await dash.getByLabel('Reporting period').selectOption('14');
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await expect(groupBy.getByRole('button',{name:'Weekly'})).toBeVisible();
 await dash.getByLabel('Reporting period').selectOption('90');
 await expect(chart).toHaveAttribute('data-grouping','monthly');
 await expect(groupBy.getByRole('button',{name:'Monthly'})).toHaveAttribute('aria-pressed','true');
 await expect(groupBy.getByRole('button',{name:'Daily'})).toHaveCount(0);
 await chart.locator('svg g[role="button"]').last().click();
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await expect(dash.getByRole('button',{name:'Back to Monthly'})).toBeVisible();
 await chart.locator('svg g[role="button"]').last().click();
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await dash.getByRole('button',{name:'Back to Weekly'}).click();
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await dash.getByRole('button',{name:'Back to Monthly'}).click();
 await expect(chart).toHaveAttribute('data-grouping','monthly');
 await groupBy.getByRole('button',{name:'Weekly'}).click();
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await dash.getByLabel('Reporting period').selectOption('30');
 await expect(chart).toHaveAttribute('data-grouping','weekly');
 await expect(groupBy.getByRole('button',{name:'Monthly'})).toHaveCount(0);
 await dash.getByLabel('Reporting period').selectOption('7');
 await expect(chart).toHaveAttribute('data-grouping','daily');
 await expect(chart.getByText('+100%',{exact:true})).toBeVisible();
 await expect(chart.getByText('0%',{exact:true})).toBeVisible();
 await expect(chart.getByText('-100%',{exact:true})).toBeVisible();
 const wrapper=dash.getByTestId('candidate-sentiment-chart-with-popover');
 const sizeBefore=await wrapper.boundingBox();
 await chart.getByTestId('candidate-sentiment-segment-negative').last().click();
 const popup=wrapper.getByTestId('candidate-sentiment-evidence');
 await expect(popup).toBeVisible();
 await expect(popup).toHaveAttribute('role','dialog');
 await expect(popup.getByTestId('candidate-top-three')).toBeVisible();
 await expect(popup.getByTestId('candidate-rank')).toHaveCount(3);
 // The evidence surface opens next to the selected bar, not far away.
 const popupRect=await popup.boundingBox();
 const barRect=await chart.getByTestId('candidate-sentiment-segment-negative').last().boundingBox();
 const gap=barRect.x+barRect.width<=popupRect.x
  ?popupRect.x-(barRect.x+barRect.width)
  :popupRect.x+popupRect.width<=barRect.x?barRect.x-(popupRect.x+popupRect.width):0;
 expect(gap).toBeLessThan(80);
 expect(popupRect.y).toBeGreaterThanOrEqual(0);
 expect(popupRect.x).toBeGreaterThanOrEqual(0);
 expect(popupRect.x+popupRect.width).toBeLessThanOrEqual(page.viewportSize().width+1);
 await expect(popup.getByTestId('candidate-sentiment-source')).toHaveCount(3);
 for(const title of ['Negative public concern one','Negative public concern two','Negative public concern three'])
  await expect(popup).toContainText(title);
 await expect(popup.getByRole('link',{name:'Open original post'})).toHaveCount(3);
 await expect(popup.getByRole('button',{name:'Negative (3)'})).toHaveAttribute('aria-pressed','true');
 await popup.getByRole('button',{name:'Positive (1)'}).click();
 await expect(popup.getByTestId('candidate-rank')).toHaveCount(2);
 await expect(popup.getByTestId('candidate-sentiment-source')).toHaveCount(1);
 await popup.getByRole('button',{name:'Negative (3)'}).click();
 await expect(popup.getByTestId('candidate-rank')).toHaveCount(3);
 await popup.getByRole('button',{name:'All (5)'}).click();
 await expect(popup.getByRole('button',{name:'View all posts (5)'})).toBeVisible();
 await popup.getByRole('button',{name:'View all posts (5)'}).click();
 await expect(popup.getByTestId('candidate-sentiment-source')).toHaveCount(5);
 await expect(popup.getByText('Positive candidate announcement')).toHaveCount(1);
 await popup.getByTestId('candidate-supporting-post-scroll').evaluate(el=>el.scrollTo(0,el.scrollHeight));
 await expect(popup.getByTestId('candidate-top-three')).toBeVisible();
 await expect(popup).toBeVisible();
 const sizeAfter=await wrapper.boundingBox();
 expect(Math.abs(sizeAfter.height-sizeBefore.height)).toBeLessThan(2);
 await page.keyboard.press('Escape');
 await expect(popup).toHaveCount(0);
 // Clicking a net sentiment bar opens the same evidence surface.
 const netPoint=chart.locator('svg g[role="button"]').last();
 await netPoint.focus();
 await page.keyboard.press('Enter');
 await expect(popup).toBeVisible();
 await expect(popup.getByRole('button',{name:'Negative (3)'})).toHaveAttribute('aria-pressed','true');
 await expect(popup.getByTestId('candidate-sentiment-source')).toHaveCount(3);
 await page.keyboard.press('Escape');
 await expect(popup).toHaveCount(0);
 // Both volume metrics use the same Daily Intelligence surface and select
 // candidate rankings by their own saved daily statistics.
 for(const measure of ['mentions','engagement']){
  await dash.getByLabel('Trend metric').selectOption(measure);
  const volumeChart=dash.getByTestId('candidate-trend-chart');
  const rect=await volumeChart.boundingBox();
  await volumeChart.click({position:{x:rect.width-70,y:150}});
  const evidence=dash.getByTestId('candidate-sentiment-evidence');
  await expect(evidence).toBeVisible();
  await expect(evidence.getByTestId('candidate-top-three')).toBeVisible();
  await expect(evidence).toContainText(measure==='mentions'?'Mentions':'Engagement');
  await expect(evidence.getByTestId('candidate-rank').first()).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(evidence).toHaveCount(0);
 }
});

test('all-candidate sentiment deduplicates shared source identities and follows the period',async({page})=>{
 const today=new Date().toISOString().slice(0,10);
 const yesterday=new Date(Date.now()-86400000).toISOString().slice(0,10);
 await page.route('**/api/functions/registry',async route=>{
  const payload=route.request().postDataJSON()||{};
  const send=result=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(result)});
  if(payload.action==='list')return send({items:[
   {id:'71',name:'First Candidate',type:'Candidate',status:'Active'},
   {id:'72',name:'Second Candidate',type:'Candidate',status:'Active'}],accounts:[]});
  if(payload.action==='candidateIntelligenceMetricsBatch'){
   const both={
    '71':{contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',daily:[],
     sentiment_sources:[
      {date:today,source_key:'shared',tone:'positive'},
      {date:today,source_key:'one',tone:'neutral'}]},
    '72':{contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',daily:[],
     sentiment_sources:[
      {date:today,source_key:'shared',tone:'positive'},
      {date:yesterday,source_key:'two',tone:'negative'}]}}
   return send({contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:both});
  }
  if(payload.action==='candidateIntelligenceLandscapeStatus')return send({status:'missing'});
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const dash=page.getByTestId('candidate-intelligence-live');
 await dash.getByLabel('Trend metric').selectOption('sentiment');
 await expect(dash.getByTestId('candidate-trend-prototype')).not.toContainText('All candidates · 2');
 await expect(dash.getByTestId('candidate-trend-prototype')).not.toContainText('Blank dates: no classified posts');
 await expect(dash.getByLabel('Select candidate for sentiment trend')).toHaveCount(1);
 const bars=dash.getByTestId('candidate-trend-chart');
 // Aggregated candidate evidence is balanced across the full reporting period.
 // Calendar weeks may split the positive and negative source dates, so a zero
 // *weekly bar* is not guaranteed even when the overall net sentiment is zero.
 await expect(dash.getByTestId('candidate-sentiment-summary-net')).toHaveText('0.0%');
 await expect(dash.getByTestId('candidate-sentiment-summary-positive')).toHaveText('33.3%');
 await expect(dash.getByTestId('candidate-sentiment-summary-neutral')).toHaveText('33.3%');
 await expect(dash.getByTestId('candidate-sentiment-summary-negative')).toHaveText('33.3%');
 // Shared source contributes once, not once per candidate.
 await expect(dash.getByTestId('candidate-sentiment-period-details')).toContainText('Net sentiment');
 await dash.getByLabel('Reporting period').selectOption('7');
 await expect(dash.getByTestId('candidate-trend-chart')).toBeVisible();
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
  if(body.action==='candidateIntelligenceMetricsBatch')return reply({
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:Object.fromEntries(body.data.candidate_ids.map(id=>{
     const first=String(id)==='31';
     return [String(id),{contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
      daily:[{date:today,mentions:first?20:9,engagement:first?100:50,
       engagement_available_posts:first?20:9,
       sentiment_counts:first?{positive:10,neutral:5,negative:5}:{positive:0,neutral:0,negative:0}}]}];
    }))
  });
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
  'Candidate','Violation Status','Mentions','Engagement','Sentiment Share',/30-Day Trend.*Mentions/s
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
  if(data.action==='candidateIntelligenceMetricsBatch')return send({
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
   metrics:Object.fromEntries(data.data.candidate_ids.map(id=>[String(id),{
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    sentiment_sources:[
     {date:today,source_key:'qa-positive-1',tone:'positive'},
     {date:today,source_key:'qa-positive-2',tone:'positive'},
     {date:today,source_key:'qa-positive-3',tone:'positive'},
     {date:today,source_key:'qa-neutral-1',tone:'neutral'},
     {date:today,source_key:'qa-negative-1',tone:'negative'}
    ],
    daily:[{date:today,mentions:5,engagement:18,engagement_available_posts:5,
     sentiment_counts:{positive:3,neutral:1,negative:1}}]
   }]))
  });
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
 await expect(root.getByLabel('Select candidate for sentiment trend')).toHaveCount(1);
 await expect(chart.getByTestId('candidate-sentiment-zone-positive')).toBeVisible();
 await expect(chart.getByTestId('candidate-sentiment-zone-negative')).toBeVisible();
 await expect(chart.getByTestId('candidate-net-sentiment-bar').first()).toBeVisible();
 await expect(overview.getByRole('columnheader')).toHaveCount(6);
 await expect(overview.getByRole('row').filter({hasText:'QA Registered Candidate'}).getByTestId('candidate-sentiment-share')).toBeVisible();
 await root.getByLabel('Trend metric').selectOption('mentions');
 await expect(root.getByRole('button',{name:'Hide candidate line: QA Registered Candidate'})).toBeVisible();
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
  if(req.action==='candidateIntelligenceMetricsBatch')return send({
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:Object.fromEntries(req.data.candidate_ids.map(id=>[String(id),{
     contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
     violation_status:String(id)==='77'?'POTENTIAL_VIOLATION':String(id)==='79'?'NO_VIOLATION_IDENTIFIED':'NO_VIOLATION_RECORDED',
     daily:[{date:today,mentions:12,engagement:60,engagement_available_posts:12,
      sentiment_counts:{positive:6,neutral:3,negative:3}}]
    }]))
  });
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
 await expect(violation.getByRole('link',{name:'Open Candidate Listening for: Candidate With Review'})).toHaveAttribute('href','/watchlist?person=77');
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
 await expect(page).toHaveURL(/\/watchlist\?person=77$/);
});

test('landscape briefing follows HTML and evidence drawer is linked to saved posts',async({page})=>{
 const date=new Date().toISOString().slice(0,10);let calls=0;
 const report={version:'BAWASLU_CANDIDATE_INTELLIGENCE_LANDSCAPE_V1',
  analyzed_saved_posts:42,registered_candidates:['QA One','QA Two'],
  scope:{period_days:30,jurisdiction:'all',tier:'all'},
  headline_en:'Public information leads the candidate discussion',
  headline_id:'Informasi publik mendominasi percakapan kandidat',
  summary_en:'Saved posts across two registered candidates discuss procedures.',
  summary_id:'Unggahan tersimpan mengenai dua kandidat membahas prosedur.',
  supervision_focus_en:'Verify official information.',supervision_focus_id:'Verifikasi informasi resmi.',
  needs_to_know_en:'Which source is authoritative?',needs_to_know_id:'Sumber mana yang resmi?',
  briefing_evidence_ids:['101'],
  priorities:[{id:'priority-1',title_en:'Public information clarification',title_id:'Klarifikasi informasi publik',
   finding_en:'Source posts raise questions.',finding_id:'Unggahan sumber mengajukan pertanyaan.',
   action_en:'Check original statements.',action_id:'Periksa pernyataan asli.',
   outcome_en:'Recorded clarification.',outcome_id:'Klarifikasi tercatat.',
   information_gaps_en:'Missing official dates.',information_gaps_id:'Tanggal resmi tidak tersedia.',
   responsible_unit_en:'Public information team',responsible_unit_id:'Tim informasi publik',
   supporting_steps_en:['Verify sources'],supporting_steps_id:['Verifikasi sumber'],evidence_ids:['101']}]};
 await page.route('**/api/functions/registry',async route=>{
  const q=route.request().postDataJSON()||{};
  const respond=data=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
  if(q.action==='list')return respond({items:[{id:'11',name:'QA One',type:'Candidate',status:'Active'}],accounts:[]});
  if(q.action==='candidateIntelligenceMetricsBatch')return respond({
    contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
    metrics:Object.fromEntries(q.data.candidate_ids.map(id=>[String(id),{
     contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
     daily:[{date,mentions:4,engagement:5,engagement_available_posts:4}]
    }]))
  });
  if(q.action==='independentWatchlistFeed')return respond({intelligence_metrics:{
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
   daily:[{date,mentions:4,engagement:5,engagement_available_posts:4}]}});
  if(q.action==='candidateIntelligenceLandscapeStatus')return respond({
   status:'ready',report,model:'qa-model',generation_mode:'AUTO',generated_at:new Date().toISOString()});
  if(q.action==='candidateIntelligenceLandscapeEvidence')return respond({
   status:'ready',evidence:[{id:'101',date,platform:'facebook',
    text:'Public post about candidate information.',url:'https://example.org/101',
    candidates:[{id:'11',name:'QA One'}]}]});
  if(q.action==='candidateIntelligenceLandscapeGenerate'){calls++;return respond({status:'error'})}
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const summary=page.getByTestId('candidate-landscape-briefing');
 const priorities=page.getByTestId('candidate-landscape-priorities');
 await expect(summary).toContainText('Public information leads the candidate discussion');
 await expect(summary).toContainText('Supervision focus');
 await expect(summary).toContainText('What BAWASLU needs to know');
 await expect(summary).not.toContainText('Source basis');
 await expect(summary).not.toContainText('AI model');
 await expect(summary).not.toContainText('Manually generated');
 await expect(summary).not.toContainText('cross-candidate synthesis');
 await expect(summary).not.toContainText('AI summarizes public source discussion');
 await expect(summary.getByRole('button',{name:'Regenerate all 4 reports'})).toBeVisible();
 const card=priorities.getByTestId('candidate-priority-card').first();
 await expect(card).toBeVisible();
 await card.getByRole('button',{name:'More details'}).click();
 const details=page.getByTestId('candidate-priority-detail');
 await expect(details).toContainText('Information gaps');
 await details.getByRole('button',{name:'Close'}).click();
 await priorities.getByRole('button',{name:/View evidence/}).first().click();
 const drawer=page.getByTestId('candidate-evidence-drawer');
 await expect(drawer).toContainText('Public post about candidate information.');
 await drawer.getByRole('checkbox',{name:'Select source 101'}).check();
 await drawer.getByRole('button',{name:/Prepare assignment/}).click();
 const preview=drawer.getByTestId('candidate-assignment-preview');
 await expect(preview).toContainText('Public information clarification');
 await expect(preview).toContainText('Recommended verification');
 await expect(preview).toContainText('Supporting saved posts (1)');
 await expect(preview).not.toContainText('candidate_ids');
 await expect(preview.getByRole('textbox',{name:'Assignment draft'})).toHaveCount(0);
 const draftPosition=await preview.boundingBox();
 const evidencePosition=await drawer.getByTestId('candidate-evidence-record').first().boundingBox();
 expect(draftPosition.y).toBeLessThan(evidencePosition.y);
 await preview.getByRole('button',{name:'Edit draft text'}).click();
 await expect(preview.getByRole('textbox',{name:'Assignment draft'})).toContainText('SUPPORTING SAVED POSTS (1)');
 await expect(preview.getByRole('textbox',{name:'Assignment draft'})).not.toContainText('candidate_ids');
 await drawer.getByRole('checkbox',{name:'Select source 101'}).uncheck();
 await expect(drawer.getByTestId('candidate-assignment-preview')).toHaveCount(0);
 await drawer.getByRole('button',{name:'Close'}).click();
 await priorities.getByRole('button',{name:/Prepare assignment/}).first().click();
 await expect(page.getByTestId('candidate-evidence-drawer').getByTestId('candidate-assignment-preview')).toContainText('Supporting saved posts (1)');
 await page.getByTestId('candidate-evidence-drawer').getByRole('button',{name:'Close'}).click();
 await page.locator('header button[aria-pressed]').nth(1).click();
 await expect(summary).toContainText('Informasi publik mendominasi percakapan kandidat');
 await expect(priorities).toContainText('Klarifikasi informasi publik');
 expect(calls).toBe(0);
});

test('legacy candidate URL redirects into the full Candidate Listening profile',async({page})=>{
 await page.goto('/watchlist/4');
 await expect(page).toHaveURL(/\/watchlist\?person=4$/);
 await expect(page.getByRole('heading',{name:'Candidate Listening',exact:true})).toBeVisible();
});

test('Candidate Intelligence creates a complete multi-page filtered PDF without calling paid AI',async({page})=>{
 const day=new Date().toISOString().slice(0,10);
 let paid=0;
 const report={
  headline_en:'Election information is being discussed',summary_en:'Posts discuss information about the election.',
  headline_id:'Informasi pemilu sedang dibicarakan',summary_id:'Unggahan membahas informasi mengenai pemilu.',
  supervision_focus_en:'Check official information.',supervision_focus_id:'Periksa informasi resmi.',
  needs_to_know_en:'Which sources are current?',needs_to_know_id:'Sumber mana yang terbaru?',
  briefing_evidence_ids:['101','102'],analyzed_saved_posts:2,
  registered_candidates:['Purbaya Yudhi Sadewa'],
  priorities:[{id:'priority-1',evidence_ids:['101','102'],
   title_en:'Public information clarification',title_id:'Klarifikasi informasi publik',
   finding_en:'Original posts ask about public procedures.',finding_id:'Unggahan asli menanyakan prosedur publik.',
   action_en:'Check official statements.',action_id:'Periksa pernyataan resmi.',
   outcome_en:'Official clarification recorded.',outcome_id:'Klarifikasi resmi dicatat.',
   information_gaps_en:'No published timetable.',information_gaps_id:'Belum ada jadwal resmi.',
   responsible_unit_en:'Public information unit',responsible_unit_id:'Unit informasi publik',
   supporting_steps_en:['Check posts','Verify source'],supporting_steps_id:['Periksa unggahan','Verifikasi sumber']}]
 };
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const send=body=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(body)});
  if(req.action==='list')return send({items:[
   {id:'4',name:'Purbaya Yudhi Sadewa',type:'Candidate',status:'Active',related_election:'Presidential Election',province:'Jawa Tengah'}
  ],accounts:[]});
  if(req.action==='candidateIntelligenceMetricsBatch')return send({
   contract:'BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1',
   metrics:{'4':{contract:'BAWASLU_CANDIDATE_INTELLIGENCE_SAVED_SOURCES_V1',
    violation_status:'NO_VIOLATION_RECORDED',
    daily:[{date:day,mentions:12,engagement:242,engagement_available_posts:12,
      sentiment_counts:{positive:2,neutral:7,negative:3}}]}}
  });
  if(req.action==='candidateIntelligenceLandscapeStatus')return send({
   status:'ready',report,generated_at:new Date().toISOString(),model:'qa-model',
   generation_mode:'MANUAL',paid_provider_called:false
  });
  if(req.action==='candidateIntelligenceLandscapeGenerate'){paid++;return send({status:'error'})}
  return route.continue();
 });
 await page.goto('/workspace-status/candidate');
 const root=page.getByTestId('candidate-intelligence-live');
 await expect(root.getByTestId('candidate-landscape-summary')).toContainText('Election information');
 await root.getByLabel('Reporting period').selectOption('7');
 await expect(root.getByTestId('candidate-landscape-summary')).toContainText('Election information');
 await root.getByLabel('Trend metric').selectOption('engagement');
 const downloadPromise=page.waitForEvent('download');
 await root.getByTestId('candidate-intelligence-pdf-export').click();
 const download=await downloadPromise;
 expect(download.suggestedFilename()).toMatch(/^BAWASLU_Candidate_Intelligence_\d{4}-\d{2}-\d{2}_7d_EN\.pdf$/);
 const fs=await import('node:fs/promises');
 const bytes=await fs.readFile(await download.path());
 expect(bytes.subarray(0,5).toString()).toBe('%PDF-');
 expect(bytes.length).toBeGreaterThan(4000);
 expect(paid).toBe(0);
 await expect(root.getByTestId('candidate-pdf-error')).toHaveCount(0);
});


test('saved briefings cannot leak across dates after late responses or trigger paid generation',async({page})=>{
 const requests=[];
 let release30;
 const delayed30=new Promise(resolve=>{release30=resolve});
 let sawFirst30=false;
 const reportFor=days=>({status:'ready',generated_at:'2026-12-17T00:00:00Z',model:'qa',
  report:{headline_en:'Saved report for '+days+' days',summary_en:'Source-specific saved summary',
   priorities:[],registered_candidates:[],analyzed_saved_posts:1}});
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const reply=output=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(output)});
  if(req.action==='candidateIntelligenceLandscapeStatus'){
   const days=req.data.period_days;requests.push(days);
   if(days===30&&!sawFirst30){sawFirst30=true;await delayed30}
   return reply(days===7||days===30?reportFor(days):{status:'missing'});
  }
  if(req.action==='candidateIntelligenceLandscapeGenerate')throw Error('Checking saved periods must never generate');
  return route.continue();
 });
 try{
  await page.goto('/workspace-status/candidate');
  const dash=page.getByTestId('candidate-intelligence-live');
  const brief=dash.getByTestId('candidate-landscape-briefing');
  await expect.poll(()=>sawFirst30).toBe(true);
  await dash.getByLabel('Reporting period').selectOption('7');
  await expect(brief).toContainText('Saved report for 7 days');
  release30();
  await expect(brief).not.toContainText('Saved report for 30 days');
  await expect(brief.getByTestId('candidate-landscape-periods')).toHaveCount(0);
  await dash.getByLabel('Reporting period').selectOption('30');
  await expect(brief).toContainText('Saved report for 30 days');
  await expect(brief).not.toContainText('Saved report for 7 days');
  await dash.getByLabel('Reporting period').selectOption('14');
  await expect(brief).toContainText('No AI-generated landscape briefing is saved for this selection.');
  await expect(brief).not.toContainText('Saved report for 30 days');
 }finally{release30()}
});

test('one Generate click prepares independent reports for every period, with retry limited to failures',async({page})=>{
 const calls=[],saved={};
 let releaseFirst;
 const first=new Promise(resolve=>{releaseFirst=resolve});
 let fail14=true,active=0,maxActive=0;
 const reportFor=(data)=>({status:'ready',generated_at:new Date().toISOString(),model:'qa',
  report:{scope:{period_days:data.period_days,jurisdiction:data.jurisdiction,tier:data.tier},
   headline_en:'Briefing for '+data.period_days+' days',summary_en:'Window-specific summary',
   analyzed_saved_posts:data.period_days,registered_candidates:[],
   priorities:[{id:'priority-1',title_en:'Source context for '+data.period_days+' days',evidence_ids:[],supporting_steps_en:[]}]}
 });
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  const reply=output=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(output)});
  const days=req.data?.period_days;
  if(req.action==='candidateIntelligenceLandscapeStatus')return reply(saved[days]||{status:'missing'});
  if(req.action==='candidateIntelligenceLandscapeGenerate'){
   calls.push(req.data);active++;maxActive=Math.max(active,maxActive);
   try{
    if(calls.length===1)await first;
    if(days===14&&fail14){fail14=false;return reply({status:'error'})}
    const result=reportFor(req.data);saved[days]=result;return reply(result);
   }finally{active--}
  }
  return route.continue();
 });
 try{
  await page.goto('/workspace-status/candidate');
  const dash=page.getByTestId('candidate-intelligence-live'),brief=dash.getByTestId('candidate-landscape-briefing');
  await expect(brief.getByTestId('candidate-landscape-periods')).toHaveCount(0);
  await brief.getByRole('button',{name:/Generate AI briefing for all 4 periods/}).click();
  const progress=brief.getByTestId('candidate-landscape-batch-progress');
  await expect(progress).toContainText('0 / 4 processed');
  await expect(progress).toContainText('30 days');
  await dash.getByLabel('Reporting period').selectOption('7');
  await expect(progress).toBeVisible();
  releaseFirst();
  await expect(brief).toContainText('Briefing for 7 days');
  await expect(dash.getByTestId('candidate-landscape-priorities')).toContainText('Source context for 7 days');
  expect(calls.map(x=>x.period_days)).toEqual([30,7,14,90]);
  expect(calls.every(x=>x.confirm_ai_cost===true&&x.jurisdiction===calls[0].jurisdiction&&x.tier===calls[0].tier)).toBe(true);
  expect(maxActive).toBe(1);
  await expect(brief).toContainText('Some reports could not be prepared: 14 days');
  await brief.getByRole('button',{name:/Retry unsuccessful reports/}).click();
  await expect(brief).not.toContainText('Some reports could not be prepared');
  await expect(progress).toHaveCount(0);
  expect(calls.map(x=>x.period_days)).toEqual([30,7,14,90,14]);
  for(const days of [14,90,30,7]){
   await dash.getByLabel('Reporting period').selectOption(String(days));
   await expect(brief).toContainText('Briefing for '+days+' days');
   await expect(dash.getByTestId('candidate-landscape-priorities')).toContainText('Source context for '+days+' days');
  }
  expect(calls.length).toBe(5);
 }finally{releaseFirst()}
});
