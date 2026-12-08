export default function ApprovedNoticeResultSummary({results,isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 const r=results?.reconciled;
 if(!r)return null;
 const geo=results.institutional_location_reference;
 const fields=[
 [t('Event date','Tanggal kegiatan'),r.event_date?.value],
 [t('Administrative location in source','Lokasi administratif dalam sumber'),r.administrative_location?.value],
 [t('Province','Provinsi'),geo?.province?.[isEnglish?'name_en':'name_id']],
 [t('Kabupaten / Kota','Kabupaten / Kota'),geo?.kabupaten_kota?.name],
 [t('Regulation reference','Referensi peraturan'),r.regulation_id?.value]
 ];
 return <section className="rounded-lg border border-slate-200 p-3 space-y-2" data-testid="approved-notice-result-summary">
  <h3 className="font-semibold text-sm">{t('AI assessment results — institutional notice','Hasil penilaian AI — pengumuman kelembagaan')}</h3>
  <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3">{fields.map(([label,value])=><div key={label}><dt className="text-slate-500">{label}</dt><dd className="font-medium">{value||t('Not established','Belum ditetapkan')}</dd></div>)}</dl>
  <p className="text-slate-500">{t('Province and regency/city are local draft directory matches of the agreed administrative name, not independently verified event locations or legal jurisdiction.','Provinsi dan kabupaten/kota adalah kecocokan direktori draf lokal dari nama administratif yang disepakati, bukan lokasi kegiatan atau yurisdiksi hukum yang diverifikasi independen.')}</p>
  <p className="text-slate-500">{t('Candidate, electoral relevance and potential violation classification are not assessed in this institutional fact evaluation.','Kandidat, relevansi pemilu, dan klasifikasi potensi pelanggaran tidak dinilai dalam evaluasi fakta kelembagaan ini.')}</p>
 </section>;
}
