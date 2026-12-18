import {test,expect} from './fixtures/local-admin.js';

// Language is presentation-only: stay on the same route, retain source data
// and user input, and restore the original labels on EN.
async function switchTo(page,lang){
 // The accessible English label is translated while ID is active,
 // whereas the visible EN/ID switch text remains invariant.
 const code=lang==='id'?'ID':'EN';
 const button=page.locator('[data-intel-shell] header button[aria-pressed]').filter({hasText:new RegExp('^'+code+'
 await button.click();
 await expect(button).toHaveAttribute('aria-pressed','true');
 await expect(page.locator('html')).toHaveAttribute('lang',lang);
}

test('Command Centre switches EN / ID / EN across the entire active overview',async({page})=>{
 await page.goto('/smart-radar');
 const dashboard=page.getByTestId('command-centre-landing');
 await expect(dashboard).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Command Centre'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Election Cycle'})).toBeVisible();
 const before=page.url();
 await switchTo(page,'id');
 await expect(dashboard.getByRole('heading',{name:'Pusat Komando'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Siklus Pemilu'})).toBeVisible();
 await expect(dashboard.getByText('Ringkasan Situasi',{exact:true})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Intelijen BAWASLU'})).toBeVisible();
 expect(page.url()).toBe(before);
 await switchTo(page,'en');
 await expect(dashboard.getByRole('heading',{name:'Command Centre'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Election Cycle'})).toBeVisible();
 await expect(dashboard.getByText('Situation Briefing',{exact:true})).toBeVisible();
 expect(page.url()).toBe(before);
});

test('Monitoring EN / ID switch localizes values, labels and percentages',async({page})=>{
 await page.route('**/api/monitoring/overview?**',route=>{
  const sources=[['Facebook',557],['Instagram',133],['TikTok',211],['X',521],['YouTube',639],['Threads',84],['Online News',862]];
  const period=new URL(route.request().url()).searchParams.get('period')||'30d';
  return route.fulfill({json:{
   period,scope:'all',total_posts:3007,previous_total_posts:400,change_pct:651.8,
   points:Array.from({length:30},(_,i)=>({date:'2026-12-17T00:00:00+07:00',label:'Day '+(i+1),count:(i+1)*7})),
   platforms:sources.map(([platform,posts])=>({platform,posts,previous_posts:10,change_pct:20})),
   comparison:'previous equivalent period',generated_at:'2026-12-17T02:00:00Z'
  }});
 });
 await page.goto('/monitoring');
 const data=page.getByTestId('monitoring-meter-selection').locator('strong');
 await expect(data).toHaveText('3,007');
 await switchTo(page,'id');
 await expect(page.getByText('AKTIVITAS PEMANTAUAN')).toBeVisible();
 await expect(page.getByText('Distribusi platform')).toBeVisible();
 await expect(data).toHaveText('3.007');
 await switchTo(page,'en');
 await expect(page.getByText('MONITORING ACTIVITY')).toBeVisible();
 await expect(data).toHaveText('3,007');
});

test('Candidate Listening wizard translates both ways without changing source or editable values',async({page})=>{
 await page.goto('/watchlist?create=1');
 await expect(page.getByText('Who would you like to monitor?',{exact:true})).toBeVisible();
 await page.evaluate(()=>{
  const original=document.createElement('p');
  original.id='language-regression-source';
  original.dataset.originalContent='true';
  original.textContent='Human Review · Gate 1';
  document.body.appendChild(original);
  const form=document.createElement('input');
  form.id='language-regression-input';
  form.value='Candidate User Input';
  document.body.appendChild(form);
 });
 const original=page.locator('#language-regression-source');
 await switchTo(page,'id');
 await expect(page.getByText('Siapa yang ingin dipantau?',{exact:true})).toBeVisible();
 await expect(page.getByText('Nama lengkap',{exact:true}).first()).toBeVisible();
 await expect(original).toHaveText('Human Review · Gate 1');
 await expect(page.locator('#language-regression-input')).toHaveValue('Candidate User Input');
 await switchTo(page,'en');
 await expect(page.getByText('Who would you like to monitor?',{exact:true})).toBeVisible();
 await expect(original).toHaveText('Human Review · Gate 1');
 await expect(page.locator('#language-regression-input')).toHaveValue('Candidate User Input');
});

test('Human Review gate displays Indonesian interface while preserving the active route',async({page})=>{
 await page.goto('/inbox?gate1=1');
 const before=page.url();
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
 await switchTo(page,'id');
 await expect(page.getByRole('heading',{name:'Tinjauan Petugas',exact:true})).toBeVisible();
 expect(page.url()).toBe(before);
 await switchTo(page,'en');
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
});
)});
 await button.click();
 await expect(button).toHaveAttribute('aria-pressed','true');
 await expect(page.locator('html')).toHaveAttribute('lang',lang);
}

test('Command Centre switches EN / ID / EN across the entire active overview',async({page})=>{
 await page.goto('/smart-radar');
 const dashboard=page.getByTestId('command-centre-landing');
 await expect(dashboard).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Command Centre'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Election Cycle'})).toBeVisible();
 const before=page.url();
 await switchTo(page,'id');
 await expect(dashboard.getByRole('heading',{name:'Pusat Komando'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Siklus Pemilu'})).toBeVisible();
 await expect(dashboard.getByText('Ringkasan Situasi',{exact:true})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Intelijen BAWASLU'})).toBeVisible();
 expect(page.url()).toBe(before);
 await switchTo(page,'en');
 await expect(dashboard.getByRole('heading',{name:'Command Centre'})).toBeVisible();
 await expect(dashboard.getByRole('heading',{name:'Election Cycle'})).toBeVisible();
 await expect(dashboard.getByText('Situation Briefing',{exact:true})).toBeVisible();
 expect(page.url()).toBe(before);
});

test('Monitoring EN / ID switch localizes values, labels and percentages',async({page})=>{
 await page.route('**/api/monitoring/overview?**',route=>{
  const sources=[['Facebook',557],['Instagram',133],['TikTok',211],['X',521],['YouTube',639],['Threads',84],['Online News',862]];
  const period=new URL(route.request().url()).searchParams.get('period')||'30d';
  return route.fulfill({json:{
   period,scope:'all',total_posts:3007,previous_total_posts:400,change_pct:651.8,
   points:Array.from({length:30},(_,i)=>({date:'2026-12-17T00:00:00+07:00',label:'Day '+(i+1),count:(i+1)*7})),
   platforms:sources.map(([platform,posts])=>({platform,posts,previous_posts:10,change_pct:20})),
   comparison:'previous equivalent period',generated_at:'2026-12-17T02:00:00Z'
  }});
 });
 await page.goto('/monitoring');
 const data=page.getByTestId('monitoring-meter-selection').locator('strong');
 await expect(data).toHaveText('3,007');
 await switchTo(page,'id');
 await expect(page.getByText('AKTIVITAS PEMANTAUAN')).toBeVisible();
 await expect(page.getByText('Distribusi platform')).toBeVisible();
 await expect(data).toHaveText('3.007');
 await switchTo(page,'en');
 await expect(page.getByText('MONITORING ACTIVITY')).toBeVisible();
 await expect(data).toHaveText('3,007');
});

test('Candidate Listening wizard translates both ways without changing source or editable values',async({page})=>{
 await page.goto('/watchlist?create=1');
 await expect(page.getByText('Who would you like to monitor?',{exact:true})).toBeVisible();
 await page.evaluate(()=>{
  const original=document.createElement('p');
  original.id='language-regression-source';
  original.dataset.originalContent='true';
  original.textContent='Human Review · Gate 1';
  document.body.appendChild(original);
  const form=document.createElement('input');
  form.id='language-regression-input';
  form.value='Candidate User Input';
  document.body.appendChild(form);
 });
 const original=page.locator('#language-regression-source');
 await switchTo(page,'id');
 await expect(page.getByText('Siapa yang ingin dipantau?',{exact:true})).toBeVisible();
 await expect(page.getByText('Nama lengkap',{exact:true}).first()).toBeVisible();
 await expect(original).toHaveText('Human Review · Gate 1');
 await expect(page.locator('#language-regression-input')).toHaveValue('Candidate User Input');
 await switchTo(page,'en');
 await expect(page.getByText('Who would you like to monitor?',{exact:true})).toBeVisible();
 await expect(original).toHaveText('Human Review · Gate 1');
 await expect(page.locator('#language-regression-input')).toHaveValue('Candidate User Input');
});

test('Human Review gate displays Indonesian interface while preserving the active route',async({page})=>{
 await page.goto('/inbox?gate1=1');
 const before=page.url();
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
 await switchTo(page,'id');
 await expect(page.getByRole('heading',{name:'Tinjauan Petugas',exact:true})).toBeVisible();
 expect(page.url()).toBe(before);
 await switchTo(page,'en');
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
});
