import {makeDeskHandoff} from '@/lib/caseDesk.mjs';
import {useEffect,useMemo,useRef,useState} from 'react';
import ReputationTopicMap from './ReputationTopicMap';
import {reputationActivityEvidenceParams} from '@/lib/reputationTreemap.mjs';
import {Link,useOutletContext} from 'react-router-dom';
import {base44} from '@/api/base44Client';
import {MessageSquare,Map,Building2,ListChecks,ChevronRight,Plus,Minus,RotateCcw,Maximize,Minimize,X,Search,Sparkles,Info} from 'lucide-react';
import {useLiveSummary,summaryStatus} from '@/components/intel/CommandCentreLive';
import {shouldRefreshOnReturn} from '@/lib/liveSummaryState.mjs';
import {electoralWibBounds,electoralWibTimestamp} from '@/lib/electoralWib.mjs';
import {autoClassificationKey,topicClassificationKey} from '@/lib/bawasluTopicAutomation.mjs';
import ElectoralGeneratedPriority from '@/components/intel/ElectoralGeneratedPriority';
import RegionalProvinceCombobox from '@/components/intel/RegionalProvinceCombobox';
import {PROVINCES} from '@/components/intel/officerDecisionReferences.mjs';
import {canBrowseProvince} from '@/lib/commandCentreFramework.mjs';
import {regionalViewBox} from '@/lib/commandCentreRegional.mjs';
import {useLanguage} from '@/lib/LanguageContext';
import {TOPICS,SENTIMENTS,SENTIMENT_LABELS,SENTIMENT_COLORS,TILE_COLORS,local,topicLabel,fmt,dominant,share,classifiedSentimentCount,feedbackNarrative} from '@/lib/bawasluFeedback.mjs';

const panel='rounded-[10px] border border-slate-200 bg-white min-w-0';
const input='mt-1 block w-full rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2.5 text-[15px] font-medium text-[#202a36] focus:border-[#a52a2f] focus:outline-none';
const button='inline-flex min-h-[40px] items-center justify-center gap-2 rounded-[7px] border border-[#dfe4e8] bg-white px-3 py-2 text-sm font-semibold text-[#202a36] hover:bg-slate-50 disabled:opacity-45 disabled:cursor-not-allowed';
const primary=button+' !bg-[#a52a2f] !border-[#a52a2f] !text-white hover:!bg-[#801b24]';
const periods=[['7d','Last 7 days','7 hari terakhir'],['14d','Last 14 days','14 hari terakhir'],['30d','Last 30 days','30 hari terakhir'],['90d','Last 90 days','90 hari terakhir'],['all','All historical records','Semua catatan historis'],['custom','Custom range','Rentang khusus']];
function Heading({Icon,title,children}){return <header className="border-b border-slate-200 flex flex-wrap gap-3 items-center px-4 py-4"><span className="rounded-lg bg-[#f9e8e9] text-[#a52a2f] p-2.5"><Icon size={24}/></span><h2 className="text-xl font-semibold text-[#a52a2f] flex-1 min-w-0">{title}</h2>{children}</header>}
function Legend({language}){const T=(en,id)=>language==='id'?id:en;return <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600" title={T('Dominant saved sentiment, not risk. An uncoloured area has no displayed sentiment result.','Sentimen tersimpan dominan, bukan risiko. Area tanpa warna tidak memiliki hasil sentimen yang ditampilkan.')}>{[...SENTIMENTS,'MIXED'].map(k=><span key={k} className="inline-flex items-center gap-1.5"><span className="h-3 w-3 rounded-sm border border-black/10" style={{background:TILE_COLORS[k]}}/>{local(SENTIMENT_LABELS[k],language)}</span>)}</div>}
function Sentiment({bucket,language}){
 const T=(en,id)=>language==='id'?id:en,count=classifiedSentimentCount(bucket),mixed=dominant(bucket)==='MIXED';
 const basis=T('Distribution among records with saved positive, negative or neutral sentiment only.','Distribusi hanya pada catatan dengan sentimen positif, negatif, atau netral tersimpan.');
 return <div className="space-y-2" title={basis}>
  <span className="sr-only">{basis}</span>
  <div className="flex h-3 overflow-hidden rounded-full bg-slate-100" aria-label={T('Saved sentiment distribution','Distribusi sentimen tersimpan')}>{SENTIMENTS.map(k=><span key={k} style={{width:share(bucket,k)+'%',background:SENTIMENT_COLORS[k]}}/>)}</div>
  <div className="grid grid-cols-2 gap-x-3 gap-y-1.5">{SENTIMENTS.map(k=><div key={k} className="flex items-center justify-between gap-2 text-xs"><span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm shrink-0" style={{background:SENTIMENT_COLORS[k]}}/>{local(SENTIMENT_LABELS[k],language)}</span><strong>{count?Math.round(share(bucket,k))+'%':'—'}</strong></div>)}
   {mixed&&<div className="flex items-center gap-1 text-xs font-medium"><span className="h-2.5 w-2.5 rounded-sm shrink-0" style={{background:SENTIMENT_COLORS.MIXED}}/>{local(SENTIMENT_LABELS.MIXED,language)}</div>}
  </div>
 </div>
}
const feedbackProject=([lon,lat])=>[26+((lon-94)/48.5)*950,17+((7.4-lat)/19.5)*390];
const feedbackRing=ring=>ring.length>=3?'M'+ring.map(p=>feedbackProject(p).map(v=>v.toFixed(1)).join(',')).join('L')+'Z':'';
function feedbackFeature(f){
 const g=f.geometry,polys=g?.type==='Polygon'?[g.coordinates]:g?.type==='MultiPolygon'?g.coordinates:[];
 const points=polys.flat(2).map(feedbackProject);
 let x1=Infinity,y1=Infinity,x2=-Infinity,y2=-Infinity;
 for(const [x,y] of points){x1=Math.min(x1,x);x2=Math.max(x2,x);y1=Math.min(y1,y);y2=Math.max(y2,y)}
 return {code:String(f.properties.KODE_PROV),d:polys.map(p=>p.map(feedbackRing).join('')).join(''),center:Number.isFinite(x1)?[(x1+x2)/2,(y1+y2)/2]:[500,215]};
}

function FeedbackMap({landscape,allowed,selected,choose,language}){
 const T=(en,id)=>language==='id'?id:en,[geo,setGeo]=useState(null),[error,setError]=useState(false),[zoom,setZoom]=useState(1),[hover,setHover]=useState(''),[full,setFull]=useState(false);
 const ref=useRef(null);
 useEffect(()=>{const c=new AbortController();fetch('/maps/indonesia-provinces.geojson',{signal:c.signal,cache:'force-cache'}).then(r=>{if(!r.ok)throw Error('map');return r.json()}).then(j=>{if(c.signal.aborted)return;if(!Array.isArray(j.features)||j.features.length!==38||!PROVINCES.every(p=>j.features.some(f=>String(f.properties?.KODE_PROV)===p.code)))throw Error('boundaries');setGeo(j.features.map(feedbackFeature))}).catch(()=>{if(!c.signal.aborted)setError(true)});return()=>c.abort()},[]);
 useEffect(()=>{setZoom(1);setHover('')},[selected]);
 useEffect(()=>{const h=()=>setFull(document.fullscreenElement===ref.current);document.addEventListener('fullscreenchange',h);return()=>document.removeEventListener('fullscreenchange',h)},[]);
 const center=geo?.find(f=>f.code===selected)?.center||[500,215],active=allowed.find(p=>p.code===(hover||selected));
 const toggle=async()=>{try{if(document.fullscreenElement===ref.current)await document.exitFullscreen();else await ref.current?.requestFullscreen?.()}catch{}};
 return <div className="space-y-2"><div ref={ref} title={T('Map of explicit province-associated office references; not verified office responsibility.','Peta rujukan kantor eksplisit terkait provinsi; bukan tanggung jawab kantor terverifikasi.')} className={'relative overflow-hidden rounded-lg border-[1.5px] border-[#c1cbd4] bg-[#f3f5f6] '+(full?'h-screen':'')}>
  {geo?<svg role="group" aria-label={T('Map of explicit BAWASLU office references','Peta rujukan kantor BAWASLU eksplisit')} viewBox={regionalViewBox(zoom,center).join(' ')} className={'w-full '+(full?'h-full':'min-h-[280px] aspect-[2.1]')}>{geo.map(f=>{const p=allowed.find(p=>p.code===f.code),b=landscape?.regions?.[f.code],selectedNow=f.code===selected;return <path key={f.code} d={f.d} fill={p&&landscape?TILE_COLORS[dominant(b)]:'#e5e7eb'} stroke={selectedNow?'#a52a2f':'#fff'} strokeWidth={selectedNow?2:0.9} vectorEffect="non-scaling-stroke" tabIndex={p?0:undefined} role={p?'button':undefined} aria-label={p?p.name+' — '+(landscape?fmt(b?.records||0,language):'—'):undefined} aria-pressed={p?selectedNow:undefined} className={p?'cursor-pointer hover:stroke-[#a52a2f] focus:stroke-[#a52a2f] focus:outline-none':''} onMouseEnter={()=>p&&setHover(f.code)} onMouseLeave={()=>setHover('')} onClick={()=>p&&choose(selectedNow?'':f.code)} onKeyDown={e=>{if(p&&['Enter',' '].includes(e.key)){e.preventDefault();choose(selectedNow?'':f.code)}}}><title>{p?p.name+' · '+(landscape?fmt(b?.records||0,language):'—'):T('Outside assigned scope','Di luar cakupan penugasan')}</title></path>})}</svg>:<div className="grid min-h-[280px] place-items-center text-sm text-slate-500">{error?T('Map boundaries unavailable','Batas peta tidak tersedia'):T('Loading map…','Memuat peta…')}</div>}
   <details className="absolute left-2 top-2 z-20">
   <summary className="list-none cursor-pointer rounded-md border bg-white p-2 text-slate-500 shadow-sm" aria-label={T('Map attribution','Atribusi peta')} title={T('Map attribution','Atribusi peta')}><Info size={16}/></summary>
   <div className="mt-1 rounded-md border bg-white p-2.5 text-xs text-slate-600 shadow-md"><a className="underline" href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">{T('Simplified boundaries','Batas disederhanakan')}</a> · <a className="underline" href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a></div>
  </details>
 <div className="absolute top-2 right-2 flex flex-col rounded-md border bg-white shadow-sm">{[[Plus,()=>setZoom(z=>Math.min(4,z+0.5)),T('Zoom in','Perbesar')],[Minus,()=>setZoom(z=>Math.max(1,z-0.5)),T('Zoom out','Perkecil')],[RotateCcw,()=>setZoom(1),T('Reset zoom','Atur ulang zoom')],[full?Minimize:Maximize,toggle,T('Fullscreen','Layar penuh')]].map(([Icon,action,label])=><button key={label} type="button" aria-label={label} onClick={action} className="p-2 hover:bg-slate-100"><Icon size={16}/></button>)}</div>
  <div className="absolute bottom-2 left-2 max-w-[85%] rounded bg-white/95 px-2 py-1.5 text-xs font-semibold text-slate-700">{active?active.name+' · '+(landscape?fmt(landscape.regions?.[active.code]?.records||0,language):'—'):(T('Provinces referenced','Provinsi dirujuk')+': '+fmt(landscape?Object.keys(landscape.regions||{}).length:null,language))}</div>
 </div><Legend language={language}/></div>
}
const safeUrl=url=>{try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null}catch{return null}};
const stage=(r,T)=>r.reviewed?T('Officer reviewed','Ditinjau petugas'):r.source_stage==='AI_TOPIC_CLASSIFIED'?T('AI topic classified · unverified','Topik AI · belum diverifikasi'):r.source_stage==='AI_REVIEW_REQUIRED'?T('AI monitoring · review required','Pemantauan AI · perlu ditinjau'):T('Saved AI monitoring','Pemantauan AI tersimpan');
export default function BawasluIntelligencePage(){
 const {language}=useLanguage(),T=(en,id)=>language==='id'?id:en,{access}=useOutletContext();
 const [period,setPeriod]=useState('all'),[from,setFrom]=useState(''),[to,setTo]=useState(''),[topic,setTopic]=useState(''),[tile,setTile]=useState(''),[provinceCode,setProvinceCode]=useState(''),[mode,setMode]=useState('topic'),[reload,setReload]=useState(0);
 const [drawer,setDrawer]=useState(null),[offset,setOffset]=useState(0),[statusFilter,setStatusFilter]=useState(''),[platform,setPlatform]=useState(''),[sentiment,setSentiment]=useState(''),[searchInput,setSearchInput]=useState(''),[search,setSearch]=useState(''),[sort,setSort]=useState('new'),[chosen,setChosen]=useState({}),[copied,setCopied]=useState(false);
 const [generationBusy,setGenerationBusy]=useState(false),[generationError,setGenerationError]=useState(null);
 const [classifying,setClassifying]=useState(false),[classifyError,setClassifyError]=useState(null);
 const [pageVisible,setPageVisible]=useState(()=>document.visibilityState!=='hidden');
 const attemptedClassifications=useRef(new Set()),mounted=useRef(false);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[]);
 const dialog=useRef(null),trigger=useRef(null);
 const allowed=useMemo(()=>PROVINCES.filter(p=>canBrowseProvince(access,p.name)),[access?.geographic_scope,access?.province]);
 const province=allowed.find(p=>p.code===provinceCode),national=access?.geographic_scope==='Nationwide',scope=province?.name||(national?'Indonesia':[access?.regency_city,access?.province].filter(Boolean).join(', ')||T('Assigned scope','Cakupan penugasan')),effectiveTopic=tile||topic;
 const date=electoralWibBounds(period,from,to),params=date?{...date,bawaslu_workspace:true,...(topic?{topic}:{})}:null;
 const main=useLiveSummary(access,params,reload,{retainOnRefresh:true}),scopedNeeded=!!province||effectiveTopic!==topic,scopedParams=params?{...params,...(effectiveTopic?{topic:effectiveTopic}:{}),...(province?{region:province.name}:{})}:null;
 const scoped=useLiveSummary(access,scopedNeeded&&main.state==='ready'?scopedParams:null,main.settledReload??reload,{retainOnRefresh:true}),result=scopedNeeded?scoped:main,base=main.data?.reputation?.feedback_landscape,current=result.data?.reputation?.feedback_landscape;
 const refreshing=!!(main.refreshing||result.refreshing),initialLoading=main.state==='loading'||result.state==='loading';
 const classification=main.data?.reputation?.topic_classification;
 const classificationKey=topicClassificationKey(access,classification);
 const automaticKey=autoClassificationKey({access,classification,visible:pageVisible,
   ready:!!date&&!initialLoading&&!refreshing&&main.state==='ready',active:classifying||generationBusy,attempted:attemptedClassifications.current});
 useEffect(()=>{
  if(!classification||!['BUSY','COOLDOWN','DAILY_LIMIT'].includes(classification.status))return;
  const seconds=classification.retry_after_seconds;
  const delay=seconds?Number(seconds)*1000+1200:classification.reset_at?new Date(classification.reset_at).getTime()-Date.now()+1200:0;
  if(!Number.isFinite(delay)||delay<1||delay>86400000)return;
  const timer=setTimeout(()=>{if(document.visibilityState!=='hidden')setReload(r=>r+1)},delay);
  return()=>clearTimeout(timer);
 },[classification?.status,classification?.retry_after_seconds,classification?.reset_at,main.settledReload]);
 // Start only from a settled, foreground authorized read. Each signature
 // is attempted at most once per mounted view; a completed batch changes
 // the pending-set signature and naturally advances to the next batch.
 // Do not abort an already accepted server request on navigation; no new
 // batches start while this view is hidden or unmounted.
 useEffect(()=>{
  if(!automaticKey||attemptedClassifications.current.has(automaticKey)||document.visibilityState==='hidden')return;
  attemptedClassifications.current.add(automaticKey);
  setClassifying(true);setClassifyError(null);
  (async()=>{
   try{
    await base44.inboxHumanReview.classifyBawasluTopics({...date,signature:classification.signature});
   }catch{
    if(mounted.current)setClassifyError(automaticKey);
   }finally{
    if(mounted.current){setReload(r=>r+1);setClassifying(false)}
   }
  })();
 },[automaticKey]);
 const ai=result.data?.reputation?.ai_briefing,generated=ai?.status==='CURRENT'?ai.result:null,lang=language==='id'?'id':'en';
 const scopeKey=JSON.stringify([access?.id,scopedParams]);
 const generationStatus=({
  CURRENT:'',READY:T('Ready to generate bilingual intelligence.','Siap menghasilkan intelijen dwibahasa.'),
  UPDATED_DATA:T('New or revised eligible information is available.','Informasi baru atau hasil revisi tersedia.'),
  AWAITING_CLASSIFICATION:T('Waiting for topic classification to finish.','Menunggu klasifikasi topik selesai.'),
  NO_DATA:T('No eligible intelligence to generate.','Tidak ada intelijen yang memenuhi syarat.'),
  BUSY:T('Another generation is running.','Generasi lain sedang berlangsung.'),
  COOLDOWN:T('Retry available after a short cooldown.','Percobaan ulang tersedia setelah jeda.'),
  DAILY_LIMIT:T('Daily generation limit reached. Resets at 07:00 WIB.','Batas harian tercapai. Diatur ulang pukul 07.00 WIB.'),
  CACHE_UNAVAILABLE:T('AI briefing cache unavailable; contact administrator.','Cache ringkasan AI tidak tersedia; hubungi administrator.'),
  DISABLED:T('AI generation is not configured.','Generasi AI belum dikonfigurasi.')
 })[ai?.status]??T('Waiting for authorized data.','Menunggu data yang diizinkan.');
 const generationPermissionNote=ai?.enabled&&!ai?.can_generate&&ai?.status!=='CURRENT'?T('National administrator generation only','Generasi khusus administrator nasional'):'';
 const canGenerate=!!ai?.can_generate&&ai.enabled&&['READY','UPDATED_DATA'].includes(ai.status)&&!generationBusy&&!classifying&&!refreshing&&!initialLoading&&result.state==='ready';
 const generate=async()=>{
  if(!canGenerate)return;
  setGenerationBusy(true);setGenerationError(null);
  try{await base44.inboxHumanReview.generateBawasluBriefing({date_from:scopedParams.date_from||null,date_to:scopedParams.date_to||null,topic:scopedParams.topic||'',region:scopedParams.region||'',signature:ai.signature})}
  catch(error){if(mounted.current)setGenerationError({key:scopeKey,status:error?.status,code:error?.data?.detail?.code})}
  finally{if(mounted.current){setGenerationBusy(false);setReload(r=>r+1)}}
 };
 useEffect(()=>{
  if(!['BUSY','COOLDOWN'].includes(ai?.status)||generationBusy||refreshing)return;
  const seconds=Math.min(ai.status==='BUSY'?30:120,Math.max(1,Number(ai.retry_after_seconds)||60));
  const timer=setTimeout(()=>{if(document.visibilityState!=='hidden')setReload(r=>r+1)},(seconds+1)*1000);
  return()=>clearTimeout(timer);
 },[scopeKey,ai?.status,ai?.retry_after_seconds,generationBusy,refreshing,reload]);
 const status=initialLoading?T('Loading…','Memuat…'):summaryStatus(result,T);
 const activityCaseParams=drawer?.caseKey?reputationActivityEvidenceParams(scopedParams,drawer.topic,drawer.bucket,drawer.activitySentiment,drawer.caseKey):null;
 const detailParams=drawer&&!drawer.card&&scopedParams?{...scopedParams,...activityCaseParams,detail_view:'reputation',detail_kind:drawer.caseKey?'case':'all',detail_offset:offset,...(drawer.topic?{topic:drawer.topic}:{}),...(drawer.sub?{feedback_subtopic:drawer.sub}:{}),...(drawer.office?{feedback_office:drawer.office}:{}),...(statusFilter?{feedback_status:statusFilter}:{}),...(platform?{feedback_platform:platform}:{}),...(sentiment?{feedback_sentiment:sentiment}:{}),...(search?{feedback_search:search}:{}),feedback_sort:drawer.caseKey?'engagement':sort}:null;
 const detail=useLiveSummary(access,result.state==='ready'?detailParams:null,result.settledReload??reload,{retainOnRefresh:true});
 const exactDrawer=drawer?.card&&drawer.signature===ai?.signature&&generated;
 const exactRows=exactDrawer?drawer.card.evidence_ids.map(k=>generated.evidence[k]).filter(Boolean).filter(r=>(!statusFilter||(statusFilter==='reviewed')===!!r.reviewed)&&(!platform||platform.toLowerCase()===r.platform?.toLowerCase())&&(!sentiment||sentiment===r.sentiment)&&(!search||[r.excerpt,r.campaign_name,r.result_id,r.platform].join(' ').toLowerCase().includes(search.toLowerCase()))).sort((a,b)=>(sort==='new'?-1:1)*String(a.published_at||'').localeCompare(String(b.published_at||''))):[];
 const evidence=drawer?.card?(exactDrawer?{total:exactRows.length,items:exactRows.slice(offset,offset+10),has_more:offset+10<exactRows.length}:null):detail.data?.evidence;
 useEffect(()=>{if(drawer?.card&&result.state==='ready'&&(!generated||drawer.signature!==ai?.signature)){setDrawer(null);setChosen({})}},[drawer,generated,ai?.signature,result.state]);
 const overview=generated?[generated.output.overview.paragraph1[lang],generated.output.overview.paragraph2[lang]]:feedbackNarrative(current,language,scope),offices=Object.values(current?.offices||{}).sort((a,b)=>b.records-a.records||a.label.localeCompare(b.label));
 const canDraft=!!access?.permissions?.add_intelligence;
 const close=()=>{setDrawer(null);requestAnimationFrame(()=>trigger.current?.focus?.())};
 useEffect(()=>{if(drawer&&!dialog.current?.open)dialog.current?.showModal();else if(!drawer&&dialog.current?.open)dialog.current.close()},[drawer]);
 const mainState=useRef(null);mainState.current={loading:initialLoading,refreshing,generationBusy,error:main.state==='error'||result.state==='error'};
 const hiddenAtRef=useRef(document.visibilityState==='hidden'?Date.now():null);
 useEffect(()=>{
  const visible=()=>{
   const isVisible=document.visibilityState!=='hidden';
   setPageVisible(isVisible);
   if(!isVisible){hiddenAtRef.current=Date.now();return;}
   const hiddenAt=hiddenAtRef.current;hiddenAtRef.current=null;
   if(!mainState.current.generationBusy&&shouldRefreshOnReturn({...mainState.current,hiddenAt,now:Date.now()}))setReload(r=>r+1);
  };
  document.addEventListener('visibilitychange',visible);
  return()=>document.removeEventListener('visibilitychange',visible);
 },[]);
 useEffect(()=>{if(main.state==='error'||result.state==='error'){setDrawer(null);setChosen({});setCopied(false)}},[main.state,result.state]);
 const chooseProvince=code=>{if(!code||allowed.some(p=>p.code===code)){setProvinceCode(code);setDrawer(null)}};
 const resetSelection=()=>{setTile('');setProvinceCode('');setDrawer(null)};
 const reset=()=>{setPeriod('all');setFrom('');setTo('');setTopic('');resetSelection()};
 const open=(options={},returnFocus)=>{trigger.current=returnFocus||document.activeElement;setOffset(0);setStatusFilter('');setPlatform('');setSentiment('');setSearchInput('');setSearch('');setSort('new');setChosen({});setCopied(false);setDrawer(options)};
 const change=(setter,value)=>{setter(value);setOffset(0)};
 const displayTopic=drawer?.topic||effectiveTopic,guide=TOPICS[displayTopic]||TOPICS.unclassified,selectedRecords=Object.values(chosen);
 const deskDraft=exactDrawer&&drawer?.draft?makeDeskHandoff({domain:'reputation',accessId:access?.id,card:drawer.card,index:generated.output.priorities.indexOf(drawer.card),signature:ai.signature,selection:scopedParams,rows:selectedRecords,language}):null;
 const draft=drawer?.draft&&selectedRecords.length?[T('Follow-up draft — not assigned','Draf tindak lanjut — belum ditugaskan'),scope,drawer?.card?drawer.card.title[lang]:topicLabel(displayTopic||'unclassified',language,drawer.sub),drawer?.card?drawer.card.actions?.map((a,i)=>(i+1)+'. '+a[lang]).join('\n'):local(guide.action,language),...(drawer?.card?[]:[T('Suggested unit: ','Unit yang disarankan: ')+local(guide.unit,language)]),T('Evidence references:','Rujukan bukti:'),...selectedRecords.map(r=>r.campaign_name+' / #'+r.result_id+' ('+r.platform+')'+(safeUrl(r.source_url)?' · '+safeUrl(r.source_url):''))].join('\n'): '';
 const choices=allowed.map(p=>({value:p.code,label:p.name,search:[p.code,p.en].join(' ')}));
 const totals=current?.totals,stats=[[MessageSquare,T('Public conversations','Percakapan publik'),totals?.records],[Map,T('Provinces referenced','Provinsi dirujuk'),current?Object.keys(current.regions||{}).length:null],[Building2,T('Office references','Rujukan kantor'),current?Object.keys(current.offices||{}).length:null]];
 const selectFilter=(label,value,setter,options)=><label className="block text-xs font-semibold text-slate-700">{label}<select value={value} onChange={e=>change(setter,e.target.value)} className={input}>{options.map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>;
 return <main data-testid="bawaslu-intelligence-live" data-i18n-exempt="true" className="mx-auto max-w-[1480px] space-y-4 text-[#202a36]">
  <header className="rounded-2xl bg-gradient-to-r from-[#801b24] to-[#a52a2f] text-white px-6 py-5 md:px-8"><h1 className="text-2xl md:text-3xl font-bold">{T('BAWASLU Intelligence','Intelijen BAWASLU')}</h1><p className="mt-2 text-sm text-[#f9e9e6]">{T('Monitor public feedback about BAWASLU to identify institutional service and communication priorities and support evidence-based follow-up.','Pantau masukan publik tentang BAWASLU untuk mengidentifikasi prioritas layanan dan komunikasi institusi serta mendukung tindak lanjut berbasis bukti.')}</p></header>
  <section className={panel+' p-4'} aria-label={T('Intelligence filters','Filter intelijen')}><div className="grid items-end gap-3 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
   <label className="text-base font-semibold text-slate-700"><span className="flex flex-wrap justify-between gap-x-2">{T('Reporting period','Periode pelaporan')}<span className="text-xs font-normal text-slate-500">{T('Publication date (WIB)','Tanggal publikasi (WIB)')}</span></span><select className={input} value={period} onChange={e=>{setPeriod(e.target.value);resetSelection()}}>{periods.map(([v,en,id])=><option key={v} value={v}>{T(en,id)}</option>)}</select></label>
   <label className="text-base font-semibold text-slate-700">{T('Institutional topic','Topik institusional')}<select className={input} value={topic} onChange={e=>{setTopic(e.target.value);resetSelection()}}><option value="">{T('All institutional topics','Semua topik institusional')}</option>{Object.keys(TOPICS).map(k=><option key={k} value={k}>{topicLabel(k,language)}</option>)}</select></label>
   <button type="button" className={button+' !bg-[#e9edf1] !border-[#cbd5e1]'} onClick={reset}>{T('Reset filters','Atur ulang filter')}</button>
   {period==='custom'&&<><label className="text-base font-semibold">{T('From','Dari')}<input type="date" className={input} value={from} max={to||undefined} onChange={e=>{setFrom(e.target.value);resetSelection()}}/></label><label className="text-base font-semibold">{T('To','Sampai')}<input type="date" className={input} value={to} min={from||undefined} onChange={e=>{setTo(e.target.value);resetSelection()}}/></label></>}
  </div></section>
  {(main.state==='error'||result.state==='error')&&<div role="alert" className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950 flex flex-wrap gap-3 items-center"><span className="flex-1">{summaryStatus(main.state==='error'?main:result,T)}</span><button type="button" className={button} onClick={()=>setReload(n=>n+1)}>{T('Try again','Coba lagi')}</button></div>}
  <section className={panel}><Heading Icon={MessageSquare} title={T('Public Feedback Landscape','Lanskap Masukan Publik')}>
   <div className="w-full sm:w-[300px]"><RegionalProvinceCombobox large testId="bawaslu-province" value={province?.code||''} options={choices} onChange={code=>{chooseProvince(code);if(code)setMode('region')}} disabled={!allowed.length} language={language} label={T('Country / province','Negara / provinsi')} placeholder={national?T('All Indonesia','Seluruh Indonesia'):scope}/></div></Heading>
   {classifyError&&classifyError===classificationKey&&classification?.pending_records>0&&!classifying&&<p role="alert" className="mx-4 mt-2 text-sm text-amber-800">{T('Automatic classification could not finish. Reopen this view after availability is restored; completed records remain cached.','Klasifikasi otomatis belum selesai. Buka kembali tampilan ini setelah layanan tersedia; catatan yang telah selesai tetap tersimpan.')}</p>}
   <div className={"p-3 md:p-4 grid gap-4 items-start "+(mode==="topic"?"grid-cols-1":"xl:grid-cols-[minmax(0,1.6fr)_minmax(285px,1fr)]")} data-landscape-layout={mode==="topic"?"full-width":"regional"}>
    <div className="space-y-3 min-w-0"><div className="grid grid-cols-1 sm:grid-cols-3 gap-2">{stats.map(([Icon,l,v])=><article key={l} className={panel+' p-3 md:p-4'}><Icon size={24} className="text-[#a52a2f]"/><p className="text-3xl md:text-[34px] font-semibold tabular-nums leading-tight mt-2">{fmt(v,language)}</p><p className="mt-1 text-sm font-semibold text-slate-600">{l}</p></article>)}</div>
     <div className={panel+' p-3 space-y-3'}><div className="flex items-center flex-wrap gap-2"><div className="inline-flex rounded-lg border bg-slate-100 p-1 gap-1">{[['topic',T('Topic landscape','Lanskap topik')],['region',T('Regional map','Peta wilayah')]].map(([m,label])=><button key={m} type="button" aria-pressed={mode===m} onClick={()=>{setMode(m);if(m==='topic')chooseProvince('');else setTile('')}} className={'rounded-md px-3 py-2 text-sm font-semibold '+(mode===m?'bg-white text-[#a52a2f] shadow-sm':'text-slate-600')}>{label}</button>)}</div>{mode==='topic'&&effectiveTopic&&<button type="button" className={button+' ml-auto'} onClick={()=>{setTopic('');setTile('');setDrawer(null)}}>{T('Clear topic selection','Hapus pilihan topik')}</button>}</div>
      {mode==='topic'?<ReputationTopicMap landscape={base} selected={tile||topic} choose={key=>{if(topic){setTopic(key);setTile('')}else setTile(key);setDrawer(null)}} language={language} access={access} scopeParams={scopedParams} reload={result.settledReload??reload} onEvidence={(row,topic,bucket,sentiment,returnFocus)=>open({caseKey:row.campaign_id+':'+row.result_id,topic,bucket,activitySentiment:sentiment},returnFocus)}/>:<FeedbackMap landscape={base} allowed={allowed} selected={province?.code||''} choose={chooseProvince} language={language}/>}
     </div>
    </div>
    <aside className={panel+' p-4 space-y-4 rep-intelligence-overview'}><h3 className="font-bold text-[22px] leading-snug break-words border-b-[1.5px] border-[#c1cbd4] pb-3">{T('Intelligence Overview','Ringkasan Intelijen')} - {scope}</h3>
     <div className="rep-overview-grid"><div className="rep-overview-prose space-y-3">{effectiveTopic&&<p className="text-sm font-semibold text-[#a52a2f]">{topicLabel(effectiveTopic,language)}</p>}{!generated&&<p className="text-xs font-medium text-slate-500">{T('Saved-data rule-based preview (not AI-generated)','Pratinjau berbasis aturan dari data tersimpan (bukan hasil AI)')}</p>}
     {overview.length?overview.map((p,i)=><p key={i} className="text-sm leading-relaxed text-left text-slate-800 break-words" data-testid="bawaslu-overview-paragraph">{p}</p>):<p className="text-sm text-slate-500">{current?T('No eligible institutional feedback matches this selection.','Tidak ada masukan institusional yang memenuhi syarat untuk pilihan ini.'):status}</p>}
     {generated&&electoralWibTimestamp(generated.generated_at)&&<p className="text-xs text-slate-500" data-testid="bawaslu-generated-time" title={T('Evidence sampled: ','Sampel bukti: ')+fmt(generated.sampled_records,language)+'/'+fmt(generated.total_records,language)}>{electoralWibTimestamp(generated.generated_at)}</p>}
     </div>
     <div className="rep-overview-controls space-y-3">
     <div className="rounded-lg border-[1.5px] border-[#c1cbd4] p-3 space-y-3"><h3 className="text-base font-bold">{T('Public sentiment','Sentimen publik')}</h3><Sentiment bucket={totals} language={language}/></div>
     {generated&&<button type="button" className={button+' w-full'} onClick={()=>open({card:{...generated.output.overview,title:{en:'Overview evidence',id:'Bukti ringkasan'}},signature:ai.signature})}>{T('View Evidence','Lihat Bukti')}<ChevronRight size={16}/></button>}
     <div className="space-y-2"><button type="button" onClick={generate} disabled={!canGenerate} data-testid="bawaslu-generate" className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-[#801b24] px-3 py-2.5 text-sm font-semibold text-white disabled:bg-slate-200 disabled:text-slate-500 disabled:cursor-not-allowed"><Sparkles size={16}/>{generationBusy?T('Generating intelligence…','Menghasilkan intelijen…'):['CURRENT','UPDATED_DATA'].includes(ai?.status)?T('Update Intelligence','Perbarui Intelijen'):T('Generate Intelligence','Hasilkan Intelijen')}</button>{(generationBusy||refreshing||generationStatus||generationPermissionNote)&&<p role="status" className="text-xs text-slate-500">{[generationBusy?T('Generating English and Indonesian together.','Menghasilkan bahasa Inggris dan Indonesia bersamaan.'):refreshing?T('Checking for updates…','Memeriksa pembaruan…'):generationStatus,generationPermissionNote].filter(Boolean).join(' · ')}</p>}{generationError?.key===scopeKey&&ai?.status!=='CURRENT'&&<p role="alert" className="text-sm text-amber-800">{generationError.status===409?T('Evidence changed; check the refreshed selection.','Bukti berubah; periksa pilihan terbaru.'):T('Generation did not finish.','Generasi tidak selesai.')+(generationError.code?' ('+generationError.code+')':'')}</p>}</div>
     </div></div>
     {mode==='region'&&current&&<div className="rounded-lg border-[1.5px] border-[#c1cbd4] p-3 space-y-2"><h4 className="font-semibold">{T('Referenced BAWASLU offices','Kantor BAWASLU yang dirujuk')}</h4>{offices.slice(0,province?12:5).map(o=><button key={o.id} type="button" onClick={()=>open({office:o.id,officeLabel:o.label})} className="w-full flex items-center gap-2 justify-between border-b-[1.5px] border-[#c1cbd4] last:border-0 pb-2 text-left text-sm hover:text-[#a52a2f]"><span>{o.label}</span><span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full" style={{background:SENTIMENT_COLORS[dominant(o)]}}/>{fmt(o.records,language)}<ChevronRight size={14}/></span></button>)}{!offices.length&&<p className="text-xs text-slate-500">{T('No explicit office name identified.','Tidak ada nama kantor eksplisit yang teridentifikasi.')}</p>}{offices.length>(province?12:5)&&<p className="text-xs text-slate-500">{T('Additional office references are available in related source evidence.','Rujukan kantor lainnya tersedia dalam bukti sumber terkait.')}</p>}{!province&&current.unattributed?.records>0&&<button type="button" className="text-sm text-[#a52a2f] font-semibold hover:underline" onClick={()=>open({office:'unassigned',officeLabel:T('Unattributed feedback','Masukan tanpa atribusi kantor')})}>{fmt(current.unattributed.records,language)} {T('records without identified office','catatan tanpa kantor teridentifikasi')}</button>}</div>}
    </aside>
   </div>
  </section>
  <section className={panel}><Heading Icon={ListChecks} title={T('Priority intelligence & actions','Intelijen prioritas dan tindakan')}><button type="button" className={button} disabled={!current} onClick={()=>open({})}>{T('Explore all records','Jelajahi semua catatan')}<ChevronRight size={16}/></button></Heading><div className="p-4 space-y-3">
    <ElectoralGeneratedPriority perspective="reputation" landscape={current} canPrepareAssignment={canDraft} generated={generated} language={language} status={generationBusy?T('Generating intelligence…','Menghasilkan intelijen…'):generationStatus} onEvidence={card=>open({card,signature:ai.signature})} onRelated={card=>open({card,signature:ai.signature,draft:canDraft})}/>
    <p className="text-xs text-slate-500">{T('Priority entries describe institutional feedback and suggested follow-up, not verified findings or automatic assignments.','Entri prioritas menggambarkan masukan institusional dan saran tindak lanjut, bukan temuan terverifikasi atau penugasan otomatis.')}</p>
  </div></section>
  <dialog ref={dialog} aria-labelledby="feedback-drawer-title" onCancel={e=>{e.preventDefault();close()}} className="fixed inset-y-0 right-0 left-auto m-0 h-[100dvh] max-h-none w-full max-w-xl border-0 p-0 bg-white shadow-xl backdrop:bg-black/35"><div className="flex h-full flex-col"><header className="shrink-0 border-b border-slate-200 p-5 flex items-center justify-between gap-3"><div><p className="text-xs font-semibold text-[#a52a2f]">{scope}{drawer?.officeLabel?' · '+drawer.officeLabel:''}</p><h2 id="feedback-drawer-title" className="text-xl font-semibold">{drawer?.card?drawer.card.title[lang]:drawer?.draft?T('Prepare follow-up','Siapkan tindak lanjut'):T('Related source evidence','Bukti sumber terkait')}</h2>{displayTopic&&<p className="mt-1 text-sm">{topicLabel(displayTopic,language,drawer?.sub)}</p>}</div><button type="button" className={button} aria-label={T('Close','Tutup')} onClick={close}><X size={20}/></button></header>
    <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3">
     {!drawer?.caseKey&&<><form className="flex gap-2" onSubmit={e=>{e.preventDefault();change(setSearch,searchInput.trim())}}><input aria-label={T('Search evidence','Cari bukti')} className={input+' !mt-0'} value={searchInput} maxLength={120} onChange={e=>setSearchInput(e.target.value)} placeholder={T('Search source text or campaign','Cari teks sumber atau kampanye')}/><button type="submit" className={button} aria-label={T('Search','Cari')}><Search size={17}/></button></form>
     <div className="grid grid-cols-2 gap-2">{selectFilter(T('Source status','Status sumber'),statusFilter,setStatusFilter,[['',T('All eligible','Semua yang memenuhi syarat')],['monitoring',T('Saved AI monitoring','Pemantauan AI tersimpan')],['reviewed',T('Officer reviewed','Ditinjau petugas')]])}{selectFilter(T('Platform','Platform'),platform,setPlatform,[['',T('All platforms','Semua platform')],...['Facebook','Instagram','TikTok','YouTube','X','Threads','News','Reddit','LinkedIn','Telegram','Unknown'].map(p=>[p,p])])}{selectFilter(T('Sentiment','Sentimen'),sentiment,setSentiment,[['',T('All sentiments','Semua sentimen')],...SENTIMENTS.map(k=>[k,local(SENTIMENT_LABELS[k],language)])])}{selectFilter(T('Publication order','Urutan publikasi'),sort,setSort,[['new',T('Newest first','Terbaru dahulu')],['old',T('Oldest first','Terlama dahulu')]])}</div> </>}
     {drawer?.draft&&<div className="rounded-lg border border-[#dfb5b8] bg-[#fbf3f3] p-3 space-y-2"><p className="text-sm font-semibold">{T('Select evidence to prepare an assignment draft.','Pilih bukti untuk menyiapkan draf penugasan.')}</p><p className="text-xs">{T('Choose reviewed evidence, then continue to Case Management.','Pilih bukti yang telah ditinjau, lalu lanjutkan ke Manajemen Kasus.')}</p><p className="text-sm">{selectedRecords.length} {T('selected','dipilih')}</p>{deskDraft&&<Link to="/case-management" state={{caseDeskDraft:deskDraft}} className="inline-flex rounded-md bg-[#801b24] px-3 py-2 text-sm font-semibold text-white">{T('Continue to Prepare Assignment','Lanjutkan ke Siapkan Penugasan')}</Link>}{draft&&!drawer.card&&<><textarea readOnly value={draft} className={input+' min-h-[130px] !text-sm'}/><button type="button" className={button} onClick={async()=>{try{await navigator.clipboard.writeText(draft);setCopied(true)}catch{setCopied(false)}}}>{copied?T('Copied','Disalin'):T('Copy draft','Salin draf')}</button></>}</div>}
     {evidence?<><p className="text-sm font-semibold">{fmt(evidence.total,language)} {T('matching records','catatan cocok')}</p>{evidence.items.map(r=>{const key=r.campaign_id+':'+r.result_id;return <article key={key} className="rounded-lg border border-slate-200 p-3 space-y-2"><div className="flex flex-wrap justify-between gap-2"><span className="text-xs font-semibold text-[#a52a2f]">{stage(r,T)}</span>{SENTIMENTS.includes(r.sentiment)&&<span className="text-xs font-semibold flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-full" style={{background:SENTIMENT_COLORS[r.sentiment]}}/>{local(SENTIMENT_LABELS[r.sentiment],language)}</span>}</div><p className="text-sm font-semibold">{r.campaign_name} · {r.platform} · #{r.result_id}</p><p className="text-xs text-slate-500">{electoralWibTimestamp(r.published_at)||T('Publication date unavailable','Tanggal publikasi tidak tersedia')}</p>{Number.isFinite(r.engagement)&&<p className="text-xs font-semibold text-slate-600">{fmt(r.engagement,language)} {T('recorded engagement','interaksi tercatat')}</p>}<p className="text-sm break-words">{r.excerpt||T('No saved source excerpt','Tidak ada kutipan sumber tersimpan')}</p><p className="text-xs">{T('Institutional topics:','Topik institusional:')} {Object.entries(r.institutional_topics||{}).map(([k,subs])=>topicLabel(k,language)+(k!=='pending'&&k!=='unclassified'&&subs?.[0]&&subs[0]!=='unspecified'?' · '+topicLabel(k,language,subs[0]):'')).join(' · ')}</p>{r.classification_status==='AI_CLASSIFIED'&&r.classification_quote&&<p className="text-xs text-slate-600">{T('AI topic evidence:','Bukti topik AI:')} “{r.classification_quote}”</p>}{r.office_references?.length>0&&<p className="text-xs">{T('Explicit office references:','Rujukan kantor eksplisit:')} {r.office_references.map(o=>o.label).join(' · ')}</p>}{SENTIMENTS.includes(r.sentiment)&&r.sentiment_basis&&<p className="text-xs text-slate-500">{T('Sentiment basis:','Dasar sentimen:')} {r.sentiment_basis.replaceAll('_',' ')}</p>}{r.officer_review?.relevance_rationale&&<p className="text-xs">{T('Officer rationale:','Alasan petugas:')} {r.officer_review.relevance_rationale}</p>}<div className="flex flex-wrap gap-3">{safeUrl(r.source_url)&&<a className="text-sm font-semibold text-[#a52a2f] hover:underline" href={safeUrl(r.source_url)} target="_blank" rel="noopener noreferrer">{T('Open original source','Buka sumber asli')}</a>}{access?.permissions?.view_intelligence&&<Link className="text-sm font-semibold hover:underline" to={'/inbox?gate1=1&campaign_id='+encodeURIComponent(r.campaign_id)+'&result_id='+encodeURIComponent(r.result_id)}>{T('Open Human Review','Buka Tinjauan Petugas')}</Link>}</div>{drawer?.draft&&r.source_stage==='OFFICER_REVIEWED'&&!!r.officer_review&&!r.missing_fields?.length&&<label className="flex gap-2 items-center text-sm"><input type="checkbox" checked={!!chosen[key]} onChange={ev=>{setCopied(false);setChosen(prev=>{const next={...prev};if(ev.target.checked)next[key]=r;else delete next[key];return next})}}/>{T('Include this evidence','Sertakan bukti ini')}</label>}{drawer?.draft&&!(r.source_stage==='OFFICER_REVIEWED'&&!!r.officer_review&&!r.missing_fields?.length)&&<p className="text-xs font-medium text-amber-800">{T('Human Review required before case preparation.','Wajib ditinjau petugas sebelum persiapan kasus.')}</p>}</article>})}{!evidence.items.length&&<p className="text-sm text-slate-500">{T('No records match the selection.','Tidak ada catatan yang cocok.')}</p>}{!drawer?.caseKey&&<div className="flex justify-between"><button type="button" className={button} disabled={!offset} onClick={()=>setOffset(o=>Math.max(0,o-10))}>{T('Previous','Sebelumnya')}</button><button type="button" className={button} disabled={!evidence.has_more} onClick={()=>setOffset(o=>o+10)}>{T('Next','Berikutnya')}</button></div>}</>:<div role="status" className="text-sm text-slate-500">{summaryStatus(detail,T)} {detail.state==='error'&&<button type="button" className={button} onClick={()=>setReload(r=>r+1)}>{T('Try again','Coba lagi')}</button>}</div>}
    </div><footer className="shrink-0 border-t border-slate-200 p-4"><button type="button" className={button+' w-full'} onClick={close}>{T('Return to BAWASLU Intelligence','Kembali ke Intelijen BAWASLU')}</button></footer></div></dialog>
 </main>
}