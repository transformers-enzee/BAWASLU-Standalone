import {useEffect,useState} from 'react';
import {registry,useRegistry} from '@/components/intel/useIntel';
import {useLanguage} from '@/lib/LanguageContext';

const initial={enabled:false,max_calls_24h:0,period_days:30,min_refresh_minutes:15,candidate_ids:[],api_key_configured:false,runtime_available:false,active:false};

export default function CandidateIntelligenceAutoSettings(){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 const {items}=useRegistry({candidateOnly:true});
 const candidates=items.filter(c=>c.type==='Candidate'&&c.status==='Active');
 const [settings,setSettings]=useState(initial),[loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[confirmPaid,setConfirmPaid]=useState(false),[specific,setSpecific]=useState(false);
 useEffect(()=>{
  let alive=true;
  registry('candidateIntelligenceAutoSettingsGet').then(res=>{
   if(!alive)return;
   const next={...initial,...(res?.settings||{})};
   setSettings(next);setSpecific((next.candidate_ids||[]).length>0);
  }).catch(e=>alive&&setError(e?.response?.data?.error||e.message)).finally(()=>alive&&setLoading(false));
  return ()=>{alive=false};
 },[]);
 const set=(key,value)=>{setSettings(prev=>({...prev,[key]:value}));setNotice('');if(key==='enabled')setConfirmPaid(false)};
 const toggleCandidate=id=>setSettings(prev=>({...prev,candidate_ids:prev.candidate_ids.includes(id)?prev.candidate_ids.filter(v=>v!==id):[...prev.candidate_ids,id]}));
 async function save(){
  setError('');setNotice('');
  if(settings.enabled&&!confirmPaid){setError(T('Confirm that automatic generation uses paid API calls.','Konfirmasi bahwa pembuatan otomatis menggunakan API berbayar.'));return}
  if(specific&&!settings.candidate_ids.length){setError(T('Select at least one candidate, or choose all candidates.','Pilih setidaknya satu kandidat, atau pilih semua kandidat.'));return}
  setSaving(true);
  try{
   const result=await registry('candidateIntelligenceAutoSettingsSave',{
     enabled:settings.enabled,
     max_calls_24h:Number(settings.max_calls_24h),
     period_days:Number(settings.period_days),
     min_refresh_minutes:Number(settings.min_refresh_minutes),
     candidate_ids:specific?settings.candidate_ids:[],
     confirm_paid_api:settings.enabled&&confirmPaid
   });
   setSettings({...initial,...result.settings});
   setConfirmPaid(false);
   setNotice(T('Settings saved. Changes take effect on the next saved-post check; no API request was started by saving.','Pengaturan disimpan. Perubahan berlaku pada pemeriksaan unggahan tersimpan berikutnya; menyimpan tidak memulai panggilan API.'));
  }catch(e){setError(e?.response?.data?.error||e.message)}
  finally{setSaving(false)}
 }
 return <section className="rounded-xl border border-slate-200 bg-white p-5" data-testid="candidate-auto-settings">
  <div className="flex flex-wrap items-center justify-between gap-3">
   <div><h2 className="text-lg font-semibold">{T('Candidate Intelligence AI Settings','Pengaturan AI Intelijen Kandidat')}</h2>
    <p className="mt-1 text-sm text-slate-600">{T('Manage saved-post briefing refreshes without adding Render environment variables.','Kelola pembaruan ringkasan unggahan tersimpan tanpa menambah variabel lingkungan Render.')}</p></div>
   <span className={'rounded-full px-3 py-1 text-xs font-semibold '+(settings.active?'bg-emerald-50 text-emerald-700':'bg-slate-100 text-slate-600')}>{settings.active?T('Automatic refresh active','Pembaruan otomatis aktif'):T('Automatic refresh off','Pembaruan otomatis nonaktif')}</span>
  </div>
  {loading?<p role="status" className="mt-3 text-sm">{T('Loading settings…','Memuat pengaturan…')}</p>:<div className="mt-4 space-y-4">
   <label className="inline-flex items-center gap-2 text-sm font-semibold"><input type="checkbox" checked={settings.enabled} onChange={e=>set('enabled',e.target.checked)}/>{T('Refresh AI briefing when new candidate posts are saved','Perbarui ringkasan AI ketika unggahan kandidat baru tersimpan')}</label>
   <div className="grid gap-3 sm:grid-cols-3">
    <label className="space-y-1 text-xs font-semibold text-slate-600">{T('Maximum paid model calls / 24 hours','Batas panggilan model berbayar / 24 jam')}
     <input className="intel-input w-full" type="number" min="0" max="300" step="1" aria-label={T('Daily API call limit','Batas panggilan API harian')} value={settings.max_calls_24h} onChange={e=>set('max_calls_24h',e.target.value)} /></label>
    <label className="space-y-1 text-xs font-semibold text-slate-600">{T('AI reporting period','Periode laporan AI')}
     <select className="intel-input w-full" aria-label={T('AI reporting period','Periode laporan AI')} value={settings.period_days} onChange={e=>set('period_days',Number(e.target.value))}>{[7,14,30,90].map(n=><option key={n} value={n}>{n} {T('days','hari')}</option>)}</select></label>
    <label className="space-y-1 text-xs font-semibold text-slate-600">{T('Minimum refresh interval','Interval pembaruan minimum')}
     <select className="intel-input w-full" aria-label={T('Minimum refresh interval','Interval pembaruan minimum')} value={settings.min_refresh_minutes} onChange={e=>set('min_refresh_minutes',Number(e.target.value))}>{[5,15,30,60,180,360,1440].map(n=><option key={n} value={n}>{n===1440?'24 '+T('hours','jam'):n+' '+T('minutes','menit')}</option>)}</select></label>
   </div>
   <div>
    <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={specific} onChange={e=>setSpecific(e.target.checked)}/>{T('Limit automatic generation to selected candidates','Batasi pembuatan otomatis untuk kandidat terpilih')}</label>
    {specific&&<div className="mt-2 flex flex-wrap gap-2">{candidates.map(c=><label key={c.id} className="inline-flex items-center gap-2 rounded-full border border-slate-200 px-3 py-2 text-xs"><input type="checkbox" checked={settings.candidate_ids.includes(Number(c.id))} onChange={()=>toggleCandidate(Number(c.id))}/>{c.name}</label>)}</div>}
   </div>
   <p className="text-xs text-slate-500">{T('The AI secret stays on the server. The daily limit counts model requests, not currency. Reading dashboards or switching language never incurs AI charges.','Kunci API tetap di server. Batas harian menghitung panggilan model, bukan nilai mata uang. Membaca dasbor atau mengganti bahasa tidak memerlukan biaya AI.')}</p>
   {!settings.runtime_available&&<p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">{T('Automatic paid generation cannot run here: the API key is missing or this deployment is read-only.','Pembuatan otomatis berbayar tidak dapat berjalan di sini: kunci API tidak tersedia atau deployment hanya-baca.')}</p>}
   {settings.enabled&&<label className="flex items-start gap-2 rounded-lg bg-amber-50 p-3 text-xs text-amber-950"><input type="checkbox" checked={confirmPaid} onChange={e=>setConfirmPaid(e.target.checked)}/><span>{T('I authorize automatic paid API calls within the daily limit above.','Saya mengizinkan panggilan API berbayar otomatis dalam batas harian di atas.')}</span></label>}
   {error&&<p role="alert" className="text-sm text-red-700">{error}</p>}
   {notice&&<p role="status" className="text-sm text-green-700">{notice}</p>}
   <button type="button" disabled={saving||(settings.enabled&&!confirmPaid)} onClick={save} className="intel-button disabled:opacity-50">{saving?T('Saving…','Menyimpan…'):T('Save AI settings','Simpan pengaturan AI')}</button>
  </div>}
 </section>;
}
