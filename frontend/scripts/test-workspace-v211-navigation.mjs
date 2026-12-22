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
for(const route of ['/smart-radar','/monitoring','/social-listening','/watchlist','/inbox','/smartr-ai']){
 assert.ok(navigation.includes(route),'Missing sidebar destination '+route);
}
for(const label of ["'Command Centre'",'SMARTR AI','Human Review','Candidate Listening']){
 assert.ok(navigation.includes(label),'Missing V2.11 navigation label '+label);
}
for(const hiddenPath of ['/ai-5','/dania-knowledge']){
 assert.ok(!navigation.includes("['"+hiddenPath+"'"),'Hidden sidebar destination must not be listed: '+hiddenPath);
}
// DEV2 restores only the original permission-controlled Administration navigation.
const adminBlock=navigation.split('const admin=[')[1]?.split('];')[0]||'';
for(const path of ['/administration/reference-registry','/administration','/administration/quota']){
 const entry=adminBlock.split('\n').find(line=>line.includes("['"+path+"'"));
 assert.ok(entry&&entry.includes(",'administration']"),'Administration entry must retain original permission: '+path);
 assert.ok(routes.includes('path="'+path+'"'),'Administration route must remain registered: '+path);
}
assert.ok(adminBlock.includes("can('manage_users')"),'Manage Users label must retain original permission check');
assert.ok(navigation.includes("section(admin,language==='id'?'ADMINISTRASI':'ADMINISTRATION','administration-navigation')"),'Restore permission-filtered Administration section');
assert.ok(navigation.includes('if(!items.some(([, , ,permission])=>can(permission)))return null;'),'Hide sections without authorized entries');
assert.ok(navigation.includes('items.filter(([, , ,permission])=>can(permission))'),'Filter every navigation item by permission');
assert.ok(!navigation.includes("['/command-centre-old'"),'Old Command Centre must not appear in the sidebar');
assert.ok(navigation.includes("language==='id'?'Pusat Komando':'Command Centre'"),'Renamed Command Centre must remain in the sidebar');
assert.ok(navigation.includes("access?.permissions?.[key]===true"),'Sidebar must retain real permission checks');
assert.ok(navigation.includes("['/inbox?gate1=1'"),'Human Review sidebar must open the dedicated Gate 1 queue directly');
assert.ok(!navigation.includes("['/inbox',language==='id'?'Tinjauan Petugas'"),'Human Review sidebar must not open standard Intelligence Inbox');
assert.ok(routes.includes('path="/human-review" element={<HumanReviewRouteRedirect />}'),'Legacy Human Review route must reach Gate 1, not standard Inbox');
assert.ok(routes.includes("query.set('gate1','1')"),'Human Review redirect must enable Gate 1 while retaining campaign/post query params');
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

const operationsBlock=navigation.split('const operations=[')[1].split('];')[0];
assert.ok(operationsBlock.indexOf("'/inbox?gate1=1'")>=0&&operationsBlock.indexOf("'/case-management'")>operationsBlock.indexOf("'/inbox?gate1=1'"));
assert.ok(routes.includes('path="/case-management" element={<CaseManagement/>}'));
