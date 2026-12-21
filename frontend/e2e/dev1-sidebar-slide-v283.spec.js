import {test,expect} from './fixtures/local-admin.js';

test('desktop sidebar slides between full navigation and compact icon rail',async({page})=>{
 await page.setViewportSize({width:1440,height:900});
 await page.goto('/watchlist');
 const sidebar=page.locator('#workspace-desktop-sidebar');
 const collapse=page.getByTestId('sidebar-collapse-toggle');
 await expect(sidebar).toHaveAttribute('data-collapsed','false');
 await expect(sidebar).toHaveCSS('width','248px');
 await expect(sidebar).toHaveCSS('transition-duration','0.25s');
 await expect(collapse).toHaveAccessibleName('Collapse sidebar');
 // The round handle must straddle the upper-right sidebar border, aligned
 // with the 72px brand header (not midway down the screen).
 const checkPosition=async()=>{
  const sidebarBox=await sidebar.boundingBox(),handleBox=await collapse.boundingBox();
  expect(sidebarBox).not.toBeNull();
  expect(handleBox).not.toBeNull();
  expect(handleBox.width).toBe(24);
  expect(handleBox.height).toBe(24);
  expect(Math.abs((handleBox.x+handleBox.width/2)-(sidebarBox.x+sidebarBox.width))).toBeLessThan(2);
  expect(Math.abs((handleBox.y+handleBox.height/2)-(sidebarBox.y+40))).toBeLessThan(2);
 };
 await checkPosition();
 await collapse.click();
 await expect(sidebar).toHaveAttribute('data-collapsed','true');
 await expect(sidebar).toHaveCSS('width','72px');
 await checkPosition();
 await expect(page.getByTestId('compact-workspace-navigation')).toBeVisible();
 await expect(page.locator('#workspace-desktop-sidebar').getByRole('link',{name:'Candidate Listening'})).toHaveAttribute('href','/watchlist');
 await expect(page.locator('#workspace-desktop-sidebar').getByRole('link',{name:'BAWASLU workspace home'})).toHaveAttribute('href','/smart-radar');
 await expect(collapse).toHaveAccessibleName('Expand sidebar');
 await collapse.click();
 await expect(sidebar).toHaveAttribute('data-collapsed','false');
 await expect(sidebar).toHaveCSS('width','248px');
 await checkPosition();
 await expect(page.locator('#workspace-desktop-sidebar').getByText('Candidate Listening')).toBeVisible();
 await page.emulateMedia({reducedMotion:'reduce'});
 await expect(sidebar).toHaveCSS('transition-duration','0s');
});

test('collapsed sidebar preference survives navigation and reload',async({page})=>{
 await page.setViewportSize({width:1280,height:800});
 await page.goto('/watchlist');
 await page.getByRole('button',{name:'Collapse sidebar'}).click();
 await expect(page.locator('#workspace-desktop-sidebar')).toHaveCSS('width','72px');
 await page.locator('#workspace-desktop-sidebar').getByRole('link',{name:'Social Listening'}).click();
 await expect(page).toHaveURL(/\/social-listening(?:\?.*)?$/);
 await expect(page.locator('#workspace-desktop-sidebar')).toHaveAttribute('data-collapsed','true');
 await page.reload();
 await expect(page.locator('#workspace-desktop-sidebar')).toHaveAttribute('data-collapsed','true');
 await expect(page.getByRole('button',{name:'Expand sidebar'})).toBeVisible();
});

test('mobile navigation keeps a full-size accessible drawer',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await page.goto('/watchlist');
 await expect(page.locator('#workspace-desktop-sidebar')).toBeHidden();
 await expect(page.getByTestId('sidebar-collapse-toggle')).toBeHidden();
 await page.getByRole('button',{name:/open menu/i}).click();
 const dialog=page.getByRole('dialog');
 await expect(dialog).toBeVisible();
 await expect(dialog.getByRole('link',{name:'Candidate Listening'})).toBeVisible();
 await expect(dialog.getByRole('link',{name:'BAWASLU workspace home'})).toHaveAttribute('href','/smart-radar');
});
