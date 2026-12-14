import {Link} from 'react-router-dom';
import {BookOpen,Sparkles,LayoutDashboard,Briefcase} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import '../components/dania/workspace-tabs.css';

// Presentation-only fallback. Never mount an operational assistant, data client,
// query hook, file upload, or source retrieval while runtime access is on hold.
const names={
 dania:['DANIA AI','DANIA AI'],
 knowledge:['Knowledge Depository','Repositori Pengetahuan'],
 electoral:['Electoral Intelligence','Intelijen Pemilu'],
 bawaslu:['BAWASLU Intelligence','Intelijen BAWASLU'],
 candidate:['Candidate Intelligence','Intelijen Kandidat'],
 cases:['Case Management','Manajemen Kasus']
};
export default function WorkspaceSectionStatus({section}){
 const {language}=useLanguage(),id=language==='id';
 const T=(en,local)=>id?local:en;
 const name=names[section]?.[id?1:0]||'Workspace';
 const resource=section==='dania'||section==='knowledge';
 const Icon=section==='dania'?Sparkles:section==='knowledge'?BookOpen:section==='cases'?Briefcase:LayoutDashboard;
 return <div data-testid="workspace-section-status" data-i18n-exempt="true" className="space-y-4 max-w-6xl mx-auto">
  <header className="v211-section-banner"><div><p className="v211-kicker">{resource?T('Resources','Sumber Daya'):section==='cases'?T('Operations','Operasi'):T('Intelligence','Intelijen')}</p><h1>{name}</h1></div></header>
  {resource&&<nav aria-label={T('Resource pages','Halaman sumber daya')} className="grid grid-cols-2 gap-2 rounded-xl border bg-white p-2">
   <Link to="/dania-ai" aria-current={section==='dania'?'page':undefined} className={'rounded-lg px-3 py-3 text-center text-sm font-semibold '+(section==='dania'?'bg-[#801b24] text-white':'text-slate-700 hover:bg-slate-50')}>DANIA AI</Link>
   <Link to="/dania-knowledge" aria-current={section==='knowledge'?'page':undefined} className={'rounded-lg px-3 py-3 text-center text-sm font-semibold '+(section==='knowledge'?'bg-[#801b24] text-white':'text-slate-700 hover:bg-slate-50')}>{names.knowledge[id?1:0]}</Link>
  </nav>}
  <section className="intel-card p-6 md:p-10 min-h-[320px] flex flex-col items-center justify-center text-center gap-4">
   <span className="grid place-items-center w-14 h-14 rounded-xl bg-[#f8e9ea] text-[#801b24]"><Icon size={28} aria-hidden="true"/></span>
   <h2 className="text-xl font-semibold text-slate-800">{name}</h2>
   <p className="max-w-lg text-sm text-slate-600">{section==='dania'?T('The assistant page is open in layout-only mode. No chat, retrieval, history, or AI requests are connected.','Halaman asisten terbuka dalam mode tampilan. Percakapan, pengambilan data, riwayat, dan permintaan AI tidak terhubung.'):section==='knowledge'?T('The document workspace is not connected. No documents are loaded or uploaded.','Ruang dokumen belum terhubung. Tidak ada dokumen yang dimuat atau diunggah.'):section==='cases'?T('The separate Case Management page is not connected to the existing workflow.','Halaman Manajemen Kasus terpisah belum terhubung ke alur kerja yang ada.'):T('Dedicated domain layout is pending. No operational records are displayed here.','Tampilan domain khusus belum selesai. Tidak ada catatan operasional yang ditampilkan di sini.')}</p>
   <p className="text-xs text-slate-500">{T('Layout only · runtime acceptance pending','Tampilan saja · penerimaan runtime tertunda')}</p>
  </section>
 </div>;
}
