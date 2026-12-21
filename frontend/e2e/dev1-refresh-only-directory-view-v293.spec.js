import {test,expect} from './fixtures/local-admin.js';

const socialView=page=>page.getByRole('group',{name:'Project display mode'});
const candidateView=page=>page.getByRole('group',{name:'Candidate display mode'});
const button=(view,label)=>view.getByRole('button',{name:label,exact:true});
async function selected(view,label){
 await expect(button(view,label)).toHaveAttribute('aria-pressed','true');
}

test('Social Listening and Candidate Listening remember Grid/List only on refresh, not when entering from another page',async({page})=>{
 await page.setViewportSize({width:1280,height:900});
 await page.goto('/social-listening');
 await selected(socialView(page),'Grid');

 // A selected List survives a same-page browser reload.
 await button(socialView(page),'List').click();
 await selected(socialView(page),'List');
 await page.reload();
 await selected(socialView(page),'List');

 // Switching to Grid survives a reload too.
 await button(socialView(page),'Grid').click();
 await page.reload();
 await selected(socialView(page),'Grid');

 // Candidate Listening is a fresh directory entry from another sidebar page.
 await page.locator('#workspace-desktop-sidebar a[href="/watchlist"]').click();
 await expect(page).toHaveURL(/\/watchlist$/);
 await selected(candidateView(page),'Grid');
 await button(candidateView(page),'List').click();
 await selected(candidateView(page),'List');
 await page.reload();
 await selected(candidateView(page),'List');

 // Navigating away then returning through the sidebar MUST reset to Grid,
 // even though sessionStorage still remembers List from the earlier refresh.
 await page.locator('#workspace-desktop-sidebar a[href="/social-listening"]').click();
 await expect(page).toHaveURL(/\/social-listening$/);
 await selected(socialView(page),'Grid');
 await button(socialView(page),'List').click();
 await page.locator('#workspace-desktop-sidebar a[href="/watchlist"]').click();
 await selected(candidateView(page),'Grid');
 await page.locator('#workspace-desktop-sidebar a[href="/social-listening"]').click();
 await selected(socialView(page),'Grid');
 await page.reload();
 await selected(socialView(page),'Grid');
});

test('Candidate Listening also remembers explicitly selected Grid on a refresh',async({page})=>{
 await page.goto('/watchlist');
 await selected(candidateView(page),'Grid');
 await button(candidateView(page),'List').click();
 await selected(candidateView(page),'List');
 await button(candidateView(page),'Grid').click();
 await page.reload();
 await selected(candidateView(page),'Grid');
});
