import assert from 'node:assert/strict';
import {candidateReportingDays,candidateMentionTrend,candidateDateRange,candidateVolumeTrend,candidateSentimentDay,SENTIMENT_KEYS,SENTIMENT_COLORS} from '../src/components/intel/candidateIntelligenceTimeline.mjs';
import {buildCandidateExportSnapshot,createCandidateIntelligencePdf} from '../src/components/intel/candidateIntelligencePdf.mjs';

// Exactly N inclusive UTC calendar days. Gaps count as zero; old and
// future dates are excluded. The sparkline uses the same data as the main chart.
const expectedStarts={7:'2026-12-11',14:'2026-12-04',30:'2026-11-18',90:'2026-09-19'};
// Trend color uses every date in the selected window, not only the final two.
const expectedDirections={7:'up',14:'down',30:'up',90:'up'};
for(const period of [7,14,30,90]){
 const days=candidateReportingDays(period,'2026-12-17T10:00:00Z');
 assert.deepEqual(candidateDateRange(days),{start:expectedStarts[period],end:'2026-12-17',days:period});
 const {points,direction}=candidateMentionTrend([
  {date:'2026-09-18',mentions:99},{date:'2026-12-05',mentions:40},
  {date:'2026-12-16',mentions:4},{date:'2026-12-17',mentions:8},{date:'2026-12-18',mentions:99}
 ],days);
 assert.equal(points.length,period);
 assert.equal(points.reduce((n,v)=>n+v.mentions,0),period===7?12:52);
 assert.equal(points.at(-3).mentions,0);
 assert.equal(direction,expectedDirections[period]);
}
assert.equal(candidateMentionTrend([{date:'2026-12-16',mentions:4}],candidateReportingDays(7,'2026-12-17')).direction,'up');
const mix=candidateSentimentDay({sentiment_counts:{positive:3,neutral:1,negative:2}});
assert.equal(mix.classified,6);assert.equal(mix.positive,50);
assert.ok(Math.abs(mix.positive+mix.neutral+mix.negative-100)<1e-9);
assert.deepEqual(candidateSentimentDay({sentiment_counts:{positive:1,neutral:1,negative:0}}),{sentimentCounts:{positive:1,neutral:1,negative:0},classified:2,positive:50,neutral:50,negative:0,netSentiment:50});
assert.equal(mix.netSentiment,100/6);
assert.equal(candidateSentimentDay({sentiment_counts:{positive:0,neutral:1,negative:4}}).netSentiment,-80);
assert.equal(candidateSentimentDay({sentiment_counts:{positive:0,neutral:4,negative:0}}).netSentiment,0);
assert.equal(candidateSentimentDay({sentiment_counts:{positive:0,neutral:0,negative:1}}).netSentiment,-100);
assert.equal(candidateSentimentDay(null).netSentiment,null);
assert.equal(candidateSentimentDay(null).positive,null);
const engagementTrend=candidateVolumeTrend([{date:'2026-12-16',mentions:5,engagement:300,engagement_available_posts:5},{date:'2026-12-17',mentions:4,engagement:0,engagement_available_posts:0}],candidateReportingDays(7,'2026-12-17'),'engagement');
assert.equal(engagementTrend.points.at(-2).engagement,300);
assert.equal(engagementTrend.points.at(-1).engagement,null);
assert.equal(engagementTrend.direction,'up');
const filters={region:'Jawa Tengah',tier:'provincial',period:7,metric:'engagement',
 sort:'engagement',chartFocus:'Candidate Purbaya',hidden:['Other candidate']};
const rows=[{id:4,name:'Purbaya Yudhi Sadewa',portraitUrl:'https://example.invalid/stored-portrait.jpg',mentions:5,engagement:100,covered:true,
 violationStatus:'NO_VIOLATION_RECORDED',
 sentiments:{positive:1,neutral:3,negative:1},
 daily:[{date:'2026-12-16',mentions:5,engagement:100}]}];
const report={headline_en:'Saved evidence headline',summary_en:'Source-grounded summary',headline_id:'Judul ringkasan',summary_id:'Ringkasan sumber',briefing_evidence_ids:['987654321'],
 priorities:[{id:'priority-1',title_en:'Verified observation',title_id:'Observasi terverifikasi',finding_en:'Observed public discussion.',finding_id:'Percakapan publik yang diamati.',evidence_ids:['876543219']}]};
const ready={status:'ready',report,generated_at:'2026-12-16T12:00:00Z',model:'test'};
const view=buildCandidateExportSnapshot({
 language:'en',filters,rows,
 chart:[{date:'2026-12-16','4':100}],series:[{id:'4',name:'Candidate Purbaya',color:'#a52a2f'}],
 reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial',selectedDate:'2026-12-16'
});
assert.deepEqual(view.reportingRange,{start:'2026-12-10',end:'2026-12-16',days:7});
assert.equal(view.report.headline_en,'Saved evidence headline');
assert.equal(view.filters.region,'Jawa Tengah');
assert.equal(view.filters.metric,'engagement');
assert.equal(view.filters.chartFocus,'Candidate Purbaya');
assert.equal(view.selectedDate,'2026-12-16');
assert.equal(view.rows[0].sentiments.neutral,3);
assert.equal(view.rows[0].portraitUrl,rows[0].portraitUrl);
assert.equal(view.rows[0].status,'NO_VIOLATION_RECORDED');
assert.equal(view.chart[0]['4'],100);
assert.equal(view.series.length,1);
assert.equal(view.rows[0].engagement,100);
assert.deepEqual(view.filters.hidden,['Other candidate']);
// Switching the report filters must never leak an earlier scope's AI briefing.
const changed=buildCandidateExportSnapshot({...{
 language:'id',filters:{...filters,period:30},rows,chart:[],
 series:[],reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial'}});
assert.equal(changed.report,null);
assert.equal(changed.language,'id');
const missing=buildCandidateExportSnapshot({
 language:'en',filters,rows:[{...rows[0],covered:false,missing:true}],
 chart:[],series:[],reportState:{status:'missing'},reportScopeKey:'7|Jawa Tengah|provincial'});
assert.equal(missing.report,null);
assert.equal(missing.rows[0].engagement,null);
assert.equal(missing.rows[0].missing,true);
console.log('Candidate PDF export snapshot contract PASS');


// Render actual PDFs using a tiny local JPEG fixture. No network/image provider.
const fixture='data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAQDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDFooor0DiP/9k=';
const fixtureRows=Array.from({length:18},(_,index)=>({...rows[0],id:index+1,
 name:index===1?'QA Candidate Without Photo':'QA Candidate '+index,
 portraitUrl:index===1?null:index===2?'https://example.invalid/failure.jpg':rows[0].portraitUrl}));
for(const language of ['en','id']){
 const render=buildCandidateExportSnapshot({language,filters,rows:fixtureRows,chart:view.chart,
 series:view.series,reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial'});
 const seen=[];
 const pdf=await createCandidateIntelligencePdf(render,{loadPortrait:async url=>{
  seen.push(url);if(url.includes('failure'))throw Error('Missing photo');return fixture;
 }});
 assert.equal(seen.length,17);
 assert.ok(pdf.getNumberOfPages()>1,'Long overview must paginate');
 const printed=pdf.internal.pages.flat().join('\n');
 for(const text of (language==='en'?['Dec 10, 2026','Dec 16, 2026','Situation Briefing','Candidate Intelligence Trend','Candidate Intelligence Overview','Priority Intelligence & Actions']:['10 Des 2026','16 Des 2026','Ringkasan Situasi','Tren Intelijen Kandidat','Ringkasan Intelijen Kandidat','Prioritas Intelijen & Tindakan']))assert.ok(printed.includes(text),'Expected report text: '+text);
 for(const text of ['Applied filters','Filter yang diterapkan','Supporting saved post IDs','ID unggahan tersimpan pendukung','987654321','876543219','Jawa Tengah'])assert.ok(!printed.includes(text),'No filter/evidence ID in PDF: '+text);
 const bytes=Buffer.from(pdf.output('arraybuffer')).toString('latin1');
 assert.ok(bytes.startsWith('%PDF-'));
 assert.match(bytes,/\/Subtype\s*\/Image/,'Portrait must be embedded as image data');
 assert.ok(!bytes.includes('example.invalid'),'Original image URL must not appear in PDF');
}
const sentimentSnapshot=buildCandidateExportSnapshot({language:'en',filters:{...filters,metric:'sentiment'},rows,chart:[{date:'2026-12-16',...mix}],series:SENTIMENT_KEYS.map(key=>({id:key,name:key,color:SENTIMENT_COLORS[key]})),sentimentCandidate:'QA candidate',reportState:ready,reportScopeKey:'7|Jawa Tengah|provincial'});
const sentimentPdf=await createCandidateIntelligencePdf(sentimentSnapshot,{loadPortrait:async()=>fixture});
const sentimentPrinted=sentimentPdf.internal.pages.flat().join(' ');
assert.ok(sentimentPrinted.includes('QA candidate'));
assert.ok(sentimentPrinted.includes('Daily number of classified saved posts'));
assert.ok(sentimentPrinted.includes('Net sentiment'));
assert.ok(sentimentPrinted.includes('+100%')&&sentimentPrinted.includes('-100%'),'Signed PDF percentage axis remains fixed');
for(const key of SENTIMENT_KEYS)assert.ok(sentimentPrinted.includes(key));
const {landscapeScopeKey,landscapeResultFor,landscapeGenerationTargets,generateLandscapePeriods,matchingLandscapeReport}=await import('../src/components/intel/candidateLandscapePeriods.mjs');
const thirty={period_days:30,jurisdiction:'all',tier:'all'};
const seven={...thirty,period_days:7};
const cache={[landscapeScopeKey(thirty)]:ready};
assert.equal(landscapeResultFor(cache,thirty),ready);
assert.equal(landscapeResultFor(cache,seven).status,'loading');
assert.equal(landscapeResultFor(cache,{...thirty,jurisdiction:'Other'}).status,'loading');
const targets=landscapeGenerationTargets(thirty);
assert.deepEqual(targets.map(x=>x.period_days),[30,7,14,90]);
assert.ok(targets.every(x=>x.jurisdiction==='all'&&x.tier==='all'));
assert.deepEqual(landscapeGenerationTargets(thirty,[14,90]).map(x=>x.period_days),[14,90]);
const generated=[],progress=[],saved={};
let active=0;
const results=await generateLandscapePeriods(targets,async target=>{
 generated.push(target);active++;
 assert.equal(active,1,'Provider requests must be sequential');
 await Promise.resolve();active--;
 if(target.period_days===90)throw Error('Unavailable');
 if(target.period_days===14)return {...ready,report:{...ready.report,scope:thirty}};
 return {...ready,report:{...ready.report,scope:target,headline_en:'Report for '+target.period_days}};
},{onProgress:p=>progress.push(p),onResult:(target,result)=>{saved[landscapeScopeKey(target)]=result}});
assert.deepEqual(generated.map(x=>x.period_days),[30,7,14,90]);
assert.deepEqual(results.map(x=>x.status),['ready','ready','error','error']);
assert.equal(landscapeResultFor(saved,thirty).report.headline_en,'Report for 30');
assert.equal(landscapeResultFor(saved,seven).report.headline_en,'Report for 7');
assert.equal(landscapeResultFor(saved,{...thirty,period_days:14}).status,'loading');
assert.equal(progress.at(-1).done,4);
assert.equal(matchingLandscapeReport({...ready,report:{...ready.report,scope:seven}},thirty),false);
console.log('Candidate PDF real rendering and all-period generation contracts PASS');
