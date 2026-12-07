import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {registry} from '@/components/intel/useIntel';
const panel='intel-card p-4 sm:p-5 space-y-3';
const caption='text-sm text-slate-600';
function Records({rows=[]}){
 return <div className="divide-y">{rows.map(r=><article key={r.id} className="py-3 space-y-1">
 <p className="text-xs font-mono text-slate-500">{r.id}</p>
 <h3 className="font-semibold">{r.name_id||r.label||r.id}</h3>
 <p className={caption}>{r.name_en||r.label}</p>
 {r.definition&&<p className={caption}>{r.definition}</p>}
 {r.status&&<p className="text-xs text-slate-500">{r.status}</p>}
 {(r.url||r.source_url)&&<a href={r.url||r.source_url} target="_blank" rel="noreferrer" className="text-sm underline">Official reference / Rujukan resmi</a>}
 {r.note&&<p className={caption}>{r.note}</p>}
 {r.start_date&&<p className={caption}>{r.start_date} — {r.end_date} · {r.source_document}</p>}
 </article>)}</div>
}
export default function Dev1ReferenceReview(){
 const [section,setSection]=useState('overview'),[code,setCode]=useState(''),[search,setSearch]=useState('');
 const [overview,setOverview]=useState(null),[data,setData]=useState(null),[error,setError]=useState(''),[loading,setLoading]=useState(true);
 useEffect(()=>{let live=true;registry('dev1ReferenceReview',{}).then(r=>{if(live)setOverview(r)}).catch(()=>{if(live)setError('Reference review unavailable / Tinjauan referensi tidak tersedia')});return()=>{live=false}},[]);
 useEffect(()=>{let live=true;setData(null);setError('');setLoading(true);
 registry('dev1ReferenceReview',{section,...(code?{violation_id:code}:{})}).then(r=>{if(live)setData(r)}).catch(()=>{if(live)setError('Reference review unavailable / Tinjauan referensi tidak tersedia')}).finally(()=>{if(live)setLoading(false)});
 return()=>{live=false}},[section,code]);
 function choose(s){setCode('');setSearch('');setSection(s)}
 const selected=data?.section===section?data:null;
 const detail=selected?.record;
 const list=(selected?.records||[]).filter(r=>[r.id,r.name_id,r.name_en,r.label].join(' ').toLowerCase().includes(search.toLowerCase()));
 return <main data-testid="dev1-reference-review" data-i18n-exempt="true" className="max-w-6xl mx-auto space-y-5 pb-8">
 <header className="space-y-2"><Link to="/administration/assessment-qa" className="underline text-sm">Back to Testing Centre</Link>
 <h1 className="text-2xl font-semibold">Reference Registry / Registri Referensi</h1>
 <p className="text-sm rounded-lg bg-amber-50 border border-amber-200 p-3 text-amber-950"><strong>Draft · Read-only / Draf · Hanya baca.</strong> Not approved for live AI or legal decisions. Belum disetujui untuk AI aktif atau keputusan hukum.</p>
 {overview&&<p className="text-xs text-slate-500">Review version: {overview.version}</p>}</header>
 <nav className="flex flex-wrap gap-2" aria-label="Reference sections">
 {[{id:'overview',name_en:'Overview'},{id:'relevance',name_en:'Relevance criteria'},...(overview?.sections||[])].map(r=><button key={r.id} type="button" aria-pressed={section===r.id} className={'rounded-lg border px-3 py-2 text-sm '+(section===r.id?'border-[#851b29] bg-red-50':'bg-white')} onClick={()=>choose(r.id)}>{r.name_en}</button>)}</nav>
 {loading&&<p role="status">Loading references…</p>}{error&&<p role="alert">{error}</p>}
 {selected&&<section className={panel}>
 {section==='overview'&&<div className="grid grid-cols-2 sm:grid-cols-4 gap-3">{Object.entries(selected.counts||{}).map(([k,v])=><div key={k} className="rounded-lg border p-3"><p className="text-xs text-slate-600">{k.replaceAll('_',' ')}</p><p className="text-xl font-semibold">{v}</p></div>)}</div>}
 {section==='R01'&&<><p>{selected.note_en}</p><p>{selected.note_id}</p></>}
 {section==='R02'&&<><p>Existing administrative reference inventory / Inventaris wilayah</p><p>{selected.inventory?.province_count} provinces · {selected.inventory?.regency_city_count} Kabupaten/Kota</p><p className={caption}>Official source approval pending.</p></>}
 {section==='R03'&&!detail&&<><label className="block text-sm">Search by ID or name / Cari berdasarkan ID atau nama<input className="intel-input w-full mt-1" value={search} onChange={e=>setSearch(e.target.value)}/></label><div className="divide-y">{list.map(r=><button type="button" className="block w-full text-left py-3 hover:bg-slate-50" key={r.id} onClick={()=>setCode(r.id)}><span className="font-semibold">{r.id} — {r.name_id}</span><span className="block text-sm text-slate-600">{r.name_en}</span></button>)}</div>{!list.length&&<p>No matching references.</p>}</>}
 {section==='R03'&&detail&&<><button className="text-sm underline" onClick={()=>setCode('')}>Back to violation list</button><h2 className="text-xl font-semibold">{detail.id} — {detail.name_id}</h2><p>{detail.name_en}</p><h3 className="font-semibold">Definition / Definisi</h3><p>{detail.definition_id}</p><p className={caption}>{detail.definition_en}</p><h3 className="font-semibold">Exclusions / Pengecualian</h3><p>{detail.exclusion_id}</p><p className={caption}>{detail.exclusion_en}</p><h3 className="font-semibold">Draft assessment criteria / Kriteria penilaian draf</h3>{detail.detailed_criteria.map(c=><div key={c.id} className="border rounded-lg p-3"><p className="text-xs text-slate-500">{c.id} · {c.kind}</p><p>{c.question_id}</p><p className={caption}>{c.question_en}</p></div>)}<h3 className="font-semibold">Reasoning guidance</h3><p>{detail.classification_reason_guidance_en}</p><h3 className="font-semibold">Evidence requirements</h3>{detail.evidence_requirements.map((r,i)=><p key={i} className={caption}>{r}</p>)}<p className="text-sm text-amber-800">Legal mappings and approval pending. No executable legal rule.</p></>}
 {['relevance','R04','R05','R06'].includes(section)&&<><Records rows={selected.classifications}/><Records rows={selected.records}/><Records rows={selected.stages}/></>}
 </section>}
 </main>
}
