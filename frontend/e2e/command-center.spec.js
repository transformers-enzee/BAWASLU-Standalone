import {test, expect} from './fixtures/local-admin.js';


test('Command Center loads read-only operational overview without paid-provider calls',async({page})=>{
  const paidCalls=[];
  page.on('request',request=>{if(/socialcrawl\.dev|api\.openai\.com/i.test(request.url())) paidCalls.push(request.url())});

  await page.goto('/command-center');
  await expect(page.getByRole('heading',{name:/Command Center/i})).toBeVisible();
  await expect(page.getByRole('main')).toBeVisible();
  
  
  expect(paidCalls).toEqual([]);
});

test('Command Center drill-down links point to operational modules',async({page})=>{

  await page.goto('/command-center');
  await expect(page.getByRole('main').getByRole('link',{name:/Intelligence Inbox/i}).first()).toHaveAttribute('href','/inbox');
  // Human Review opens Gate 1; standard Intelligence Inbox remains a separate route. Validation
  // remains available by its authenticated deep link, but is not a sidebar item.
  await expect(page.locator('aside').getByRole('link',{name:'Human Review',exact:true})).toHaveAttribute('href','/inbox?gate1=1');
  await expect(page.locator('aside').getByRole('link',{name:'Command Centre',exact:true})).toHaveAttribute('href','/smart-radar');
  await expect(page.locator('aside a[href="/command-centre-old"]')).toHaveCount(0);
  await expect(page.getByRole('main').locator('a[href="/social-listening"]').first()).toBeVisible();
});


test('legacy Command Centre preserves the original SmartRadar V6.2 display',async({page})=>{
  await page.goto('/command-centre-old');
  await expect(page.locator('aside').getByRole('link',{name:'Command Centre',exact:true})).toHaveAttribute('href','/smart-radar');
  await expect(page.locator('aside a[href="/command-centre-old"]')).toHaveCount(0);
  const frame=page.getByTitle('BAWASLU Command Centre — Original V6.2');
  await expect(frame).toHaveAttribute('src',/\/ui-freeze\/smart-radar-v6_2\.html\?build=128\.4/);
  await expect(page.getByRole('main')).toBeVisible();
});
