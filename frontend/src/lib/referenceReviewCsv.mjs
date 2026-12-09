// Draft non-personal reference metadata only. No captured evidence or individual records.
export function csvCell(value){
 const s=String(value??'');
 // Neutralize spreadsheet formula injection, including leading whitespace/control chars.
 const safe=/^[\s\u0000-\u001f]*[=+@-]/.test(s)? "'"+s:s;
 return '"'+safe.replaceAll('"','""')+'"';
}
export const REFERENCE_COLUMNS=Object.freeze(['review_version','review_status','id','name_id','name_en','province_code','source_url','start_date','end_date','source_document','review_digest','source_digest','record_digest','metadata_origin','recorded_review_date','promulgated_on','document_effective_date','metadata_gaps','reviewer_comment']);
export function referenceCsv(rows){
 const columns=REFERENCE_COLUMNS;
 return '\uFEFF'+[columns.map(csvCell).join(','),...rows.map(row=>columns.map(k=>csvCell(row[k])).join(','))].join('\r\n');
}
export function downloadReferenceCsv(rows,section){
 if(!['R02','R04','R06'].includes(section))throw Error('Unsupported reference section');
 const url=URL.createObjectURL(new Blob([referenceCsv(rows)],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='BAWASLU-draft-'+section+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export function neutralReviewCsv(pack){
 if(pack?.status!=='DRAFT_VISIBLE_REGRESSION_ONLY'||!Array.isArray(pack.cases)||pack.cases.length!==12)throw Error('Invalid neutral draft review pack');
 const columns=['dataset_version','dataset_digest','id','field','text','source_digest','draft_expected','draft_quote','review_status','reviewer_expected','reviewer_quote','reviewer_comment'];
 const rows=pack.cases.map(c=>({dataset_version:pack.version,dataset_digest:pack.digest,id:c.id,field:c.field,text:c.text,
   source_digest:c.source_digest,draft_expected:c.expected,draft_quote:c.quote,review_status:c.review_status}));
 return '\uFEFF'+[columns.map(csvCell).join(','),...rows.map(r=>columns.map(k=>csvCell(r[k])).join(','))].join('\r\n');
}
export function downloadNeutralReviewCsv(pack){
 const url=URL.createObjectURL(new Blob([neutralReviewCsv(pack)],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='neutral-notice-draft-review.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

/** First-pass reviewer worksheet: intentionally no authored answers, focus labels,
 * or model outputs. Visible fixtures are not a statistically blinded holdout. */
export function neutralIndependentReviewCsv(pack){
 if(pack?.status!=='DRAFT_VISIBLE_REGRESSION_ONLY'||!Array.isArray(pack.cases)||pack.cases.length!==12)throw Error('Invalid neutral draft review pack');
 const columns=['dataset_version','dataset_digest','id','field','text','source_digest','reviewer_decision','reviewer_value','reviewer_quote','reviewer_comment'];
 const rows=pack.cases.map(c=>({dataset_version:pack.version,dataset_digest:pack.digest,id:c.id,field:c.field,text:c.text,source_digest:c.source_digest}));
 return '\uFEFF'+[columns.map(csvCell).join(','),...rows.map(r=>columns.map(k=>csvCell(r[k])).join(','))].join('\r\n');
}
export function downloadNeutralIndependentReviewCsv(pack){
 const url=URL.createObjectURL(new Blob([neutralIndependentReviewCsv(pack)],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='neutral-notice-independent-first-pass.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
