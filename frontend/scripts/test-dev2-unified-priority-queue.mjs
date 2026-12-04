import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../src/components/intel/InboxHumanReview.jsx', import.meta.url), 'utf8');

assert.ok(source.includes("const focus='all';"), 'Human Review always requests the complete eligible queue');
assert.ok(!source.includes('data-testid="gate1-focus-attention"'), 'Separate Needs Attention tab control is removed');
assert.ok(!source.includes('data-testid="gate1-focus-all"'), 'Separate All Information tab control is removed');
assert.ok(source.includes('const attentionCount=loaded.filter(item=>item.requires_human_attention).length;'), 'Attention summary counts flagged loaded records');
assert.ok(source.includes('const noPriorityCount=loaded.length-attentionCount;'), 'No-priority summary counts remaining loaded records');
assert.ok(source.includes('const priority=Number(Boolean(b.requires_human_attention))-Number(Boolean(a.requires_human_attention));'), 'Priority records sort before other loaded records');
assert.ok(source.includes("T('Needs Attention','Perlu Perhatian')"), 'Priority records retain a visible Needs Attention label');
assert.ok(source.includes("T('No Priority Exception','Tidak Ada Pengecualian Prioritas')"), 'Other records retain a visible no-priority label');
console.log('PASS unified priority queue: single queue, priority-first ordering, visible classifications');
