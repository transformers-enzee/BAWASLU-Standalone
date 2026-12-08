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
console.log('PASS DANIA scoped workspace, history search and baseline contracts');

const unified=[{title:'Public',source_types:['WWW']},{title:'Policy analysis',source_types:['PDF'],document_names:['PERATURAN.pdf']},{title:'Combined',source_types:['PDF','WWW']},{title:'Restricted conversation',source_types:[],access_blocked:true}];
assert.deepEqual(savedChatsForDisplay(unified,true,'','DOCUMENTS'),unified.slice(1,3));
assert.deepEqual(savedChatsForDisplay(unified,true,'','MIXED'),[unified[2]]);
assert.deepEqual(savedChatsForDisplay(unified,true,'','GENERAL'),[unified[0]]);
assert.deepEqual(savedChatsForDisplay(unified,false,'peraturan','ALL'),[unified[1]]);

const nonPDF={title:'Workbook',source_types:['DOC','WWW'],document_names:['sheet.xlsx']};
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','DOCUMENTS'),[nonPDF]);
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','MIXED'),[nonPDF]);
