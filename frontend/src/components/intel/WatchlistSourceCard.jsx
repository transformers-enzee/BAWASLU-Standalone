import WatchlistPlatformBadge from './WatchlistPlatformBadge';
import WatchlistNativeDiagnostic from './WatchlistNativeDiagnostic';
import {useLanguage} from '@/lib/LanguageContext';
const safeUrl=value=>{try{const x=new URL(value);return ['https:','http:'].includes(x.protocol)?x.href:null}catch{return null}};
const labels={instagram:'Instagram',tiktok:'TikTok',youtube:'YouTube',facebook:'Facebook',twitter:'X',x:'X',threads:'Threads',reddit:'Reddit'};
const platformName=value=>labels[String(value||'').toLowerCase()]||value||'Public account';
const states={BUDGET_PAUSED:'Paused',PENDING:'Pending',WAITING:'Awaiting next check',RUNNING:'Collecting',RECOVERY_REQUIRED:'Review required',OUTCOME_UNCERTAIN:'Outcome uncertain',DISABLED:'Disabled',READY:'Ready'};
export default function WatchlistSourceCard({account,status,notice,canManage,developerTools,manualFetchAvailable,busy,pendingAccount,person,onCollect,onRestart,onContinue}){
 const {language}=useLanguage(),id=language==='id';
 const a=account,s=status,hold=Boolean(s?.provider_attribution_hold),blocked=hold||['RECOVERY_REQUIRED','OUTCOME_UNCERTAIN','RUNNING'].includes(s?.state);
 const statesId={BUDGET_PAUSED:'Dijeda',PENDING:'Menunggu',WAITING:'Menunggu pemeriksaan berikutnya',RUNNING:'Sedang dikumpulkan',RECOVERY_REQUIRED:'Perlu ditinjau',OUTCOME_UNCERTAIN:'Hasil belum pasti',DISABLED:'Dinonaktifkan',READY:'Siap'};
 const stateName=hold?(id?'Penautan sumber perlu ditinjau':'Attribution review required'):(id?statesId[s?.state]:states[s?.state])||s?.state?.replaceAll('_',' ')||(id?'Belum diperiksa':'Not checked');
 const isSupported=['instagram','tiktok','youtube','facebook','twitter','x','threads','reddit'].includes(String(a.platform||'').toLowerCase());
 const identityValid=s?.identity_status==='REGISTERED_PROFILE_URL_MATCH';
 const disabled=busy||Boolean(pendingAccount)||!manualFetchAvailable||!s||person.status!=='Active'||blocked||!isSupported||!identityValid;
 const sourceUrl=safeUrl(a.url);
 return <article className="v18-source-card" aria-label={platformName(a.platform)+' registered public profile'}>
  <header className="v18-source-card-heading">
   <div className="v18-source-identity"><WatchlistPlatformBadge platform={a.platform}/><div><span className="v18-source-platform">{platformName(a.platform)}</span><h4>{a.handle||'Registered public profile'}</h4></div></div>
   <span className={'v18-source-state'+(blocked||s?.state==='BUDGET_PAUSED'?' v18-source-state-attention':'')}>{stateName}</span>
  </header>
  <div className="v18-source-card-body">
   <div className="v18-source-field"><span>Public profile URL</span>{sourceUrl?<a href={sourceUrl} target="_blank" rel="noopener noreferrer">{a.url} ↗</a>:<strong>URL unavailable</strong>}</div>
   <div className="v18-source-facts">
    <div><span>Account association</span><strong>{s?.identity_status==='REGISTERED_PROFILE_URL_MATCH'?'Profile URL and handle match':s?.identity_status?'Requires verification':'Verification pending'}</strong></div>
    <div><span>Latest collection</span><strong>{s?.latest_collection?String(s.latest_collection.new_posts??0)+(id?' unggahan baru yang ditautkan':' newly linked posts'):(id?'Belum ada hasil pengumpulan selesai':'No completed receipt')}</strong><small>{s?.latest_collection?.provider_outcome_uncertain?'Administrator review required':'Only saved attributed posts counted'}</small></div>
   </div>
   {!isSupported&&<p className="v18-source-feedback">Collection unavailable on this platform. Online News is not included in public-account collection.</p>}
   {isSupported&&!identityValid&&<p className="v18-source-feedback">Verify the registered public profile URL and handle before collecting.</p>}
   {notice&&<p role="status" className="v18-source-feedback">{notice.message}</p>}
   {blocked&&<p role="status" className="v18-source-feedback">{s?.state==='RECOVERY_REQUIRED'&&!hold&&s?.continuation_run_id
    ?'Previous collection was incomplete. Continue from its verified saved cursor before collecting new posts.'
    :s?.state==='RECOVERY_REQUIRED'&&!hold&&s?.restart_run_id
    ?'The saved collection has a terminal gap. An explicitly approved fresh check is available.'
    :s?.state==='RECOVERY_REQUIRED'&&!hold
    ?'Recovery is unavailable because a matching saved collection receipt or valid cursor was not found. Ask an administrator to reconcile the collection history; saved posts are retained.'
    :'Administrator review required before retrying this source.'}</p>}
   {!manualFetchAvailable&&s?.state==='BUDGET_PAUSED'&&<p role="status" className="v18-source-feedback">Collection is paused. Saved posts remain available.</p>}
   {developerTools&&s?.last_error&&<p className="v18-source-feedback">{s.last_error}</p>}
  </div>
  <footer className="v18-source-card-footer"><span>One source · manual collection only</span><div className="v18-source-actions">
   {canManage&&<button type="button" className="v18-source-collect" disabled={disabled} onClick={onCollect}>Collect latest posts</button>}
   {canManage&&!hold&&s?.restart_run_id&&<button type="button" className="v18-source-secondary" disabled={busy||Boolean(pendingAccount)||!manualFetchAvailable||person.status!=='Active'} onClick={()=>onRestart(s)}>Start fresh check</button>}
   {canManage&&!hold&&s?.continuation_run_id&&<button type="button" className="v18-source-secondary" disabled={busy||Boolean(pendingAccount)||!manualFetchAvailable||person.status!=='Active'} onClick={()=>onContinue(s)}>Continue saved collection</button>}
  </div></footer>
  {developerTools&&s?.latest_collection&&<details className="v18-source-diagnostics"><summary>Collection diagnostics</summary>
   <p>Last collection: {s.latest_collection.status} · {s.latest_collection.new_posts??0} newly linked · {s.latest_collection.credits_used??0} recorded credits</p>
   {s.latest_collection.attribution_gap&&<p>Some returned records were excluded because attribution could not be validated.</p>}
   {s.latest_collection.returned_items!=null&&<p>Returned: {s.latest_collection.returned_items} · skipped: {s.latest_collection.skipped_attribution??0}</p>}
   {Object.entries(s.latest_collection.attribution_reasons||{}).map(([reason,value])=><p key={reason}>{reason.replaceAll('_',' ')}: {value}</p>)}
   {Object.keys(s.latest_collection.author_field_diagnostics||{}).length>0&&<p>Author field diagnostics are retained; raw identifiers are hidden.</p>}
  </details>}
  {developerTools&&canManage&&hold&&String(a.platform).toLowerCase()==='instagram'&&<WatchlistNativeDiagnostic key={s.provider_attribution_hold.run_id} candidateId={String(person.id)} accountId={String(a.id)} holdRunId={s.provider_attribution_hold.run_id}/>}
 </article>;
}
