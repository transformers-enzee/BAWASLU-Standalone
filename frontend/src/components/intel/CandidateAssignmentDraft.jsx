import {useState} from 'react';
import {Link} from 'react-router-dom';
import {ArrowRight,ClipboardCopy,FileText,Pencil,CheckCircle2} from 'lucide-react';
import {assignmentLabels} from './candidateAssignmentDraft.mjs';

// Readable, structured preview is the default. Text editing is optional;
// copying always uses the exact text displayed in the editable export.
export default function CandidateAssignmentDraft({data,text,onTextChange,language='en',openCasePath='/case-management'}){
 const [editing,setEditing]=useState(false),[copyStatus,setCopyStatus]=useState('');
 const id=language==='id';
 const t=assignmentLabels(language);
 const l=id?{
  scope:'Cakupan laporan',selected:'unggahan dipilih',issue:'Isu yang perlu diperiksa',
  context:'Konteks',action:'Langkah verifikasi',gaps:'Kekurangan informasi',
  sources:'Sumber pendukung',edit:'Edit teks draf',close:'Tutup editor',
  copy:'Salin draf',copied:'Draf disalin',copyFailed:'Gagal menyalin; gunakan editor untuk menyalin.',
  case:'Buka Manajemen Kasus',review:'Untuk verifikasi petugas • Belum ada kasus dibuat',
  draft:'Draf penugasan',scopePeriod:'hari',jur:'Wilayah',tier:'Tingkat kandidat'
 }:{
  scope:'Reporting scope',selected:'selected posts',issue:'Issue for review',
  context:'Context',action:'Recommended verification',gaps:'Information gaps',
  sources:'Supporting saved posts',edit:'Edit draft text',close:'Close editor',
  copy:'Copy draft',copied:'Draft copied',copyFailed:'Copy unavailable; open the editor to copy.',
  case:'Open Case Management',review:'Officer review required • No case created',
  draft:'Assignment draft',scopePeriod:'days',jur:'Jurisdiction',tier:'Candidate tier'
 };
 const copy=async()=>{
  try{
   if(!navigator.clipboard?.writeText)throw Error('Clipboard unavailable');
   await navigator.clipboard.writeText(text);
   setCopyStatus(l.copied);
  }catch{setCopyStatus(l.copyFailed)}
 };
 return <section data-testid="candidate-assignment-preview" className="overflow-hidden rounded-xl border border-[#e2d8da] bg-white">
  <div className="border-b border-[#eee4e5] bg-[#fcf7f7] px-4 py-4 sm:px-5">
   <div className="flex flex-wrap items-start justify-between gap-3">
    <div><div className="flex items-center gap-2 text-[#811b2a]"><FileText size={18}/><h3 className="text-base font-bold">{l.draft}</h3></div>
     <p className="mt-1.5 text-xs text-slate-600">{l.review}</p></div>
    <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold text-[#811b2a]">{data.sources.length} {l.selected}</span>
   </div>
  </div>
  <div className="space-y-4 px-4 py-4 sm:px-5">
   <div className="rounded-lg border border-slate-200 bg-white p-4">
    <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">{l.issue}</p>
    <h4 className="text-[15px] font-bold leading-6 text-[#173248]">{data.issue||t.noContent}</h4>
    <p className="mt-2 text-xs text-slate-500">{data.periodDays} {l.scopePeriod} · {data.jurisdiction||t.allJurisdictions}{data.tier?' · '+data.tier:''}</p>
   </div>
   <div className="grid gap-3 md:grid-cols-2">
    <div className="rounded-lg border border-slate-200 p-3.5">
     <p className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-500">{l.context}</p>
     <p className="whitespace-pre-wrap text-[13px] leading-6 text-slate-700">{data.context||t.noContent}</p>
    </div>
    <div className="rounded-lg border border-[#ece3e4] bg-[#fcf8f8] p-3.5">
     <p className="mb-1.5 text-[10px] font-bold uppercase tracking-wider text-[#8b2633]">{l.action}</p>
     <p className="whitespace-pre-wrap text-[13px] font-medium leading-6 text-slate-800">{data.action||t.noContent}</p>
    </div>
   </div>
   {data.gaps&&<div className="rounded-lg bg-slate-50 px-4 py-3">
    <p className="mb-1 text-[10px] font-bold uppercase tracking-wider text-slate-500">{l.gaps}</p>
    <p className="whitespace-pre-wrap text-[13px] leading-6 text-slate-700">{data.gaps}</p>
   </div>}
   <details className="rounded-lg border border-slate-200 px-4 py-3" data-testid="candidate-assignment-sources">
    <summary className="cursor-pointer text-[13px] font-semibold text-[#173248]">{l.sources} ({data.sources.length})</summary>
    <ol className="mt-3 space-y-2 border-t border-slate-100 pt-3 text-xs text-slate-600">
     {data.sources.map((source,index)=><li key={source.id+'-'+index} className="min-w-0 break-words">
      <span className="font-medium">{index+1}. {source.date||'—'} · {source.platform||'—'} · #{source.id}</span>
      {source.url&&<a className="mt-1 block text-[#86202e] underline underline-offset-2" href={source.url} target="_blank" rel="noopener noreferrer">{source.url}</a>}
     </li>)}
    </ol>
   </details>
   {editing&&<div data-testid="candidate-assignment-editor">
    <label htmlFor="candidate-assignment-text" className="mb-2 block text-xs font-semibold text-slate-700">{l.edit}</label>
    <textarea id="candidate-assignment-text" aria-label={l.draft} rows={12} className="w-full resize-y rounded-lg border border-slate-300 bg-white p-3 font-mono text-xs leading-5 text-slate-800" value={text} onChange={e=>{onTextChange(e.target.value);setCopyStatus('')}}/>
   </div>}
   <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
    <button type="button" onClick={copy} className="inline-flex items-center gap-1.5 rounded-lg bg-[#891c2a] px-3 py-2 text-[13px] font-semibold text-white hover:bg-[#751521]"><ClipboardCopy size={14}/>{l.copy}</button>
    <button type="button" onClick={()=>setEditing(v=>!v)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-[13px] font-medium text-slate-800 hover:bg-slate-50"><Pencil size={14}/>{editing?l.close:l.edit}</button>
    <Link to={openCasePath} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-[13px] font-medium text-slate-800 hover:bg-slate-50">{l.case}<ArrowRight size={14}/></Link>
   </div>
   {copyStatus&&<p role="status" className="inline-flex items-center gap-1.5 text-xs text-slate-600"><CheckCircle2 size={13}/>{copyStatus}</p>}
  </div>
 </section>;
}
