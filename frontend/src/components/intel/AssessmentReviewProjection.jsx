import {assessmentReviewView} from './assessmentReviewView.mjs';
import {Sparkles,FileText,ListChecks} from 'lucide-react';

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
  RELEVANT:['Relevant','Relevan'],
  HIGHLY_RELEVANT:['Highly relevant','Sangat relevan'],
  UNCERTAIN:['Uncertain','Tidak pasti'],
  IRRELEVANT:['Irrelevant','Tidak relevan'],
  UNASSESSED:['Unassessed','Belum dinilai'],
  POSITIVE:['Positive','Positif'],
  NEGATIVE:['Negative','Negatif'],
  NEUTRAL:['Neutral','Netral'],
  POTENTIAL_VIOLATION_REVIEW_REQUIRED:['Potential signal requires evidence review','Sinyal potensi pelanggaran memerlukan tinjauan bukti'],
  UNSUPPORTED_SAVED_SIGNAL:['Saved signal lacks supported evidence or type','Sinyal tersimpan tidak memiliki bukti atau jenis yang didukung'],
  SIGNAL_RELEVANCE_CONFLICT:['Signal conflicts with relevance','Sinyal bertentangan dengan relevansi'],
  CATEGORY_UNDETERMINED:['Intelligence category undetermined','Kategori intelijen belum dapat ditentukan'],
  SCREENING_DATA_UNAVAILABLE:['Screening data unavailable','Data penyaringan tidak tersedia'],
  missing:['Assessment projection not available','Proyeksi penilaian tidak tersedia'],
  unsupported:['Assessment contract unsupported','Kontrak penilaian belum didukung'],
  invalid:['Assessment projection incomplete or inconsistent','Proyeksi penilaian tidak lengkap atau tidak konsisten']
};

export default function AssessmentReviewProjection({record,language,compact=false,humanReview=false}){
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
  if(humanReview){
    const attention=record?.requires_human_attention===true||view.projectionReviewRequired===true;
    const aiRelevance=record?.original_ai_relevance||record?.relevance||T('Not assessed','Belum dinilai');
    const aiSentiment=record?.ai_sentiment||T('Not assessed','Belum dinilai');
    const aiRelevanceLabel=labels[aiRelevance]?.[language==='id'?1:0]||aiRelevance;
    const aiSentimentLabel=labels[aiSentiment]?.[language==='id'?1:0]||aiSentiment;
    const explanation=[record?.relevance_explanation,record?.sentiment_explanation].filter(Boolean);
    const codes=new Set(view.reasons);
    const attentionCodes=new Set((record?.attention_reasons||[]).map(item=>item.code));
    const guidance=[];
    if(view.availability!=='available'){
      guidance.push(T('Check the saved assessment and original source. This projection is unavailable or inconsistent.','Periksa penilaian tersimpan dan sumber asli. Proyeksi ini tidak tersedia atau tidak konsisten.'));
    }else{
      if(codes.has('POTENTIAL_VIOLATION_REVIEW_REQUIRED'))
        guidance.push(T('Review the original evidence, event context, involved parties and incident location before deciding the next handling step.','Periksa bukti asli, konteks peristiwa, pihak terkait, dan lokasi kejadian sebelum menentukan tindak lanjut.'));
      if(codes.has('CATEGORY_UNDETERMINED'))
        guidance.push(T('Select an intelligence category only when the source evidence supports it.','Pilih kategori intelijen hanya jika didukung oleh bukti sumber.'));
      if(codes.has('SCREENING_DATA_UNAVAILABLE')||codes.has('UNSUPPORTED_SAVED_SIGNAL'))
        guidance.push(T('Check source completeness and the saved screening data before relying on this assessment.','Periksa kelengkapan sumber dan data penyaringan tersimpan sebelum menggunakan penilaian ini.'));
      if(attentionCodes.has('UNASSESSED')||aiRelevance==='UNASSESSED')
        guidance.push(T('Assess election relevance using the original source context.','Nilai relevansi pemilu berdasarkan konteks sumber asli.'));
      if(attentionCodes.has('REVALIDATION_REQUIRED'))
        guidance.push(T('Revalidate the saved information against the current source and assessment.','Validasi ulang informasi tersimpan berdasarkan sumber dan penilaian terkini.'));
      if(!guidance.length&&attention)
        guidance.push(T('Review the original source and confirm that the saved information accurately reflects it.','Periksa sumber asli dan pastikan informasi tersimpan telah mencerminkan sumber dengan tepat.'));
    }
    return <section className="h-full rounded-lg border border-slate-200 bg-white p-4 space-y-3" data-testid="gate1-human-ai-assessment">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Sparkles className="h-4 w-4 text-[#801b24]"/>
          {T('AI Assessment (Saved Projection V1.1)','Penilaian AI (Proyeksi Tersimpan V1.1)')}
        </h4>
        <span className={'rounded-full px-2.5 py-1 text-[11px] font-semibold '+(attention?'bg-amber-50 text-amber-800':'bg-slate-100 text-slate-700')}>
          {attention?T('Needs Attention','Perlu Perhatian'):T('Screening recorded','Penyaringan tercatat')}
        </span>
      </div>
      {view.availability==='available'?<>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(92px,1.4fr)_minmax(145px,.8fr)]">
          <dl className="grid grid-cols-[minmax(92px,.7fr)_minmax(0,1.3fr)] gap-x-3 gap-y-2 text-xs">
            <dt className="font-semibold text-slate-700">{T('Classification','Klasifikasi')}</dt><dd className="break-words text-slate-800">{label(view.classification)}</dd>
            <dt className="font-semibold text-slate-700">{T('Categories','Kategori')}</dt><dd className="break-words text-slate-800">{view.categories.map(label).join(' · ')||T('No supported category','Tidak ada kategori yang didukung')}</dd>
            <dt className="font-semibold text-slate-700">{T('Screening','Penyaringan')}</dt><dd className="break-words text-slate-800">{label(view.screening)}</dd>
            <dt className="font-semibold text-slate-700">{T('Assessment version','Versi penilaian')}</dt><dd className="text-slate-800">{view.version??T('Unavailable','Tidak tersedia')}</dd>
          </dl>
          <div className="space-y-2 border-t border-slate-100 pt-2 sm:border-l sm:border-t-0 sm:pl-3 sm:pt-0">
            <div>
              <p className="text-[11px] font-semibold text-slate-600">{T('Election relevance (AI)','Relevansi pemilu (AI)')}</p>
              <p className="mt-1 text-sm font-semibold text-slate-900">{aiRelevanceLabel}</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold text-slate-600">{T('AI sentiment','Sentimen AI')}</p>
              <p className="mt-1 text-sm font-semibold text-slate-900">{aiSentimentLabel}</p>
            </div>
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-[#f3f4f6] p-3 space-y-1">
          <p className="flex items-center gap-2 text-xs font-semibold text-slate-800"><FileText className="h-3.5 w-3.5"/>{T('AI explanation','Penjelasan AI')}</p>
          {explanation.length?explanation.map((text,index)=><p key={index} className="text-xs leading-5 text-slate-700">{text}</p>):
            <p className="text-xs text-slate-500">{T('No explanation was recorded by this assessment.','Tidak ada penjelasan yang tercatat pada penilaian ini.')}</p>}
        </div>
        <details className="rounded-lg border border-slate-200 px-3 py-2" data-testid="gate1-projection-review-reasons">
          <summary className="flex cursor-pointer items-center justify-between gap-2 text-xs font-semibold text-slate-800">
            {T('Projection review reason','Alasan tinjauan proyeksi')}
            <span className="font-normal text-slate-500">{view.reasons.length||T('None','Tidak ada')}</span>
          </summary>
          <div className="space-y-2 pt-2 text-xs text-slate-600">
            {view.reasons.length?view.reasons.map(reason=><p key={reason}>{label(reason)}</p>):
              <p>{T('None reported by this projection.','Tidak ada alasan yang dilaporkan oleh proyeksi ini.')}</p>}
            {view.signals.length>0&&<ul className="list-disc space-y-1 pl-5">
              {view.signals.map((signal,index)=><li key={index}>
                <span className="font-semibold">{signal.category_name||T('Category name unavailable','Nama kategori tidak tersedia')}</span>
                {' · '}{label(signal.signal_type)}
                {' · '}{T('Time context','Konteks waktu')}: {label(signal.time_context)}
              </li>)}
            </ul>}
          </div>
        </details>
      </>:<p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">{label(view.availability)}. {T('No screening conclusion or publication authorization. Check the original source and saved assessment.','Tidak ada kesimpulan penyaringan atau izin publikasi. Periksa sumber asli dan penilaian tersimpan.')}</p>}
      <div className="rounded-lg border border-[#f0d4d6] bg-[#fff5f5] p-3 space-y-2" data-testid="gate1-officer-next-actions">
        <p className="flex items-center gap-2 text-xs font-semibold text-slate-800"><ListChecks className="h-3.5 w-3.5 text-[#801b24]"/>{T('Officer next actions','Tindakan petugas selanjutnya')}</p>
        {guidance.length?<ul className="list-disc space-y-1 pl-5 text-xs leading-5 text-slate-700">
          {guidance.slice(0,3).map((item,index)=><li key={index}>{item}</li>)}
        </ul>:<p className="text-xs text-slate-600">{T('Review the original evidence and confirm the relevant fields before proceeding.','Periksa bukti asli dan konfirmasi bidang terkait sebelum melanjutkan.')}</p>}
        <p className="text-[10px] text-slate-500">{T('Guidance only. Preliminary AI screening is not a legal finding or publication decision.','Panduan saja. Penyaringan AI awal bukan temuan hukum atau keputusan publikasi.')}</p>
      </div>
    </section>;
  }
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
