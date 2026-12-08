import {auditApprovedNoticePair} from './approvedNoticeQuoteAudit.mjs';

const labels={
 SOURCE_UNAVAILABLE:['Source unavailable','Sumber tidak tersedia'],
 ANSWER_UNAVAILABLE:['Answer unavailable','Jawaban tidak tersedia'],
 NO_VALUE_OR_QUOTE:['No value or quotation','Tanpa nilai atau kutipan'],
 INCOMPLETE_VALUE_QUOTE:['Incomplete value / quotation','Nilai / kutipan tidak lengkap'],
 EXACT_QUOTE_PRESENT:['Exact quotation present','Kutipan persis tersedia'],
 QUOTE_NOT_FOUND:['Quotation not found in excerpt','Kutipan tidak ditemukan dalam kutipan sumber']
};
export default function ApprovedNoticeQuoteAudit({approved,excerpt,results,isEnglish}){
 const report=auditApprovedNoticePair(approved,excerpt,results);
 if(!report)return null;
 const t=(en,id)=>isEnglish?en:id;
 return <details className="border rounded p-2 space-y-2" data-testid="approved-notice-quote-audit">
  <summary className="cursor-pointer font-medium">{t('Source quotation check','Pemeriksaan kutipan sumber')}</summary>
  <p>{report.exactQuotes}/{report.total} {t('final answers contain an exact source quotation','jawaban akhir memuat kutipan sumber persis')}</p>
  <p>{t('Literal text comparison only. A matching quotation does not establish that an answer is correct; an abstention can be appropriate. No new AI requests, no changes to model results.','Hanya perbandingan teks harfiah. Kutipan yang cocok tidak membuktikan jawaban benar; abstensi dapat tepat. Tanpa permintaan AI baru atau perubahan hasil model.')}</p>
  {report.rows.map(row=><div key={row.field} className="border-t pt-1"><strong>{row.field.replaceAll('_',' ')}</strong>{['layer1','layer2'].map((layer,i)=><p key={layer}>Layer {i+1}: {labels[row[layer]][isEnglish?0:1]}</p>)}</div>)}
 </details>;
}
