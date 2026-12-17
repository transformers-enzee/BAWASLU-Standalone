import assert from 'node:assert/strict';
import {assignmentLabels,buildAssignmentDraft,formatAssignmentDraft} from '../src/components/intel/candidateAssignmentDraft.mjs';

const source={id:'101',date:'2026-12-14',platform:'facebook',url:'https://example.org/101'};
const report={headline_en:'Election information questions',headline_id:'Pertanyaan informasi pemilu',
 summary_en:'Posts raise questions.',summary_id:'Unggahan mengajukan pertanyaan.',
 supervision_focus_en:'Review source records.',supervision_focus_id:'Periksa sumber.'};
const priority={
 title_en:'Election information clarification',title_id:'Klarifikasi informasi pemilu',
 finding_en:'Conflicting details require verification.',finding_id:'Informasi yang berbeda perlu diverifikasi.',
 action_en:'Compare with official published guidance.',action_id:'Bandingkan dengan pedoman resmi.',
 information_gaps_en:'Original announcements are missing.',information_gaps_id:'Pengumuman asli tidak tersedia.'
};
const scope={period_days:90,jurisdiction:'all',tier:'all',candidate_ids:[3,4,6,7,8,9]};
for(const language of ['en','id']){
 const draft=buildAssignmentDraft([source],priority,report,scope,language);
 const text=formatAssignmentDraft(draft);
 const strings=assignmentLabels(language);
 assert.equal(draft.sources.length,1);
 assert.equal(draft.periodDays,90);
 assert.equal(draft.jurisdiction,'');
 assert.equal(draft.tier,'');
 assert.ok(text.includes(strings.title));
 assert.ok(text.includes(strings.scope));
 assert.ok(text.includes(strings.action));
 assert.ok(text.includes(strings.sources+' (1)'));
 assert.ok(text.includes('https://example.org/101'));
 assert.ok(text.includes('#101'));
 assert.ok(!text.includes('candidate_ids'), 'Never expose raw filter JSON in the assignment');
 assert.ok(!text.includes('"period_days"'), 'Use human-readable reporting scope');
 assert.ok(text.includes(strings.notice), 'Keep explicit officer review boundary');
 const noSources=buildAssignmentDraft([],null,report,{period_days:7,jurisdiction:'Jawa Barat',tier:'provincial'},language);
 const fallback=formatAssignmentDraft(noSources);
 assert.ok(fallback.includes('Jawa Barat'));
 assert.ok(fallback.includes('7 '+strings.days));
 assert.ok(fallback.includes(strings.sources+' (0)'));
}
console.log('Candidate assignment readable format and source integrity PASS');
