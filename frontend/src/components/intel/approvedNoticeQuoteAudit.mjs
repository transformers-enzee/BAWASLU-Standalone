// Read-only literal quotation diagnostics for an already approved institutional excerpt.
// This is not factual verification, an allegation detector, or a production decision.
export function inspectNoticeQuote(excerpt, answer) {
 if (typeof excerpt !== 'string' || !excerpt.trim()) return 'SOURCE_UNAVAILABLE';
 if (!answer || typeof answer !== 'object' || !Object.hasOwn(answer,'value')) return 'ANSWER_UNAVAILABLE';
 const {value,quote}=answer;
 if (value===null && quote===null) return 'NO_VALUE_OR_QUOTE';
 if (value===null || typeof value!=='string' || !value.trim() || typeof quote!=='string' || !quote.trim()) return 'INCOMPLETE_VALUE_QUOTE';
 return excerpt.includes(quote) ? 'EXACT_QUOTE_PRESENT' : 'QUOTE_NOT_FOUND';
}
export function auditApprovedNoticePair(approved,excerpt,results) {
 if (approved!==true || typeof excerpt!=='string' || !excerpt.trim() || !results?.reconciled || !results?.final) return null;
 const fields=Object.keys(results.reconciled);
 if (!fields.length) return null;
 const rows=fields.map(field=>({field,layer1:inspectNoticeQuote(excerpt,results.final.layer1?.[field]),layer2:inspectNoticeQuote(excerpt,results.final.layer2?.[field])}));
 return {rows,exactQuotes:rows.reduce((n,row)=>n+Number(row.layer1==='EXACT_QUOTE_PRESENT')+Number(row.layer2==='EXACT_QUOTE_PRESENT'),0),total:rows.length*2};
}
