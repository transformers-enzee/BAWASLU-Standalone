import {useEffect,useState} from 'react';
import {useOutletContext} from 'react-router-dom';
import {Download,ExternalLink,MessageSquareText,CheckCircle2,Inbox,RefreshCw} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {base44} from '@/api/base44Client';
const pages=[
 ['/demo/feedback','General Feedback','Masukan Umum'],
 ['/demo/smart-radar','Command Centre','Pusat Komando'],['/demo/monitoring','Monitoring','Pemantauan'],
 ['/demo/workspace-status/electoral','Electoral Intelligence','Intelijen Pemilu'],['/demo/workspace-status/bawaslu','BAWASLU Intelligence','Intelijen BAWASLU'],
 ['/demo/workspace-status/candidate','Candidate Intelligence','Intelijen Kandidat'],['/demo/social-listening','Social Listening','Pemantauan Media Sosial'],
 ['/demo/watchlist','Candidate Listening','Pemantauan Kandidat'],['/demo/inbox','Human Review','Tinjauan Petugas'],['/demo/smartr-ai','SMARTR AI','SMARTR AI']
];
const PAGE_SIZE=50;
export default function StagingDemoFeedback(){
 const {access}=useOutletContext()||{}, {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const allowed=access?.role==='National Administrator'&&access?.status==='Active'&&access?.permissions?.administration===true;
 const [data,setData]=useState(null),[page,setPage]=useState(''),[status,setStatus]=useState('all'),[from,setFrom]=useState(''),[to,setTo]=useState(''),[offset,setOffset]=useState(0);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[revision,setRevision]=useState(0),[reviewing,setReviewing]=useState(null),[exporting,setExporting]=useState(false);
 const filters={page,status,date_from:from,date_to:to};
 const pageName=path=>{const p=pages.find(p=>p[0]===path);return p?T(p[1],p[2]):path;};
 function change(setter,value){setter(value);setOffset(0);}
 useEffect(()=>{
  if(!allowed)return;let active=true;setBusy(true);setError('');
  base44.stagingDemoFeedback.admin({...filters,offset,limit:PAGE_SIZE}).then(result=>{if(active)setData(result)}).catch(()=>{if(active)setError(T('Unable to load feedback.','Gagal memuat masukan.'))}).finally(()=>{if(active)setBusy(false)});
  return()=>{active=false};
 },[allowed,page,status,from,to,offset,revision]);
 async function review(id){
  setReviewing(id);setError('');
  try{await base44.stagingDemoFeedback.review(id);setOffset(0);setRevision(v=>v+1);}
  catch{setError(T('Unable to mark as reviewed.','Gagal menandai sebagai ditinjau.'));}
  finally{setReviewing(null);}
 }
 async function download(){
  setExporting(true);setError('');
  try{await base44.stagingDemoFeedback.export(filters)}
  catch{setError(T('Unable to export feedback.','Gagal mengekspor masukan.'))}
  finally{setExporting(false)}
 }
 if(!allowed)return <p role="alert" className="p-6 text-red-700">{T('National administrator access required.','Akses administrator nasional diperlukan.')}</p>;
 return <main data-i18n-exempt="true" className="mx-auto max-w-[1500px] space-y-5">
  <header className="v211-section-banner"><div><p className="v211-kicker">{T('Administration','Administrasi')}</p><h1>{T('Demo Feedback','Masukan Demo')}</h1><p>{T('Review suggestions from the SmartRadar showcase.','Tinjau saran dari demo SmartRadar.')}</p></div></header>
  <div className="flex flex-wrap justify-end gap-2">
   <a href="/demo" target="_blank" rel="noopener noreferrer" className="intel-ghost inline-flex items-center gap-2"><ExternalLink size={16}/>{T('Launch Demo','Buka Demo')}</a>
   <button type="button" className="intel-ghost inline-flex items-center gap-2" onClick={()=>setRevision(v=>v+1)} disabled={busy}><RefreshCw size={16}/>{T('Refresh','Muat ulang')}</button>
   <button type="button" className="intel-button inline-flex items-center gap-2 disabled:opacity-50" disabled={exporting||busy} onClick={download}><Download size={16}/>{T('Export CSV','Ekspor CSV')}</button>
  </div>
  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
   {[[MessageSquareText,T('Total feedback','Total masukan'),data?.total],[Inbox,T('Unread','Belum ditinjau'),data?.unread],[CheckCircle2,T('Reviewed','Sudah ditinjau'),data?.reviewed]].map(([Icon,label,value])=><div key={label} className="intel-card p-5"><div className="flex items-center gap-2 text-slate-600 text-sm"><Icon size={18}/>{label}</div><p className="mt-2 text-3xl font-bold text-[#801b24]">{value??'—'}</p></div>)}
  </div>
  <section className="intel-card space-y-4 p-5">
   <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
    <label className="text-xs font-semibold text-slate-600">{T('Module','Modul')}<select className="intel-input mt-1 block w-full" value={page} onChange={e=>change(setPage,e.target.value)}><option value="">{T('All modules','Semua modul')}</option>{pages.map(p=><option key={p[0]} value={p[0]}>{T(p[1],p[2])}</option>)}</select></label>
    <label className="text-xs font-semibold text-slate-600">{T('Status','Status')}<select className="intel-input mt-1 block w-full" value={status} onChange={e=>change(setStatus,e.target.value)}><option value="all">{T('All','Semua')}</option><option value="unread">{T('Unread','Belum ditinjau')}</option><option value="reviewed">{T('Reviewed','Sudah ditinjau')}</option></select></label>
    <label className="text-xs font-semibold text-slate-600">{T('From (WIB)','Dari (WIB)')}<input className="intel-input mt-1 block w-full" type="date" value={from} max={to||undefined} onChange={e=>change(setFrom,e.target.value)}/></label>
    <label className="text-xs font-semibold text-slate-600">{T('To (WIB)','Sampai (WIB)')}<input className="intel-input mt-1 block w-full" type="date" value={to} min={from||undefined} onChange={e=>change(setTo,e.target.value)}/></label>
   </div>
   {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
   <h2 className="font-semibold text-slate-800">{T('Feedback submissions','Daftar masukan')} {data&&'('+data.filtered_total+')'}</h2>
   {busy?<p className="text-sm text-slate-500">{T('Loading feedback…','Memuat masukan…')}</p>:data?.rows?.length?data.rows.map(row=><article key={row.id} className="rounded-xl border border-slate-200 p-4 sm:p-5"><div className="flex flex-wrap items-center justify-between gap-2"><div className="flex items-center gap-2"><strong className="text-sm text-[#801b24]">{pageName(row.page_path)}</strong><span className={'rounded-full px-2 py-1 text-xs font-medium '+(row.reviewed_at?'bg-emerald-50 text-emerald-700':'bg-amber-50 text-amber-800')}>{row.reviewed_at?T('Reviewed','Sudah ditinjau'):T('Unread','Belum ditinjau')}</span></div><time className="text-xs text-slate-500">{new Date(row.created_at).toLocaleString(language==='id'?'id-ID':'en-GB',{timeZone:'Asia/Jakarta'})} WIB</time></div><p className="mt-3 whitespace-pre-wrap break-words leading-6 text-sm text-slate-800">{row.message}</p>{!row.reviewed_at&&<button type="button" disabled={reviewing!==null} onClick={()=>review(row.id)} className="intel-ghost mt-3 text-xs inline-flex items-center gap-1.5"><CheckCircle2 size={15}/>{T('Mark as reviewed','Tandai sudah ditinjau')}</button>}</article>):!error&&<p className="rounded-xl border border-dashed border-slate-200 p-8 text-center text-sm text-slate-500">{T('No feedback yet.','Belum ada masukan.')}</p>}
   {data?.filtered_total>PAGE_SIZE&&<div className="flex items-center justify-between gap-3 text-sm"><button type="button" className="intel-ghost" disabled={busy||offset===0} onClick={()=>setOffset(v=>Math.max(0,v-PAGE_SIZE))}>{T('Previous','Sebelumnya')}</button><span>{offset+1}–{Math.min(offset+PAGE_SIZE,data.filtered_total)} / {data.filtered_total}</span><button type="button" className="intel-ghost" disabled={busy||offset+PAGE_SIZE>=data.filtered_total} onClick={()=>setOffset(v=>v+PAGE_SIZE)}>{T('Next','Berikutnya')}</button></div>}
  </section>
 </main>;
}
