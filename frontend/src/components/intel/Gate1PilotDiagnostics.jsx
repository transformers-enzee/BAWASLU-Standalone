import {useEffect,useRef,useState} from 'react';
import {base44} from '@/api/base44Client';

// This component is only mounted in an explicit, authorized administrator QA
// view. The parent keys it to the account and campaign; normal Human Review
// never renders it. The existing server-side read-only authorization is unchanged.
export default function Gate1PilotDiagnostics({campaignId,language}){
  const T=(en,id)=>language==='id'?id:en;
  const [pilotStatus,setPilotStatus]=useState(null);
  const [pilotError,setPilotError]=useState('');
  const [pilotBusy,setPilotBusy]=useState(false);
  const active=useRef(false);
  useEffect(()=>{active.current=true;return()=>{active.current=false}},[]);
  async function checkPilotReadiness(){
    if(!campaignId||pilotBusy)return;
    setPilotBusy(true);setPilotError('');setPilotStatus(null);
    try{
      const result=await base44.inboxHumanReview.pilotReadiness(String(campaignId));
      if(active.current)setPilotStatus(result);
    }catch(e){
      if(active.current)setPilotError(e.message||T('Unable to check pilot readiness','Gagal memeriksa kesiapan pilot'));
    }finally{
      if(active.current)setPilotBusy(false);
    }
  }
  return (
    <details className="intel-card p-3" data-testid="gate1-pilot-diagnostics-disclosure">
      <summary className="cursor-pointer text-xs font-semibold">{T('QA pilot preflight (administrator only)','Pemeriksaan awal pilot QA (khusus administrator)')}</summary>
            <section className="space-y-2 rounded-lg border border-slate-200 p-3" data-testid="gate1-qa-pilot-preflight">
              <h4 className="text-xs font-semibold">{T('Administrator pilot preflight (read only)','Pemeriksaan awal pilot administrator (hanya-baca)')}</h4>
              <p className="text-xs text-slate-500">{T('Checks existing pilot configuration only. Does not create data, enable corrections, call providers or publish intelligence.','Hanya memeriksa konfigurasi pilot yang ada. Tidak membuat data, mengaktifkan koreksi, memanggil penyedia, atau menerbitkan intelijen.')}</p>
              <button type="button" className="intel-ghost text-xs" data-testid="gate1-check-pilot-readiness"
                disabled={pilotBusy||!campaignId} onClick={checkPilotReadiness}>
                {pilotBusy?T('Checking…','Memeriksa…'):T('Check pilot readiness','Periksa kesiapan pilot')}
              </button>
              {pilotError&&<p role="alert" className="text-xs text-rose-800">{pilotError}</p>}
              {pilotStatus&&<div data-testid="gate1-pilot-readiness-report" role="status" className="space-y-1 rounded-md bg-slate-50 p-2 text-xs">
                <p><strong>{T('Pilot type','Jenis pilot')}:</strong> {pilotStatus.qa_pilot_type||'—'}</p>
                <p><strong>{T('Linked evidence','Bukti tertaut')}:</strong> {pilotStatus.linked_source_count??'—'} · <strong>{T('Synthetic','Sintetis')}:</strong> {pilotStatus.synthetic_source_count??'—'} · <strong>{T('Non-synthetic','Non-sintetis')}:</strong> {pilotStatus.non_synthetic_link_count??'—'}</p>
                <p><strong>{T('Pilot write eligibility (diagnostic only)','Kelayakan tulis pilot (hanya diagnostik)')}:</strong> {pilotStatus.ready_for_write_pilot?T('Eligible in isolated QA','Memenuhi syarat di QA terisolasi'):T('Not eligible','Tidak memenuhi syarat')}</p>
                <p className="text-slate-500">{T('This check does not authorize or perform any write.','Pemeriksaan ini tidak mengizinkan atau menjalankan operasi tulis.')}</p>
              </div>}
            </section>
    </details>
  );
}
