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
assert.ok(reviewer.includes("space==='PENDING'&&d.screening_status"));
assert.ok(reviewer.includes('New category name'));
assert.ok(reviewer.includes("['REJECTED','Rejected']"));
assert.ok(reviewer.includes('dk-review-workspace'));
assert.ok(reviewer.includes('Search reviewer documents'));
assert.ok(knowledge.includes('Document category detected'));
assert.ok(reviewer.includes('AI Analysis Completed'));
assert.ok(reviewer.includes('analysisComplete(d)'));
assert.ok(!reviewer.includes('manual_override'));
assert.ok(reviewer.includes('Document Summary'));
assert.ok(!reviewer.includes('AI Document Assessment'));
assert.ok(knowledge.includes('dk-category-display'));
assert.ok(!knowledge.includes('Document Category:'));
assert.ok(knowledge.includes("'DOCUMENT PREPARATION'"));
console.log('PASS DANIA scoped workspace, history search and baseline contracts');

const unified=[{title:'Public',source_types:['WWW']},{title:'Policy analysis',source_types:['PDF'],document_names:['PERATURAN.pdf']},{title:'Combined',source_types:['PDF','WWW']},{title:'Restricted conversation',source_types:[],access_blocked:true}];
assert.deepEqual(savedChatsForDisplay(unified,true,'','DOCUMENTS'),unified.slice(1,3));
assert.deepEqual(savedChatsForDisplay(unified,true,'','MIXED'),[unified[2]]);
assert.deepEqual(savedChatsForDisplay(unified,true,'','GENERAL'),[unified[0]]);
assert.deepEqual(savedChatsForDisplay(unified,false,'peraturan','ALL'),[unified[1]]);

const nonPDF={title:'Workbook',source_types:['DOC','WWW'],document_names:['sheet.xlsx']};
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','DOCUMENTS'),[nonPDF]);
assert.deepEqual(savedChatsForDisplay([nonPDF],true,'','MIXED'),[nonPDF]);

// Formatting-only guard: preserve claim identity, source ownership and order.
const {verifiedReadingGroups,claimReadingText}=await import('../src/lib/daniaAnswerLayout.js');
const prose=(prefix,n)=>prefix+' '+Array(n).fill('detail').join(' ')+'.';
const claim=(group,id,text)=>({group,text,evidence:[{id}]});
const grouped=[
 claim('DOCUMENTS','D1',prose('First priority',50)),
 claim('WEB','W1',prose('Supporting context',50)),
 claim('DOCUMENTS','D2',prose('Second priority',50)),
 claim('WEB','W2',prose('Supporting context',50)),
];
const root={id:1,heading:'Priority',claims:grouped};
const split=verifiedReadingGroups(root,()=>false);
assert.equal(split.length,2);
assert.equal(split[0].heading,'Priority');
assert.equal(split[1].heading,undefined);
assert.deepEqual(split.flatMap(x=>x.claims),grouped);
assert.deepEqual(split.map(x=>x.claims.map(f=>f.evidence[0].id)),[['D1','W1'],['D2','W2']]);
const singleAnchor=[grouped[0],grouped[1],claim('WEB','W3',prose('Additional evidence',60))];
assert.equal(verifiedReadingGroups({...root,claims:singleAnchor},()=>false).length,1);
const laidOut=claimReadingText(singleAnchor.map(f=>({f,prose:f.text})),()=>false);
assert.ok(laidOut.includes('  \n'));
assert.equal(laidOut.replace(/  \n/g,' '),singleAnchor.map(f=>f.text).join(' '));
assert.equal(verifiedReadingGroups(root,()=>true).length,1);
assert.equal(verifiedReadingGroups({...root,claims:grouped.slice(0,2)},()=>false).length,1);
console.log('PASS verified answer reading groups preserve all individual claims and citations');

