import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const app=read('../src/App.jsx');
const nav=read('../src/components/intel/AccessNavigation.jsx');
const page=read('../src/pages/DANIAAssistant.jsx');
const integrated=read('../src/pages/DANIAWorkspace.jsx');
const status=read('../src/pages/WorkspaceSectionStatus.jsx');
const backend=read('../../backend/app/main.py');

// The source-only hold intentionally keeps DANIA out of the operational
// backend. The UI may expose a presentation-only status page, but must not
// mount the assistant, knowledge repository, or reviewer when flags are off.
assert.ok(app.includes('appPublicSettings?.public_settings?.dania_enabled === true'));
// Both layouts are supported: staging's feature-gated SMARTR AI navigation
// and Dev1's deliberately retained pre-synchronization AI-5 sidebar.
const stagingSidebar=nav.includes('const daniaEnabled=appPublicSettings?.public_settings?.dania_enabled===true;');
const dev1Sidebar=nav.includes("'AI-5 Assistant'") && nav.includes("['/social-listening'") && nav.includes("['/watchlist'");
assert.ok(stagingSidebar||dev1Sidebar,'Known BAWASLU sidebar contract required');
assert.ok(app.includes('appPublicSettings?.public_settings?.dania_knowledge_enabled === true') || app.includes('daniaEnabled && appPublicSettings?.public_settings?.dania_knowledge_enabled === true'));
if(stagingSidebar) assert.ok(nav.includes('appPublicSettings?.public_settings?.dania_enabled===true'));

const operationalRoute='!demoLocation && <Route path="/smartr-ai" element={daniaEnabled?<DANIAWorkspace workspace="OPERATIONAL" knowledgeEnabled={knowledgeEnabled} showKnowledgeTab={false} />:<WorkspaceSectionStatus section="dania"/>} />';
const knowledgeRoute='!demoLocation && <Route path="/dania-knowledge" element={knowledgeEnabled?<Navigate to="/smartr-ai" replace />:<WorkspaceSectionStatus section="knowledge"/>} />';
assert.ok(app.includes('<Route path="/dania-ai" element={<ExistingRouteRedirect to="/smartr-ai" />} />'));
assert.ok(app.includes('<Route path="/management/dania-ai" element={<ExistingRouteRedirect to="/management/smartr-ai" />} />'));
assert.ok(app.includes('search:location.search,hash:location.hash'));
assert.ok(page.includes("window.location.origin+'/smartr-ai?share='"));
assert.ok(!nav.includes("'/dania-ai'"));
assert.ok(app.includes(operationalRoute),'Operational DANIA route must use the safe status page while disabled');
assert.ok(app.includes(knowledgeRoute),'Knowledge route must use the safe status page while unavailable');
assert.ok(app.includes('{daniaEnabled && <Route path="/management/smartr-ai" element={<DANIAWorkspace workspace="MANAGEMENT" knowledgeEnabled={knowledgeEnabled} showKnowledgeTab={false} />} />}'),'Management DANIA route must remain feature-gated');
for(const [prefix,mode] of [['','OPERATIONAL'],['/management','MANAGEMENT']]){
 assert.ok(app.includes('path="'+prefix+'/ai-5" element={<AI5Assistant workspace="'+mode+'"'));
}
if(stagingSidebar) assert.ok(nav.includes("daniaEnabled?[[leadership?'/management/smartr-ai':'/smartr-ai'"));
else assert.ok(!nav.includes("'/smartr-ai'"),'Dev1 legacy sidebar must not expose ungated SMARTR AI');
assert.ok(app.includes('knowledgeEnabled?<Navigate to="/smartr-ai" replace />'));
assert.ok(app.includes('daniaEnabled?<DANIAWorkspace'));
assert.ok(app.includes('knowledgeEnabled?<Navigate'));
if(stagingSidebar) assert.ok(!nav.includes("'AI-5 Assistant'"));
else assert.ok(nav.includes("'AI-5 Assistant'"),'Dev1 legacy AI-5 access is intentionally retained');
if(stagingSidebar) assert.ok(nav.includes("'SMARTR AI'"));
else assert.ok(!nav.includes("'SMARTR AI'"),'SMARTR AI remains available by gated application route');
assert.ok(integrated.includes('const integrated=allowed&&showKnowledgeTab;'));
assert.ok(integrated.includes("const active=integrated?selected:'chat';"));
assert.ok(integrated.includes('knowledgePanel={integrated&&'));
assert.ok(status.includes('Presentation-only fallback'));
assert.ok(status.includes('No chat, retrieval, history, or AI requests are connected.'));
assert.ok(!status.includes('/api/dania-ai/'));
assert.ok(backend.includes('DANIA routers use independent feature gates'));
assert.ok(backend.includes('app.include_router(dania_router)'));
assert.ok(backend.includes('app.include_router(dania_knowledge_router)'));
assert.ok(backend.includes('dania_enabled()'));
assert.ok(backend.includes('knowledge_enabled()'));

assert.ok(page.includes('/api/dania-ai/chat'));
assert.ok(!page.includes('/api/ai-5/'));
assert.ok(page.includes("#dania-source-"));
assert.ok(app.includes('knowledgeEnabled={knowledgeEnabled}'));
assert.ok(app.includes('<Navigate to="/smartr-ai" replace />'));
assert.ok(integrated.includes('<DANIAAssistant workspace={workspace} documentHandoffRef={documentHandoffRef} activeWorkspace={active}'));
assert.ok(integrated.includes('onAskDania={askDocument}'));
assert.ok(!integrated.includes('Reviewer Login'));
assert.ok(!integrated.includes('DANIAUnifiedResearch'));
assert.ok(!integrated.includes('Unified Intelligence — Auto'));
assert.ok(page.includes('PrivateKnowledgeAnswer'));
assert.ok(!page.includes('DANIA_PUBLIC_QUERY_REQUIRED'));
const privateAnswer=page.slice(page.indexOf('function PrivateKnowledgeAnswer('),page.indexOf('export default function DANIAAssistant'));
assert.ok(privateAnswer.includes('> SMARTR AI</strong>'));
// Private answers retain claim evidence but render deduplicated paragraph-end citations.
assert.ok(privateAnswer.includes('r.presentation_findings??(r.findings||[])'));
assert.ok(privateAnswer.includes('findings.forEach'));
assert.ok(privateAnswer.includes('paragraphs.map'));
assert.ok(privateAnswer.includes('markdownParagraph(p.claims,i===openingIndex)'));
assert.ok(privateAnswer.includes('visible.flatMap(({f})=>(f.evidence||[]).map(e=>e.id))'));
assert.ok(privateAnswer.includes("claimReadingText(visible,structured)"));
assert.ok(privateAnswer.includes("verifiedParagraphs.flatMap(p=>verifiedReadingGroups(p,structured))"));
assert.ok(!privateAnswer.includes('claims.map(markdownClaim)'));
assert.ok(!privateAnswer.includes('p.claims.map(markdownClaim)'));
assert.ok(!privateAnswer.includes('A translation of the following document passages could not be verified'));
assert.ok(privateAnswer.includes('privateLinks={privateLinks}'));
assert.ok(privateAnswer.includes('allowed.has(key)'));
assert.ok(privateAnswer.includes('dania-sources-toggle'));
assert.ok(privateAnswer.includes("sources:'Sources'"));
assert.ok(privateAnswer.includes('{labels.sources}'));
for(const obsolete of ['DANIA AI · Document-based answering','Part A','Part B','No verified synthesis available','No independently supported findings available','Source comparison'])assert.ok(!privateAnswer.includes(obsolete),obsolete);
assert.ok(!page.includes('DANIA_UNIFIED_REQUIRED'));
const knowledge=read('../src/pages/DANIAKnowledgeDepository.jsx');
assert.ok(!knowledge.includes('BAWASLU Knowledge Assistant'));
assert.ok(knowledge.includes('Additional document details (optional)'));
assert.ok(integrated.includes('<DANIAKnowledgeDepository active='));
assert.ok(integrated.includes('GENERAL ASSISTANT (WORLDWIDE)'));
assert.ok(integrated.includes('KNOWLEDGE DEPOSITORY'));
assert.ok(integrated.includes('knowledgeEnabled ? (visited&&<DANIAKnowledgeDepository'));
assert.ok(integrated.includes('Knowledge Depository setup'));
console.log('PASS DANIA feature-gated runtime registration, safe status routes and AI-5 isolation');

assert.ok(!page.includes('data-testid="dania-reviewer-login"'));
assert.ok(knowledge.includes("request('/reviewer/access')"));
assert.ok(knowledge.includes('<DANIAReviewer onClose={closeManagement}/>'));
