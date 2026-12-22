import {useEffect,useMemo,useRef,useState} from 'react';
import {squarifyTopics} from '@/lib/reputationTreemap.mjs';
import {CheckCircle2} from 'lucide-react';
import {topicLabel,fmt,dominant,TILE_COLORS,SENTIMENT_COLORS,classifiedSentimentCount} from '@/lib/bawasluFeedback.mjs';
import './reputation-topic-preview.css';

const SENT=['POSITIVE','NEUTRAL','NEGATIVE'];
const padDate=d=>new Date(d).toISOString().slice(0,10);
const dayMs=86400000;
const sum=(rs,k)=>rs.reduce((s,r)=>s+(Number.isFinite(r[k])?r[k]:0),0);
const shortDay=(s,lang)=>new Date(s+'T00:00:00Z').toLocaleDateString(lang==='id'?'id-ID':'en-GB',{day:'numeric',month:'short',timeZone:'UTC'});
const shortLabels={supervision:['Supervision','Pengawasan'],access:['Public Services','Pelayanan Publik'],education:['Public Education','Edukasi Publik'],transparency:['Transparency & Accountability','Transparansi dan Akuntabilitas']};
const numberShort=(n,l)=>n>=1000?new Intl.NumberFormat(l==='id'?'id-ID':'en',{notation:'compact',maximumFractionDigits:1}).format(n):fmt(n,l);
function timeline(landscape,k){
 const p=landscape?.period,days=landscape?.activity?.[k]||{};
 if(!p?.from||!p?.to)return [];
 const start=Date.parse(p.from),end=Date.parse(p.to);
 if(!Number.isFinite(start)||!Number.isFinite(end)||end<start)return [];
 const duration=Math.floor((end-start)/dayMs)+1;
 const step=duration<=7?1:duration<=14?2:duration<=35?7:duration<=100?14:Math.ceil(duration/8);
 const out=[];
 for(let s=start;s<=end;s+=step*dayMs){
  const from=padDate(s),to=padDate(Math.min(end,s+(step-1)*dayMs));
  const rows=Object.entries(days).filter(([d])=>d>=from&&d<=to).map(([,r])=>r);
  out.push({from,to,records:sum(rows,'records'),engagement:sum(rows,'engagement'),known:sum(rows,'engagement_known')})
 }
 return out;
}
export default function ReputationTopicMap({landscape,selected,choose,language}){
 const T=(en,id)=>language==='id'?id:en;
 const [metric,setMetric]=useState('posts');
 const canvasRef=useRef(null),[canvasSize,setCanvasSize]=useState({width:540,height:375});
 useEffect(()=>{
  const el=canvasRef.current;if(!el)return;
  const update=()=>{const width=el.clientWidth,height=el.clientHeight;if(width>0&&height>0)setCanvasSize(prev=>prev.width===width&&prev.height===height?prev:{width,height});};
  update();
  if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(update);observer.observe(el);return()=>observer.disconnect()}
  window.addEventListener('resize',update);return()=>window.removeEventListener('resize',update)
 },[]);
 const rows=Object.entries(landscape?.topics||{}).filter(([,b])=>b.records>0).map(([key,b])=>({key,b,area:metric==='posts'?b.records:b.engagement_known>0?b.engagement:0})).sort((a,b)=>b.area-a.area||b.b.records-a.b.records||a.key.localeCompare(b.key));
 const active=selected?rows.find(r=>r.key===selected):rows[0],b=active?.b,focus=active?.key;
 const bars=useMemo(()=>timeline(landscape,focus),[landscape,focus]);
 const hasEng=b?.engagement_known>0,count=classifiedSentimentCount(b),net=count?Math.round(((b.sentiments.POSITIVE||0)-(b.sentiments.NEGATIVE||0))/count*100):null;
 const visible=rows.filter(r=>r.area>0),empty=rows.filter(r=>!(r.area>0));
 const rects=squarifyTopics(visible,canvasSize.width,canvasSize.height);
 const modeName=metric==='posts'?T('Posts','Unggahan'):T('Engagement','Interaksi');
 const values=bars.map(t=>metric==='posts'?t.records:t.known>0?t.engagement:t.records===0?0:null);
 const max=Math.max(1,...values.filter(v=>v!=null));const plotH=111,plotY=23,w=330,step=w/Math.max(1,bars.length),barWidth=Math.min(31,step*0.59);
 const barColor=TILE_COLORS[dominant(b)]||'#d2d9e1';
 const sel=(r)=>choose(selected===r.key?'':r.key);
 return <div className="rep-topic-component" data-testid="reputation-topic-landscape">
  <div className="rep-toolbar"><div className="rep-section-label">{T('Topic landscape','Lanskap topik')}</div>
   <div className="rep-segment" aria-label={T('Landscape metric','Metrik lanskap')}>{[['posts',T('Posts','Unggahan')],['engagement',T('Engagement','Interaksi')]].map(([id,label])=><button key={id} type="button" aria-pressed={metric===id} onClick={()=>setMetric(id)}>{label}</button>)}</div>
  </div>
  <div className="rep-visual-grid">
   <div className="rep-landscape">
    <div className="rep-map-label"><span>{T('Select a topic','Pilih topik')}</span><span title={metric==='posts'?T('Size represents collected campaign-source records, each assigned one primary topic.','Ukuran mewakili catatan kampanye-sumber, masing-masing dengan satu topik utama.'):T('Size represents recorded interactions, not people or risk.','Ukuran mewakili interaksi tercatat, bukan jumlah orang atau risiko.')}>{modeName}</span></div>
    <div className="rep-treemap" aria-label={T('Interactive reputation treemap','Peta pohon reputasi interaktif')} data-metric={metric}>
     <div className="rep-treemap-canvas" ref={canvasRef}>
      {rects.length?rects.map(r=>{
       const current=focus===r.key,n=metric==='posts'?r.b.records:r.b.engagement,small=r.h<65||r.w<112,tiny=r.h<39||r.w<58;
       return <div key={r.key} className="rep-tile-position" style={{left:r.x/canvasSize.width*100+'%',top:r.y/canvasSize.height*100+'%',width:r.w/canvasSize.width*100+'%',height:r.h/canvasSize.height*100+'%'}}>
        <button type="button" className={'rep-tile '+(current?'rep-tile-current':'')+(small?' rep-tile-small':'')+(tiny?' rep-tile-tiny':'')} style={{background:TILE_COLORS[dominant(r.b)]||'#f0f1f3'}} data-topic={r.key} aria-pressed={selected===r.key} aria-label={topicLabel(r.key,language)+': '+fmt(n,language)+' '+modeName} title={topicLabel(r.key,language)+' · '+fmt(n,language)+' '+modeName} onClick={()=>sel(r)}>
         <span className="rep-tile-name">{shortLabels[r.key]?.[language==='id'?1:0]||topicLabel(r.key,language)}</span><strong>{numberShort(n,language)}</strong>{current&&!tiny&&<CheckCircle2 size={14} className="rep-selected-mark" aria-hidden="true"/>}
        </button>
       </div>
      }):<div className="rep-empty">{landscape?T('No matching values.','Tidak ada nilai sesuai.'):T('Waiting for authorized feedback…','Menunggu masukan yang diizinkan…')}</div>}
     </div>
    </div>
    {empty.length>0&&<div className="rep-zero-items">{empty.map(r=><button type="button" key={r.key} onClick={()=>sel(r)}>{topicLabel(r.key,language)} · {r.b.engagement_known>0?'0':'N/A'}</button>)}</div>}
    <div className="rep-legend" title={T('Dominant saved sentiment, not institutional risk.','Sentimen tersimpan dominan, bukan risiko institusi.')}>{[['POSITIVE',T('Positive','Positif')],['NEUTRAL',T('Neutral','Netral')],['NEGATIVE',T('Negative','Negatif')],['MIXED',T('Mixed / tied','Campuran')]].map(([k,label])=><span key={k}><i style={{background:TILE_COLORS[k]}}/>{label}</span>)}</div>
   </div>
   <section className="rep-selected" aria-label={T('Selected topic details','Rincian topik terpilih')}>
    {active?<><div><div className="rep-detail-label">{selected?T('Selected topic','Topik terpilih'):T('Leading topic','Topik utama')}</div><h3>{topicLabel(focus,language)}</h3></div>
     <div className="rep-metrics">
      <div><span>{T('Posts','Unggahan')}</span><strong>{fmt(b.records,language)}</strong></div>
      <div><span>{T('Engagement','Interaksi')}</span><strong>{hasEng?fmt(b.engagement,language):'N/A'}</strong>{hasEng&&b.engagement_known!==b.records&&<small>{b.engagement_known}/{b.records} {T('records','catatan')}</small>}</div>
      <div title={T('(Positive − negative) ÷ classified posts; not a public trust percentage.','(Positif − negatif) ÷ unggahan terklasifikasi; bukan persentase kepercayaan publik.')}><span>{T('Net sentiment','Sentimen bersih')}</span><strong style={{color:net==null?'#64748b':net<0?'#a52a2f':net>0?'#237c60':'#64748b'}}>{net==null?'—':(net>0?'+':'')+net+'%'}</strong></div>
     </div>
     <div className="rep-chart">
      <div className="rep-chart-heading"><h4>{metric==='posts'?T('Post activity','Aktivitas unggahan'):T('Engagement activity','Aktivitas interaksi')}</h4><span>{bars.length&&bars[0].from!==bars[0].to?T('By date range','Menurut rentang tanggal'):T('By publication date','Menurut tanggal publikasi')}</span></div>
      {b.dated_records>0&&bars.length?<svg viewBox="0 0 354 164" role="img" aria-label={topicLabel(focus,language)+' '+modeName+' '+T('timeline by publication date','linimasa tanggal publikasi')}>
       {[0,.5,1].map(f=><line key={f} x1="11" x2="342" y1={plotY+plotH*(1-f)} y2={plotY+plotH*(1-f)} stroke="#dce3e8" strokeDasharray="3 4"/>)}
       {bars.map((r,i)=>{const v=values[i],h=v==null?0:v/max*plotH,x=12+step*(i+.5);return <g key={r.from}>
        <title>{shortDay(r.from,language)+(r.to!==r.from?' – '+shortDay(r.to,language):'')+' · '+(v==null?'N/A':fmt(v,language))+' '+modeName+(metric==='engagement'&&r.known!==r.records?' · '+r.known+'/'+r.records+' '+T('records with recorded engagement','catatan dengan interaksi tercatat'):'')}</title>
        {v==null?<text x={x} y={plotY+plotH-4} textAnchor="middle" fontSize="10" fill="#657581">N/A</text>:v>0?<><rect x={x-barWidth/2} y={plotY+plotH-h} width={barWidth} height={h} rx="3" fill={barColor}/><text x={x} y={plotY+plotH-h-6} fontSize="10.5" fontWeight="600" textAnchor="middle" fill="#354351">{numberShort(v,language)}</text></>:<text x={x} y={plotY+plotH-4} fontSize="10" textAnchor="middle" fill="#8c99a6">0</text>}
        <text x={x} y="151" fontSize="9.6" textAnchor="middle" fill="#667581">{shortDay(r.from,language)}</text>
       </g>})}
      </svg>:<div className="rep-empty">{T('Publication dates unavailable','Tanggal publikasi tidak tersedia')}</div>}
      {b.dated_records!=null&&b.records>b.dated_records&&<span className="rep-chart-note">{fmt(b.records-b.dated_records,language)} {T('undated records excluded from timeline','catatan tanpa tanggal tidak ditampilkan dalam linimasa')}</span>}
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
