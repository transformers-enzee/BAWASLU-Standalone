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
assert.equal(workspaceBreadcrumb('/dania-ai','en','?panel=knowledge').page,'Knowledge Depository');
assert.equal(workspaceBreadcrumb('/management/dania-ai','id').page,'DANIA AI');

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
for(const route of ['/smart-radar','/monitoring','/social-listening','/watchlist','/inbox','/ai-5']){
 assert.ok(navigation.includes(route),'Missing sidebar destination '+route);
}
for(const label of ["'Command Centre'",'AI-5 Assistant','Human Review','Candidate Listening']){
 assert.ok(navigation.includes(label),'Missing V2.11 navigation label '+label);
}
for(const hiddenPath of ['/case-management']){
 assert.ok(!navigation.includes("['"+hiddenPath+"'"),'Hidden sidebar destination must not be listed: '+hiddenPath);
}
// DANIA is a Dev3-only, feature-gated resource: it must not be hard-wired
// into the V2.11 navigation, and it must remain pending while its flags are off.
assert.ok(navigation.includes("const daniaEnabled=appPublicSettings?.public_settings?.dania_enabled===true;"));
assert.ok(navigation.includes("const knowledgeEnabled=daniaEnabled&&appPublicSettings?.public_settings?.dania_knowledge_enabled===true;"));
assert.ok(navigation.includes("daniaEnabled&&leadership?'/management/dania-ai':'/dania-ai'"));
assert.ok(navigation.includes("'/dania-knowledge'"));
assert.ok(navigation.includes("!daniaEnabled")&&navigation.includes("!knowledgeEnabled"));
// DEV3 restores the original Administration entries without widening access.
const adminBlock=navigation.split('const admin=[')[1]?.split('];')[0]||'';
for(const path of ['/administration/reference-registry','/administration','/administration/quota']){
 const entry=adminBlock.split('\n').find(line=>line.includes("['"+path+"'"));
 assert.ok(entry&&entry.includes(",'administration']"),'Administration entry must require its original permission: '+path);
 assert.ok(routes.includes('path="'+path+'"'),'Administration route must remain registered: '+path);
}
assert.ok(navigation.includes("can('manage_users')"),'Manage Users label must preserve the original permission check');
assert.ok(navigation.includes("section(admin,language==='id'?'ADMINISTRASI':'ADMINISTRATION','administration-navigation')"),'Restore permission-filtered Administration section');
assert.ok(navigation.includes('if(!items.some(([, , ,permission])=>can(permission)))return null;'),'Hide sections when no entry is authorized');
assert.ok(navigation.includes('items.filter(([, , ,permission])=>can(permission))'),'Filter each navigation item by permission');
assert.ok(!navigation.includes("['/command-centre-old'"),'Old Command Centre must not appear in the sidebar');
assert.ok(navigation.includes("language==='id'?'Pusat Komando':'Command Centre'"),'Renamed Command Centre must remain in the sidebar');
assert.ok(navigation.includes("access?.permissions?.[key]===true"),'Sidebar must retain real permission checks');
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
for(const path of ['path="/command-centre-old"','path="/command-center"','path="/smart-radar"','path="/dania-ai"','path="/dania-knowledge"','path="/monitoring"']){
 assert.ok(routes.includes(path),'Existing module route removed: '+path);
}
console.log('PASS V2.11 sidebar, monitoring guide, and existing module destinations');
