import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../src/components/intel/'+p,import.meta.url),'utf8');
const o=read('Gate1OfficerValuesV1880.jsx'),i=read('InboxHumanReview.jsx'),f=read('Gate1FullWorkbench.jsx');
for(const s of ['explanation.trim().length>=10','const reason=needsBasis?baseText:auditReason(key)','gate1-officer-justification','snapshotMismatch','gate1-snapshot-mismatch','Preliminary signal','not a standardized issue category','gate1-raw-original','gate1-label-audit-history','Independent review required','x.previous_value','x.model_version===\'QA_AUDIT_ONLY\''])assert.ok(o.includes(s),s);
assert.ok(i.includes('labelHistory={history} historyBusy={historyBusy} onLoadHistory={openHistory}'));
assert.ok(f.includes('(!needsJustification||note.trim().length>=10)'));
assert.ok(o.includes('expected_source_digest:detail.source_integrity_digest'));
console.log('PASS correction quality: 15 source wiring assertions (not browser tests)');
