import assert from 'node:assert/strict';
import {workspaceBreadcrumb} from '../src/lib/workspaceBreadcrumb.mjs';
assert.deepEqual(workspaceBreadcrumb('/command-center'),{section:'Intelligence',page:'Command Centre (Old)'});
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
