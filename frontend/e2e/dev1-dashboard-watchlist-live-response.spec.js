import {test,expect} from './fixtures/local-admin.js';

const emptyScope=()=>({
 date_from:'',date_to:'',keyword:'',platforms:[],sentiments:[],
 classifications:[],province:'',publisher:'',engagement_min:null,engagement_max:null
});
function dashboardFixture(scope={}){
 const filters={...emptyScope(),...scope},youtube=filters.platforms.includes('youtube');
 const total=youtube?66:732;
 return {
  campaign_id:'1',evidence_count:total,run_count:3,review_states:{DISCOVERED:total},
  applied_dashboard_scope:filters,dashboard_filters_applied:youtube,
  statistics:{
   messages:total,engagement:youtube?1185:467081,accounts:youtube?55:239,
   views:youtube?425624:22251953
  },
  platforms:youtube?{youtube:66}:{youtube:66,tiktok:666},
  sentiment:youtube
   ?{Negative:41,Neutral:18,Positive:6,Unclassified:1,'Pending assessment':0}
   :{Negative:298,Neutral:262,Positive:62,Unclassified:110,'Pending assessment':0},
  daily_platform_trend:youtube
   ?[{date:'2026-11-10',youtube__posts:66,youtube__engagement:1185,youtube__views:425624}]
   :[{date:'2026-11-10',youtube__posts:66,youtube__engagement:1185,youtube__views:425624,
       tiktok__posts:666,tiktok__engagement:465896,tiktok__views:21826329}],
  date_from:filters.date_from,date_to:filters.date_to,word_cloud:[],
  province_connected_distribution:[],recent_posts:[],top_accounts_engagement:[],
  top_accounts_followers:[],demographics_coverage:{records:total}
 };
}
test('Dev1: YouTube-only selection atomically updates every visible dashboard number and platform legend',async({page})=>{
 let unblockYouTube;
 const youtubeGate=new Promise(resolve=>{unblockYouTube=resolve});
 const calls=[];
 const campaign={id:'1',name:'YouTube dashboard scope QA',description:'Saved evidence fixture',
   status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['bawaslu'],secondary_keywords:[],
   evidence_count:732};
 await page.route('**/api/functions/socialListening',async route=>{
  const input=route.request().postDataJSON();
  if(input.action==='listCampaigns')return route.fulfill({json:{campaigns:[campaign]}});
  if(input.action==='getCampaign')return route.fulfill({json:{campaign}});
  if(input.action==='campaignEvidence')return route.fulfill({json:{evidence:[]}});
  if(input.action==='campaignDiscoverLastRunDiagnostics')return route.fulfill({json:{last_run:null,legacy_batch:null}});
  if(input.action==='campaignClassificationSummary')return route.fulfill({json:{campaign_id:'1',available:false}});
  if(input.action==='campaignDashboard'){
   calls.push(input.data||{});
   if(input.data?.platforms?.includes('youtube'))await youtubeGate;
   return route.fulfill({json:dashboardFixture(input.data||{})});
  }
  return route.continue();
 });
 await page.goto('/social-listening/campaigns/1');
 const summary=page.locator('[aria-label="Social Listening statistics"]');
 await expect(summary.getByText('732',{exact:true})).toBeVisible();
 const filterBar=page.locator('[aria-label="Dashboard-wide saved evidence filters"]');
 await filterBar.getByRole('button',{name:/^Filters/}).click();
 await filterBar.getByRole('checkbox',{name:'YouTube'}).check();
 // The old 732-post numbers must disappear as soon as a new scope is selected,
 // not only when the network request finishes.
 await expect(summary).toBeHidden();
 await expect.poll(()=>calls.some(c=>c.platforms?.includes('youtube'))).toBe(true);
 unblockYouTube();
 await expect(summary.getByText('66',{exact:true})).toBeVisible();
 for(const value of ['1,185','55','425,624'])await expect(summary.getByText(value,{exact:true})).toBeVisible();
 await expect(summary.getByText('732',{exact:true})).toHaveCount(0);
 const sentiment=page.getByRole('region',{name:'Sentiment distribution'});
 for(const label of ['Negative 41','Neutral 18','Positive 6'])await expect(sentiment).toContainText(label);
 await expect(page.getByRole('img',{name:'Channel distribution donut'})).toContainText('66');
 const channels=page.getByRole('region',{name:'Channel distribution'});
 await expect(channels).toContainText('YouTube');
 await expect(channels).not.toContainText('TikTok');
 const trend=page.locator('[aria-label="posts trend by platform"]');
 await expect(trend).toContainText('YouTube');
 await expect(trend).not.toContainText('TikTok');
 expect(calls.some(c=>c.platforms?.includes('youtube'))).toBe(true);
});

test('Dev1: the initial Watchlist batch response populates cards after an intervening filter rerender',async({page})=>{
 const ids=['9','8','7','6','4','3','2','1'];
 const totals={
  '9':{own_posts:0,related_posts:221},
  '8':{own_posts:12,related_posts:268},
  '7':{own_posts:1,related_posts:9},
  '6':{own_posts:16,related_posts:947},
  '4':{own_posts:11,related_posts:20},
  '3':{own_posts:13,related_posts:151},
  '2':{own_posts:0,related_posts:0},
  '1':{own_posts:0,related_posts:0}
 };
 const candidates=ids.map(id=>({
  id,name:'Fixture Candidate '+id,type:'Candidate',status:'Active',candidate_aliases:[]
 }));
 let unblockCounts;
 const countsGate=new Promise(resolve=>{unblockCounts=resolve});
 const countCalls=[], diagnostics=[];
 page.on('pageerror',error=>diagnostics.push('pageerror: '+error.message));
 page.on('requestfailed',request=>{if(request.url().includes('/api/functions/registry'))diagnostics.push('requestfailed: '+request.failure()?.errorText)});
 page.on('response',response=>{if(response.url().includes('/api/functions/registry')&&response.request().postDataJSON()?.action==='independentWatchlistCounts')diagnostics.push('count response status: '+response.status())});
 await page.route('**/api/functions/registry',async route=>{
  const input=route.request().postDataJSON();
  if(input.action==='list')return route.fulfill({json:{items:candidates,
   accounts:[{id:'account-8',watchlist_id:'8',platform:'tiktok',handle:'candidate8'}],
   relationships:[],sources:[],categories:[]}});
  if(input.action==='independentWatchlistCounts'){
   countCalls.push(input.data.candidate_ids);
   await countsGate;
   try{
    await route.fulfill({json:{contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',
      counts:Object.fromEntries(input.data.candidate_ids.map(id=>[id,totals[id]])),
      counts_only:true,paid_provider_called:false}});
    diagnostics.push('mock response fulfilled: '+JSON.stringify(input.data.candidate_ids));
   }catch(error){diagnostics.push('mock fulfillment error: '+error.message);throw error}
   return;
  }
  return route.continue();
 });
 await page.goto('/watchlist');
 await expect(page.getByRole('heading',{name:'Monitored candidates'})).toBeVisible();
 await expect.poll(()=>countCalls.length).toBeGreaterThan(0);
 // This invalidated the prior effect and discarded results in the old code.
 const search=page.getByRole('textbox',{name:'Search individuals'});
 await search.fill('Fixture Candidate 9');
 await expect(page.locator('.v18-person-card')).toHaveCount(1);
 await search.fill('');
 await expect(page.locator('.v18-person-card')).toHaveCount(8);
 unblockCounts();
 const card9=page.locator('.v18-person-card').filter({hasText:'Fixture Candidate 9'});
 const card8=page.locator('.v18-person-card').filter({hasText:'Fixture Candidate 8'});
 const card6=page.locator('.v18-person-card').filter({hasText:'Fixture Candidate 6'});
 try{
  await expect(card9.locator('.v18-feed-links strong').nth(1)).toHaveText('221');
 }catch(error){
  console.error('Fixture response diagnostics:',JSON.stringify({countCalls,diagnostics,cardStatus:await card9.getAttribute('data-count-status')}));
  throw error;
 }
 await expect(card8.locator('.v18-feed-links strong').nth(0)).toHaveText('12');
 await expect(card8.locator('.v18-feed-links strong').nth(1)).toHaveText('268');
 await expect(card6.locator('.v18-feed-links strong').nth(1)).toHaveText('947');
 await expect(page.locator('.v18-person-card .v18-feed-links strong').filter({hasText:'…'})).toHaveCount(0);
});
