import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {platformTrendAtDate,platformTrendFromTooltip,nearestTrendPoint,nearestTrendDate} from '../src/lib/platformTrendValues.mjs';

const rows=[
 {date:'2026-11-08',x__posts:2,facebook__posts:1,x__engagement:20},
 {date:'2026-12-09',x__posts:31,facebook__posts:0,x__engagement:450},
 {date:'2026-12-10',x__posts:9,facebook__posts:4,x__engagement:125},
];
const channels={x:1,facebook:1};
assert.deepEqual(platformTrendAtDate(rows,'2026-11-08',channels,'posts')?.values.map(x=>x.value),[2,1]);
assert.deepEqual(platformTrendAtDate(rows,'2026-12-09',channels,'posts')?.values.map(x=>x.value),[31,0]);
assert.deepEqual(platformTrendAtDate(rows,'2026-12-10',channels,'posts')?.values.map(x=>x.value),[9,4]);
assert.equal(platformTrendAtDate(rows,'2026-12-09',channels,'engagement').values[0].value,450);
assert.equal(platformTrendAtDate(rows,'2026-12-11',channels,'posts'),null);

// A stale Recharts activeLabel must not override the actual hovered payload.
const hovered={active:true,label:'2026-11-08',payload:[{payload:rows[1]}]};
assert.equal(platformTrendFromTooltip(rows,hovered,channels,'posts')?.date,'2026-12-09');
assert.deepEqual(platformTrendFromTooltip(rows,hovered,channels,'posts')?.values.map(v=>v.value),[31,0]);
assert.equal(platformTrendFromTooltip(rows,{active:false,label:'2026-11-08',payload:[{payload:rows[1]}]},channels,'posts'),null);
assert.equal(platformTrendFromTooltip(rows,{active:true,label:'2026-12-10',payload:[]},channels,'posts')?.date,'2026-12-10');

// Move from Dec 12 to Dec 13, back to Dec 11: each pointer resolves anew.
const dots=[{index:0,x:100},{index:1,x:125},{index:2,x:150}];
assert.equal(nearestTrendPoint(dots,126,3),1);
assert.equal(nearestTrendPoint(dots,149,3),2);
assert.equal(nearestTrendPoint(dots,102,3),0);
assert.equal(nearestTrendPoint(dots,124,3),1);
assert.equal(nearestTrendPoint([],124,3),null);
assert.equal(nearestTrendPoint(dots,NaN,3),null);
const sparseDots=[
 {date:'2026-12-11',x:100},{date:'2026-12-13',x:150},
 {date:'2026-12-11',x:100},{date:'2026-12-12',x:125},{date:'2026-12-13',x:150},
];
for(const [x,date] of [[100,'2026-12-11'],[125,'2026-12-12'],[150,'2026-12-13'],[124,'2026-12-12'],[105,'2026-12-11']]){
 assert.equal(nearestTrendDate(sparseDots,x)?.date,date);
}
assert.equal(nearestTrendDate(sparseDots,180),null);
assert.equal(nearestTrendDate([],125),null);
assert.equal(nearestTrendDate(sparseDots,NaN),null);

const read=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
const captured=read('src/components/intel/CapturedPostList.jsx');
const campaign=read('src/components/intel/CampaignPanel.jsx');
const watch=read('src/pages/Watchlist.jsx');
const search=read('../backend/app/saved_post_search.py');
const watchBackend=read('../backend/app/watchlist_independent.py');
const facets=read('../backend/app/saved_post_facets.py');
const chart=read('src/components/intel/ConversationPlatformTrend.jsx');
assert.match(captured,/\[sort,setSort\]=useState\('engagement'\)/);
assert.match(captured,/include_facets:true,include_central_relevance:true/);
assert.match(captured,/facetScopeKey/);
assert.match(captured,/contextual-post-facet/);
assert.match(campaign,/Created \{projectCreationDate\(c\.created_at\)\}/);
assert.match(campaign,/ConversationPlatformTrend/);
assert.match(chart,/onMouseMove=\{track\}/);
assert.match(chart,/nearestTrendDate/);
assert.match(chart,/data-trend-date/);
assert.match(chart,/pointer-events-none/);
assert.match(chart,/style=\{\{left:hover.left,top:hover.top,right:'auto'\}\}/);
assert.match(chart,/isAnimationActive=\{false\}/);
assert.match(watch,/\[feedSort,setFeedSort\]=useState\('ENGAGEMENT'\)/);
assert.match(watch,/sort:feedSort\.toLowerCase\(\)/);
assert.match(watchBackend,/filtered\.sort\(key=lambda g:/);
assert.match(search,/accumulate_contextual/);
assert.match(facets,/def unmatched_fields\(/);
assert.match(captured,/if\(booleanSearch\.error\)\{setLoading\(false\);setFacetBusy\(false\);return\}/);
assert.match(captured,/loading=\{facetBusy\|\|\(!facetReady&&!booleanSearch\.error&&!facetError\)\}/);
assert.match(captured,/Matching post counts unavailable/);
assert.match(captured,/:error\?null:<p className="v18-collected-empty"/);
console.log('PASS Dev1 top-engagement, contextual facets, live position-driven tooltip and error states');
