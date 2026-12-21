import {test,expect} from './fixtures/local-admin.js';

test('Human Review sidebar opens officer Gate 1 directly instead of standard Inbox',async({page})=>{
 await page.setViewportSize({width:1440,height:900});
 await page.goto('/smart-radar');
 const brief=page.getByTestId('command-centre-situation-briefing');
 await expect(brief).toBeVisible();
 await expect(brief.locator('.ccm-brief-main p')).toHaveCount(0);
 const link=page.locator('aside').getByRole('link',{name:'Human Review'});
 await expect(link).toHaveAttribute('href','/inbox?gate1=1');
 await link.click();
 await expect(page).toHaveURL(/\/inbox\?gate1=1$/);
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
 await expect(page.getByRole('region',{name:'Human Review source queue'})).toBeVisible();
});

test('legacy /human-review preserves campaign and record deep links in Gate 1',async({page})=>{
 await page.goto('/human-review?campaign_id=3&result_id=42');
 await expect.poll(()=>new URL(page.url()).pathname).toBe('/inbox');
 const url=new URL(page.url());
 expect(url.searchParams.get('gate1')).toBe('1');
 expect(url.searchParams.get('campaign_id')).toBe('3');
 expect(url.searchParams.get('result_id')).toBe('42');
 await expect(page.getByRole('heading',{name:'Human Review',exact:true})).toBeVisible();
});
