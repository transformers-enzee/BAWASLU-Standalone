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
  // The V2.11 sidebar links to the unchanged Human Review route; Validation
  // remains available by its authenticated deep link, but is not a sidebar item.
  await expect(page.locator('aside').getByRole('link',{name:'Human Review',exact:true})).toHaveAttribute('href','/inbox');
  await expect(page.locator('aside').getByRole('link',{name:'Command Centre (Old)',exact:true})).toHaveAttribute('href','/command-center');
  await expect(page.getByRole('main').locator('a[href="/social-listening"]').first()).toBeVisible();
});
