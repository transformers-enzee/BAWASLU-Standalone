// PDF entry point: orchestration only. Snapshot data, timeline calculations,
// pagination primitives and content sections have their own modules.
import {buildCandidateExportSnapshot,loadCandidatePortrait} from './candidateIntelligenceExportSnapshot.mjs';
import {CandidatePdfLayout,formatPdfRange} from './candidateIntelligencePdfLayout.mjs';
import {REPORT_TEXT,drawSituation,drawTrend,drawOverview,drawPriorities} from './candidateIntelligencePdfSections.mjs';
export {buildCandidateExportSnapshot,loadCandidatePortrait};

export async function createCandidateIntelligencePdf(snapshot,{loadPortrait=loadCandidatePortrait}={}){
 const {jsPDF}=await import('jspdf');
 const pdf=new jsPDF({orientation:'portrait',unit:'mm',format:'a4',compress:true});
 const lang=snapshot.language==='id'?'id':'en',locale=lang==='id'?'id-ID':'en-US',t=REPORT_TEXT[lang];
 const portraits=await Promise.all(snapshot.rows.map(async row=>{try{return row.portraitUrl?await loadPortrait(row.portraitUrl):null}catch{return null}}));
 const range=formatPdfRange(snapshot.reportingRange,locale);
 const generated=new Intl.DateTimeFormat(locale,{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date());
 const layout=new CandidatePdfLayout(pdf,{title:t.title,range,periodLabel:t.period+' ('+snapshot.reportingRange.days+' '+t.days+')',generatedLabel:t.generated,generated});
 drawSituation(layout,snapshot,t,lang,locale);
 drawTrend(layout,snapshot,t,lang,locale);
 drawOverview(layout,snapshot,t,lang,locale,portraits);
 drawPriorities(layout,snapshot,t,lang);
 layout.finish();
 return pdf;
}
export async function downloadCandidateIntelligencePdf(snapshot){
 const pdf=await createCandidateIntelligencePdf(snapshot);
 const lang=snapshot.language==='id'?'id':'en',f=snapshot.filters;
 const filename=['BAWASLU_Candidate_Intelligence',new Date().toISOString().slice(0,10),String(f.period)+'d',lang.toUpperCase()].join('_')+'.pdf';
 pdf.save(filename);
 return filename;
}
