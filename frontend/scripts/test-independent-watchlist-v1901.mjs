import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const read=p=>readFileSync(new URL('../'+p,import.meta.url),'utf8');
const home=read('src/components/intel/CampaignPanel.jsx'), tabs=read('src/components/intel/MonitoringTabs.jsx'), watch=read('src/pages/Watchlist.jsx');
assert.ok(tabs.includes("'Projects','/social-listening'")&&tabs.includes("'Watchlist','/watchlist'"));
assert.ok(!home.includes('aria-label="Collection methods"'));
assert.ok(home.includes('project-creation-search-modes'));
assert.ok(watch.includes('independentWatchlistFeed'));
assert.ok(watch.includes("'Own Posts','Related Posts'"));
assert.ok(!watch.includes('campaign_id:String'));
assert.doesNotMatch(watch,/previewWatchlistRelatedSearch|runWatchlistRelatedSearch|watchlistRelatedSchedule/);
assert.ok(watch.includes('related_lookback_days:relatedDays')&&watch.includes('No additional Social Listening API credits'));
assert.ok(watch.includes('candidate_aliases')&&watch.includes('requestAccountFetch'));
console.log('PASS independent Watchlist navigation and consent contract');

// Collection holds must be explained beside the disabled Own Posts action.
assert.ok(watch.includes('data-testid={\'own-account-collection-\'+a.id}')&&watch.includes('const blocked=collectionBlock(a)'));
assert.ok(watch.includes('Collection on hold — provider returned posts from different accounts. Administrator investigation required.'));
assert.ok(watch.includes('disabled={!!blocked}'));

assert.ok(watch.includes('role="status">{blocked}')&&watch.includes('provider_attribution_hold'));

await import('./test-dev1-manual-assessment-controls-v2048.mjs');
