import {test,expect} from './fixtures/local-admin.js';

// Candidate Listening is embedded in the V18 "Posts about them" tab.
// Use the officer navigation path instead of the removed standalone opener.
async function openCandidateListening(page){
 await page.getByRole('button',{name:'Posts about them',exact:true}).click();
 await expect(page.getByRole('region',{name:'Candidate Listening'})).toBeVisible();
}


test('Dev1: independent workspaces and direct or guided Boolean search',async({page})=>{
 await page.goto('/social-listening');
 await expect(page.getByRole('heading',{name:'Social Listening',exact:true})).toBeVisible();
 await expect(page.getByTestId('social-listening-page-heading')).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Social Listening workspaces'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:/^\+ Create project$/})).toHaveCount(0);
 // Creation is now centralized in the global Add Monitoring menu.
 await page.getByTestId('add-monitoring-menu').locator('summary').click();
 await page.getByRole('link',{name:'Social Listening Project'}).click();
 const editor=page.getByRole('form',{name:'Project editor'});
 await expect(editor.getByRole('button',{name:'Simple Search (Keywords)'})).toBeVisible();
 await expect(editor.getByRole('group',{name:'Monitoring platforms'})).toHaveCount(0);
 await expect(editor.getByTestId('project-wizard-objective')).toBeVisible();
 await editor.getByLabel('Project name *').fill('Browser Boolean QA project');
 await editor.getByRole('button',{name:'Advanced Search (Boolean)'}).click();
 await editor.getByRole('button',{name:'Continue →'}).click();
 await expect(editor.getByTestId('automatic-platform-coverage')).toBeVisible();
 const expression=editor.getByTestId('project-boolean-expression');
 await expression.fill('"pemilu" AND "Bandung"');
 await expect(expression).toHaveValue('"pemilu" AND "Bandung"');
 await editor.getByText('Help me build a Boolean expression (optional)',{exact:true}).click();
 await editor.getByLabel('Must contain all (AND)').fill('politik uang');
 await editor.getByLabel('Must contain at least one (OR)').fill('Bandung, Jawa Barat');
 page.once('dialog',d=>d.accept());
 await editor.getByRole('button',{name:'Use this expression'}).click();
 await expect(expression).toHaveValue('"politik uang" AND ("Bandung" OR "Jawa Barat")');
 await page.getByRole('button',{name:'Close project editor'}).click();
 await page.goto('/watchlist');
 await expect(page.getByRole('heading',{name:'Candidate Listening',exact:true})).toBeVisible();
 await expect(page.getByRole('heading',{name:'Monitored candidates'})).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Social Listening workspaces'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:/^\+ Add to Watchlist$/})).toHaveCount(0);
 await page.getByTestId('add-monitoring-menu').locator('summary').click();
 await page.getByRole('link',{name:'Candidate Listening Profile'}).click();
 await expect(page.getByLabel('Full name',{exact:true})).toBeVisible();
 await expect(page.getByText('Posts from their accounts',{exact:true})).toBeVisible();
 await expect(page.getByText('Posts about them',{exact:true})).toBeVisible();
 await expect(page.getByRole('form').getByLabel(/choose monitoring project/i)).toHaveCount(0);
 await page.getByRole('button',{name:'Cancel',exact:true}).click();
});


test('Dev1: development cap preview must match the selected budget before activation',async({page})=>{
 const requests=[];
 let mismatch=true;
 await page.route('**/api/functions/socialListening',async route=>{
  const payload=route.request().postDataJSON();
  if(payload.action==='listCampaigns')return route.fulfill({json:{campaigns:[{id:90001,name:'QA budget fixture',description:'Synthetic',status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['pemilu'],platforms:['instagram'],evidence_count:0}]}});
  if(payload.action==='campaignDiscoverPreview'){
   requests.push(payload.data);
   const cap=payload.data.development_credit_cap;
   if(cap!=null&&mismatch){mismatch=false;return route.fulfill({json:{production_collection:true,development_credit_options:true,credit_cap:2294,search_pages:10,signature:'old'}});}
   return route.fulfill({json:{production_collection:true,development_credit_options:true,development_budget_mode:payload.data.development_budget_mode??null,development_credit_cap:cap??null,credit_cap:cap??2294,search_pages:payload.data.search_pages??10,provider_keyword_count:3,provider_group_sizes:[3],signature:cap?'capped':'full'}});
  }
  if(payload.action==='campaignDiscoverStart')throw new Error('No paid collection allowed in preview regression');
  return route.continue();
 });
 await page.goto('/social-listening');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).click();
 const blocked=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(blocked.getByText(/current approved collection budget cannot run this search/)).toBeVisible();
 await expect(blocked.getByRole('button',{name:'Activate',exact:true})).toBeDisabled();
 await expect(blocked.getByLabel('Development SocialCrawl credit cap')).toHaveCount(0);
 await blocked.getByRole('button',{name:'Cancel',exact:true}).click();
 await page.goto('/social-listening?dev1_qa=1');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(dialog.getByText(/2,294 credits/)).toBeVisible();
 const activate=dialog.getByRole('button',{name:'Activate',exact:true});
 await expect(activate).toBeDisabled();
 await dialog.getByLabel('Development SocialCrawl credit cap').fill('100');
 await dialog.getByLabel('Development search depth').selectOption('1');
 await dialog.getByRole('button',{name:'Apply and preview (free)'}).click();
 await expect(dialog.getByText(/Preview rejected:/)).toBeVisible();
 await expect(activate).toBeDisabled();
 await dialog.getByRole('button',{name:'Apply and preview (free)'}).click();
 await expect(dialog.getByText('Preview confirmed: 100 credits · 1 page(s).')).toBeVisible();
 await expect(dialog.getByText('Provider plan: 3 retrieval terms · groups of 3.',{exact:true})).toBeVisible();
 await expect(dialog.getByText(/10 pages per platform and term/)).toHaveCount(0);
 await expect(activate).toBeEnabled();
 expect(requests.at(-1)).toMatchObject({development_budget_mode:'CAPPED',development_credit_cap:100,search_pages:1});
 await dialog.getByLabel('Development SocialCrawl credit cap').fill('50');
 await expect(activate).toBeDisabled();
 await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
});


test('Dev1: refused full preview keeps capped preview available',async({page})=>{
 await page.route('**/api/functions/socialListening',async route=>{
  const payload=route.request().postDataJSON();
  if(payload.action==='listCampaigns')return route.fulfill({json:{campaigns:[{id:90002,name:'QA refusal fixture',description:'Synthetic',status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['pemilu'],platforms:['instagram'],evidence_count:0}]}});
  if(payload.action==='campaignDiscoverPreview'){
   const cap=payload.data.development_credit_cap;
   return route.fulfill({json:cap==null?{production_collection:true,development_credit_options:true,paid_collection_blocked:true,preview_error:'Provider refused full plan',credit_cap:null,search_pages:10,signature:null}:{production_collection:true,development_credit_options:true,development_budget_mode:'CAPPED',development_credit_cap:cap,credit_cap:cap,search_pages:1,signature:'capped'}});
  }
  if(payload.action==='campaignDiscoverStart')throw new Error('No paid calls in browser QA');
  return route.continue();
 });
 await page.goto('/social-listening?dev1_qa=1');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(dialog.getByText(/Preview rejected: Provider refused full plan/)).toBeVisible();
 await dialog.getByLabel('Development SocialCrawl credit cap').fill('100');
 await dialog.getByRole('button',{name:'Apply and preview (free)'}).click();
 await expect(dialog.getByText('Preview confirmed: 100 credits · 1 page(s).')).toBeVisible();
 await expect(dialog.getByRole('button',{name:'Activate',exact:true})).toBeEnabled();
 await expect(dialog.getByText(/Full-depth estimate/)).toHaveCount(0);
 await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
});


test('Dev1: multiple approved aliases, saved-only related feed and stale feed isolation',async({page})=>{
 const person={id:90101,name:'Fixture Candidate',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Fixture Nickname','Fixture Other']};
 const calls=[];let releaseRelated;
 const pendingRelated=new Promise(resolve=>{releaseRelated=resolve});
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:true,can_manage:true,state:'NOT_LINKED',approved_keywords:[person.name,...person.candidate_aliases],equivalent_projects:[]}});
  calls.push(req);
  if(['watchlistPolicyDraft','watchlistAliasReview'].includes(req.action))return route.fulfill({json:{available:false}});
  if(['previewWatchlistRelatedSearch','runWatchlistRelatedSearch','watchlistRelatedSchedule'].includes(req.action))throw new Error('Related-post provider operations prohibited');
  if(req.action==='independentWatchlistFeed'){
   const rel=req.data.relation;
   if(rel==='THIRD_PARTY_MENTION')await pendingRelated;
   const posts=rel==='OWN_POST'?[{id:'own',relation:rel,text:'Fixture own post'}]:rel==='THIRD_PARTY_MENTION'?[{id:'related',relation:rel,text:'Fixture third party post'}]:[];
   try{return await route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:rel,related_lookback_days:req.data.related_lookback_days,total:posts.length,own_posts:1,related_posts:3,posts}})}catch{return}
  }
  return route.continue()
 });
 await page.goto('/watchlist?person=90101');
 await expect(page.getByRole('heading',{name:'Fixture Candidate'})).toBeVisible();
 await expect(page.getByTestId('candidate-listening-page-heading').getByRole('heading',{name:'Candidate Listening',exact:true})).toBeVisible();
 await openCandidateListening(page);
 await expect(page.getByTestId('watchlist-post-feed').getByRole('heading',{name:'Candidate Listening',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Set up Candidate Listening',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Monitoring Settings',exact:true}).click();
 await page.getByLabel('Other names or nicknames').fill('New nickname');
 await page.getByRole('button',{name:'Add nickname',exact:true}).click();
 await expect(page.getByRole('button',{name:'Remove nickname New nickname'})).toBeVisible();
 await page.getByRole('button',{name:'Posts about them',exact:true}).click();
 await expect(page.getByTestId('watchlist-post-feed')).toBeVisible();
 await expect(page.getByText('Saved evidence — no new paid search',{exact:true})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Check assessment readiness for this page'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Collect Latest Mentions'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Confirm paid search'})).toHaveCount(0);
 await page.getByLabel('Publication date').selectOption('7');
 await expect.poll(()=>calls.some(x=>x.action==='independentWatchlistFeed'&&x.data.related_lookback_days===7)).toBe(true);
 await page.getByRole('button',{name:'Posts from their accounts',exact:true}).click();
 await expect(page.getByText('Fixture own post')).toBeVisible();
 const feed=page.getByTestId('watchlist-post-feed');
 await expect(feed.getByRole('heading',{name:'Posts from their accounts',exact:true})).toBeVisible();
 releaseRelated();
 await expect(page.getByText('Fixture third party post')).toHaveCount(0);
 await page.getByRole('button',{name:'Posts about them',exact:true}).click();
 await expect(feed.getByRole('heading',{name:'Posts about them',exact:true})).toBeVisible();
 await expect(feed.getByText('Fixture third party post')).toBeVisible();
 // V18 keeps reasoning out of the grid card and opens the matching source in a detail drawer.
 const relatedCard=feed.getByRole('article',{name:'Saved post related'});
 await expect(relatedCard.getByText('View AI reasoning')).toHaveCount(0);
 await relatedCard.getByRole('button',{name:'View details'}).click();
 const drawer=page.getByRole('dialog',{name:'Post details'});
 await expect(drawer).toBeVisible();
 await expect(drawer.getByText('Fixture third party post',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Close post details'}).click();
 await expect(drawer).toHaveCount(0);
 await expect(feed.getByTestId('related-result-count')).toHaveText('1 of 3 related posts');
 await expect(feed.getByRole('heading',{name:'Posts from their accounts',exact:true})).toHaveCount(0);
 await expect(feed.getByText('Fixture own post')).toHaveCount(0);
 await page.getByRole('button',{name:'Posts from their accounts',exact:true}).click();
 await expect(feed.getByRole('heading',{name:'Posts from their accounts',exact:true})).toBeVisible();
 await expect(feed.getByText('Fixture own post')).toBeVisible();
 await expect(feed.getByText('Fixture third party post')).toHaveCount(0);
 expect(calls.some(x=>['previewWatchlistRelatedSearch','runWatchlistRelatedSearch','watchlistRelatedSchedule'].includes(x.action))).toBe(false);
});


test('Dev1: Candidate Listening uses explicit shared collection preview within Watchlist',async({page})=>{
 const person={id:90102,name:'Fixture Listening Candidate',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Fixture Alias']};
 const calls=[];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:true,can_manage:true,state:'READY',project:{id:'803',name:'Fixture listening plan',status:'DRAFT',revision:1},approved_keywords:[person.name,...person.candidate_aliases]}});
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:req.data.relation,related_lookback_days:req.data.related_lookback_days,total:0,own_posts:0,related_posts:0,posts:[]}});
  return route.continue()
 });
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();calls.push(req);
  if(req.action==='campaignDiscoverPreview')return route.fulfill({json:{production_collection:true,credit_cap:45,signature:'fixture',keywords_used:[person.name],search_pages:10}});
  if(req.action==='campaignDiscoverStart')throw new Error('No paid collection in UI QA');
  return route.continue()
 });
 await page.goto('/watchlist?person=90102');
 await openCandidateListening(page);
 await expect(page.getByRole('button',{name:'Collect Latest Mentions',exact:true})).toBeVisible();
 expect(calls.filter(x=>x.action==='campaignDiscoverPreview')).toHaveLength(0);
 await page.getByRole('button',{name:'Collect Latest Mentions',exact:true}).click();
 await expect.poll(()=>calls.filter(x=>x.action==='campaignDiscoverPreview').length).toBe(1);
 expect(calls.find(x=>x.action==='campaignDiscoverPreview').id).toBe('803');
 expect(calls.some(x=>x.action==='campaignDiscoverStart')).toBe(false);
 await expect(page).toHaveURL(/watchlist\?person=90102/);
});



test('Candidate Listening requires an explicitly reviewed credit cap and shows live progress after minimizing',async({page})=>{
 const person={id:90201,name:'Example Candidate',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Pak Example']};
 let starts=0,previews=0,statusChecks=0,submitted=null,finishCachedPartial=false,sendOldSnapshot=false,candidateViewCalls=0;
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus'){candidateViewCalls++;return route.fulfill({json:{
   available:true,can_manage:true,state:'READY',
   project:{id:'992',name:'Example Candidate Listening',status:'DRAFT',revision:1,
    platforms:['instagram','facebook'],date_from:'',date_to:''},
   approved_keywords:[person.name,'Pak Example'],supported_platforms:['instagram','facebook','youtube']
  }});}
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{
   watchlist_id:String(person.id),page:1,relation:req.data.relation,
   total:0,own_posts:0,related_posts:0,posts:[]
  }});
  return route.continue();
 });
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='campaignDiscoverPreview'){
   previews++;
   const selected=req.data.development_credit_cap??20;
   return route.fulfill({json:{
    production_collection:true,development_credit_options:true,candidate_credit_limit_required:true,
    administrator_default_applied:req.data.development_credit_cap==null,
    configured_default_credit_cap:20,development_budget_mode:'CAPPED',
    development_credit_cap:selected,credit_cap:selected,search_pages:1,
    signature:'signed-'+selected,paid_collection_blocked:false,
    keywords_used:['Example Candidate','Pak Example'],platforms:['instagram','facebook']
   }});
  }
  if(req.action==='campaignDiscoverStart'){
   starts++;submitted=req;
   return route.fulfill({json:{run_id:'641',status:'QUEUED'}});
  }
  if(req.action==='campaignDiscoverStatus'){
   statusChecks++;
   if(sendOldSnapshot){
    sendOldSnapshot=false;
    return route.fulfill({json:{
     run_id:'641',status:'RUNNING',stage:'COLLECTING',posts_saved:3,
     credits_used:1,collection_progress:{phase:'EXPORTING',exported_rows:3,
      expected_rows:10,pages_committed:1,export_percent:30,
      verified_percentage_scope:'EXPORTED_PROVIDER_ROWS'}
    }});
   }
   if(finishCachedPartial)return route.fulfill({json:{
    run_id:'641',status:'PARTIAL',stage:'AWAITING_MANUAL_ASSESSMENT',
    posts_saved:258,credits_used:0,collection_progress:{
      phase:'COMPLETE',source_mode:'PROVIDER_CACHED',partial_reason:'CREDIT_LIMIT',
      delivered_export_complete:true,exported_rows:286,expected_rows:286,
      pages_committed:1,export_percent:100,verified_percentage_scope:'COMPLETED'
    }
   }});
   const providerWorking=statusChecks===1;
   return route.fulfill({json:{
    run_id:'641',status:'RUNNING',stage:'COLLECTING',posts_saved:providerWorking?0:3,
    credits_used:providerWorking?0:1,collection_progress:providerWorking?
     {phase:'PROVIDER_RUNNING',provider_state:'running',updated_at:new Date().toISOString(),
      provider_progress:{searches_completed:2,searches_planned:8,rows_found:6,stage:'SEARCHING'},
      verified_percentage_scope:'UNKNOWN'}:
     {phase:'EXPORTING',exported_rows:3,expected_rows:10,pages_committed:1,
      export_percent:30,verified_percentage_scope:'EXPORTED_PROVIDER_ROWS'}
   }});
  }
  return route.continue();
 });
 await page.goto('/watchlist?person=90201');
 await page.getByRole('button',{name:'Posts about them',exact:true}).click();
 const panel=page.getByRole('region',{name:'Candidate Listening'});
 await expect(panel.getByTestId('candidate-listening-configuration')).toContainText('Example Candidate');
 await expect(panel.getByTestId('candidate-listening-configuration')).toContainText('1 approved alternatives');
 await panel.getByTestId('configure-candidate-listening').click();
 await expect(page.getByTestId('candidate-listening-advanced')).toContainText('Pak Example');
 await page.getByRole('button',{name:'Close listening configuration'}).click();
 expect(previews).toBe(0);expect(starts).toBe(0);
 await panel.getByTestId('collect-latest-candidate-mentions').click();
 const dialog=page.getByRole('dialog',{name:'Candidate Listening collection confirmation and progress'});
 await expect(dialog).toBeVisible();
 await expect(dialog).toContainText('Example Candidate');
 const confirm=dialog.getByRole('button',{name:'Confirm collection'});
 await expect(confirm).toBeEnabled();
 await dialog.getByLabel('Candidate Listening credit limit').fill('25');
 await expect(confirm).toBeDisabled();
 await dialog.getByLabel('Candidate Listening credit limit').fill('5');
 await expect(confirm).toBeDisabled();
 await dialog.getByTestId('review-candidate-credit-limit').click();
 await expect(dialog.getByText('Collection limit confirmed.')).toBeVisible();
 await expect(confirm).toBeEnabled();
 expect(starts).toBe(0);
 await confirm.click();
 await expect.poll(()=>starts).toBe(1);
 expect(submitted.data).toMatchObject({
  confirm_cost:true,confirmed_credit_estimate:5,development_credit_cap:5,
  development_budget_mode:'CAPPED',search_pages:1,signature:'signed-5'
 });
 await expect(dialog.getByTestId('social-listening-collection-progress')).toBeVisible();
 await expect(dialog.getByTestId('collection-provider-operations')).toContainText('2 / 8 provider searches completed');
 await expect(dialog.getByTestId('collection-provider-rows')).toContainText('6');
 await expect(dialog.getByTestId('social-listening-collection-progress')).toHaveAttribute('data-progress-phase','EXPORTING',{timeout:15000});
 await expect(dialog.getByTestId('collection-final-metrics')).toHaveCount(0);
 await expect(dialog.getByRole('progressbar')).toHaveAttribute('aria-valuenow','30');
 await dialog.getByRole('button',{name:'Close progress popup'}).click();
 await expect(dialog).toHaveCount(0);
 const inline=panel.getByTestId('candidate-listening-inline-progress');
 await expect(inline).toBeVisible();
 await expect(inline.getByRole('progressbar')).toHaveAttribute('aria-valuenow','30');
 await inline.getByRole('button',{name:'View live progress'}).click();
 await expect(dialog).toBeVisible();
 finishCachedPartial=true;
 await expect(dialog.getByTestId('collection-reuse-status')).toContainText('Previously collected provider results reused',{timeout:12000});
 await expect(dialog.getByTestId('collection-partial-status')).toContainText('Available results saved.');
 await expect(dialog.getByTestId('collection-posts-saved')).toHaveText('258');
 await expect(dialog.getByTestId('collection-exported-rows')).toHaveText('286 / 286');
 // Late polling from before the final provider response may arrive afterward.
 // The terminal run must never regress to an earlier 3-post checkpoint.
 sendOldSnapshot=true;
 await dialog.getByRole('button',{name:'Refresh status'}).click();
 await expect(dialog.getByTestId('collection-posts-saved')).toHaveText('258');
 await expect(dialog.getByTestId('collection-partial-status')).toContainText('Available results saved.');
 const viewsBeforeClose=candidateViewCalls;
 await dialog.getByRole('button',{name:'Close progress popup'}).click();
 await expect(dialog).toHaveCount(0);
 await expect.poll(()=>candidateViewCalls).toBeGreaterThan(viewsBeforeClose);
 expect(statusChecks).toBeGreaterThan(0);
 expect(previews).toBe(2);
});

test('Dev1: disabled Candidate Listening preview confirms actual selected platforms',async({page})=>{
 const person={id:90109,name:'Preview Fixture',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Fixture Alias']};
 const calls=[];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:false}});
  if(req.action==='candidateProjectSetupPreview'){
   calls.push(req.data.platforms);
   return route.fulfill({json:{available:true,platforms:req.data.platforms,supported_platforms:['twitter-ai-search','twitter','instagram','facebook'],scope:{},equivalent_projects:[]}});
  }
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:req.data.relation,total:0,own_posts:0,related_posts:0,posts:[]}});
  if(['watchlistPolicyDraft','watchlistAliasReview'].includes(req.action))return route.fulfill({json:{available:false}});
  if(['createCandidateProject','linkCandidateProject','runWatchlistRelatedSearch'].includes(req.action))throw new Error('Preview must not write or collect');
  return route.continue();
 });
 await page.goto('/watchlist?person=90109&dev1_qa=1');
 await openCandidateListening(page);
 const panel=page.getByRole('region',{name:'Candidate Listening'});
 await panel.getByRole('button',{name:'Preview candidate listening setup (no collection)'}).click();
 await expect(panel.getByRole('checkbox',{name:'X',exact:true})).toHaveCount(1);
 const x=panel.getByRole('checkbox',{name:'X',exact:true});
 const ig=panel.getByRole('checkbox',{name:'Instagram',exact:true});
 await x.click();
 await expect(x).toHaveAttribute('aria-checked','true');
 await expect(panel.getByTestId('candidate-plan-selection')).toHaveText('Selected platforms: X');
 await ig.focus();
 await ig.press('Space');
 await expect(ig).toHaveAttribute('aria-checked','true');
 await expect(panel.getByText('Selection not yet confirmed by server.')).toBeVisible();
 await expect(panel.getByTestId('candidate-plan-selection')).toHaveText('Selected platforms: X, Instagram');
 await panel.getByRole('button',{name:'Refresh plan preview'}).click();
 await expect.poll(()=>calls.at(-1),{message:'Refresh must submit both selected platform identifiers'}).toEqual(['twitter-ai-search','instagram']);
 await expect(panel.getByTestId('candidate-plan-confirmation')).toHaveAttribute('data-confirmed','true');
 await expect(panel.getByTestId('candidate-plan-confirmation')).toHaveText('Preview confirmed: X, Instagram');
 await x.click();
 await expect(x).toHaveAttribute('aria-checked','false');
 await expect(panel.getByTestId('candidate-plan-selection')).toHaveText('Selected platforms: Instagram');
 await expect(panel.getByTestId('candidate-plan-confirmation')).toHaveAttribute('data-confirmed','false');
 await panel.getByRole('button',{name:'Refresh plan preview'}).click();
 await expect.poll(()=>calls.at(-1)).toEqual(['instagram']);
 await expect(panel.getByTestId('candidate-plan-confirmation')).toHaveText('Preview confirmed: Instagram');
});


test('Dev1: enabled Candidate Listening draft uses only the confirmed preview coverage',async({page})=>{
 const person={id:90110,name:'Setup Fixture',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Fixture Alias']};
 const calls=[];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:true,can_manage:true,state:'NOT_LINKED',approved_keywords:[person.name,...person.candidate_aliases],equivalent_projects:[]}});
  if(req.action==='candidateProjectSetupPreview')return route.fulfill({json:{available:true,platforms:req.data.platforms,supported_platforms:['twitter-ai-search','instagram','facebook'],scope:{},equivalent_projects:[],plan_fingerprint:'fixture:'+req.data.platforms.join(',')}});
  if(req.action==='createCandidateProject'){calls.push(req.data);return route.fulfill({json:{available:true,can_manage:true,state:'PAUSED',project:{id:'804',name:'Setup fixture plan',status:'PAUSED',revision:1,platforms:req.data.platforms},supported_platforms:['instagram','facebook']}});}
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:req.data.relation,total:0,own_posts:0,related_posts:0,posts:[]}});
  if(['watchlistPolicyDraft','watchlistAliasReview'].includes(req.action))return route.fulfill({json:{available:false}});
  return route.continue();
 });
 await page.goto('/watchlist?person=90110&dev1_qa=1');
 await openCandidateListening(page);
 const panel=page.getByRole('region',{name:'Candidate Listening'});
 await panel.getByRole('button',{name:'Set up Candidate Listening',exact:true}).click();
 const create=panel.getByRole('button',{name:'Create reviewed listening plan'});
 await expect(create).toBeDisabled();
 await panel.getByRole('checkbox',{name:'Facebook',exact:true}).click();
 await panel.getByRole('button',{name:'Refresh plan preview'}).click();
 await expect(create).toBeEnabled();
 await panel.getByRole('checkbox',{name:'Instagram',exact:true}).click();
 await expect(create).toBeDisabled();
 await panel.getByRole('button',{name:'Refresh plan preview'}).click();
 await expect(create).toBeEnabled();
 page.once('dialog',dialog=>dialog.accept());
 await create.click();
 await expect.poll(()=>calls.length).toBe(1);
 expect(calls[0]).toEqual({confirmed:true,platforms:['facebook','instagram'],plan_fingerprint:'fixture:facebook,instagram'});
});


test('Dev1: normal Candidate Listening uses automatic defaults and preserves paid confirmation',async({page})=>{
 const person={id:90110,name:'Setup Fixture',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:['Fixture Alias']};
 const calls=[];
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:true,can_manage:true,state:'NOT_LINKED',approved_keywords:[person.name,...person.candidate_aliases],equivalent_projects:[]}});
  if(req.action==='candidateProjectSetupPreview')return route.fulfill({json:{available:true,platforms:req.data.platforms,supported_platforms:['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news'],scope:{},equivalent_projects:[],plan_fingerprint:'fixture:'+req.data.platforms.join(',')}});
  if(req.action==='createCandidateProject'){calls.push(req.data);return route.fulfill({json:{available:true,can_manage:true,state:'PAUSED',project:{id:'804',name:'Setup fixture plan',status:'PAUSED',revision:1,platforms:req.data.platforms},supported_platforms:['instagram','facebook']}});}
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:req.data.relation,total:0,own_posts:0,related_posts:0,posts:[]}});
  if(['watchlistPolicyDraft','watchlistAliasReview'].includes(req.action))return route.fulfill({json:{available:false}});
  return route.continue();
 });
 await page.goto('/watchlist?person=90110');
 await openCandidateListening(page);
 const panel=page.getByRole('region',{name:'Candidate Listening'});
 await panel.getByRole('button',{name:'Set up Candidate Listening',exact:true}).click();
 await expect(panel.getByRole('checkbox')).toHaveCount(0);
 const create=panel.getByRole('button',{name:'Set up monitoring',exact:true});
 await expect(create).toBeEnabled();
 page.once('dialog',dialog=>dialog.accept());
 await create.click();
 await expect.poll(()=>calls.length).toBe(1);
 expect(calls[0]).toEqual({confirmed:true,platforms:['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news'],plan_fingerprint:'fixture:tiktok,instagram,youtube,facebook,twitter-ai-search,threads,online_news'});
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','PAUSED');
});

test('Dev1: mixed assessment readiness permits explicitly partial correlation without paid dispatch',async({page})=>{
 const person={id:90114,name:'Coverage Fixture Candidate',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:[]};
 const selections=[];
 let mismatch=false;
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:false,state:'COORDINATED_ACTIVATION_REQUIRED',approved_keywords:[person.name],equivalent_projects:[]}});
  if(req.action==='independentWatchlistFeed'){
   const rel=req.data.relation,posts=rel==='THIRD_PARTY_MENTION'?[{id:'101',relation:rel,text:'Current assessed source'},{id:'102',relation:rel,text:'Unassessed source'}]:[];
   return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:rel,related_lookback_days:req.data.related_lookback_days,total:posts.length,own_posts:0,related_posts:2,posts}});
  }
  if(req.action==='watchlistAssessmentBatchStatus'){
   expect(req.data.result_ids).toEqual(['101','102']);
   return route.fulfill({json:{available:true,items:[{result_id:'101',state:'COMPATIBLE_SAVED_ASSESSMENT',reuse_available:true},{result_id:mismatch?'103':'102',state:'NOT_ASSESSED',reuse_available:false}],counts:{COMPATIBLE_SAVED_ASSESSMENT:1,NOT_ASSESSED:1}}});
  }
  if(req.action==='watchlistCorrelationPreview'){
   selections.push(req.data.result_ids);
   return route.fulfill({json:{available:true,source_count:1,links:[],activity_observations:[],activity_timeline:{entries:[],undated_observations:0,unresolved_candidate_observations:0}}});
  }
  if(['watchlistAssessmentPilotStart','runWatchlistRelatedSearch','createCandidateProject'].includes(req.action))throw new Error('Unexpected write or paid action');
  return route.continue()
 });
 await page.goto('/watchlist?person=90114&dev1_qa=1');
 await openCandidateListening(page);
 await expect(page.getByText('Current assessed source',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Check assessment readiness for this page'}).click();
 await expect(page.getByTestId('candidate-assessment-coverage')).toContainText('1 of 2 visible captures');
 await page.getByRole('button',{name:'Preview correlations for assessed captures only'}).click();
 await expect(page.getByTestId('candidate-correlation-coverage')).toHaveText('Included 1 of 2 visible captures; 1 excluded. Not complete candidate coverage.');
 expect(selections).toEqual([['101']]);
 await page.getByRole('button',{name:'Refresh saved posts'}).click();
 await expect(page.getByTestId('candidate-correlation-coverage')).toHaveCount(0);
 await expect(page.getByText('Current assessed source',{exact:true})).toBeVisible();
 mismatch=true;
 await page.getByRole('button',{name:'Check assessment readiness for this page'}).click();
 await expect(page.getByText('Assessment readiness does not match this page. Refresh and check again.')).toBeVisible();
 await expect(page.getByRole('button',{name:'Preview correlations for assessed captures only'})).toHaveCount(0);
});


test('Dev1: actual local candidate listening lifecycle through browser and backend',async({page,localAdmin})=>{
 test.skip(process.env.BAWASLU_DEV1_LOCAL_LIFECYCLE_QA!=='YES','Explicit isolated lifecycle fixture required');
 const name='Disposable Lifecycle Candidate';
 const headers={Authorization:'Bearer '+localAdmin.token};
 const calls=[];
 // Never mock a successful business response: every free action goes to
 // the real local application. Provider-bearing actions are forbidden.
 await page.route('**/api/functions/**',async route=>{
  const body=route.request().postDataJSON();
  const action=body?.action||'';
  if(/(?:DiscoverStart|DiscoverPreview|runWatchlistRelatedSearch|requestAccountFetch|AssessmentPilotStart|manualCrawl)/i.test(action))throw new Error('Provider operation forbidden in lifecycle QA: '+action);
  calls.push(action);
  return route.continue();
 });
 const api=async(action,id,data={})=>{
  const res=await page.request.post('/api/functions/registry',{headers,data:{action,id,data}});
  expect(res.ok(),action).toBeTruthy();
  return res.json();
 };
 await page.goto('/watchlist');
 await page.getByTestId('add-monitoring-menu').locator('summary').click();
 await page.getByRole('link',{name:'Candidate Listening Profile'}).click();
 await page.getByLabel('Full name',{exact:true}).fill(name);
 await page.getByLabel('Other names or nicknames').fill('Disposable Original Alias');
 await page.getByRole('button',{name:'Add nickname',exact:true}).click();
 await page.getByRole('button',{name:'Continue →'}).click();
 await expect(page.getByTestId('candidate-wizard-sources')).toBeVisible();
 await page.getByRole('button',{name:'Continue →'}).click();
 await expect(page.getByTestId('candidate-wizard-review')).toBeVisible();
 await page.getByTestId('candidate-wizard-save').click();
 await expect(page.getByRole('heading',{name,exact:true})).toBeVisible();
 const id=new URL(page.url()).searchParams.get('person');
 expect(id).toBeTruthy();
 await openCandidateListening(page);
 const panel=page.getByRole('region',{name:'Candidate Listening'});
 await panel.getByRole('button',{name:'Set up Candidate Listening',exact:true}).click();
 // Normal officer flow: fixed default coverage is confirmed by the real backend.
 await expect(panel.getByTestId('candidate-plan-confirmation')).toHaveAttribute('data-confirmed','true');
 await expect(panel.getByRole('checkbox')).toHaveCount(0);
 await expect(panel.getByRole('button',{name:'Refresh plan preview',exact:true})).toHaveCount(0);
 const setup=panel.getByRole('button',{name:'Set up monitoring',exact:true});
 await expect(setup).toBeEnabled();
 page.once('dialog',d=>d.accept());
 await setup.click();
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','READY');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Ready to collect');
 const created=await api('candidateProjectStatus',id);
 expect(created.state).toBe('READY');
 expect(created.project.keywords).toEqual([name,'Disposable Original Alias']);
 expect([...created.project.platforms].sort()).toEqual(['tiktok','instagram','youtube','facebook','twitter-ai-search','threads','online_news'].sort());
 const cid=created.project.id;
 await page.getByRole('button',{name:'Monitoring Settings',exact:true}).click();
 await page.getByLabel('Other names or nicknames').fill('Disposable New Alias');
 await page.getByRole('button',{name:'Add nickname',exact:true}).click();
 await page.getByRole('button',{name:'Save settings',exact:true}).click();
 await expect(page.getByText('Monitoring settings saved.',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Posts about them',exact:true}).click();
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','KEYWORDS_STALE');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Keywords need synchronization');
 await panel.getByRole('button',{name:'Synchronize keywords',exact:true}).click();
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','READY');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Ready to collect');
 const synced=await api('candidateProjectStatus',id);
 expect(synced.project.id).toBe(cid);
 expect(synced.project.revision).toBeGreaterThan(created.project.revision);
 expect(synced.project.keywords).toEqual([name,'Disposable Original Alias','Disposable New Alias']);
 await panel.getByText('Collection management',{exact:true}).click();
 page.once('dialog',d=>d.accept());
 await panel.getByRole('button',{name:'Pause Candidate Listening',exact:true}).click();
 // The details may be recreated by a state change; reopen only if needed.
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','PAUSED');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','PAUSED');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Paused');
 expect((await api('candidateProjectStatus',id)).state).toBe('PAUSED');
 if(!await panel.getByRole('button',{name:'Resume Candidate Listening',exact:true}).isVisible())await panel.getByText('Collection management',{exact:true}).click();
 page.once('dialog',d=>d.accept());
 await panel.getByRole('button',{name:'Resume Candidate Listening',exact:true}).click();
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','READY');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Ready to collect');
 expect((await api('candidateProjectStatus',id)).project.id).toBe(cid);
 if(!await panel.getByRole('button',{name:'Remove listening plan',exact:true}).isVisible())await panel.getByText('Collection management',{exact:true}).click();
 page.once('dialog',d=>d.accept(synced.project.name));
 await panel.getByRole('button',{name:'Remove listening plan',exact:true}).click();
 await expect(panel.getByTestId('candidate-listening-state')).toHaveAttribute('data-state','NOT_LINKED');
 await expect(panel.getByTestId('candidate-listening-state')).toHaveText('Not set up');
 expect((await api('candidateProjectStatus',id)).state).toBe('NOT_LINKED');
 expect(calls).toContain('createCandidateProject');
 expect(calls).toContain('syncCandidateProject');
 expect(calls).toContain('pauseCandidateProject');
 expect(calls).toContain('resumeCandidateProject');
 expect(calls).toContain('retireCandidateProject');
});


test('Dev1: own-account collection explains a held Instagram feed and permits eligible Facebook',async({page})=>{
 const person={id:90199,name:'Fixture Account Holds',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:[]};
 const accounts=[{id:991,watchlist_id:person.id,platform:'instagram',handle:'@fixture',url:'https://www.instagram.com/fixture/'},{id:992,watchlist_id:person.id,platform:'facebook',handle:'@fixture',url:'https://www.facebook.com/fixture'}];
 let requests=0;
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts,relationships:[],sources:[],categories:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{manual_fetch_available:true,accounts:[{account_id:'991',state:'RECOVERY_REQUIRED',identity_status:'REGISTERED_PROFILE_URL_MATCH',provider_attribution_hold:{code:'REPEATED_PROVIDER_AUTHOR_CONFLICT',run_id:'51'}},{account_id:'992',state:'WAITING',identity_status:'REGISTERED_PROFILE_URL_MATCH'}]}});
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),page:req.data.page,relation:req.data.relation,related_lookback_days:req.data.related_lookback_days,total:0,own_posts:0,related_posts:0,posts:[]}});
  if(req.action==='requestAccountFetch'){requests++;throw Error('No paid collection in this UI regression');}
  return route.continue();
 });
 await page.goto('/watchlist?person=90199');
 await page.getByRole('button',{name:'Posts from their accounts',exact:true}).click();
 await expect(page.getByTestId('choose-individual-account')).toHaveCount(0);
 await page.getByRole('button',{name:'Social Media Profiles',exact:true}).click();
 const sourceCards=page.locator('.v18-source-card');
 const instagram=sourceCards.filter({hasText:'Instagram'}),facebook=sourceCards.filter({hasText:'Facebook'});
 await expect(instagram.getByRole('button',{name:'Collect latest posts',exact:true})).toBeDisabled();
 await expect(instagram).toContainText('Administrator review required');
 await expect(facebook.getByRole('button',{name:'Collect latest posts',exact:true})).toBeEnabled();
 expect(requests).toBe(0);
});


test('Dev1: candidate image can be imported from a URL without browser fetching the remote source',async({page})=>{
 const person={id:90123,name:'URL Import Fixture',type:'Candidate',status:'Active',priority:'Medium',candidate_aliases:[]};
 const submitted=[];
 await page.route('**/api/functions/registry',async route=>{
  const payload=route.request().postDataJSON();
  if(payload.action==='list')return route.fulfill({json:{items:[person],accounts:[],relationships:[],sources:[],categories:[]}});
  if(payload.action==='watchlistSyncStatus')return route.fulfill({json:{accounts:[],manual_fetch_available:false}});
  if(payload.action==='candidateProjectStatus')return route.fulfill({json:{available:false}});
  if(payload.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:String(person.id),relation:payload.data.relation,page:payload.data.page,total:0,posts:[],own_posts:0,related_posts:0}});
  return route.continue();
 });
 await page.route('**/api/banner-assets',async route=>route.fulfill({json:{assets:[],storage_configured:true}}));
 await page.route('**/api/banner-assets/candidate/90123/import-url',async route=>{
  submitted.push(route.request().postDataJSON());
  return route.fulfill({json:{saved:true,asset:{kind:'candidate',entity_id:'90123',url:'/brand-icons/instagram.svg',updated_at:'2026-12-09T00:00:00'}}});
 });
 await page.goto('/watchlist?person=90123');
 await expect(page.getByRole('heading',{name:'URL Import Fixture'})).toBeVisible();
 await page.getByRole('button',{name:'Upload candidate portrait for URL Import Fixture'}).click();
 const dialog=page.getByRole('dialog',{name:'Add an image'});
 await expect(dialog).toBeVisible();
 await expect(dialog.getByRole('tab',{name:'Upload file'})).toHaveAttribute('aria-selected','true');
 await dialog.getByRole('tab',{name:'Import from URL'}).click();
 await dialog.getByLabel('Direct image URL').fill('https://images.example.com/approved-portrait.jpg');
 await dialog.getByRole('button',{name:'Import and save image'}).click();
 await expect.poll(()=>submitted).toEqual([{url:'https://images.example.com/approved-portrait.jpg'}]);
 await expect(dialog).toHaveCount(0);
 await expect(page.getByRole('img',{name:'Uploaded candidate portrait (not independently verified)'})).toHaveAttribute('src','/brand-icons/instagram.svg');
});


test('Dev1: administrator reviews SocialCrawl minimum without charging before activation',async({page})=>{
 const previews=[];let paid=0;
 const item={id:90163,name:'Provider Minimum Fixture',status:'DRAFT',search_mode:'BOOLEAN',
   boolean_query:'("BAWASLU" OR "Badan Pengawas Pemilihan Umum") AND ("pengumuman resmi" OR "jadwal resmi")',
   primary_keywords:[],platforms:['instagram','tiktok'],evidence_count:0};
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='listCampaigns')return route.fulfill({json:{campaigns:[item]}});
  if(req.action==='campaignDiscoverPreview'){
   previews.push(req.data||{});
   const plan=req.data||{};
   return route.fulfill({json:plan.budget_override_ack?{
    production_collection:true,development_credit_options:true,development_budget_mode:'CAPPED',development_credit_cap:266,
    search_pages:1,credit_cap:266,signature:'signed-revised-budget',operator_budget_override_reviewed:true,
    operator_budget_override_available:true,paid_collection_blocked:false
   }:{
    production_collection:true,development_credit_options:true,development_budget_mode:'CAPPED',
    administrator_default_applied:true,development_credit_cap:100,search_pages:1,
    credit_cap:null,signature:null,paid_collection_blocked:true,
    provider_minimum_credits:266,provider_suggested_full_credits:1383,operator_budget_override_available:true,
    preview_error:'Current cap (100 credits) is below the provider minimum (266 credits). No paid collection started.'
   }});
  }
  if(req.action==='campaignDiscoverStart'){paid++;return route.fulfill({status:403,json:{detail:'Browser test must never start a paid collection'}});}
  return route.continue();
 });
 await page.goto('/social-listening');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(dialog.getByTestId('provider-minimum-budget')).toContainText('266');
 await expect(dialog.getByTestId('provider-minimum-budget')).toContainText('1,383');
 await expect(dialog.getByRole('button',{name:'Activate',exact:true})).toBeDisabled();
 await dialog.getByRole('button',{name:'Review 266-credit plan (free)'}).click();
 await expect.poll(()=>previews.length).toBe(2);
 expect(previews[1]).toMatchObject({development_budget_mode:'CAPPED',
  development_credit_cap:266,search_pages:1,budget_override_ack:true});
 await expect(dialog.getByTestId('approved-higher-budget')).toContainText('266');
 await expect(dialog.getByRole('button',{name:'Activate',exact:true})).toBeDisabled();
 await dialog.getByRole('checkbox').check();
 await expect(dialog.getByRole('button',{name:'Activate',exact:true})).toBeEnabled();
 await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
 expect(paid).toBe(0);
});


test('Dev1: More is a floating menu and remove confirmation does not resize the card',async({page})=>{
 const item={id:90920,name:'Popup Layout Fixture',description:'Mock only',status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['pemilu'],platforms:['instagram'],evidence_count:0};
 let removals=0;
 await page.route('**/api/functions/socialListening',async route=>{
  const data=route.request().postDataJSON();
  if(data.action==='listCampaigns')return route.fulfill({json:{campaigns:[item]}});
  if(data.action==='deleteCampaign'){removals++;return route.fulfill({status:403,json:{detail:'No deletion permitted in browser QA'}})}
  return route.continue();
 });
 await page.goto('/social-listening');
 const card=page.locator('article.v18-project-card').filter({hasText:'Popup Layout Fixture'}).first();
 await expect(card).toBeVisible();
 const before=await card.boundingBox();
 await card.getByRole('button',{name:'More actions for Popup Layout Fixture'}).click();
 const menu=page.getByRole('menu');
 await expect(menu).toBeVisible();
 const after=await card.boundingBox();
 expect(after.height).toBeCloseTo(before.height,0);
 await menu.getByRole('menuitem',{name:'Remove project Popup Layout Fixture'}).click();
 const dialog=page.getByRole('dialog',{name:'Remove project'});
 await expect(dialog).toBeVisible();
 await expect(dialog.getByText(/Collected posts and audit history will be preserved/)).toBeVisible();
 const submit=dialog.getByRole('button',{name:'Remove project',exact:true});
 await expect(submit).toBeDisabled();
 await dialog.getByRole('textbox',{name:'Confirm project name'}).fill('Popup Layout');
 await expect(submit).toBeDisabled();
 await dialog.getByRole('textbox',{name:'Confirm project name'}).fill('Popup Layout Fixture');
 await expect(submit).toBeEnabled();
 await dialog.getByRole('button',{name:'Cancel'}).click();
 await expect(dialog).toHaveCount(0);
 expect(removals).toBe(0);
});
