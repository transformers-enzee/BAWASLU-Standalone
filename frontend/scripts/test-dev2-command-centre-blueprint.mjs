import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {briefingFacts,ranked,leaders,share,topicComposition,mergeAuditPage} from '../src/lib/commandCentreBriefing.mjs';
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8');
const ui=read('../src/components/intel/CommandCentreBlueprint.jsx'),route=read('../src/pages/SmartRadar.jsx');
assert.ok(route.includes('<CommandCentreBlueprint access={access} onLegacy='));
assert.ok(route.includes('<ManagementBriefings/>')&&route.includes('<SmartRadarViolationIntelligence access={access}/>'));
assert.ok(route.includes("setMode('legacy')"));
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
assert.ok(route.includes("useState('framework')")&&route.includes('<CommandCentreFramework access={access} onBaseline='));
assert.ok(route.includes('<CommandCentreBlueprint access={access} onLegacy='));
const {sections,intelligenceTypes,priorityRanks,filterIntelligence,canProposeAction,discoverySlots,preparationSlots}=await import('../src/lib/commandCentreFramework.mjs');
assert.deepEqual(sections.map(s=>s[0]),['situation','progress','priorities','focus','basis']);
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
assert.ok(framework.includes('Live evidence · read-only')&&framework.includes('Confirm & send to Action Desk'));
assert.ok(framework.includes('button disabled')&&framework.includes('onClick={onBaseline}'));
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
assert.ok(regional.includes('<OfficerReferenceDropdown testId="cc-regional-province"')&&regional.includes('options={choices} onChange={choose} searchable disabled={!allowed.length}'));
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
console.log('PASS province-linked intelligence drawer context, filter contract and cross-regional inclusion');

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
assert.ok(framework.includes('<ExecutiveSituationBriefing key=')&&framework.includes('current={current} status={status} operations={operations}'));
assert.ok(!framework.includes('Evidence groups to inspect'));
assert.ok(!executive.includes('Supporting intelligence'));
const ex={eligible_cases:5,direct_records:5,reviewed_cases:0,executive_briefing:{method:'SOURCE_PHRASE_AND_OFFICER_BASIS_V1',matched_records:3,unmatched_records:2,no_text_records:0,undated_records:0,themes:[{key:'voter_data',records:3}]}};
assert.ok(briefingPresentation(ex,true,'en').headline.includes('Voter registration'));
assert.ok(briefingPresentation(ex,true,'id').headline.includes('Pendaftaran'));
assert.equal(briefingPresentation({...ex,executive_briefing:null},true,'en'),null);
assert.equal(briefingPresentation({...ex,executive_briefing:{...ex.executive_briefing,themes:[]}},true,'en').focus,null);
console.log('PASS executive situation synthesis, no supporting shortcuts, bilingual and unavailable states');

assert.ok(executive.includes('generateCommandCentreBriefing')&&executive.includes('semantic?.can_generate'));
assert.ok(executive.includes('What BAWASLU should pay attention to')&&executive.includes('AI analytical draft'));
assert.ok(executive.includes('controller.abort()')&&executive.includes('attempted.current.add(key)'));
assert.ok(executive.includes('setTimeout(async()=>')&&executive.includes('semantic?.selection_key'));
assert.ok(!executive.includes('Generate AI briefing')&&!executive.includes('onClick={generate}'));
assert.ok(executive.includes('Analyzing intelligence')&&executive.includes('Preliminary screening'));
console.log('PASS opt-in automatic semantic generation, no button, and explicit fallback status');

assert.ok(executive.includes('Issues described in saved assessments'));
assert.ok(!executive.includes('briefingPresentation(')&&!executive.includes('theme-matched'));
assert.ok(framework.includes('records with reusable source-quoted annotations'));
console.log('PASS decision-oriented briefing, saved annotation fallback and method statistics moved to basis');

assert.ok(executive.includes('View supporting evidence')&&executive.includes('e.quote')&&executive.includes('e.id'));
console.log('PASS original source excerpts available on demand');

assert.ok(framework.includes('cc-data-coverage')&&framework.includes('cc-input-diagnostics')&&framework.includes('AI input readiness'));
console.log('PASS authorized read-only data coverage and input readiness display');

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
assert.ok(framework.includes('cc-unlabelled-quality')&&framework.includes('onClick={()=>openGroup(unlabelled)}'));
assert.ok(live.includes('sample.quote')&&live.includes('hideReference')&&live.includes('not a group-level finding'));
console.log('PASS evidence-gated priority presentation, topic-specific review guidance, and accessible unlabelled data');
