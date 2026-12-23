// Direction follows signed net sentiment; color bands show composition, not count.
import {useEffect,useId,useMemo,useState} from 'react';
import {SENTIMENT_KEYS,SENTIMENT_COLORS,candidateSentimentDay} from './candidateIntelligenceTimeline.mjs';

const isValidDate=value=>typeof value==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(value);
const signed=value=>(value>0?'+':'')+value.toFixed(1)+'%';
const share=value=>value==null?'—':value.toFixed(1)+'%';
const weekStart=date=>{
 const day=new Date(date+'T12:00:00Z');
 day.setUTCDate(day.getUTCDate()-(day.getUTCDay()+6)%7);
 return day.toISOString().slice(0,10);
};
export function sentimentChartPeriods(chart,group='daily'){
 if(group!=='weekly')return (chart||[]).filter(row=>isValidDate(row.date)).map(row=>({
  ...row,start:row.date,end:row.date,days:1
 }));
 const groups=[];
 for(const row of chart||[]){
  if(!isValidDate(row.date))continue;
  const key=weekStart(row.date),last=groups[groups.length-1];
  if(!last||last.key!==key)groups.push({key,start:row.date,end:row.date,days:0,values:[]});
  const entry=groups[groups.length-1];
  entry.end=row.date;entry.days++;entry.values.push(row);
 }
 return groups.map(entry=>{
  const sentiment_counts=Object.fromEntries(SENTIMENT_KEYS.map(tone=>[
   tone,entry.values.reduce((total,row)=>total+(Number(row.sentimentCounts?.[tone])||0),0)
  ]));
  return {...candidateSentimentDay({sentiment_counts}),date:entry.start,
   start:entry.start,end:entry.end,days:entry.days};
 });
}
export function SentimentDayDetails({day,t,formatPercent}){
 if(!day?.classified)return <p className="text-xs text-slate-500">{t.noSentiment}</p>;
 return <div className="space-y-1.5">
  {SENTIMENT_KEYS.map(tone=><div key={tone} className="flex items-center justify-between gap-4 text-xs">
   <span className="flex items-center gap-2"><i className="h-2.5 w-2.5 rounded-sm" style={{background:SENTIMENT_COLORS[tone]}}/>{t[tone]}</span>
   <strong className="tabular-nums">{formatPercent(day[tone])}</strong>
  </div>)}
  <div className="flex justify-between border-t border-slate-200 pt-2 text-xs font-semibold">
   <span>{t.netSentiment}</span>
   <span className={day.netSentiment<0?'text-[#bd5058]':'text-[#358567]'}>
    {day.netSentiment>0?'+':''}{formatPercent(day.netSentiment)}
   </span>
  </div>
 </div>;
}
export default function CandidateSentimentTrend({
 chart,t,formatDate,formatPercent,onPick,onPickNet,onClearSelection,selection=null,language='en'
}){
 const copy=language==='id'?{
  daily:'Harian',weekly:'Mingguan',back:'Kembali ke mingguan',positiveZone:'NET POSITIF',
  negativeZone:'NET NEGATIF',hint:'Arah batang = sentimen bersih. Warna di dalam batang = proporsi sentimen.',
  weeklyHint:'Pilih pekan untuk melihat tanggal harian dan unggahan pendukung.',
  dailyHint:'Klik warna pada batang untuk melihat unggahan pendukung.',
  partial:'pekan parsial',none:'Tidak ada sentimen terklasifikasi untuk periode ini.',
  group:'Pengelompokan waktu',selected:'Periode',net:'Sentimen bersih'
 }:{
  daily:'Daily',weekly:'Weekly',back:'Back to weekly',positiveZone:'NET POSITIVE',
  negativeZone:'NET NEGATIVE',hint:'Bar direction = net sentiment. Colors inside each bar = sentiment shares.',
  weeklyHint:'Select a week to inspect its individual days and supporting posts.',
  dailyHint:'Click a colored bar segment to inspect its supporting posts.',
  partial:'partial week',none:'No classified sentiment is available for this period.',
  group:'Time grouping',selected:'Period',net:'Net sentiment'
 };
 const periodIdentity=(chart?.[0]?.date||'')+'|'+(chart?.[chart.length-1]?.date||'')+'|'+chart.length;
 const [group,setGroup]=useState(chart.length>=30?'weekly':'daily');
 const [zoom,setZoom]=useState(null);
 const [chosen,setChosen]=useState(null);
 const [hover,setHover]=useState(null);
 const svgId=useId().replace(/:/g,'');
 useEffect(()=>{
  setGroup(chart.length>=30?'weekly':'daily');
  setZoom(null);setChosen(null);setHover(null);
 },[periodIdentity]);
 const periods=useMemo(()=>sentimentChartPeriods(chart,group),[chart,group]);
 const rows=zoom&&group==='daily'?periods.filter(d=>d.date>=zoom.start&&d.date<=zoom.end):periods;
 const highlighted=rows.find(d=>d.start===hover)||rows.find(d=>d.start===chosen)||rows[rows.length-1];
 const hasData=periods.some(d=>d.classified>0);
 const switchGroup=next=>{
  onClearSelection?.();
  setGroup(next);setZoom(null);setHover(null);setChosen(null);
 };
 const anchorFor=(event,fallback)=>{
  const e=event?.nativeEvent||event;
  if(Number.isFinite(e?.clientX)&&Number.isFinite(e?.clientY)&&(e.clientX||e.clientY))
   return {x:e.clientX,y:e.clientY};
  const rect=e?.currentTarget?.getBoundingClientRect?.();
  return rect?{x:rect.left+rect.width/2,y:rect.top+rect.height/2}:fallback;
 };
 const choose=(row,event,tone=null)=>{
  if(!row?.classified)return;
  setChosen(row.start);
  if(group==='weekly'){
   setZoom({start:row.start,end:row.end});
   setGroup('daily');setHover(null);
   onClearSelection?.();
   return;
  }
  const anchor=anchorFor(event,null);
  if(tone)onPick?.({date:row.date,sentiment:tone,anchor});
  else onPickNet?.({date:row.date,score:row.netSentiment,
   sentiment:row.netSentiment<0?'negative':row.netSentiment>0?'positive':'all',anchor});
 };
 const W=Math.max(820,rows.length>14?rows.length*46+112:820);
 const x0=58,x1=W-28,mid=189,half=130,step=(x1-x0)/Math.max(rows.length,1);
 const barWidth=Math.min(78,Math.max(17,step*(rows.length>15?.67:.55)));
 const labelStep=rows.length<=14?1:Math.ceil(rows.length/10);
 const lineValues=[-100,-50,0,50,100];
 const zoneTop=mid-half,zoneBottom=mid+half;
 const rangeLabel=row=>formatDate(row.start)+(row.start===row.end?'':' – '+formatDate(row.end));
 const showNumber=(row,index)=>rows.length<=14||row.start===hover||row.start===chosen;
 return <div className="min-w-0" data-testid="candidate-sentiment-diverging">
  <div className="flex flex-wrap items-center justify-between gap-3 py-1">
   <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs font-medium text-slate-600" aria-label={t.sentimentShare}>
    {SENTIMENT_KEYS.map(key=><span key={key} className="inline-flex items-center gap-2">
     <i className="h-3 w-3 rounded-sm" style={{backgroundColor:SENTIMENT_COLORS[key]}}/>{t[key]}</span>)}
    <span className="text-[11px] text-slate-500">{copy.net} (%)</span>
   </div>
   <div className="flex items-center gap-1.5">
    {zoom&&<button type="button" onClick={()=>switchGroup('weekly')}
     className="rounded-md border border-[#e1e5e9] bg-white px-2.5 py-1.5 text-[11px] font-semibold text-[#801b24] hover:bg-[#fbf3f1]">
     ← {copy.back}</button>}
    <div className="inline-flex rounded-md border border-[#e1e5e9] bg-white p-0.5" role="group" aria-label={copy.group}>
     {['daily','weekly'].map(value=><button type="button" key={value}
      aria-pressed={group===value} onClick={()=>switchGroup(value)}
      className={'rounded px-3 py-1.5 text-[11px] font-semibold transition-colors '+(group===value
       ?'bg-[#f8e9ea] text-[#801b24]':'text-slate-500 hover:bg-slate-50')}>
      {copy[value]}</button>)}
    </div>
   </div>
  </div>
  <p className="mt-2 text-[11px] text-slate-500">{copy.hint} {group==='weekly'?copy.weeklyHint:copy.dailyHint}</p>
  {!hasData&&<p className="mt-2 text-xs text-slate-500">{copy.none}</p>}
  <div className="mt-3 w-full overflow-x-auto rounded-lg border border-[#e1e5e9]" data-testid="candidate-trend-chart">
   <svg viewBox={'0 0 '+W+' 365'} style={{minWidth:W,width:'100%',height:'auto',display:'block'}}
    role="img" aria-label={t.netSentiment+'; '+copy.hint}>
    <rect x={x0} y={zoneTop} width={x1-x0} height={half} fill="#f2faf4" data-testid="candidate-sentiment-zone-positive"/>
    <rect x={x0} y={mid} width={x1-x0} height={half} fill="#fff4f5" data-testid="candidate-sentiment-zone-negative"/>
    {lineValues.map(v=>{
     const y=mid-v*half/100;
     return <g key={v}>
      <line x1={x0} x2={x1} y1={y} y2={y} stroke={v===0?'#718096':'#dce4e5'}
       strokeWidth={v===0?1.7:.8} strokeDasharray={v===0?undefined:'3 4'}/>
      <text x={x0-9} y={y+4} textAnchor="end" fontSize="11" fill="#64748b">
       {v>0?'+':''}{v}%</text>
     </g>;
    })}
    <text x={x0} y="25" fontSize="10" fontWeight="700" fill="#64748b" letterSpacing=".4">
     {copy.net.toUpperCase()} (%)</text>
    <text x={x1-12} y={zoneTop+18} textAnchor="end" fontSize="10" fontWeight="700" fill="#578568">
     {copy.positiveZone} ↑</text>
    <text x={x1-12} y={zoneBottom-12} textAnchor="end" fontSize="10" fontWeight="700" fill="#b66a74">
     {copy.negativeZone} ↓</text>
    {rows.map((row,index)=>{
     const cx=x0+step*(index+.5),valid=row.classified>0;
     const net=valid?row.netSentiment:0;
     const height=Math.abs(net)*half/100;
     const topY=net>=0?mid-height:mid;
     const focused=row.start===(hover||chosen||(selection?.date||''));
     const labelY=net>=0?Math.max(39,topY-10):Math.min(345,topY+height+17);
     const clipId=svgId+'-band-'+index;
     let y=topY;
     const parts=SENTIMENT_KEYS.map((tone,i)=>{
      const pct=valid?row[tone]:0;
      const h=i===SENTIMENT_KEYS.length-1?Math.max(0,topY+height-y):height*pct/100;
      const startY=y;y+=h;
      return {tone,pct,h,y:startY};
     });
     return <g key={row.start} tabIndex={valid?0:-1} role={valid?'button':undefined}
      aria-label={rangeLabel(row)+': '+(valid?signed(net)+', '+SENTIMENT_KEYS.map(k=>t[k]+' '+share(row[k])).join(', '):copy.none)}
      onMouseEnter={()=>setHover(row.start)}
      onMouseLeave={()=>setHover(null)}
      onFocus={()=>setHover(row.start)}
      onBlur={()=>setHover(null)}
      onClick={event=>choose(row,event)}
      onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose(row,event)}}}
      style={{cursor:valid?'pointer':'default'}}>
      <rect x={cx-step/2} y={zoneTop} width={step} height={half*2} fill="transparent"/>
      {valid&&height>=2?<g>
       <defs><clipPath id={clipId}>
        <rect x={cx-barWidth/2} y={topY} width={barWidth} height={height} rx={Math.min(5,height/2)}/>
       </clipPath></defs>
       {parts.map(p=><g key={p.tone}>
        <rect x={cx-barWidth/2} y={p.y} width={barWidth} height={p.h}
         fill={SENTIMENT_COLORS[p.tone]} clipPath={'url(#'+clipId+')'}
         data-testid={'candidate-sentiment-segment-'+p.tone}
         onClick={event=>{event.stopPropagation();choose(row,event,p.tone)}}/>
        {p.h>21&&barWidth>48&&<text x={cx} y={p.y+p.h/2+4} textAnchor="middle"
         pointerEvents="none" fontSize="10" fontWeight="700" fill={p.tone==='neutral'?'#5b481d':'white'}>
         {Math.round(p.pct)}%</text>}
       </g>)}
       <rect x={cx-barWidth/2-.5} y={topY-.5} width={barWidth+1} height={height+1}
        rx={Math.min(6,height/2+1)} fill="none"
        stroke={focused?'#801b24':'#ffffff88'} strokeWidth={focused?2:1} pointerEvents="none"
        data-testid="candidate-net-sentiment-bar"/>
      </g>:valid?<circle cx={cx} cy={mid} r={focused?5:3.5} fill="#fff"
       stroke={focused?'#801b24':'#64748b'} strokeWidth="2"
       data-testid="candidate-net-zero"/>:null}
      {valid&&showNumber(row,index)&&<text x={cx} y={height<2?mid-11:labelY} textAnchor="middle"
       fontSize="11" fontWeight="700" fill={net<0?'#ad4955':'#2f795d'}>{signed(net)}</text>}
      {index%labelStep===0||index===rows.length-1?<g>
       <text x={cx} y="345" textAnchor="middle" fontSize="11"
        fontWeight={focused?'700':'500'} fill={focused?'#801b24':'#64748b'}>{formatDate(row.start)}</text>
       {group==='weekly'&&row.days<7&&<text x={cx} y="358" textAnchor="middle" fontSize="9" fill="#94a3b8">
        {copy.partial}</text>}
      </g>:null}
     </g>;
    })}
   </svg>
  </div>
  {highlighted&&<div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#e8ebee] bg-[#fcfcfd] px-3 py-2.5"
   aria-live="polite" data-testid="candidate-sentiment-period-details">
   <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11px]">
    <span className="font-semibold text-slate-700">{rangeLabel(highlighted)}</span>
    <span className={'font-bold tabular-nums '+(highlighted.netSentiment<0?'text-[#bd5058]':'text-[#358567]')}>
     {copy.net}: {highlighted.classified?signed(highlighted.netSentiment):'—'}</span>
    {SENTIMENT_KEYS.map(tone=><span key={tone} className="inline-flex items-center gap-1.5 text-slate-600">
     <i className="h-2 w-2 rounded-sm" style={{background:SENTIMENT_COLORS[tone]}}/>
     {t[tone]} {share(highlighted[tone])}</span>)}
   </div>
   <span className="text-[10px] text-slate-500">{group==='weekly'?copy.weeklyHint:copy.dailyHint}</span>
  </div>}
 </div>;
}
