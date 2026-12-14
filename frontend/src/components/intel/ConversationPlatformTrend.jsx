import {ResponsiveContainer,LineChart,Line,XAxis,YAxis,CartesianGrid,Tooltip,Legend} from 'recharts';
import {platformTrendFromTooltip,platformTrendAtDate} from '@/lib/platformTrendValues.mjs';

const color=['#285f82','#bc9b62','#ba6565','#815ca7','#d2735c','#6d84a1','#69865f','#b95b83'];
export default function ConversationPlatformTrend({data,platforms,metric,onDateSelect,labelPlatform}){
 const renderTooltip=({active,label,payload})=>{
  const point=platformTrendFromTooltip(data,{active,label,payload},platforms,metric);
  if(!point)return null;
  return <div className="v18-trend-hover-panel" role="status" aria-live="off" data-testid="trend-date-tooltip">
    <strong>{point.date}</strong>
    {point.values.map((item,index)=><div key={item.platform}>
      <span><i aria-hidden="true" style={{backgroundColor:color[index%color.length]}}/>{labelPlatform(item.platform)}</span>
      <b>{item.value.toLocaleString()}</b>
    </div>)}
  </div>;
 };
 const selectedDay=event=>String(event?.activePayload?.[0]?.payload?.date||event?.activeLabel||'');
 return <div className="relative h-80 w-full min-w-0 lg:h-96" role="img" aria-label={metric+' trend by platform'}>
  <ResponsiveContainer width="100%" height="100%">
   <LineChart data={data}
     onClick={event=>{const day=selectedDay(event);if(platformTrendAtDate(data,day,platforms,metric))onDateSelect?.(day)}}
     margin={{top:12,right:14,left:-18,bottom:12}}>
    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/>
    <XAxis dataKey="date" tick={{fontSize:10}} minTickGap={26}/>
    <YAxis allowDecimals={false} tick={{fontSize:11}}/>
    <Tooltip content={renderTooltip} cursor={{stroke:'#b7a4aa',strokeDasharray:'3 3'}}
      wrapperStyle={{pointerEvents:'none'}} isAnimationActive={false}/>
    <Legend verticalAlign="bottom"/>
    {Object.keys(platforms||{}).map((platform,index)=><Line key={platform} type="monotone"
      dataKey={platform+'__'+metric} name={labelPlatform(platform)} stroke={color[index%color.length]}
      isAnimationActive={false} dot={{r:3}} activeDot={{r:6}} connectNulls/>)}
   </LineChart>
  </ResponsiveContainer>
 </div>;
}
