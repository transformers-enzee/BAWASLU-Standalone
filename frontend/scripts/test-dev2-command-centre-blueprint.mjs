import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {briefingFacts,ranked,leaders,share,topicComposition,mergeAuditPage} from '../src/lib/commandCentreBriefing.mjs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const ui=read('../src/components/intel/CommandCentreBlueprint.jsx'),route=read('../src/pages/SmartRadar.jsx');
assert.ok(route.includes('<CommandCentreBlueprint access={access}/>'));
assert.ok(route.includes('<ManagementBriefings/>')&&route.includes('<SmartRadarViolationIntelligence access={access}/>'));
assert.ok(!route.includes('briefing-no-print flex gap-2'),'Do not render a redundant Command Centre tab bar');
for(const label of ['Executive Intelligence Briefing','Priority issues & actions','Public concerns & responses','Geographic intelligence','Communication intelligence','Publication developments','Intelligence reliability'])assert.ok(ui.includes(label),label);
assert.ok(ui.includes('commandCentreSummary(params,controller.signal)')&&ui.includes('controller.abort()'));
assert.ok(ui.includes('result?.key===queryKey')&&ui.includes('complete===true'));
assert.ok(ui.includes('role="dialog"')&&ui.includes('aria-expanded'));
assert.ok(ui.includes('detail_view:view')&&ui.includes('detail_offset:offset')&&ui.includes('Open original source'));
assert.ok(ui.includes('Run data audit')&&ui.includes('filter_options')&&ui.includes('Regional coverage'));
assert.ok(!/functions\.invoke|DEMO-0|localStorage|sessionStorage|cc-welcome-back|metricValues|expanded\.briefing/.test(ui));
assert.equal(briefingFacts(null,true),null);
assert.equal(briefingFacts({eligible_cases:0},true).total,0);
assert.equal(briefingFacts({eligible_cases:-1},true),null);
assert.deepEqual(leaders({A:3,B:3,C:1}),[['A',3],['B',3]]);
assert.deepEqual(ranked({A:0,B:-1,C:4,D:'8'}),[['C',4]]);
assert.equal(share(17,48),35);
assert.equal(share(0,0),null);
const r=briefingFacts({eligible_cases:8,provinces:{A:5,B:3},daily:{'2026-12-01':4,'2026-12-02':4},sentiments:{NEGATIVE:3},platforms:{News:8}},true);
assert.equal(r.total,8);assert.deepEqual(r.regionalLeaders,[['A',5]]);assert.equal(r.peakDays.length,2);assert.equal(r.negative,3);
assert.ok(ui.includes('No simulated findings in live workspace'));
console.log('PASS reviewed Command Centre redesign, deterministic facts and integration safeguards');

assert.ok(ui.includes('current.direct_records') && ui.includes('current.reviewed_cases'));
assert.ok(ui.includes('AI-assessed monitoring records') && ui.includes('officer-reviewed potential violation records'));

assert.deepEqual(topicComposition({A:55,B:45,C:29,D:3}).total,132);
assert.ok(ui.includes('Reset filters')&&ui.includes('IssueDistribution')&&ui.includes('region_basis'));
assert.ok(ui.includes('audit_cursor:cursor')&&ui.includes('runAudit'));
const page={scope:'AUTHORIZED_ACTIVE_CAMPAIGN_SOURCE_PAIRS_IN_PERIOD',reconciled:true,counts:{authorized_period_pairs:2},dispositions:{DIRECT_OPERATIONS_ONLY:1,QA_RESERVED:1},campaigns:[{id:'1',name:'Campaign',dispositions:{DIRECT_OPERATIONS_ONLY:1,QA_RESERVED:1}}],page_pairs_scanned:3};
const merged=mergeAuditPage(mergeAuditPage(null,page),page);
assert.equal(merged.counts.authorized_period_pairs,4);assert.equal(merged.dispositions.DIRECT_OPERATIONS_ONLY,2);assert.equal(merged.scanned,6);assert.equal(merged.campaigns[0].dispositions.QA_RESERVED,2);assert.equal(merged.reconciled,true);
assert.throws(()=>mergeAuditPage(null,{...page,reconciled:false}));

const framework=read('../src/components/intel/CommandCentreFramework.jsx'),contract=read('../src/lib/commandCentreFramework.mjs');
assert.ok(route.includes("<CommandCentreLanding access={access}/>")&&route.includes("<CommandCentreFramework access={access}/>")&&route.includes("view==='framework'"),'HTML mosaic loads by default; detailed framework is available only by deep link');
assert.ok(route.includes('<CommandCentreBlueprint access={access}/>'));
const {sections,intelligenceTypes,priorityRanks,filterIntelligence,canProposeAction,discoverySlots,preparationSlots}=await import('../src/lib/commandCentreFramework.mjs');
assert.deepEqual(sections.map(s=>s[0]),['situation','progress','priorities','focus']);
assert.deepEqual(priorityRanks,[1,2,3]);
assert.deepEqual(intelligenceTypes.map(s=>s[0]),['all','act','verify','prepare','discovery','monitor']);
for(const view of ['operations','reputation']){
 assert.equal(discoverySlots[view].length,4);
 assert.equal(preparationSlots[view].length,3);
}
assert.ok(framework.includes('data-testid="cc-integrated-discovery"')&&framework.includes('data-testid="cc-integrated-preparation"'));
assert.ok(!framework.includes('<Section id="discoveries"')&&!framework.includes('<Section id="prepare"'));
assert.ok(framework.includes('View All Intelligence')&&framework.includes('cc-intelligence-filters'));
assert.ok(framework.includes("setIntelligenceFilter('all')")&&framework.includes('aria-pressed={intelligenceFilter===id}'));
assert.ok(framework.includes('This is not a zero-result search.'));
assert.ok(framework.includes("id={'cc-priority-'+n}"));
assert.ok(framework.includes('Suggested unit')&&framework.includes('Suggested timeframe'));
const illustrative=[{id:1,type:'verify'},{id:2,type:'discovery'},{id:3,type:'prepare'},{id:4,type:'monitor'},{id:5,type:'act'}];
assert.deepEqual(filterIntelligence(illustrative,'all'),illustrative);
for(const item of illustrative)assert.deepEqual(filterIntelligence(illustrative,item.type),[item]);
assert.deepEqual(filterIntelligence(illustrative,'invalid'),[]);
assert.deepEqual(intelligenceTypes.slice(1).map(t=>canProposeAction(t[0])),[true,true,true,false,false]);
console.log('PASS five-section framework, integrated discovery/preparation and full intelligence filter contract');
for(const label of ['Review for action','View evidence','Reset filters','Prepare briefing','Action Desk','Since your last visit','Prepared materials','Basis and limitations'])assert.ok(framework.includes(label),label);
assert.ok(!framework.includes('Live evidence · read-only')&&!framework.includes('Open existing intelligence')&&framework.includes('Confirm & send to Action Desk'));
assert.ok(framework.includes('button disabled')&&!framework.includes('onBaseline'));
assert.ok(!/base44|fetch\(|localStorage|sessionStorage|Math\.random|DEMO-0/.test(framework));
console.log('PASS dual-perspective framework, preserved baseline and unavailable-data safeguards');

const {canBrowseProvince,progressSlots}=await import('../src/lib/commandCentreFramework.mjs');
const regional=read('../src/components/intel/RegionalFocusFramework.jsx');
const boundary=JSON.parse(read('../public/maps/indonesia-provinces.geojson'));
const {PROVINCES}=await import('../src/components/intel/officerDecisionReferences.mjs');
assert.equal(boundary.features.length,38);
assert.deepEqual(boundary.features.map(f=>String(f.properties.KODE_PROV)).sort(),PROVINCES.map(p=>p.code).sort());
assert.deepEqual(progressSlots.map(s=>s[0]),['in_progress','awaiting','completed']);
assert.deepEqual([...framework.matchAll(/<Section id="([^"]+)"/g)].map(m=>m[1]),sections.map(s=>s[0]));
assert.ok(framework.includes('cc-compact-follow-up')&&framework.includes('Latest important outcome'));
assert.ok(framework.includes('operations?<RegionalFocusFramework')&&framework.includes('Service needs and coordination priorities'));
assert.ok(regional.includes("fetch('/maps/indonesia-provinces.geojson'")&&regional.includes('controller.abort()'));
assert.ok(regional.includes('Neutral map colors do not indicate safe areas or zero incidents.')&&regional.includes('Selected province (not a risk rating)'));
assert.ok(regional.includes('canBrowseProvince(access,p.name)')&&regional.includes('allowed.some(p=>p.code===code)'));
assert.ok(regional.includes('View regional details')&&regional.includes('View Related Intelligence')&&regional.includes('disabled={!current}'));
assert.equal(canBrowseProvince({geographic_scope:'Nationwide'},'Bali'),true);
assert.equal(canBrowseProvince({geographic_scope:'Province',province:'Jawa Barat'},'Bali'),false);
assert.equal(canBrowseProvince({geographic_scope:'Regency/City',province:'Daerah Istimewa Yogyakarta'},'DI Yogyakarta'),true);
assert.equal(canBrowseProvince({},'Bali'),false);
console.log('PASS reordered follow-up, neutral 38-province map, scope-aware selection and no invented risk');

const {filterOptions,selectedOptionLabel}=await import('../src/components/intel/officerDecisionReferences.mjs');
const regionalOptions=access=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)).map(p=>({value:p.code,label:p.name,search:[p.code,p.en].join(' ')}));
const nationalOptions=regionalOptions({geographic_scope:'Nationwide'});
assert.equal(nationalOptions.length,38);
assert.equal(filterOptions(nationalOptions,'Jawa Barat')[0].value,'32');
assert.equal(filterOptions(nationalOptions,'West Java')[0].value,'32');
assert.equal(filterOptions(nationalOptions,'32')[0].label,'Jawa Barat');
assert.equal(selectedOptionLabel(nationalOptions,'32','Select province'),'Jawa Barat');
assert.deepEqual(regionalOptions({geographic_scope:'Province',province:'Bali'}).map(p=>p.label),['Bali']);
assert.equal(regionalOptions({}).length,0);
assert.ok(regional.includes('<RegionalProvinceCombobox testId="cc-regional-province"')&&regional.includes('options={choices} onChange={choose} disabled={!allowed.length}'));
assert.ok(regional.includes("value={current?.code||''}")&&regional.includes("onClick={()=>choose(p.code)}"));
assert.ok(!regional.includes('cc-regional-search')&&!regional.includes('<select'));
console.log('PASS unified searchable province dropdown, name-only display, scope and shared map selection');

const {filterRegionalIntelligence}=await import('../src/lib/commandCentreFramework.mjs');
const regionalExamples=[{id:'a',type:'verify',province_codes:['32','36']},{id:'b',type:'prepare',province_codes:['51']},{id:'c',type:'monitor',province_codes:['32']},{id:'d',type:'verify'}];
assert.deepEqual(filterRegionalIntelligence(regionalExamples,'32').map(x=>x.id),['a','c']);
assert.deepEqual(filterRegionalIntelligence(regionalExamples,'36','verify').map(x=>x.id),['a']);
assert.deepEqual(filterRegionalIntelligence(regionalExamples,'51').map(x=>x.id),['b']);
assert.deepEqual(filterRegionalIntelligence(regionalExamples,'32','prepare'),[]);
assert.deepEqual(filterRegionalIntelligence(regionalExamples,null),regionalExamples);
assert.ok(regional.includes('disabled={!current} onClick={()=>current&&onViewRelatedIntelligence(current)}'));
assert.ok(framework.includes("onViewRelatedIntelligence={p=>open('intelligence'")&&framework.includes('{code:p.code,name:p.name}'));
assert.ok(framework.includes('cc-related-province-filter')&&framework.includes('province:null'));
assert.ok(framework.includes('canBrowseProvince(access,province.name)'));
console.log('PASS province-linked intelligence drawer context and filter contract');

const {validIntelligenceVisual}=await import('../src/lib/commandCentreVisuals.mjs');
assert.equal(validIntelligenceVisual(null),false);
assert.equal(validIntelligenceVisual({kind:'trend',entries:[{label:'a',value:1},{label:'b',value:2}]}),false);
const comparison={kind:'comparison',source_ref:'test',caption:'Fixture only',unit:'records',entries:[{label:'A',value:1},{label:'B',value:0}]};
assert.equal(validIntelligenceVisual(comparison),true);
assert.equal(validIntelligenceVisual({...comparison,kind:'trend'}),false);
assert.equal(validIntelligenceVisual({...comparison,kind:'trend',comparable_periods:true}),true);
assert.equal(validIntelligenceVisual({...comparison,entries:[{label:'A',value:-1},{label:'B',value:2}]}),false);
assert.equal(validIntelligenceVisual({kind:'relationship',source_ref:'test',caption:'Fixture only',connection_label:'Potential connection',entries:[{label:'A',detail:'a'},{label:'B',detail:'b'}]}),true);
assert.equal(validIntelligenceVisual({kind:'timeline',source_ref:'test',caption:'Fixture only',entries:[{label:'A',date:'1 Dec'},{label:'B',date:'2 Dec'}]}),true);
const visualComponent=read('../src/components/intel/IntelligenceVisual.jsx');
assert.ok(framework.includes('<IntelligenceVisual visual={null} language={language}/>'));
assert.ok(framework.includes('<ActionSteps steps={[]} language={language}/>'));
assert.ok(visualComponent.includes('validIntelligenceVisual(visual)')&&visualComponent.includes('cc-visual-unavailable'));
assert.ok(framework.includes('grid xl:grid-cols-3 gap-3'));
console.log('PASS restrained visual refinement and evidence-gated visual presentation contract');

const live=read('../src/components/intel/CommandCentreLive.jsx');
assert.ok(framework.includes('useLiveSummary(access,params,reload)')&&framework.includes('detail_kind:\'group\''));
assert.ok(framework.includes('cc-live-group-list')&&framework.includes('previewGroups.map((g,i)=><LivePriorityCard'));
assert.ok(live.includes('commandCentreSummary(params,c.signal)')&&live.includes('c.abort()'));
assert.ok(live.includes("data?.complete===true")&&live.includes('cc-live-evidence'));
assert.ok(live.includes('Officer reviewed')&&live.includes('AI-assessed monitoring'));
assert.ok(regional.includes('summary={current}')===false); // summary is passed by parent
assert.ok(framework.includes('summary={current}')&&regional.includes('Officer-recorded jurisdiction'));
console.log('PASS live data read, evidence groups, source drawer, and regional summary wiring');

assert.ok(framework.includes('data-testid="cc-filter-toolbar"')&&framework.includes('data-testid="cc-visit-summary"'));
assert.ok(!framework.includes('Jump to section')&&!framework.includes("go(s[0])"));
assert.ok(framework.includes('Tracking pending')&&framework.includes('Change tracking is not yet available'));
assert.ok(framework.includes("onClick={()=>{setPeriod('7d');setFrom('');setTo('');setTopic('')}}"));
assert.ok(framework.includes('onClick={()=>setReload(r=>r+1)}')&&framework.includes('onChange={e=>setTopic(e.target.value)}'));
console.log('PASS compact filter toolbar, no panel shortcut row, honest visit summary and preserved controls');

assert.ok(framework.includes('data-testid="cc-full-height-drawer"')&&framework.includes("inset:'0 0 0 auto'")&&framework.includes("height:'100dvh'"));
assert.ok(framework.includes('aria-labelledby="cc-drawer-title"')&&framework.includes('data-testid="cc-drawer-scroll-body"')&&framework.includes('overflow-y-auto overscroll-contain'));
assert.ok(framework.includes('Current selection · not a change count')&&framework.includes('Change tracking is not yet available'));
assert.ok(!framework.includes('This panel is not yet connected to live intelligence.'));
assert.ok(framework.includes('if(!dialog.current?.open)trigger.current=document.activeElement'));
console.log('PASS full-height accessible drawer layout, independent scroll, persistent footer and clear change-tracking status');

const {briefingPresentation}=await import('../src/lib/commandCentreExecutive.mjs');
const executive=read('../src/components/intel/ExecutiveSituationBriefing.jsx');
assert.ok(framework.includes('<ExecutiveSituationBriefing current={current} status={status} operations={operations}')&&framework.includes('groups={previewGroups}'));
assert.ok(!framework.includes('Evidence groups to inspect'));
assert.ok(!executive.includes('Supporting intelligence'));
const ex={eligible_cases:5,direct_records:5,reviewed_cases:0,executive_briefing:{method:'SOURCE_PHRASE_AND_OFFICER_BASIS_V1',matched_records:3,unmatched_records:2,no_text_records:0,undated_records:0,themes:[{key:'voter_data',records:3}]}};
assert.ok(briefingPresentation(ex,true,'en').headline.includes('Voter registration'));
assert.ok(briefingPresentation(ex,true,'id').headline.includes('Pendaftaran'));
assert.equal(briefingPresentation({...ex,executive_briefing:null},true,'en'),null);
assert.equal(briefingPresentation({...ex,executive_briefing:{...ex.executive_briefing,themes:[]}},true,'en').focus,null);
console.log('PASS executive situation synthesis, no supporting shortcuts, bilingual and unavailable states');

assert.ok(executive.includes('priorityBriefing(groups,language,operations)')&&executive.includes('cc-priority-derived-summary')&&executive.includes('cc-briefing-action-list'));
assert.ok(!executive.includes('generateCommandCentreBriefing')&&!executive.includes('setTimeout(')&&!executive.includes('useEffect'));
assert.ok(executive.includes("href={'#cc-priority-'+(i+1)}")&&executive.includes('Suggested review, not assigned work.'));
console.log('PASS compact priority-derived briefing, linked review actions, no separate provider request');

assert.ok(!framework.includes('<Section id="basis"')&&!framework.includes('cc-data-coverage')&&!framework.includes('cc-input-diagnostics'));
assert.ok(!framework.includes('onBaseline')&&ui.includes('Run data audit')&&route.includes('<CommandCentreBlueprint access={access}/>'));
console.log('PASS remove Intelligence Basis and legacy entry banner; preserve legacy audit component and full intelligence evidence access');

const followUpSection=framework.slice(framework.indexOf('<Section id="progress"'),framework.indexOf('<Section id="priorities"'));
assert.ok(followUpSection.includes('cc-follow-up-status-cards')&&followUpSection.includes('cc-follow-up-empty-track')&&followUpSection.includes('cc-latest-outcome'));
assert.ok(followUpSection.includes("open('desk','Action Desk')")&&followUpSection.includes('progressSlots.map')&&followUpSection.includes('aria-label={missing}'));
assert.ok(!followUpSection.includes('role="progressbar"')&&!followUpSection.includes('Math.random')&&!followUpSection.includes('width:'));
console.log('PASS compact follow-up visual cards, unavailable progress track, and existing Action Desk navigation');

const {priorityGroups,groupGuidance,groupVisual}=await import('../src/lib/commandCentrePriority.mjs');
const topic={id:'topic',type:'monitor',basis:'SAVED_AI_TOPIC',label:'Public Concern',total:55};
const unlabelled={id:'unknown',type:'monitor',basis:'NO_SAVED_LABEL',label:'UNCLASSIFIED',total:100};
const annotation={...topic,id:'annotated',total:1,sample_annotation:{description:'fixture'}};
const verified={...topic,id:'verified',type:'verify',total:1};
assert.deepEqual(priorityGroups([topic,unlabelled,annotation,verified]).map(g=>g.id),['verified','annotated','topic']);
assert.deepEqual(priorityGroups([unlabelled]),[]);
assert.notDeepEqual(groupGuidance(topic,'en').steps,groupGuidance({...topic,label:'Public Information'},'en').steps);
assert.equal(groupGuidance(topic,'en',false).title,null);
assert.equal(groupVisual(topic,'en'),null);
assert.equal(groupVisual({...topic,platforms:{News:3,Forum:2}},'en').kind,'comparison');
assert.equal(groupVisual({...topic,publication_days:{'2026-12-01':1,'2026-12-02':2}},'en').kind,'timeline');
assert.ok(!framework.includes('cc-unlabelled-quality'));
assert.ok(framework.includes("const drawerGroups=(drawerCurrent?.groups||[]).filter(g=>intelligenceFilter==='all'||g.type===intelligenceFilter)"));
assert.ok(framework.includes('drawerGroups.map(g=>')&&framework.includes('onClick={()=>openGroup(g,drawer.province)}')&&framework.includes('cc-view-all-intelligence'));
assert.ok(live.includes('sample.quote')&&live.includes('hideReference')&&live.includes('not a group-level finding'));
console.log('PASS evidence-gated priority presentation, topic-specific review guidance, and accessible unlabelled data');

const {regionalCount,regionalCoverage,electoralCoverageStats,electoralRegionalColors,regionalBand,regionalViewBox}=await import('../src/lib/commandCentreRegional.mjs');
assert.equal(regionalCount({'Daerah Istimewa Yogyakarta':3,'Bali':2},'DI Yogyakarta'),3);
assert.equal(regionalCount({'Papua Barat':3},'Papua'),0);
assert.deepEqual(regionalCoverage({mentions:{'Bali':4,'Jawa Barat':6},provinces:{Bali:1}},[{name:'Bali'}]),{mentions:1,jurisdictions:1});
assert.equal(regionalCoverage(null,[]),null);
// Potential Violation is an explicit saved flag count, not AI assessment coverage.
assert.deepEqual(electoralCoverageStats({eligible_cases:11,reviewed_cases:5,ai_assessed_records:10,potential_violation_records:4,potential_violation_breakdown:{officer_flagged:1,ai_review_leads:3}}),{relatedRecords:11,officerReviewed:5,potentialViolation:4,potentialViolationBreakdown:{officer:1,aiReviewLeads:3}});
assert.deepEqual(electoralCoverageStats({eligible_cases:7,reviewed_cases:2,ai_assessed_records:7,potential_violation_records:2,potential_violation_breakdown:{officer_flagged:2,ai_review_leads:0}}),{relatedRecords:7,officerReviewed:2,potentialViolation:2,potentialViolationBreakdown:{officer:2,aiReviewLeads:0}});
assert.deepEqual(electoralCoverageStats({eligible_cases:0,reviewed_cases:0,ai_assessed_records:0,potential_violation_records:0,potential_violation_breakdown:{officer_flagged:0,ai_review_leads:0}}),{relatedRecords:0,officerReviewed:0,potentialViolation:0,potentialViolationBreakdown:{officer:0,aiReviewLeads:0}});
assert.deepEqual(electoralCoverageStats(null),{relatedRecords:null,officerReviewed:null,potentialViolation:null,potentialViolationBreakdown:{officer:null,aiReviewLeads:null}});
assert.deepEqual(electoralCoverageStats({eligible_cases:4,direct_records:3,reviewed_cases:1,ai_assessed_records:4}),{relatedRecords:4,officerReviewed:1,potentialViolation:null,potentialViolationBreakdown:{officer:null,aiReviewLeads:null}});
assert.deepEqual(electoralCoverageStats({eligible_cases:4,potential_violation_records:-1,potential_violation_breakdown:{officer_flagged:1.2,ai_review_leads:-1}}),{relatedRecords:4,officerReviewed:null,potentialViolation:null,potentialViolationBreakdown:{officer:null,aiReviewLeads:null}});
assert.deepEqual(electoralRegionalColors,['#dce5e8','#f4c5c8','#de8187','#a52a2f']);
assert.deepEqual([0,1,5,6,15,16].map(regionalBand),[0,1,1,2,2,3]);
assert.deepEqual(regionalViewBox(1),[0,0,1000,430]);
assert.deepEqual(regionalViewBox(2,[0,0]),[0,0,500,215]);
assert.ok(regional.includes('cc-regional-coverage-stats')&&regional.includes('cc-regional-map-controls')&&regional.includes('cc-regional-hover'));
assert.ok(regional.includes('cc-unified-map-heading')&&regional.includes('cc-jurisdiction-marker')&&regional.includes('counts(summary.mentions,p.name)')&&regional.includes('counts(summary.provinces,p.name)>0'));
assert.ok(!regional.includes('Map viewing modes')&&!regional.includes('setMode(')&&!regional.includes('cc-regional-analysis-pending'));
const combo=read('../src/components/intel/RegionalProvinceCombobox.jsx');
assert.ok(combo.includes('role="combobox"')&&combo.includes('role="listbox"')&&combo.includes('aria-activedescendant'));
assert.ok(combo.includes('absolute left-0 right-0 top-full z-50')&&combo.includes('max-h-60 overflow-y-auto'));
assert.ok(combo.includes('filterOptions(options,dirty?query:')&&combo.includes("e.key==='Escape'")&&combo.includes("e.key==='ArrowDown'")&&combo.includes("e.key==='Enter'"));
assert.equal((combo.match(/<input /g)||[]).length,1);
console.log('PASS unified map, source mention shading, province-level jurisdiction markers and regional-only floating combobox');
console.log('PASS scoped regional coverage, separate map modes, zoom bounds and deferred analytical modes');

assert.ok(regional.includes('cc-regional-source-focus')&&regional.includes('cc-regional-officer-focus')&&regional.includes('summary?.regional_context?.[current.code]'));
assert.ok(regional.includes('themes.slice(0,3)')&&regional.includes('officerFocus?.officer_bases')&&regional.includes('Suggested next step'));
assert.ok(!regional.includes('Evidence-based priorities not yet assessed.')&&!regional.includes('Suggested review'));
console.log('PASS region-specific source topic overview and separate officer classification');

const {regionalBriefModel}=await import('../src/lib/commandCentreRegionalBrief.mjs');
const briefFixture={eligible_cases:2,mentions:{'Jawa Barat':2},provinces:{'Jawa Barat':1},regional_context:{'32':{related_records:2,overlap_records:1,mentions:{records:2,themes:[{key:'money_politics',records:1}],matched_records:1,unmatched_records:1},jurisdiction:{records:1,officer_bases:{MONEY_POLITICS:1}},regencies:{'Kota Bandung':1}}}};
const brief=regionalBriefModel(briefFixture,{code:'32',name:'Jawa Barat'},'en');
assert.equal(brief.context.overlap_records,1);
assert.equal(brief.regencies[0][0],'Kota Bandung');
assert.ok(brief.guidance.focus);
assert.equal(regionalBriefModel({...briefFixture,eligible_cases:3},{code:'32',name:'Jawa Barat'}).context,null);
const regionalBrief=read('../src/components/intel/RegionalIntelligenceBrief.jsx');
assert.ok(framework.includes('<RegionalIntelligenceBrief summary={drawerCurrent}')&&regionalBrief.includes('cc-regional-intelligence-brief')&&regionalBrief.includes('onGroup(g)')&&regionalBrief.includes('onClick={onRelated}'));
console.log('PASS scoped regional brief, overlap reconciliation, topic guidance and existing evidence navigation');

const {priorityBriefing,priorityGroupLabel}=await import('../src/lib/commandCentrePriority.mjs');
const publicInfo={id:'info',type:'monitor',basis:'SAVED_AI_TOPIC',label:'Public Information',total:29};
const campaign={id:'campaign',type:'monitor',basis:'SAVED_AI_TOPIC',label:'Campaign Rules',total:3};
const selected=priorityGroups([topic,publicInfo,campaign,unlabelled]);
const summaryBrief=priorityBriefing(selected,'en',true);
assert.deepEqual(summaryBrief.actions.map(a=>a.id),selected.map(g=>g.id));
assert.ok(summaryBrief.summary.includes('Public concerns')&&summaryBrief.summary.includes('Election information')&&summaryBrief.summary.includes('Campaign-related matters'));
assert.ok(!summaryBrief.summary.includes('UNCLASSIFIED')&&!summaryBrief.summary.includes('55'));
assert.equal(summaryBrief.actions[0].text,groupGuidance(topic,'en').steps[0]);
assert.equal(priorityBriefing([], 'en').summary,'');
assert.equal(priorityBriefing([unlabelled], 'en').actions.length,0);
assert.ok(priorityBriefing(selected,'id').summary.includes('Perhatian publik'));
const officerGroup={id:'officer',type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:'MONEY_POLITICS',total:1};
const sourceGroup={...topic,sample_annotation:{description:'Source describes a reporting concern.',quote:'Original reporting concern'}};
const mixedBrief=priorityBriefing([officerGroup,sourceGroup],'en');
assert.equal(mixedBrief.actions[0].label,'Verify first');
assert.ok(mixedBrief.summary.includes('Money Politics')&&mixedBrief.summary.includes('One unverified saved source annotation'));
assert.equal(priorityGroupLabel(officerGroup,'en'),'Money Politics');
assert.equal(priorityBriefing([topic],'en',false).actions[0].text,groupGuidance(topic,'en',false).steps[0]);
console.log('PASS priority summary uses the same selected group IDs and review guidance, bilingual and annotation provenance preserved');

const {prioritySourceSubjects}=await import('../src/lib/commandCentrePriority.mjs');
const enrichedGroup={...topic,source_themes:{voter_data:7,money_politics:12,complaint_access:9,official_neutrality:1000}};
assert.deepEqual(prioritySourceSubjects(enrichedGroup,'en',true).map(x=>x.key),['money_politics','voter_data']);
const enrichedBrief=priorityBriefing([enrichedGroup,publicInfo,campaign],'en',true);
assert.ok(enrichedBrief.summary.includes('source discussion of money politics and voter registration and data accuracy'));
assert.ok(enrichedBrief.summary.includes('unanswered information needs')&&enrichedBrief.summary.includes('historical commentary'));
assert.ok(enrichedBrief.hasSourceSubjects);
assert.ok(!priorityBriefing([topic],'en').hasSourceSubjects);
assert.ok(executive.includes('text-base leading-[1.85]')&&executive.includes('text-lg md:text-xl')&&live.includes('cc-priority-source-subjects'));
console.log('PASS readable briefing, source-subject enrichment with shared card context and no unsupported event inference');

assert.ok(framework.includes('data-testid="cc-workflow-section"')&&framework.includes('data-testid="cc-step-header"')&&framework.includes('bg-gradient-to-r from-[#dbece6] to-[#f0f6f4]'));
assert.deepEqual([...framework.matchAll(/<Section id="[^"]+" title=\{sectionTitle\(\d\)\} step="(\d+)"/g)].map(m=>m[1]),['01','02','03','04']);
assert.ok(executive.includes('border-l-4 border-l-[#801b24]')&&executive.includes('rounded-lg border border-[#dce7e2]'));
console.log('PASS understated numbered section headers, separate workflow panels and compact briefing layout');

assert.ok(!regional.includes('Cross-regional issues')&&!regional.includes('Isu lintas wilayah'));
assert.ok(!regionalBrief.includes('Source distribution')&&!regionalBrief.includes('Recorded regency / city distribution')&&!regionalBrief.includes('Source context and examples'));
for(const title of ['What needs attention?','Why it matters','Suggested next step','Related evidence groups'])assert.ok(regionalBrief.includes(title));
console.log('PASS simplified regional supervision and evidence-first navigation');

// Dedicated Electoral Intelligence uses the same authorized endpoint; review alerts are not duplicated outside Human Review.
const electoralWorkspace=read('../src/pages/WorkspaceSamplePages.jsx');
const humanReviewBannerSource=read('../src/components/intel/InboxHumanReview.jsx');
const humanReviewBanner=humanReviewBannerSource.match(/<header className="(rounded-2xl bg-gradient-to-r[^"]+)">[\s\S]*?<\/header>/);
const electoralBanner=electoralWorkspace.slice(electoralWorkspace.indexOf('<main data-testid="electoral-intelligence-live"')).match(/<header className="([^"]+)">[\s\S]*?<\/header>/);
assert.ok(humanReviewBanner&&electoralBanner);
assert.equal(electoralBanner[1],humanReviewBanner[1],'Electoral banner must match Human Review dimensions and red gradient');
assert.equal(electoralBanner[0].match(/<h1 className="([^"]+)"/)[1],humanReviewBanner[0].match(/<h2 className="([^"]+)"/)[1]);
assert.equal(electoralBanner[0].match(/<p className="([^"]+)"/)[1],humanReviewBanner[0].match(/<p className="([^"]+)"/)[1]);
assert.ok(!electoralBanner[0].includes('Electoral operations')&&!electoralBanner[0].includes('Operasi pemilu'));
console.log('PASS Electoral Intelligence banner matches Human Review styling without eyebrow');
const filterToolbar=electoralWorkspace.slice(electoralWorkspace.indexOf("<section aria-label={T('Intelligence filters','Filter intelijen')}")).split('</section>')[0];
assert.ok(electoralBanner[0].includes('Monitor electoral developments and potential violations across Indonesia to support evidence-based supervision and follow-up.'));
assert.ok(!filterToolbar.includes('<h2')&&!filterToolbar.includes('Supervision jurisdiction')&&!filterToolbar.includes('Refresh intelligence'));
assert.ok(filterToolbar.includes('md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]'));
assert.ok(filterToolbar.indexOf('Reporting period')<filterToolbar.indexOf('Issue topic')&&filterToolbar.indexOf('Issue topic')<filterToolbar.indexOf('Reset filters'));
assert.ok(filterToolbar.includes("period==='custom'")&&filterToolbar.includes("T('From','Dari')")&&filterToolbar.includes("T('To','Sampai')"));
assert.ok(filterToolbar.includes('Publication date (WIB)')&&filterToolbar.includes('onClick={reset}'));
assert.ok(filterToolbar.includes('bg-[#e9edf1]')&&filterToolbar.includes('hover:bg-[#dfe5eb]'));
assert.equal((filterToolbar.match(/text-base font-semibold text-slate-700/g)||[]).length,4);
console.log('PASS compact electoral filters with enlarged labels and intact custom dates');
assert.ok(electoralWorkspace.includes('electoral_workspace:true')&&electoralWorkspace.includes('useLiveSummary(access,params,reload,{retainOnRefresh:true})'));
assert.ok(electoralWorkspace.includes('electoral_compact:true'));
assert.ok(electoralWorkspace.includes("province&&main.state==='ready'?scopedParams:null"));
assert.ok(electoralWorkspace.includes("result.state==='ready'?detailParams:null"));
assert.ok(live.includes('setTimeout(read,150)')&&live.includes('clearTimeout(timer)'));
console.log('PASS compact electoral reads, sequential scoped/detail requests and debounced filters');
const {liveSummaryScopeKey,liveSummaryRequestKey,liveSummaryState,shouldRefreshOnReturn}=await import('../src/lib/liveSummaryState.mjs');
const testAccess={id:'officer-1',role:'National Administrator',status:'Active',geographic_scope:'Nationwide',permissions:{view_intelligence:true}};
const testParams={electoral_workspace:true,electoral_compact:true,topic:'Electoral Operations'};
const initialScope=liveSummaryScopeKey(testAccess,testParams), initialRequest=liveSummaryRequestKey(initialScope,0),nextRequest=liveSummaryRequestKey(initialScope,1);
const prior={scopeKey:initialScope,key:initialRequest,reload:0,loadedAt:1000,data:{operations:{eligible_cases:5}}};
assert.equal(liveSummaryState(initialScope,initialRequest,null,true).state,'loading');
assert.equal(liveSummaryState(initialScope,initialRequest,prior,true).refreshing,false);
assert.deepEqual(liveSummaryState(initialScope,nextRequest,prior,true),{state:'ready',data:prior.data,refreshing:true,loadedAt:1000,settledReload:0});
assert.equal(liveSummaryState(initialScope,nextRequest,prior,false).state,'loading');
for(const [access,params] of [[{...testAccess,id:'officer-2'},testParams],[{...testAccess,role:'National Analyst'},testParams],[{...testAccess,permissions:{view_intelligence:false}},testParams],[{...testAccess,geographic_scope:'Province',province:'Jawa Barat'},testParams],[testAccess,{...testParams,region:'Bali'}],[testAccess,{...testParams,topic:'Public Concern'}]]){
 const scope=liveSummaryScopeKey(access,params);
 assert.notEqual(scope,initialScope);
 assert.deepEqual(liveSummaryState(scope,liveSummaryRequestKey(scope,1),prior,true),{state:'loading'});
}
assert.deepEqual(liveSummaryState(null,null,prior,true),{state:'idle'});
assert.equal(liveSummaryState(initialScope,nextRequest,{scopeKey:initialScope,key:nextRequest,reload:1,error:'READ_FAILED'},true).data,undefined);
assert.equal(liveSummaryState(initialScope,nextRequest,{scopeKey:initialScope,key:nextRequest,reload:1,error:'READ_FAILED'},true).state,'error');
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:59000}),false);
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:61000}),true);
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:61000,loading:true}),false);
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:61000,refreshing:true}),false);
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:3000,retryDueAt:2000}),true);
assert.equal(shouldRefreshOnReturn({hiddenAt:1000,now:3000,error:true}),true);
assert.ok(electoralWorkspace.includes('main.settledReload??reload')&&electoralWorkspace.includes('result.settledReload??reload'));
assert.ok(electoralWorkspace.includes('shouldRefreshOnReturn')&&!electoralWorkspace.includes('No substitute figures are shown.'));
assert.ok(electoralWorkspace.includes('!generationBusy&&!refreshing'));
console.log('PASS same-scope background refresh, authorization/filter changes clear data, quick tab switches skip scans');
assert.ok(electoralWorkspace.includes("electoralCoverageStats(result.state==='ready'?current:null)"));
assert.ok(electoralWorkspace.includes("T('Source mentions','Penyebutan sumber'),stats.relatedRecords")&&electoralWorkspace.includes("T('Officer Reviewed','Ditinjau petugas'),stats.officerReviewed")&&electoralWorkspace.includes("T('Potential Violation','Potensi Pelanggaran'),stats.potentialViolation"));
assert.ok(electoralWorkspace.includes('electoral-regions-mentioned')&&electoralWorkspace.includes('fmt(regionalCoverage(summary,allowed)?.mentions)'));
const electoralMapCanvas=electoralWorkspace.slice(electoralWorkspace.indexOf('data-testid="electoral-map-canvas"'),electoralWorkspace.indexOf('aria-live="polite"',electoralWorkspace.indexOf('data-testid="electoral-map-canvas"')));
assert.ok(electoralMapCanvas.includes('absolute bottom-2 left-2')&&electoralMapCanvas.includes('electoral-regions-mentioned'));
assert.ok(electoralWorkspace.includes("drawer?.kind==='all'?'all'"));
assert.ok(!electoralWorkspace.includes('electoral-review-alerts')&&!electoralWorkspace.includes('Human Review alerts')&&!electoralWorkspace.includes('current?.review_alerts')&&!electoralWorkspace.includes("drawer?.kind==='alerts'")&&!electoralWorkspace.includes("open('alerts'"));
// The removed alert counter must not leave a free variable in the source breakdown.
assert.ok(!/\balerts\b/i.test(electoralWorkspace)&&!electoralWorkspace.includes('Separate review alerts')&&!electoralWorkspace.includes('Peringatan tinjauan terpisah'),'No removed alerts reference may survive in Electoral Intelligence');
const electoralSupervision=electoralWorkspace.slice(electoralWorkspace.indexOf("aria-label={T('Electoral Intelligence & Supervision'"),electoralWorkspace.indexOf('<section id="electoral-priorities"',electoralWorkspace.indexOf("aria-label={T('Electoral Intelligence & Supervision'")));
assert.ok(!electoralSupervision.includes('electoral-source-breakdown')&&!electoralSupervision.includes('Selected coverage')&&!electoralSupervision.includes('Province associations')&&!electoralSupervision.includes('Officer-classified'));
assert.ok(electoralSupervision.includes('Intelligence Overview')&&electoralSupervision.includes(' - {overviewName}')&&electoralSupervision.includes('What the sources discuss'));
assert.ok(electoralSupervision.includes('font-bold text-[22px] leading-snug break-words border-b-[1.5px] border-[#c1cbd4] pb-3'));
assert.ok(!electoralSupervision.includes('View intelligence details')&&!electoralSupervision.includes('View related intelligence'));
assert.ok(!electoralWorkspace.includes('Coverage, not risk.')&&!electoralWorkspace.includes('Mentions by province'));
assert.ok(!electoralWorkspace.includes('One-time test update available, even without new posts.')&&!electoralSupervision.includes('AI-generated draft · not a legal finding')&&!electoralSupervision.includes('Based on a bounded selection of'));
const footer=electoralWorkspace.slice(electoralWorkspace.indexOf('data-testid="electoral-map-footer"'),electoralWorkspace.indexOf('</section>',electoralWorkspace.indexOf('data-testid="electoral-map-footer"')));
assert.ok(footer.includes('Select a province to explore related intelligence.')&&footer.includes('data-testid="electoral-map-legend"')&&footer.indexOf('Select a province to explore related intelligence.')<footer.indexOf('data-testid="electoral-map-legend"')&&footer.includes('Recorded jurisdiction'));
assert.ok(electoralWorkspace.includes('Map attribution')&&electoralWorkspace.includes('CC BY 4.0'));
assert.ok(electoralSupervision.indexOf('electoral-ai-overview-paragraph')<electoralSupervision.indexOf('electoral-generated-time')&&electoralSupervision.indexOf('electoral-generated-time')<electoralSupervision.indexOf('What the sources discuss')&&electoralSupervision.indexOf('What the sources discuss')<electoralSupervision.indexOf("T('View Evidence'")&&electoralSupervision.indexOf("T('View Evidence'")<electoralSupervision.indexOf('data-testid="electoral-generate"'));
const {electoralWibTimestamp,electoralWibBounds}=await import('../src/lib/electoralWib.mjs');
assert.equal(electoralWibTimestamp('2026-12-17T03:23:00Z'),'2026-12-17 10:23 WIB');
assert.equal(electoralWibTimestamp('2026-12-17T07:59:00Z'),'2026-12-17 14:59 WIB');
assert.deepEqual(electoralWibBounds('14d','','',new Date('2026-12-17T18:00:00Z')),{date_from:'2026-12-05',date_to:'2026-12-18'});
assert.equal(electoralWibTimestamp('2026-12-17T18:15:00+00:00'),'2026-12-18 01:15 WIB');
assert.equal(electoralWibTimestamp('2026-12-17T12:00:00+08:00'),'2026-12-17 11:00 WIB');
assert.equal(electoralWibTimestamp('2026-12-17T03:23:00'),'2026-12-17 10:23 WIB');
assert.equal(electoralWibTimestamp('2026-12-17'),'2026-12-17');
assert.equal(electoralWibTimestamp('unknown'),null);
assert.deepEqual(electoralWibBounds('7d','','',new Date('2026-12-17T18:00:00Z')),{date_from:'2026-12-12',date_to:'2026-12-18'});
assert.deepEqual(electoralWibBounds('custom','2026-12-17','2026-12-18'),{date_from:'2026-12-17',date_to:'2026-12-18'});
assert.ok(electoralWorkspace.includes('electoralWibTimestamp(r.published_at)')&&electoralWorkspace.includes('Resets at 07:00 WIB.')&&!electoralWorkspace.includes('UTC'));
console.log('PASS compact electoral map legend, overview order, and WIB timestamp/reporting filter');
assert.ok(electoralSupervision.includes('electoral-province')&&!electoralWorkspace.includes('All authorized regions'));
assert.ok(electoralWorkspace.includes('electoralRegionalColors[regionalBand(n)]')&&electoralWorkspace.includes('electoralRegionalColors.map'));
assert.ok(electoralWorkspace.includes('r.ai_screening')&&electoralWorkspace.includes('r.officer_review')&&electoralWorkspace.includes('Open Human Review'));
assert.ok(electoralWorkspace.includes('current?.additional_violation_insights')&&electoralWorkspace.includes("drawer?.kind==='pendingViolation'?'additional_violation'"));
assert.ok(electoralWorkspace.includes('View eligible pending evidence')&&!electoralWorkspace.includes('electoral-pending-violation-insight'));
console.log('PASS Electoral Intelligence saved AI, current officer decisions, eligible pending evidence and evidence wiring');

const situationAnalysis=read('../src/components/intel/ElectoralSituationAnalysis.jsx');
assert.ok(electoralSupervision.indexOf('Intelligence Overview')<electoralSupervision.indexOf('<ElectoralSituationAnalysis compact')&&electoralSupervision.indexOf('<ElectoralSituationAnalysis compact')<electoralSupervision.indexOf('What the sources discuss'));
assert.equal((electoralWorkspace.match(/<ElectoralSituationAnalysis /g)||[]).length,1);
assert.ok(!electoralWorkspace.includes('<ExecutiveSituationBriefing')&&electoralSupervision.includes('<RegionalProvinceCombobox large'));
const electoralPriorityPanel=electoralWorkspace.slice(electoralWorkspace.indexOf('<section id="electoral-priorities"'),electoralWorkspace.indexOf('<dialog ref={dialogue}'));
const generatedPriority=read('../src/components/intel/ElectoralGeneratedPriority.jsx');
assert.ok(electoralPriorityPanel.includes('border-b border-slate-200 flex flex-wrap gap-3 items-center px-4 py-4'));
assert.ok(electoralPriorityPanel.includes('rounded-lg bg-[#f9e8e9] text-[#a52a2f] p-2.5')&&electoralPriorityPanel.includes('text-xl font-semibold text-[#a52a2f]'));
assert.ok(electoralPriorityPanel.includes('<ListChecks size={24}/>')&&electoralPriorityPanel.includes('Explore all records')&&electoralPriorityPanel.includes('<ElectoralGeneratedPriority'));
assert.ok(!electoralWorkspace.includes("aria-label={T('Additional Violation Insights'")&&electoralPriorityPanel.includes('excluded from operational totals'));
assert.ok(generatedPriority.includes('lg:grid-cols-2')&&generatedPriority.includes('Array.from({length:3}')&&generatedPriority.includes('Array.from({length:2}'));
assert.ok(generatedPriority.includes("T('Priority','Prioritas')")&&generatedPriority.includes("T('For Your Information','Buat Diketahui')"));
assert.ok(generatedPriority.includes('<PopoverTrigger asChild>')&&!generatedPriority.includes('onMouseEnter'));
assert.ok(generatedPriority.includes('card.intelligence[language]')&&generatedPriority.includes('card.why[language]'));
assert.ok(generatedPriority.includes("T('AI assessment','Penilaian AI')")&&!generatedPriority.includes("T('Source mentions: '"));
assert.ok(generatedPriority.includes('Location mentioned by sources; not a verified jurisdiction.')&&generatedPriority.includes('Human Review required before case preparation.'));
assert.ok(generatedPriority.includes('<Popover open={open} onOpenChange={setOpen}>')&&generatedPriority.includes('<PopoverTrigger asChild>')&&generatedPriority.includes('collisionPadding={12}')&&generatedPriority.includes('Close recommended actions'));
assert.ok(generatedPriority.includes('list-none divide-y divide-[#c1cbd4]')&&generatedPriority.includes('aria-hidden="true" className="flex h-6 w-6 shrink-0'));
assert.ok(generatedPriority.includes('priority&&<RecommendedActionsPopover')&&!generatedPriority.includes('function ActionsPopover('));
assert.ok(generatedPriority.includes('rounded-lg border-[1.5px] border-[#c1cbd4] bg-slate-50 p-3')&&generatedPriority.includes('sm:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]'));
console.log('PASS compact Electoral priority card, AI assessment label, source location context, and structured responsive recommended actions');
assert.ok(electoralWorkspace.includes("const electoralPanel='rounded-[10px] border border-slate-200 bg-white min-w-0'"));
assert.ok(electoralWorkspace.includes('rounded-lg border-[1.5px] border-[#c1cbd4] bg-[#f0f5f6]')&&electoralWorkspace.includes('border-t-[1.5px] border-[#c1cbd4] bg-white/90'));
assert.ok(electoralSupervision.includes('rounded-lg border-[1.5px] border-[#c1cbd4] p-3 space-y-3'));
assert.ok(generatedPriority.includes("const panel='rounded-[10px] border-2 border-[#b9c4ce] bg-white min-w-0'")&&generatedPriority.includes("border-t-[1.5px] border-[#c1cbd4] pt-3 space-y-3"));
assert.ok(generatedPriority.includes("className={panel+' flex flex-col gap-3 p-4'")&&generatedPriority.includes("perspective={perspective}"));
console.log('PASS staging intelligence panel outlines with retained map and overview separation, priority card and popover dividers');

const periodGeneration=readFileSync(new URL('../src/lib/electoralPeriodGeneration.mjs',import.meta.url),'utf8');
assert.ok(electoralWorkspace.includes('generateElectoralBriefing')&&periodGeneration.includes('signature:ai.signature')&&electoralWorkspace.includes('generated.output.overview.paragraph1'));
assert.ok(electoralWorkspace.includes('generatedDrawer')&&electoralWorkspace.includes('signature={ai?.signature} selection={scopedParams}')&&generatedPriority.includes('IntelligenceAssignmentPanel'));
console.log('PASS bilingual manual generation, two-by-two grid, recommendation popover and evidence handoff');
assert.ok(electoralWorkspace.includes("ai?.status==='BUSY'")&&electoralWorkspace.includes("ai?.status==='COOLDOWN'")&&electoralWorkspace.includes("ai?.status==='DAILY_LIMIT'"));
assert.ok(periodGeneration.includes('error?.data?.detail?.code')&&electoralWorkspace.includes('PROVIDER_LIMIT:')&&electoralWorkspace.includes('OUTPUT_VALIDATION:'));
assert.ok(electoralWorkspace.includes("['BUSY','COOLDOWN'].includes(availabilityStatus)")&&electoralWorkspace.includes("if(document.visibilityState==='visible')setReload(r=>r+1)"));
assert.ok(!electoralWorkspace.includes('Reopen this view to check availability before retrying.'));
assert.ok(electoralWorkspace.includes("ai?.test_refresh?.status==='READY'")&&periodGeneration.includes("test_refresh:!!refresh")&&electoralWorkspace.includes("Update Intelligence (Test)"));
assert.ok(generatedPriority.includes("AI_PRIORITY_REVIEW_REQUIRED")&&generatedPriority.includes("Human Review required"));
assert.ok(electoralWorkspace.includes("r.source_stage==='OFFICER_REVIEWED'")&&electoralWorkspace.includes("Human Review required before case preparation"));
console.log('PASS distinct generation availability, one-time test refresh, safe failure messages, read-only refresh');
const {generateElectoralPeriods,electoralGenerationSelections}=await import('../src/lib/electoralPeriodGeneration.mjs');
const batchNow=new Date('2026-12-17T18:00:00Z');
const batchParams={date_from:'2026-09-20',date_to:'2026-12-18',electoral_workspace:true,electoral_compact:true,topic:'Money Politics',region:'Jawa Tengah',region_basis:'either'};
const windows=electoralGenerationSelections({period:'90d',params:batchParams,now:batchNow});
assert.deepEqual(windows.map(w=>[w.period,w.params.date_from,w.params.date_to]),[
 ['7d','2026-12-12','2026-12-18'],['30d','2026-11-19','2026-12-18'],['90d','2026-09-20','2026-12-18'],['all',undefined,undefined]
]);
assert.ok(windows.every(w=>w.params.region===batchParams.region&&w.params.topic===batchParams.topic&&w.params.region_basis==='either'&&w.params.electoral_compact));
const windowKey=p=>p.date_from||'all';
const cachedWindows=new Map(),calls=[],readCalls=[],progress=[];
let activeCalls=0;
const readWindow=async p=>{
 const k=windowKey(p);readCalls.push(k);
 return {complete:true,operations:{ai_briefing:{can_generate:true,enabled:true,signature:'signature-'+k,status:cachedWindows.has(k)?'CURRENT':'READY',test_refresh:{status:'READY'}}}};
};
const generateWindow=async body=>{
 assert.equal(++activeCalls,1,'provider requests must be serial');
 const k=windowKey(body);assert.equal(body.signature,'signature-'+k);
 assert.equal(body.region,'Jawa Tengah');assert.equal(body.topic,'Money Politics');
 assert.equal(body.test_refresh,false);calls.push(body);
 await Promise.resolve();cachedWindows.set(k,body);activeCalls--;
 return {status:'GENERATED'};
};
const batchOptions={period:'90d',params:batchParams,now:batchNow,read:readWindow,generate:generateWindow,onProgress:p=>progress.push(p)};
assert.deepEqual((await generateElectoralPeriods(batchOptions)).map(p=>p.status),Array(4).fill('GENERATED'));
assert.equal(calls.length,4);assert.equal(readCalls.length,4);
assert.equal(calls[3].date_from,null);assert.equal(calls[3].date_to,null);
assert.deepEqual(progress.map(p=>[p.index,p.total]),[[0,4],[1,4],[2,4],[3,4]]);
// Switching filter uses the exact same saved windows; retrying does not spend
// quota on a window already cached.
assert.deepEqual((await generateElectoralPeriods({...batchOptions,period:'7d'})).map(p=>p.status),Array(4).fill('CURRENT'));
assert.equal(calls.length,4);
let refreshCalls=0;
const refreshResult=await generateElectoralPeriods({...batchOptions,period:'30d',testRefresh:true,generate:async body=>{
 assert.equal(body.date_from,'2026-11-19');assert.equal(body.test_refresh,true);refreshCalls++;
 return {status:'GENERATED'};
}});
assert.equal(refreshCalls,1);assert.equal(refreshResult[1].status,'GENERATED');
const partial=await generateElectoralPeriods({...batchOptions,
 read:async p=>{const k=windowKey(p);return {complete:true,operations:{ai_briefing:{can_generate:true,enabled:true,signature:'signature-'+k,status:k==='all'?'DAILY_LIMIT':k==='2026-12-12'?'NO_DATA':k==='2026-11-19'?'UPDATED_DATA':'READY'}}}},
 generate:async body=>{if(body.date_from==='2026-11-19')throw {status:409};return {status:'GENERATED'}}
});
assert.deepEqual(partial.map(p=>p.status),['NO_DATA','FAILED','GENERATED','FAILED']);
assert.equal(partial[1].httpStatus,409);assert.equal(partial[3].code,'DAILY_LIMIT');
assert.deepEqual(electoralGenerationSelections({period:'custom',params:batchParams,now:batchNow}),[{period:'custom',params:batchParams}]);
let forbiddenReads=0;
const denied=await generateElectoralPeriods({...batchOptions,read:async()=>{forbiddenReads++;throw {status:403}},generate:()=>assert.fail('Unauthorized provider call')});
assert.equal(forbiddenReads,1);assert.ok(denied.every(p=>p.httpStatus===403&&p.status==='FAILED'));
const cancellation=new AbortController();
assert.deepEqual(await generateElectoralPeriods({...batchOptions,signal:cancellation.signal,read:async()=>{cancellation.abort();return {}},generate:()=>assert.fail('Aborted provider call')}),[]);
assert.ok(electoralWorkspace.includes('generateElectoralPeriods({period,params:scopedParams')&&electoralWorkspace.includes('electoral-generation-report')&&electoralWorkspace.includes("period!=='custom'&&['CURRENT','NO_DATA'].includes(ai.status)"));
console.log('PASS one-click generation of all four exact WIB periods, cache reuse, partial failures, custom scope, permissions and cancellation');

assert.ok(electoralWorkspace.includes("open('case',{caseKey})")&&electoralWorkspace.includes("drawer?.kind==='case'?'case'"));
assert.ok(situationAnalysis.includes('ELECTORAL_TWO_PARAGRAPH_BRIEFING_V1')&&situationAnalysis.includes('onEvidence(part.caseKey)')&&situationAnalysis.includes('paragraphs.length===2'));
assert.ok(situationAnalysis.includes('text-justify text-slate-800')&&situationAnalysis.includes('electoral-situation-paragraph')&&!situationAnalysis.includes('electoral-situation-observation')&&!situationAnalysis.includes('What remains unclear:'));
console.log('PASS compact two-paragraph Electoral Situation Briefing with exact source links');

const feedbackModel=await import('../src/lib/bawasluFeedback.mjs');
const feedbackPage=read('../src/pages/BawasluIntelligencePage.jsx');
const feedbackBucket={records:2,reviewed:1,sentiments:{POSITIVE:1,NEGATIVE:1,NEUTRAL:0,UNCLASSIFIED:0}};
const landscape={totals:feedbackBucket,topics:{complaints:{...feedbackBucket,subtopics:{followup:feedbackBucket}},access:{records:1,reviewed:0,sentiments:{NEUTRAL:1}}},regions:{32:feedbackBucket},offices:{},unattributed:{records:0}};
assert.equal(feedbackModel.dominant(feedbackBucket),'MIXED');
assert.equal(feedbackModel.share(feedbackBucket,'NEGATIVE'),50);
assert.deepEqual(feedbackModel.SENTIMENTS,['POSITIVE','NEGATIVE','NEUTRAL']);
const missingSentiment={records:10,sentiments:{POSITIVE:2,NEGATIVE:1,NEUTRAL:0,UNCLASSIFIED:7}};
assert.equal(feedbackModel.classifiedSentimentCount(missingSentiment),3);
assert.equal(feedbackModel.dominant(missingSentiment),'POSITIVE');
assert.equal(Math.round(feedbackModel.share(missingSentiment,'POSITIVE')),67);
assert.equal(feedbackModel.share(missingSentiment,'UNCLASSIFIED'),0);
assert.equal(feedbackModel.dominant({records:5,sentiments:{UNCLASSIFIED:5}}),'NONE');
assert.equal(feedbackModel.dominant({records:10,sentiments:{POSITIVE:2,NEGATIVE:2,UNCLASSIFIED:6}}),'MIXED');
assert.equal(feedbackModel.dominant({records:3,sentiments:{NEUTRAL:3}}),'NEUTRAL');
assert.equal(feedbackModel.feedbackNarrative({totals:{records:5,sentiments:{UNCLASSIFIED:5}}},'en','Indonesia')[0].includes('No saved sentiment result is available.'),true);
assert.equal(feedbackModel.orderedTopics(landscape)[0].key,'complaints');
assert.equal(feedbackModel.orderedTopics(landscape,'complaints')[0].sub,'followup');
const tiles=feedbackModel.treemap(feedbackModel.orderedTopics(landscape));
assert.ok(Math.abs(tiles.reduce((n,t)=>n+t.w*t.h,0)-10000)<0.01);
assert.equal(feedbackModel.feedbackNarrative(landscape,'en','Indonesia').length,2);
assert.equal(feedbackModel.feedbackNarrative(landscape,'id','Indonesia').length,2);
assert.deepEqual(feedbackModel.feedbackNarrative(null,'en','Indonesia'),[]);
assert.ok(electoralWorkspace.includes("if(section==='bawaslu')return <BawasluIntelligencePage/>"));
assert.ok(feedbackPage.includes('bawaslu_workspace:true')&&feedbackPage.includes("detail_view:'reputation'")&&feedbackPage.includes('feedback_office'));
assert.ok(feedbackPage.includes("r.source_stage==='AI_TOPIC_CLASSIFIED'")&&feedbackPage.includes("r.source_stage==='AI_REVIEW_REQUIRED'"));
assert.deepEqual(Object.keys(feedbackModel.TOPICS),['integrity','complaints','supervision','transparency','information','access','education','credibility','unclassified','pending']);
assert.equal(feedbackModel.topicLabel('credibility','en'),'Institutional Credibility');
assert.equal(feedbackModel.topicLabel('integrity','id','ethics'),'Etika petugas');
assert.ok(feedbackPage.includes("classifyBawasluTopics({...date,signature:classification.signature})")&&feedbackPage.includes('},[automaticKey]);')&&!feedbackPage.includes('bawaslu-classify-topics')&&!feedbackPage.includes('records per click'));
const {autoClassificationKey,topicClassificationKey}=await import('../src/lib/bawasluTopicAutomation.mjs');
const autoAccess={id:'admin-1'},autoStatus={enabled:true,can_generate:true,status:'READY',pending_records:24,signature:'a'.repeat(64)};
const autoContext={access:autoAccess,classification:autoStatus,visible:true,ready:true,active:false,attempted:new Set()};
const autoKey=autoClassificationKey(autoContext);
assert.equal(autoKey,topicClassificationKey(autoAccess,autoStatus));
for(const change of [{visible:false},{ready:false},{active:true},{access:{}},{attempted:new Set([autoKey])},
 {classification:{...autoStatus,enabled:false}},{classification:{...autoStatus,can_generate:false}},
 {classification:{...autoStatus,status:'BUSY'}},{classification:{...autoStatus,status:'CURRENT',pending_records:0}},
 {classification:{...autoStatus,status:'DAILY_LIMIT'}},{classification:{...autoStatus,status:'COOLDOWN'}},
 {classification:{...autoStatus,signature:'invalid'}}])assert.equal(autoClassificationKey({...autoContext,...change}),null);
assert.notEqual(autoClassificationKey({...autoContext,attempted:new Set([autoKey]),classification:{...autoStatus,signature:'b'.repeat(64),pending_records:5}}),null);
assert.notEqual(topicClassificationKey({id:'admin-2'},autoStatus),autoKey);
assert.ok(feedbackPage.includes('Public Feedback Landscape')&&feedbackPage.includes('Priority intelligence & actions')&&feedbackPage.includes('leading-relaxed text-left text-slate-800')&&feedbackPage.includes('rep-overview-prose'));
assert.ok(!feedbackPage.includes('No substitute figures are shown.')&&feedbackPage.includes('signature={ai?.signature} selection={scopedParams}')&&generatedPriority.includes('IntelligenceAssignmentPanel'));
assert.ok(feedbackPage.includes('retainOnRefresh:true')&&feedbackPage.includes('shouldRefreshOnReturn')&&feedbackPage.includes('main.settledReload??reload'));
console.log('PASS authorized BAWASLU feedback projection UI, treemap, sentiment, bilingual briefing and evidence selection and Case Management handoff');

// BAWASLU overview keeps the briefing and scoped sentiment together; evidence remains accessible from priorities and offices.
const feedbackOverview=feedbackPage.slice(feedbackPage.indexOf('<aside className='),feedbackPage.indexOf('</aside>'));
assert.ok(feedbackOverview.includes('Intelligence Overview'));
assert.ok(feedbackOverview.indexOf('overview.map(')>=0&&feedbackOverview.indexOf("T('Public sentiment'")>feedbackOverview.indexOf('overview.map('));
assert.equal((feedbackPage.match(/T\('Public sentiment'/g)||[]).length,1);
for(const removed of ["What the sources discuss","View supporting evidence","View related intelligence"])assert.ok(!feedbackOverview.includes(removed),removed);
assert.ok(feedbackPage.includes("T('View Evidence'")&&feedbackPage.includes("T('Prepare follow-up'")&&feedbackOverview.includes("T('Referenced BAWASLU offices'"));
assert.ok(feedbackPage.includes('generated.output.overview.paragraph1[lang],generated.output.overview.paragraph2[lang]'));
assert.ok(feedbackPage.includes('generateBawasluBriefing({')&&feedbackPage.includes("['READY','UPDATED_DATA'].includes(ai.status)")&&feedbackPage.includes('signature:ai.signature'));
assert.ok(feedbackPage.includes('perspective="reputation"')&&feedbackPage.includes('drawer.card.evidence_ids.map(k=>generated.evidence[k])'));
const bawasluGeneratedPriority=read('../src/components/intel/ElectoralGeneratedPriority.jsx');
assert.ok(bawasluGeneratedPriority.includes("perspective==='reputation'")&&bawasluGeneratedPriority.includes('bawaslu-generated-grid')&&bawasluGeneratedPriority.includes('office_references'));
assert.ok(bawasluGeneratedPriority.includes('Recommended Actions')&&bawasluGeneratedPriority.includes('Why It Matters')&&bawasluGeneratedPriority.includes('Prepare Assignment')&&bawasluGeneratedPriority.includes('canPrepareAssignment'));
assert.ok(feedbackOverview.indexOf('bawaslu-overview-paragraph')<feedbackOverview.indexOf('bawaslu-generated-time')&&feedbackOverview.indexOf('bawaslu-generated-time')<feedbackOverview.indexOf("T('Public sentiment'")&&feedbackOverview.indexOf("T('Public sentiment'")<feedbackOverview.indexOf("T('View Evidence'")&&feedbackOverview.indexOf("T('View Evidence'")<feedbackOverview.indexOf('data-testid="bawaslu-generate"'));
assert.ok(feedbackPage.includes('electoralWibBounds(period,from,to)')&&feedbackPage.includes('electoralWibTimestamp(r.published_at)')&&feedbackPage.includes('electoralWibTimestamp(generated.generated_at)')&&feedbackPage.includes('Resets at 07:00 WIB.')&&!feedbackPage.includes('UTC'));
for(const removed of ['Records processed by AI in reporting period','Color represents dominant saved sentiment, not risk.','AI-generated draft · public perceptions','AI generated','Based on saved AI sentiment and current valid officer corrections.','Tile size reflects exclusive primary topics','SENTIMENT_COLORS.UNCLASSIFIED'])assert.ok(!feedbackPage.includes(removed),removed);
assert.ok(feedbackPage.includes("CURRENT:''")&&feedbackPage.includes("})[ai?.status]??T("));
assert.ok(feedbackPage.includes('Map attribution')&&feedbackPage.includes('CC BY 4.0')&&feedbackPage.includes('<details className="absolute left-2 top-2 z-20">'));
assert.ok(feedbackPage.includes("const panel='rounded-[10px] border border-slate-200 bg-white min-w-0'")&&feedbackPage.includes('border-b border-slate-200')&&feedbackOverview.includes('border-[1.5px] border-[#c1cbd4]'));
assert.ok(!bawasluGeneratedPriority.includes("T('Office references: '")&&bawasluGeneratedPriority.includes("className=\"inline-flex shrink-0 items-center rounded-full bg-amber-50 px-2 py-1 font-semibold text-amber-800\">{T('AI assessment','Penilaian AI')}"));
console.log('PASS compact BAWASLU overview, actual WIB conversion, classified-only sentiment, shared priority template and evidence navigation');

// Run the reputation landscape checks in the existing DEV2 CI regression suite.
await import('./test-reputation-landscape-dev2.mjs');

await import('./test-case-desk.mjs');

await import('./test-electoral-expected-coverage.mjs');
