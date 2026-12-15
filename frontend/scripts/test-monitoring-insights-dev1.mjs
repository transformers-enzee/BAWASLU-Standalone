import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {compactInsightText} from '../src/lib/compactInsightText.mjs';

const read=(file)=>readFileSync(new URL('../'+file,import.meta.url),'utf8');
const overview=read('src/components/intel/CampaignPanel.jsx');
const card=read('src/components/intel/MonitoringInsightCard.jsx');
const backend=readFileSync(new URL('../../backend/app/monitoring_insights.py',import.meta.url),'utf8');
const router=readFileSync(new URL('../../backend/app/socialcrawl.py',import.meta.url),'utf8');

assert.ok(overview.includes('<MonitoringInsightCard campaignId={selected.id}'),
 'Social Listening overview must display the insights panel');
assert.ok(overview.indexOf('<ProjectDashboardFilters')<overview.indexOf('<MonitoringInsightCard'),
 'Insight panel must follow confirmed dashboard filters');
assert.ok(overview.indexOf('<MonitoringInsightCard')<overview.indexOf('aria-label="Project activity and evidence"'),
 'Briefing must sit near the top, before the statistics banner');
assert.ok(card.includes('campaignInsightStatus')&&card.includes('campaignInsightGenerate'),
 'Status and explicit paid generation must be separate actions');
assert.ok(card.includes("confirm_ai_cost:true"),'Paid requests require explicit confirmation');
assert.ok(card.includes("window.confirm"),'Manual generation must require user acknowledgement');
assert.ok(card.includes("result?.status==='stale'"),'Stale briefing must never be presented as current');
assert.ok(backend.includes("'store': False"),'Provider must not store source samples');
assert.ok(backend.includes("if action == 'campaignInsightStatus'"),'Read-only status branch required');
assert.ok(backend.includes("if payload.get('confirm_ai_cost') is not True"),
 'Backend cost confirmation must be enforced');
assert.ok(backend.includes("'source_sample_count'")&&backend.includes("'source_coverage_note'"),
 'Source sample and its limitations must be explicit');
assert.ok(router.includes("'campaignInsightStatus','campaignInsightGenerate'"),
 'Both actions must be reachable through authenticated Social Listening routing');
assert.ok(card.includes('compactInsightText(brief?.executive_insight)'),
 'Previously saved briefings must render complete sentences without additional AI calls');
assert.ok(card.includes("findings.text")===false,'No invalid findings reference');
assert.ok(card.includes(".filter(finding=>finding.text).slice(0,2)"),
 'The UI must display at most two complete, evidence-supported observations');
assert.ok(!card.includes('brief.what_changed')&&!card.includes('brief.suggested_examinations')&&!card.includes('brief.limitations'),
 'The previous oversized report sections must not render');
assert.ok(!backend.includes("'sentiment_counts':")&&!backend.includes("'theme_counts':"),
 'Input must not use sentiment assessments or topic classification totals');
assert.ok(backend.includes("EXACTLY 2 non-overlapping")&&backend.includes("complete_sentence"),
 'New briefings must provide two concise, complete observations');
assert.ok(!card.includes("if(data.status==='ready')setExpanded(true)"),
 'A previously saved result must never automatically expand');
assert.ok(card.includes("data-testid=\"view-previous-monitoring-insight\""),
 'Viewing a saved result must be an explicit separate action');
assert.ok(card.includes("onClick={()=>generate(Boolean(brief))}"),
 'A paid regeneration must be explicitly initiated by clicking Generate');
const old='The chart showed activity shifting between platforms. However, one network accounted for the majority of posts and engagement.';
assert.equal(compactInsightText(old),'The chart showed activity shifting between platforms.');
assert.equal(compactInsightText('This older unfinished phrase…'),'');
assert.equal(compactInsightText(''), '');
assert.equal(compactInsightText('A complete and concise statement.'),'A complete and concise statement.');
console.log('PASS Dev1 AI insight: manual generation, hidden previous brief, complete sentences, two findings');
