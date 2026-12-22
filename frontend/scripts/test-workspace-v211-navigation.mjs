import assert from 'node:assert/strict';
import {workspaceBreadcrumb} from '../src/lib/workspaceBreadcrumb.mjs';
assert.deepEqual(workspaceBreadcrumb('/command-center'),{section:'Intelligence',page:'Intelligence Dashboard'});
assert.deepEqual(workspaceBreadcrumb('/command-centre-old'),{section:'Intelligence',page:'Command Centre (Old)'});
assert.deepEqual(workspaceBreadcrumb('/smart-radar'),{section:'Intelligence',page:'Command Centre'});
assert.equal(workspaceBreadcrumb('/inbox','en','?casework=1').page,'Case Management');
assert.equal(workspaceBreadcrumb('/human-review','id').page,'Tinjauan Petugas');
assert.equal(workspaceBreadcrumb('/administration/reference-registry').page,'Reference Registry');
assert.equal(workspaceBreadcrumb('/management/ai-5').page,'AI-5 Assistant');
assert.equal(workspaceBreadcrumb('/not-a-route').page,'Page');
assert.equal(workspaceBreadcrumb('/social-listening-extra').page,'Page');
assert.equal(workspaceBreadcrumb('/administration/users').page,'Manage Users');
assert.equal(workspaceBreadcrumb('/administration/acceptance-review','id').page,'Tinjauan Penerimaan');
assert.equal(workspaceBreadcrumb('/add').page,'Add Intelligence');
assert.equal(workspaceBreadcrumb('/inbox','id','?casework=1').page,'Manajemen Kasus');
console.log('PASS V2.11 presentation breadcrumbs and route boundaries');

assert.equal(workspaceBreadcrumb('/watchlist/123').page,'Candidate Listening');
assert.equal(workspaceBreadcrumb('/dania-knowledge').page,'Knowledge Depository');
assert.equal(workspaceBreadcrumb('/smartr-ai','en','?panel=knowledge').page,'SMARTR AI');
assert.equal(workspaceBreadcrumb('/management/smartr-ai','id').page,'SMARTR AI');
assert.equal(workspaceBreadcrumb('/dania-ai').page,'SMARTR AI');

assert.equal(workspaceBreadcrumb('/workspace-status/electoral').page,'Electoral Intelligence');
assert.equal(workspaceBreadcrumb('/workspace-status/bawaslu').page,'BAWASLU Intelligence');
assert.equal(workspaceBreadcrumb('/workspace-status/candidate').page,'Candidate Intelligence');
assert.equal(workspaceBreadcrumb('/case-management').page,'Case Management');

assert.equal(workspaceBreadcrumb('/monitoring').page,'Monitoring');
assert.equal(workspaceBreadcrumb('/administration/quota','id').page,'Kuota');


import {readFileSync} from 'node:fs';
const navigation=readFileSync(new URL('../src/components/intel/AccessNavigation.jsx',import.meta.url),'utf8');
const monitoring=readFileSync(new URL('../src/pages/WorkspaceSamplePages.jsx',import.meta.url),'utf8');
const routes=readFileSync(new URL('../src/App.jsx',import.meta.url),'utf8');
// The staging and Dev1 applications have identical routing and security
// policies; verify the currently configured Human Review destination.
const dev1Sidebar=navigation.includes("'AI-5 Assistant'")&&
 navigation.includes("leadership?'/management/ai-5':'/ai-5'");
for(const route of ['/smart-radar','/monitoring','/social-listening','/watchlist','/inbox',dev1Sidebar?'/ai-5':'/smartr-ai']){
 assert.ok(navigation.includes(route),'Missing sidebar destination '+route);
}
for(const label of ["'Command Centre'",'Human Review','Candidate Listening',dev1Sidebar?'AI-5 Assistant':'SMARTR AI']){
 assert.ok(navigation.includes(label),'Missing known navigation label '+label);
}
for(const hiddenPath of ['/dania-knowledge',...(dev1Sidebar?[]:['/ai-5'])]){
 assert.ok(!navigation.includes("['"+hiddenPath+"'"),'Hidden sidebar destination listed: '+hiddenPath);
}
if(dev1Sidebar){
 assert.ok(!navigation.includes('const admin=['),'Dev1 retains its original navigation rather than introducing staging Administration links');
 assert.ok(navigation.includes("['/inbox?gate1=1',language==='id'?'Tinjauan Petugas':'Human Review'"),
  'Human Review must open the dedicated Gate 1 review lane');
}else{
 // Staging restores permission-controlled Administration links and routes
 // Human Review directly to the Gate 1 queue.
 const adminBlock=navigation.split('const admin=[')[1]?.split('];')[0]||'';
 for(const path of ['/administration/reference-registry','/administration','/administration/quota']){
  const entry=adminBlock.split('\n').find(line=>line.includes("['"+path+"'"));
  assert.ok(entry&&entry.includes(",'administration']"),'Administration entry must retain original permission: '+path);
  assert.ok(routes.includes('path="'+path+'"'),'Administration route must remain registered: '+path);
 }
 assert.ok(adminBlock.includes("can('manage_users')"),'Manage Users entry requires correct permission');
 assert.ok(navigation.includes("section(admin,language==='id'?'ADMINISTRASI':'ADMINISTRATION','administration-navigation')"),
  'Restore permission-filtered Administration section');
 assert.ok(navigation.includes("['/inbox?gate1=1'"),'Staging Human Review sidebar must open Gate 1 directly');
 assert.ok(!navigation.includes("['/inbox',language==='id'?'Tinjauan Petugas'"),
  'Staging Human Review must not open standard Inbox');
}
assert.ok(navigation.includes('if(!items.some(([, , ,permission])=>can(permission)))return null;'),'Hide unauthorized sections');
assert.ok(navigation.includes('items.filter(([, , ,permission])=>can(permission))'),'Filter navigation by permission');
assert.ok(!navigation.includes("['/command-centre-old'"),'Legacy Command Centre should not be a sidebar entry');
assert.ok(navigation.includes("language==='id'?'Pusat Komando':'Command Centre'"),'Command Centre label missing');
assert.ok(navigation.includes("access?.permissions?.[key]===true"),'Keep real permission checks');
const operationsBlock=navigation.split('const operations=[')[1]?.split('];')[0]||'';
assert.ok(operationsBlock.includes("['/case-management'"),'Dev2 Case Management entry must survive staging merge');
assert.ok(operationsBlock.indexOf("'/case-management'")>operationsBlock.indexOf("'/inbox?gate1=1'"),
 'Case Management should appear beneath Human Review');
assert.ok(routes.includes('path="/case-management" element={<CaseManagement/>}'),
 'Dev2 Case Management route must remain registered');
assert.ok(routes.includes('path="/human-review" element={<HumanReviewRouteRedirect />}'),'Human Review deep-link redirect must remain available');
assert.ok(routes.includes("query.set('gate1','1')"),'Human Review redirect must preserve Gate 1 scope');
const inbox=readFileSync(new URL('../src/pages/Inbox.jsx',import.meta.url),'utf8');
assert.ok(inbox.includes("params.set('gate1','1')"),'Plain Inbox must default to Gate 1');
assert.ok(inbox.includes('if(legacyCasework)return <StandardInbox/>;'),'Existing casework deep links must remain available');
assert.ok(navigation.includes('data-testid="monitoring-navigation"'));
assert.ok(navigation.includes("'resources-navigation'"),'Resources section keeps its test ID');
assert.ok(monitoring.includes('data-testid="monitoring-coverage"'));
assert.ok(monitoring.includes('data-testid="monitoring-source-platforms"'));
assert.ok(monitoring.includes("'/brand-icons/'"),'Platform badges should use existing SVG assets');
const monitoringGuide=monitoring.split(" if(section==='monitoring')")[1]?.split(" if(section==='quota')")[0]||'';
assert.ok(monitoringGuide.includes('to="/social-listening"'));
assert.ok(monitoringGuide.includes('to="/watchlist"'));
assert.ok(!monitoringGuide.includes('Sample projects'),'Monitoring must not display invented statistics');
assert.ok(!monitoringGuide.includes('fetch('),'Monitoring entry page must not start new data collection');
for(const path of ['path="/command-centre-old"','path="/command-center"','path="/smart-radar"','path="/smartr-ai"','path="/dania-knowledge"','path="/monitoring"']){
 assert.ok(routes.includes(path),'Existing module route removed: '+path);
}
console.log('PASS V2.11 sidebar, monitoring guide, and existing module destinations');
