import {test,expect} from './fixtures/local-admin.js';

test('Candidate Listening previews a multi-platform collection and queues only after one confirmation',async({page})=>{
 const candidate={id:'1',name:'Candidate QA',type:'Candidate',status:'Active',candidate_aliases:[]};
 const accounts=[
  {id:'101',watchlist_id:'1',platform:'instagram',handle:'@qa_insta',url:'https://instagram.com/qa_insta'},
  {id:'102',watchlist_id:'1',platform:'tiktok',handle:'@qa_tt',url:'https://tiktok.com/@qa_tt'},
  {id:'103',watchlist_id:'1',platform:'news',handle:'@news',url:'https://example.org/news'},
 ];
 let paidCalls=0,previewCalls=0,started=false,statusCalls=0;
 await page.route('**/api/functions/registry',async route=>{
  const request=route.request().postDataJSON(),action=request.action;
  if(action==='list')return route.fulfill({json:{items:[candidate],accounts}});
  if(action==='independentWatchlistCounts')return route.fulfill({json:{
   contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',counts:{'1':{own_posts:0,related_posts:0}},
   counts_only:true,paid_provider_called:false
  }});
  if(action==='independentWatchlistFeed')return route.fulfill({json:{
   watchlist_id:'1',page:1,relation:'OWN_POST',related_lookback_days:null,
   own_posts:0,related_posts:0,posts:[],total:0
  }});
  if(action==='watchlistSyncStatus'){
   statusCalls++;
   return route.fulfill({json:{
    manual_fetch_available:true,
    accounts:accounts.filter(a=>a.platform!=='news').map(a=>({
     account_id:String(a.id),platform:a.platform,identity_status:'REGISTERED_PROFILE_URL_MATCH',
     state:started?(statusCalls>5?'WAITING':'RUNNING'):'PENDING',
     latest_collection:started&&statusCalls>5?
      {run_id:a.id,status:'COMPLETED',new_posts:1,credits_used:2}:null
    })),
   }});
  }
  if(action==='watchlistBulkFetchPreview'){
   previewCalls++;
   return route.fulfill({json:{
    status:'READY',candidate_id:'1',eligible_count:2,max_credits_estimate:4,
    preview_token:'fixture-preview',paid_provider_called:false,
    eligible:accounts.slice(0,2).map(a=>({account_id:a.id,platform:a.platform,handle:a.handle})),
    skipped:[{account_id:'103',platform:'news',handle:'@news',
     reason:'Unsupported platform or invalid profile'}]
   }});
  }
  if(action==='watchlistBulkFetchStart'){
   expect(request.data.confirmed).toBe(true);
   expect(request.data.preview_token).toBe('fixture-preview');
   paidCalls++;
   started=true;
   return route.fulfill({json:{
    status:'QUEUED',candidate_id:'1',queued_account_ids:['101','102'],
    queued_count:2,max_credits_estimate:4,skipped:[],paid_provider_called:false
   }});
  }
  return route.continue();
 });
 await page.goto('/watchlist?person=1&view=own');
 await expect(page.getByRole('heading',{name:'Posts from their accounts'})).toBeVisible();
 const bulk=page.getByRole('button',{name:'Collect latest posts — All Accounts'});
 await expect(bulk).toBeEnabled();
 expect(paidCalls).toBe(0);
 await bulk.click();
 const dialog=page.getByTestId('watchlist-bulk-collection-dialog');
 await expect(dialog).toBeVisible();
 await expect(dialog).toContainText('2 eligible accounts');
 await expect(dialog).toContainText('4 SocialCrawl credits');
 await expect(dialog).toContainText('Online News is excluded');
 await expect(dialog).toContainText('Instagram');
 await expect(dialog).toContainText('TikTok');
 expect(previewCalls).toBe(1);
 expect(paidCalls).toBe(0);
 page.once('dialog',prompt=>prompt.accept());
 await dialog.getByTestId('confirm-bulk-account-collection').click();
 await expect.poll(()=>paidCalls).toBe(1);
 await expect(dialog.getByTestId('bulk-account-state-101')).toContainText(/Collecting|COMPLETED|Queued/);
 await expect(dialog.getByTestId('bulk-account-state-102')).toContainText(/Collecting|COMPLETED|Queued/);
 await expect(dialog.getByTestId('bulk-account-state-101')).toContainText('COMPLETED',{timeout:15000});
 await expect(dialog.getByTestId('bulk-account-state-102')).toContainText('COMPLETED');
 await expect(dialog.getByTestId('collection-progress-view')).toBeVisible();
 await expect(dialog.getByTestId('account-collection-saved')).toHaveText('2');
 await expect(dialog.getByRole('progressbar')).toHaveAttribute('aria-valuenow','100');
 expect(paidCalls).toBe(1);
 await dialog.getByRole('button',{name:'Done',exact:true}).click();
 await expect(page.getByTestId('choose-individual-account')).toBeVisible();
 await page.getByTestId('choose-individual-account').click();
 await expect(page.locator('.v18-watch-account-choice')).toHaveCount(3);
 await expect(page.locator('.v18-watch-account-choice').last().getByRole('button')).toBeDisabled();
});

test('Every supported platform exposes an approved cursor recovery to ordinary monitoring managers',async({page})=>{
 const candidate={id:'1',name:'Recovery QA',type:'Candidate',status:'Active',candidate_aliases:[]};
 const platforms=['instagram','tiktok','youtube','facebook','x','threads','reddit'];
 const accounts=platforms.map((platform,index)=>({
  id:String(201+index),watchlist_id:'1',platform,handle:'@recover_'+platform,
  url:platform==='youtube'?'https://youtube.com/@recover_youtube':platform==='reddit'
   ?'https://reddit.com/user/recover_reddit':'https://'+(platform==='x'?'x.com':platform+'.com')+
    (platform==='tiktok'||platform==='threads'?'/@':'/')+'recover_'+platform
 }));
 accounts.push({id:'299',watchlist_id:'1',platform:'news',handle:'@news',url:'https://example.org/news'});
 let paidCalls=0;
 await page.route('**/api/functions/registry',async route=>{
  const {action}=route.request().postDataJSON();
  if(action==='list')return route.fulfill({json:{items:[candidate],accounts}});
  if(action==='independentWatchlistCounts')return route.fulfill({json:{
   contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',counts:{'1':{own_posts:0,related_posts:0}},counts_only:true
  }});
  if(action==='independentWatchlistFeed')return route.fulfill({json:{
   watchlist_id:'1',page:1,relation:'OWN_POST',related_lookback_days:null,own_posts:0,
   related_posts:0,posts:[],total:0
  }});
  if(action==='watchlistSyncStatus')return route.fulfill({json:{
   manual_fetch_available:true,accounts:accounts.map(a=>({
    account_id:a.id,platform:a.platform,identity_status:'REGISTERED_PROFILE_URL_MATCH',
    state:a.platform==='news'?'UNSUPPORTED':'RECOVERY_REQUIRED',
    continuation_run_id:a.platform==='news'?null:'receipt-'+a.id,
    last_error:a.platform==='news'?'Unsupported':'Partial feed saved; continue from cursor'
   }))
  }});
  if(action==='requestAccountFetch')paidCalls++;
  return route.continue();
 });
 await page.goto('/watchlist?person=1&view=own');
 await expect(page.getByRole('heading',{name:'Posts from their accounts'})).toBeVisible();
 await page.getByRole('button',{name:'Social Media Profiles',exact:true}).click();
 await expect(page.getByRole('button',{name:'Continue saved collection'})).toHaveCount(7);
 await expect(page.locator('.v18-source-card').last().getByRole('button',{name:'Collect latest posts'})).toBeDisabled();
 expect(paidCalls).toBe(0);
});

test('Single-account collection uses the shared progress view and shows counts only after a verified receipt',async({page})=>{
 const candidate={id:'1',name:'Single account QA',type:'Candidate',status:'Active',candidate_aliases:[]};
 const account={id:'101',watchlist_id:'1',platform:'instagram',handle:'@qa_single',url:'https://instagram.com/qa_single'};
 let started=false,finish=false,paidCalls=0;
 await page.route('**/api/functions/registry',async route=>{
  const {action,data}=route.request().postDataJSON();
  if(action==='list')return route.fulfill({json:{items:[candidate],accounts:[account]}});
  if(action==='independentWatchlistCounts')return route.fulfill({json:{
   contract:'BAWASLU_INDEPENDENT_WATCHLIST_V1',counts:{'1':{own_posts:0,related_posts:0}},counts_only:true
  }});
  if(action==='independentWatchlistFeed')return route.fulfill({json:{
   watchlist_id:'1',page:1,relation:'OWN_POST',related_lookback_days:null,own_posts:0,related_posts:0,posts:[],total:0
  }});
  if(action==='watchlistSyncStatus')return route.fulfill({json:{
   manual_fetch_available:true,accounts:[{account_id:'101',platform:'instagram',
    identity_status:'REGISTERED_PROFILE_URL_MATCH',state:started&&!finish?'RUNNING':'WAITING',
    latest_collection:finish?{run_id:'new-receipt',status:'COMPLETED',new_posts:7,credits_used:2}:null}]
  }});
  if(action==='requestAccountFetch'){
   expect(data).toMatchObject({account_id:'101',confirmed:true});
   started=true;paidCalls++;
   return route.fulfill({json:{status:'QUEUED'}});
  }
  return route.continue();
 });
 await page.goto('/watchlist?person=1&view=own');
 const collect=page.getByRole('button',{name:'Collect latest posts',exact:true});
 await expect(collect).toBeEnabled();
 page.once('dialog',prompt=>prompt.accept());
 await collect.click();
 const dialog=page.getByTestId('watchlist-single-collection-dialog');
 await expect(dialog.getByTestId('collection-progress-view')).toBeVisible();
 await expect(dialog.getByRole('progressbar')).not.toHaveAttribute('aria-valuenow',/./);
 await expect(dialog.getByTestId('collection-final-metrics')).toHaveCount(0);
 await dialog.getByRole('button',{name:'Close account collection'}).click();
 await expect(dialog).toHaveCount(0);
 await page.getByRole('button',{name:'View account collection progress'}).click();
 await expect(dialog).toBeVisible();
 finish=true;
 await expect(dialog.getByTestId('account-collection-saved')).toHaveText('7',{timeout:12000});
 await expect(dialog.getByRole('progressbar')).toHaveAttribute('aria-valuenow','100');
 await expect(dialog.getByText('2 recorded credits')).toHaveCount(0);
 await dialog.getByRole('button',{name:'Done',exact:true}).click();
 expect(paidCalls).toBe(1);
});
