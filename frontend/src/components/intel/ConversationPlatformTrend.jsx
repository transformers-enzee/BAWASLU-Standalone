import {useState} from 'react';
import {ResponsiveContainer,LineChart,Line,XAxis,YAxis,CartesianGrid,Legend,ReferenceLine} from 'recharts';
import {platformTrendAtDate,nearestTrendPoint} from '@/lib/platformTrendValues.mjs';

const color=['#285f82','#bc9b62','#ba6565','#815ca7','#d2735c','#6d84a1','#69865f','#b95b83'];
export default function ConversationPlatformTrend({data,platforms,metric,onDateSelect,labelPlatform}){
 const [hover,setHover]=useState(null);
 const point=hover&&platformTrendAtDate(data,hover.date,platforms,metric);
 const track=event=>{
  const container=event.currentTarget;
  const bounds=container.getBoundingClientRect();
  const x=event.clientX-bounds.left;
  const y=event.clientY-bounds.top;
  // Read the actual rendered point positions, not Recharts' cached tooltip
  // label/payload. That cache can keep the first hovered date on this chart.
  const dots=container.querySelector('.recharts-line-dots');
  const positions=dots?[...dots.querySelectorAll('circle')].map((dot,index)=>({
   index,x:dot.getBoundingClientRect().left+dot.getBoundingClientRect().width/2-bounds.left
  })):[];
  const index=nearestTrendPoint(positions,x,data.length);
  if(index===null){setHover(null);return}
  const date=data[index]?.date;
  if(!date){setHover(null);return}
  // Keep the floating panel fully inside the chart, beside the hovered date.
  setHover({date,index,left:Math.max(8,Math.min(x+16,bounds.width-220)),
    top:Math.max(8,Math.min(y-55,bounds.height-225))});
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
      isAnimationActive={false} dot={{r:3}} activeDot={{r:6}} connectNulls/>)}
   </LineChart>
  </ResponsiveContainer>
  {point&&<div className="v18-trend-hover-panel" style={{left:hover.left,top:hover.top,right:'auto'}}
    role="status" aria-live="off" data-testid="trend-date-tooltip">
    <strong>{point.date}</strong>
    {point.values.map((item,index)=><div key={item.platform}>
      <span><i aria-hidden="true" style={{backgroundColor:color[index%color.length]}}/>{labelPlatform(item.platform)}</span>
      <b>{item.value.toLocaleString()}</b>
    </div>)}
  </div>}
 </div>;
}
