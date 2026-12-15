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
assert.ok(card.includes('compactInsightText(brief.executive_insight,25,195)'),
 'Saved briefings must display a short takeaway without making a new model request');
assert.ok(card.includes('brief.findings.slice(0,3)'), 'At most three findings may appear');
assert.ok(!card.includes('brief.what_changed')&&!card.includes('brief.suggested_examinations')&&!card.includes('brief.limitations'),
 'The previously oversized report sections must not render');
assert.ok(!backend.includes("'sentiment_counts':")&&!backend.includes("'theme_counts':"),
 'AI input must not use sentiment assessments or categorized topic summaries');
assert.ok(backend.includes('explanation MAX 20 words'), 'New briefings should be concise by design');
const verbose='Monitoring conversations increased during the latter part of the period and spread across platforms while several individual posts drew disproportionate attention and generated additional engagement.';
assert.ok(compactInsightText(verbose,12,90).split(' ').length<=12);
assert.ok(compactInsightText(verbose,12,90).length<=91);
assert.equal(compactInsightText('',25,190),'');
console.log('PASS Dev1 on-demand AI monitoring insights: scope, explicit cost, saved briefing, stale warning, verified placement');
