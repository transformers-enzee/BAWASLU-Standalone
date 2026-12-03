import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const app=read('../src/App.jsx'),nav=read('../src/components/intel/AccessNavigation.jsx'),page=read('../src/pages/DANIAAssistant.jsx');
assert.ok(app.includes('appPublicSettings?.public_settings?.dania_enabled === true'));
assert.ok(nav.includes('appPublicSettings?.public_settings?.dania_enabled===true'));
for(const [prefix,mode] of [['','OPERATIONAL'],['/management','MANAGEMENT']]){
 assert.ok(app.includes('daniaEnabled && <Route path="'+prefix+'/dania-ai" element={<DANIAWorkspace workspace="'+mode+'"'));
 assert.ok(app.includes('path="'+prefix+'/ai-5" element={<AI5Assistant workspace="'+mode+'"'));
}
assert.ok(nav.includes("daniaEnabled ? [[leadership?'/management/dania-ai':'/dania-ai','DANIA AI'"));
assert.ok(nav.includes("'AI-5 Assistant'"));
assert.ok(page.includes('/api/dania-ai/chat'));
assert.ok(!page.includes('/api/ai-5/'));
assert.ok(page.includes("#dania-source-"));
const integrated=read('../src/pages/DANIAWorkspace.jsx');
assert.ok(!nav.includes('/dania-knowledge'));
assert.ok(!nav.includes('dania_knowledge_enabled'));
assert.ok(app.includes('knowledgeEnabled={knowledgeEnabled}'));
assert.ok(app.includes('<Navigate to="/dania-ai?panel=knowledge" replace />'));
assert.ok(integrated.includes('<DANIAAssistant workspace={workspace} onUnifiedQuestion='));
assert.ok(integrated.includes('initialQuestion={unifiedQuestion}'));
assert.ok(page.includes('DANIA_UNIFIED_REQUIRED'));
assert.ok(integrated.includes('<DANIAKnowledgeDepository active='));
assert.ok(integrated.includes('GENERAL ASSISTANT (WORLDWIDE)'));
assert.ok(integrated.includes('KNOWLEDGE DEPOSITORY'));
assert.ok(integrated.includes('knowledgeEnabled ? (visited&&<DANIAKnowledgeDepository'));
assert.ok(integrated.includes('Knowledge Depository setup'));
console.log('PASS DANIA independent feature-gated routes, embedded knowledge, sidebar and API namespace');
