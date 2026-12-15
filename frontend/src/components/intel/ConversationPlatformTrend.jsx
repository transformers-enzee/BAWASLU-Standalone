import {useEffect,useState} from 'react';
import {ResponsiveContainer,LineChart,Line,XAxis,YAxis,CartesianGrid,Legend,ReferenceLine} from 'recharts';
import {platformTrendAtDate,nearestTrendDate} from '@/lib/platformTrendValues.mjs';

const color=['#285f82','#bc9b62','#ba6565','#815ca7','#d2735c','#6d84a1','#69865f','#b95b83'];

/** Give every rendered dot its own actual date. Do not assume each platform
 * draws all row indices: null provider metrics produce holes in one series.
 */
function DatedDot({cx,cy,payload,stroke}){
 if(!Number.isFinite(cx)||!Number.isFinite(cy)||!payload?.date)return null;
 return <circle className="recharts-dot" cx={cx} cy={cy} r={3}
   fill={stroke||'#285f82'} stroke="#fff" strokeWidth={1}
   data-trend-date={payload.date} aria-hidden="true"/>;
}

export default function ConversationPlatformTrend({data,platforms,metric,onDateSelect,labelPlatform}){
 const [hover,setHover]=useState(null);
 const point=hover?.point||null;
 // A metric switch or new filtered dataset must not retain the former date.
 useEffect(()=>{setHover(null)},[data,metric]);

 const track=event=>{
  const container=event.currentTarget;
  const bounds=container.getBoundingClientRect();
  const pointerX=event.clientX-bounds.left;
  const pointerY=event.clientY-bounds.top;
  // Only show the tooltip inside the actual chart plot, not while hovering
  // over its axis labels or legend.
  const grid=container.querySelector('.recharts-cartesian-grid');
  const plotBounds=grid?.getBoundingClientRect();
  if(plotBounds&&(
    event.clientY<plotBounds.top-5||event.clientY>plotBounds.bottom+5||
    event.clientX<plotBounds.left-5||event.clientX>plotBounds.right+5
  )){setHover(null);return}

  const positions=[...container.querySelectorAll('.recharts-line-dots circle[data-trend-date]')]
   .map(dot=>{
    const box=dot.getBoundingClientRect();
    return {date:dot.getAttribute('data-trend-date'),x:box.left+box.width/2-bounds.left};
   });
  const nearest=nearestTrendDate(positions,pointerX);
  const hoveredPoint=nearest&&platformTrendAtDate(data,nearest.date,platforms,metric);
  if(!hoveredPoint){setHover(null);return}

  // Anchor the popup next to the selected date rather than to a stale tooltip
  // payload or to the pointer's previous chart position.
  const panelWidth=Math.min(220,Math.max(160,bounds.width-16));
  const panelHeight=54+Math.max(1,Object.keys(platforms||{}).length)*23;
  const preferredLeft=nearest.x+16+panelWidth<=bounds.width-8
    ?nearest.x+16:nearest.x-16-panelWidth;
  const left=Math.max(8,Math.min(preferredLeft,bounds.width-panelWidth-8));
  const plotBottom=plotBounds?plotBounds.bottom-bounds.top:bounds.height-35;
  const top=Math.max(8,Math.min(pointerY-55,Math.max(8,plotBottom-panelHeight-8)));
  // Date and platform values are captured atomically for this pointer event.
  setHover({point:hoveredPoint,left,top});
 };
 return <div className="relative h-80 w-full min-w-0 lg:h-96" role="img" aria-label={metric+' trend by platform'}
   onMouseMove={track} onMouseLeave={()=>setHover(null)}
   onClick={()=>{if(point)onDateSelect?.(point.date)}}>
  <ResponsiveContainer width="100%" height="100%">
   <LineChart data={data} margin={{top:12,right:14,left:-18,bottom:12}}>
    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/>
    <XAxis dataKey="date" tick={{fontSize:10}} minTickGap={26}/>
    <YAxis allowDecimals={false} tick={{fontSize:11}}/>
    <Legend verticalAlign="bottom"/>
    {point&&<ReferenceLine x={point.date} stroke="#b7a4aa" strokeDasharray="3 3" ifOverflow="hidden"/>}
    {Object.keys(platforms||{}).map((platform,index)=><Line key={platform} type="monotone"
      dataKey={platform+'__'+metric} name={labelPlatform(platform)} stroke={color[index%color.length]}
      isAnimationActive={false} dot={<DatedDot/>} activeDot={false} connectNulls/>)}
   </LineChart>
  </ResponsiveContainer>
  {point&&<div key={metric+':'+point.date+':'+point.values.map(item=>item.value).join(',')} className="v18-trend-hover-panel pointer-events-none" style={{left:hover.left,top:hover.top,right:'auto'}}
    role="status" aria-live="off" data-testid="trend-date-tooltip" data-trend-hover-date={point.date}
    data-trend-hover-value={point.values[0]?.value??0}>
    <strong>{point.date}</strong>
    {point.values.map((item,index)=><div key={item.platform}>
      <span><i aria-hidden="true" style={{backgroundColor:color[index%color.length]}}/>{labelPlatform(item.platform)}</span>
      <b>{item.value.toLocaleString()}</b>
    </div>)}
  </div>}
 </div>;
}
