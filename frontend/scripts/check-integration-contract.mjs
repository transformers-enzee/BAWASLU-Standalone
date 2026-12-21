import fs from 'node:fs';
import assert from 'node:assert/strict';

const read = p => fs.readFileSync(new URL('../'+p, import.meta.url), 'utf8');
const smart=read('public/ui-freeze/smart-radar-v6_2.html');
const watch=read('public/ui-freeze/watchlist-v2_2.html');
const smartBridge=read('public/ui-freeze/smart-radar-live.js');
const watchBridge=read('public/ui-freeze/watchlist-live.js');
const radarRoute=read('src/pages/SmartRadar.jsx');
const watchRoute=read('src/pages/Watchlist.jsx');
const navigation=read('src/components/intel/AccessNavigation.jsx');
const social=read('src/pages/SocialListening.jsx');
const campaign=read('src/components/intel/CampaignPanel.jsx');
const themeEngine=read('../backend/app/topic_themes.py');
const captured=read('src/components/intel/CapturedPostList.jsx');
const campaignsApi=read('../backend/app/campaigns.py');
const socialcrawl=read('../backend/app/socialcrawl.py');
const registry=read('../backend/app/registry.py');
const inbox=read('src/pages/Inbox.jsx');
const assistant=read('src/pages/IntelligenceAssistant.jsx');
const refs=read('src/components/intel/AssistantRecords.jsx');

for(const [name,html] of [['Smart Radar',smart],['Watchlist',watch]]){
  assert.match(html,/linear-gradient/,name+' original gradient');
  assert.match(html,/\/ui-freeze\/.+-live\.js/,name+' live adapter');
}
for(const marker of ['informationPlayers','actionPlayers','reviewedPlayers','deskOpen']){
 assert.ok(smart.includes(marker),'Smart Radar prototype lacks '+marker);
}
for(const marker of ['addCandidate','sentimentPie','stopTrack','candidateSearch','tabbody']){
 assert.ok(watch.includes(marker),'Watchlist prototype lacks '+marker);
}
assert.match(radarRoute,/CommandCentreLanding/,'Command Centre must open the supplied HTML-derived mosaic');
assert.doesNotMatch(radarRoute,/briefing-no-print flex gap-2/,'Remove redundant internal Command Centre tabs');
const legacyRadar=read('src/pages/SmartRadarLegacy.jsx');
assert.match(legacyRadar,/smart-radar-v6_2\.html/,'Keep approved V6.2 accessible as legacy deep link');
assert.doesNotMatch(watchRoute,/<MonitoringTabs /,'Candidate Listening must not duplicate the sidebar switcher');
assert.match(navigation,/\['\/social-listening'/,'Social Listening remains in the permissioned sidebar');
assert.match(navigation,/\['\/watchlist'/,'Candidate Listening remains in the permissioned sidebar');
assert.match(watchRoute,/data-testid="candidate-listening-directory-heading"/,'Candidate directory retains its compact real-data header');
assert.match(watchRoute,/independentWatchlistFeed/);
assert.doesNotMatch(watchRoute,/previewWatchlistRelatedSearch|runWatchlistRelatedSearch|watchlistRelatedSchedule/,'Watchlist must never initiate independent related-post collection');
assert.match(watchRoute,/related_lookback_days:relatedDays/);
assert.match(watchRoute,/independentWatchlistFeed/,'Related mentions must come from existing saved Watchlist feed, not a new provider crawl');
assert.match(watchRoute,/requestAccountFetch/);
assert.match(watchRoute,/feed\?\.key===feedKey\?feed\.data:null/);
assert.match(watchRoute,/p\.relation!==requestedRelation/,
  'Reject mixed own-account and third-party feed responses');
assert.doesNotMatch(watchRoute,/campaign_id:String/);
assert.match(social,/CampaignPanel/);
assert.doesNotMatch(social,/Discover sources|Review queue|Saved searches/);
assert.match(campaign,/watchlist-v2_2\.html\?campaign_id/);
assert.doesNotMatch(campaign,/Candidates mentioned in saved posts · suggestions/,
  'Campaign recommendations should be inside the Add Candidate popup');
assert.match(watch,/id="aiCandidateSuggestions"/);
assert.match(watchBridge,/campaignCandidateSuggestions/);
assert.match(watchBridge,/possibleNameVariant/);
assert.match(watchBridge,/data-track-suggestion/);
assert.match(campaign,/\['posts','Collected Posts'\]/);
assert.match(campaign,/window\.__BAWASLU_DEMO_REPLICA__\?\[\['watchlist','Candidate Tracking'\]\]/);
assert.match(campaign,/window\.__BAWASLU_DEMO_REPLICA__&&campaignSection==='watchlist'&&<iframe/);
assert.match(campaign,/Candidate tracking has moved to the independent/);
assert.match(campaign,/<Link to="\/watchlist"/);
assert.ok(!campaign.includes('<MonitoringTabs ')&&campaign.includes('data-testid="social-listening-directory-heading"'),'Project directory uses one sidebar navigation and a compact heading');
assert.ok(campaign.includes("selected.candidate_project?(selected.candidate_project.watchlist_id?"),'Linked candidate monitoring still opens its Watchlist profile');
assert.match(campaign,/generalCampaigns=campaigns\.filter\(c=>!c\.candidate_project\)/);
assert.match(watchRoute,/tab==='Related Posts'&&<div className="v18-watchlist-lower-section"><CandidateProjectPanel/,'Candidate Listening remains accessible below saved posts');
assert.match(campaign,/campaignSection==='posts'&&<CapturedPostList/);
assert.match(campaign,/campaignSection==='overview'&&dashboard&&<section aria-label="Project monitoring dashboard"/);
assert.match(captured,/action:'campaignCapturedPosts'/);
assert.match(captured,/page_size:100,search:JSON\.parse\(queryKey\),cursor/);
assert.match(captured,/server_filtered!==true/);
assert.match(captured,/Next page/);
assert.doesNotMatch(captured,/while\(active\)/,'Never load the entire project corpus into the browser');
assert.doesNotMatch(captured,/Demo citizen|Demo institutional|Export|Find post by ID/);
assert.match(captured,/onAnalyze&&state!==/,'Collected-post analysis is available only when a handler is supplied');
assert.match(captured,/onAnalyze\(post\)/,'Collected-post analysis must invoke its supplied handler');
assert.match(campaignsApi,/if action=='campaignCapturedPosts':/);
assert.match(socialcrawl,/campaignCapturedPosts/,'The authenticated dispatcher must allow captured feed reads');
const trendPosition=campaign.indexOf('aria-label="Project trend by platform"');
const classificationPosition=campaign.indexOf('<ProjectClassificationSummary');
const capturedPosition=campaign.indexOf('aria-label="Captured posts"',trendPosition);
const recentPosition=campaign.indexOf('aria-label="Recent collected posts"');
assert.ok(trendPosition>=0 && trendPosition<classificationPosition &&
  classificationPosition<capturedPosition && capturedPosition<recentPosition,
  'Officer V18: trend, classification, retained captured-post tools, then real recent evidence');
assert.doesNotMatch(campaign,/<TopicThemes data=\{dashboard\.topics_and_themes\}/,
  'Officer V18 removes Topics & Themes from the active project dashboard');
assert.match(campaign,/SourceThumbnail url=\{item\.thumbnail_url\}/,
  'Recent sources must render stored thumbnails, not sample artwork');
const classificationComponent=read('src/components/intel/ProjectClassificationSummary.jsx');
const classificationService=read('../backend/app/project_classification_v18.py');
assert.match(campaign,/<ProjectClassificationSummary/,'Officer V18 must mount the current dual relevance classification');
assert.match(classificationComponent,/campaignClassificationSummary/,'Classification loads current saved dimension counts');
assert.match(socialcrawl,/campaignClassificationSummary/,'Authenticated dispatcher must route read-only classification');
assert.match(classificationService,/ProjectRelevanceInspection/,'Current project assessment receipts must be validated');
assert.match(classificationService,/classification_bucket/,'Both and exclusive categories require two definitive dimensions');
assert.doesNotMatch(campaign,/dashboard\.topics_and_themes/,'Old topics must not be passed off as dual relevance categories');
assert.match(themeEngine,/latest_saved_categories/,
  'Existing topic annotation history remains available without visible Topics & Themes');
assert.match(registry,/CampaignEvidence\.campaign_id==scoped_campaign\.id/);
assert.match(watchBridge,/campaign_id/);
assert.match(watchBridge,/watchlistCapturedFeed/,'Candidate Watchlist must use its saved campaign captured-post feed');
assert.doesNotMatch(watchBridge,/campaignEvidence|actorPicture|scopedMentions|mapEarned/,
  'Campaign Watchlist cannot silently fetch unrelated secondary earned-media data');
assert.match(watchBridge,/candidate\.posts=\(await collectedPosts\(id\)\)\.map\(mapCaptured\)/,
  'Both kinds of Watchlist posts are derived from the one saved campaign feed');
assert.match(watchBridge,/candidate\.findings=candidate\.posts\.filter/,'Only saved potential-violation assessment flags appear on the profile');
assert.match(campaign,/capturedSourceFilter/,'Captured evidence needs real source-type filtering');
assert.match(captured,/campaignCapturedPosts/,'Captured evidence search uses the scoped server feed');
assert.match(captured,/Search captured posts/);
assert.match(captured,/v18-filter-popup/,'Advanced filters remain accessible through the V18 popover');
assert.match(campaign,/window\.__BAWASLU_DEMO_REPLICA__\?\['watchlist','posts'\]:\['posts'\]/,'Live project deep links preserve selected project posts; legacy watchlist remains demo-only');
assert.match(smartBridge,/\/api\/smart-radar\/dashboard/);
assert.match(smartBridge,/\/api\/smart-radar\/finding/);
assert.match(smartBridge,/\/api\/smart-radar\/decision/);
assert.match(smartBridge,/regional access only/);
assert.match(smartBridge,/Source-scope restricted/);
assert.doesNotMatch(smartBridge,/Pilot records require verified jurisdiction before regional access/);
assert.doesNotMatch(smartBridge,/commandCenter/);
assert.match(smartBridge,/canonical_source_id/);
assert.match(smartBridge,/model\.posts = \(finding\.posts\|\|\[\]\)\.map/,
  'Source lineage is retained on loaded Inbox evidence rather than a retired renderer');
assert.match(smartBridge,/sentiment_counts/);
assert.match(smartBridge,/sentimentCounts=addCounts/,'Sentiment chart must use Inbox annotations');
assert.match(smartBridge,/watchlist_profiles/,'Priority Watchlist must show authorized registered candidates');
assert.match(smartBridge,/geo_signal_counts/,'Geographic signals must reuse saved Inbox evidence');
assert.match(smartBridge,/verified_incident_counts/,'Unverified mentions must be separate from officer-confirmed incidents');
assert.match(smartBridge,/insightMatchesPost/,'Insight drill-down must filter original source evidence');
assert.match(smart,/insightMatchesPost/,'Frozen UI drill-down must use the live source filter');
assert.match(smartBridge,/SAVED_INBOX_SOURCE_OF_TRUTH/);
assert.match(watchBridge,/watchlistCapturedFeed/);
assert.match(watchBridge,/updateWatchlist/);
assert.match(campaign,/Open original source/);
assert.match(campaign,/Analyze with AI/);
assert.match(inbox,/Original source provenance/);
assert.doesNotMatch(inbox,/Five intelligence player screening snapshot|Five Intelligence Players · saved evidence screening/,'Five Intelligence Players belong in Command Centre, not Inbox');
assert.match(inbox,/Processing and QA diagnostics/);
assert.match(inbox,/safeOriginalUrl/);
assert.ok(!inbox.includes('synthetic-demo'),'Synthetic Inbox fixture must not ship');
assert.match(assistant,/\/api\/assistant-history/);
assert.match(assistant,/Saved conversations/);
assert.match(refs,/t\('original_source'\)/,'Original source link uses the localized source-label key');
assert.ok(!smart.includes("const seed=[{"),'Fictional Smart Radar seed must not ship');
assert.ok(!watch.includes('const C=[{"id"'),'Fictional Watchlist candidate seed must not ship');
assert.match(campaign,/AssessmentPilotPreview/);
assert.match(campaign,/campaignEvidenceById/);
const integrationConsole=read('src/pages/IntegrationReadiness.jsx');
const app=read('src/App.jsx');
const admin=read('src/pages/Administration.jsx');
assert.match(app,/administration\/integration/);
assert.match(app,/<AccessGate permission="administration"/);
assert.match(admin,/Open integration console/);
assert.match(integrationConsole,/source-id-backfill\/preview/);
assert.match(integrationConsole,/source-id-backfill\/apply/);
assert.match(integrationConsole,/expected_missing:preview\.eligible_missing_ids/);
assert.match(integrationConsole,/provenance-review-queue/);
assert.match(integrationConsole,/bawaslu_access_token/);
assert.match(integrationConsole,/!confirm\|\|busy/);
console.log('PASS: frozen UI, integration, and row-level provenance warning contracts');
