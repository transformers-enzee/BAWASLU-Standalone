import {mockIssueRegression} from './mockIssueRegression.mjs';

export default function MockIssueRegression({isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 const r=mockIssueRegression();
 const pct=v=>v===null?'—':Math.round(v*100)+'%';
 return <details className="rounded border p-2 space-y-2" data-testid="mock-issue-regression">
  <summary className="cursor-pointer font-medium">{t('Fictional issue classification — scoring check','Klasifikasi masalah fiktif — pemeriksaan skor')}</summary>
  <p className="text-xs">{t('Eight invented classroom cases and mock rules, not actual electoral law. Both answer sets are prepared, not model outputs. No captured content, provider calls, or production decisions.','Delapan contoh latihan rekaan dan aturan simulasi, bukan hukum pemilu. Kedua set jawaban disiapkan, bukan keluaran model. Tanpa unggahan tersimpan, permintaan penyedia, atau keputusan produksi.')}</p>
  <p>{t('Prepared answer disagreements','Perbedaan jawaban disiapkan')}: {r.disagreements}/{r.layer1.count}</p>
  <div className="grid gap-2 sm:grid-cols-2">{[r.layer1,r.layer2].map((s,i)=><div key={i} className="rounded bg-slate-50 p-2 text-xs space-y-1">
   <strong>{i===0?t('Reference answers','Jawaban referensi'):t('Deliberate error set','Set kesalahan disengaja')}</strong>
   <p>{t('Status matches','Kecocokan status')}: {s.statusCorrect}/{s.count}</p><p>{t('Exact status and type matches','Kecocokan status dan tipe persis')}: {s.exactCorrect}/{s.count}</p><p>{t('Type precision / recall','Presisi / recall tipe')}: {pct(s.precision)} / {pct(s.recall)}</p><p>{t('Uncertainty matches','Kecocokan ketidakpastian')}: {s.uncertainCorrect}/{s.uncertainTotal}</p>
  </div>)}</div>
  {r.layer2.rows.filter(x=>!x.exact).map(x=><div key={x.id} className="border-t py-1 text-xs"><strong>{x.id}</strong><p>{x.text}</p><p>{t('Expected','Diharapkan')}: {x.expected.status} · {x.expected.types.join(', ')||'—'}</p><p>{t('Prepared answer','Jawaban disiapkan')}: {x.answer.status} · {x.answer.types.join(', ')||'—'}</p></div>)}
  <p className="text-xs">{t('Zero provider requests. These numbers validate scoring behavior only, not AI accuracy or violation detection.','Nol permintaan penyedia. Angka hanya memvalidasi perilaku skor, bukan akurasi AI atau deteksi pelanggaran.')}</p>
 </details>;
}
