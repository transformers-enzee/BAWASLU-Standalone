import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {registry} from '@/components/intel/useIntel';
const panel='intel-card p-4 sm:p-5 space-y-3';
const button='rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-50';
const labels={date:'Event date',administrative_name:'Administrative location',document_id:'Official document ID'};
export default function Dev1PublicDocumentDemo(){
 const [split,setSplit]=useState('validation'),[data,setData]=useState(null),[busy,setBusy]=useState(true),[error,setError]=useState('');
 useEffect(()=>{let live=true;setBusy(true);setData(null);setError('');
 registry('dev1PublicDocumentDemo',{mode:'catalog',split}).then(r=>{if(live)setData(r)}).catch(()=>{if(live)setError('Regression catalogue unavailable.')}).finally(()=>{if(live)setBusy(false)});
 return()=>{live=false}},[split]);
 async function run(mode){
  setBusy(true);setError('');try{setData(await registry('dev1PublicDocumentDemo',{mode,split}))}catch(e){setError('Regression demonstration unavailable.')}finally{setBusy(false)}
 }
 const result=data?.result;
 return <main data-testid="dev1-public-document-demo" data-i18n-exempt="true" className="mx-auto max-w-6xl space-y-5 pb-8">
 <header className="space-y-2"><Link to="/administration/assessment-qa" className="underline text-sm">Back to Testing Centre</Link>
 <h1 className="text-2xl font-semibold">Public-document evaluation</h1>
 <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">Synthetic regression only. Prepared answers demonstrate the scorer, not AI accuracy. No paid AI requests, live social posts or officer records.</p>
 {data&&<p className="text-xs text-slate-500">Dataset: {data.version}</p>}</header>
 <section className={panel}>
 <label className="block text-sm">Fixture split<select className="intel-input block w-full sm:w-auto mt-1" disabled={busy} value={split} onChange={e=>setSplit(e.target.value)}><option value="validation">Validation (visible regression)</option><option value="refine">Refinement</option></select></label>
 <div className="flex flex-wrap gap-2"><button className={button} disabled={busy||!data} onClick={()=>run('reference')}>Run reference-answer demo</button><button className={button} disabled={busy||!data} onClick={()=>run('example_errors')}>Run example-error demo</button></div>
 <div className="flex flex-wrap gap-2"><button className={button} disabled={busy||!data} onClick={()=>run("request_preview")}>Preview model request (free)</button><button className={button} disabled={busy||!data} onClick={()=>run("compare_prepared")}>Compare prepared examples</button></div>
 <p className="text-sm text-slate-600">Actual provider requests: 0 · Live execution disabled</p>
 {busy&&<p role="status">Loading…</p>}{error&&<p role="alert">{error}</p>}
 </section>
 {data?.preview&&<section className={panel}><h2 className="font-semibold">Free model request preview</h2><p>{data.preview.case_count} cases · 1 planned request · {data.preview.output_token_cap} maximum output tokens</p><p className="text-sm">Model: {data.preview.model} · Payload: {data.preview.request_bytes} bytes</p><p className="text-sm text-amber-800">Shared accounting proposed; not provisioned. Paid browser execution remains disabled.</p></section>}
 {data?.comparison&&<section className={panel}><h2 className="font-semibold">Prepared comparison — not model accuracy</h2><p>{data.comparison.left.correct}/{data.comparison.left.count} → {data.comparison.right.correct}/{data.comparison.right.count} correct</p><div className="flex flex-wrap gap-2">{Object.entries(data.comparison.changes).map(([k,v])=><span key={k} className="rounded border px-2 py-1 text-xs">{k.replaceAll('_',' ')}: {v}</span>)}</div></section>}
 {result&&<section className={panel} data-testid="public-document-demo-results"><h2 className="font-semibold">Prepared regression result</h2><p className="text-2xl font-semibold">{result.summary.correct}/{result.summary.count} correct</p><p className="text-sm">Not measured model accuracy</p><div className="grid sm:grid-cols-3 gap-2">{Object.entries(result.by_field).map(([field,r])=><div key={field} className="border rounded-lg p-3"><p className="text-sm">{labels[field]}</p><p className="font-semibold">{r.correct}/{r.count}</p></div>)}</div><div className="flex flex-wrap gap-2">{Object.entries(result.summary.errors).map(([status,count])=><span key={status} className="rounded border px-2 py-1 text-xs">{status.replaceAll('_',' ')}: {count}</span>)}</div></section>}
 {data&&<section className={panel}><h2 className="font-semibold">Fictional reference examples ({data.cases.length})</h2>{data.cases.map(c=><article key={c.id} className="border-t py-3 space-y-1"><p className="text-xs text-slate-500">{c.id} · {labels[c.field]}</p><p>{c.text}</p><p className="text-sm"><strong>Reference answer:</strong> {c.expected??'Insufficient information'}</p>{c.quote&&<p className="text-sm text-slate-600">Source excerpt: {c.quote}</p>}{result&&<p className="text-sm"><strong>Prepared result:</strong> {result.details.find(r=>r.id===c.id)?.status.replaceAll('_',' ')}</p>}</article>)}</section>}
 </main>
}
