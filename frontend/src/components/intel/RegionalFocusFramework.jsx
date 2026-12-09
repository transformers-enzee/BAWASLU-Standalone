import {useEffect,useMemo,useRef,useState} from 'react';
import {ChevronRight,MapPin,Map,Layers,ClipboardCheck,Network,FileText,Maximize,Minimize,Plus,Minus,RotateCcw,Info} from 'lucide-react';
import {regionalCount,regionalCoverage,regionalBand,regionalColors,regionalViewBox} from '@/lib/commandCentreRegional.mjs';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {PROVINCES} from './officerDecisionReferences.mjs';
import RegionalProvinceCombobox from './RegionalProvinceCombobox';

const project=([lon,lat])=>[26+((lon-94)/48.5)*950,17+((7.4-lat)/19.5)*390];
const ringPath=ring=>Array.isArray(ring)&&ring.length>=3?'M'+ring.map(p=>project(p).map(v=>v.toFixed(1)).join(',')).join('L')+'Z':'';
const featurePath=f=>{const g=f.geometry;return (g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[]).map(p=>p.map(ringPath).join('')).join('')};
const featureCenter=f=>{const g=f.geometry,polys=g.type==='Polygon'?[g.coordinates]:g.type==='MultiPolygon'?g.coordinates:[];let minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity;for(const poly of polys)for(const ring of poly)for(const point of ring){const [x,y]=project(point);minX=Math.min(minX,x);maxX=Math.max(maxX,x);minY=Math.min(minY,y);maxY=Math.max(maxY,y)}return Number.isFinite(minX)?[(minX+maxX)/2,(minY+maxY)/2]:[500,215]};
const card='rounded-xl border border-slate-200 bg-white p-4 md:p-5 min-w-0 shadow-sm';
const button='rounded-md border border-[#ddd4d5] bg-white px-3 py-2 text-sm font-medium hover:bg-slate-50 disabled:opacity-50';
export default function RegionalFocusFramework({access,language='en',summary,onOpenRegion,onViewRelatedIntelligence}){
 const T=(en,id)=>language==='id'?id:en;
 const [features,setFeatures]=useState([]),[state,setState]=useState('loading'),[selected,setSelected]=useState('');
 const allowed=useMemo(()=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)),[access?.geographic_scope,access?.province]);
 const current=allowed.find(p=>p.code===selected);
 const [zoom,setZoom]=useState(1),[hovered,setHovered]=useState(''),[expanded,setExpanded]=useState(false);
 const mapRef=useRef(null);
 const counts=regionalCount,coverage=regionalCoverage(summary,allowed);
 const modeLabel=T('Source mentions','Penyebutan sumber');
 const fmt=n=>n==null?'—':Number(n).toLocaleString(language==='id'?'id-ID':'en-US');
 const mapped=current&&summary?counts(summary.provinces,current.name):null;
 const mentions=current&&summary?counts(summary.mentions,current.name):null;
 const regional=current&&summary?.regional_context?.[current.code];
 const sourceFocus=regional?.mentions,officerFocus=regional?.jurisdiction;
 const themes=sourceFocus?.themes||[];
 const themeNames={voter_data:T('Voter registration and data','Pendaftaran dan data pemilih'),money_politics:T('Money politics','Politik uang'),official_neutrality:T('Official neutrality','Netralitas aparatur'),campaign_rules:T('Campaign rules and timing','Aturan dan waktu kampanye'),voting_counting:T('Voting and counting','Pemungutan dan penghitungan suara'),election_information:T('Election information','Informasi pemilu'),electoral_oversight:T('Election oversight','Pengawasan pemilu')};
 const basisLabel=x=>String(x).replace(/_/g,' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
 const choices=allowed.map(p=>({value:p.code,label:p.name,search:[p.code,p.en].join(' ')}));
 const paths=useMemo(()=>features.map(f=>({code:String(f.properties.KODE_PROV),name:PROVINCES.find(p=>p.code===String(f.properties.KODE_PROV))?.name||f.properties.PROVINSI,d:featurePath(f),center:featureCenter(f)})),[features]);
 useEffect(()=>{
  const controller=new AbortController();
  fetch('/maps/indonesia-provinces.geojson',{signal:controller.signal,cache:'force-cache'}).then(r=>{if(!r.ok)throw Error('map');return r.json()}).then(j=>{
   if(controller.signal.aborted)return;
   if(!Array.isArray(j.features)||j.features.length!==38||new Set(j.features.map(f=>String(f.properties.KODE_PROV))).size!==38||!PROVINCES.every(p=>j.features.some(f=>String(f.properties.KODE_PROV)===p.code)))throw Error('boundaries');
   setFeatures(j.features);setState('ready');
  }).catch(e=>{if(!controller.signal.aborted&&e.name!=='AbortError')setState('error')});
  return ()=>controller.abort();
 },[]);
 useEffect(()=>{setSelected(old=>allowed.some(p=>p.code===old)?old:allowed.length===1?allowed[0].code:'')},[allowed]);
 const choose=code=>{if(code===''||allowed.some(p=>p.code===code))setSelected(code)};
 const focused=allowed.find(p=>p.code===hovered)||current;
 const center=paths.find(p=>p.code===current?.code)?.center||[500,215];
 const viewBox=regionalViewBox(zoom,center).join(' ');
 useEffect(()=>{const onChange=()=>setExpanded(document.fullscreenElement===mapRef.current);document.addEventListener('fullscreenchange',onChange);return()=>document.removeEventListener('fullscreenchange',onChange)},[]);
 const toggleFullscreen=async()=>{try{if(document.fullscreenElement===mapRef.current)await document.exitFullscreen();else if(mapRef.current?.requestFullscreen)await mapRef.current.requestFullscreen()}catch{/* Browser can decline fullscreen; normal map remains usable. */}};
 const stats=[[Layers,T('Regions mentioned','Wilayah disebutkan'),coverage?.mentions,T('Provinces with source mentions','Provinsi dengan penyebutan sumber'),'bg-[#eef7f3] text-[#236e64]'],[ClipboardCheck,T('Recorded jurisdictions','Yurisdiksi tercatat'),coverage?.jurisdictions,T('Provinces with officer-recorded jurisdiction','Provinsi dengan yurisdiksi tercatat officer'),'bg-[#eff5fa] text-[#42698b]'],[Network,T('Cross-regional issues','Isu lintas wilayah'),null,T('Analysis not available yet','Analisis belum tersedia'),'bg-[#faf6ed] text-[#926c27]']];
 return <article className={card+' space-y-4'} data-testid="cc-regional-map-framework">
  <div><h3 className="font-semibold text-lg">{T('Regional situation and recommended supervision','Situasi wilayah dan arahan pengawasan')}</h3><p className="text-sm text-slate-600 mt-1">{T('Explore regional intelligence, recorded jurisdictions and related evidence.','Jelajahi intelijen wilayah, yurisdiksi tercatat dan bukti terkait.')}</p></div>
  <div className="grid xl:grid-cols-[minmax(0,1.9fr)_minmax(260px,1fr)] gap-4 items-start">
   <div className="min-w-0 space-y-3">
    <div className="grid sm:grid-cols-3 gap-2" data-testid="cc-regional-coverage-stats">{stats.map(([Icon,label,value,caption,tone])=><div key={label} className={'rounded-lg border border-slate-200 p-3 min-w-0 '+tone}><div className="flex items-start justify-between gap-2"><Icon size={20} className="shrink-0"/><span className="text-2xl font-semibold tabular-nums">{fmt(value)}</span></div><h4 className="text-sm font-semibold mt-2">{label}</h4><p className="text-xs text-slate-600 mt-1">{caption}</p></div>)}</div>
    <div ref={mapRef} className="rounded-lg border border-slate-200 bg-[#f6f8f9] p-2 sm:p-3 space-y-3 overflow-auto" data-testid="cc-regional-interactive-map">
     <div className="flex items-center gap-2 text-sm font-semibold text-[#236e64]" data-testid="cc-unified-map-heading"><Map size={17}/>{T('Regional Intelligence Map','Peta Intelijen Wilayah')}</div>
     <div className="relative rounded-md border border-slate-200 bg-[#f0f5f6] overflow-hidden">
      <div className="absolute right-2 top-2 z-10 flex gap-1 bg-white rounded-md shadow-sm border border-slate-200 p-1" data-testid="cc-regional-map-controls">{[[Plus,T('Zoom in','Perbesar'),()=>setZoom(z=>Math.min(4,z*1.5)),zoom>=4],[Minus,T('Zoom out','Perkecil'),()=>setZoom(z=>Math.max(1,z/1.5)),zoom<=1],[RotateCcw,T('Reset map','Atur ulang peta'),()=>setZoom(1),zoom<=1],[expanded?Minimize:Maximize,expanded?T('Exit fullscreen','Keluar layar penuh'):T('Fullscreen','Layar penuh'),toggleFullscreen,!document.fullscreenEnabled]].map(([Icon,label,action,disabled])=><button type="button" key={label} aria-label={label} title={label} onClick={action} disabled={disabled} className="rounded p-2 hover:bg-slate-100 disabled:opacity-40"><Icon size={16}/></button>)}</div>
      {state==='loading'?<p role="status" className="py-20 text-center text-sm text-slate-500">{T('Loading province boundaries…','Memuat batas provinsi…')}</p>:state==='error'?<p role="alert" className="p-6 pt-16 text-sm text-slate-600">{T('Map boundaries unavailable. Use province selection instead.','Batas peta tidak tersedia. Gunakan pilihan provinsi.')}</p>:<svg viewBox={viewBox} className={'w-full h-auto '+(expanded?'max-h-[75vh]':'min-h-[230px]')} role="group" aria-label={T('Indonesia province map — coverage, not risk','Peta provinsi Indonesia — cakupan, bukan risiko')}>
       {paths.map(p=>{const enabled=allowed.some(a=>a.code===p.code),active=current?.code===p.code,n=summary&&enabled?counts(summary.mentions,p.name):null;return <path key={p.code} d={p.d} fill={!enabled?'#edf1f2':regionalColors[regionalBand(n)]} stroke={active?'#176b68':'#ffffff'} strokeWidth={active?2.6:1} vectorEffect="non-scaling-stroke" fillRule="evenodd" role={enabled?'button':undefined} tabIndex={enabled?0:undefined} aria-pressed={enabled?active:undefined} aria-label={p.name+(enabled?'':T(' — outside assigned scope',' — di luar cakupan penugasan'))} className={enabled?'cursor-pointer hover:stroke-[#176b68] hover:stroke-[2.5px] focus-visible:stroke-[#176b68] focus-visible:stroke-[3px]':'cursor-default'} onClick={()=>choose(p.code)} onMouseEnter={()=>enabled&&setHovered(p.code)} onMouseLeave={()=>setHovered('')} onFocus={()=>enabled&&setHovered(p.code)} onBlur={()=>setHovered('')} onKeyDown={e=>{if(enabled&&(e.key==='Enter'||e.key===' ')){e.preventDefault();choose(p.code)}}}><title>{p.name} — {enabled&&summary?fmt(n)+' '+modeLabel+' · '+fmt(counts(summary.provinces,p.name))+' '+T('jurisdiction records','catatan yurisdiksi'):enabled?T('Intelligence not connected','Intelijen belum terhubung'):T('Outside assigned scope','Di luar cakupan penugasan')}</title></path>})}
       {summary&&paths.filter(p=>allowed.some(a=>a.code===p.code)&&counts(summary.provinces,p.name)>0).map(p=><g key={'jurisdiction-'+p.code} transform={'translate('+p.center.join(' ')+')'} pointerEvents="none" aria-hidden="true" data-testid="cc-jurisdiction-marker"><circle r={7/zoom} fill="#fff" stroke="#236e64" strokeWidth={1.5/zoom}/><circle r={3/zoom} fill="#236e64"/></g>)}
      </svg>}
      {focused&&state==='ready'&&<div className="absolute bottom-2 left-2 pointer-events-none bg-white/95 border border-slate-200 rounded-md shadow-sm px-3 py-2 max-w-[70%]" data-testid="cc-regional-hover"><p className="text-xs font-semibold text-slate-800">{focused.name}</p><p className="text-xs text-slate-600">{fmt(summary?counts(summary.mentions,focused.name):null)} {T('source mentions','penyebutan sumber')} · {fmt(summary?counts(summary.provinces,focused.name):null)} {T('jurisdiction records','catatan yurisdiksi')}</p></div>}
     </div>
     <div className="flex flex-wrap gap-x-3 gap-y-2 items-center text-xs text-slate-600"><span className="font-semibold">{modeLabel}</span>{regionalColors.map((color,i)=><span className="flex items-center gap-1.5" key={color}><i className="w-3 h-3 rounded-sm border" style={{backgroundColor:color}}/>{i===0?(summary?T('No mapped records','Tidak ada catatan terpetakan'):T('Not available','Belum tersedia')):['','1–5','6–15','16+'][i]}</span>)}<span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-sm border-2 border-[#176b68]"/> {T('Selected province (not a risk rating)','Provinsi terpilih (bukan tingkat risiko)')}</span><span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-full border-2 border-[#236e64] bg-white flex items-center justify-center"><i className="w-1 h-1 rounded-full bg-[#236e64]"/></i>{T('Recorded jurisdiction in province','Yurisdiksi tercatat di provinsi')}</span>{allowed.length<38&&<span>{T('Pale areas outside assigned scope','Area pucat di luar cakupan penugasan')}</span>}</div>
     <p className="text-xs text-slate-500 flex items-start gap-1.5"><Info size={14} className="shrink-0"/>{T('Neutral map colors do not indicate safe areas or zero incidents. Colors show source mentions, not risk. Markers indicate provinces with recorded jurisdiction, not exact incident locations.','Warna netral tidak berarti wilayah aman atau tanpa kejadian. Warna menunjukkan penyebutan sumber, bukan risiko. Penanda menunjukkan provinsi dengan yurisdiksi tercatat, bukan lokasi kejadian yang tepat.')}</p>
     <p className="text-[10px] text-slate-500">{T('Province boundaries:','Batas provinsi:')} <a className="underline" href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">Indonesia GeoJSON (38 provinces)</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>.</p>
    </div>
   </div>
   <aside className="rounded-lg border border-slate-200 bg-white p-4 space-y-4">
    <h4 className="font-semibold flex gap-2 items-center text-[#236e64]"><MapPin size={18}/>{T('Regional intelligence overview','Ringkasan intelijen wilayah')}</h4>
    <p className="text-xs text-slate-600">{T('Select a province to inspect the available evidence.','Pilih provinsi untuk meninjau bukti yang tersedia.')}</p>
    <div className="border-t border-slate-200 pt-3 space-y-2">
     <div className="text-xs font-semibold">{T('Select province','Pilih provinsi')}</div>
     <RegionalProvinceCombobox testId="cc-regional-province" label={T('Select province','Pilih provinsi')} value={current?.code||''} options={choices} onChange={choose} disabled={!allowed.length} language={language} placeholder={T('Select province…','Pilih provinsi…')}/>
     {!allowed.length&&<p className="text-xs text-slate-500">{T('Assigned geographic scope is not available for selection.','Cakupan geografis penugasan belum tersedia untuk pemilihan.')}</p>}
    </div>
    <div className="space-y-4" aria-live="polite">
     <h4 className="text-lg font-semibold tracking-tight text-slate-800">{current?.name||T('Select a province on the map','Pilih provinsi pada peta')}</h4>
     {current&&access?.geographic_scope==='Regency/City'&&<p className="text-xs text-slate-500">{T('Assigned scope:','Cakupan penugasan:')} {access.regency_city||T('Not available','Belum tersedia')}</p>}
     <div className="grid grid-cols-2 gap-2">{[[MapPin,T('Officer-recorded jurisdiction','Yurisdiksi tercatat oleh officer'),mapped,'bg-[#eef7f3] text-[#236e64]'],[FileText,T('Source mentions','Penyebutan sumber'),mentions,'bg-[#eff5fa] text-[#42698b]']].map(([Icon,label,value,tone])=><div key={label} className={'rounded-lg p-3 space-y-2 '+tone}><Icon size={18}/><p className="text-xs font-medium">{label}</p><p className="text-2xl font-semibold tabular-nums">{fmt(value)}</p></div>)}</div>
     <div className="space-y-3" data-testid="cc-regional-source-focus">
      <h5 className="text-sm font-semibold text-slate-800">{T('Regional intelligence focus','Fokus intelijen wilayah')}</h5>
      {!current?<p className="text-sm text-slate-500">{T('Choose a province to see its source topics and officer classifications.','Pilih provinsi untuk melihat topik sumber dan klasifikasi officer.')}</p>:!summary?<p className="text-sm text-slate-500">{T('Regional intelligence is unavailable.','Intelijen wilayah belum tersedia.')}</p>:<>
       {mentions>0&&<div className="rounded-lg border border-[#dce7e3] bg-[#f4f8f6] p-3 space-y-3">
        <div className="flex items-center gap-2 text-[#236e64]"><FileText size={16}/><h6 className="text-sm font-semibold">{T('What the sources discuss','Yang dibahas sumber')}</h6></div>
        {sourceFocus?<><p className="text-xs leading-relaxed text-slate-600">{fmt(sourceFocus.records)} {T('related records scanned for recognized source phrases.','catatan terkait diperiksa berdasarkan frasa sumber yang dikenali.')}{themes.length?' '+T('Main recognized subjects:','Topik utama yang dikenali:'):''}</p>
        {themes.slice(0,3).map(theme=><div key={theme.key} className="space-y-1"><div className="flex justify-between items-start gap-2 text-xs"><span className="font-medium text-slate-800">{themeNames[theme.key]||theme.key}</span><span className="text-slate-600 tabular-nums">{fmt(theme.records)}</span></div><div className="h-1.5 bg-[#e0ebe6] rounded-full"><div className="h-1.5 bg-[#528f83] rounded-full" style={{width:Math.min(100,theme.records/Math.max(1,sourceFocus.records)*100)+'%'}}/></div>{theme.example&&<details className="text-xs"><summary className="cursor-pointer text-[#236e64]">{T('Example source excerpt','Contoh kutipan sumber')}</summary><p className="mt-1 text-slate-600 break-words whitespace-pre-wrap">“{theme.example.quote}”</p><p className="mt-1 text-slate-500">{theme.example.publication_date||T('Date unavailable','Tanggal belum tersedia')}</p></details>}</div>)}
        {sourceFocus.saved_examples?.map((item,i)=><div key={i} className="border-t border-[#dce7e3] pt-2 space-y-1"><p className="text-xs font-medium text-[#236e64]">{T('Saved source annotation · unverified','Anotasi sumber tersimpan · belum diverifikasi')}</p><p className="text-sm break-words">{item.description}</p><details className="text-xs text-slate-600"><summary className="cursor-pointer">{T('Original quote','Kutipan asli')}</summary><p className="mt-1 break-words">“{item.quote}”</p></details></div>)}
        {sourceFocus.unmatched_records>0&&<p className="text-xs text-slate-500">{fmt(sourceFocus.unmatched_records)} {T('records did not match these specific phrases.','catatan tidak cocok dengan frasa spesifik tersebut.')}</p>}
        <p className="text-xs text-slate-500">{T('Topics can overlap. They describe the whole source, not necessarily events in this province. Phrase matches are not semantic findings.','Topik dapat tumpang tindih. Topik menggambarkan seluruh sumber, belum tentu kejadian di provinsi ini. Kecocokan frasa bukan temuan semantik.')}</p></>:<p className="text-xs text-slate-500">{T('Source topic breakdown is unavailable for this selection.','Rincian topik sumber belum tersedia untuk pilihan ini.')}</p>}
       </div>}
       {mapped>0&&<div className="rounded-lg border border-slate-200 p-3 space-y-2" data-testid="cc-regional-officer-focus"><h6 className="flex items-center gap-2 text-sm font-semibold text-[#236e64]"><ClipboardCheck size={16}/>{T('Officer-classified matters','Persoalan terklasifikasi officer')}</h6>{Object.entries(officerFocus?.officer_bases||{}).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).slice(0,3).map(([basis,n])=><div key={basis} className="flex justify-between gap-2 text-xs"><span className="break-words">{basisLabel(basis)}</span><strong>{fmt(n)}</strong></div>)}<p className="text-xs text-slate-500">{T('Recorded jurisdiction and effective officer classification; not a legal finding.','Yurisdiksi tercatat dan klasifikasi efektif officer; bukan temuan hukum.')}</p></div>}
       {mentions===0&&mapped===0&&<p className="text-sm text-slate-500">{T('No mapped records for this selection; this is not evidence of no electoral issues.','Tidak ada catatan terpetakan untuk pilihan ini; bukan bukti tidak adanya persoalan pemilu.')}</p>}
      </>}
     </div>
     <div className="space-y-2 pt-2"><button className={button+' w-full text-left'} disabled={!current} onClick={()=>current&&onOpenRegion(current)}>{T('View regional details','Lihat rincian wilayah')}<ChevronRight size={14} className="inline ml-1"/></button>
     <button data-testid="cc-regional-related-intelligence" className="rounded-md bg-[#236e64] text-white px-3 py-2 text-sm font-medium w-full text-left hover:bg-[#1a574f] disabled:opacity-50" disabled={!current} onClick={()=>current&&onViewRelatedIntelligence(current)}>{T('View Related Intelligence','Lihat Intelijen Terkait')}<ChevronRight size={14} className="inline ml-1"/></button></div>
    </div>
   </aside>
  </div>
 </article>
}
