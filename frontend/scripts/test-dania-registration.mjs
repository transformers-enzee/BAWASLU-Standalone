import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const app=read('../src/App.jsx'),nav=read('../src/components/intel/AccessNavigation.jsx'),page=read('../src/pages/DANIAAssistant.jsx');
assert.ok(app.includes('appPublicSettings?.public_settings?.dania_enabled === true'));
assert.ok(nav.includes('appPublicSettings?.public_settings?.dania_enabled===true'));
for(const [prefix,mode] of [['','OPERATIONAL'],['/management','MANAGEMENT']]){
 assert.ok(app.includes('daniaEnabled && <Route path="'+prefix+'/dania-ai" element={<DANIAAssistant workspace="'+mode+'"'));
 assert.ok(app.includes('path="'+prefix+'/ai-5" element={<AI5Assistant workspace="'+mode+'"'));
}
assert.ok(nav.includes("daniaEnabled ? [[leadership?'/management/dania-ai':'/dania-ai','DANIA AI'"));
assert.ok(nav.includes("'AI-5 Assistant'"));
assert.ok(page.includes('/api/dania-ai/chat'));
assert.ok(!page.includes('/api/ai-5/'));
assert.ok(page.includes("#dania-source-"));
console.log('PASS DANIA independent feature-gated routes, sidebar and API namespace');
