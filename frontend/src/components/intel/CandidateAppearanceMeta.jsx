import {useState} from 'react';
import * as Dialog from '@radix-ui/react-dialog';
import {registry} from './useIntel';

const errorMessage=error=>error?.response?.data?.detail||error?.response?.data?.error||error?.message||'Request failed';
const safeSource=url=>{
 try {const parsed=new URL(url);return parsed.protocol==='https:'?parsed.href:null}
 catch{return null}
};
const INDONESIAN_PROVINCES = ['Aceh','Sumatera Utara','Sumatera Barat','Riau','Jambi','Sumatera Selatan','Bengkulu','Lampung','Kepulauan Bangka Belitung','Kepulauan Riau','DKI Jakarta','Jawa Barat','Jawa Tengah','DI Yogyakarta','Jawa Timur','Banten','Bali','Nusa Tenggara Barat','Nusa Tenggara Timur','Kalimantan Barat','Kalimantan Tengah','Kalimantan Selatan','Kalimantan Timur','Kalimantan Utara','Sulawesi Utara','Sulawesi Tengah','Sulawesi Selatan','Sulawesi Tenggara','Gorontalo','Sulawesi Barat','Maluku','Maluku Utara','Papua','Papua Barat','Papua Selatan','Papua Tengah','Papua Pegunungan','Papua Barat Daya'];
const initialForm=()=>({
 event_date:'',country:'Indonesia',province:'',city:'',
 source_url:'',source_title:'',evidence_excerpt:'',confirmed:false,
});
const fields={
 en:{
  last:'Last verified appearance',reported:'Reported public activity',topic:'Geographic mention',missing:'No source-backed location yet',unavailable:'Location records unavailable',
  reportedDate:'Report dated',eventDateLabel:'Event on',notVerified:'Source-reported · Not independently verified',contextOnly:'Place mentioned in a post · Not evidence the candidate was there',
  recorded:'Record',details:'Source details',recordTitle:'Record verified public appearance',
  detailTitle:'Verified public appearance',source:'Public source',eventDate:'Event date',
  country:'Country',province:'Province',city:'City (optional, overseas only)',
  sourceTitle:'Source headline',sourceUrl:'Public HTTPS source URL',
  excerpt:'Excerpt confirming candidate attendance at a public event',
  confirm:'I checked the source and confirmed a historical public appearance, not the candidate’s current position.',
  submit:'Save verified record',close:'Close',cancel:'Cancel',
  history:'Historical public event only · Not a live location',
  verified:'Officer-verified from a public source',
  correction:'Withdraw incorrect record',withdrawReason:'Reason for withdrawing this record',
  withdraw:'Withdraw verified record',
 },
 id:{
  last:'Kemunculan terverifikasi',reported:'Kegiatan publik yang dilaporkan',topic:'Penyebutan lokasi',missing:'Belum ada lokasi bersumber',unavailable:'Catatan lokasi tidak tersedia',
  reportedDate:'Laporan tanggal',eventDateLabel:'Kegiatan tanggal',notVerified:'Dilaporkan sumber · Belum diverifikasi mandiri',contextOnly:'Lokasi disebut dalam unggahan · Bukan bukti kandidat berada di sana',
  recorded:'Catat',details:'Lihat sumber',recordTitle:'Catat kemunculan publik terverifikasi',
  detailTitle:'Kemunculan publik terverifikasi',source:'Sumber publik',eventDate:'Tanggal kegiatan',
  country:'Negara',province:'Provinsi',city:'Kota (opsional, hanya di luar negeri)',
  sourceTitle:'Judul sumber',sourceUrl:'Tautan HTTPS sumber publik',
  excerpt:'Kutipan sumber yang mengonfirmasi kehadiran kandidat di kegiatan publik',
  confirm:'Saya telah memeriksa sumber dan memastikan kegiatan publik historis ini, bukan lokasi kandidat saat ini.',
  submit:'Simpan catatan terverifikasi',close:'Tutup',cancel:'Batal',
  history:'Kegiatan publik historis · Bukan lokasi langsung',
  verified:'Diverifikasi petugas berdasarkan sumber publik',
  correction:'Batalkan catatan keliru',withdrawReason:'Alasan pembatalan catatan',
  withdraw:'Batalkan catatan terverifikasi',
 }
};
const formatDate=(raw,lang,compact)=> {
 if(!/^\d{4}-\d{2}-\d{2}$/.test(raw||''))return '';
 const date=new Date(raw+'T12:00:00Z');
 return new Intl.DateTimeFormat(lang==='id'?'id-ID':'en-GB',
   {day:'numeric',month:'short',...(compact?{}:{year:'numeric'}),timeZone:'UTC'}).format(date);
};

export default function CandidateAppearanceMeta({
 appearance=null,candidateId,language='en',variant='directory',status='ready',
 canRecord=false,onSaved
}){
 const [panel,setPanel]=useState('');
 const [form,setForm]=useState(initialForm);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [reason,setReason]=useState('');
 const [withdrawConfirmed,setWithdrawConfirmed]=useState(false);
 const t=fields[language==='id'?'id':'en'];
 const profile=variant==='profile',source=safeSource(appearance?.source_url);
 const isVerified=appearance?.status==='VERIFIED';
 const isReported=appearance?.kind==='REPORTED_PUBLIC_ACTIVITY';
 const isContext=appearance?.kind==='GEOGRAPHIC_MENTION';
 const displayLabel=isVerified?t.last:isReported?t.reported:isContext?t.topic:t.topic;
 const evidenceDate=appearance?.event_date||appearance?.source_published_at;
 const place=appearance?.location;
 const location=place?(place+(profile?'':(' · '+formatDate(evidenceDate,language,true)))):(status==='unavailable'?t.unavailable:t.missing);
 const dateLabel=isVerified?t.eventDateLabel:t.reportedDate;
 const evidenceStatus=isVerified?t.verified:isReported?t.notVerified:t.contextOnly;
 const update=(key,value)=>setForm(previous=>({...previous,[key]:value}));
 const domestic=form.country.trim().toLocaleLowerCase() === 'indonesia';
 const twoDaysAgo=new Date(Date.now()-2*86400000).toISOString().slice(0,10);
 const open=next=>{setError('');setReason('');setWithdrawConfirmed(false);setPanel(next)};
 async function submitRecord(event){
  event.preventDefault();
  if(!form.confirmed||busy)return;
  setBusy(true);setError('');
  try{
   await registry('candidateAppearanceRecord',{
    ...form,
    country:form.country.trim(),
    province:domestic?form.province.trim():'',
    city:domestic?'':form.city.trim()
   },candidateId);
   setForm(initialForm());setPanel('');onSaved?.();
  }catch(e){setError(errorMessage(e))}
  finally{setBusy(false)}
 }
 async function withdraw(event){
  event.preventDefault();
  if(!withdrawConfirmed||reason.trim().length<10||busy||!appearance?.id)return;
  setBusy(true);setError('');
  try{
   await registry('candidateAppearanceWithdraw',{
    appearance_id:appearance.id,reason:reason.trim(),confirmed:true
   },candidateId);
   setPanel('');onSaved?.();
  }catch(e){setError(errorMessage(e))}
  finally{setBusy(false)}
 }
 if(status==='loading'&&!place)return null;
 return <>
  <div data-testid={'candidate-last-appearance-'+variant}
   className={profile?'mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[#66717b]':
    'mt-1 flex flex-wrap items-center gap-1.5 text-[11px] leading-4 text-[#707983]'}>
   <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>
   </svg>
   <span>{displayLabel}: <strong className="font-semibold text-[#59636e]" data-testid="candidate-last-appearance-location">{location}</strong></span>
   {profile&&evidenceDate&&<span>· {dateLabel} {formatDate(evidenceDate,language,false)}</span>}
   {profile&&appearance&&<button type="button" onClick={()=>open('details')} className="font-semibold text-[#872430] hover:underline">
    {t.details}</button>}
   {profile&&canRecord&&<button type="button" onClick={()=>open('record')} className="font-semibold text-[#872430] hover:underline">
    {t.recorded}</button>}
  </div>
  {profile&&<Dialog.Root open={panel==='record'} onOpenChange={v=>{if(!v)setPanel('')}}>
   <Dialog.Portal>
    <Dialog.Overlay className="fixed inset-0 z-[110] bg-slate-950/50"/>
    <Dialog.Content data-testid="candidate-appearance-record-dialog" className="fixed left-1/2 top-1/2 z-[111] w-[min(94vw,560px)] max-h-[88vh] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-[#e7e3df] bg-white p-5 shadow-2xl">
     <div className="flex items-center justify-between gap-3">
      <Dialog.Title className="text-lg font-bold text-[#243447]">{t.recordTitle}</Dialog.Title>
      <Dialog.Close className="rounded border px-2 py-1 text-xs" aria-label={t.close}>✕</Dialog.Close>
     </div>
     <Dialog.Description className="mt-1 text-xs text-slate-600">{t.history}</Dialog.Description>
     <form onSubmit={submitRecord} className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
      <label className="block text-xs font-semibold text-slate-700">{t.eventDate}
       <input className="intel-input mt-1 w-full" type="date" required max={twoDaysAgo}
        value={form.event_date} onChange={e=>update('event_date',e.target.value)}/></label>
      <label className="block text-xs font-semibold text-slate-700">{t.country}
       <input className="intel-input mt-1 w-full" required maxLength={100} value={form.country}
        onChange={e=>update('country',e.target.value)}/></label>
      {domestic?<label className="block text-xs font-semibold text-slate-700">{t.province}
       <select className="intel-input mt-1 w-full" required value={form.province}
        onChange={e=>update('province',e.target.value)}>
        <option value="">—</option>
        {INDONESIAN_PROVINCES.map(name=><option key={name} value={name}>{name}</option>)}
       </select></label>:
       <label className="block text-xs font-semibold text-slate-700">{t.city}
       <input className="intel-input mt-1 w-full" maxLength={100} value={form.city}
        placeholder="Kuala Lumpur" onChange={e=>update('city',e.target.value)}/></label>}
      <label className="block text-xs font-semibold text-slate-700 sm:col-span-2">{t.sourceTitle}
       <input className="intel-input mt-1 w-full" required minLength={8} maxLength={240}
        value={form.source_title} onChange={e=>update('source_title',e.target.value)}/></label>
      <label className="block text-xs font-semibold text-slate-700 sm:col-span-2">{t.sourceUrl}
       <input className="intel-input mt-1 w-full" type="url" pattern="https://.*" required maxLength={1500}
        placeholder="https://…" value={form.source_url}
        onChange={e=>update('source_url',e.target.value)}/></label>
      <label className="block text-xs font-semibold text-slate-700 sm:col-span-2">{t.excerpt}
       <textarea className="intel-input mt-1 w-full" rows={3} minLength={30} maxLength={1000}
        required value={form.evidence_excerpt}
        onChange={e=>update('evidence_excerpt',e.target.value)}/></label>
      <label className="flex gap-2 text-xs text-slate-600 sm:col-span-2">
       <input type="checkbox" className="mt-1" checked={form.confirmed}
        onChange={e=>update('confirmed',e.target.checked)}/><span>{t.confirm}</span></label>
      {error&&<p className="text-xs text-red-700 sm:col-span-2" role="alert">{error}</p>}
      <div className="flex justify-end gap-2 sm:col-span-2">
       <button type="button" className="rounded border px-3 py-2 text-xs" onClick={()=>setPanel('')}>{t.cancel}</button>
       <button type="submit" disabled={busy||!form.confirmed}
        className="rounded bg-[#872430] px-3 py-2 text-xs font-bold text-white disabled:opacity-50">{busy?'…':t.submit}</button>
      </div>
     </form>
    </Dialog.Content>
   </Dialog.Portal>
  </Dialog.Root>}
  {profile&&appearance&&<Dialog.Root open={panel==='details'} onOpenChange={v=>{if(!v)setPanel('')}}>
   <Dialog.Portal>
    <Dialog.Overlay className="fixed inset-0 z-[110] bg-slate-950/50"/>
    <Dialog.Content data-testid="candidate-appearance-details-dialog" className="fixed left-1/2 top-1/2 z-[111] w-[min(94vw,520px)] max-h-[85vh] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-xl border border-[#e7e3df] bg-white p-5 shadow-2xl">
     <div className="flex items-start justify-between gap-3">
      <div><Dialog.Title className="text-lg font-bold text-[#243447]">{isVerified?t.detailTitle:displayLabel}</Dialog.Title>
       <Dialog.Description className="mt-1 text-xs text-slate-600">{isVerified?t.history:evidenceStatus}</Dialog.Description></div>
      <Dialog.Close className="rounded border px-2 py-1 text-xs" aria-label={t.close}>✕</Dialog.Close>
     </div>
     <div className="mt-4 space-y-2 text-sm">
      <p><strong>{place}</strong> · {dateLabel} {formatDate(evidenceDate,language,false)}</p>
      <p className={'text-xs font-semibold '+(isVerified?'text-[#357b61]':'text-slate-600')}>{evidenceStatus}</p>
      <p className="font-semibold text-[#263447]">{appearance.source_title}</p>
      <blockquote className="border-l-2 border-[#d3d9df] pl-3 text-xs leading-5 text-slate-600">{appearance.evidence_excerpt}</blockquote>
      {source&&<a href={source} target="_blank" rel="noreferrer noopener" className="inline-block text-xs font-semibold text-[#872430] underline">{t.source} ↗</a>}
     </div>
     {canRecord&&isVerified&&<form onSubmit={withdraw} className="mt-5 space-y-2 border-t pt-4">
      <p className="text-xs font-semibold text-slate-700">{t.correction}</p>
      <label className="block text-xs text-slate-600">{t.withdrawReason}
       <textarea className="intel-input mt-1 w-full" rows={2} minLength={10} maxLength={500}
        value={reason} onChange={e=>setReason(e.target.value)}/></label>
      <label className="flex gap-2 text-xs text-slate-600">
       <input type="checkbox" checked={withdrawConfirmed} onChange={e=>setWithdrawConfirmed(e.target.checked)}/>
       <span>{t.correction}</span>
      </label>
      {error&&<p role="alert" className="text-xs text-red-700">{error}</p>}
      <button type="submit" disabled={busy||reason.trim().length<10||!withdrawConfirmed}
       className="rounded border border-[#c79da3] px-3 py-1.5 text-xs font-semibold text-[#872430] disabled:opacity-40">{t.withdraw}</button>
     </form>}
    </Dialog.Content>
   </Dialog.Portal>
  </Dialog.Root>}
 </>;
}
