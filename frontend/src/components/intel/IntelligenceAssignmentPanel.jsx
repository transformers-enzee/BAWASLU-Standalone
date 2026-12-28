import {useEffect,useRef,useState} from 'react';
import {Link} from 'react-router-dom';
import {CheckCircle2,ArrowRight,FileText,Loader2,ChevronLeft,ChevronRight,ExternalLink} from 'lucide-react';
import * as DialogPrimitive from '@radix-ui/react-dialog';
import {assignmentOfficers,assignmentPayload,caseDeskRequest,DESK_LINKS_CHANGED,wibDay,caseReference} from '@/lib/caseDesk.mjs';
import {DraftReference,DraftSourceCard} from './AssignmentDraftHeader';
import './intelligence-assignment-panel.css';

function Field({label,required,children}){
 return <label className="ia-field"><span>{label}{required&&<b> *</b>}</span>{children}</label>;
}
function safeSourceUrl(value){
 try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)?u.href:''}catch{return ''}
}
export default function IntelligenceAssignmentPanel({target,language='en',onClose,fromCaseManagement=false,onSaved,onViewCase}){
 const T=(en,id)=>language==='id'?id:en;
 const [preview,setPreview]=useState(null),[v,setV]=useState(()=>({title:'',department:'',assignee_id:null,due_date:wibDay(),priority:'No priority',objective:''})),[error,setError]=useState(''),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[success,setSuccess]=useState(null),[attempt,setAttempt]=useState(0),[showEvidence,setShowEvidence]=useState(false);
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
 const set=(key,value)=>setV(prev=>({...prev,[key]:value,...(key==='department'&&value!==prev.department?{assignee_id:null}:{})}));
 const sources=preview?.sources||[],officers=preview?assignmentOfficers(preview.options,sources):[];
 const canPersist=Boolean(preview&&!preview.blocked_reason&&sources.length);
 const invalidDate=v.due_date&&v.due_date<wibDay();
 const ready=Boolean(canPersist&&v.title.trim()&&v.department&&officers.some(o=>o.id===v.assignee_id)&&v.due_date&&!invalidDate);
 const places=[...new Set(sources.map(x=>x.verified_province).filter(Boolean))];
 const pendingReview=sources.filter(s=>s.review_required===true).length;
 const blockedMessage=preview?.blocked_reason==='NO_SCOPED_EVIDENCE'?T('No cited evidence matches your verified receiving province.','Tidak ada bukti yang dirujuk sesuai dengan provinsi penerima terverifikasi.'):T('No authorized cited evidence is available for this assignment.','Tidak ada bukti yang dirujuk dan diizinkan untuk penugasan ini.');
 async function persist(send){
  if(pending.current||!canPersist||invalidDate||(send&&!ready))return;
  pending.current=true;setBusy(true);setError('');
  try{
   const res=await caseDeskRequest('/desk/cases','POST',assignmentPayload(target.origin,preview,v,send));
   if(!Number.isInteger(res.case_id)||res.case_id<=0)throw Error('Case Management did not confirm the assignment.');
   window.dispatchEvent(new Event(DESK_LINKS_CHANGED));
   if(mounted.current){setSuccess({caseId:res.case_id,reference:caseReference({id:res.case_id,created_at:res.created_at}),existing:res.existing===true,send});onSaved?.(res.case_id)}
  }catch(e){if(mounted.current)setError(e.message)}
  finally{pending.current=false;if(mounted.current)setBusy(false)}
 }
 const heading=success?(success.existing?T('Assignment already exists','Penugasan sudah tersedia'):success.send?T('Assignment sent to assigned officer','Penugasan dikirim ke petugas'):T('Draft saved','Draf tersimpan')):T('Assignment draft','Draf penugasan');
 return <DialogPrimitive.Root open onOpenChange={open=>{if(!open)close()}}>
  <DialogPrimitive.Portal>
   <DialogPrimitive.Overlay className="ia-overlay"/>
   <DialogPrimitive.Content className="ia-drawer" onEscapeKeyDown={e=>{if(pending.current)e.preventDefault()}} onPointerDownOutside={e=>e.preventDefault()} onOpenAutoFocus={e=>e.preventDefault()}>
    <div className="ia-top"><button type="button" onClick={close} disabled={busy}><ChevronLeft size={16}/>{fromCaseManagement?T('Back to board','Kembali ke papan'):T('Back to Intelligence','Kembali ke Intelijen')}</button></div>
    <div className="ia-scroll">
     <DraftReference reference={success?success.reference:T('New draft','Draf baru')} domain={target.domainLabel} badge={!success?{label:T('Incomplete','Belum lengkap'),tone:'gray'}:null} onDiscard={!success?close:undefined} busy={busy} discardLabel={T('Discard draft','Buang draf')}/>
     <DialogPrimitive.Title className="ia-title">{heading}</DialogPrimitive.Title>
     <DialogPrimitive.Description className="sr-only">{target.title}</DialogPrimitive.Description>
     {success?<div className="ia-success" role="status">
      <CheckCircle2 size={24}/>
      <div><strong>{heading}</strong><p>{success.existing?T('This priority is already linked to Case Management.','Prioritas ini sudah terhubung dengan Manajemen Kasus.'):success.send?T('The case is awaiting acceptance in Case Management.','Kasus menunggu penerimaan di Manajemen Kasus.'):T('Your assignment is saved in Case Management and has not been sent.','Penugasan tersimpan di Manajemen Kasus dan belum dikirim.')}</p></div>
     </div>:<>
      <DraftSourceCard priorityId={target.priorityId} title={target.title} location={places.join(' · ')||target.location||''} sourceLabel={T('Priority Action','Tindakan Prioritas')} unknownLocation={T('Location not established','Lokasi belum ditetapkan')}/>
      <fieldset disabled={busy} className="ia-fields">
       <Field label={T('Assignment title','Judul penugasan')} required><input maxLength={240} value={v.title} onChange={e=>set('title',e.target.value)} placeholder={T('Enter assignment title','Masukkan judul penugasan')}/></Field>
       <div className="ia-grid">
        <Field label={T('Responsible unit','Unit penanggung jawab')} required><select disabled={loading||!preview} value={v.department} onChange={e=>set('department',e.target.value)}><option value="">{loading?T('Loading units…','Memuat unit…'):T('Select unit','Pilih unit')}</option>{(preview?.options?.departments||[]).map(d=><option key={d} value={d}>{d}</option>)}</select></Field>
        <Field label={T('Assigned officer','Petugas yang ditugaskan')} required><select disabled={!v.department||!canPersist||loading} value={v.assignee_id??''} onChange={e=>set('assignee_id',e.target.value?Number(e.target.value):null)}><option value="">{!v.department?T('Select unit first','Pilih unit dahulu'):T('Select officer','Pilih petugas')}</option>{officers.map(o=><option key={o.id} value={o.id}>{o.name}{o.province?' · '+o.province:''}</option>)}</select></Field>
        <Field label={T('Due date (WIB)','Tenggat (WIB)')} required><input type="date" min={wibDay()} value={v.due_date} onChange={e=>set('due_date',e.target.value)}/></Field>
        <Field label={T('Priority','Prioritas')}><select value={v.priority} onChange={e=>set('priority',e.target.value)}><option value="No priority">{T('No priority','Tidak ada prioritas')}</option><option value="Urgent">{T('Urgent','Mendesak')}</option></select></Field>
       </div>
       <Field label={T('Additional instructions (optional)','Instruksi tambahan (opsional)')}><textarea maxLength={2400} rows={2} value={v.objective} onChange={e=>set('objective',e.target.value)} placeholder={T('Add a note if needed','Tambahkan catatan jika diperlukan')}/></Field>
       {invalidDate&&<p role="alert" className="ia-error">{T('Due date cannot be in the past (WIB).','Tenggat tidak boleh di masa lalu (WIB).')}</p>}
      </fieldset>
      <section className="ia-actions">
       <div className="ia-actions-head"><h3>{T('Recommended actions','Rekomendasi tindakan')}</h3><button type="button" className="ia-evidence-btn" disabled={!sources.length} aria-expanded={showEvidence} onClick={()=>setShowEvidence(x=>!x)}><FileText size={13}/>{T('View evidence','Lihat bukti')} ({sources.length})</button></div>
       {target.actions?.length?<ol>{target.actions.map((a,i)=><li key={i}>{a}</li>)}</ol>:<p className="ia-muted">{T('No recommended actions provided.','Tidak ada rekomendasi tindakan.')}</p>}
       {showEvidence&&sources.length>0&&<div className="ia-evidence-list">{sources.map(s=><article key={s.key}><strong>{s.title||T('Evidence record','Catatan bukti')}</strong>{s.excerpt&&<p>{s.excerpt}</p>}{s.review_required===true&&<small className="block">{T('Human Review incomplete','Tinjauan Petugas belum lengkap')}</small>}{s.verified_province&&<small>{s.verified_province}</small>}{safeSourceUrl(s.source_url)&&<a href={safeSourceUrl(s.source_url)} target="_blank" rel="noopener noreferrer"><ExternalLink size={12}/>{T('Open original source','Buka sumber asli')}</a>}</article>)}</div>}
       {preview&&Number.isInteger(target.citedCount)&&target.citedCount>sources.length&&<p className="ia-muted">{sources.length} {T('eligible for assignment out of','memenuhi syarat penugasan dari')} {target.citedCount} {T('cited evidence records.','catatan bukti yang dirujuk.')}</p>}
      </section>
      {loading&&<p role="status" className="ia-loading"><Loader2 size={15} className="animate-spin"/>{T('Checking cited evidence and authorized officers…','Memeriksa bukti dan petugas berwenang…')}</p>}
      {preview?.blocked_reason&&<div role="status" className="ia-notice">{blockedMessage}</div>}
      {canPersist&&pendingReview>0&&<div role="status" className="ia-notice">{pendingReview}/{sources.length} {T('linked records have not completed Human Review. You can still save or send this assignment for verification.','catatan tertaut belum menyelesaikan Tinjauan Petugas. Penugasan tetap dapat disimpan atau dikirim untuk verifikasi.')}</div>}
      {canPersist&&!officers.length&&<div role="status" className="ia-notice">{T('No eligible receiving officer is available. You can still save a draft.','Tidak ada petugas penerima yang memenuhi syarat. Anda masih dapat menyimpan draf.')}</div>}
      {error&&<div role="alert" className="ia-error">{error}{!preview&&<button type="button" onClick={()=>setAttempt(n=>n+1)}>{T('Retry','Coba lagi')}</button>}</div>}
     </>}
    </div>
    <footer className="ia-footer">
     {success?<><button type="button" className="ia-secondary" onClick={close}>{fromCaseManagement?T('Back to board','Kembali ke papan'):T('Stay here','Tetap di sini')}</button>{fromCaseManagement&&onViewCase?<button type="button" className="ia-primary" onClick={()=>onViewCase(success.caseId)}>{T('View case','Lihat kasus')}<ArrowRight size={15}/></button>:<Link to={'/case-management?case_id='+success.caseId} className="ia-primary">{T('Go to Case Management','Buka Manajemen Kasus')}<ArrowRight size={15}/></Link>}</>:<>
      <button type="button" className="ia-secondary" disabled={!canPersist||busy||!!invalidDate} onClick={()=>persist(false)}>{T('Save draft','Simpan draf')}</button>
      <button type="button" className="ia-primary" disabled={!ready||busy} onClick={()=>persist(true)}>{busy?<Loader2 size={15} className="animate-spin"/>:<ChevronRight size={16}/>} {T('Send','Kirim')}</button>
     </>}
    </footer>
   </DialogPrimitive.Content>
  </DialogPrimitive.Portal>
 </DialogPrimitive.Root>;
}
