import {useState} from 'react';
import {base44} from '@/api/base44Client';
import Gate1RightDrawer from './Gate1RightDrawer';

const VALUES=['RELEVANT','HIGHLY_RELEVANT','UNCERTAIN','IRRELEVANT'];
const BASES=[
  ['SOURCE_MISMATCH','Source differs from saved value'],
  ['WRONG_ATTRIBUTION','Incorrect identity or jurisdiction'],
  ['MISSING_CONTEXT','Missing or incomplete information'],
  ['CONTEXT_ERROR','Incorrect contextual interpretation'],
  ['OUTSIDE_SCOPE','Possibly outside electoral supervision scope'],
  ['FICTION_SATIRE','Fictional or satirical context'],
  ['INSUFFICIENT_EVIDENCE','Insufficient supporting evidence'],
  ['OTHER','Other (explain)'],
];
const safeUrl=(value)=>{if(!value)return true;try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!!u.hostname&&!u.username&&!u.password}catch{return false}};

export default function Gate1OperationalRelevance({campaignId,detail,onSaved}){
  const [open,setOpen]=useState(false);
  const [value,setValue]=useState('');
  const [basis,setBasis]=useState('SOURCE_MISMATCH');
  const [reason,setReason]=useState('');
  const [reference,setReference]=useState('');
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [notice,setNotice]=useState('');
  const T=(en,id)=>id||en;
  const current=String(detail?.effective_relevance||'UNASSESSED').toUpperCase();
  const original=String(detail?.original_ai_relevance||'Not provided').toUpperCase();
  function begin(){setValue(current==='UNASSESSED'?'':current);setBasis('SOURCE_MISMATCH');setReason('');setReference('');setError('');setOpen(true);}
  async function save(){
    if(!detail?.can_correct_relevance||!value||!VALUES.includes(value)||reason.trim().length<10||!basis||!safeUrl(reference)||busy)return;
    setBusy(true);setError('');setNotice('');
    try{
      await base44.inboxHumanReview.correct(campaignId,detail.result_id,{
        field:'relevance',value,expected_revision:detail.relevance_revision,
        expected_assessment_id:detail.assessment_id,
        expected_source_digest:detail.source_integrity_digest,
        reason:reason.trim(),correction_basis:basis,evidence_url:reference.trim()
      });
      setOpen(false);setNotice('Election relevance correction saved to audit history. Original AI assessment remains preserved.');
      onSaved?.(false);
    }catch(e){setError(e.message||'Unable to save election relevance correction. Refresh the record and try again.');}
    finally{setBusy(false);}
  }
  if(!detail?.can_correct_relevance){
    if(detail?.qa_audit_only&&detail?.qa_correction_block_reason)
      return <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900" role="status" data-testid="gate1-qa-correction-block">
        {detail.qa_correction_block_reason}
      </p>;
    return null;
  }
  return <section className="space-y-2" data-testid="gate1-operational-relevance-editor">
    <div className="flex items-center justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs text-slate-500">Election relevance</p>
        <p className="text-sm font-semibold text-slate-900">{current.replaceAll('_',' ')}</p>
        <p className="text-[11px] text-slate-500">Original AI value: {original.replaceAll('_',' ')}</p>
        {notice&&<p role="status" className="mt-1 text-[11px] text-emerald-700">{notice}</p>}
      </div>
      <button type="button" className="intel-ghost shrink-0 text-xs" data-testid="gate1-operational-relevance-edit" onClick={begin}>Edit</button>
    </div>
    <Gate1RightDrawer open={open} title="Edit election relevance"
      description="Review the original evidence and record a justified correction."
      widthClass="max-w-[600px]" onClose={()=>setOpen(false)} onSave={save}
      saveLabel={busy?'Saving…':'Save correction'}
      saveDisabled={busy||!VALUES.includes(value)||reason.trim().length<10||!basis||!safeUrl(reference)}>
      <div className="space-y-4 text-sm">
        <section className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2" data-testid="gate1-operational-relevance-case-content">
          <h3 className="text-xs font-semibold text-slate-700">Case content</h3>
          <p className="text-sm font-semibold leading-5 text-slate-900 whitespace-pre-wrap break-words">{String(detail.text_content||'No source excerpt available.').slice(0,520)}</p>
          {detail.canonical_url&&<a className="break-all text-[11px] font-semibold text-[#801b24] underline" href={detail.canonical_url} target="_blank" rel="noopener noreferrer">Open original source ↗</a>}
        </section>
        <section className="space-y-2">
          <h3 className="text-sm font-semibold">Current value</h3>
          <div className="rounded-lg bg-slate-100 px-4 py-3 text-sm font-bold">{current.replaceAll('_',' ')}</div>
          <p className="text-xs text-blue-800">ⓘ Original value: <strong>{original.replaceAll('_',' ')}</strong></p>
        </section>
        <label className="block text-xs font-semibold">Effective value *
          <select className="intel-input w-full mt-1" value={value} onChange={e=>setValue(e.target.value)} data-testid="gate1-operational-relevance-value">
            <option value="">Select effective value</option>
            {VALUES.map(v=><option key={v} value={v}>{v.replaceAll('_',' ')}</option>)}
          </select>
        </label>
        <label className="block text-xs font-semibold">Correction basis *
          <select className="intel-input w-full mt-1" value={basis} onChange={e=>setBasis(e.target.value)} data-testid="gate1-operational-relevance-basis">
            {BASES.map(([v,label])=><option key={v} value={v}>{label}</option>)}
          </select>
        </label>
        <label className="block text-xs font-semibold">Justification *
          <span className="mt-1 block font-normal text-slate-500">Short reason (minimum 10 characters)</span>
          <textarea className="intel-input w-full mt-1" rows={3} maxLength={600} value={reason} onChange={e=>setReason(e.target.value)} placeholder="Enter justification for the change..." data-testid="gate1-operational-relevance-justification"/>
        </label>
        <label className="block text-xs font-semibold">Supporting reference (optional)
          <input type="url" className="intel-input w-full mt-1" value={reference} onChange={e=>setReference(e.target.value)} placeholder="Add link, document, or other reference..." data-testid="gate1-operational-relevance-reference"/>
        </label>
        {error&&<p role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">{error}</p>}
        <p className="flex gap-2 rounded-lg border border-amber-100 bg-amber-50 p-3 text-xs leading-5 text-slate-700">ⓘ Corrections are recorded in the audit history. Original source evidence and the original AI assessment are preserved. This does not publish an insight or verify a legal violation.</p>
      </div>
    </Gate1RightDrawer>
  </section>;
}
