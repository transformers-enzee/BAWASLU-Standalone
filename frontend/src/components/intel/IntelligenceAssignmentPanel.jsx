import {useEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {CheckCircle2,ArrowRight,ClipboardList,FileText,Loader2} from 'lucide-react';
import {Dialog,DialogContent,DialogTitle,DialogDescription} from '@/components/ui/dialog';
import {assignmentOfficers,assignmentPayload,caseDeskRequest,DESK_LINKS_CHANGED,wibDay} from '@/lib/caseDesk.mjs';

const input='w-full min-w-0 h-10 rounded-md border border-[#cbd3da] bg-white px-3 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#a52a2f]/30 disabled:bg-slate-50';
const outline='inline-flex items-center justify-center rounded-md border border-[#cbd3da] bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50';
const primary='inline-flex items-center justify-center gap-2 rounded-md bg-[#801b24] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#a52a2f] disabled:opacity-50';
const empty={title:'',department:'',assignee_id:null,due_date:'',priority:'No priority'};

function Field({label,required,children}){
 return <label className="block space-y-1.5 text-sm font-semibold text-slate-700"><span>{label}{required&&<span className="text-[#a52a2f]"> *</span>}</span>{children}</label>;
}

export default function IntelligenceAssignmentPanel({target,language='en',onClose}){
 const T=(en,id)=>language==='id'?id:en;
 const [preview,setPreview]=useState(null),[v,setV]=useState(empty),[error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[success,setSuccess]=useState(null),[attempt,setAttempt]=useState(0);
 const pending=useRef(false),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[]);
 useEffect(()=>{
  const ctrl=new AbortController();
  setLoading(true);setError('');setPreview(null);
  caseDeskRequest('/desk/prepare-preview','POST',{origin:target.origin,evidence_keys:target.evidenceKeys||[]},ctrl.signal).then(data=>{
   if(!ctrl.signal.aborted){setPreview(data);setLoading(false)}
  }).catch(e=>{if(!ctrl.signal.aborted){setError(e.message);setLoading(false)}});
  return()=>ctrl.abort();
 },[target,attempt]);
 const close=()=>{if(!pending.current)onClose()};
 const set=(key,value)=>setV(prev=>({...prev,[key]:value}));
 const officers=preview?assignmentOfficers(preview.options,preview.sources):[];
 const invalidDate=v.due_date&&v.due_date<wibDay();
 const ready=Boolean(preview&&v.title.trim()&&v.department&&v.assignee_id&&v.due_date&&!invalidDate);
 async function persist(send){
  if(pending.current||!preview||invalidDate||(send&&!ready))return;
  pending.current=true;setBusy(true);setError('');
  try{
   const res=await caseDeskRequest('/desk/cases','POST',assignmentPayload(target.origin,preview,v,send));
   if(!Number.isInteger(res.case_id)||res.case_id<=0)throw Error('Case Management did not confirm the assignment.');
   window.dispatchEvent(new Event(DESK_LINKS_CHANGED));
   if(mounted.current)setSuccess({caseId:res.case_id,existing:res.existing===true,send});
  }catch(e){if(mounted.current)setError(e.message)}
  finally{pending.current=false;if(mounted.current)setBusy(false)}
 }
 const heading=success?(success.existing?T('Assignment already exists','Penugasan sudah tersedia'):success.send?T('Assignment sent to assigned officer','Penugasan dikirim ke petugas'):T('Draft saved','Draf tersimpan')):T('Prepare Assignment','Siapkan Penugasan');
 return <Dialog open onOpenChange={open=>{if(!open)close()}}>
  <DialogContent className="!bg-white !text-slate-900 !p-0 !gap-0 w-[calc(100%-24px)] max-w-[520px] max-h-[90dvh] overflow-y-auto rounded-xl" onEscapeKeyDown={e=>{if(pending.current)e.preventDefault()}} onInteractOutside={e=>e.preventDefault()}>
   <header className="border-b border-slate-200 px-5 py-4 pr-12">
    <DialogTitle className="text-lg font-bold">{success?T('Assignment confirmation','Konfirmasi penugasan'):heading}</DialogTitle>
    <DialogDescription className="mt-1 text-xs text-slate-500">{target.domainLabel}</DialogDescription>
   </header>
   {success?<div className="space-y-5 px-5 py-6">
    <div role="status" className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
     <CheckCircle2 className="mt-0.5 shrink-0 text-emerald-700" size={23}/>
     <div className="min-w-0"><h3 className="text-base font-bold text-emerald-900">{heading}</h3><p className="mt-1 text-sm leading-relaxed text-emerald-800">{success.existing?T('This priority is already linked to Case Management.','Prioritas ini sudah terhubung dengan Manajemen Kasus.'):success.send?T('The case is awaiting acceptance in Case Management.','Kasus menunggu penerimaan di Manajemen Kasus.'):T('Your assignment is saved in Case Management and has not been sent.','Penugasan tersimpan di Manajemen Kasus dan belum dikirim.')}</p></div>
    </div>
    <div className="flex flex-wrap justify-end gap-2"><button type="button" className={outline} onClick={close}>{T('Stay here','Tetap di sini')}</button><Link to={'/case-management?case_id='+success.caseId} className={primary}>{T('Go to Case Management','Buka Manajemen Kasus')}<ArrowRight size={16}/></Link></div>
   </div>:<>
    <div className="space-y-4 px-5 py-4">
     <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-1.5">
      <div className="flex items-center gap-1.5 text-xs font-semibold text-[#801b24]"><ClipboardList size={14}/>{T('Priority Action','Tindakan Prioritas')}</div>
      <div className="text-sm font-bold leading-snug break-words">{target.title}</div>
      {preview&&<div className="flex items-center gap-1.5 text-xs text-slate-600"><FileText size={13}/>{preview.sources.length} {T('eligible reviewed evidence records linked','catatan bukti ditinjau dan terhubung')}</div>}
     </div>
     {loading?<div role="status" className="flex gap-2 items-center text-sm text-slate-600"><Loader2 size={16} className="animate-spin"/>{T('Checking eligible evidence and officers…','Memeriksa bukti dan petugas yang memenuhi syarat…')}</div>:null}
     {error&&<div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}{!preview&&<button type="button" className="ml-2 underline font-semibold" onClick={()=>setAttempt(n=>n+1)}>{T('Retry','Coba lagi')}</button>}</div>}
     {preview&&<fieldset disabled={busy} className="space-y-3 min-w-0">
      <Field label={T('Assignment title','Judul penugasan')} required><input className={input} maxLength={240} value={v.title} onChange={e=>set('title',e.target.value)} placeholder={T('Enter assignment title','Masukkan judul penugasan')}/></Field>
      <Field label={T('Responsible unit','Unit penanggung jawab')} required><select className={input} value={v.department} onChange={e=>set('department',e.target.value)}><option value="">{T('Select unit','Pilih unit')}</option>{preview.options.departments.map(d=><option key={d} value={d}>{d}</option>)}</select></Field>
      <Field label={T('Assigned officer','Petugas yang ditugaskan')} required><select className={input} value={v.assignee_id??''} onChange={e=>set('assignee_id',e.target.value?Number(e.target.value):null)}><option value="">{T('Select officer','Pilih petugas')}</option>{officers.map(o=><option key={o.id} value={o.id}>{o.name}{o.province?' · '+o.province:''}</option>)}</select></Field>
      {!officers.length&&<p className="text-xs text-slate-600">{T('No eligible receiving officer is available. You can still save a draft.','Tidak ada petugas penerima yang memenuhi syarat. Anda masih dapat menyimpan draf.')}</p>}
      <div className="grid grid-cols-2 gap-3">
       <Field label={T('Priority','Prioritas')}><select className={input} value={v.priority} onChange={e=>set('priority',e.target.value)}><option value="No priority">{T('No priority','Tidak ada prioritas')}</option><option value="Urgent">{T('Urgent','Mendesak')}</option></select></Field>
       <Field label={T('Due date (WIB)','Tenggat (WIB)')} required><input type="date" min={wibDay()} className={input} value={v.due_date} onChange={e=>set('due_date',e.target.value)}/></Field>
      </div>
      {invalidDate&&<p role="alert" className="text-xs text-red-700">{T('Due date cannot be in the past (WIB).','Tenggat tidak boleh di masa lalu (WIB).')}</p>}
     </fieldset>}
    </div>
    <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-white px-5 py-3">
     <button type="button" className={outline} disabled={busy} onClick={close}>{T('Cancel','Batal')}</button>
     <div className="flex flex-wrap gap-2"><button type="button" className={outline} disabled={!preview||busy||!!invalidDate} onClick={()=>persist(false)}>{T('Save draft','Simpan draf')}</button><button type="button" className={primary} disabled={!ready||busy} onClick={()=>persist(true)}>{busy&&<Loader2 size={15} className="animate-spin"/>}{T('Send assignment','Kirim penugasan')}</button></div>
    </footer>
   </>}
  </DialogContent>
 </Dialog>;
}
