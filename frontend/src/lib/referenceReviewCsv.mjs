// Draft non-personal reference metadata only. No captured evidence or individual records.
export function csvCell(value){
 const s=String(value??'');
 // Neutralize spreadsheet formula injection, including leading whitespace/control chars.
 const safe=/^[\s\u0000-\u001f]*[=+@-]/.test(s)? "'"+s:s;
 return '"'+safe.replaceAll('"','""')+'"';
}
export function referenceCsv(rows){
 const columns=['review_version','review_status','id','name_id','name_en','province_code','source_url','start_date','end_date','source_document','reviewer_comment'];
 return '\uFEFF'+[columns.map(csvCell).join(','),...rows.map(row=>columns.map(k=>csvCell(row[k])).join(','))].join('\r\n');
}
export function downloadReferenceCsv(rows,section){
 if(!['R02','R04','R06'].includes(section))throw Error('Unsupported reference section');
 const url=URL.createObjectURL(new Blob([referenceCsv(rows)],{type:'text/csv;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;a.download='BAWASLU-draft-'+section+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
