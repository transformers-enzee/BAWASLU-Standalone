import * as Dialog from '@radix-ui/react-dialog';
import WatchlistPlatformBadge from './WatchlistPlatformBadge';

const platformLabel=value=>({instagram:'Instagram',tiktok:'TikTok',youtube:'YouTube',
 facebook:'Facebook',x:'X',threads:'Threads',reddit:'Reddit'})[String(value||'').toLowerCase()]||value||'Unsupported';

export default function WatchlistBulkCollectDialog({
 open,onOpenChange,loading,preview,error,starting,onStart,results,pending
}){
 const rows=preview?.eligible||[];
 const skipped=preview?.skipped||[];
 const outcomeCount=rows.filter(row=>results?.[row.account_id]&&
  !['QUEUED','RUNNING'].includes(results[row.account_id].state)).length;
 return <Dialog.Root open={open} onOpenChange={onOpenChange}>
  <Dialog.Portal>
   <Dialog.Overlay className="fixed inset-0 z-[100] bg-slate-900/50"/>
   <Dialog.Content className="fixed left-1/2 top-1/2 z-[101] flex w-[min(95vw,620px)] max-h-[86vh] -translate-x-1/2 -translate-y-1/2 flex-col gap-3 overflow-y-auto rounded-xl bg-white p-5 shadow-2xl"
    aria-describedby="bulk-collection-description" data-testid="watchlist-bulk-collection-dialog">
    <div className="flex items-start justify-between gap-4">
     <div>
      <Dialog.Title className="text-lg font-bold text-[#243447]">Collect latest posts — All Accounts</Dialog.Title>
      <Dialog.Description id="bulk-collection-description" className="mt-1 text-sm text-slate-600">
       Check registered public accounts across supported platforms. Online News is excluded.
       Eligible unfinished collections resume from their verified checkpoints.
       Each account uses its own verified attribution and stored checkpoint.
      </Dialog.Description>
     </div>
     <Dialog.Close className="rounded-md border px-3 py-1.5 text-sm" aria-label="Close bulk collection">✕</Dialog.Close>
    </div>
    {loading&&<p role="status" className="text-sm text-slate-600">Checking account eligibility and provider budget…</p>}
    {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    {!loading&&preview&&<>
     <div className="rounded-lg bg-[#f7f3f3] p-3 text-sm text-[#263345]">
      <strong>{rows.length} eligible {rows.length===1?'account':'accounts'}</strong>
      {rows.some(r=>r.collection_mode==='CONTINUE')&&<span className="block text-xs text-slate-700">
       {rows.filter(r=>r.collection_mode!=='CONTINUE').length} fresh · {rows.filter(r=>r.collection_mode==='CONTINUE').length} continuing
      </span>}
      <span className="block text-xs text-slate-600">
       Up to {preview.max_credits_estimate} SocialCrawl credits for this request. Actual spend depends on each provider response and the configured daily budget. No AI assessment is triggered.
      </span>
     </div>
     <div className="space-y-2" aria-label="Eligible accounts">
      {rows.map(row=><div key={row.account_id} className="flex items-center gap-2 rounded-lg border border-slate-200 p-2.5 text-sm">
       <WatchlistPlatformBadge platform={row.platform}/>
       <span className="min-w-0 flex-1 break-all">{platformLabel(row.platform)} · {row.handle}
        {row.collection_mode==='CONTINUE'&&<span className="block text-xs text-blue-700">Continue saved collection · up to 1 credit</span>}
       </span>
       <span className="text-xs text-slate-600" data-testid={'bulk-account-state-'+row.account_id}>
        {results?.[row.account_id]?.message||'Ready'}
       </span>
      </div>)}
     </div>
     {!!skipped.length&&<details className="rounded-lg border border-amber-100 bg-amber-50 p-3 text-sm">
      <summary className="cursor-pointer font-semibold text-amber-900">
       {skipped.length} skipped account(s) — unavailable, review required or unsupported
      </summary>
      <div className="mt-2 space-y-2">
       {skipped.map(row=><p key={row.account_id} className="text-xs text-amber-900">
        {platformLabel(row.platform)} · {row.handle||'Unknown'}: {row.reason}
       </p>)}
      </div>
     </details>}
     {(pending||outcomeCount>0)&&<div role="status" data-testid="bulk-account-collection-progress" className="space-y-2 rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
       <strong>{outcomeCount} of {rows.length} accounts settled</strong>
       <span className="text-xs">{pending?'Checking remaining accounts…':'Latest account outcomes'}</span>
      </div>
      <progress aria-label="Account collection progress" className="h-2 w-full accent-[#8d1f2e]" value={outcomeCount} max={rows.length||1}/>
      <p className="text-xs">Collection is sequential and each source reports its own outcome. You may close this dialog and reopen live progress; collection continues on the server.</p>
     </div>}
     <div className="flex justify-end gap-2 border-t pt-3">
      <Dialog.Close className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium">Close</Dialog.Close>
      {!pending&&!Object.keys(results||{}).length&&<button type="button" className="rounded-lg bg-[#8d1f2e] px-4 py-2 text-sm font-semibold text-white disabled:opacity-50"
       disabled={starting||loading||rows.length===0||!preview.preview_token} onClick={onStart}
       data-testid="confirm-bulk-account-collection">
       {starting?'Submitting…':'Confirm collection'}
      </button>}
     </div>
    </>}
   </Dialog.Content>
  </Dialog.Portal>
 </Dialog.Root>;
}
