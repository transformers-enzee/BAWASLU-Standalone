import assert from 'node:assert/strict';
import fs from 'node:fs';

const read = path => fs.readFileSync(new URL('../'+path,import.meta.url),'utf8');
const campaign=read('src/components/intel/CampaignPanel.jsx');
const watch=read('src/pages/Watchlist.jsx');
const navigation=read('src/components/intel/AccessNavigation.jsx');
const style=read('src/components/intel/officer-v18.css');
const capturedPosts=read('src/components/intel/CapturedPostList.jsx');
const api=read('../backend/app/campaigns.py');
const classification=read('src/components/intel/ProjectClassificationSummary.jsx');
const classificationService=read('../backend/app/project_classification_v18.py');

assert.ok(!campaign.includes('<MonitoringTabs ')&&!watch.includes('<MonitoringTabs '),'Monitoring switches are provided once by the sidebar');
assert.ok(navigation.includes("['/social-listening'")&&navigation.includes("['/watchlist'"),'Both listening pages remain accessible from sidebar');
assert.match(campaign,/v18-project-shelf/,'Real monitoring projects use Officer V18 directory');
assert.match(campaign,/v18-project-shelf-list/,'Project directory preserves list view');
assert.match(campaign,/data-testid="social-listening-directory-heading"/,'Project directory begins with a concise heading');
assert.match(campaign,/data-campaign-summary="Monitoring projects"/,'Red hero displays live project count');
assert.match(campaign,/data-campaign-summary="Project-linked source posts"/,'Red hero displays saved-post count');
assert.doesNotMatch(campaign,/data-campaign-summary="Configured source platforms"/,'Avoid a third hero metric');
assert.match(campaign,/monitoring-hero rounded-2xl bg-gradient-to-r from-\[#801b24\] to-\[#a52a2f\]/,'Use the exact BAWASLU Intelligence hero gradient');
assert.doesNotMatch(campaign,/Your monitoring workspace/,'Remove redundant large project intro');
assert.match(watch,/data-testid="candidate-listening-page-heading"/,'Candidate Listening has its own concise page header');
assert.match(watch,/data-testid="watchlist-candidate-total"/,'Candidate count comes from registered profiles');
assert.match(watch,/data-testid="watchlist-public-account-total"/,'Public account count comes from registered candidate sources');
assert.match(watch,/monitoring-hero rounded-2xl bg-gradient-to-r from-\[#801b24\] to-\[#a52a2f\]/,'Candidate Listening matches the institutional intelligence hero');
assert.doesNotMatch(watch,/v18-watch-intro/,'Remove redundant large candidate intro');
assert.match(campaign,/visible\.map\(c=>/,'Directory must render backend projects');
assert.match(campaign,/projectSearchSummary\(c\)/,'Preserve saved Boolean or keyword search');
assert.match(campaign,/campaignDiscoverStart|launchDiscover/,'Keep the existing paid collection flow');
assert.match(campaign,/recoverCollection/,'Keep collection recovery');
assert.match(campaign,/campaignManualRun|campaignCostPreview/,'Keep manual collection and cost preview');
assert.match(campaign,/campaignSection==='posts'&&<CapturedPostList/,'Real captured-post feed remains');
assert.match(campaign,/v18-recent-section/,'Recent posts are visible on the overview');
assert.match(campaign,/SourceThumbnail url=\{item\.thumbnail_url\}/,'Use stored evidence thumbnails');
assert.match(campaign,/ProjectClassificationSummary/,'Project chart must use current dual relevance assessments');
assert.match(classification,/campaignClassificationSummary/,'Classification reads the saved dual-assessment summary');
assert.match(api,/if action=='campaignClassificationSummary'/,'Classification endpoint must remain authenticated');
assert.match(classificationService,/classification_bucket/,'Classification must require explicit Electoral and BAWASLU dimensions');
assert.match(classificationService,/ProjectRelevanceInspection/,'Classification must validate current same-actor saved assessments');
assert.doesNotMatch(campaign,/dashboard\.topics_and_themes/,'Do not present legacy topics as dual relevance classification');
assert.doesNotMatch(campaign,/<TopicThemes data=\{dashboard\.topics_and_themes\}/,'Retire visible Topics & Themes chart');
assert.match(watch,/v18-people-shelf/,'Watchlist uses portrait directory');
assert.match(watch,/v18-people-list/,'Watchlist supports list view');
assert.match(watch,/candidate_aliases\|\|\[\]/,'Aliases must come from the registry');
assert.match(watch,/directoryProvince/,'Province filter available');
assert.match(watch,/independentWatchlistFeed/,'Preserve scoped candidate feed');
assert.match(watch,/requestedRelation==='OWN_POST'/,'Separate own-account and related posts');
assert.match(watch,/requestAccountFetch/,'Keep official account collection');
assert.match(watch,/v18-profile-dossier/,'Candidate profile matches V18 dossier');
assert.doesNotMatch(watch,/SavedCandidateCounts|WorkspaceImage/,'Directory must not add expensive reads or new image APIs');
assert.match(watch,/Registered|registered public/,'Directory uses real account data');
assert.match(style,/prefers-reduced-motion/,'Respect reduced motion');
assert.match(style,/max-width:760px/,'Responsive layout maintained');
assert.match(api,/if action=='campaignCapturedPosts':/,'Real captured-post API remains available');
console.log('PASS: Officer V18 React layout, real data and operational parity guards');

assert.match(campaign,/v18-project-keyword-panel/,'Project keywords must be visible without expanding the search configuration');
assert.match(campaign,/'settings','Project Settings'/,'Project Settings needs its own project tab');
assert.match(campaign,/data-testid="project-settings-panel"/,'Project Settings tab requires the saved project edit controls');
assert.match(style,/\.v18-analytics>section\.v18-overview-banner/,'Hero must override the generic white overview section rule');

assert.match(watch,/directoryTotals\[String\(p.id\)\]/,'Candidate directory must show saved own-post and related-post totals');
assert.match(watch,/page_size:1,relation:'ALL'/,'Candidate counts come from existing read-only feed');
assert.match(watch,/WatchlistPlatformBadge/,'Watchlist must render real registered-platform logo badges');

assert.match(watch,/WatchlistOverview/,'Candidate overview must render the full V18 dashboard');
assert.match(watch,/pageSize=tab==='Overview'\?50:20/,'Overview must use the existing bounded saved-evidence page');

assert.match(campaign,/v18-keyword-toggle/,'Project keywords must expand and collapse');
assert.match(campaign,/v18-settings-simple-list/,'Project settings must follow the prototype full-width row layout');
assert.match(capturedPosts,/v18-prototype-toolbar/,'Collected Posts must have the clean prototype toolbar');
assert.match(capturedPosts,/v18-filter-popup/,'Advanced post filters must live in a popover');
assert.match(capturedPosts,/v18-prototype-view-toggle/,'List and Gallery must share the result toolbar');
assert.match(capturedPosts,/v18-post-view-details/,'Saved post details must stay accessible');

assert.match(watch,/v18-watchlist-post-footer/,'Watchlist cards must place a visible View details action under the excerpt');
assert.match(watch,/setSelectedPostId\(String\(p\.id\)\)/,'Post-specific drawer must open on demand');
assert.match(watch,/<PostDetailsDrawer open=\{true\}/,'Watchlist assessment should be in the detail drawer');
assert.match(watch,/v18-post-drawer-assessment/,'Saved assessment details must remain accessible after opening the drawer');

assert.match(campaign,/v18-project-tabs-spaced/,'Project tabs must have deliberate spacing before the active panel');
assert.match(campaign,/v18-project-overview-title/,'Monitoring overview heading needs a clear hierarchy and spacing');
assert.match(capturedPosts,/<PostDetailsDrawer open=\{expanded\}/,'Social Listening view details must open the shared right-side drawer');
assert.match(watch,/<Dialog\.Root open=\{showAddProfile\}/,'Public profile registration must use an accessible popup');
assert.match(watch,/<Dialog\.Portal>/,'Registration form must render above the account listing');
assert.doesNotMatch(watch,/canManage&&showAddProfile&&<form/,'Do not show the public profile editor inline below accounts');

const banner=read('src/components/intel/BannerArtwork.jsx');
assert.match(campaign,/BannerArtwork kind="project"/,'Project cover must show a real file-upload control');
assert.match(watch,/BannerArtwork kind="candidate"/,'Watchlist cards and profile must display uploaded portraits');
assert.match(banner,/base44\.bannerAssets\.upload/,'Files must be saved by authenticated backend');

const bannerApi=read('src/api/base44Client.js');
assert.match(bannerApi,/importUrl:\(kind,id,url\)/,'Client API supports banner URL import');
assert.match(banner,/Import from URL/,'Image selector must offer URL as well as file upload');
assert.match(banner,/Upload file/,'Original file upload option must remain available');
assert.match(banner,/base44\.bannerAssets\.importUrl/,'The browser must send pasted URLs to the authenticated backend');
assert.match(banner,/v18-banner-source-modal/,'The image source choice belongs in a compact dialog');

assert.match(campaign,/DropdownMenu\.Portal/,'Project More menu must float outside the card');
assert.match(campaign,/v18-card-more-popup/,'Card actions must render as a portal');
assert.match(campaign,/<Dialog\.Root open=\{Boolean\(removingCampaign\)\}/,'Removal must use accessible dialog');
assert.match(campaign,/removeTyped!==removingCampaign\.name/,'Removing requires exact name');
assert.doesNotMatch(campaign,/window\.prompt\('Remove project/,'Do not use browser prompt for removal');

assert.ok(style.includes('.v18-project-shelf-list .v18-project-card{min-height:0;'),'List cards must not inherit tall grid card minimum height');
assert.ok(style.includes('.v18-project-shelf-list .v18-project-content{min-height:0;'),'List details must not inherit grid content minimum height');
assert.ok(style.includes('.v18-project-shelf-list .v18-project-footer{min-width:0;margin-top:0;'),'List action column must fit compact rows');
assert.ok(style.includes('.v18-card-more-trigger{margin-left:auto;'),'Card overflow trigger belongs at the far right');
assert.ok(campaign.includes('title="More actions"><span aria-hidden="true">⋯</span>'),'Card menu trigger should show dots without More text');
assert.doesNotMatch(campaign,/className="v18-card-more-trigger"[^>]*>More /,'Card menu trigger must not show More label');
const savedEvidence=read('src/components/intel/PostEvidenceDetails.jsx');
const publicSources=read('src/components/intel/WatchlistSourceCard.jsx');
const watchFeedApi=read('../backend/app/watchlist_independent.py');
assert.ok(capturedPosts.includes('<PostEvidenceDetails post={post} kind="project"/>'),'Project post drawer displays source metadata');
assert.ok(watch.includes('<PostEvidenceDetails post={p} kind="watchlist"/>'),'Both candidate feed drawers display source metadata');
assert.ok(watch.includes('counts_only:true'),'Directory and direct candidate view request lightweight counts');
assert.ok(watchFeedApi.includes("if data.get('counts_only') is True:"),'Counts use the same independent Watchlist evidence scope');
assert.ok(watchFeedApi.includes("'thumbnail_url':stored_thumbnail_uri(db,row)"),'Only saved scoped thumbnails are returned');
assert.ok(savedEvidence.includes('Total interactions'),'Details contain stored engagement metrics');
assert.ok(savedEvidence.includes('candidate_attribution_status'),'Candidate provenance remains visible');
assert.ok(publicSources.includes('Collect latest posts'),'Manual account collection remains available');
const dashboardFilterBar=read('src/components/intel/ProjectDashboardFilters.jsx');
const dashboardFilterBackend=read('../backend/app/dashboard_filters_v18.py');
assert.ok(campaign.includes('<ProjectDashboardFilters active={dashboardFilters}'),'Project overview uses unified filters');
assert.ok(campaign.includes('dashboard.recent_posts||[]'),'Recent posts must come from the same server-filtered corpus');
assert.ok(campaign.includes('v18-word-cloud-term'),'Keyword cloud must be clickable and responsive');
assert.ok(campaign.includes('onSelectProvince={value=>applyProjectFilters'),'Province map must support dashboard filtering');
assert.ok(classification.includes('data:{...filters,date_from:dateFrom,date_to:dateTo,keyword}'),'Classification summary must use the same dashboard filters');
assert.ok(dashboardFilterBar.includes("onApply(draft)"),'Officer applies filters without a crawl or AI request');
assert.ok(dashboardFilterBackend.includes('matches_source'),'Shared filtering is available to dashboard and classification');
const projectOverview=read('src/components/intel/CampaignPanel.jsx');
assert.ok(projectOverview.includes('dashboardIsConsistent'),'Project summary and platform totals must reconcile');
assert.ok(projectOverview.includes('dashboardRequestId.current'),'Stale dashboard requests cannot overwrite recent filters');
assert.ok(projectOverview.includes('Statistics and charts are hidden until the response matches.'),'Dashboard filter scope remains clear during refresh');

const watchlistPage=read('src/pages/Watchlist.jsx');
assert.ok(watchlistPage.includes('countRefresh'),'Watchlist count retry is available');
assert.ok(watchlistPage.includes('15000'),'Watchlist count-only requests cannot show loading indefinitely');
assert.ok(watchlistPage.includes('totalsCache.current.clear()'),'Count refresh clears stale values');
assert.ok(watchlistPage.includes('error={error}'),'Watchlist overview receives failed-feed state');
assert.ok(watchlistPage.includes('feedTimeout=setTimeout'),'Watchlist page feed has a bounded loading state');
const dashboardToolbar=read('src/components/intel/ProjectDashboardFilters.jsx');
const overview=read('src/components/intel/WatchlistOverview.jsx');
const project=read('src/components/intel/CampaignPanel.jsx');
assert.ok(dashboardToolbar.includes('setNeedsApply(true)'),'Selections apply to full dashboard without relying on separate Apply click');
assert.ok(project.includes('const trendChartData=dashboard?.daily_platform_trend||[]'),'Trend uses same filtered corpus as summaries');
assert.ok(!project.includes('setTrendDays'),'Chart cannot silently override the global date filter');
assert.ok(!overview.includes('v18-watch-kpi-strip'),'Remove low-value page-only Watchlist KPI strip');
assert.ok(watchlistPage.includes('onTotals={rememberTotals}'),'Candidate feed totals update the directory');
assert.ok(watchlistPage.includes("registry('independentWatchlistCounts'"),'Directory fetches grouped candidate counts');
assert.ok(watchlistPage.includes('candidate_ids:batch'),'Directory counts use one authorized request per batch');
assert.ok(watchlistPage.includes('useRegistry({candidateOnly:true})'),'Watchlist directory avoids unrelated admin registry payloads');
const watchlistLatest=read('src/pages/Watchlist.jsx');
assert.ok(watchlistLatest.includes('pos+=8'),'Visible candidate counts use one bounded batch, not repeated full-corpus scans');
assert.ok(watchlistLatest.includes("linked.length===0?'0'"),'No registered public account means zero account posts');
assert.ok(watchlistLatest.includes('countsSettled'),'Overview avoids concurrent count and full-feed database scans');
assert.ok(watchlistLatest.includes('setCountsSettled(true)'), 'Candidate profile adopts newly delivered directory totals');
const shellBuild=read('src/components/intel/Shell.jsx');
const runtimeApi=read('../backend/app/main.py');
const dockerBuild=read('../Dockerfile');
assert.ok(shellBuild.includes('mismatchedBuild'),'Browser and API versions are checked independently');
assert.ok(shellBuild.includes('Reload latest interface'),'Stale frontend shows actionable reload control');
assert.ok(shellBuild.includes('data-ui-build-version'),'Frontend version can be distinguished from API version');
assert.ok(dockerBuild.includes('VITE_BUILD_VERSION='),'Image build embeds the UI version');
assert.ok(runtimeApi.includes("'Cache-Control':'no-store, max-age=0, must-revalidate'"),'SPA HTML cannot preserve stale hashed browser assets');

const panelImportAudit=read('src/components/intel/CampaignPanel.jsx');
assert.ok(panelImportAudit.includes('const projectId=selected.id,requestedScope={...dashboardFilters}'),'Background import refresh preserves every dashboard filter');
assert.ok(panelImportAudit.includes('!dashboardIsConsistent(response[1].data,requestedScope)'),'Import refresh cannot replace verified filtered figures with all-post totals');
assert.ok(!panelImportAudit.includes("data:{date_from:analyticsFrom,date_to:analyticsTo,keyword:appliedKeyword}})]);setEvidence"),'Previously unfiltered import refresh removed');

const campaignSourceOrder=read('src/components/intel/CampaignPanel.jsx');
const busyDeclaration=campaignSourceOrder.indexOf('const [analyticsBusy,setAnalyticsBusy]=useState(false)');
const importEffectDependencies=campaignSourceOrder.indexOf('[externalRun?.run_id,externalRun?.status,selected?.id,dashboardFilters,analyticsBusy]');
assert.ok(busyDeclaration>0&&importEffectDependencies>busyDeclaration,'Dashboard busy state must initialize before React effect dependency evaluation (prevents TDZ render crash)');
const dashboardAtomic=read('src/components/intel/CampaignPanel.jsx');
const filterToolbar=read('src/components/intel/ProjectDashboardFilters.jsx');
const countDirectory=read('src/pages/Watchlist.jsx');
assert.ok(dashboardAtomic.includes('setDashboardSnapshot({data,filters:'),
 'Project dashboard data and its applied scope update as one snapshot');
assert.ok(dashboardAtomic.includes('data-scope-ready={dashboardScopeReady'),
 'Unconfirmed dashboard scopes must not display previous figures');
assert.ok(dashboardAtomic.includes('desiredDashboardScopeRef.current'),
 'Superseded background refreshes cannot replace freshly selected filters');
assert.ok(filterToolbar.includes('onDraftChange?.(next)'),
 'Platform selection must notify dashboard before network debounce');
assert.ok(countDirectory.includes('directoryMounted.current'),
 'Watchlist count responses survive directory effect cleanup');
assert.ok(!countDirectory.includes("if(!active)return;\n    const patch={}"),
 'Do not discard completed candidate totals after a harmless rerender');
const snapshotRemount=read('src/components/intel/CampaignPanel.jsx');
assert.ok(snapshotRemount.includes('data-testid="dashboard-results"'),
 'All dashboard results are remounted independently of controls on a verified dataset change');
assert.ok(snapshotRemount.includes('key={JSON.stringify(canonicalScope(dashboardFilters))}'),
 'Dashboard remount must use the entire normalized applied scope');
const cardRemount=read('src/pages/Watchlist.jsx');
assert.ok(cardRemount.includes('key={String(p.id)}'),'Stable candidate list keys preserve portrait controls during count updates');
assert.ok(cardRemount.includes('data-count-status='),'Candidate totals remain reactive without remounting entire cards');
assert.ok(!cardRemount.includes('[dev1-watchlist-state]'),'Temporary debug logging must not ship');
const directDashboard=read('src/components/intel/CampaignPanel.jsx');
assert.ok(directDashboard.includes('dashboardScopeReady&&!analyticsBusy&&<div'), 'Do not render stale metrics with new filters');
assert.ok(directDashboard.includes('active={dashboardFilters}'), 'Filter toolbar must retain applied-scope identity until request commits; otherwise draft debounce cancels');
assert.ok(countDirectory.includes('data-count-status='), 'Expose candidate count completion for browser regression');
assert.ok(countDirectory.includes("const values=result?.counts||result?.data?.counts||{}"), 'Consume the actual batched candidate API response');


const humanReview=read('src/components/intel/InboxHumanReview.jsx');
const collectionDialog=read('src/components/intel/AssessmentProgressDialog.jsx');
const sourceCard=read('src/components/intel/WatchlistSourceCard.jsx');
const bulkCollection=read('src/components/intel/WatchlistBulkCollectDialog.jsx');
// Remove redundant UI only. Preserve collections, saved posts, and review gates.
assert.ok(!campaign.includes('aria-label="Monitoring and assessment status"'),'Hide duplicate Social Listening status disclosure');
assert.ok(!campaign.includes('aria-label="Captured posts and AI assessment"'),'Hide duplicated captured-post/AI section from overview');
assert.ok(campaign.includes("campaignSection==='posts'&&<CapturedPostList"),'Dedicated Collected Posts tab stays intact');
assert.ok(!campaign.includes('New to monitoring? View setup guidance'),'Keep directory uncluttered');
assert.ok(!watch.includes('New to Watchlist? View setup guidance'),'Keep Watchlist uncluttered');
assert.ok(!watch.includes('Collect one account instead')&&!watch.includes('own-account-collection-'),'No individual-account chooser on Own Posts');
assert.ok(watch.includes('WatchlistBulkCollectDialog'),'Bulk collection remains available');
assert.ok(!watch.includes('Account verification</strong>'),'Remove redundant account notice');
assert.ok(!watch.includes('Monitoring priority<select'),'Hide priority picker');
assert.ok(watch.includes("priority=person.priority||'Medium'")&&watch.includes("candidate_aliases:aliasText,priority,status"),
 'Do not reset the stored candidate priority when saving aliases or status');
assert.ok(!capturedPosts.includes('v18-post-status v18-post-status-')&&!capturedPosts.includes('v18-post-evidence-meta'),
 'Hide assessment badges and redundant evidence metadata from captured-post cards');
assert.ok(capturedPosts.includes('v18-post-drawer-assessment'),'Keep saved assessment detail accessible in drawer');
assert.ok(!humanReview.includes('gate1-pilot-diagnostics-disclosure'),'Pilot QA controls must not clutter Human Review');
assert.ok(humanReview.includes('gate1-review-queue-items'),'The officer review queue remains unchanged');
assert.ok(collectionDialog.includes('candidateCapConfirmed')&&collectionDialog.includes('onConfirm('),
 'Do not bypass collection limits/confirmation');
assert.ok(bulkCollection.includes('preview.max_credits_estimate')&&bulkCollection.includes('onClick={onStart}'),
 'Bulk collection retains provider estimate and explicit confirmation');
assert.ok(sourceCard.includes('const disabled=busy'),'Registered source card availability guard remains intact');
console.log('PASS: simplified officer UI and preserved collection and review safeguards');
