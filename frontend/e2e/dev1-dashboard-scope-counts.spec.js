import {test,expect} from './fixtures/local-admin.js';

// Regression fixtures reproduce the actual production API shapes reported by an
// officer on 2026-12-09. They are isolated: no SocialCrawl or OpenAI calls.
const emptyScope=()=>({date_from:'',date_to:'',keyword:'',platforms:[],sentiments:[],classifications:[],province:'',publisher:'',engagement_min:null,engagement_max:null});
const filteredScope={...emptyScope(),platforms:['youtube']};
const makeDashboard=(scope)=>{
 const onlyYoutube=scope.platforms?.includes('youtube');
 const posts=onlyYoutube?66:732;
 const platforms=onlyYoutube?{youtube:66}:{youtube:66,tiktok:666};
 const sentiment=onlyYoutube?
   {Negative:41,Neutral:18,Positive:6,Unclassified:1,'Pending assessment':0}:
   {Negative:298,Neutral:262,Positive:62,Unclassified:110,'Pending assessment':0};
 return {
  campaign_id:'1',evidence_count:posts,platforms,review_states:{DISCOVERED:posts},
  applied_dashboard_scope:{...emptyScope(),...scope},dashboard_filters_applied:onlyYoutube,
  statistics:{messages:posts,engagement:onlyYoutube?1185:467081,
    accounts:onlyYoutube?55:239,views:onlyYoutube?425624:22251953},
  sentiment,sentiment_classified_count:onlyYoutube?65:622,
  sentiment_unclassified_count:onlyYoutube?1:110,
  daily_platform_trend:onlyYoutube?
   [{date:'2026-11-10',youtube__posts:10,youtube__engagement:100,youtube__views:25000},
    {date:'2026-11-11',youtube__posts:20,youtube__engagement:350,youtube__views:125624},
    {date:'2026-11-12',youtube__posts:36,youtube__engagement:735,youtube__views:275000}]:
   [{date:'2026-11-10',youtube__posts:66,tiktok__posts:666,
     youtube__engagement:1185,tiktok__engagement:465896,
     youtube__views:425624,tiktok__views:21826329}],
  recent_posts:[],word_cloud:[],top_accounts_engagement:[],top_accounts_followers:[],
  province_connected_distribution:[],demographics_coverage:{records:posts},
  source_languages:{},geographies:{},topics_and_themes:{categories:[]}
 };
};
test('filtered YouTube evidence atomically replaces every dashboard metric and removes TikTok',async({page})=>{
 const campaign={id:1,name:'BAWASLU filtered dashboard fixture',status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['bawaslu'],secondary_keywords:[],platforms:['youtube','tiktok'],evidence_count:732};
 const requests=[];
 const insightStatusIds=[];
 await page.route('**/api/functions/socialListening',async route=>{
  const request=route.request().postDataJSON();
  if(request.action==='getCampaign')return route.fulfill({json:{campaign}});
  if(request.action==='listCampaigns')return route.fulfill({json:{campaigns:[campaign]}});
  if(request.action==='campaignEvidence')return route.fulfill({json:{evidence:[],total:0}});
  if(request.action==='campaignDiscoverLastRunDiagnostics')return route.fulfill({json:{last_run:null,legacy_batch:null}});
  if(request.action==='campaignDashboard'){
   requests.push(request.data||{});
   const scope={...emptyScope(),...(request.data||{})};
   // Exercise delayed commit to ensure the prior dataset is not shown under
   // the newly selected platform while the request is in flight.
   if(scope.platforms.includes('youtube'))await new Promise(resolve=>setTimeout(resolve,350));
   return route.fulfill({json:makeDashboard(scope)});
  }
  if(request.action==='campaignInsightStatus'){
   insightStatusIds.push(request.id);
   // Even a structured FastAPI validation error must not crash the overview.
   return route.fulfill({status:422,json:{detail:[{
    type:'string_type',loc:['body','id'],msg:'Validation detail must render as text',
    input:request.id
   }]}});
  }
  if(request.action==='campaignClassificationSummary'){
   const total=request.data?.platforms?.includes('youtube')?66:732;
   return route.fulfill({json:{campaign_id:'1',available:true,total,classified_count:0,
    counts:{electoral:0,bawaslu:0,both:0,not_relevant:0,unresolved:0,unassessed:total,needs_review:0}}});
  }
  return route.continue();
 });
 await page.goto('/social-listening/campaigns/1');
 const stats=page.getByLabel('Social Listening statistics');
 await expect(stats).toContainText('732');
 await page.getByRole('button',{name:/^Filters/}).click();
 await page.getByRole('checkbox',{name:'YouTube',exact:true}).check();
 // A pending request must never show all-platform metrics as YouTube-only.
 await expect(page.getByTestId('dashboard-results')).toHaveCount(0);
 await expect(page.getByTestId('dashboard-results')).toHaveAttribute('data-filter-platforms','youtube');
 await expect(page.getByTestId('dashboard-results')).toHaveAttribute('data-filtered-post-count','66');
 await expect(stats).toContainText('66');
 await expect(stats).toContainText('1,185');
 await expect(stats).toContainText('55');
 await expect(stats).toContainText('425,624');
 await expect(page.getByRole('region',{name:'Channel distribution'})).toContainText('YouTube');
 await expect(page.getByRole('region',{name:'Channel distribution'})).not.toContainText('TikTok');
 await expect(page.getByRole('region',{name:'Sentiment distribution'})).toContainText('Negative 41');
 await expect(page.getByRole('region',{name:'Sentiment distribution'})).toContainText('Neutral 18');
 await expect(page.getByRole('region',{name:'Sentiment distribution'})).toContainText('Positive 6');
 // The chart's accessible name changes with the selected metric. Keep
 // targeting the current chart rather than a stale "posts" aria-label.
 const trend=page.locator('[role="img"][aria-label$=" trend by platform"]');
 await expect(trend).toBeVisible();
 await expect(trend).toHaveAttribute('aria-label','posts trend by platform');
 await expect(trend).toContainText('YouTube');
 await expect(trend).not.toContainText('TikTok');
 // The tooltip must be derived from the current date, including reverse
 // pointer movement, not the first hovered payload or previous metric.
 async function hoverTrendDate(date,expectedPosts){
  const dot=trend.locator('circle[data-trend-date="'+date+'"]').first();
  await dot.scrollIntoViewIfNeeded();
  await expect(dot).toBeVisible();
  const point=await dot.boundingBox();
  const grid=await trend.locator('.recharts-cartesian-grid').boundingBox();
  expect(point).toBeTruthy();
  expect(grid).toBeTruthy();
  await page.mouse.move(point.x+point.width/2,grid.y+grid.height/2);
  const tooltip=trend.getByTestId('trend-date-tooltip');
  await expect(tooltip).toHaveAttribute('data-trend-hover-date',date);
  await expect(tooltip).toHaveAttribute('data-trend-hover-value',String(expectedPosts));
  await expect(tooltip.locator('b').first()).toHaveText(String(expectedPosts));
  const chart=await trend.boundingBox();
  const tip=await tooltip.boundingBox();
  expect(tip.x).toBeGreaterThanOrEqual(chart.x-1);
  expect(tip.x+tip.width).toBeLessThanOrEqual(chart.x+chart.width+1);
 }
 await hoverTrendDate('2026-11-10',10);
 await hoverTrendDate('2026-11-12',36);
 await hoverTrendDate('2026-11-11',20);
 await hoverTrendDate('2026-11-12',36);
 await page.getByRole('button',{name:'Engagement',exact:true}).click();
 await expect(trend).toHaveAttribute('aria-label','engagement trend by platform');
 // Changing the metric must reset any previous post count and render 350.
 const secondDot=trend.locator('circle[data-trend-date="2026-11-11"]').first();
 await secondDot.scrollIntoViewIfNeeded();
 await expect(secondDot).toBeVisible();
 const secondPoint=await secondDot.boundingBox();
 const secondGrid=await trend.locator('.recharts-cartesian-grid').boundingBox();
 await page.mouse.move(secondPoint.x+secondPoint.width/2,secondGrid.y+secondGrid.height/2);
 await expect(trend.getByTestId('trend-date-tooltip')).toHaveAttribute('data-trend-hover-date','2026-11-11');
 await expect(trend.getByTestId('trend-date-tooltip').locator('b').first()).toHaveText('350');
 expect(requests.some(r=>r.platforms?.includes('youtube'))).toBe(true);
 expect(insightStatusIds.length).toBeGreaterThan(0);
 expect(insightStatusIds.every(id=>typeof id==='string')).toBe(true);
});

test('saved insights stay hidden until opened, and only Generate makes a paid request',async({page})=>{
 const campaign={id:1,name:'Manual insights fixture',status:'DRAFT',search_mode:'KEYWORDS',
  primary_keywords:['bawaslu'],secondary_keywords:[],platforms:['youtube'],evidence_count:732};
 const stored={
  executive_insight:'Collected activity increased in the later period. A second older sentence should not be visible.',
  findings:[
   {title:'Earlier posts',explanation:'Activity was sparse early in the period. Another older sentence was appended.',sources:[]},
   {title:'Later posts',explanation:'Several platforms became active later.',sources:[]},
   {title:'Extra finding',explanation:'Third old finding must not appear.',sources:[]}
  ]
 };
 const fresh={
  executive_insight:'Collected posts became more frequent later in the selected period.',
  findings:[
   {title:'Change over time',explanation:'The collection shows a later increase in daily posts.',sources:[]},
   {title:'Distinct sources',explanation:'Multiple platforms contributed to the later activity.',sources:[]}
  ]
 };
 let statusCalls=0,generateCalls=0;
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='getCampaign')return route.fulfill({json:{campaign}});
  if(req.action==='listCampaigns')return route.fulfill({json:{campaigns:[campaign]}});
  if(req.action==='campaignEvidence')return route.fulfill({json:{evidence:[],total:0}});
  if(req.action==='campaignDiscoverLastRunDiagnostics')return route.fulfill({json:{last_run:null,legacy_batch:null}});
  if(req.action==='campaignDashboard')return route.fulfill({json:makeDashboard(emptyScope())});
  if(req.action==='campaignInsightStatus'){
   statusCalls++;
   return route.fulfill({json:{status:'ready',scope:emptyScope(),brief:stored,
    generated_at:'2026-12-15T02:00:00Z',cached:true,paid_provider_called:false}});
  }
  if(req.action==='campaignInsightGenerate'){
   generateCalls++;
   expect(req.data.confirm_ai_cost).toBe(true);
   expect(req.data.force).toBe(true);
   return route.fulfill({json:{status:'ready',scope:emptyScope(),brief:fresh,
    generated_at:'2026-12-15T03:00:00Z',cached:false,paid_provider_called:true}});
  }
  if(req.action==='campaignClassificationSummary')return route.fulfill({json:{
   campaign_id:'1',available:true,total:732,classified_count:0,
   counts:{electoral:0,bawaslu:0,both:0,not_relevant:0,unresolved:0,unassessed:732,needs_review:0}
  }});
  return route.continue();
 });
 await page.goto('/social-listening/campaigns/1');
 const panel=page.getByTestId('monitoring-ai-insights');
 await expect(panel).toBeVisible();
 await expect(panel.getByTestId('previous-insight-available')).toBeVisible();
 await expect(panel.getByTestId('monitoring-insight-brief')).toHaveCount(0);
 expect(statusCalls).toBeGreaterThan(0);
 expect(generateCalls).toBe(0);
 await panel.getByTestId('view-previous-monitoring-insight').click();
 const previous=panel.getByTestId('monitoring-insight-brief');
 await expect(previous).toBeVisible();
 await expect(previous).toContainText('Collected activity increased in the later period.');
 await expect(previous).not.toContainText('A second older sentence');
 await expect(previous).not.toContainText('Third old finding');
 expect(generateCalls).toBe(0);
 await panel.getByTestId('view-previous-monitoring-insight').click();
 await expect(previous).toHaveCount(0);
 page.once('dialog',dialog=>dialog.accept());
 await panel.getByRole('button',{name:'Generate AI Insights'}).click();
 await expect(panel.getByTestId('monitoring-insight-brief')).toContainText('Collected posts became more frequent');
 expect(generateCalls).toBe(1);
});

test('Watchlist renders all eight counts from one successful batch without opening profiles',async({page})=>{
 const counts={
  '9':{own_posts:0,related_posts:221},'8':{own_posts:12,related_posts:268},
  '7':{own_posts:1,related_posts:9},'6':{own_posts:16,related_posts:947},
  '4':{own_posts:11,related_posts:20},'3':{own_posts:13,related_posts:151},
  '2':{own_posts:0,related_posts:0},'1':{own_posts:0,related_posts:0}
 };
 const people=Object.keys(counts).map(id=>({id:Number(id),name:'Candidate '+id,
  type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:[]}));
 const calls=[];
 await page.route('**/api/functions/registry',async route=>{
  const request=route.request().postDataJSON();
  if(request.action==='list')return route.fulfill({json:{items:people,accounts:[],relationships:[],sources:[],categories:[]}});
  if(request.action==='independentWatchlistCounts'){
   calls.push(request.data?.candidate_ids||[]);
   await new Promise(resolve=>setTimeout(resolve,350));
   return route.fulfill({json:{contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',
    counts,counts_only:true,paid_provider_called:false}});
  }
  return route.continue();
 });
 await page.goto('/watchlist');
 await expect(page.getByRole('heading',{name:'Monitored candidates'})).toBeVisible();
 const nine=page.locator('article.v18-person-card').filter({hasText:'Candidate 9'});
 const eight=page.locator('article.v18-person-card').filter({hasText:'Candidate 8'});
 await expect(nine).toHaveAttribute('data-count-status','ready');
 await expect(eight).toHaveAttribute('data-count-status','ready');
 await expect(nine.locator('.v18-feed-links strong').nth(0)).toHaveText('0');
 await expect(nine.locator('.v18-feed-links strong').nth(1)).toHaveText('221');
 await expect(eight.locator('.v18-feed-links strong').nth(0)).toHaveText('12');
 await expect(eight.locator('.v18-feed-links strong').nth(1)).toHaveText('268');
 const six=page.locator('article.v18-person-card').filter({hasText:'Candidate 6'});
 await expect(six.locator('.v18-feed-links strong').nth(1)).toHaveText('947');
 expect(calls.length).toBeGreaterThan(0);
 expect(calls[0].length).toBe(8);
});
