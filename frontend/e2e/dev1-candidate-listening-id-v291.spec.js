import {test,expect} from './fixtures/local-admin.js';

test('Candidate Listening switches officer labels, source receipts and registration UI to Indonesian without translating names',async({page})=>{
 const person={id:90101,name:'Nama Kandidat Uji',type:'Candidate',status:'Active',candidate_aliases:['Nama Lain Uji'],province:'',regency_city:''};
 const account={id:1201,watchlist_id:90101,platform:'instagram',url:'https://www.instagram.com/account_uji/',handle:'@account_uji'};
 await page.route('**/api/functions/registry',async route=>{
  const req=route.request().postDataJSON()||{};
  if(req.action==='list')return route.fulfill({json:{items:[person],accounts:[account],relationships:[],sources:[],categories:[]}});
  if(req.action==='independentWatchlistCounts')return route.fulfill({json:{counts:{'90101':{own_posts:5,related_posts:20}}}});
  if(req.action==='independentWatchlistFeed')return route.fulfill({json:{watchlist_id:'90101',page:1,page_size:20,relation:req.data?.relation||'ALL',total:0,own_posts:5,related_posts:20,posts:[]}});
  if(req.action==='watchlistSyncStatus')return route.fulfill({json:{manual_fetch_available:true,candidate_recurring_enabled:false,accounts:[{account_id:'1201',identity_status:'REGISTERED_PROFILE_URL_MATCH',state:'RECOVERY_REQUIRED',continuation_run_id:'run1',latest_collection:{new_posts:12,status:'INCOMPLETE'}}]}});
  if(req.action==='candidateProjectStatus')return route.fulfill({json:{available:true,state:'NOT_LINKED',can_manage:true,approved_keywords:['Nama Kandidat Uji'],equivalent_projects:[]}});
  return route.continue();
 });
 await page.goto('/watchlist');
 await page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:/^ID$/}).click();
 await expect(page.getByRole('heading',{name:'Pemantauan Kandidat',exact:true})).toBeVisible();
 await expect(page.getByTestId('watchlist-candidate-total')).toContainText('Kandidat');
 await expect(page.locator('.v18-person-card').first()).toContainText('Nama Kandidat Uji');
 await expect(page.locator('.v18-person-card').first()).toContainText('akun publik terdaftar');
 await expect(page.locator('.v18-person-card').first().getByRole('button',{name:/Lihat profil/i})).toBeVisible();
 await page.locator('.v18-person-card').first().getByRole('button',{name:/Lihat profil/i}).click();
 await expect(page.getByRole('heading',{name:'Nama Kandidat Uji'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Pengaturan Pemantauan'})).toBeVisible();
 await page.getByRole('button',{name:'Pengaturan Pemantauan'}).click();
 await expect(page.getByRole('heading',{name:'Profil & nama alternatif'})).toBeVisible();
 await expect(page.getByText(/1\/30 nama alternatif terdaftar/)).toBeVisible();
 await page.getByRole('button',{name:'Profil Media Sosial'}).click();
 await expect(page.locator('.v18-source-card').first()).toContainText('12 unggahan baru yang ditautkan');
 await expect(page.locator('.v18-source-card').first()).toContainText('Perlu ditinjau');
 await page.getByRole('button',{name:/Tambah profil publik/i}).click();
 const dialog=page.getByRole('dialog');
 await expect(dialog.getByText('Daftarkan profil publik')).toBeVisible();
 await expect(dialog.getByText('Gunakan URL profil publik, bukan tautan ke satu unggahan.',{exact:false})).toBeVisible();
 await expect(dialog.getByRole('button',{name:'Daftarkan profil'})).toBeVisible();
 await expect(page.getByText('Nama Kandidat Uji')).toBeVisible();
});
