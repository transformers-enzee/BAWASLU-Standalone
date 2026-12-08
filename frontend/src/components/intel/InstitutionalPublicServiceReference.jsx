import {PPID_REFERENCE as ref} from './institutionalPublicServiceReference.mjs';

export default function InstitutionalPublicServiceReference({isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 return <details className="text-xs text-slate-600 border-t pt-2" data-testid="institutional-public-service-reference">
  <summary className="cursor-pointer font-medium">{t('Public information reference — PPID Jawa Barat','Referensi informasi publik — PPID Jawa Barat')}</summary>
  <div className="mt-2 space-y-2">
   <p>{t('Independent institutional reference, separate from any captured post or model output.','Referensi kelembagaan independen, terpisah dari unggahan tersimpan atau keluaran model.')}</p>
   <ul className="list-disc pl-4">{ref.facts.map((f,i)=><li key={i}>{isEnglish?f.en:f.id}</li>)}</ul>
   <p><a className="underline" href={ref.url} target="_blank" rel="noopener noreferrer">{t('Official PPID service portal','Portal layanan PPID resmi')}</a> · <a className="underline" href={ref.roleUrl} target="_blank" rel="noopener noreferrer">{t('PPID duties and authority','Tugas dan wewenang PPID')}</a></p>
   <p>{t('Reference checked','Referensi diperiksa')}: {ref.reviewedOn}. {t('Dated reference snapshot; check the official website for updates. Does not authenticate a social post, establish a missing event fact, or approve an AI request.','Referensi sesuai tanggal pemeriksaan; periksa situs resmi untuk pembaruan. Tidak mengautentikasi unggahan sosial, menetapkan fakta kegiatan yang belum diketahui, atau menyetujui permintaan AI.')}</p>
  </div>
 </details>
}
