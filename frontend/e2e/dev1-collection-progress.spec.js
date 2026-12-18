import {test,expect} from './fixtures/local-admin.js';

// The provider is fully mocked: this verifies UI state, not paid collection.
test('Social Listening shows durable provider/export progress without invented crawl percentage',async({page})=>{
 const campaign={id:1,name:'Collection Progress QA',description:'Fixture monitoring project',
  status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['bawaslu'],
  secondary_keywords:[],platforms:['youtube'],evidence_count:0,run_count:0};
 let statusCalls=0,startCalls=0,finishCollection=false;
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='listCampaigns')return route.fulfill({json:{campaigns:[campaign]}});
  if(req.action==='getCampaign')return route.fulfill({json:{campaign}});
  if(req.action==='campaignEvidence')return route.fulfill({json:{evidence:[]}});
  if(req.action==='campaignDiscoverLastRunDiagnostics')return route.fulfill({json:{last_run:null,legacy_batch:null}});
  if(req.action==='campaignDiscoverPreview')return route.fulfill({json:{
    production_collection:true,credit_cap:10,search_pages:1,signature:'progress-fixture',
    paid_collection_blocked:false,development_credit_options:false,
    prior_collection_ack_required:false
  }});
  if(req.action==='campaignDiscoverStart'){
    startCalls++;
    return route.fulfill({json:{run_id:'41',status:'QUEUED'}});
  }
  if(req.action==='campaignDiscoverStatus'){
    statusCalls++;
    if(finishCollection)return route.fulfill({json:{
      run_id:'41',status:'COMPLETED',stage:'AWAITING_MANUAL_ASSESSMENT',
      posts_saved:83,credits_used:4,status_reason:'Collection saved. AI assessment is intentionally manual during development.',collection_progress:{
       phase:'COMPLETE',exported_rows:100,expected_rows:100,
       pages_committed:4,export_percent:100,
       verified_percentage_scope:'COMPLETED'
      }
    }});
    const exporting=statusCalls>1,rows=statusCalls>2?70:25;
    return route.fulfill({json:{
     run_id:'41',status:'RUNNING',stage:'COLLECTING',posts_saved:exporting?12:0,
     credits_used:exporting?2:0,collection_progress:exporting?
       {phase:'EXPORTING',provider_state:'completed',exported_rows:rows,
        expected_rows:100,pages_committed:statusCalls>2?3:1,
        export_percent:rows,verified_percentage_scope:'EXPORTED_PROVIDER_ROWS'}:
       {phase:'PROVIDER_RUNNING',provider_state:'running',exported_rows:null,
        expected_rows:null,pages_committed:0,export_percent:null,
        provider_progress:{searches_completed:3,searches_planned:12,rows_found:17,stage:'SEARCHING'},
        updated_at:new Date().toISOString(),
        verified_percentage_scope:'UNKNOWN'}
    }});
  }
  return route.continue();
 });
 await page.goto('/social-listening');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).first().click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(dialog).toBeVisible();
 await dialog.getByRole('button',{name:'Activate',exact:true}).click();
 const panel=dialog.getByTestId('social-listening-collection-progress');
 await expect(panel).toBeVisible();
 await expect(panel).toHaveAttribute('data-progress-phase','PROVIDER_RUNNING',{timeout:12000});
 await expect(panel.getByTestId('collection-provider-operations')).toContainText('3 / 12 provider searches completed');
 await expect(panel.getByTestId('collection-provider-rows')).toContainText('17');
 await expect(panel.getByRole('progressbar')).toHaveAttribute('aria-label','Provider searches completed');
 await expect(panel.getByRole('progressbar')).toHaveAttribute('aria-valuenow','25');
 // 25% is for real upstream search operations, not completed local exports.
 await expect(panel.getByTestId('collection-final-metrics')).toHaveCount(0);
 await expect(panel).toHaveAttribute('data-progress-phase','EXPORTING',{timeout:15000});
 await expect(panel.getByTestId('collection-final-metrics')).toHaveCount(0);
 await expect(panel.getByRole('progressbar')).toHaveAttribute('aria-valuenow','25');
 await expect(panel.getByRole('progressbar')).toHaveAttribute('aria-valuenow','70',{timeout:16000});
 await expect(panel.getByTestId('collection-final-metrics')).toHaveCount(0);
 expect(startCalls).toBe(1);
 expect(statusCalls).toBeGreaterThanOrEqual(3);
 // The same durable indicator must remain available after the popup is
 // minimized and the project detail page is reopened. This performs no crawl.
 await dialog.getByRole('button',{name:'Close progress popup'}).click();
 await expect(dialog).toHaveCount(0);
 await page.goto('/social-listening/campaigns/1');
 const inline=page.getByTestId('social-listening-inline-progress');
 await expect(inline).toBeVisible();
 const projectProgress=inline.getByTestId('social-listening-collection-progress');
 await expect(projectProgress).toHaveAttribute('data-progress-phase','EXPORTING',{timeout:15000});
 await expect(projectProgress.getByTestId('collection-final-metrics')).toHaveCount(0);
 await expect(projectProgress.getByRole('progressbar')).toHaveAttribute('aria-valuenow','70');
 await inline.getByRole('button',{name:'View live progress'}).click();
 const reopened=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await expect(reopened.getByTestId('social-listening-collection-progress')).toBeVisible();
 await expect(reopened.getByTestId('collection-final-metrics')).toHaveCount(0);
 finishCollection=true;
 const final=reopened.getByTestId('social-listening-collection-progress');
 await expect(final).toHaveAttribute('data-progress-phase','COMPLETE',{timeout:12000});
 await expect(final.getByTestId('collection-exported-rows')).toHaveText('100 / 100');
 await expect(final.getByTestId('collection-posts-saved')).toHaveText('83');
 await expect(reopened.getByText('Collection saved. AI assessment is intentionally manual during development.')).toHaveCount(0);
 await expect(final.getByTestId('collection-committed-pages')).toHaveCount(0);
 await expect(reopened.getByRole('button',{name:'Done',exact:true})).toBeVisible();
 await expect(final.getByRole('progressbar')).toHaveAttribute('aria-valuenow','100');
 await reopened.getByRole('button',{name:'Close progress popup'}).click();
 await expect(reopened).toHaveCount(0);
 expect(startCalls).toBe(1);
});



test('Cached credit-limited Social Listening collection shows reuse and partial provenance, not a new crawl',async({page})=>{
 const campaign={id:12,name:'Cached Outcome QA',description:'No-charge provider reuse',
   status:'DRAFT',search_mode:'KEYWORDS',primary_keywords:['example'],
   secondary_keywords:[],platforms:['instagram'],evidence_count:0,run_count:0};
 let starts=0,statusCalls=0;
 await page.route('**/api/functions/socialListening',async route=>{
  const req=route.request().postDataJSON();
  if(req.action==='listCampaigns')return route.fulfill({json:{campaigns:[campaign]}});
  if(req.action==='campaignDiscoverPreview')return route.fulfill({json:{
    production_collection:true,credit_cap:5,search_pages:1,signature:'signed-cached',
    paid_collection_blocked:false,development_credit_options:false,
    prior_collection_ack_required:false
  }});
  if(req.action==='campaignDiscoverStart'){
   starts++;return route.fulfill({json:{run_id:'72',status:'QUEUED'}});
  }
  if(req.action==='campaignDiscoverStatus'){
   statusCalls++;
   return route.fulfill({json:{
    run_id:'72',status:'PARTIAL',stage:'NO_NEW_POSTS',posts_saved:258,credits_used:0,
    collection_progress:{phase:'COMPLETE',source_mode:'PROVIDER_CACHED',
      partial_reason:'CREDIT_LIMIT',delivered_export_complete:true,
      provider_progress:{rows_found:286,stage:'DELIVERING'},
      exported_rows:286,expected_rows:286,pages_committed:1,
      export_percent:100,verified_percentage_scope:'COMPLETED'}
   }});
  }
  return route.continue();
 });
 await page.goto('/social-listening');
 await page.getByRole('button',{name:'Start Monitoring',exact:true}).first().click();
 const dialog=page.getByRole('dialog',{name:'Activation and AI assessment progress'});
 await dialog.getByRole('button',{name:'Activate',exact:true}).click();
 const panel=dialog.getByTestId('social-listening-collection-progress');
 await expect(panel.getByTestId('collection-reuse-status')).toContainText('Previously collected provider results reused',{timeout:15000});
 // Reuse provenance remains visible without noisy provider-credit copy.
 await expect(panel.getByText('No additional SocialCrawl credits')).toHaveCount(0);
 await expect(panel.getByTestId('collection-partial-status')).toContainText('Available results saved.');
 await expect(panel.getByText('Search stopped at credit limit')).toHaveCount(0);
 await expect(panel.getByTestId('collection-exported-rows')).toHaveText('286 / 286');
 await expect(panel.getByTestId('collection-posts-saved')).toHaveText('258');
 await expect(panel.getByRole('progressbar')).toHaveAttribute('aria-valuenow','100');
 await expect(panel.getByTestId('collection-partial-status')).toContainText('More results may remain');
 expect(starts).toBe(1);
 expect(statusCalls).toBeGreaterThanOrEqual(1);
});
