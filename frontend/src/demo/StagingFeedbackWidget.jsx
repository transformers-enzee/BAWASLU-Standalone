import {useRef,useState} from 'react';
import {useLocation,Link} from 'react-router-dom';
import {MessageSquareText,X,CheckCircle2,Send} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {base44} from '@/api/base44Client';

const canonicalPages=['/smart-radar','/monitoring','/workspace-status/electoral','/workspace-status/bawaslu','/workspace-status/candidate','/social-listening','/watchlist','/inbox','/smartr-ai'];
export default function StagingFeedbackWidget({dedicated=false}){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const {pathname}=useLocation(),dialog=useRef(null),trigger=useRef(null),field=useRef(null);
 const [message,setMessage]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[sent,setSent]=useState(false);
 const [page,setPage]=useState(dedicated?'/demo/feedback':'/demo/smart-radar');
 function open(){
  setPage('/demo'+(canonicalPages.find(p=>pathname===p||pathname.startsWith(p+'/'))||'/smart-radar'));
  setSent(false);setError('');dialog.current?.showModal();requestAnimationFrame(()=>field.current?.focus());
 }
 function close(){dialog.current?.close();trigger.current?.focus();}
 async function submit(e){
  e.preventDefault();if(!message.trim()||busy)return;setBusy(true);setError('');
  try{await base44.stagingDemoFeedback.submit({message:message.trim(),page_path:dedicated?'/demo/feedback':page});setSent(true);setMessage('');}
  catch(e){setError(e.status===409?T('This feedback has already been received.','Masukan ini sudah diterima.'):e.status===429?T('Too many submissions. Please try again later.','Terlalu banyak kiriman. Silakan coba lagi nanti.'):T('Unable to submit feedback. Please try again.','Masukan gagal dikirim. Silakan coba lagi.'));}
  finally{setBusy(false);}
 }
 const form=<section className="space-y-5 p-6 sm:p-7">
    <div className="flex items-start justify-between gap-3">
     <div className="flex items-center gap-3"><div className="rounded-xl bg-[#f8e9ea] p-3 text-[#801b24]"><MessageSquareText size={22}/></div><div><h2 id="staging-feedback-title" className="text-xl font-bold text-slate-900">{T('Share your feedback','Bagikan masukan Anda')}</h2><p className="mt-1 text-sm text-slate-500">{T('Help us improve SmartRadar.','Bantu kami meningkatkan SmartRadar.')}</p></div></div>
     {!dedicated&&<button type="button" onClick={close} disabled={busy} className="rounded-md p-1 text-slate-500 hover:bg-slate-100" aria-label={T('Close','Tutup')}><X size={20}/></button>}
    </div>
    {sent?<div className="space-y-4"><div role="status" className="flex items-start gap-3 rounded-xl bg-emerald-50 p-4 text-emerald-800"><CheckCircle2 size={22} className="shrink-0"/><div><strong>{T('Thank you for your feedback!','Terima kasih atas masukan Anda!')}</strong><p className="mt-1 text-sm">{T('Your suggestion has been received.','Masukan Anda telah diterima.')}</p></div></div>{dedicated?<div className="flex flex-wrap gap-2"><button type="button" className="intel-button" onClick={()=>setSent(false)}>{T('Submit another response','Kirim masukan lain')}</button><Link to="/smart-radar" className="intel-ghost">{T('Return to Command Centre','Kembali ke Pusat Komando')}</Link></div>:<button type="button" className="intel-button w-full" onClick={close}>{T('Done','Selesai')}</button>}</div>:
     <form onSubmit={submit} className="space-y-4">
      <label className="block text-sm font-semibold text-slate-700" htmlFor="staging-demo-feedback-text">{T('Your feedback','Masukan Anda')}</label>
      <textarea ref={field} id="staging-demo-feedback-text" className="intel-input w-full resize-y min-h-[160px]" value={message} onChange={e=>setMessage(e.target.value)} required maxLength={10000} rows={6} placeholder={T('What could be improved? Share your suggestions, observations, or any issues you encountered.','Apa yang dapat ditingkatkan? Bagikan saran, pengamatan, atau kendala yang Anda temui.')}/>
      <p className="text-xs text-slate-500">{T('Anonymous. Please avoid including personal or confidential information.','Anonim. Hindari mencantumkan informasi pribadi atau rahasia.')}</p>
      {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
      <button type="submit" disabled={!message.trim()||busy} className="intel-button w-full flex items-center justify-center gap-2 disabled:opacity-50"><Send size={16}/>{busy?T('Submitting…','Mengirim…'):T('Submit feedback','Kirim masukan')}</button>
     </form>}
   </section>;
 if(dedicated)return <div data-i18n-exempt="true" className="mx-auto max-w-2xl py-4 sm:py-10"><div className="intel-card rounded-2xl overflow-hidden bg-white">{form}</div></div>;
 return <div data-i18n-exempt="true">
  <button ref={trigger} type="button" onClick={open} className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full border border-white/30 bg-[#801b24] px-4 py-3 text-sm font-semibold text-white shadow-lg hover:bg-[#982630] focus-visible:ring-4 focus-visible:ring-red-200" aria-label={T('Share feedback','Berikan masukan')}><MessageSquareText size={18}/>{T('Feedback','Masukan')}</button>
  <dialog aria-labelledby="staging-feedback-title" ref={dialog} onCancel={e=>{if(busy)e.preventDefault();}} onClose={()=>trigger.current?.focus()} className="m-auto w-[calc(100%-2rem)] max-w-lg rounded-2xl bg-white p-0 shadow-2xl backdrop:bg-slate-900/45">
   {form}

  </dialog>
 </div>;
}
