import {useEffect,useMemo,useState} from 'react';
import {Link} from 'react-router-dom';
import {FileText,Landmark,ShieldCheck,UsersRound,UserRound,ArrowRight} from 'lucide-react';
import {useLanguage} from '@/lib/LanguageContext';
import {useLiveSummary,groupTitle} from './CommandCentreLive';
import {electoralWibBounds} from '@/lib/electoralWib.mjs';
import {regionalCount} from '@/lib/commandCentreRegional.mjs';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {PROVINCES} from './officerDecisionReferences.mjs';
import {topicLabel,dominant,TILE_COLORS} from '@/lib/bawasluFeedback.mjs';
import {candidateReportingDays} from './candidateIntelligenceTimeline.mjs';
import {registry,useRegistry} from './useIntel';
import {useBannerAssets} from './BannerArtwork';
import './command-centre-mosaic.css';

// Visual source of truth: BAWASLU_Workspace(1).html, Command Centre "cc-mosaic".
// Counts come exclusively from the three existing, authorized workspaces.
// No sample records, fabricated province totals, paid AI calls or legal findings.
const number=value=>Number.isInteger(value)&&value>=0?value:null;
const format=(value,language)=>value==null?'—':value.toLocaleString(language==='id'?'id-ID':'en-US');
const sumInDays=(rows,days)=>Array.isArray(rows)?rows.reduce((sum,row)=>sum+(days.has(row?.date)?number(row?.mentions)||0:0),0):0;
const phases=[
 ['Non-Election Period','Masa Non-Pemilu'],
 ['Preparation','Persiapan'],
 ['Campaign Period','Masa Kampanye'],
 ['Quiet Period','Masa Tenang'],
 ['Voting & Counting','Pemungutan dan Penghitungan'],
 ['Post-Election','Pasca-Pemilu']
];
const project=([lon,lat])=>[26+((lon-94)/48.5)*950,17+((7.4-lat)/19.5)*390];
const ringPath=ring=>Array.isArray(ring)&&ring.length>=3?'M'+ring.map(point=>project(point).map(n=>n.toFixed(1)).join(',')).join('L')+'Z':'';
const provincePath=feature=>{
 const geo=feature.geometry;
 const polygons=geo?.type==='Polygon'?[geo.coordinates]:geo?.type==='MultiPolygon'?geo.coordinates:[];
 return polygons.map(polygon=>polygon.map(ringPath).join('')).join('');
};
function SourceState({state,language,label}){
 const T=(en,id)=>language==='id'?id:en;
 return <p className="ccm-state" data-kind={state}>
  {state==='loading'?T('Loading authorized saved data…','Memuat data tersimpan yang diizinkan…'):
    T(label+' data is unavailable. No substitute figures are shown.', 'Data '+label+' tidak tersedia. Tidak ada angka pengganti.')}
 </p>;
}
function ProvinceMap({operations,state,access,language}){
 const [features,setFeatures]=useState(null),[mapError,setMapError]=useState(false);
 const T=(en,id)=>language==='id'?id:en;
 useEffect(()=>{
  const controller=new AbortController();
  fetch('/maps/indonesia-provinces.geojson',{signal:controller.signal,cache:'force-cache'})
   .then(response=>{if(!response.ok)throw Error('boundaries');return response.json()})
   .then(data=>{if(controller.signal.aborted)return;
    if(!Array.isArray(data.features)||data.features.length!==38)throw Error('Expected 38 provinces');
    setFeatures(data.features);
   }).catch(()=>{if(!controller.signal.aborted)setMapError(true)});
  return()=>controller.abort();
 },[]);
 const counts=useMemo(()=>PROVINCES.map(p=>({
  ...p, count:state==='ready'&&canBrowseProvince(access,p.name)?regionalCount(operations?.mentions,p.name):0
 })),[operations,state,access?.geographic_scope,access?.province,access?.regency_city]);
 const byCode=new Map(counts.map(p=>[p.code,p]));
 const leaders=counts.filter(p=>p.count>0).sort((a,b)=>b.count-a.count||a.name.localeCompare(b.name)).slice(0,3);
 return <div className="ccm-map-box">
  <div className="ccm-map-graphic">
   {state!=='ready'?<SourceState state={state} language={language} label="Electoral"/>:
    mapError?<p className="ccm-state" data-kind="error">{T('Province map unavailable','Peta provinsi tidak tersedia')}</p>:
    !features?<p className="ccm-state">{T('Loading provincial map…','Memuat peta provinsi…')}</p>:
    <svg viewBox="0 0 1010 440" preserveAspectRatio="xMidYMid meet" role="img" aria-label={T('Saved source mentions by province across Indonesia','Penyebutan sumber tersimpan menurut provinsi di Indonesia')}>
     {features.map(feature=>{
      const code=String(feature.properties?.KODE_PROV||'');
      const row=byCode.get(code);
      const count=row?.count||0;
      const fill=count===0?'#dfe5e8':count===1?'#dfb5b8':count<=3?'#bb7d83':'#8d3843';
      return <path key={code} d={provincePath(feature)} fill={fill} aria-label={(row?.name||feature.properties?.PROVINSI||code)+': '+count}>
       <title>{(row?.name||feature.properties?.PROVINSI||code)+' · '+format(count,language)+' '+T('source mentions','penyebutan sumber')}</title>
      </path>;
     })}
    </svg>}
  </div>
  <div className="ccm-regions" data-testid="command-centre-regions">
   <small>{T('Most referenced provinces','Provinsi paling banyak disebut')}</small>
   {state!=='ready'?<span>—</span>:leaders.length?leaders.map(p=><span key={p.code}>{p.name} <b>{format(p.count,language)}</b></span>):
    <span>{T('No saved province references','Belum ada rujukan provinsi tersimpan')}</span>}
  </div>
 </div>;
}
function CandidatePhoto({name,url}){
 const [failed,setFailed]=useState(false);
 useEffect(()=>setFailed(false),[url]);
 return <span className="ccm-candidate-photo">{url&&!failed?
  <img src={url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={()=>setFailed(true)}/>:
  <UserRound size={17} aria-hidden="true"/>}</span>;
}
function CardHead({title,Icon,to,language}){
 const T=(en,id)=>language==='id'?id:en;
 return <header className="ccm-card-head">
  <h2 className="ccm-card-title"><Icon aria-hidden="true"/>{title}</h2>
  <Link to={to} aria-label={T('Explore ','Jelajahi ')+title}>{T('Explore','Jelajahi')} <ArrowRight size={14} aria-hidden="true"/></Link>
 </header>;
}
function PhaseFoot({children,language}){
 const T=(en,id)=>language==='id'?id:en;
 return <footer className="ccm-foot"><b>{T('Phase focus','Fokus fase')}</b><span>{children}</span></footer>;
}
function FeedbackTreemap({feedback,state,language}){
 const T=(en,id)=>language==='id'?id:en;
 if(state!=='ready')return <SourceState state={state} language={language} label="BAWASLU"/>;
 const topics=Object.entries(feedback?.topics||{}).map(([key,bucket])=>({
  key,label:topicLabel(key,language),count:number(bucket?.records)||0,
  color:TILE_COLORS[dominant(bucket)]||'#e6e7ea'
 })).filter(item=>item.count>0).sort((a,b)=>b.count-a.count||a.label.localeCompare(b.label));
 if(!topics.length)return <p className="ccm-state">{T('No saved institutional topics for this period.','Tidak ada topik institusional tersimpan pada periode ini.')}</p>;
 // Match the approved HTML's tile positions when its three core categories
 // are present: Integrity | Public Information / Complaints | Others.
 const preferred=['integrity','information','complaints'];
 const lead=preferred.every(key=>topics.some(topic=>topic.key===key))?
  preferred.map(key=>topics.find(topic=>topic.key===key)):topics.slice(0,3);
 const leadKeys=new Set(lead.map(topic=>topic.key));
 const remainder=topics.filter(topic=>!leadKeys.has(topic.key)).reduce((total,topic)=>total+topic.count,0);
 const tiles=[...lead,...(topics.length>3?[{key:'other',label:T('Others','Lainnya'),count:remainder,color:'#e6e7ea'}]:[])];
 return <div className="ccm-treemap" data-tile-count={tiles.length} data-testid="command-centre-bawaslu-treemap">
  {tiles.map(tile=><div key={tile.key} className="ccm-tile" style={{backgroundColor:tile.color}} title={tile.label+': '+format(tile.count,language)}>
   <span>{tile.label}</span><strong>{format(tile.count,language)}</strong>
  </div>)}
 </div>;
}
function CandidateTable({rows,state,language,assets,days}){
 const T=(en,id)=>language==='id'?id:en;
 if(state!=='ready')return <SourceState state={state} language={language} label="Candidate"/>;
 return <div className="ccm-candidate-body">
  <div className="ccm-candidate-caption"><b>{T('Last 7 days','7 hari terakhir')}</b>
   <span>{days[7]?.slice(5)+' – '+days[13]?.slice(5)} · {T('Saved sources','Sumber tersimpan')}</span></div>
  <table className="ccm-candidate-table">
   <thead><tr><th scope="col">{T('Candidate','Kandidat')}</th><th scope="col">{T('Mentions','Penyebutan')}</th><th scope="col">{T('Change','Perubahan')}</th></tr></thead>
   <tbody>{rows.slice(0,5).map(row=><tr key={row.id}>
    <td><Link to={'/watchlist?person='+encodeURIComponent(row.id)}>
     <CandidatePhoto name={row.name} url={assets['candidate:'+row.id]?.url}/>
     <span className="ccm-candidate-name" title={row.name}>{row.name}</span></Link></td>
    <td className="ccm-candidate-number">{format(row.current,language)}</td>
    <td className={row.previous===0&&row.current>0?'ccm-trend-flat':row.current>row.previous?'ccm-trend-positive':row.current<row.previous?'ccm-trend-negative':'ccm-trend-flat'}>
     {row.previous===0&&row.current>0?T('New','Baru'):
      row.current===row.previous?'0.0%':
      (row.current>row.previous?'▲ ':'▼ ')+Math.abs((row.current-row.previous)/row.previous*100).toFixed(1)+'%'}
    </td>
   </tr>)}</tbody>
  </table>
  {!rows.length&&<p className="ccm-state">{T('No registered candidate profiles.','Belum ada profil kandidat terdaftar.')}</p>}
  <p className="ccm-small-note">{T('Change compares with the preceding 7 days. “New” means a zero baseline.','Perubahan dibandingkan 7 hari sebelumnya. “Baru” berarti nilai awal nol.')}</p>
 </div>;
}
export default function CommandCentreLanding({access}){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en;
 // Match the default reporting scope of both underlying intelligence pages.
 // Their standalone dashboards default to All historical records, not 30D.
 const period=useMemo(()=>electoralWibBounds('all','',''),[]);
 const days=useMemo(()=>candidateReportingDays(14),[]);
 const currentDays=useMemo(()=>new Set(days.slice(7)),[days]);
 const previousDays=useMemo(()=>new Set(days.slice(0,7)),[days]);
 const electoral=useLiveSummary(access,{...period,electoral_workspace:true,electoral_compact:true},0,{retainOnRefresh:true});
 const bawaslu=useLiveSummary(access,{...period,bawaslu_workspace:true},0,{retainOnRefresh:true});
 const ops=electoral.data?.operations,feedback=bawaslu.data?.reputation?.feedback_landscape;
 const electoralState=electoral.state==='ready'&&!ops?'error':electoral.state;
 const bawasluState=bawaslu.state==='ready'&&!feedback?'error':bawaslu.state;
 const {items:registryItems,loading:registryLoading,error:registryError}=useRegistry({candidateOnly:true});
 const {assets}=useBannerAssets();
 const candidates=useMemo(()=>registryItems.filter(c=>c.type==='Candidate'&&c.status!=='Inactive'),[registryItems]);
 const ids=candidates.map(c=>String(c.id)).join(',');
 const [candidateResult,setCandidateResult]=useState({state:'loading',metrics:null,error:''});
 useEffect(()=>{
  if(registryLoading){setCandidateResult({state:'loading',metrics:null,error:''});return;}
  if(registryError){setCandidateResult({state:'error',metrics:null,error:registryError});return;}
  if(!candidates.length){setCandidateResult({state:'ready',metrics:{},error:''});return;}
  let active=true;
  setCandidateResult({state:'loading',metrics:null,error:''});
  registry('candidateIntelligenceMetricsBatch',{candidate_ids:candidates.map(c=>Number(c.id))})
   .then(response=>{
    if(!active)return;
    if(response?.contract!=='BAWASLU_CANDIDATE_INTELLIGENCE_METRICS_BATCH_V1'||!response.metrics||candidates.some(c=>!response.metrics[String(c.id)]))
     throw Error('Candidate metrics batch contract unavailable');
    setCandidateResult({state:'ready',metrics:response.metrics,error:''});
   }).catch(err=>{if(active)setCandidateResult({state:'error',metrics:null,error:err?.message||'Candidate saved metrics unavailable'})});
  return()=>{active=false};
 },[registryLoading,registryError,ids]);
 const candidateRows=candidates.map(c=>{
  const daily=candidateResult.metrics?.[String(c.id)]?.daily;
  return {id:String(c.id),name:c.name||String(c.id),current:sumInDays(daily,currentDays),previous:sumInDays(daily,previousDays)};
 }).sort((a,b)=>b.current-a.current||a.name.localeCompare(b.name));
 const candidateTotal=candidateRows.reduce((sum,row)=>sum+row.current,0);
 const feedbackTotal=number(feedback?.totals?.records);
 const electoralTotal=number(ops?.eligible_cases);
 const candidateReady=candidateResult.state==='ready';
 const today=new Intl.DateTimeFormat(language==='id'?'id-ID':'en-GB',{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Jakarta'}).format(new Date());
 const mostMentioned=PROVINCES.filter(p=>canBrowseProvince(access,p.name)).map(p=>({name:p.name,count:regionalCount(ops?.mentions,p.name)}))
  .filter(p=>p.count>0).sort((a,b)=>b.count-a.count)[0]?.name;
 const feedbackLead=Object.entries(feedback?.topics||{}).map(([key,bucket])=>({key,n:number(bucket.records)||0})).sort((a,b)=>b.n-a.n)[0];
 const topCandidate=candidateRows.find(row=>row.current>0)?.name;
 const activeSignals=[
  mostMentioned?T('Electoral references: ','Rujukan pemilu: ')+mostMentioned:null,
  feedbackLead?.n?T('Public feedback: ','Masukan publik: ')+topicLabel(feedbackLead.key,language):null,
  topCandidate?T('Candidate mentions: ','Penyebutan kandidat: ')+topCandidate:null
 ].filter(Boolean);
 const signalLine=electoralState==='ready'&&bawasluState==='ready'&&candidateReady?
  activeSignals.length?activeSignals.join(' · ')+'. '+T('Saved-source activity, not verified findings.','Aktivitas sumber tersimpan, bukan temuan terverifikasi.'):
   T('No saved signals in the selected reporting windows.','Belum ada sinyal tersimpan pada periode pelaporan terpilih.'):
  T('Reading the latest authorized intelligence records from the three workspaces.',
    'Membaca catatan intelijen terbaru yang diizinkan dari tiga ruang kerja.');
 const phaseName=T('Non-Election Period','Masa Non-Pemilu');
 return <div data-testid="command-centre-landing" data-i18n-exempt="true" className="ccm-root">
  <header className="ccm-title">
   <div><h1>{T('Command Centre','Pusat Komando')}</h1><p>{T('Intelligence overview & current focus','Ringkasan intelijen & fokus terkini')}</p></div>
   <div className="ccm-date"><b>{today}</b>{T('Authorized saved intelligence · current date','Intelijen tersimpan yang diizinkan · tanggal hari ini')}</div>
  </header>
  <section className="ccm-cycle" aria-label={T('Election cycle','Siklus pemilu')}>
   <div className="ccm-cycle-main">
    <h2 className="ccm-cycle-heading"><FileText size={21} aria-hidden="true"/>{T('Election Cycle','Siklus Pemilu')}</h2>
    <div className="ccm-phase-context"><small>{T('Current electoral phase','Fase pemilu saat ini')}</small>
     <strong>{phaseName}</strong></div>
    <div className="ccm-phase-track" role="list" aria-label={T('Election phases (illustrative)','Fase pemilu (ilustrasi)')}>
     {phases.map(([en,id],index)=><div role="listitem" key={en} className="ccm-phase" aria-current={index===0?'step':undefined}>{T(en,id)}</div>)}
    </div>
    <div className="ccm-phase-meta"><span>{T('Phase duration','Durasi fase')}</span><b>{T('Schedule not configured','Jadwal belum dikonfigurasi')}</b></div>
    <div className="ccm-progress" aria-label={T('No confirmed phase duration','Belum ada durasi fase yang terkonfirmasi')}></div>
    <p className="ccm-disclaimer">{T('Illustrative phase · official electoral calendar not connected','Fase ilustratif · kalender pemilu resmi belum terhubung')}</p>
   </div>
   <aside className="ccm-timing">
    <div className="ccm-eyebrow">{T('Next phase','Fase berikutnya')}</div>
    <h3>{T('Schedule not yet announced','Jadwal belum diumumkan')}</h3>
    <p>{T('No confirmed start or end dates.','Belum ada tanggal mulai atau akhir yang dikonfirmasi.')}</p>
    <span className="ccm-timing-note">{T('Countdown unavailable until dates are confirmed.','Hitung mundur tidak tersedia sampai tanggal dikonfirmasi.')}</span>
   </aside>
  </section>
  <section className="ccm-brief" data-testid="command-centre-situation-briefing" aria-label={T('Situation Briefing','Ringkasan Situasi')}>
   <div className="ccm-brief-main">
    <span className="ccm-brief-icon"><FileText size={23} aria-hidden="true"/></span>
    <div>
     <div className="ccm-brief-eyebrow">{T('Situation Briefing','Ringkasan Situasi')}</div>
     <h2>{T('Current intelligence snapshot','Gambaran intelijen terkini')}</h2>
     <p>{signalLine}</p>
    </div>
   </div>
   <div className="ccm-brief-side">
    <small>{T('Related saved records by intelligence','Catatan tersimpan menurut intelijen')}</small>
    <div className="ccm-related">
     <span><b>{electoralState==='ready'?format(electoralTotal,language):'—'}</b> {T('Electoral','Pemilu')}</span>
     <span><b>{bawasluState==='ready'?format(feedbackTotal,language):'—'}</b> BAWASLU</span>
     <span><b>{candidateReady?format(candidateTotal,language):'—'}</b> {T('Candidate','Kandidat')}</span>
    </div>
    <span className="ccm-brief-note" title={T('Electoral and BAWASLU cover all saved history; candidate mentions cover the last 7 days. Counts may overlap across modules.','Pemilu dan BAWASLU mencakup seluruh riwayat tersimpan; penyebutan kandidat mencakup 7 hari terakhir. Hitungan dapat tumpang tindih antarmodul.')}>{T('Electoral/BAWASLU: All-time · Candidate: 7D','Pemilu/BAWASLU: Semua data · Kandidat: 7 hari')}</span>
   </div>
  </section>
  <section className="ccm-panels" data-testid="command-centre-intelligence-cards" aria-label={T('Three intelligence workspaces','Tiga ruang kerja intelijen')}>
   <article className="ccm-card ccm-electoral" data-testid="command-centre-electoral" data-source-state={electoralState}>
    <CardHead title={T('Electoral Intelligence','Intelijen Pemilu')} Icon={Landmark} to="/workspace-status/electoral" language={language}/>
    <ProvinceMap operations={ops} state={electoralState} access={access} language={language}/>
    <div className="ccm-legend"><span>{electoralState==='ready'?format(electoralTotal,language):'—'} {T('source mentions · all history','penyebutan sumber · seluruh riwayat')}</span>
     <span><i className="ccm-dot" style={{background:'#dfe5e8'}}/>{T('No records','Tanpa catatan')}</span>
     <span><i className="ccm-dot" style={{background:'#dfb5b8'}}/>1</span>
     <span><i className="ccm-dot" style={{background:'#bb7d83'}}/>2–3</span>
     <span><i className="ccm-dot" style={{background:'#8d3843'}}/>4+</span>
    </div>
    <PhaseFoot language={language}>{electoralState==='ready'?(mostMentioned?T('Highest recorded province references: ','Rujukan provinsi terbanyak: ')+mostMentioned:T('Review recorded electoral source mentions','Tinjau penyebutan sumber pemilu tersimpan')):T('Source data unavailable','Data sumber belum tersedia')}</PhaseFoot>
   </article>
   <article className="ccm-card ccm-bawaslu" data-testid="command-centre-bawaslu" data-source-state={bawasluState}>
    <CardHead title={T('BAWASLU Intelligence','Intelijen BAWASLU')} Icon={ShieldCheck} to="/workspace-status/bawaslu" language={language}/>
    <FeedbackTreemap feedback={feedback} state={bawasluState} language={language}/>
    <div className="ccm-legend">
     <span><i className="ccm-dot" style={{background:'#b9d7c5'}}/>{T('Positive','Positif')}</span>
     <span><i className="ccm-dot" style={{background:'#d2d9e1'}}/>{T('Neutral','Netral')}</span>
     <span><i className="ccm-dot" style={{background:'#dcafb2'}}/>{T('Negative','Negatif')}</span>
     <span><i className="ccm-dot" style={{background:'#e6e7ea'}}/>{T('Others','Lainnya')}</span>
     <span>{bawasluState==='ready'?format(feedbackTotal,language):'—'} {T('records · all history','catatan · seluruh riwayat')}</span>
    </div>
    <PhaseFoot language={language}>{bawasluState==='ready'&&feedbackLead?.n?
     T('Leading saved topic: ','Topik tersimpan utama: ')+topicLabel(feedbackLead.key,language):
     T('Public feedback and access to reporting services','Masukan publik dan akses layanan pelaporan')}</PhaseFoot>
   </article>
   <article className="ccm-card ccm-candidate" data-testid="command-centre-candidate" data-source-state={candidateResult.state}>
    <CardHead title={T('Candidate Intelligence','Intelijen Kandidat')} Icon={UsersRound} to="/workspace-status/candidate" language={language}/>
    <CandidateTable rows={candidateRows} state={candidateResult.state} language={language} assets={assets} days={days}/>
    <PhaseFoot language={language}>{candidateReady?T('Candidate-linked public activity from saved posts','Aktivitas publik terkait kandidat dari unggahan tersimpan'):
     T('Candidate saved-source data unavailable','Data sumber kandidat belum tersedia')}</PhaseFoot>
   </article>
  </section>
 </div>;
}
