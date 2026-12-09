const labels={
 IMPROVED:['Improved','Membaik'],
 REGRESSED:['Regressed','Menurun'],
 MATCH_UNCHANGED:['Match unchanged','Kecocokan tetap'],
 MISMATCH_UNCHANGED:['Mismatch unchanged','Ketidakcocokan tetap']
};
export default function ApprovedNoticePhaseComparison({comparison,isEnglish}){
 if(comparison?.basis!=='APPROVED_REVIEWER_REFERENCE'||!comparison.layers?.layer1||!comparison.layers?.layer2)return null;
 const t=(en,id)=>isEnglish?en:id;
 return <details className="border rounded p-2 space-y-2" data-testid="approved-notice-phase-comparison">
  <summary className="cursor-pointer font-medium">{t('Initial vs final reviewer-reference matches','Kecocokan referensi peninjau awal vs akhir')}</summary>
  <p>{t('Actual model answers from this approved session compared with the preapproved reviewer references. These results are specific to this document, not general accuracy.','Jawaban model aktual dari sesi yang disetujui dibandingkan dengan referensi peninjau yang telah disetujui. Hasil khusus dokumen ini, bukan akurasi umum.')}</p>
  {['layer1','layer2'].map((layer,i)=>{const v=comparison.layers[layer];return <div key={layer} className="border-t pt-2 space-y-1">
   <strong>Layer {i+1}: {v.initial_matches}/{comparison.field_count} → {v.final_matches}/{comparison.field_count}</strong>
   <p>{v.improved} {t('improved','membaik')} · {v.regressed} {t('regressed','menurun')}</p>
   {Object.entries(v.fields).map(([field,f])=><p key={field}>{field.replaceAll('_',' ')}: {labels[f.change]?.[isEnglish?0:1]||'—'} · {f.followup_selected?t('Follow-up selected','Tindak lanjut dipilih'):t('No follow-up','Tanpa tindak lanjut')}</p>)}
  </div>})}
  <p>{t('No additional model requests. Session-only comparison; neither agreement nor a reference match establishes a legal finding.','Tanpa permintaan model tambahan. Perbandingan hanya untuk sesi ini; kesepakatan atau kecocokan referensi tidak menetapkan temuan hukum.')}</p>
 </details>
}
