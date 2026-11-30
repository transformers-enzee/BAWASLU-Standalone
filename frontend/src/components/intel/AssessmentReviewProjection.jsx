import {assessmentReviewView} from './assessmentReviewView.mjs';

const labels={
  ELECTORAL_OPERATIONS:['Electoral Operations','Operasi Pemilu'],
  BAWASLU_REPUTATION:['BAWASLU Reputation','Reputasi BAWASLU'],
  CLASSIFIED:['Classified','Terklasifikasi'],
  UNDETERMINED:['Undetermined','Belum dapat ditentukan'],
  EXCLUDED:['Excluded by projection','Dikecualikan oleh proyeksi'],
  POTENTIAL_VIOLATION:['Potential violation (preliminary)','Potensi pelanggaran (awal)'],
  NO_POTENTIAL_VIOLATION_IDENTIFIED:['No potential violation identified by screening','Tidak ada potensi pelanggaran yang teridentifikasi dalam penyaringan'],
  NOT_APPLICABLE:['Not applicable to this projection','Tidak berlaku pada proyeksi ini'],
  REPORTED_INCIDENT:['Reported incident (preliminary)','Insiden yang dilaporkan (awal)'],
  CURRENT:['Current','Saat ini'],
  HISTORICAL:['Historical','Historis'],
  UNKNOWN:['Unknown','Tidak diketahui'],
  POTENTIAL_VIOLATION_REVIEW_REQUIRED:['Potential signal requires evidence review','Sinyal potensi pelanggaran memerlukan tinjauan bukti'],
  UNSUPPORTED_SAVED_SIGNAL:['Saved signal lacks supported evidence or type','Sinyal tersimpan tidak memiliki bukti atau jenis yang didukung'],
  SIGNAL_RELEVANCE_CONFLICT:['Signal conflicts with relevance','Sinyal bertentangan dengan relevansi'],
  CATEGORY_UNDETERMINED:['Intelligence category undetermined','Kategori intelijen belum dapat ditentukan'],
  SCREENING_DATA_UNAVAILABLE:['Screening data unavailable','Data penyaringan tidak tersedia'],
  missing:['Assessment projection not available','Proyeksi penilaian tidak tersedia'],
  unsupported:['Assessment contract unsupported','Kontrak penilaian belum didukung'],
  invalid:['Assessment projection incomplete or inconsistent','Proyeksi penilaian tidak lengkap atau tidak konsisten']
};

export default function AssessmentReviewProjection({record,language,compact=false}){
  const T=(en,id)=>language==='id'?id:en;
  const label=key=>labels[key]?.[language==='id'?1:0]||T('Unknown','Tidak diketahui');
  const view=assessmentReviewView(record);
  if(view.availability!=='available')return <span data-testid={compact?'gate1-assessment-queue':'gate1-assessment-projection'} className="block text-xs text-slate-600">
    {label(view.availability)}. {T('No screening conclusion or publication authorization.','Tidak ada kesimpulan penyaringan atau izin publikasi.')}
  </span>;
  const categoryText=view.categories.map(label).join(' · ')||T('No supported category','Tidak ada kategori yang didukung');
  const attention=record?.requires_human_attention===true;
  if(compact)return <span className="block mt-1 space-y-1 text-xs" data-testid="gate1-assessment-queue">
    <span className="block text-slate-600">{categoryText}</span>
    <span className={'block '+(attention&&view.projectionReviewRequired?'font-semibold text-amber-800':'text-slate-600')}>{label(view.screening)}</span>
    {view.reasons.length>0&&<span className="block text-slate-600">{T('Projection review reasons','Alasan tinjauan proyeksi')}: {view.reasons.map(label).join(' · ')}</span>}
    <span className="block text-slate-500">{T('Preliminary; not a legal finding.','Awal; bukan temuan hukum.')}</span>
  </span>;
  return <section className="rounded-lg border border-slate-200 p-3 space-y-2 text-sm" data-testid="gate1-assessment-projection">
    <h4 className="font-semibold">{T('Saved intelligence projection (V1.1)','Proyeksi intelijen tersimpan (V1.1)')}</h4>
    <p className="text-xs text-slate-600">{T('Read-only screening projection; may reflect effective relevance. Original AI values and officer corrections remain separate below.','Proyeksi penyaringan hanya-baca; dapat mencerminkan relevansi efektif. Nilai AI asli dan koreksi petugas tetap terpisah di bawah.')}</p>
    <p><strong>{T('Categories','Kategori')}:</strong> {categoryText}</p>
    <p><strong>{T('Classification','Klasifikasi')}:</strong> {label(view.classification)}</p>
    <p><strong>{T('Screening','Penyaringan')}:</strong> {label(view.screening)}</p>
    <p><strong>{T('Assessment version','Versi penilaian')}:</strong> {view.version??T('Unavailable','Tidak tersedia')}</p>
    <p><strong>{T('Projection review reasons','Alasan tinjauan proyeksi')}:</strong> {view.reasons.length?view.reasons.map(label).join(' · '):T('None reported by this projection','Tidak dilaporkan oleh proyeksi ini')}</p>
    <p className="text-xs text-slate-600">{T('Projection reasons describe screening, not the current officer review status or queue eligibility.','Alasan proyeksi menggambarkan penyaringan, bukan status tinjauan petugas atau kelayakan antrean saat ini.')}</p>
    {view.signals.length>0&&<div className="space-y-1 text-xs">
      <p className="font-semibold">{T('Saved preliminary signals','Sinyal awal tersimpan')}</p>
      <ul className="list-disc pl-5">{view.signals.map((signal,index)=><li key={index}>{T('Category ID','ID kategori')} {signal.category_id} · {label(signal.signal_type)} · {label(signal.time_context)}</li>)}</ul>
      <p>{T('Check the original evidence above. A signal does not establish that an allegation is true.','Periksa bukti asli di atas. Sinyal tidak membuktikan kebenaran tuduhan.')}</p>
    </div>}
    <p className="rounded-md bg-slate-50 p-2 text-xs font-medium">{T('No legal finding or publication authorization is produced by this projection. Existing human review and independent Gate 2 requirements remain unchanged.','Proyeksi ini tidak menghasilkan temuan hukum atau izin publikasi. Tinjauan petugas dan persyaratan Gate 2 independen tetap berlaku.')}</p>
  </section>;
}
