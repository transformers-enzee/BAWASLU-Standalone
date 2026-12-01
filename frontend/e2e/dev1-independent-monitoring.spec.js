import {test,expect} from './fixtures/local-admin.js';

test('Dev1: independent workspaces and direct or guided Boolean search',async({page})=>{
 await page.goto('/social-listening');
 await expect(page.getByRole('heading',{name:'Social Listening',exact:true})).toBeVisible();
 const tabs=page.getByRole('navigation',{name:'Social Listening workspaces'});
 await expect(tabs.getByRole('link',{name:'Projects',exact:true})).toHaveAttribute('aria-current','page');
 await page.getByRole('button',{name:/create project/i}).first().click();
 const editor=page.getByRole('form',{name:'Project editor'});
 await expect(editor.getByRole('button',{name:'Simple Search (Keywords)'})).toBeVisible();
 await editor.getByRole('button',{name:'Advanced Search (Boolean)'}).click();
 const expression=editor.getByTestId('project-boolean-expression');
 await expression.fill('"pemilu" AND "Bandung"');
 await expect(expression).toHaveValue('"pemilu" AND "Bandung"');
 await editor.getByText('Help me build a Boolean expression (optional)',{exact:true}).click();
 await editor.getByLabel('Must contain all (AND)').fill('politik uang');
 await editor.getByLabel('Must contain at least one (OR)').fill('Bandung, Jawa Barat');
 page.once('dialog',d=>d.accept());
 await editor.getByRole('button',{name:'Use this expression'}).click();
 await expect(expression).toHaveValue('"politik uang" AND ("Bandung" OR "Jawa Barat")');
 await editor.getByRole('button',{name:'Cancel',exact:true}).click();
 await tabs.getByRole('link',{name:'Watchlist',exact:true}).click();
 await expect(page.getByRole('heading',{name:'Tracked individuals'})).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Social Listening workspaces'}).getByRole('link',{name:'Watchlist',exact:true})).toHaveAttribute('aria-current','page');
 await page.getByRole('button',{name:/^\+ Add to Watchlist$/}).click();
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
 await page.goto('/social-listening');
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
