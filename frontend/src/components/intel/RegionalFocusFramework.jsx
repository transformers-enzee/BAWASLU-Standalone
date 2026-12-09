import {useEffect,useMemo,useState} from 'react';
import {ChevronRight,MapPin,Search} from 'lucide-react';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {PROVINCES,normalizeName} from './officerDecisionReferences.mjs';

const project=([lon,lat])=>[26+((lon-94)/48.5)*950,17+((7.4-lat)/19.5)*390];
const ringPath=ring=>Array.isArray(ring)&&ring.length>=3?'M'+ring.map(p=>project(p).map(v=>v.toFixed(1)).join(',')).join('L')+'Z':'';
const featurePath=f=>{const g=f.geometry;return (g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[]).map(p=>p.map(ringPath).join('')).join('')};
const card='rounded-xl border border-[#e3dcdd] bg-white p-4 md:p-5 min-w-0';
const button='rounded-md border border-[#ddd4d5] bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50';
export default function RegionalFocusFramework({access,language='en',onOpenRegion,onViewPriorities}){
 const T=(en,id)=>language==='id'?id:en;
 const [features,setFeatures]=useState([]),[state,setState]=useState('loading'),[selected,setSelected]=useState(''),[query,setQuery]=useState('');
 const allowed=useMemo(()=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)),[access?.geographic_scope,access?.province]);
 const current=allowed.find(p=>p.code===selected);
 const choices=allowed.filter(p=>normalizeName(p.name+' '+p.en+' '+p.code).includes(normalizeName(query)));
 const paths=useMemo(()=>features.map(f=>({code:String(f.properties.KODE_PROV),name:PROVINCES.find(p=>p.code===String(f.properties.KODE_PROV))?.name||f.properties.PROVINSI,d:featurePath(f)})),[features]);
 useEffect(()=>{
  const controller=new AbortController();
  fetch('/maps/indonesia-provinces.geojson',{signal:controller.signal,cache:'force-cache'}).then(r=>{if(!r.ok)throw Error('map');return r.json()}).then(j=>{
   if(controller.signal.aborted)return;
   if(!Array.isArray(j.features)||j.features.length!==38||new Set(j.features.map(f=>String(f.properties.KODE_PROV))).size!==38||!PROVINCES.every(p=>j.features.some(f=>String(f.properties.KODE_PROV)===p.code)))throw Error('boundaries');
   setFeatures(j.features);setState('ready');
  }).catch(e=>{if(!controller.signal.aborted&&e.name!=='AbortError')setState('error')});
  return ()=>controller.abort();
 },[]);
 useEffect(()=>{setSelected(old=>allowed.some(p=>p.code===old)?old:allowed.length===1?allowed[0].code:'');setQuery('')},[allowed]);
 const choose=code=>{if(allowed.some(p=>p.code===code)){setSelected(code);setQuery('')}};
 return <article className={card+' space-y-4'} data-testid="cc-regional-map-framework">
  <div><h3 className="font-semibold text-lg">{T('Regional situation and recommended supervision','Situasi wilayah dan arahan pengawasan')}</h3><p className="text-sm text-slate-600 mt-1">{T('Explore a province to see its supervision focus and related work when intelligence is connected.','Pilih provinsi untuk melihat fokus pengawasan dan pekerjaan terkait setelah intelijen terhubung.')}</p></div>
  <div className="grid xl:grid-cols-[minmax(0,1.9fr)_minmax(240px,1fr)] gap-4 items-start">
   <div className="min-w-0 space-y-2">
    <div className="rounded-xl border border-slate-200 bg-[#f4f8fa] overflow-x-auto">
     {state==='loading'?<p role="status" className="py-16 text-center text-sm text-slate-500">{T('Loading province boundaries…','Memuat batas provinsi…')}</p>:state==='error'?<p role="alert" className="p-6 text-sm text-slate-600">{T('Map boundaries unavailable. Use province selection instead.','Batas peta tidak tersedia. Gunakan pilihan provinsi.')}</p>:<svg viewBox="0 0 1000 430" className="w-full min-w-[530px] h-auto" role="group" aria-label={T('Indonesia province map — selection only','Peta provinsi Indonesia — hanya untuk pemilihan')}>
      {paths.map(p=>{const enabled=allowed.some(a=>a.code===p.code),active=current?.code===p.code;return <path key={p.code} d={p.d} fill={active?'#91bdb3':enabled?'#dce5e8':'#edf1f2'} stroke={active?'#176b68':'#ffffff'} strokeWidth={active?2.6:1} fillRule="evenodd" role={enabled?'button':undefined} tabIndex={enabled?0:undefined} aria-pressed={enabled?active:undefined} aria-label={p.name+(enabled?'':T(' — outside assigned scope',' — di luar cakupan penugasan'))} className={enabled?'cursor-pointer hover:stroke-[#176b68] hover:stroke-[2.5px] focus-visible:stroke-[#176b68] focus-visible:stroke-[3px]':'cursor-default'} onClick={()=>choose(p.code)} onKeyDown={e=>{if(enabled&&(e.key==='Enter'||e.key===' ')){e.preventDefault();choose(p.code)}}}><title>{p.name} — {T('Intelligence not connected','Intelijen belum terhubung')}</title></path>})}
     </svg>}
    </div>
    <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-slate-600"><span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm bg-[#dce5e8] border"/> {T('Intelligence not connected','Intelijen belum terhubung')}</span><span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm bg-[#91bdb3] border border-[#176b68]"/> {T('Selected province (not a risk rating)','Provinsi terpilih (bukan tingkat risiko)')}</span></div>
    <p className="text-xs text-slate-500">{T('Neutral map colors do not indicate safe areas or zero incidents. No risk or priority ranking is available yet.','Warna netral tidak berarti wilayah aman atau tanpa kejadian. Belum ada penilaian risiko atau peringkat prioritas.')}</p>
    <p className="text-[10px] text-slate-500">{T('Province boundaries:','Batas provinsi:')} <a className="underline" href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">Indonesia GeoJSON (38 provinces)</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>.</p>
   </div>
   <aside className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3">
    <h4 className="font-semibold flex gap-2 items-center"><MapPin size={17} className="text-[#236e64]"/>{T('Top regional priorities','Prioritas wilayah')}</h4>
    <p className="text-sm text-slate-600">{T('Regional priorities will be ranked after verified intelligence is connected.','Prioritas wilayah akan diurutkan setelah intelijen terverifikasi terhubung.')}</p>
    <div className="border-t border-slate-200 pt-3 space-y-2">
     <label className="text-xs font-semibold" htmlFor="cc-regional-search">{T('Find a province','Cari provinsi')}</label>
     <div className="flex items-center gap-2"><Search size={16} className="text-slate-400"/><input id="cc-regional-search" className="intel-input" value={query} onChange={e=>setQuery(e.target.value)} disabled={!allowed.length} placeholder={T('Search province…','Cari provinsi…')}/></div>
     <select aria-label={T('Select province','Pilih provinsi')} className="intel-input" value={current?.code||''} onChange={e=>{if(!e.target.value)setSelected('');else choose(e.target.value)}} disabled={!allowed.length}>
      <option value="">{T('Select province…','Pilih provinsi…')}</option>{(current&&!choices.some(p=>p.code===current.code)?[current,...choices]:choices).map(p=><option key={p.code} value={p.code}>{p.name}</option>)}
     </select>
     {!allowed.length&&<p className="text-xs text-slate-500">{T('Assigned geographic scope is not available for selection.','Cakupan geografis penugasan belum tersedia untuk pemilihan.')}</p>}
    </div>
    <div className="border-t border-slate-200 pt-3 space-y-3" aria-live="polite">
     <h4 className="font-semibold">{current?.name||T('Select a province on the map','Pilih provinsi pada peta')}</h4>
     {current&&access?.geographic_scope==='Regency/City'&&<p className="text-xs text-slate-500">{T('Assigned scope:','Cakupan penugasan:')} {access.regency_city||T('Not available','Belum tersedia')}</p>}
     {[[T('Supervision focus','Fokus pengawasan'),T('Not connected yet','Belum terhubung')],[T('Why it matters','Mengapa penting'),T('Not connected yet','Belum terhubung')],[T('Recommended work','Pekerjaan yang disarankan'),T('Not connected yet','Belum terhubung')]].map(([label,value])=><div key={label}><p className="text-xs font-semibold text-slate-700">{label}</p><p className="text-sm text-slate-500">{value}</p></div>)}
     <button className={button+' w-full text-left'} disabled={!current} onClick={()=>current&&onOpenRegion(current.name)}>{T('View regional details','Lihat rincian wilayah')}<ChevronRight size={14} className="inline ml-1"/></button>
     <button className={button+' w-full text-left'} onClick={onViewPriorities}>{T('Go to Priority Intelligence','Ke Intelijen Prioritas')}<ChevronRight size={14} className="inline ml-1"/></button>
     <p className="text-xs text-slate-500">{T('Related work will use the same intelligence item, not a duplicate assignment.','Pekerjaan terkait akan menggunakan intelijen yang sama, bukan penugasan duplikat.')}</p>
    </div>
   </aside>
  </div>
 </article>
}
