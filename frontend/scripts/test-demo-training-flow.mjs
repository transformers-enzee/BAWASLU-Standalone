import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {snapshot,demoAllEvidence,demoCampaigns,demoWatchlist} from '../src/demo/currentSnapshot.js';
const root=resolve(import.meta.dirname,'..');
const read=p=>readFileSync(resolve(root,p),'utf8');
const nav=read('src/demo/DemoAccessNavigation.jsx');
const shell=read('src/components/intel/Shell.jsx');
const app=read('src/App.jsx');
const training=read('src/demo/DemoTrainingPage.jsx');
const statSource=read('src/demo/DemoSocialListeningStats.jsx');
const campaignPanel=read('src/components/intel/CampaignPanel.jsx');
assert.match(campaignPanel,/window\.__BAWASLU_DEMO_REPLICA__\?<DemoSocialListeningStats/);
assert.ok(statSource.includes("data-demo-social-stats=\"true\""),'Demo stats must have a dedicated DOM marker');
assert.ok(statSource.includes("data-i18n-exempt=\"true\""),'DOM translator must never revert the numeric cards');
assert.ok(statSource.includes("data-demo-locale-owned=\"true\""),'Demo cards must follow React language toggle');
assert.ok(statSource.includes("Kampanye pemantauan")&&statSource.includes("Monitoring campaigns"));
assert.ok(statSource.includes("demoCampaigns.filter(c=>visibleIds.has(c.id))"));
assert.ok(statSource.includes("demoWatchlist.filter(c=>c.type==='Candidate'&&c.status==='Active')"));
const bridge=read('public/demo/snapshot-bridge.js');
assert.match(app,/<Route path="\/" element=\{<ExistingRouteRedirect to="\/smart-radar" \/>\} \/>/);
assert.ok(shell.includes('const demo=Boolean(window.__BAWASLU_DEMO_REPLICA__)'),'Only the isolated demo flag may select the demo navigator');
// The synchronized staging shell may have separate desktop/mobile JSX;
// Dev1 deliberately retains one shared navbar across both viewports.
const sharedNav=/const nav=demo\?<DemoAccessNavigation/.test(shell);
const splitNav=/const desktopNav=demo\?<DemoAccessNavigation/.test(shell)&&/const mobileNav=demo\?<DemoAccessNavigation/.test(shell);
assert.ok(sharedNav||splitNav,'Demo mode must use the independent DemoAccessNavigation component');
if(sharedNav)assert.equal((shell.match(/\{nav\}<\/aside>/g)||[]).length,2,'Demo navigator must render on desktop and mobile');
const paths=[...nav.matchAll(/\['(\/[^']*)','[^']+',(?:Radio|Inbox|LayoutDashboard|Sparkles)\]/g)].map(x=>x[1]);
assert.deepEqual(paths,['/social-listening','/inbox','/smart-radar','/assistant']);
assert.match(nav,/item\('\/',Home/);
assert.match(nav,/padStart\(2,'0'\)/);
assert.match(training,/language==='id'\?id:en/);
assert.match(training,/Instructor-led/);
assert.ok(!shell.includes('DemoGuide')&& !nav.includes("item('/guide'") && !app.includes('path="/guide"'),'Interactive guide removed from demo navigation and overlay');
assert.equal(snapshot.length,300);
assert.equal(new Set(snapshot.map(x=>x.sourceId)).size,295);
assert.equal(demoCampaigns.reduce((n,c)=>n+c.captured_count,0),557);
assert.equal(demoCampaigns.reduce((n,c)=>n+c.assessed_relevant_count,0),300);
assert.equal(demoAllEvidence.length,557);
assert.equal(demoCampaigns.length,5);
assert.equal(demoWatchlist.length,7);
assert.match(bridge,/const inOperations=/);
assert.match(bridge,/const inReputation=/);
assert.match(bridge,/snapshot_as_of:'2026-11-03'/);
assert.ok(!bridge.includes("perspectives:cat.player==='concerns'?['reputation','operations']:['operations']"));
const operational=snapshot.filter(p=>p.signals.length||p.topics.includes('Electoral Operations')||(!p.topics.includes('BAWASLU Reputation')&&!p.concerns.length));
assert.ok(operational.length<snapshot.length,'Operational perspective must no longer count every Inbox post');

// Summary values must reflect the exact campaigns shown, not a stale API total.
const {monitoringCampaignSummary}=await import('../src/lib/monitoringCampaignSummary.js');
const example=monitoringCampaignSummary([
 {id:'1',evidence_count:61,platforms:['tiktok','instagram','twitter']},
 {id:'2',evidence_count:298,platforms:['twitter-ai-search','youtube','facebook','threads','online_news']}
],null);
assert.equal(example.campaigns,2);
assert.equal(example.posts,359);
assert.equal(example.platforms,7);
assert.equal(example.candidates,null);
assert.equal(monitoringCampaignSummary([]).campaigns,0);

for(const label of ['Monitoring projects','Project-linked source posts']){
 assert.ok(campaignPanel.includes('data-campaign-summary="'+label+'"'),'Hero must retain stable live-count markers: '+label);
}
assert.ok(!campaignPanel.includes('data-campaign-summary="Configured source platforms"'),'Hero is limited to the two requested metrics');
assert.ok(campaignPanel.indexOf('data-campaign-summary="Monitoring projects"')<campaignPanel.indexOf('data-testid="social-listening-directory-heading"'),'Monitoring totals belong in the hero, not the directory heading');
assert.ok(campaignPanel.includes('data-i18n-exempt="true" aria-live="polite"'),'Dynamic counts must not be altered by the DOM translation layer');
assert.ok(campaignPanel.includes("loading?'—':summaryStats.campaigns.toLocaleString()"),'Do not render zero before campaign totals load');
assert.ok(campaignPanel.includes("loading?'—':summaryStats.posts.toLocaleString()"),'Do not render zero before saved-post totals load');
console.log('PASS demo-only numbered module order, Home routing, bilingual training and perspective isolation');
