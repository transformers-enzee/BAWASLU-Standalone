import CollectionProgressView from './CollectionProgressView';

/** Account checks expose settled-account receipts, not live provider row totals. */
export default function WatchlistAccountProgress({rows,results={},pending=false,submitting=false}){
 const states=rows.map(row=>results[row.account_id]);
 const settled=states.filter(result=>['DONE','BLOCKED'].includes(result?.state)).length;
 const finished=!pending&&!submitting&&rows.length>0&&settled===rows.length;
 const unconfirmed=!pending&&!submitting&&!finished;
 const terminal=finished||unconfirmed;
 const attention=terminal&&(unconfirmed||states.some(result=>result?.state==='BLOCKED'||['FAILED','PARTIAL'].includes(result?.receipt?.status)||result?.receipt?.attribution_gap||result?.receipt?.provider_outcome_uncertain));
 const saved=states.map(result=>result?.receipt?.new_posts).filter(value=>Number.isSafeInteger(value)&&value>=0);
 const receipts=states.filter(result=>result?.receipt).length;
 const percent=rows.length>1?Math.round(settled*100/rows.length):finished?100:null;
 return <CollectionProgressView
  title={submitting?'Submitting collection…':unconfirmed?'Collection outcome not confirmed':finished?
   (attention?'Collection finished — review required':'Collection completed'):'Collecting posts from registered accounts…'}
  step={submitting?0:finished&&!attention?3:finished?2:1} terminal={terminal} attention={attention}
  percent={percent} percentLabel="Account outcomes confirmed" unknownLabel="Waiting for the account collection receipt"
  progressDetail={pending&&rows.length>1&&<span className="font-semibold">{settled} of {rows.length} accounts settled</span>}
  metrics={finished?[
   {label:'Accounts settled',value:settled+' / '+rows.length,testId:'account-collection-settled'},
   {label:'Posts saved',value:saved.length===receipts&&receipts>0?saved.reduce((a,b)=>a+b,0).toLocaleString():'Unavailable',testId:'account-collection-saved'},
  ]:[]}>
  {finished&&attention&&<p className="text-xs text-amber-800">Some accounts need review. Saved results are retained.</p>}
  {unconfirmed&&<p className="text-xs text-amber-800">Refresh the account status before requesting another collection.</p>}
 </CollectionProgressView>;
}
