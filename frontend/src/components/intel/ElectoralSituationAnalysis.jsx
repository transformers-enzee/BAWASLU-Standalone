// Electoral-only analysis of the authorized saved-evidence snapshot.
// No client inference, rerun, or external provider request.
import {ChevronRight} from 'lucide-react';

const subjects={
 voter_data:['Voter registration and data accuracy','Pendaftaran dan akurasi data pemilih',
 'Determine whether the material describes routine registration guidance or specific discrepancies; establish the applicable list and event date.',
 'Bedakan panduan pendaftaran rutin dari laporan ketidaksesuaian spesifik; pastikan daftar pemilih terkait dan tanggal kejadian.'],
 money_politics:['Money politics','Politik uang',
 'Distinguish discussion of money politics from a specific reported exchange; establish its electoral context and supporting evidence.',
 'Bedakan diskusi politik uang dari laporan pemberian spesifik; pastikan konteks pemilu dan bukti pendukungnya.'],
 official_neutrality:['Official neutrality','Netralitas aparatur',
 'Establish whether a specific action is reported, the capacity in which the person acted and the source of the allegation.',
 'Pastikan apakah ada tindakan spesifik yang dilaporkan, kapasitas pihak terkait, dan sumber dugaan.'],
 campaign_rules:['Campaign rules','Aturan kampanye',
 'Distinguish explanations of rules from reported conduct and confirm what period, location or rule is actually relevant.',
 'Bedakan penjelasan aturan dari laporan tindakan dan pastikan periode, lokasi atau aturan yang benar-benar relevan.'],
 voting_counting:['Voting and counting','Pemungutan dan penghitungan suara',
 'Distinguish procedural discussion from a reported discrepancy; establish the voting or counting stage and supporting record.',
 'Bedakan diskusi prosedur dari laporan ketidaksesuaian; pastikan tahapan pemungutan atau penghitungan dan dokumen pendukung.'],
 election_information:['Election information','Informasi pemilu',
 'Distinguish routine announcements from an unanswered information need or a specific reported error.',
 'Bedakan pengumuman rutin dari kebutuhan informasi yang belum terjawab atau laporan kesalahan spesifik.'],
 electoral_oversight:['Electoral oversight','Pengawasan pemilu',
 'Identify the specific supervision question and whether sources refer to past, current or general procedures.',
 'Kenali persoalan pengawasan yang spesifik dan apakah sumber merujuk pada prosedur historis, terkini, atau umum.']
};
const officerLabel=s=>String(s||'').toLowerCase().split('_').map(x=>x.charAt(0).toUpperCase()+x.slice(1)).join(' ');
export default function ElectoralSituationAnalysis({current,status,language,historical,onEvidence}){
 const T=(en,id)=>language==='id'?id:en,fmt=n=>Number(n).toLocaleString(language==='id'?'id-ID':'en-US');
 const a=current?.situation_analysis;
 const ready=a?.method==='ELECTORAL_SAVED_EVIDENCE_SYNTHESIS_V1'&&Array.isArray(a.observations);
 return <div className="border-l-4 border-l-[#801b24] rounded-l-md px-4 py-3 md:px-5 space-y-4 min-w-0" data-testid="electoral-situation-analysis">
  <div className="space-y-1"><h3 className="text-lg md:text-xl font-semibold leading-snug text-[#801b24]">{T('Supervision intelligence summary','Ringkasan intelijen pengawasan')}</h3><p className="text-sm text-slate-500">{T('Saved evidence analysis','Analisis bukti tersimpan')}{historical?' · '+T('Historical publication dates','Tanggal publikasi historis'):''}</p></div>
  {!current?<p className="text-sm text-slate-600" role="status">{status}</p>:!ready?<p role="status" className="text-sm text-slate-600">{T('Situation analysis is not available for this response.','Analisis situasi belum tersedia untuk respons ini.')}</p>:a.eligible_records===0?<p className="text-base text-slate-700">{T('No eligible electoral records match these filters.','Tidak ada catatan pemilu yang memenuhi syarat pada filter ini.')}</p>:<>
   <p className="text-sm leading-relaxed text-slate-700">{a.observations.length?T('The briefing identifies subjects in saved monitoring and current officer classifications, with examples from the underlying evidence.','Ringkasan mengenali topik dalam pemantauan tersimpan dan klasifikasi petugas terkini, dengan contoh bukti pendukung.'):T('The eligible material does not support a specific recognized subject or saved classification for this briefing.','Materi yang memenuhi syarat belum mendukung topik spesifik yang dikenali atau klasifikasi tersimpan untuk ringkasan ini.')}</p>
   {a.observations.map(o=>{
    const meta=o.kind==='SUBJECT'?subjects[o.key]:null;
    const label=meta?T(meta[0],meta[1]):o.kind==='OFFICER_BASIS'?officerLabel(o.label):o.label;
    const question=meta?T(meta[2],meta[3]):T('Specific circumstances, event dates and supporting material still require verification.','Kondisi spesifik, tanggal kejadian dan materi pendukung masih perlu diverifikasi.');
    const cross=o.kind==='SUBJECT'&&o.distinct_reviewed_texts>0&&o.distinct_monitoring_texts>0;
    const basis=cross?T('A saved AI source subject overlaps with the officer classification of a different text.','Topik sumber AI tersimpan beririsan dengan klasifikasi petugas atas teks yang berbeda.'):o.kind==='SAVED_TOPIC'?T('Saved monitoring label; no specific source subject recognized.','Label pemantauan tersimpan; topik sumber spesifik belum dikenali.'):o.reviewed_records>0?T('Current officer classification; not a legal finding.','Klasifikasi petugas terkini; bukan temuan hukum.'):T('Source subject in saved AI monitoring; not a verified incident.','Topik sumber dalam pemantauan AI tersimpan; bukan kejadian terverifikasi.');
    return <article key={o.key} className="rounded-lg border border-slate-200 p-3 md:p-4 space-y-2.5" data-testid="electoral-situation-observation">
     <h4 className="font-semibold text-base text-slate-900 break-words">{label}</h4>
     <p className="text-sm text-slate-700 leading-relaxed">{basis}</p>
     <p className="text-xs text-slate-500">{fmt(o.distinct_texts)} {T('distinct saved texts','teks tersimpan berbeda')} · {fmt(o.direct_records)} {T('AI monitoring records','catatan pemantauan AI')} · {fmt(o.reviewed_records)} {T('officer-reviewed records','catatan review petugas')}</p>
     <div className="space-y-2">{(Array.isArray(o.examples)?o.examples:[]).map(e=><div key={e.case_key} className="rounded-md bg-slate-50 p-2.5 space-y-1">
      <p className="text-xs font-semibold text-[#236e64]">{e.basis==='OFFICER_DECISION'?T('Officer decision rationale','Alasan keputusan petugas'):e.description?T('Saved AI interpretation · unverified','Interpretasi AI tersimpan · belum terverifikasi'):T('Original source passage','Kutipan sumber asli')}{e.publication_date?' · '+e.publication_date:''}</p>
      {e.description?<p className="text-sm text-slate-800 break-words leading-relaxed">{e.description}</p>:e.quote?<p className="text-sm text-slate-800 break-words leading-relaxed">“{e.quote}”</p>:<p className="text-sm text-slate-500">{T('No saved rationale or excerpt.','Tidak ada alasan atau kutipan tersimpan.')}</p>}
      {e.description&&e.quote&&<details className="text-xs text-slate-600"><summary className="cursor-pointer">{T('Original source passage','Kutipan sumber asli')}</summary><p className="mt-1 break-words">“{e.quote}”</p></details>}
      {e.recorded_province&&<p className="text-xs text-slate-500">{T('Recorded jurisdiction','Yurisdiksi tercatat')}: {e.recorded_province}</p>}
      <button type="button" onClick={()=>onEvidence(e.case_key)} className="inline-flex items-center gap-1 text-xs font-semibold text-[#236e64] hover:underline">{T('View this evidence','Lihat bukti ini')} <ChevronRight size={14}/></button>
     </div>)}</div>
     <p className="text-sm leading-relaxed text-slate-700"><strong>{T('What remains unclear:','Yang belum jelas:')}</strong> {question}</p>
    </article>
   })}
   <p className="text-xs leading-relaxed text-slate-500" data-testid="electoral-situation-limits">{T('Shows up to three subjects, with officer classifications first. Identical normalized source text is counted once per subject; differing texts may still refer to the same event. A shared subject is not independent corroboration, a verified violation, a risk ranking or evidence of current developments.','Menampilkan hingga tiga topik, mendahulukan klasifikasi petugas. Teks sumber identik setelah normalisasi dihitung sekali per topik; teks berbeda masih dapat merujuk pada kejadian yang sama. Topik bersama bukan konfirmasi independen, pelanggaran terverifikasi, peringkat risiko, atau bukti perkembangan terkini.')}{a.unclassified_records>0?' '+fmt(a.unclassified_records)+' '+T('eligible records lack a recognized subject or saved label.','catatan memenuhi syarat belum memiliki topik yang dikenali atau label tersimpan.'):''}</p>
  </>}
 </div>
}
