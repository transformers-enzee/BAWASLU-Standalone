import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {savedChatsForDisplay} from '../src/lib/daniaSavedChats.js';
const page=readFileSync(new URL('../src/pages/DANIAAssistant.jsx',import.meta.url),'utf8');
const css=readFileSync(new URL('../src/components/dania/workspace.css',import.meta.url),'utf8');
const chats=[{title:'First'},{title:'Second'},{title:'Third'},{title:'Fourth'}];
assert.equal(savedChatsForDisplay(chats).length,3);
assert.equal(savedChatsForDisplay(chats,true).length,4);
assert.deepEqual(savedChatsForDisplay(chats,false,'fourth'),[chats[3]]);
assert.deepEqual(savedChatsForDisplay(chats.slice(0,2),false,'second'),[chats[1]]);
assert.deepEqual(savedChatsForDisplay(chats,true,'no match'),[]);
for(const token of ['dania-history-toggle','dania-history-panel','dania-thread','dania-composer','WelcomeScreen','dania-source-modes','referenceTurnId:refTurn','/api/dania-ai/chat','/api/dania-ai/saved','Retry save','onDraftSave={saveDraft}'])assert.ok(page.includes(token),token);
assert.ok(!page.includes('/api/ai-5/'));
assert.ok(!page.includes('sticky bottom-2'));
assert.ok(css.includes('.dania-workspace .dania-thread'));
const reviewer=readFileSync(new URL('../src/pages/DANIAReviewer.jsx',import.meta.url),'utf8');
const knowledge=readFileSync(new URL('../src/pages/DANIAKnowledgeDepository.jsx',import.meta.url),'utf8');
// Routing is supplied by the reviewer API. All three review spaces must render
// the evidence-backed summary and keep approval a separate human decision.
assert.ok(reviewer.includes('d.review_space===spaceRef.current'));
for(const token of ['Relevant Documents','Pending Review','Irrelevant','assessmentAvailable(d)','original_verified','manual_review_required','Relevance to BAWASLU','Reviewer remarks'])assert.ok(reviewer.includes(token),token);
// Archived documents retain a read-only evidence summary. The summary is not
// an approval action, is never available for restricted versions, and only
// pending documents render category/remarks inputs.
assert.ok(reviewer.includes("screenReady&&d.version_id&&d.classification!=='RESTRICTED'&&<section"));
assert.ok(reviewer.includes("d.approval_status==='PENDING APPROVAL'&&(assessmentAvailable(d)||d.manual_review_required)"));
assert.ok(reviewer.includes('Reference assessment only; recorded reviewer category and decision remain unchanged.'));
assert.ok(reviewer.includes("d.approval_status!=='PENDING APPROVAL')return d.category_label"));
assert.ok(reviewer.includes('No pending decision'));
assert.ok(!reviewer.includes("space==='PENDING'&&d.screening_status"));
assert.ok(reviewer.includes('New category name'));
assert.ok(reviewer.includes('Rejected Documents'));
assert.ok(knowledge.includes('Document category detected'));
assert.ok(reviewer.includes('AI Analysis Completed'));
assert.ok(reviewer.includes('analysisComplete(d)'));
assert.ok(!reviewer.includes('manual_override'));
assert.ok(reviewer.includes('Document Summary'));
assert.ok(!reviewer.includes('AI Document Assessment'));
assert.ok(knowledge.includes('dk-category-display'));
assert.ok(!knowledge.includes('Document Category:'));
assert.ok(knowledge.includes('Automatic document analysis in progress'));
assert.ok(knowledge.includes('Preliminary AI assessment · Reviewer verification required'));
assert.ok(knowledge.includes('Original document requires reviewer verification'));
assert.ok(!knowledge.includes('AI classification pending'));
console.log('PASS DANIA scoped workspace, history search and baseline contracts');

const unified=[{title:'Public',source_types:['WWW']},{title:'Policy analysis',source_types:['PDF'],document_names:['PERATURAN.pdf']},{title:'Combined',source_types:['PDF','WWW']},{title:'Restricted conversation',source_types:[],access_blocked:true}];
assert.deepEqual(savedChatsForDisplay(unified,true,'','DOCUMENTS'),unified.slice(1,3));
assert.deepEqual(savedChatsForDisplay(unified,true,'','MIXED'),[unified[2]]);
assert.deepEqual(savedChatsForDisplay(unified,true,'','GENERAL'),[unified[0]]);
assert.deepEqual(savedChatsForDisplay(unified,false,'peraturan','ALL'),[unified[1]]);

const nonPDF={title:'Workbook',source_types:['DOC','WWW'],document_names:['sheet.xlsx']};
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','DOCUMENTS'),[nonPDF]);
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','MIXED'),[nonPDF]);
