import React from 'react';
const messages={
 ORIGINAL_FAILURE_REQUIRED:['Recovery requires a recorded failed original evaluation.','Pemulihan memerlukan evaluasi asli yang tercatat gagal.'],
 INVALID_QUOTA_CONFIGURATION:['Invalid quota configuration; execution blocked.','Konfigurasi kuota tidak valid; eksekusi diblokir.'],
 EXECUTION_DISABLED:['Paid execution is disabled by configuration.','Eksekusi berbayar dinonaktifkan oleh konfigurasi.'],
 PROVIDER_KEY_NOT_CONFIGURED:['Provider configuration required.','Konfigurasi penyedia diperlukan.'],
 PROTECTED_ACCOUNTING_REQUIRED:['Protected request accounting required.','Akuntansi permintaan terlindungi diperlukan.'],
 EXISTING_RECEIPT:['An existing receipt prevents duplicate execution.','Tanda terima yang ada mencegah eksekusi duplikat.'],
 UTC_DAILY_ALLOWANCE_EXHAUSTED:['Daily allowance exhausted; resets at 00:00 UTC (08:00 Malaysia time).','Kuota harian habis; diatur ulang pukul 00:00 UTC.'],
 TOTAL_ALLOWANCE_EXHAUSTED:['Total evaluation allowance exhausted.','Kuota evaluasi total habis.'],
 ADVANCED_PHASE1_REQUIRED:['A completed actual advanced Phase 1 receipt is required.','Tanda terima fase 1 lanjutan aktual yang selesai diperlukan.'],
 NO_FOLLOWUP_REQUIRED:['No cases selected for additional verification.','Tidak ada contoh terpilih untuk verifikasi tambahan.']
};
export default function FixtureExecutionReadiness({blockers,isEnglish}){
 if(!Array.isArray(blockers)||!blockers.length)return null;
 return <div className="rounded bg-slate-50 p-2 text-xs" data-testid="fixture-execution-readiness">
 <strong>{isEnglish?'Execution readiness':'Kesiapan eksekusi'}</strong>
 {blockers.map(code=><p key={code}>{messages[code]?.[isEnglish?0:1]||code}</p>)}
 </div>
}
