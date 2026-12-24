import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {AlertTriangle,CheckCircle2,FlaskConical,History,Play,ShieldAlert} from 'lucide-react';

const AUTH=()=>({Authorization:'Bearer '+(window.localStorage.getItem('bawaslu_access_token')||'')});
async function request(url,body){
 const res=await fetch(url,{method:body?'POST':'GET',cache:'no-store',headers:{...AUTH(),...(body?{'Content-Type':'application/json'}:{})},...(body?{body:JSON.stringify(body)}:{})});
 const data=await res.json().catch(()=>({}));
 if(!res.ok)throw Error(typeof data.detail==='string'?data.detail:'Test set request unsuccessful');
 return data;
}
const DIMENSIONS=[['relevance','Relevance'],['violation','Possible violation'],['incident','Specific incident recorded'],['geography','Event location'],['evidence','Evidence support'],['legal','Legal conclusion'],['unknown','Must stay empty']];
const WORDS={RELEVANT:'Relevant',IRRELEVANT:'Not relevant',UNDETERMINED:'Undetermined',NONE:'None',NEEDS_CONTEXT:'Needs context',POSSIBLE:'Possible',NOT_ASSERTED:'Not asserted',ASSERTED:'Asserted',REPORTED:'Reported',SUPPORTED:'Supported',UNSUPPORTED:'Unsupported',DECLARED:'Declared',incident_date:'Incident date',event_anchor:'Event anchor',locations:'Locations',possible_types:'Possible violation types'};
const word=v=>WORDS[v]||String(v).replaceAll('_',' ');
const dimLabel=key=>(DIMENSIONS.find(d=>d[0]===key)||[key,key])[1];
const words=value=>Array.isArray(value)?(value.length?value.map(word).join(' or '):'None'):word(value);
const panel='rounded-xl border border-slate-200 bg-white p-4 sm:p-5';
const secondary='rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-semibold text-slate-800 disabled:opacity-50';
const chip=on=>'rounded-full border px-3 py-1 text-xs font-semibold '+(on?'border-[#851b29] bg-[#fff5f5] text-[#851b29]':'border-slate-300 bg-white text-slate-600');
const statusPill=s=>'rounded-full px-2 py-0.5 text-xs font-semibold '+(s==='MATCH'?'bg-emerald-50 text-emerald-800':s==='MISMATCH'?'bg-amber-50 text-amber-900':'bg-slate-100 text-slate-600');

export default function AITestSetV1(){
 const [dataset,setDataset]=useState('BAWASLU_AI_TEST_SET_V1');
 const [group,setGroup]=useState('');
 const [catalog,setCatalog]=useState(null),[edits,setEdits]=useState({}),[error,setError]=useState('');
 const [busy,setBusy]=useState(''),[confirm,setConfirm]=useState(false),[saved,setSaved]=useState('');
 const [base,setBase]=useState(''),[head,setHead]=useState('');

 async function refresh(){
  setError('');
  try{
   const c=await request('/api/ai-test-set-v1/catalog?dataset='+encodeURIComponent(dataset));
   setCatalog(c);
   setGroup(prev=>(c.groups&&c.groups.length)?(c.groups.some(g=>g.id===prev)?prev:c.groups[0].id):'');
   setEdits(Object.fromEntries(c.tests.map(t=>[t.key,(t.expected&&Object.keys(t.expected).length)?t.expected:(t.proposed_expected||{})])));
   const versions=c.runs.map(r=>r.run_version);
   setHead(versions[0]?String(versions[0]):'');setBase(versions[1]?String(versions[1]):'');
  }catch(e){setError(e.message);setCatalog(null)}
 }
 useEffect(()=>{refresh()},[dataset]);

 function toggle(key,dimension,value){
  setSaved('');
  setEdits(prev=>{
   const current=prev[key]||{};const list=current[dimension]||[];
   const next=list.includes(value)?list.filter(v=>v!==value):[...list,value];
   return {...prev,[key]:{...current,[dimension]:next}};
  });
 }
 async function save(key){
  setBusy('save-'+key);setError('');
  try{await request('/api/ai-test-set-v1/expectations',{dataset_id:dataset,test_key:key,expected:edits[key],note:''});setSaved(key);await refresh()}
  catch(e){setError(e.message)}finally{setBusy('')}
 }
 async function runAll(){
  setBusy('run');setError('');
  try{const out=await request('/api/ai-test-set-v1/run',{dataset_id:dataset,confirm_ai_cost:true,use_cache:true,...(activeGroup?{test_keys:activeGroup.keys}:{})});
   setConfirm(false);await refresh();setSaved('ran:'+out.run_version);
  }catch(e){setError(e.message)}finally{setBusy('')}
 }

 const groups=catalog?.groups||[];
 const activeGroup=groups.find(g=>g.id===group);
 const visibleTests=(catalog?.tests||[]).filter(t=>!groups.length||t.group===group);
 const list=value=>Array.isArray(value)&&value.length?value.join('; '):'none';
 const runs=catalog?.runs||[];
 const baseRun=runs.find(r=>String(r.run_version)===base);
 const headRun=runs.find(r=>String(r.run_version)===head);
 const latest=catalog?.latest_comparison||[];
 const report=catalog?.latest_report||{};

 return <main className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
  <section className={panel+' space-y-3'}>
   <div className="flex flex-wrap items-center gap-2">
    <FlaskConical size={20} className="text-[#851b29]"/>
    <h1 className="text-lg font-semibold">AI Assessment Test Sets</h1>
    {catalog&&<span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">{catalog.dataset_id} · v{catalog.dataset_version}</span>}
    {catalog&&<span className={'rounded-full px-2 py-0.5 text-xs font-semibold '+(catalog.enabled?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-900')}>{catalog.enabled?'Enabled':'Disabled in this environment'}</span>}
   </div>
   <div className="flex flex-wrap items-center gap-2" data-testid="dataset-switch">
    <span className="text-xs font-semibold text-slate-700">Dataset</span>
    {(catalog?.dataset_ids||['BAWASLU_AI_TEST_SET_V1']).map(id=><button key={id} type="button" className={chip(dataset===id)}
     disabled={busy==='run'} onClick={()=>{setDataset(id);setSaved('');setConfirm(false)}}>{id.replace('BAWASLU_AI_TEST_SET_','Test Set ')}</button>)}
   </div>
   {groups.length>0&&<div className="flex flex-wrap items-center gap-2" data-testid="group-switch">
    <span className="text-xs font-semibold text-slate-700">Group</span>
    {groups.map(g=><button key={g.id} type="button" className={chip(group===g.id)} disabled={busy==='run'}
     onClick={()=>{setGroup(g.id);setSaved('');setConfirm(false)}}>{g.id} · {g.title} ({g.keys.length})</button>)}
   </div>}
   <p className="text-sm text-slate-600">Real Social Listening posts assessed with the existing Phase 1 contract, then compared against human expectations. A run sends at most {catalog?.max_calls_per_run||5} paid AI requests, one per post, with no automatic retry, and reuses an identical earlier result only when the contract, prompt version, model and post snapshot are unchanged. No operational record, Human Review queue entry or violation finding is created here.</p>
   {catalog&&catalog.dataset_prompt_version&&catalog.dataset_prompt_version!==catalog.prompt_version&&
    <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">This dataset was written for {catalog.dataset_prompt_version}, but the running prompt is {catalog.prompt_version}. A round now measures the running prompt against these expectations.</p>}
   {catalog&&<dl className="grid grid-cols-2 gap-2 text-xs text-slate-600 sm:grid-cols-5">
    <div><dt className="font-semibold text-slate-800">Dataset contract</dt><dd className="break-words">{catalog.dataset_contract||catalog.contract}</dd></div>
    <div><dt className="font-semibold text-slate-800">Dataset context</dt><dd className="break-words">{catalog.dataset_context||'—'}</dd></div>
    <div><dt className="font-semibold text-slate-800">Dataset prompt</dt><dd className="break-words">{catalog.dataset_prompt_version||catalog.prompt_version}</dd></div>
    <div><dt className="font-semibold text-slate-800">Running contract</dt><dd className="break-words">{catalog.contract}</dd></div>
    <div><dt className="font-semibold text-slate-800">Running prompt</dt><dd className="break-words">{catalog.prompt_version}</dd></div>
    <div><dt className="font-semibold text-slate-800">Model</dt><dd className="break-words">{catalog.model}</dd></div>
    <div><dt className="font-semibold text-slate-800">Paid rounds today</dt><dd>{catalog.limits.daily_used} of {catalog.limits.daily_runs}</dd>
     {catalog.limits.daily_runs_capped&&<dd className="text-amber-900">Requested {catalog.limits.daily_runs_requested}, capped at {catalog.limits.daily_runs}</dd>}</div>
    <div><dt className="font-semibold text-slate-800">Paid calls used</dt><dd>{catalog.limits.total_calls_used} of {catalog.limits.total_calls}</dd></div>
    {catalog.dataset_scorer&&<div><dt className="font-semibold text-slate-800">Scorer</dt><dd className="break-words">{catalog.dataset_scorer}</dd></div>}
   </dl>}
   <div className="flex flex-wrap items-center gap-3 border-t pt-3">
    <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={confirm} onChange={e=>setConfirm(e.target.checked)} disabled={!catalog?.enabled||busy==='run'}/>
     I understand this run sends up to five paid AI requests</label>
    <button className="inline-flex items-center gap-2 rounded-lg bg-[#851b29] px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-50" disabled={!confirm||busy==='run'||!catalog?.enabled} onClick={runAll}>
     <Play size={15}/>{busy==='run'?'Running Phase 1…':`Run Phase 1 on ${activeGroup?'group '+activeGroup.id:'all'} (${visibleTests.length} posts)`}</button>
    {catalog&&!catalog.provider_configured&&<span className="text-xs text-amber-900">The AI provider key is not configured in this environment.</span>}
   </div>
   {error&&<p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
   {saved&&saved.startsWith('ran:')&&<p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">Run {saved.slice(4)} saved with its comparison and report.</p>}
   <p className="text-xs text-slate-600">Free prepared-example comparison lives in the <Link className="font-semibold underline text-[#851b29]" to="/administration/assessment-qa">Assessment Testing Centre</Link>. Running AI on saved campaign posts happens in Social Listening → a project → Collected posts.</p>
  </section>

  {!catalog&&!error&&<p role="status" className="text-sm text-slate-600">Loading the test set…</p>}

  {catalog&&<section className="space-y-3">
   <h2 className="text-base font-semibold">1. The {visibleTests.length} posts and their expected answers{activeGroup?` · group ${activeGroup.id} ${activeGroup.title}`:''}</h2>
   <p className="text-xs text-slate-600">Expectations start as provisional human assignments. Tick the values a developer confirms, then save to record who verified them. Saved expectations are what a run is compared against.{groups.length>0?' A run covers one group of five posts; confirm and run the three groups separately.':''}</p>
   {visibleTests.map((test,index)=><article key={test.key} className={panel+' space-y-3'} data-testid={'test-card-'+test.key}>
    <div className="flex flex-wrap items-center gap-2">
     <span className="rounded-full bg-[#851b29] px-2 py-0.5 text-xs font-semibold text-white">{test.label}</span>
     <h3 className="font-semibold">{test.scenario}</h3>
     {test.group&&<span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">Group {test.group}</span>}
     <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700">{test.platform}</span>
     <span className="text-xs text-slate-500">post {test.result_id}</span>
     <span className={'ml-auto rounded-full px-2 py-0.5 text-xs font-semibold '+(test.expected_status==='CONFIRMED'?'bg-emerald-50 text-emerald-800':'bg-amber-50 text-amber-900')}>
      {test.expected_status==='CONFIRMED'?'Confirmed by '+(test.confirmed_by||'a developer'):(test.proposed_expected&&Object.keys(test.proposed_expected).length?'Proposed — confirm before running':'Provisional')}</span>
    </div>
    <pre className="max-h-56 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm leading-6">{test.snapshot.text_content}</pre>
    <div className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
     <p className="break-words"><strong className="text-slate-800">Source</strong> {test.snapshot.author_name} · {test.snapshot.canonical_url}</p>
     <p><strong className="text-slate-800">Snapshot check</strong> {test.source.present?(test.source.text_matches&&test.source.url_matches&&test.source.platform_matches?'Matches the saved snapshot':'Differs from the saved snapshot — the frozen copy is used'):'Source row not in this database — the frozen copy is used'}</p>
    </div>
    <div className="space-y-2">
     {DIMENSIONS.map(([dimension,title])=><div key={dimension} className="flex flex-wrap items-center gap-2">
      <span className="w-40 text-xs font-semibold text-slate-700">{title}</span>
      {(catalog.allowed_values[dimension]||[]).map(value=><button key={value} type="button" className={chip((edits[test.key]?.[dimension]||[]).includes(value))}
       onClick={()=>toggle(test.key,dimension,value)}>{word(value)}</button>)}
     </div>)}
     <p className="text-xs text-slate-500">Nothing ticked means that dimension is not asserted for this post.</p>
    </div>
    <details className="rounded-lg border border-slate-200 p-3 text-sm"><summary className="cursor-pointer font-semibold">What the AI should do ({test.expected_behaviour.length} points)</summary>
     <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-700">{test.expected_behaviour.map(point=><li key={point}>{point}</li>)}</ul>
     <p className="mt-2 text-xs text-slate-600">Why it matters: {test.rationale}</p>
     {test.coverage&&<p className="mt-1 text-xs text-slate-600">Coverage: {test.coverage}</p>}
     {test.uncertainty&&<p className="mt-2 rounded-lg bg-amber-50 p-2 text-xs text-amber-900"><strong>Uncertainty:</strong> {test.uncertainty}</p>}
     {test.developer_review&&<p className="mt-2 rounded-lg bg-emerald-50 p-2 text-xs text-emerald-900"><strong>Developer review:</strong> {test.developer_review}</p>}
     {test.source_truncated?.truncated&&<p className="mt-2 rounded-lg bg-amber-100 p-2 text-xs text-amber-900"><strong>Source truncated</strong> at {test.source_truncated.at_chars} characters (ends “{test.source_truncated.ends_with}”). {test.source_truncated.note}</p>}
     {test.proposed_extraction&&Object.keys(test.proposed_extraction).length>0&&<div className="mt-2 space-y-1 rounded-lg bg-slate-50 p-2 text-xs text-slate-700">
      <p className="font-semibold">Expected extraction (agent-proposed, measured not scored)</p>
      <p><strong>Actors:</strong> {list(test.proposed_extraction.actors)}</p>
      <p><strong>Places:</strong> {list(test.proposed_extraction.locations)}</p>
      <p><strong>Dates:</strong> {list(test.proposed_extraction.dates)}</p>
      <p><strong>Legal references:</strong> {list(test.proposed_extraction.legal_references)}</p>
      {test.proposed_extraction.contract_limits&&<p className="text-amber-900"><strong>Not representable in the frozen contract:</strong> {list(test.proposed_extraction.contract_limits)}</p>}
      <p><strong>Required excerpts:</strong> {list(test.proposed_extraction.evidence)}</p>
      {test.proposed_extraction.notes&&<p className="text-slate-600"><strong>Note:</strong> {test.proposed_extraction.notes}</p>}
     </div>}
    </details>
    <div className="flex items-center gap-3">
     <button className={secondary} disabled={!!busy} onClick={()=>save(test.key)} data-testid={'save-'+test.key}>{busy==='save-'+test.key?'Saving…':'Save confirmed expectation'}</button>
     {saved===test.key&&<span className="text-xs font-semibold text-emerald-800">Saved</span>}
     {index===0&&<span className="text-xs text-slate-500">Values are stored with the dataset id and the confirming developer.</span>}
    </div>
   </article>)}
  </section>}

  {catalog&&<section className={panel+' space-y-3'}>
   <h2 className="text-base font-semibold">2. Expected versus actual AI output</h2>
   {!latest.length&&<p className="text-sm text-slate-600">No run yet. Confirm the expectations, then run Phase 1 on the five posts.</p>}
   {latest.length>0&&<div className="space-y-4">
    {latest.map(comparison=><div key={comparison.test_key} className="rounded-lg border border-slate-200">
     <div className="flex flex-wrap items-center gap-2 border-b bg-slate-50 px-3 py-2">
      <strong className="text-sm">{comparison.test_key}</strong><span className="text-xs text-slate-600">{comparison.scenario}</span>
      <span className="ml-auto text-xs font-semibold text-emerald-800">{comparison.matched} correct</span>
      <span className="text-xs font-semibold text-amber-900">{comparison.mismatched} wrong or missing</span>
      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-semibold text-slate-700">{comparison.expected_status}</span>
     </div>
     <div className="overflow-x-auto"><table className="w-full text-left text-sm">
      <thead><tr className="text-xs text-slate-500"><th className="px-3 py-2">Dimension</th><th className="px-3 py-2">Expected</th><th className="px-3 py-2">AI output</th><th className="px-3 py-2">Result</th></tr></thead>
      <tbody>{comparison.dimensions.map(row=><tr key={row.dimension} className="border-t">
       <td className="px-3 py-2 font-semibold text-slate-800">{dimLabel(row.dimension)}</td>
       <td className="px-3 py-2 text-slate-600">{words(row.expected)}</td>
       <td className="px-3 py-2 text-slate-600">{words(row.actual)}</td>
       <td className="px-3 py-2"><span className={statusPill(row.status)}>{row.status==='MATCH'?'Correct':'Wrong'}</span></td></tr>)}</tbody>
     </table></div>
     <div className="space-y-1 px-3 py-2 text-xs text-slate-600">
      <p><strong className="text-slate-800">Possible violation types:</strong> {comparison.actual.possible_types?.length?comparison.actual.possible_types.join(', '):'none'}</p>
      <p><strong className="text-slate-800">Locations:</strong> {comparison.actual.locations?.length?comparison.actual.locations.join(', '):'none'}</p>
      {comparison.unsupported?.length>0&&<p className="text-amber-900"><strong>Unsupported excerpts:</strong> {comparison.unsupported.join(' | ')}</p>}
     </div>
    </div>)}
   </div>}
  </section>}

  {catalog&&latest.length>0&&<section className={panel+' space-y-3'}>
   <div className="flex items-center gap-2"><ShieldAlert size={18} className="text-[#851b29]"/><h2 className="text-base font-semibold">3. Round report and proposed improvements</h2></div>
   <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
    <div className="rounded-lg bg-emerald-50 p-3"><strong className="text-2xl text-emerald-800">{latest.reduce((n,c)=>n+c.matched,0)}</strong><p className="text-xs">Correctly extracted</p></div>
    <div className="rounded-lg bg-amber-50 p-3"><strong className="text-2xl text-amber-900">{latest.reduce((n,c)=>n+c.mismatched,0)}</strong><p className="text-xs">Incorrect or missing</p></div>
    <div className="rounded-lg bg-slate-50 p-3"><strong className="text-2xl">{latest.reduce((n,c)=>n+(c.unsupported?.length||0),0)}</strong><p className="text-xs">Unsupported excerpts</p></div>
    <div className="rounded-lg bg-slate-50 p-3"><strong className="text-2xl">{latest.reduce((n,c)=>n+(c.should_be_unknown?.length||0),0)}</strong><p className="text-xs">Fields that should be unknown</p></div>
   </div>
   {report.quality&&<div className="grid gap-2 lg:grid-cols-3">
    <div className="rounded-lg border border-slate-200 p-3">
     <h3 className="text-sm font-semibold">A. Raw model output</h3>
     <p className="text-xs text-slate-600">{report.quality.raw.matched} correct, {report.quality.raw.mismatched} wrong or missing before validation</p>
     {(report.quality.raw.incorrect||[]).map(row=><p key={row.test_key} className="text-xs text-amber-900"><strong>{row.test_key}:</strong> {row.dimensions.map(dimLabel).join(', ')}</p>)}
     {(report.quality.raw.context_claims||[]).map(row=><p key={row.test_key} className="text-xs text-amber-900"><strong>{row.test_key}:</strong> context claimed — {words(row.fields)}</p>)}
     {(report.quality.raw.missing||[]).length>0&&<p className="text-xs text-slate-600">Missing: {report.quality.raw.missing.map(row=>row.test_key+' '+row.dimensions.map(dimLabel).join(', ')).join('; ')}</p>}
    </div>
    <div className="rounded-lg border border-slate-200 p-3">
     <h3 className="text-sm font-semibold">B. Final validated assessment</h3>
     <p className="text-xs text-slate-600">{report.quality.accepted.matched} correct, {report.quality.accepted.mismatched} wrong or missing after validation</p>
     {(report.quality.accepted.incorrect||[]).map(row=><p key={row.test_key} className="text-xs text-amber-900"><strong>{row.test_key}:</strong> {row.dimensions.map(dimLabel).join(', ')}</p>)}
     {(report.quality.accepted.missing||[]).length>0&&<p className="text-xs text-slate-600">Missing: {report.quality.accepted.missing.map(row=>row.test_key+' '+row.dimensions.map(dimLabel).join(', ')).join('; ')}</p>}
     {(report.quality.accepted.unsupported_survived||[]).map(row=><p key={row.test_key} className="text-xs text-amber-900"><strong>{row.test_key}:</strong> unsupported excerpt survived — {row.quotes.join(' | ')}</p>)}
     {!report.quality.accepted.mismatched&&<p className="text-xs text-emerald-800">Every asserted field matched after validation.</p>}
    </div>
    <div className="rounded-lg border border-slate-200 p-3">
     <h3 className="text-sm font-semibold">C. Validator interventions</h3>
     <p className="text-xs text-slate-600">{report.quality.interventions.total} value(s) changed by validation</p>
     {Object.entries(report.quality.interventions.by_kind||{}).map(([kind,count])=><p key={kind} className="text-xs text-slate-700"><strong>{word(kind).toLowerCase()}:</strong> {count}</p>)}
     {(report.quality.interventions.fields||[]).map((row,i)=><p key={row.test_key+i} className="text-xs text-slate-600"><strong>{row.test_key}:</strong> {row.code.replaceAll('_',' ').toLowerCase()}{row.reason?` — ${row.reason}`:''}</p>)}
     {!report.quality.interventions.total&&!Object.keys(report.quality.interventions.by_kind||{}).length&&<p className="text-xs text-emerald-800">Nothing was changed.</p>}
    </div>
   </div>}
   {report.quality?.extraction&&<div className="rounded-lg border border-slate-200 p-3">
    <h3 className="text-sm font-semibold">D. Extraction completeness <span className="text-xs font-normal text-slate-500">{report.quality.extraction.version}</span></h3>
    <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
     {['actors','locations','dates','evidence'].map(kind=>{const side=report.quality.extraction.accepted?.[kind]||{};
      return <div key={kind} className="rounded-lg bg-slate-50 p-2"><strong className="text-xl">{side.found||0}/{side.expected||0}</strong><p className="text-xs capitalize">{kind}</p></div>})}
    </div>
    {['actors','locations','dates','evidence'].map(kind=>{const side=report.quality.extraction.accepted?.[kind]||{};
      return side.missing&&side.missing.length?<p key={kind} className="mt-1 text-xs text-amber-900"><strong className="capitalize">{kind} missing:</strong> {side.missing.join('; ')}</p>:null})}
    <p className="mt-1 text-xs text-slate-600">{report.quality.extraction.note}</p>
   </div>}
   {report.quality?.legal_references&&<div className="rounded-lg border border-slate-200 p-3">
    <h3 className="text-sm font-semibold">D2. Legal-reference completeness <span className="text-xs font-normal text-slate-500">{report.quality.legal_references.version}</span></h3>
    <div className="mt-2 rounded-lg bg-slate-50 p-2"><strong className="text-xl">{report.quality.legal_references.accepted?.found||0}/{report.quality.legal_references.accepted?.expected||0}</strong><p className="text-xs">references carried</p></div>
    {(report.quality.legal_references.per_post||[]).map(row=><p key={row.test_key} className="mt-1 text-xs text-slate-700"><strong>{row.test_key}</strong> {row.found?.length||0}/{row.expected||0}{row.missing&&row.missing.length?<span className="text-amber-900"> — missing: {row.missing.join('; ')}</span>:null}</p>)}
    <p className="mt-1 text-xs text-slate-600">{report.quality.legal_references.note}</p>
   </div>}
   {report.usage&&<div className="rounded-lg border border-slate-200 p-3">
    <h3 className="text-sm font-semibold">E. Cost and processing time</h3>
    <p className="text-xs text-slate-600">{report.usage.input_tokens||0} input tokens · {report.usage.output_tokens||0} output tokens · {report.duration_seconds||0}s total</p>
    <div className="mt-2 overflow-x-auto"><table className="w-full text-left text-xs">
     <thead><tr className="text-slate-500"><th className="py-1">Post</th><th className="py-1">Status</th><th className="py-1">Tokens in</th><th className="py-1">Tokens out</th><th className="py-1">Seconds</th></tr></thead>
     <tbody>{(report.usage.per_post||[]).map(row=><tr key={row.test_key} className="border-t">
      <td className="py-1 font-semibold">{row.test_key}</td><td className="py-1">{row.status}</td>
      <td className="py-1">{row.input_tokens??'—'}</td><td className="py-1">{row.output_tokens??'—'}</td>
      <td className="py-1">{row.seconds??'—'}</td></tr>)}</tbody>
    </table></div>
   </div>}
   {report.recurring_weaknesses?.length>0?<div className="space-y-2">
    <h3 className="text-sm font-semibold">Recurring weaknesses</h3>
    {report.recurring_weaknesses.map(row=><p key={row.dimension} className="text-sm text-slate-700"><strong>{dimLabel(row.dimension)}:</strong> {row.mismatch} of {row.match+row.mismatch} posts differed from the expectation</p>)}
   </div>:<p className="text-sm text-emerald-800">Every asserted dimension matched on this run.</p>}
   {report.missing?.length>0&&<div className="space-y-1 rounded-lg border border-red-200 bg-red-50 p-3">
    <h3 className="text-sm font-semibold text-red-900">Posts with no usable result this round</h3>
    {report.missing.map(row=><p key={row.test_key} className="text-sm text-red-900"><strong>{row.test_key}:</strong> {row.error||'no result'}</p>)}
   </div>}
   {report.suggestions?.length>0&&<div className="space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-3">
    <h3 className="flex items-center gap-2 text-sm font-semibold text-amber-900"><AlertTriangle size={15}/>Proposed changes — inactive until a developer approves</h3>
    {report.suggestions.map(row=><p key={row.dimension} className="text-sm text-amber-900"><strong>{dimLabel(row.dimension)}:</strong> {row.suggestion}</p>)}
   </div>}
   <p className="text-xs text-slate-600">{report.note}</p>
  </section>}

  {catalog&&runs.length>0&&<section className={panel+' space-y-3'}>
   <div className="flex items-center gap-2"><History size={18} className="text-[#851b29]"/><h2 className="text-base font-semibold">4. Saved runs and version comparison</h2></div>
   <div className="overflow-x-auto"><table className="w-full text-left text-sm">
    <thead><tr className="text-xs text-slate-500"><th className="px-2 py-2">Run</th><th className="px-2 py-2">When</th><th className="px-2 py-2">Prompt</th><th className="px-2 py-2">Model</th><th className="px-2 py-2">Requests</th><th className="px-2 py-2">Cached</th><th className="px-2 py-2">Correct</th><th className="px-2 py-2">Wrong</th></tr></thead>
    <tbody>{runs.map(run=><tr key={run.run_version} className="border-t">
     <td className="px-2 py-2 font-semibold">v{run.run_version}</td>
     <td className="px-2 py-2 text-slate-600">{run.started_at?new Date(run.started_at+'Z').toLocaleString():''}</td>
     <td className="px-2 py-2 text-slate-600">{run.prompt_version||'—'}</td>
     <td className="px-2 py-2 text-slate-600">{run.model}</td>
     <td className="px-2 py-2">{run.requests_used}</td>
     <td className="px-2 py-2">{run.cache_hits}</td>
     <td className="px-2 py-2 text-emerald-800">{run.matched}</td>
     <td className="px-2 py-2 text-amber-900">{run.mismatched}</td></tr>)}</tbody>
   </table></div>
   <div className="flex flex-wrap items-center gap-2 text-sm">
    <label className="flex items-center gap-2">Compare<select className="rounded-lg border border-slate-300 px-2 py-1" value={base} onChange={e=>setBase(e.target.value)}>
     <option value="">—</option>{runs.map(run=><option key={run.run_version} value={run.run_version}>v{run.run_version}</option>)}</select></label>
    <span>with</span>
    <select className="rounded-lg border border-slate-300 px-2 py-1" value={head} onChange={e=>setHead(e.target.value)}>
     <option value="">—</option>{runs.map(run=><option key={run.run_version} value={run.run_version}>v{run.run_version}</option>)}</select>
   </div>
   {headRun&&<div className="overflow-x-auto"><table className="w-full text-left text-sm">
    <thead><tr className="text-xs text-slate-500"><th className="px-2 py-2">Test</th><th className="px-2 py-2">Dimension</th><th className="px-2 py-2">{baseRun?'v'+baseRun.run_version:'Earlier'}</th><th className="px-2 py-2">v{headRun.run_version}</th></tr></thead>
    <tbody>{headRun.tests.flatMap(test=>DIMENSIONS.map(([dimension,title])=>{
     const before=baseRun?.tests.find(t=>t.test_key===test.test_key)?.dimensions[dimension];
     const after=test.dimensions[dimension];
     if(!before&&!after)return null;
     return <tr key={test.test_key+dimension} className="border-t">
      <td className="px-2 py-2 font-semibold">{test.test_key}</td><td className="px-2 py-2 text-slate-600">{title}</td>
      <td className="px-2 py-2">{before?<span className={statusPill(before)}>{before==='MATCH'?'Correct':'Wrong'}</span>:'—'}</td>
      <td className="px-2 py-2">{after?<span className={statusPill(after)}>{after==='MATCH'?'Correct':'Wrong'}</span>:'—'}</td></tr>;
    }))}</tbody>
   </table></div>}
  </section>}

  {catalog&&<section className={panel+' space-y-2'}>
   <h2 className="flex items-center gap-2 text-base font-semibold"><CheckCircle2 size={18} className="text-emerald-700"/>What this run does not establish</h2>
   <p className="text-sm text-slate-700">Each five-post group is a functional test case for early optimisation, not a measure of overall model accuracy. No automated relevance or violation action, escalation, Phase 2 or AI evaluator runs here, and no expected answer becomes verified ground truth until a developer confirms it.</p>
  </section>}
 </main>;
}
