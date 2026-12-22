import {useEffect,useId,useMemo,useRef,useState} from 'react';
import {adaptiveTopicLayout,reputationDetailBucket,reputationActivityTimeline,reputationActivitySegments,REPUTATION_ACTIVITY_SENTIMENTS} from '@/lib/reputationTreemap.mjs';
import {CheckCircle2} from 'lucide-react';
import ReputationActivityPopover from './ReputationActivityPopover';
import {topicLabel,fmt,dominant,TILE_COLORS,SENTIMENT_COLORS,SENTIMENT_LABELS,local,classifiedSentimentCount} from '@/lib/bawasluFeedback.mjs';
import './reputation-topic-preview.css';

const SENT=REPUTATION_ACTIVITY_SENTIMENTS;
const shortDay=(s,lang,year=false)=>new Date(s+'T00:00:00Z').toLocaleDateString(lang==='id'?'id-ID':'en-GB',{day:'numeric',month:'short',...(year?{year:'numeric'}:{}),timeZone:'UTC'});
const axisDay=(s,lang,multiYear)=>multiYear?new Date(s+'T00:00:00Z').toLocaleDateString(lang==='id'?'id-ID':'en-GB',{month:'short',year:'2-digit',timeZone:'UTC'}):shortDay(s,lang);
const shortLabels={supervision:['Supervision','Pengawasan'],access:['Public Services','Pelayanan Publik'],education:['Public Education','Edukasi Publik'],transparency:['Transparency & Accountability','Transparansi dan Akuntabilitas']};
const numberShort=(n,l)=>n>=1000?new Intl.NumberFormat(l==='id'?'id-ID':'en',{notation:'compact',maximumFractionDigits:1}).format(n):fmt(n,l);
export default function ReputationTopicMap({landscape,selected,choose,language,access,scopeParams,reload,onEvidence}){
 const T=(en,id)=>language==='id'?id:en;
 const [metric,setMetric]=useState('posts'),[active,setActive]=useState(null);
 useEffect(()=>setActive(null),[metric,selected,landscape,access?.id]);
 const canvasRef=useRef(null),[canvasSize,setCanvasSize]=useState({width:540,height:375});
 useEffect(()=>{
  const el=canvasRef.current;if(!el)return;
  const update=()=>{const width=el.clientWidth,height=el.clientHeight;if(width>0&&height>0)setCanvasSize(prev=>prev.width===width&&prev.height===height?prev:{width,height});};
  update();
  if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(update);observer.observe(el);return()=>observer.disconnect()}
  window.addEventListener('resize',update);return()=>window.removeEventListener('resize',update)
 },[]);
 const rows=Object.entries(landscape?.topics||{}).filter(([,b])=>b.records>0).map(([key,b])=>({key,b,area:metric==='posts'?b.records:b.engagement_known>0?b.engagement:0})).sort((a,b)=>b.area-a.area||b.b.records-a.b.records||a.key.localeCompare(b.key));
 const focus=selected||'',b=reputationDetailBucket(landscape,focus);
 const bars=useMemo(()=>reputationActivityTimeline(landscape,focus),[landscape,focus]);
 const detailTitle=focus?topicLabel(focus,language):T('All topics','Semua topik');
 const multiYear=!!(landscape?.period?.from&&landscape?.period?.to&&landscape.period.from.slice(0,4)!==landscape.period.to.slice(0,4));
 const hasEng=b?.engagement_known>0,count=classifiedSentimentCount(b),net=count?Math.round(((b.sentiments.POSITIVE||0)-(b.sentiments.NEGATIVE||0))/count*100):null;
 const {rects,compact,total,plotted,adjusted}=adaptiveTopicLayout(rows,canvasSize.width,canvasSize.height);
 const displayShare=n=>new Intl.NumberFormat(language==='id'?'id-ID':'en',{style:'percent',maximumFractionDigits:1}).format(total?n/total:0);
 const modeName=metric==='posts'?T('Posts','Unggahan'):T('Engagement','Interaksi');
 const values=bars.map(t=>metric==='posts'?t.records:t.known>0?t.engagement:t.records===0?0:null);
 const max=Math.max(1,...values.filter(v=>v!=null));const plotH=111,plotY=23,w=330,step=w/Math.max(1,bars.length),barWidth=Math.min(31,step*0.59);
 const patternId='rep-missing-'+useId().replaceAll(':','');
 const segments=bars.map(r=>reputationActivitySegments(r,metric));
 const hasMissingBreakdown=segments.some(parts=>parts.some(p=>p.key==='UNAVAILABLE'));
 const segmentLabel=key=>key==='UNAVAILABLE'?T('Without sentiment breakdown','Tanpa rincian sentimen'):local(SENTIMENT_LABELS[key],language);
 const sel=(r)=>choose(selected===r.key?'':r.key);
 return <div className="rep-topic-component" data-testid="reputation-topic-landscape">
  <div className="rep-toolbar"><div className="rep-section-label">{T('Topic landscape','Lanskap topik')}</div>
   <div className="rep-segment" aria-label={T('Landscape metric','Metrik lanskap')}>{[['posts',T('Posts','Unggahan')],['engagement',T('Engagement','Interaksi')]].map(([id,label])=><button key={id} type="button" aria-pressed={metric===id} onClick={()=>setMetric(id)}>{label}</button>)}</div>
  </div>
  <div className="rep-visual-grid">
   <div className="rep-landscape">
    <div className="rep-map-label"><span>{T('Select a topic','Pilih topik')}</span><span data-testid="reputation-treemap-scale" title={adjusted?T('Tile areas are adjusted for readability. Values and percentages use the actual recorded metric, not tile area.','Luas kotak disesuaikan agar terbaca. Nilai dan persentase menggunakan metrik tercatat sebenarnya, bukan luas kotak.'):metric==='posts'?T('Size represents collected campaign-source records, each assigned one primary topic.','Ukuran mewakili catatan kampanye-sumber, masing-masing dengan satu topik utama.'):T('Size represents recorded interactions, not people or risk.','Ukuran mewakili interaksi tercatat, bukan jumlah orang atau risiko.')}>{modeName}{adjusted?' · '+T('Size adjusted','Ukuran disesuaikan'):''}</span></div>
    <div className="rep-treemap-frame">
    <div className="rep-treemap" aria-label={T('Interactive reputation treemap','Peta pohon reputasi interaktif')} data-metric={metric}>
     <div className="rep-treemap-canvas" ref={canvasRef}>
      {rects.length?rects.map(r=>{
       const current=!!focus&&focus===r.key,n=metric==='posts'?r.b.records:r.b.engagement,small=r.h<105||r.w<145;
       return <div key={r.key} className="rep-tile-position" style={{left:r.x/canvasSize.width*100+'%',top:r.y/canvasSize.height*100+'%',width:r.w/canvasSize.width*100+'%',height:r.h/canvasSize.height*100+'%'}}>
        <button type="button" className={'rep-tile '+(current?'rep-tile-current':'')+(small?' rep-tile-small':'')} style={{background:TILE_COLORS[dominant(r.b)]||'#f0f1f3'}} data-topic={r.key} aria-pressed={selected===r.key} aria-label={topicLabel(r.key,language)+': '+fmt(n,language)+' '+modeName} title={topicLabel(r.key,language)+' · '+fmt(n,language)+' '+modeName+' · '+displayShare(r.area)} onClick={()=>sel(r)}>
         <span className="rep-tile-name">{shortLabels[r.key]?.[language==='id'?1:0]||topicLabel(r.key,language)}</span><strong>{numberShort(n,language)}</strong>{current&&<CheckCircle2 size={14} className="rep-selected-mark" aria-hidden="true"/>}
        </button>
       </div>
      }):<div className="rep-empty">{landscape?T('No matching values.','Tidak ada nilai sesuai.'):T('Waiting for authorized feedback…','Menunggu masukan yang diizinkan…')}</div>}
     </div>
    </div>
    {compact.length>0&&<div className="rep-compact-list" data-testid="reputation-compact-topics"><div className="rep-compact-head"><strong>{T('Lower-volume / unavailable topics','Topik bervolume rendah / tidak tersedia')}</strong>{total>0&&<span>{T('Treemap','Peta pohon')}: {displayShare(plotted)} · {T('Listed','Daftar')}: {displayShare(total-plotted)}</span>}</div>{compact.map(r=>{const n=metric==='posts'?r.b.records:r.b.engagement_known>0?r.b.engagement:null;return <button type="button" key={r.key} data-topic={r.key} aria-pressed={focus===r.key} onClick={()=>sel(r)} className="rep-compact-topic"><i style={{background:TILE_COLORS[dominant(r.b)]||'#f0f1f3'}}/><span>{topicLabel(r.key,language)}</span><strong>{n==null?'N/A':fmt(n,language)}</strong>{focus===r.key&&<CheckCircle2 size={13} aria-hidden="true"/>}</button>})}</div>}
    </div>
    <div className="rep-legend" title={T('Dominant saved sentiment, not institutional risk.','Sentimen tersimpan dominan, bukan risiko institusi.')}>{[['POSITIVE',T('Positive','Positif')],['NEUTRAL',T('Neutral','Netral')],['NEGATIVE',T('Negative','Negatif')],['MIXED',T('Mixed / tied','Campuran')]].map(([k,label])=><span key={k}><i style={{background:TILE_COLORS[k]}}/>{label}</span>)}</div>
   </div>
   <section className="rep-selected" aria-label={focus?T('Selected topic details','Rincian topik terpilih'):T('Overall reputation details','Rincian reputasi keseluruhan')} data-detail-scope={focus||'overall'}>
    {b?<><div className="rep-detail-heading"><div><div className="rep-detail-label">{focus?T('Selected topic','Topik terpilih'):T('Overall','Keseluruhan')}</div><h3>{detailTitle}</h3></div></div>
     <div className="rep-metrics">
      <div><span>{T('Posts','Unggahan')}</span><strong>{fmt(b.records,language)}</strong></div>
      <div><span>{T('Engagement','Interaksi')}</span><strong>{hasEng?fmt(b.engagement,language):'N/A'}</strong>{hasEng&&b.engagement_known!==b.records&&<small>{b.engagement_known}/{b.records} {T('records','catatan')}</small>}</div>
      <div title={T('(Positive − negative) ÷ classified posts; not a public trust percentage.','(Positif − negatif) ÷ unggahan terklasifikasi; bukan persentase kepercayaan publik.')}><span>{T('Net sentiment','Sentimen bersih')}</span><strong style={{color:net==null?'#64748b':net<0?'#a52a2f':net>0?'#237c60':'#64748b'}}>{net==null?'—':(net>0?'+':'')+net+'%'}</strong></div>
     </div>
     <div className="rep-chart">
      <div className="rep-chart-heading"><h4>{metric==='posts'?T('Post activity','Aktivitas unggahan'):T('Engagement activity','Aktivitas interaksi')}</h4><span>{bars.length&&bars[0].from!==bars[0].to?T('By date range','Menurut rentang tanggal'):T('By publication date','Menurut tanggal publikasi')}</span></div>
      {b.dated_records>0&&bars.length?<svg viewBox="0 0 354 164" role="group" aria-label={detailTitle+' '+modeName+' '+T('timeline by publication date','linimasa tanggal publikasi')}>
       <defs><pattern id={patternId} width="5" height="5" patternUnits="userSpaceOnUse"><rect width="5" height="5" fill="#fff"/><path d="M-1 1L1 -1M0 5L5 0M4 6L6 4" stroke="#a8b3bf" strokeWidth=".8"/></pattern></defs>
       {[0,.5,1].map(f=><line key={f} x1="11" x2="342" y1={plotY+plotH*(1-f)} y2={plotY+plotH*(1-f)} stroke="#dce3e8" strokeDasharray="3 4"/>)}
       {bars.map((r,i)=>{const v=values[i],h=v==null?0:v/max*plotH,x=12+step*(i+.5);let base=plotY+plotH;return <g key={r.from}>

        {v==null?<text x={x} y={plotY+plotH-4} textAnchor="middle" fontSize="10" fill="#657581">N/A</text>:v>0?<>{segments[i].map(p=>{const partHeight=p.value/max*plotH;base-=partHeight;const rect={x:x-barWidth/2,y:base,width:barWidth,height:partHeight,fill:p.key==='UNAVAILABLE'?'url(#'+patternId+')':SENTIMENT_COLORS[p.key]};const bucketLabel=shortDay(r.from,language,true)+(r.to!==r.from?' – '+shortDay(r.to,language,true):'');return p.key==='UNAVAILABLE'?<rect key={p.key} {...rect} data-sentiment={p.key}><title>{bucketLabel+' · '+segmentLabel(p.key)+': '+fmt(p.value,language)}</title></rect>:<ReputationActivityPopover key={p.key} id={r.from+':'+p.key} active={active} setActive={setActive} rect={rect} segment={p} bucket={r} bucketLabel={bucketLabel} label={segmentLabel(p.key)} metric={metric} landscape={landscape} focus={focus} language={language} access={access} scopeParams={scopeParams} reload={reload} choose={choose} onEvidence={onEvidence}/>})}<text x={x} y={plotY+plotH-h-6} fontSize="10.5" fontWeight="600" textAnchor="middle" fill="#354351">{numberShort(v,language)}</text></>:<text x={x} y={plotY+plotH-4} fontSize="10" textAnchor="middle" fill="#8c99a6">0</text>}
        <text x={x} y="151" fontSize="9.6" textAnchor="middle" fill="#667581">{axisDay(r.from,language,multiYear)}</text>
       </g>})}
      </svg>:<div className="rep-empty">{b.records===0?T('No activity in this period','Tidak ada aktivitas pada periode ini'):T('Publication dates unavailable','Tanggal publikasi tidak tersedia')}</div>}
      {b.dated_records!=null&&b.records>b.dated_records&&<span className="rep-chart-note">{fmt(b.records-b.dated_records,language)} {T('undated records excluded from timeline','catatan tanpa tanggal tidak ditampilkan dalam linimasa')}</span>}
      {hasMissingBreakdown&&<span className="rep-chart-note">{T('Striped portions have no available sentiment breakdown.','Bagian bergaris tidak memiliki rincian sentimen yang tersedia.')}</span>}
      {metric==='engagement'&&<span className="rep-chart-note">{T('Recorded interactions grouped by post publication date.','Interaksi tercatat dikelompokkan menurut tanggal publikasi.')}</span>}
     </div>
     <div className="rep-sentiment">
      <div className="rep-chart-heading"><h4>{T('Sentiment distribution','Distribusi sentimen')}</h4><span>{count} {T('classified','terklasifikasi')}</span></div>
      <div className="rep-sentiment-bar" aria-label={T('Sentiment counts','Jumlah sentimen')}>{SENT.map(k=><span key={k} title={k+': '+(b.sentiments[k]||0)} style={{width:count?((b.sentiments[k]||0)/count*100)+'%':'0%',background:SENTIMENT_COLORS[k]}}/>)}</div>
      <div className="rep-dist-labels">{SENT.map((k,i)=><span key={k}><i style={{background:SENTIMENT_COLORS[k]}}/>{b.sentiments[k]||0} {[T('Positive','Positif'),T('Neutral','Netral'),T('Negative','Negatif')][i]}</span>)}</div>
     </div>
    </>:<div className="rep-empty">{selected?T('No posts in the selected topic for this period.','Tidak ada unggahan pada topik terpilih dalam periode ini.'):T('Select a period with matching feedback.','Pilih periode dengan masukan yang sesuai.')}</div>}
   </section>
  </div>
 </div>
}
