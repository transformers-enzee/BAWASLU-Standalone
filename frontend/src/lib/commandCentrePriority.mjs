// Presentation of saved evidence groups, not semantic findings or legal judgments.
const T=(lang,en,id)=>lang==='id'?id:en;
export function priorityGroups(groups){
 return (Array.isArray(groups)?groups:[]).filter(g=>g.basis!=='NO_SAVED_LABEL').sort((a,b)=>
 Number(b.type==='verify')-Number(a.type==='verify')||
 Number(!!b.sample_annotation)-Number(!!a.sample_annotation)||
 b.total-a.total||String(a.label).localeCompare(String(b.label))).slice(0,3);
}
const known={
 'Public Concern':[
 'Public concerns to clarify','Perhatian publik yang perlu diklarifikasi',
 'Public concerns may identify unresolved questions or complaints relevant to supervision. The saved label alone does not establish what the concern is or whether it is widespread.',
 'Perhatian publik dapat menunjukkan pertanyaan atau keluhan terkait pengawasan. Label saja tidak menunjukkan substansi atau luasnya keluhan.',
 ['Identify the actual questions or complaints in the sources.','Distinguish electoral concerns from general political discussion.','Check whether existing procedures already address the concern.'],
 ['Identifikasi pertanyaan atau keluhan aktual dalam sumber.','Pisahkan persoalan pemilu dari diskusi politik umum.','Periksa apakah prosedur yang ada sudah menjawab persoalan tersebut.'],
 'A list of specific concerns and unresolved questions for verification.','Daftar persoalan spesifik dan pertanyaan yang belum terjawab untuk verifikasi.'],
 'Public Information':[
 'Election information to check','Informasi pemilu yang perlu diperiksa',
 'This group may contain announcements, explanations or requests for information. Routine communication should not be treated as a complaint or incident.',
 'Kelompok ini dapat berisi pengumuman, penjelasan atau permintaan informasi. Komunikasi rutin bukan otomatis keluhan atau kejadian.',
 ['Separate routine announcements from questions that remain unanswered.','Check dates, source authority and procedural context.','Identify information gaps that may warrant clarification.'],
 ['Pisahkan pengumuman rutin dari pertanyaan yang belum terjawab.','Periksa tanggal, otoritas sumber dan konteks prosedur.','Identifikasi kesenjangan informasi yang perlu diklarifikasi.'],
 'A verified list of information gaps, if any, and proposed clarifications.','Daftar kesenjangan informasi yang terverifikasi, jika ada, serta usulan klarifikasi.'],
 'Voter Registration':[
 'Voter registration matters to examine','Persoalan pendaftaran pemilih yang perlu diperiksa',
 'Voter registration information can help identify procedural questions or reported data discrepancies; neither is established by the label alone.',
 'Informasi pendaftaran pemilih dapat membantu mengenali pertanyaan prosedural atau dugaan ketidaksesuaian data; label saja tidak membuktikannya.',
 ['Identify the specific registration or correction issue.','Distinguish general guidance from reported individual cases.','Confirm applicable dates and documented procedures before proposing follow-up.'],
 ['Identifikasi persoalan pendaftaran atau koreksi yang spesifik.','Pisahkan panduan umum dari laporan kasus individual.','Konfirmasi tanggal dan prosedur terdokumentasi sebelum mengusulkan tindak lanjut.'],
 'Documented registration questions or reported discrepancies with supporting sources.','Pertanyaan pendaftaran atau dugaan ketidaksesuaian terdokumentasi beserta sumber.'],
 'Campaign Rules':[
 'Campaign-related matters to examine','Persoalan kampanye yang perlu diperiksa',
 'Campaign-related discussion may include education, commentary or reports of conduct; the topic label is not a violation finding.',
 'Diskusi kampanye dapat mencakup edukasi, komentar atau laporan perilaku; label topik bukan temuan pelanggaran.',
 ['Separate educational material and historical commentary from reported conduct.','Establish event date and electoral context where available.','Identify source evidence needed for further assessment.'],
 ['Pisahkan materi edukasi dan komentar historis dari laporan perilaku.','Identifikasi tanggal kejadian dan konteks pemilu jika tersedia.','Identifikasi bukti sumber yang diperlukan untuk pemeriksaan lanjutan.'],
 'A contextual review of reported campaign matters and evidence gaps.','Tinjauan kontekstual persoalan kampanye dan kesenjangan bukti.']
};
export function groupGuidance(g,language,operations=true){
 const tr=(en,id)=>T(language,en,id);
 if(g.type==='verify')return {title:null,why:tr('A completed officer classification provides a basis for checking reported conduct and the recorded correction basis; it is not a legal determination.','Klasifikasi officer yang selesai menjadi dasar pemeriksaan perilaku yang dilaporkan dan dasar koreksi; bukan penetapan hukum.'),steps:[tr('Check the officer decision and supporting original evidence.','Periksa keputusan officer dan bukti asli pendukung.'),tr('Confirm the recorded jurisdiction, relevant event context and missing evidence.','Konfirmasi yurisdiksi tercatat, konteks kejadian dan bukti yang belum tersedia.'),tr('Determine whether a documented follow-up is justified.','Tentukan apakah tindak lanjut terdokumentasi diperlukan.')],outcome:tr('A verification record linked to the officer decision, with remaining evidence gaps.','Catatan pemeriksaan terkait keputusan officer beserta kesenjangan bukti.')};
 const k=operations&&g.basis==='SAVED_AI_TOPIC'?known[g.label]:null;
 if(k)return {title:tr(k[0],k[1]),why:tr(k[2],k[3]),steps:tr(k[4],k[5]),outcome:tr(k[6],k[7])};
 return {title:null,why:operations?tr('The saved label helps locate potentially relevant material; specific implications require examination of the original sources.','Label tersimpan membantu menemukan materi yang mungkin relevan; implikasi spesifik memerlukan pemeriksaan sumber asli.'):tr('Determine whether the material concerns BAWASLU services, communication or coordination rather than general political sentiment.','Tentukan apakah materi berkaitan dengan layanan, komunikasi atau koordinasi BAWASLU, bukan sentimen politik umum.'),steps:operations?[tr('Identify the actual issue and its source context.','Identifikasi persoalan aktual dan konteks sumber.'),tr('Record the evidence gaps before proposing a response.','Catat kesenjangan bukti sebelum mengusulkan respons.')]:[tr('Identify the specific feedback or service question in the sources.','Identifikasi masukan atau pertanyaan layanan spesifik dalam sumber.'),tr('Check whether BAWASLU is directly responsible or coordination is needed.','Periksa apakah BAWASLU bertanggung jawab langsung atau perlu koordinasi.')],outcome:operations?tr('A source-backed issue description and verification questions.','Deskripsi persoalan berbasis sumber dan pertanyaan verifikasi.'):tr('A documented service or coordination question, if supported.','Pertanyaan layanan atau koordinasi terdokumentasi, jika didukung bukti.')};
}
export function groupVisual(g,language){
 const tr=(en,id)=>T(language,en,id);
 const entries=Object.entries(g.platforms||{}).filter(([k,n])=>k&&Number.isInteger(n)&&n>0).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
 if(entries.length>=2)return {kind:'comparison',source_ref:g.id,caption:tr('Source platform distribution (top 4, not independent corroboration)','Distribusi platform sumber (4 teratas, bukan konfirmasi independen)'),unit:tr('records','catatan'),entries:entries.slice(0,4).map(([label,value])=>({label,value}))};
 const days=Object.entries(g.publication_days||{}).filter(([k,n])=>/^\d{4}-\d{2}-\d{2}$/.test(k)&&Number.isInteger(n)&&n>0).sort((a,b)=>a[0].localeCompare(b[0])).slice(-4);
 if(days.length>=2)return {kind:'timeline',source_ref:g.id,caption:tr('Latest recorded publication dates (not event dates or a trend)','Tanggal publikasi tercatat terbaru (bukan tanggal kejadian atau tren)'),entries:days.map(([date,n])=>({date,label:n+' '+tr('records published','catatan dipublikasikan')}))};
 return null;
}

// A single presentation contract for the same visible priority groups.
// No independent AI request, risk ranking, change claim or group-wide inference.
export function priorityGroupLabel(g,language){
 if(g.basis==='NO_SAVED_LABEL')return T(language,'Records without a saved label','Catatan tanpa label tersimpan');
 return g.basis==='OFFICER_CORRECTION_BASIS'?String(g.label||'').toLowerCase().split('_').map(x=>x.charAt(0).toUpperCase()+x.slice(1)).join(' '):String(g.label||'');
}
export function priorityBriefing(groups,language,operations=true){
 const tr=(en,id)=>T(language,en,id);
 // Caller passes the exact visible cards; do not select a separate set.
 const items=(Array.isArray(groups)?groups:[]).filter(g=>g&&g.basis!=='NO_SAVED_LABEL'&&g.total>0).slice(0,3);
 if(!items.length)return {summary:'',actions:[],hasAnnotation:false};
 const shortLabels={
  'Public Concern':tr('public concerns','perhatian publik'),
  'Public Information':tr('election information','informasi pemilu'),
  'Voter Registration':tr('voter registration','pendaftaran pemilih'),
  'Campaign Rules':tr('campaign-related matters','persoalan kampanye')
 };
 const list=values=>values.join('; ');
 const verified=items.filter(g=>g.type==='verify');
 const monitoring=items.filter(g=>g.type!=='verify');
 const label=g=>(operations&&g.basis==='SAVED_AI_TOPIC'&&shortLabels[g.label])||priorityGroupLabel(g,language);
 const parts=[];
 if(verified.length)parts.push(tr('Officer classifications identify potential matters concerning '+list(verified.map(label))+', requiring evidence verification rather than a legal conclusion.','Klasifikasi officer menunjukkan potensi persoalan terkait '+list(verified.map(label))+', yang memerlukan pemeriksaan bukti, bukan kesimpulan hukum.'));
 if(monitoring.length)parts.push(tr('The selected intelligence also covers '+list(monitoring.map(label))+'.','Intelijen pada pilihan ini mencakup '+list(monitoring.map(label))+'.').replace(/^The selected intelligence also covers /,verified.length?'The selected intelligence also covers ':'The selected intelligence covers '));
 const annotated=monitoring.filter(g=>typeof g.sample_annotation?.description==='string'&&g.sample_annotation.description.trim()&&typeof g.sample_annotation?.quote==='string'&&g.sample_annotation.quote.trim());
 const example=annotated[0];
 if(example)parts.push(tr('One unverified saved source annotation for '+label(example)+' describes: ','Satu anotasi sumber tersimpan yang belum diverifikasi untuk '+label(example)+' menjelaskan: ')+'“'+example.sample_annotation.description.trim()+'”');
 if(monitoring.length>annotated.length||annotated.length>1)parts.push(tr('The remaining source context needs examination before drawing specific conclusions.','Konteks sumber lainnya perlu diperiksa sebelum menarik kesimpulan spesifik.'));
 else if(!example&&monitoring.length)parts.push(tr('Specific circumstances are not established by saved labels alone.','Kondisi spesifik belum ditetapkan dari label tersimpan saja.'));
 const actions=items.map(g=>{
  const guidance=groupGuidance(g,language,operations);
  const clarify=operations&&g.basis==='SAVED_AI_TOPIC'&&['Public Concern','Public Information'].includes(g.label);
  return {id:g.id,title:guidance.title||priorityGroupLabel(g,language),label:g.type==='verify'?tr('Verify first','Verifikasi dahulu'):clarify?tr('Clarify','Klarifikasi'):tr('Review','Tinjau'),tone:g.type==='verify'?'verify':'review',text:guidance.steps[0]};
 });
 return {summary:parts.join(' '),actions,hasAnnotation:!!example};
}
