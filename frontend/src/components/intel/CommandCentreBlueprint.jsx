import {useState} from 'react';
import {Link} from 'react-router-dom';
import {ChevronDown,ChevronRight,X,ShieldCheck,ClipboardList,History} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';

// Interface-only milestone. No legacy analytics, mock findings, or API calls
// enter the new dashboard before the authorized eligibility contract is wired.
const definitions={
 operations:{
  metrics:[['Potential Violation Cases','Kasus Dugaan Pelanggaran'],['Newly Eligible Cases','Kasus Baru Memenuhi Syarat'],['Recorded Provinces','Provinsi Tercatat'],['Recorded Parties','Pihak Tercatat']],
  sections:[['Operational Intelligence Overview','Ringkasan Intelijen Operasional'],['Action Priorities','Prioritas Tindakan'],['Violation Intelligence','Intelijen Pelanggaran'],['Geographic Intelligence','Intelijen Geografis']],
  briefing:['Operational Briefing','Ringkasan Operasional'],actions:['Recommended Operational Actions','Rekomendasi Tindakan Operasional'],
  analysis:[['Potential Violation Trend','Tren Dugaan Pelanggaran'],['Potential Violation Types','Jenis Dugaan Pelanggaran'],['Incident Distribution','Distribusi Kejadian'],['Province Breakdown','Rincian Provinsi']]
 },
 reputation:{
  metrics:[['Reviewed Relevant Mentions','Informasi Relevan Ditinjau'],['BAWASLU-related Mentions','Informasi Terkait BAWASLU'],['Public Concern Topics','Topik Kekhawatiran Publik'],['Emerging Narratives','Narasi Berkembang']],
  sections:[['Reputation Intelligence Overview','Ringkasan Intelijen Reputasi'],['Management Priorities','Prioritas Manajemen'],['Public Concerns & Narratives','Kekhawatiran Publik & Narasi'],['Sentiment & Media Intelligence','Intelijen Sentimen & Media']],
  briefing:['Management Briefing','Ringkasan Manajemen'],actions:['Recommended Management Actions','Rekomendasi Tindakan Manajemen'],
  analysis:[['Public Concerns','Kekhawatiran Publik'],['Emerging Narratives','Narasi Berkembang'],['Sentiment Distribution','Distribusi Sentimen'],['Conversation Activity','Aktivitas Percakapan']]
 }
};
export default function CommandCentreBlueprint({access,onLegacy}){
 const {language}=useLanguage();const T=(en,id)=>language==='id'?id:en;const L=pair=>T(...pair);
 const [view,setView]=useState('operations'),[period,setPeriod]=useState('7d'),[from,setFrom]=useState(''),[to,setTo]=useState('');
 const [welcomeOpen,setWelcomeOpen]=useState(false);
 const [expanded,setExpanded]=useState({}),[drawer,setDrawer]=useState(null);
 const model=definitions[view],operations=view==='operations';
 const unavailable=T('Data integration pending','Integrasi data belum tersedia');
 const toggle=key=>setExpanded(prev=>({...prev,[key]:!prev[key]}));
 const switchView=value=>{setView(value);setExpanded({});setDrawer(null)};
 const section=(i)=><h2 className="flex items-center gap-3 text-xs font-bold uppercase tracking-wider text-[#236e64]"><span className="h-px flex-1 bg-slate-200"/>{String(i+1).padStart(2,'0')} · {L(model.sections[i])}<span className="h-px flex-1 bg-slate-200"/></h2>;
 const detail=(title,description)=>setDrawer({title,description});
 const panel=(i,expandable,description,extra)=>{const key='panel'+i,title=L(model.analysis[i]);return <article className="intel-card p-4 md:p-5 space-y-3 min-w-0" data-testid={'cc-analysis-'+i}>
  <div className="flex items-center justify-between gap-2"><h3 className="font-semibold">{title}</h3>{expandable&&<button type="button" aria-expanded={!!expanded[key]} aria-label={title} onClick={()=>toggle(key)} className="intel-ghost p-1"><ChevronDown size={16} className={expanded[key]?'rotate-180':''}/></button>}</div>
  <p className="text-xs text-slate-500">{description}</p>
  <div className="flex min-h-[116px] items-center justify-center rounded-md border border-dashed border-slate-200 bg-slate-50/50 p-3 text-center text-xs text-slate-500">{unavailable}</div>
  {expanded[key]&&<div className="border-t pt-3 text-xs text-slate-600">{extra}</div>}
  <button type="button" onClick={()=>detail(title,description)} className="text-xs font-semibold text-[#236e64] inline-flex items-center gap-1">{T('View supporting evidence','Lihat bukti pendukung')}<ChevronRight size={13}/></button>
 </article>};
 const assigned=[access?.regency_city,access?.province].filter(Boolean).join(', ');
 return <div data-i18n-exempt="true" data-testid="dev2-command-centre" className="p-4 md:p-7 space-y-5 max-w-[1600px] mx-auto">
 <header className="rounded-xl bg-[#801b24] text-white p-4 md:p-5 flex flex-wrap justify-between items-center gap-3">
  <div><p className="text-[10px] uppercase tracking-[.18em] text-white/80 font-semibold">BAWASLU · INTELLIGENCE COMMAND CENTRE</p><h1 className="text-2xl font-bold mt-1">Command Centre</h1><p className="text-xs mt-1 text-white/90">{T('Understand the situation. Determine priorities. Take action.','Pahami situasi. Tentukan prioritas. Ambil tindakan.')}</p></div>
  <button type="button" onClick={()=>detail(T('Action Desk','Meja Tindakan'),T('Assignment and follow-up will be integrated in D2.5–D2.6. The existing workspace remains available via the previous dashboard.','Penugasan dan tindak lanjut akan diintegrasikan pada D2.5–D2.6. Ruang kerja lama tetap tersedia melalui dasbor sebelumnya.'))} className="rounded-md border border-white/50 px-3 py-2 text-sm flex items-center gap-2"><ClipboardList size={16}/>Action Desk</button>
 </header>
 <div role="note" className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600"><span>{T('New interface · Data integration pending. No operational findings are displayed.','Antarmuka baru · Integrasi data belum tersedia. Tidak ada temuan operasional ditampilkan.')}</span><button type="button" onClick={onLegacy} className="font-semibold text-[#236e64] underline">{T('Open previous dashboard','Buka dasbor sebelumnya')}</button></div>
 <section className="intel-card p-4 space-y-3" aria-label={T('Welcome Back','Selamat Datang Kembali')} data-testid="cc-welcome-back">
 <div className="flex items-center gap-3"><History size={21} className="text-[#236e64] shrink-0"/><div className="flex-1"><h2 className="font-semibold">{T('Welcome Back','Selamat Datang Kembali')}</h2><p className="text-xs text-slate-500">{T('Since your last visit','Sejak kunjungan terakhir')} · {T('Last-visit baseline unavailable','Data kunjungan terakhir belum tersedia')}</p></div></div>
 <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
 {[
  ['New Issues','Isu Baru','Newly eligible reviewed source cases require verified visit history.','Kasus sumber baru yang memenuhi syarat memerlukan riwayat kunjungan terverifikasi.'],
  ['Important Updates','Pembaruan Penting','Decision revisions require verified visit history and a defined change comparison.','Revisi keputusan memerlukan riwayat kunjungan terverifikasi dan perbandingan perubahan yang jelas.'],
  ['Follow-up Due','Tindak Lanjut Jatuh Tempo','Due dates and assignments require Action Desk integration in D2.5–D2.6.','Tenggat dan penugasan memerlukan integrasi Meja Tindakan pada D2.5–D2.6.'],
  ['New Narratives','Narasi Baru','Narrative changes require verified visit history and comparable narrative data.','Perubahan narasi memerlukan riwayat kunjungan terverifikasi dan data narasi yang dapat dibandingkan.']
 ].map(([en,id,descriptionEn,descriptionId])=><button key={en} type="button" onClick={()=>detail(T(en,id),T(descriptionEn,descriptionId))} className="rounded-lg border border-slate-200 p-3 text-left hover:border-[#b3c9c4]"><strong className="block text-2xl text-slate-700">—</strong><span className="text-xs font-medium">{T(en,id)}</span></button>)}
 </div>
 <button type="button" aria-expanded={welcomeOpen} aria-controls="cc-welcome-details" onClick={()=>setWelcomeOpen(v=>!v)} className="flex items-center justify-between w-full text-left text-sm font-semibold text-[#236e64] border-t pt-3"><span>{T('What You Missed — Details','Rincian yang Terlewat')}</span><ChevronDown size={16} className={welcomeOpen?'rotate-180':''}/></button>
 {welcomeOpen&&<div id="cc-welcome-details" className="rounded-md bg-slate-50 p-3 text-xs text-slate-600 space-y-2"><p>{T('Last-visit changes cannot be calculated without verified account-specific visit history. Current findings are not last-visit differences.','Perubahan sejak kunjungan terakhir tidak dapat dihitung tanpa riwayat kunjungan akun yang terverifikasi. Temuan saat ini bukan perubahan sejak kunjungan terakhir.')}</p><p>{T('Follow-up due and narrative updates will be available only when their respective data sources are integrated.','Tindak lanjut jatuh tempo dan pembaruan narasi hanya tersedia setelah sumber data masing-masing terintegrasi.')}</p><Link to="/inbox" className="font-semibold text-[#236e64]">{T('Open Intelligence Inbox','Buka Kotak Masuk Intelijen')} →</Link></div>}
 </section>
 <div role="group" aria-label={T('Intelligence perspective','Perspektif intelijen')} className="grid grid-cols-2 rounded-lg border bg-[#f5f1f2] p-1 gap-1">
 {['operations','reputation'].map(v=><button key={v} type="button" aria-pressed={view===v} onClick={()=>switchView(v)} className={'rounded-md py-2.5 text-sm font-semibold '+(view===v?'bg-[#801b24] text-white':'text-slate-600')}>{v==='operations'?T('Electoral Operations','Operasi Pemilu'):T('BAWASLU Reputation','Reputasi BAWASLU')}</button>)}
 </div>
 <div className="grid md:grid-cols-3 gap-3">
 <label className="text-xs font-semibold text-slate-600">{operations?T('Jurisdiction','Yurisdiksi'):T('Monitoring Coverage','Cakupan Pemantauan')}<select className="intel-input w-full mt-1" disabled><option>{access?.geographic_scope==='Nationwide'?T('Indonesia — National','Indonesia — Nasional'):assigned||T('Assigned scope','Cakupan penugasan')}</option></select></label>
 <label className="text-xs font-semibold text-slate-600">{T('Reporting Period','Periode Pelaporan')}<select className="intel-input w-full mt-1" value={period} onChange={e=>{setPeriod(e.target.value);setDrawer(null)}}>{[['today','Today','Hari ini'],['7d','Last 7 Days','7 hari terakhir'],['30d','Last 30 Days','30 hari terakhir'],['90d','Last 90 Days','90 hari terakhir'],['all','Historical','Historis'],['custom','Custom Range','Rentang khusus']].map(([v,en,id])=><option value={v} key={v}>{T(en,id)}</option>)}</select></label>
 <label className="text-xs font-semibold text-slate-600">{operations?T('Potential Violation Type','Jenis Dugaan Pelanggaran'):T('Intelligence Topic','Topik Intelijen')}<select className="intel-input w-full mt-1" disabled><option>{operations?T('All Types','Semua Jenis'):T('All Topics','Semua Topik')}</option></select></label>
 {period==='custom'&&<><label className="text-xs">{T('From','Dari')}<input type="date" className="intel-input w-full mt-1" value={from} max={to||undefined} onChange={e=>setFrom(e.target.value)}/></label><label className="text-xs">{T('To','Sampai')}<input type="date" className="intel-input w-full mt-1" value={to} min={from||undefined} onChange={e=>setTo(e.target.value)}/></label></>}
 </div>
 <p className="text-xs text-slate-500">{T('Filter controls are a preview; data-backed selections will be enabled after integration.','Kontrol filter merupakan pratinjau; pilihan berbasis data akan diaktifkan setelah integrasi.')}</p>
 {section(0)}
 <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">{model.metrics.map(pair=><button key={pair[0]} type="button" onClick={()=>detail(L(pair),T('Supporting records will be available after authorized data integration.','Catatan pendukung akan tersedia setelah integrasi data berizin.'))} className="intel-card text-left p-4 hover:border-[#b3c9c4]"><strong className="text-3xl text-slate-700">—</strong><p className="text-sm font-medium mt-1">{L(pair)}</p><p className="text-xs text-slate-500 mt-1">{unavailable}</p></button>)}</div>
 <article className="rounded-lg border border-[#d5e5e0] bg-[#f0f7f4] p-4 space-y-2">
 <button type="button" aria-expanded={!!expanded.briefing} onClick={()=>toggle('briefing')} className="flex w-full justify-between items-center font-semibold">{L(model.briefing)}<ChevronDown size={16} className={expanded.briefing?'rotate-180':''}/></button>
 <p className="text-sm text-slate-600">{T('A briefing will appear once reviewed intelligence is connected.','Ringkasan akan tersedia setelah intelijen yang ditinjau terhubung.')}</p>
 {expanded.briefing&&<p className="border-t pt-2 text-xs text-slate-600">{T('Detailed analysis will describe the evidence basis, main findings and limitations of the selected period.','Analisis terperinci akan menjelaskan dasar bukti, temuan utama, dan keterbatasan periode terpilih.')}</p>}
 </article>
 {section(1)}
 <article className="intel-card p-4 space-y-2"><button type="button" aria-expanded={!!expanded.actions} onClick={()=>toggle('actions')} className="flex w-full justify-between items-center font-semibold">{L(model.actions)}<ChevronDown size={16} className={expanded.actions?'rotate-180':''}/></button><p className="text-sm text-slate-500">{T('Recommendations are not available until eligible supporting evidence is connected.','Rekomendasi belum tersedia sampai bukti pendukung yang memenuhi syarat terhubung.')}</p>{expanded.actions&&<p className="border-t pt-2 text-xs text-slate-600">{T('Each recommendation will include evidence, rationale, suggested next action and a proposed responsible unit.','Setiap rekomendasi akan memuat bukti, alasan, saran tindakan dan unit yang disarankan.')}</p>}</article>
 {section(2)}
 <div className="grid lg:grid-cols-2 gap-3">{operations?<>{panel(0,true,T('Reviewed source cases by publication date.','Kasus sumber ditinjau berdasarkan tanggal publikasi.'),T('Daily breakdown and comparison period.','Rincian harian dan periode pembanding.'))}{panel(1,false,T('Recorded potential issue categories, not legal findings.','Kategori dugaan isu tercatat, bukan temuan hukum.'))}</>:<>{panel(0,false,T('Substantive concerns in reviewed discussions.','Kekhawatiran substantif dalam diskusi ditinjau.'))}{panel(1,true,T('Recurring or growing discussion patterns.','Pola diskusi berulang atau berkembang.'),T('Current and previous period evidence.','Bukti periode kini dan sebelumnya.'))}</>}</div>
 {section(3)}
 <div className="grid lg:grid-cols-2 gap-3">{operations?<>{panel(2,false,T('Officer-recorded incident jurisdiction only.','Hanya yurisdiksi kejadian yang dicatat petugas.'))}{panel(3,false,T('Cases grouped by recorded province.','Kasus dikelompokkan menurut provinsi tercatat.'))}</>:<>{panel(2,true,T('General electoral sentiment; institutional target requires validation.','Sentimen pemilu umum; target institusi memerlukan validasi.'),T('Sentiment trend and classification basis.','Tren sentimen dan dasar klasifikasi.'))}{panel(3,true,T('Publication activity and top platforms.','Aktivitas publikasi dan platform utama.'),T('Full platform and topic distribution.','Distribusi lengkap platform dan topik.'))}</>}</div>
 <article className="intel-card p-4"><button type="button" aria-expanded={!!expanded.coverage} onClick={()=>toggle('coverage')} className="w-full flex items-center gap-2 text-left"><ShieldCheck size={18} className="text-[#236e64]"/><span className="flex-1 font-semibold text-sm">{T('Intelligence Coverage & Reliability','Cakupan & Keandalan Intelijen')}</span><ChevronDown size={16} className={expanded.coverage?'rotate-180':''}/></button>{expanded.coverage&&<div className="mt-3 border-t pt-3 space-y-2 text-sm text-slate-600">{[['Captured campaign-source records','Catatan sumber kampanye'],['AI assessed records','Catatan dinilai AI'],['Officer-reviewed records','Catatan ditinjau petugas'],['Eligible records','Catatan memenuhi syarat']].map(pair=><div key={pair[0]} className="flex justify-between"><span>{L(pair)}</span><span>—</span></div>)}<p className="text-xs">{T('No coverage figures are available until the authorized data contract is connected.','Angka cakupan belum tersedia sampai kontrak data berizin terhubung.')}</p></div>}</article>
 <p className="text-center text-xs text-slate-500">{T('Interface development · No simulated findings in live workspace','Pengembangan antarmuka · Tanpa temuan simulasi di ruang kerja langsung')}</p>
 {drawer&&<div className="fixed inset-0 z-50 flex justify-end bg-black/30" onClick={()=>setDrawer(null)}><aside role="dialog" aria-modal="true" aria-label={drawer.title} onClick={e=>e.stopPropagation()} onKeyDown={e=>{if(e.key==='Escape')setDrawer(null)}} className="bg-white w-full max-w-xl h-full overflow-y-auto shadow-xl p-5 space-y-4"><div className="flex justify-between items-center gap-2"><h2 className="text-lg font-bold">{drawer.title}</h2><button autoFocus type="button" aria-label={T('Close','Tutup')} onClick={()=>setDrawer(null)}><X size={20}/></button></div><p className="text-sm text-slate-600">{drawer.description}</p><div className="rounded-lg border border-dashed p-6 text-sm text-center text-slate-500">{unavailable}</div><Link to="/inbox?gate1=1" className="text-sm font-semibold text-[#236e64]">{T('Open Human Review','Buka Tinjauan Manusia')} →</Link></aside></div>}
 </div>
}
