import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const panel=read('src/components/intel/CollectionProgressPanel.jsx');
const view=read('src/components/intel/CollectionProgressView.jsx');
const accountPanel=read('src/components/intel/WatchlistAccountProgress.jsx');
const bulk=read('src/components/intel/WatchlistBulkCollectDialog.jsx');
const watch=read('src/pages/Watchlist.jsx');
const dialog=read('src/components/intel/AssessmentProgressDialog.jsx');
const dashboard=read('src/components/intel/CampaignPanel.jsx');
const status=readFileSync(new URL('../../backend/app/activation_assessment.py',import.meta.url),'utf8');
const worker=readFileSync(new URL('../../backend/app/prism_full_export.py',import.meta.url),'utf8');
const sampler=readFileSync(new URL('../../backend/app/raw_insight_sampling.py',import.meta.url),'utf8');
const insight=readFileSync(new URL('../../backend/app/monitoring_insights.py',import.meta.url),'utf8');

assert.ok(dialog.includes('<CollectionProgressPanel run={run}'), 'Collecting modal must render live checkpoint panel');
assert.ok(panel.includes('data-progress-phase={phase}')&&panel.includes('collection-exported-rows'),
 'UI must show durable stage and exported-row counts');
assert.ok(view.includes('terminal&&metrics.length>0')&&!panel.includes('collection-committed-pages'),
 'Outcome counts are visible only on terminal progress; export page diagnostics stay out of the officer UI');
assert.ok(panel.includes('<CollectionProgressView')&&accountPanel.includes('<CollectionProgressView')&&
 bulk.includes('<WatchlistAccountProgress')&&watch.includes('<WatchlistAccountProgress'),
 'Listening and both channel collection flows must share the same progress presentation');
assert.ok(!panel.includes('Search stopped at credit limit')&&panel.includes('Available results saved within the configured collection limit'),
 'Credit-limited outcomes must retain a concise coverage qualifier without the warning banner');
assert.ok(panel.includes('collection-reuse-status')&&panel.includes('collection-partial-status')&&
 view.includes('collection-terminal-no-meter')&&panel.includes('delivered_export_complete'),
 'Cached and partial runs must show their actual origin, credit limit and verified export coverage');
assert.ok(dashboard.includes("outcome.source_mode==='PROVIDER_CACHED'")&&
 dashboard.includes("outcome.partial_reason==='CREDIT_LIMIT'"),
 'Final notification must distinguish saved provider reuse from a new charged crawl');
assert.ok(panel.includes("verified_percentage_scope==='EXPORTED_PROVIDER_ROWS'"),
 'Numerical percent must only be displayed for verified export delivery');
assert.ok(!panel.includes('Math.random')&&panel.includes('setInterval(()=>setClock(Date.now()),1000)')&&
 panel.includes("const isProviderStage=phase==='PROVIDER_RUNNING'"),
 'Only checkpoint freshness may tick locally; counts must come from verified provider data');
assert.ok(panel.includes('provider.searches_completed')&&panel.includes('provider.searches_planned')&&
 panel.includes('collection-provider-operations'),
 'Upstream-search progress must be measured from provider checkpoints, not animated guesses');
assert.ok(status.includes("'collection_progress': collection_state"),
 'Status response must expose the persisted collection state');
assert.ok(worker.includes("update_collection_progress("),
 'Export worker must commit stage checkpoints');
assert.ok(dashboard.includes("campaignDiscoverStatus")&&dashboard.includes('setTimeout(poll,quietPolls>=3?4000:1800)'),
 'Live collection status must poll the existing authenticated read-only endpoint');
assert.ok(dashboard.includes('candidateCollectionMode={Boolean(candidateCollection)}'),
 'Candidate Listening and Social Listening must render the same progress dialog');
assert.ok(dashboard.includes('data-testid="candidate-listening-inline-progress"')&&
 dashboard.includes('data-testid="social-listening-inline-progress"'),
 'Both workspaces must retain visible progress after minimizing the popup');
assert.equal(dashboard.split('<CollectionProgressPanel run={shownDiscoverRun}').length-1,2,
 'Both inline progress views must directly reuse the single shared final-or-live checkpoint component');
assert.ok(dashboard.includes('setSettledDiscoverRun(finalRun)')&&
 dashboard.includes('run={shownDiscoverRun}')&&
 dashboard.includes('setSettledDiscoverRun(null)'),
 'Both listening modules must show one immutable terminal receipt without mixed stale counters');
assert.ok(dashboard.trimEnd().endsWith('{collectionDialog}\n </section>\n}'),
 'The Social Listening modal must be mounted outside the project directory/detail split so View live progress works after navigation');
assert.ok(dashboard.includes('setCollectionDialogOpen(false)')&&
 dashboard.includes("window.localStorage.getItem('bawaslu-active-discover-run')"),
 'Dismissed popup and navigation must not discard a running collection');

assert.ok(sampler.includes('RawInsightSampler')&&insight.includes("dashboard.get('insight_raw_samples')"),
 'New AI insights must use sampled raw evidence from the filter-scoped dashboard');
console.log('PASS Dev1 Social Listening raw insight sampling and truthful collection progress contract');
