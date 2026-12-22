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
assert.ok(watch.includes('related_lookback_days:relatedDays'),'Related-feed date filtering must be preserved');
assert.ok(!watch.includes('No additional Social Listening API credits'),'Removed collection-credit banner must not return');
assert.ok(watch.includes('candidate_aliases')&&watch.includes('requestAccountFetch'));
console.log('PASS independent Watchlist navigation and consent contract');

// Collection holds must be explained beside the disabled Own Posts action.
assert.ok(watch.includes('function collectionBlock(a)')&&watch.includes('onClick={collectOwnLatest}'));
assert.ok(watch.includes("accounts.length===1&&collectionBlock(accounts[0])"),'Single-account holds remain visible beside collection');
assert.ok(watch.includes('Collection on hold — provider returned posts from different accounts. Administrator investigation required.'));
assert.ok(watch.includes('!!collectionBlock(accounts[0])'),'Held registered accounts cannot be collected');

assert.ok(watch.includes('View source recovery details')&&watch.includes('provider_attribution_hold'),'Provider attribution hold still directs officers to recovery details');

await import('./test-dev1-manual-assessment-controls-v2048.mjs');
