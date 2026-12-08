export default function ApprovedNoticeResultSummary({results,isEnglish}){
 const t=(en,id)=>isEnglish?en:id;
 const r=results?.reconciled;
 if(!r)return null;
 const geo=results.institutional_location_reference;
 const schedule=results.public_service_schedule_comparison;
 const service=results.public_service_information;
 const scheduleLabels={NOT_ASSESSED:t('Not assessed — no reviewed public-service schedule','Belum dinilai — tidak ada jadwal layanan yang ditinjau'),UNDETERMINED:t('Undetermined','Tidak dapat ditentukan'),NO_DISCREPANCY:t('No date discrepancy','Tidak ada perbedaan tanggal'),POSSIBLE_DISCREPANCY:t('Possible date discrepancy','Kemungkinan perbedaan tanggal')};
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
  {service&&<section className="border-t pt-2 space-y-2" data-testid="public-service-information-result"><h4 className="font-medium">{t('Public-service information','Informasi layanan publik')}</h4><dl className="grid grid-cols-1 sm:grid-cols-2 gap-3">{[['public_service_access_method',t('Access method','Cara mengakses')],['public_service_hours',t('Service hours','Jam layanan')]].map(([field,label])=>{const value=service.fields?.[field];return <div key={field}><dt className="text-slate-500">{label}</dt><dd className="font-medium">{value?.value||t('Not established','Belum ditetapkan')}</dd>{value?.quotes?.map(q=><p key={q}>{q}</p>)}<p className="text-slate-500">{value?.status==='AGREEMENT_NOT_VERIFIED'?t('Both layers agree; not independently verified','Kedua lapisan sepakat; belum diverifikasi independen'):value?.status==='UNRESOLVED'?t('Layer disagreement','Perbedaan antarlapisan'):t('Not established in the excerpt','Belum ditetapkan dalam kutipan')}</p></div>})}</dl><p className="text-slate-500">{t('Document facts only; no additional model calls or legal determination.','Hanya fakta dokumen; tanpa permintaan model tambahan atau penetapan hukum.')}</p></section>}
  {schedule&&<section className="border-t pt-2 space-y-1" data-testid="public-service-schedule-result"><h4 className="font-medium">{t('Public-service schedule comparison','Perbandingan jadwal layanan publik')}</h4><p className="font-medium">{scheduleLabels[schedule.status]||scheduleLabels.NOT_ASSESSED}</p>{schedule.issue_type&&<p>{t('Issue type: public-service schedule date mismatch','Jenis masalah: perbedaan tanggal jadwal layanan publik')}</p>}{schedule.reference_date&&<><p>{t('Notice date','Tanggal pengumuman')}: {schedule.notice_date||'—'}</p><p>{t('Reviewed reference date','Tanggal referensi ditinjau')}: {schedule.reference_date}</p><a className="underline" href={schedule.reference_url} target="_blank" rel="noreferrer">{t('Official schedule reference','Referensi jadwal resmi')}</a><p>{schedule.reference_quote}</p>{schedule.notice_quotes?.map(q=><p key={q}>{q}</p>)}</>}<p className="text-slate-500">{t('Informational document comparison only. Not an electoral or legal violation assessment.','Hanya perbandingan dokumen informasional. Bukan penilaian pelanggaran pemilu atau hukum.')}</p></section>}
  <p className="text-slate-500">{t('Candidate, electoral relevance and potential violation classification are not assessed in this institutional fact evaluation.','Kandidat, relevansi pemilu, dan klasifikasi potensi pelanggaran tidak dinilai dalam evaluasi fakta kelembagaan ini.')}</p>
 </section>;
}
