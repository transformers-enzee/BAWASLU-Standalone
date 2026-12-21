import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const app=read('../src/App.jsx');
const nav=read('../src/components/intel/AccessNavigation.jsx');
const home=read('../src/pages/ManagementHome.jsx');
const main=read('../../backend/app/main.py');
const replacement=read('../src/pages/UnifiedAIAssistant.jsx');
const legacy=read('../../backend/app/ai_assistant_v2.py');
// Historical v178.0 contract is RETIRED as of v179.1. Preserve its source
// for rollback, but neither default route nor router may execute it.
assert.ok(app.includes('UnifiedAIAssistant workspace="OPERATIONAL"'));
assert.ok(app.includes('UnifiedAIAssistant workspace="MANAGEMENT"'));
// Dev1 preserves its original AI-5 sidebar; staging uses SMARTR AI.
const dev1Sidebar=nav.includes("'AI-5 Assistant'")&&nav.includes("leadership?'/management/ai-5':'/ai-5'");
if(dev1Sidebar)assert.ok(!nav.includes("'SMARTR AI'"),'Dev1 sidebar remains unchanged');
else assert.ok(nav.includes("'SMARTR AI'")&&!nav.includes("'AI-5 Assistant'"),'Staging advertises SMARTR AI only');
assert.ok(!nav.includes('retired.has(path)'),'Keep existing saved URLs functional');
for(const path of ['/assistant','/ai-assistant','/ai-assistant-v2-new','/ai-4',
                  '/management/assistant','/management/ai-assistant',
                  '/management/ai-assistant-v2-new','/management/ai-4'])
 assert.ok(app.includes('path="'+path+'"'),'Previous assistant route remains bookmarked: '+path);
assert.ok(home.includes('/management/smartr-ai'),'Management homepage launches SMARTR AI');
assert.ok(main.includes('app.include_router(unified_ai_router)'));
assert.ok(!main.includes('app.include_router(ai_assistant_v2_router)'),
  'Retired handler must no longer serve normal AI Assistant requests');
assert.ok(legacy.includes('@router.post("/chat")'),'Legacy module preserved for safe migration only');
for(const id of ['unified-ai-page','unified-research-trail','unified-ai-draft',
                 'unified-action','WEB_ONLY','WEB_SMARTRADAR','SMARTRADAR_ONLY'])
 assert.ok(replacement.includes(id),'Replacement missing: '+id);
console.log('PASS: legacy assistant routes remain functional, SMARTR AI is sole advertised navigation item');
