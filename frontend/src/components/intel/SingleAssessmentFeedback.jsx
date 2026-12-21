// Cost confirmation, progress notice and saved result for one post's AI assessment.
import FrameworkScreening from '@/components/intel/FrameworkScreening';

// A saved location signal is either a plain name or a structured place.
function placeLabel(signal){
 if(typeof signal==='string')return signal.trim();
 if(!signal||typeof signal!=='object')return '';
 const province=String(signal.province||signal.name||'').trim();
 const regency=String(signal.regency_city||'').trim();
 return regency?`${province} › ${regency}`:province;
}
function names(values){return (Array.isArray(values)?values:[]).map(placeLabel).filter(Boolean)}

export default function SingleAssessmentFeedback({preview,busy,onConfirm,onCancel,notice,result}){
 return <>
  {preview&&<div className="rounded-lg border border-amber-300 p-3 space-y-2 text-xs" role="status">
   <strong>Post #{preview.result_id} · {preview.reanalysis?'Versioned AI reanalysis':'AI analysis'} cost preview</strong>
   <p>{preview.estimated_ai_requests} AI request{preview.estimated_ai_requests===1?'':'s'} · SocialCrawl credits: {preview.socialcrawl_credits} · {preview.estimated_ai_cost}.</p>
   {preview.framework_screening&&<p>Includes framework relevance and potential-violation screening; a rejected contract answer is re-asked once, up to {preview.estimated_ai_requests_max} requests.</p>}
   <button type="button" className="intel-button" disabled={busy||!preview.ai_key_configured} onClick={onConfirm}>Confirm paid AI analysis for this post</button>
   <button type="button" className="intel-ghost ml-2" onClick={onCancel}>Cancel</button>
   {!preview.ai_key_configured&&<p>AI provider key not configured.</p>}
  </div>}
  {notice&&<p role="status" className="text-xs">{notice}</p>}
  {result&&<div className="rounded-lg border border-teal-300 bg-teal-50 p-3 space-y-1 text-xs" role="status" data-testid="single-assessment-result">
   <strong>Post #{result.result_id} · AI assessment saved (version {result.assessment_version})</strong>
   <p><span className="font-semibold">Relevance:</span> {result.relevance_label||'—'} · confidence {result.relevance_confidence||'—'} · model {result.model_version||'—'}</p>
   {result.sentiment&&<p><span className="font-semibold">Sentiment:</span> {result.sentiment}{result.sentiment_explanation?' · '+result.sentiment_explanation:''}</p>}
   {result.explanation&&<p className="whitespace-pre-wrap break-words"><span className="font-semibold">Explanation:</span> {result.explanation}</p>}
   {Array.isArray(result.candidate_signals)&&<p data-testid="assessment-candidates"><span className="font-semibold">Candidates:</span> {names(result.candidate_signals).join(', ')||'None named in the post text'}</p>}
   {Array.isArray(result.location_signals)&&<p data-testid="assessment-location"><span className="font-semibold">Location:</span> {names(result.location_signals).join(' · ')||'No province or kota/kabupaten stated in the post text'}</p>}
   <FrameworkScreening record={result.framework_phase1}/>
  </div>}
 </>;
}
