// Read-only framework relevance and potential-violation screening for one post.
// Screening only: a screened type is never a legal finding or a confirmed violation.
const RELEVANCE_LABEL={SUPPORTED:'Supported',NOT_SUPPORTED:'Not supported',UNRESOLVED:'Unresolved',NOT_ASSESSED:'Not assessed'};
const VIOLATION_LABEL={POSSIBLE:'Possible indication',CONTEXT_REVIEW:'Needs context',NO_INDICATION:'No indication',UNRESOLVED:'Unresolved',NOT_ASSESSED:'Not assessed',FAILED:'Screening failed'};
// Why a screening record holds no result, so "Not assessed" is never unexplained.
const SKIP_REASON={CAPABILITY_DISABLED:'Screening is switched off for this deployment.',NO_REQUEST_CAPACITY:'Screening did not run: the campaign had no AI request budget left for it.'};

function Dimension({title,value}){
 const dimension=value||{};
 const criteria=Array.isArray(dimension.criteria)?dimension.criteria:[];
 return <p>
  <span className="font-semibold">{title}:</span> {RELEVANCE_LABEL[dimension.status]||dimension.status||'Not assessed'}
  {criteria.length>0&&<span> · {criteria.map(c=>`${c.code} ${c.label}`).join(', ')}</span>}
 </p>;
}

export default function FrameworkScreening({record}){
 if(!record)return null;
 const relevance=record.relevance||{};
 const violation=record.violation||{};
 const possible=Array.isArray(violation.possible)?violation.possible:[];
 const context=Array.isArray(violation.context_review)?violation.context_review:[];
 return <div className="rounded-lg border border-slate-300 bg-slate-50 p-3 space-y-1 text-xs" data-testid="framework-screening">
  <strong>Framework screening</strong>
  <Dimension title="Electoral relevance" value={relevance.electoral}/>
  <Dimension title="BAWASLU relevance" value={relevance.bawaslu}/>
  <p><span className="font-semibold">Potential violation:</span> {VIOLATION_LABEL[violation.status]||violation.status||'Not assessed'}
   {violation.error?` · ${violation.error}`:''}</p>
  {possible.length>0&&<ul className="list-disc pl-4 space-y-1">
   {possible.map(t=><li key={t.code}><span className="font-semibold">{t.code} {t.label}</span>
    {t.quote?<span className="italic"> · “{t.quote}”</span>:null}</li>)}
  </ul>}
  {context.length>0&&<p><span className="font-semibold">Needs context:</span> {context.map(t=>`${t.code} ${t.label}`).join(', ')}</p>}
  {SKIP_REASON[record.reason||violation.reason||relevance.reason]&&<p className="text-amber-700">{SKIP_REASON[record.reason||violation.reason||relevance.reason]}</p>}
  <p className="text-[11px] text-slate-600">Screening only — officer verification required. Not a legal finding.</p>
 </div>;
}
