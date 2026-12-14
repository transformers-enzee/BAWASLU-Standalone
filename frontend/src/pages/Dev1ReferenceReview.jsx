import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {registry} from '@/components/intel/useIntel';
import {downloadReferenceCsv} from '@/lib/referenceReviewCsv.mjs';
import {downloadGeographicReferenceXlsx} from '@/lib/geographicReferenceXlsx.mjs';
const panel='intel-card p-4 sm:p-5 space-y-3';
const caption='text-sm text-slate-600';
const readable=s=>({'DRAFT_NOT_APPROVED':'Draft — approval pending','POLICY_VERSION_REVIEW_REQUIRED':'Policy version review required','DRAFT_HISTORICAL_REFERENCE':'Historical draft reference','SOURCE_METADATA_CHECKED_APPLICABILITY_PENDING':'Source metadata checked — applicability pending','APPLICABILITY_PENDING':'Applicability pending','REVIEW_PENDING':'Review pending','METADATA_REVIEW_ONLY':'Documentation metadata reviewed — policy provisions not approved'}[s]||String(s||'').replaceAll('_',' ').toLowerCase());
function Records({rows=[]}){
 return <div className="divide-y">{rows.map(r=><article key={(r.election_id||"")+r.id} className="py-3 space-y-1">
 <p className="text-xs font-mono text-slate-500">{r.id}</p>
 <h3 className="font-semibold">{r.name_id||r.label||r.id}</h3>
 <p className={caption}>{r.name_en||r.label}</p>
 {r.definition&&<p className={caption}>{r.definition}</p>}
 {r.status&&<p className="text-xs text-slate-500">{readable(r.status)}</p>}
 {(r.url||r.source_url)&&<a href={r.url||r.source_url} target="_blank" rel="noreferrer" className="text-sm underline">Official reference / Rujukan resmi</a>}
 {r.note&&<p className={caption}>{r.note}</p>}
 {r.start_date&&<p className={caption}>{r.start_date} — {r.end_date} · {r.source_document}</p>}
 </article>)}</div>
}
export default function Dev1ReferenceReview(){
 const [section,setSection]=useState('overview'),[code,setCode]=useState(''),[search,setSearch]=useState(''),[province,setProvince]=useState('');
 const [overview,setOverview]=useState(null),[data,setData]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(true);
 useEffect(()=>{let live=true;registry('dev1ReferenceReview',{}).then(r=>{if(live)setOverview(r)}).catch(()=>{if(live)setError('Reference review unavailable / Tinjauan referensi tidak tersedia')});return()=>{live=false}},[]);
 useEffect(()=>{let live=true;setData(null);setError('');setLoading(true);
 registry('dev1ReferenceReview',{section,...(code?{violation_id:code}:{}),...(province?{province_code:province}:{})}).then(r=>{if(live)setData(r)}).catch(()=>{if(live)setError('Reference review unavailable / Tinjauan referensi tidak tersedia')}).finally(()=>{if(live)setLoading(false)});
 return()=>{live=false}},[section,code,province]);
 function choose(s){setCode('');setProvince('');setSearch('');setSection(s)}
 const selected=data?.section===section?data:null;
 const detail=selected?.record;
 const audit=selected?.metadata_audit;
 const auditById=new Map((audit?.documents||[]).map(r=>[r.id,r]));
 const exportRows=section==='R02'?(selected?.directory?.provinces||selected?.directory?.regencies_cities||[]):
   section==='R04'?(selected?.records||[]):section==='R06'?[...(selected?.records||[]),...(selected?.stages||[])]:[];
 function exportCurrent(format='csv'){
   const rows=exportRows.map(r=>({review_version:selected.version,review_status:r.status||'DRAFT_NOT_APPROVED',
     id:r.id||r.code,name_id:r.name_id||r.name||r.label,name_en:r.name_en||'',province_code:r.province_code||'',
     source_url:r.source_url||r.url||'',start_date:r.start_date,end_date:r.end_date,source_document:r.source_document,
     review_digest:selected.digest,source_digest:section==='R02'?selected.directory?.source_digest:'',
     record_digest:auditById.get(r.id)?.record_digest||'',metadata_origin:auditById.get(r.id)?.origin||'',
     recorded_review_date:auditById.get(r.id)?.reviewed_on||'',promulgated_on:auditById.get(r.id)?.promulgated_on||'',
     document_effective_date:auditById.get(r.id)?.document_effective_date||'',
     metadata_gaps:(auditById.get(r.id)?.missing_or_invalid||[]).join('; ')}));
   if(format==='xlsx'&&section==='R02')downloadGeographicReferenceXlsx(rows);
   else downloadReferenceCsv(rows,section);
 }
 const list=(selected?.records||[]).filter(r=>[r.id,r.name_id,r.name_en,r.label].join(' ').toLowerCase().includes(search.toLowerCase()));
 return <main data-testid="dev1-reference-review" data-i18n-exempt="true" className="v211-reference-page max-w-6xl mx-auto space-y-5 pb-8">
 <header className="space-y-3"><div className="v211-section-banner"><div><p className="v211-kicker">Administration / Administrasi</p><h1>Reference Registry / Registri Referensi</h1></div></div><Link to="/administration/assessment-qa" className="underline text-sm">Back to Testing Centre</Link>
 <p className="text-sm rounded-lg bg-amber-50 border border-amber-200 p-3 text-amber-950"><strong>Draft · Read-only / Draf · Hanya baca.</strong> Not approved for live AI or legal decisions. Belum disetujui untuk AI aktif atau keputusan hukum.</p>
 {overview&&<p className="text-xs text-slate-500">Review version: {overview.version}</p>}</header>
 <nav className="v211-reference-tabs flex flex-wrap gap-2" aria-label="Reference sections">
 {[{id:'overview',name_en:'Overview'},{id:'relevance',name_en:'Relevance criteria'},...(overview?.sections||[])].map(r=><button key={r.id} type="button" aria-pressed={section===r.id} className={'rounded-lg border px-3 py-2 text-sm '+(section===r.id?'border-[#851b29] bg-red-50':'bg-white')} onClick={()=>choose(r.id)}>{r.name_en}</button>)}</nav>
 {loading&&<p role="status">Loading references…</p>}{error&&<p role="alert">{error}</p>}
 {selected&&<section className={panel}>
 {['R02','R04','R06'].includes(section)&&exportRows.length>0&&<div className="rounded border p-3 space-y-1"><button type="button" className="intel-ghost" onClick={()=>exportCurrent()}>Download draft reference CSV</button>{section==='R02'&&<><button type="button" className="intel-ghost ml-2" onClick={()=>exportCurrent('xlsx')}>Download draft reference Excel</button><p className={caption}>Use Excel (.xlsx) to preserve codes such as 11.10 as text. CSV retains the raw codes but spreadsheet applications may automatically convert them.</p></>}<p className={caption}>Current directory or reference section only. Draft metadata, not approved legal guidance. Includes a reviewer comment column. Share only with authorized reviewers.</p></div>}
 {section==='overview'&&<div className="grid grid-cols-2 sm:grid-cols-4 gap-3">{Object.entries(selected.counts||{}).map(([k,v])=><div key={k} className="rounded-lg border p-3"><p className="text-xs text-slate-600">{k.replaceAll('_',' ')}</p><p className="text-xl font-semibold">{v}</p></div>)}</div>}
 {section==='R04'&&audit&&<details className="rounded border p-3 space-y-2" data-testid="reference-metadata-audit"><summary className="cursor-pointer font-medium">Bibliographic metadata audit / Audit metadata bibliografi</summary><p>{audit.document_count} draft documents · {audit.documents_with_metadata_gaps} with metadata gaps</p><p className={caption}>Local metadata checks only. No external sources checked by this audit. Legal applicability and approval remain pending.</p><dl className="grid gap-1 text-xs">{Object.entries(audit.checks_present).map(([k,v])=><div key={k} className="flex justify-between"><dt>{k.replaceAll('_',' ')}</dt><dd>{v}/{audit.document_count}</dd></div>)}</dl><p className="text-xs break-all">Review digest: {audit.review_digest}</p>{audit.documents.map(r=><div key={r.id} className="border-t pt-2 text-xs"><strong>{r.id} · {r.origin}</strong><p>{r.source_host||'Source format review required'} · Review date: {r.reviewed_on||'Not recorded'}</p><p>Metadata gaps: {r.missing_or_invalid.join(', ')||'None in checked fields'}</p><p className="break-all">Record digest: {r.record_digest}</p></div>)}</details>}
 {section==='R01'&&<><h2 className="font-semibold">Candidate reference coverage / Cakupan referensi calon</h2><p>{selected.note_en}</p><p className={caption}>{selected.note_id}</p><p className="font-semibold">{selected.readiness?.draft_records??0} populated draft records</p><h3 className="font-semibold">Source review requirements / Persyaratan tinjauan sumber</h3>{selected.readiness?.reference_requirements.map(r=><div key={r.name_en} className="border rounded-lg p-3"><p>{r.name_id}</p><p className={caption}>{r.name_en} · {readable(r.status)}</p></div>)}</>}
 {section==='R02'&&<><h2 className="font-semibold">Administrative reference directory / Daftar wilayah</h2><p>{selected.inventory?.province_count} provinces · {selected.inventory?.regency_city_count} Kabupaten/Kota</p><p className={caption}>Existing dataset · official source approval pending.</p>
 {province&&<button type="button" className="text-sm underline" onClick={()=>{setProvince('');setSearch('')}}>Back to provinces / Kembali ke provinsi</button>}
 {selected.directory?.province&&<h3 className="font-semibold">{selected.directory.province.name_id} — {selected.directory.province.regency_city_count} Kabupaten/Kota</h3>}
 <label className="block text-sm">{province?'Search Kabupaten/Kota':'Search province / Cari provinsi'}<input className="intel-input w-full mt-1" value={search} onChange={e=>setSearch(e.target.value)}/></label>
 <div className="divide-y">{(selected.directory?.provinces||[]).filter(r=>[r.code,r.name_id,r.name_en,...r.aliases].join(' ').toLowerCase().includes(search.toLowerCase())).map(r=><button type="button" key={r.code} className="block w-full py-3 text-left hover:bg-slate-50" onClick={()=>{setSearch('');setProvince(r.code)}}><span className="font-semibold">{r.code} — {r.name_id}</span><span className="block text-sm text-slate-600">{r.name_en} · {r.regency_city_count} Kabupaten/Kota</span></button>)}
 {(selected.directory?.regencies_cities||[]).filter(r=>[r.code,r.name].join(' ').toLowerCase().includes(search.toLowerCase())).map(r=><div key={r.code} className="py-3"><span className="font-semibold">{r.code} — {r.name}</span></div>)}</div>
 {!(selected.directory?.provinces||selected.directory?.regencies_cities||[]).some(r=>[r.code,r.name,r.name_id,r.name_en,...(r.aliases||[])].join(' ').toLowerCase().includes(search.toLowerCase()))&&<p>No matching geographic references.</p>}
 </>}
 {section==='R03'&&!detail&&<><label className="block text-sm">Search by ID or name / Cari berdasarkan ID atau nama<input className="intel-input w-full mt-1" value={search} onChange={e=>setSearch(e.target.value)}/></label><div className="divide-y">{list.map(r=><button type="button" className="block w-full text-left py-3 hover:bg-slate-50" key={r.id} onClick={()=>setCode(r.id)}><span className="font-semibold">{r.id} — {r.name_id}</span><span className="block text-sm text-slate-600">{r.name_en}</span></button>)}</div>{!list.length&&<p>No matching references.</p>}</>}
 {section==='R03'&&detail&&<><button className="text-sm underline" onClick={()=>setCode('')}>Back to violation list</button><h2 className="text-xl font-semibold">{detail.id} — {detail.name_id}</h2><p>{detail.name_en}</p><h3 className="font-semibold">Definition / Definisi</h3><p>{detail.definition_id}</p><p className={caption}>{detail.definition_en}</p><h3 className="font-semibold">Exclusions / Pengecualian</h3><p>{detail.exclusion_id}</p><p className={caption}>{detail.exclusion_en}</p><h3 className="font-semibold">Draft assessment criteria / Kriteria penilaian draf</h3>{detail.detailed_criteria.map(c=><div key={c.id} className="border rounded-lg p-3"><p className="text-xs text-slate-500">{c.id} · {c.kind}</p><p>{c.question_id}</p><p className={caption}>{c.question_en}</p></div>)}<h3 className="font-semibold">Reasoning guidance</h3><p>{detail.classification_reason_guidance_en}</p><h3 className="font-semibold">Evidence requirements</h3>{detail.evidence_requirements.map((r,i)=><p key={i} className={caption}>{r}</p>)}<p className="text-sm text-amber-800">Legal mappings and approval pending. No executable legal rule.</p></>}
 {['relevance','R04','R05'].includes(section)&&<><Records rows={selected.classifications}/><Records rows={selected.records}/>{section==='R05'&&<div className="border-t pt-4"><h2 className="font-semibold">Supplementary platform documentation</h2><p className={caption}>Reporting documentation, not operative policy rules.</p><Records rows={selected.documentation}/></div>}</>}
 {section==='R06'&&<><Records rows={selected.records}/>{[...new Set((selected.stages||[]).map(r=>r.election_id))].map(id=><div key={id} className="border-t pt-4"><h2 className="font-semibold">{id} — historical schedule</h2><Records rows={selected.stages.filter(r=>r.election_id===id)}/></div>)}</>}
 </section>}
 </main>
}
