import {useEffect,useMemo,useRef,useState} from 'react';
import {ExternalLink,Smile,Meh,Frown,CircleHelp} from 'lucide-react';
import {base44} from '@/api/base44Client';
import SentimentCorrection from './SentimentCorrection';
import ProjectDocumentAssessment from './ProjectDocumentAssessment';
import WatchlistPlatformBadge from './WatchlistPlatformBadge';
import PostDetailsDrawer from './PostDetailsDrawer';
import PostEvidenceDetails from './PostEvidenceDetails';
import {compileBooleanPostSearch} from '@/lib/booleanPostSearch.mjs';
import {useLanguage} from '@/lib/LanguageContext';
import {correctedSentimentPost,overlaySentimentCorrections,sentimentCorrectionKey} from '@/lib/sentimentFeedState';
const MAX_SELECTION=10;
const platformName=v=>({tiktok:'TikTok',instagram:'Instagram',youtube:'YouTube',facebook:'Facebook',threads:'Threads',twitter:'X',x:'X',reddit:'Reddit',linkedin:'LinkedIn',online_news:'Online News'}[String(v||'').toLowerCase()]||String(v||'Unknown source'));
function Post({post,campaignId,onCorrected,isEnglish,layout='list',onAnalyze,selectable,selected,onToggleSelect}){
 const [imageError,setImageError]=useState(false),[expanded,setExpanded]=useState(false);
 const [reason,setReason]=useState(null),[reasonBusy,setReasonBusy]=useState(false),[reasonError,setReasonError]=useState('');
 const currentRelevance=post.central_relevance;
 const relevanceNames={RELEVANT:isEnglish?'Relevant':'Relevan',IRRELEVANT:isEnglish?'Irrelevant':'Tidak relevan',UNDETERMINED:isEnglish?'Undetermined':'Belum pasti',UNASSESSED:isEnglish?'Unassessed':'Belum dinilai'};
 async function readReason(){
  setReasonBusy(true);setReasonError('');
  try{const r=(await base44.functions.invoke('socialListening',{action:'campaignCentralAssessmentReadiness',id:campaignId,data:{saved_advisory:true,result_ids:[String(post.id)]}})).data;
   const item=r?.items?.[0];
   if(String(item?.result_id)!==String(post.id)||!item.available)throw Error(isEnglish?'Current assessment no longer available. Refresh the list.':'Penilaian terkini tidak tersedia. Muat ulang daftar.');
   setReason(item.assessment);
  }catch(e){setReasonError(e?.response?.data?.detail||e.message)}finally{setReasonBusy(false)}
 }
 const state=String(currentRelevance?.state||'');
 const label=state==='COMPATIBLE_SAVED_ASSESSMENT'?
  (currentRelevance?.label==='IRRELEVANT'?'Irrelevant':currentRelevance?.label==='UNDETERMINED'?'Unresolved':'Assessed'):
  (!state||state==='NOT_ASSESSED'?'Unassessed':'Needs recheck');
 const url=/^https:\/\//i.test(post.canonical_url||'')?post.canonical_url:'';
 const sentiment=String(post.sentiment||'').toLowerCase();
 const [Icon,color,name]=sentiment==='positive'?[Smile,'text-green-700',isEnglish?'Positive':'Positif']:
  sentiment==='neutral'?[Meh,'text-amber-600',isEnglish?'Neutral':'Netral']:
  sentiment==='negative'?[Frown,'text-red-700',isEnglish?'Negative':'Negatif']:
  [CircleHelp,'text-slate-400',isEnglish?'Unclassified':'Belum diklasifikasikan'];
 return <article aria-label={(isEnglish?'Source post ':'Unggahan sumber ')+post.id} className={'v18-collected-post v18-prototype-post '+(layout==='gallery'?'v18-collected-post-gallery':'v18-collected-post-list')+(!post.thumbnail_url||imageError?' v18-text-only-post':'')}>
  <div className="v18-collected-media">{post.thumbnail_url&&!imageError?
   <><img src={post.thumbnail_url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={()=>setImageError(true)}/><span className="v18-media-label">{String(post.content_type||'').toLowerCase().includes('video')?'Video preview':'Source image'}</span></>:
   <div className="v18-collected-no-media"><WatchlistPlatformBadge platform={post.platform}/><span>{isEnglish?'Text-only source':'Sumber tanpa gambar'}</span></div>}
  </div>
  <div className="v18-prototype-post-content">
   <div className="v18-collected-publisher"><WatchlistPlatformBadge platform={post.platform}/><div className="min-w-0"><strong>{post.author_display||(isEnglish?'Source author unavailable':'Nama akun tidak tersedia')}</strong><span>{platformName(post.platform)} · {post.published_at?String(post.published_at).replace('T',' · ').slice(0,19):(isEnglish?'Undated':'Tanpa tanggal')}</span></div></div>
   <p data-i18n-exempt className="v18-collected-text">{post.text_content||(isEnglish?'No source text available':'Teks sumber tidak tersedia')}</p>
   <p className="v18-post-evidence-meta">{currentRelevance?.state==='COMPATIBLE_SAVED_ASSESSMENT'?(isEnglish?'AI relevance: ':'Relevansi AI: ')+(relevanceNames[currentRelevance.label]||currentRelevance.label):isEnglish?'Assessment not current':'Penilaian belum terkini'} <span aria-hidden="true">·</span> {isEnglish?'Saved post':'Unggahan tersimpan'} #{post.id}</p>
  </div>
  <div className="v18-collected-post-actions">
   {selectable&&<label className="v18-post-select"><input type="checkbox" checked={selected} onChange={()=>onToggleSelect(post)} aria-label={(isEnglish?'Select post ':'Pilih unggahan ')+post.id+(isEnglish?' for AI assessment':' untuk penilaian AI')}/><span>{isEnglish?'Select':'Pilih'}</span></label>}
   <span className={'v18-post-status v18-post-status-'+label.toLowerCase().replace(/\s+/g,'-')}>{label}</span>
   {onAnalyze&&state!=='COMPATIBLE_SAVED_ASSESSMENT'&&<button type="button" className="v18-post-analyze" onClick={()=>onAnalyze(post)}>{isEnglish?'Analyze with AI':'Analisis dengan AI'}</button>}
   <button type="button" className="v18-post-view-details" aria-haspopup="dialog" onClick={()=>setExpanded(true)}><span aria-hidden="true">›</span>{isEnglish?'View details':'Lihat rincian'}</button>
  </div>
  <PostDetailsDrawer open={expanded} onClose={()=>setExpanded(false)} title={isEnglish?'Post details':'Rincian unggahan'} subtitle={isEnglish?'Original evidence & AI assessment':'Bukti asli dan penilaian AI'}>
   <div className="v18-post-drawer-source"><WatchlistPlatformBadge platform={post.platform}/><div><strong>{post.author_display||(isEnglish?'Source author unavailable':'Nama akun tidak tersedia')}</strong><p>{platformName(post.platform)} · {post.published_at||'Publication date unavailable'}</p></div></div>
   <p className="v18-post-drawer-full-text">{post.text_content||(isEnglish?'No source text available':'Teks sumber tidak tersedia')}</p>
   {post.thumbnail_url&&!imageError&&<figure className="v18-post-drawer-media"><img src={post.thumbnail_url} alt="Saved source media preview" loading="lazy" referrerPolicy="no-referrer" onError={()=>setImageError(true)}/><figcaption>Saved provider preview · verify against the original source</figcaption></figure>}<PostEvidenceDetails post={post} kind="project"/>
   <section className="v18-post-drawer-assessment"><h3>AI assessment</h3>
   <div className="v18-post-expanded">
   <div className="flex flex-wrap items-center gap-3"><strong>{isEnglish?'Saved evidence details':'Rincian bukti tersimpan'}</strong><span className="v18-collected-sentiment"><Icon size={16}/>{isEnglish?'Saved sentiment: ':'Sentimen tersimpan: '}{name}</span>{post.sentiment_correction&&<span className="text-xs text-green-700">{isEnglish?'Officer corrected':'Dikoreksi petugas'}</span>}</div>
   <p className="text-xs text-slate-500">{post.content_type||(isEnglish?'Post':'Unggahan')} · {platformName(post.platform)} · #{post.id}</p>
   {url?<a className="inline-flex items-center gap-1 text-xs font-semibold text-[#9f3033] hover:underline" href={url} target="_blank" rel="noopener noreferrer">{isEnglish?'Open original source':'Buka sumber asli'} <ExternalLink size={13}/></a>:<p className="text-xs text-slate-500">{isEnglish?'Original URL unavailable':'URL sumber tidak tersedia'}</p>}
   <SentimentCorrection campaignId={campaignId} resultId={post.id} value={post.sentiment} canEdit={post.can_correct_sentiment} onSaved={onCorrected}/>
   {state==='COMPATIBLE_SAVED_ASSESSMENT'&&<details className="v18-saved-assessment-details" onToggle={e=>{if(e.currentTarget.open&&!reason&&!reasonBusy)readReason()}}>
    <summary>{isEnglish?'View AI reasoning':'Lihat alasan AI'}</summary>
    {reasonBusy&&<p role="status">{isEnglish?'Loading saved assessment…':'Memuat penilaian…'}</p>}
    {reasonError&&<p role="alert">{reasonError}</p>}
    {reason&&<div className="space-y-3 p-2">{Object.entries(reason.relevance_dimensions||{}).filter(([key,value])=>key!=='routing'&&value.label!=='NOT_APPLICABLE').map(([key,value])=><div key={key}><strong>{key==='bawaslu'?'BAWASLU':key}: {relevanceNames[value.label]||value.label}</strong><p>1 · {value.primary?.label}: {value.primary?.reason}</p>{value.primary?.quote&&<p className="text-slate-600">{value.primary.quote}</p>}<p>2 · {value.verifier?.label||'—'}: {value.verifier?.reason}</p>{value.verifier?.quote&&<p className="text-slate-600">{value.verifier.quote}</p>}</div>)}<p className="text-slate-500">{isEnglish?'AI findings are advisory; no legal decision is made.':'Temuan AI merupakan saran, bukan keputusan hukum.'}</p></div>}
   </details>}
   </div></section>
  </PostDetailsDrawer>
 </article>;
}
function FacetFilterGroup({label,options,selected,onChange,format,defaultOpen=false,loading=false}) {
 const [open,setOpen]=useState(defaultOpen),[term,setTerm]=useState('');
 const visible=options.filter(row=>!term||format(row.value).toLocaleLowerCase().includes(term.trim().toLocaleLowerCase()));
 const toggle=value=>onChange(selected.includes(value)?selected.filter(x=>x!==value):[...selected,value]);
 return <section className="v18-facet-group" data-testid="contextual-post-facet">
  <button type="button" className="v18-facet-toggle" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>
   <span>{label}{selected.length>0&&<small className="v18-facet-selected">{selected.length}</small>}</span><span aria-hidden="true">{open?'−':'+'}</span>
  </button>
  {open&&<div className="v18-facet-content">
   {options.length>5&&<input type="search" className="v18-facet-search" aria-label={'Search '+label+' options'} placeholder="Find a value…" value={term} onChange={e=>setTerm(e.target.value)}/>}
   <div className="v18-facet-options">{visible.length?visible.map(row=><label key={row.value} className={'v18-facet-option'+(selected.includes(row.value)?' is-selected':'')}>
    <input type="checkbox" checked={selected.includes(row.value)} onChange={()=>toggle(row.value)}/>
    <span className="v18-facet-option-label">{format(row.value)}</span>
    <span className={'v18-facet-option-count'+(row.count===0?' is-empty':'')}>{loading?'…':typeof row.count==='number'?row.count.toLocaleString():'—'}</span>
   </label>):<p className="v18-facet-empty">No matching values. Clear the option search or another filter.</p>}</div>
  </div>}
 </section>;
}

export default function CapturedPostList({campaignId,refreshKey=0,onSentimentCorrected,onAnalyzePost,onAssessSelected,initialSearchMode='standard',showModeTabs=true}){
 const {language}=useLanguage();
 const isEnglish=language==='en';
 const t=(en,id)=>isEnglish?en:id;
 const [posts,setPosts]=useState([]),[loading,setLoading]=useState(true),[error,setError]=useState('');
 const [centralFilter,setCentralFilter]=useState('ALL'),[centralView,setCentralView]=useState(null);
 const [total,setTotal]=useState(0),[platforms,setPlatforms]=useState([]),[nextCursor,setNextCursor]=useState(null);
 const [paging,setPaging]=useState({key:'',history:[]}),[correctionRevision,setCorrectionRevision]=useState(0);
 // Manual AI assessment: officers tick the saved posts they want assessed.
 const [picked,setPicked]=useState([]);
 // Feed pagination can finish after an officer saves a correction. Preserve
 // that correction in every subsequent page merge without another refresh.
 const savedCorrections=useRef(new Map());
 const onCorrectionSaved=(post,correction)=>{
  savedCorrections.current.set(sentimentCorrectionKey(campaignId,post.id),correction);
  setPosts(rows=>rows.map(row=>String(row.id)===String(post.id)?
    correctedSentimentPost(row,correction):row));
  onSentimentCorrected?.(correction);
  setCorrectionRevision(v=>v+1);
 };
 const [from,setFrom]=useState(''),[to,setTo]=useState(''),[keyword,setKeyword]=useState('');
 const [searchMode,setSearchMode]=useState(initialSearchMode==='boolean'?'boolean':'standard'),[booleanQuery,setBooleanQuery]=useState('');
 const booleanSearch=useMemo(()=>{
  if(searchMode!=='boolean'||!booleanQuery.trim())return {test:null,error:''};
  try{return {test:compileBooleanPostSearch(booleanQuery),error:''}}
  catch(error){return {test:null,error:error.message||'Invalid Boolean expression'}}
 },[searchMode,booleanQuery]);
 const [platform,setPlatform]=useState([]),[sentiment,setSentiment]=useState([]),[sort,setSort]=useState('engagement');
 const [layout,setLayout]=useState('list');
 const [moreFiltersOpen,setMoreFiltersOpen]=useState(false);
 const [extra,setExtra]=useState({}),[advanced,setAdvanced]=useState(false),[facets,setFacets]=useState({}),[allFacets,setAllFacets]=useState({}),[facetKey,setFacetKey]=useState(''),[facetBusy,setFacetBusy]=useState(false),[facetError,setFacetError]=useState(false);
 const [suggest,setSuggest]=useState(false),[datePreset,setDatePreset]=useState('all');
 const [recent,setRecent]=useState([]);
 const setField=(key,value)=>setExtra(old=>({...old,[key]:value,...(key==='province'?{regency:[]}: {})}));
 const queryKey=JSON.stringify({mode:searchMode,query:searchMode==='standard'?keyword:booleanQuery,from,to,platform,sentiment,sort,...extra});
 const clear=()=>{setCentralFilter('ALL');setFrom('');setTo('');setKeyword('');setBooleanQuery('');setPlatform([]);setSentiment([]);setSort('engagement');setExtra({});setDatePreset('all');setSuggest(false)};
 const toggle=(values,value,change)=>change(values.includes(value)?values.filter(x=>x!==value):[...values,value]);
 const selectDate=value=>{
  setDatePreset(value);
  if(value==='custom')return;
  if(value==='all'){setFrom('');setTo('');return}
  const parts=new Intl.DateTimeFormat('en-GB',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:'Asia/Jakarta'}).formatToParts(new Date());
  const day=key=>parts.find(p=>p.type===key).value;
  const today=new Date(Date.UTC(Number(day('year')),Number(day('month'))-1,Number(day('day'))));
  const start=new Date(today);start.setUTCDate(start.getUTCDate()-(Number(value)-1));
  setFrom(start.toISOString().slice(0,10));setTo(today.toISOString().slice(0,10));
 };
 useEffect(()=>{setAllFacets({});setFacets({});setFacetKey('')},[campaignId]);
 // A different search, filter or refresh changes the rows under the ticks.
 useEffect(()=>{setPicked([])},[campaignId,queryKey,centralFilter,refreshKey]);
 // Each contextual option count is computed from the same authorized search
 // as the results, excluding only its own facet from the AND condition.
 const facetScopeKey=String(campaignId)+'|'+queryKey+'|'+centralFilter+'|'+String(refreshKey)+'|'+String(correctionRevision);
 const facetReady=facetKey===facetScopeKey;
 const optionRows=(key)=>{
  const scoped=facetReady?(facets[key]||[]):[];
  const baseline=allFacets[key]||[];
  const selected=key==='platform'?platform:key==='sentiment'?sentiment:extra[key]||[];
  const map=new Map();
  for(const row of [...baseline,...scoped])map.set(row.value,row);
  for(const value of Array.isArray(selected)?selected:[])if(!map.has(value))map.set(value,{value});
  const counts=new Map(scoped.map(row=>[row.value,row.count]));
  return [...map.values()].map(row=>({...row,count:facetReady?(counts.get(row.value)||0):undefined}))
   .sort((a,b)=>{
    const aSelected=Number(selected?.includes(a.value)),bSelected=Number(selected?.includes(b.value));
    return bSelected-aSelected||(facetReady?(b.count-a.count):(b.count||0)-(a.count||0))||a.value.localeCompare(b.value);
   });
 };
 const suggestRows=[...recent.map(value=>({key:'recent',value})),...['hashtags','candidate','topic','author','province'].flatMap(key=>optionRows(key).map(row=>({...row,key})))]
   .filter(row=>!keyword.trim()||row.value.toLocaleLowerCase().includes(keyword.trim().toLocaleLowerCase())).slice(0,10);
 const addSuggestion=row=>{
  if(row.key==='hashtags'||row.key==='recent')setKeyword(row.value);
  else{setField(row.key,[...new Set([...(extra[row.key]||[]),row.value])]);setKeyword('')}
  setSuggest(false)
 };
 const remember=()=>{const q=keyword.trim();if(q)setRecent(old=>[q,...old.filter(x=>x!==q)].slice(0,5));setSuggest(false)};
 const selectedCount=platform.length+sentiment.length+Object.values(extra).reduce((n,v)=>n+(Array.isArray(v)?v.length:v==null||v===''?0:1),0)+(from||to?1:0);
 const filterLabels={platform:t('Platform','Platform'),sentiment:t('Sentiment','Sentimen'),province:t('Province','Provinsi'),regency:'Kabupaten / Kota',topic:t('Topic','Topik'),candidate:t('Candidate / actor','Kandidat / tokoh'),issue:t('Potential violation signals','Indikasi potensi pelanggaran'),concern:t('Public concerns','Kekhawatiran publik'),author:t('Author / account','Penulis / akun'),content_type:t('Content type','Jenis konten'),language:t('Language','Bahasa'),relevance:t('Electoral relevance','Relevansi pemilu'),assessment:t('Assessment status','Status penilaian'),location_confidence:t('Location evidence','Bukti lokasi'),engagement_total:t('Interactions','Interaksi'),likes:t('Likes','Suka'),comments:t('Comments','Komentar'),shares:t('Shares','Bagikan'),views:t('Views','Tayangan')};
 const filterValue=(key,value)=>{if(key==='platform')return platformName(value);if(key==='regency')return value.split(' | ').slice(1).join(' | ');const names={positive:t('Positive','Positif'),neutral:t('Neutral','Netral'),negative:t('Negative','Negatif'),unclassified:t('Unclassified','Belum diklasifikasikan'),pending:t('Pending','Menunggu'),processing:t('Processing','Sedang diproses'),assessed:t('Assessed','Dinilai'),failed:t('Failed','Gagal'),officer_corrected:t('Officer corrected','Dikoreksi petugas'),relevant:t('Relevant','Relevan'),highly_relevant:t('Highly relevant','Sangat relevan'),irrelevant:t('Irrelevant','Tidak relevan'),uncertain:t('Uncertain','Tidak pasti'),verified:t('Verified','Terverifikasi'),mentioned:t('Mentioned','Disebut'),unknown:t('Unknown','Tidak diketahui')};return ['sentiment','assessment','relevance','location_confidence'].includes(key)||value==='Unknown'?names[value.toLowerCase()]||value:value;};
 const chipLabel=key=>filterLabels[key]||(key.endsWith('_min')?t('Minimum','Minimum')+' '+(filterLabels[key.slice(0,-4)]||key):key.endsWith('_max')?t('Maximum','Maksimum')+' '+(filterLabels[key.slice(0,-4)]||key):key);
 const multi=(label,options,selected,change,format=x=>x,defaultOpen=false)=><FacetFilterGroup label={label} options={options} selected={selected} onChange={change} format={format} defaultOpen={defaultOpen} loading={facetBusy||(!facetReady&&!booleanSearch.error&&!facetError)}/>;
 const pagingKey=String(campaignId)+'|'+queryKey+'|'+centralFilter+'|'+String(refreshKey)+'|'+String(correctionRevision);
 const history=paging.key===pagingKey?paging.history:[];
 const cursor=history.length?history[history.length-1]:null;
 useEffect(()=>{
  let active=true;setPosts([]);setTotal(0);setNextCursor(null);setLoading(true);setError('');setFacetBusy(true);setFacetError(false);setCentralView(null);
  if(booleanSearch.error){setLoading(false);setFacetBusy(false);return}
  const timer=setTimeout(async()=>{
   try{
    const response=await base44.functions.invoke('socialListening',{action:'campaignCapturedPosts',id:campaignId,data:{page_size:100,search:JSON.parse(queryKey),cursor,include_facets:true,include_central_relevance:true,central_relevance:centralFilter}});
    const result=response.data||{};
    if(!Array.isArray(result.evidence)||result.server_filtered!==true||typeof result.has_more!=='boolean')throw Error('Invalid paginated search response');
    if(active){
     const all=result.evidence;
     setPosts(overlaySentimentCorrections(all,campaignId,savedCorrections.current));
     setCentralView(result.central_relevance||null);
     setTotal(Number(result.total||0));setPlatforms(result.platforms||[]);setNextCursor(result.next_cursor||null);
     setFacets(result.facets||{});setFacetKey(facetScopeKey);
     const scope=JSON.parse(queryKey);
     if(!scope.query&&!scope.from&&!scope.to&&!scope.platform.length&&!scope.sentiment.length&&
        !Object.entries(scope).some(([k,v])=>!['mode','query','from','to','platform','sentiment','sort'].includes(k)&&
          (Array.isArray(v)?v.length:v!==null&&v!==''))){
      setAllFacets(result.facets||{});
     }
    }
   }catch(e){if(active){setError(e.response?.data?.detail||e.response?.data?.error||e.message||'Unable to load posts');setFacetError(true)}}
   finally{if(active){setLoading(false);setFacetBusy(false)}}
  },300);
  return()=>{active=false;clearTimeout(timer)};
 },[campaignId,refreshKey,queryKey,cursor,correctionRevision,booleanSearch.error,centralFilter]);
 const visible=posts;
 const pickedPosts=visible.filter(post=>picked.includes(String(post.id)));
 const togglePick=post=>{const id=String(post.id);setPicked(ids=>ids.includes(id)?ids.filter(x=>x!==id):[...ids,id])};
 return <section data-i18n-exempt aria-label={t('Captured posts list','Daftar unggahan tersimpan')} lang={isEnglish?'en':'id'} className="v18-collected-posts v18-collected-prototype">
  <div className="v18-collected-prototype-heading"><h3>{t('Collected posts','Unggahan terkumpul')}</h3><p>{t('Browse existing saved evidence.','Jelajahi bukti yang telah tersimpan.')}</p></div>
  <div className="v18-prototype-toolbar" aria-label={t('Captured posts filters and sorting','Filter dan urutan unggahan')}>
   <div className="v18-prototype-search">
    {searchMode==='standard'?<label className="sr-only" htmlFor="v18-saved-post-search">{t('Search captured posts','Cari unggahan tersimpan')}</label>:<label className="sr-only" htmlFor="v18-saved-boolean-search">{t('Boolean expression','Ekspresi Boolean')}</label>}
    <span className="v18-search-icon" aria-hidden="true">⌕</span>
    {searchMode==='standard'?<input id="v18-saved-post-search" className="intel-input" placeholder={t('Search captured posts…','Cari unggahan tersimpan…')} value={keyword} maxLength={512} onFocus={()=>setSuggest(true)} onChange={e=>{setKeyword(e.target.value);setSuggest(true)}} onKeyDown={e=>{if(e.key==='Escape')setSuggest(false);if(e.key==='Enter')remember()}}/>:
     <input id="v18-saved-boolean-search" data-testid="social-listening-boolean-query" className="intel-input" placeholder={'Gibran AND (ijazah OR pendidikan) AND NOT hoaks'} value={booleanQuery} maxLength={512} spellCheck={false} onChange={e=>setBooleanQuery(e.target.value)}/>}
    {searchMode==='standard'&&suggest&&suggestRows.length>0&&<div className="v18-saved-suggestions"><div className="flex justify-between gap-2 text-xs text-slate-500">{t('Suggestions from saved posts','Saran dari unggahan tersimpan')}<button type="button" onClick={()=>setSuggest(false)}>×</button></div>{suggestRows.map(row=><button key={row.key+row.value} type="button" onClick={()=>addSuggestion(row)}><span>{row.value}</span><small>{row.count??''}</small></button>)}</div>}
   </div>
   <label className="v18-toolbar-date"><span className="sr-only">{t('Date range','Rentang tanggal')}</span><select aria-label={t('Date range','Rentang tanggal')} value={datePreset} onChange={e=>selectDate(e.target.value)}>{[['all',t('All dates','Semua tanggal')],['1',t('Today','Hari ini')],['7',t('Last 7 days','7 hari terakhir')],['30',t('Last 30 days','30 hari terakhir')],['90',t('Last 90 days','90 hari terakhir')],['custom',t('Custom range','Rentang khusus')]].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
   <label className="v18-toolbar-platform"><span className="sr-only">{t('Platform','Platform')}</span><select aria-label={t('Platform','Platform')} value={platform.length===1?platform[0]:'ALL'} onChange={e=>setPlatform(e.target.value==='ALL'?[]:[e.target.value])}><option value="ALL">{t('All platforms','Semua platform')}</option>{platforms.map(v=><option key={v} value={v}>{platformName(v)}</option>)}</select></label>
   <div className="v18-filter-anchor">
    <button type="button" className="v18-filter-trigger" aria-label={t('Filters','Filter')} aria-expanded={moreFiltersOpen} aria-controls="v18-collected-filter-popup" onClick={()=>setMoreFiltersOpen(x=>!x)}><span aria-hidden="true">⚲</span>{t('Filters','Filter')}{selectedCount>0&&<span className="v18-filter-count">{selectedCount}</span>}</button>
    {moreFiltersOpen&&<div className="v18-filter-popup" id="v18-collected-filter-popup" role="dialog" aria-label={t('Additional filters','Filter tambahan')} onKeyDown={e=>{if(e.key==='Escape')setMoreFiltersOpen(false)}}>
     <div className="v18-filter-popup-heading"><div><strong>{t('Filter collected posts','Filter unggahan tersimpan')}</strong><p>{t('Choose values; counts update for the combined selection.','Pilih nilai; jumlah diperbarui sesuai kombinasi pilihan.')}</p></div><button type="button" onClick={()=>setMoreFiltersOpen(false)}>× {t('Close','Tutup')}</button></div>
     <div className="v18-facet-summary" role="status">{booleanSearch.error?t('Correct the Boolean expression to search saved posts.','Perbaiki ekspresi Boolean untuk mencari unggahan tersimpan.'):error?t('Matching post counts unavailable.','Jumlah unggahan yang cocok tidak tersedia.'):loading?t('Updating matching posts…','Memperbarui unggahan yang cocok…'):total.toLocaleString()+' '+t('posts match your filters','unggahan cocok dengan filter')}{selectedCount>0&&<button type="button" onClick={clear}>{t('Clear all','Hapus semua')}</button>}</div>
     <div className="v18-filter-popup-body">
      <div data-testid="social-listening-search-modes" className="v18-filter-search-mode">
       {showModeTabs&&<div role="group" aria-label={t('Saved-post search mode','Mode pencarian unggahan tersimpan')}><button type="button" aria-pressed={searchMode==='standard'} onClick={()=>setSearchMode('standard')}>{t('Standard search','Pencarian standar')}</button><button type="button" aria-pressed={searchMode==='boolean'} onClick={()=>setSearchMode('boolean')}>{t('Boolean search','Pencarian Boolean')}</button></div>}
       <p>{t('Search saved evidence only; switching modes does not start collection.','Cari bukti yang tersimpan; penggantian mode tidak memulai pengumpulan.')}</p>
      </div>
      <div className="v18-filter-popup-grid">
       <div>{multi(t('Candidate / actor','Kandidat / tokoh'),optionRows('candidate'),extra.candidate||[],v=>setField('candidate',v),x=>x,true)}</div>
       <div>{multi(t('Province','Provinsi'),optionRows('province'),extra.province||[],v=>setField('province',v),x=>x,true)}</div>
       <div>{multi('Kabupaten / Kota',optionRows('regency').filter(row=>!extra.province?.length||extra.province.includes(row.value.split(' | ')[0])),extra.regency||[],v=>setField('regency',v),x=>x.split(' | ').slice(1).join(' | '))}</div>
       <div>{multi(sentiment.length?t('Sentiment','Sentimen'):t('All sentiments','Semua sentimen'),['positive','neutral','negative','unclassified'].map(value=>({value,count:optionRows('sentiment').find(x=>x.value===value)?.count})),sentiment,setSentiment,v=>filterValue('sentiment',v))}</div>
       <div>{multi(t('AI relevance','Relevansi AI'),optionRows('relevance'),extra.relevance||[],v=>setField('relevance',v),v=>filterValue('relevance',v))}</div>
       <div>{multi(t('Potential violation signals','Indikasi potensi pelanggaran'),optionRows('issue'),extra.issue||[],v=>setField('issue',v))}</div>
      </div>
      <details className="v18-filter-secondary"><summary>{t('Additional evidence filters','Filter bukti lainnya')}</summary>
       <div className="v18-filter-popup-grid">{[['topic',t('Topic','Topik')],['concern',t('Public concerns','Kekhawatiran publik')],['author',t('Author / account','Penulis / akun')],['content_type',t('Content type','Jenis konten')],['language',t('Language','Bahasa')],['assessment',t('Assessment status','Status penilaian')],['location_confidence',t('Location evidence','Bukti lokasi')]].map(([key,label])=><div key={key}>{multi(label,optionRows(key),extra[key]||[],v=>setField(key,v),x=>filterValue(key,x))}</div>)}</div>
       <div className="v18-filter-popup-grid">{['engagement_total','likes','comments','shares','views'].map(key=><div key={key}><span className="text-xs font-semibold">{({engagement_total:t('Interactions','Interaksi'),likes:t('Likes','Suka'),comments:t('Comments','Komentar'),shares:t('Shares','Bagikan'),views:t('Views','Tayangan')})[key]}</span><div className="grid grid-cols-2 gap-2">{['min','max'].map(suffix=><label key={suffix} className="text-xs">{suffix==='min'?'Min':'Max'}<input type="number" min="0" max="999999999999999" step="1" className="intel-input w-full" value={extra[key+'_'+suffix]??''} onChange={e=>setField(key+'_'+suffix,e.target.value===''?null:Math.max(0,Math.min(999999999999999,Math.floor(Number(e.target.value)))))}/></label>)}</div></div>)}</div>
       <p className="v18-subtle">{t('Location mentions are not confirmed incident jurisdictions. Unknown metrics are not zero.','Penyebutan lokasi bukan yurisdiksi kejadian terverifikasi. Metrik yang tidak diketahui bukan nol.')}</p>
      </details>
      {facetBusy&&<p role="status" className="v18-subtle">{t('Updating contextual filter counts…','Memperbarui jumlah filter sesuai pilihan…')}</p>}
      {facetError&&<p className="v18-subtle">{t('Filter counts unavailable; previous counts are not shown as current.','Jumlah filter tidak tersedia; jumlah lama tidak ditampilkan sebagai jumlah terkini.')}</p>}
      {centralView?.available&&<div data-testid="central-relevance-filter" className="v18-filter-central"><strong>{t('AI monitoring relevance','Relevansi pemantauan AI')}</strong><div>{[['ALL',t('All posts','Semua unggahan')],['RELEVANT',t('Relevant','Relevan')],['IRRELEVANT',t('Irrelevant','Tidak relevan')],['UNDETERMINED',t('Undetermined','Belum pasti')],['UNASSESSED',t('Unassessed','Belum dinilai')]].map(([value,label])=><button type="button" key={value} className={centralFilter===value?'selected':''} onClick={()=>setCentralFilter(value)}>{label}{centralView.counts?' · '+(value==='ALL'?Object.values(centralView.counts).reduce((a,b)=>a+b,0):centralView.counts[value]??0):''}</button>)}</div></div>}
     </div>
     <div className="v18-filter-popup-actions"><button type="button" onClick={()=>clear()}>{t('Reset','Atur ulang')}</button><button type="button" onClick={()=>setMoreFiltersOpen(false)}>{t('Apply filters','Terapkan filter')}</button></div>
    </div>}
   </div>
  </div>
  {datePreset==='custom'&&<div className="v18-collected-custom-dates"><label>{t('From date','Dari tanggal')}<input className="intel-input" type="date" value={from} onChange={e=>setFrom(e.target.value)}/></label><label>{t('To date','Sampai tanggal')}<input className="intel-input" type="date" value={to} onChange={e=>setTo(e.target.value)}/></label></div>}
  {searchMode==='boolean'&&booleanSearch.error&&<p role="alert" data-testid="social-listening-boolean-error" className="v18-boolean-error">{t('Check the Boolean expression: ','Periksa ekspresi Boolean: ')}{booleanSearch.error}</p>}
  {selectedCount>0&&<div className="v18-collected-chips">{[...platform.map(v=>['platform',v]),...sentiment.map(v=>['sentiment',v]),...Object.entries(extra).flatMap(([key,value])=>Array.isArray(value)?value.map(v=>[key,v]):value==null||value===''?[]:[[key,String(value)]])].map(([key,value])=><button type="button" key={key+value} onClick={()=>key==='platform'?toggle(platform,value,setPlatform):key==='sentiment'?toggle(sentiment,value,setSentiment):setField(key,Array.isArray(extra[key])?extra[key].filter(v=>v!==value):null)}>{chipLabel(key)}: {filterValue(key,value)} ×</button>)}</div>}
  <div className="v18-prototype-results-line">
   <span role="status">{booleanSearch.error?t('Correct the Boolean expression before searching.','Perbaiki ekspresi Boolean sebelum mencari.'):error?t('Saved post results unavailable.','Hasil unggahan tersimpan tidak tersedia.'):isEnglish?visible.length.toLocaleString()+' on this page · '+total.toLocaleString()+' matching captured posts':visible.length.toLocaleString()+' di halaman ini · '+total.toLocaleString()+' unggahan tersimpan cocok'}{loading?t(' · Loading…',' · Memuat…'):error?t(' · Search failed',' · Pencarian gagal'):''}</span>
   <div className="v18-results-actions">
    <label><span className="sr-only">{t('Sort posts','Urutkan unggahan')}</span><select aria-label={t('Sort posts','Urutkan unggahan')} value={sort} onChange={e=>setSort(e.target.value)}><option value="engagement">{t('Most engagements','Interaksi tertinggi')}</option><option value="newest">{t('Latest published','Terbaru')}</option><option value="oldest">{t('Oldest published','Terlama')}</option></select></label>
    <div role="group" aria-label={t('Captured posts display','Tampilan unggahan')} className="v18-prototype-view-toggle"><button type="button" aria-pressed={layout==='list'} onClick={()=>setLayout('list')}><span aria-hidden="true">☰</span>{t('List','Daftar')}</button><button type="button" aria-pressed={layout==='gallery'} onClick={()=>setLayout('gallery')}><span aria-hidden="true">▦</span>{t('Gallery','Galeri')}</button></div>
   </div>
  </div>
  {picked.length>0&&<div className="v18-post-selection-bar" role="group" aria-label={t('Selected posts for AI assessment','Unggahan terpilih untuk penilaian AI')}>
   <strong>{picked.length} {t('selected','dipilih')}</strong>
   {onAssessSelected&&<button type="button" className="v18-post-analyze" disabled={picked.length>MAX_SELECTION} onClick={()=>onAssessSelected(pickedPosts)}>{t('Assess selected with AI','Nilai yang dipilih dengan AI')}</button>}
   <button type="button" className="v18-post-clear-selection" onClick={()=>setPicked([])}>{t('Clear selection','Kosongkan pilihan')}</button>
   {picked.length>MAX_SELECTION&&<span>{t('Select up to','Pilih sehingga')} {MAX_SELECTION} {t('posts at a time','unggahan sekali gus')}</span>}
  </div>}
  {error&&<p role="alert" className="v18-collected-fetch-error">{t('Unable to load saved post search:','Gagal memuat pencarian unggahan:')} {error}.</p>}
  {searchMode==='boolean'&&booleanSearch.error?null:visible.length?<div data-testid="captured-posts-display" data-layout={layout} className={layout==='gallery'?'v18-collected-gallery':'v18-collected-list'}>{visible.map(post=><Post key={post.id} post={post} isEnglish={isEnglish} campaignId={campaignId} layout={layout} onCorrected={correction=>onCorrectionSaved(post,correction)} onAnalyze={onAnalyzePost} selectable={Boolean(onAssessSelected)} selected={picked.includes(String(post.id))} onToggleSelect={togglePick}/>)}</div>:loading?<p role="status" className="v18-collected-empty">{t('Loading captured posts…','Memuat unggahan…')}</p>:error?null:<p className="v18-collected-empty">{t('No captured posts match these filters.','Tidak ada unggahan yang cocok dengan filter ini.')}</p>}
  {!loading&&!error&&!booleanSearch.error&&(history.length>0||nextCursor)&&<div className="v18-collected-pagination"><button type="button" className="intel-ghost" disabled={!history.length} onClick={()=>setPaging({key:pagingKey,history:history.slice(0,-1)})}>{t('Previous page','Halaman sebelumnya')}</button><span>{t('Page','Halaman')} {history.length+1}</span><button type="button" className="intel-ghost" disabled={!nextCursor} onClick={()=>setPaging({key:pagingKey,history:[...history,nextCursor]})}>{t('Next page','Halaman berikutnya')}</button></div>}
  <details className="v18-collected-tools" aria-label="Document assessment tools"><summary>{t('Document assessment tools','Alat penilaian dokumen')}</summary><ProjectDocumentAssessment key={String(campaignId)} campaignId={campaignId} isEnglish={isEnglish}/></details>
 </section>;

}
